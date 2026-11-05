"""Consumer SDK joins and measured semantic refusals; no actual owner admission.

The shared graph/custody and physical runtime probes are separately tested by
settings' owner. Here that trusted graph/probe seam is injected; real V1 record
validation, file/hash/readback joins and Root036 pure named validators run.
"""
import copy
from datetime import datetime, timezone
import importlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools/delivery'))
import native_adoption_consumer_validator as C
S = C.settings

ROOT = Path(__file__).resolve().parents[2]
BASIS = ROOT


class NativeSourcePurposeJoinTests(unittest.TestCase):
    """Real SDK native receipt fixture; no intake acquisition or helper stub."""
    def native_source(self,name='UIF-102'):
        from test_native_adoption_validation_settings import SelectedRecoveryObservationTests
        fixture_test=SelectedRecoveryObservationTests('runTest')
        self.addCleanup(fixture_test.doCleanups)
        graph,_,current,selected=fixture_test.fixture()
        unit=next(u for u in graph['current']['original_units'] if u['identifier']==name)
        old_source=unit['sourceRef']
        raw=(Path(current.entries[name]['runtime'])/'current-admission.json').read_bytes()
        public=current.runtime/'original-native-admission-source.json'
        public.write_bytes(raw)
        source_ref=dict(path=str(public),sha256=S.sha(raw))
        unit['sourceRef']=source_ref
        graph['current']['provenance']['current_observations']=[
            source_ref if value==old_source else value
            for value in graph['current']['provenance']['current_observations']]
        body=S.root_record(S.root_record(unit['identityRef'])['evidence'])
        self.assertEqual(source_ref['sha256'],body['admission_sha256'])
        self.assertEqual(source_ref['sha256'],current.entries[name]['admission_sha256'])
        graph['header']['rows']=[dict(identifier=name,invariant_identity=S.fp(body),
            invariant_source=source_ref['sha256'],invariant_generation=None)]
        sample=dict(selected_records={name:selected[name]},selection_measurements={name:{
            'observation':dict(purpose='metadata-recovery',original_identity=unit['identityRef'],
                             original_source=source_ref)}})
        def forbidden(*args,**kwargs):
            raise AssertionError('native admission must not acquire an intake source')
        prepare=types.SimpleNamespace(owner_policy_task_source=forbidden)
        return graph,sample,current,prepare,unit

    def test_original_native_admission_is_not_an_intake_task_source(self):
        for name in ('UIF-102','UIF-138'):
            with self.subTest(name=name):
                graph,sample,current,prepare,_=self.native_source(name)
                before=current.state_path.read_bytes()
                C._selected_units(graph,sample,current,prepare,{})
                self.assertEqual(current.state_path.read_bytes(),before)
            self.doCleanups()

    def test_native_explicit_role_witness_uses_qualified_original_git_purpose(self):
        graph,sample,current,prepare,unit=self.native_source()
        name=unit['identifier'];selection=sample['selected_records'][name]
        qualified=S.qualify_original_source(graph,unit,selection,current=current)
        git_source=qualified['git_source'];checkout=git_source['checkout'];head=git_source['head']
        member='original.py'
        raw=S.git(checkout,'show',head+':'+member)
        contract=current.runtime/'native-role-witness.json'
        contract.write_bytes(S.wire({'sourcePins':[dict(path=member,bytes=len(raw),sha256=S.sha(raw))]}))
        policy={'web_intake':{'roles':{unit['role']:{'contract_impact':{'contract':
            dict(path=str(contract),sha256=S.sha(contract.read_bytes()))}}}}}
        before=current.state_path.read_bytes()
        C._selected_units(graph,sample,current,prepare,policy)
        self.assertEqual(current.state_path.read_bytes(),before)
        contract.write_bytes(S.wire({'sourcePins':[dict(path=member,bytes=len(raw),sha256='0'*64)]}))
        policy['web_intake']['roles'][unit['role']]['contract_impact']['contract']['sha256']=S.sha(contract.read_bytes())
        with self.assertRaisesRegex(ValueError,'actual_source_context_drift'):
            C._selected_units(graph,sample,current,prepare,policy)

    def test_native_source_snapshot_cannot_replace_original_admission_authority(self):
        graph,sample,current,prepare,unit=self.native_source()
        name=unit['identifier'];old=unit['sourceRef'];body=S.root_record(old)
        body['source']=str(current.runtime/'foreign-source')
        forged=current.runtime/'forged-native-source.json';forged.write_bytes(S.wire(body))
        unit['sourceRef']=dict(path=str(forged),sha256=S.sha(forged.read_bytes()))
        graph['current']['provenance']['current_observations']=[
            unit['sourceRef'] if ref==old else ref
            for ref in graph['current']['provenance']['current_observations']]
        graph['header']['rows'][0]['invariant_source']=unit['sourceRef']['sha256']
        sample['selection_measurements'][name]['observation']['original_source']=unit['sourceRef']
        before=current.state_path.read_bytes()
        with self.assertRaises(ValueError):
            C._selected_units(graph,sample,current,prepare,{})
        self.assertEqual(current.state_path.read_bytes(),before)

    def test_native_category_cannot_borrow_the_retained_intake_reader(self):
        graph,sample,current,prepare,unit=self.native_source()
        name=unit['identifier'];old=unit['identityRef'];identity=S.root_record(old)
        identity['reader']='stokowski_prepare.owner_policy_qualification_record'
        forged=current.runtime/'wrong-native-reader.json';forged.write_bytes(S.wire(identity))
        unit['identityRef']=dict(path=str(forged),sha256=S.sha(forged.read_bytes()))
        graph['current']['provenance']['current_observations']=[
            unit['identityRef'] if ref==old else ref
            for ref in graph['current']['provenance']['current_observations']]
        sample['selection_measurements'][name]['observation']['original_identity']=unit['identityRef']
        with self.assertRaises(ValueError):
            C._selected_units(graph,sample,current,prepare,{})


