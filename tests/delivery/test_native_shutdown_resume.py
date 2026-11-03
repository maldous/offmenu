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


if __name__ == '__main__':
    unittest.main()
