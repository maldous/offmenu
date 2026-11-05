"""Direct V1 detector/upgrade-boundary tests; no service or privilege effects.

OFFMENU_CONTRACT_IMPACT_SOURCE can select owner126's exact unmerged source for
scoped interoperability checks. It is test wiring, never a production loader.
"""
import copy
import ast
from dataclasses import asdict, replace
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import native_adoption_operator as adoption

_STOP_TEST_BLOBS = {}


def actual_stop_test_sources(head='5b8ca36e3a212d60db7b74bb8ccb37e3993bb01e'):
    """Required immutable local Git objects, not a source-qualification seam."""
    if head not in _STOP_TEST_BLOBS:
        root=Path(adoption.__file__).resolve().parents[2]
        _STOP_TEST_BLOBS[head]={name:subprocess.check_output(
            ['/usr/bin/git','--no-replace-objects','-C',str(root),'show',head+':'+name],
            stderr=subprocess.PIPE) for name in (adoption._STOP_ADAPTER,adoption._STOP_WORKSPACE)}
    return dict(_STOP_TEST_BLOBS[head])


class V1Fixture:
    def __init__(self, root, impact):
        self.root, self.impact = root, impact
        self.owner = 'root-owner'
        self.project='11111111-1111-4111-8111-111111111111'
        self.scope = dict(owner=self.owner, project_id=self.project, repository='maldous/offmenu')
        self.before = dict(head='a'*40, tree='1'*40)
        self.after = dict(head='b'*40, tree='2'*40)
        self.project_scope = dict(repository='maldous/offmenu', projects=[dict(
            project_id=self.project, team_id='team', roles=['source-author'])],
            allowed_paths=['tools/delivery'], allowed_outcomes=['observe', 'prepare', 'adopt'])
        self.axes = {key: dict(version=1, meaning=key) for key in adoption.AXES}
        self.paths = ['tools/delivery/producer.py'] + [
            'tools/delivery/consumer-'+str(i)+'.py' for i in range(7)]
        repository=root/'git'; repository.mkdir(exist_ok=True)
        def git(*args):
            return subprocess.check_output(['/usr/bin/git','-c','core.hooksPath=/dev/null',
                '-c','commit.gpgsign=false','-c','user.name=Fixture',
                '-c','user.email=fixture@example.invalid','-C',str(repository),*args],
                stderr=subprocess.DEVNULL)
        if not (repository/'.git').exists(): git('init','-q')
        source_names=self.paths+['tools/delivery/'+name for name in adoption._GUARD_MECHANISMS.values()]
        for name in source_names:
            path=repository/name; path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(name.encode())
        git('add','.')
        git('commit','--allow-empty','-qm','Direct source baseline')
        self.before=dict(head=git('rev-parse','HEAD').decode().strip(),
                         tree=git('rev-parse','HEAD^{tree}').decode().strip())
        git('commit','--allow-empty','-qm','Direct target requirements')
        self.after=dict(head=git('rev-parse','HEAD').decode().strip(),
                        tree=git('rev-parse','HEAD^{tree}').decode().strip())
        self.files = {name: adoption.digest((repository/name).read_bytes()) for name in source_names}
        self.snapshots, self.contracts = {}, {}
        for stage, source in (('before', self.before), ('after', self.after)):
            surface = dict(version=1, kind='contract-surface-v1', scope=self.scope,
                name='adoption', producer=self.paths[:1], source_sha256={name:self.files[name] for name in self.paths},
                consumers={key: dict(owner=self.owner, source_paths=[self.paths[i+1]])
                    for i, (key, _) in enumerate(adoption.CONSUMERS)}, axes=self.axes)
            self.contracts[stage] = self.put(stage+'/surface.json', surface)
            manifest = self.put(stage+'/manifest.json', dict(version=1, **source, files=self.files))
            config = self.put(stage+'/config.json', dict(version=1, owner=self.owner,
                source_head=source['head'], source_sha256=self.files,
                project_route=dict(project_id=self.project,project_slug='offmenu')))
            self.snapshots[stage] = self.put(stage+'/snapshot.json', dict(version=1,
                kind='contract-surface-snapshot-v1', scope=self.scope, source=source,
                source_manifest=manifest, config=config, contracts=dict(adoption=dict(
                    source=source, reference=self.contracts[stage]))))
        self.records, self.artifacts = [], {}
        for i, (consumer, _) in enumerate(adoption.CONSUMERS):
            key = 'selected-'+str(i)
            artifact = self.put('current/'+key+'.json', self.axes)
            self.artifacts[key] = artifact
            row = dict(id=key, issue='UIF-161', owner=self.owner, kind='current',
                phase='adoption', reference=artifact,
                consumes=dict(adoption=self.contracts['before']['sha256']),
                current=self.axes, required=self.axes)
            projection = dict(version=1, kind='contract-current-record-projection-v1',
                scope=self.scope, source=self.before, consumer=consumer,
                source_paths=[self.paths[i+1]], record=row)
            self.records.append(dict(id=key, reference=self.put('projection/'+key+'.json', projection)))
        self.request = dict(version=1, kind='contract-change-detection-v1', scope=self.scope,
            before_source=self.before, after_source=self.after, snapshots=self.snapshots, records=self.records)
        self.operation = dict(version=1, kind='native-adoption-operation-v1',
            operation_id='0'*64, owner=self.owner, project_scope=self.project_scope,
            baseline=self.before, target=self.after,
            mechanism_pins={key:self.files['tools/delivery/'+name]
                            for key,name in adoption._GUARD_MECHANISMS.items()},
            artifact_namespace=dict(root=str(root/'artifacts'), operation_directory='intent-one'))
        provenance = dict(construction='direct-authoritative-v1', intent_nonce='stable-owner-intent',
            requirements=[self.put('requirements.json', dict(requirement='one V1'))],
            current_observations=[self.put('observation.json', dict(actual='synthetic current'))])
        self.operation['operation_id'] = adoption.fingerprint(dict(owner=self.owner,
            project_scope=self.project_scope, baseline=self.before, target=self.after,
            intent_nonce=provenance['intent_nonce']))
        self.facts = dict(version=1, kind='native-adoption-current-facts-v1', owner=self.owner,
            project_scope=self.project_scope, source=self.before, provenance=provenance,
            semantic_consumers=[dict(id=key, role=role, current=self.axes, required=self.axes)
                for key,role in adoption.CONSUMERS])
        self.operation['current_facts'] = self.put('facts.json', self.facts)
        self.operation['target_proposal']=self.put('target_proposal.json',
            dict(version=1,kind='native-adoption-target-proposal-v1'))
        git_evidence=self.put('git_evidence.json',dict(version=1,
            kind='native-adoption-git-evidence-v1',source=self.after,
            repository=str(repository),source_root=str(repository)))
        self.operation['source_package']=self.put('source_package.json',dict(version=1,
            kind='native-adoption-source-package-v1',source=self.after,files=self.files,
            git_evidence=git_evidence,locations=dict(prepared_source_root=str(root/'package'),publisher_sibling_directory=str(root/'publisher-helpers'),consumer_sibling_directory=str(root/'consumer-helpers'),prepared_runtime_root=str(root/'prepared-runtime'))))
        self.operation['source_acceptance']=self.put('source_acceptance.json',dict(version=1,
            kind='native-adoption-source-acceptance-v1',source=self.after,owner=self.owner,
            project_scope=self.project_scope,source_package=self.operation['source_package'],
            decision='accepted-source-only'))
        self.seal()

    def put(self, name, value):
        path = self.root/name; path.parent.mkdir(parents=True, exist_ok=True)
        raw = adoption.wire(value); path.write_bytes(raw)
        return dict(path=str(path), sha256=adoption.digest(raw))

    def value(self, ref):
        return json.loads(Path(ref['path']).read_bytes())

    def mutate_projection(self, index, change):
        ref = self.records[index]['reference']; value = self.value(ref); change(value)
        self.records[index]['reference'] = self.put(Path(ref['path']).relative_to(self.root),value)

    def change_semantics(self):
        ref = self.snapshots['after']; snapshot = self.value(ref)
        surface = self.value(snapshot['contracts']['adoption']['reference'])
        surface['axes']['outputs'] = dict(version=1,meaning='different semantics, same shape')
        snapshot['contracts']['adoption']['reference'] = self.put('after/surface.json',surface)
        self.snapshots['after'] = self.put('after/snapshot.json',snapshot)

    def seal(self, aligned=False):
        observed, _ = adoption.collect_detection_inputs(self.request)
        result = self.impact.detect_contract_changes(self.request, observed=observed)
        receipt = dict(version=1, kind='consumed-contract-alignment-v1',
            assessment_sha256=adoption.fingerprint(result['assessment']), resolutions={})
        if aligned:
            for row in result['alignment_request']['records']:
                receipt['resolutions'][row['id']] = dict(before_sha256=row['reference']['sha256'],
                    after_sha256=row['reference']['sha256'], owner=self.owner, values=row['current'],
                    validator='actual-consumer-validator', evidence_sha256='e'*64)
        self.operation['impact'] = self.put('impact.json',self.request)
        self.operation['alignment'] = self.put('alignment.json',receipt)
        self.operation['current_facts'] = self.put('facts.json',self.facts)
        self.operation_ref = self.put('operation.json',self.operation)
        self.phase_ref = self.put('phase.json',dict(version=1,kind='native-adoption-phase-v1',
            operation=self.operation_ref,phase='apply',proofs={}))


class CanonicalGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = Path(os.environ.get('OFFMENU_CONTRACT_IMPACT_SOURCE',
            str(Path(adoption.__file__).with_name('contract_impact.py'))))
        spec = importlib.util.spec_from_file_location('tested_contract_impact',source)
        cls.impact = importlib.util.module_from_spec(spec); spec.loader.exec_module(cls.impact)
        if not hasattr(cls.impact,'detect_contract_changes'):
            raise RuntimeError('Owner126 detector not present: set OFFMENU_CONTRACT_IMPACT_SOURCE for unmerged scoped check')

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.module_patch = patch.dict(sys.modules, {'contract_impact':self.impact})
        self.module_patch.start(); self.addCleanup(self.module_patch.stop)
        self.custody = patch.object(adoption,'root_custody')
        self.custody.start(); self.addCleanup(self.custody.stop)
        self.fixture = V1Fixture(self.root,self.impact)

    def guard(self):
        # Explicit actor seam only; all metadata, detector, hashes and readbacks real.
        with patch.object(adoption.os,'getuid',return_value=1000), patch.object(adoption.os,'geteuid',return_value=1000):
            return adoption.guard(self.fixture.operation_ref,self.fixture.phase_ref,
                                  record_ids=list(self.fixture.artifacts))

    def test_unchanged_seven_actual_readbacks(self):
        result = self.guard()
        self.assertEqual(result['proof']['selected'],['selected-'+str(i) for i in range(7)])
        self.assertEqual(result['operation'],self.fixture.operation_ref)

    def test_semantics_change_blocks_before_effect_then_exact_alignment(self):
        f=self.fixture; f.change_semantics(); f.seal(); effects=[]
        with self.assertRaises(ValueError):
            self.guard(); effects.append('forbidden')
        self.assertEqual(effects,[])
        f.seal(aligned=True); self.guard(); effects.append('admitted')
        self.assertEqual(effects,['admitted'])

    def test_scope_revision_owner_and_record_drift_refuse(self):
        for fault in ('owner','revision','project','drift','schema'):
            with self.subTest(fault=fault):
                f=V1Fixture(self.root,self.impact); self.fixture=f
                if fault=='drift': Path(f.artifacts['selected-0']['path']).write_text('{}')
                elif fault=='owner': f.request['scope']['owner']='another-owner'; f.seal()
                elif fault=='project': f.request['scope']['project_id']='foreign'; f.seal()
                elif fault=='revision':
                    f.request['after_source']['tree']='c'*40
                    f.operation['impact']=f.put('impact.json',f.request)
                    f.operation_ref=f.put('operation.json',f.operation)
                    f.phase_ref=f.put('phase.json',dict(version=1,kind='native-adoption-phase-v1',
                        operation=f.operation_ref,phase='apply',proofs={}))
                else:
                    f.operation['version']=2
                    f.operation_ref=f.put('operation.json',f.operation)
                with self.assertRaises((ValueError,KeyError)):
                    self.guard()

    def test_selected_pointer_ignores_unrelated_updates_but_refuses_selected_drift(self):
        f=self.fixture
        selected=dict(identity='actual-unit',generation='original')
        ref=f.put('coordinator.json',dict(selected=selected,unrelated=1))
        pointer=dict(path=ref['path'],sha256=adoption.fingerprint(selected),
                     pointer=['selected'],snapshot_sha256=ref['sha256'])
        f.mutate_projection(0,lambda p:p['record'].update(reference=pointer))
        f.seal()
        f.put('coordinator.json',dict(selected=selected,unrelated=2)); self.guard()
        f.put('coordinator.json',dict(selected=dict(selected,generation='changed'),unrelated=2))
        with self.assertRaisesRegex(ValueError,'contract_record_drift'): self.guard()

    def test_unknown_unselected_and_history_do_not_gate_selected(self):
        f=self.fixture
        projection=f.value(f.records[0]['reference']); projection['record']['id']='unselected'
        projection['scope']['project_id']='foreign'
        f.records.append(dict(id='unselected',reference=f.put('projection/unselected.json',projection)))
        original=f.value(f.records[0]['reference']); original['record']['id']='history'
        original['record']['kind']='immutable-history'
        original['consumer']='historical-slot'
        history=f.put('projection/history.json',original)
        f.records.append(dict(id='history',reference=history)); original_bytes=Path(history['path']).read_bytes()
        f.seal(); self.guard()
        self.assertEqual(Path(history['path']).read_bytes(),original_bytes)

    def test_missing_unselected_projection_and_surface_do_not_gate_selected(self):
        f=self.fixture
        missing=dict(path=str(self.root/'unrelated-missing.json'),sha256='a'*64)
        f.records.append(dict(id='unselected-missing',reference=missing))
        snapshot=f.value(f.snapshots['after'])
        snapshot['contracts']['unrelated']=dict(source=f.after,reference=missing)
        f.snapshots['after']=f.put('after/snapshot.json',snapshot)
        f.seal(); self.guard()
        Path(f.records[0]['reference']['path']).unlink()
        with self.assertRaisesRegex(ValueError,'selected_projection_unverified'): self.guard()

    def test_common_operation_extra_legacy_key_and_unknown_intent_refuse(self):
        for fault in ('asset_plan','intent'):
            with self.subTest(fault=fault):
                f=V1Fixture(self.root,self.impact); self.fixture=f
                if fault=='asset_plan': f.operation['asset_plan']={}
                else: f.operation['operation_id']='d'*64
                f.seal()
                with self.assertRaises(ValueError): self.guard()

    def test_private_path_refuses_before_filesystem_probe_and_json_strict(self):
        with patch.object(Path,'resolve',side_effect=AssertionError('filesystem probed')):
            with self.assertRaisesRegex(ValueError,'private_publisher_metadata'):
                adoption.reference(dict(path='/etc/offmenu-publisher/private.json',sha256='a'*64))
        with self.assertRaisesRegex(ValueError,'duplicate_json_key'):
            adoption.record(b'{"x":1,"x":2}')
        with self.assertRaisesRegex(ValueError,'nonfinite_json'):
            adoption.record(b'{"x":NaN}')

    def trusted(self):
        f=self.fixture
        return adoption.NativeAdoptionGuard(operation=f.operation_ref,phase=f.phase_ref,
            owner=f.owner,project_scope=f.project_scope,baseline=f.before,target=f.after,
            python=dict(path='/usr/bin/python3.12',sha256='c'*64),source_root=str(self.root/'package'),
            source_files=f.files,
            record_ids=tuple(f.artifacts))

    def test_closed_root_transport_and_actual_child_guard_result(self):
        trusted=self.trusted(); calls=[]; actual_run=subprocess.run
        def run(args,**kwargs):
            if args[0]=='/usr/bin/git': return actual_run(args,**kwargs)
            calls.append((args,kwargs))
            return SimpleNamespace(returncode=0,stdout=adoption.wire(self.guard()),stderr=b'')
        def pinned(ref):
            return Path(ref['path']).read_bytes() if ref in (trusted.operation,trusted.phase) else b'approved'
        with patch.object(adoption,'_guard_protected',side_effect=pinned), \
             patch.object(adoption.os,'getuid',return_value=0), \
             patch.object(adoption.os,'geteuid',return_value=0), \
             patch.object(adoption.subprocess,'run',side_effect=run):
            value=adoption.native_adoption_guard(trusted,adoption._guard_digest(asdict(trusted)))
        self.assertEqual(value['operation'],self.fixture.operation_ref)
        args,kwargs=calls[0]
        self.assertEqual(args[:5],['/usr/bin/setpriv','--reuid=1000','--regid=1000','--clear-groups','/usr/bin/python3.12'])
        self.assertEqual(args[5:8],['-I','-B','-c'])
        self.assertIs(kwargs['stdin'],subprocess.DEVNULL)
        self.assertEqual(kwargs['cwd'],'/')
        self.assertNotIn('PYTHONPATH',kwargs['env'])

    def test_transport_bad_admission_and_wrong_actor_refuse(self):
        trusted=self.trusted(); pin=adoption._guard_digest(asdict(trusted))
        with self.assertRaisesRegex(ValueError,'native_adoption_guard_admission'):
            adoption.native_adoption_guard(trusted,'0'*64)
        with patch.object(adoption.os,'getuid',return_value=1000):
            with self.assertRaisesRegex(ValueError,'root_transport'):
                adoption.native_adoption_guard(trusted,pin)

    def test_readonly_bootstrap_empty_selector_never_grants_effects(self):
        trusted=self.trusted();phase=self.fixture.put('readonly-bootstrap-phase.json',dict(version=1,
            kind='native-adoption-phase-v1',operation=trusted.operation,phase='prepared',proofs={}))
        trusted=replace(trusted,phase=phase,record_ids=())
        def pinned(ref):
            path=Path(ref['path']);return path.read_bytes() if path.is_file() else b'approved'
        with patch.object(adoption,'_guard_protected',side_effect=pinned),\
             patch.object(adoption.os,'getuid',return_value=0),patch.object(adoption.os,'geteuid',return_value=0),\
             patch.object(adoption.subprocess,'run') as child:
            adoption._guard_preflight(trusted,adoption._guard_digest(asdict(trusted)))
            with self.assertRaisesRegex(ValueError,'actual_effect_phase_required'):
                adoption.native_adoption_guard(trusted,adoption._guard_digest(asdict(trusted)))
            apply=self.fixture.put('empty-effect-phase.json',dict(version=1,kind='native-adoption-phase-v1',
                operation=trusted.operation,phase='apply',proofs={}))
            effect=replace(trusted,phase=apply)
            with self.assertRaisesRegex(ValueError,'guard_selected_records'):
                adoption.native_adoption_guard(effect,adoption._guard_digest(asdict(effect)))
        child.assert_not_called()

    def test_fixed_root_file_compiles_with_only_stdlib_globals(self):
        tree=ast.parse(Path(adoption.__file__).read_text())
        imports={node.module for node in tree.body if isinstance(node,ast.ImportFrom)}
        imports.update(alias.name for node in tree.body if isinstance(node,ast.Import) for alias in node.names)
        self.assertLessEqual(imports,set(sys.stdlib_module_names))
        namespace={'__name__':'native_adoption_operator'}
        exec(compile(tree,'<fixed-root-file>','exec'),namespace)
        trusted=namespace['NativeAdoptionGuard'](**asdict(self.trusted()))
        with self.assertRaisesRegex(ValueError,'native_adoption_guard_admission'):
            namespace['native_adoption_guard'](trusted,'0'*64)
        self.assertNotIn('protected',namespace)

    def test_actual_git_hash_check_rejects_protected_but_false_manifest(self):
        f=self.fixture
        ref=f.snapshots['after']; snapshot=f.value(ref)
        manifest=f.value(snapshot['source_manifest']); manifest['files'][f.paths[0]]='0'*64
        snapshot['source_manifest']=f.put('after/manifest.json',manifest)
        config=f.value(snapshot['config']); config['source_sha256']=manifest['files']
        snapshot['config']=f.put('after/config.json',config)
        surface=f.value(snapshot['contracts']['adoption']['reference'])
        surface['source_sha256']={name:manifest['files'][name] for name in f.paths}
        snapshot['contracts']['adoption']['reference']=f.put('after/surface.json',surface)
        f.snapshots['after']=f.put('after/snapshot.json',snapshot)
        f.seal(aligned=True)
        with self.assertRaisesRegex(ValueError,'actual_git_source_pin'): self.guard()

    def test_transport_child_failure_refuses(self):
        trusted=self.trusted(); pin=adoption._guard_digest(asdict(trusted))
        def pinned(ref):
            return Path(ref['path']).read_bytes() if ref in (trusted.operation,trusted.phase) else b'approved'
        with patch.object(adoption,'_guard_protected',side_effect=pinned), \
             patch.object(adoption.os,'getuid',return_value=0), \
             patch.object(adoption.os,'geteuid',return_value=0), \
             patch.object(adoption.subprocess,'run',return_value=SimpleNamespace(
                returncode=1,stdout=b'',stderr=b'refused')):
            with self.assertRaisesRegex(ValueError,'child_refused'):
                adoption.native_adoption_guard(trusted,pin)

    def test_mechanism_pin_mismatch_prevents_child_execution(self):
        trusted=self.trusted()
        files=dict(trusted.source_files)
        files['tools/delivery/native_adoption_operator.py']='0'*64
        trusted=replace(trusted,source_files=files)
        def pinned(ref):
            return Path(ref['path']).read_bytes() if ref in (trusted.operation,trusted.phase) else b'approved'
        with patch.object(adoption,'_guard_protected',side_effect=pinned), \
             patch.object(adoption.os,'getuid',return_value=0), \
             patch.object(adoption.os,'geteuid',return_value=0), \
             patch.object(adoption.subprocess,'run') as run:
            with self.assertRaisesRegex(ValueError,'guard_mechanism_source_binding'):
                adoption.native_adoption_guard(trusted,adoption._guard_digest(asdict(trusted)))
        run.assert_not_called()

    def test_child_output_cannot_change_effect_scope_or_revision(self):
        trusted=self.trusted(); result=self.guard()
        def pinned(ref):
            return Path(ref['path']).read_bytes() if ref in (trusted.operation,trusted.phase) else b'approved'
        for field in ('scope','epoch','selected','actor'):
            with self.subTest(field=field):
                value=copy.deepcopy(result)
                if field=='scope': value['project_scope']['repository']='foreign/repository'
                elif field=='epoch': value['target']['head']='c'*40
                elif field=='actor': value['uid']=0
                else: value['proof']['selected']=value['proof']['selected'][:-1]
                with patch.object(adoption,'_guard_protected',side_effect=pinned), \
                     patch.object(adoption.os,'getuid',return_value=0), \
                     patch.object(adoption.os,'geteuid',return_value=0), \
                     patch.object(adoption.subprocess,'run',return_value=SimpleNamespace(
                        returncode=0,stdout=adoption.wire(value),stderr=b'')):
                    with self.assertRaises(ValueError):
                        adoption.native_adoption_guard(trusted,adoption._guard_digest(asdict(trusted)))

    def test_publisher_transport_hashes_exact_newline_wire_and_raw_actor_sample_only(self):
        trusted=self.trusted()
        phase=self.fixture.put('publisher-phase.json',dict(version=1,kind='native-adoption-phase-v1',
            operation=trusted.operation,phase='baseline',proofs={}))
        trusted=replace(trusted,phase=phase)
        sample=dict(version=1,kind='native-adoption-publisher-sample-v1',operation=trusted.operation,
            stage='baseline',source=trusted.baseline,actor=dict(uid=984,gid=976),phase=phase,
            observed_at='2026-11-05T00:00:00Z',controller_configuration=trusted.operation,
            publisher_configuration_sha256='e'*64,publisher_closure_sha256='f'*64,
            module_pins={'module.py':'a'*64},dependency_pins={'library.py':'b'*64},
            public_view=dict(schema='offmenu-native-publication-capabilities/1',owner='root-owner',controller_runtime='/runtime',source=dict(head=trusted.baseline['head'],sha256={'module.py':'a'*64}),profiles={'profile':dict(allowed_paths=['file.py'])}),
            checks=['actual-uid984-gid976','Host._sealed-before-private-read','fixed-closure-validated-before-private-read','fixed-private-config-hash-only','native_publication_capabilities-actual-call'],
            publisher_policy_provenance=dict(source_ref=dict(path='/etc/offmenu-publisher/config.json',sha256='e'*64),
                phase='baseline',source_role='before',mode='current-sealed-policy'),
            publisher_project_ids=['22222222-2222-4222-8222-222222222222'],owner_python_sha256='9'*64)
        raw=(json.dumps(sample,indent=2)+'\n').encode();calls=[];raw_output=[raw]
        def pinned(ref):
            return Path(ref['path']).read_bytes() if ref in (trusted.operation,trusted.phase,self.fixture.operation['source_package']) else b'approved'
        def popen(args,**kwargs):
            calls.append((args,kwargs))
            def communicate(input=None,timeout=None):
                kwargs['input']=input;return raw_output[0],b''
            return SimpleNamespace(returncode=0,pid=4321,communicate=communicate)
        with patch.object(adoption,'_guard_protected',side_effect=pinned), \
             patch.object(adoption.os,'getuid',return_value=0),patch.object(adoption.os,'geteuid',return_value=0), \
             patch.object(adoption.subprocess,'Popen',side_effect=popen):
            exact,transport=adoption.publisher_sample_transport(trusted,adoption._guard_digest(asdict(trusted)))
        self.assertEqual(exact,raw)
        self.assertEqual(json.loads(exact)['publisher_project_ids'],['22222222-2222-4222-8222-222222222222'])
        self.assertEqual(json.loads(exact)['owner_python_sha256'],'9'*64)
        wire=adoption.wire(dict(operation_ref=trusted.operation,phase_ref=trusted.phase))+b'\n'
        self.assertEqual(calls[0][1]['input'],wire)
        self.assertEqual(calls[0][0][:4],['/usr/bin/setpriv','--reuid=984','--regid=976','--clear-groups'])
        self.assertEqual(transport,dict(root_actor_uid=0,process_pid=4321,exit_code=0,submitted_payload_sha256=adoption.digest(wire),
            evidence_sha256=adoption.digest(raw)))
        self.assertNotEqual(transport['evidence_sha256'],adoption.fingerprint(sample))
        sample['transport']=dict(root_actor_uid=0);raw_output[0]=adoption.wire(sample)
        with patch.object(adoption,'_guard_protected',side_effect=pinned), \
             patch.object(adoption.os,'getuid',return_value=0),patch.object(adoption.os,'geteuid',return_value=0), \
             patch.object(adoption.subprocess,'Popen',side_effect=popen):
            with self.assertRaisesRegex(ValueError,'cannot_claim_root_transport'):
                adoption.publisher_sample_transport(trusted,adoption._guard_digest(asdict(trusted)))

    def test_publisher_provenance_reference_is_lexical_and_never_grants_private_reads(self):
        private=dict(path='/etc/offmenu-publisher/config.json',sha256='e'*64)
        for module in (adoption,):
            with patch.object(Path,'resolve',side_effect=AssertionError('filesystem resolve')),\
                 patch.object(Path,'lstat',side_effect=AssertionError('filesystem stat')):
                self.assertEqual(module._publisher_provenance_ref(private),private)
                for path in ('/etc/offmenu-publisher/../config.json','/etc//offmenu-publisher/config.json','relative',
                             '/etc/offmenu-publisher/./config.json','/etc/offmenu-publisher/config\n.json'):
                    with self.assertRaises(ValueError):module._publisher_provenance_ref(dict(private,path=path))
                with self.assertRaisesRegex(ValueError,'guard_metadata_path'):module._guard_ref(private)

    def test_root_composes_distinct_observation_and_preserves_immutable_sample(self):
        f=self.fixture;directory=Path(f.operation['artifact_namespace']['root'])/f.operation['artifact_namespace']['operation_directory']
        directory.mkdir(parents=True)
        package=f.value(f.operation['source_package']);package['locations']=dict(artifact_root=str(directory))
        f.operation['source_package']=f.put('observation-package.json',package)
        f.operation_ref=f.put('operation.json',f.operation)
        phase_ref=f.put('observation-phase.json',dict(version=1,kind='native-adoption-phase-v1',operation=f.operation_ref,phase='baseline',proofs={}))
        trusted=replace(self.trusted(),operation=f.operation_ref,phase=phase_ref)
        project='22222222-2222-4222-8222-222222222222'
        sample=dict(version=1,kind='native-adoption-publisher-sample-v1',operation=trusted.operation,phase=trusted.phase,
            stage='baseline',source=trusted.baseline,actor=dict(uid=984,gid=976),observed_at='2026-11-05T00:00:00Z',
            controller_configuration=f.operation['current_facts'],publisher_configuration_sha256='e'*64,
            publisher_closure_sha256='f'*64,module_pins={'module.py':'a'*64},dependency_pins={'library.py':'b'*64},
            public_view=dict(schema='offmenu-native-publication-capabilities/1',owner=f.owner,controller_runtime='/runtime',
                source=dict(head=f.before['head'],sha256={'module.py':'a'*64}),profiles={'profile':dict(allowed_paths=['file.py'])}),
            checks=['actual-uid984-gid976','Host._sealed-before-private-read','fixed-closure-validated-before-private-read',
                'fixed-private-config-hash-only','native_publication_capabilities-actual-call'],publisher_project_ids=[project],
            owner_python_sha256='9'*64,publisher_policy_provenance=dict(source_ref=f.operation['current_facts'],
                phase='baseline',source_role='before',mode='current-sealed-policy'))
        raw=(json.dumps(sample,indent=2)+'\n').encode()
        wire=adoption.wire(dict(operation_ref=trusted.operation,phase_ref=trusted.phase))+b'\n'
        transport=dict(root_actor_uid=0,process_pid=4321,exit_code=0,submitted_payload_sha256=adoption.digest(wire),evidence_sha256=adoption.digest(raw))
        def pinned(ref):
            path=Path(ref['path']);return path.read_bytes() if path.is_file() else b'approved'
        saved={}
        def store(directory,label,body):
            path=Path(directory)/(label+'-'+adoption.digest(body)+'.json');path.write_bytes(body)
            ref=dict(path=str(path),sha256=adoption.digest(body));saved[label]=(ref,body);return ref
        with patch.object(adoption,'_guard_protected',side_effect=pinned), \
             patch.object(adoption.os,'getuid',return_value=0),patch.object(adoption.os,'geteuid',return_value=0), \
             patch.object(adoption,'publisher_sample_transport',return_value=(raw,transport)), \
             patch.object(adoption,'_root_evidence_bytes',side_effect=store):
            result=adoption.capture_publisher_observation(trusted,adoption._guard_digest(asdict(trusted)))
        self.assertEqual(Path(result['sample']['path']).read_bytes(),raw)
        final=json.loads(Path(result['observation']['path']).read_bytes())
        self.assertEqual(final['actor'],dict(uid=0));self.assertEqual(final['sample']['sha256'],adoption.digest(raw))
        self.assertEqual(final['transport']['evidence_sha256'],adoption.digest(raw))
        self.assertEqual(final['publisher_project_ids'],[project]);self.assertNotEqual(final['owner_python_sha256'],trusted.python['sha256'])
        schema=Path(os.environ.get('OFFMENU_CANONICAL_V1_SCHEMA_SOURCE',
            str(Path(adoption.__file__).resolve().parents[2]/'contracts/native-adoption-v1.schema.json')))
        definition=json.loads(schema.read_bytes())
        for name,value in [('publisherSample',sample),('publisherObservation',final),
                           ('stageProof',json.loads(Path(result['stage']['path']).read_bytes()))]:
            adoption.validate_shape(value,name,definition)

    def source_package(self, label='prepared'):
        f=self.fixture;root=self.root/label;root.mkdir()
        for name in f.files:
            path=root/name;path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes((self.root/'git'/name).read_bytes())
        paths=list(f.files);mid=len(paths)//2
        raw=subprocess.check_output(['/usr/bin/git','-C',str(self.root/'git'),'ls-tree','-rz',f.after['head']])
        index={}
        for row in raw.split(b'\0'):
            if row:
                head,name=row.split(b'\t',1);mode,kind,oid=head.decode().split(' ');name=name.decode()
                index[name]=dict(git_oid=oid,mode=mode,sha256=f.files[name])
        package=f.value(f.operation['source_package'])
        package.update(fixed_siblings={key:name for key,name in adoption._GUARD_MECHANISMS.items() if key in
                ('publisher_observer','assets','consumer_validator','validation_settings','operator')},
            locations={key:str(self.root/key) for key in ('prepared_source_root','installed_source_root','prepared_runtime_root',
                'installed_runtime_root','artifact_root','publisher_sibling_directory','consumer_sibling_directory','root_directory')})
        # References live outside the byte-only source; descriptor metadata
        # never becomes an immutable source member.
        package['static_manifest']=f.put('source-metadata/'+label+'-static.json',dict(version=1,
            kind='native-adoption-static-manifest-v1',source=f.after,files={n:f.files[n] for n in paths[:mid]}))
        package['import_closure']=f.put('source-metadata/'+label+'-imports.json',dict(version=1,
            kind='native-adoption-import-closure-v1',source=f.after,files={n:f.files[n] for n in paths[mid:]}))
        package['git_index']=f.put('source-metadata/'+label+'-index.json',dict(version=1,
            kind='native-adoption-git-index-v1',source=f.after,repository=str(self.root/'git'),files=index))
        package['locations'].update(prepared_source_root=str(root),installed_source_root=str(self.root/'git'))
        schema=Path(os.environ.get('OFFMENU_CANONICAL_V1_SCHEMA_SOURCE',
            str(Path(adoption.__file__).resolve().parents[2]/'contracts/native-adoption-v1.schema.json')))
        return package,json.loads(schema.read_bytes())

    def test_prepared_byte_only_source_and_installed_actual_git_are_distinct(self):
        package,schema=self.source_package()
        prepared=adoption.qualify_source_package(package,stage='prepared',schema=schema)
        installed=adoption.qualify_source_package(package,stage='installed',schema=schema)
        self.assertEqual(prepared['source_union_sha256'],installed['source_union_sha256'])
        self.assertFalse((Path(prepared['source_root'])/'.git').exists())
        self.assertTrue((Path(installed['source_root'])/'.git').exists())
        # No fixed source count: another approved code file needs descriptors,
        # actual Git/index and byte qualification, not a literal member count.
        self.assertEqual(prepared['files'],len(self.fixture.files))

    def test_unapproved_extra_source_and_fake_prepared_git_refuse(self):
        for fault in ('extra','missing','bytes','git'):
            with self.subTest(fault=fault):
                package,schema=self.source_package('prepared-'+fault)
                root=Path(package['locations']['prepared_source_root'])
                if fault=='extra': (root/'unapproved.py').write_bytes(b'unapproved import')
                elif fault=='missing': (root/'tools/delivery/native_adoption_validation_settings.py').unlink()
                elif fault=='bytes': (root/'tools/delivery/producer.py').write_bytes(b'drift')
                else: (root/'.git').mkdir()
                with self.assertRaises(ValueError): adoption.qualify_source_package(package,stage='prepared',schema=schema)

    def test_intake_phase_selects_exact_unit_not_first_and_never_invents_generation(self):
        f=self.fixture
        units=[dict(identifier='NATIVE-A',project_id=f.project,role='source-author',generation=None),
               dict(identifier='RETAINED-B',project_id=f.project,role='source-author',generation='b'*64)]
        f.facts['original_units']=units;f.seal()
        settings=f.put('canonical-settings.json',dict(fixture='sealed settings, no actor claim'))
        unit_ref=f.put('selected-unit.json',units[1])
        phase=dict(version=1,kind='native-adoption-phase-v1',operation=f.operation_ref,phase='intake',
                   proofs=dict(consumer_settings=settings,selected_original_unit=unit_ref))
        phase_ref=f.put('intake-phase.json',phase)
        trusted=replace(self.trusted(),operation=f.operation_ref,phase=phase_ref)
        proof=dict(version=1,kind='native-adoption-original-intake-proof-v1',operation=f.operation_ref,
            original_unit=units[1],actor=dict(uid=1000),read_only=True,no_replay=True,no_input_rewrite=True)
        raw=adoption.wire(proof)+b'\n';calls=[]
        def pinned(ref):
            path=Path(ref['path']);return path.read_bytes() if path.is_file() else b'approved'
        def run(args,**kwargs):
            calls.append((args,kwargs));return SimpleNamespace(returncode=0,stdout=raw,stderr=b'')
        with patch.object(adoption,'_guard_protected',side_effect=pinned), \
             patch.object(adoption.os,'getuid',return_value=0),patch.object(adoption.os,'geteuid',return_value=0), \
             patch.object(adoption.subprocess,'run',side_effect=run):
            result=adoption.consumer_transport(trusted,adoption._guard_digest(asdict(trusted)))
        self.assertEqual(result,raw)
        self.assertEqual(json.loads(calls[0][1]['input']),dict(operation_ref=f.operation_ref,phase_ref=phase_ref))
        self.assertEqual(json.loads(result)['original_unit']['identifier'],'RETAINED-B')
        self.assertIsNone(f.facts['original_units'][0]['generation'])
        phase['proofs']['selected_original_unit']=f.put('native-unit-selection.json',units[0])
        native_phase=f.put('native-intake-phase.json',phase)
        native_guard=replace(trusted,phase=native_phase)
        with patch.object(adoption,'_guard_protected',side_effect=pinned), \
             patch.object(adoption.os,'getuid',return_value=0),patch.object(adoption.os,'geteuid',return_value=0), \
             patch.object(adoption.subprocess,'run') as run:
            with self.assertRaisesRegex(ValueError,'retained_intake_generation_required'):
                adoption.consumer_transport(native_guard,adoption._guard_digest(asdict(native_guard)))
        run.assert_not_called()
        phase['proofs'].pop('selected_original_unit')
        missing=f.put('missing-intake-selection.json',phase);trusted=replace(trusted,phase=missing)
        with patch.object(adoption,'_guard_protected',side_effect=pinned), \
             patch.object(adoption.os,'getuid',return_value=0),patch.object(adoption.os,'geteuid',return_value=0), \
             patch.object(adoption.subprocess,'run') as run:
            with self.assertRaisesRegex(ValueError,'selected_original_unit_required'):
                adoption.consumer_transport(trusted,adoption._guard_digest(asdict(trusted)))
        run.assert_not_called()

    def test_root_kernel_observes_actual_temp_locks_leases_and_scoped_processes(self):
        from contextlib import ExitStack
        f=self.fixture;runtime=self.root/'runtime';runtime.mkdir();pool=self.root/'pool';pool.mkdir()
        database=pool/'state.sqlite'
        with adoption.sqlite3.connect(database) as db:
            db.execute('CREATE TABLE leases (id TEXT,status TEXT)');db.execute("INSERT INTO leases VALUES ('original','finished')")
        (runtime/'capacity-policy.json').write_bytes(adoption.wire(dict(symphony=dict(pool_path=str(pool)))))
        (runtime/'capacity-policy.json').chmod(0o600)
        state=self.root/'publisher-state';(state/'integration').mkdir(parents=True)
        locks=(runtime.parent/'coordinator.lock',runtime/'coordinator.lock',state/'integration/repository-owner.lock')
        fds=[]
        for index,path in enumerate(locks):
            path.write_bytes(b'');path.chmod(0o664 if index<2 else 0o600)
            fd=os.open(path,os.O_RDWR);fds.append(fd);self.addCleanup(os.close,fd)
        mutable=adoption._BoundMutableData(str(runtime),str(self.root))
        for path in locks[:2]:mutable.allow(path,'lock')
        mutable.allow(runtime/'capacity-policy.json','capacity')
        mutable.capacity_sha256=adoption.digest((runtime/'capacity-policy.json').read_bytes())
        package=f.value(f.operation['source_package']);package['locations'].update(
            installed_runtime_root=str(runtime),installed_source_root=str(self.root/'source'))
        f.operation['source_package']=f.put('kernel-package.json',package)
        f.operation_ref=f.put('operation.json',f.operation)
        phase=f.put('kernel-phase.json',dict(version=1,kind='native-adoption-phase-v1',operation=f.operation_ref,phase='apply',proofs={}))
        trusted=replace(self.trusted(),operation=f.operation_ref,phase=phase)
        proc=self.root/'proc';proc.mkdir();cq=proc/'101';cq.mkdir()
        (cq/'cmdline').write_bytes(b'/usr/bin/python\0/home/user/src/cq/tools/worker.py\0')
        cwd=self.root/'cq';cwd.mkdir();(cq/'cwd').symlink_to(cwd,target_is_directory=True)
        cgroup=self.root/'cgroup';group=cgroup/'system.slice/offmenu-stokowski-current.service';group.mkdir(parents=True)
        (group/'cgroup.procs').write_bytes(b'')
        real_fstat=os.fstat;real_lstat=Path.lstat
        def root_info(info):
            values=list(info);values[4]=0;return os.stat_result(values)
        def fstat(fd): return root_info(real_fstat(fd)) if fd==fds[2] else real_fstat(fd)
        def lstat(path,*args,**kwargs):
            info=real_lstat(path,*args,**kwargs);return root_info(info) if path==locks[2] else info
        def pinned(ref):
            path=Path(ref['path'])
            return path.read_bytes() if ref['path'].startswith(str(self.root)) and path.is_file() else b'approved'
        response=SimpleNamespace(returncode=0,stdout=b'MainPID=0\nActiveState=inactive\nSubState=dead\nControlGroup=/system.slice/offmenu-stokowski-current.service\n',stderr=b'')
        with ExitStack() as context:
            for target,name,value in ((adoption,'_guard_protected',pinned),(adoption.os,'getuid',lambda:0),
                (adoption.os,'geteuid',lambda:0),(adoption.os,'fstat',fstat),
                (adoption.subprocess,'run',lambda *a,**k:response)):
                context.enter_context(patch.object(target,name,side_effect=value))
            context.enter_context(patch.object(Path,'lstat',autospec=True,side_effect=lstat))
            for name,value in (('STATE',str(state)),('_KERNEL_PROC',proc),('_KERNEL_CGROUP',cgroup)):
                context.enter_context(patch.object(adoption,name,value))
            observation=adoption.root_kernel_observation(trusted,adoption._guard_digest(asdict(trusted)),tuple(fds),mutable_data=mutable)
            self.assertEqual(observation['actor_uid'],0);self.assertEqual(len(observation['locks']),3)
            self.assertEqual([row['uid'] for row in observation['locks']],[1000,1000,0])
            self.assertEqual(observation['owned_pids'],[]) # CQ is not this runtime/service.
            (cq/'cmdline').write_bytes(('/usr/bin/python\0'+str(self.root/'source/tools/delivery/worker.py')+'\0').encode())
            with self.assertRaisesRegex(ValueError,'actual_descendants_locks_or_freshness'):
                adoption.root_kernel_observation(trusted,adoption._guard_digest(asdict(trusted)),tuple(fds),mutable_data=mutable)
            (cq/'cmdline').write_bytes(b'/usr/bin/python\0/home/user/src/cq/tools/worker.py\0')
            with adoption.sqlite3.connect(database) as db: db.execute("UPDATE leases SET status='uncertain'")
            with self.assertRaisesRegex(ValueError,'actual_pool_inflight_or_unknown'):
                adoption.root_kernel_observation(trusted,adoption._guard_digest(asdict(trusted)),tuple(fds),mutable_data=mutable)

    def test_render_references_exact_git_backed_file_unchanged_across_operations(self):
        f=self.fixture;repo=self.root/'git';relative='tools/delivery/native_adoption_operator.py'
        raw=Path(adoption.__file__).read_bytes();(repo/relative).write_bytes(raw)
        def git(*args):
            return subprocess.check_output(['/usr/bin/git','-c','core.hooksPath=/dev/null','-c','commit.gpgsign=false',
                '-c','user.name=Fixture','-c','user.email=fixture@example.invalid','-C',str(repo),*args],stderr=subprocess.DEVNULL)
        git('add',relative);git('commit','-qm','Exact standalone operator source')
        source=dict(head=git('rev-parse','HEAD').decode().strip(),tree=git('rev-parse','HEAD^{tree}').decode().strip())
        f.operation['target']=source;f.operation['mechanism_pins']['operator']=adoption.digest(raw)
        package=f.value(f.operation['source_package']);package['source']=source;package['files'][relative]=adoption.digest(raw)
        evidence=f.value(package['git_evidence']);evidence['source']=source
        package['git_evidence']=f.put('render-git-evidence.json',evidence)
        f.operation['source_package']=f.put('render-package.json',package)
        outputs=[]
        for identity in ('c'*64,'d'*64):
            f.operation['operation_id']=identity;op=f.put('render-operation-'+identity+'.json',f.operation)
            phase=f.put('render-phase-'+identity+'.json',dict(version=1,kind='native-adoption-phase-v1',operation=op,phase='describe',proofs={}))
            outputs.append(adoption.render(op,phase))
        self.assertEqual(outputs[0]['program'],outputs[1]['program'])
        self.assertEqual(Path(outputs[0]['program']['path']).read_bytes(),raw)
        self.assertFalse(outputs[0]['executed']);self.assertEqual(outputs[0]['Root_flags'],['-I','-S','-B'])
        with patch.object(adoption.os,'getuid',return_value=0):
            with self.assertRaisesRegex(ValueError,'UID1000_render_only'): adoption.render(op,phase)

    def test_standalone_file_has_only_stdlib_top_level_imports(self):
        tree=ast.parse(Path(adoption.__file__).read_text())
        allowed={'argparse','ast','contextlib','copy','ctypes','dataclasses','fcntl','sqlite3','time','datetime','hashlib','json','os','signal',
                 'pathlib','re','stat','subprocess','sys'}
        imports=set()
        for node in tree.body:
            if isinstance(node,ast.Import):imports.update(alias.name for alias in node.names)
            elif isinstance(node,ast.ImportFrom):imports.add(node.module)
        self.assertLessEqual(imports,allowed)
        # Application imports remain behind actual fixed UID1000 functions;
        # Root executes this SAME file with -I -S -B, not an app trampoline.
        self.assertNotIn('native_harness_upgrade',imports)

    def test_automatic_guard_failure_precedes_any_host_effect(self):
        fixture=TransactionFlowTests(methodName='runTest');fixture.setUp();self.addCleanup(fixture.doCleanups)
        with patch.object(adoption,'native_adoption_guard',side_effect=ValueError('changed_pending_record')) as guard:
            with self.assertRaisesRegex(ValueError,'changed_pending_record'):
                adoption._root_transaction(fixture.context)
        guard.assert_called_once()
        self.assertNotIn('stop',fixture.events);self.assertNotIn('stage-source',fixture.events)
        self.assertFalse(adoption._root_operation_path(fixture.context,'attempt.json').exists())

    def test_locked_mutation_boundary_rechecks_automatic_guard(self):
        fixture=TransactionFlowTests(methodName='runTest');fixture.setUp();self.addCleanup(fixture.doCleanups)
        adoption._root_transaction(fixture.context)
        self.assertEqual(fixture.events.count('guard'),3)
        self.assertEqual(fixture.events[fixture.events.index('stop')-1],'guard')
        self.assertEqual(fixture.events[fixture.events.index('start')-1],'guard')
        self.assertLess(fixture.events.index('store:attempt.json'),fixture.events.index('stop'))


