"""Normal poll continuation; native proof and transport boundaries are doubles.

The separate producer test uses actual Git/Journal history. No live jobs run.
"""
import asyncio
import json
import sqlite3
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

import stokowski_adapter as adapter
import stokowski_stage as stage
import test_stokowski_current_dispatch as fixtures
from symphony_capacity import AdmissionError


class NativeValidationOwnerContinuationTests(unittest.TestCase):
    def fixture(self):
        f = fixtures.CurrentDispatchTests('runTest')
        f.setUp()
        self.addCleanup(f.doCleanups)
        issue,runtime,_,_ = f.bound_gate(893)
        f.write(runtime/'validation-bindings.json',dict(version=1,
            issues={issue.identifier:dict(operation_key='a'*64)},history=[]))
        database=runtime/'operations/operations.sqlite';database.parent.mkdir()
        with sqlite3.connect(database) as db:
            db.execute('CREATE TABLE operations(key TEXT,spec TEXT,state TEXT)')
            db.execute('INSERT INTO operations VALUES(?,?,?)',('a'*64,
                json.dumps(dict(profile='enrichment-resilience-focused')),json.dumps(dict(status='submitted'))))
        return f,issue,runtime

    def test_original_observation_has_time_to_finish_within_transport_budget(self):
        f,issue,runtime = self.fixture()
        actual_wait = asyncio.wait_for
        async def scaled_wait(awaitable,timeout):
            return await actual_wait(awaitable,timeout=timeout/100)
        async def observe(*args):
            # One real native inspection took 9.869 seconds, before qualification
            # and a later backend observation. Scale time only, not the caller.
            await asyncio.sleep(.2)
            return dict(issues={issue.identifier:dict(status='failed')})
        with patch.object(f.current,'validation_binding',return_value=(runtime,'b'*64)), \
             patch.object(stage,'tick',new=observe), \
             patch.object(adapter.asyncio,'wait_for',new=scaled_wait):
            asyncio.run(f.current.continue_validation())
        self.assertEqual(f.current.state['tasks'][issue.identifier]['validation']['status'],'failed')
        self.assertEqual(f.current.state['tasks'][issue.identifier]['unit_gate']['disposition'],'waiting')

    def test_closed_failure_needs_root_association_before_normal_producer_continuation(self):
        f,issue,runtime = self.fixture()
        current=f.current
        current.config.update(owner_intake_policy={'synthetic':True},native_review_template={'synthetic':True})
        f.stack.enter_context(patch.object(current,'guard'))
        database=runtime/'operations/operations.sqlite'
        original=dict(profile='delivery-unit-focused',validation_targets=['old.check'])
        with sqlite3.connect(database) as db:
            db.execute('UPDATE operations SET spec=?,state=?',(json.dumps(original),json.dumps(dict(status='failed'))))
        failure=dict(operation_key='a'*64,spec=original,receipt={'synthetic':'closed proof boundary'})
        def prepare(identifier):
            self.assertEqual(identifier,issue.identifier)
            with sqlite3.connect(database) as db:
                db.execute('UPDATE operations SET spec=?,state=?',(json.dumps(dict(original,
                    validation_targets=['new.check'])),json.dumps(dict(status='prepared'))))
        producer=Mock(side_effect=prepare)
        observation=AsyncMock(return_value=dict(issues={issue.identifier:dict(status='prepared')}))
        with patch.object(stage,'qualify_failed_native_validation',return_value=failure) as stopped, \
             patch.object(current,'postcoding_contract',return_value=({}, {},dict(validation_targets=['new.check']))), \
             patch.object(current,'_qualified_failed_validation_target_correction',
                side_effect=AdmissionError('native_failed_validation_target_authority')) as authority, \
             patch.object(current,'prepare_native_validation',new=producer), \
             patch.object(current,'validation_binding',return_value=(runtime,'b'*64)), \
             patch.object(stage,'tick',new=observation):
            asyncio.run(current.continue_validation())
            producer.assert_not_called();observation.assert_not_awaited()
            authority.side_effect=None
            asyncio.run(current.continue_validation())
            producer.assert_called_once_with(issue.identifier)
            self.assertEqual(current.state['tasks'][issue.identifier]['validation']['status'],'prepared')
            asyncio.run(current.continue_validation())
            producer.assert_called_once_with(issue.identifier)
            self.assertEqual(stopped.call_count,2)
        self.assertEqual(current.state['tasks'][issue.identifier]['unit_gate']['disposition'],'waiting')

    def test_focused_failed_history_requalifies_same_closed_candidate(self):
        from test_stokowski_native_validation_correction import NativeValidationCorrectionTests
        from test_stokowski_operations import FaultedWindmill
        import stokowski_operations as operations
        actual=stage.prepare_completed_native
        actual_complete=FaultedWindmill.complete
        def complete(remote,job_id,spec,*args,**kwargs):
            actual_complete(remote,job_id,spec,*args,**kwargs)
            # The general in-memory transport omits the runner's request hash;
            # include a bound synthetic request fingerprint for this reader.
            remote.jobs[job_id]['result']['receipt']['request_sha256'] = operations.digest(
                operations.bridge_arguments(spec))
        qualified=[]
        original_identity=[]
        unit=dict(synthetic='same-original-unit')
        def produce(runtime,issue,**kwargs):
            binding_path=runtime/'validation-bindings.json'
            if binding_path.exists():
                before=json.loads(binding_path.read_bytes())
                if before['history']==[]:
                    previous=before['issues'][issue]
                    previous_spec,_=operations.Journal(runtime/'operations').read(previous['operation_key'])
                    original_identity[:]=[operations.digest(dict(unit=unit,selected=previous,
                        spec=previous_spec,bindings_sha256=stage.file_hash(binding_path)))]
            result=actual(runtime,issue,**kwargs)
            if 'predecessor_operation_key' in result:
                bindings=json.loads((runtime/'validation-bindings.json').read_bytes())
                selected=bindings['issues'][issue]
                spec,_=operations.Journal(runtime/'operations').read(selected['operation_key'])
                # Root policy custody is separately tested. The complete real
                # producer/Journal/receipt/history reader runs here unchanged.
                authority=Mock()
                owner=SimpleNamespace(_qualified_failed_validation_target_correction=authority)
                prior=adapter.CurrentWork._closed_failed_native_history(owner,issue,runtime,
                    bindings,selected,spec,unit)
                self.assertEqual(prior,tuple(original_identity))
                authority.assert_called_once()
                self.assertEqual(authority.call_args.args[1]['operation_key'],result['predecessor_operation_key'])
                qualified.append(prior)
            return result
        with patch.object(stage,'prepare_completed_native',new=produce), \
             patch.object(FaultedWindmill,'complete',new=complete):
            NativeValidationCorrectionTests().test_closed_failure_new_selection_preserves_assembly_and_reentry()
        self.assertTrue(qualified)
        self.assertTrue(all(value==qualified[0] for value in qualified))


if __name__=='__main__':
    unittest.main()