class Fixture:
    def __init__(self, directory, stage='prepared', *, test):
        self.root = Path(directory); self.stage = stage; self.counter = 0; self.test=test
        self.schema = json.loads((ROOT / 'contracts/native-adoption-v1.schema.json').read_text())
        self.now = datetime.now(timezone.utc).isoformat()
        self.op_ref = self.ref({'intent': 'synthetic'}); self.source = dict(head='b'*40, tree='c'*40)
        from test_native_adoption_validation_settings import independent_evidence_fixture
        from test_native_adoption_sealer import m as fixture_sealer
        paths = set((BASIS/'tools/delivery').glob('*.py')) | set((BASIS/'src/offmenu').rglob('*.py'))
        # Include the test harness only in these synthetic import observations.
        for module in tuple(sys.modules.values()):
            name = getattr(module,'__file__',None)
            if name and Path(name).resolve().is_relative_to(BASIS):
                paths.add(Path(name).resolve())
        self.pins = {str(p.relative_to(BASIS)): S.sha(p.read_bytes()) for p in paths}
        # Match the native runtime's controller map; import closure below still
        # pins every imported Python file independently. Test modules and domain
        # modules are not extra entries in the controller runtime's source map.
        runtime_names=('stokowski_adapter','stokowski_worker','stokowski_prepare',
            'symphony_capacity','symphony_tasks','symphony_workspace','symphony_codex',
            'symphony_protocol','windmill_runner','stokowski_operations','stokowski_stage',
            'stokowski_unit_review')
        self.runtime_pins={('tools/delivery/'+name+'.py'):self.pins['tools/delivery/'+name+'.py']
            for name in runtime_names}
        self.runtime_pins['src/offmenu/delivery/integration.py']=self.pins['src/offmenu/delivery/integration.py']
        self.controller = self.root/'controller';self.controller.mkdir()
        for relative in self.pins:
            target=self.controller/relative;target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes((BASIS/relative).read_bytes())
        self.source=self.git_commit(self.controller)
        self.task_source=self.root/'task-source';self.task_source.mkdir()
        (self.task_source/'original.py').write_text('# synthetic native task source\n')
        self.task_epoch=self.git_commit(self.task_source)
        self.entries={};self.native_bodies={};self.original_witnesses=[]
        sys.path[:0] = [str(BASIS/'tools/delivery'), str(BASIS/'src')]
        self.adapter = importlib.import_module('stokowski_adapter')
        self.prepare = importlib.import_module('stokowski_prepare')
        self.project = '11111111-1111-1111-1111-111111111111'
        self.policy = dict(schema='offmenu-owner-policy-intake/1', owner='owner', source_head=self.source['head'],
            source_branch='feature/synthetic', coordinator_runtime=str(self.root), expires_at=9999999999,
            resource_ceiling=dict(cpu_millis=1,memory_bytes=1,io_slots=.125,output_bytes=0),
            provider_requirements=dict(requested_model=self.adapter.MODEL,requested_effort='medium',route='codex-chatgpt',session_ceiling=1,max_age_seconds=300,checked_at_max_future_skew_seconds=5), installation=self.ref({'installation':'synthetic'}), contracts={})
        grant = dict(parent_role='native-coding-v1', project_id=self.project,
            team_id='22222222-2222-2222-2222-222222222222', producer=dict(kind='agent',
            source_path='tools/delivery/stokowski_worker.py', source_sha256=self.runtime_pins['tools/delivery/stokowski_worker.py']),
            scope=['src/synthetic.js'],rights='source-only-synthetic',acceptance=['Exact synthetic behavior'])
        self.policy['new_work'] = dict(version=1,grants=[grant])
        self.cfg = dict(version=1,owner='owner',runtime_root=str(self.root),catalog=str(self.root/'catalog.json'),
            source_head=self.source['head'],source_sha256=self.runtime_pins,workflow_sha256='a'*64,policy_sha256='a'*64,
            installation_sha256='a'*64, native_harness_boundaries={})
        self.template = dict(schema='native-review-template-v1', owner='owner',reviewer_owner='reviewer',
            project_id='derived',source_head=self.source['head'],source_sha256=self.runtime_pins,installation_sha256='a'*64,
            source_root='derived',validation_receipt_name='validation-receipt.json',provider='codex-chatgpt',
            model=self.adapter.MODEL,effort='medium',resources='derived',acceptance='derived',timeout_seconds=60,
            require_stopped_child=True,role='native-review-read-only',producer=dict(
                git_author=dict(name='Synthetic',email='synthetic@example.invalid'),source_repository=str(ROOT)))
        self.cfg['owner_intake_policy'] = self.ref(self.policy)
        self.cfg['native_review_template'] = self.ref(self.template)
        self.cfg_ref = self.ref(self.cfg)
        self.records = {}
        self.units = []
        rows = []
        state = dict(config_sha256=self.cfg_ref['sha256'],tasks={},native_harness_publisher_invocations={},unknown_history={'keep':[1,2]})
        for i,name in enumerate(['UIF-901','UIF-733']):
            issue_id = str(i+3)*8+'-'+str(i+3)*4+'-'+str(i+3)*4+'-'+str(i+3)*4+'-'+str(i+3)*12
            binding=dict(issue_id=issue_id,project_id=self.project,owner='owner',unit_sha256='e'*64,
                packet_sha256='f'*64,operation_id=str(i+1)*64,phase='integration')
            selected=dict(binding=binding,context=dict(pending_unit_review=dict(source_head=self.source['head'],source_sha256=self.runtime_pins),unknown='retain'),packet={'unit':name})
            self.records[name]=selected
            state['tasks'][name]=dict(native_harness=dict(selection_sha256=S.fp(selected)),unknown={'history':i})
            state['native_harness_publisher_invocations'][binding['operation_id']]=dict(selection_sha256=S.fp(selected),unknown_call='retain')
            unit,gate=self.native_unit(name,issue_id,state)
            binding['unit_sha256']=S.fp(gate)
            state['tasks'][name]['native_harness']['selection_sha256']=S.fp(selected)
            state['native_harness_publisher_invocations'][binding['operation_id']]['selection_sha256']=S.fp(selected)
            self.units.append(unit);rows.append(dict(identifier=name,before_fingerprint=S.fp(selected),after_fingerprint=S.fp(selected),invariant_identity=S.fp(gate),invariant_source=unit['sourceRef']['sha256'],invariant_generation=None))
        (self.root/'catalog.json').write_bytes(S.wire(dict(version=1,entries=list(self.entries.values()))))
        self.state=state; self.state_ref=self.ref(state);self.selections_ref=self.ref(self.records)
        self.publisher=dict(version=1,kind='native-adoption-publisher-sample-v1',operation=self.op_ref,stage=stage,
            source=self.source,actor=dict(uid=984,gid=976),publisher_closure_sha256='a'*64,
            publisher_project_ids=[self.project],owner_python_sha256='d'*64,
            publisher_policy_provenance={'source_ref':self.ref({'policy':'actual'}),'phase':stage,
                'source_role':'before' if stage=='baseline' else 'target',
                'mode':'candidate-approved-public-spec' if stage=='prepared' else 'current-sealed-policy'},
            public_view=dict(schema='offmenu-native-publication-capabilities/1',owner='owner',controller_runtime=str(self.root),
                source=dict(head=self.source['head'],sha256=self.pins),profiles={'source-only':{'allowed_paths':['src/synthetic.js']}}))
        self.stage_ref=self.ref({'evidence':self.ref({'publisher':'Root observation'})})
        self.sample=dict(version=1,kind='native-adoption-runtime-sample-v1',operation=self.op_ref,stage=stage,
            actor=dict(role='consumer',uid=1000,gid=1000),observed_at=self.now,configuration=self.cfg_ref,source=self.source,
            source_root=str(BASIS),runtime_root=str(self.root),install_root=str(self.root),python=self.ref({'python':'earlier'}),
            binding_value={'binding':'measured'},git_evidence=dict(version=1,kind='native-adoption-git-evidence-v1',source=self.source,repository=str(ROOT),source_root=str(BASIS)),
            import_closure=dict(version=1,kind='native-adoption-import-closure-v1',source=self.source,files=self.pins),
            full_state=self.state_ref,selections=self.selections_ref,selected_records=self.records,
            selection_measurements={n:dict(record_fingerprint=S.fp(v),observed=self.selections_ref,
                reader='synthetic-shared-metadata-seam',observation=dict(
                    purpose='current-context-validation',authority=self.op_ref,
                    original_identity=u['identityRef'],original_source=u['sourceRef'],
                    observer_source=self.source,context_source=dict(head=v['context']['pending_unit_review']['source_head'],
                        source_sha256=S.fp(v['context']['pending_unit_review']['source_sha256'])),
                    readers={k:dict(outcome='not-executed' if stage=='prepared' else 'returned',reason=None)
                             for k in ('selection','context','unit')}))
                for (n,v),u in zip(self.records.items(),self.units)},
            state_before_sha256=self.state_ref['sha256'],state_after_sha256=self.state_ref['sha256'],
            mode='prepared-static-only' if stage=='prepared' else 'actual-current-work',
            apis=[] if stage=='prepared' else ['stokowski_adapter.CurrentWork(read_only=True)','CurrentWork.guard()','stokowski_adapter.current_config'])
        self.readback=dict(version=1,kind='native-adoption-current-work-readback-v1',operation=self.op_ref,stage=stage,
            actor={'uid':1000},observed_at=self.now,configuration=self.cfg_ref,full_state=self.state_ref,selections=self.selections_ref,
            source=self.source,mode=self.sample['mode'],apis=self.sample['apis'],evidence=self.ref(self.sample))
        self.runtime=dict(version=1,kind='native-adoption-runtime-proof-v1',operation=self.op_ref,stage=stage,
            actor=self.sample['actor'],observed_at=self.now,configuration=self.cfg_ref,binding=self.ref(self.sample['binding_value']),source=self.source,
            source_root=str(BASIS),runtime_root=str(self.root),install_root=str(self.root),python=self.sample['python'],
            git_evidence=self.ref(self.sample['git_evidence']),import_closure=self.ref(self.sample['import_closure']),evidence=self.ref(self.readback))
        self.runtime_ref=self.ref(self.runtime)
        (self.root/'current-owner.json').write_bytes(S.wire(self.state))
        self.graph=dict(schema=self.schema,operation_ref=self.op_ref,phase_ref=self.ref({'phase':'synthetic'}),
            operation=dict(mechanism_pins=dict(consumer_validator=S.sha(Path(C.__file__).read_bytes())),
                project_scope=dict(projects=[dict(project_id=self.project,roles=['synthetic'])])),
            phase=dict(phase='validate',proofs=dict(runtime=self.runtime_ref,stage_capture=self.stage_ref)),
            current=dict(original_units=self.units,proof_freshness=dict(max_age_seconds=3600,max_future_skew_seconds=10)),
            header=dict(rows=rows,current_configuration=self.cfg_ref,current_state=self.state_ref,current_selection=self.selections_ref),
            proposal=dict(configuration=self.cfg_ref,policy=self.cfg['owner_intake_policy'],review_template=self.cfg['native_review_template'],target_state=self.state_ref,target_selection=self.selections_ref,selected_header=self.ref({'reviewed':'header'})))
        authority=self.ref({'authority':'synthetic native fixture'})
        requirement=self.ref({'requirement':'original native selections'})
        selection=self.ref(dict(version=1,kind='native-adoption-runtime-facts-v1',payload_type='selection',
            source=self.source,observed_at=self.now,observed=self.selections_ref,authorised_payload=self.selections_ref,
            canonical_requirements=requirement,authority=authority,
            observed_semantics_fingerprint=S.fp(self.records),authorised_semantics_fingerprint=S.fp(self.records)))
        self.graph['current'].update(source=self.source,authority=authority,selection=selection,
            provenance=dict(requirements=[requirement],current_observations=self.original_witnesses))
        self.graph['operation'].update(baseline=self.source,target=self.source)
        self.graph['package']=dict(git_evidence=self.ref({'repository':str(self.controller)}),
            locations={'installed_source_root':str(self.controller)})
        from test_native_adoption_validation_settings import independent_evidence_fixture
        independent_evidence_fixture(test,self.graph)
        # Expected semantic data is frozen ONCE. Subsequent mutation cases never
        # regenerate it; they must fail actual measurement/reader comparisons.
        boundaries=dict(zip(C.IDS[3:5],self.records))
        self.capture=dict(configuration=self.cfg,policy=self.policy,review_template=self.template,state=self.state)
        measured=C.projections(self.capture,self.sample,self.publisher,boundaries)
        roles=['owner-code-config','policy-role-profile','review-template','boundary-primary','boundary-secondary','selected-state-header','publisher-capability']
        self.declared=dict(version=1,kind='native-adoption-consumer-settings-v1',operation=self.op_ref,
            current_selection=self.selections_ref,source_package=self.ref({'package':'synthetic'}),stage=stage,
            proofs=dict(stage_capture=self.stage_ref,python=self.sample['python'],runtime=self.runtime_ref),
            semantic_consumers=[dict(id=n,role=role,current=copy.deepcopy(measured[n]),required=copy.deepcopy(measured[n]))for n,role in zip(C.IDS,roles)])
        self.graph['current']['semantic_consumers']=copy.deepcopy(self.declared['semantic_consumers'])
        self.settings_ref=self.ref(self.declared);self.graph['phase']['proofs']['consumer_settings']=self.settings_ref
        self.measured_witnesses=copy.deepcopy(self.sample['selection_measurements'])

    @staticmethod
    def git_commit(repository):
        def git(*args):
            return subprocess.check_output(['git','-C',str(repository),*args],stderr=subprocess.DEVNULL).decode().strip()
        git('init','-q','-b','feature/synthetic');git('add','.')
        git('-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','-qm','Synthetic source evidence')
        return dict(head=git('rev-parse','HEAD'),tree=git('rev-parse','HEAD^{tree}'))

    def native_unit(self,name,issue_id,state):
        # Genuine-shaped synthetic evidence, produced before observation; never
        # represents a production admission, lease, execution or publication.
        runtime=self.root/('native-'+name);runtime.mkdir()
        request={'issue':name,'source':'synthetic fixture'}
        task=dict(owner='owner',issue_id=issue_id,allowed_paths=['original.py'],
            resources=dict(cpu_millis=1,memory_bytes=1,io_slots=1,output_bytes=1))
        manifest=dict(version=1,project_id=self.project,branch='feature/synthetic',
            base_revision=self.task_epoch['head'],tasks={name:task})
        def write(path,value):
            path.parent.mkdir(parents=True,exist_ok=True);raw=S.wire(value);path.write_bytes(raw)
            return dict(path=str(path),sha256=S.sha(raw))
        manifest_ref=write(runtime/'manifest.json',manifest)
        request_ref=write(runtime/'requests'/(name+'.json'),request)
        policy_ref=write(runtime/'capacity-policy.json',{'synthetic':'native policy'})
        installation_ref=write(runtime/'installation.json',{'synthetic':'native installation'})
        input_ref=write(runtime/'input.json',{'synthetic':'original input'})
        admission=dict(version=1,owner='owner',issue=name,issue_id=issue_id,source=str(self.task_source),
            manifest_sha256=manifest_ref['sha256'],request_sha256=request_ref['sha256'],
            policy_sha256=policy_ref['sha256'],installation_sha256=installation_ref['sha256'],
            inputs={input_ref['path']:input_ref['sha256']})
        admission_ref=write(runtime/'current-admission.json',admission)
        entry=dict(issue=name,issue_id=issue_id,runtime=str(runtime),admission_sha256=admission_ref['sha256'])
        self.entries[name]=entry;state.setdefault('references',{})[name]=entry
        state.setdefault('bindings',{})[name]=S.fp(entry)
        binding=dict(branch=manifest['branch'],head=manifest['base_revision'],owner='owner',
            write_roots=task['allowed_paths'],resources=task['resources'],
            task_sha256=S.fp(dict(runtime=str(runtime),manifest=manifest,request=request)))
        lease=self.adapter.runtime_lease_ids(runtime,manifest)[name]
        directory=runtime/'attempts'/name
        write(directory/'intent.json',dict(binding=binding,lease=lease))
        write(directory/'dispatch-intent.json',dict(entry_sha256=S.fp(entry),owner='owner',
            request_sha256=request_ref['sha256'],manifest_sha256=manifest_ref['sha256'],expected_lease=lease))
        receipt=write(directory/'receipt.json',dict(binding_sha256=S.fp(binding),lease=lease,issue=name,
            status='succeeded',child_tree_gone=True,accepted_delivery=False))
        body=dict(project_id=self.project,issue_id=issue_id,admission_sha256=admission_ref['sha256'],
            operation_sha256=S.fp(binding),request_sha256=request_ref['sha256'],native_receipt_sha256=receipt['sha256'])
        evidence=self.ref(body);identity=self.ref(dict(version=1,kind='native-adoption-unit-identity-v1',
            category='native-unit',fingerprint=S.fp(body),evidence=evidence,reader='CurrentWork.gate_binding'))
        source=self.ref(admission)
        # Original qualification/attempt references stay distinct from their
        # unique same-byte observation witnesses.
        self.original_witnesses.extend([self.ref(manifest),self.ref(S.obj(Path(receipt['path']).read_bytes())),identity,evidence,source])
        self.native_bodies[name]=body
        return dict(version=1,kind='native-adoption-original-unit-v1',identifier=name,project_id=self.project,
            role='synthetic',generation=None,identityRef=identity,sourceRef=source,
            original_qualification=manifest_ref,original_attempt=receipt),body

    def observe_selection(self, graph, stage, configuration, identifier, selected, current=None):
        # The actual authority/original-metadata/reader grammar belongs to the
        # settings tests. This seam only supplies independently frozen results.
        if current is not None:
            current.context(identifier,review=True,observation=True)
        return copy.deepcopy(self.measured_witnesses[identifier])

    def installed(self, *, intake=False):
        self.stage='installed';self.sample['stage']='installed';self.readback['stage']='installed';self.runtime['stage']='installed'
        apis=['stokowski_adapter.CurrentWork(read_only=True)','CurrentWork.guard()','stokowski_adapter.current_config']
        self.sample.update(mode='actual-current-work',apis=apis);self.readback.update(mode='actual-current-work',apis=apis)
        self.publisher['stage']='installed';self.publisher['publisher_policy_provenance'].update(phase='installed',mode='current-sealed-policy')
        self.declared['stage']='installed'
        self.graph['operation'].update(baseline=copy.deepcopy(self.source),target=copy.deepcopy(self.source))
        self.current=types.SimpleNamespace(config=self.cfg,state=self.state,runtime=self.root,read_only=True,entries=self.entries)
        self.current._native_unit_binding=types.MethodType(self.adapter.CurrentWork._native_unit_binding,self.current)
        self.current.owner_custody=None
        self.current._check_task_control_source=types.MethodType(self.adapter.CurrentWork._check_task_control_source,self.current)
        self.calls=[]
        self.current.guard=lambda:self.calls.append('guard')
        self.current.postcoding_template=lambda identifier:(self.calls.append(('template',identifier)) or self.template)
        self.current.context=lambda identifier,**kw:self.calls.append(('context',identifier,kw))
        self.current.gate_binding=lambda issue,**kw:self.current._native_unit_binding(issue,self.entries[issue.identifier],
            Path(self.entries[issue.identifier]['runtime']),S.obj(S.read(Path(self.entries[issue.identifier]['runtime'])/'manifest.json')))
        for identifier,witness in self.sample['selection_measurements'].items():
            for reader in witness['observation']['readers'].values():reader['outcome']='returned'
        self.measured_witnesses=copy.deepcopy(self.sample['selection_measurements'])
        for consumer in self.declared['semantic_consumers']:
            for axis in ('current','required'):
                if consumer['id']==C.IDS[5]:
                    consumer[axis]['recovery']['selected_readback']={n:copy.deepcopy(v['observation'])for n,v in self.measured_witnesses.items()}
                elif consumer['id'] in C.IDS[3:5]:
                    identifier=list(self.records)[C.IDS.index(consumer['id'])-3]
                    consumer[axis]['recovery']['selected_readback']=copy.deepcopy(self.measured_witnesses[identifier]['observation'])
        self.seal_runtime()
        return self.current

    def intake(self):
        current=self.installed(intake=True);self.graph['phase']['phase']='intake'
        from symphony_capacity import digest
        name='UIF-991';generation='7'*64
        origin_policy=dict(self.policy);origin_policy['coordinator_runtime']=str(self.root)
        origin_ref=self.ref(origin_policy);origin_cfg=dict(self.cfg,owner_intake_policy=origin_ref)
        workspace=self.root/'qualification';workspace.mkdir()
        self.spec=dict(workspace=str(workspace),branch='feature/original',head='d'*40,
            resources=dict(cpu_millis=1,memory_bytes=1,io_slots=1,output_bytes=1),output='output.json')
        def native_ref(path,value):
            raw=self.prepare._publication_bytes(value);path.write_bytes(raw)
            return dict(path=str(path),sha256=S.sha(raw))
        spec_ref=native_ref(workspace/'spec.json',self.spec)
        self.authority=dict(qualification=spec_ref)
        record=dict(reference='original-qualification',owner_policy=origin_ref,selection=dict(project_id=self.project),
            qualification_intent=dict(spec=spec_ref),unknown={'retained':[4,5]})
        binding=dict(branch=self.spec['branch'],head=self.spec['head'],owner=origin_cfg['owner'],write_roots=[self.spec['output']],
                     resources=self.spec['resources'],task_sha256=digest(self.spec))
        lease='qualification-'+digest(dict(runtime=str(self.root),reference=record['reference']))[:48]
        output=dict(schema='offmenu-qualification-proposal/1',missing_inputs=[],proposal='original')
        output_ref=native_ref(workspace/'output.json',output)
        intent=dict(lease=lease,binding=binding)
        result=dict(lease=lease,origin='native-qualification',status='succeeded',child_tree_gone=True,exit_code=0,
            turn_completed=True,requested_model=self.prepare.MODEL,requested_effort='medium',provider_route='codex-chatgpt',
            authority='proposal-only',output_sha256=output_ref['sha256'],proposal=output)
        intent_ref=native_ref(workspace/'intent.json',intent);result_ref=native_ref(workspace/'result.json',result)
        self.pool=self.root/'state.sqlite'
        with sqlite3.connect(self.pool)as db:
            db.execute('create table leases(id text,binding text,fingerprint text,status text,outcome text)')
            db.execute('insert into leases values(?,?,?,?,?)',(lease,json.dumps(binding),digest(binding),'finished','succeeded'))
        (self.root/'capacity-policy.json').write_bytes(S.wire(dict(symphony=dict(pool_path=str(self.root)))))
        original=dict(web_qualifications={generation:record},unknown_intake={'preserve':True})
        self.state['intake']={name:original};(self.root/'current-owner.json').write_bytes(S.wire(self.state))
        self.sample['full_state']=self.ref(self.state);self.readback['full_state']=self.sample['full_state'];self.graph['proposal']['target_state']=self.sample['full_state']
        identity=self.ref(dict(version=1,kind='native-adoption-unit-identity-v1',category='retained-intake',fingerprint=S.fp(record),evidence=self.ref(record),reader='stokowski_prepare.owner_policy_qualification_record'))
        self.original_source=dict(repository='maldous/offmenu',head='d'*40,tree='e'*40,branch='feature/original',checkout=str(workspace),accepted=None,ref=None)
        unit=dict(version=1,kind='native-adoption-original-unit-v1',identifier=name,project_id=self.project,role='synthetic',generation=generation,
            original_qualification=spec_ref,original_attempt=result_ref,identityRef=identity,sourceRef=self.ref(self.original_source))
        # Missing/unselected evidence is intentionally unrelated to this intake.
        unused=copy.deepcopy(unit);unused['identifier']='UIF-992';unused['identityRef']={'path':str(self.root/'absent'),'sha256':'1'*64}
        self.graph['current']['original_units']=[*self.units,unused,unit]
        self.graph['phase']['proofs']['selected_original_unit']=self.ref(unit);self.selected_unit=unit
        refs=dict(spec=spec_ref,intent=intent_ref,result=result_ref,output=output_ref,origin_policy=origin_ref)
        self.origin_cfg=origin_cfg;self.origin_policy=origin_policy;self.original_record=record
        self.fake_refs=refs
        self.seal_runtime()
        # The real Root036 Pool reader below performs its actual SQLite mode=ro
        # SELECT and ALL terminal/intent/result/output checks. Only pre-authorised
        # producer-front data is injected; no fake completed-row callback.
        self.patches=[patch.object(self.prepare,'owner_intake_policy',side_effect=lambda cfg:self.policy),
            patch.object(self.prepare,'_owner_web_record',side_effect=lambda *args:(record,origin_cfg,origin_policy)),
            patch.object(self.prepare,'owner_qualification_spec',return_value=(self.spec,self.authority)),
            patch.object(self.prepare,'owner_policy_authority',return_value=({},self.authority)),
            patch.object(self.prepare,'qualification_directory',side_effect=lambda p:Path(p)),
            patch.object(self.prepare,'owner_policy_task_source',return_value=self.original_source)]
        def read_intake(cfg,identifier,require_admission=False):
            if identifier!=name or require_admission:raise ValueError('unexpected intake/admission')
            self.prepare._owner_qualification_proof(origin_cfg,origin_policy,record)
            return dict(admission=None,role='synthetic',qualification_refs=refs)
        self.read_intake=read_intake
        self.patches.append(patch.object(self.prepare,'owner_policy_web_intake',
            side_effect=AssertionError('baseline must not derive an old web role')))
        return unit

    def baseline_original(self):
        unit=self.intake()
        self.cfg['owner_intake_policy']=self.original_record['owner_policy']
        cfgref=self.ref(self.cfg);self.current.config=self.cfg
        self.sample.update(stage='baseline',configuration=cfgref)
        self.readback.update(stage='baseline',configuration=cfgref)
        self.runtime.update(stage='baseline',configuration=cfgref)
        self.declared['stage']='baseline'
        self.graph['header'].update(current_configuration=cfgref,current_state=self.sample['full_state'])
        self.state['config_sha256']=cfgref['sha256']
        (self.root/'current-owner.json').write_bytes(S.wire(self.state))
        state_ref=self.ref(self.state);self.sample['full_state']=state_ref;self.readback['full_state']=state_ref
        self.sample['state_before_sha256']=self.sample['state_after_sha256']=state_ref['sha256']
        self.graph['header']['current_state']=state_ref
        self.seal_runtime()
        return unit

    def new_runtime(self):
        self.policy=copy.deepcopy(self.policy);self.policy['source_head']=self.graph['operation']['target']['head']
        self.policy['web_intake']={'version':1,'current_permissions':'synthetic-only'}
        self.cfg=copy.deepcopy(self.cfg);self.cfg['source_head']=self.graph['operation']['target']['head']
        self.cfg['owner_intake_policy']=self.ref(self.policy)
        self.template=copy.deepcopy(self.template);self.template['source_head']=self.cfg['source_head']
        self.cfg['native_review_template']=self.ref(self.template)
        cfgref=self.ref(self.cfg);self.current.config=self.cfg
        self.sample.update(stage='installed',source=copy.deepcopy(self.graph['operation']['target']),configuration=cfgref)
        self.sample['git_evidence']['source']=copy.deepcopy(self.sample['source'])
        self.sample['import_closure']['source']=copy.deepcopy(self.sample['source'])
        self.readback.update(stage='installed',source=copy.deepcopy(self.sample['source']),configuration=cfgref)
        self.runtime.update(stage='installed',source=copy.deepcopy(self.sample['source']),configuration=cfgref)
        self.runtime['git_evidence']=self.ref(self.sample['git_evidence']);self.runtime['import_closure']=self.ref(self.sample['import_closure'])
        self.state=copy.deepcopy(self.state);self.state['config_sha256']=cfgref['sha256'];self.current.state=self.state
        (self.root/'current-owner.json').write_bytes(S.wire(self.state))
        state_ref=self.ref(self.state);self.sample['full_state']=state_ref;self.readback['full_state']=state_ref
        self.sample['state_before_sha256']=self.sample['state_after_sha256']=state_ref['sha256']
        self.graph['proposal'].update(configuration=cfgref,target_state=state_ref)
        self.declared['stage']='installed';self.seal_runtime()

    def prior_original(self):
        raw=self.run_intake(capture=True)
        proof=dict(version=1,kind='native-adoption-original-intake-proof-v1',operation=self.op_ref,stage='baseline',
            actor={'uid':1000},current_work=self.runtime['evidence'],original_unit=self.selected_unit,
            configuration=self.sample['configuration'],record_fingerprint=S.fp(self.original_record),observed_at=self.now,
            apis=['stokowski_prepare.owner_policy_qualification_record','stokowski_prepare._owner_qualification_proof'],
            read_only=True,no_replay=True,no_input_rewrite=True,evidence=self.ref(raw),
            original_qualification=self.selected_unit['original_qualification'],finished_pool=self.fake_refs['result'],
            original_origin=self.original_record['owner_policy'],current_admission=dict(mode='original-readback-only',require_admission=False,no_new_claim=True))
        self.graph['phase']['proofs']['original_intake']=self.ref(proof)
        return proof

    def run_intake(self, *, capture=False):
        from contextlib import ExitStack
        with ExitStack()as stack:
            for p in self.patches:stack.enter_context(p)
            stack.enter_context(patch.object(S,'consumer_actor'));stack.enter_context(patch.object(S,'sealed'))
            stack.enter_context(patch.object(S,'load_v1_graph',return_value=self.graph))
            stack.enter_context(patch.object(S,'settings_value',return_value=copy.deepcopy(self.declared)))
            stack.enter_context(patch.object(S,'measure_runtime',return_value=(copy.deepcopy(self.sample),self.current)))
            if capture:return C.capture_original(self.op_ref,self.settings_ref,self.graph['phase_ref'])
            return C.validate(self.op_ref,self.settings_ref,self.graph['phase_ref'],mode='intake')

    def ref(self,value):
        self.counter+=1;p=self.root/('record-%d.json'%self.counter);raw=S.wire(value);p.write_bytes(raw)
        return dict(path=str(p),sha256=S.sha(raw))

    def seal_runtime(self):
        self.readback['evidence']=self.ref(self.sample);self.runtime['evidence']=self.ref(self.readback)
        self.runtime_ref=self.ref(self.runtime);self.graph['phase']['proofs']['runtime']=self.runtime_ref
        self.declared['proofs']['runtime']=self.runtime_ref
        self.settings_ref=self.ref(self.declared);self.graph['phase']['proofs']['consumer_settings']=self.settings_ref

    def run(self):
        with patch.object(S,'consumer_actor'),patch.object(S,'sealed'),patch.object(S,'load_v1_graph',return_value=self.graph),\
             patch.object(S,'settings_value',return_value=copy.deepcopy(self.declared)),\
             patch.object(S,'measure_runtime',return_value=(copy.deepcopy(self.sample),None)),\
             patch.object(S,'publisher_observation',return_value=({}, {}, self.publisher)):
            return C.validate(self.op_ref,self.settings_ref,self.graph['phase_ref'])


class ConsumerValidatorTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.f=Fixture(self.temp.name,test=self)
        observation=patch.object(S,'measure_selection_observation',side_effect=self.f.observe_selection)
        observation.start();self.addCleanup(observation.stop)
        # Explicit seams for the declared upcoming cut API. Actual lifecycle,
        # private-attempt access and cut qualification remain settings-owned.
        def resolve(graph,stage):
            reference=graph['header']['current_state'] if stage=='baseline' else graph['proposal']['target_state']
            value=S.load(reference)
            return dict(reference=reference,value=value,fingerprint=S.fp(value),cut=None)
        for name,call in (('resolve_runtime_state',resolve),
                          ('state_stage_declarations',lambda graph,stage:copy.deepcopy(self.f.declared['semantic_consumers']))):
            seam=patch.object(S,name,side_effect=call,create=True)
            seam.start();self.addCleanup(seam.stop)

    def test_prepared_semantics_real_named_v1_validators_and_exact_carrier(self):
        f=self.f;before={p:p.read_bytes()for p in f.root.rglob('*')if p.is_file()};before_paths=list(f.root.rglob('*'))
        value=f.run()
        self.assertEqual([v['id']for v in value['consumers']],C.IDS)
        self.assertTrue(all(set(v['current'])==set(C.AXES)for v in value['consumers']))
        self.assertEqual(value['current_work'],f.runtime['evidence'])
        self.assertEqual(value['evidence'],f.readback['evidence'])
        self.assertEqual(value['consumers'][3]['current']['scope_permissions']['issue_id'],f.records['UIF-901']['binding']['issue_id'])
        self.assertEqual(value['consumers'][6]['current']['validation']['qualification_uid'],984)
        self.assertEqual(value['consumers'][5]['current']['recovery']['whole_state_sha256'],S.fp(f.state))
        self.assertEqual({p:p.read_bytes()for p in before},before)
        self.assertEqual(list(f.root.rglob('*')),before_paths)

    def test_every_declared_axis_is_checked_not_echoed(self):
        f=self.f
        for slot in range(7):
            for axis in C.AXES:
                old=copy.deepcopy(f.declared['semantic_consumers'][slot]['required'][axis])
                f.declared['semantic_consumers'][slot]['required'][axis]['unexpected-permission']=True
                f.settings_ref=f.ref(f.declared);f.graph['phase']['proofs']['consumer_settings']=f.settings_ref
                with self.subTest(slot=slot,axis=axis),self.assertRaisesRegex(ValueError,'actual_semantic_drift'):f.run()
                f.declared['semantic_consumers'][slot]['required'][axis]=old

    def test_policy_role_grant_and_template_drift_refused_by_actual_readers(self):
        f=self.f
        f.policy['new_work']['grants'][0]['rights']='write-anything'
        f.cfg['owner_intake_policy']=f.ref(f.policy)
        f.graph['proposal']['policy']=f.cfg['owner_intake_policy']
        f.cfg_ref=f.ref(f.cfg);f.sample['configuration']=f.cfg_ref
        f.runtime['configuration']=f.cfg_ref;f.readback['configuration']=f.cfg_ref
        f.graph['proposal']['configuration']=f.cfg_ref;f.seal_runtime()
        with self.assertRaises(ValueError):f.run()

    def test_explicit_boundary_ids_no_first_record_or_issue_constant(self):
        f=self.f
        f.sample['selected_records']=dict(reversed(list(f.records.items())));f.seal_runtime()
        self.assertEqual(f.run()['consumers'][3]['current']['scope_permissions']['issue_id'],f.records['UIF-901']['binding']['issue_id'])
        f.declared['semantic_consumers'][3]['required']['scope_permissions']['issue_id']='foreign'
        f.graph['current']['semantic_consumers']=copy.deepcopy(f.declared['semantic_consumers'])
        f.settings_ref=f.ref(f.declared);f.graph['phase']['proofs']['consumer_settings']=f.settings_ref
        with self.assertRaisesRegex(ValueError,'exact_boundary_selection'):f.run()

    def test_wrong_raw_sample_actor_source_and_readback_rejected(self):
        f=self.f
        original=copy.deepcopy(f.runtime)
        for field,value in [('evidence',f.readback['evidence']),('source',dict(head='d'*40,tree='e'*40))]:
            f.runtime=copy.deepcopy(original);f.runtime[field]=value
            f.runtime_ref=f.ref(f.runtime);f.graph['phase']['proofs']['runtime']=f.runtime_ref
            f.declared['proofs']['runtime']=f.runtime_ref;f.settings_ref=f.ref(f.declared);f.graph['phase']['proofs']['consumer_settings']=f.settings_ref
            with self.subTest(field=field),self.assertRaises(ValueError):f.run()
        f.runtime=original;f.readback['actor']={'uid':984};f.seal_runtime()
        with self.assertRaises(ValueError):f.run()

    def test_actual_probe_drift_cannot_be_filled_from_old_proof(self):
        f=self.f;changed=copy.deepcopy(f.sample);changed['selected_records']['UIF-901']['context']['unknown']='drift'
        with patch.object(S,'sealed'),patch.object(S,'measure_runtime',return_value=(changed,None)):
            with self.assertRaisesRegex(ValueError,'actual_runtime_sample_drift'):C._measured(f.graph,'prepared')

    def test_preserved_source_generation_and_unknown_history(self):
        f=self.f;f.units[0]['generation']='a'*64
        with self.assertRaisesRegex(ValueError,'original_header_invariants|native_generation_absent'):f.run()
        f.units[0]['generation']=None;f.state['unknown_history']['keep'].append('drift')
        f.sample['full_state']=f.ref(f.state);f.graph['proposal']['target_state']=f.sample['full_state'];f.readback['full_state']=f.sample['full_state']
        # Reach the semantic comparison with coherent full raw-state pins;
        # byte-domain corruption has its own earlier-boundary negative below.
        f.sample.update(state_before_sha256=f.sample['full_state']['sha256'],
                        state_after_sha256=f.sample['full_state']['sha256']);f.seal_runtime()
        with self.assertRaisesRegex(ValueError,'actual_semantic_drift'):f.run()

    def test_raw_full_state_byte_pin_corruption_refuses_before_semantics(self):
        f=self.f;f.sample['state_before_sha256']='f'*64;f.seal_runtime()
        with self.assertRaisesRegex(ValueError,'actual_runtime_full_state_byte_pins'):f.run()

    def test_exact_settings_binding_and_mechanism_refusals_precede_measurement(self):
        f=self.f
        with patch.object(S,'consumer_actor'),patch.object(S,'load_v1_graph',return_value=f.graph),patch.object(S,'measure_runtime')as probe:
            with self.assertRaisesRegex(ValueError,'exact_phase_settings_ref'):
                C.validate(f.op_ref,dict(path=f.settings_ref['path'],sha256='a'*64),f.graph['phase_ref'])
            f.graph['operation']['mechanism_pins']['consumer_validator']='0'*64
            with self.assertRaisesRegex(ValueError,'actual_consumer_mechanism_pin'):
                C.validate(f.op_ref,f.settings_ref,f.graph['phase_ref'])
            probe.assert_not_called()

    def test_canonical_two_ref_wire_and_finite_phase_mode(self):
        f=self.f;phase=f.ref({'phase':'intake','proofs':{'consumer_settings':f.settings_ref}})
        raw=S.actor_wire(f.op_ref,phase)
        with patch.object(S,'consumer_actor'),patch.object(S,'sealed'),patch.object(C,'validate',return_value={'ok':'synthetic'})as call:
            self.assertEqual(C.validate_wire(raw),{'ok':'synthetic'})
            call.assert_called_once_with(f.op_ref,f.settings_ref,phase,mode='intake')
            for bad in [raw[:-1],raw+b'\n',b'{"payload":{}}\n',S.wire({'operation_ref':f.op_ref,'phase_ref':phase,'settings':f.settings_ref})+b'\n']:
                with self.subTest(bad=bad[:20]),self.assertRaises(ValueError):C.validate_wire(bad)
        with self.assertRaisesRegex(ValueError,'fixed_validator_mode'):
            C.validate({}, {}, {},mode='callback')

    def test_intake_refuses_prepared_or_unselected_unit_without_new_claim(self):
        f=self.f
        with self.assertRaisesRegex(ValueError,'intake_requires_actual_current_work'):
            C._intake(f.graph,f.declared)
        f.declared['stage']='installed';f.graph['phase']['proofs']['selected_original_unit']=f.ref(dict(f.units[0],identifier='UIF-999'))
        with patch.object(S,'sealed'),self.assertRaisesRegex(ValueError,'exact_selected_original_unit'):
            C._intake(f.graph,f.declared)


    def test_installed_actual_reader_calls_and_raw_state_immutability(self):
        f=self.f;current=f.installed();before=(f.root/'current-owner.json').read_bytes()
        sources={u['identifier']:S.load(u['sourceRef'])for u in f.units}
        with patch.object(S,'consumer_actor'),patch.object(S,'sealed'),patch.object(S,'load_v1_graph',return_value=f.graph),\
             patch.object(S,'settings_value',return_value=f.declared),patch.object(S,'measure_runtime',return_value=(copy.deepcopy(f.sample),current)),\
             patch.object(S,'publisher_observation',return_value=({}, {}, f.publisher)),\
             patch.object(f.prepare,'owner_intake_policy',return_value=f.policy),\
             patch.object(f.prepare,'owner_policy_task_source',side_effect=lambda cfg,name,project:sources[name]):
            self.assertEqual(C.validate(f.op_ref,f.settings_ref,f.graph['phase_ref'])['stage'],'installed')
        self.assertIn('guard',f.calls)
        self.assertIn(('template','UIF-901'),f.calls)
        self.assertEqual({c[1]for c in f.calls if type(c)is tuple and c[0]=='context'},set(f.records))
        self.assertEqual((f.root/'current-owner.json').read_bytes(),before)

    def test_intake_real_readonly_pool_reader_and_one_selected_original(self):
        f=self.f;unit=f.baseline_original();prior=f.prior_original();before={p:p.read_bytes()for p in f.root.rglob('*')if p.is_file()};initial_paths=set(f.root.rglob('*'))
        value=f.run_intake()
        self.assertEqual(value['original_unit'],unit)
        self.assertEqual(value['finished_pool'],f.fake_refs['result'])
        self.assertEqual(value['current_work'],f.runtime['evidence'])
        self.assertEqual(value['original_origin'],f.original_record['owner_policy'])
        self.assertEqual(value['record_fingerprint'],S.fp(f.original_record))
        self.assertEqual(value['current_admission'],dict(mode='original-readback-only',require_admission=False,no_new_claim=True))
        self.assertEqual({p:p.read_bytes()for p in before},before)
        self.assertEqual(set(f.root.rglob('*')),initial_paths)

    def test_missing_unknown_or_cancelled_original_pool_row_never_qualifies(self):
        f=self.f;f.baseline_original();f.prior_original()
        for status,outcome in [('running',None),('finished','cancelled'),('finished','unknown')]:
            with sqlite3.connect(f.pool)as db:db.execute('update leases set status=?,outcome=?',(status,outcome))
            with self.subTest(status=status,outcome=outcome),self.assertRaisesRegex(RuntimeError,'receipt_or_missing_inputs'):
                f.run_intake()
        with sqlite3.connect(f.pool)as db:db.execute('delete from leases')
        with self.assertRaisesRegex(RuntimeError,'receipt_or_missing_inputs'):f.run_intake()

    def test_intake_result_drift_wrong_role_and_changed_source_are_scoped_refusals(self):
        f=self.f;f.baseline_original();f.prior_original();original=(f.root/'qualification/result.json').read_bytes()
        (f.root/'qualification/result.json').write_bytes(original+b' ')
        with self.assertRaises(ValueError):f.run_intake()
        (f.root/'qualification/result.json').write_bytes(original)
        original_head=f.original_source['head'];f.original_source['head']='9'*40
        with self.assertRaisesRegex(ValueError,'original_task_source'):f.run_intake()
        f.original_source['head']=original_head
        # The old record reader proves historical qualification. Role admission
        # belongs exclusively to the separately mandatory CURRENT derivation.
        f.new_runtime();web=importlib.import_module('stokowski_web_intake')
        with patch.object(web,'proposal_record',return_value={'original':'plan'}), \
             patch.object(web,'derive_contract',return_value={'role':'foreign','contract':{'project_id':f.project}}), \
             self.assertRaisesRegex(ValueError,'selected_original_current_role_hold'):
            f.run_intake()


    def test_observed_baseline_bytes_are_not_authorised_declarations(self):
        f=self.f;observed_template=dict(f.template,schema='historical-observed-evidence')
        observed_template_ref=f.ref(observed_template)
        observed_cfg=dict(f.cfg,native_review_template=observed_template_ref)
        cfgref=f.ref(observed_cfg);f.graph['header']['current_configuration']=cfgref
        for label,observed,authorised in [('configuration',cfgref,f.cfg_ref),
                ('policy',f.cfg['owner_intake_policy'],f.graph['proposal']['policy']),
                ('review_template',observed_template_ref,f.cfg['native_review_template'])]:
            f.graph['current'][label]=f.ref(dict(version=1,kind='native-adoption-runtime-facts-v1',
                payload_type=label.replace('_','-'),source=f.source,observed_at=f.now,
                observed=observed,authorised_payload=authorised,canonical_requirements=f.ref({'requirement':'currentV1'}),
                authority=f.ref({'authority':'synthetic'}),observed_semantics_fingerprint='1'*64,authorised_semantics_fingerprint='2'*64))
        with patch.object(S,'sealed'):
            actual=C._inputs(f.graph,'baseline')
        self.assertEqual(actual['review_template'],observed_template)
        self.assertEqual(S.load(f.cfg['native_review_template'])['schema'],'native-review-template-v1')

    def test_actual_source_without_original_api_holds_intake_only(self):
        f=self.f;f.baseline_original();f.prior_original()
        with patch.object(f.prepare,'owner_policy_qualification_record',None),self.assertRaisesRegex(ValueError,'original_intake_source_api_unavailable'):
            f.run_intake()

    def test_empty_import_source_allowed_empty_metadata_refused(self):
        f=self.f;p=f.root/'empty.py';p.write_bytes(b'')
        module=types.ModuleType('synthetic_empty_source');module.__file__=str(p)
        sample=dict(source_root=str(f.root),import_closure=dict(files={'empty.py':S.sha(b'')}))
        with patch.dict(sys.modules,{'synthetic_empty_source':module}),patch.object(S,'sealed'):
            C._closure(sample)
            with self.assertRaisesRegex(ValueError,'bounded_regular'):
                S.root_record(dict(path=str(p),sha256=S.sha(b'')))

    def test_real_isolated_cli_refuses_old_payload_without_actor_effects(self):
        for flag in [[],['--capture-original']]:
            for raw in [b'{"payload":{},"settings":{}}\n',b'x'*(1048576+1)]:
                result=subprocess.run([sys.executable,'-I','-B',str(Path(C.__file__).resolve()),*flag],input=raw,
                    stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=15,check=False)
                self.assertEqual(result.returncode,2)
                self.assertEqual(result.stdout,b'')
                self.assertEqual(result.stderr,b'canonical_v1_consumer_refused\n')


    def test_fixed_original_capture_no_prior_proof_baseline_only_and_no_writes(self):
        f=self.f;f.baseline_original();f.graph['phase']['proofs'].pop('original_intake',None)
        before={p:p.read_bytes()for p in f.root.rglob('*')if p.is_file()}
        with patch.object(f.prepare,'owner_policy_web_origin_ref',None):
            raw=f.run_intake(capture=True)
        self.assertEqual(set(raw),{'spec','authority','intent','result','output','pool'})
        self.assertEqual(raw['pool']['status'],'finished')
        self.assertEqual(raw['pool']['id'],raw['result']['lease'])
        self.assertEqual({p:p.read_bytes()for p in before},before)
        self.assertNotIn('kind',raw)
        for stage in ['prepared','installed']:
            f.declared['stage']=stage;f.settings_ref=f.ref(f.declared);f.graph['phase']['proofs']['consumer_settings']=f.settings_ref
            with self.subTest(stage=stage),self.assertRaisesRegex(ValueError,'original_capture_baseline_only'):
                f.run_intake(capture=True)

    def test_baseline_requires_independent_sealed_snapshot_and_full_equality(self):
        f=self.f;f.baseline_original()
        with self.assertRaisesRegex(ValueError,'selected_original_proof_context_hold'):f.run_intake()
        prior=f.prior_original()
        self.assertEqual(f.run_intake()['apis'],['stokowski_prepare.owner_policy_qualification_record','stokowski_prepare._owner_qualification_proof'])
        raw=S.load(prior['evidence']);raw['output']['unexpected']='drift'
        prior['evidence']=f.ref(raw);f.graph['phase']['proofs']['original_intake']=f.ref(prior)
        with self.assertRaisesRegex(ValueError,'actual_original_observation_drift'):f.run_intake()

    def test_installed_reopens_original_evidence_never_reruns_old_reader(self):
        from contextlib import ExitStack
        f=self.f;f.baseline_original();prior=f.prior_original();baseline_ref=f.graph['phase']['proofs']['original_intake'];f.new_runtime()
        web=importlib.import_module('stokowski_web_intake')
        def derive(policy,identifier,selection,source,plan,original):
            self.assertEqual(policy,f.policy['web_intake']);self.assertEqual(identifier,f.selected_unit['identifier'])
            self.assertEqual(source,f.original_source);self.assertEqual(set(source),{'repository','head','tree','branch','checkout','accepted','ref'})
            self.assertEqual(selection,f.original_record['selection']);self.assertEqual(original,S.load(prior['evidence']))
            return {'role':'synthetic','contract':{'project_id':f.project}}
        with ExitStack()as stack:
            for name in ['owner_policy_qualification_record','owner_policy_web_intake','owner_policy_web_origin_ref','_owner_qualification_proof']:
                stack.enter_context(patch.object(f.prepare,name,side_effect=AssertionError('old original API against installed forbidden')))
            stack.enter_context(patch.object(f.prepare,'owner_intake_policy',side_effect=lambda cfg:f.policy if cfg is f.current.config else self.fail('oldconfig to current policy validator')))
            stack.enter_context(patch.object(web,'proposal_record',return_value={'original':'plan'}))
            stack.enter_context(patch.object(web,'derive_contract',side_effect=derive))
            stack.enter_context(patch.object(S,'consumer_actor'));stack.enter_context(patch.object(S,'sealed'))
            stack.enter_context(patch.object(S,'load_v1_graph',return_value=f.graph))
            stack.enter_context(patch.object(S,'settings_value',return_value=f.declared))
            stack.enter_context(patch.object(S,'measure_runtime',return_value=(copy.deepcopy(f.sample),f.current)))
            value=C.validate(f.op_ref,f.settings_ref,f.graph['phase_ref'],mode='intake')
            self.assertEqual(value['evidence'],baseline_ref)
            self.assertEqual(value['current_work'],f.runtime['evidence']);self.assertNotEqual(value['current_work'],prior['current_work'])
            self.assertEqual(value['apis'],['stokowski_web_intake.derive_contract'])
            self.assertFalse(value['current_admission']['require_admission'])
            self.assertEqual(value['original_unit'],prior['original_unit'])
            with patch.object(web,'derive_contract',side_effect=ValueError('permission/source/link unavailable')):
                with self.assertRaisesRegex(ValueError,'selected_original_current_role_hold'):
                    C.validate(f.op_ref,f.settings_ref,f.graph['phase_ref'],mode='intake')

    def test_stage_api_schema_rejects_absent_or_relabelled_calls(self):
        f=self.f;f.baseline_original();prior=f.prior_original()
        S.schema_value(prior,'originalIntakeProof',f.schema)
        old=copy.deepcopy(prior);old['apis']=['stokowski_prepare.owner_policy_web_origin_ref','stokowski_prepare._owner_qualification_proof']
        with self.assertRaises(ValueError):S.schema_value(old,'originalIntakeProof',f.schema)
        old['stage']='installed'
        with self.assertRaises(ValueError):S.schema_value(old,'originalIntakeProof',f.schema)
        current=copy.deepcopy(prior);current.update(stage='installed',apis=['stokowski_web_intake.derive_contract'])
        S.schema_value(current,'originalIntakeProof',f.schema)
        current['current_admission']['require_admission']=True
        with self.assertRaises(ValueError):S.schema_value(current,'originalIntakeProof',f.schema)


    def test_prior_original_cross_unit_operation_or_source_never_reused(self):
        f=self.f;f.baseline_original();prior=f.prior_original()
        changes=[('original_unit',dict(prior['original_unit'],identifier='UIF-999')),
                 ('operation',f.ref({'other':'operation'}))]
        for key,value in changes:
            changed=copy.deepcopy(prior);changed[key]=value
            f.graph['phase']['proofs']['original_intake']=f.ref(changed)
            with self.subTest(key=key),self.assertRaises(ValueError):f.run_intake()
        changed=copy.deepcopy(prior);readback=S.load(changed['current_work']);readback['source']={'head':'9'*40,'tree':'8'*40}
        changed['current_work']=f.ref(readback);f.graph['phase']['proofs']['original_intake']=f.ref(changed)
        with self.assertRaisesRegex(ValueError,'original_observer_source_binding'):f.run_intake()

    def test_capture_flag_uses_same_wire_and_only_intake_phase(self):
        f=self.f;phase=f.ref({'phase':'intake','proofs':{'consumer_settings':f.settings_ref}})
        with patch.object(S,'consumer_actor'),patch.object(S,'sealed'),patch.object(C,'capture_original',return_value={'raw':'sixpart'})as capture:
            self.assertEqual(C.validate_wire(S.actor_wire(f.op_ref,phase),capture=True),{'raw':'sixpart'})
            capture.assert_called_once_with(f.op_ref,f.settings_ref,phase)
            other=f.ref({'phase':'validate','proofs':{'consumer_settings':f.settings_ref}})
            with self.assertRaisesRegex(ValueError,'original_capture_intake_phase'):
                C.validate_wire(S.actor_wire(f.op_ref,other),capture=True)
            self.assertEqual(capture.call_count,1)

    def test_original_private_refs_refused_before_resolve_stat_or_read(self):
        for root in ('/etc/offmenu-publisher', '/opt/offmenu-publisher',
                     '/var/lib/offmenu-publisher', '/proc', '/sys', '/dev'):
            for path in (root, root + '/original-policy.json'):
                with self.subTest(path=path), \
                     patch.object(Path,'resolve') as resolve, \
                     patch.object(Path,'stat') as stat, \
                     patch.object(S,'exact_reference',wraps=S.exact_reference) as exact, \
                     patch.object(S,'read') as read:
                    with self.assertRaisesRegex(ValueError,'private_original_reference'):
                        C._original_ref({'path':path,'sha256':'a'*64})
                    resolve.assert_not_called();stat.assert_not_called()
                    exact.assert_not_called();read.assert_not_called()
        with patch.object(Path,'resolve') as resolve, patch.object(S,'read') as read:
            for reference in ({'path':'/tmp/../etc/offmenu-publisher/policy','sha256':'a'*64},
                              {'path':'/tmp/original-policy','sha256':'invalid'}):
                with self.subTest(reference=reference),self.assertRaises(ValueError):
                    C._original_ref(reference)
            resolve.assert_not_called();read.assert_not_called()

    def test_original_permitted_policy_attempt_refs_keep_canonical_and_hash_checks(self):
        for name,raw in (('original-policy.json',b'{"policy":"synthetic"}'),
                         ('original-attempt.json',b'{"result":"synthetic"}')):
            path=self.f.root/name;path.write_bytes(raw)
            reference={'path':str(path),'sha256':S.sha(raw)}
            with self.subTest(name=name), \
                 patch.object(S,'exact_reference',wraps=S.exact_reference) as exact, \
                 patch.object(S,'read',wraps=S.read) as read:
                self.assertEqual(C._original_ref(reference),raw)
                exact.assert_called_once_with(reference);read.assert_called_once_with(str(path))
            with self.assertRaisesRegex(ValueError,'original_raw_reference_drift'):
                C._original_ref(dict(reference,sha256='a'*64))
            with patch.object(Path,'resolve',return_value=path.parent/'different'), \
                 patch.object(S,'read') as read, \
                 self.assertRaisesRegex(ValueError,'canonical_v1_reference_path'):
                C._original_ref(reference)
            read.assert_not_called()

    def test_recovery_prepared_observes_static_metadata_without_reader_claim(self):
        f=self.f;before={p:p.read_bytes()for p in f.root.rglob('*')if p.is_file()}
        proof=f.run();observed=proof['consumers'][5]['current']['recovery']['selected_readback']
        self.assertEqual(set(observed),set(f.records))
        for observation in observed.values():
            self.assertEqual({v['outcome']for v in observation['readers'].values()},{'not-executed'})
            self.assertTrue(all(v['reason'] is None for v in observation['readers'].values()))
        self.assertEqual(proof['current_work'],f.runtime['evidence'])
        self.assertEqual({p:p.read_bytes()for p in before},before)

    def test_recovery_witness_scope_drift_and_unknown_reader_errors_refused(self):
        f=self.f;original=copy.deepcopy(f.sample['selection_measurements'])
        f.sample['selection_measurements'].pop(next(iter(f.records)));f.seal_runtime()
        with self.assertRaisesRegex(ValueError,'exact_selected_measurement_scope'):f.run()
        f.sample['selection_measurements']=copy.deepcopy(original)
        name=next(iter(f.records));f.sample['selection_measurements'][name]['observation']['purpose']='metadata-recovery'
        f.seal_runtime()
        with self.assertRaisesRegex(ValueError,'actual_selected_observation_drift'):f.run()
        f.sample['selection_measurements']=original;f.seal_runtime()
        for error in (ValueError('undeclared_hold'),RuntimeError('unknown_reader_error')):
            with self.subTest(error=str(error)),patch.object(S,'measure_selection_observation',side_effect=error),\
                 self.assertRaises(type(error)):
                f.run()

    def test_recovery_witness_cannot_substitute_original_identity_or_source(self):
        f=self.f;name=next(iter(f.records))
        for key in ('original_identity','original_source'):
            original=copy.deepcopy(f.measured_witnesses)
            foreign=f.ref({'foreign':'synthetic'})
            f.measured_witnesses[name]['observation'][key]=foreign
            f.sample['selection_measurements']=copy.deepcopy(f.measured_witnesses);f.seal_runtime()
            with self.subTest(key=key),self.assertRaisesRegex(ValueError,'selected_observation_original_join'):
                f.run()
            f.measured_witnesses=original

    def test_recovery_installed_mixed_metadata_hold_and_current_context(self):
        f=self.f;current=f.installed();held,fresh=list(f.records)
        observation=f.measured_witnesses[held]['observation'];observation['purpose']='metadata-recovery'
        observation['readers']={k:dict(outcome='held',reason='synthetic-source-qualified-hold')
                                for k in ('selection','context','unit')}
        f.sample['selection_measurements']=copy.deepcopy(f.measured_witnesses)
        # Expectations are independently frozen before execution of the seam.
        for consumer in f.declared['semantic_consumers']:
            for axis in ('current','required'):
                if consumer['id']==C.IDS[5]:
                    consumer[axis]['recovery']['selected_readback']={n:copy.deepcopy(v['observation'])for n,v in f.measured_witnesses.items()}
                elif consumer['id']==C.IDS[3]:consumer[axis]['recovery']['selected_readback']=copy.deepcopy(observation)
        f.seal_runtime();before=(f.root/'current-owner.json').read_bytes()
        original_gate=current.gate_binding
        def gate(issue,**kw):
            self.assertNotEqual(issue.identifier,held,'held metadata cannot be presented as successful current gate')
            return original_gate(issue,**kw)
        sources={u['identifier']:S.load(u['sourceRef'])for u in f.units}
        def source(cfg,name,project):
            self.assertEqual(name,fresh,'original metadata must not use target current-role source reader')
            return sources[name]
        with patch.object(S,'consumer_actor'),patch.object(S,'sealed'),patch.object(S,'load_v1_graph',return_value=f.graph),\
             patch.object(S,'settings_value',return_value=f.declared),patch.object(S,'measure_runtime',return_value=(copy.deepcopy(f.sample),current)),\
             patch.object(S,'publisher_observation',return_value=({}, {}, f.publisher)),\
             patch.object(f.prepare,'owner_intake_policy',return_value=f.policy),\
             patch.object(f.prepare,'owner_policy_task_source',side_effect=source),\
             patch.object(current,'gate_binding',side_effect=gate),\
             patch.object(current,'postcoding_template',side_effect=AssertionError('held template contract cannot claim success')):
            proof=C.validate(f.op_ref,f.settings_ref,f.graph['phase_ref'])
        actual=proof['consumers'][5]['current']['recovery']['selected_readback']
        self.assertEqual(actual[held],observation)
        self.assertEqual({v['outcome']for v in actual[fresh]['readers'].values()},{'returned'})
        self.assertEqual((f.root/'current-owner.json').read_bytes(),before)
        self.assertEqual(f.records,f.sample['selected_records'])

    def test_recovery_independent_expected_outcome_is_not_echoed(self):
        f=self.f;name=next(iter(f.records))
        f.declared['semantic_consumers'][5]['required']['recovery']['selected_readback'][name]['readers']['selection']['outcome']='held'
        f.settings_ref=f.ref(f.declared);f.graph['phase']['proofs']['consumer_settings']=f.settings_ref
        with self.assertRaisesRegex(ValueError,'actual_semantic_drift'):f.run()

    def test_prior_original_stays_bound_to_initial_F_not_a_later_cut(self):
        f=self.f;f.baseline_original();prior=f.prior_original()
        # This tests historical proof attribution only. A full current-phase
        # cut is independently qualified by settings, never by this helper.
        f.graph['phase']['proofs']['kernel_before']=f.ref({'later-cut':'opaque-to-prior-original'})
        with patch.object(S,'sealed'):
            unit,identity,record=C._intake_unit(f.graph)
            reference,observed,_=C._prior_original(f.graph,unit,identity,record)
        self.assertEqual(observed,prior)
        before=S.load(prior['current_work'])
        self.assertEqual(before['full_state'],f.graph['header']['current_state'])
        before['full_state']=f.ref({'synthetic':'different-poststop-state'})
        relabelled=dict(prior,current_work=f.ref(before))
        f.graph['phase']['proofs']['original_intake']=f.ref(relabelled)
        with patch.object(S,'sealed'),self.assertRaisesRegex(ValueError,'original_observer_source_binding'):
            C._prior_original(f.graph,unit,identity,record)
        self.assertNotEqual(reference,f.graph['phase']['proofs']['original_intake'])

    def test_state_resolver_precedes_raw_runtime_observation(self):
        f=self.f;order=[];readback=S.runtime_readback
        resolved=dict(reference=f.state_ref,value=copy.deepcopy(f.state),fingerprint=S.fp(f.state),cut=None)
        def resolve(*args):order.append('expected');return resolved
        def reopen(*args):order.append('readback');return readback(*args)
        def measure(*args):order.append('actual');return copy.deepcopy(f.sample),None
        with patch.object(S,'sealed'),patch.object(S,'resolve_runtime_state',side_effect=resolve),\
             patch.object(S,'runtime_readback',side_effect=reopen),patch.object(S,'measure_runtime',side_effect=measure):
            runtime,_,sample,_=C._measured(f.graph,'prepared')
        self.assertEqual(order,['expected','readback','expected','actual'])
        self.assertEqual(sample['full_state'],resolved['reference'])
        self.assertEqual(runtime['evidence'],f.runtime['evidence'])

    def test_state_resolver_body_fingerprint_and_sample_ref_mismatch_refuse(self):
        f=self.f
        for field,bad in (('value',dict(f.state,extra='wrong')),('fingerprint','f'*64)):
            resolved=dict(reference=f.state_ref,value=copy.deepcopy(f.state),fingerprint=S.fp(f.state),cut=None)
            resolved[field]=bad
            with self.subTest(field=field),patch.object(S,'sealed'),\
                 patch.object(S,'resolve_runtime_state',return_value=resolved),\
                 patch.object(S,'measure_runtime')as actual,\
                 self.assertRaisesRegex(ValueError,'resolved_state_body_fingerprint'):
                C._measured(f.graph,'prepared')
            actual.assert_not_called()
        other=dict(f.state,stopped=True);reference=f.ref(other)
        resolved=dict(reference=reference,value=other,fingerprint=S.fp(other),cut={'trusted-seam':'only'})
        with patch.object(S,'sealed'),patch.object(S,'resolve_runtime_state',return_value=resolved),\
             patch.object(S,'measure_runtime')as actual,\
             self.assertRaisesRegex(ValueError,'actual_current_work_readback_join'):
            C._measured(f.graph,'prepared')
        actual.assert_not_called()
        # Isolate the consumer's additional join only after explicitly trusting
        # the shared readback seam; production still runs both checks.
        with patch.object(S,'sealed'),patch.object(S,'resolve_runtime_state',return_value=resolved),\
             patch.object(S,'runtime_readback',return_value=(copy.deepcopy(f.readback),copy.deepcopy(f.sample))),\
             patch.object(S,'measure_runtime')as actual,\
             self.assertRaisesRegex(ValueError,'resolved_runtime_state_reference'):
            C._measured(f.graph,'prepared')
        actual.assert_not_called()

    def test_state_materializer_drift_refuses_before_runtime_probe(self):
        f=self.f;other=copy.deepcopy(f.declared['semantic_consumers'])
        other[5]['required']['recovery']['whole_state_sha256']='f'*64
        with patch.object(S,'state_stage_declarations',return_value=other),\
             patch.object(S,'measure_runtime')as actual,\
             self.assertRaisesRegex(ValueError,'exact_state_stage_declarations'):
            f.run()
        actual.assert_not_called()

    def test_cut_state_whole_fingerprint_only_and_exact_readback_propagation(self):
        f=self.f;current=f.installed();original=copy.deepcopy(f.declared['semantic_consumers'])
        initial_state=f.graph['proposal']['target_state'];original_graph=copy.deepcopy(f.graph['current']['semantic_consumers'])
        state=dict(f.state,stopped=True);reference=f.ref(state);fingerprint=S.fp(state)
        material=copy.deepcopy(original)
        for part in ('current','required'):material[5][part]['recovery']['whole_state_sha256']=fingerprint
        for part in ('current','required'):
            restored=copy.deepcopy(material);restored[5][part]['recovery']['whole_state_sha256']=original[5][part]['recovery']['whole_state_sha256']
            self.assertEqual(restored[5][part],original[5][part])
        for index in range(7):
            if index!=5:self.assertEqual(material[index],original[index])
        f.declared['semantic_consumers']=material
        f.sample.update(full_state=reference,state_before_sha256=reference['sha256'],state_after_sha256=reference['sha256'])
        f.readback['full_state']=reference;current.state=state
        (f.root/'current-owner.json').write_bytes(S.wire(state));f.seal_runtime()
        resolved=dict(reference=reference,value=state,fingerprint=fingerprint,cut={'trusted-cut-resolver-seam':True})
        sources={u['identifier']:S.load(u['sourceRef'])for u in f.units}
        with patch.object(S,'consumer_actor'),patch.object(S,'sealed'),patch.object(S,'load_v1_graph',return_value=f.graph),\
             patch.object(S,'settings_value',return_value=f.declared),\
             patch.object(S,'state_stage_declarations',return_value=material),\
             patch.object(S,'resolve_runtime_state',return_value=resolved),\
             patch.object(S,'runtime_readback',side_effect=lambda *args:(copy.deepcopy(f.readback),copy.deepcopy(f.sample))),\
             patch.object(S,'measure_runtime',return_value=(copy.deepcopy(f.sample),current)),\
             patch.object(S,'publisher_observation',return_value=({}, {}, f.publisher)),\
             patch.object(f.prepare,'owner_intake_policy',return_value=f.policy),\
             patch.object(f.prepare,'owner_policy_task_source',side_effect=lambda cfg,name,project:sources[name]):
            proof=C.validate(f.op_ref,f.settings_ref,f.graph['phase_ref'])
        self.assertEqual(proof['consumers'][5]['current']['recovery']['whole_state_sha256'],fingerprint)
        self.assertEqual(proof['current_work'],f.runtime['evidence'])
        self.assertEqual(proof['evidence'],f.readback['evidence'])
        self.assertEqual(f.graph['proposal']['target_state'],initial_state)
        self.assertEqual(f.graph['current']['semantic_consumers'],original_graph)
        self.assertEqual(S.load(reference),state)

    def test_resolved_F_Q_T0_TQ_stage_refs_and_missing_cut_refusal(self):
        f=self.f;quiescent=dict(f.state,stopped=True);qref=f.ref(quiescent)
        installed=dict(quiescent,config_sha256='e'*64);tqref=f.ref(installed)
        cases=[('baseline',f.state_ref,f.state,None),('baseline',qref,quiescent,{'trusted-cut':True}),
               ('prepared',f.state_ref,f.state,None),('installed',tqref,installed,{'trusted-cut':True})]
        for stage,reference,value,cut in cases:
            with self.subTest(stage=stage,cut=bool(cut)):
                f.runtime['stage']=stage;f.readback['stage']=stage;f.sample['stage']=stage
                f.readback['full_state']=reference;f.sample['full_state']=reference
                f.sample.update(state_before_sha256=reference['sha256'],state_after_sha256=reference['sha256'])
                apis=[] if stage=='prepared' else ['stokowski_adapter.CurrentWork(read_only=True)','CurrentWork.guard()','stokowski_adapter.current_config']
                for observation in (f.sample,f.readback):
                    observation.update(mode='prepared-static-only' if stage=='prepared' else 'actual-current-work',apis=apis)
                f.seal_runtime()
                resolved=dict(reference=reference,value=value,fingerprint=S.fp(value),cut=cut)
                with patch.object(S,'sealed'),patch.object(S,'resolve_runtime_state',return_value=resolved),\
                     patch.object(S,'runtime_readback',return_value=(copy.deepcopy(f.readback),copy.deepcopy(f.sample))),\
                     patch.object(S,'measure_runtime',return_value=(copy.deepcopy(f.sample),None)):
                    self.assertEqual(C._measured(f.graph,stage)[2]['full_state'],reference)
        with patch.object(S,'resolve_runtime_state',side_effect=ValueError('validated_cut_required')),\
             patch.object(S,'measure_runtime')as actual,self.assertRaisesRegex(ValueError,'validated_cut_required'):
            C._measured(f.graph,'installed')
        actual.assert_not_called()
        with patch.object(S,'sealed'),patch.object(S,'measure_runtime')as actual,\
             self.assertRaisesRegex(ValueError,'resolved_runtime_stage'):
            C._measured(f.graph,'prepared')
        actual.assert_not_called()

    def test_consumer_does_not_open_opaque_root_adoption_attempt(self):
        f=self.f;private='/etc/offmenu-stokowski-current/attempts/synthetic-private-attempt.json'
        f.graph['phase']['proofs']['kernel_before']=f.ref({'attempt':{'path':private,'sha256':'a'*64}})
        read=S.read;attempt_opens=[]
        def accessible(path,*args,**kwargs):
            if str(path)==private:
                attempt_opens.append(path);raise AssertionError('opaque Root attempt body')
            return read(path,*args,**kwargs)
        with patch.object(S,'sealed'),patch.object(S,'read',side_effect=accessible),\
             patch.object(S,'measure_runtime',return_value=(copy.deepcopy(f.sample),None)):
            self.assertEqual(C._measured(f.graph,'prepared')[2]['full_state'],f.state_ref)
        self.assertEqual(attempt_opens,[])

    def test_baseline_calls_original_record_reader_not_absent_origin_api(self):
        f=self.f;f.baseline_original()
        with patch.object(f.prepare,'owner_policy_qualification_record',wraps=f.prepare.owner_policy_qualification_record)as record_reader,\
             patch.object(f.prepare,'owner_policy_web_origin_ref',side_effect=AssertionError('absent baseline API must not be called')):
            f.run_intake(capture=True)
            record_reader.assert_called_once_with(f.current.config,f.original_record['reference'],state=f.current.state)