class StandaloneActorProtocolTests(unittest.TestCase):
    """Fixed child protocol seams; no host actors, locks or publisher writes."""
    def setUp(self):
        self.operation_ref=dict(path='/sealed/op.json',sha256='1'*64)
        self.phase_ref=dict(path='/sealed/prepared.json',sha256='2'*64)
        self.python=dict(path='/sealed/python',sha256='3'*64)
        self.phase=dict(version=1,kind='native-adoption-phase-v1',operation=self.operation_ref,phase='prepared',proofs={})
        self.operation=dict(operation_id='e'*64,baseline=dict(head='a'*40,tree='b'*40),target=dict(head='c'*40,tree='d'*40))
        self.cap=SimpleNamespace(operation=self.operation_ref,phase=self.phase_ref,python=self.python,source_root='/sealed/source')
        self.context=dict(operation=self.operation,phase=self.phase,guard=self.cap,guard_pin='4'*64,
            directory=Path('/sealed/artifacts'),proposal=dict(publisher_patch=dict(path='/sealed/platform',sha256='9'*64)),
            package=dict(locations=dict(prepared_runtime_root='/sealed/prepared-runtime',installed_runtime_root='/installed/runtime',
                         artifact_root='/sealed/artifacts'),
                         files={'tools/delivery/protected_publisher_install.py':'8'*64}))
        self.sample=dict(version=1,kind='native-adoption-python-sample-v1',operation=self.operation_ref,
            actor=dict(role='consumer',uid=1000,gid=1000),observed_at='2026-11-05T01:00:00+00:00',
            executable=self.python,prefix='/sealed/venv',base_prefix='/usr',
            version_info=dict(major=3,minor=12,micro=0,releaselevel='final',serial=0),
            isolation_flags=['-I','-B'],dependency_pins={'lib/example.py':'a'*64},runtime_root='/sealed/prepared-runtime')
        self.records={self.phase_ref['path']:self.phase}
        def protected(ref):
            if ref['path'] in self.records:return adoption.wire(self.records[ref['path']])+b'\n'
            return b'pinned source bytes'
        for item in (patch.object(adoption,'_root_cap_for_phase',return_value=(self.cap,'4'*64)),
                     patch.object(adoption,'_guard_preflight',return_value=(self.operation,Path('/sealed/source'))),
                     patch.object(adoption,'_guard_protected',side_effect=protected),
                     patch.object(adoption,'_root_fresh'),
                     patch.object(adoption,'_actor_sibling_directory',return_value=Path('/sealed/consumer')),
                     patch.object(adoption.os,'getuid',return_value=0)):
            item.start();self.addCleanup(item.stop)

    def run_probe(self, sample=None, **process_fields):
        raw=json.dumps(self.sample if sample is None else sample,indent=2).encode()+b'\n'
        process=SimpleNamespace(pid=4242,returncode=0,communicate=lambda **kwargs:(raw,b''),**process_fields)
        with patch.object(adoption.subprocess,'Popen',return_value=process) as start:
            result=adoption._root_probe(self.context,self.phase_ref,'python')
        return result,start.call_args,raw

    def test_python_probe_fixed_actor_wire_and_exact_raw_hash_domains(self):
        (sample,raw,transport),call,original=self.run_probe()
        self.assertEqual(raw,original);self.assertEqual(sample,self.sample)
        self.assertEqual(call.args[0],['/usr/bin/setpriv','--reuid=1000','--regid=1000','--clear-groups',
            '/sealed/python','-I','-B','/sealed/consumer/native_adoption_validation_settings.py','--probe-python'])
        self.assertEqual(transport,dict(root_actor_uid=0,process_pid=4242,exit_code=0,
            submitted_payload_sha256=adoption.digest(adoption.wire(dict(operation_ref=self.operation_ref,phase_ref=self.phase_ref))+b'\n'),
            evidence_sha256=adoption.digest(original)))

    def test_probe_cannot_claim_root_transport_wrong_operation_or_interpreter(self):
        for key,value in [('transport',{}),('actor',dict(role='root',uid=0,gid=0)),
                          ('operation',dict(path='/other/op',sha256='5'*64)),
                          ('executable',dict(path='/other/python',sha256='3'*64))]:
            sample=copy.deepcopy(self.sample);sample[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):self.run_probe(sample)

    def test_probe_nonzero_stderr_and_timeout_hold_without_proof(self):
        for status,errors in [(1,b''),(0,b'warning')]:
            process=SimpleNamespace(pid=4242,returncode=status,communicate=lambda **kwargs:(adoption.wire(self.sample),errors))
            with patch.object(adoption.subprocess,'Popen',return_value=process),self.assertRaisesRegex(ValueError,'actual_actor_refused'):
                adoption._root_probe(self.context,self.phase_ref,'python')
        from unittest.mock import Mock
        process=Mock(pid=4242,returncode=-9)
        process.communicate.side_effect=[subprocess.TimeoutExpired('fixed-child',120),(b'',b'')]
        with patch.object(adoption.subprocess,'Popen',return_value=process),self.assertRaisesRegex(ValueError,'actual_actor_timeout'):
            adoption._root_probe(self.context,self.phase_ref,'python')
        process.kill.assert_called_once_with()

    def test_python_seal_retains_actual_sample_without_self_or_future_phase_ref(self):
        raw=json.dumps(self.sample,indent=2).encode()+b'\n';stored={}
        def save(directory,label,data):
            stored[label]=data
            return dict(path=str(directory/(label+'.json')),sha256=adoption.digest(data))
        with patch.object(adoption,'_root_probe',return_value=(self.sample,raw,dict(process_pid=4242))),\
             patch.object(adoption,'_root_evidence_bytes',side_effect=save):
            ref=adoption._root_seal_probe(self.context,self.phase_ref,'python')
        proof=adoption.record(stored['python-proof'])
        self.assertEqual(stored['python-sample'],raw)
        self.assertEqual(proof['kind'],'native-adoption-python-proof-v1')
        self.assertEqual(proof['evidence']['sha256'],adoption.digest(raw))
        self.assertNotIn('phase',proof);self.assertEqual(ref['sha256'],adoption.digest(stored['python-proof']))

    def test_slot_closed_five_key_wire_actual_fds_and_source_pinned_stdlib_child(self):
        self.phase['phase']='apply';before=dict(path='/sealed/artifacts/before.json',sha256='7'*64)
        attempt=dict(version=1,kind='native-adoption-attempt-v1',operation=self.operation_ref,phase=self.phase_ref)
        attempt.update(publisher_before=before,publisher_target=self.context['proposal']['publisher_patch'])
        self.records[before['path']]=dict(opaque='old bytes')
        result=dict(status='platform-slot-replaced',effects=True,sha256='9'*64)
        with patch.object(adoption,'read_actual',return_value=adoption.wire(attempt)),\
             patch.object(adoption,'_root_boundary') as boundary,\
             patch.object(adoption.subprocess,'run',return_value=SimpleNamespace(returncode=0,stdout=adoption.wire(result),stderr=b'')) as run:
            self.assertEqual(adoption._root_replace_platform(self.context,(7,8,9),before),result)
        boundary.assert_called_once_with(self.context,(7,8,9))
        self.assertEqual(run.call_args.args[0],['/sealed/python','-I','-S','-B',
            '/sealed/source/tools/delivery/protected_publisher_install.py','--replace-platform-slot'])
        self.assertEqual(run.call_args.kwargs['pass_fds'],(7,8,9))
        payload=adoption.record(run.call_args.kwargs['input'])
        self.assertEqual(set(payload),{'operation_ref','phase_ref','expected_before_sha256','before_evidence_ref','lock_fds'})
        self.assertEqual(payload['expected_before_sha256'],adoption.digest(adoption.wire(dict(opaque='old bytes'))+b'\n'))
        self.assertEqual(run.call_args.kwargs['input'],adoption.wire(payload)+b'\n')

    def runtime_sample(self):
        ref=lambda name:dict(path='/sealed/'+name,sha256='a'*64)
        self.phase['proofs']['python']=ref('python-proof')
        proposal=self.context['proposal']
        proposal.update(selected_header=ref('header'),configuration=ref('configuration'),
                        target_state=ref('state'),target_selection=ref('selections'))
        selected={'UIF-161':dict(binding=dict(owner='fixture'),context={})}
        selected_fp=adoption.fingerprint(selected['UIF-161'])
        self.records[proposal['target_selection']['path']]=selected
        self.records[proposal['selected_header']['path']]=dict(selected_identifiers=['UIF-161'],
            rows=[dict(identifier='UIF-161',before_fingerprint=selected_fp,after_fingerprint=selected_fp)])
        observation=dict(purpose='current-context-validation',authority=ref('authority'),original_identity=ref('identity'),
            original_source=ref('original-source'),observer_source=self.operation['target'],
            context_source=dict(head=None,source_sha256=None),
            readers={name:dict(outcome='not-executed',reason=None) for name in ('selection','context','unit')})
        installed_observation=copy.deepcopy(observation)
        installed_observation['readers']={name:dict(outcome='returned',reason=None) for name in ('selection','context','unit')}
        baseline_observation=dict(installed_observation,observer_source=self.operation['baseline'])
        self.operation['current_facts']=ref('facts')
        self.records[ref('facts')['path']]=dict(authority=ref('authority'),original_units=[dict(identifier='UIF-161',
            identityRef=ref('identity'),sourceRef=ref('original-source'))],semantic_consumers=[{}]*5+[
            dict(id=adoption.CONSUMERS[5][0],role=adoption.CONSUMERS[5][1],
                current=dict(recovery=dict(selected_readback={'UIF-161':baseline_observation})),
                required=dict(recovery=dict(selected_readback=dict(prepared={'UIF-161':observation},
                    installed={'UIF-161':installed_observation}))))])
        self.context['package']['locations']['prepared_source_root']='/sealed/source'
        binding=dict(schema='protected-current-owner-v1',runtime='/installed/runtime',source_root='/installed/source',
            config_sha256='a'*64,catalog_sha256='b'*64,python_sha256=self.python['sha256'])
        binding_ref=ref('binding');self.records[binding_ref['path']]=binding
        return dict(version=1,kind='native-adoption-runtime-sample-v1',operation=self.operation_ref,stage='prepared',
            actor=self.sample['actor'],observed_at=self.sample['observed_at'],configuration=proposal['configuration'],
            source=self.operation['target'],source_root='/sealed/source',runtime_root='/sealed/prepared-runtime',
            install_root='/sealed/venv',python=self.phase['proofs']['python'],binding_observation=binding_ref,binding_value=binding,
            git_evidence=dict(version=1,kind='native-adoption-git-evidence-v1',source=self.operation['target'],
                              repository='/sealed/git',source_root='/sealed/source'),
            import_closure=dict(version=1,kind='native-adoption-import-closure-v1',source=self.operation['target'],files={'test.py':'b'*64}),
            full_state=proposal['target_state'],selections=proposal['target_selection'],
            selected_records=selected,selection_measurements={'UIF-161':dict(record_fingerprint=selected_fp,
                reader='prepared-target-selection-bytes',observed=proposal['target_selection'],observation=observation)},
            state_before_sha256='a'*64,state_after_sha256='a'*64,mode='prepared-static-only',apis=[])

    def test_runtime_probe_requires_measured_selections_and_actual_reader_mode(self):
        sample=self.runtime_sample()
        def probe(value):
            process=SimpleNamespace(pid=4242,returncode=0,communicate=lambda **kwargs:(adoption.wire(value)+b'\n',b''))
            with patch.object(adoption.subprocess,'Popen',return_value=process):
                return adoption._root_probe(self.context,self.phase_ref,'runtime')
        self.assertEqual(probe(sample)[0],sample)
        for key,value in [('apis',['CurrentWork.guard()']),('state_after_sha256','f'*64),
                          ('selections',dict(path='/wrong/selection',sha256='f'*64)),
                          ('selected_records',{}),('selection_measurements',{})]:
            bad=copy.deepcopy(sample);bad[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):probe(bad)
        bad=copy.deepcopy(sample);del bad['selections']
        with self.assertRaisesRegex(ValueError,'closed_actual_sample'):probe(bad)

    def test_runtime_probe_rejects_selection_fingerprint_or_reader_claims(self):
        sample=self.runtime_sample()
        for field,value in [('record_fingerprint','f'*64),('reader','CurrentWork._native_harness_selection(primary=True)'),
                            ('observed',dict(path='/invented/selection',sha256='f'*64))]:
            bad=copy.deepcopy(sample);bad['selection_measurements']['UIF-161'][field]=value
            process=SimpleNamespace(pid=4242,returncode=0,communicate=lambda **kwargs:(adoption.wire(bad)+b'\n',b''))
            with self.subTest(field=field),patch.object(adoption.subprocess,'Popen',return_value=process),self.assertRaises(ValueError):
                adoption._root_probe(self.context,self.phase_ref,'runtime')

    def test_installed_probe_reopens_actual_measured_selection_bytes(self):
        sample=self.runtime_sample();self.phase['phase']='installed'
        self.phase['proofs']['kernel_before']=dict(path='/sealed/kernel-before',sha256='e'*64)
        sample.update(stage='installed',source_root='/installed/source',runtime_root='/installed/runtime',
            mode='actual-current-work',apis=['stokowski_adapter.CurrentWork(read_only=True)',
                'CurrentWork.guard()','stokowski_adapter.current_config'])
        self.context['package']['locations']['installed_source_root']='/installed/source'
        sample['git_evidence']['source_root']='/installed/source'
        with tempfile.TemporaryDirectory() as temporary:
            path=Path(temporary)/'selected.json';path.write_bytes(adoption.wire(sample['selected_records']['UIF-161'])+b'\n')
            observed=dict(path=str(path),sha256=adoption.digest(path.read_bytes()))
            sample['selection_measurements']['UIF-161'].update(observed=observed,
                reader='CurrentWork.readonly-selected-context-unit',observation=copy.deepcopy(
                    self.records[self.operation['current_facts']['path']]['semantic_consumers'][5]['required']['recovery']['selected_readback']['installed']['UIF-161']))
            process=SimpleNamespace(pid=4242,returncode=0,communicate=lambda **kwargs:(adoption.wire(sample)+b'\n',b''))
            with patch.object(adoption.subprocess,'Popen',return_value=process),\
                 patch.object(adoption,'_root_cut_state',return_value=sample['full_state']):
                self.assertEqual(adoption._root_probe(self.context,self.phase_ref,'runtime')[0],sample)
                path.write_bytes(b'{"changed":true}\n')
                with self.assertRaises(ValueError):adoption._root_probe(self.context,self.phase_ref,'runtime')

    def test_runtime_seal_uses_current_work_carrier_and_keeps_raw_measurement(self):
        sample=self.runtime_sample();raw=json.dumps(sample,indent=2).encode()+b'\n';stored={}
        def save(directory,label,data):
            stored[label]=data
            return dict(path=str(directory/(label+'.json')),sha256=adoption.digest(data))
        with patch.object(adoption,'_root_probe',return_value=(sample,raw,dict(process_pid=4242))),\
             patch.object(adoption,'_root_evidence_bytes',side_effect=save):
            adoption._root_seal_probe(self.context,self.phase_ref,'runtime')
        proof=adoption.record(stored['runtime-proof']);readback=adoption.record(stored['runtime-current-work'])
        self.assertEqual(stored['runtime-sample'],raw)
        self.assertEqual(proof['evidence'],dict(path='/sealed/artifacts/runtime-current-work.json',
            sha256=adoption.digest(stored['runtime-current-work'])))
        self.assertEqual(readback['evidence']['sha256'],adoption.digest(raw))
        self.assertEqual(readback['selections'],sample['selections'])
        self.assertEqual(readback['actor'],dict(uid=1000));self.assertEqual(readback['apis'],[])
        schema_path=os.environ.get('OFFMENU_CANONICAL_V1_SCHEMA_SOURCE')
        if schema_path:
            from jsonschema import Draft202012Validator
            schema=json.loads(Path(schema_path).read_text())
            for name,value in [('runtimeProof',proof),('currentWorkReadback',readback)]:
                Draft202012Validator({'$defs':schema['$defs'],'$ref':'#/$defs/'+name}).validate(value)

    def test_slot_missing_original_intent_or_duplicate_fds_never_spawns(self):
        self.phase['phase']='apply';before=dict(path='/sealed/artifacts/before.json',sha256='7'*64)
        attempt=dict(version=1,kind='native-adoption-attempt-v1',operation=self.operation_ref,phase=self.phase_ref)
        attempt.update(publisher_before=before,publisher_target=self.context['proposal']['publisher_patch'])
        with patch.object(adoption,'read_actual',return_value=adoption.wire(attempt)),\
             patch.object(adoption.subprocess,'run') as run,self.assertRaisesRegex(ValueError,'inherited_lock'):
            adoption._root_replace_platform(self.context,(7,7,9),before)
        run.assert_not_called()
        attempt['operation']=dict(path='/wrong/op',sha256='a'*64)
        with patch.object(adoption,'read_actual',return_value=adoption.wire(attempt)),\
             patch.object(adoption.subprocess,'run') as run,self.assertRaisesRegex(ValueError,'original_platform_effect_intent'):
            adoption._root_replace_platform(self.context,(7,8,9),before)
        run.assert_not_called()


    def test_bootstrap_phases_only_reference_earlier_actual_proofs(self):
        phases={};events=[]
        def phase(context,stage,*,proofs):
            value=dict(version=1,kind='native-adoption-phase-v1',operation=self.operation_ref,phase=stage,proofs=proofs)
            ref=dict(path='/sealed/phase-'+adoption.fingerprint(value),sha256=adoption.fingerprint(value))
            phases[ref['path']]=value;return ref
        def seal(context,ref,mode):
            current=phases[ref['path']];events.append(mode)
            self.assertEqual(set(current['proofs']),set() if mode=='python' else {'python'})
            return dict(path='/sealed/'+mode+'-proof',sha256=('a' if mode=='python' else 'b')*64)
        def capture(cap,pin):
            events.append('publisher')
            self.assertEqual(set(phases[cap.phase['path']]['proofs']),{'python','runtime'})
            return dict(stage=dict(path='/sealed/root-stage',sha256='c'*64))
        def settings(context,ref):
            events.append('settings');proofs=phases[ref['path']]['proofs']
            self.assertEqual(proofs['stage_capture'],dict(path='/sealed/root-stage',sha256='c'*64))
            self.assertEqual(set(proofs),{'python','runtime','stage_capture'})
            return dict(path='/sealed/settings',sha256='d'*64)
        def cap(context,ref):return SimpleNamespace(phase=ref),'4'*64
        with patch.object(adoption,'_root_prepared_binding') as binding,\
             patch.object(adoption,'_root_phase',side_effect=phase),\
             patch.object(adoption,'_root_seal_probe',side_effect=seal),\
             patch.object(adoption,'_root_cap_for_phase',side_effect=cap),\
             patch.object(adoption,'capture_publisher_observation',side_effect=capture),\
             patch.object(adoption,'_root_build_settings',side_effect=settings):
            result=adoption._root_stage_inputs(self.context,'prepared')
        binding.assert_called_once_with(self.context,dict(path='/sealed/python-proof',sha256='a'*64))
        self.assertEqual(events,['python','runtime','publisher','settings'])
        self.assertEqual(set(result['proofs']),{'python','runtime','stage_capture','consumer_settings'})
        self.assertTrue(all(value['operation']==self.operation_ref for value in phases.values()))

    def test_installed_bootstrap_and_both_consumers_preserve_identical_kernel_before(self):
        kernel=dict(path='/sealed/kernel',sha256='e'*64);phases=[]
        def phase(context,purpose,**kwargs):
            value=dict(operation=self.operation_ref,phase=purpose,proofs=kwargs['proofs'])
            ref=dict(path='/sealed/phase-'+str(len(phases)),sha256=adoption.fingerprint(value))
            self.records[ref['path']]=value;phases.append(value);return ref
        python=dict(path='/sealed/python-proof',sha256='a'*64)
        runtime=dict(path='/sealed/runtime-proof',sha256='b'*64)
        evidence=dict(path='/sealed/current-work',sha256='c'*64)
        self.records[runtime['path']]=dict(evidence=evidence)
        selected=dict(path='/sealed/unit',sha256='d'*64);self.records[selected['path']]=dict(original='unit')
        def seal(context,ref,mode):return python if mode=='python' else runtime
        def cap(context,ref):return SimpleNamespace(phase=ref),'4'*64
        def transport(cap,pin):
            current=self.records[cap.phase['path']]
            result=dict(operation=self.operation_ref,stage='installed',current_work=evidence,observed_at=self.sample['observed_at'])
            if current['phase']=='intake':
                result.update(original_unit=self.records[selected['path']],read_only=True,no_replay=True,no_input_rewrite=True)
            else:
                result.update(source=self.operation['target'],selected_header=self.context['proposal']['selected_header'],
                    publisher_observation=dict(path='/sealed/publisher',sha256='1'*64),
                    consumers=[dict(id=identifier,role=role) for identifier,role in adoption.CONSUMERS])
            return adoption.wire(result)+b'\n'
        self.context['proposal']['selected_header']=dict(path='/sealed/header',sha256='5'*64)
        with patch.object(adoption,'_root_phase',side_effect=phase),patch.object(adoption,'_root_cut_state') as materialize,\
             patch.object(adoption,'_root_seal_probe',side_effect=seal),patch.object(adoption,'_root_cap_for_phase',side_effect=cap),\
             patch.object(adoption,'capture_publisher_observation',return_value=dict(stage=dict(path='/sealed/stage',sha256='6'*64),\
                 observation=dict(path='/sealed/publisher',sha256='1'*64))),\
             patch.object(adoption,'_root_build_settings',return_value=dict(path='/sealed/settings',sha256='7'*64)),\
             patch.object(adoption,'consumer_transport',side_effect=transport),\
             patch.object(adoption,'_root_evidence_bytes',return_value=dict(path='/sealed/consumer-proof',sha256='8'*64)):
            inputs=adoption._root_stage_inputs(self.context,'installed',kernel_before=kernel)
            adoption._root_consumer_result(self.context,inputs)
            adoption._root_consumer_result(self.context,inputs,original=dict(path='/sealed/prior-F',sha256='9'*64),selected=selected)
        materialize.assert_called_once_with(self.context,kernel,'installed')
        self.assertEqual([p['phase'] for p in phases],['installed']*4+['validate','intake'])
        self.assertTrue(all(p['proofs']['kernel_before']==kernel for p in phases))
        self.assertEqual(phases[-1]['proofs']['original_intake']['path'],'/sealed/prior-F')

    def test_staged_source_has_actual_git_epoch_index_bytes_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);repository=root/'objects-repository';repository.mkdir()
            def git(*args):
                return subprocess.check_output(['/usr/bin/git','-c','core.hooksPath=/dev/null',
                    '-c','commit.gpgsign=false','-c','user.name=Fixture','-c','user.email=fixture@example.invalid',
                    '-C',str(repository),*args],stderr=subprocess.DEVNULL).decode().strip()
            git('init','-q');(repository/'sample.py').write_bytes(b'print("fixture")\n')
            git('add','sample.py');git('commit','-qm','source fixture')
            source=dict(head=git('rev-parse','HEAD'),tree=git('rev-parse','HEAD^{tree}'))
            prepared=root/'prepared';prepared.mkdir();(prepared/'sample.py').write_bytes((repository/'sample.py').read_bytes())
            pin=adoption.digest((prepared/'sample.py').read_bytes());installed=root/'source'
            refs={'git':dict(repository=str(repository)), 'index':dict(files={'sample.py':dict(mode='100644')})}
            context=dict(operation=dict(operation_id='fixture',target=source),package=dict(
                locations=dict(installed_source_root=str(installed),prepared_source_root=str(prepared)),
                git_evidence='git',git_index='index',files={'sample.py':pin}))
            def protected(ref):
                raw=Path(ref['path']).read_bytes();self.assertEqual(adoption.digest(raw),ref['sha256']);return raw
            def atomic(context,path,raw,**kwargs):
                self.assertTrue(kwargs['create']);self.assertFalse(path.exists())
                with path.open('xb') as stream:stream.write(raw)
                path.chmod(kwargs['mode'])
            with patch.object(adoption,'load',side_effect=lambda ref:refs[ref]),\
                 patch.object(adoption,'_root_directory'),patch.object(adoption,'root_custody'),\
                 patch.object(adoption,'_guard_protected',side_effect=protected),\
                 patch.object(adoption,'_root_atomic_file',side_effect=atomic),patch.object(adoption.os,'chown'):
                stage,backup=adoption._root_stage_source(context,dict(target=dict(policy=dict(source_branch='feature/fixture'))))
                self.assertFalse(backup.exists());self.assertEqual((stage/'sample.py').read_bytes(),(prepared/'sample.py').read_bytes())
                self.assertEqual(adoption._root_git(stage,'rev-parse','HEAD').decode().strip(),source['head'])
                self.assertEqual(adoption._root_git(stage,'write-tree').decode().strip(),source['tree'])
                with self.assertRaisesRegex(ValueError,'prior_source_stage_or_backup'):
                    adoption._root_stage_source(context,dict(target=dict(policy=dict(source_branch='feature/fixture'))))
            # Restore write access only to our temporary Git metadata for cleanup.
            for entry in (stage/'.git').rglob('*'):
                if entry.is_file():entry.chmod(0o600)

    def test_failed_measurement_never_builds_settings_or_produces_readiness(self):
        with patch.object(adoption,'_root_phase',return_value=self.phase_ref),\
             patch.object(adoption,'_root_seal_probe',side_effect=ValueError('unknown measurement')),\
             patch.object(adoption,'capture_publisher_observation') as publisher,\
             patch.object(adoption,'_root_build_settings') as settings,self.assertRaisesRegex(ValueError,'unknown measurement'):
            adoption._root_stage_inputs(self.context,'baseline')
        publisher.assert_not_called();settings.assert_not_called()

    def test_public_execute_context_refusal_precedes_any_partial_prefix(self):
        with patch.object(adoption.os,'geteuid',return_value=0),\
             patch.object(adoption,'_root_context',side_effect=ValueError('unqualified source or authority')) as context,\
             patch.object(adoption,'_root_store') as store,\
             patch.object(adoption.subprocess,'run') as run,\
             self.assertRaisesRegex(ValueError,'unqualified source or authority'):
            adoption.execute(self.operation_ref,self.phase_ref)
        context.assert_called_once_with(self.operation_ref,self.phase_ref);store.assert_not_called();run.assert_not_called()

    def test_public_execute_actor_and_phase_conflicts_refuse_before_transaction(self):
        for uid,euid in ((1000,1000),(1000,0),(0,1000)):
            with self.subTest(uid=uid,euid=euid),patch.object(adoption.os,'getuid',return_value=uid),\
                 patch.object(adoption.os,'geteuid',return_value=euid),patch.object(adoption,'_root_context') as context,\
                 self.assertRaisesRegex(ValueError,'Root_standalone_program_only'):
                adoption.execute(self.operation_ref,self.phase_ref)
            context.assert_not_called()
        for purpose in ('reconcile','installed','validate','unknown'):
            context=dict(guard=SimpleNamespace(operation=self.operation_ref,phase=self.phase_ref),phase=dict(phase=purpose))
            with self.subTest(purpose=purpose),patch.object(adoption.os,'geteuid',return_value=0),\
                 patch.object(adoption,'_root_context',return_value=context),patch.object(adoption,'_root_transaction') as transaction,\
                 self.assertRaisesRegex(ValueError,'Root_public_execution_phase'):
                adoption.execute(self.operation_ref,self.phase_ref)
            transaction.assert_not_called()

    def test_public_execute_prepare_uses_qualified_context_and_no_effect_branch(self):
        context=dict(guard=SimpleNamespace(operation=self.operation_ref,phase=self.phase_ref),
            operation=dict(operation_id='e'*64),phase=dict(phase='prepare'),directory=Path('/not-probed'))
        prepared=dict(path='/sealed/original-prepared',sha256='a'*64)
        with patch.object(adoption.os,'geteuid',return_value=0),patch.object(adoption,'_root_context',return_value=context),\
             patch.object(adoption.os.path,'lexists',return_value=False),\
             patch.object(adoption,'_root_prepare_transaction',return_value=({},prepared)) as prepare,\
             patch.object(adoption,'_root_service_action') as service:
            result=adoption.execute(self.operation_ref,self.phase_ref)
        prepare.assert_called_once_with(context);service.assert_not_called()
        self.assertEqual(result,dict(status='prepared-readonly',operation=self.operation_ref,prepared=prepared,effects=False))

    def test_public_execute_cannot_substitute_context_operation_or_phase(self):
        for field in ('operation','phase'):
            guard=SimpleNamespace(operation=self.operation_ref,phase=self.phase_ref)
            setattr(guard,field,dict(path='/sealed/other',sha256='f'*64))
            context=dict(guard=guard,phase=dict(phase='apply'))
            with self.subTest(field=field),patch.object(adoption.os,'geteuid',return_value=0),\
                 patch.object(adoption,'_root_context',return_value=context),patch.object(adoption,'_root_transaction') as transaction,\
                 self.assertRaisesRegex(ValueError,'Root_public_original_refs'):
                adoption.execute(self.operation_ref,self.phase_ref)
            transaction.assert_not_called()

    def test_publisher_source_retains_exact_before_bytes_before_replacement(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);target=root/'code.py';target.write_bytes(b'old source\n')
            closure=root/'closure.json';closure.write_bytes(b'opaque old closure\n')
            new=b'new source\n';before=target.read_bytes();old_closure=closure.read_bytes();events=[]
            context=dict(self.context);context['package']=dict(locations=dict(prepared_source_root='/sealed/source'),
                files={'code.py':adoption.digest(new)})
            plan=dict(root=root,closure_path=closure,before_sha256=adoption.digest(old_closure),
                before=dict(files={'code.py':adoption.digest(before)}),target=dict(fresh='closure'),paths=['code.py'])
            def preserve(directory,label,raw):events.append(('preserve',label,raw))
            def replace(context,path,raw,**kwargs):events.append(('replace',str(path),raw))
            with patch.object(adoption,'_root_boundary'),patch.object(adoption,'_root_directory'),\
                 patch.object(adoption,'_guard_protected',return_value=new),patch.object(adoption,'root_custody'),\
                 patch.object(Path,'lstat',return_value=SimpleNamespace(st_uid=0,st_gid=0,st_mode=0o100444)),\
                 patch.object(adoption,'_root_evidence_bytes',side_effect=preserve),\
                 patch.object(adoption,'_root_atomic_file',side_effect=replace):
                adoption._root_install_publisher_source(context,plan,(7,8,9))
            self.assertEqual(events[:3],[('preserve','publisher-before-closure',old_closure),
                ('preserve','publisher-before-source',before),('replace',str(target),new)])
            self.assertEqual(events[3][0:2],('replace',str(closure)))
            with patch.object(adoption,'_root_evidence_bytes',side_effect=ValueError('backup refused')),\
                 patch.object(adoption,'_root_boundary'),\
                 patch.object(adoption,'root_custody'),patch.object(adoption,'_root_atomic_file') as replace,\
                 self.assertRaisesRegex(ValueError,'backup refused'):
                adoption._root_install_publisher_source(context,plan,(7,8,9))
            replace.assert_not_called()
            with patch.object(adoption,'_root_boundary',side_effect=ValueError('guard held')),\
                 patch.object(adoption,'_root_evidence_bytes') as preserve,\
                 patch.object(adoption,'_root_atomic_file') as replace,self.assertRaisesRegex(ValueError,'guard held'):
                adoption._root_install_publisher_source(context,plan,(7,8,9))
            preserve.assert_not_called();replace.assert_not_called()

    def original_capture_fixture(self):
        ref=lambda name:dict(path='/sealed/'+name,sha256='a'*64)
        self.operation.update(source_package=ref('package'),current_facts=ref('facts'),
            mechanism_pins=dict(consumer_validator='b'*64))
        identity=ref('original-identity');source=ref('original-source')
        selected=dict(version=1,kind='native-adoption-original-unit-v1',identifier='UIF-150',
            project_id='11111111-1111-4111-8111-111111111111',role='retained',generation='c'*64,
            original_qualification=ref('original-qualification'),original_attempt=ref('original-attempt'),
            identityRef=identity,sourceRef=source)
        selected_ref=ref('selected-unit');runtime_ref=ref('baseline-runtime');work_ref=ref('baseline-current-work');settings_ref=ref('settings')
        self.records.update({selected_ref['path']:selected,identity['path']:dict(version=1,kind='native-adoption-unit-identity-v1',
            category='retained-intake',fingerprint='d'*64,evidence=ref('identity-evidence'),reader='stokowski_prepare.owner_policy_qualification_record'),
            source['path']:dict(repository='maldous/offmenu',head='e'*40,tree='f'*40,branch='bugfix/original',
                checkout='/original/checkout',ref=ref('original-acquisition'),accepted=dict(branch='develop',head='e'*40,tree='f'*40,evidence=ref('original-accepted'))),
            self.operation['current_facts']['path']:dict(original_units=[selected]),
            runtime_ref['path']:dict(version=1,kind='native-adoption-runtime-proof-v1',operation=self.operation_ref,
                stage='baseline',source=self.operation['baseline'],evidence=work_ref),
            work_ref['path']:dict(version=1,kind='native-adoption-current-work-readback-v1',operation=self.operation_ref,
                stage='baseline',source=self.operation['baseline'],actor=dict(uid=1000),observed_at=self.sample['observed_at'],
                mode='actual-current-work',apis=['stokowski_adapter.CurrentWork(read_only=True)','CurrentWork.guard()','stokowski_adapter.current_config']),
            settings_ref['path']:dict(version=1,kind='native-adoption-consumer-settings-v1',operation=self.operation_ref,
                source_package=self.operation['source_package'],stage='baseline',proofs=dict(runtime=runtime_ref))})
        self.phase.update(phase='intake',proofs=dict(consumer_settings=settings_ref,selected_original_unit=selected_ref))
        self.parts={name:dict(original=name) for name in ('spec','authority','intent','result','output','pool')}
        return selected,settings_ref,source

    def test_original_capture_fixed_flag_baseline_wire_and_raw_six_parts_not_proof(self):
        selected,settings_ref,source=self.original_capture_fixture();raw=json.dumps(self.parts,indent=2).encode()+b'\n'
        received=[];stored={}
        def communicate(**kwargs):received.append(kwargs['input']);return raw,b''
        process=SimpleNamespace(pid=2468,returncode=0,communicate=communicate)
        def store(directory,label,body):
            stored[label]=body;return dict(path=str(directory/(label+'.json')),sha256=adoption.digest(body))
        with patch.object(adoption.subprocess,'Popen',return_value=process) as start,\
             patch.object(adoption,'_root_evidence_bytes',side_effect=store):
            result=adoption._root_capture_original_sample(self.context,self.phase_ref)
        self.assertFalse(result['typed_proof_constructed']);self.assertFalse(result['effects'])
        self.assertEqual(received,[adoption.wire(dict(operation_ref=self.operation_ref,phase_ref=self.phase_ref))+b'\n'])
        self.assertEqual(start.call_args.args[0],['/usr/bin/setpriv','--reuid=1000','--regid=1000','--clear-groups',
            '/sealed/python','-I','-B','/sealed/consumer/native_adoption_consumer_validator.py','--capture-original'])
        self.assertEqual(stored['original-capture-sample'],raw)
        transport=adoption.record(stored['original-capture-transport'])
        self.assertEqual(transport['process_pid'],2468);self.assertEqual(transport['source'],self.operation['baseline'])
        self.assertEqual(transport['source_ref'],source);self.assertEqual(transport['evidence_sha256'],adoption.digest(raw))
        self.assertNotIn('original_intake',self.phase['proofs'])

    def test_original_capture_wrong_stage_source7_or_generation_holds_before_child(self):
        selected,settings_ref,source=self.original_capture_fixture()
        with patch.object(adoption.subprocess,'Popen') as start:
            self.records[settings_ref['path']]['stage']='installed'
            with self.assertRaisesRegex(ValueError,'baseline_only'):adoption._root_capture_original_sample(self.context,self.phase_ref)
            self.records[settings_ref['path']]['stage']='baseline';selected['generation']=None
            with self.assertRaisesRegex(ValueError,'actual_generation'):adoption._root_capture_original_sample(self.context,self.phase_ref)
            selected['generation']='c'*64;self.records[source['path']]={'guessed':True}
            with self.assertRaisesRegex(ValueError,'direct_Source7_required'):adoption._root_capture_original_sample(self.context,self.phase_ref)
        start.assert_not_called()

    def test_original_capture_rejects_typed_wrapper_or_failed_actor_before_store(self):
        self.original_capture_fixture()
        for payload,status in [(dict(self.parts,kind='invented-wrapper'),0),(self.parts,1)]:
            process=SimpleNamespace(pid=2468,returncode=status,communicate=lambda **kwargs:(adoption.wire(payload),b''))
            with patch.object(adoption.subprocess,'Popen',return_value=process),\
                 patch.object(adoption,'_root_evidence_bytes') as store,self.assertRaises(ValueError):
                adoption._root_capture_original_sample(self.context,self.phase_ref)
            store.assert_not_called()

    def test_baseline_original_proof_is_forward_only_exact_pool_and_identity_join(self):
        selected,settings_ref,source=self.original_capture_fixture()
        selected_ref=self.phase['proofs']['selected_original_unit'];identity=self.records[selected['identityRef']['path']]
        origin=dict(path='/sealed/original-policy',sha256='a'*64)
        record_value=dict(selection=dict(project_id=selected['project_id']),owner_policy=origin,immutable='original')
        identity['evidence']=dict(path='/sealed/original-record',sha256='a'*64)
        identity['fingerprint']=adoption.fingerprint(record_value);self.records[identity['evidence']['path']]=record_value
        parts=dict(spec=dict(original='qualification'),authority={},intent=dict(lease='original-lease'),
            result=dict(lease='original-lease'),output={},pool=dict(id='original-lease',status='finished',outcome='succeeded'))
        sample_ref=dict(path='/sealed/six-parts',sha256='a'*64);self.records[sample_ref['path']]=parts
        self.records[selected['original_attempt']['path']]=parts['result']
        self.records[selected['original_qualification']['path']]=parts['spec'];self.records[origin['path']]={}
        runtime_ref=self.records[settings_ref['path']]['proofs']['runtime']
        self.records[runtime_ref['path']]['configuration']=dict(path='/sealed/observed-config',sha256='a'*64)
        stored={}
        def save(directory,label,raw):
            stored[label]=adoption.record(raw)
            return dict(path=str(directory/(label+'.json')),sha256=adoption.digest(raw))
        with patch.object(adoption,'_root_capture_original_sample',return_value=dict(sample=sample_ref)),\
             patch.object(adoption,'_root_original_bytes',side_effect=lambda ref:adoption.wire(self.records[ref['path']])),\
             patch.object(adoption,'_root_evidence_bytes',side_effect=save):
            result=adoption._root_baseline_original_proof(self.context,self.phase_ref)
            proof=stored['original-intake-baseline']
            self.assertEqual(proof['evidence'],sample_ref);self.assertNotEqual(proof['evidence'],result)
            self.assertEqual(proof['original_unit'],selected);self.assertEqual(proof['finished_pool'],selected['original_attempt'])
            self.assertEqual(proof['original_origin'],origin);self.assertEqual(proof['actor'],dict(uid=1000))
            self.assertFalse(proof['current_admission']['no_new_claim'] is False)
            self.assertEqual(proof['apis'], [
                'stokowski_prepare.owner_policy_qualification_record',
                'stokowski_prepare._owner_qualification_proof'])
            schema_path=os.environ.get('OFFMENU_CANONICAL_V1_SCHEMA_SOURCE')
            if schema_path:
                from jsonschema import Draft202012Validator
                schema=json.loads(Path(schema_path).read_bytes())
                Draft202012Validator({'$defs':schema['$defs'],'$ref':'#/$defs/originalIntakeProof'}).validate(proof)
            parts['pool']['status']='running'
            with self.assertRaisesRegex(ValueError,'actual_original_pool_link'):
                adoption._root_baseline_original_proof(self.context,self.phase_ref)

    def test_original_parent_fence_rejects_all_private_roots_before_filesystem(self):
        with patch.object(Path,'resolve',side_effect=AssertionError('filesystem access')):
            for path in ('/etc/offmenu-publisher/config.json','/var/lib/offmenu-publisher/accepted.json',
                         '/opt/offmenu-publisher/code.py','/proc/self/status','/sys/a','/dev/null'):
                with self.subTest(path=path),self.assertRaises(ValueError):
                    adoption._root_original_bytes(dict(path=path,sha256='a'*64))


