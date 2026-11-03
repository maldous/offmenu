"""One isolated failed native-validation selection and bounded target correction.

Real Git/native evidence/SQLite; explicit in-memory Windmill and refill boundary.
No actual job, coding, provider, service or protected Root context is exercised.
"""
import asyncio
import copy
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import stokowski_operations as operations
import stokowski_stage as stage
from symphony_tasks import runtime_lease_ids
from test_stokowski_operations import FaultedWindmill


class NativeValidationCorrectionTests(unittest.TestCase):
    def test_closed_failure_new_selection_preserves_assembly_and_reentry(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);repo=root/'source';repo.mkdir()
            def git(where,*args):
                return subprocess.check_output(['git','-C',str(where),'-c','user.name=Synthetic',
                    '-c','user.email=synthetic@example.invalid',*args],stderr=subprocess.PIPE).decode().strip()
            def write(path,value):
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_text(json.dumps(value,sort_keys=True)+'\n');path.chmod(0o600)
            git(repo,'init','-b','bugfix/original-native')
            write(repo/'repository-standard.json',{'runtime_hold_paths':[]})
            output='tests/delivery/test_stokowski_current_dispatch.py'
            path=repo/output;path.parent.mkdir(parents=True)
            path.write_text('import unittest\nclass CurrentDispatchTests(unittest.TestCase):\n def test_old(self): pass\n')
            git(repo,'add','.');git(repo,'commit','-qm','base');base=git(repo,'rev-parse','HEAD')
            runtime=root/'native';workspace=runtime/'workspaces/UIF-138';workspace.parent.mkdir(parents=True)
            subprocess.run(['git','clone','--quiet',str(repo),str(workspace)],check=True)
            (workspace/output).write_text('import unittest\nclass CurrentDispatchTests(unittest.TestCase):\n def test_exclusive(self): self.assertEqual(20+22,42)\n def test_another(self): pass\n')
            outputs={output:stage.file_hash(workspace/output)}
            resources=dict(cpu_millis=1000,memory_bytes=1610612736,io_slots=1,output_bytes=536870912)
            task=dict(issue_id='418060d3-ef43-491d-ac8e-70747129b448',owner='synthetic-owner',purpose='source only',
                allowed_paths=[output],acceptance=['synthetic fix'],resources=resources,attempt_limit=1)
            manifest=dict(version=1,project_id='ce60c1ab-a732-4a71-8471-14c9dc393886',branch='bugfix/original-native',
                base_revision=base,label='correction-fixture',tasks={'UIF-138':task})
            request=dict(prompt='synthetic only',timeout_seconds=600)
            write(runtime/'manifest.json',manifest);write(runtime/'requests/UIF-138.json',request)
            pool=root/'pool';pool.mkdir();write(runtime/'capacity-policy.json',{'symphony':{'pool_path':str(pool)}})
            write(runtime/'provider-proof.json',{'fixture_only':True})
            write(runtime/'current-admission.json',dict(manifest_sha256=stage.file_hash(runtime/'manifest.json'),request_sha256=stage.file_hash(runtime/'requests/UIF-138.json')))
            entry=dict(issue='UIF-138',issue_id=task['issue_id'],runtime=str(runtime),admission_sha256=stage.file_hash(runtime/'current-admission.json'))
            binding=dict(branch=manifest['branch'],head=base,owner=task['owner'],write_roots=[output],resources=resources,
                task_sha256=operations.digest(dict(runtime=str(runtime),manifest=manifest,request=request)))
            lease=runtime_lease_ids(runtime,manifest)['UIF-138'];attempt=runtime/'attempts/UIF-138'
            native=dict(status='succeeded',child_tree_gone=True,scope_violations=[],source_head=base,origin='native-coding',
                exit_code=0,turn_completed=True,session_id='synthetic-author-session',source_identity_changed=False,
                final_head=base,final_branch=manifest['branch'],parent_runtime=str(runtime),issue='UIF-138',parent_binding=binding,
                binding_sha256=operations.digest(binding),lease=lease,output_sha256=outputs,accepted_delivery=False)
            write(attempt/'receipt.json',native);write(attempt/'intent.json',dict(lease=lease,binding=binding))
            write(attempt/'dispatch-intent.json',dict(expected_lease=lease,owner=task['owner'],entry_sha256=operations.digest(entry),
                manifest_sha256=stage.file_hash(runtime/'manifest.json'),request_sha256=stage.file_hash(runtime/'requests/UIF-138.json'),provider_proof_sha256=stage.file_hash(runtime/'provider-proof.json')))
            with sqlite3.connect(pool/'state.sqlite') as db:
                db.execute('CREATE TABLE leases(id TEXT,status TEXT,outcome TEXT,binding TEXT,fingerprint TEXT)')
                db.execute('INSERT INTO leases VALUES(?,?,?,?,?)',(lease,'finished','succeeded',json.dumps(binding),operations.digest(binding)))
            template=dict(profile=operations.UNIT_PROFILE,policy_sha256=stage.file_hash(operations.POLICY),
                runner_sha256=stage.file_hash(Path(operations.__file__).with_name('windmill_runner.py')),
                executor_sha256=stage.file_hash(operations.__file__),git_author=dict(name='Synthetic',email='synthetic@example.invalid'),
                validation_targets=['test_stokowski_current_dispatch.CurrentDispatchTests.test_missing'],validation_scope=[output],source_repository=str(repo))
            candidate=runtime/'contributions/UIF-138/candidate'
            class Remote(FaultedWindmill):
                async def close(self): pass
            remote=Remote()
            with patch.object(stage,'SOURCE',repo),patch('stokowski_refill.observe_refill',return_value={'fixture_only':True}):
                original=stage.prepare_completed_native(runtime,'UIF-138',candidate_root=candidate,template=template)
                self.assertFalse((runtime/'contributions').stat().st_mode&0o022)
                self.assertFalse(candidate.stat().st_mode&0o022)
                old_key=original['operation_key'];journal=operations.Journal(runtime/'operations');spec,state=journal.read(old_key)
                old_selected=json.loads((runtime/'validation-bindings.json').read_bytes())['issues']['UIF-138']
                preserved=[runtime/'manifest.json',runtime/'current-admission.json',attempt/'receipt.json',attempt/'intent.json',
                    attempt/'dispatch-intent.json',Path(original['spec_path']),Path(original['spec_path']).parent/'intent.json',candidate/output]
                before={str(p):p.read_bytes() for p in preserved};head=git(candidate,'rev-parse','HEAD')
                asyncio.run(stage.tick(runtime,remote));state=journal.read(old_key)[1]
                remote.complete(state['windmill_job_id'],spec,status='failed',wrapper_success=False)
                # Failed wrapper has no authoritative body. Normal Journal
                # status observation must reconcile the original backend.
                remote.jobs[state['windmill_job_id']]['result']={'error':'synthetic wrapper failure'}
                pending=asyncio.run(stage.tick(runtime,remote))
                self.assertEqual(pending['issues']['UIF-138']['status'],'submitted')
                observer=remote.submissions[-1][0]
                self.assertEqual(remote.submissions[-1][1]['action'],'status')
                remote.complete(observer,spec,status='failed',wrapper_success=True)
                remote.jobs[observer]['result']['receipt']['mode']='read'
                projection=asyncio.run(stage.tick(runtime,remote))
                self.assertEqual(projection['issues']['UIF-138']['status'],'failed')
                failed=stage.qualify_failed_native_validation(runtime,'UIF-138')
                self.assertEqual(failed['operation_key'],old_key)
                failure_path=Path(failed['receipt']['path']);failure_bytes=failure_path.read_bytes()
                self.assertFalse((runtime/'validation-receipt.json').exists())
                self.assertEqual(stage.prepare_completed_native(runtime,'UIF-138',candidate_root=candidate,template=template),original)
                self.assertEqual(len(remote.submissions),2)  # One business job plus its status observer.
                corrected=dict(template,validation_targets=['test_stokowski_current_dispatch.CurrentDispatchTests.test_exclusive'])
                failure_state=journal.read(old_key)[1]
                self.assertTrue(failure_state['observation_intent'])  # Preserve sticky original flag.
                journal.save(old_key,dict(failure_state,status='unknown'),'fixture-only-unknown-state')
                with self.assertRaises(operations.OperationError):
                    stage.prepare_completed_native(runtime,'UIF-138',candidate_root=candidate,template=corrected)
                self.assertFalse((candidate.parent/'validation-selections').exists())
                journal.save(old_key,failure_state,'fixture-only-restore-failed-state')
                changed=stage.prepare_completed_native(runtime,'UIF-138',candidate_root=candidate,template=corrected)
                self.assertNotEqual(changed['operation_key'],old_key)
                self.assertEqual(changed['predecessor_operation_key'],old_key)
                self.assertEqual(changed['source_head'],head)
                self.assertEqual(changed['candidate_root'],str(candidate))
                new_spec,new_state=journal.read(changed['operation_key'])
                self.assertEqual(new_state['status'],'prepared')
                self.assertEqual({k:v for k,v in new_spec.items() if k!='validation_targets'},
                                 {k:v for k,v in spec.items() if k!='validation_targets'})
                bindings=json.loads((runtime/'validation-bindings.json').read_bytes())
                self.assertEqual(bindings['history'],[dict(issue='UIF-138',**old_selected)])
                self.assertEqual(stage.prepare_completed_native(runtime,'UIF-138',candidate_root=candidate,template=corrected),changed)
                self.assertEqual(journal.read(old_key)[1],failure_state)
                self.assertEqual(stage.qualify_failed_native_validation(runtime,'UIF-138',operation_key=old_key),failed)
                for rejected in (template,dict(corrected,validation_targets=['test_stokowski_current_dispatch.CurrentDispatchTests.test_another']),
                                 dict(corrected,git_author=dict(name='Other',email='other@example.invalid'))):
                    with self.assertRaises(operations.OperationError):
                        stage.prepare_completed_native(runtime,'UIF-138',candidate_root=candidate,template=rejected)
                self.assertEqual(len(remote.submissions),2)  # No corrected job or extra observer dispatched.
                self.assertEqual(failure_path.read_bytes(),failure_bytes)
                self.assertEqual(git(candidate,'rev-parse','HEAD'),head)
                self.assertEqual(git(repo,'rev-parse','HEAD'),base)
                self.assertTrue(all(Path(name).read_bytes()==body for name,body in before.items()))
                record=json.loads(Path(changed['validation_record']['path']).read_bytes())
                self.assertEqual(record['predecessor']['receipt'],failed['receipt'])
                self.assertEqual(record['original_spec']['sha256'],hashlib.sha256(before[original['spec_path']]).hexdigest())