class ActualCutConsumerJoinTests(unittest.TestCase):
    """Real frozen cut/state/readback APIs; explicit sampling/custody seams.

    The settings fixture supplies its original publication header. No header,
    actor or private attempt proof is manufactured to complete the join.
    Other consumer axes use the existing synthetic projection inputs; actual
    selected/native readers are qualified by the separate settings tests.
    """
    def setUp(self):
        from test_native_adoption_validation_settings import QuiescentCutStateTests
        self.cut=QuiescentCutStateTests(methodName='runTest');self.addCleanup(self.cut.doCleanups)
        self.cut.setUp();self.graph,self.F,self.T0,self.Q,self.TQ=self.cut.fixture()
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.outer=Fixture(self.temp.name,test=self)

    def sample(self,graph,stage,reference):
        src=graph['operation']['baseline' if stage=='baseline' else 'target']
        cfg=graph['header']['current_configuration'] if stage=='baseline' else graph['proposal']['configuration']
        mode='prepared-static-only' if stage=='prepared' else 'actual-current-work'
        apis=[] if stage=='prepared' else ['stokowski_adapter.CurrentWork(read_only=True)','CurrentWork.guard()','stokowski_adapter.current_config']
        state_declarations=S.state_stage_declarations(graph,stage)
        part='current' if stage=='baseline' else 'required'
        selections=S.root_record(graph['proposal']['target_selection'])
        sample=copy.deepcopy(self.outer.sample)
        locations=graph['package']['locations']
        sample.update(operation=graph['operation_ref'],stage=stage,source=src,configuration=cfg,
            source_root=locations['prepared_source_root' if stage=='prepared' else 'installed_source_root'],
            runtime_root=locations['prepared_runtime_root' if stage=='prepared' else 'installed_runtime_root'],
            full_state=reference,selections=graph['proposal']['target_selection'],mode=mode,apis=apis,
            observed_at=self.cut.stamp,state_before_sha256=reference['sha256'],state_after_sha256=reference['sha256'],
            selected_records=selections,selection_measurements={n:dict(observation=copy.deepcopy(o))for n,o in
                state_declarations[5][part]['recovery']['selected_readback'].items()})
        sample['binding_value']=S.load(self.cut.root_ref('before-binding.json' if stage=='baseline' else 'staged/runtime/binding.json'))
        sample['git_evidence'].update(source=src,repository=str(self.cut.root/'repo'),source_root=sample['source_root'])
        sample['import_closure'].update(source=src,files=copy.deepcopy(graph['package']['files']))
        readback=dict(version=1,kind='native-adoption-current-work-readback-v1',actor={'uid':1000},
            **{k:sample[k]for k in ('operation','stage','observed_at','configuration','full_state','selections','source','mode','apis')},
            evidence=self.cut.save(stage+'-consumer-sample.json',sample))
        proof={k:sample[k]for k in ('operation','stage','actor','observed_at','source','configuration','source_root','runtime_root','install_root','python')}
        proof.update(version=1,kind='native-adoption-runtime-proof-v1',
            binding=self.cut.save(stage+'-consumer-binding.json',sample['binding_value']),
            git_evidence=self.cut.save(stage+'-consumer-git.json',sample['git_evidence']),
            import_closure=self.cut.save(stage+'-consumer-imports.json',sample['import_closure']),
            evidence=self.cut.save(stage+'-consumer-readback.json',readback))
        graph['phase']['proofs']['runtime']=self.cut.save(stage+'-consumer-runtime.json',proof)
        return sample,readback,proof

    def test_actual_cut_expected_state_seven_projection_and_raw_readback_join(self):
        original_F=S.root_bytes(self.cut.cut['initial_state']);original_T0=S.root_bytes(self.cut.cut['initial_target_state'])
        cases=[('initial','baseline',self.cut.cut['initial_state']),('original','prepared',self.cut.cut['initial_target_state']),
               ('poststop','baseline',self.cut.cut['quiescent_state']),('installed','installed',self.cut.cut['installed_state'])]
        for purpose,stage,reference in cases:
            with self.subTest(purpose=purpose):
                graph=copy.deepcopy(self.graph)
                if purpose in ('initial','original'):graph['phase']['proofs'].pop('kernel_before')
                declarations=copy.deepcopy(graph['current']['semantic_consumers'])
                resolved=S.resolve_runtime_state(graph,stage)
                self.assertEqual(resolved['reference'],reference)
                sample,readback,proof=self.sample(graph,stage,reference)
                # Only physical sampling is injected. Resolver, independent
                # readback, source/lifecycle qualifier and state axes are REAL.
                with patch.object(S,'measure_runtime',return_value=(copy.deepcopy(sample),None)):
                    actual_runtime,actual_readback,actual,_=C._measured(graph,stage)
                self.assertEqual(actual_runtime['evidence'],proof['evidence'])
                self.assertEqual(actual_readback['evidence'],readback['evidence'])
                self.assertEqual(actual['full_state'],reference)
                self.assertEqual(actual['state_before_sha256'],reference['sha256'])
                self.assertEqual(actual['state_after_sha256'],reference['sha256'])
                boundaries={C.IDS[3]:'UIF-102',C.IDS[4]:'UIF-138'}
                capture=dict(self.outer.capture,state=S.root_record(actual['full_state']))
                measured=C.projections(capture,actual,self.outer.publisher,boundaries)
                expected=S.state_stage_declarations(graph,stage)
                part='current' if stage=='baseline' else 'required'
                self.assertEqual(measured[C.IDS[5]]['recovery']['whole_state_sha256'],
                    expected[5][part]['recovery']['whole_state_sha256'])
                initial=self.F if stage=='baseline' else self.T0
                initial_projection=C.projections(dict(capture,state=initial),actual,self.outer.publisher,boundaries)
                measured[C.IDS[5]]['recovery']['whole_state_sha256']=initial_projection[C.IDS[5]]['recovery']['whole_state_sha256']
                self.assertEqual(measured,initial_projection)
                self.assertEqual(graph['current']['semantic_consumers'],declarations)
        self.assertEqual(S.root_bytes(self.cut.cut['initial_state']),original_F)
        self.assertEqual(S.root_bytes(self.cut.cut['initial_target_state']),original_T0)
        self.assertNotIn(self.cut.attempt_path,self.cut.opened)

    def test_actual_cut_missing_or_relabelled_state_ref_refuses_before_sampling(self):
        graph=copy.deepcopy(self.graph);graph['phase']['proofs'].pop('kernel_before')
        with patch.object(S,'measure_runtime')as sample,self.assertRaisesRegex(ValueError,'installed_quiescent_cut_required'):
            C._measured(graph,'installed')
        sample.assert_not_called()
        graph=copy.deepcopy(self.graph)
        self.sample(graph,'baseline',self.cut.cut['initial_state'])
        with patch.object(S,'measure_runtime')as sample,self.assertRaisesRegex(ValueError,'actual_current_work_readback_join'):
            C._measured(graph,'baseline')
        sample.assert_not_called()
        self.assertNotIn(self.cut.attempt_path,self.cut.opened)