class LateRootOutputTests(unittest.TestCase):
    """Real temp path/mode; Root identity/chown/custody are explicit seams."""
    def test_phase_outputs_outside_frozen_child_are_readable_and_fences_scoped(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory=Path(temporary);frozen=directory/'sealed';frozen.mkdir()
            (frozen/'immutable').write_bytes(b'fixed bytes')
            context=dict(directory=directory,staging_directory=frozen,operation=dict(operation_id='e'*64),
                guard=SimpleNamespace(operation=dict(path='/sealed/op',sha256='a'*64)),phase=dict(proofs={}))
            def read(ref):
                raw=Path(ref['path']).read_bytes();self.assertEqual(adoption.digest(raw),ref['sha256']);return raw
            with patch.object(adoption.os,'getuid',return_value=0),patch.object(adoption.os,'geteuid',return_value=0),\
                 patch.object(adoption.os,'fchown'),patch.object(adoption,'_root_directory',side_effect=lambda p:Path(p)),\
                 patch.object(adoption,'_guard_protected',side_effect=read):
                phase=adoption._root_phase(context,'prepared',proofs={})
                attempt=adoption._root_store(context,'attempt.json',dict(immutable_intent=True))
                other=dict(context,operation=dict(operation_id='f'*64))
                other_attempt=adoption._root_store(other,'attempt.json',dict(immutable_intent=True))
                with self.assertRaisesRegex(ValueError,'fixed_operation_evidence_name'):
                    adoption._root_store(context,'arbitrary.json',{})
            self.assertFalse(Path(phase['path']).is_relative_to(frozen))
            self.assertTrue(Path(phase['path']).name.startswith('e'*64+'-phase-prepared-'))
            self.assertEqual(Path(phase['path']).stat().st_mode&0o777,0o444)
            self.assertEqual(Path(attempt['path']).stat().st_mode&0o777,0o400)
            self.assertNotEqual(attempt['path'],other_attempt['path'])
            self.assertEqual(sorted(p.name for p in frozen.iterdir()),['immutable'])
            self.assertEqual((frozen/'immutable').read_bytes(),b'fixed bytes')

    def test_nonsecret_actor_evidence_uses_immutable_readable_mode(self):
        real_lstat=Path.lstat
        def root_info(path):
            info=real_lstat(path);values={key:getattr(info,key) for key in dir(info) if key.startswith('st_')}
            values.update(st_uid=0,st_gid=0,st_mode=info.st_mode&~0o022)
            return SimpleNamespace(**values)
        for module in (adoption,):
            with tempfile.TemporaryDirectory() as temporary:
                directory=Path(temporary)
                with patch.object(module.os,'getuid',return_value=0),patch.object(module.os,'geteuid',return_value=0),\
                     patch.object(module.os,'fchown'),patch.object(Path,'lstat',new=root_info),\
                     patch.object(module,'_guard_protected',side_effect=lambda ref:Path(ref['path']).read_bytes()):
                    ref=module._root_evidence_bytes(directory,'python-sample',b'{"actual":"sample"}\n')
                self.assertEqual(Path(ref['path']).stat().st_mode&0o777,0o444)
                self.assertEqual(Path(ref['path']).read_bytes(),b'{"actual":"sample"}\n')

    def test_fixed_private_before_is_opaque_root_only_and_wrong_hash_never_writes(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory=Path(temporary);raw=b'opaque old publisher body, deliberately not JSON\n';writes=[]
            context=dict(package=dict(locations=dict(artifact_root=str(directory))))
            def info(path):
                if path==Path('/etc/offmenu-publisher/config.json'):
                    return SimpleNamespace(st_mode=0o100440,st_uid=0,st_gid=976,st_nlink=1)
                return SimpleNamespace(st_mode=0o40750 if path==Path('/etc/offmenu-publisher') else 0o40755,
                    st_uid=0,st_gid=976 if path==Path('/etc/offmenu-publisher') else 0,st_nlink=1)
            def write(context,path,body,**kwargs):
                writes.append((path,kwargs));path.write_bytes(body);path.chmod(kwargs['mode'])
            with patch.object(adoption.os,'getuid',return_value=0),patch.object(adoption.os,'geteuid',return_value=0),\
                 patch.object(Path,'resolve',new=lambda path:path),patch.object(Path,'lstat',new=info),\
                 patch.object(adoption.os,'listxattr',return_value=[]),patch.object(adoption,'_guard_raw',return_value=raw),\
                 patch.object(adoption,'_root_atomic_file',side_effect=write):
                ref=adoption._root_private_before(context,adoption.digest(raw))
                with self.assertRaisesRegex(ValueError,'private_before_hash'):
                    adoption._root_private_before(context,'f'*64)
            self.assertEqual(Path(ref['path']).read_bytes(),raw);self.assertEqual(len(writes),1)
            self.assertEqual(writes[0][1],dict(uid=0,gid=0,mode=0o400,create=True))
            self.assertEqual(Path(ref['path']).stat().st_mode&0o777,0o400)


class TransactionFlowTests(unittest.TestCase):
    """Real temp fences, source renames, FDs; actor/service/kernel are seams."""
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name);self.events=[];self.fds=[];self.failure=None;self.running=True
        self.controller=self.root/'controller';self.controller.mkdir();(self.controller/'code').write_bytes(b'OLD')
        self.publisher=self.root/'publisher';self.publisher.mkdir();(self.publisher/'code').write_bytes(b'OLD')
        self.config=self.root/'current.json';self.config.write_bytes(b'OLD')
        self.private=self.root/'publisher-slot';self.private.write_bytes(b'OLD')
        self.counter=0
        def save(name,value):
            path=self.root/name;raw=adoption.wire(value)+b'\n';path.write_bytes(raw)
            return dict(path=str(path),sha256=adoption.digest(raw))
        self.save=save;operation_ref=save('op',dict(synthetic=True));phase_ref=save('apply',{})
        self.op=dict(operation_id='e'*64,source_package=save('package',{}),target=dict(head='a'*40,tree='b'*40),
            project_scope=dict(allowed_outcomes=['prepare','adopt']))
        stage=save('prepared-stage',{})
        self.context=dict(operation=self.op,phase=dict(phase='apply',proofs=dict(prepared_stage=stage)),
            guard=SimpleNamespace(operation=operation_ref,phase=phase_ref,record_ids=('selected',)),guard_pin='c'*64,
            directory=self.root,package=dict(locations=dict(installed_source_root=str(self.controller)),files={}),
            proposal=dict(configuration=dict(path='/source/target-config',sha256=adoption.digest(b'TARGET')),
                publisher_patch=save('target-platform',{})))
        self.captured=dict(manifest=save('manifest',{}),prepare_phase=save('prepare-phase',{}))
        baseline=save('baseline-sample',dict(observed_at='2026-11-05T00:00:00Z',publisher_configuration_sha256='d'*64))
        prepared_sample=save('prepared-sample',dict(observed_at='2026-11-05T00:00:00Z'))
        self.prepared=dict(operation=operation_ref,source_package=self.op['source_package'],captured=self.captured,
            target_binding=save('target-binding',{}),baseline=dict(publisher=dict(sample=baseline)),
            prepared=dict(proofs=dict(stage_capture=stage),publisher=dict(sample=prepared_sample)),
            baseline_original=save('baseline-original',{}),selected_original_unit=save('selected-unit',{}))
        path=adoption._root_operation_path(self.context,'prepared.json');path.write_bytes(adoption.wire(self.prepared)+b'\n')
        self.qualified=dict(reference=self.captured['manifest'],files=[])
        def locked(label):
            self.assertEqual(len(self.fds),3)
            for fd in self.fds:os.fstat(fd)
            self.events.append(label)
            if self.failure==label:raise ValueError('unknown '+label)
        self.locked=locked
        def locks(context):
            self.events.append('locks')
            for index in range(3):
                path=self.root/('lock'+str(index));path.touch();self.fds.append(os.open(path,os.O_RDWR))
            return tuple(self.fds)
        def service(action):
            if action=='start':
                for fd in self.fds:
                    with self.assertRaises(OSError):os.fstat(fd)
            self.events.append(action);self.running=action=='start'
            if self.failure==action:raise ValueError('unknown '+action)
        def stage_source(context,graph,held):
            locked('stage-source');path=self.root/('source-stage-'+context['operation']['operation_id']);path.mkdir();(path/'code').write_bytes(b'NEW')
            return path,self.root/('source-before-'+context['operation']['operation_id'])
        def publisher(context,plan,held):locked('publisher-source');(self.publisher/'code').write_bytes(b'NEW')
        def runtime(context,qualified,binding,held,**kwargs):
            self.assertEqual(kwargs['kernel_before'],self.kernel_before)
            locked('runtime');self.config.write_bytes(b'TARGET')
        def slot(context,held,before):
            locked('private-slot')
            self.assertEqual((self.controller/'code').read_bytes(),b'NEW')
            self.assertEqual((self.publisher/'code').read_bytes(),b'NEW');self.private.write_bytes(b'NEW')
        def store(context,name,value):
            self.events.append('store:'+name)
            return original_store(context,name,value)
        def consumer(context,inputs,**kwargs):
            locked('quiescent-seven' if inputs.get('stage')=='baseline' else ('intake' if 'original' in kwargs else 'seven'))
            return dict(proof=save('proof-'+str(len(self.events)),{}))
        def inputs(context,stage,**kwargs):
            locked('quiescent-probes' if stage=='baseline' else 'installed-probes')
            self.assertEqual(self.private.read_bytes(),(b'OLD' if context['operation']['operation_id']=='e'*64 else b'NEW') if stage=='baseline' else b'NEW')
            self.assertEqual(kwargs['kernel_before'],self.kernel_before)
            return dict(stage=stage,proofs=dict(stage_capture=save('installed-stage-'+stage,{})))
        self.kernel_before=save('kernel-before',{})
        def cut(context,qualified,attempt,held):
            locked('kernel-before')
            self.assertEqual(adoption.record(Path(attempt['path']).read_bytes())['install_manifest'],self.captured['manifest'])
            return self.kernel_before,qualified
        original_store=adoption._root_store
        patches=[patch.object(adoption,'_root_directory',side_effect=lambda path:Path(path)),
            patch.object(adoption,'_guard_protected',side_effect=lambda ref:Path(ref['path']).read_bytes()),
            patch.object(adoption.os,'getuid',return_value=0),patch.object(adoption.os,'geteuid',return_value=0),
            patch.object(adoption.os,'fchown'),patch.object(adoption,'root_custody'),
            patch.object(adoption,'_root_inspection',return_value={}),patch.object(adoption,'_root_install_manifest',return_value=self.qualified),
            patch.object(adoption,'_root_publisher_plan',return_value={}),patch.object(adoption,'_root_fresh'),
            patch.object(adoption,'native_adoption_guard',side_effect=lambda *args:self.events.append('guard')),
            patch.object(adoption,'_root_private_before',return_value=save('opaque-private-before',{})),
            patch.object(adoption,'_root_service',side_effect=lambda:dict(ActiveState='active' if self.running else 'inactive',
                SubState='running' if self.running else 'dead',MainPID='5678' if self.running else '0')),
            patch.object(adoption,'_root_service_action',side_effect=service),patch.object(adoption,'_root_open_locks',side_effect=locks),
            patch.object(adoption,'_root_kernel_proof',side_effect=lambda context,held,phase:(locked('kernel-'+phase),save('kernel-'+phase,{}))[1]),
            patch.object(adoption,'_root_quiescent_cut',side_effect=cut),
            patch.object(adoption,'_root_boundary',side_effect=lambda *args:locked('boundary')),
            patch.object(adoption,'_root_stage_source',side_effect=stage_source),patch.object(adoption,'_root_install_publisher_source',side_effect=publisher),
            patch.object(adoption,'_root_install_runtime',side_effect=runtime),patch.object(adoption,'_root_replace_platform',side_effect=slot),
            patch.object(adoption,'_root_stage_inputs',side_effect=inputs),patch.object(adoption,'_root_consumer_result',side_effect=consumer),
            patch.object(adoption,'_root_store',side_effect=store),patch.object(adoption,'_CURRENT_CONFIG',self.config),
            patch.object(adoption,'_root_git',side_effect=lambda root,*args:(self.op['target']['tree'] if 'tree' in args[-1] else self.op['target']['head']).encode())]
        for item in patches:item.start();self.addCleanup(item.stop)

    def test_complete_flow_orders_intent_both_code_roots_kernel_and_start(self):
        result=adoption._root_transaction(self.context)
        self.assertEqual(result['status'],'activated-observed');self.assertEqual(result['pid'],5678)
        self.assertLess(self.events.index('store:attempt.json'),self.events.index('stop'))
        self.assertLess(self.events.index('locks'),self.events.index('stage-source'))
        self.assertLess(self.events.index('quiescent-seven'),self.events.index('stage-source'))
        self.assertLess(self.events.index('publisher-source'),self.events.index('private-slot'))
        self.assertLess(self.events.index('kernel-after'),self.events.index('start'))
        self.assertLess(self.events.index('intake'),self.events.index('start'))
        self.assertEqual((self.root/('source-before-'+'e'*64)/'code').read_bytes(),b'OLD')
        self.assertTrue(adoption._root_operation_path(self.context,'activated.json').exists())

    def test_public_execute_routes_complete_fixed_transaction(self):
        with patch.object(adoption,'_root_context',return_value=self.context) as qualify:
            result=adoption.execute(self.context['guard'].operation,self.context['guard'].phase)
        qualify.assert_called_once_with(self.context['guard'].operation,self.context['guard'].phase)
        self.assertEqual(result['status'],'activated-observed')
        self.assertLess(self.events.index('quiescent-seven'),self.events.index('stage-source'))
        self.assertLess(self.events.index('intake'),self.events.index('start'))

    def test_public_execute_unknown_prefix_stays_held_without_replay(self):
        self.failure='publisher-source'
        with patch.object(adoption,'_root_context',return_value=self.context):
            with self.assertRaisesRegex(ValueError,'unknown publisher-source'):
                adoption.execute(self.context['guard'].operation,self.context['guard'].phase)
            before=list(self.events)
            result=adoption.execute(self.context['guard'].operation,self.context['guard'].phase)
        self.assertEqual(result['status'],'attempt-outcome-held');self.assertEqual(self.events,before)
        self.assertNotIn('start',self.events)

    def test_public_command_parser_routes_refs_to_same_fixed_transaction(self):
        args=['--operation-ref',json.dumps(self.context['guard'].operation),
              '--phase-ref',json.dumps(self.context['guard'].phase),'--execute']
        with patch.object(adoption,'_root_context',return_value=self.context),patch('builtins.print') as output:
            self.assertEqual(adoption.main(args),0)
        result=json.loads(output.call_args.args[0])
        self.assertEqual(result['status'],'activated-observed');self.assertFalse(result['replayed'])
        self.assertEqual(self.events.count('store:attempt.json'),1)
        self.assertLess(self.events.index('quiescent-seven'),self.events.index('stage-source'))

    def test_unknown_prefix_keeps_original_attempt_and_never_starts_or_replays(self):
        self.failure='publisher-source'
        with self.assertRaisesRegex(ValueError,'unknown publisher-source'):adoption._root_transaction(self.context)
        self.assertNotIn('start',self.events);self.assertFalse(self.running)
        attempt=adoption._root_operation_path(self.context,'attempt.json');raw=attempt.read_bytes()
        for fd in self.fds:
            with self.assertRaises(OSError):os.fstat(fd)
        before=list(self.events)
        # Actual parent held branch; no SDK/source/service/copy callback invoked.
        result=adoption._root_transaction(self.context)
        self.assertEqual(result['status'],'attempt-outcome-held');self.assertFalse(result['effects'])
        self.assertEqual(self.events,before);self.assertEqual(attempt.read_bytes(),raw)
        self.assertFalse(adoption._root_operation_path(self.context,'activated.json').exists())

    def test_unknown_stop_never_acquires_locks_or_restarts(self):
        self.failure='stop'
        with self.assertRaisesRegex(ValueError,'unknown stop'):adoption._root_transaction(self.context)
        self.assertNotIn('locks',self.events);self.assertNotIn('start',self.events)
        self.assertTrue(adoption._root_operation_path(self.context,'attempt.json').exists())

    def test_quiescent_old_source_seven_hold_precedes_all_code_and_runtime_effects(self):
        self.failure='quiescent-seven'
        with self.assertRaisesRegex(ValueError,'unknown quiescent-seven'):adoption._root_transaction(self.context)
        self.assertEqual((self.controller/'code').read_bytes(),b'OLD')
        self.assertEqual((self.publisher/'code').read_bytes(),b'OLD')
        self.assertEqual(self.private.read_bytes(),b'OLD');self.assertEqual(self.config.read_bytes(),b'OLD')
        self.assertNotIn('stage-source',self.events);self.assertNotIn('start',self.events)
        before=list(self.events);result=adoption._root_transaction(self.context)
        self.assertEqual(result['status'],'attempt-outcome-held');self.assertEqual(before,self.events)

    def test_installed_intake_hold_never_starts_and_keeps_completed_prefix(self):
        self.failure='intake'
        with self.assertRaisesRegex(ValueError,'unknown intake'):adoption._root_transaction(self.context)
        self.assertNotIn('start',self.events);self.assertEqual(self.private.read_bytes(),b'NEW')
        self.assertEqual(self.config.read_bytes(),b'TARGET')
        self.assertFalse(adoption._root_operation_path(self.context,'activated.json').exists())
        result=adoption._root_transaction(self.context)
        self.assertEqual(result['status'],'attempt-outcome-held');self.assertFalse(result['effects'])

    def test_unknown_start_can_be_active_but_never_replays_or_claims_activation(self):
        self.failure='start'
        with self.assertRaisesRegex(ValueError,'unknown start'):adoption._root_transaction(self.context)
        self.assertTrue(self.running);self.assertIn('kernel-after',self.events)
        self.assertTrue(adoption._root_operation_path(self.context,'installed.json').exists())
        self.assertFalse(adoption._root_operation_path(self.context,'activated.json').exists())
        before=list(self.events);result=adoption._root_transaction(self.context)
        self.assertEqual(result['status'],'attempt-outcome-held');self.assertEqual(self.events,before)

    def test_second_upgrade_keeps_distinct_original_fences_and_both_before_trees(self):
        first=adoption._root_transaction(self.context)
        first_attempt=adoption._root_operation_path(self.context,'attempt.json');first_raw=first_attempt.read_bytes()
        first_activation=adoption._root_operation_path(self.context,'activated.json');first_activation_raw=first_activation.read_bytes()
        second_ref=self.save('second-op',dict(synthetic='second'))
        self.op['operation_id']='f'*64;self.op['target']=dict(head='c'*40,tree='d'*40)
        self.context['guard'].operation=second_ref;self.context['guard'].phase=self.save('second-apply',{})
        self.prepared['operation']=second_ref
        adoption._root_operation_path(self.context,'prepared.json').write_bytes(adoption.wire(self.prepared)+b'\n')
        self.fds=[]
        second=adoption._root_transaction(self.context)
        self.assertEqual(first['status'],second['status']);self.assertNotEqual(first['activation']['path'],second['activation']['path'])
        self.assertEqual(first_attempt.read_bytes(),first_raw);self.assertEqual(first_activation.read_bytes(),first_activation_raw)
        self.assertEqual((self.root/('source-before-'+'e'*64)/'code').read_bytes(),b'OLD')
        self.assertEqual((self.root/('source-before-'+'f'*64)/'code').read_bytes(),b'NEW')


class CompletedReconcileTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup);self.root=Path(temporary.name)
        def save(name,value):
            path=self.root/name;raw=adoption.wire(value)+b'\n';path.write_bytes(raw)
            return dict(path=str(path),sha256=adoption.digest(raw))
        self.save=save;self.operation_ref=save('operation',dict(synthetic=True));phase=save('reconcile',{})
        self.source=self.root/'source';self.source.mkdir();(self.source/'code.py').write_bytes(b'# target\n')
        def git(*args):return subprocess.check_output(['/usr/bin/git','-c','core.hooksPath=/dev/null','-c','commit.gpgsign=false',
            '-c','user.name=Fixture','-c','user.email=fixture@example.invalid','-C',str(self.source),*args],stderr=subprocess.DEVNULL).decode().strip()
        self.git=git;git('init','-q');git('add','.');git('commit','-qm','target')
        self.target=dict(head=git('rev-parse','HEAD'),tree=git('rev-parse','HEAD^{tree}'))
        selection=dict(binding=dict(original='unit'),packet={},context={});selection_ref=save('actual-selection.json',selection);Path(selection_ref['path']).chmod(0o600)
        policy=save('actual-policy',dict(fresh=True));template=save('actual-template',dict(fresh=True))
        self.cfg=dict(owner_intake_policy=policy,native_review_template=template,native_harness_boundaries={'UIF-161':selection_ref})
        self.config_ref=save('actual-config',self.cfg)
        old_origin=save('original-policy',dict(opaque='old original'))
        original_record=dict(selection=dict(project_id='p'),owner_policy=old_origin,original='immutable')
        identity=save('identity',dict(version=1,kind='native-adoption-unit-identity-v1',category='retained-intake',
            fingerprint=adoption.fingerprint(original_record),evidence=save('record',original_record)))
        self.unit=dict(identifier='UIF-150',generation='d'*64,identityRef=identity,
            sourceRef=save('original-source',dict(source='original')),original_qualification=save('original-qualification',{}),
            original_attempt=save('original-result',{}))
        intake=save('original-intake',dict(version=1,kind='native-adoption-original-intake-proof-v1',original_unit=self.unit,
            record_fingerprint=adoption.fingerprint(original_record),original_origin=old_origin))
        before=dict(config_sha256=self.config_ref['sha256'],pid=1234,tasks={'UIF-161':dict(native_harness=dict(selection_sha256='a'*64))})
        self.state=dict(before,pid=5678,intake={'UIF-150':dict(web_qualifications={self.unit['generation']:original_record})},
            unrelated_live_progress=dict(counter=99))
        self.runtime=self.root/'runtime';self.runtime.mkdir();(self.runtime/'current-owner.json').write_bytes(adoption.wire(self.state));(self.runtime/'current-owner.json').chmod(0o600)
        proposal=dict(configuration=self.config_ref,target_state=save('reviewed-target-state',before),
            target_selection=save('reviewed-target-selections',{'UIF-161':selection}),
            selected_header=save('selected-header',dict(selected_identifiers=['UIF-161'],allowed_header_changes=[
                dict(pointer=['config_sha256']),dict(pointer=['tasks','UIF-161','native_harness','selection_sha256'])])))
        self.guard=adoption.NativeAdoptionGuard(operation=self.operation_ref,phase=phase,owner='fixture',project_scope={},
            baseline=dict(head='c'*40,tree='d'*40),target=self.target,python=dict(path='/unused/python',sha256='a'*64),
            source_root='/unused/prepared',source_files={},record_ids=())
        self.context=dict(guard=self.guard,guard_pin='a'*64,operation=dict(operation_id='e'*64,target=self.target),
            proposal=proposal,package=dict(locations=dict(installed_source_root=str(self.source),installed_runtime_root=str(self.runtime)),
                files={'code.py':adoption.digest((self.source/'code.py').read_bytes())}),directory=self.root)
        self.sample=dict(version=1,kind='native-adoption-publisher-sample-v1',publisher_configuration_sha256='1'*64,
            publisher_closure_sha256='2'*64,publisher_project_ids=['p'],owner_python_sha256='3'*64,
            public_view={},module_pins={},dependency_pins={})
        sample_ref=save('publisher-sample',self.sample)
        final=save('publisher-final',dict(version=1,kind='native-adoption-publisher-observation-v1',sample=sample_ref,phase=phase))
        stage=save('publisher-stage',dict(version=1,kind='native-adoption-stage-proof-v1',evidence=final))
        attempt=dict(version=1,kind='native-adoption-attempt-v1',operation=self.operation_ref)
        path=adoption._root_operation_path(self.context,'attempt.json');path.write_bytes(adoption.wire(attempt));attempt_ref=dict(path=str(path),sha256=adoption.digest(path.read_bytes()))
        activation=dict(version=1,kind='native-adoption-activation-v1',operation=self.operation_ref,source=self.target,status='activated-observed',
            attempt=attempt_ref,installed_stage=stage,installed_seven=save('seven',{}),original_intake=intake,
            kernel_after=save('kernel',{}),configuration_sha256=self.config_ref['sha256'])
        path=adoption._root_operation_path(self.context,'activated.json');path.write_bytes(adoption.wire(activation))
        scope=adoption._BoundMutableData(str(self.runtime),str(self.root),forbidden=[str(self.source)])
        for ref in self.cfg.get('native_harness_boundaries',{}).values():scope.allow(ref['path'],'selection')
        for seam in (patch.object(adoption,'_root_mutable',return_value=scope),patch.object(adoption,'root_custody'),patch.object(adoption,'_CURRENT_CONFIG',Path(self.config_ref['path'])),
            patch.object(adoption,'publisher_sample_transport',side_effect=lambda *args:(adoption.wire(self.sample),{})),
            patch.object(adoption,'_root_service',return_value=dict(ActiveState='active',SubState='running',MainPID='5678'))):
            seam.start();self.addCleanup(seam.stop)

    def test_public_execute_completed_noop_preserves_original_files_and_never_replays(self):
        path=self.root/'public-apply.json'
        path.write_bytes(adoption.wire(dict(operation=self.operation_ref,phase='apply')))
        phase=dict(path=str(path),sha256=adoption.digest(path.read_bytes()))
        self.context['guard']=replace(self.guard,phase=phase);self.context['phase']=dict(phase='apply')
        before={str(p):p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        with patch.object(adoption.os,'getuid',return_value=0),patch.object(adoption.os,'geteuid',return_value=0),\
             patch.object(adoption,'_root_context',return_value=self.context),\
             patch.object(adoption,'_root_service_action') as service,patch.object(adoption,'consumer_transport') as consumer:
            result=adoption.execute(self.operation_ref,phase)
        self.assertEqual(result['status'],'completed-current-readonly');self.assertFalse(result['new_admission'])
        self.assertFalse(result['effects']);self.assertFalse(result['sdk_snapshot_reexecuted'])
        self.assertEqual(before,{str(p):p.read_bytes() for p in self.root.rglob('*') if p.is_file()})
        service.assert_not_called();consumer.assert_not_called()

    def test_completed_noop_preserves_pid_files_and_unrelated_live_progress(self):
        before={str(path):path.read_bytes() for path in self.root.rglob('*') if path.is_file()}
        with patch.object(adoption,'_root_service_action') as service,patch.object(adoption,'consumer_transport') as consumer:
            result=adoption._root_reconcile_context(self.context)
        self.assertEqual(result['status'],'completed-current-readonly');self.assertEqual(result['pid'],5678)
        self.assertFalse(result['effects']);self.assertFalse(result['new_admission']);self.assertFalse(result['sdk_snapshot_reexecuted'])
        self.assertEqual(before,{str(path):path.read_bytes() for path in self.root.rglob('*') if path.is_file()})
        service.assert_not_called();consumer.assert_not_called()

    def test_selected_original_drift_refuses_without_replay(self):
        self.state['intake']['UIF-150']['web_qualifications'][self.unit['generation']]['original']='changed'
        (self.runtime/'current-owner.json').write_bytes(adoption.wire(self.state))
        with patch.object(adoption,'_root_service_action') as service,self.assertRaisesRegex(ValueError,'intake_source_generation_drift'):
            adoption._root_reconcile_context(self.context)
        service.assert_not_called()

    def test_later_source_upgrade_never_replays_the_old_operation(self):
        (self.source/'code.py').write_bytes(b'# later target\n');self.git('add','.');self.git('commit','-qm','later upgrade')
        with patch.object(adoption,'_root_service_action') as service,self.assertRaisesRegex(ValueError,'target_actual_source'):
            adoption._root_reconcile_context(self.context)
        service.assert_not_called()


class InstallDestinationTests(unittest.TestCase):
    """Temporary actual bytes/stat; Root custody/identity are explicit seams."""
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name)
        protected=self.root/'protected';protected.mkdir()
        self.runtime=self.root/'actual-controller';self.runtime.mkdir()
        self.source=self.root/'installed-source';self.source.mkdir()
        prepared=self.root/'prepared-runtime';prepared.mkdir()
        snapshots=self.root/'snapshots';snapshots.mkdir()
        def save(name,value):
            path=snapshots/name;raw=adoption.wire(value)+b'\n';path.write_bytes(raw)
            return dict(path=str(path),sha256=adoption.digest(raw))
        self.save=save
        config_path=protected/'current.json';config_path.write_bytes(b'opaque actual old configuration\n')
        state_path=self.runtime/'current-owner.json';state_path.write_bytes(b'{"unknown_history":"preserved"}\n');state_path.chmod(0o600)
        catalog=self.root/'catalog';catalog.write_bytes(b'actual catalog\n');catalog.chmod(0o600)
        self.binding=dict(schema='protected-current-owner-v1',runtime=str(self.runtime),
            source_root=str(self.source),config_sha256=adoption.digest(config_path.read_bytes()),
            catalog_sha256=adoption.digest(catalog.read_bytes()),python_sha256='a'*64)
        binding_path=protected/'binding.json';binding_path.write_bytes(adoption.wire(self.binding)+b'\n')
        selected_ref=dict(path=str(self.runtime/'new-selection.json'),sha256='b'*64)
        policy=save('policy',dict(fresh='policy'));template=save('template',dict(fresh='template'))
        self.configuration=dict(runtime_root=str(self.root),catalog=str(catalog),
            owner_intake_policy=dict(path=str(protected/'new-policy.json'),sha256=policy['sha256']),
            native_review_template=dict(path=str(self.runtime/'new-template.json'),sha256=template['sha256']),
            native_harness_boundaries={'UIF-161':selected_ref})
        self.proposal=dict(configuration=save('new-config',self.configuration),policy=policy,review_template=template,
            target_state=save('new-state',dict(tasks={})),target_selection=save('new-selections',{'UIF-161':dict(fresh='selection')}))
        self.header=dict(current_configuration=dict(path=str(snapshots/'observed-config'),sha256=self.binding['config_sha256']),
            current_state=dict(path=str(snapshots/'observed-state'),sha256=adoption.digest(state_path.read_bytes())),
            selected_identifiers=['UIF-161'])
        self.proposal['selected_header']=save('header',self.header)
        self.context=dict(proposal=self.proposal,package=dict(locations=dict(installed_runtime_root=str(self.runtime),
            installed_source_root=str(self.source),prepared_runtime_root=str(prepared))),
            guard=SimpleNamespace(python=dict(path='/unused/pinned-python',sha256='a'*64)))
        self.context['guard'].operation=save('operation-ref',dict(synthetic=True))
        self.target_binding=save('new-binding',dict(self.binding,config_sha256=self.proposal['configuration']['sha256']))
        self.data_scope=adoption._BoundMutableData(str(self.runtime),str(self.root),forbidden=[str(self.source),str(prepared)])
        self.data_scope.allow(catalog,'catalog');self.data_scope.catalog_sha256=self.binding['catalog_sha256']
        self.data_scope.allow(selected_ref['path'],'selection')
        self.data_scope.allow(self.configuration['native_review_template']['path'],'review_template')
        self.context['_mutable_data']=self.data_scope

        def pinned(ref):
            raw=Path(ref['path']).read_bytes();self.assertEqual(adoption.digest(raw),ref['sha256']);return raw
        for seam in (patch.object(adoption,'_CURRENT_CONFIG',config_path),patch.object(adoption,'_CURRENT_BINDING',binding_path),
                     patch.object(adoption,'root_custody'),patch.object(adoption,'_root_directory',side_effect=lambda p:Path(p)),
                     patch.object(adoption,'_guard_protected',side_effect=pinned),
                     patch.object(adoption,'_root_fresh'),
                     patch.object(adoption.os,'getuid',return_value=0),patch.object(adoption.os,'geteuid',return_value=0)):
            seam.start();self.addCleanup(seam.stop)

    def test_actual_binding_runtime_and_fixed_slots_override_snapshot_paths(self):
        result=adoption._root_install_destinations(self.context,self.target_binding)
        self.assertTrue(result['read_only']);self.assertFalse(result['install_manifest_qualified'])
        self.assertEqual(result['slots']['state']['destination']['path'],str(self.runtime/'current-owner.json'))
        self.assertNotEqual(result['slots']['state']['destination']['path'],self.header['current_state']['path'])
        self.assertNotEqual(result['slots']['configuration']['destination']['path'],self.proposal['configuration']['path'])
        self.assertNotEqual(result['runtime'],self.configuration['runtime_root'])
        self.assertEqual(result['slots']['state']['before']['uid'],(self.runtime/'current-owner.json').stat().st_uid)
        self.assertNotIn('source',result['selected_destinations']['UIF-161'])
        self.assertNotIn('publisher',result['slots'])

    def test_runtime_relocation_and_unqualified_target_binding_refuse(self):
        self.context['package']['locations']['installed_runtime_root']=str(self.root/'guessed-runtime')
        with self.assertRaisesRegex(ValueError,'runtime_or_source_relocation'):
            adoption._root_install_destinations(self.context,self.target_binding)
        self.context['package']['locations']['installed_runtime_root']=str(self.runtime)
        changed=dict(self.binding,config_sha256='f'*64)
        bad=self.save('bad-target-binding',changed)
        with self.assertRaisesRegex(ValueError,'explicit_target_binding_data'):
            adoption._root_install_destinations(self.context,bad)
        (self.runtime/'current-owner.json').write_bytes(b'changed working state\n')
        with self.assertRaisesRegex(ValueError,'actual_current_state_binding'):
            adoption._root_install_destinations(self.context,self.target_binding)

    def test_prepared_binding_uses_actual_runtime_not_configuration_global_parent(self):
        def write(context,path,raw,**kwargs):
            self.assertTrue(kwargs['create']);path.write_bytes(raw)
        python=self.save('measured-python',dict(version=1,kind='native-adoption-python-proof-v1',
            operation=self.context['guard'].operation,actor=dict(role='consumer',uid=1000,gid=1000),
            runtime_root=self.context['package']['locations']['prepared_runtime_root'],executable=self.context['guard'].python,
            observed_at='2026-11-05T00:00:00Z'))
        with patch.object(adoption,'_root_atomic_file',side_effect=write):
            ref=adoption._root_prepared_binding(self.context,python)
        binding=adoption.record(Path(ref['path']).read_bytes())
        self.assertEqual(binding['runtime'],str(self.runtime));self.assertEqual(binding['source_root'],str(self.source))
        self.assertEqual(binding,dict(self.binding,config_sha256=self.proposal['configuration']['sha256']))

    def manifest_fixture(self):
        artifact=self.root/'operation-artifact';artifact.mkdir()
        staged=artifact/'runtime/selections/UIF-161.json';staged.parent.mkdir(parents=True)
        project='11111111-1111-4111-8111-111111111111'
        body=dict(binding=dict(issue_id='22222222-2222-4222-8222-222222222222',project_id=project,owner='fixture',
            packet_sha256='b'*64,operation_id='c'*64,phase='linear',unit_sha256='d'*64),packet={},context={})
        raw=json.dumps(body,indent=4).encode()+b'\n';staged.write_bytes(raw);staged.chmod(0o444)
        original=self.root/'snapshots/retained-individual.json';original.write_bytes(raw)
        pin=adoption.digest(raw)
        self.configuration['native_harness_boundaries']['UIF-161']['sha256']=pin
        self.proposal['configuration']=self.save('manifest-config',self.configuration)
        self.proposal['target_selection']=self.save('manifest-selections',{'UIF-161':body})
        self.header['rows']=[dict(identifier='UIF-161',after_fingerprint=adoption.fingerprint(body))]
        self.proposal['selected_header']=self.save('manifest-header',self.header)
        self.proposal['publisher_patch']=self.save('manifest-platform',dict(kind='native-publisher-platform-config-v1'))
        self.target_binding=self.save('manifest-target-binding',dict(self.binding,config_sha256=self.proposal['configuration']['sha256']))
        before=dict(configuration=self.header['current_configuration'],state=self.header['current_state'])
        for name in ('policy','review_template','selection'):before[name]=self.save('observed-'+name,dict(opaque=name))
        facts=dict(observed_at='2026-11-05T00:00:00Z',original_units=[dict(identifier='UIF-161',project_id=project)])
        fact_authority=self.save('facts-authority',dict(synthetic=True))
        schema_path=Path(os.environ.get('OFFMENU_CANONICAL_V1_SCHEMA_SOURCE',
            str(Path(adoption.__file__).resolve().parents[2]/'contracts/native-adoption-v1.schema.json')))
        fact_schema=json.loads(schema_path.read_bytes())
        for name,ref in before.items():
            envelope=dict(version=1,kind='native-adoption-runtime-facts-v1',
                payload_type='review-template' if name=='review_template' else name,
                source=dict(head='a'*40,tree='b'*40),observed_at=facts['observed_at'],observed=ref,
                authorised_payload=ref,canonical_requirements=fact_authority,authority=fact_authority,
                observed_semantics_fingerprint='a'*64,authorised_semantics_fingerprint='a'*64)
            with patch.object(adoption.os,'getuid',return_value=1000),patch.object(adoption.os,'geteuid',return_value=1000):
                adoption.validate_shape(envelope,'runtimeFacts',fact_schema)
            facts[name]=self.save('fact-'+name,envelope)
        facts_ref=self.save('manifest-facts',facts)
        package=self.context['package'];package['locations'].update(artifact_root=str(artifact),prepared_runtime_root=str(artifact/'runtime'))
        package['git_evidence']=self.save('manifest-git',dict(source_root=str(self.source)))
        for name in ('static_manifest','git_index','import_closure'):package[name]=self.save('manifest-'+name,{})
        epoch=dict(head='a'*40,tree='b'*40)
        op=dict(owner='fixture',target=epoch,current_facts=facts_ref,source_package=self.save('manifest-package',package),
                target_proposal=self.save('manifest-proposal',self.proposal))
        operation_ref=self.save('manifest-operation',op)
        self.context.update(operation=op,directory=self.root,staging_directory=artifact,
                            guard=SimpleNamespace(operation=operation_ref,python=self.context['guard'].python))
        authority=self.save('manifest-authority',dict(synthetic=True))
        readset=dict(version=1,kind='native-adoption-copy-readset-v1',operation=operation_ref,
            source_namespace=str(self.source),target_namespace=str(artifact),authority=authority,
            **{name:package[name] for name in ('static_manifest','git_index','import_closure')},
            rows=[dict(source=dict(path=str(original),sha256=pin,bytes=len(raw),uid=0),
                destination_relative='runtime/selections/UIF-161.json',destination_uid=0,destination_gid=0,destination_mode=0o444,
                authority=authority)],limits=dict(max_files=128,max_file_bytes=adoption.LIMIT,max_total_bytes=adoption.TOTAL,authority=authority))
        readset_ref=self.save('manifest-readset',readset)
        def phase(name):return self.save('manifest-phase-'+name,dict(version=1,kind='native-adoption-phase-v1',
            operation=operation_ref,phase=name,proofs=dict(copy_readset=readset_ref)))
        prepare=phase('prepare');seal=phase('seal')
        receipt=dict(version=1,kind='native-adoption-seal-receipt-v1',operation=operation_ref,seal_phase=seal,
            files={'runtime/selections/UIF-161.json':dict(sha256=pin,bytes=len(raw))},scope='Synthetic receipt; not actual seal qualification')
        receipt_raw=adoption.wire(receipt)+b'\n';receipt_path=artifact/'seal-receipt.json';receipt_path.write_bytes(receipt_raw)
        receipt_ref=dict(path=str(receipt_path),sha256=adoption.digest(receipt_raw))
        destinations=adoption._root_install_destinations(self.context,self.target_binding)
        rows=[]
        for name in ('configuration','policy','review_template','state'):
            entry=destinations['slots'][name];path=Path(entry['destination']['path'])
            if not path.exists():path.write_bytes(b'existing authorised destination metadata\n')
            path.chmod(0o640)
            info=path.stat()
            rows.append(dict(purpose=name,identifier=None,source=entry['source'],destination=entry['destination'],
                uid=info.st_uid,gid=info.st_gid,mode=info.st_mode&0o777))
        destination=destinations['selected_destinations']['UIF-161'];path=Path(destination['path']);path.write_bytes(b'old fixture destination\n')
        path.chmod(0o640)
        info=path.stat();rows.append(dict(purpose='selection',identifier='UIF-161',source=dict(path=str(staged),sha256=pin),
            destination=destination,uid=info.st_uid,gid=info.st_gid,mode=info.st_mode&0o777))
        manifest=dict(version=1,kind='native-adoption-install-manifest-v1',operation=operation_ref,phase=prepare,
            source_package=op['source_package'],target_proposal=op['target_proposal'],current_facts=op['current_facts'],source=epoch,
            authority=authority,copy_readset=readset_ref,seal_receipt=receipt_ref,
            current_binding=destinations['slots']['binding']['before']['reference'],runtime=str(self.runtime),before=before,
            files=rows,publisher_configuration=self.proposal['publisher_patch'])
        actual=adoption._root_existing_slot
        def custody(path,**kwargs):
            data,metadata=actual(path,**kwargs)
            if Path(path)==staged:metadata.update(uid=0,gid=0,mode=0o444)
            return data,metadata
        seam=patch.object(adoption,'_root_existing_slot',side_effect=custody);seam.start();self.addCleanup(seam.stop)
        return manifest,prepare,raw,staged

    def test_manifest_joins_exact_staged_pretty_bytes_without_reserialization(self):
        manifest,phase,raw,staged=self.manifest_fixture()
        ref=self.save('install-manifest',manifest)
        result=adoption._root_install_manifest(self.context,ref,phase,self.target_binding)
        self.assertEqual(len(result['files']),5);self.assertFalse(result['effects']);self.assertTrue(result['read_only'])
        selected=[entry for entry in result['files'] if entry['row']['purpose']=='selection'][0]
        self.assertEqual(selected['raw'],raw)
        self.assertNotEqual(raw,adoption.wire(adoption.record(raw))+b'\n')
        self.assertEqual(staged.read_bytes(),raw)

    def test_manifest_closed_rows_scope_metadata_and_aliases_refuse(self):
        manifest,phase,raw,staged=self.manifest_fixture()
        mutations=[]
        bad=copy.deepcopy(manifest);bad['files'][0]['sourceRef']=bad['files'][0].pop('source');mutations.append(bad)
        bad=copy.deepcopy(manifest);bad['files'][0]['uid']+=1;mutations.append(bad)
        bad=copy.deepcopy(manifest);bad['files'].pop();mutations.append(bad)
        bad=copy.deepcopy(manifest);bad['files'][0]['purpose']='binding';mutations.append(bad)
        bad=copy.deepcopy(manifest);bad['runtime']=str(self.root/'guessed');mutations.append(bad)
        bad=copy.deepcopy(manifest);bad['files'][-1]['source']=bad['files'][-1]['destination'];mutations.append(bad)
        bad=copy.deepcopy(manifest);bad['before']['state']=bad['before']['configuration'];mutations.append(bad)
        for index,bad in enumerate(mutations):
            with self.subTest(index=index),self.assertRaises(ValueError):
                adoption._root_install_manifest(self.context,self.save('bad-manifest',bad),phase,self.target_binding)
        self.assertEqual(staged.read_bytes(),raw)

    def test_manifest_staged_drift_and_missing_destination_hold(self):
        manifest,phase,raw,staged=self.manifest_fixture();ref=self.save('install-manifest',manifest)
        staged.chmod(0o644);staged.write_bytes(raw+b' ')
        with self.assertRaisesRegex(ValueError,'actual_staged_copy'):
            adoption._root_install_manifest(self.context,ref,phase,self.target_binding)
        staged.write_bytes(raw);staged.chmod(0o444)
        Path(manifest['files'][-1]['destination']['path']).unlink()
        with self.assertRaisesRegex(ValueError,'missing_or_unqualified_destination_metadata'):
            adoption._root_install_manifest(self.context,ref,phase,self.target_binding)

    def test_runtime_writer_uses_only_qualified_bytes_and_preserves_before_and_modes(self):
        manifest,phase,raw,staged=self.manifest_fixture();ref=self.save('install-manifest',manifest)
        qualified=adoption._root_install_manifest(self.context,ref,phase,self.target_binding)
        self.context['operation']['operation_id']='e'*64
        self.context['guard'].phase=phase
        attempt=dict(operation=self.context['guard'].operation,phase=phase,install_manifest=ref,target_binding=self.target_binding)
        adoption._root_operation_path(self.context,'attempt.json').write_bytes(adoption.wire(attempt))
        before={row['destination']['path']:Path(row['destination']['path']).read_bytes() for row in manifest['files']}
        saved=[]
        def retain(directory,label,data):saved.append((label,data));return dict(path='/unused/retained',sha256=adoption.digest(data))
        cut=self.save('test-cut',dict(quiescent_state=self.header['current_state']))
        kernel=self.save('test-kernel',dict(evidence=cut))
        with patch.object(adoption,'_root_boundary') as boundary,patch.object(adoption,'_root_evidence_bytes',side_effect=retain),\
             patch.object(self.data_scope,'private_capture_custody'),\
             patch.object(adoption,'_root_cut_state',return_value=self.proposal['target_state']):
            adoption._root_install_runtime(self.context,qualified,self.target_binding,(7,8,9),kernel_before=kernel)
        self.assertGreater(boundary.call_count,len(manifest['files']))
        for row in manifest['files']:
            path=Path(row['destination']['path'])
            self.assertEqual(path.read_bytes(),Path(row['source']['path']).read_bytes())
            self.assertEqual(path.stat().st_mode&0o777,row['mode'])
            if before[str(path)]!=path.read_bytes():self.assertIn(('runtime-before',before[str(path)]),saved)

    def test_runtime_writer_missing_intent_or_guard_failure_precedes_changes(self):
        manifest,phase,raw,staged=self.manifest_fixture();ref=self.save('install-manifest',manifest)
        qualified=adoption._root_install_manifest(self.context,ref,phase,self.target_binding)
        self.context['operation']['operation_id']='e'*64;self.context['guard'].phase=phase
        before={row['destination']['path']:Path(row['destination']['path']).read_bytes() for row in manifest['files']}
        with self.assertRaises(FileNotFoundError):adoption._root_install_runtime(self.context,qualified,self.target_binding,(7,8,9))
        attempt=dict(operation=self.context['guard'].operation,phase=phase,install_manifest=ref,target_binding=self.target_binding)
        adoption._root_operation_path(self.context,'attempt.json').write_bytes(adoption.wire(attempt))
        cut=self.save('test-cut',dict(quiescent_state=self.header['current_state']))
        kernel=self.save('test-kernel',dict(evidence=cut))
        with patch.object(adoption,'_root_boundary',side_effect=ValueError('guard refused')),\
             patch.object(adoption,'_root_cut_state',return_value=self.proposal['target_state']),\
             self.assertRaisesRegex(ValueError,'guard refused'):
            adoption._root_install_runtime(self.context,qualified,self.target_binding,(7,8,9),kernel_before=kernel)
        self.assertEqual(before,{path:Path(path).read_bytes() for path in before})

    def test_runtime_writer_refuses_missing_cut_and_nonstate_substitution_before_writes(self):
        manifest,phase,raw,staged=self.manifest_fixture();ref=self.save('install-manifest',manifest)
        qualified=adoption._root_install_manifest(self.context,ref,phase,self.target_binding)
        self.context['operation']['operation_id']='e'*64;self.context['guard'].phase=phase
        attempt=dict(operation=self.context['guard'].operation,phase=phase,install_manifest=ref,target_binding=self.target_binding)
        adoption._root_operation_path(self.context,'attempt.json').write_bytes(adoption.wire(attempt))
        before={row['destination']['path']:Path(row['destination']['path']).read_bytes() for row in manifest['files']}
        with self.assertRaisesRegex(ValueError,'state_write_requires_cut'):
            adoption._root_install_runtime(self.context,qualified,self.target_binding,(7,8,9))
        cut=self.save('test-cut',dict(quiescent_state=self.header['current_state']))
        kernel=self.save('test-kernel',dict(evidence=cut))
        changed=copy.deepcopy(qualified)
        changed['files'][0]['row']=dict(changed['files'][0]['row'],mode=0o400)
        with patch.object(adoption,'_root_cut_state',return_value=self.proposal['target_state']),\
             self.assertRaisesRegex(ValueError,'exact_effective_row'):
            adoption._root_install_runtime(self.context,changed,self.target_binding,(7,8,9),kernel_before=kernel)
        self.assertEqual(before,{path:Path(path).read_bytes() for path in before})


