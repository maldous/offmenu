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

    def test_actual_uif150_scope_order_canonicalizes_without_rewriting_bound_evidence(self):
        # Exact unique scope/input/test path lists retained from the actual
        # UIF-150 proposal. Authority/Pool/source are explicit synthetic seams;
        # this exercises derivation, not admission or replay of that attempt.
        scope=['apps/web/src/model.js','apps/web/src/recipe-review.js',
            'tests/web/core.test.mjs','tests/web/collection.test.mjs']
        inputs=['apps/web/server/state.mjs','apps/web/src/record-policy.js']
        tests=['tests/web/collection.test.mjs','tests/web/core.test.mjs']
        self.role.update(allowed_files=sorted(scope+inputs),test_paths=tests,tap_tests=23)
        self.plan.update(scope=scope,input_paths=inputs,test_paths=tests)
        self.proof['authority']['accepted_scope']=self.role['allowed_files']
        self.proof['output']['proposal']=json.dumps(self.plan,separators=(',',':'))
        self.proof['result']['proposal']=self.proof['output']
        before=copy.deepcopy((self.policy,self.selection,self.source,self.plan,self.proof))
        original=self.proof['output']['proposal']
        result=self.derive()
        self.assertEqual(result['contract']['scope'],sorted(scope))
        self.assertEqual(result['contract']['input_paths'],inputs)
        self.assertEqual(result['javascript_profile']['scope'],sorted(scope))
        self.assertEqual(result['javascript_profile']['output_paths'],sorted(scope))
        self.assertEqual(result['javascript_profile']['test_paths'],tests)
        self.assertEqual(result['qualification_sha256'],digest(self.proof))
        self.assertEqual(self.proof['output']['proposal'],original)
        self.assertEqual(before,(self.policy,self.selection,self.source,self.plan,self.proof))
        # Unordered UNIQUE proposal inputs/tests have the same meaning, while
        # the protected role table continues to demand canonical path order.
        plan=dict(self.plan,input_paths=list(reversed(inputs)),test_paths=list(reversed(tests)))
        proof=copy.deepcopy(self.proof);proof['output']['proposal']=json.dumps(plan)
        reordered=self.derive(plan=plan,qualification=proof)
        self.assertEqual(reordered['javascript_profile'],result['javascript_profile'])
        self.assertEqual(reordered['contract'],result['contract'])
        self.assertNotEqual(reordered['qualification_sha256'],result['qualification_sha256'])
        policy=copy.deepcopy(self.policy);policy['roles']['web-example']['allowed_files']=scope+inputs
        with self.assertRaisesRegex(web.WebIntakeHold,'web_paths'):self.derive(policy=policy)
        for key,value in [('scope',[scope[0],scope[0],*scope[2:]]),('scope',[scope[0],None]),
                ('scope',[True]),('scope','apps/web/src/model.js'),
                ('scope',[*scope[:3],'apps/web/src/foreign.js']),
                ('scope',['apps/web/src/../foreign.js']),('input_paths',inputs+[inputs[0]]),
                ('test_paths',tests+[tests[0]])]:
            plan=dict(self.plan,**{key:value});proof=copy.deepcopy(self.proof)
            proof['output']['proposal']=json.dumps(plan)
            with self.subTest(key=key,value=value),self.assertRaises(web.WebIntakeHold):
                self.derive(plan=plan,qualification=proof)
        proof=copy.deepcopy(self.proof);proof['pool']['fingerprint']='0'*64
        with self.assertRaisesRegex(web.WebIntakeHold,'web_qualification_binding'):self.derive(qualification=proof)
        proof=copy.deepcopy(self.proof)
        proof['output']['proposal']=json.dumps(dict(self.plan,scope=sorted(scope)))
        with self.assertRaisesRegex(web.WebIntakeHold,'web_qualification_binding'):self.derive(qualification=proof)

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

    def test_reviewed_controller_origin_reopens_original_proof_under_current_grant(self):
        import asyncio
        import hashlib
        import sqlite3
        import tempfile
        import time
        from pathlib import Path
        from types import SimpleNamespace
        from unittest.mock import Mock
        import stokowski_prepare as prepare
        import stokowski_adapter as adapter
        import stokowski_operations as operations
        real_protected_owner_bytes=adapter.protected_owner_bytes
        with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryDirectory() as protected_directory:
            root=Path(directory).resolve();runtime=root/'owner';runtime.mkdir()
            product=root/'product';product.mkdir()
            def product_git(*args):
                return __import__('subprocess').check_output(['git','-C',str(product),'-c','user.name=Fixture',
                    '-c','user.email=fixture@example.invalid','-c','commit.gpgsign=false',*args],stderr=__import__('subprocess').PIPE).decode().strip()
            product_git('init','-b',self.source['branch'])
            for name in self.files:
                path=product/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('// synthetic accepted source\n')
            product_git('add','.');product_git('commit','-qm','Synthetic immutable source')
            head=product_git('rev-parse','HEAD');tree=product_git('rev-parse','HEAD^{tree}')
            self.source.update(head=head,tree=tree,checkout=str(product));self.source['accepted'].update(head=head,tree=tree)
            self.plan['source_head']=head
            config=dict(owner='fixture',source_head='d'*40,runtime_root=str(root),source_sha256={
                'tools/delivery/stokowski_web_intake.py':adapter.file_sha(Path(web.__file__)),
                'tools/delivery/stokowski_worker.py':'a'*64,
                'tools/delivery/stokowski_operations.py':adapter.file_sha(Path(operations.__file__))})
            ceiling=dict(cpu_millis=1000,memory_bytes=1610612736,io_slots=1,output_bytes=536870912)
            old=dict(schema='offmenu-owner-policy-intake/1',owner='fixture',source_head='d'*40,
                source_branch='feature/original-control',coordinator_runtime=str(runtime),expires_at=time.time()+300,
                installation={},contracts={},resource_ceiling=ceiling,web_intake=self.policy,project_source={},
                provider_requirements=dict(requested_model=adapter.MODEL,requested_effort='medium',route='codex-chatgpt',
                    session_ceiling=8,max_age_seconds=300,checked_at_max_future_skew_seconds=5),
                workclass=dict(assignee_id='00000000-0000-4000-8000-000000000901',project_ids=[self.project],
                    allowed_files=sorted(prepare.OWNER_CODE_FILES),max_files=4,resources=self.resources,timeout_seconds=60,
                    acceptance=prepare.OWNER_CODE_ACCEPTANCE,selection_label='',discovery=dict(states=['Todo'],
                        assignee_ids=[],allow_unassigned=True,read_files=['docs/development/project-aware-intake.md'])))
            def write(path,value):
                path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(prepare._publication_bytes(value))
                return dict(path=str(path),sha256=adapter.file_sha(path))
            self.source['ref']=write(root/'acquisition.json',{'synthetic':'immutable acquisition'})
            old_ref=write(Path(protected_directory)/'old-policy.json',old);config['owner_intake_policy']=old_ref
            selection=dict(self.selection,title='Synthetic unit',description='',web_intake_sha256=digest(self.policy),
                source_outcome=dict(full_issue_contract=False,team_id=self.team,done_state_id=None,
                    description_sha256=hashlib.sha256(b'').hexdigest()))
            real_git=prepare.subprocess.check_output
            def git(arguments,**kwargs):
                if 'merge-base' in arguments:return b''  # Explicit reviewed-ancestry seam only.
                return real_git(arguments,**kwargs)
            with patch.object(adapter,'protected_owner_bytes',side_effect=lambda p:Path(p).read_bytes()), \
                 patch.object(prepare,'owner_policy_task_source',return_value=self.source), \
                 patch.object(prepare.subprocess,'check_output',side_effect=git):
                spec,authority=prepare.owner_qualification_spec(config,old,selection)
                key=prepare._owner_web_key(config,old);reference='owner-policy:'+old_ref['sha256']+':UIF-150:web:'+key
                lease='qualification-'+digest(dict(runtime=str(runtime),reference=reference))[:48]
                binding=dict(branch=spec['branch'],head=spec['head'],owner='fixture',write_roots=[spec['output']],
                    resources=spec['resources'],task_sha256=digest(spec))
                output=dict(schema='offmenu-qualification-proposal/1',missing_inputs=[],proposal=json.dumps(self.plan))
                workspace=Path(spec['workspace']);qdir=prepare.qualification_directory(workspace)
                spec_ref=write(Path(authority['qualification']['path']),spec)
                write(Path(spec_ref['path']).parent/'qualification-authority.json',authority)
                write(workspace/spec['output'],output)
                write(qdir/'intent.json',dict(lease=lease,binding=binding))
                write(qdir/'result.json',dict(self.proof['result'],lease=lease,proposal=output,
                    requested_model=adapter.MODEL,requested_effort='medium',provider_route='codex-chatgpt',
                    output_sha256=adapter.file_sha(workspace/spec['output'])))
                record=dict(issue_id=self.issue,reference=reference,owner_policy=old_ref,selection=selection,
                    authority=authority,qualification_intent=dict(spec=spec_ref))
                state=dict(intake={'UIF-150':dict(web_qualifications={key:record})})
                write(runtime/'current-owner.json',state)
                pool=root/'pool';pool.mkdir();write(runtime/'capacity-policy.json',{'symphony':{'pool_path':str(pool)}})
                database=pool/'state.sqlite'
                with sqlite3.connect(database) as db:
                    db.execute('CREATE TABLE leases(id TEXT,binding TEXT,fingerprint TEXT,status TEXT,outcome TEXT)')
                    db.execute('INSERT INTO leases VALUES(?,?,?,?,?)',(lease,json.dumps(binding),digest(binding),'finished','succeeded'))
                before={str(p):p.read_bytes() for p in root.rglob('*.json')}
                current=copy.deepcopy(old);current['source_head']='e'*40
                other=next(p for p in prepare.PROJECT_ROUTES if p!=self.project)
                current['workclass']['project_ids'].append(other)
                current['web_intake']['roles']['unrelated']=dict(copy.deepcopy(self.role),project_id=other)
                now=dict(config,source_head='e'*40,owner_intake_policy=write(root/'current-policy.json',current))
                details=prepare.owner_policy_web_intake(now,'UIF-150')
                self.assertEqual(details['contract']['scope'],self.files)
                self.assertEqual(details['qualification_refs']['spec'],spec_ref)
                self.assertEqual(details['qualification_refs']['origin_policy'],old_ref)
                self.assertEqual(prepare.owner_policy_qualification_record(now,reference),record)
                self.assertEqual(prepare.owner_policy_authority(now,reference)[1],authority)
                actor=SimpleNamespace(config=now,state=state,save=Mock())
                issue=SimpleNamespace(identifier='UIF-150',id=self.issue)
                remote=dict(project={'id':self.project},team={'id':self.team},assignee=None,title='Synthetic unit',
                    description='',state={'name':'Todo'})
                resumed=asyncio.run(prepare._owner_web_candidate(actor,issue,remote,current,[]))
                self.assertEqual(resumed,details['contract']);actor.save.assert_not_called()
                # Actual fresh origin reader -> typed synthetic coding admission
                # -> actual postcoding consumer, including real Git/profile checks.
                native=root/'coding';native.mkdir()
                contract=details['contract']
                manifest=dict(base_revision=head,branch=self.source['branch'],project_id=self.project,
                    tasks={'UIF-150':dict(issue_id=self.issue,owner='fixture',allowed_paths=contract['scope'],
                        acceptance=contract['acceptance'],resources=contract['resources'])})
                entry=dict(issue='UIF-150',issue_id=self.issue,runtime=str(native))
                admission={'source':'synthetic coding admission'}
                for name,value in [('manifest.json',manifest),('requests/UIF-150.json',{}),
                        ('capacity-policy.json',{}),('installation.json',{})]:
                    write(native/name,value)
                admission.update(manifest_sha256=adapter.file_sha(native/'manifest.json'),
                    request_sha256=adapter.file_sha(native/'requests/UIF-150.json'),
                    policy_sha256=adapter.file_sha(native/'capacity-policy.json'),
                    installation_sha256=adapter.file_sha(native/'installation.json'),
                    inputs={r['path']:r['sha256'] for r in details['qualification_refs'].values()})
                admission['inputs'].update({r['path']:r['sha256'] for r in (now['owner_intake_policy'],self.source['ref'])})
                write(native/'current-admission.json',admission)
                now['catalog']=str(root/'catalog.json');write(Path(now['catalog']),dict(entries=[entry]))
                post=adapter.CurrentWork.__new__(adapter.CurrentWork);post.root=root;post.config=now
                post.guard=Mock();post.context=Mock(return_value=(native,manifest,None))
                with patch.object(prepare,'owner_policy_artifacts',return_value={'entry':entry,'admission':admission}):
                    self.assertEqual(post.postcoding_contract('UIF-150')[2]['javascript_profile'],details['javascript_profile'])
                    with self.assertRaises(adapter.AdmissionError):post.private(old_ref['path'])
                    fresh=prepare.owner_policy_web_intake(now,'UIF-150',require_admission=True)
                    import native_publisher_invocation as publisher
                    projected,origin=publisher.prepare_web_qualification_sources(post,'UIF-150',fresh)
                    self.assertEqual(projected,fresh['qualification_refs'])
                    self.assertEqual(origin['policy'],old_ref)
                    self.assertEqual(hashlib.sha256(origin['admission_raw'].encode()).hexdigest(),fresh['admission']['sha256'])
                    for change in ('hash','substitute','extra','type'):
                        bad=copy.deepcopy(fresh)
                        if change=='hash':bad['qualification_refs']['origin_policy']['sha256']='0'*64
                        if change=='substitute':bad['qualification_refs']['origin_policy']['path']=str(root/'current-policy.json')
                        if change=='extra':bad['qualification_refs']['future']={'path':'/future','sha256':'0'*64}
                        if change=='type':bad['qualification_refs']['origin_policy']['path']=[]
                        with patch.object(prepare,'owner_policy_web_intake',return_value=bad), \
                             patch.object(prepare,'owner_policy_contract',return_value=contract):
                            with self.subTest(postcoding=change),self.assertRaises(adapter.AdmissionError):post.postcoding_contract('UIF-150')
                    protected_reader=adapter.protected_owner_bytes
                    def denied(path):
                        if str(path)==old_ref['path']:return real_protected_owner_bytes(path)
                        return protected_reader(path)
                    with patch.object(prepare,'owner_policy_web_intake',return_value=fresh), \
                         patch.object(prepare,'owner_policy_contract',return_value=contract), \
                         patch.object(prepare,'owner_policy_web_origin_ref',return_value=old_ref), \
                         patch.object(adapter,'protected_owner_bytes',side_effect=denied):
                        with self.assertRaisesRegex(adapter.AdmissionError,'postcoding_web_intake_provenance'):
                            post.postcoding_contract('UIF-150')
                for name,raw in before.items():self.assertEqual(Path(name).read_bytes(),raw)
                for change in ('role','resources','provider'):
                    bad=copy.deepcopy(current)
                    if change=='role':bad['web_intake']['roles']['web-example']['allowed_files']=sorted(self.files+['apps/web/src/foreign.js'])
                    if change=='resources':bad['workclass']['resources']=dict(self.resources,cpu_millis=500)
                    if change=='provider':bad['provider_requirements']['session_ceiling']=7
                    bad_config=dict(now,owner_intake_policy=write(root/'changed-policy.json',bad))
                    with self.subTest(change=change),self.assertRaises(adapter.AdmissionError):
                        prepare.owner_policy_web_intake(bad_config,'UIF-150')
                changed_source=copy.deepcopy(self.source)
                changed_source['tree']='0'*40;changed_source['accepted']['tree']='0'*40
                with patch.object(prepare,'owner_policy_task_source',side_effect=lambda cfg,*a,**k:
                        changed_source if cfg['source_head']=='e'*40 else self.source):
                    with self.assertRaisesRegex(adapter.AdmissionError,'origin_task_source'):
                        prepare.owner_policy_web_intake(now,'UIF-150')
                with sqlite3.connect(database) as db:db.execute("UPDATE leases SET status='uncertain'")
                with self.assertRaisesRegex(adapter.AdmissionError,'qualification_receipt'):
                    prepare.owner_policy_web_intake(now,'UIF-150')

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