class RecoveryStageMaterializerTests(unittest.TestCase):
    """Actual shared materializer; no injected observation/authority reader."""
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.f=Fixture(self.temp.name,test=self)
        self.declarations=copy.deepcopy(self.f.declared['semantic_consumers'])
        base=copy.deepcopy(self.declarations[5]['current']['recovery']['selected_readback'])
        prepared=copy.deepcopy(base);installed=copy.deepcopy(base)
        for values in (base,installed):
            for observation in values.values():
                for reader in observation['readers'].values():reader['outcome']='returned'
        held=next(iter(installed));installed[held]['purpose']='metadata-recovery'
        installed[held]['readers']['selection']=dict(outcome='held',reason='native_harness_pending_unit_context')
        self.declarations[5]['current']['recovery']['selected_readback']=base
        self.declarations[5]['required']['recovery']['selected_readback']=dict(prepared=prepared,installed=installed)
        for index,name in zip((3,4),base):
            self.declarations[index]['current']['recovery']['selected_readback']=copy.deepcopy(base[name])
            self.declarations[index]['required']['recovery']['selected_readback']=dict(
                prepared=copy.deepcopy(prepared[name]),installed=copy.deepcopy(installed[name]))

    def test_actual_shared_materializer_selects_truthful_stages_without_mutating_declarations(self):
        original=copy.deepcopy(self.declarations)
        for stage in ('baseline','prepared','installed'):
            with self.subTest(stage=stage):
                result=S.selection_stage_declarations(self.declarations,stage)
                selected='prepared' if stage=='prepared' else 'installed'
                self.assertEqual(result[5]['required']['recovery']['selected_readback'],
                    original[5]['required']['recovery']['selected_readback'][selected])
                self.assertEqual(result[5]['current'],original[5]['current'])
                for index in range(7):
                    for axis in C.AXES:
                        if axis!='recovery':self.assertEqual(result[index]['required'][axis],original[index]['required'][axis])
                self.assertEqual(self.declarations,original)
        prepared=S.selection_stage_declarations(self.declarations,'prepared')
        self.assertTrue(all(r['outcome']=='not-executed' and r['reason'] is None
            for o in prepared[5]['required']['recovery']['selected_readback'].values()for r in o['readers'].values()))

    def test_actual_shared_materializer_rejects_conflicting_boundary_and_stage_scope(self):
        for axis in ('boundary','scope','stage'):
            bad=copy.deepcopy(self.declarations)
            if axis=='boundary':bad[3]['required']['recovery']['selected_readback']['installed']['purpose']='current-context-validation'
            elif axis=='scope':bad[5]['required']['recovery']['selected_readback']['prepared'].pop(next(iter(self.f.records)))
            else:bad[5]['required']['recovery']['selected_readback']['unknown']={}
            with self.subTest(axis=axis),self.assertRaises(ValueError):S.selection_stage_declarations(bad,'prepared')


if __name__=='__main__':unittest.main()