class DirectV1WholeBodyTests(unittest.TestCase):
    def test_root_current_authority_expiry_and_stale_facts_precede_mutation_boundary(self):
        now=adoption.datetime.now(adoption.timezone.utc).timestamp()
        ref=lambda name:dict(path='/sealed/'+name,sha256='a'*64)
        context=dict(operation=dict(current_facts=ref('facts')))
        policy=dict(expires_at=now+600,provider_requirements=dict(max_age_seconds=60,checked_at_max_future_skew_seconds=3))
        facts=dict(policy=ref('policy-facts'),observed_at=adoption.datetime.fromtimestamp(now,adoption.timezone.utc).isoformat(),
            proof_freshness=dict(max_age_seconds=60,max_future_skew_seconds=3))
        values={'/sealed/facts':facts,'/sealed/policy-facts':dict(authorised_payload=ref('policy')),'/sealed/policy':policy}
        with patch.object(adoption,'_guard_protected',side_effect=lambda value:adoption.wire(values[value['path']])):
            adoption._root_fresh(context,facts['observed_at'])
            policy['expires_at']=now-1
            with patch.object(adoption,'native_adoption_guard') as guard,patch.object(adoption,'root_kernel_observation') as kernel,\
                 self.assertRaisesRegex(ValueError,'current_authority_expired'):
                adoption._root_boundary(context,())
            guard.assert_not_called();kernel.assert_not_called()
            policy['expires_at']=now+600
            stale=adoption.datetime.fromtimestamp(now-120,adoption.timezone.utc).isoformat()
            with self.assertRaisesRegex(ValueError,'fresh_actual_observation_required'):adoption._root_fresh(context,stale)

    def header_fixture(self):
        before_cfg=dict(source_head='a'*40,source_sha256={'worker.py':'a'*64})
        target_cfg=dict(source_head='b'*40,source_sha256={'worker.py':'b'*64})
        selection=dict(binding=dict(operation_id='original-operation',unit_sha256='c'*64),
            context=dict(pending_unit_review=copy.deepcopy(before_cfg),unknown=dict(rights='retained')),
            packet=dict(identity='original-packet'))
        before_selection={'UNIT-A':selection,'OTHER':dict(binding={},context={},packet={})}
        after_selection=copy.deepcopy(before_selection)
        after_selection['UNIT-A']['context']['pending_unit_review']=copy.deepcopy(target_cfg)
        before_state=dict(config_sha256='a'*64,tasks={'UNIT-A':dict(native_harness=dict(
            selection_sha256=adoption.fingerprint(selection)),outcome='original')},
            original_history=[dict(attempt='original',source='original')],unrelated_poll=3)
        after_state=copy.deepcopy(before_state);after_state['config_sha256']='b'*64
        after_state['tasks']['UNIT-A']['native_harness']['selection_sha256']=adoption.fingerprint(after_selection['UNIT-A'])
        pointers=[['config_sha256'],['tasks','UNIT-A','native_harness','selection_sha256']]
        original=dict(identifier='UNIT-A',identityRef=dict(path='/identity',sha256='f'*64),sourceRef=dict(path='/original/source',sha256='d'*64),generation='e'*64)
        header=dict(version=1,kind='native-adoption-selected-header-v1',selected_identifiers=['UNIT-A'],
            rows=[dict(identifier='UNIT-A',before_fingerprint=adoption.fingerprint(selection),
                after_fingerprint=adoption.fingerprint(after_selection['UNIT-A']),invariant_identity='c'*64,
                invariant_source='d'*64,invariant_generation='e'*64)],
            whole_before_fingerprint=adoption.fingerprint(before_state),whole_after_fingerprint=adoption.fingerprint(after_state),
            unchanged_projection_fingerprint=adoption.fingerprint(adoption._without(before_state,pointers)),
            header_only=True,no_history_or_effect_changes=True,review=dict(path='/review',sha256='f'*64),
            allowed_header_changes=[dict(pointer=path,before_fingerprint=adoption.fingerprint(adoption._at(before_state,path)),
                after_fingerprint=adoption.fingerprint(adoption._at(after_state,path))) for path in pointers])
        args=dict(before_state=before_state,target_state=after_state,before_selection=before_selection,
            target_selection=after_selection,original_units=[original],unit_identities={'UNIT-A':dict(category='retained-intake',fingerprint='c'*64,reader='stokowski_prepare.owner_policy_qualification_record')},before_config=before_cfg,target_config=target_cfg)
        return header,args

    def test_complete_state_and_selection_preserve_history_identity_rights(self):
        header,args=self.header_fixture();before=copy.deepcopy(args)
        result=adoption.verify_selected_header(header,**args)
        self.assertEqual(result['selected'],['UNIT-A']);self.assertEqual(args,before)
        for fault in ('history','unknown','packet','rights','identity','generation','unselected'):
            with self.subTest(fault=fault):
                h,a=self.header_fixture()
                if fault=='history': a['target_state']['original_history'][0]['attempt']='changed'
                elif fault=='unknown': a['target_state']['unrelated_poll']=4
                elif fault=='packet': a['target_selection']['UNIT-A']['packet']['identity']='changed'
                elif fault=='rights': a['target_selection']['UNIT-A']['context']['unknown']['rights']='expanded'
                elif fault=='identity': h['rows'][0]['invariant_identity']='0'*64
                elif fault=='generation': h['rows'][0]['invariant_generation']='0'*64
                else: a['target_selection']['OTHER']['packet']['effect']='changed'
                # Re-pin submitted whole bytes: the invariant, not stale outer
                # hashes, must still reject a broadened reviewed target.
                h['whole_after_fingerprint']=adoption.fingerprint(a['target_state'])
                h['rows'][0]['after_fingerprint']=adoption.fingerprint(a['target_selection']['UNIT-A'])
                with self.assertRaises(ValueError): adoption.verify_selected_header(h,**a)

    def test_native_generation_is_null_and_identity_is_semantic_not_ref_hash(self):
        h,a=self.header_fixture()
        a['original_units'][0]['generation']=None;h['rows'][0]['invariant_generation']=None
        a['unit_identities']['UNIT-A'].update(category='native-unit',reader='CurrentWork.gate_binding')
        adoption.verify_selected_header(h,**a)
        h['rows'][0]['invariant_identity']=a['original_units'][0]['identityRef']['sha256']
        with self.assertRaisesRegex(ValueError,'original_identity_source_generation'):
            adoption.verify_selected_header(h,**a)
        h,a=self.header_fixture();a['original_units'][0]['generation']=None;h['rows'][0]['invariant_generation']=None
        with self.assertRaisesRegex(ValueError,'actual_retained_generation_required'):
            adoption.verify_selected_header(h,**a)

    def test_historical_invocation_header_cannot_be_effect_selected(self):
        h,a=self.header_fixture()
        old=dict(version=1,binding=a['before_selection']['UNIT-A']['binding'],selection_sha256='a'*64)
        a['before_state']['native_harness_publisher_invocations']={'original-operation':old}
        a['target_state']['native_harness_publisher_invocations']=copy.deepcopy(a['before_state']['native_harness_publisher_invocations'])
        a['target_state']['native_harness_publisher_invocations']['original-operation']['selection_sha256']='b'*64
        path=['native_harness_publisher_invocations','original-operation','selection_sha256']
        h['allowed_header_changes'].append(dict(pointer=path,before_fingerprint=adoption.fingerprint('a'*64),
            after_fingerprint=adoption.fingerprint('b'*64)))
        h['whole_before_fingerprint']=adoption.fingerprint(a['before_state'])
        h['whole_after_fingerprint']=adoption.fingerprint(a['target_state'])
        with self.assertRaisesRegex(ValueError,'historical-operation-reconciliation-required'):
            adoption.verify_selected_header(h,**a)

    def test_reviewed_pointer_cannot_authorize_outcome_or_parent_rewrite(self):
        for path in (['tasks','UNIT-A','outcome'],['tasks','UNIT-A'],['original_history']):
            h,a=self.header_fixture()
            h['allowed_header_changes'].append(dict(pointer=path,
                before_fingerprint=adoption.fingerprint(adoption._at(a['before_state'],path)),
                after_fingerprint=adoption.fingerprint(adoption._at(a['target_state'],path))))
            with self.assertRaisesRegex(ValueError,'non_owned_state_header'):
                adoption.verify_selected_header(h,**a)

    def authority_fixture(self):
        before_cfg=dict(source_head='a'*40,source_sha256={'worker.py':'a'*64},
                        native_review_template=dict(path='/before/template',sha256='a'*64))
        after_cfg=dict(source_head='b'*40,source_sha256={'worker.py':'b'*64},
                       native_review_template=dict(path='/target/template',sha256='b'*64))
        grants=[dict(parent_role='native-coding-v1',project_id='project-'+str(i),
            rights='source-only-synthetic',producer=dict(kind='agent',source_path='worker.py',source_sha256='a'*64),
            unknown=dict(retain=i)) for i in range(3)]
        before=dict(schema='offmenu-owner-policy-intake/1',source_head='a'*40,
            new_work=dict(version=1,grants=grants),web_intake=dict(roles={'role':copy.deepcopy(grants[0])}),
            delivery_tail=dict(source_head='a'*40,review_template_sha256='a'*64,profiles={'profile':dict(rights='same')},
                unknown='keep'),unknown=dict(retain=True))
        after=copy.deepcopy(before);after['source_head']='b'*40
        for grant in after['new_work']['grants']: grant['producer']['source_sha256']='b'*64
        after['web_intake']['roles']['role']['producer']['source_sha256']='b'*64
        after['delivery_tail'].update(source_head='b'*40,review_template_sha256='b'*64)
        return before,after,before_cfg,after_cfg

    def test_three_ordered_grants_and_unknown_fields_survive_typed_template_pin_change(self):
        data=self.authority_fixture();adoption.retain_authority(*data)
        for fault in ('order','rights','profile','unknown','template','version','project'):
            with self.subTest(fault=fault):
                before,after,oldcfg,newcfg=self.authority_fixture()
                if fault=='order': after['new_work']['grants'].reverse()
                elif fault=='rights': after['new_work']['grants'][0]['rights']='expanded'
                elif fault=='profile': after['delivery_tail']['profiles']['profile']['rights']='expanded'
                elif fault=='unknown': after['delivery_tail']['unknown']='dropped'
                elif fault=='template': after['delivery_tail']['review_template_sha256']='c'*64
                elif fault=='version': before['new_work']['version']=2
                else: after['new_work']['grants'][0]['project_id']='foreign'
                with self.assertRaises(ValueError): adoption.retain_authority(before,after,oldcfg,newcfg)

    def test_actual_freshness_rejects_stale_future_and_looser_caller_bounds(self):
        policy=dict(provider_requirements=dict(max_age_seconds=30,checked_at_max_future_skew_seconds=2))
        freshness=dict(max_age_seconds=20,max_future_skew_seconds=1)
        adoption.fresh_observation('2026-11-05T00:00:00Z',freshness,policy,now=1793836800)
        for time,bounds in [('2026-11-04T23:59:00Z',freshness),('2026-11-05T00:00:03Z',freshness),
                            ('2026-11-05T00:00:00Z',dict(max_age_seconds=31,max_future_skew_seconds=1))]:
            with self.assertRaises(ValueError): adoption.fresh_observation(time,bounds,policy,now=1793836800)


