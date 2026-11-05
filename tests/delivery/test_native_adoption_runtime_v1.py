"""Direct canonical runtime contracts; no live owner, provider or publication."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import time
import asyncio
from dataclasses import asdict


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools/delivery'))
import stokowski_adapter as adapter
from symphony_capacity import AdmissionError
from offmenu.delivery.integration import (Controller, DeliveryError, fingerprint,
    validate_native_integration_binding, validate_native_binding_snapshot,
    _publisher_transaction_request)



class CanonicalInvocationGraphTests(unittest.TestCase):
    """Real V1 envelope/grant parsers; receipt/transport actors are test seams."""
    def setUp(self):
        import native_harness_runtime as runtime
        import native_publisher_invocation as helper
        self.runtime=runtime;self.helper=helper
        self.binding=runtime.OwnerBinding('11111111-1111-1111-1111-111111111111',
            '22222222-2222-2222-2222-222222222222','owner','a'*64,'b'*64,'integration','c'*64)
        self.packet={'handoff':{'source':{'head':'d'*40}}}
        self.oldcap=dict(version=1,closure_sha256='a'*64,host_confirmation_sha256='c'*64)
        self.newcap=self.oldcap|{'closure_sha256':'d'*64}

    def record(self, status='complete'):
        envelope=dict(version=1,mode='invoke',invocation_id='11111111-2222-4333-8444-555555555555',
            request=self.runtime.publisher_request(self.binding,self.packet,'observe'))
        value={'status':'complete','receipt':{'sha256':'e'*64,'body':{'intent':{'phase':'integration'},
            'terminal':{'child_tree_gone':True,'outcome':'succeeded','response':None}}},'response':None,
            'measured_closure':self.oldcap['closure_sha256']}
        invocation=dict(envelope=envelope,last_request=envelope,status=status,result=value if status=='complete' else None)
        return dict(version=1,kind=self.runtime.INVOCATION_RECORD_KIND,binding=asdict(self.binding),
            selection_sha256='f'*64,capability=copy.deepcopy(self.oldcap),invocations=[invocation],
            history=[],continuation=None,recovery_observation=None)

    def grant(self, record):
        identity=asdict(self.binding)
        claim=dict(binding_sha256=self.binding.operation_id,
            directory=str(self.helper.CLAIM/('transaction-'+self.binding.operation_id)),owner=self.binding.owner)
        return dict(version=1,operation_id=self.binding.operation_id,unit_sha256=self.binding.unit_sha256,
            packet_sha256=self.binding.packet_sha256,claim_sha256=self.helper.fingerprint(claim),
            previous_selection_sha256=record['selection_sha256'],previous_capability=record['capability'],
            previous_record_sha256=self.helper.fingerprint(record),receipts=[dict(
                invocation_id=record['invocations'][0]['envelope']['invocation_id'],
                closure_sha256=self.oldcap['closure_sha256'],receipt_sha256='e'*64)])

    def validate_receipt(self,value,envelope,closure):
        self.assertEqual(closure,value['measured_closure'])
        return value

    def continuation_current(self, root):
        # Custody/guard/handoff/unit/receipt validation are explicit seams here.
        # The file pins, selection matching and canonical history checks are real.
        unit={'original':'native-unit'}
        self.packet['handoff'].update(issue_id=self.binding.issue_id,project_id=self.binding.project_id,owner=self.binding.owner)
        self.packet['policy']={}
        self.binding=self.runtime.OwnerBinding(**(asdict(self.binding)|{
            'packet_sha256':self.runtime.fingerprint(self.packet),'unit_sha256':self.runtime.fingerprint(unit)}))
        old=self.record();grant=self.grant(old)
        packet_path=root/'packet.json';packet_raw=self.helper.wire(self.packet);packet_path.write_bytes(packet_raw)
        selection={'binding':asdict(self.binding),
            'packet':{'path':str(packet_path),'sha256':hashlib.sha256(packet_raw).hexdigest()},
            'context':{'reviewed_runtime':str(root),'unit_review':{'path':str(root/'review'),'sha256':'a'*64},
                'publisher_invocation':self.newcap,'publisher_continuation':grant}}
        state={self.runtime.INVOCATIONS:{self.binding.operation_id:old}}
        path=root/'current-owner.json';path.write_bytes(self.helper.wire(state))
        custody=dict(schema='protected-current-owner-v1',runtime=str(root),config_sha256='1'*64,
            catalog_sha256='2'*64,source_root=str(adapter.SOURCE),python_sha256='3'*64)
        current=SimpleNamespace(read_only=True,owner_custody=custody,runtime=root,
            config_sha='1'*64,config_path=adapter.PROTECTED_OWNER/'current.json',
            config={'owner':self.binding.owner,'source_sha256':{
                'tools/delivery/native_harness_runtime.py':adapter.file_sha(self.runtime.__file__),
                'tools/delivery/native_publisher_invocation.py':adapter.file_sha(self.helper.__file__)}},
            entries={'UIF-777':{'issue_id':self.binding.issue_id}},state=state,state_path=path,
            guard=lambda:None,private=lambda value:Path(value),
            _native_harness_selection=lambda *args,**kwargs:copy.deepcopy(selection),
            save=lambda:(_ for _ in ()).throw(AssertionError('state save')))
        return current,selection,old,grant,unit

    def test_readonly_current_qualifier_returns_exact_grant_before_and_after_epoch_selection(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);current,selection,old,grant,unit=self.continuation_current(root)
            request=self.runtime.publisher_request(self.binding,self.packet,'observe')
            with patch.object(self.helper,'validate_result',side_effect=self.validate_receipt),\
                 patch.object(self.runtime,'validate_handoff',side_effect=lambda handoff,_:handoff),\
                 patch.object(self.runtime,'owner_unit',return_value=unit),\
                 patch.object(self.runtime,'fixed_invocation_wire',side_effect=AssertionError('RPC')):
                for installed in (False,True):
                    if installed:
                        current.state[self.runtime.INVOCATIONS][self.binding.operation_id]=self.runtime.invocation_continuation_record(
                            current,self.binding,self.packet,selection)
                        current.state_path.write_bytes(self.helper.wire(current.state))
                    before=current.state_path.read_bytes()
                    result=self.runtime.qualify_current_continuation(current,request)
                    self.assertEqual(result,grant);self.assertIsNot(result,grant)
                    self.assertEqual(current.state_path.read_bytes(),before)
                    self.assertEqual(old['capability'],self.oldcap)

    def test_readonly_current_qualifier_holds_ambiguity_drift_historical_and_unknown(self):
        for case in ('ambiguous','cross-operation','source','previous-record','previous-selection','old-shape','unknown','write-mode'):
            with tempfile.TemporaryDirectory() as directory,self.subTest(case=case):
                root=Path(directory);current,selection,old,grant,unit=self.continuation_current(root)
                request=self.runtime.publisher_request(self.binding,self.packet,'observe')
                if case=='ambiguous':current.entries['UIF-778']={'issue_id':self.binding.issue_id}
                elif case=='cross-operation':request['operation_id']='f'*64
                elif case=='source':request['source_sha256']='f'*64
                elif case=='previous-record':grant['previous_record_sha256']='f'*64
                elif case=='previous-selection':grant['previous_selection_sha256']='e'*64
                elif case=='old-shape':old['version']=2
                elif case=='unknown':
                    old['invocations'][0].update(status='unknown',result=None)
                    grant['previous_record_sha256']=self.helper.fingerprint(old)
                else:request['mode']='step'
                current.state_path.write_bytes(self.helper.wire(current.state));before=current.state_path.read_bytes()
                with patch.object(self.helper,'validate_result',side_effect=self.validate_receipt),\
                     patch.object(self.runtime,'validate_handoff',side_effect=lambda handoff,_:handoff),\
                     patch.object(self.runtime,'owner_unit',return_value=unit),\
                     patch.object(self.runtime,'fixed_invocation_wire',side_effect=AssertionError('RPC')):
                    with self.assertRaises(self.runtime.RuntimeHold):self.runtime.qualify_current_continuation(current,request)
                self.assertEqual(current.state_path.read_bytes(),before)

    def test_future_v1_epoch_preserves_exact_prior_capability_receipt_and_bytes(self):
        old=self.record();before=copy.deepcopy(old);grant=self.grant(old)
        selection={'context':{'publisher_invocation':self.newcap,'publisher_continuation':grant}}
        current=SimpleNamespace(owner_custody=True,state={self.runtime.INVOCATIONS:{self.binding.operation_id:old}})
        with patch.object(self.helper,'validate_result',side_effect=self.validate_receipt):
            new=self.runtime.invocation_continuation_record(current,self.binding,self.packet,selection)
            self.runtime.invocation_epochs(self.helper,new,self.binding,self.packet)
        self.assertEqual(old,before)
        self.assertEqual(set(new),self.runtime.INVOCATION_RECORD_FIELDS)
        self.assertEqual(new['version'],1);self.assertEqual(new['kind'],self.runtime.INVOCATION_RECORD_KIND)
        self.assertEqual(new['history'],[before]);self.assertIsNone(new['recovery_observation'])
        self.assertEqual(new['capability'],self.newcap)
        bad=copy.deepcopy(new);bad['history'][0]['capability']=self.newcap
        with self.assertRaises(Exception):self.runtime.invocation_epochs(self.helper,bad,self.binding,self.packet)

    def test_old_graphs_hold_and_same_unit_cannot_make_fresh_operation(self):
        for old in (self.record()|{'kind':'native-publisher-invocation-record-v1'},dict(version=2,binding=asdict(self.binding)),
                    {key:value for key,value in self.record().items() if key not in ('kind','history','continuation','recovery_observation')}):
            before=copy.deepcopy(old)
            with self.assertRaisesRegex(self.runtime.RuntimeHold,'historical-operation-reconciliation-required'):
                self.runtime.invocation_epochs(self.helper,old,self.binding,self.packet)
            with self.assertRaisesRegex(self.runtime.RuntimeHold,'historical-operation-reconciliation-required'):
                self.runtime.require_selected_unit_history({'old-operation':old},self.binding)
            self.assertEqual(old,before)
        with self.assertRaisesRegex(self.runtime.RuntimeHold,'selected-unit-operation-already-bound'):
            self.runtime.require_selected_unit_history({'different-operation':self.record()},self.binding)

    def test_prior_v1_reference_uses_actual_pinned_bytes_without_rewriting_ref(self):
        old=self.record();grant=self.grant(old)
        selection={'context':{'publisher_invocation':self.newcap,'publisher_continuation':grant}}
        current=SimpleNamespace(owner_custody=True,state={self.runtime.INVOCATIONS:{self.binding.operation_id:old}})
        with patch.object(self.helper,'validate_result',side_effect=self.validate_receipt):
            new=self.runtime.invocation_continuation_record(current,self.binding,self.packet,selection)
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'original-v1-state.json';raw=self.helper.wire(old);path.write_bytes(raw)
            ref={'path':str(path),'sha256':hashlib.sha256(raw).hexdigest()};new['history']=[ref]
            def private(value):
                candidate=Path(value)
                if candidate.resolve()!=candidate or not candidate.is_relative_to(Path(directory)):
                    raise self.runtime.RuntimeHold('fixture-owner-scope')
                return candidate
            current.private=private;before=path.stat().st_mtime_ns
            with patch.object(self.helper,'validate_result',side_effect=self.validate_receipt):
                self.runtime.invocation_epochs(self.helper,new,self.binding,self.packet,current=current)
            self.assertEqual(new['history'],[ref]);self.assertEqual(path.stat().st_mtime_ns,before)
            path.write_bytes(raw+b' ')
            with self.assertRaisesRegex(self.runtime.RuntimeHold,'private_artifact_drift'):
                self.runtime.invocation_epochs(self.helper,new,self.binding,self.packet,current=current)

    def test_unknown_same_uuid_observes_only_and_no_new_invocation(self):
        old=self.record('unknown');selection={'context':{'publisher_invocation':self.oldcap}}
        old['selection_sha256']=self.runtime.fingerprint(selection)
        saves=[];sent=[]
        current=SimpleNamespace(config={'source_sha256':{'tools/delivery/native_publisher_invocation.py':
            adapter.file_sha(self.helper.__file__)}},state={self.runtime.INVOCATIONS:{self.binding.operation_id:old}},
            save=lambda:saves.append(copy.deepcopy(old)))
        result={'status':'not-found','receipt':None,'response':None,'measured_closure':self.oldcap['closure_sha256']}
        async def transport(envelope):sent.append(copy.deepcopy(envelope));return self.helper.wire(result)
        with patch.object(self.runtime,'fixed_invocation_wire',side_effect=transport),\
             patch.object(self.helper,'validate_result',side_effect=self.validate_receipt):
            with self.assertRaisesRegex(self.runtime.RuntimeHold,'publisher_invocation_unresolved'):
                asyncio.run(self.runtime.invocation_transaction(current,self.binding,self.packet,selection,
                    'step',[0],lambda *args:True))
        self.assertEqual(len(sent),1);self.assertEqual(sent[0]['mode'],'observe')
        self.assertEqual(sent[0]['invocation_id'],old['invocations'][0]['envelope']['invocation_id'])
        self.assertEqual(len(old['invocations']),1);self.assertEqual(old['invocations'][0]['status'],'unknown')
        self.assertGreaterEqual(len(saves),2)

    def test_fresh_graph_has_one_closed_v1_shape_before_first_transport(self):
        selection={'context':{'publisher_invocation':self.oldcap}};saves=[]
        current=SimpleNamespace(config={'source_sha256':{'tools/delivery/native_publisher_invocation.py':
            adapter.file_sha(self.helper.__file__)}},state={},save=lambda:saves.append(copy.deepcopy(current.state)))
        result={'status':'not-found','receipt':None,'response':None,'measured_closure':self.oldcap['closure_sha256']}
        async def transport(envelope):
            self.assertTrue(saves)
            record=current.state[self.runtime.INVOCATIONS][self.binding.operation_id]
            self.assertEqual(set(record),self.runtime.INVOCATION_RECORD_FIELDS)
            self.assertEqual(record['history'],[]);self.assertIsNone(record['continuation'])
            self.assertIsNone(record['recovery_observation'])
            return self.helper.wire(result)
        with patch.object(self.runtime,'fixed_invocation_wire',side_effect=transport),\
             patch.object(self.helper,'validate_result',side_effect=self.validate_receipt):
            with self.assertRaisesRegex(self.runtime.RuntimeHold,'publisher_invocation_unresolved'):
                asyncio.run(self.runtime.invocation_transaction(current,self.binding,self.packet,selection,
                    'observe',[0],lambda *args:True))

    def test_canonical_refusal_recovery_requires_not_found_and_original_uuid(self):
        old=self.record('unknown');grant=self.grant(old);grant['receipts']=[]
        original=old['invocations'][0]['envelope']
        grant['pre_admission_refusal']=dict(invocation_id=original['invocation_id'],
            request_sha256=self.helper.fingerprint(original['request']),reason='closure_canonical_bytes',evidence_sha256='a'*64)
        selection={'context':{'publisher_invocation':self.newcap,'publisher_continuation':grant}}
        current=SimpleNamespace(owner_custody=True,state={self.runtime.INVOCATIONS:{self.binding.operation_id:old}})
        new=self.runtime.invocation_continuation_record(current,self.binding,self.packet,selection)
        self.runtime.invocation_epochs(self.helper,new,self.binding,self.packet)
        self.assertEqual(self.runtime.recovery_observation(self.helper,new,self.binding,self.packet),(original,False))
        observed=dict(status='not-found',receipt=None,response=None,measured_closure=self.newcap['closure_sha256'])
        new['recovery_observation']={'envelope':original|{'mode':'observe'},'result':observed}
        with patch.object(self.helper,'validate_result',side_effect=self.validate_receipt):
            self.assertEqual(self.runtime.recovery_observation(self.helper,new,self.binding,self.packet),(original,True))
            new['recovery_observation']['envelope']['invocation_id']='22222222-2222-4333-8444-555555555555'
            with self.assertRaisesRegex(self.runtime.RuntimeHold,'pre_admission_observation'):
                self.runtime.recovery_observation(self.helper,new,self.binding,self.packet)



class CanonicalScopedBoundaryStartupTests(unittest.TestCase):
    def fixture(self):
        from test_native_harness_runtime import SealedCurrentFactoryTests
        fixture=SealedCurrentFactoryTests(methodName='runTest')
        self.addCleanup(fixture.doCleanups);fixture.setUp()
        current=fixture.current;path=current.runtime/'retained-102-selection.json'
        fixture.original_gate=current.gate_binding(fixture.f.issue,observation=True)
        bound=copy.deepcopy(fixture.selection['binding'])
        bound.update(phase='integration',operation_id='a'*64,issue_id='00000000-0000-4000-8000-000000000102')
        selection={'binding':bound,'packet':copy.deepcopy(fixture.selection['packet']),
            'context':{'native_runtime':str(fixture.f.task_runtime),
                'pending_unit_review':{'runtime':str(current.runtime),'issue':'UIF-102','actor_uid':1000,
                    'source_head':'5b8ca36e3a212d60db7b74bb8ccb37e3993bb01e','source_sha256':{'original.py':'b'*64},
                    'publisher_review_binding':{'version':2,'publication':{'original':'preserved'}}},
                'publisher_invocation':{'version':1,'closure_sha256':'c'*64,'host_confirmation_sha256':'d'*64}}}
        fixture.f.fixture.write(path,selection)
        config=json.loads((fixture.protected/'current.json').read_bytes())
        config['native_harness_boundaries']['UIF-102']={'path':str(path),'sha256':fixture.native.file_sha(path)}
        fixture.f.fixture.write(fixture.protected/'current.json',config)
        custody=json.loads((fixture.protected/'binding.json').read_bytes())
        custody['config_sha256']=fixture.native.file_sha(fixture.protected/'current.json')
        fixture.f.fixture.write(fixture.protected/'binding.json',custody)
        state=json.loads(current.state_path.read_bytes());state['config_sha256']=custody['config_sha256']
        state[fixture.module.INVOCATIONS]={'a'*64:{'version':2,'binding':bound,'invocations':[
            {'status':'unknown','envelope':{'invocation_id':'original-unknown-uuid'},'result':None}]}}
        fixture.f.fixture.write(current.state_path,state)
        return fixture,path,selection,state

    def test_startup_keeps_retained_source_hold_scoped_and_unrelated_admission_usable(self):
        fixture,path,selection,state=self.fixture();before=path.read_bytes();state_bytes=fixture.current.state_path.read_bytes()
        reader=fixture.native.CurrentWork(fixture.current.runtime,read_only=True)
        self.assertEqual(reader.state,state)
        self.assertEqual(fixture.current.state_path.read_bytes(),state_bytes)
        # The genuinely admitted unrelated native unit still passes its actual
        # CurrentWork admission/receipt reader. No model/provider is dispatched.
        issue=fixture.f.issue
        self.assertEqual(reader.gate_binding(issue,observation=True),fixture.original_gate)
        self.assertEqual(reader._native_harness_selection(issue.identifier,primary=True),fixture.selection)
        reader._native_harness_module()
        with patch.object(fixture.module,'fixed_invocation_wire',side_effect=AssertionError('RPC')):
            with self.assertRaisesRegex(AdmissionError,'native_harness_pending_unit_context'):
                reader._native_harness_selection('UIF-102',primary=True)
        writer=fixture.native.CurrentWork(fixture.current.runtime)
        self.assertEqual(writer.state[fixture.module.INVOCATIONS],state[fixture.module.INVOCATIONS])
        self.assertEqual(path.read_bytes(),before)
        self.assertEqual(json.loads(path.read_bytes()),selection)

    def test_global_reference_source_custody_and_raw_pin_corruption_still_refuse(self):
        fixture,path,_,_=self.fixture()
        for target in (path,Path(fixture.selection['packet']['path']),fixture.protected/'binding.json',
                       fixture.f.fixture.source/'tools/delivery/stokowski_worker.py'):
            raw=target.read_bytes()
            with self.subTest(target=target.name):
                target.write_bytes(raw+b'\n# corrupt')
                try:
                    with self.assertRaises((ValueError,RuntimeError)):
                        fixture.native.CurrentWork(fixture.current.runtime,read_only=True)
                finally:target.write_bytes(raw)

    def test_foreign_selected_owner_and_project_remain_scoped_admission_holds(self):
        fixture,path,selection,_=self.fixture()
        for field,value in (('owner','foreign-owner'),
                            ('project_id','00000000-0000-4000-8000-000000000999')):
            changed=copy.deepcopy(selection);changed['binding'][field]=value
            fixture.f.fixture.write(path,changed)
            config=json.loads((fixture.protected/'current.json').read_bytes())
            config['native_harness_boundaries']['UIF-102']['sha256']=fixture.native.file_sha(path)
            fixture.f.fixture.write(fixture.protected/'current.json',config)
            custody=json.loads((fixture.protected/'binding.json').read_bytes())
            custody['config_sha256']=fixture.native.file_sha(fixture.protected/'current.json')
            fixture.f.fixture.write(fixture.protected/'binding.json',custody)
            state=json.loads(fixture.current.state_path.read_bytes());state['config_sha256']=custody['config_sha256']
            fixture.f.fixture.write(fixture.current.state_path,state)
            with self.subTest(field=field):
                reader=fixture.native.CurrentWork(fixture.current.runtime,read_only=True)
                with patch.object(fixture.module,'fixed_invocation_wire',side_effect=AssertionError('RPC')):
                    with self.assertRaisesRegex(AdmissionError,'native_harness_binding'):
                        reader._native_harness_selection('UIF-102',primary=True)
                self.assertEqual(reader.gate_binding(fixture.f.issue,observation=True),fixture.original_gate)


class CanonicalReadOnlySnapshotTests(unittest.TestCase):
    def test_actual_readonly_constructor_preserves_saved_snapshot_and_writer_bookkeeping(self):
        from test_native_harness_runtime import SealedCurrentFactoryTests
        fixture=SealedCurrentFactoryTests(methodName='runTest')
        self.addCleanup(fixture.doCleanups);fixture.setUp()
        path=fixture.current.state_path;saved=json.loads(path.read_bytes())
        saved.update(pid=123456789,process_start='original-owner-start',source_head='d'*40,
            runtime='/preserved/original-runtime',accepted_delivery=True,stopped=True,fatal='retained-terminal')
        saved['opaque_original']={'lease':'unknown','uuid':'original-uuid','receipt':[None,False,1.0]}
        fixture.f.fixture.write(path,saved);before=path.read_bytes()
        for qualification_only in (False,True):
            reader=fixture.native.CurrentWork(fixture.current.runtime,read_only=True,qualification_only=qualification_only)
            self.assertEqual(reader.state,saved)
            self.assertEqual(path.read_bytes(),before)
        writer=fixture.native.CurrentWork(fixture.current.runtime)
        self.assertEqual(writer.state['pid'],__import__('os').getpid())
        self.assertEqual(writer.state['source_head'],writer.config['source_head'])
        self.assertEqual(writer.state['runtime'],str(writer.runtime))
        self.assertFalse(writer.state['accepted_delivery']);self.assertFalse(writer.state['stopped'])
        self.assertNotIn('fatal',writer.state)
        self.assertEqual(writer.state['opaque_original'],saved['opaque_original'])
        self.assertEqual(writer.state['owner_stop_history'][-1],{key:saved[key] for key in
            ('pid','process_start','source_head','runtime','stopped','fatal','cancellation_requested') if key in saved})


class CanonicalPendingObservationTests(unittest.TestCase):
    def test_repeated_pending_receipt_polls_keep_original_uuid_and_never_cleanup(self):
        # Existing real CurrentWork scratch fixture and actual local helper
        # process/receipt parser. The privileged host is synthetic, not UID984.
        from test_native_harness_runtime import PublisherInvocationClientTests
        fixture=PublisherInvocationClientTests(methodName='runTest')
        self.addCleanup(fixture.doCleanups);fixture.setUp()
        fixture.enable();fixture.scenario='crash'
        with patch.object(fixture.module,'fixed_invocation_wire',side_effect=fixture.transport):
            with self.assertRaises(fixture.module.RuntimeHold):
                asyncio.run(fixture.adapters().observe(fixture.binding))
            original=copy.deepcopy(fixture.calls[0]);fixture.scenario='normal'
            for _ in range(3):
                with self.assertRaisesRegex(fixture.module.RuntimeHold,'^publisher_invocation_unresolved$'):
                    asyncio.run(fixture.adapters().observe(fixture.binding))
                self.assertEqual(fixture.calls[-1],original|{'mode':'observe'})
                record=fixture.current.state[fixture.module.INVOCATIONS][fixture.binding.operation_id]
                self.assertEqual(len(record['invocations']),1)
                self.assertEqual(record['history'],[])
                latest=record['invocations'][0]
                self.assertEqual(latest['envelope'],original)
                self.assertEqual(latest['status'],'unknown')
                self.assertIsNone(latest['result']['receipt']['body']['terminal'])
            self.assertEqual(len(fixture.calls),4)
            self.assertEqual([call['mode'] for call in fixture.calls],['invoke','observe','observe','observe'])
            self.assertFalse((fixture.host_root/'computation-count').exists())


class CanonicalNativeIntegrationTests(unittest.TestCase):
    """Synthetic owner journal only; no authenticated publisher or HTTP proof."""
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.plan={'operations':[{'kind':'create-pr','title':'synthetic unit'}]}
        self.binding=dict(version=1,kind='native-integration-binding-v1',repository='maldous/offmenu',
            pr_number=None,issue_id='11111111-1111-1111-1111-111111111111',
            project_id='22222222-2222-2222-2222-222222222222',owner='owner',
            unit_sha256='1'*64,packet_sha256='2'*64,head='a'*40,base='b'*40,tree='c'*40,
            head_branch='feature/synthetic-v1',policy_sha256='3'*64,capacity_policy_sha256='4'*64,
            validation_operation_key='5'*64,outputs={'code.py':'6'*64},publication={},full_issue_acceptance_sha256=None)
        b=self.binding
        native={k:b[k] for k in ('issue_id','project_id','owner','unit_sha256','packet_sha256')}
        native['source']={k:b[k] for k in ('repository','head','base','tree','policy_sha256')}|{
            'branch':b['head_branch'],'target':'develop'}
        self.snapshot=dict(native_runtime=native,publisher_owner=b['owner'],source_tree=b['tree'],source_clean=True,
            policy_sha256=b['policy_sha256'],capacity_policy_sha256=b['capacity_policy_sha256'],
            publication_triggers_actions=False,unresolved_findings=[],
            validation=dict(operation_key=b['validation_operation_key'],status='succeeded',head=b['head'],base=b['base'],
                outputs=b['outputs'],capacity_policy_sha256=b['capacity_policy_sha256'],child_tree_gone=True,reconcile_required=False),
            review=dict(head=b['head'],base=b['base'],independent=True,evidence_id='synthetic-review-only',verdict='accept',findings=[]))
        b['publication']={'plan_sha256':fingerprint(self.plan),'qualification_sha256':fingerprint(self.snapshot)}

    def controller(self):
        c=Controller(self.root/'transaction',self.binding,self.root)
        c.prepare_publication(self.plan,self.snapshot)
        return c

    def test_only_exact_fresh_native_v1_intent_before_any_state_creation(self):
        self.assertIs(validate_native_integration_binding(self.binding),self.binding)
        for change in ({'version':2},{'version':True},{'kind':'other'}, {'pr_number':True}, {'pr_number':-1},
                       {'source_projection':{}},{'full_issue_acceptance_sha256':'f'*63},
                       {'project_id':'invalid'},{'packet_sha256':'a'*40},
                       {'publication':{'plan_sha256':'a'*64}}, {'outputs':{'../escape':'a'*64}}):
            with self.subTest(change=change),patch.object(Controller,'_bind_state') as state:
                with self.assertRaises(DeliveryError):
                    Controller(self.root/'must-not-exist',self.binding|change,self.root)
                state.assert_not_called()
        for field in self.binding:
            b=copy.deepcopy(self.binding);del b[field]
            with self.subTest(missing=field),self.assertRaises(DeliveryError):
                validate_native_integration_binding(b)
        self.assertFalse((self.root/'must-not-exist').exists())

    def existing_pr(self):
        self.binding['pr_number']=17
        b=self.binding
        self.snapshot.update(observed_at=time.time(),github=dict(repository=b['repository'],number=17,
            state='open',merged=False,draft=False,head=b['head'],base=b['base'],
            head_branch=b['head_branch'],base_branch='develop'))
        self.binding['publication']['qualification_sha256']=fingerprint(self.snapshot)

    def test_positive_pr_is_same_v1_contract_but_needs_fresh_qualified_admission(self):
        self.existing_pr();c=self.controller()
        self.assertEqual(c.status()['publication']['effect'],'verified')
        self.assertEqual(c.status()['publication']['pr_number'],17)
        self.assertIsNone(c.status()['publication']['action'])
        with self.assertRaises(DeliveryError):
            c.publication_intent(0,self.plan['operations'][0])
        for stale in (True,False):
            snapshot=copy.deepcopy(self.snapshot)
            if stale:snapshot['observed_at']=time.time()-61
            else:snapshot['github']['head']='f'*40
            binding=copy.deepcopy(self.binding)
            binding['publication']['qualification_sha256']=fingerprint(snapshot)
            claim=self.root/('refused-'+str(stale));claim.mkdir()
            c2=Controller(claim/'transaction',binding,claim)
            with self.subTest(stale=stale),self.assertRaisesRegex(DeliveryError,'fresh qualified'):
                c2.prepare_publication(self.plan,snapshot)

    def test_positive_pr_never_bypasses_unknown_current_claim(self):
        c=self.controller();action=self.plan['operations'][0]
        c.publication_intent(0,action);c.consume_publisher_intent(c.key,action,self.plan)
        before=(c.directory/'state.json').read_bytes()
        self.existing_pr()
        c2=Controller(self.root/'positive-new-unit',self.binding,self.root)
        with self.assertRaises(DeliveryError):c2.prepare_publication(self.plan,self.snapshot)
        self.assertEqual((c.directory/'state.json').read_bytes(),before)

    def test_fresh_unit_project_packet_source_must_match_qualification(self):
        for key in ('issue_id','project_id','owner','unit_sha256','packet_sha256'):
            snapshot=copy.deepcopy(self.snapshot);snapshot['native_runtime'][key]='different'
            with self.subTest(key=key),self.assertRaisesRegex(DeliveryError,'unit/source'):
                validate_native_binding_snapshot(self.binding,snapshot)
        snapshot=copy.deepcopy(self.snapshot);snapshot['native_runtime']['source']['head']='e'*40
        with self.assertRaisesRegex(DeliveryError,'unit/source'):
            validate_native_binding_snapshot(self.binding,snapshot)

    def test_full_source_contract_refuses_before_publication_becomes_ready(self):
        original=self.snapshot['native_runtime']['source']
        changes=[{k:v for k,v in original.items() if k not in ('repository','target','policy_sha256')},
            original|{'repository':'foreign/repository'},original|{'target':'elsewhere'},
            original|{'target':'main'},original|{'unexpected':True},
            original|{'policy_sha256':'F'*64},original|{'head':True},
            original|{'branch':17},original|{'tree':'C'*40}]
        for index,source in enumerate(changes):
            with self.subTest(source=source):
                snapshot=copy.deepcopy(self.snapshot);snapshot['native_runtime']['source']=source
                binding=copy.deepcopy(self.binding)
                binding['publication']['qualification_sha256']=fingerprint(snapshot)
                claim=self.root/('source-refusal-'+str(index));claim.mkdir()
                controller=Controller(claim/'transaction',binding,claim)
                before={p:p.read_bytes() for p in claim.rglob('*') if p.is_file()}
                with self.assertRaisesRegex(DeliveryError,'unit/source'):
                    controller.prepare_publication(self.plan,snapshot)
                self.assertEqual(before,{p:p.read_bytes() for p in claim.rglob('*') if p.is_file()})
                self.assertNotEqual(controller.status().get('publication',{}).get('effect'),'ready')

    def test_release_policy_source_fingerprint_is_distinct_from_publisher_policy(self):
        # Actual qualify_native_publication sets binding.policy=fingerprint(p)
        # while its packet source retains fingerprint(release_policy).
        from native_harness_contract import load_release_policy, fingerprint as native_fingerprint
        policy=load_release_policy(Path(__file__).resolve().parents[2]/'config/delivery-release-policy.json')
        self.snapshot['native_runtime']['source']['policy_sha256']=native_fingerprint(policy)
        self.assertNotEqual(self.snapshot['native_runtime']['source']['policy_sha256'],self.binding['policy_sha256'])
        self.binding['publication']['qualification_sha256']=fingerprint(self.snapshot)
        self.assertEqual(self.controller().status()['publication']['effect'],'ready')

    def test_publication_intent_consumed_once_unknown_never_replays(self):
        c=self.controller();action=self.plan['operations'][0]
        c.publication_intent(0,action)
        self.assertTrue(c.consume_publisher_intent(c.key,action,self.plan))
        before=(c.directory/'state.json').read_bytes()
        self.assertEqual(c.status()['publication']['effect'],'unknown')
        with self.assertRaises(DeliveryError):c.consume_publisher_intent(c.key,action,self.plan)
        with self.assertRaises(DeliveryError):c.publication_intent(0,action)
        with self.assertRaises(DeliveryError):c.reconcile_publication(0,action,'f'*64,True)
        self.assertEqual((c.directory/'state.json').read_bytes(),before)
        c.freeze_publication_pr(0,action,17)
        c.reconcile_publication(0,action,fingerprint(action),True)
        self.assertEqual(c.status()['publication']['pr_number'],17)
        self.assertIsNone(self.binding['pr_number'])

    def test_unverified_pr_and_full_issue_closure_remain_held(self):
        c=self.controller();b=self.binding
        observation=self.snapshot|dict(observed_at=time.time(),github={'repository':b['repository'],'number':17},automatic_integration_enabled=True)
        self.assertEqual(c.decide(observation)['status'],'publication-reconciliation-required')
        # Trusted synthetic canonical readback seam above, not an HTTP claim.
        action=self.plan['operations'][0];c.publication_intent(0,action)
        c.consume_publisher_intent(c.key,action,self.plan);c.freeze_publication_pr(0,action,17)
        c.reconcile_publication(0,action,fingerprint(action),True)
        state=c.status();state['qualification_sha256']='a'*64
        from offmenu.delivery.engine import atomic
        atomic(c.directory/'state.json',state)
        observation.update(github={'repository':b['repository'],'number':17,'merged':True,'merge_commit_sha':'e'*40},
            merge_commit={'sha':'e'*40,'parents':[b['base'],b['head']],'tree':b['tree']},
            develop_contains_merge=True,linear={'id':b['issue_id'],'project_id':b['project_id'],'state':'Done'},
            full_issue_acceptance={'worker':'unbound-authority'})
        result=c.decide(observation)
        self.assertEqual(result['status'],'merge-verified')
        self.assertEqual(result['reason'],'full-issue-acceptance-unbound')
        self.assertIsNone(result['action'])

    def test_old_publisher_config_refuses_before_journal_probe(self):
        from offmenu.delivery import integration
        for version in (2,3,True):
            with patch.object(integration,'publisher_directory') as probe:
                with self.assertRaisesRegex(DeliveryError,'Canonical publisher'):
                    _publisher_transaction_request({'version':version,'binding':self.binding},{'op':'observe'},self.root)
                probe.assert_not_called()
        for kind in ('native-publisher-platform-config-v1',None):
            with patch.object(integration,'publisher_directory') as probe:
                with self.assertRaisesRegex(DeliveryError,'Canonical publisher'):
                    _publisher_transaction_request({'version':1,'kind':kind,'binding':self.binding},
                        {'op':'observe'},self.root)
                probe.assert_not_called()

    def test_version_one_publisher_dispatches_only_admitted_native_binding_kind(self):
        from offmenu.delivery import integration
        for kind, selected, unused in [('native-integration-binding-v1','Controller','ReleaseController')]:
            config={'version':1,'kind':'native-publisher-unit-config-v1','binding':self.binding|{'kind':kind}}
            with self.subTest(kind=kind),patch.object(integration,selected) as actor,\
                 patch.object(integration,unused) as other,\
                 patch.object(integration,'publisher_directory',return_value=self.root/'synthetic'),\
                 patch.object(integration,'_publisher_request',return_value={'synthetic':'selected-only'}):
                result=_publisher_transaction_request(config,{'op':'status'},self.root)
                self.assertEqual(result,{'synthetic':'selected-only'})
                actor.assert_called_once();other.assert_not_called()
        for version in (2,3,True):
            with patch.object(integration,'publisher_directory') as probe:
                with self.assertRaisesRegex(DeliveryError,'Canonical publisher'):
                    _publisher_transaction_request({'version':1,'kind':'native-publisher-unit-config-v1','binding':self.binding|{'version':version}},
                        {'op':'observe'},self.root)
                probe.assert_not_called()

    def test_unadmitted_release_rpc_refuses_before_journal_or_controller_effects(self):
        from offmenu.delivery import integration
        config={'version':1,'kind':'native-publisher-unit-config-v1',
            'binding':self.binding|{'kind':'release-promotion-v1'}}
        for request in ({'op':'status'},{'op':'observe'},{'op':'step','observation':{}},
                        {'op':'consume','intent':{'kind':'promote-release'}}):
            with self.subTest(request=request),patch.object(integration,'publisher_directory') as probe,\
                 patch.object(integration.ReleaseController,'run') as run,\
                 patch.object(integration.ReleaseController,'consume_release_intent') as consume:
                with self.assertRaisesRegex(DeliveryError,'Canonical publisher'):
                    _publisher_transaction_request(config,request,self.root)
                with self.assertRaisesRegex(DeliveryError,'Canonical publisher'):
                    integration.publisher_observe(config,self.root)
                # Type-only negative seam: the guard must refuse before it
                # inspects or uses any release instance/configuration state.
                controller=object.__new__(integration.ReleaseController)
                with self.assertRaisesRegex(DeliveryError,'admission unavailable'):
                    integration._publisher_request(controller,config,request)
                probe.assert_not_called();run.assert_not_called();consume.assert_not_called()

    def test_normal_owner_accepts_same_v1_binding_and_refuses_foreign_unit(self):
        import native_harness_runtime as runtime
        import native_publisher_invocation as helper
        source=self.snapshot['native_runtime']['source']
        packet={'handoff':{'source':source,'project_id':self.binding['project_id'],
            'outputs':[{'path':key,'sha256':value} for key,value in self.binding['outputs'].items()]}}
        path=self.root/'native-publication-packet.json';path.write_text(json.dumps(packet))
        unit={'synthetic':'original-admitted-unit'}
        binding=self.binding | {'unit_sha256':runtime.fingerprint(unit),'packet_sha256':runtime.fingerprint(packet)}
        issue=SimpleNamespace(identifier='UIF-777',id=binding['issue_id'])
        current=SimpleNamespace(guard=lambda:None,owner_custody=True,read_only=False,stopping=False,state={},
            config={'owner':binding['owner'],'source_head':'f'*40,
                'source_sha256':{'tools/delivery/native_publisher_invocation.py':adapter.file_sha(helper.__file__)}},
            runtime=self.root,context=lambda *a,**k:(self.root,{},{}),private=lambda value:Path(value),
            gate_binding=lambda *a,**k:unit)
        def reply(selected):
            return dict(version=1,kind='native-publisher-prepared-v1',operation_id=runtime.fingerprint(selected),
                unit_sha256=binding['unit_sha256'],packet_sha256=binding['packet_sha256'],
                source_sha256=runtime.fingerprint(source),integration_binding=selected,
                closure_sha256='d'*64,host_confirmation_sha256='e'*64)
        async def transport(request):
            self.assertEqual(request['project_id'],binding['project_id'])
            return helper.wire(reply(binding))
        before=path.stat().st_mtime_ns
        with patch.object(runtime,'fixed_invocation_wire',side_effect=transport):
            selected=asyncio.run(runtime.produce_native_publication(current,issue,packet))
        self.assertEqual(selected['context']['pending_unit_review']['publisher_review_binding'],binding)
        self.assertEqual(selected['binding']['operation_id'],runtime.fingerprint(binding))
        self.assertEqual(path.stat().st_mtime_ns,before)
        for key in ('project_id','unit_sha256','packet_sha256'):
            bad=binding | {key:('33333333-3333-3333-3333-333333333333' if key=='project_id' else 'f'*64)}
            async def foreign(request):return helper.wire(reply(bad))
            with self.subTest(key=key),patch.object(runtime,'fixed_invocation_wire',side_effect=foreign):
                with self.assertRaisesRegex(runtime.RuntimeHold,'native_prepare_reply_source'):
                    asyncio.run(runtime.produce_native_publication(current,issue,packet))
        current.state={runtime.INVOCATIONS:{'original-operation':dict(version=2,binding={
            'issue_id':issue.id,'project_id':binding['project_id'],'unit_sha256':binding['unit_sha256']})}}
        with patch.object(runtime,'fixed_invocation_wire') as transport:
            with self.assertRaisesRegex(runtime.RuntimeHold,'historical-operation-reconciliation-required'):
                asyncio.run(runtime.produce_native_publication(current,issue,packet))
            transport.assert_not_called()


class CanonicalRuntimeTemplateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config = dict(owner='source-owner', source_head='a'*40,
            source_sha256={'tools/delivery/stokowski_adapter.py': 'b'*64},
            installation_sha256='c'*64)
        self.template = dict(self.config, schema='native-review-template-v1',
            reviewer_owner='independent-reviewer', project_id='derived', source_root='derived',
            validation_receipt_name='validation-receipt.json', provider='codex-chatgpt',
            model=adapter.MODEL, effort='medium', resources='derived', acceptance='derived',
            timeout_seconds=120, require_stopped_child=True, role='native-review-read-only',
            producer=dict(git_author=dict(name='Synthetic Author', email='synthetic@example.invalid'),
                source_repository=str(self.root)))

    def test_direct_v1_full_scope_and_producer_contract(self):
        self.assertIs(adapter.canonical_native_review_template(self.template, self.config), self.template)
        for change in ({'schema':'native-review-template-v2'}, {'producer':{}},
                       {'project_id':'specific-project'}, {'resources':{'cpu':1}},
                       {'source_head':'d'*40}, {'installation_sha256':'e'*64},
                       {'reviewer_owner':self.config['owner']}, {'require_stopped_child':False},
                       {'validation_receipt_name':'elsewhere.json'}, {'provider':'other-provider'},
                       {'model':'caller-model'}, {'effort':'low'}, {'timeout_seconds':True},
                       {'timeout_seconds':601}, {'unknown_permission':True}):
            with self.subTest(change=change), self.assertRaises(AdmissionError):
                adapter.canonical_native_review_template(self.template | change, self.config)
        # The old static V1 body is not an accepted alternative.
        static=copy.deepcopy(self.template); del static['producer']
        with self.assertRaises(AdmissionError):
            adapter.canonical_native_review_template(static, self.config)

    def test_actual_pinned_file_before_contract_context_without_writes(self):
        path=self.root/'template.json';raw=json.dumps(self.template,sort_keys=True).encode()
        path.write_bytes(raw); path.chmod(0o600)
        ref={'path':str(path),'sha256':hashlib.sha256(raw).hexdigest()}
        contracts=[]
        current=SimpleNamespace(config=self.config | {'native_review_template':ref},
            private=lambda value:Path(value), postcoding_contract=lambda issue:contracts.append(issue))
        before=path.stat().st_mtime_ns
        result=adapter.CurrentWork.postcoding_template(current,'UIF-777')
        self.assertEqual(result,self.template);self.assertEqual(contracts,['UIF-777'])
        self.assertEqual(path.stat().st_mtime_ns,before)
        path.write_bytes(raw+b' ');contracts.clear()
        with self.assertRaisesRegex(AdmissionError,'native_review_pin'):
            adapter.CurrentWork.postcoding_template(current,'UIF-777')
        self.assertEqual(contracts,[])

    def test_preparation_rejects_old_schema_before_contract_call(self):
        path=self.root/'old-template.json';old=self.template | {'schema':'native-review-template-v2'}
        raw=json.dumps(old).encode();path.write_bytes(raw);path.chmod(0o600)
        ref={'path':str(path),'sha256':hashlib.sha256(raw).hexdigest()}
        contracts=[]
        current=SimpleNamespace(config=self.config | {'native_review_template':ref},
            private=lambda value:Path(value),postcoding_contract=lambda issue:contracts.append(issue))
        with self.assertRaisesRegex(AdmissionError,'native_review_template_binding'):
            adapter.CurrentWork.postcoding_template(current,'UIF-777')
        self.assertEqual(contracts,[])

    def test_review_policy_derives_v1_scope_and_keeps_terminal_hold(self):
        path=self.root/'template.json';raw=json.dumps(self.template).encode()
        path.write_bytes(raw);path.chmod(0o600)
        config=self.config | {'native_review_template':{'path':str(path),'sha256':hashlib.sha256(raw).hexdigest()}}
        runtime=self.root/'runtime';runtime.mkdir();(runtime/'cancel.json').write_text('{}')
        calls=[]
        task=dict(owner='source-owner',resources={'cpu_millis':100},acceptance=['reviewed source'])
        contract=dict(resources=task['resources'],acceptance=task['acceptance'])
        current=SimpleNamespace(config=config,runtime=runtime,state={'tasks':{'UIF-777':{}}},
            guard=lambda:calls.append('guard'),private=lambda value:Path(value),
            context=lambda *a,**k:(runtime,dict(project_id='project',tasks={'UIF-777':task}),{}),
            postcoding_contract=lambda issue:({},contract,{}))
        current.postcoding_template=lambda issue:adapter.CurrentWork.postcoding_template(current,issue)
        before={p:p.stat().st_mtime_ns for p in self.root.rglob('*') if p.is_file()}
        with patch.object(adapter,'current_config',return_value=(config,None,None)):
            with self.assertRaisesRegex(AdmissionError,'native_review_template_terminal_hold'):
                adapter.CurrentWork.native_review_template_policy(current,'UIF-777',materialize=True)
        self.assertEqual(calls,['guard'])
        self.assertEqual(before,{p:p.stat().st_mtime_ns for p in self.root.rglob('*') if p.is_file()})


if __name__ == '__main__':
    unittest.main()
