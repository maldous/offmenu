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
            if isinstance(value,dict) and value.get('kind')=='native-adoption-current-facts-v1':
                # The shared sealer fixture has one synthetic boundary. Supply
                # real stage declarations here rather than bypassing purpose.
                value['semantic_consumers']=copy.deepcopy(value['semantic_consumers'])
                for unit in value['original_units']:
                    for name in ('original_qualification','original_attempt'):
                        body=fixtures.m.wire(dict(source_only_fixture=name,identifier=unit['identifier']))
                        unit[name]=original_ref('mutable-'+name,body)
                        Path(unit[name]['path']).chmod(0o600)
                        witness=original_ref('sealed-witness-'+name,body)
                        value['provenance']['current_observations'].append(witness)
                selected=self.read(value['selection'])['authorised_payload']
                selected=self.read(selected)
                base={}
                for unit in value['original_units']:
                    pending=selected[unit['identifier']]['context']['pending_unit_review']
                    base[unit['identifier']]=dict(purpose='current-context-validation',authority=value['authority'],
                        original_identity=unit['identityRef'],original_source=unit['sourceRef'],observer_source=value['source'],
                        context_source=dict(head=pending['source_head'],source_sha256=a.fingerprint(pending['source_sha256'])),
                        readers={key:dict(outcome='not-executed',reason=None)for key in ('selection','context','unit')})
                # The target epoch is not available until proposal construction.
                self.purpose_facts=value;self.purpose_base=base
                raw=fixtures.m.wire(value)
            if isinstance(value,dict) and value.get('kind')=='native-adoption-source-package-v1':
                raw=fixtures.m.wire(value)
            if isinstance(value,dict) and value.get('kind')=='native-adoption-target-proposal-v1':
                current=copy.deepcopy(self.purpose_facts);base=copy.deepcopy(self.purpose_base)
                target=copy.deepcopy(base);selections=self.read(value['target_selection'])
                for name,observation in target.items():
                    pending=selections[name]['context']['pending_unit_review']
                    observation.update(observer_source=value['target'],context_source=dict(
                        head=pending['source_head'],source_sha256=a.fingerprint(pending['source_sha256'])))
                consumers=current['semantic_consumers']
                consumers[5]['current']['recovery']['selected_readback']=base
                consumers[5]['required']['recovery']['selected_readback']=dict(prepared=copy.deepcopy(target),installed=copy.deepcopy(target))
                for index in (3,4):
                    name=next(iter(base))
                    consumers[index]['current']['recovery']['selected_readback']=copy.deepcopy(base[name])
                    consumers[index]['required']['recovery']['selected_readback']=dict(
                        prepared=copy.deepcopy(target[name]),installed=copy.deepcopy(target[name]))
                # Update the existing synthetic fact file before its ref is used.
                value['current_facts']=original_ref('purpose-current-facts',fixtures.m.wire(current))
                self.purpose_current_ref=value['current_facts']
                self.purpose_facts=current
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
            if isinstance(value,dict) and value.get('kind')=='native-adoption-operation-v1':
                value['current_facts']=self.purpose_current_ref;raw=fixtures.m.wire(value)
            if isinstance(value,dict) and value.get('kind')=='native-adoption-copy-readset-v1':
                for row in value['rows']:
                    if row['destination_relative']=='metadata/current_facts.json':
                        row['source']=dict(self.purpose_current_ref,bytes=len(fixtures.m.read_ref(self.purpose_current_ref)),uid=0)
                raw=fixtures.m.wire(value)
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
        self.facts=self.read(self.proposal['current_facts'])
        self.op=self.read(self.operation_ref)
        self.phase=self.read(self.seal_phase_ref);self.phase['operation']=self.operation_ref
        self.seal_phase_ref=original_ref('purpose-seal-phase',fixtures.m.wire(self.phase))
        self.phase['phase']='prepare'
        self.prepare_phase_ref=original_ref('prepare-phase',fixtures.m.wire(self.phase))
        self.observed={str(p):p.read_bytes() for p in self.fixture.base.rglob('*') if p.is_file() and '.git' not in p.parts}
        # The sealer also stores synthetic witnesses in its separate evidence root.
        # Supply only declared current observations, with their exact pinned bytes.
        roots=[self.fixture.base.resolve()]
        if hasattr(self.fixture,'evidence'):roots.append(self.fixture.evidence.resolve())
        for ref in self.facts['provenance']['current_observations']:
            if ref['path'] in self.observed:continue
            path=Path(ref['path'])
            self.assertTrue(any(path.resolve().is_relative_to(root) for root in roots))
            raw=path.read_bytes()
            self.assertEqual(a.sha(raw),ref['sha256'])
            self.observed[ref['path']]=raw
        for unit in self.facts['original_units']:
            for name in ('original_qualification','original_attempt'):
                self.observed.pop(unit[name]['path'],None)
        observed_cfg=self.read(self.facts['configuration'])['observed']
        self.binding=dict(schema='protected-current-owner-v1',runtime=self.actual_runtime,
            config_sha256=observed_cfg['sha256'],catalog_sha256='c'*64,source_root='/opt/fixture/source',python_sha256='a'*64)

    def read(self,ref):return fixtures.m.obj(fixtures.m.read_ref(ref))
    def propose(self,**changes):
        return a.propose(changes.get('current_facts',self.facts),changes.get('target_proposal',self.proposal),
                         changes.get('source_package',self.package),observed=changes.get('observed',self.observed))

    def purpose_case(self,purpose,change=None):
        """Fresh byte pins and reviewed whole-state header for the selected purpose."""
        current=copy.deepcopy(self.facts);proposal=copy.deepcopy(self.proposal);observed=dict(self.observed)
        def mint(name,value):
            raw=a.wire(value);path=str(self.fixture.base/('purpose-case-'+name))
            observed[path]=raw;return dict(path=path,sha256=a.sha(raw))
        header=self.read(proposal['selected_header'])
        before=self.read(header['current_selection'])
        selected=copy.deepcopy(before) if purpose=='metadata-recovery' else self.read(proposal['target_selection'])
        if change:change(selected['UNIT-1'])
        proposal['target_selection']=mint('selection',selected)
        state=self.read(proposal['target_state'])
        state['tasks']['UNIT-1']['native_harness']['selection_sha256']=a.fingerprint(selected['UNIT-1'])
        proposal['target_state']=mint('state',state)
        header.update(target_selection=proposal['target_selection'],target_state=proposal['target_state'],
            whole_after_fingerprint=a.fingerprint(state))
        header['rows'][0]['after_fingerprint']=a.fingerprint(selected['UNIT-1'])
        for row in header['allowed_header_changes']:
            row['after_fingerprint']=a.fingerprint(a.pointer(state,row['pointer']))
        proposal['selected_header']=mint('header',header)
        consumers=current['semantic_consumers']
        consumers[5]['current']['recovery']['selected_readback']['UNIT-1']['purpose']=purpose
        for index in (3,4):
            consumers[index]['current']['recovery']['selected_readback']['purpose']=purpose
        for stage in ('prepared','installed'):
            observation=consumers[5]['required']['recovery']['selected_readback'][stage]['UNIT-1']
            pending=selected['UNIT-1']['context']['pending_unit_review']
            observation.update(purpose=purpose,context_source=dict(head=pending['source_head'],
                source_sha256=a.fingerprint(pending['source_sha256'])))
            for index in (3,4):
                consumers[index]['required']['recovery']['selected_readback'][stage]=copy.deepcopy(observation)
        return current,proposal,observed

    def check_case(self,case):
        current,proposal,observed=case
        return a.Reader(observed,self.package).typed_inputs(self.op,current,proposal)

    def test_metadata_recovery_preserves_original_h1_selection_with_h2_observer(self):
        case=self.purpose_case('metadata-recovery');current,proposal,observed=case
        selected=a.obj(observed[proposal['target_selection']['path']])
        header=a.obj(observed[proposal['selected_header']['path']])
        before=self.read(header['current_selection'])
        self.assertEqual(selected,before)
        observation=current['semantic_consumers'][5]['required']['recovery']['selected_readback']['installed']['UNIT-1']
        self.assertNotEqual(observation['context_source']['head'],observation['observer_source']['head'])
        self.check_case(case)
        self.assertEqual(selected,before)

    def test_context_validation_retains_existing_target_header_update(self):
        self.check_case(self.purpose_case('current-context-validation'))
        with self.assertRaisesRegex(a.Refused,'selection_nonheader_changed'):
            case=self.purpose_case('metadata-recovery')
            for index in (3,4,5):
                value=case[0]['semantic_consumers'][index]['current']['recovery']['selected_readback']
                (value['UNIT-1'] if index==5 else value)['purpose']='current-context-validation'
            for stage in ('prepared','installed'):
                for index in (3,4,5):
                    value=case[0]['semantic_consumers'][index]['required']['recovery']['selected_readback'][stage]
                    (value['UNIT-1'] if index==5 else value)['purpose']='current-context-validation'
            self.check_case(case)

    def test_metadata_recovery_rejects_freshly_pinned_context_or_body_drift(self):
        changes=(lambda v:v['context']['unknown'].append('drift'),
                 lambda v:v['context']['pending_unit_review'].update(source_head='f'*40),
                 lambda v:v['binding'].update(owner='foreign'),
                 lambda v:v['packet'].update(sha256='f'*64))
        for change in changes:
            with self.subTest(change=change),self.assertRaisesRegex(a.Refused,'selection_nonheader_changed'):
                self.check_case(self.purpose_case('metadata-recovery',change))

    def test_missing_conflicting_stage_purpose_and_declaration_joins_refuse(self):
        def table(case):return case[0]['semantic_consumers'][5]['required']['recovery']['selected_readback']
        mutations=(lambda c:table(c)['prepared']['UNIT-1'].pop('purpose'),
            lambda c:table(c)['installed']['UNIT-1'].update(purpose='current-context-validation'),
            lambda c:table(c)['installed']['UNIT-1'].update(original_source=c[0]['original_units'][0]['identityRef']),
            lambda c:table(c)['prepared']['UNIT-1'].update(observer_source=self.op['baseline']),
            lambda c:c[0]['semantic_consumers'][3]['required']['recovery']['selected_readback']['prepared'].update(purpose='current-context-validation'),
            lambda c:table(c).pop('prepared'))
        for mutate in mutations:
            case=self.purpose_case('metadata-recovery');mutate(case)
            with self.subTest(mutate=mutate),self.assertRaises(a.Refused):self.check_case(case)

    def test_two_distinct_boundary_slots_join_exact_paired_selection_tables(self):
        current,proposal,observed=self.purpose_case('metadata-recovery')
        selections=a.obj(observed[proposal['target_selection']['path']])
        unit=copy.deepcopy(current['original_units'][0]);unit['identifier']='UNIT-2'
        identity=self.read(unit['identityRef']);identity['fingerprint']='b'*64
        raw=a.wire(identity);path=str(self.fixture.base/'second-original-identity')
        observed[path]=raw;unit['identityRef']=dict(path=path,sha256=a.sha(raw))
        current['original_units'].append(unit);selections['UNIT-2']=copy.deepcopy(selections['UNIT-1'])
        consumers=current['semantic_consumers'];header=consumers[5]
        for values in (header['current']['recovery']['selected_readback'],
                       *header['required']['recovery']['selected_readback'].values()):
            values['UNIT-2']=copy.deepcopy(values['UNIT-1']);values['UNIT-2']['original_identity']=unit['identityRef']
        consumers[4]['current']['recovery']['selected_readback']=copy.deepcopy(header['current']['recovery']['selected_readback']['UNIT-2'])
        consumers[4]['required']['recovery']['selected_readback']={stage:copy.deepcopy(values['UNIT-2'])
            for stage,values in header['required']['recovery']['selected_readback'].items()}
        reader=a.Reader(observed,self.package)
        self.assertEqual(reader.selection_purposes(current,self.op,list(selections),selections,selections),
                         {'UNIT-1':'metadata-recovery','UNIT-2':'metadata-recovery'})
        consumers[4]['required']['recovery']['selected_readback']['installed']=copy.deepcopy(
            header['required']['recovery']['selected_readback']['installed']['UNIT-1'])
        with self.assertRaisesRegex(a.Refused,'boundary_expectation_agreement'):
            reader.selection_purposes(current,self.op,list(selections),selections,selections)

    def test_retained_identity_requires_original_qualification_record_reader(self):
        for reader_name in ('stokowski_prepare.owner_policy_qualification_record',
                            'stokowski_prepare.owner_policy_web_intake'):
            with self.subTest(reader=reader_name):
                current=copy.deepcopy(self.facts);proposal=copy.deepcopy(self.proposal)
                observed=dict(self.observed);unit=current['original_units'][0]
                original_identity=unit['identityRef'];identity=self.read(original_identity)
                identity.update(category='retained-intake',reader=reader_name)
                raw=a.wire(identity);path=str(self.fixture.base/'retained-identity')
                observed[path]=raw;unit['identityRef']=dict(path=path,sha256=a.sha(raw))
                unit['generation']='d'*64
                def bind_identity(value):
                    if isinstance(value,dict):
                        for key,child in value.items():
                            if key=='original_identity' and child==original_identity:value[key]=unit['identityRef']
                            else:bind_identity(child)
                    elif isinstance(value,list):
                        for child in value:bind_identity(child)
                bind_identity(current['semantic_consumers'])
                header=self.read(proposal['selected_header'])
                header['rows'][0]['invariant_generation']=unit['generation']
                raw=a.wire(header);path=str(self.fixture.base/'retained-header')
                observed[path]=raw;proposal['selected_header']=dict(path=path,sha256=a.sha(raw))
                reader=a.Reader(observed,self.package)
                if reader_name=='stokowski_prepare.owner_policy_qualification_record':
                    reader.typed_inputs(self.op,current,proposal)
                else:
                    with self.assertRaisesRegex(a.Refused,'original_unit_identity'):
                        reader.typed_inputs(self.op,current,proposal)

    def test_original_refs_stay_mutable_data_and_are_never_read_by_either_reader(self):
        originals=[unit[name] for unit in self.facts['original_units']
                   for name in ('original_qualification','original_attempt')]
        original_paths={ref['path'] for ref in originals}
        before={ref['path']:(Path(ref['path']).read_bytes(),Path(ref['path']).stat())for ref in originals}
        read=a.Reader.raw;opened=[]
        def raw(reader,ref,**kwargs):
            self.assertNotIn(ref['path'],original_paths);opened.append(ref['path'])
            return read(reader,ref,**kwargs)
        with patch.object(a.Reader,'raw',raw):self.propose()
        for original in originals:
            witness=a.original_witness(self.facts,original)
            self.assertIn(witness['path'],opened)
            self.assertNotIn(original['path'],self.observed)
        self.sealed();self.prepare()
        self.assertFalse(original_paths&set(self.root_opened))
        for ref in originals:
            path=Path(ref['path']);body,info=before[str(path)]
            self.assertEqual(path.read_bytes(),body)
            self.assertEqual((path.stat().st_uid,path.stat().st_mode),(info.st_uid,info.st_mode))
            self.assertEqual(info.st_uid,1000);self.assertEqual(info.st_mode&0o777,0o600)

    def test_original_witness_missing_ambiguous_drift_private_and_self_paths_hold(self):
        for axis in ('missing','ambiguous','drift','private-original','private-witness','self'):
            current,proposal,observed=self.purpose_case('metadata-recovery')
            original=current['original_units'][0]['original_qualification']
            observations=current['provenance']['current_observations']
            witness=a.original_witness(current,original)
            if axis=='missing':observations.remove(witness)
            elif axis=='ambiguous':observations.append(dict(witness,path=witness['path']+'-duplicate'))
            elif axis=='drift':observed[witness['path']]+=b' '
            elif axis=='private-original':original['path']='/etc/offmenu-publisher/original.json'
            elif axis=='private-witness':witness['path']='/etc/offmenu-publisher/witness.json'
            else:witness['path']=original['path']
            with self.subTest(axis=axis),self.assertRaises(a.Refused):
                a.Reader(observed,self.package).typed_inputs(self.op,current,proposal)
            root=a.RootReader()
            with patch.object(a,'_root_bytes',side_effect=AssertionError('original path opened')):
                if axis!='drift':
                    with self.assertRaises(a.Refused):a.original_witness(current,original)
                root.original_paths.add(original['path'])
                with self.assertRaises(a.Refused):root.raw(original)
            root=a.RootReader();root_get=root.get
            def get(ref):
                if ref==self.op['current_facts']:return current
                if ref==self.op['target_proposal']:return proposal
                if ref==self.op['source_package']:return self.package
                return root_get(ref)
            original_paths={u[name]['path']for u in current['original_units']
                            for name in ('original_qualification','original_attempt')}
            def root_bytes(path,expected=None):
                self.assertNotIn(path,original_paths)
                raw=observed[path];a.need(a.sha(raw)==expected,'Root_reference_pin');return raw
            with patch.object(root,'get',side_effect=get),patch.object(a,'_root_bytes',side_effect=root_bytes):
                with self.subTest(collector_axis=axis),self.assertRaises(a.Refused):
                    a._collect(root,self.op,self.phase)

    def test_witness_root_custody_mode_ancestry_and_acl_are_still_enforced(self):
        original=self.facts['original_units'][0]['original_qualification']
        witness=a.original_witness(self.facts,original);path=Path(witness['path'])
        # Actual user ancestry fails before opening the witness body.
        with self.assertRaises(a.Refused):a._root_bytes(witness['path'],witness['sha256'])
        directory=a._directory;fstat=os.fstat
        for axis in ('uid','mode','acl','pin'):
            path.chmod(0o600 if axis=='mode' else 0o444)
            def metadata(fd):
                info=fstat(fd)
                return info if axis=='uid' else self.root_info(info)
            with self.subTest(axis=axis), \
                 patch.object(a,'_directory',side_effect=lambda p,root_custody:directory(p,root_custody=False)), \
                 patch.object(a.os,'fstat',side_effect=metadata), \
                 patch.object(a.os,'listxattr',return_value=['system.posix_acl_access'] if axis=='acl' else []):
                with self.assertRaises(a.Refused):
                    a._root_bytes(witness['path'],'0'*64 if axis=='pin' else witness['sha256'])
        path.chmod(0o600)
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
        self.root_opened=[]
        original_paths={unit[name]['path']for unit in self.facts['original_units']
                        for name in ('original_qualification','original_attempt')}
        def raw(path,expected=None,*,fixed_binding=False):
            self.assertNotIn(path,original_paths);self.root_opened.append(path)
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
