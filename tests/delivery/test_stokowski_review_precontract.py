"""Controller Git isolation and real absence evidence; no provider calls."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'tools/delivery'))
import stokowski_adapter as adapter
import stokowski_worker as worker
from symphony_capacity import AdmissionError


class ReviewPrecontractChecks(unittest.TestCase):
    def test_review_availability_preserves_real_unit_failed_predecessor_proof(self):
        import stokowski_stage as stage
        import symphony_launch
        from test_stokowski_native_validation_correction import NativeValidationCorrectionTests
        actual=stage.prepare_completed_native
        checked=[]
        def produce(runtime,issue,**kwargs):
            result=actual(runtime,issue,**kwargs)
            if 'predecessor_operation_key' not in result or checked:
                return result
            key=result['predecessor_operation_key']
            before=stage.qualify_failed_native_validation(runtime,issue,operation_key=key)
            coding_path=runtime/'provider-proof.json';coding_bytes=coding_path.read_bytes()
            capacity=json.loads((runtime/'capacity-policy.json').read_text())
            capacity['symphony'].update(provider_proof_ttl_seconds=300,provider_session_ceiling=8)
            (runtime/'capacity-policy.json').write_text(json.dumps(capacity))
            policy=dict(model=worker.MODEL,current_runtime=str(runtime),source=dict(root=result['candidate_root']))
            request=dict(kind=worker.REVIEW_ORIGIN,policy=dict(path='synthetic-policy',sha256='a'*64))
            owner=SimpleNamespace(state={'tasks':{issue:{'native_review':{}}}},stopping=False,runtime=runtime,
                config={'source_sha256':{'tools/delivery/symphony_launch.py':adapter.file_sha(Path(symphony_launch.__file__))}},
                guard=lambda:None,private=lambda value:Path(value))
            fresh=dict(route='codex-chatgpt',available=True,requested_model=worker.MODEL,
                checked_at=time.time(),session_ceiling=8)
            # Root/current-owner policy qualification is a separate boundary;
            # actual UNIT/native/dispatch/Journal predecessor readers remain real.
            with patch.object(worker,'review_contract',return_value=(policy,{},'review-same-unit')), \
                 patch.object(symphony_launch,'provider_proof',return_value=fresh):
                ref=adapter.CurrentWork._refresh_native_review_provider(owner,runtime,issue,request)
                self.assertEqual(worker.pinned_review_provider(runtime,issue,request,policy,'review-same-unit',ref),fresh)
            self.assertEqual(coding_path.read_bytes(),coding_bytes)
            self.assertEqual(stage.qualify_failed_native_validation(runtime,issue,operation_key=key),before)
            checked.append(ref)
            return result
        with patch.object(stage,'prepare_completed_native',side_effect=produce):
            NativeValidationCorrectionTests().test_closed_failure_new_selection_preserves_assembly_and_reentry()
        self.assertEqual(len(checked),1)

    def test_sealed_source_git_ignores_injected_repository_and_configuration(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            environment=dict(PATH=os.defpath,HOME=str(root),GIT_CONFIG_NOSYSTEM='1',
                GIT_CONFIG_GLOBAL=os.devnull,GIT_CONFIG_COUNT='0')
            def repository(name):
                p=root/name;p.mkdir()
                def git(*args):
                    return subprocess.check_output(['git','-C',str(p),*args],env=environment,
                        text=True,stderr=subprocess.PIPE).strip()
                git('init','-b','feature/test');(p/'source').write_text(name)
                git('add','.')
                git('-c','user.name=Synthetic','-c','user.email=test@example.invalid',
                    '-c','commit.gpgsign=false','commit','-m',name)
                return p,git('rev-parse','HEAD')
            source,head=repository('controller');foreign,_=repository('foreign')
            poison=root/'poison.gitconfig';poison.write_text('invalid git configuration\n')
            current=adapter.CurrentWork.__new__(adapter.CurrentWork)
            current.owner_custody={'source_root':str(source)}
            injected=dict(GIT_DIR=str(foreign/'.git'),GIT_WORK_TREE=str(foreign),
                GIT_CONFIG_GLOBAL=str(poison),GIT_CONFIG_PARAMETERS='invalid',
                GIT_CONFIG_COUNT='1',GIT_CONFIG_KEY_0='core.bare',GIT_CONFIG_VALUE_0='true')
            with patch.object(adapter,'SOURCE',source),patch.dict(os.environ,injected):
                before=dict(os.environ)
                self.assertEqual(current._source_git('rev-parse','HEAD',text=True).strip(),head)
                self.assertEqual(current._source_git('show',head+':source'),b'controller')
                current._check_task_control_source('UIF-1',dict(
                    branch='feature/test',base_revision=head),source)
                self.assertEqual(dict(os.environ),before)
            self.assertEqual(poison.read_text(),'invalid git configuration\n')

    def test_precontract_absence_refuses_artifact_finished_lease_and_live_process(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);runtime=root/'runtime';runtime.mkdir()
            candidate=root/'candidate';candidate.mkdir()
            owner=root/'owner';owner.mkdir();pool=root/'pool';pool.mkdir()
            database=pool/'state.sqlite'
            with sqlite3.connect(database) as db:
                db.execute('CREATE TABLE leases(id TEXT PRIMARY KEY,status TEXT)')
            (runtime/'capacity-policy.json').write_text(json.dumps({'symphony':{'pool_path':str(pool)}}))
            policy={'current_runtime':str(owner),'source':{'root':str(candidate)},
                    'validation_identity':'v','stage_identity':'b'*64}
            request={'policy':{'path':'synthetic-policy','sha256':'a'*64}}
            lease=worker.base_review_lease(runtime,'UIF-1',policy)
            with patch.object(worker,'review_contract',return_value=(policy,{},lease)):
                proof=worker.review_precontract_absence(runtime,'UIF-1',request)
                self.assertEqual(proof['lease'],lease)
                self.assertTrue(proof['any_lease_absent'])
                directory=runtime/'attempts/review-UIF-1';directory.mkdir(parents=True)
                with self.assertRaisesRegex(AdmissionError,'precontract_artifact'):
                    worker.review_precontract_absence(runtime,'UIF-1',request)
                directory.rmdir()
                with sqlite3.connect(database) as db:
                    db.execute('INSERT INTO leases VALUES(?,?)',(lease,'finished'))
                with self.assertRaisesRegex(AdmissionError,'precontract_lease'):
                    worker.review_precontract_absence(runtime,'UIF-1',request)
                with sqlite3.connect(database) as db:db.execute('DELETE FROM leases')
                process=subprocess.Popen([sys.executable,'-c','import time;time.sleep(15)',str(candidate)])
                try:
                    with self.assertRaisesRegex(AdmissionError,'precontract_process_live'):
                        worker.review_precontract_absence(runtime,'UIF-1',request)
                finally:
                    process.terminate();process.wait(timeout=5)
                self.assertTrue(worker.review_precontract_absence(runtime,'UIF-1',request)['matching_processes_absent'])