class FrozenV1GraphTests(unittest.TestCase):
    """Synthetic full graph, ONE frozen schema, no runtime or actor acceptance."""
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.custody=patch.object(adoption,'root_custody');self.custody.start();self.addCleanup(self.custody.stop)
        self.uid=patch.object(adoption.os,'getuid',return_value=1000);self.uid.start();self.addCleanup(self.uid.stop)
        self.euid=patch.object(adoption.os,'geteuid',return_value=1000);self.euid.start();self.addCleanup(self.euid.stop)
        schema=Path(os.environ.get('OFFMENU_CANONICAL_V1_SCHEMA_SOURCE',
            str(Path(adoption.__file__).resolve().parents[2]/'contracts/native-adoption-v1.schema.json')))
        self.schema_ref=dict(path=str(schema),sha256=adoption.digest(schema.read_bytes()))
        self.schema=json.loads(schema.read_bytes())
        self.authority=self.put('root-authority',dict(scope='synthetic test only'))
        self.project='11111111-1111-4111-8111-111111111111'
        self.team='22222222-2222-4222-8222-222222222222'
        self.scope=dict(repository='maldous/offmenu',projects=[dict(project_id=self.project,
            team_id=self.team,roles=['native-coding-v1'])],allowed_paths=['worker.py'],allowed_outcomes=['observe','prepare','adopt'])
        self.before=dict(head='a'*40,tree='1'*40);self.after=dict(head='b'*40,tree='2'*40)
        before_policy,after_policy,before_cfg,after_cfg=DirectV1WholeBodyTests.authority_fixture(self)
        before_policy.pop('unknown');before_policy['delivery_tail'].pop('unknown')
        for i,grant in enumerate(before_policy['new_work']['grants']):
            grant.pop('unknown');grant.update(project_id=self.project,team_id=self.team,
                scope=['worker.py'],acceptance=['check-'+str(i)])
        before_policy['web_intake']=dict(version=1,roles={})
        before_policy.update(owner='root-owner',source_branch='installed',coordinator_runtime=str(self.root/'runtime'),
            expires_at=1793837100,resource_ceiling=dict(cpu_millis=1,memory_bytes=1,io_slots=1,output_bytes=1),
            provider_requirements=dict(requested_model='synthetic-model',requested_effort='medium',route='codex-chatgpt',
                session_ceiling=1,max_age_seconds=60,checked_at_max_future_skew_seconds=2),
            installation=self.authority,contracts={})
        before_policy['delivery_tail'].update(version=1,owner='root-owner',controller_runtime=str(self.root/'runtime'),
            python_sha256='f'*64,project_ids=[self.project],profiles={'profile':dict(allowed_paths=['worker.py'])})
        template=dict(schema='native-review-template-v1',owner='root-owner',reviewer_owner='review-owner',project_id='derived',
            source_head=self.before['head'],source_sha256=before_cfg['source_sha256'],installation_sha256='e'*64,
            source_root='derived',validation_receipt_name='validation-receipt.json',provider='codex-chatgpt',
            model='synthetic-model',effort='medium',resources='derived',acceptance='derived',timeout_seconds=60,
            require_stopped_child=True,role='native-review-read-only',producer=dict(git_author=dict(name='Fixture',
                email='fixture@example.invalid'),source_repository=str(self.root)))
        self.before_template=self.put('before/template',template)
        target_template=copy.deepcopy(template);target_template.update(source_head=self.after['head'],source_sha256=after_cfg['source_sha256'])
        self.after_template=self.put('target/template',target_template)
        before_policy['delivery_tail']['review_template_sha256']=self.before_template['sha256']
        after_policy=copy.deepcopy(before_policy);after_policy['source_head']=self.after['head']
        after_policy['delivery_tail'].update(source_head=self.after['head'],review_template_sha256=self.after_template['sha256'])
        for grant in after_policy['new_work']['grants']: grant['producer']['source_sha256']='b'*64
        self.before_policy=self.put('before/policy',before_policy);self.after_policy=self.put('target/policy',after_policy)
        for cfg,policy_ref,template_ref in ((before_cfg,self.before_policy,self.before_template),(after_cfg,self.after_policy,self.after_template)):
            cfg.update(version=1,owner='root-owner',runtime_root=str(self.root/'runtime'),catalog=str(self.root/'catalog'),
                workflow_sha256='d'*64,policy_sha256='c'*64,installation_sha256='e'*64,
                owner_intake_policy=policy_ref,native_review_template=template_ref)
        self.before_cfg=self.put('before/config',before_cfg);self.after_cfg=self.put('target/config',after_cfg)
        header,args=DirectV1WholeBodyTests.header_fixture(self)
        args['before_selection']['UNIT-A']['context']['pending_unit_review']['source_sha256']=before_cfg['source_sha256']
        args['target_selection']['UNIT-A']['context']['pending_unit_review']['source_sha256']=after_cfg['source_sha256']
        args['before_state']['config_sha256']=self.before_cfg['sha256'];args['target_state']['config_sha256']=self.after_cfg['sha256']
        self.before_state=self.put('before/state',args['before_state']);self.after_state=self.put('target/state',args['target_state'])
        self.before_selection=self.put('before/selection',args['before_selection']);self.after_selection=self.put('target/selection',args['target_selection'])
        original_source=self.put('original-source-seven',dict(repository='maldous/offmenu',head='a'*40,tree='1'*40,
            branch='original',checkout=str(self.root/'original'),accepted=None,ref=None))
        originals=args['original_units'];originals[0].update(version=1,kind='native-adoption-original-unit-v1',project_id=self.project,role='native-coding-v1',
            sourceRef=original_source,identityRef=self.put('identity',dict(version=1,kind='native-adoption-unit-identity-v1',category='retained-intake',fingerprint='c'*64,evidence=self.authority,reader='stokowski_prepare.owner_policy_qualification_record')),original_qualification=self.authority,original_attempt=self.authority)
        header['rows'][0]['invariant_source']=original_source['sha256']
        pointers=[c['pointer'] for c in header['allowed_header_changes']]
        header.update(owner='root-owner',project_scope=self.scope,baseline=self.before,target=self.after,
            current_state=self.before_state,current_configuration=self.before_cfg,current_selection=self.before_selection,
            target_state=self.after_state,target_selection=self.after_selection,review=self.authority,
            whole_before_fingerprint=adoption.fingerprint(args['before_state']),whole_after_fingerprint=adoption.fingerprint(args['target_state']),
            unchanged_projection_fingerprint=adoption.fingerprint(adoption._without(args['before_state'],pointers)))
        header['allowed_header_changes']=[dict(pointer=path,before_fingerprint=adoption.fingerprint(adoption._at(args['before_state'],path)),
            after_fingerprint=adoption.fingerprint(adoption._at(args['target_state'],path))) for path in pointers]
        self.header_ref=self.put('header',header)
        observed={'configuration':self.before_cfg,'policy':self.before_policy,'review_template':self.before_template,
                  'state':self.before_state,'selection':self.before_selection}
        facts=dict(version=1,kind='native-adoption-current-facts-v1',owner='root-owner',observed_at='2026-11-05T00:00:00Z',
            project_scope=self.scope,source=self.before,original_units=originals,
            semantic_consumers=[dict(id=key,role=role,current={},required={}) for key,role in adoption.CONSUMERS],
            authority=self.authority,provenance=dict(requirements=[self.authority],current_observations=list(observed.values()),
                construction='direct-authoritative-v1',retained_fact_fingerprint='f'*64,intent_nonce='a'*64),
            proof_freshness=dict(max_age_seconds=30,max_future_skew_seconds=1,authority=self.authority))
        axes={key:dict(retained=True) for key in adoption.AXES}
        for consumer in facts['semantic_consumers']: consumer.update(current=axes,required=axes)
        for key,ref in observed.items():
            facts[key]=self.put('facts/'+key,dict(version=1,kind='native-adoption-runtime-facts-v1',
                payload_type='review-template' if key=='review_template' else key,source=self.before,
                observed_at=facts['observed_at'],observed=ref,authorised_payload=ref,
                canonical_requirements=self.authority,authority=self.authority,
                observed_semantics_fingerprint=adoption.fingerprint(self.value(ref)),
                authorised_semantics_fingerprint=adoption.fingerprint(self.value(ref))))
        self.facts_ref=self.put('facts',facts)
        opid=adoption.fingerprint(dict(owner='root-owner',project_scope=self.scope,baseline=self.before,target=self.after,intent_nonce='a'*64))
        platform=self.put('target/platform',dict(version=1,kind='native-publisher-platform-config-v1',
            appId=5554359,installationId=177187048,repositoryId=1416253963,publisherUid=984,publisherGid=976,
            logicalOwner='root-owner',sourceHead=self.after['head'],codePins=after_cfg['source_sha256'],
            pythonSha256='f'*64,native_policy=dict(version=1,kind='native-source-publication-policy-v1',
                owner='root-owner',project_ids=[self.project],controller_runtime=str(self.root/'runtime'),
                source_head=self.after['head'],source_sha256=after_cfg['source_sha256'],owner_python_sha256='f'*64,
                profiles={'profile':dict(allowed_paths=['worker.py'])},automatic_integration_enabled=True)))
        self.proposal=dict(version=1,kind='native-adoption-target-proposal-v1',operation_id=opid,owner='root-owner',project_scope=self.scope,
            baseline=self.before,target=self.after,current_facts=self.facts_ref,configuration=self.after_cfg,
            policy=self.after_policy,review_template=self.after_template,publisher_patch=platform,selected_header=self.header_ref,
            typed_changes=[dict(path='configuration',before_sha256=self.before_cfg['sha256'],after_sha256=self.after_cfg['sha256'],authority=self.authority)],
            retained_grants_fingerprint='a'*64,retained_unknowns_fingerprint='b'*64,retained_roles_profiles_fingerprint='c'*64,
            target_state=self.after_state,target_selection=self.after_selection)
        package=dict(version=1,kind='native-adoption-source-package-v1',source=self.after,
            files={'contracts/native-adoption-v1.schema.json':self.schema_ref['sha256']},static_manifest=self.authority,
            git_evidence=self.authority,import_closure=self.authority,git_index=self.authority,
            fixed_siblings={key:name for key,name in adoption._GUARD_MECHANISMS.items() if key in
                ('publisher_observer','assets','consumer_validator','validation_settings','operator')},
            locations={key:str(self.root/key) for key in ('prepared_source_root','installed_source_root','prepared_runtime_root',
                'installed_runtime_root','artifact_root','publisher_sibling_directory','consumer_sibling_directory','root_directory')})
        package_ref=self.put('package',package)
        acceptance=self.put('acceptance',dict(version=1,kind='native-adoption-source-acceptance-v1',decision='accepted-source-only',
            owner='root-owner',project_scope=self.scope,source=self.after,source_package=package_ref,
            source_manifest_sha256=self.authority['sha256'],author_result=self.authority,independent_review=self.authority))
        self.operation=dict(version=1,kind='native-adoption-operation-v1',operation_id=opid,owner='root-owner',project_scope=self.scope,
            baseline=self.before,target=self.after,current_facts=self.facts_ref,target_proposal=self.put('proposal',self.proposal),
            source_package=package_ref,source_acceptance=acceptance,impact=self.authority,alignment=self.authority,
            mechanism_pins={key:'f'*64 for key in adoption.MECHANISMS},artifact_namespace=dict(root=str(self.root),operation_directory='synthetic'))
        self.repin()

    def put(self,name,value):
        path=self.root/(name+'.json');path.parent.mkdir(parents=True,exist_ok=True)
        raw=adoption.wire(value);path.write_bytes(raw)
        return dict(path=str(path),sha256=adoption.digest(raw))

    def value(self,ref): return json.loads(Path(ref['path']).read_bytes())

    def repin(self):
        self.operation_ref=self.put('operation',self.operation)
        self.phase_ref=self.put('phase',dict(version=1,kind='native-adoption-phase-v1',operation=self.operation_ref,phase='describe',proofs={}))

    def inspect(self):
        return adoption.inspect_operation(self.operation_ref,self.phase_ref,schema_ref=self.schema_ref,now=1793836800)

    def test_full_frozen_graph_inspection_is_not_admission(self):
        result=self.inspect()
        self.assertEqual(result['disposition'],'inspected-V1-graph-not-admission-or-actor-proof')
        self.assertEqual(result['header_invariants']['selected'],['UNIT-A'])

    def test_native_original_source_seven_is_distinct_from_native_handoff_source(self):
        facts=self.value(self.facts_ref);unit=facts['original_units'][0]
        identity=self.value(unit['identityRef']);identity.update(category='native-unit',reader='CurrentWork.gate_binding')
        unit['identityRef']=self.put('native-identity',identity);unit['generation']=None
        header=self.value(self.header_ref);header['rows'][0]['invariant_generation']=None
        self.proposal['selected_header']=self.put('native-header',header)
        self.facts_ref=self.put('native-facts',facts);self.operation['current_facts']=self.facts_ref
        self.proposal['current_facts']=self.facts_ref;self.operation['target_proposal']=self.put('native-proposal',self.proposal)
        self.repin();self.inspect()
        source=self.value(unit['sourceRef'])
        self.assertEqual(set(source),{'repository','head','tree','branch','checkout','accepted','ref'})
        unit['sourceRef']=self.put('wrong-handoff-source',dict(repository='maldous/offmenu',head='a'*40,tree='1'*40,
            branch='original',base='a'*40,target='develop',policy_sha256='b'*64))
        facts['original_units'][0]=unit;self.facts_ref=self.put('handoff-facts',facts)
        self.operation['current_facts']=self.facts_ref;self.proposal['current_facts']=self.facts_ref
        self.operation['target_proposal']=self.put('handoff-proposal',self.proposal);self.repin()
        with self.assertRaisesRegex(ValueError,'original_source_seven_fields'):self.inspect()

    def test_observed_policy_is_opaque_evidence_and_not_installed_declaration(self):
        facts=self.value(self.facts_ref);envelope=self.value(facts['policy'])
        path=self.root/'opaque-installed-policy';path.write_bytes(b'opaque original body, never a V2 parser')
        envelope['observed']=dict(path=str(path),sha256=adoption.digest(path.read_bytes()))
        facts['policy']=self.put('facts/policy',envelope)
        facts['provenance']['current_observations'].append(envelope['observed'])
        self.operation['current_facts']=self.put('facts',facts)
        self.proposal['current_facts']=self.operation['current_facts']
        self.operation['target_proposal']=self.put('proposal',self.proposal);self.repin()
        self.inspect();self.assertEqual(path.read_bytes(),b'opaque original body, never a V2 parser')

    def test_observed_before_state_is_not_replaced_by_authorized_declaration(self):
        facts=self.value(self.facts_ref)
        for key in ('state','selection'):
            envelope=self.value(facts[key]);declaration=self.value(envelope['authorised_payload'])
            if key=='state': declaration['independent_fact_note']='not a working-state patch'
            elif key=='selection': declaration['OTHER']['context']['independent_fact_note']='not a selected-row write'
            envelope['authorised_payload']=self.put('declarations/'+key,declaration)
            envelope['authorised_semantics_fingerprint']=adoption.fingerprint(declaration)
            facts[key]=self.put('facts/'+key,envelope)
        self.operation['current_facts']=self.put('facts',facts)
        self.proposal['current_facts']=self.operation['current_facts']
        self.operation['target_proposal']=self.put('proposal',self.proposal);self.repin()
        result=self.inspect()
        self.assertEqual(result['header']['current_state'],self.before_state)
        self.assertNotIn('independent_fact_note',result['target']['state'])
        self.assertIn('independent_fact_note',result['current']['state'])

    def test_unselected_original_identity_missing_evidence_is_not_global_gate(self):
        facts=self.value(self.facts_ref);other=copy.deepcopy(facts['original_units'][0])
        other['identifier']='OTHER'
        missing=dict(path=str(self.root/'unselected-missing-evidence'),sha256='a'*64)
        for key in ('identityRef','sourceRef','original_qualification','original_attempt'): other[key]=missing
        facts['original_units'].append(other)
        self.operation['current_facts']=self.put('facts',facts)
        self.proposal['current_facts']=self.operation['current_facts']
        self.operation['target_proposal']=self.put('proposal',self.proposal);self.repin()
        result=self.inspect()
        self.assertEqual(result['header_invariants']['selected'],['UNIT-A'])

    def test_typed_runtime_graph_wrong_source_refuses(self):
        cfg=self.value(self.after_cfg);cfg['source_head']='c'*40
        self.proposal['configuration']=self.put('target/config',cfg)
        self.operation['target_proposal']=self.put('proposal',self.proposal);self.repin()
        with self.assertRaisesRegex(ValueError,'actual_runtime_source_owner'):self.inspect()


class QuiescentLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.initial=dict(owner='original',config_sha256='old',pid=4141,stopped=False,
            process_start='old-process',unknown=dict(retained=[1,2]),owner_stop_history=[dict(pid=8)],
            references={'UIF-161':dict(runtime='/retained/original')},bindings={'UIF-161':'original-binding'},
            tasks={'UIF-161':dict(history=[dict(original_uuid='retained')],native_harness=dict(selection_sha256='old'))})
        self.target=copy.deepcopy(self.initial);self.target['config_sha256']='new'
        self.header=dict(selected_identifiers=['UIF-161'],header_only=True,no_history_or_effect_changes=True,
            whole_before_fingerprint=adoption.fingerprint(self.initial),whole_after_fingerprint=adoption.fingerprint(self.target),
            allowed_header_changes=[dict(pointer=['config_sha256'],before_fingerprint=adoption.fingerprint('old'),
                after_fingerprint=adoption.fingerprint('new'))],
            unchanged_projection_fingerprint=adoption.fingerprint(adoption._without(self.initial,[['config_sha256']])))
        self.observed={'UIF-161':{}}
        self.q=copy.deepcopy(self.initial);self.q.update(stopped=True,child_cleanup_proven=True)
        self.service=dict(ActiveState='active',SubState='running',MainPID='4141')

    def derive(self):
        source=actual_stop_test_sources()
        return adoption.quiescent_target(self.initial,self.target,self.q,self.header,
            source_pins={name:adoption.digest(raw) for name,raw in source.items()},source_bytes=source,
            service_before=self.service,observations=self.observed)

    def test_normal_stop_preserves_complete_unknown_history_and_original_identity(self):
        result=self.derive()
        expected=copy.deepcopy(self.q);expected['config_sha256']='new'
        self.assertEqual(result,expected);self.assertEqual(self.initial['stopped'],False)
        self.assertEqual(self.target['stopped'],False)
        self.assertEqual(result['owner_stop_history'],self.initial['owner_stop_history'])

    def test_final_observe_may_append_exact_independently_opened_attempt_record(self):
        record=dict(path='/retained/original/attempts/UIF-161/receipt.json',sha256='a'*64,
            record=dict(child_tree_gone=True,original_uuid='same'))
        self.observed['UIF-161']['receipt.json']=record
        self.q['tasks']['UIF-161']['receipt.json']=copy.deepcopy(record)
        self.assertEqual(self.derive()['tasks'],self.q['tasks'])
        self.q['tasks']['UIF-161']['receipt.json']['record']['original_uuid']='rewritten'
        with self.assertRaisesRegex(ValueError,'unsupported_stop_state_transition'):self.derive()

    def test_cleanup_value_is_computed_from_actual_observed_intents_and_receipts(self):
        value=dict(path='/retained/original/attempts/UIF-161/intent.json',sha256='a'*64,record=dict(original_uuid='same'))
        self.observed['UIF-161']['intent.json']=value;self.q['tasks']['UIF-161']['intent.json']=copy.deepcopy(value)
        with self.assertRaisesRegex(ValueError,'unsupported_stop_state_transition'):self.derive()
        self.q['child_cleanup_proven']=False
        self.assertFalse(self.derive()['child_cleanup_proven'])

    def test_no_permission_identity_source_history_unknown_or_task_progress_mask(self):
        for key,value in [('owner','new-owner'),('bindings',{}),('process_start','new-process'),
                ('unknown',{}),('owner_stop_history',[]),('references',{}),('pid',4142)]:
            with self.subTest(key=key):
                old=copy.deepcopy(self.q);self.q[key]=value
                with self.assertRaisesRegex(ValueError,'unsupported_stop_state_transition'):self.derive()
                self.q=old
        self.q['tasks']['UIF-161']['history'].append(dict(new='unexplained-progress'))
        with self.assertRaisesRegex(ValueError,'unsupported_stop_state_transition'):self.derive()

    def test_existing_observation_cannot_be_rewritten_even_to_new_actual_file(self):
        old=dict(path='/retained/original/attempts/UIF-161/receipt.json',sha256='b'*64,record=dict(child_tree_gone=True))
        self.initial['tasks']['UIF-161']['receipt.json']=old
        self.target=copy.deepcopy(self.initial);self.target['config_sha256']='new'
        self.header.update(whole_before_fingerprint=adoption.fingerprint(self.initial),
            whole_after_fingerprint=adoption.fingerprint(self.target),
            unchanged_projection_fingerprint=adoption.fingerprint(adoption._without(self.initial,[['config_sha256']])))
        self.observed['UIF-161']['receipt.json']=dict(old,sha256='c'*64)
        with self.assertRaisesRegex(ValueError,'retained_record_rewritten'):self.derive()

    def test_inactive_cut_requires_exact_F_and_still_derives_from_original_header(self):
        self.service=dict(ActiveState='inactive',SubState='dead',MainPID='0');self.observed={};self.q=copy.deepcopy(self.initial)
        self.assertEqual(self.derive(),self.target)
        self.q['stopped']=True
        with self.assertRaisesRegex(ValueError,'inactive_state_changed'):self.derive()

    def test_unreviewed_source_or_nonfinite_pointer_has_no_lifecycle_authority(self):
        with self.assertRaisesRegex(ValueError,'actual_implementation_pin'):
            adoption.quiescent_target(self.initial,self.target,self.q,self.header,source_pins={},
                source_bytes=actual_stop_test_sources(),
                service_before=self.service,observations=self.observed)
        self.header['allowed_header_changes'][0]['pointer']=['owner']
        with self.assertRaisesRegex(ValueError,'non_owned_pointer'):self.derive()


class RepeatedUpgradeSourceTests(unittest.TestCase):
    """True consecutive source epochs; only synthetic Root custody is seamed."""
    OLD='5b8ca36e3a212d60db7b74bb8ccb37e3993bb01e'
    FIRST='5bf0561a0a62d08cc7fc625e87e6e31a8a1e6f09'

    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)
        checkout=Path(adoption.__file__).resolve().parents[2]
        objects=subprocess.check_output(['/usr/bin/git','-C',str(checkout),'rev-parse','--git-path','objects']).decode().strip()
        objects=Path(objects);objects=objects if objects.is_absolute() else checkout/objects
        self.repository=self.root/'independent';self.installed=self.root/'installed'
        for directory in (self.repository,self.installed):
            directory.mkdir();self.git(directory,'init','-q')
            alternate=directory/'.git/objects/info/alternates';alternate.write_text(str(objects.resolve())+'\n')
        (self.installed/'.git/objects/info/alternates').write_text(str(self.repository/'.git/objects')+'\n'+str(objects.resolve())+'\n')
        self.second_target=self.git(self.repository,'-c','user.name=Fixture','-c','user.email=fixture@example.invalid',
            'commit-tree',self.git(self.repository,'rev-parse',self.FIRST+'^{tree}'),'-p',self.FIRST,'-m','Synthetic second target')
        self.install_source(self.OLD)
        for seam in (patch.object(adoption,'root_custody'),patch.object(adoption,'_guard_protected',side_effect=self.protected)):
            seam.start();self.addCleanup(seam.stop)

    def git(self,path,*args):
        return subprocess.check_output(['/usr/bin/git','--no-replace-objects','-C',str(path),*args],stderr=subprocess.PIPE).decode().strip()

    def protected(self,ref):
        raw=Path(ref['path']).read_bytes();self.assertEqual(adoption.digest(raw),ref['sha256']);return raw

    def install_source(self,head):
        self.git(self.installed,'update-ref','refs/heads/lifecycle',head)
        self.git(self.installed,'symbolic-ref','HEAD','refs/heads/lifecycle')
        self.git(self.installed,'read-tree',head)
        blobs={name:subprocess.check_output(['/usr/bin/git','--no-replace-objects','-C',str(self.repository),
            'show',head+':'+name],stderr=subprocess.PIPE) for name in (adoption._STOP_ADAPTER,adoption._STOP_WORKSPACE)}
        for name,raw in blobs.items():
            path=self.installed/name;path.parent.mkdir(parents=True,exist_ok=True)
            if path.exists():path.chmod(0o644)
            path.write_bytes(raw);path.chmod(0o444)
        return {name:adoption.digest(raw) for name,raw in blobs.items()}

    def context(self,baseline,target):
        evidence=dict(source=dict(head=target,tree=self.git(self.repository,'rev-parse',target+'^{tree}')),repository=str(self.repository))
        path=self.root/('evidence-'+baseline);path.write_bytes(adoption.wire(evidence)+b'\n')
        return dict(operation=dict(baseline=dict(head=baseline,tree=self.git(self.repository,'rev-parse',baseline+'^{tree}')),
            target=evidence['source']),package=dict(git_evidence=dict(path=str(path),sha256=adoption.digest(path.read_bytes())),
            locations=dict(installed_source_root=str(self.installed))))

    def test_two_consecutive_active_upgrades_use_first_installed_source_as_second_baseline(self):
        initial=dict(owner='original',config_sha256='old-config',pid=4141,stopped=False,references={},tasks={},
            unknown=dict(retained=['all']),owner_stop_history=[dict(original_uuid='old')])
        previous=None
        for index,(baseline,target) in enumerate(((self.OLD,self.FIRST),(self.FIRST,self.second_target))):
            self.assertEqual(self.git(self.installed,'rev-parse','HEAD'),baseline)
            pins={name:adoption.digest((self.installed/name).read_bytes()) for name in (adoption._STOP_ADAPTER,adoption._STOP_WORKSPACE)}
            if index:
                self.assertEqual(pins[adoption._STOP_ADAPTER],'8cf2459ff5743953d9f473887453cc3236072925a88ee80695b4224e45adf6c3')
                self.assertNotEqual(pins,previous)
            context=self.context(baseline,target)
            blobs=adoption._root_stop_sources(context,pins,actual_installed=True)
            declared=copy.deepcopy(initial);declared['config_sha256']='target-'+str(index)
            header=dict(selected_identifiers=[],header_only=True,no_history_or_effect_changes=True,
                whole_before_fingerprint=adoption.fingerprint(initial),whole_after_fingerprint=adoption.fingerprint(declared),
                unchanged_projection_fingerprint=adoption.fingerprint(adoption._without(initial,[['config_sha256']])),
                allowed_header_changes=[dict(pointer=['config_sha256'],before_fingerprint=adoption.fingerprint(initial['config_sha256']),
                    after_fingerprint=adoption.fingerprint(declared['config_sha256']))])
            q=copy.deepcopy(initial);q.update(stopped=True,child_cleanup_proven=True)
            installed=adoption.quiescent_target(initial,declared,q,header,source_pins=pins,source_bytes=blobs,
                service_before=dict(ActiveState='active',SubState='running',MainPID=str(initial['pid'])),observations={})
            self.assertEqual(installed['unknown'],initial['unknown']);self.assertEqual(installed['owner_stop_history'],initial['owner_stop_history'])
            self.assertTrue(installed['stopped']);self.assertFalse(declared['stopped'])
            self.install_source(target)
            # Original baseline blobs still come from independent immutable Git,
            # after the installed source is replaced; no old-map reminting.
            self.assertEqual(adoption._root_stop_sources(context,pins),blobs)
            previous=pins
            initial=copy.deepcopy(installed)
            initial['owner_stop_history'].append(dict(pid=initial['pid'],stopped=True))
            initial.update(pid=5151,stopped=False)  # Explicit synthetic next startup observation.
        self.assertEqual(self.git(self.installed,'rev-parse','HEAD'),self.second_target)

    def test_true_second_source_with_old_map_refuses_even_for_inactive_state(self):
        blobs=actual_stop_test_sources(self.FIRST);old=actual_stop_test_sources(self.OLD)
        oldpins={name:adoption.digest(raw) for name,raw in old.items()}
        with self.assertRaisesRegex(ValueError,'actual_implementation_pin'):
            adoption.quiescent_target({}, {}, {}, {},source_pins=oldpins,source_bytes=blobs,
                service_before=dict(ActiveState='inactive',SubState='dead',MainPID='0'),observations={})

    def test_changed_persistence_dependency_or_binding_refuses_despite_true_raw_pins(self):
        blobs=actual_stop_test_sources(self.FIRST)
        raw=blobs[adoption._STOP_ADAPTER]
        mutations=[raw.replace(b"current.state['stopped'] = True",b"current.state['stopped'] = False"),
            raw.replace(b'def file_sha(path):',b'def file_sha(path):\n    return "unreviewed"'),
            raw+b'\ncheckpoint = lambda *a: None\n',raw+b'\ndef checkpoint(*a): pass\n',
            raw+b'\nCurrentWork.observe = lambda self, issue: None\n',raw+b'\nimport unreviewed_dependency\n']
        for mutation in mutations:
            with self.subTest(sha=adoption.digest(mutation)):
                self.assertNotEqual(mutation,raw)
                changed=dict(blobs);changed[adoption._STOP_ADAPTER]=mutation
                pins={name:adoption.digest(value) for name,value in changed.items()}
                with self.assertRaises(ValueError):adoption.qualify_stop_sources(pins,changed)
        changed=dict(blobs);changed[adoption._STOP_WORKSPACE]+=b'\n# unreviewed checkpoint source\n'
        with self.assertRaisesRegex(ValueError,'unreviewed_checkpoint_implementation'):
            adoption.qualify_stop_sources({name:adoption.digest(value) for name,value in changed.items()},changed)

    def test_actual_installed_source_drift_and_wrong_baseline_tree_refuse(self):
        self.install_source(self.FIRST);context=self.context(self.FIRST,self.second_target)
        pins={name:adoption.digest(raw) for name,raw in actual_stop_test_sources(self.FIRST).items()}
        path=self.installed/adoption._STOP_ADAPTER;path.chmod(0o644);path.write_bytes(path.read_bytes()+b'\n# drift\n')
        with self.assertRaisesRegex(ValueError,'actual_implementation_pin'):
            adoption._root_stop_sources(context,pins,actual_installed=True)
        context['operation']['baseline']['tree']='a'*40
        with self.assertRaisesRegex(ValueError,'original_Git_tree'):
            adoption._root_stop_sources(context,pins,actual_installed=True)


class QuiescentCutTests(unittest.TestCase):
    """Actual temporary Q/raw evidence/CAS; Root/source/kernel custody seams."""
    def setUp(self):
        QuiescentLifecycleTests.setUp(self)
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)
        directory_seam=patch.object(adoption,'_root_directory',side_effect=lambda p:Path(p))
        directory_seam.start();self.addCleanup(directory_seam.stop)
        self.runtime=self.root/'runtime';self.runtime.mkdir();self.source=self.root/'source';self.source.mkdir()
        self.stored=[];self.boundaries=0
        def save(name,value,raw=None,mode=0o444):
            raw=adoption.wire(value)+b'\n' if raw is None else raw
            path=self.root/name;path.write_bytes(raw);path.chmod(mode)
            return dict(path=str(path),sha256=adoption.digest(raw))
        self.save=save
        # Actual immutable baseline blobs; Git transport and Root custody below
        # remain explicit seams, not real host/source installation evidence.
        self.source_bytes=actual_stop_test_sources()
        self.pins={name:adoption.digest(raw) for name,raw in self.source_bytes.items()}
        for name,raw in self.source_bytes.items():
            path=self.source/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw);path.chmod(0o444)
        self.initial['references']={};self.q['references']={};self.target['references']={}
        self.header.update(whole_before_fingerprint=adoption.fingerprint(self.initial),
            whole_after_fingerprint=adoption.fingerprint(self.target),
            unchanged_projection_fingerprint=adoption.fingerprint(adoption._without(self.initial,[['config_sha256']])))
        self.header['current_state']=save('F',self.initial)
        self.header['target_state']=save('T0',self.target)
        self.header['current_configuration']=save('old-config',dict(source_sha256=self.pins,runtime_root=str(self.root)))
        self.state_path=self.runtime/'current-owner.json';self.state_path.write_bytes(adoption.wire(self.initial)+b'\n');self.state_path.chmod(0o600)
        state_before=adoption._root_existing_slot
        def slot(path,**kwargs):
            raw,metadata=state_before(path,**kwargs)
            if kwargs.get('protected'):metadata.update(uid=0,gid=0)
            return raw,metadata
        self.context=dict(directory=self.root,operation=dict(operation_id='d'*64,
            baseline=dict(head='a'*40,tree='b'*40),source_package=save('package',{}),
            target_proposal=save('proposal-ref',{}),current_facts=save('facts',{})),
            package=dict(locations=dict(installed_runtime_root=str(self.runtime),installed_source_root=str(self.source)),
                git_evidence=save('git-evidence',dict(source=dict(head='c'*40,tree='e'*40),repository=str(self.source)))),
            proposal=dict(selected_header=save('header',self.header),target_state=self.header['target_state'],
                publisher_patch=save('P-target',{})),guard=SimpleNamespace(operation=save('operation',{})))
        self.context['operation']['target']=dict(head='c'*40,tree='e'*40)
        phase=save('apply',dict(version=1,kind='native-adoption-phase-v1',phase='apply',operation=self.context['guard'].operation))
        self.context['guard'].phase=phase;self.context['phase']=dict(proofs=dict(prepared_stage=save('prepared-stage',{})))
        target_binding=save('target-binding',{});prepare_phase=save('prepare-phase',{})
        oldraw,metadata=slot(self.state_path,protected=False)
        row=dict(purpose='state',identifier=None,source=self.header['target_state'],
            destination=dict(path=str(self.state_path),sha256=self.header['target_state']['sha256']),
            uid=metadata['uid'],gid=metadata['gid'],mode=metadata['mode'])
        manifest=dict(operation=self.context['guard'].operation,target_proposal=self.context['operation']['target_proposal'],
            current_facts=self.context['operation']['current_facts'],source_package=self.context['operation']['source_package'],
            phase=prepare_phase,before=dict(state=self.header['current_state']),files=[row])
        manifest_ref=save('manifest',manifest)
        self.qualified=dict(reference=manifest_ref,manifest=manifest,files=[dict(row=row,
            before=metadata,raw=Path(self.header['target_state']['path']).read_bytes())],
            destinations=dict(slots=dict(binding=dict(source=target_binding))))
        prepared=save('prepared',dict(operation=self.context['guard'].operation,
            source_package=self.context['operation']['source_package'],captured=dict(manifest=manifest_ref,prepare_phase=prepare_phase),
            target_binding=target_binding,prepared=dict(proofs=dict(stage_capture=self.context['phase']['proofs']['prepared_stage']))))
        self.attempt=dict(operation=self.context['guard'].operation,phase=phase,source_package=self.context['operation']['source_package'],
            install_manifest=manifest_ref,target_binding=target_binding,publisher_target=self.context['proposal']['publisher_patch'],
            prepared=prepared,service_before=self.service,no_replay=True)
        apath=adoption._root_operation_path(self.context,'attempt.json')
        self.attempt_ref=save(apath.name,self.attempt,mode=0o400)
        self.state_path.write_bytes(adoption.wire(self.q)+b'\n')
        self.kernel=dict(actor_uid=0,observed_at='2026-11-05T00:00:00Z',inflight=0,children_gone=True,
            locks=[dict(name=str(i),path=str(self.root/str(i)),device=3,inode=i+7,uid=0) for i in range(3)],
            actual_service=dict(MainPID='0',ActiveState='inactive',SubState='dead'),
            pool_path=str(self.root/'pool'),lease_status_sha256='c'*64,cgroup_pids=[],owned_pids=[])
        def boundary(context,locks):self.boundaries+=1;return copy.deepcopy(self.kernel)
        def git(root,*args):
            if args[0]=='show':return self.source_bytes[args[-1].split(':',1)[1]]
            return (self.context['operation']['baseline']['tree' if 'tree' in args[-1] else 'head']+'\n').encode()
        def evidence(directory,label,raw):
            self.stored.append(label);return save(label+'-'+adoption.digest(raw),None,raw=raw)
        def protected(ref):
            raw=Path(ref['path']).read_bytes()
            if adoption.digest(raw)!=ref['sha256']:raise ValueError('test actual SHA mismatch')
            return raw
        scope=adoption._BoundMutableData(str(self.runtime),str(self.root),forbidden=[str(self.source)])
        for seam in (patch.object(adoption,'_root_mutable',return_value=scope),patch.object(adoption,'root_custody'),
                patch.object(adoption,'_root_directory',side_effect=lambda p:Path(p)),
                patch.object(adoption,'_root_existing_slot',side_effect=slot),patch.object(adoption,'_root_boundary',side_effect=boundary),
                patch.object(adoption,'_root_git',side_effect=git),patch.object(adoption,'_guard_protected',side_effect=protected),
                patch.object(adoption,'_root_evidence_bytes',side_effect=evidence),patch.object(adoption,'_root_fresh')):
            seam.start();self.addCleanup(seam.stop)

    def produce(self):
        return adoption._root_quiescent_cut(self.context,self.qualified,self.attempt_ref,(7,8,9))

    def test_full_cut_precedes_proof_and_changes_only_effective_state_tuple(self):
        original=copy.deepcopy(self.qualified)
        kernel,effective=self.produce()
        proof=adoption.record(Path(kernel['path']).read_bytes());cut=adoption.record(Path(proof['evidence']['path']).read_bytes())
        self.assertEqual(set(cut),adoption._CUT_FIELDS)
        self.assertEqual(self.qualified,original);self.assertEqual(effective['manifest'],original['manifest'])
        self.assertEqual(cut['initial_state'],self.header['current_state']);self.assertEqual(cut['attempt'],self.attempt_ref)
        self.assertEqual(effective['files'][0]['before']['reference']['sha256'],cut['quiescent_state']['sha256'])
        self.assertEqual(effective['files'][0]['row']['source'],cut['installed_state'])
        self.assertEqual(adoption._root_cut_state(self.context,kernel,'installed'),cut['installed_state'])
        self.assertEqual(adoption._root_cut_state(self.context,kernel,'baseline'),cut['quiescent_state'])
        self.assertLess(self.stored.index('quiescent-state'),self.stored.index('quiescent-cut'))
        self.assertLess(self.stored.index('installed-state'),self.stored.index('kernel-proof-before'))
        self.assertEqual(self.boundaries,2)

    def test_actual_unknown_change_and_private_attempt_body_drift_refuse_before_cut(self):
        bad=copy.deepcopy(self.q);bad['unknown']={};self.state_path.write_bytes(adoption.wire(bad)+b'\n')
        with self.assertRaisesRegex(ValueError,'unsupported_stop_state_transition'):self.produce()
        self.assertEqual(self.stored,[])
        self.state_path.write_bytes(adoption.wire(self.q)+b'\n')
        apath=Path(self.attempt_ref['path']);apath.chmod(0o600);apath.write_bytes(b'{}\n');apath.chmod(0o400)
        with self.assertRaisesRegex(ValueError,'private_attempt_custody'):self.produce()

    def test_state_or_lock_change_around_capture_is_held_without_rebase(self):
        def boundary(context,locks):
            self.boundaries+=1;value=copy.deepcopy(self.kernel)
            if self.boundaries==2:value['locks'][0]['inode']+=1
            return value
        with patch.object(adoption,'_root_boundary',side_effect=boundary),self.assertRaisesRegex(ValueError,'unstable_state_or_kernel'):
            self.produce()
        self.assertNotIn('quiescent-cut',self.stored)

    def test_cut_wrong_operation_extra_key_after_proof_and_TQ_corruption_refuse(self):
        kernel,_=self.produce();proof=adoption.record(Path(kernel['path']).read_bytes())
        cut=adoption.record(Path(proof['evidence']['path']).read_bytes())
        def check(value):
            suffix=adoption.fingerprint(value)
            changed=self.save('changed-cut-'+suffix,value);p=dict(proof,evidence=changed)
            return adoption._root_cut_state(self.context,self.save('changed-proof-'+suffix,p),'installed')
        bad=dict(cut,extra=cut['operation'])
        with self.assertRaisesRegex(ValueError,'closed_quiescent_cut'):check(bad)
        bad=dict(cut,operation=self.save('other-operation',{}))
        with self.assertRaisesRegex(ValueError,'original_graph'):check(bad)
        with self.assertRaisesRegex(ValueError,'before_kernel'):
            adoption._root_cut_state(self.context,self.save('after-proof',dict(proof,phase='after')),'installed')
        bad=dict(cut,installed_state=self.save('corrupted-TQ',dict(unreviewed=True)))
        with self.assertRaisesRegex(ValueError,'independent_installed_bytes'):check(bad)
        bad=dict(cut,kernel_observation=self.save('bad-raw-kernel',dict(self.kernel,inflight=1)))
        with self.assertRaisesRegex(ValueError,'raw_kernel_join'):check(bad)


