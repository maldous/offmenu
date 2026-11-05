"""Canonical V1 source-only security tests; no actual Root or runtime effects."""
import copy
import importlib.util
import json
import os
import stat
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

SOURCE=Path(__file__).resolve().parents[2]/'tools/delivery/native_adoption_sealer.py'
spec=importlib.util.spec_from_file_location('sealer',SOURCE)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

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
            self.evidence_tmp=tempfile.TemporaryDirectory(prefix='sealer-evidence-',dir='/tmp')
            self.addCleanup(self.evidence_tmp.cleanup)
            self.evidence=Path(self.evidence_tmp.name)
            self.evidence_number=0
            actual_fstat=os.fstat
            # Explicit physical-metadata model ONLY for the separate /tmp
            # evidence namespace and its ancestors. Source /home ancestry is
            # never made Root. Real no-follow opens, ACL probes, file modes,
            # nlink, config bytes, objects and Git commands remain exercised.
            self.custody_overrides={}
            def evidence_info(fd):
                info=actual_fstat(fd);path=Path(os.readlink('/proc/self/fd/'+str(fd)))
                if path==self.evidence or self.evidence in path.parents or path in self.evidence.parents:
                    attrs={k:getattr(info,k) for k in dir(info) if k.startswith('st_')}
                    attrs['st_uid']=0
                    if path==Path('/tmp'):attrs['st_mode'] &= ~0o022
                    attrs.update(self.custody_overrides.get(str(path),{}))
                    return types.SimpleNamespace(**attrs)
                return info
            self.addCleanup(patch.stopall)
            patch.object(m.os,'fstat',side_effect=evidence_info).start()

    def evidence_clone(self,source=None):
            self.evidence_number+=1;repo=self.evidence/str(self.evidence_number)
            subprocess.run(['/usr/bin/git','clone','-q','--no-hardlinks',str(source or self.repo),str(repo)],check=True)
            for path in [repo,*repo.rglob('*')]:
                path.chmod(stat.S_IMODE(path.stat().st_mode)&~0o022)
            return repo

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
            return dict(path=str(path),sha256=m.sha(raw))

    def assert_closure(self, selected, epoch):
            index=dict(**epoch,source_root=str(self.repo),files={
                name:dict(path=str(self.repo/name),sha256=m.sha(self.files[name])) for name in selected})
            return m.source_bytes(index,{name:ref['sha256'] for name,ref in index['files'].items()},
                                  epoch['head'],epoch['tree'],repository=str(self.evidence_clone()))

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

    def v1_fixture(self,*,original_identity=('native-unit','CurrentWork.gate_binding'),
                   selection_destination='configuration',
                   project_id='00000000-0000-4000-8000-000000000001',repository='fixture/control',
                   runtime_root='/var/lib/fixture',admitted_runtime=None,profile='fixture',
                   scope_file='tests/fixture.py',web_intake=True,selection_purpose='current-context-validation',original_context_source=None):
        nonce=m.sha(os.urandom(32))
        scope={'repository':repository,'projects':[{'project_id':project_id,
            'team_id':'00000000-0000-4000-8000-000000000002','roles':['native-coding-v1']}],
            'allowed_paths':['tools/delivery'],'allowed_outcomes':['observe','prepare']}
        ev=self.ref('evidence.json',m.wire({'version':1,'kind':'fixture-evidence-v1'}))
        def rec(kind,**kw):return dict(version=1,kind=kind,**kw)
        def put(name,value):return self.ref(name,m.wire(value))
        for key,name in m.FIXED_SIBLINGS.items():self.files['tools/delivery/'+name]=('# '+key+'\n').encode()
        self.files['tools/delivery/native_adoption_publisher_observer.py']=b'import native_adoption_assets\n'
        self.files['tools/delivery/native_adoption_consumer_validator.py']=b'import native_adoption_validation_settings\n'
        self.files['tools/delivery/native_adoption_sealer.py']=SOURCE.read_bytes()
        for name in ('native_harness_upgrade','contract_impact'):
            self.files['tools/delivery/'+name+'.py']=('# '+name+'\n').encode()
        if not hasattr(self,'v1_previous'):self.commit()
        before=self.epochs[-1]
        beforepins={n:m.sha(subprocess.check_output(['/usr/bin/git','-C',str(self.repo),'show',before['head']+':'+n]))
                    for n in self.run_git('ls-tree','-r','--name-only',before['head']).splitlines()}
        self.files['tools/delivery/helper.py']+=b'# next actual Git epoch\n'
        if hasattr(self,'v1_previous'):
            self.files['tools/delivery/worker.py']=b'import helper\nimport support\n'
            self.files['tools/delivery/support.py']=b'# closure grows\n'
        after=self.commit();prefix=after['head']+'/'
        observed_source=self.base/('observed-'+after['head']);observed_source.mkdir()
        for name,raw in self.files.items():
            path=observed_source/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
        repo=self.evidence_clone()
        pins={n:m.sha((repo/n).read_bytes()) for n in self.files}
        target=str(self.base/('sealed-'+after['head'][:12]))
        locations={'prepared_source_root':target+'/source','installed_source_root':'/opt/fixture/source',
            'prepared_runtime_root':target+'/runtime','installed_runtime_root':admitted_runtime or '/opt/fixture/runtime','artifact_root':target,
            'publisher_sibling_directory':target+'/publisher','consumer_sibling_directory':target+'/consumer','root_directory':target+'/root'}
        static=put(prefix+'static',rec('native-adoption-static-manifest-v1',source=after,files=pins))
        imports=put(prefix+'imports',rec('native-adoption-import-closure-v1',source=after,files=pins))
        git=put(prefix+'git',rec('native-adoption-git-evidence-v1',source=after,repository=str(repo),source_root=str(observed_source)))
        index={}
        for n,pin in pins.items():
            entry=subprocess.check_output(['/usr/bin/git','-C',str(repo),'ls-tree',after['head'],'--',n]).split()
            index[n]={'git_oid':entry[2].decode(),'sha256':pin,'mode':entry[0].decode()}
        gi=put(prefix+'git-index',rec('native-adoption-git-index-v1',source=after,repository=str(repo),files=index))
        package=rec('native-adoption-source-package-v1',source=after,files=pins,static_manifest=static,
            import_closure=imports,git_evidence=git,git_index=gi,fixed_siblings=m.FIXED_SIBLINGS,locations=locations)
        tp=put(prefix+'package',package)
        original_refs=[];source_witnesses=[]
        for purpose in ('qualification','attempt'):
            raw=(f'{{ "fixture-original" : "{purpose}", "epoch" : "{after["head"]}" }}\n').encode()
            original=self.ref(prefix+'user-original-'+purpose,raw)
            Path(original['path']).chmod(0o600)
            witness=self.evidence/('sealed-'+purpose+'-'+after['head']+'.json')
            witness.write_bytes(raw);witness.chmod(0o444)
            original_refs.append(original);source_witnesses.append(dict(path=str(witness),sha256=m.sha(raw)))
        unit={'identifier':'UNIT-1','project_id':scope['projects'][0]['project_id'],'role':'native-coding-v1',
            'version':1,'kind':'native-adoption-original-unit-v1','identityRef':put(prefix+'identity',rec('native-adoption-unit-identity-v1',category=original_identity[0],fingerprint='a'*64,evidence=ev,reader=original_identity[1])),'sourceRef':ev,'generation':None if original_identity[0]=='native-unit' else '1'*64,'original_qualification':original_refs[0],'original_attempt':original_refs[1]}
        def selected(ep,pinmap):
            return {'binding':{'issue_id':'00000000-0000-4000-8000-000000000003','project_id':unit['project_id'],
                'owner':'fixture','packet_sha256':'d'*64,'operation_id':'c'*64,'phase':'integration','unit_sha256':'a'*64},'packet':ev,
                'context':{'pending_unit_review':copy.deepcopy(original_context_source or {'source_head':ep['head'],'source_sha256':pinmap}),'unknown':[1,None]}}
        def typed(ep,pinmap,label):
            template={'schema':'native-review-template-v1','owner':'fixture','reviewer_owner':'reviewer','project_id':'derived',
                'source_head':ep['head'],'source_sha256':pinmap,'installation_sha256':'d'*64,'source_root':'derived',
                'validation_receipt_name':'validation-receipt.json','provider':'codex-chatgpt','model':'fixture','effort':'medium',
                'resources':'derived','acceptance':'derived','timeout_seconds':60,'require_stopped_child':True,
                'role':'native-review-read-only','producer':{'git_author':{'name':'Fixture','email':'fixture@example.invalid'},'source_repository':str(self.repo)}}
            tref=put(prefix+label+'-template',template)
            producer={'kind':'agent','source_path':'tools/delivery/worker.py','source_sha256':pinmap['tools/delivery/worker.py']}
            grants=[{'parent_role':'native-coding-v1','project_id':unit['project_id'],'team_id':scope['projects'][0]['team_id'],
                'producer':copy.deepcopy(producer),'scope':[scope_file],'rights':'source-only-synthetic','acceptance':['scope '+str(i)],
                **({'web_role':profile,'initial_state':{'id':'00000000-0000-4000-8000-'+str(i+10).zfill(12),
                    'name':'Todo','type':'unstarted'}} if web_intake else {})} for i in range(3)]
            policy={'schema':'offmenu-owner-policy-intake/1','owner':'fixture','source_head':ep['head'],'source_branch':'fixture',
                'coordinator_runtime':admitted_runtime or '/var/lib/fixture/current','expires_at':2000000000,
                'resource_ceiling':{'cpu_millis':1000,'memory_bytes':1024,'io_slots':1,'output_bytes':1024},
                'provider_requirements':{'requested_model':'fixture','requested_effort':'medium','route':'codex-chatgpt','session_ceiling':1,
                    'max_age_seconds':60,'checked_at_max_future_skew_seconds':1},'installation':ev,'contracts':{},
                'new_work':{'version':1,'grants':grants},'legacy_metadata':{'unknown':[1,None]},
                **({'web_intake':{'version':1,'roles':{profile:{'producer':copy.deepcopy(producer),'inert':'role'}}}} if web_intake else {}),
                'delivery_tail':{'version':1,'owner':'fixture','controller_runtime':admitted_runtime or '/var/lib/fixture/current',
                    'source_head':ep['head'],'review_template_sha256':tref['sha256'],'python_sha256':'a'*64,
                    'project_ids':[unit['project_id']],'profiles':{profile:{'allowed_paths':[scope_file]}}}}
            pref=put(prefix+label+'-policy',policy)
            record=(copy.deepcopy(m.obj(m.read_ref(oldrecord)))
                    if label=='target' and selection_purpose=='metadata-recovery' else selected(ep,pinmap))
            sref=self.ref(prefix+label+'-selected-record',(json.dumps(record,indent=3,sort_keys=False)+'\n').encode())
            cfg={'version':1,'owner':'fixture','runtime_root':runtime_root,'catalog':'/var/lib/fixture/catalog.json',
                'source_head':ep['head'],'source_sha256':pinmap,'workflow_sha256':'e'*64,'policy_sha256':'f'*64,'installation_sha256':'d'*64,
                'owner_intake_policy':dict(pref,path='/etc/fixture/policy-'+ep['head']+'.json'),
                'native_review_template':dict(tref,path='/etc/fixture/template-'+ep['head']+'.json'),
                'project_route':{'project_id':unit['project_id'],'project_slug':'fixture'},
                'catalog_versions':[]}
            if selection_destination=='configuration':
                cfg['native_harness_boundaries']={'UNIT-1':dict(sref,path=runtime_root+'/selections/UNIT-1.json')}
            return put(prefix+label+'-cfg',cfg),pref,tref,cfg,policy,template,sref
        old=copy.deepcopy(getattr(self,'v1_previous',None)) or typed(before,beforepins,'before')
        cfgref,pref,tref,cfg,policy,template,oldrecord=old
        new=typed(after,pins,'target');nc,npol,nt,ncfg,npolicy,ntemplate,newrecord=new
        beforeselection={'UNIT-1':m.obj(m.read_ref(oldrecord))}
        afterselection={'UNIT-1':m.obj(m.read_ref(newrecord))}
        observed_cfg=self.ref(prefix+'observed-cfg',b'opaque installed configuration: not a V1 declaration\n')
        state={'config_sha256':observed_cfg['sha256'],'tasks':{'UNIT-1':{'native_harness':{'selection_sha256':m.fingerprint(beforeselection['UNIT-1'])},
                'unknown':{'history':['original','unknown']}}},'original_attempts':[None,{'unknown':True}]}
        if selection_destination=='state':
            state['tasks']['UNIT-1']['native_publication']={'selection':dict(oldrecord,path=runtime_root+'/selections/UNIT-1.json')}
        afterstate=copy.deepcopy(state);afterstate['config_sha256']=nc['sha256']
        if selection_destination=='state':
            afterstate['tasks']['UNIT-1']['native_publication']['selection']=dict(newrecord,path=runtime_root+'/selections/UNIT-1.json')
        afterstate['tasks']['UNIT-1']['native_harness']['selection_sha256']=m.fingerprint(afterselection['UNIT-1'])
        sr=put(prefix+'state',state);tsr=put(prefix+'target-state',afterstate)
        declared_state=copy.deepcopy(state);declared_state['config_sha256']=cfgref['sha256']
        dsr=put(prefix+'declared-state',declared_state)
        sel=put(prefix+'selection',beforeselection);tsel=put(prefix+'target-selection',afterselection)
        consumers=[]
        for ident,role in m.SEMANTIC_ROLES:
            axes={k:{'qualified':'fixture'} for k in m.AXES};consumers.append({'id':ident,'role':role,'current':copy.deepcopy(axes),'required':copy.deepcopy(axes)})
        def selection_observation(stage):
            value=beforeselection['UNIT-1'] if stage=='baseline' else afterselection['UNIT-1']
            pending=value['context']['pending_unit_review']
            outcome='not-executed' if stage=='prepared' else 'returned'
            return {'purpose':selection_purpose,'authority':ev,'original_identity':unit['identityRef'],
                'original_source':unit['sourceRef'],'observer_source':before if stage=='baseline' else after,
                'context_source':{'head':pending['source_head'],'source_sha256':m.fingerprint(pending['source_sha256'])},
                'readers':{key:{'outcome':outcome,'reason':None} for key in ('selection','context','unit')}}
        original=selection_observation('baseline')
        stages={key:selection_observation(key) for key in ('prepared','installed')}
        consumers[5]['current']['recovery']={'selected_readback':{'UNIT-1':copy.deepcopy(original)}}
        consumers[5]['required']['recovery']={'selected_readback':{key:{'UNIT-1':copy.deepcopy(value)} for key,value in stages.items()}}
        for consumer in consumers[3:5]:
            consumer['current']['recovery']={'selected_readback':copy.deepcopy(original)}
            consumer['required']['recovery']={'selected_readback':copy.deepcopy(stages)}
        observed_at=datetime.now(timezone.utc).isoformat()
        observed= self.ref(prefix+'opaque-observed',b'opaque installed bytes: not JSON\n')
        declared_sel=self.ref(prefix+'declared-selection',(json.dumps(beforeselection,indent=2)+'\n').encode())
        payloads=dict(configuration=cfgref,policy=pref,review_template=tref,state=dsr,selection=declared_sel)
        observed_refs=dict(configuration=observed_cfg,policy=observed,review_template=observed,state=sr,selection=sel)
        factrefs={key:put(prefix+'fact-'+key,rec('native-adoption-runtime-facts-v1',
            payload_type=key.replace('_','-'),source=before,observed_at=observed_at,observed=observed_refs[key],
            authorised_payload=value,canonical_requirements=ev,authority=ev,
            observed_semantics_fingerprint='e'*64,authorised_semantics_fingerprint='f'*64))
            for key,value in payloads.items()}
        facts=rec('native-adoption-current-facts-v1',owner='fixture',observed_at=observed_at,project_scope=scope,
            source=before,**factrefs,
            original_units=[unit],semantic_consumers=consumers,authority=ev,
            proof_freshness={'max_age_seconds':300,'max_future_skew_seconds':5,'authority':ev},
            provenance={'requirements':[ev],'current_observations':list({v['path']:v for v in [*observed_refs.values(),*source_witnesses]}.values()),'construction':'direct-authoritative-v1',
                'retained_fact_fingerprint':'d'*64,'intent_nonce':nonce})
        cf=put(prefix+'current-facts',facts)
        changes=[];masked=copy.deepcopy(state)
        paths=[['config_sha256'],['tasks','UNIT-1','native_harness','selection_sha256']]
        if selection_destination=='state':paths.append(['tasks','UNIT-1','native_publication','selection'])
        for path in paths:
            changes.append({'pointer':path,'before_fingerprint':m.fingerprint(m.pointer(state,path)),
                'after_fingerprint':m.fingerprint(m.pointer(afterstate,path))})
            parent=m.pointer(masked,path[:-1]) if len(path)>1 else masked;parent[path[-1]]=None
        h=rec('native-adoption-selected-header-v1',owner='fixture',project_scope=scope,baseline=before,target=after,
            current_state=sr,current_configuration=observed_cfg,current_selection=sel,target_state=tsr,target_selection=tsel,
            selected_identifiers=['UNIT-1'],rows=[{'identifier':'UNIT-1','before_fingerprint':m.fingerprint(beforeselection['UNIT-1']),
                'after_fingerprint':m.fingerprint(afterselection['UNIT-1']),'invariant_identity':'a'*64,
                'invariant_source':unit['sourceRef']['sha256'],'invariant_generation':unit['generation']}],
            whole_before_fingerprint=m.fingerprint(state),whole_after_fingerprint=m.fingerprint(afterstate),
            unchanged_projection_fingerprint=m.fingerprint(masked),allowed_header_changes=changes,header_only=True,no_history_or_effect_changes=True,review=ev)
        hr=put(prefix+'selected-header',h);opid=m.fingerprint({'intent_nonce':nonce,'owner':'fixture','project_scope':scope,'baseline':before,'target':after})
        proposal=rec('native-adoption-target-proposal-v1',operation_id=opid,owner='fixture',project_scope=scope,
            baseline=before,target=after,current_facts=cf,configuration=nc,policy=npol,review_template=nt,publisher_patch=ev,
            selected_header=hr,target_state=tsr,target_selection=tsel,typed_changes=[],retained_grants_fingerprint='a'*64,
            retained_unknowns_fingerprint='b'*64,retained_roles_profiles_fingerprint='c'*64)
        pr=put(prefix+'proposal',proposal)
        accepted=put(prefix+'source-acceptance',rec('native-adoption-source-acceptance-v1',decision='accepted-source-only',owner='fixture',
            project_scope=scope,source=after,source_package=tp,source_manifest_sha256=static['sha256'],author_result=ev,independent_review=ev))
        impact=put(prefix+'impact',rec('consumed-contract-impact-v1',fixture='direct selected facts'))
        alignment=put(prefix+'alignment',rec('consumed-contract-alignment-v1',fixture='reviewed no effect'))
        mechanisms={k:pins['tools/delivery/'+n] for k,n in m.FIXED_SIBLINGS.items()}
        mechanisms.update(sealer=pins['tools/delivery/native_adoption_sealer.py'],upgrade=pins['tools/delivery/native_harness_upgrade.py'],contract_impact=pins['tools/delivery/contract_impact.py'])
        op=rec('native-adoption-operation-v1',operation_id=opid,owner='fixture',project_scope=scope,baseline=before,target=after,
            current_facts=cf,target_proposal=pr,source_package=tp,source_acceptance=accepted,impact=impact,alignment=alignment,
            mechanism_pins=mechanisms,artifact_namespace={'root':str(self.base),'operation_directory':'sealed-'+after['head'][:12]})
        operation_ref=put(prefix+'operation',op)
        expected={}
        for name,pin in pins.items():expected['source/'+name]={'path':str(observed_source/name),'sha256':pin}
        for key,name in m.FIXED_SIBLINGS.items():
            folder='publisher' if key in ('assets','publisher_observer') else ('root' if key=='operator' else 'consumer')
            expected[folder+'/'+name]={'path':str(observed_source/'tools/delivery'/name),'sha256':pins['tools/delivery/'+name]}
        for key in (*m.RECORD_KINDS,'impact','alignment'):expected['metadata/'+key+'.json']=op[key]
        expected['metadata/operation.json']=operation_ref
        expected['runtime/selections/UNIT-1.json']=newrecord
        rows=[]
        for dest,ref in expected.items():
            rows.append({'source':dict(ref,bytes=len(m.read_ref(ref)),uid=0 if dest.startswith(('metadata/','runtime/')) else os.getuid()),
                'destination_relative':dest,'destination_uid':0,'destination_gid':0,'destination_mode':0o444,'authority':ev})
        cr=put(prefix+'copy-readset',rec('native-adoption-copy-readset-v1',operation=operation_ref,source_namespace=str(observed_source),
            target_namespace=target,authority=ev,static_manifest=static,git_index=gi,import_closure=imports,rows=rows,
            limits={'max_files':128,'max_file_bytes':m.LIMIT,'max_total_bytes':16*m.LIMIT,'authority':ev}))
        phase_ref=put(prefix+'seal-phase',rec('native-adoption-phase-v1',operation=operation_ref,phase='seal',proofs={'copy_readset':cr}))
        self.v1_previous=new
        return operation_ref,phase_ref,op,facts,proposal

    def prepare_v1(self,op,ph):
        read=m.read_ref
        # Explicit metadata custody seam only. No actual Root approval/984 or
        # installed current state is claimed by these private fixture files.
        with patch.object(m,'read_ref',side_effect=lambda ref,**kw:read(ref)):
            return m._prepare(op,ph)

    def test_two_direct_v1_epochs_same_bytes_four_fixed_siblings_grants_and_unknowns(self):
        code=m.sha(SOURCE.read_bytes());previous=None
        for step in range(2):
            ref,ph,op,facts,proposal=self.v1_fixture();loaded,_,target,outputs=self.prepare_v1(ref,ph)
            self.assertEqual(m.sha(SOURCE.read_bytes()),code)
            self.assertEqual(outputs['metadata/operation.json'],m.read_ref(ref))
            self.assertNotIn('asset_plan',loaded)
            self.assertEqual(len(loaded),15)
            for key,name in m.FIXED_SIBLINGS.items():
                folder='publisher' if key in ('assets','publisher_observer') else ('root' if key=='operator' else 'consumer')
                self.assertEqual(outputs[folder+'/'+name],outputs['source/tools/delivery/'+name])
            if previous is not None:self.assertEqual(op['baseline'],previous['target'])
            previous=op
            self.assertEqual('source/tools/delivery/support.py' in outputs,bool(step))
            policy=m.obj(m.read_ref(proposal['policy']))
            self.assertEqual([g['acceptance'] for g in policy['new_work']['grants']],[['scope 0'],['scope 1'],['scope 2']])
            self.assertEqual(policy['legacy_metadata'],{'unknown':[1,None]})

    def test_retained_identity_names_original_qualification_record_reader(self):
        ref,ph,op,facts,proposal=self.v1_fixture(original_identity=(
            'retained-intake','stokowski_prepare.owner_policy_qualification_record'))
        loaded,_,_,outputs=self.prepare_v1(ref,ph)
        self.assertEqual(loaded['current_facts'],op['current_facts'])
        original=facts['original_units'][0]
        self.assertEqual(original['generation'],'1'*64)
        self.assertEqual(outputs['metadata/operation.json'],m.read_ref(ref))

    def test_retained_identity_refuses_old_web_attribution_and_other_readers(self):
        for reader in ('stokowski_prepare.owner_policy_web_intake',
                       'stokowski_prepare._owner_qualification_proof',
                       'CurrentWork.gate_binding'):
            with self.subTest(reader=reader):
                ref,ph,_,_,_=self.v1_fixture(original_identity=('retained-intake',reader))
                with self.assertRaisesRegex(m.Refused,'original_unit_identity'):
                    self.prepare_v1(ref,ph)

    def test_runtime_selection_raw_copy_uses_exact_closed_destination_ref(self):
        ref,ph,op,_,proposal=self.v1_fixture()
        _,_,_,outputs=self.prepare_v1(ref,ph)
        cfg=m.obj(m.read_ref(proposal['configuration']))
        raw=outputs['runtime/selections/UNIT-1.json']
        self.assertEqual(m.sha(raw),cfg['native_harness_boundaries']['UNIT-1']['sha256'])
        self.assertEqual(m.obj(raw),m.obj(m.read_ref(proposal['target_selection']))['UNIT-1'])
        self.assertNotEqual(raw,m.wire(m.obj(raw)))
        self.assertEqual(set(m.obj(m.read_ref(ph))['proofs']),{'copy_readset'})

    def test_runtime_selection_state_destination_and_no_installed_path_probe(self):
        ref,ph,_,_,proposal=self.v1_fixture(selection_destination='state')
        directory=m.directory
        def nonprivate(path,**kw):
            self.assertFalse(path=='/var' or path.startswith('/var/'),'installed destination probed')
            return directory(path,**kw)
        with patch.object(m,'directory',side_effect=nonprivate):
            outputs=self.prepare_v1(ref,ph)[3]
        state=m.obj(m.read_ref(proposal['target_state']))
        self.assertEqual(m.sha(outputs['runtime/selections/UNIT-1.json']),
            state['tasks']['UNIT-1']['native_publication']['selection']['sha256'])

    def test_runtime_selection_readset_missing_extra_duplicate_hash_and_custody_refuse(self):
        ref,ph,_,_,_=self.v1_fixture();read=m.read_ref
        cr=m.obj(read(ph))['proofs']['copy_readset'];original=m.obj(read(cr))
        def selected(v):return next(r for r in v['rows'] if r['destination_relative'].startswith('runtime/selections/'))
        changes=[lambda v:v['rows'].remove(selected(v)),
            lambda v:v['rows'].append(copy.deepcopy(selected(v))),
            lambda v:v['rows'].append(dict(copy.deepcopy(selected(v)),destination_relative='runtime/selections/OTHER.json')),
            lambda v:selected(v)['source'].update(sha256='0'*64),
            lambda v:selected(v)['source'].update(uid=1000),
            lambda v:selected(v)['source'].update(bytes=1),
            lambda v:selected(v).update(destination_relative='runtime/selections/../escape.json'),
            lambda v:selected(v).update(destination_mode=0o644),
            lambda v:selected(v).update(authority=ref)]
        for change in changes:
            value=copy.deepcopy(original);change(value)
            with self.subTest(change=change),patch.object(m,'load_root',side_effect=lambda r:value if r==cr else m.obj(read(r))), \
                 patch.object(m,'read_ref',side_effect=lambda r,**kw:read(r)):
                with self.assertRaises(m.Refused):m._prepare(ref,ph)

    def test_runtime_selection_destination_ambiguity_identity_and_body_refuse(self):
        ref,ph,op,_,proposal=self.v1_fixture();read=m.read_ref
        cr=m.obj(read(ph))['proofs']['copy_readset'];readset=m.obj(read(cr))
        load=lambda r:m.obj(read(r))
        def run():return m.runtime_selection_copies(op,proposal,readset,'runtime')
        changes=[(proposal['configuration'],lambda v:v['native_harness_boundaries'].clear()),
            (proposal['configuration'],lambda v:v['native_harness_boundaries']['UNIT-1'].update(sha256='0'*64)),
            (proposal['target_state'],lambda v:v['tasks']['UNIT-1'].update(native_publication={'selection':ref})),
            (proposal['target_state'],lambda v:v['tasks']['UNIT-1']['native_harness'].update(selection_sha256='0'*64)),
            (proposal['target_selection'],lambda v:v['UNIT-1']['binding'].update(project_id='foreign')),
            (proposal['target_selection'],lambda v:v['UNIT-1']['context'].update(unknown='not-the-raw-approved-body'))]
        for selected,change in changes:
            value=load(selected);change(value)
            with self.subTest(ref=selected),patch.object(m,'load_root',side_effect=lambda r:value if r==selected else load(r)), \
                 patch.object(m,'read_ref',side_effect=lambda r,**kw:read(r)):
                with self.assertRaises(m.Refused):run()

    def test_canonical_operation_phase_reference_and_missing_future_proof_rules(self):
        ref,ph,op,_,_=self.v1_fixture()
        self.assertEqual(set(m.phase(m.obj(m.read_ref(ph)),ref)['proofs']),{'copy_readset'})
        for changed in (dict(op,version=True),dict(op,kind='other'),dict(op,asset_plan=ref),dict(op,target=None)):
            with self.subTest(changed=changed),self.assertRaises(m.Refused):m.operation(changed)
        with self.assertRaises(m.Refused):m.phase({'version':1,'kind':'native-adoption-phase-v1',
            'operation':dict(ref,sha256='0'*64),'phase':'seal','proofs':{}},ref)
        with self.assertRaises(m.Refused):m.phase({'version':1,'kind':'native-adoption-phase-v1',
            'operation':ref,'phase':'seal','proofs':{'prepared_stage':ref}},ref)

    def test_root_custody_and_private_reference_fail_before_any_probe(self):
        if os.getuid()!=0:
            ref=self.ref('developer-input',b'{}')
            with self.assertRaises(m.Refused):m.load_root(ref)
        for p in ('/etc/offmenu-publisher/config.json','/var/lib/offmenu-publisher/a','/opt/offmenu-publisher/a','/a/../b'):
            with patch.object(m.os,'open',side_effect=AssertionError('no probe')):
                with self.assertRaises(m.Refused):m.load_root({'path':p,'sha256':'0'*64})

    def test_wrong_project_template_and_retained_authority_refuse(self):
        ref,ph,op,facts,proposal=self.v1_fixture()
        for key in ('owner','project_scope'):
            bad=copy.deepcopy(op);bad[key]='other' if key=='owner' else dict(op[key],repository='other/project')
            br=self.ref('bad-'+key,m.wire(bad));phase=self.ref('bad-phase-'+key,m.wire(dict(version=1,kind='native-adoption-phase-v1',operation=br,phase='seal',proofs={})))
            with self.assertRaises(m.Refused):self.prepare_v1(br,phase)
        template=m.obj(m.read_ref(m.obj(m.read_ref(facts['review_template']))['authorised_payload']));template['source_head']=op['target']['head']
        Path(m.obj(m.read_ref(facts['review_template']))['authorised_payload']['path']).write_bytes(m.wire(template))
        with self.assertRaises(m.Refused):self.prepare_v1(ref,ph)

    def test_pure_before_target_template_policy_grant_and_unknown_semantics(self):
        ref,ph,op,facts,proposal=self.v1_fixture()
        read=lambda r:m.obj(m.read_ref(r))
        for selected,change in [(m.obj(m.read_ref(facts['review_template']))['authorised_payload'],lambda v:v.update(source_head=op['target']['head'])),
                (m.obj(m.read_ref(facts['policy']))['authorised_payload'],lambda v:v['delivery_tail'].update(review_template_sha256='0'*64)),
                (proposal['policy'],lambda v:v['new_work']['grants'].reverse()),
                (proposal['policy'],lambda v:v['legacy_metadata'].update(unknown='changed')),
                (proposal['review_template'],lambda v:v.update(source_sha256={}))]:
            value=copy.deepcopy(read(selected));change(value)
            with patch.object(m,'load_root',side_effect=lambda r:value if r==selected else read(r)):
                with self.assertRaises(m.Refused):m.typed_inputs(op,facts,proposal)

    def test_canonical_runtime_facts_opaque_observations_and_exact_authorised_joins(self):
        ref,ph,op,facts,proposal=self.v1_fixture()
        self.prepare_v1(ref,ph)
        read=m.read_ref
        with patch.object(m,'read_ref',side_effect=lambda ref,**kw:read(ref)):
            for key,change in [('payload_type','policy'),('source',op['target']),
                    ('authority',proposal['configuration']),('canonical_requirements',proposal['configuration']),
                    ('observed',proposal['configuration']),('observed_at','2000-01-01T00:00:00+00:00'),
                    ('authorised_payload',proposal['configuration'])]:
                fact=m.obj(read(facts['configuration']));fact[key]=change
                actual=m.load_root
                with self.subTest(key=key),patch.object(m,'load_root',side_effect=lambda r:fact if r==facts['configuration'] else actual(r)):
                    with self.assertRaises(m.Refused):m.typed_inputs(op,facts,proposal)
            # A direct payload in CurrentFacts is not the canonical fact graph.
            fact=m.obj(read(facts['configuration']));direct=m.obj(read(fact['authorised_payload']))
            actual=m.load_root
            with patch.object(m,'load_root',side_effect=lambda r:direct if r==facts['configuration'] else actual(r)):
                with self.assertRaises(m.Refused):m.typed_inputs(op,facts,proposal)

    def test_actual_observed_before_refs_differ_from_authorised_declarations(self):
        ref,ph,op,facts,proposal=self.v1_fixture()
        read=lambda r:m.obj(m.read_ref(r))
        factcfg=read(facts['configuration']);factstate=read(facts['state']);factsel=read(facts['selection'])
        h=read(proposal['selected_header']);before=read(factstate['observed']);after=read(proposal['target_state'])
        self.assertNotEqual(factcfg['observed']['sha256'],factcfg['authorised_payload']['sha256'])
        self.assertNotEqual(factstate['observed']['sha256'],factstate['authorised_payload']['sha256'])
        self.assertNotEqual(factsel['observed']['sha256'],factsel['authorised_payload']['sha256'])
        self.assertEqual(before['config_sha256'],factcfg['observed']['sha256'])
        # Exact127 counterexample: pure actual whole-header control passes;
        # substituting only the declaration ref must refuse.
        m.whole_header(before,after,h,factcfg['observed'],proposal['configuration'],['UNIT-1'],{'c'*64})
        with self.assertRaisesRegex(m.Refused,'state_configuration_pin'):
            m.whole_header(before,after,h,factcfg['authorised_payload'],proposal['configuration'],['UNIT-1'],{'c'*64})
        self.prepare_v1(ref,ph)

    def test_observed_and_declaration_substitution_and_nonheader_changes_refuse(self):
        ref,ph,op,facts,proposal=self.v1_fixture()
        read=m.read_ref
        load=lambda r:m.obj(read(r))
        header=load(proposal['selected_header'])
        with patch.object(m,'read_ref',side_effect=lambda r,**kw:read(r)):
            # A declaration cannot stand in for any actual before ref, even
            # when its selection JSON has identical semantic content.
            for field,key in [('current_configuration','configuration'),('current_state','state'),('current_selection','selection')]:
                changed=copy.deepcopy(header);changed[field]=load(facts[key])['authorised_payload']
                with self.subTest(header=field),patch.object(m,'load_root',side_effect=lambda r:changed if r==proposal['selected_header'] else load(r)):
                    with self.assertRaisesRegex(m.Refused,'selected_header_scope'):m.typed_inputs(op,facts,proposal)
            fact=load(facts['configuration']);fact['authorised_payload']=fact['observed']
            with patch.object(m,'load_root',side_effect=lambda r:fact if r==facts['configuration'] else load(r)):
                with self.assertRaisesRegex(m.Refused,'invalid_json'):m.typed_inputs(op,facts,proposal)
            for key,which,change in [
                    ('state','observed',lambda v:v['original_attempts'].append({'unknown_effect':True})),
                    ('state','authorised_payload',lambda v:v['original_attempts'].append({'new_lease':'forbidden'})),
                    ('selection','observed',lambda v:v['UNIT-1']['context'].update(unknown='changed')),
                    ('selection','authorised_payload',lambda v:v['UNIT-1']['packet'].update(extra_authority=True))]:
                selected=load(facts[key])[which];value=load(selected);change(value)
                with self.subTest(payload=key,domain=which),patch.object(m,'load_root',side_effect=lambda r:value if r==selected else load(r)):
                    with self.assertRaises(m.Refused):m.typed_inputs(op,facts,proposal)

    def test_prepared_source_target_objects_and_bytes_do_not_require_repository_head(self):
        baseline=self.epochs[-1];self.files['tools/delivery/helper.py']=b'# target bytes\n';target=self.commit()
        prepared=self.base/'byte-only-prepared';prepared.mkdir()
        refs={}
        for name,raw in self.files.items():
            p=prepared/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
            refs[name]={'path':str(p),'sha256':m.sha(raw)}
        repository=self.evidence_clone()
        self.run_git('checkout','-q',baseline['head'])
        index=dict(**target,source_root=str(prepared),files=refs);pins={n:r['sha256'] for n,r in refs.items()}
        self.assertFalse((prepared/'.git').exists())
        self.assertEqual(self.run_git('rev-parse','HEAD'),baseline['head'])
        self.assertEqual(len(m.source_bytes(index,pins,target['head'],target['tree'],repository=str(repository))),2)
        with self.assertRaises(m.Refused):m.source_bytes(index,pins,target['head'],baseline['tree'],repository=str(repository))
        Path(refs['tools/delivery/helper.py']['path']).write_bytes(b'# wrong physical target bytes\n')
        with self.assertRaises(m.Refused):m.source_bytes(index,pins,target['head'],target['tree'],repository=str(repository))

    def split_source(self):
        epoch=self.epochs[-1];repo=self.evidence_clone()
        index=dict(**epoch,source_root=str(self.repo),files={
            name:dict(path=str(self.repo/name),sha256=m.sha(raw)) for name,raw in self.files.items()})
        pins={name:ref['sha256'] for name,ref in index['files'].items()}
        return index,pins,epoch,repo

    def test_explicit_split_keeps_user_observations_and_real_independent_objects(self):
        index,pins,epoch,repo=self.split_source()
        self.assertTrue(str(self.repo).startswith('/home/user/src/'))
        self.assertFalse(str(repo).startswith('/home/user/'))
        with patch.object(m,'directory',wraps=m.directory) as opened:
            outputs=m.source_bytes(index,pins,**epoch,repository=str(repo))
        self.assertEqual(len(outputs),2)
        self.assertIn(unittest.mock.call(str(self.repo)),opened.call_args_list)
        self.assertIn(unittest.mock.call(str(repo),sealed=True),opened.call_args_list)
        # Every source output still uses observed raw bytes, not an imported
        # maintained module or a Git checkout assumed to be trusted executable.
        for name,raw in self.files.items():self.assertEqual(outputs['candidate-source/'+name],raw)
        with patch.object(m,'read_ref',side_effect=AssertionError('no observed byte read')):
            self.assertEqual(m.source_bytes(index,pins,**epoch,repository=str(repo),objects_only=True),outputs)

    def test_implicit_same_or_user_ancestor_repository_refuses_before_git(self):
        index,pins,epoch,repo=self.split_source()
        for candidate in (None,str(self.repo)):
            with self.subTest(repository=candidate),patch.object(m.subprocess,'run') as run:
                with self.assertRaisesRegex(m.Refused,'explicit_independent_repository_required'):
                    m.source_bytes(index,pins,**epoch,repository=candidate)
                run.assert_not_called()
        self.custody_overrides['/tmp']={'st_uid':1000}
        for objects_only in (False,True):
            with self.subTest(objects_only=objects_only),patch.object(m.subprocess,'run') as run:
                with self.assertRaisesRegex(m.Refused,'root_directory_custody'):
                    m.source_bytes(index,pins,**epoch,repository=str(repo),objects_only=objects_only)
                run.assert_not_called()

    def test_git_metadata_redirects_custody_and_links_refuse_before_git(self):
        mutations=[
            ('commondir',lambda r:(r/'.git/commondir').write_text('/home/user/untrusted\n')),
            ('alternates',lambda r:(r/'.git/objects/info/alternates').write_text('/home/user/objects\n')),
            ('http-alternates',lambda r:(r/'.git/objects/info/http-alternates').write_text('https://invalid.example/\n')),
            ('promisor',lambda r:(r/'.git/objects/pack/fixture.promisor').write_bytes(b'')),
            ('config-include',lambda r:(r/'.git/config').write_text((r/'.git/config').read_text()+'[include]\n path = /home/user/evil\n')),
            ('config-command',lambda r:(r/'.git/config').write_text((r/'.git/config').read_text()+'[core]\n sshCommand = evil\n')),
            ('config-worktree',lambda r:(r/'.git/config').write_text((r/'.git/config').read_text()+'[core]\n worktree = /home/user/escape\n')),
            ('config-promisor',lambda r:(r/'.git/config').write_text((r/'.git/config').read_text()+'[remote "origin"]\n promisor = true\n')),
            ('config-objectformat',lambda r:(r/'.git/config').write_text((r/'.git/config').read_text()+'[extensions]\n objectFormat = sha256\n')),
            ('symlink-config',lambda r:((r/'.git/config').unlink(),(r/'.git/config').symlink_to(self.repo/'.git/config'))),
            ('symlink-objects',lambda r:((r/'.git/objects').rename(r/'.git/old-objects'),(r/'.git/objects').symlink_to(r/'.git/old-objects',target_is_directory=True))),
            ('gitfile',lambda r:((r/'.git').rename(r/'old-git'),(r/'.git').write_text('gitdir: '+str(r/'old-git')+'\n'))),
            ('hardlink-object',lambda r:os.link(next(p for p in (r/'.git/objects').rglob('*') if p.is_file()),r/'.git/hardlinked-object')),
        ]
        for name,mutate in mutations:
            with self.subTest(mutation=name):
                repo=self.evidence_clone();mutate(repo)
                with patch.object(m.subprocess,'run') as run:
                    with self.assertRaises((m.Refused,OSError)):m.git(str(repo),'rev-parse','HEAD')
                    run.assert_not_called()
        repo=self.evidence_clone()
        for path,attrs in [(repo/'.git/config',{'st_uid':1000}),
                           (repo/'.git/objects',{'st_uid':1000}),
                           (repo/'.git/config',{'st_mode':stat.S_IFREG|0o664})]:
            with self.subTest(path=path,attrs=attrs):
                self.custody_overrides[str(path)]=attrs
                with patch.object(m.subprocess,'run') as run:
                    with self.assertRaises(m.Refused):m.git(str(repo),'rev-parse','HEAD')
                    run.assert_not_called()
                self.custody_overrides.clear()
        actual=os.listxattr
        with patch.object(m.os,'listxattr',side_effect=lambda fd: ['system.posix_acl_access']
                          if Path(os.readlink('/proc/self/fd/'+str(fd)))==repo/'.git/config' else actual(fd)), \
             patch.object(m.subprocess,'run') as run:
            with self.assertRaisesRegex(m.Refused,'acl_requires_reconcile'):m.git(str(repo),'rev-parse','HEAD')
            run.assert_not_called()

    def test_missing_objects_and_raw_tree_oid_drift_fail_without_network(self):
        index,pins,epoch,repo=self.split_source()
        for head,tree in [('0'*40,epoch['tree']),(epoch['head'],'0'*40)]:
            changed=dict(index,head=head,tree=tree)
            with self.subTest(head=head,tree=tree),self.assertRaises(m.Refused):
                m.source_bytes(changed,pins,head,tree,repository=str(repo))
        blob=self.run_git('rev-parse',epoch['head']+':tools/delivery/helper.py')
        (repo/'.git/objects'/blob[:2]/blob[2:]).unlink()
        for objects_only in (False,True):
            with self.subTest(objects_only=objects_only),self.assertRaisesRegex(m.Refused,'source_git_evidence'):
                m.source_bytes(index,pins,**epoch,repository=str(repo),objects_only=objects_only)
        # Baseline lookups use the identical pre-Git custody and no-fetch helper.
        with self.assertRaises(m.Refused):m.git(str(repo),'rev-parse','0'*40+'^{tree}')
        repo=self.evidence_clone()
        with patch.object(m.subprocess,'run',wraps=subprocess.run) as run:
            m.git(str(repo),'rev-parse',epoch['head']+'^{tree}')
        invocation=run.call_args
        self.assertEqual(invocation.kwargs['env']['GIT_NO_LAZY_FETCH'],'1')
        self.assertIn('protocol.allow=never',invocation.args[0])
        self.assertNotIn('GIT_ALTERNATE_OBJECT_DIRECTORIES',invocation.kwargs['env'])
        Path(index['files']['tools/delivery/helper.py']['path']).write_bytes(b'changed observed bytes\n')
        with self.assertRaisesRegex(m.Refused,'unstable_or_changed_input'):
            m.source_bytes(index,pins,**epoch,repository=str(repo))
        with self.assertRaises(m.Refused):m.pin_map({'private/corpus.py':'0'*64})
        outside=dict(index,source_root='/opt/observed')
        with self.assertRaisesRegex(m.Refused,'source_root_scope'):
            m.source_bytes(outside,pins,**epoch,repository=str(repo),objects_only=True)

    def test_real_missing_baseline_and_target_commit_objects_fail_closed(self):
        baseline=self.epochs[-1]
        self.files['tools/delivery/helper.py']+=b'# target\n';target=self.commit()
        repo=self.evidence_clone()
        oid=baseline['head'];(repo/'.git/objects'/oid[:2]/oid[2:]).unlink()
        self.assertEqual(m.git(str(repo),'rev-parse',target['head']+'^{tree}').decode().strip(),target['tree'])
        with self.assertRaisesRegex(m.Refused,'source_git_evidence'):
            m.git(str(repo),'rev-parse',baseline['head']+'^{tree}')
        with self.assertRaisesRegex(m.Refused,'source_git_evidence'):
            m.git(str(repo),'merge-base','--is-ancestor',baseline['head'],target['head'])
        repo=self.evidence_clone();oid=target['head']
        (repo/'.git/objects'/oid[:2]/oid[2:]).unlink()
        with self.assertRaisesRegex(m.Refused,'source_git_evidence'):
            m.git(str(repo),'rev-parse',target['head']+'^{tree}')
        alias=self.evidence/'alias';alias.symlink_to(repo,target_is_directory=True)
        with patch.object(m.subprocess,'run') as run:
            with self.assertRaises(OSError):m.git(str(alias),'rev-parse','HEAD')
            run.assert_not_called()

    def test_package_repository_index_mismatch_and_objects_only_custody(self):
        ref,ph,op,_,_=self.v1_fixture();read=m.read_ref
        package=m.obj(read(op['source_package']));evidence=m.obj(read(package['git_evidence']))
        index=m.obj(read(package['git_index']));index['repository']=str(self.repo)
        with patch.object(m,'read_ref',side_effect=lambda r,**kw:read(r)), \
             patch.object(m,'load_root',side_effect=lambda r:index if r==package['git_index'] else m.obj(read(r))):
            with self.assertRaisesRegex(m.Refused,'source_package_git_index'):
                m.package_sources(package,op['target'],'fixture/control')
        self.custody_overrides[str(Path(evidence['repository'])/'.git/objects')]={'st_uid':1000}
        with patch.object(m,'read_ref',side_effect=lambda r,**kw:read(r)), \
             patch.object(m.subprocess,'run') as run:
            with self.assertRaisesRegex(m.Refused,'root_git_file_custody'):
                m.package_sources(package,op['target'],'fixture/control',objects_only=True)
            run.assert_not_called()

    def test_metadata_recovery_preserves_full_original_context_across_observer_epoch(self):
        # Explicit synthetic original5b8/44-pin context DATA, not an actual
        # runtime observation/SDK provenance proof. The observer advances;
        # no original source/body/unknown field or Ref is rewritten.
        original={'source_head':'5b8ca36e3a212d60db7b74bb8ccb37e3993bb01e',
                  'source_sha256':{'tools/delivery/original_'+str(i)+'.py':m.sha(str(i).encode()) for i in range(44)},
                  'original_unknown':{'lease':'unknown-no-replay','history':[None,{'outcome':'unknown'}]}}
        ref,ph,op,current,proposal=self.v1_fixture(selection_purpose='metadata-recovery',original_context_source=original)
        read=m.read_ref;load=lambda r:m.obj(read(r))
        header=load(proposal['selected_header']);before=load(header['current_selection']);after=load(proposal['target_selection'])
        self.assertEqual(before,after)
        self.assertEqual(after['UNIT-1']['context']['pending_unit_review'],original)
        self.assertNotEqual(load(proposal['configuration'])['source_head'],original['source_head'])
        facts=copy.deepcopy(current)
        installed=facts['semantic_consumers'][5]['required']['recovery']['selected_readback']['installed']['UNIT-1']
        installed['readers']['context']={'outcome':'held','reason':'original-context-held'}
        for consumer in facts['semantic_consumers'][3:5]:
            consumer['required']['recovery']['selected_readback']['installed']=copy.deepcopy(installed)
        with patch.object(m,'read_ref',side_effect=lambda r,**kw:read(r)):
            m.typed_inputs(op,facts,proposal)
            self.assertEqual(m.selection_purposes(facts,['UNIT-1']),{'UNIT-1':'metadata-recovery'})
        self.assertEqual(load(header['current_selection']),before)
        self.assertEqual(facts['semantic_consumers'][5]['required']['recovery']['selected_readback']['prepared']['UNIT-1']['readers']['context']['outcome'],'not-executed')
        self.assertEqual(facts['semantic_consumers'][5]['current']['recovery']['selected_readback']['UNIT-1']['readers']['context']['outcome'],'returned')
        # Whole regular synthetic source/readset flow also accepts unchanged
        # recovery without changing create-only copy/receipt requirements.
        self.prepare_v1(ref,ph)

    def test_selection_purpose_missing_scope_stage_and_boundary_disagreement_refuse(self):
        _,_,_,current,_=self.v1_fixture(selection_purpose='metadata-recovery')
        changes=[
            lambda c:c['semantic_consumers'][5]['current']['recovery'].pop('selected_readback'),
            lambda c:c['semantic_consumers'][5]['required']['recovery']['selected_readback'].pop('prepared'),
            lambda c:c['semantic_consumers'][5]['required']['recovery']['selected_readback']['installed'].update(extra={}),
            lambda c:c['semantic_consumers'][5]['required']['recovery']['selected_readback']['prepared']['UNIT-1'].pop('purpose'),
            lambda c:c['semantic_consumers'][5]['required']['recovery']['selected_readback']['prepared']['UNIT-1'].update(purpose='unapproved'),
            lambda c:c['semantic_consumers'][5]['required']['recovery']['selected_readback']['installed']['UNIT-1'].update(purpose='current-context-validation'),
            lambda c:c['semantic_consumers'][3]['current']['recovery']['selected_readback'].update(purpose='current-context-validation'),
            lambda c:c['semantic_consumers'][4]['required']['recovery']['selected_readback']['prepared']['readers']['unit'].update(outcome='held',reason='unpaired'),
        ]
        for change in changes:
            changed=copy.deepcopy(current);change(changed)
            with self.subTest(change=change),self.assertRaises(m.Refused):m.selection_purposes(changed,['UNIT-1'])
        # Purposes belong to each selected identifier, not an implicit global
        # switch. An unrelated selection cannot supply another one's intent.
        with self.assertRaises(m.Refused):m.selection_purposes(current,['different-unit'])

    def test_recovery_and_current_context_preserve_all_nonapproved_selection_fields(self):
        for purpose in ('metadata-recovery','current-context-validation'):
            if hasattr(self,'v1_previous'):
                del self.v1_previous
                self.files['tools/delivery/worker.py']+=b'# independent purpose fixture\n'
            ref,ph,op,current,proposal=self.v1_fixture(selection_purpose=purpose)
            read=m.read_ref;load=lambda r:m.obj(read(r))
            header=load(proposal['selected_header']);original=load(proposal['target_selection'])
            with patch.object(m,'read_ref',side_effect=lambda r,**kw:read(r)):
                m.typed_inputs(op,current,proposal)
            mutations=[
                lambda v:v['context']['pending_unit_review'].update(source_head='0'*40),
                lambda v:v['context']['pending_unit_review']['source_sha256'].update(extra='0'*64),
                lambda v:v['context']['unknown'].append('new-effect'),
                lambda v:v['packet'].update(sha256='0'*64),
                lambda v:v['binding'].update(unit_sha256='0'*64),
            ]
            for change in mutations:
                changed=copy.deepcopy(original);change(changed['UNIT-1'])
                changed_header=copy.deepcopy(header)
                changed_header['rows'][0]['after_fingerprint']=m.fingerprint(changed['UNIT-1'])
                with self.subTest(purpose=purpose,change=change), \
                     patch.object(m,'read_ref',side_effect=lambda r,**kw:read(r)), \
                     patch.object(m,'load_root',side_effect=lambda r:changed if r==proposal['target_selection'] else changed_header if r==proposal['selected_header'] else load(r)):
                    with self.assertRaisesRegex(m.Refused,'selection_nonheader_changed'):
                        m.typed_inputs(op,current,proposal)
            # Reviewed declaration drift cannot be hidden by preserving only
            # the observed body or weakening its original source association.
            fact=load(current['selection']);declared=load(fact['authorised_payload'])
            declared['UNIT-1']['context']['pending_unit_review']['source_head']='0'*40
            with patch.object(m,'read_ref',side_effect=lambda r,**kw:read(r)), \
                 patch.object(m,'load_root',side_effect=lambda r:declared if r==fact['authorised_payload'] else load(r)):
                with self.assertRaises(m.Refused):m.typed_inputs(op,current,proposal)

    def test_original_refs_are_preserved_and_only_sealed_byte_witnesses_are_opened(self):
        ref,ph,op,current,proposal=self.v1_fixture(selection_purpose='metadata-recovery')
        unit=current['original_units'][0];before=copy.deepcopy(unit)
        originals=[unit['original_qualification'],unit['original_attempt']]
        witnesses=[next(r for r in current['provenance']['current_observations'] if r['sha256']==original['sha256'])
                   for original in originals]
        read=m.read_ref;calls=[]
        def bounded(r,**kw):
            self.assertNotIn(r['path'],[v['path'] for v in originals])
            calls.append((copy.deepcopy(r),dict(kw)))
            # Other fixture approvals retain their explicit existing metadata
            # seam. The new witness boundary uses real no-follow/0444/ACL/hash
            # checks and only the narrowly modeled evidence UID namespace.
            return read(r,**kw) if r in witnesses else read(r)
        with patch.object(m,'read_ref',side_effect=bounded),patch.object(m.os,'open',wraps=m.os.open) as opened:
            m.typed_inputs(op,current,proposal)
            for original,witness in zip(originals,witnesses):
                self.assertEqual(m.original_metadata_witness(current,original),Path(witness['path']).read_bytes())
        self.assertEqual(unit,before)
        for original,witness in zip(originals,witnesses):
            self.assertEqual(stat.S_IMODE(Path(original['path']).stat().st_mode),0o600)
            self.assertEqual(Path(original['path']).read_bytes(),Path(witness['path']).read_bytes())
            self.assertIn((witness,{'sealed':True}),calls)
            self.assertFalse(any(c.args[0] in (original['path'],Path(original['path']).name) for c in opened.call_args_list))
        # Root sourceRef/identity.evidence still use strict direct reads; they
        # cannot borrow the new original-qualification/attempt witness path.
        for strict in (unit['sourceRef'],m.obj(read(unit['identityRef']))['evidence']):
            def preserve_strict(r,**kw):
                return read(r,**kw) if r==strict or r in witnesses else read(r)
            with patch.object(m,'read_ref',side_effect=preserve_strict):
                with self.assertRaisesRegex(m.Refused,'root_directory_custody'):
                    m.typed_inputs(op,current,proposal)

    def test_original_metadata_witness_missing_ambiguous_wrong_hash_and_private_ref_refuse(self):
        _,_,_,current,_=self.v1_fixture()
        original=current['original_units'][0]['original_qualification']
        witness=next(r for r in current['provenance']['current_observations'] if r['sha256']==original['sha256'])
        cases=[]
        missing=copy.deepcopy(current);missing['provenance']['current_observations'].remove(witness)
        cases.append((missing,original,'original_metadata_unique_witness'))
        ambiguous=copy.deepcopy(current);ambiguous['provenance']['current_observations'].append(copy.deepcopy(witness))
        cases.append((ambiguous,original,'original_metadata_unique_witness'))
        cases.append((current,dict(original,sha256='0'*64),'original_metadata_unique_witness'))
        cases.append((current,dict(original,path='/etc/private-original.json'),'private_metadata_forbidden'))
        private=copy.deepcopy(current)
        for r in private['provenance']['current_observations']:
            if r==witness:r['path']='/opt/offmenu-publisher/private-witness.json'
        cases.append((private,original,'private_metadata_forbidden'))
        same=copy.deepcopy(current)
        for r in same['provenance']['current_observations']:
            if r==witness:r['path']=original['path']
        cases.append((same,original,'original_metadata_separate_witness'))
        for facts,ref,reason in cases:
            with self.subTest(reason=reason),patch.object(m,'read_ref') as read:
                with self.assertRaisesRegex(m.Refused,reason):m.original_metadata_witness(facts,ref)
                read.assert_not_called()
        path=Path(witness['path']);raw=path.read_bytes()
        path.chmod(0o644);path.write_bytes(raw+b' ');path.chmod(0o444)
        with self.assertRaisesRegex(m.Refused,'unstable_or_changed_input'):
            m.original_metadata_witness(current,original)
        path.chmod(0o644);path.write_bytes(raw);path.chmod(0o444)
        # Physical Root witness custody is required even with the right SHA.
        self.custody_overrides[str(path)]={'st_uid':1000}
        with self.assertRaisesRegex(m.Refused,'root_approval_custody'):
            m.original_metadata_witness(current,original)

    def test_create_only_v1_completed_reconcile_is_readonly_partial_unknown_no_replay(self):
        ref,ph,op,_,_=self.v1_fixture();_,_,target,outputs=self.prepare_v1(ref,ph)
        directory=m.directory;fstat=os.fstat;stat_fn=os.stat;read=m.read_ref
        def root_info(info):
            attrs={k:getattr(info,k) for k in dir(info) if k.startswith('st_')};attrs['st_uid']=0
            return types.SimpleNamespace(**attrs)
        # Real scratch file/syscalls, explicit UID/custody seam only; no /opt,
        # actual Root metadata, service, publisher or actor admission is tested.
        with patch.object(m,'directory',side_effect=lambda value,sealed=False:directory(value)), \
             patch.object(m.os,'fchown'),patch.object(m.os,'fstat',side_effect=lambda fd:root_info(fstat(fd))), \
             patch.object(m.os,'stat',side_effect=lambda *a,**kw:root_info(stat_fn(*a,**kw))), \
             patch.object(m,'read_ref',side_effect=lambda ref,**kw:read(ref)):
            sealed=m.write_tree(target,outputs,ref,ph)
            before={str(p):p.stat().st_mtime_ns for p in Path(target).rglob('*')}
            with patch.object(m.os,'open',wraps=m.os.open) as opened:
                self.assertEqual(m.reconcile_tree(target,outputs,ref)['status'],'reconciled-existing-no-writes')
                self.assertTrue(all(not (c.args[1] & (os.O_WRONLY|os.O_RDWR|os.O_CREAT)) for c in opened.call_args_list))
            self.assertEqual(before,{str(p):p.stat().st_mtime_ns for p in Path(target).rglob('*')})
            self.assertTrue(Path(sealed['path']).is_file())
            with self.assertRaises(m.Refused):m.write_tree(target,outputs,ref,ph)
            (Path(target)/'unknown').write_bytes(b'unknown')
            with self.assertRaises(m.Refused):m.reconcile_tree(target,outputs,ref)
            partial=str(self.base/'partial');Path(partial).mkdir()
            with self.assertRaises(m.Refused):m.reconcile_tree(partial,outputs,ref)
            with self.assertRaises(m.Refused):m.write_tree(partial,outputs,ref,ph)

    def test_actual_unprivileged_v1_cli_refuses_before_metadata_access(self):
        if os.getuid()!=0:
            value=json.dumps({'path':'/nonexistent','sha256':'0'*64})
            result=subprocess.run([sys.executable,'-I','-S','-B',str(SOURCE),'--operation-ref',value,'--phase-ref',value],capture_output=True)
            self.assertEqual(result.returncode,2);self.assertEqual(result.stdout,b'')
            self.assertNotIn(b'nonexistent',result.stderr)

    def test_whole_state_unknown_effect_and_unselected_header_changes_refuse(self):
        ref,ph,op,facts,proposal=self.v1_fixture()
        load=lambda r:m.obj(m.read_ref(r))
        after=load(proposal['target_state']);after['original_attempts'].append({'effect':'unknown-not-replayable'})
        with patch.object(m,'load_root',side_effect=lambda r:after if r==proposal['target_state'] else load(r)):
            with self.assertRaises(m.Refused):m.typed_inputs(op,facts,proposal)
        h=load(proposal['selected_header']);h['selected_identifiers']=['OTHER-UNIT']
        with patch.object(m,'load_root',side_effect=lambda r:h if r==proposal['selected_header'] else load(r)):
            with self.assertRaises(m.Refused):m.typed_inputs(op,facts,proposal)

    def test_explicit_readset_limits_custody_and_destination_are_enforced(self):
        ref,ph,*_=self.v1_fixture();p=m.obj(m.read_ref(ph));cr=p['proofs']['copy_readset']
        original=m.obj(m.read_ref(cr));read=m.read_ref
        changes=[lambda v:v['limits'].update(max_files=1),
                 lambda v:v['limits'].update(max_total_bytes=1),
                 lambda v:v['rows'][0].update(destination_mode=0o666),
                 lambda v:v['rows'][0].update(destination_relative='../escape'),
                 lambda v:v['rows'].pop()]
        for change in changes:
            value=copy.deepcopy(original);change(value)
            with patch.object(m,'load_root',side_effect=lambda r:value if r==cr else m.obj(read(r))), \
                 patch.object(m,'read_ref',side_effect=lambda r,**kw:read(r)):
                with self.assertRaises(m.Refused):m._prepare(ref,ph)

    def test_actual_git_source_index_and_changed_selected_blob_refuse(self):
        ref,ph,op,*_=self.v1_fixture();package=m.obj(m.read_ref(op['source_package']))
        index=m.obj(m.read_ref(package['git_index']));first=next(iter(index['files']));index['files'][first]['git_oid']='0'*40
        read=m.read_ref
        with patch.object(m,'load_root',side_effect=lambda r:index if r==package['git_index'] else m.obj(read(r))), \
             patch.object(m,'read_ref',side_effect=lambda r,**kw:read(r)):
            with self.assertRaises(m.Refused):m._prepare(ref,ph)
        evidence=m.obj(read(package['git_evidence']));p=Path(evidence['source_root'])/'tools/delivery/helper.py';p.write_bytes(b'not pinned Git bytes')
        with self.assertRaises(m.Refused):self.prepare_v1(ref,ph)

    def test_readonly_reconcile_uses_original_git_objects_without_origin_copy_replay(self):
        ref,ph,op,*_=self.v1_fixture();_,_,target,outputs=self.prepare_v1(ref,ph)
        package=m.obj(m.read_ref(op['source_package']));evidence=m.obj(m.read_ref(package['git_evidence']))
        (Path(evidence['source_root'])/'tools/delivery/helper.py').write_bytes(b'origin changed after complete sealing')
        p=m.obj(m.read_ref(ph));p['phase']='reconcile'
        rph=self.ref('readonly-phase',m.wire(p))
        self.assertEqual(self.prepare_v1(ref,rph)[3],outputs)
        with self.assertRaises(m.Refused):self.prepare_v1(ref,ph)

if __name__=='__main__':unittest.main()
