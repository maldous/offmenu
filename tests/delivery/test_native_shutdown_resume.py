"""Shutdown/restart regression; host, canonical reader and metadata are synthetic."""
import asyncio
import copy
from dataclasses import asdict
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import native_harness_runtime as runtime
import native_publisher_invocation as helper
import stokowski_adapter as adapter
import stokowski_prepare as prepare
import test_native_publisher_continuation as continuation
from test_native_publisher_invocation import terminal


class ShutdownResumeTests(unittest.TestCase):
    def owner(self):
        temp = tempfile.TemporaryDirectory(prefix='native-shutdown-')
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        c = adapter.CurrentWork.__new__(adapter.CurrentWork)
        c.runtime = root
        c.read_only = c.stopping = False
        c.entries = {'UIF-138': {'issue_id': 'issue'}}
        unit = {'original': 'unit'}
        binding = runtime.OwnerBinding('issue', 'project', 'owner', 'a'*64,
            'b'*64, 'integration', runtime.fingerprint(unit))
        selection = {'binding': asdict(binding), 'context': {}, 'packet': {}}
        c.state = {'tasks': {'UIF-138': {'native_publication': {'selection': {'synthetic': True}},
            'native_harness': {'source_outcome': {
                'status': 'verified', 'closed': True, 'refill_eligible': True}}}}}
        c.config = {'native_review_template': {'synthetic': True}, 'owner_intake_policy': {}, 'source_sha256': {}}
        helper_path = root/'tools/delivery/native_harness_linear.py'
        helper_path.parent.mkdir(parents=True)
        helper_path.write_text('# Synthetic metadata boundary\n')
        c.config['source_sha256']['tools/delivery/native_harness_linear.py'] = adapter.file_sha(helper_path)
        review = root/'review.json'
        review.write_text('{}')
        c.save = Mock(side_effect=lambda: (root/'state.json').write_text(json.dumps(c.state)))
        c.guard = Mock()
        c.context = Mock()
        c.gate_binding = Mock(return_value=unit)
        c._private_pin = Mock(return_value={'handoff': {}})
        c._native_harness_selection = Mock(return_value=selection)
        c.unit_review_path = Mock(return_value=review)
        c.private = Mock(side_effect=Path)
        c._successor_boundary = Mock()
        effect = {'operation_id': binding.operation_id, 'status': 'verified', 'child_tree_gone': True}
        result = dict(status='observed', operation_id=binding.operation_id,
            next_action='existing-unit-consumer', effect=effect)
        canonical = AsyncMock(return_value={'fact': {}, 'evidence': {}})
        module = SimpleNamespace(OwnerBinding=runtime.OwnerBinding, OwnerAdapters=runtime.OwnerAdapters,
            fingerprint=runtime.fingerprint, owner_adapters=None,
            consume_boundary=AsyncMock(return_value=result), verified_canonical_source=canonical)
        c._native_harness_module = Mock(return_value=module)
        authorize = AsyncMock(return_value=True)
        adapters = runtime.OwnerAdapters(authorize, Mock(), Mock(), Mock(), Mock(), Mock())
        tail = SimpleNamespace(__file__=str(helper_path), finalize_source_outcome=AsyncMock(
            return_value={'status': 'verified', 'closed': True, 'refill_eligible': True}))
        refill = AsyncMock()
        for context in (patch.object(adapter, 'SOURCE', root),
            patch.dict('sys.modules', native_harness_linear=tail),
            patch.object(prepare, 'owner_intake_policy', return_value={}),
            patch.object(prepare, 'owner_policy_contract', return_value={'source_outcome': {}}),
            patch.object(prepare, 'owner_policy_refill', new=refill)):
            self.enterContext(context)
        return c, module, tail, refill, authorize, adapters

    def test_stop_between_consume_and_tail_preserves_completion_and_restart_runs_full_tail(self):
        c, module, tail, refill, authorize, adapters = self.owner()
        completed = copy.deepcopy(c.state['tasks']['UIF-138']['native_harness']['source_outcome'])
        async def stop(*args):
            c.stopping = True
            return True
        authorize.side_effect = stop
        asyncio.run(c.continue_native_harness(lambda *a, **kw: adapters))
        tail.finalize_source_outcome.assert_not_awaited()
        module.verified_canonical_source.assert_not_awaited()
        refill.assert_not_awaited()
        c._successor_boundary.assert_not_called()
        c.state = json.loads((c.runtime/'state.json').read_text())
        self.assertEqual(c.state['tasks']['UIF-138']['native_harness']['source_outcome'], completed)
        c.stopping = False
        authorize.side_effect = None
        asyncio.run(c.continue_native_harness(lambda *a, **kw: adapters))
        tail.finalize_source_outcome.assert_awaited_once()
        module.verified_canonical_source.assert_awaited_once()
        refill.assert_awaited_once()
        c._successor_boundary.assert_called_once()

    def test_stop_during_tail_retains_held_evidence_separately(self):
        c, module, tail, refill, _, adapters = self.owner()
        completed = copy.deepcopy(c.state['tasks']['UIF-138']['native_harness']['source_outcome'])
        held = {'status': 'held', 'reason': 'source_outcome_owner_required', 'refill_eligible': False}
        async def stop(*args, **kwargs):
            c.stopping = True
            return held
        tail.finalize_source_outcome.side_effect = stop
        asyncio.run(c.continue_native_harness(lambda *a, **kw: adapters))
        state = c.state['tasks']['UIF-138']['native_harness']
        self.assertEqual(state['source_outcome'], completed)
        self.assertEqual(state['source_outcome_interruption'], held)
        refill.assert_not_awaited()
        c._successor_boundary.assert_not_called()

    def test_cancel_file_during_canonical_read_prevents_tail_and_refill(self):
        c, module, tail, refill, _, adapters = self.owner()
        async def cancel(*args):
            (c.runtime/'cancel.json').write_text('{}')
            return {'fact': {}, 'evidence': {}}
        module.verified_canonical_source.side_effect = cancel
        asyncio.run(c.continue_native_harness(lambda *a, **kw: adapters))
        tail.finalize_source_outcome.assert_not_awaited()
        refill.assert_not_awaited()
        c._successor_boundary.assert_not_called()
        self.assertEqual(c.state['tasks']['UIF-138']['native_harness']['source_outcome']['status'], 'verified')

    def test_async_cancellation_preserves_completed_hint_and_never_refills(self):
        c, _, tail, refill, _, adapters = self.owner()
        tail.finalize_source_outcome.side_effect = asyncio.CancelledError()
        with self.assertRaises(asyncio.CancelledError):
            asyncio.run(c.continue_native_harness(lambda *a, **kw: adapters))
        state = json.loads((c.runtime/'state.json').read_text())['tasks']['UIF-138']['native_harness']
        self.assertEqual(state['source_outcome']['status'], 'verified')
        self.assertEqual(state['status'], 'unknown')
        refill.assert_not_awaited()
        c._successor_boundary.assert_not_called()

    def test_canonical_resume_ignores_held_hint_without_replaying_completed_calls(self):
        f = continuation.ContinuationTests('runTest')
        f.setUp()
        self.addCleanup(f.doCleanups)
        selection = {**f.selection, 'context': {'native_runtime': str(f.root),
            'pending_unit_review': {'issue': 'UIF-96'}, 'publisher_invocation': f.oldcap}}
        envelope = dict(version=1, mode='invoke', invocation_id=str(uuid4()),
            request=runtime.publisher_request(f.binding, f.packet, 'observe'))
        proof = terminal(envelope['request'])
        proof['response']['status'] = 'verified'
        proof['response_sha256'] = helper.fingerprint(proof['response'])
        with patch.object(helper, '_supervise', return_value=proof):
            value = helper._invoke(helper.wire(envelope), f.host)
        record = copy.deepcopy(f.old)
        record['selection_sha256'] = runtime.fingerprint(selection)
        record['invocations'].append(dict(envelope=envelope, last_request=envelope,
            status='complete', result=value))
        c = f.current
        c.state[runtime.INVOCATIONS][f.binding.operation_id] = record
        c.state['tasks']['UIF-96']['native_harness']['source_outcome'] = {
            'status': 'held', 'reason': 'source_outcome_owner_required'}
        c.save()
        c.state = json.loads(c.state_path.read_text())
        original = copy.deepcopy(c.state)
        ref = dict(path=str(helper.CLAIM/('transaction-'+f.binding.operation_id)/
            ('native-invocation-'+envelope['invocation_id']+'.json')), sha256=value['receipt']['sha256'])
        canonical = AsyncMock(return_value={'fact': {'helper_receipt': ref}, 'evidence': {}})
        with patch.object(runtime, 'verified_canonical_source', new=canonical), \
             patch.object(runtime, 'fixed_invocation_wire', new=AsyncMock(
                 side_effect=AssertionError('completed publisher calls must not replay'))) as wire:
            effect = asyncio.run(runtime.invocation_transaction(c, f.binding, f.packet,
                selection, 'observe', [0], lambda *_: True))
            self.assertEqual(effect['status'], 'verified')
            canonical.assert_awaited_once()
            wire.assert_not_awaited()
            canonical.side_effect = runtime.RuntimeHold('accepted_source_missing')
            with self.assertRaisesRegex(runtime.RuntimeHold, 'accepted_source_missing'):
                asyncio.run(runtime.invocation_transaction(c, f.binding, f.packet,
                    selection, 'observe', [0], lambda *_: True))
            wire.assert_not_awaited()
            self.assertEqual(c.state, original)
            canonical.side_effect = None
            canonical.return_value['fact']['helper_receipt'] = {**ref, 'sha256': '0'*64}
            with self.assertRaisesRegex(runtime.RuntimeHold, 'accepted_source_original_receipt'):
                asyncio.run(runtime.invocation_transaction(c, f.binding, f.packet,
                    selection, 'observe', [0], lambda *_: True))
            wire.assert_not_awaited()

    def retained_observation(self):
        f = continuation.ContinuationTests('runTest')
        f.setUp()
        self.addCleanup(f.doCleanups)
        selection = {**f.selection, 'context': {'native_runtime': str(f.root),
            'pending_unit_review': {'issue': 'UIF-96'}, 'publisher_invocation': f.oldcap}}
        record = copy.deepcopy(f.old)
        record['selection_sha256'] = runtime.fingerprint(selection)
        # Actual failure shape: 21 complete UUIDs and one unknown observation
        # retaining its original complete VERIFIED inner-STEP result/receipt.
        for index in range(20):
            envelope = dict(version=1, mode='invoke', invocation_id=str(uuid4()),
                request=runtime.publisher_request(f.binding, f.packet,
                    'step' if index == 19 else 'observe'))
            proof = terminal(envelope['request'])
            if index == 19:
                proof['response']['status'] = 'verified'
                proof['response_sha256'] = helper.fingerprint(proof['response'])
            with patch.object(helper, '_supervise', return_value=proof):
                value = helper._invoke(helper.wire(envelope), f.host)
            record['invocations'].append(dict(envelope=envelope, last_request=envelope,
                status='complete', result=value))
        latest = record['invocations'][-1]
        latest.update(status='unknown', last_request={**envelope, 'mode': 'observe'})
        c = f.current
        c.state[runtime.INVOCATIONS][f.binding.operation_id] = record
        c.state['tasks']['UIF-96']['native_harness']['source_outcome'] = {
            'status': 'held', 'reason': 'source_outcome_owner_required'}
        c.save()
        c.state = json.loads(c.state_path.read_text())
        ref = dict(path=str(helper.CLAIM/('transaction-'+f.binding.operation_id)/
            ('native-invocation-'+envelope['invocation_id']+'.json')), sha256=value['receipt']['sha256'])
        return f, selection, AsyncMock(return_value={'fact': {'helper_receipt': ref}, 'evidence': {}})

    def test_retained_verified_step_after_failed_observe_runs_full_tail_without_helper(self):
        f, selection, canonical = self.retained_observation()
        c, module, tail, refill, _, adapters = self.owner()
        c.entries = {'UIF-96': {'issue_id': f.binding.issue_id}}
        c.state = copy.deepcopy(f.current.state)
        c.state['tasks']['UIF-96']['native_publication'] = {'selection': {'synthetic': True}}
        c.state['tasks']['UIF-96']['native_harness'].pop('selection_sha256')
        c.config['source_sha256'].update(f.current.config['source_sha256'])
        c.gate_binding.return_value = f.unit
        c._native_harness_selection.return_value = selection
        c._private_pin.return_value = f.packet
        module.verified_canonical_source = canonical
        async def consume(current, issue, *, binding, adapters):
            effect = await runtime.invocation_transaction(current, binding, f.packet,
                selection, 'observe', [0], lambda *_: True)
            return dict(status='observed', operation_id=binding.operation_id,
                next_action='existing-unit-consumer', effect=effect)
        module.consume_boundary.side_effect = consume
        original = copy.deepcopy(c.state[runtime.INVOCATIONS])
        with patch.object(runtime, 'verified_canonical_source', new=canonical), \
             patch.object(runtime, 'fixed_invocation_wire', new=AsyncMock(
                 side_effect=AssertionError('no helper replay'))) as wire:
            asyncio.run(c.continue_native_harness(lambda *a, **kw: adapters))
            wire.assert_not_awaited()
        tail.finalize_source_outcome.assert_awaited_once()
        refill.assert_awaited_once()
        c._successor_boundary.assert_called_once()
        self.assertEqual(canonical.await_count, 2)  # Original proof + normal tail.
        self.assertEqual(c.state[runtime.INVOCATIONS], original)
        latest = c.state[runtime.INVOCATIONS][f.binding.operation_id]['invocations'][-1]
        self.assertEqual(latest['status'], 'unknown')  # Failed observation remains evidence.
        self.assertEqual(len(original[f.binding.operation_id]['invocations']), 22)

    def test_retained_observation_missing_fact_foreign_request_and_real_unknown_refuse(self):
        f, selection, canonical = self.retained_observation()
        original = copy.deepcopy(f.current.state)
        with patch.object(runtime, 'verified_canonical_source', new=canonical), \
             patch.object(runtime, 'fixed_invocation_wire', new=AsyncMock(
                 side_effect=AssertionError('no helper replay'))) as wire:
            canonical_value = copy.deepcopy(canonical.return_value)
            reasons = {'missing_fact': 'accepted_source_missing',
                'foreign_request': 'publisher_invocation_transport_request',
                'foreign_receipt': 'accepted_source_observation_receipt',
                'result_none': 'publisher_next_boundary_required'}
            for case, reason in reasons.items():
                f.current.state = copy.deepcopy(original)
                latest = f.current.state[runtime.INVOCATIONS][f.binding.operation_id]['invocations'][-1]
                canonical.reset_mock()
                canonical.return_value = copy.deepcopy(canonical_value)
                canonical.side_effect = None
                if case == 'missing_fact':
                    canonical.side_effect = runtime.RuntimeHold('accepted_source_missing')
                elif case == 'foreign_request':
                    latest['last_request']['request'] = {**latest['envelope']['request'], 'mode': 'observe'}
                elif case == 'foreign_receipt':
                    other = f.current.state[runtime.INVOCATIONS][f.binding.operation_id]['invocations'][0]
                    canonical.return_value['fact']['helper_receipt'] = dict(
                        path=str(helper.CLAIM/('transaction-'+f.binding.operation_id)/
                            ('native-invocation-'+other['envelope']['invocation_id']+'.json')),
                        sha256=other['result']['receipt']['sha256'])
                else:
                    latest['result'] = None
                before = copy.deepcopy(f.current.state)
                with self.subTest(case=case), self.assertRaisesRegex(runtime.RuntimeHold, reason):
                    asyncio.run(runtime.invocation_transaction(f.current, f.binding, f.packet,
                        selection, 'observe', [1], lambda *_: True))
                self.assertEqual(f.current.state, before)
                wire.assert_not_awaited()
                if case in ('missing_fact', 'foreign_receipt'):
                    canonical.assert_awaited_once()
                else:
                    canonical.assert_not_awaited()


if __name__ == '__main__':
    unittest.main()