class BoundMutableDataFDTests(unittest.TestCase):
    """Real user-ancestor namespaces/syscalls; only Root authority is synthetic."""
    def setUp(self):
        temp=tempfile.TemporaryDirectory(dir=Path(adoption.__file__).resolve().parents[2]/'.delivery')
        self.addCleanup(temp.cleanup);self.base=Path(temp.name)
        self.approved=self.base/'approved';self.approved.mkdir()
        self.app=self.base/'application';self.app.mkdir();self.app.chmod(0o775)
        self.runtime=self.app/'owner';self.runtime.mkdir();self.runtime.chmod(0o700)
        self.state=self.runtime/'current-owner.json';self.state.write_bytes(b'{"whole":"F","unknown":[1,2]}\n');self.state.chmod(0o600)
        self.catalog=self.app/'catalog.json';self.catalog.write_bytes(b'{"original":"catalog"}\n');self.catalog.chmod(0o600)
        self.template=self.runtime/'review-template.json';self.template.write_bytes(b'{"review":"old"}\n');self.template.chmod(0o640)
        self.capacity=self.runtime/'capacity-policy.json';self.capacity.write_bytes(b'{"symphony":{"pool_path":"synthetic"}}\n');self.capacity.chmod(0o600)
        selections=self.app/'task';selections.mkdir();self.selection=selections/'selection.json'
        self.selection.write_bytes(b'{"original":"selected"}\n');self.selection.chmod(0o600)
        self.source=self.base/'code';self.source.mkdir()
        def root_data(name,value):
            path=self.approved/name;raw=adoption.wire(value)+b'\n';path.write_bytes(raw);path.chmod(0o444)
            return dict(path=str(path),sha256=adoption.digest(raw))
        self.root_data=root_data
        authority=root_data('authority.json',dict(synthetic='Root-authority-only fixture'))
        cfg=dict(runtime_root=str(self.app),catalog=str(self.catalog),policy_sha256=adoption.digest(self.capacity.read_bytes()),
            native_review_template=dict(path=str(self.template),sha256=adoption.digest(self.template.read_bytes())),
            native_harness_boundaries={'UNIT-A':dict(path=str(self.selection),sha256=adoption.digest(self.selection.read_bytes()))})
        cfgref=root_data('current-declaration.json',cfg)
        initial=dict(references={'UNIT-A':dict(runtime=str(selections))},tasks={})
        state=root_data('F.json',initial);target=root_data('T0.json',initial)
        header=root_data('header.json',dict(current_state=state,selected_identifiers=['UNIT-A']))
        baseline=dict(head='a'*40,tree='b'*40)
        envelope=root_data('configuration-fact.json',dict(kind='native-adoption-runtime-facts-v1',payload_type='configuration',
            source=baseline,authority=authority,authorised_payload=cfgref))
        template_fact=root_data('template-fact.json',dict(payload_type='review-template',
            observed=root_data('template-snapshot.json',dict(review='old'))))
        facts=root_data('facts.json',dict(configuration=envelope,review_template=template_fact,authority=authority))
        self.binding=dict(schema='protected-current-owner-v1',runtime=str(self.runtime),source_root=str(self.source),
            config_sha256='c'*64,catalog_sha256=adoption.digest(self.catalog.read_bytes()),python_sha256='d'*64)
        self.binding_ref=root_data('binding.json',self.binding)
        self.context=dict(directory=self.approved,operation=dict(operation_id='e'*64,current_facts=facts,baseline=baseline),
            proposal=dict(configuration=cfgref,target_state=target,selected_header=header),
            package=dict(locations=dict(installed_runtime_root=str(self.runtime),installed_source_root=str(self.source),
                prepared_source_root=str(self.source/'prepared'),artifact_root=str(self.base/'sealed'),root_directory=str(self.base/'sealed/root'))))
        real_custody=adoption.root_custody
        def authority_custody(path):
            if Path(path).is_relative_to(self.approved):return
            return real_custody(path)
        def approved(ref):
            self.assertTrue(Path(ref['path']).is_relative_to(self.approved))
            raw=Path(ref['path']).read_bytes();self.assertEqual(adoption.digest(raw),ref['sha256']);return raw
        real_directory=adoption._root_directory
        def authority_directory(path):
            return Path(path) if Path(path)==self.approved else real_directory(path)
        for seam in (patch.object(adoption.os,'getuid',return_value=0),patch.object(adoption.os,'geteuid',return_value=0),
                patch.object(adoption,'_CURRENT_BINDING',Path(self.binding_ref['path'])),
                patch.object(adoption,'root_custody',side_effect=authority_custody),
                patch.object(adoption,'_root_directory',side_effect=authority_directory),
                patch.object(adoption,'_guard_protected',side_effect=approved)):
            seam.start();self.addCleanup(seam.stop)
        self.scope=adoption._root_mutable(self.context)
        # Only unavailable Root-private OUTPUT custody is modelled. Actual
        # UID1000 data ownership/namespace permissions need no exception.
        self.real_capture_custody=self.scope.private_capture_custody
        def root_capture_custody(fd):
            info=os.fstat(fd);self.assertEqual(info.st_uid,1000)
            adoption.need(adoption.stat.S_ISDIR(info.st_mode) and adoption.stat.S_IMODE(info.st_mode)==0o700,
                          'Root_data_private_capture_custody')
            self.scope.attributes(fd)
        seam=patch.object(self.scope,'private_capture_custody',side_effect=root_capture_custody)
        seam.start();self.addCleanup(seam.stop)

    def capture_path(self,path=None):
        path=self.state if path is None else path
        return self.approved/('e'*64+'-data-'+adoption.digest(str(path).encode()))

    def write(self,path=None,raw=b'{"whole":"TQ","unknown":[1,2]}\n',metadata=None):
        path=self.state if path is None else path
        if metadata is None:metadata=self.scope.read(path)[1]
        return adoption._root_atomic_file(self.context,path,raw,uid=metadata['uid'],gid=metadata['gid'],mode=metadata['mode'],
            before=metadata['reference']['sha256'],expected_metadata=metadata)

    def test_real_user_ancestor_state_and_template_CAS_preserve_metadata_attrs_and_other_files(self):
        self.assertEqual(self.app.stat().st_mode&0o777,0o775)
        os.setxattr(self.state,'user.custody-test',b'preserve')
        before=self.scope.read(self.state)[1];catalog=self.catalog.read_bytes();selected=self.selection.read_bytes()
        self.write(metadata=before)
        self.assertEqual((self.capture_path()/'original.json').read_bytes(),b'{"whole":"F","unknown":[1,2]}\n')
        self.assertEqual(self.state.read_bytes(),b'{"whole":"TQ","unknown":[1,2]}\n')
        after=self.scope.read(self.state)[1]
        self.assertEqual({k:after[k] for k in ('uid','gid','mode','attribute_pins')},
                         {k:before[k] for k in ('uid','gid','mode','attribute_pins')})
        self.write(self.template,b'{"review":"target"}\n')
        self.assertEqual(self.template.read_bytes(),b'{"review":"target"}\n')
        self.assertEqual(self.catalog.read_bytes(),catalog);self.assertEqual(self.selection.read_bytes(),selected)
        with self.assertRaises(ValueError):adoption.root_custody(self.runtime)

    def test_actual_destination_and_prepared_catalog_call_chain_uses_only_bound_data_exception(self):
        # Root code/config/binding custody is the ONLY authority setup seam.
        # Calling the strict helper on any application directory still fails.
        original_directory=adoption._root_directory
        def approved_directory(path):
            if Path(path).is_relative_to(self.approved) or Path(path)==self.source:return Path(path)
            return original_directory(path)
        cfgref=self.context['proposal']['configuration'];cfg=json.loads(Path(cfgref['path']).read_bytes())
        policy=self.root_data('policy.json',dict(synthetic='immutable policy'))
        cfg['owner_intake_policy']=policy
        cfgref=self.root_data('current-with-policy.json',cfg)
        actual_f=self.root_data('actual-F.json',{})
        fpath=Path(actual_f['path']);fpath.chmod(0o644);fpath.write_bytes(self.state.read_bytes());fpath.chmod(0o444)
        actual_f['sha256']=adoption.digest(fpath.read_bytes())
        header=self.root_data('destination-header.json',dict(current_configuration=cfgref,current_state=actual_f,
            selected_identifiers=['UNIT-A']))
        target=self.root_data('actual-T0.json',dict(tasks={}))
        self.context['proposal'].update(configuration=cfgref,policy=policy,review_template=cfg['native_review_template'],
            selected_header=header,target_state=target,target_selection=self.root_data('target-selections.json',{'UNIT-A':dict(original='selected')}))
        # Byte source is a separate Root-approved snapshot, not the live path.
        self.context['proposal']['review_template']=self.root_data('target-template-bytes.json',dict(review='old'))
        self.binding['config_sha256']=cfgref['sha256']
        path=Path(self.binding_ref['path']);path.chmod(0o644);path.write_bytes(adoption.wire(self.binding)+b'\n');path.chmod(0o444)
        binding=self.root_data('target-binding.json',self.binding)
        self.context['guard']=SimpleNamespace(python=dict(path='/not-executed',sha256='d'*64))
        with patch.object(adoption,'_CURRENT_CONFIG',Path(cfgref['path'])),             patch.object(adoption,'_root_directory',side_effect=approved_directory):
            result=adoption._root_install_destinations(self.context,binding)
        self.assertEqual(result['slots']['state']['before']['reference']['sha256'],adoption.digest(self.state.read_bytes()))
        self.assertEqual(result['slots']['review_template']['before']['reference']['sha256'],adoption.digest(self.template.read_bytes()))
        self.assertEqual(result['selected_before']['UNIT-A']['reference']['sha256'],adoption.digest(self.selection.read_bytes()))
        self.template.write_bytes(b'{"changed":"outside original observation"}\n')
        with patch.object(adoption,'_CURRENT_CONFIG',Path(cfgref['path'])),             patch.object(adoption,'_root_directory',side_effect=approved_directory),             self.assertRaisesRegex(ValueError,'original_observed_pin'):
            adoption._root_install_destinations(self.context,binding)

    def test_catalog_hash_and_readonly_purpose_are_not_mutable_authority(self):
        self.assertEqual(adoption._root_data_slot(self.context,self.catalog,'catalog')[0],self.catalog.read_bytes())
        with self.assertRaisesRegex(ValueError,'unapproved_access'):self.write(self.catalog)
        self.catalog.write_bytes(b'{"changed":"catalog"}\n')
        with self.assertRaisesRegex(ValueError,'catalog_binding'):adoption._root_data_slot(self.context,self.catalog,'catalog')

    def test_fixed_binding_equality_and_exact_registered_basename_scope(self):
        for path in (self.approved/'authority.json',self.source/'module.json',self.app/'unregistered.json'):
            with self.subTest(path=path),self.assertRaises(ValueError):adoption._root_data_slot(self.context,path,'selection')
        original=Path(self.binding_ref['path']);original.chmod(0o644)
        original.write_bytes(adoption.wire(dict(self.binding,runtime=str(self.app/'relocated'))));original.chmod(0o444)
        with self.assertRaisesRegex(ValueError,'relocation_held'):adoption._root_mutable(self.context)

    def test_qualified_ancestor_replacement_cannot_redirect(self):
        metadata=self.scope.read(self.state)[1];old=self.base/'moved';self.app.rename(old)
        self.runtime.mkdir(parents=True);self.state.write_bytes(b'new namespace trap');self.state.chmod(0o600)
        with self.assertRaisesRegex(ValueError,'namespace_changed'):self.write(metadata=metadata)
        self.assertEqual(self.state.read_bytes(),b'new namespace trap')
        self.assertEqual((old/'owner/current-owner.json').read_bytes(),b'{"whole":"F","unknown":[1,2]}\n')

    def test_leaf_replacement_with_same_bytes_is_not_the_original_CAS(self):
        metadata=self.scope.read(self.state)[1];replacement=self.runtime/'replacement.json'
        replacement.write_bytes(self.state.read_bytes());replacement.chmod(0o600);replacement.replace(self.state)
        with self.assertRaisesRegex(ValueError,'full_CAS'):self.write(metadata=metadata)

    def test_symlink_and_hardlink_leaf_are_never_followed(self):
        metadata=self.scope.read(self.state)[1];outside=self.base/'outside.json';outside.write_bytes(b'unchanged')
        self.state.unlink();self.state.symlink_to(outside)
        with self.assertRaises((OSError,ValueError)):self.write(metadata=metadata)
        self.assertEqual(outside.read_bytes(),b'unchanged')
        self.state.unlink();self.state.write_bytes(b'original');self.state.chmod(0o600)
        os.link(self.state,self.runtime/'alias.json')
        with self.assertRaisesRegex(ValueError,'file_metadata'):self.scope.read(self.state)

    def test_directory_symlink_and_namespace_permission_change_refuse(self):
        metadata=self.scope.read(self.state)[1];old=self.app/'old';self.runtime.rename(old);self.runtime.symlink_to(old,target_is_directory=True)
        with self.assertRaises((OSError,ValueError)):self.write(metadata=metadata)
        self.runtime.unlink();old.rename(self.runtime);self.app.chmod(0o777)
        with self.assertRaises(ValueError):self.write(metadata=metadata)

    def test_permission_attribute_and_whole_Q_drift_refuse(self):
        metadata=self.scope.read(self.state)[1]
        self.state.chmod(0o666)
        with self.assertRaisesRegex(ValueError,'file_metadata'):self.write(metadata=metadata)
        self.state.chmod(0o600);os.setxattr(self.state,'user.changed',b'new')
        with self.assertRaisesRegex(ValueError,'full_CAS'):self.write(metadata=metadata)
        os.removexattr(self.state,'user.changed');self.state.write_bytes(b'{"whole":"differentQ"}\n')
        with self.assertRaisesRegex(ValueError,'full_CAS'):self.write(metadata=metadata)

    def test_namespace_race_at_replace_writes_only_original_FD_then_holds_unknown_prefix(self):
        metadata=self.scope.read(self.state)[1];rename=self.scope.rename_no_replace;old=self.base/'original-directory'
        def rename_before_replace(source,name,target,destination):
            if destination=='original.json':
                self.app.rename(old);self.runtime.mkdir(parents=True)
                self.state.write_bytes(b'substitution trap');self.state.chmod(0o600)
            return rename(source,name,target,destination)
        with patch.object(self.scope,'rename_no_replace',side_effect=rename_before_replace),self.assertRaisesRegex(ValueError,'namespace_changed'):
            self.write(metadata=metadata)
        self.assertEqual(self.state.read_bytes(),b'substitution trap')
        self.assertFalse((old/'owner/current-owner.json').exists())
        self.assertEqual((self.capture_path()/'original.json').read_bytes(),b'{"whole":"F","unknown":[1,2]}\n')
        # A post-effect hold makes no claim that every rename race prevented a
        # prefix effect; the path swap did NOT redirect the approved FD write.

    def test_lock_file_qualifies_exact_application_role_owner_mode_and_identity(self):
        path=self.runtime/'coordinator.lock';path.touch();path.chmod(0o664)
        fd=self.scope.open_lock(path)
        try:self.assertEqual(os.fstat(fd).st_ino,path.stat().st_ino)
        finally:os.close(fd)
        path.chmod(0o666)
        with self.assertRaisesRegex(ValueError,'file_metadata'):self.scope.open_lock(path)

    def test_unqualified_Root_capture_holds_without_mutating_user_data(self):
        before=self.state.read_bytes()
        with patch.object(self.scope,'private_capture_custody',side_effect=self.real_capture_custody),\
             patch.object(self.scope,'rename_no_replace') as replace,\
             self.assertRaisesRegex(ValueError,'private_capture_custody'):
            self.write()
        replace.assert_not_called();self.assertEqual(self.state.read_bytes(),before)
        self.assertEqual(list(self.runtime.glob('.*.native-*')),[])

    def test_preexisting_writable_handle_refuses_kernel_lease_before_any_replace(self):
        before=self.state.read_bytes();writer=os.open(self.state,os.O_WRONLY)
        try:
            with patch.object(adoption.os,'replace') as replace,\
                 self.assertRaisesRegex(ValueError,'kernel_lease_unproved'):self.write()
            replace.assert_not_called();self.assertEqual(self.state.read_bytes(),before)
            self.assertEqual(list(self.runtime.glob('.*.native-*')),[])
        finally:os.close(writer)

    def test_unavailable_kernel_lease_holds_without_lock_or_CAS_fallback(self):
        before=self.state.read_bytes();real_fcntl=adoption.fcntl.fcntl;commands=[]
        def unavailable(fd,command,*args):
            commands.append(command)
            if command==adoption.fcntl.F_SETLEASE:raise OSError('synthetic unsupported filesystem')
            return real_fcntl(fd,command,*args)
        with patch.object(adoption.fcntl,'fcntl',side_effect=unavailable),\
             patch.object(adoption.os,'replace') as replace,\
             self.assertRaisesRegex(ValueError,'kernel_lease_unproved'):
            self.write()
        replace.assert_not_called();self.assertEqual(self.state.read_bytes(),before)
        self.assertEqual(commands,[adoption.fcntl.F_SETLEASE])

    def test_same_leaf_writer_after_final_CAS_is_kernel_blocked_and_prefix_holds(self):
        before=self.state.read_bytes();rename=self.scope.rename_no_replace;attempts=[]
        def mutate_after_final_CAS(source,name,target,destination):
            # Exactly the independent125 interval. O_NONBLOCK avoids waiting
            # for the kernel lease timeout in this single-threaded probe.
            try:writer=os.open(self.state,os.O_WRONLY|os.O_TRUNC|os.O_NONBLOCK)
            except BlockingIOError:attempts.append('kernel-blocked-before-truncate')
            else:
                try:os.write(writer,b'{"whole":"concurrent-new-Q","unknown":[1,2]}\n')
                finally:os.close(writer)
                self.fail('uncooperative final-interval writer was not excluded')
            self.assertEqual(self.state.read_bytes(),before)
            return rename(source,name,target,destination)
        with patch.object(self.scope,'rename_no_replace',side_effect=mutate_after_final_CAS),\
             self.assertRaisesRegex(ValueError,'write_lease_changed'):
            self.write()
        self.assertEqual(attempts,['kernel-blocked-before-truncate'])
        self.assertFalse(self.state.exists())
        self.assertEqual((self.capture_path()/'original.json').read_bytes(),before)
        # Actual prestate capture remains; the break-pending kernel condition
        # holds BEFORE installing TQ. No concurrent Q was overwritten/lost.

    def test_private_capture_permission_drift_holds_before_any_data_capture(self):
        capture=self.scope.private_capture_custody
        def unsafe(fd):
            os.fchmod(fd,0o775);return capture(fd)
        with patch.object(self.scope,'private_capture_custody',side_effect=unsafe),\
             self.assertRaisesRegex(ValueError,'private_capture_custody'):self.write()
        self.assertEqual(self.state.read_bytes(),b'{"whole":"F","unknown":[1,2]}\n')

    def test_final_interval_replaced_leaf_is_retained_and_never_overwritten(self):
        rename=self.scope.rename_no_replace;concurrent=b'{"whole":"concurrent-new-Q"}\n'
        replacement=self.runtime/'concurrent.json';replacement.write_bytes(concurrent);replacement.chmod(0o600)
        def replace_before_capture(source,name,target,destination):
            if destination=='original.json':os.replace(replacement,self.state)
            return rename(source,name,target,destination)
        with patch.object(self.scope,'rename_no_replace',side_effect=replace_before_capture),\
             self.assertRaisesRegex(ValueError,'captured_prestate_changed'):
            self.write()
        self.assertFalse(self.state.exists())
        self.assertEqual((self.capture_path()/'original.json').read_bytes(),concurrent)
        self.assertEqual((self.capture_path()/'candidate.json').read_bytes(),b'{"whole":"TQ","unknown":[1,2]}\n')

    def test_creation_in_capture_install_gap_wins_without_overwrite(self):
        rename=self.scope.rename_no_replace;before=self.state.read_bytes();concurrent=b'{"whole":"gap-new-Q"}\n'
        def create_before_install(source,name,target,destination):
            if name=='candidate.json':
                self.assertFalse(self.state.exists());self.state.write_bytes(concurrent);self.state.chmod(0o600)
            return rename(source,name,target,destination)
        with patch.object(self.scope,'rename_no_replace',side_effect=create_before_install),\
             self.assertRaises(FileExistsError):
            self.write()
        self.assertEqual(self.state.read_bytes(),concurrent)
        self.assertEqual((self.capture_path()/'original.json').read_bytes(),before)
        self.assertEqual((self.capture_path()/'candidate.json').read_bytes(),b'{"whole":"TQ","unknown":[1,2]}\n')

    def test_post_install_concurrent_Q_is_preserved_and_readback_holds(self):
        rename=self.scope.rename_no_replace;before=self.state.read_bytes();concurrent=b'{"whole":"after-install-new-Q"}\n'
        def update_after_install(source,name,target,destination):
            result=rename(source,name,target,destination)
            if name=='candidate.json':self.state.write_bytes(concurrent)
            return result
        with patch.object(self.scope,'rename_no_replace',side_effect=update_after_install),\
             self.assertRaisesRegex(ValueError,'exact_readback'):
            self.write()
        self.assertEqual(self.state.read_bytes(),concurrent)
        self.assertEqual((self.capture_path()/'original.json').read_bytes(),before)

    def test_unsupported_cross_device_capture_holds_without_fallback(self):
        before=self.state.read_bytes()
        with patch.object(self.scope,'rename_no_replace',side_effect=OSError(18,'synthetic EXDEV')),\
             self.assertRaises(OSError):
            self.write()
        self.assertEqual(self.state.read_bytes(),before)
        self.assertFalse((self.capture_path()/'original.json').exists())
        self.assertEqual((self.capture_path()/'candidate.json').read_bytes(),b'{"whole":"TQ","unknown":[1,2]}\n')

    def test_lease_acquisition_signal_window_is_blocked_drained_and_holds(self):
        real_fcntl=adoption.fcntl.fcntl;before=self.state.read_bytes()
        previous=adoption.signal.pthread_sigmask(adoption.signal.SIG_BLOCK,set())
        def break_before_owner_is_cleared(fd,command,*args):
            result=real_fcntl(fd,command,*args)
            if command==adoption.fcntl.F_SETLEASE:
                self.assertIn(adoption.signal.SIGIO,adoption.signal.pthread_sigmask(adoption.signal.SIG_BLOCK,set()))
                with self.assertRaises(BlockingIOError):os.open(self.state,os.O_WRONLY|os.O_NONBLOCK)
            return result
        with patch.object(adoption.fcntl,'fcntl',side_effect=break_before_owner_is_cleared),\
             self.assertRaisesRegex(ValueError,'write_lease_changed'):
            self.write()
        self.assertEqual(adoption.signal.pthread_sigmask(adoption.signal.SIG_BLOCK,set()),previous)
        self.assertNotIn(adoption.signal.SIGIO,adoption.signal.sigpending())
        self.assertEqual(self.state.read_bytes(),before)

    def test_kernel_lease_failure_in_transaction_keeps_attempt_and_never_restarts(self):
        fixture=TransactionFlowTests(methodName='runTest');fixture.setUp();self.addCleanup(fixture.doCleanups)
        fixture.context['_mutable_data']=self.scope;rename=self.scope.rename_no_replace;calls=[]
        def break_lease_then_replace(source,name,target,destination):
            with self.assertRaises(BlockingIOError):os.open(self.state,os.O_WRONLY|os.O_NONBLOCK)
            calls.append('blocked-writer');return rename(source,name,target,destination)
        with patch.object(adoption,'_root_install_runtime',side_effect=lambda *a,**kw:self.write()),\
             patch.object(self.scope,'rename_no_replace',side_effect=break_lease_then_replace):
            with self.assertRaisesRegex(ValueError,'write_lease_changed'):adoption._root_transaction(fixture.context)
            events=list(fixture.events);result=adoption._root_transaction(fixture.context)
        self.assertEqual(result['status'],'attempt-outcome-held');self.assertEqual(events,fixture.events)
        self.assertNotIn('start',events);self.assertEqual(calls,['blocked-writer'])

    def test_capacity_and_original_observation_are_finite_readonly_data(self):
        self.assertEqual(self.scope.read(self.capacity)[0],self.capacity.read_bytes())
        self.capacity.write_bytes(b'{"changed":"capacity"}\n')
        with self.assertRaisesRegex(ValueError,'capacity_pin'):self.scope.read(self.capacity)
        path=self.app/'task/attempts/UNIT-A/receipt.json';path.parent.mkdir(parents=True)
        path.write_bytes(b'{"child_tree_gone":true}\n');path.chmod(0o600)
        self.assertEqual(adoption._root_data_slot(self.context,path,'original-observation')[0],path.read_bytes())
        with self.assertRaisesRegex(ValueError,'unapproved_access'):self.write(path,b'changed')

    def test_temporary_filename_substitution_refuses_before_replacement(self):
        metadata=self.scope.read(self.state)[1];before=self.state.read_bytes();fsync=os.fsync
        temporary=self.capture_path()/'candidate.json'
        replaced=[]
        def replace_temporary(fd):
            fsync(fd)
            if temporary.exists() and not replaced:
                temporary.unlink();temporary.write_bytes(b'filename substitution');temporary.chmod(0o600);replaced.append(True)
        with patch.object(adoption.os,'fsync',side_effect=replace_temporary),\
             self.assertRaisesRegex(ValueError,'temporary_substituted'):
            self.write(metadata=metadata)
        self.assertFalse(self.state.exists())
        self.assertEqual((self.capture_path()/'original.json').read_bytes(),before)

    def test_physical_namespace_failure_in_transaction_never_starts_or_replays(self):
        fixture=TransactionFlowTests(methodName='runTest');fixture.setUp();self.addCleanup(fixture.doCleanups)
        fixture.context['_mutable_data']=self.scope
        metadata=self.scope.read(self.state)[1]
        def fail_runtime(*args,**kwargs):
            self.state.write_bytes(b'{"changed":"Q"}\n')
            self.write(metadata=metadata)
        with patch.object(adoption,'_root_install_runtime',side_effect=fail_runtime):
            with self.assertRaisesRegex(ValueError,'full_CAS'):adoption._root_transaction(fixture.context)
            events=list(fixture.events);result=adoption._root_transaction(fixture.context)
        self.assertEqual(result['status'],'attempt-outcome-held');self.assertEqual(events,fixture.events)
        self.assertNotIn('start',fixture.events)




class RetainedReaderSchemaTests(unittest.TestCase):
    def schema(self):
        path = Path(os.environ.get('OFFMENU_CANONICAL_V1_SCHEMA_SOURCE',
            str(Path(adoption.__file__).resolve().parents[2]/'contracts/native-adoption-v1.schema.json')))
        return json.loads(path.read_bytes())

    def test_retained_identity_rejects_obsolete_reader_and_category_mismatch(self):
        from jsonschema import Draft202012Validator, ValidationError
        validator = Draft202012Validator({'$defs': self.schema()['$defs'],
            '$ref': '#/$defs/unitIdentity'})
        identity = dict(version=1, kind='native-adoption-unit-identity-v1',
            category='retained-intake', fingerprint='a'*64,
            evidence=dict(path='/sealed/original-record', sha256='b'*64),
            reader='stokowski_prepare.owner_policy_qualification_record')
        validator.validate(identity)
        for reader in ('stokowski_prepare.owner_policy_web_intake', 'CurrentWork.gate_binding'):
            with self.subTest(reader=reader), self.assertRaises(ValidationError):
                validator.validate(dict(identity, reader=reader))
        validator.validate(dict(identity, category='native-unit', reader='CurrentWork.gate_binding'))
        with self.assertRaises(ValidationError):
            validator.validate(dict(identity, category='native-unit'))

    def test_baseline_and_installed_apis_remain_disjoint(self):
        from jsonschema import Draft202012Validator, ValidationError
        proof = self.schema()['$defs']['originalIntakeProof']
        validator = Draft202012Validator(dict(type='object',
            properties={key: proof['properties'][key] for key in ('stage', 'apis')},
            required=['stage', 'apis'], allOf=proof['allOf']))
        baseline = dict(stage='baseline', apis=[
            'stokowski_prepare.owner_policy_qualification_record',
            'stokowski_prepare._owner_qualification_proof'])
        installed = dict(stage='installed', apis=['stokowski_web_intake.derive_contract'])
        validator.validate(baseline)
        validator.validate(installed)
        for value in (dict(baseline, apis=[
                'stokowski_prepare.owner_policy_qualification_record',
                'stokowski_prepare.owner_policy_web_intake(require_admission=False)']),
                dict(baseline, apis=installed['apis']),
                dict(installed, apis=baseline['apis']),
                dict(baseline, apis=list(reversed(baseline['apis'])))):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                validator.validate(value)


if __name__ == '__main__':
    unittest.main()
