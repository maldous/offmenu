"""Same-runtime native validation transition, using real Git and read-only SQL."""
import asyncio
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch,AsyncMock

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tools/delivery')]
import stokowski_adapter as adapter
import stokowski_operations as operations
import stokowski_stage as stage
import stokowski_mcp as mcp
from symphony_capacity import AdmissionError,digest
from symphony_tasks import runtime_lease_ids


@unittest.skipUnless(importlib.util.find_spec('stokowski'),'Use pinned Stokowski environment')
class CompletedNativeTransitionTests(unittest.TestCase):
    def git(self,root,*args):
        return subprocess.check_output(['git','-C',str(root),'-c','core.hooksPath=/dev/null',
            '-c','user.name=Fixture','-c','user.email=fixture@example.invalid','-c','commit.gpgsign=false',*args],
            stderr=subprocess.PIPE).decode().strip()

    def write(self,path,value):
        path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(value))

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve();self.control=self.root/'control';self.control.mkdir()
        self.git(self.control,'init','-b','bugfix/control')
        for module in (operations,stage,mcp):
            target=self.control/'tools/delivery'/Path(module.__file__).name
            target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(module.__file__,target)
        shutil.copyfile(ROOT/'tools/delivery/windmill_runner.py',self.control/'tools/delivery/windmill_runner.py')
        policy=json.loads((ROOT/'tools/delivery/capacity-policy.json').read_text())
        policy['symphony'].update(pool_path=str(self.root/'pool'),max_concurrent_agents=8,
            provider_session_ceiling=8,memory_budget_bytes=12*1024**3)
        policy['symphony'].pop('resource_profiles',None)
        self.write(self.control/'tools/delivery/capacity-policy.json',policy)
        self.output='tests/web/enrichment-resilience.test.mjs'
        target=self.control/self.output;target.parent.mkdir(parents=True);target.write_text('// baseline\n')
        self.git(self.control,'add','.');self.git(self.control,'commit','-qm','SYNTHETIC original control')
        self.base=self.git(self.control,'rev-parse','HEAD')
        self.runtime=self.root/'native';self.workspace=self.runtime/'workspaces/UIF-102'
        self.workspace.parent.mkdir(parents=True)
        self.git(self.root,'clone','--shared',str(self.control),str(self.workspace))
        self.candidate=self.root/'candidate';self.git(self.root,'clone','--shared',str(self.control),str(self.candidate))
        self.git(self.candidate,'checkout','-b','bugfix/contribution')
        for repo in (self.workspace,self.candidate):(repo/self.output).write_text('// SYNTHETIC native output\n')
        self.git(self.candidate,'add','.');self.git(self.candidate,'commit','-qm','SYNTHETIC original output')
        self.head=self.git(self.candidate,'rev-parse','HEAD')
        (self.control/'control-only').write_text('new reviewed control code\n')
        self.git(self.control,'add','.');self.git(self.control,'commit','-qm','SYNTHETIC control adoption')
        self.control_head=self.git(self.control,'rev-parse','HEAD')
        self.policy=policy;self.write(self.runtime/'capacity-policy.json',policy)
        task=dict(issue_id='00000000-0000-4000-8000-000000000102',owner='fixture-owner',purpose='Fixture',
            allowed_paths=[self.output],acceptance=['Exact native bytes'],resources=policy['symphony']['default_resources'],attempt_limit=1)
        self.manifest=dict(version=1,project_id=adapter.PROJECT,label='fixture',branch='bugfix/control',
            base_revision=self.base,tasks={'UIF-102':task})
        self.write(self.runtime/'manifest.json',self.manifest)
        request={'prompt':'Approved fixture','timeout_seconds':5};self.write(self.runtime/'requests/UIF-102.json',request)
        import stokowski
        installed=Path(stokowski.__file__).parent
        self.write(self.runtime/'installation.json',dict(source_revision=adapter.PIN,
            installed_source_sha256={n:adapter.file_sha(installed/n) for n in ('__init__.py','orchestrator.py')}))
        self.write(self.runtime/'provider-proof.json',dict(route='codex-chatgpt',available=True,checked_at=time.time(),session_ceiling=8))
        admission=dict(version=1,owner=task['owner'],issue='UIF-102',issue_id=task['issue_id'],source=str(self.control),
            inputs={str(self.control/'tools/delivery/capacity-policy.json'):adapter.file_sha(self.runtime/'capacity-policy.json')},
            manifest_sha256=adapter.file_sha(self.runtime/'manifest.json'),request_sha256=adapter.file_sha(self.runtime/'requests/UIF-102.json'),
            policy_sha256=adapter.file_sha(self.runtime/'capacity-policy.json'),installation_sha256=adapter.file_sha(self.runtime/'installation.json'))
        self.write(self.runtime/'current-admission.json',admission)
        self.entry=dict(issue='UIF-102',issue_id=task['issue_id'],runtime=str(self.runtime),admission_sha256=adapter.file_sha(self.runtime/'current-admission.json'))
        self.binding=dict(branch=self.manifest['branch'],head=self.base,owner=task['owner'],write_roots=task['allowed_paths'],
            resources=task['resources'],task_sha256=digest(dict(runtime=str(self.runtime),manifest=self.manifest,request=request)))
        self.lease=runtime_lease_ids(self.runtime,self.manifest)['UIF-102'];self.directory=self.runtime/'attempts/UIF-102'
        self.write(self.directory/'intent.json',dict(lease=self.lease,binding=self.binding))
        self.write(self.directory/'dispatch-intent.json',dict(entry_sha256=digest(self.entry),owner=task['owner'],
            expected_lease=self.lease,request_sha256=admission['request_sha256'],manifest_sha256=admission['manifest_sha256']))
        self.receipt=dict(status='succeeded',child_tree_gone=True,accepted_delivery=False,issue='UIF-102',lease=self.lease,
            binding_sha256=digest(self.binding),parent_binding=self.binding,source_head=self.base,final_head=self.base,
            final_branch=self.manifest['branch'],source_identity_changed=False,scope_violations=[],session_id='SYNTHETIC-session',
            turn_completed=True,exit_code=0,output_sha256={self.output:adapter.file_sha(self.workspace/self.output)})
        self.write(self.directory/'receipt.json',self.receipt)
        database=self.root/'pool/state.sqlite';database.parent.mkdir()
        with sqlite3.connect(database) as db:
            db.execute('CREATE TABLE leases(id TEXT,binding TEXT,fingerprint TEXT,status TEXT,outcome TEXT)')
            db.execute('INSERT INTO leases VALUES(?,?,?,?,?)',(self.lease,json.dumps(self.binding),digest(self.binding),'finished','succeeded'))
        c=adapter.CurrentWork.__new__(adapter.CurrentWork);self.current=c
        c.root=self.root;c.runtime=self.root/'coordinator';c.runtime.mkdir();c.read_only=True;c.stopping=False
        c.config=dict(owner=task['owner'],source_head=self.control_head,policy_sha256=admission['policy_sha256'],installation_sha256=admission['installation_sha256'])
        c.owner_custody={'source_root':str(self.control)};c.entries={'UIF-102':self.entry};c.state={'tasks':{'UIF-102':{}},'references':{'UIF-102':self.entry}}
        self.addCleanup(patch.stopall);patch.object(adapter,'SOURCE',self.control).start()

    def test_completed_control_review_and_same_runtime_v1_contribution(self):
        before={p:p.read_bytes() for p in (self.runtime/'current-admission.json',self.runtime/'manifest.json',self.directory/'intent.json',self.directory/'receipt.json')}
        with patch.object(self.current,'guard') as guard:
            self.current.context('UIF-102',review=True);guard.assert_called()
            with self.assertRaisesRegex(AdmissionError,'current_task_source_drift'):self.current.context('UIF-102')
        profile='enrichment-resilience-focused';task=self.manifest['tasks']['UIF-102']
        spec=dict(version=1,issue='UIF-102',issue_id=task['issue_id'],owner=task['owner'],stage='validate',
            head=self.head,base=self.base,branch='bugfix/contribution',profile=profile,outputs=self.receipt['output_sha256'],
            acceptance_sha256=digest(dict(task=task,native_receipt_sha256=adapter.file_sha(self.directory/'receipt.json'),profile=profile)),
            policy_sha256=self.current.config['policy_sha256'],runner_sha256=adapter.file_sha(self.control/'tools/delivery/windmill_runner.py'),
            executor_sha256=adapter.file_sha(operations.__file__))
        # Profile execution/command/dispatcher are129-owned; this test supplies
        # only its agreed whitelist interface to exercise the actual v1 reader.
        with patch.dict(operations.PROFILES,{profile:['/bin/node','--test','--test-concurrency=1',self.output]}),patch.object(self.current,'guard'):
            journal=operations.Journal(self.runtime/'operations');key=journal.prepare(spec)
            selected=dict(operation_key=key,source_head=self.head,native_receipt_sha256=adapter.file_sha(self.directory/'receipt.json'),
                native_output_sha256=self.receipt['output_sha256'],derivation={},derivation_reason=None,candidate_root=str(self.candidate))
            self.write(self.runtime/'validation-bindings.json',dict(version=1,issues={'UIF-102':selected},history=[]))
            runtime,identity=self.current.validation_binding('UIF-102',self.entry)
            self.assertEqual(runtime,self.runtime);self.assertEqual(len(identity),64)
            self.assertEqual(self.current._native_review_branch('UIF-102',self.entry,self.runtime,self.manifest),'bugfix/contribution')
            bound={k:spec[k] for k in ('head','base','outputs')}
            bound['tree']=self.git(self.candidate,'rev-parse',self.head+'^{tree}')
            self.current._native_review_branch('UIF-102',self.entry,self.runtime,self.manifest,bound)
            with self.assertRaisesRegex(AdmissionError,'native_contribution_review_source'):
                self.current._native_review_branch('UIF-102',self.entry,self.runtime,self.manifest,dict(bound,tree='0'*40))
        for p,raw in before.items():self.assertEqual(p.read_bytes(),raw)

    def test_original_sealed_epoch_survives_current_capacity_and_runner_update_without_replay(self):
        self.test_original_native_journal_acceptance_never_uses_engine_or_retained_origin()
        selected=adapter.read_record(self.runtime/'validation-bindings.json')['issues']['UIF-102']
        journal=operations.Journal(self.runtime/'operations')
        old_spec,old_state=journal.read(selected['operation_key'])
        old_policy=self.current.config['policy_sha256']
        old_runner=old_spec['runner_sha256']
        before={p:p.read_bytes() for p in (self.runtime/'current-admission.json',
            self.runtime/'manifest.json',self.runtime/'capacity-policy.json',self.directory/'intent.json',
            self.directory/'dispatch-intent.json',self.directory/'receipt.json',
            self.runtime/'validation-bindings.json',self.runtime/'operations/operations.sqlite')}
        current=copy.deepcopy(self.policy)
        current['symphony'].update(max_concurrent_agents=64,provider_session_ceiling=64,
            memory_budget_bytes=32*1024**3)
        self.write(self.control/'tools/delivery/capacity-policy.json',current)
        runner=self.control/'tools/delivery/windmill_runner.py'
        runner.write_text(runner.read_text()+'\n# SYNTHETIC resource-aware runner adoption\n')
        self.git(self.control,'add','.');self.git(self.control,'commit','-qm','SYNTHETIC capacity64 adoption')
        self.current.config.update(source_head=self.git(self.control,'rev-parse','HEAD'),
            policy_sha256=adapter.file_sha(self.control/'tools/delivery/capacity-policy.json'))
        self.assertNotEqual(self.current.config['policy_sha256'],old_policy)
        self.assertNotEqual(adapter.file_sha(runner),old_runner)
        with patch.object(self.current,'guard'),patch.dict(operations.PROFILES,{
            old_spec['profile']:['/bin/node','--test','--test-concurrency=1',self.output]}):
            self.current.context('UIF-102',review=True,observation=True)
            self.assertEqual(self.current._unit_policy_sha256('UIF-102'),old_policy)
            self.current.validation_binding('UIF-102',self.entry)
            self.assertTrue(self.current._native_v1_retained_runner('UIF-102',old_spec,old_state))
            for change in ({'runner_sha256':'f'*64},{'version':2},{'policy_sha256':'f'*64}):
                with self.subTest(change=change):
                    self.assertFalse(self.current._native_v1_retained_runner('UIF-102',dict(old_spec,**change),old_state))
            for status in ('unknown','running','failed','cancelled'):
                with self.subTest(status=status):
                    self.assertFalse(self.current._native_v1_retained_runner('UIF-102',old_spec,dict(old_state,status=status)))
            with patch.object(self.current,'guard',side_effect=AdmissionError('current_source_drift')):
                with self.assertRaisesRegex(AdmissionError,'current_source_drift'):
                    self.current.validation_binding('UIF-102',self.entry)
            # Reading the original succeeded Journal never submits, finishes or
            # rebinds it; fresh coding still requires today's policy.
            self.assertEqual(journal.read(selected['operation_key']),(old_spec,old_state))
            with self.assertRaisesRegex(AdmissionError,'current_policy_drift'):
                self.current.context('UIF-102')
            with self.assertRaisesRegex(AdmissionError,'current_policy_drift'):
                self.current.prepare_native_validation('UIF-102')
            with patch.object(self.current,'owner_custody',None):
                with self.assertRaisesRegex(AdmissionError,'current_policy_drift'):
                    self.current.context('UIF-102',review=True)
            with patch.object(self.current,'_source_git',return_value=b'forged policy'):
                with self.assertRaisesRegex(AdmissionError,'current_unit_policy_not_reviewed_revision'):
                    self.current._unit_policy_sha256('UIF-102')
            with patch.dict(self.current.entries,{'UIF-102':dict(self.entry,admission_sha256='f'*64)}):
                with self.assertRaisesRegex(AdmissionError,'current_admission_drift'):
                    self.current._native_v1_retained_runner('UIF-102',old_spec,old_state)
        for path,raw in before.items():self.assertEqual(path.read_bytes(),raw)
        # A synthetic transition to unknown must stay held across the policy
        # update. This read never retries its operation or changes that state.
        journal.save(selected['operation_key'],dict(old_state,status='unknown'),'synthetic unknown hold')
        pending=(self.runtime/'operations/operations.sqlite').read_bytes()
        with patch.object(self.current,'guard'),patch.dict(operations.PROFILES,{
            old_spec['profile']:['/bin/node','--test','--test-concurrency=1',self.output]}):
            with self.assertRaisesRegex(AdmissionError,'current_validation_binding'):
                self.current.validation_binding('UIF-102',self.entry)
        self.assertEqual((self.runtime/'operations/operations.sqlite').read_bytes(),pending)

    def test_finite_original_runner_uses_controller_grant_and_explicit_input(self):
        runner=self.control/'tools/delivery/windmill_runner.py'
        original=adapter.file_sha(runner)
        runner.write_text(runner.read_text()+'\n# SYNTHETIC next runner epoch\n')
        self.git(self.control,'add','.')
        self.git(self.control,'commit','-qm','SYNTHETIC next runner')
        self.current.config['source_head']=self.git(self.control,'rev-parse','HEAD')
        admission=adapter.read_record(self.runtime/'current-admission.json')
        # Independent project base does not select the controller's epoch.
        admission['source']=str(self.candidate)
        grant=str(adapter.PROTECTED_OWNER/'owner-policy-synthetic.json')
        admission['inputs'].update({grant:'a'*64,str(runner):original})
        def repin():
            self.write(self.runtime/'current-admission.json',admission)
            self.entry['admission_sha256']=adapter.file_sha(self.runtime/'current-admission.json')
        repin()
        spec=dict(version=1,policy_sha256=admission['policy_sha256'],runner_sha256=original)
        state=dict(status='succeeded')
        # The existing finite-grant qualifier is a separate protected-owner
        # boundary; exercise the reader with its authenticated revision result.
        with patch.object(self.current,'_finite_controller_authority',return_value=(self.base,None,None,None)) as authority:
            before={p:p.read_bytes() for p in self.runtime.rglob('*') if p.is_file()}
            self.assertTrue(self.current._native_v1_retained_runner('UIF-102',spec,state))
            authority.assert_called_once()
            for revision in (self.current.config['source_head'],'f'*40):
                authority.return_value=(revision,None,None,None)
                self.assertFalse(self.current._native_v1_retained_runner('UIF-102',spec,state))
            authority.side_effect=AdmissionError('original_grant_held')
            with self.assertRaisesRegex(AdmissionError,'original_grant_held'):
                self.current._native_v1_retained_runner('UIF-102',spec,state)
            for path,raw in before.items():self.assertEqual(path.read_bytes(),raw)
        admission['inputs'][str(runner)]='f'*64;repin()
        with patch.object(self.current,'_finite_controller_authority',return_value=(self.base,None,None,None)):
            self.assertFalse(self.current._native_v1_retained_runner('UIF-102',spec,state))

    def test_unfinished_forged_or_drifted_native_proof_refuses_control_advance(self):
        for field,value in (('status','running'),('child_tree_gone',False),('lease','foreign'),
            ('parent_binding',{}),('source_head','f'*40),('scope_violations',['foreign']),('turn_completed',False)):
            changed=copy.deepcopy(self.receipt);changed[field]=value;self.write(self.directory/'receipt.json',changed)
            with self.subTest(field=field),self.assertRaises(AdmissionError):
                self.current._check_task_control_source('UIF-102',self.manifest,self.control,review=True)
        self.write(self.directory/'receipt.json',self.receipt)
        with sqlite3.connect(self.root/'pool/state.sqlite') as db:db.execute("UPDATE leases SET status='running'")
        with self.assertRaisesRegex(AdmissionError,'completed_native_lease'):
            self.current._check_task_control_source('UIF-102',self.manifest,self.control,review=True)

    def test_original_native_journal_acceptance_never_uses_engine_or_retained_origin(self):
        import native_harness_runtime as runtime
        import stokowski_unit_review as unit_review
        self.test_completed_control_review_and_same_runtime_v1_contribution()
        selected=adapter.read_record(self.runtime/'validation-bindings.json')['issues']['UIF-102']
        journal=operations.Journal(self.runtime/'operations');spec,state=journal.read(selected['operation_key'])
        receipt=dict(status='succeeded',exit_code=0,child_tree_gone=True,reconcile_required=False,
            job_id=state['logical_job_id'],runner_sha256=spec['runner_sha256'],capacity_policy_sha256=spec['policy_sha256'],
            command_sha256=hashlib.sha256(operations.bridge_arguments(spec)['command'].encode()).hexdigest(),
            observed_at=1.0)
        path=self.runtime/'validation-receipt.json';self.write(path,receipt)
        state.update(status='succeeded',receipt_sha256=digest(receipt),accepted_output_sha256=spec['outputs'],
                     acceptance_sha256=spec['acceptance_sha256'])
        journal.save(selected['operation_key'],state,'synthetic-original-terminal')
        issue=SimpleNamespace(identifier='UIF-102',id=spec['issue_id'])
        handoff=dict(issue_id=issue.id,project_id=self.manifest['project_id'],owner=spec['owner'],
            source=dict(head=spec['head'],base=spec['base'],branch=spec['branch'],target='develop'),
            outputs=[dict(path=p,sha256=h) for p,h in spec['outputs'].items()],operation=dict(
                id=selected['operation_key'],job_id=receipt['job_id'],status='succeeded',
                receipt=dict(path=str(path),sha256=adapter.file_sha(path)),runner_sha256=spec['runner_sha256'],
                policy_sha256=spec['policy_sha256'],command_sha256=receipt['command_sha256']))
        before={p:p.read_bytes() for p in (self.runtime/'manifest.json',self.directory/'receipt.json',path)}
        with patch.object(self.current,'guard'),patch.object(runtime,'engine_acceptance',side_effect=AssertionError('no Engine')):
            accepted=runtime.native_journal_acceptance(self.current,issue,str(self.runtime),handoff)
            self.assertEqual(accepted['origin'],'native-journal-v1')
            self.assertEqual(accepted['operation_id'],selected['operation_key'])
            handoff['operation']['job_id']='foreign'
            with self.assertRaisesRegex(runtime.RuntimeHold,'native_journal_terminal_binding'):
                runtime.native_journal_acceptance(self.current,issue,str(self.runtime),handoff)
            # Deployment shape: CONTROL lives outside private caller workspace
            # roots. Only its existing guarded owner custody qualifies it.
            self.workspace.chmod(0o700);self.candidate.chmod(0o775)
            (self.workspace/self.output).chmod(0o644);(self.candidate/self.output).chmod(0o664)
            with patch.object(unit_review,'SOURCE',self.control):
                unit_review.protected_native_workspaces(self.current,'UIF-102',self.entry,self.runtime,
                    self.manifest,self.control,[self.workspace],os.getuid())
                with self.assertRaises(AdmissionError):
                    unit_review.protected_native_workspaces(self.current,'UIF-102',self.entry,self.runtime,
                        self.manifest,self.control,[self.control],os.getuid())
        for p,raw in before.items():self.assertEqual(p.read_bytes(),raw)

    def test_candidate_branch_output_drift_and_unrelated_profile_refuse(self):
        selected={'candidate_root':str(self.candidate)}
        spec=dict(version=1,profile='enrichment-resilience-focused',head=self.head,base=self.base,
            branch='bugfix/contribution',outputs=self.receipt['output_sha256'])
        self.current._native_contribution('UIF-102',self.runtime,self.manifest,selected,spec)
        for field,value in (('profile','delivery-suite'),('branch','bugfix/control'),('head',self.control_head),('outputs',{})):
            changed=dict(spec,**{field:value})
            with self.subTest(field=field),self.assertRaises(AdmissionError):
                self.current._native_contribution('UIF-102',self.runtime,self.manifest,selected,changed)
        (self.candidate/self.output).write_text('// changed after review\n')
        with self.assertRaisesRegex(AdmissionError,'native_contribution_source'):
            self.current._native_contribution('UIF-102',self.runtime,self.manifest,selected,spec)

    def test_closed_failed_history_continues_same_prepared_selection_without_replay(self):
        profile='enrichment-resilience-focused'
        with patch.dict(operations.PROFILES,{profile:['/bin/node','--test','--test-concurrency=1',self.output]}):
            self.test_completed_control_review_and_same_runtime_v1_contribution()
            bindings=adapter.read_record(self.runtime/'validation-bindings.json')
            selected=bindings['issues']['UIF-102'];journal=operations.Journal(self.runtime/'operations')
            current,current_state=journal.read(selected['operation_key'])
            old=dict(current,executor_sha256='e'*64);oldkey=journal.prepare(old)
            oldspec,oldstate=journal.read(oldkey)
            receipt=dict(status='failed',exit_code=1,mode='read',child_tree_gone=True,reconcile_required=False,
                job_id='offmenu-'+oldkey[:48],runner_sha256=old['runner_sha256'],capacity_policy_sha256=old['policy_sha256'],
                command_sha256=hashlib.sha256(b'ORIGINAL historical command, not current wrapper').hexdigest(),
                request_sha256='a'*64)
            oldstate.update(status='failed',receipt_sha256=digest(receipt),accepted_output_sha256={},
                acceptance_sha256=old['acceptance_sha256'],observation_intent=True,
                diagnosis={'exception_class':'ToolResultIncompleteError'})
            journal.save(oldkey,oldstate,'SYNTHETIC actual closed failure')
            oldselected=dict(selected,operation_key=oldkey)
            bindings['history']=[dict(issue='UIF-102',**oldselected)]
            self.write(self.runtime/'validation-bindings.json',bindings)
            self.write(self.runtime/('validation-receipt-'+oldkey+'.json'),receipt)
            unit=self.current._native_unit_binding(SimpleNamespace(identifier='UIF-102',id=self.entry['issue_id']),
                self.entry,self.runtime,self.manifest)
            previous=dict(version=1,issues={'UIF-102':oldselected},history=[])
            predecessor=digest(dict(unit=unit,selected=oldselected,spec=old,
                bindings_sha256=hashlib.sha256((json.dumps(previous,indent=2)+'\n').encode()).hexdigest()))
            task=self.current.state['tasks']['UIF-102'];task['unit_gate']={'binding':unit,'disposition':'waiting'}
            task['validation']={'identity':predecessor,'status':'failed'}
            self.current.read_only=False;self.current.state_path=self.current.runtime/'current-owner.json'
            original_arguments=operations.bridge_arguments
            def arguments(spec,*args):
                self.assertNotEqual(spec['executor_sha256'],'e'*64,'Do not execute/regenerate historical command')
                return original_arguments(spec,*args)
            with patch.object(operations,'bridge_arguments',side_effect=arguments),patch.object(self.current,'guard'), \
                 patch.object(stage,'tick',new=AsyncMock(return_value={'issues':{'UIF-102':{'status':'prepared'}}})) as tick:
                runtime,identity=self.current.validation_binding('UIF-102',self.entry)
                self.assertNotEqual(identity,predecessor)
                asyncio.run(self.current.continue_validation())
                tick.assert_awaited_once_with(self.runtime)
                self.assertEqual(task['validation']['identity'],identity)
                self.assertEqual(journal.read(selected['operation_key'])[1],current_state)
                self.assertEqual(journal.read(oldkey),(oldspec,oldstate))
                self.assertEqual(adapter.read_record(self.runtime/'validation-bindings.json'),bindings)
                # A cache flag alone cannot rebind: the exact predecessor identity is required.
                task['validation']={'identity':'0'*64,'status':'failed'}
                tick.reset_mock();asyncio.run(self.current.continue_validation());tick.assert_not_awaited()
                self.assertEqual(task['validation']['status'],'held')
                for field,value in (('status','unknown'),('accepted_output_sha256',current['outputs']),('reconcile_required',True)):
                    changed=dict(oldstate,**{field:value});journal.save(oldkey,changed,'SYNTHETIC invalid history')
                    with self.subTest(field=field),self.assertRaises(AdmissionError):
                        self.current.validation_binding('UIF-102',self.entry)
                journal.save(oldkey,oldstate,'SYNTHETIC restore')
                changed=copy.deepcopy(bindings);changed['history'][0]['native_receipt_sha256']='0'*64
                self.write(self.runtime/'validation-bindings.json',changed)
                with self.assertRaisesRegex(AdmissionError,'native_failed_history_selection'):
                    self.current.validation_binding('UIF-102',self.entry)
                self.write(self.runtime/'validation-bindings.json',bindings)
                with self.assertRaisesRegex(AdmissionError,'current_validation_schema'):
                    self.current._closed_failed_native_history('UIF-102',self.runtime,bindings,selected,
                        dict(current,profile='delivery-suite'),unit)
                file=self.runtime/('validation-receipt-'+oldkey+'.json');file.unlink()
                with self.assertRaisesRegex(AdmissionError,'native_failed_history_receipt_missing'):
                    self.current.validation_binding('UIF-102',self.entry)
