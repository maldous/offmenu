"""Synthetic metadata, real scratch Git, UID-local I/O; no actual Root stage."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import types
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[2] / 'tools/delivery/native_adoption_sealer.py'
spec = importlib.util.spec_from_file_location('sealer', SOURCE)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class SealerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='sealer-fixture-', dir=SOURCE.parents[2]/'.delivery')
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.repo = self.base/'source'; self.repo.mkdir()
        self.run_git('init','-q')
        self.run_git('config','user.email','fixture@example.invalid')
        self.run_git('config','user.name','Fixture')
        self.files = {'tools/delivery/worker.py':b'import helper\n',
                      'tools/delivery/helper.py':b'# initial\n'}
        self.epochs = []
        self.commit()

    def run_git(self,*args):
        return subprocess.check_output(['/usr/bin/git','-C',str(self.repo),*args],stderr=subprocess.DEVNULL).decode().strip()

    def commit(self):
        for name,raw in self.files.items():
            p=self.repo/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
        self.run_git('add','--all');self.run_git('commit','-qm','synthetic fixture')
        value={'head':self.run_git('rev-parse','HEAD'),'tree':self.run_git('rev-parse','HEAD^{tree}')}
        self.epochs.append(value);return value

    def ref(self,name,raw):
        path=self.base/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
        return dict(path=str(path),sha256=m.sha(raw),bytes=len(raw),uid=os.getuid())

    def fixture(self):
        before=self.epochs[-1]
        self.files['tools/delivery/helper.py']+=b'# successor\n'
        after=self.commit();head=after['head']
        pins={name:m.sha(raw) for name,raw in self.files.items()}
        template=b'{"fixture":"template"}\n'
        old={'schema':'offmenu-owner-policy-intake/1','source_head':before['head'],
             'project_source':{'project':'synthetic-offmenu'},'unknown':{'keep':[1,None]},
             'new_work':{'grants':[{'project_id':str(i),'producer':{'source_path':'tools/delivery/worker.py','source_sha256':'0'*64},'opaque':{'n':i}} for i in range(3)]},
             'delivery_tail':{'source_head':before['head'],'review_template_sha256':'1'*64,'unknown':['preserve']}}
        old=copy.deepcopy(getattr(self,'previous_policy',old))
        new=copy.deepcopy(old);new['source_head']=head;new['delivery_tail']['source_head']=head
        new['delivery_tail']['review_template_sha256']=m.sha(template)
        for grant in new['new_work']['grants']:grant['producer']['source_sha256']=pins['tools/delivery/worker.py']
        self.previous_policy=copy.deepcopy(new)
        cfg={'version':1,'source_head':head,'owner':'fixture','project_route':{'project_id':'fixture'},
             'project_routes':{'fixture':{}},'runtime_root':'/existing/runtime',
             'source_sha256':{'tools/delivery/worker.py':pins['tools/delivery/worker.py']}}
        current=dict(cfg,source_head=before['head'],owner_intake_policy={'sha256':m.sha(m.wire(old))})
        live_raw={p:(m.wire(current) if p.endswith('/current.json') else b'{"fixture":"private-not-exported"}\n') for p in m.LIVE_PATHS}
        live=[dict(path=p,sha256=m.sha(raw),bytes=len(raw),uid=0) for p,raw in live_raw.items()]
        raws={name:m.wire({'opaque':'original-history-and-policy-path'}) for name in m.REWRITES}
        raws.update(config=m.wire(cfg),policy=m.wire(new),template=template,
                    publisher_patch=m.wire({'set_fields':{'native_policy.source_head':head,
                        'native_policy.source_sha256':cfg['source_sha256'],'codePins':cfg['source_sha256']}}),
                    qualified_view=b'{"view":"fixture"}',qualified_spec=b'{"spec":"fixture"}',
                    role_source_policy=m.wire(old),import_manifest=m.wire(dict(version=1,**after,files=pins)),
                    installed_baseline=m.wire(dict(stage='installed',**before)))
        refs={name:self.ref(head+'/'+name,raw) for name,raw in raws.items()}
        raws['qualification']=m.wire({'public_view':m.plain_ref(refs['qualified_view']),'spec':m.plain_ref(refs['qualified_spec'])})
        refs['qualification']=self.ref(head+'/qualification',raws['qualification'])
        before_packet=dict(source_head=before['head'],source_tree=before['tree'],capture=m.plain_ref(refs['installed_baseline']),files=[m.plain_ref(r) for r in live])
        raws['old_hashes']=m.wire(before_packet);refs['old_hashes']=self.ref(head+'/old_hashes',raws['old_hashes'])
        plan=dict(**after,actual_source=before['head'],qualified_candidate_public_view=m.plain_ref(refs['qualified_view']),
                  actual_installed_before={'pins':{r['path']:r['sha256'] for r in live},'policy_preserved':{'reference':{'sha256':m.sha(m.wire(old))}}})
        rows=[]
        for name,(dest,pointer) in m.REWRITES.items():
            node=plan
            for key in pointer[:-1]:node=node.setdefault(key,{})
            node[pointer[-1]]=refs[name]['path'];node['sha256']=refs[name]['sha256']
            rows.append(dict(name=name,source=m.plain_ref(refs[name]),bytes=refs[name]['bytes'],destination_relative=dest,
                outer_plan_path_rewrites=[pointer],mode='copy_unchanged_bytes',sha256_unchanged=True))
        for name in ('qualified_view','qualified_spec','role_source_policy','import_manifest'):
            rows.append(dict(name=name,source=m.plain_ref(refs[name]),bytes=refs[name]['bytes']))
        plan_ref=self.ref(head+'/plan',m.wire(plan));refs['asset_plan_original']=plan_ref
        rows.append(dict(name='asset_plan_original',source=m.plain_ref(plan_ref),bytes=plan_ref['bytes']))
        helper=self.ref(head+'/helper',b'# never executed\n')
        safe=dict(version=2,kind='root-bootstrap-readset',project='offmenu',**after,
                  source_plan=m.plain_ref(plan_ref),helper=m.plain_ref(helper),metadata_readset=rows)
        safe_ref=self.ref(head+'/safe',m.wire(safe))
        index=dict(**after,source_root=str(self.repo),files={name:dict(path=str(self.repo/name),sha256=pins[name],bytes=len(raw),uid=os.getuid()) for name,raw in self.files.items()})
        runtime=self.ref(head+'/runtime',b'fixture runtime');runtime['uid']=0
        manifest=dict(version=2,kind='root-bootstrap-sealing',project='offmenu',baseline=before,target=after,
                      safe_manifest=safe_ref,source_plan=plan_ref,source_index=self.ref(head+'/index',m.wire(index)),
                      metadata_inputs=refs,publisher_helper=helper,runtime_files=[runtime],live_before=live)
        return manifest,live_raw,raws

    def prepare(self,manifest,live,verify_live=True):
        read=m.read_ref
        def local(ref,**kw):
            if ref['path'].endswith('/runtime'):ref=dict(ref,uid=os.getuid())
            return read(ref,**kw)
        with patch.object(m,'read_live',side_effect=(lambda ref:live[ref['path']]) if verify_live else AssertionError('reconcile cannot read live')),patch.object(m,'read_ref',side_effect=local):
            return m.preflight(manifest,verify_live=verify_live)

    def test_two_consecutive_epochs_same_code_preserves_three_ordered_grants_unknowns(self):
        targets=[]
        for step in range(2):
            if step:
                self.files['tools/delivery/worker.py']=b'import helper\nimport support\n'
                self.files['tools/delivery/support.py']=b'# another source dependency\n'
            manifest,live,raws=self.fixture();target,outputs=self.prepare(manifest,live);targets.append(target)
            self.assertEqual((target,outputs),self.prepare(manifest,{},verify_live=False))
            self.assertEqual(target,m.target_path(manifest['target']['head']))
            self.assertEqual(outputs['metadata/policy.json'],raws['policy'])
            self.assertEqual(outputs['metadata/root-role.json'],raws['root_role'])
            derived=m.obj(outputs['metadata/publisher-asset-plan.json'])
            self.assertEqual(derived['candidate_public_spec']['sha256'],m.sha(raws['qualified_spec']))
            self.assertEqual(derived['role_source_policy']['sha256'],m.sha(raws['role_source_policy']))
            self.assertEqual(len([n for n in outputs if n.startswith('candidate-source/')]),len(self.files))
            self.assertFalse(any('state_review_only' in n for n in outputs))
        self.assertNotEqual(*targets)

    def test_wrong_project_schema_and_changed_live_before_refuse(self):
        manifest,live,_=self.fixture()
        for changed in (dict(manifest,project='other'),dict(manifest,version=99)):
            with self.assertRaises(m.Refused):self.prepare(changed,live)
        changed=copy.deepcopy(live);cfg=m.obj(changed['/etc/offmenu-stokowski-current/current.json']);cfg['project_route']={'project_id':'other'}
        changed['/etc/offmenu-stokowski-current/current.json']=m.wire(cfg)
        with self.assertRaises(m.Refused):self.prepare(manifest,changed)
        with self.assertRaises(m.Refused):m.preflight(dict(manifest,live_before=[]))

    def test_grant_order_unknown_field_and_migration_refuse(self):
        manifest,live,raws=self.fixture();old=m.obj(raws['role_source_policy']);new=m.obj(raws['policy'])
        pins={k:m.sha(v) for k,v in self.files.items()};h=manifest['target']['head'];t=m.sha(raws['template'])
        for mutate in (lambda v:v['new_work']['grants'].reverse(),lambda v:v['delivery_tail'].pop('unknown'),lambda v:v.update(schema='next-schema')):
            bad=copy.deepcopy(new);mutate(bad)
            with self.assertRaises(m.Refused):m.preserve_policy(old,bad,h,pins,t)

    def test_git_dirty_blob_symlink_missing_import_and_epoch_refuse(self):
        manifest,live,_=self.fixture();index=m.obj(m.read_ref(manifest['source_index']));pins={k:v['sha256'] for k,v in index['files'].items()}
        args=(manifest['target']['head'],manifest['target']['tree'])
        missing=copy.deepcopy(index);missing['files'].pop('tools/delivery/helper.py');less=dict(pins);less.pop('tools/delivery/helper.py')
        with self.assertRaisesRegex(m.Refused,'missing_local_import'):m.source_bytes(missing,less,*args)
        with self.assertRaises(m.Refused):m.source_bytes(index,pins,'0'*40,args[1])
        p=self.repo/'tools/delivery/worker.py';p.write_bytes(b'changed')
        with self.assertRaises(m.Refused):m.source_bytes(index,pins,*args)
        p.unlink();p.symlink_to(self.repo/'tools/delivery/helper.py')
        with self.assertRaises(OSError):m.source_bytes(index,pins,*args)

    def assert_closure(self, selected, epoch):
        index=dict(**epoch,source_root=str(self.repo),files={
            name:dict(path=str(self.repo/name),sha256=m.sha(self.files[name]),
                      bytes=len(self.files[name]),uid=os.getuid()) for name in selected})
        return m.source_bytes(index,{name:ref['sha256'] for name,ref in index['files'].items()},
                              epoch['head'],epoch['tree'])

    def test_python_relative_alias_complete_and_omitted_namespace_dependency(self):
        self.files['tools/delivery/worker.py']=b'from . import helper\n'
        epoch=self.commit()
        self.assertEqual(len(self.assert_closure(self.files,epoch)),2)
        with self.assertRaises(m.Refused):self.assert_closure(['tools/delivery/worker.py'],epoch)

    def test_js_parent_relative_complete_and_omitted_dependency(self):
        self.files.update({'tools/delivery/js/main.mjs':b"import '../dep.mjs';\n",
                           'tools/delivery/dep.mjs':b'// dependency\n'})
        epoch=self.commit();selected=['tools/delivery/js/main.mjs','tools/delivery/dep.mjs']
        self.assertEqual(len(self.assert_closure(selected,epoch)),2)
        with self.assertRaises(m.Refused):self.assert_closure(selected[:1],epoch)

    def test_relative_python_packages_modules_attributes_and_parent_namespace(self):
        self.files.update({'tools/delivery/__init__.py':b'VALUE = 1\n',
                           'tools/delivery/helper.py':b'def answer(): return 42\n',
                           'tools/delivery/worker.py':b'from . import helper, VALUE\nfrom .helper import answer\n'})
        epoch=self.commit()
        self.assertEqual(len(self.assert_closure(self.files,epoch)),3)
        for omitted in ('tools/delivery/helper.py','tools/delivery/__init__.py'):
            with self.subTest(omitted=omitted),self.assertRaises(m.Refused):
                self.assert_closure([n for n in self.files if n!=omitted],epoch)
        self.files.update({'src/offmenu/delivery/worker.py':b'from .. import helper\n',
                           'src/offmenu/helper.py':b'# namespace dependency\n'})
        epoch=self.commit();selected=['src/offmenu/delivery/worker.py','src/offmenu/helper.py']
        self.assertEqual(len(self.assert_closure(selected,epoch)),2)
        with self.assertRaises(m.Refused):self.assert_closure(selected[:1],epoch)

    def test_relative_python_unresolved_and_escape_refuse(self):
        for raw in (b'from . import missing\n',b'from .missing import value\n',
                    b'from .... import helper\n'):
            with self.subTest(raw=raw):
                self.files['tools/delivery/worker.py']=raw;epoch=self.commit()
                with self.assertRaises(m.Refused):self.assert_closure(self.files,epoch)
        self.files['src/offmenu/delivery/worker.py']=b'from ... import outside\n'
        self.files['src/outside.py']=b'# outside package root\n';epoch=self.commit()
        with self.assertRaisesRegex(m.Refused,'relative_import_escape'):
            self.assert_closure(['src/offmenu/delivery/worker.py','src/outside.py'],epoch)

    def test_relative_js_multiple_parents_exports_dynamic_literal_unresolved_escape(self):
        self.files.update({'tools/delivery/js/deep/main.mjs':b"export * from '../../dep.mjs';\nimport('../../dep.mjs');\n",
                           'tools/delivery/dep.mjs':b'// dependency\n'})
        epoch=self.commit();selected=['tools/delivery/js/deep/main.mjs','tools/delivery/dep.mjs']
        self.assertEqual(len(self.assert_closure(selected,epoch)),2)
        with self.assertRaises(m.Refused):self.assert_closure(selected[:1],epoch)
        for raw in (b"import '../missing.mjs';\n",b"import '../../../../../escape.mjs';\n",
                    b"import '../%2e%2e/dep.mjs';\n"):
            with self.subTest(raw=raw):
                self.files['tools/delivery/js/deep/main.mjs']=raw;epoch=self.commit()
                with self.assertRaises(m.Refused):self.assert_closure(selected,epoch)

    def test_path_hash_alias_and_output_collisions(self):
        for p in ('../escape','a/../b','a//b','/absolute'):
            with self.assertRaises(m.Refused):m.path_parts(p,False)
        ref=self.ref('read',b'fixture')
        self.assertEqual(m.read_ref(ref),b'fixture')
        with self.assertRaises(m.Refused):m.read_ref(dict(ref,sha256='0'*64))
        alias=self.base/'alias';alias.symlink_to(ref['path'])
        with self.assertRaises(OSError):m.read_ref(dict(ref,path=str(alias)))
        with self.assertRaises(m.Refused):m.validate_output_names({'a':b'','a/b':b''})

    def test_create_only_and_exact_readonly_reconcile_partial_unknown_refuse(self):
        # UID custody is mocked ONLY here; real temp files/syscalls exercise the
        # create-only and reconcile algorithms, never /opt or an actual Root tree.
        directory=m.directory;fstat=os.fstat;stat_fn=os.stat
        def root_info(info):
            attrs={k:getattr(info,k) for k in dir(info) if k.startswith('st_')};attrs['st_uid']=0
            return types.SimpleNamespace(**attrs)
        with patch.object(m,'stage_target'),patch.object(m,'directory',side_effect=lambda value,sealed=False:directory(value)), \
             patch.object(m.os,'fchown'),patch.object(m.os,'fstat',side_effect=lambda fd:root_info(fstat(fd))), \
             patch.object(m.os,'stat',side_effect=lambda *a,**kw:root_info(stat_fn(*a,**kw))):
            target=str(self.base/'stage');outputs={'candidate-source/a.py':b'fixture','metadata/a.json':b'{}'}
            receipt=m.write_tree(target,outputs,'a'*64)
            before={str(p):p.stat().st_mtime_ns for p in Path(target).rglob('*')}
            with patch.object(m.os,'open',wraps=m.os.open) as opened:
                self.assertEqual(m.reconcile(target,outputs,'a'*64)['status'],'reconciled-existing-no-writes')
                self.assertTrue(all(not (c.args[1] & (os.O_WRONLY|os.O_RDWR|os.O_CREAT)) for c in opened.call_args_list))
            self.assertEqual(before,{str(p):p.stat().st_mtime_ns for p in Path(target).rglob('*')})
            with self.assertRaises(m.Refused):m.write_tree(target,outputs,'a'*64)
            (Path(target)/'unknown').write_bytes(b'unknown')
            with self.assertRaises(m.Refused):m.reconcile(target,outputs,'a'*64)
            partial=str(self.base/'partial');Path(partial).mkdir()
            with self.assertRaises(m.Refused):m.reconcile(partial,outputs,'a'*64)
            with self.assertRaises(m.Refused):m.write_tree(partial,outputs,'a'*64)
            self.assertTrue(Path(receipt['path']).exists())

    def test_unprivileged_cli_refuses_before_manifest_access(self):
        if os.getuid()==0:self.skipTest('requires unprivileged test actor')
        result=subprocess.run(['/usr/bin/python3','-B',str(SOURCE),'seal','--manifest','/nonexistent',
                               '--sha256','0'*64,'--bytes','0'],capture_output=True)
        self.assertEqual(result.returncode,2);self.assertEqual(result.stdout,b'')
        self.assertNotIn(b'nonexistent',result.stderr)

if __name__=='__main__':unittest.main()
