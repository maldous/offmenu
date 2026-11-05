"""Direct V1 synthetic data/real scratch bytes; Root custody explicitly mocked."""
import copy
from contextlib import contextmanager
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import types
import unittest
from unittest.mock import patch

import test_native_adoption_sealer as fixtures

SOURCE=Path(__file__).resolve().parents[2]/'tools/delivery/native_adoption_assets.py'
spec=importlib.util.spec_from_file_location('canonical_assets',SOURCE)
a=importlib.util.module_from_spec(spec);spec.loader.exec_module(a)


class AssetsTests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixtures.SealerTests();self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        original_files=self.fixture.files
        class Files(dict):
            def __setitem__(self,name,raw):
                if name=='tools/delivery/native_adoption_assets.py':raw=SOURCE.read_bytes()
                super().__setitem__(name,raw)
        self.fixture.files=Files(original_files)
        original_ref=self.fixture.ref
        def ref(name,raw):
            try:value=json.loads(raw)
            except (ValueError,UnicodeError):value=None
            if isinstance(value,dict) and value.get('kind')=='native-adoption-source-package-v1':
                raw=fixtures.m.wire(value)
            if isinstance(value,dict) and value.get('kind')=='native-adoption-target-proposal-v1':
                pkg=self.read(self.package_ref)
                cfg=self.read(value['configuration']);policy=self.read(value['policy'])
                native=dict(version=1,kind='native-source-publication-policy-v1',owner='fixture',
                    project_ids=policy['delivery_tail']['project_ids'],controller_runtime=pkg['locations']['installed_runtime_root'],
                    source_head=value['target']['head'],source_sha256=cfg['source_sha256'],owner_python_sha256='a'*64,
                    profiles=policy['delivery_tail']['profiles'],automatic_integration_enabled=True,
                    **{k:policy[k] for k in ('project_source','javascript_validation','web_intake') if k in policy})
                platform=dict(version=1,kind='native-publisher-platform-config-v1',appId=5554359,installationId=177187048,repositoryId=1416253963,
                    publisherUid=984,publisherGid=976,logicalOwner='fixture',sourceHead=value['target']['head'],
                    codePins=pkg['files'],pythonSha256='b'*64,native_policy=native)
                value['publisher_patch']=original_ref(name+'-platform',fixtures.m.wire(platform));raw=fixtures.m.wire(value)
            result=original_ref(name,raw)
            if isinstance(value,dict) and value.get('kind')=='native-adoption-source-package-v1':self.package_ref=result
            return result
        self.fixture.ref=ref
        self.runtime_parent='/home/user/src/offmenu/.delivery/stokowski'
        self.actual_runtime=self.runtime_parent+'/synthetic-assets-runtime'
        self.operation_ref,self.seal_phase_ref,self.op,self.facts,self.proposal=self.fixture.v1_fixture(
            project_id='ffb6c7d9-4eff-46eb-a805-99f0cc2edfa0',repository='maldous/offmenu',
            runtime_root=self.runtime_parent,admitted_runtime=self.actual_runtime,profile='delivery-unit-focused',
            scope_file='tests/delivery/assets-fixture.py',web_intake=False)
        self.package=self.read(self.op['source_package'])
        self.proposal=self.read(self.op['target_proposal'])
        self.phase=self.read(self.seal_phase_ref);self.phase['phase']='prepare'
        self.prepare_phase_ref=original_ref('prepare-phase',fixtures.m.wire(self.phase))
        self.observed={str(p):p.read_bytes() for p in self.fixture.base.rglob('*') if p.is_file() and '.git' not in p.parts}
        observed_cfg=self.read(self.facts['configuration'])['observed']
        self.binding=dict(schema='protected-current-owner-v1',runtime=self.actual_runtime,
            config_sha256=observed_cfg['sha256'],catalog_sha256='c'*64,source_root='/opt/fixture/source',python_sha256='a'*64)

    def read(self,ref):return fixtures.m.obj(fixtures.m.read_ref(ref))
    def propose(self,**changes):
        return a.propose(changes.get('current_facts',self.facts),changes.get('target_proposal',self.proposal),
                         changes.get('source_package',self.package),observed=changes.get('observed',self.observed))
    def root_info(self,info):
        attrs={k:getattr(info,k) for k in dir(info) if k.startswith('st_')};attrs.update(st_uid=0,st_gid=0)
        return types.SimpleNamespace(**attrs)
    def sealed(self):
        _,_,target,outputs=self.fixture.prepare_v1(self.operation_ref,self.seal_phase_ref)
        directory=fixtures.m.directory;fstat=os.fstat;stat_fn=os.stat
        with patch.object(fixtures.m,'directory',side_effect=lambda path,sealed=False:directory(path)), \
             patch.object(fixtures.m.os,'fchown'),patch.object(fixtures.m.os,'fstat',side_effect=lambda fd:self.root_info(fstat(fd))), \
             patch.object(fixtures.m.os,'stat',side_effect=lambda *args,**kw:self.root_info(stat_fn(*args,**kw))):
            fixtures.m.write_tree(target,outputs,self.operation_ref,self.seal_phase_ref)
        return Path(target)
    def destination_metadata(self,path):
        if path.startswith(self.runtime_parent+'/'):return dict(uid=1000,gid=1000,mode=0o600)
        if '/policy-' in path or '/template-' in path:return dict(uid=0,gid=1000,mode=0o440)
        return dict(uid=0,gid=0,mode=0o444)
    def prepare(self):
        read=fixtures.m.read_ref;fstat=os.fstat;stat_fn=os.stat;directory=a._directory;scandir=os.scandir
        def raw(path,expected=None,*,fixed_binding=False):
            if fixed_binding:
                self.assertEqual(path,a.CURRENT_BINDING);return fixtures.m.wire(self.binding)
            ref=dict(path=path,sha256=expected or fixtures.m.sha(Path(path).read_bytes()))
            return read(ref)
        @contextmanager
        def entries(fd):
            with scandir(fd) as stream:
                yield [types.SimpleNamespace(name=e.name,stat=lambda follow_symlinks=False,e=e:self.root_info(e.stat(follow_symlinks=follow_symlinks))) for e in stream]
        # Explicit Root custody/identity and installed destination metadata seams.
        # All raw SHA/JSON/closed graph/receipt/byte checks remain actual.
        with patch.object(a,'_root_bytes',side_effect=raw), \
             patch.object(a,'_directory',side_effect=lambda path,root_custody:directory(path,root_custody=False)), \
             patch.object(a.os,'scandir',side_effect=entries), \
             patch.object(a,'_destination_metadata',side_effect=self.destination_metadata), \
             patch.object(a.os,'fstat',side_effect=lambda fd:self.root_info(fstat(fd))), \
             patch.object(a.os,'stat',side_effect=lambda *args,**kw:self.root_info(stat_fn(*args,**kw))):
            return a.prepare(self.operation_ref,self.prepare_phase_ref)

    def test_propose_is_pure_detached_and_keeps_exact_proposal_refs(self):
        original=copy.deepcopy(self.proposal)
        with patch.object(a.os,'open',side_effect=AssertionError('I/O in pure propose')):
            result=self.propose()
        self.assertEqual(result,original);self.assertIsNot(result,self.proposal)
        result['typed_changes'].append({'local':'copy-only'});self.assertEqual(self.proposal,original)

    def test_propose_keeps_observed_before_distinct_and_unknown_history(self):
        self.assertNotEqual(self.read(self.facts['configuration'])['observed'],self.read(self.facts['configuration'])['authorised_payload'])
        self.assertEqual(self.propose(),self.proposal)
        state=self.read(self.proposal['target_state']);state['original_attempts'].append({'unknown_effect':True})
        observed=dict(self.observed);observed[self.proposal['target_state']['path']]=fixtures.m.wire(state)
        with self.assertRaises(a.Refused):self.propose(observed=observed)

    def test_wrong_purpose_project_epoch_and_private_refs_refuse(self):
        for change in ({'kind':'native-adoption-source-package-v1'},{'owner':'foreign'},{'baseline':self.op['target']}):
            with self.subTest(change=change),self.assertRaises(a.Refused):self.propose(target_proposal=self.proposal|change)
        current=copy.deepcopy(self.facts);current['configuration']={'path':'/etc/offmenu-publisher/config.json','sha256':'a'*64}
        with patch.object(a.os,'open',side_effect=AssertionError('private probe')):
            with self.assertRaises(a.Refused):self.propose(current_facts=current)

    def test_invalid_raw_bytes_depth_nonfinite_and_limits_refuse(self):
        for raw in (b'{"version":1,"version":1}',b'{"value":NaN}',b'['*70+b'0'+b']'*70):
            with self.subTest(raw=raw[:30]),self.assertRaises(a.Refused):a.obj(raw)
        with self.assertRaises(a.Refused):self.propose(observed={**self.observed,'/metadata/too-large':b'x'*(a.LIMIT+1)})
        package=copy.deepcopy(self.package);package['files']['tools/delivery/other.py']='0'*64
        with self.assertRaises(a.Refused):self.propose(source_package=package)

    def test_fresh_byte_pinned_target_history_changes_refuse_semantically(self):
        observed=dict(self.observed);proposal=copy.deepcopy(self.proposal)
        def mint(label,value):
            raw=fixtures.m.wire(value);path=str(self.fixture.base/('bad-proposal-'+label))
            observed[path]=raw;return dict(path=path,sha256=fixtures.m.sha(raw))
        state=self.read(proposal['target_state']);state['original_attempts'].append({'unknown_effect':True})
        proposal['target_state']=mint('state',state)
        header=self.read(proposal['selected_header']);header['target_state']=proposal['target_state']
        header['whole_after_fingerprint']=fixtures.m.fingerprint(state)
        proposal['selected_header']=mint('header',header)
        with self.assertRaisesRegex(a.Refused,'history_effect_unknown_state_changed'):
            self.propose(target_proposal=proposal,observed=observed)

    def test_fresh_platform_purpose_actor_source_scope_and_permission_refuse(self):
        original=self.read(self.proposal['publisher_patch'])
        changes=[lambda v:v.update(kind='native-publisher-unit-config-v1'),lambda v:v.update(appId=True),
            lambda v:v.update(publisherUid=1000),lambda v:v.update(sourceHead=self.op['baseline']['head']),
            lambda v:v['native_policy'].update(automatic_integration_enabled=False),
            lambda v:v['native_policy'].update(project_ids=['foreign']),
            lambda v:v['native_policy'].update(unreviewed_permission=True)]
        for index,change in enumerate(changes):
            value=copy.deepcopy(original);change(value);raw=fixtures.m.wire(value)
            path=str(self.fixture.base/('bad-platform-'+str(index)));ref=dict(path=path,sha256=fixtures.m.sha(raw))
            proposal=copy.deepcopy(self.proposal);proposal['publisher_patch']=ref
            with self.subTest(change=index),self.assertRaises(a.Refused):
                self.propose(target_proposal=proposal,observed={**self.observed,path:raw})

    def test_actual_unprivileged_metadata_custody_refusal_and_private_zero_probe(self):
        with self.assertRaises(a.Refused):a.prepare(self.operation_ref,self.prepare_phase_ref)
        with patch.object(a.os,'open',side_effect=AssertionError('private probe')):
            for path in ('/etc/offmenu-publisher/config.json','/var/lib/offmenu-publisher/state.json','/proc/self/environ'):
                with self.subTest(path=path),self.assertRaises(a.Refused):a._root_bytes(path,'a'*64)
                with self.subTest(destination=path),self.assertRaises(a.Refused):a._destination_metadata(path)
            with self.assertRaises(a.Refused):a._root_bytes('/etc/other',fixed_binding=True)

    def test_propose_requires_actual_individual_raw_bytes_not_reserialization(self):
        cfg=self.read(self.proposal['configuration']);pin=cfg['native_harness_boundaries']['UNIT-1']['sha256']
        observed={path:raw for path,raw in self.observed.items() if fixtures.m.sha(raw)!=pin}
        with self.assertRaisesRegex(a.Refused,'individual_selection_raw_bytes_required'):self.propose(observed=observed)
        body=self.read(self.proposal['target_selection'])['UNIT-1'];canonical=fixtures.m.wire(body)
        self.assertNotEqual(fixtures.m.sha(canonical),pin)
        observed[str(self.fixture.base/'canonical-guess')]=canonical
        with self.assertRaisesRegex(a.Refused,'individual_selection_raw_bytes_required'):self.propose(observed=observed)

    def test_current_typed_payload_shapes_keep_actual_fractional_io_and_python_domains(self):
        reader=a.Reader(self.observed,self.package);op,values=a.validate_facts(reader,self.facts,self.proposal,self.package)
        for io in (0.125,0.25,1):
            changed=copy.deepcopy(values)
            for cfg,policy,template in changed.values():policy['resource_ceiling']['io_slots']=io
            a.runtime_shapes(changed,op)
        for io in (True,0,0.2):
            changed=copy.deepcopy(values);changed['target'][1]['resource_ceiling']['io_slots']=io
            with self.subTest(io=io),self.assertRaises(a.Refused):a.runtime_shapes(changed,op)
        for extra in ({'web_role':'delivery-unit-focused'}, {'initial_state':{'id':'00000000-0000-4000-8000-000000000004','name':'Todo','type':'unstarted'}}):
            changed=copy.deepcopy(values);changed['target'][1]['new_work']['grants'][0].update(extra)
            with self.subTest(extra=extra),self.assertRaisesRegex(a.Refused,'grant_web_role_state_pair'):a.runtime_shapes(changed,op)
        value=self.read(self.proposal['publisher_patch']);self.assertNotEqual(value['pythonSha256'],value['native_policy']['owner_python_sha256'])
        value['native_policy']['owner_python_sha256']=value['pythonSha256'];raw=fixtures.m.wire(value)
        path=str(self.fixture.base/'wrong-owner-python');proposal=copy.deepcopy(self.proposal)
        proposal['publisher_patch']=dict(path=path,sha256=fixtures.m.sha(raw))
        with self.assertRaisesRegex(a.Refused,'platform_current_policy_binding'):
            self.propose(target_proposal=proposal,observed={**self.observed,path:raw})

    def test_prepare_requires_actual_actor_before_metadata(self):
        with patch.object(a.os,'geteuid',return_value=0),patch.object(a.os,'open',side_effect=AssertionError('metadata before actor')):
            with self.assertRaises(a.Refused):a.prepare(self.operation_ref,self.prepare_phase_ref)

    def test_prepare_reads_exact_sealed_tree_and_preserves_destination_modes(self):
        target=self.sealed();before={str(p):p.stat().st_mtime_ns for p in self.fixture.base.rglob('*') if p.is_file()}
        result=self.prepare()
        self.assertEqual(set(result),set('version kind operation phase source_package target_proposal current_facts source authority copy_readset seal_receipt current_binding runtime before files publisher_configuration'.split()))
        self.assertEqual(result['operation'],self.operation_ref);self.assertEqual(result['phase'],self.prepare_phase_ref)
        self.assertEqual(result['runtime'],self.binding['runtime'])
        files={r['purpose']:r for r in result['files']}
        self.assertEqual(len(result['files']),5)
        self.assertEqual(files['configuration']['destination']['path'],a.CURRENT_CONFIGURATION)
        self.assertEqual(files['state']['destination']['path'],self.binding['runtime']+'/current-owner.json')
        self.assertEqual((files['state']['uid'],files['state']['gid'],files['state']['mode']),(1000,1000,0o600))
        self.assertEqual((files['policy']['uid'],files['policy']['gid'],files['policy']['mode']),(0,1000,0o440))
        self.assertEqual(files['selection']['source']['path'],str(target/'runtime/selections/UNIT-1.json'))
        self.assertEqual(files['selection']['source']['sha256'],files['selection']['destination']['sha256'])
        self.assertEqual(result['publisher_configuration'],self.proposal['publisher_patch'])
        self.assertFalse(any(r['purpose'] in ('binding','publisher') for r in result['files']))
        self.assertEqual(before,{str(p):p.stat().st_mtime_ns for p in self.fixture.base.rglob('*') if p.is_file()})

    def test_prepare_no_receipt_partial_unknown_and_corrupted_stage_refuse(self):
        with self.assertRaises(a.Refused):self.prepare()
        target=self.sealed();selection=target/'runtime/selections/UNIT-1.json';selection.chmod(0o644)
        with self.assertRaises(a.Refused):self.prepare()
        selection.chmod(0o444);extra=target/'unknown';extra.write_bytes(b'unknown');extra.chmod(0o444)
        with self.assertRaises(a.Refused):self.prepare()
        extra.unlink();raw=selection.read_bytes();selection.chmod(0o644);selection.write_bytes(raw+b' ');selection.chmod(0o444)
        with self.assertRaises(a.Refused):self.prepare()

    def test_prepare_nonrelocating_actual_before_binding_and_missing_mode_hold(self):
        self.sealed();original=copy.deepcopy(self.binding)
        for change,reason in [({'runtime':'/var/lib/fixture/another'},'nonrelocating_runtime_required'),
                ({'config_sha256':'0'*64},'actual_before_configuration_binding'),({'schema':'other'},'actual_protected_owner_binding')]:
            self.binding=original|change
            with self.subTest(change=change),self.assertRaisesRegex(a.Refused,reason):self.prepare()
        self.binding=original
        with patch.object(self,'destination_metadata',side_effect=FileNotFoundError):
            with self.assertRaises(a.Refused):self.prepare()

    def test_canonical_phase_is_closed_and_cli_isolation_refuses(self):
        phase=copy.deepcopy(self.phase);phase['proofs']['install_inputs']=self.operation_ref
        with self.assertRaises(a.Refused):a.validate_phase(phase,self.operation_ref)
        process=subprocess.run([sys.executable,'-B',str(SOURCE),'--mode','prepare','--operation-ref','{}','--phase-ref','{}'],capture_output=True,text=True)
        self.assertEqual(process.returncode,2);self.assertIn('isolated_stdlib_Python_required',process.stderr)


if __name__=='__main__':unittest.main()
