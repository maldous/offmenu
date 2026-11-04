"""Synthetic role/proof boundaries; no provider, tracker, or live state."""
import copy
import json
import unittest
from unittest.mock import patch

import stokowski_web_intake as web
from symphony_capacity import digest


class WebRoleIntakeTests(unittest.TestCase):
    def setUp(self):
        self.project='ce60c1ab-a732-4a71-8471-14c9dc393886'
        self.team='53f584e7-70a1-4b1e-b982-b815210e47d4'
        self.issue='00000000-0000-4000-8000-000000000150'
        self.files=['apps/web/src/example.js','tests/web/example.test.mjs']
        self.resources=dict(cpu_millis=1000,memory_bytes=1610612736,io_slots=1,output_bytes=16777216)
        self.producer=dict(kind='agent',source_path='tools/delivery/stokowski_worker.py',source_sha256='a'*64)
        self.role=dict(project_id=self.project,team_id=self.team,allowed_files=self.files,
            test_paths=[self.files[1]],tap_tests=2,resources=self.resources,timeout_seconds=300,
            acceptance=['Independent exact-source validation and review'],rights='source-only-synthetic',producer=self.producer)
        self.policy=dict(version=1,roles={'web-example':self.role})
        self.selection=dict(identifier='UIF-150',issue_id=self.issue,project_id=self.project,assignee_id=None,
            dependencies=[],state='Todo',source_outcome=dict(team_id=self.team,full_issue_contract=False))
        self.source=dict(repository='maldous/offmenu',head='b'*40,tree='c'*40,branch='feature/task-source',
            checkout='/synthetic/private/source',accepted=dict(branch='develop',head='b'*40,tree='c'*40,evidence={'path':'/synthetic/fact','sha256':'d'*64}),
            ref=dict(path='/synthetic/acquisition.json',sha256='e'*64))
        self.plan=dict(schema='offmenu-owner-web-plan/1',issue_id=self.issue,source_head='b'*40,rights='source-only-synthetic',
            scope=self.files,input_paths=[],purpose='Synthetic behavior',behavior='Keep exact source identity.',test_paths=[self.files[1]])
        spec=dict(head='b'*40,branch=self.source['branch'],output='proposal.json',resources=self.resources)
        binding=dict(head='b'*40,branch=self.source['branch'],owner='fixture',write_roots=['proposal.json'],resources=self.resources,task_sha256=digest(spec))
        output=dict(schema='offmenu-qualification-proposal/1',missing_inputs=[],proposal=json.dumps(self.plan))
        authority=dict(schema='offmenu-intake-authority/1',decision='qualification-only',owner='fixture',
            issue='UIF-150',issue_id=self.issue,project_id=self.project,source_head='b'*40,dependencies=[],
            accepted_scope=self.files,acceptance=self.role['acceptance'])
        self.proof=dict(spec=spec,authority=authority,intent=dict(lease='original-qualified-lease',binding=binding),output=output,
            pool=dict(id='original-qualified-lease',binding=binding,fingerprint=digest(binding),status='finished',outcome='succeeded'),
            result=dict(origin='native-qualification',status='succeeded',exit_code=0,child_tree_gone=True,turn_completed=True,
                authority='proposal-only',lease='original-qualified-lease',proposal=output))

    def derive(self, **changes):
        data=dict(policy=self.policy,identifier='UIF-150',selection=self.selection,source=self.source,plan=self.plan,qualification=self.proof)
        data.update(changes)
        return web.derive_contract(**data)

    def test_qualified_product_role_derives_contract_and_profile_without_issue_root_grant(self):
        before=copy.deepcopy((self.policy,self.selection,self.source,self.plan,self.proof))
        result=self.derive()
        self.assertEqual(result['contract']['scope'],self.files)
        self.assertEqual(result['contract']['validation_targets'],[])
        self.assertFalse(result['contract']['source_outcome']['full_issue_contract'])
        self.assertEqual(result['javascript_profile']['output_paths'],self.files)
        self.assertEqual(result['javascript_profile']['tap_tests'],2)
        self.assertEqual(before,(self.policy,self.selection,self.source,self.plan,self.proof))
        # A subsequent distinct, really qualified issue uses the SAME role.
        new_id='00000000-0000-4000-8000-000000000151'
        selection=dict(self.selection,identifier='UIF-151',issue_id=new_id)
        plan=dict(self.plan,issue_id=new_id)
        proof=copy.deepcopy(self.proof);proof['authority'].update(issue='UIF-151',issue_id=new_id)
        proof['output']['proposal']=json.dumps(plan);proof['result']['proposal']=proof['output']
        second=self.derive(identifier='UIF-151',selection=selection,plan=plan,qualification=proof)
        self.assertEqual(second['role_sha256'],result['role_sha256'])
        self.assertEqual(second['javascript_profile']['issue_id'],new_id)

    def test_issue_role_text_or_name_does_not_supply_authority(self):
        for plan in [dict(self.plan,role='web-example'),dict(self.plan,scope=['apps/web/src/foreign.js']),
                     dict(self.plan,test_paths=['tests/web/foreign.test.mjs']),dict(self.plan,argv=['/bin/node','-e','foreign'])]:
            with self.subTest(plan=plan),self.assertRaises(web.WebIntakeHold):self.derive(plan=plan)
        with self.assertRaises(web.WebIntakeHold):self.derive(policy=dict(version=1,roles={}))
        duplicate=copy.deepcopy(self.policy);duplicate['roles']['overlap']=copy.deepcopy(self.role)
        with self.assertRaises(web.WebIntakeHold):self.derive(policy=duplicate)

    def test_original_unknown_cancelled_or_unfinished_proof_is_not_replayed(self):
        for changes in [dict(status='unknown'),dict(status='cancelled'),dict(exit_code=1),dict(child_tree_gone=False),dict(turn_completed=False),dict(lease='new-lease')]:
            proof=copy.deepcopy(self.proof);proof['result'].update(changes)
            with self.subTest(changes=changes),self.assertRaises(web.WebIntakeHold):self.derive(qualification=proof)
        proof=copy.deepcopy(self.proof);proof['pool']['status']='uncertain'
        with self.assertRaises(web.WebIntakeHold):self.derive(qualification=proof)
        proof=copy.deepcopy(self.proof);proof['output']['missing_inputs']=['unqualified input']
        with self.assertRaises(web.WebIntakeHold):self.derive(qualification=proof)
        proof=copy.deepcopy(self.proof)
        proof['output']['proposal']=proof['output']['proposal'].replace('{','{"schema":"untrusted-duplicate",',1)
        with self.assertRaisesRegex(web.WebIntakeHold,'web_duplicate_proposal_key'):self.derive(qualification=proof)

    def test_source_control_repair_and_stale_or_foreign_product_refuse(self):
        for source in [dict(self.source,accepted=None),dict(self.source,head='0'*40),
                       dict(self.source,repository='other/repository'),dict(self.source,ref=None)]:
            with self.subTest(source=source),self.assertRaises(web.WebIntakeHold):self.derive(source=source)
        for selection in [dict(self.selection,state='Done'),dict(self.selection,discovery_only=True),
                          dict(self.selection,project_id='00000000-0000-4000-8000-000000000001')]:
            with self.subTest(selection=selection),self.assertRaises(web.WebIntakeHold):self.derive(selection=selection)

    def test_followup_uses_same_protected_project_producer_scope_and_criteria(self):
        candidate=dict(scope=[self.files[0]],rights='source-only-synthetic',acceptance=self.role['acceptance'],warrant='Actual distinct source finding')
        selected=web.constrain_followup(self.policy,self.project,self.team,candidate,self.producer)
        self.assertEqual(selected['role_sha256'],self.derive()['role_sha256'])
        for change in [dict(scope=['apps/web/src/foreign.js']),dict(rights='network'),dict(acceptance=[]),dict(warrant='')]:
            with self.subTest(change=change),self.assertRaises(web.WebIntakeHold):
                web.constrain_followup(self.policy,self.project,self.team,dict(candidate,**change),self.producer)
        with self.assertRaises(web.WebIntakeHold):
            web.constrain_followup(self.policy,self.project,self.team,candidate,dict(self.producer,source_sha256='0'*64))

    def test_existing_refill_excludes_retained_unknown_and_selects_independent_child(self):
        import stokowski_refill as refill
        from pathlib import Path
        import time
        policy=json.loads(Path(refill.__file__).with_name('capacity-policy.json').read_bytes())
        provider=dict(route='codex-chatgpt',available=True,checked_at=time.time(),session_ceiling=64)
        host=dict(cpu_millis=64000,available_memory_bytes=10**12,available_disk_bytes=10**12)
        task=dict(allowed_paths=self.files,resources=self.resources)
        other=dict(allowed_paths=['apps/web/src/independent.js'],resources=self.resources)
        manifest=dict(tasks={'UIF-150':task,'UIF-151':other})
        rows=[dict(id='original-unknown-lease',status='uncertain',binding=dict(write_roots=self.files,resources=self.resources))]
        with patch.object(refill,'observed_host_accounting',return_value=True):
            result=refill.ready_refill(manifest,provider,rows,host,policy,retained={'UIF-150'})
        self.assertEqual(result['issue'],'UIF-151');self.assertFalse(result['dispatch']);self.assertTrue(result['provisional'])
        self.assertEqual(rows[0]['status'],'uncertain')

    def test_actual_new_work_callsite_constrains_signal_after_parent_proofs(self):
        """Actual signal/refs/callsite, synthetic accepted-parent proof boundaries.

        Composed owner qualification and publisher effects belong to their
        separate integration checks; these mocks do not claim that acceptance.
        """
        import hashlib
        from pathlib import Path
        import tempfile
        from types import SimpleNamespace
        from unittest.mock import Mock
        import native_harness_runtime as runtime
        import stokowski_adapter as adapter
        import stokowski_prepare as prepare
        root=Path(tempfile.mkdtemp(prefix='web-role-callsite-')).resolve()
        self.addCleanup(__import__('shutil').rmtree,root)
        identifier='UIF-150';directory=root/'attempts'/identifier;directory.mkdir(parents=True)
        def record(path,value):
            path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(value))
            return dict(path=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        source=Path(web.__file__).resolve().parents[2]
        producer=dict(kind='agent',source_path='tools/delivery/stokowski_worker.py',
            source_sha256=adapter.file_sha(source/'tools/delivery/stokowski_worker.py'))
        role=copy.deepcopy(self.role);role['producer']=producer
        owner_policy=dict(web_intake=dict(version=1,roles={'web-example':role}))
        candidate=dict(title='Distinct observed JS gap',behavior='Repair only the identified source behavior',scope=[self.files[0]],
            rights='source-only-synthetic',acceptance=role['acceptance'],warrant='Observed directly affected behavior')
        final=record(directory/'final-message.txt',dict(schema='offmenu-agent-final/1',summary='Completed parent',new_work=candidate))
        manifest={'tasks':{identifier:{}}};request={'prompt':'Original approved task'}
        record(root/'manifest.json',manifest);record(root/'requests'/('UIF-150.json'),request)
        signal=record(directory/'new-work-signal.json',dict(schema='offmenu-worker-new-work/1',issue=identifier,
            project_id=self.project,lease='original-lease',binding_sha256='1'*64,task_source_head='b'*40,
            request_sha256=digest(request),manifest_sha256=adapter.file_sha(root/'manifest.json'),worker=producer,
            final_message=final,candidate=candidate))
        author=record(directory/'receipt.json',dict(new_work_signal=signal,lease='original-lease',binding_sha256='1'*64,
            source_head='b'*40,performance_observation=dict(provenance=dict(worker_sha256=producer['source_sha256']))))
        handoff=dict(origin=dict(kind='native-coding-v1',evidence=author),source={'head':'c'*40},operation={'id':'4'*64})
        import sqlite3
        (root/'operations').mkdir()
        with sqlite3.connect(root/'operations/operations.sqlite') as db:
            db.execute('CREATE TABLE operations(key TEXT,spec TEXT)')
            db.execute('INSERT INTO operations VALUES(?,?)',('4'*64,json.dumps({'profile':'delivery-javascript-focused'})))
        packet=dict(handoff=handoff,policy={},linear=dict(projects=[dict(id=self.project,team_id=self.team)],changes=[]))
        packet_ref=record(root/'parent-packet.json',packet)
        bound=dict(issue_id=self.issue,project_id=self.project,owner='fixture',packet_sha256=runtime.fingerprint(packet),
            operation_id='2'*64,phase='integration',unit_sha256='3'*64)
        primary=dict(binding=bound,packet=packet_ref,context={'native_runtime':str(root)})
        record(root/'review.json',{})
        task=dict(native_harness=dict(projection=dict(effect=dict(operation_id=bound['operation_id'],status='verified',child_tree_gone=True))))
        current=SimpleNamespace(state={'tasks':{identifier:task}},config=dict(source_sha256={
            producer['source_path']:producer['source_sha256'],'tools/delivery/stokowski_web_intake.py':adapter.file_sha(Path(web.__file__))},
            owner_intake_policy={'path':'/synthetic/policy','sha256':'f'*64}),
            private=lambda p:Path(p),context=lambda *a,**k:(root,manifest,None),_completed_native_evidence=Mock(),
            unit_review_path=lambda _:root/'review.json',_check_unit_review=lambda _:{'same':'unit'},
            gate_binding=lambda *a,**k:{'same':'unit'},postcoding_contract=Mock(return_value=({}, {}, {'javascript_profile':{}})))
        with patch.object(adapter,'SOURCE',source),patch.object(runtime,'validate_handoff',return_value=handoff),\
             patch.object(runtime,'review_coverage'),patch.object(runtime,'native_journal_acceptance') as journal,\
             patch.object(prepare,'owner_intake_policy',return_value=owner_policy):
            result=runtime._new_work_inputs(current,identifier,primary)
            self.assertEqual(result['proposal']['scope'],candidate['scope'])
            self.assertNotIn('role',result['proposal'])
            current._completed_native_evidence.assert_called_once();journal.assert_called_once()
            self.assertNotIn('native_new_work',task)
            role['allowed_files']=['tests/web/example.test.mjs']
            with self.assertRaisesRegex(runtime.RuntimeHold,'web_followup_unique_role'):
                runtime._new_work_inputs(current,identifier,primary)
            with sqlite3.connect(root/'operations/operations.sqlite') as db:
                db.execute('UPDATE operations SET spec=?',(json.dumps({'profile':'enrichment-resilience-focused'}),))
            current.postcoding_contract.reset_mock()
            self.assertIsNotNone(runtime._new_work_inputs(current,identifier,primary))
            current.postcoding_contract.assert_not_called()
            task['native_harness']['projection']['effect']['status']='unknown'
            with self.assertRaisesRegex(runtime.RuntimeHold,'new_work_parent_not_accepted'):
                runtime._new_work_inputs(current,identifier,primary)
            current.postcoding_contract.assert_not_called()

    def test_actual_postcoding_accessor_rechecks_role_profile_and_git_source(self):
        """Real adapter/ops/Git; prepare reader is the explicit composition seam."""
        from pathlib import Path
        import subprocess
        import tempfile
        from unittest.mock import Mock
        import stokowski_adapter as adapter
        import stokowski_prepare as prepare
        with tempfile.TemporaryDirectory(prefix='web-role-source-') as directory:
            root=Path(directory).resolve()
            def git(*args):
                return subprocess.check_output(['git','-C',str(root),'-c','user.name=Fixture',
                    '-c','user.email=fixture@example.invalid','-c','commit.gpgsign=false',*args],stderr=subprocess.PIPE).decode().strip()
            git('init','-b',self.source['branch'])
            for name in self.files:
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('// synthetic selected source\n')
            git('add','.');git('commit','-qm','Synthetic accepted source')
            head=git('rev-parse','HEAD');tree=git('rev-parse','HEAD^{tree}')
            self.source.update(head=head,tree=tree,checkout=str(root))
            self.source['accepted'].update(head=head,tree=tree)
            self.plan['source_head']=head;self.proof['spec']['head']=head;self.proof['authority']['source_head']=head
            binding=self.proof['intent']['binding'];binding.update(head=head,task_sha256=digest(self.proof['spec']))
            self.proof['pool']['fingerprint']=digest(binding)
            self.proof['output']['proposal']=json.dumps(self.plan)
            derived=self.derive();contract=derived['contract'];value=derived['javascript_profile']
            native_root=root/'runtime';native_root.mkdir()
            admission_path=native_root/'current-admission.json'
            admission_path.write_text(json.dumps({'synthetic':'original coding admission'}))
            qualification_refs={}
            for key in ('spec','authority','intent','result','output'):
                proof_path=native_root/(key+'.json');proof_path.write_text(json.dumps(self.proof[key]))
                qualification_refs[key]=dict(path=str(proof_path),sha256=adapter.file_sha(proof_path))
            details=dict(derived,qualification_refs=qualification_refs,
                admission=dict(path=str(admission_path),sha256=adapter.file_sha(admission_path)))
            current=adapter.CurrentWork.__new__(adapter.CurrentWork)
            current.root=root
            control=Path(web.__file__).resolve().parents[2]
            current.config=dict(owner='fixture',source_sha256={'tools/delivery/stokowski_web_intake.py':adapter.file_sha(Path(web.__file__))})
            current.guard=Mock()
            manifest=dict(base_revision=head,branch=self.source['branch'],project_id=self.project,
                tasks={'UIF-150':dict(issue_id=self.issue,owner='fixture',allowed_paths=contract['scope'],
                    acceptance=contract['acceptance'],resources=contract['resources'])})
            current.context=Mock(return_value=(native_root,manifest,None))
            policy=dict(contracts={},web_intake=self.policy)
            with patch.object(adapter,'SOURCE',control),patch.object(prepare,'owner_intake_policy',return_value=policy),\
                 patch.object(prepare,'owner_policy_contract',return_value=contract),\
                 patch.object(prepare,'owner_policy_coding_class',return_value=None),\
                 patch.object(prepare,'owner_policy_task_source',return_value=self.source),\
                 patch.object(prepare,'owner_policy_web_intake',create=True,return_value=details) as accessor:
                selected=current.postcoding_contract('UIF-150')[2]
                self.assertEqual(selected['javascript_profile'],value)
                self.assertEqual(selected['validation_targets'],self.role['test_paths'])
                accessor.assert_called_once_with(current.config,'UIF-150',require_admission=True)
                original_admission=details['admission']
                details['admission']=None
                with self.assertRaisesRegex(adapter.AdmissionError,'postcoding_web_intake_reader_binding'):
                    current.postcoding_contract('UIF-150')
                details['admission']=dict(original_admission,sha256='0'*64)
                with self.assertRaisesRegex(adapter.AdmissionError,'postcoding_web_intake_admission'):
                    current.postcoding_contract('UIF-150')
                details['admission']=original_admission
                original_refs=details['qualification_refs']
                details['qualification_refs']=dict(original_refs,pool={'path':'/future/pool.json','sha256':'0'*64})
                with self.assertRaisesRegex(adapter.AdmissionError,'postcoding_web_intake_reader_binding'):
                    current.postcoding_contract('UIF-150')
                details['qualification_refs']=copy.deepcopy(original_refs)
                details['qualification_refs']['output']['sha256']='0'*64
                with self.assertRaisesRegex(adapter.AdmissionError,'postcoding_web_intake_provenance'):
                    current.postcoding_contract('UIF-150')
                details['qualification_refs']=original_refs
                output_path=Path(original_refs['output']['path']);original_output=output_path.read_bytes()
                output_path.unlink()
                with self.assertRaisesRegex(adapter.AdmissionError,'postcoding_web_intake_provenance'):
                    current.postcoding_contract('UIF-150')
                output_path.write_bytes(original_output)
                self.source['accepted']=None
                with self.assertRaisesRegex(adapter.AdmissionError,'postcoding_web_intake_association'):
                    current.postcoding_contract('UIF-150')
                self.source['accepted']=dict(branch='develop',head=head,tree=tree,evidence={})
                (root/self.role['test_paths'][0]).unlink()
                with self.assertRaisesRegex(adapter.AdmissionError,'postcoding_web_intake_association'):
                    current.postcoding_contract('UIF-150')


class NestedQualificationLifecycleTests(unittest.TestCase):
    def setUp(self):
        import os,sys,hashlib,importlib.util
        from pathlib import Path
        from test_stokowski_qualification_admission import QualificationAdmissionTests
        import stokowski_prepare as prepare
        self.f=QualificationAdmissionTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        pair=os.environ.get('OFFMENU_PREPARE_SOURCE_PAIR')
        if pair:
            source=Path(pair);pin=os.environ.get('OFFMENU_PREPARE_SOURCE_PAIR_SHA256')
            self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),pin,'Exact actual126 source pairing required')
            spec=importlib.util.spec_from_file_location('actual159_prepare_pair',source)
            prepare=importlib.util.module_from_spec(spec);spec.loader.exec_module(prepare)
        self.assertTrue(callable(getattr(prepare,'owner_policy_qualification_record',None)),
            'Compose126actual resolver or provide its exact source pair; no stub/skip')
        self.prepare=prepare
        self.addCleanup(patch.stopall)
        patch.dict(sys.modules,{'stokowski_prepare':prepare}).start()
        f=self.f
        self.policy=dict(contracts={},coordinator_runtime=str(f.runtime),web_intake={'version':1,'roles':{}})
        self.policy_ref=dict(path=str(f.root/'protected-owner-policy.json'),sha256='a'*64)
        f.current.config['owner_intake_policy']=self.policy_ref
        patch.object(prepare,'owner_intake_policy',return_value=self.policy).start()  # Synthetic sealed-file boundary only.
        self.original=dict(issue_id=f.issue.id,selection={'discovery_only':True},owner_policy={'sha256':'b'*64},
            qualification_result={'status':'succeeded','missing_inputs':['Prior discovery']},reference='retained-discovery')
        self.original_before=copy.deepcopy(self.original)
        self.key=digest(dict(policy=self.policy_ref,web_intake=self.policy['web_intake']))
        f.reference='owner-policy:'+self.policy_ref['sha256']+':'+f.issue.identifier+':web:'+self.key
        f.record.update(reference=f.reference,owner_policy=self.policy_ref)
        self.original['web_qualifications']={self.key:f.record}
        f.current.state['intake'][f.issue.identifier]=self.original
        f.current.save()

    def reserve(self):
        import os
        from types import SimpleNamespace
        from unittest.mock import Mock
        import stokowski_adapter as adapter
        import symphony_capacity as capacity
        f=self.f;pid=os.getpid()+100000
        self.child=SimpleNamespace(pid=pid,poll=lambda:0,wait=Mock(return_value=0))
        with patch.object(adapter.subprocess,'Popen',return_value=self.child),patch.object(capacity,'host_snapshot',return_value=f.host):
            with self.assertRaisesRegex(capacity.AdmissionError,'qualification_proposal_pending'):
                f.boundary(f.record,{'resources':f.resources},f.authority)
        return pid

    def run_child(self, pid, *, uncertain=False):
        import os
        from pathlib import Path
        from contextlib import nullcontext
        import stokowski_adapter as adapter
        import stokowski_worker as worker
        import symphony_capacity as capacity
        from symphony_workspace import checkpoint
        f=self.f;directory=adapter.qualification_directory(f.workspace);parent_pid=os.getpid()
        def supervise(command,prompt,workspace,environment,out,*args):
            checkpoint(directory/'attempts/qualification/final-message.txt',dict(schema='offmenu-qualification-proposal/1',proposal='{}',missing_inputs=[]))
            return dict(status='uncertain' if uncertain else 'succeeded',child_tree_gone=not uncertain,exit_code=0,turn_completed=True)
        with patch.object(adapter,'CurrentWork',return_value=f.current),\
             patch.object(adapter.os,'getpid',return_value=pid),patch.object(adapter.os,'getppid',return_value=parent_pid),\
             patch.object(adapter.os,'sched_getaffinity',return_value=set(range(4))),patch.object(adapter.os,'sched_setaffinity'),\
             patch('symphony_codex.isolated_codex_environment',side_effect=lambda *a:nullcontext({})),\
             patch.object(worker,'codex_command',return_value=['synthetic-read-only']),\
             patch.object(worker,'supervise',side_effect=supervise) as model,\
             patch.object(capacity.Pool,'admit',side_effect=AssertionError('Reserved child cannot re-admit')):
            result=adapter.qualification_child(f.runtime,f.reference)
        return result,model.call_count

    def assert_original_preserved(self):
        self.assertEqual({k:v for k,v in self.original.items() if k!='web_qualifications'},self.original_before)

    def test_actual_nested_resolver_initial_fresh_pid_wait_and_terminal_drain(self):
        import asyncio
        import stokowski_adapter as adapter
        from pathlib import Path
        f=self.f;pid=self.reserve()
        # The PID is already atomically on disk; the child's captured state is
        # intentionally earlier. Only a freshly read nested record can proceed.
        del f.record['qualification_intent']['pid']
        actual=self.prepare.owner_policy_qualification_record
        with patch.object(self.prepare,'owner_policy_qualification_record',wraps=actual) as resolver,\
             patch.object(adapter.time,'sleep'):
            result,calls=self.run_child(pid)
        self.assertEqual(result['status'],'succeeded');self.assertEqual(calls,1)
        self.assertGreaterEqual(resolver.call_count,2)
        self.assertIs(resolver.call_args_list[0].kwargs['state'],f.current.state)
        self.assertIsNot(resolver.call_args_list[1].kwargs['state'],f.current.state)
        self.assertNotIn('pid',f.record['qualification_intent'])
        # Owner refresh supplies its already-persisted PID, never fabricates one.
        fresh=adapter.read_record(f.current.state_path)
        f.record['qualification_intent']=fresh['intake'][f.issue.identifier]['web_qualifications'][self.key]['qualification_intent']
        f.current.stopping=True
        asyncio.run(f.current._drain_qualification_children())
        self.assertFalse(f.current._qualification_children)
        self.assertEqual(f.record['qualification_result']['record']['lease'],result['lease'])
        self.assert_original_preserved()

    def test_stale_and_ambiguous_actual_resolver_fail_before_model(self):
        import stokowski_adapter as adapter
        f=self.f;pid=self.reserve()
        original=f.record['owner_policy'];f.record['owner_policy']={'sha256':'stale'}
        with self.assertRaisesRegex(adapter.AdmissionError,'owner_policy_qualification_identity'):self.run_child(pid)
        f.record['owner_policy']=original
        self.original['web_qualifications']['duplicate']=copy.deepcopy(f.record)
        with self.assertRaisesRegex(adapter.AdmissionError,'owner_policy_qualification_identity'):self.run_child(pid)
        self.assert_original_preserved()

    def test_unknown_nested_result_retains_handle_and_denies_second_child(self):
        import asyncio
        import stokowski_adapter as adapter
        f=self.f;pid=self.reserve();result,calls=self.run_child(pid,uncertain=True)
        self.assertEqual(result['status'],'uncertain');self.assertEqual(calls,1)
        with self.assertRaises((adapter.AdmissionError,FileExistsError)):self.run_child(pid)
        f.current.stopping=True;asyncio.run(f.current._drain_qualification_children())
        self.assertTrue(f.current._qualification_children)
        self.assert_original_preserved()

    def test_ordinary_reference_keeps_original_lookup_and_never_calls_resolver(self):
        f=self.f
        f.reference='owner/ordinary-fixture';f.record['reference']=f.reference
        f.current.state['intake'][f.issue.identifier]=f.record;f.current.save()
        pid=self.reserve()
        actual=self.prepare.owner_policy_qualification_record
        with patch.object(self.prepare,'owner_policy_qualification_record',wraps=actual) as resolver:
            result,calls=self.run_child(pid)
        self.assertEqual(result['status'],'succeeded');self.assertEqual(calls,1);resolver.assert_not_called()

    def test_pid_wait_rejects_fresh_stale_generation_instead_of_captured_state(self):
        import stokowski_adapter as adapter
        from symphony_workspace import checkpoint
        f=self.f;pid=self.reserve()
        del f.record['qualification_intent']['pid']
        fresh=adapter.read_record(f.current.state_path)
        fresh['intake'][f.issue.identifier]['web_qualifications'][self.key]['owner_policy']={'sha256':'stale'}
        checkpoint(f.current.state_path,fresh)
        with patch.object(adapter.time,'sleep'):
            with self.assertRaisesRegex(adapter.AdmissionError,'owner_policy_qualification_identity'):self.run_child(pid)
        self.assert_original_preserved()

    def test_uncoded_candidate_uses_actual_resolver_and_actual_preflight_for_current_generation(self):
        import asyncio
        import stokowski_adapter as adapter
        from types import MethodType,SimpleNamespace
        from unittest.mock import Mock,AsyncMock
        f=self.f;c=f.current
        c.route=adapter.project_route(adapter.PROJECT);c.admitted_route=lambda value:c.route
        c.refresh=Mock();c._intake_ref=lambda route:None
        c.entries={f.issue.identifier:{'issue_id':f.issue.id}}
        c.state['tasks'][f.issue.identifier]={}
        c.context=Mock(return_value=(f.runtime,{'project_id':adapter.PROJECT,'tasks':{f.issue.identifier:{}}},None))
        c.defer=Mock();issue=SimpleNamespace(identifier=f.issue.identifier,id=f.issue.id,state='Todo')
        client=SimpleNamespace(_graphql=AsyncMock(return_value={'issue':dict(id=issue.id,identifier=issue.identifier,
            project={'id':adapter.PROJECT},state={'name':'Todo'})}))
        actual=self.prepare.owner_policy_qualification_record
        preflight=self.prepare.owner_policy_delivery_preflight
        with patch.object(self.prepare,'owner_policy_qualification_record',wraps=actual) as resolver,\
             patch.object(self.prepare,'owner_policy_contract',return_value={}) as contract,\
             patch.object(self.prepare,'owner_policy_delivery_preflight',wraps=preflight) as tail:
            # Actual141preflight refuses the fixture's unpinned operations module;
            # this is proof of the real preflight call, never mocked admission.
            self.assertEqual(asyncio.run(adapter.CurrentWork.candidates(c,client,[issue])),[])
            resolver.assert_called_once();contract.assert_called_once();tail.assert_called_once()
            c.context.assert_not_called()
            self.assertIn('source',c.defer.call_args.args[1])
            for mode in ('stale','ambiguous','missing-current'):
                saved=copy.deepcopy(self.original['web_qualifications'])
                if mode=='stale':self.original['web_qualifications'][self.key]['owner_policy']={'sha256':'stale'}
                elif mode=='ambiguous':self.original['web_qualifications']['duplicate']=copy.deepcopy(f.record)
                else:self.original['web_qualifications']={'old-generation':copy.deepcopy(f.record)}
                contract.reset_mock();tail.reset_mock()
                with self.subTest(mode=mode):
                    self.assertEqual(asyncio.run(adapter.CurrentWork.candidates(c,client,[issue])),[])
                    contract.assert_not_called();tail.assert_not_called()
                    self.assertEqual(c.defer.call_args.args[1],'AdmissionError: owner_policy_qualification_identity')
                self.original['web_qualifications']=saved
        self.assert_original_preserved()


if __name__ == '__main__':
    unittest.main()
