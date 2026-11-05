"""Normal worker -> accepted native parent -> durable metadata selection -> UUID.

Private actual Git, Pool, Journal, CurrentWork and provider client; only model
process and kernel protected-file custody use synthetic offline boundaries.
"""
import asyncio
import copy
from contextlib import nullcontext
from dataclasses import asdict,replace
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import time
import unittest
from unittest.mock import patch

import httpx
from stokowski.linear import LinearClient
NATIVE_CANDIDATE_READER=LinearClient.fetch_candidate_issues
import stokowski_worker as worker
from symphony_capacity import digest
from symphony_tasks import runtime_lease_ids
import test_native_harness_runtime as fixtures
import test_native_warranted_runtime_glue as glue


class NormalProducerChainTests(unittest.TestCase):
    setUp=glue.WarrantedRuntimeGlueTests.setUp
    pin=glue.WarrantedRuntimeGlueTests.pin
    def test_normal_worker_to_durable_selection_and_native_uuid(self):
        self.check_chain()

    def test_long_supported_request_keeps_original_worker_digest(self):
        self.check_chain(prompt_padding='x'*5000)

    def test_long_typed_summary_is_retained_without_changing_handoff_bounds(self):
        self.check_chain(summary='s'*5000)

    def test_combined_supported_sizes_recover_same_native_uuid(self):
        facts=self.check_chain(prompt_padding='x'*5000,summary='s'*5000,warrant='w'*4096)
        self.assertGreater(facts['prompt_chars'],4096)
        self.assertGreater(facts['native_body_chars'],4096)
        self.assertEqual(facts['summary_chars'],5000)
        self.assertEqual(facts['warrant_chars'],4096)
        print('combined-supported-size-facts '+json.dumps(facts,sort_keys=True))

    def test_web_followup_is_todo_and_enters_real_role_qualification_admission(self):
        facts=self.check_chain(web_followup=True);observed=facts['observed_child']
        self.doCleanups()  # Restore the first protected namespace before opening another.
        # Carry the actual native candidate object into the existing protected
        # namespace fixture. Only HTTP/model/kernel custody are synthetic; its
        # candidates, Git acquisition, Pool, qualification, catalog, admission
        # and require_admission=True getter remain the original callers.
        import test_stokowski_owner_policy_intake as intake
        from stokowski.models import Issue
        import stokowski_prepare as prepare
        case=intake.OwnerPolicyIntakeTests('runTest');self.addCleanup(case.doCleanups)
        constructor=Issue
        def selected_issue(**kwargs):
            return observed if kwargs.get('identifier')=='UIF-801' else constructor(**kwargs)
        actual_getter=prepare.owner_policy_web_intake;admitted=[]
        def getter(config,identifier,*args,**kwargs):
            value=actual_getter(config,identifier,*args,**kwargs)
            if identifier==observed.identifier and kwargs.get('require_admission'):
                self.assertEqual(value['contract']['issue_id'],observed.id)
                self.assertEqual(value['role_sha256'],facts['role_sha256'])
                self.assertIsNotNone(value['admission']);admitted.append(value)
            return value
        with patch.object(intake,'Issue',side_effect=selected_issue), \
             patch.object(prepare,'owner_policy_web_intake',side_effect=getter):
            case.check_web_role_candidates_real_qualification_admission_and_next_child()
        self.assertTrue(admitted)

    def check_chain(self, *, prompt_padding='', summary='Completed',
                    warrant='A distinct reproducible synthetic source gap was observed.',web_followup=False):
        f=self.f;old=f.current;seed=f.f;identifier=seed.issue.identifier
        old.root.chmod(0o700);old.runtime.chmod(0o700)
        original=seed.task_runtime;workspace=original/'workspaces'/identifier
        workspace.mkdir(exist_ok=True)
        def git(root,*args):
            return fixtures.REAL_CHECK_OUTPUT(['git','-C',str(root),*args],text=True).strip()
        git(workspace,'init','-q','-b','feature/test-current')
        output='tests/web/enrichment-resilience.test.mjs';target=workspace/output;target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text('baseline\n');git(workspace,'add','.')
        git(workspace,'-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','Original task base')
        base=git(workspace,'rev-parse','HEAD');f.use_real_task_git(workspace)
        def read(path):return json.loads(path.read_bytes())
        def write(path,value):path.write_text(json.dumps(value))
        manifest=read(original/'manifest.json');manifest['base_revision']=base
        manifest['tasks'][identifier]['allowed_paths']=[output];write(original/'manifest.json',manifest)
        request=read(original/'requests'/(identifier+'.json'))
        request['prompt']=worker.coding_prompt(request['prompt']+prompt_padding);write(original/'requests'/(identifier+'.json'),request)
        admission=read(original/'current-admission.json');admission.update(source=str(workspace),
            manifest_sha256=f.native.file_sha(original/'manifest.json'),
            request_sha256=f.native.file_sha(original/'requests'/(identifier+'.json')))
        write(original/'current-admission.json',admission)
        entry=dict(old.entries[identifier],admission_sha256=f.native.file_sha(original/'current-admission.json'))
        # Retain the seed fixture attempt; execute a fresh original normal worker.
        directory=original/'attempts'/identifier;directory.rename(original/'seed-attempt')
        directory.mkdir()
        write(directory/'dispatch-intent.json',dict(entry_sha256=digest(entry),owner=old.config['owner'],
            request_sha256=admission['request_sha256'],manifest_sha256=admission['manifest_sha256'],
            expected_lease=runtime_lease_ids(original,manifest)[identifier]))
        candidate=dict(title='Fix the demonstrated bounded source gap',behavior='Preserve valid retained history.',
            scope=['tools/delivery/stokowski_worker.py'],rights='source-only-synthetic',
            acceptance=['Independent focused validation and review.'],warrant=warrant)
        if web_followup:
            candidate.update(scope=['apps/web/src/role.js','tests/web/role.test.mjs'],
                acceptance=['Exact synthetic role acceptance'])
        def complete(command,prompt,root,environment,out,*args):
            self.assertEqual(prompt,request['prompt'])
            target.write_text('bounded source correction\n')
            (out/'final-message.txt').write_text(json.dumps(dict(schema='offmenu-agent-final/1',summary=summary,new_work=candidate)))
            (out/'stdout.jsonl').write_text(json.dumps(dict(type='thread.started',thread_id='synthetic-author'))+'\n'+json.dumps(dict(type='turn.completed'))+'\n')
            return dict(status='succeeded',exit_code=0,child_tree_gone=True)
        with patch.object(worker,'supervise',side_effect=complete) as model, \
             patch.object(worker,'isolated_codex_environment',return_value=nullcontext({})), \
             patch.object(worker,'host_snapshot',return_value=dict(cpu_millis=64000,available_memory_bytes=10**12,available_disk_bytes=10**12)), \
             patch.object(worker.os,'sched_setaffinity'):
            result=worker.execute(original,identifier,request)
        self.assertEqual(result['status'],'succeeded',result);self.assertIn('new_work_signal',result)
        model.assert_called_once()
        # Rebuild only synthetic sealed fixture data before using actual owner.
        config=copy.deepcopy(old.config);state=copy.deepcopy(old.state)
        source=seed.fixture.source
        shutil.copyfile(Path(worker.__file__).parent/'stokowski_mcp.py',source/'tools/delivery/stokowski_mcp.py')
        if web_followup:
            import stokowski_web_intake as web
            path=source/'tools/delivery/stokowski_web_intake.py'
            shutil.copyfile(web.__file__,path)
            config['source_sha256']['tools/delivery/stokowski_web_intake.py']=f.native.file_sha(path)
            self.enterContext(patch.object(web,'__file__',str(path)))
        git(source,'add','.');git(source,'-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','Native journal fixture dependency')
        config['source_head']=git(source,'rev-parse','HEAD')
        config['source_sha256']['tools/delivery/stokowski_mcp.py']=f.native.file_sha(source/'tools/delivery/stokowski_mcp.py')
        state['bindings'][identifier]=digest(entry);state['references'][identifier]=entry
        state['tasks'][identifier]={};state.pop('fatal',None)
        catalog=dict(version=1,entries=[entry]);write(f.protected/'catalog.json',catalog)
        custody=read(f.protected/'binding.json');custody['catalog_sha256']=f.native.file_sha(f.protected/'catalog.json')
        write(f.protected/'binding.json',custody)
        published=old.root/'published-catalog.json';write(published,catalog);config['catalog']=str(published)
        # Grant is sealed before proposal/child selection and is separate from it.
        producer=dict(kind='agent',source_path='tools/delivery/stokowski_worker.py',source_sha256=config['source_sha256']['tools/delivery/stokowski_worker.py'])
        resources=manifest['tasks'][identifier]['resources'];team=fixtures.TEAM
        if web_followup:team='00000000-0000-4000-8000-000000000902'
        policy=dict(schema='offmenu-owner-policy-intake/1',owner=config['owner'],source_head=config['source_head'],source_branch='feature/test-current',
            coordinator_runtime=str(old.runtime),expires_at=time.time()+300,resource_ceiling=resources,installation={},
            contracts={identifier:dict(issue_id=seed.issue.id,project_id=manifest['project_id'],purpose='Synthetic source evidence',scope=[output],input_paths=[],
                acceptance=['Independent validation'],prompt='Source only',timeout_seconds=30,resources=resources,dependencies=[],assignee_id=None)},
            provider_requirements=dict(requested_model='gpt-6.1-sol',requested_effort='medium',route='codex-chatgpt',session_ceiling=1,max_age_seconds=300,checked_at_max_future_skew_seconds=5),
            new_work=dict(version=2,grants=[dict(parent_role='native-coding-v1',project_id=manifest['project_id'],team_id=team,producer=producer,
                scope=candidate['scope'],rights=candidate['rights'],acceptance=candidate['acceptance'])]))
        initial_state=dict(id='00000000-0000-4000-8000-000000000777',name='Todo',type='unstarted')
        if web_followup:
            import stokowski_prepare as prepare
            role=dict(project_id=manifest['project_id'],team_id=team,producer=producer,
                allowed_files=candidate['scope'],test_paths=['tests/web/role.test.mjs'],tap_tests=1,
                resources=dict(cpu_millis=1000,memory_bytes=1610612736,io_slots=1,output_bytes=536870912),
                timeout_seconds=30,rights=candidate['rights'],acceptance=candidate['acceptance'])
            policy['resource_ceiling']=role['resources']
            policy['web_intake']=dict(version=1,roles={'synthetic-web':role})
            policy['workclass']=dict(assignee_id=seed.issue.id,project_ids=[manifest['project_id']],
                allowed_files=sorted(prepare.OWNER_CODE_FILES),max_files=4,resources=resources,
                timeout_seconds=30,acceptance=prepare.OWNER_CODE_ACCEPTANCE,selection_label='synthetic-web')
            policy['project_source']={}
            web_grant=policy['new_work']['grants'][0]
            legacy=copy.deepcopy(web_grant);legacy.update(scope=['tools/delivery/stokowski_worker.py'],
                acceptance=['Independent focused validation and review.'])
            web_grant.update(web_role='synthetic-web',initial_state=initial_state)
            policy['new_work']['grants'].insert(0,legacy)
        path=f.protected/'owner-policy.json';write(path,policy)
        config['owner_intake_policy']=dict(path=str(path),sha256=f.native.file_sha(path))
        # Until full parent data exists keep the fixture's primary legacy selection.
        def seal():
            write(f.protected/'current.json',config);custody=read(f.protected/'binding.json')
            custody['config_sha256']=f.native.file_sha(f.protected/'current.json');write(f.protected/'binding.json',custody)
            state['config_sha256']=custody['config_sha256'];write(old.state_path,state)
            return f.native.CurrentWork(old.runtime)
        current=seal();seed.fixture.current=current
        current._completed_native_evidence(identifier,original,manifest)
        # Derive original independent review and Journal, preserving their readers.
        _,_,_,_,review,journal,old_key=seed.fixture.review_fixture(221,completed=(seed.issue,original,None,None))
        branch=original/'workspaces'/'accepted-candidate'
        git(original,'clone','--no-hardlinks',str(workspace),str(branch));f.use_real_task_git(branch)
        shutil.copyfile(target,branch/output);git(branch,'checkout','-qb','bugfix/contribution');git(branch,'add','.')
        git(branch,'-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','Reviewed task contribution')
        head=git(branch,'rev-parse','HEAD');tree=git(branch,'rev-parse','HEAD^{tree}')
        import stokowski_operations as operations
        spec,_=journal.read(old_key);spec.update(head=head,base=base,branch='bugfix/contribution',profile='enrichment-resilience-focused')
        spec.update(runner_sha256=f.native.file_sha(source/'tools/delivery/windmill_runner.py'),executor_sha256=f.native.file_sha(operations.__file__))
        spec['acceptance_sha256']=digest(dict(task=manifest['tasks'][identifier],native_receipt_sha256=f.native.file_sha(directory/'receipt.json'),profile=spec['profile']))
        key=journal.prepare(spec);_,terminal=journal.read(key)
        receipt=copy.deepcopy(review['validation_receipt']);receipt.update(job_id=terminal['logical_job_id'],runner_sha256=spec['runner_sha256'],
            command_sha256=hashlib.sha256(operations.bridge_arguments(spec)['command'].encode()).hexdigest())
        terminal.update(status='succeeded',receipt_sha256=digest(receipt),accepted_output_sha256=spec['outputs'],acceptance_sha256=spec['acceptance_sha256'])
        journal.save(key,terminal,'offline accepted original validation')
        write(original/'validation-receipt.json',receipt)
        selected=read(original/'validation-bindings.json');selected['issues'][identifier].update(operation_key=key,source_head=head,candidate_root=str(branch),derivation_reason=None)
        selected['history']=[]
        write(original/'validation-bindings.json',selected)
        b=review['integration_binding'];b.update(head=head,base=base,tree=tree,head_branch='bugfix/contribution',validation_operation_key=key)
        snapshot=review['snapshot'];snapshot['source_tree']=tree;snapshot['review'].update(head=head,base=base)
        snapshot['review']['evidence_sha256']=digest({k:v for k,v in snapshot['review'].items() if k!='evidence_sha256'})
        snapshot['validation'].update(head=head,base=base,operation_key=key);review['validation_receipt']=receipt
        decision=review['decision'];decision['binding_sha256']=digest(b);decision['action']['expected_head_sha']=head
        decision['action']['expected_base_sha']=base
        decision['qualification_sha256']=digest(dict(validation=snapshot['validation'],review=snapshot['review'],tree=tree,policy=b['policy_sha256']))
        self.assertEqual(current._check_unit_review(review),current.gate_binding(seed.issue,observation=True))
        write(current.unit_review_path(identifier),review)
        # Load source-pinned actual modules under the installed names.
        for name in ('native_harness_linear','native_harness_runtime'):
            location=seed.fixture.source/'tools/delivery'/(name+'.py')
            module_spec=importlib.util.spec_from_file_location(name,location);module=importlib.util.module_from_spec(module_spec)
            holder=patch.dict(sys.modules,{name:module});holder.start();self.addCleanup(holder.stop);module_spec.loader.exec_module(module)
        runtime=sys.modules['native_harness_runtime'];linear=sys.modules['native_harness_linear']
        packet=copy.deepcopy(seed.packet);handoff=packet['handoff']
        if web_followup:
            for record in packet['linear']['projects']+packet['linear']['outcomes']:
                if record.get('project_id',record.get('id'))==manifest['project_id']:record['team_id']=team
        native_ref=dict(path=str(directory/'receipt.json'),sha256=f.native.file_sha(directory/'receipt.json'))
        validation_ref=dict(path=str(original/'validation-receipt.json'),sha256=f.native.file_sha(original/'validation-receipt.json'))
        handoff.update(origin=dict(kind='native-coding-v1',evidence=native_ref),evidence=[native_ref,validation_ref],
            outputs=[dict(path=p,sha256=h) for p,h in spec['outputs'].items()],
            operation=dict(id=key,backend='windmill',job_id=receipt['job_id'],status='succeeded',command_sha256=receipt['command_sha256'],
                runner_sha256=spec['runner_sha256'],policy_sha256=spec['policy_sha256'],receipt=validation_ref))
        handoff['source'].update(head=head,base=base,tree=tree,branch='bugfix/contribution')
        packet['linear']['changes']=[]
        unit=current.gate_binding(seed.issue,observation=True)
        bound=replace(seed.binding,phase='integration',unit_sha256=runtime.fingerprint(unit),packet_sha256=runtime.fingerprint(packet))
        selection=dict(binding=asdict(bound),packet=self.pin('normal-parent-packet.json',packet),context=dict(native_runtime=str(original),
            pending_unit_review=dict(runtime=str(current.runtime),issue=identifier,actor_uid=1000,source_head=config['source_head'],source_sha256=config['source_sha256']),
            publisher_invocation=dict(version=1,closure_sha256='a'*64,host_confirmation_sha256='b'*64)))
        write(f.selection_path,selection);config['native_harness_boundaries'][identifier]['sha256']=f.native.file_sha(f.selection_path)
        # Publication acceptance is an independent input; this fixture starts after
        # its success and proves the normal signal cannot replace that prerequisite.
        state=copy.deepcopy(current.state);primary_projection=dict(status='advanced',effect=dict(operation_id=bound.operation_id,status='verified',child_tree_gone=True))
        state['tasks'][identifier]['native_harness']=dict(projection=primary_projection)
        state['tasks'][identifier]['native_harness']['projection']['effect']['status']='unknown'
        current=seal();runtime.prepare_new_work(current,identifier)
        self.assertNotIn('native_new_work',current.state['tasks'][identifier])
        primary_projection['effect']['status']='verified'
        current=seal();runtime.native_journal_acceptance(current,seed.issue,str(original),handoff)
        self.assertIsNotNone(runtime._new_work_inputs(current,identifier,selection))
        nodes=[];writes=[];visible=False
        def transport(request):
            payload=json.loads(request.content)
            if payload['query'].startswith('query NativeWorkInitialState'):
                data=dict(team=dict(id=team,states=dict(nodes=[initial_state])))
            elif 'projectSlug' in payload['variables']:
                eligible=[dict(node,state=node.get('state',{'name':'Backlog'}),labels={'nodes':[]},inverseRelations={'nodes':[]})
                    for node in nodes if node.get('state',{'name':'Backlog'})['name'] in payload['variables']['states']]
                data=dict(issues=dict(nodes=eligible,pageInfo=dict(hasNextPage=False,endCursor=None)))
            elif payload['query'].startswith('mutation'):
                saved=read(current.state_path);child=saved['tasks'][identifier]['native_new_work']
                action=saved['native_harness_linear'][child['native_harness']['operation_id']]
                self.assertEqual(action['status'],'pending');writes.append(payload)
                proposal=action['action']['proposal']
                nodes.append(dict(id='a30e157c-49d6-4e25-b53c-4dfe2f1fafed',identifier='UIF-999',title=proposal['title'],
                    description=linear.new_work_body(proposal),project={'id':bound.project_id},team={'id':team},parent={'id':bound.issue_id}))
                if web_followup:
                    self.assertEqual(payload['variables']['input']['stateId'],initial_state['id'])
                    nodes[-1]['state']=dict(initial_state)
                # Effect happened but transport reply was lost. Reopen must
                # observe this UUID without a replacement creation/selection.
                raise httpx.ReadTimeout('offline lost reply',request=request)
            else:data=dict(issue=dict(id=bound.issue_id,project={'id':bound.project_id},team={'id':team}),issues=dict(nodes=nodes if visible else [],pageInfo=dict(hasNextPage=False,endCursor=None)))
            return httpx.Response(200,json={'data':data})
        client=LinearClient(endpoint='https://linear.invalid/graphql',api_key='offline-only')
        asyncio.run(client._client.aclose());client._client=httpx.AsyncClient(transport=httpx.MockTransport(transport));self.addCleanup(lambda:asyncio.run(client.close()))
        asyncio.run(current.continue_native_harness(linear_client=client))
        first=current.state['tasks'][identifier]['native_new_work']
        self.assertEqual(first['native_harness']['projection']['effect']['status'],'unknown',first)
        saved_selection=copy.deepcopy(first['selection'])
        visible=True
        current=f.native.CurrentWork(current.runtime)
        asyncio.run(current.continue_native_harness(linear_client=client))
        task=current.state['tasks'][identifier];child=task['native_new_work']
        self.assertEqual(child['status'],'verified',child)
        self.assertEqual(child['selection'],saved_selection)
        self.assertEqual(task['native_harness']['projection'],primary_projection)
        self.assertEqual(len(writes),1)
        operation=current.state['native_harness_linear'][child['native_harness']['operation_id']]
        self.assertEqual(operation['evidence']['native_ids'],[nodes[0]['id']])
        body_sha=hashlib.sha256(json.dumps(nodes[0]['description'],sort_keys=True,
            separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()).hexdigest()
        self.assertEqual(operation['evidence']['native_body_sha256'],body_sha)
        self.assertIsNone(current._native_harness_refill)
        reopened=f.native.CurrentWork(current.runtime)
        self.assertEqual(reopened.state['tasks'][identifier]['native_new_work'],child)
        if web_followup:
            observed=asyncio.run(NATIVE_CANDIDATE_READER(client,current.route['project_slug'],['Todo']))
            self.assertEqual([issue.id for issue in observed],[nodes[0]['id']])
            self.assertEqual(observed[0].state,'Todo')
            self.assertTrue(operation['evidence']['initial_state_verified'])
            self.assertEqual(len(writes),1)
            # The child remains in its observed eligible state for admission.
            asyncio.run(current.continue_native_harness(linear_client=client))
            self.assertEqual(len(writes),1);self.assertEqual(nodes[0]['state']['type'],'unstarted')
            return dict(observed_child=observed[0],role_sha256=runtime.fingerprint(role))
        self.assertEqual(asyncio.run(NATIVE_CANDIDATE_READER(client,current.route['project_slug'],['Todo'])),[])
        observed=asyncio.run(NATIVE_CANDIDATE_READER(client,current.route['project_slug'],['Backlog']))
        self.assertEqual([issue.id for issue in observed],[nodes[0]['id']])
        # This finite fixture policy has no coding contract for the new UUID.
        # Candidate observation is the next ordinary phase, not admission.
        self.assertNotIn('UIF-999',reopened.entries)
        import stokowski_prepare
        from symphony_capacity import AdmissionError
        with self.assertRaisesRegex(AdmissionError,'owner_policy_contract_missing'):
            stokowski_prepare.owner_policy_contract(config,policy,'UIF-999')
        self.assertEqual(len(writes),1)
        return dict(prompt_chars=len(request['prompt']),summary_chars=len(summary),warrant_chars=len(warrant),
            native_body_chars=len(nodes[0]['description']),native_uuid=nodes[0]['id'],native_body_sha256=body_sha,
            native_create_calls=len(writes),same_selected_continuation=child['selection']==saved_selection,
            child_status=child['status'],parent_projection_preserved=task['native_harness']['projection']==primary_projection,
            refill_permit=current._native_harness_refill,candidate_state='Backlog',todo_candidates=0,
            created_issue_admitted='UIF-999' in reopened.entries,missing_coding_contract=True)