class MaterialContractAlignmentTests(unittest.TestCase):
    """Actual pinned semantic records/Git measurements; no application execution."""
    def setUp(self):
        import hashlib,subprocess,tempfile
        from pathlib import Path
        from native_harness_contract import fingerprint
        self.hash=lambda raw:hashlib.sha256(raw).hexdigest()
        self.temp=tempfile.TemporaryDirectory(prefix='material-contract-');self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve();self.repo=self.root/'source';self.repo.mkdir()
        proposal=Path('/home/user/src/offmenu-worktrees/uif130-unattended-native-loop/.delivery/uif139-composition/root-selected-web-intake-policy-contract-impact.json')
        self.assertEqual(self.hash(proposal.read_bytes()),'d6421bd97f10f6899be7b087d87394be696e1b0f16c6758a79961332a67f0ffe')
        self.role=json.loads(proposal.read_bytes())['roles']['ingredient-identity-persistence']
        descriptor=self.role['contract_impact'];self.authority={}
        for key in ('contract','review','input_binding'):
            raw=Path(descriptor[key]['path']).read_bytes()
            self.assertEqual(self.hash(raw),descriptor[key]['sha256'])
            self.authority[key]=json.loads(raw)
        self.selected=self.authority['input_binding']['proposedNormalBinding']
        self.original=self.authority['contract']['sourcePins']
        source=Path(web.__file__).resolve().parents[2]
        for pin in self.original:
            raw=subprocess.check_output(['git','-C',str(source),'show',pin['gitLocator']],stderr=subprocess.PIPE)
            self.assertEqual(self.hash(raw),pin['sha256'])
            path=self.repo/pin['path'];path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
        self.git('init','-b','feature/material-source');self.git('add','.');self.git('commit','-qm','Synthetic measured accepted context')
        self.issue='UIF-150';self.issue_id='afdbffdc-c051-4849-a960-2a51d8dcbbe0'
        self.contract=dict(issue_id=self.issue_id,project_id=self.role['project_id'],scope=self.selected['scope'],
            input_paths=self.selected['input_paths'],source_outcome=dict(team_id=self.role['team_id'],full_issue_contract=False))
        self.source=self.source_facts()
        self.profile=dict(issue_id=self.issue_id,project_id=self.role['project_id'],source={k:self.source[k] for k in ('repository','head','tree','branch')},
            scope=self.selected['scope'],input_paths=self.selected['input_paths'],test_paths=self.selected['test_paths'],
            output_paths=self.selected['output_paths'],tap_tests=23)
        refs={k:self.record(k+'.json',{'synthetic qualified artifact':k}) for k in ('spec','authority','intent','result','output')}
        self.details=dict(contract=self.contract,javascript_profile=self.profile,role='ingredient-identity-persistence',
            role_sha256=fingerprint(self.role),qualification_sha256=fingerprint(refs),source_ref=self.source['ref'],qualification_refs=refs,admission=None)

    def git(self,*args):
        import subprocess
        return subprocess.check_output(['git','-C',str(self.repo),'-c','user.name=Fixture',
            '-c','user.email=fixture@example.invalid','-c','commit.gpgsign=false',*args],stderr=subprocess.PIPE).decode().strip()

    def record(self,name,data):
        path=self.root/name;raw=(json.dumps(data,sort_keys=True)+'\n').encode();path.write_bytes(raw)
        return dict(path=str(path),sha256=self.hash(raw))

    def source_facts(self):
        head=self.git('rev-parse','HEAD');tree=self.git('rev-parse','HEAD^{tree}')
        evidence=self.record('accepted-'+head+'.json',{'head':head,'tree':tree,'boundary':'synthetic protected source acceptance'})
        return dict(repository='maldous/offmenu',head=head,tree=tree,branch='feature/material-source',checkout=str(self.repo),
            accepted=dict(branch='develop',head=head,tree=tree,evidence=evidence),ref=self.record('acquisition-'+head+'.json',evidence))

    def context(self,head):
        import subprocess
        result={}
        for pin in self.original:
            raw=subprocess.check_output(['git','-C',str(self.repo),'show',head+':'+pin['path']],stderr=subprocess.PIPE)
            result[pin['path']]=dict(sha256=self.hash(raw),bytes=len(raw))
        return result

    def call(self,**changes):
        data=dict(role=self.role,identifier=self.issue,source=self.source,details=self.details,phase='admission',
            authority=self.authority,context=self.context(self.source['head']))
        data.update(changes)
        return web.material_contract_alignment(**data)

    def produced(self):
        binding=self.call()['binding'];self.contract['source_outcome']['contract_alignment']=binding
        task=self.record('task-contract.json',self.contract)
        self.details['admission']=self.record('coding-admission.json',dict(inputs={task['path']:task['sha256']}))
        self.git('checkout','-b','bugfix/material-candidate')
        for path in self.selected['scope']:
            with (self.repo/path).open('a') as stream:stream.write('\n// synthetic candidate metadata witness\n')
        self.git('add','.');self.git('commit','-qm','Synthetic produced candidate metadata')
        head=self.git('rev-parse','HEAD');context=self.context(head)
        candidate=dict(checkout=str(self.repo),head=head,base=self.source['head'],tree=self.git('rev-parse','HEAD^{tree}'),
            branch='bugfix/material-candidate',outputs={p:context[p]['sha256'] for p in self.selected['scope']},context=context)
        validation=dict(operation_key='a'*64,receipt=dict(status='succeeded',exit_code=0,child_tree_gone=True,reconcile_required=False))
        review=dict(origin='native-readonly-review-v1',source={k:candidate[k] for k in ('head','base','tree','branch','outputs')},
            verdict='accept',findings=[],receipt=self.record('independent-review.json',{'synthetic actual review':'accept'}),
            policy=self.record('review-policy.json',{'reviewer':'independent-fixture'}))
        return dict(phase='publication',candidate=candidate,validation=validation,review=review)

    def test_real_semantic_records_shared_guard_and_admission_determinism(self):
        import contract_impact
        actual=contract_impact.require_contract_alignment
        with patch.object(contract_impact,'require_contract_alignment',wraps=actual) as guard:
            first=self.call();guard.assert_called_once()
        self.assertEqual(first['request']['records'][0]['phase'],'admission')
        self.assertEqual(first['receipt']['resolutions'],{})
        self.assertNotIn('hashes',first['request']['records'][0]['current']['outputs'])
        self.contract['source_outcome']['contract_alignment']=first['binding']
        task=self.record('task-contract.json',self.contract)
        self.details['admission']=self.record('actual-admission.json',{'inputs':{task['path']:task['sha256']}})
        self.assertEqual(self.call(),first)
        with self.assertRaisesRegex(web.WebIntakeHold,'material_no_future_facts'):self.call(candidate={})

    def test_next_measured_accepted_source_allows_four_writable_blobs_to_advance(self):
        from native_harness_contract import fingerprint
        previous_role=copy.deepcopy(self.role)
        for path in self.selected['scope']:
            with (self.repo/path).open('a') as stream:stream.write('\n// synthetic already accepted predecessor\n')
        self.git('add','.');self.git('commit','-qm','Synthetic next accepted source')
        self.source=self.source_facts();self.details['source_ref']=self.source['ref']
        self.profile['source']={k:self.source[k] for k in ('repository','head','tree','branch')}
        self.issue='UIF-151';self.contract['issue_id']='00000000-0000-4000-8000-000000000151';self.profile['issue_id']=self.contract['issue_id']
        self.assertEqual(self.call()['binding']['phase'],'admission')
        self.assertEqual(self.role,previous_role)
        self.assertEqual(self.details['role_sha256'],fingerprint(previous_role))

    def test_valid_role_and_tap_do_not_replace_missing_or_changed_semantic_authority(self):
        web.validate_policy(dict(version=1,roles={'selected':self.role}))
        role=copy.deepcopy(self.role);del role['contract_impact']
        with self.assertRaisesRegex(web.WebIntakeHold,'material_semantic_authority_required'):self.call(role=role)
        for field in ('absent','getterSafety','source'):
            records=copy.deepcopy(self.authority);records['contract']['fieldContract'][field]='incompatible behavior'
            with self.subTest(field=field),self.assertRaisesRegex(web.WebIntakeHold,'material_semantic_authority'):
                self.call(authority=records)
        role=copy.deepcopy(self.role);role['contract_impact']['review']['sha256']='0'*64
        with self.assertRaisesRegex(web.WebIntakeHold,'material_authority_reference'):self.call(role=role)
        for change in (dict(rights='export'),dict(allowed_files=sorted(self.role['allowed_files']+['apps/web/src/foreign.js']))):
            role=dict(self.role,**change);details=dict(self.details)
            from native_harness_contract import fingerprint
            details['role_sha256']=fingerprint(role)
            with self.subTest(change=change),self.assertRaisesRegex(web.WebIntakeHold,'material_contract_alignment_required'):
                self.call(role=role,details=details)

    def test_publication_requires_original_admission_binding_and_current_review(self):
        facts=self.produced()
        self.assertEqual(self.call(**facts)['binding']['phase'],'publication')
        original=self.contract['source_outcome'].pop('contract_alignment')
        with self.assertRaisesRegex(web.WebIntakeHold,'material_original_admission_binding'):self.call(**facts)
        self.contract['source_outcome']['contract_alignment']=original
        for rule in ('legacy absence','no getters','unchanged rights'):
            bad=copy.deepcopy(facts);bad['review'].update(verdict='reject',findings=[{'rule':rule,'finding':'incompatible'}])
            with self.subTest(rule=rule),self.assertRaisesRegex(web.WebIntakeHold,'material_contract_alignment_required'):
                self.call(**bad)
        bad=copy.deepcopy(facts);bad['validation']['receipt']['child_tree_gone']=False
        with self.assertRaisesRegex(web.WebIntakeHold,'material_contract_alignment_required'):self.call(**bad)
        bad=copy.deepcopy(facts);bad['review']['source']['head']='0'*40
        with self.assertRaisesRegex(web.WebIntakeHold,'material_exact_source_review'):self.call(**bad)
        bad=copy.deepcopy(facts);bad['candidate']['outputs']=[]
        with self.assertRaisesRegex(web.WebIntakeHold,'material_candidate_context'):self.call(**bad)
        bad=copy.deepcopy(facts);bad['candidate']['context'][self.selected['scope'][0]]=None
        with self.assertRaisesRegex(web.WebIntakeHold,'material_candidate_blob'):self.call(**bad)

    def test_readonly_context_and_opaque_receipts_are_not_silent_alignment(self):
        context=self.context(self.source['head']);context['apps/web/src/record-policy.js']['sha256']='0'*64
        with self.assertRaisesRegex(web.WebIntakeHold,'material_readonly_context_drift'):self.call(context=context)
        facts=self.produced();facts['candidate']['context']['integrations/candidates/meal-availability.mjs']['sha256']='0'*64
        with self.assertRaisesRegex(web.WebIntakeHold,'material_candidate_context'):self.call(**facts)
        unrelated=copy.deepcopy(self.details);unrelated['contract']['scope']=['apps/web/src/example.js']
        role=copy.deepcopy(self.role);del role['contract_impact']
        self.assertIsNone(self.call(role=role,details=unrelated))

    def test_origin_reference_is_bound_in_material_publication_and_recovery(self):
        import native_publisher_invocation as publisher
        from native_harness_contract import fingerprint
        self.details['qualification_refs']['origin_policy']=self.record('original-policy.json',{'synthetic':'qualified origin'})
        self.details['qualification_sha256']=fingerprint(self.details['qualification_refs'])
        facts=self.produced();facts['review']['source']['root']=facts['candidate']['checkout']
        facts['review']['unit_binding']={'synthetic':'original reviewed unit'}
        aligned=self.call(**facts)
        inputs=dict(identifier=self.issue,source=self.source,details=copy.deepcopy(self.details),authority=self.authority,
            context=self.context(self.source['head']),candidate=facts['candidate'],validation=facts['validation'],review=facts['review'])
        config=dict(binding=dict(**{k:facts['candidate'][k] for k in ('head','base','tree','outputs')},
            head_branch=facts['candidate']['branch'],validation_operation_key=facts['validation']['operation_key']),
            snapshot=dict(web_intake_contract_alignment_inputs=inputs,web_intake_contract_alignment=aligned,
                web_intake_qualification_sources=copy.deepcopy(self.details['qualification_refs']),
                review={'evidence_source':facts['review']['receipt']},
                native_runtime={'unit_sha256':fingerprint(facts['review']['unit_binding'])}))
        proof={k:self.details[k] for k in ('role','role_sha256','qualification_sha256','source_ref','admission')}
        self.assertEqual(publisher.web_contract_publication_alignment(config,self.profile,proof,self.role),aligned)
        bad=copy.deepcopy(config);bad['snapshot']['web_intake_qualification_sources']['origin_policy']['sha256']='0'*64
        with self.assertRaises(publisher.InvocationHold):publisher.web_contract_publication_alignment(bad,self.profile,proof,self.role)
        bad['snapshot']['web_intake_contract_alignment_inputs']['details']['qualification_refs']['origin_policy']['sha256']='0'*64
        with self.assertRaises(publisher.InvocationHold):publisher.web_contract_publication_alignment(bad,self.profile,proof,self.role)


if __name__ == '__main__':
    unittest.main()
