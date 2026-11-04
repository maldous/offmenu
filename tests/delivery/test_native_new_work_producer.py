"""Typed normal coding signal retention; no model, network or live runtime."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

import stokowski_worker as worker
import native_harness_runtime as runtime


class TypedWorkerSignalTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.directory=Path(tmp.name).resolve()
        self.manifest={'project_id':'ffb6c7d9-4eff-46eb-a805-99f0cc2edfa0'}
        self.request={'prompt':'Approved bounded source change','timeout_seconds':30}
        self.provenance={'worker_sha256':'a'*64,'manifest_sha256':'b'*64}
        self.result=dict(status='succeeded',child_tree_gone=True,issue='UIF-130',lease='original-lease',
            binding_sha256='c'*64,source_head='d'*40,scope_violations=[],source_identity_changed=False)
        self.candidate=dict(title='Preserve bounded history',behavior='Retain the accepted original.',
            scope=['tools/delivery/stokowski_worker.py'],rights='source-only-synthetic',
            acceptance=['Focused independent validation'],warrant='Observed a reproducible distinct source gap.')
        self.envelope=dict(schema='offmenu-agent-final/1',summary='Completed bounded work',new_work=self.candidate)

    def retain(self,value):
        final=self.directory/'final-message.txt'
        final.write_text(value if isinstance(value,str) else json.dumps(value))
        worker.retain_new_work_signal(self.result,self.manifest,self.request,self.directory,self.provenance)

    def test_signal_is_bound_to_exact_final_request_manifest_and_worker(self):
        self.retain(self.envelope)
        ref=self.result['new_work_signal'];raw=Path(ref['path']).read_bytes();signal=json.loads(raw)
        self.assertEqual(ref['sha256'],hashlib.sha256(raw).hexdigest())
        self.assertEqual(signal['candidate'],self.candidate)
        self.assertEqual(signal['request_sha256'],worker.digest(self.request))
        self.assertEqual(signal['manifest_sha256'],self.provenance['manifest_sha256'])
        self.assertEqual(signal['worker']['source_sha256'],self.provenance['worker_sha256'])
        self.assertEqual(signal['binding_sha256'],self.result['binding_sha256'])
        self.retain(self.envelope)
        self.assertEqual(Path(ref['path']).read_bytes(),raw)
        changed=copy.deepcopy(self.envelope);changed['new_work']['title']='Different work'
        self.retain(changed)
        self.assertIn('new_work_signal_hold',self.result)
        self.assertEqual(Path(ref['path']).read_bytes(),raw)

    def test_legacy_prose_failure_and_unwarranted_envelopes_do_not_create_signal(self):
        for value in ('Please create an issue for this failure',{'schema':'other','new_work':self.candidate},
                      dict(self.envelope,new_work=None)):
            self.retain(value)
            self.assertNotIn('new_work_signal',self.result)
        for status in ('failed','uncertain','cancelled'):
            self.result['status']=status;self.retain(self.envelope)
            self.assertNotIn('new_work_signal',self.result)
        self.assertFalse((self.directory/'new-work-signal.json').exists())

    def test_invalid_scope_and_duplicate_json_cannot_become_warrant(self):
        for scope in (['../secret'],['.git/config'],['a//b'],['a','a'],['b','a']):
            value=copy.deepcopy(self.envelope);value['new_work']['scope']=scope
            self.retain(value);self.assertNotIn('new_work_signal',self.result)
        self.retain('{"schema":"offmenu-agent-final/1","schema":"offmenu-agent-final/1"}')
        self.assertNotIn('new_work_signal',self.result)
        self.assertEqual(self.result['status'],'succeeded')

    def test_protocol_keeps_original_instruction_and_is_explicitly_optional(self):
        prompt=worker.coding_prompt(self.request['prompt'])
        self.assertTrue(prompt.startswith(self.request['prompt']+'\n\n'))
        self.assertIn('offmenu-agent-final/1',prompt)
        self.assertIn('Otherwise use your ordinary final message',prompt)

    def test_typed_final_reader_keeps_summary_and_original_pin_checks(self):
        self.envelope['summary']='s'*5000
        self.retain(self.envelope)
        signal=json.loads(Path(self.result['new_work_signal']['path']).read_bytes())
        ref=signal['final_message'];current=SimpleNamespace(private=lambda path:Path(path))
        self.assertEqual(runtime.pinned_worker_final(current,ref),self.envelope)
        # The unrelated handoff reader retains its existing field limits.
        from native_harness_contract import ContractError
        with self.assertRaisesRegex(ContractError,'json_string_bounds'):
            runtime.pinned_private(current,ref)
        path=Path(ref['path']);path.write_bytes(path.read_bytes()+b' ')
        with self.assertRaisesRegex(runtime.RuntimeHold,'private_artifact_drift'):
            runtime.pinned_worker_final(current,ref)
        raw=b'{"schema":"offmenu-agent-final/1","summary":"a","summary":"b","new_work":{}}'
        path.write_bytes(raw);ref['sha256']=hashlib.sha256(raw).hexdigest()
        with self.assertRaisesRegex(ValueError,'duplicate key'):
            runtime.pinned_worker_final(current,ref)
        raw=json.dumps(dict(self.envelope,schema='other')).encode()
        path.write_bytes(raw);ref['sha256']=hashlib.sha256(raw).hexdigest()
        with self.assertRaisesRegex(runtime.RuntimeHold,'new_work_final_shape'):
            runtime.pinned_worker_final(current,ref)
        link=self.directory/'linked-final.json';link.symlink_to(path)
        with self.assertRaises(OSError):
            runtime.pinned_worker_final(current,dict(ref,path=str(link)))
        raw=b'{"schema":"offmenu-agent-final/1","summary":"'+b's'*1048576+b'","new_work":{}}'
        path.write_bytes(raw);ref['sha256']=hashlib.sha256(raw).hexdigest()
        with self.assertRaisesRegex(runtime.RuntimeHold,'private_artifact'):
            runtime.pinned_worker_final(current,ref)


if __name__=='__main__':unittest.main()
