"""Bounded original-native producer; private real Git/Journal/Controller only."""
import asyncio
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import native_harness_contract as contract
import native_harness_runtime as runtime
import native_publisher_invocation as helper
import stokowski_adapter as adapter
import stokowski_operations as operations
import stokowski_unit_review as reviews
import protected_publisher_install as installer
from offmenu.delivery.integration import _publisher_transaction_request, Controller
from offmenu.delivery.engine import DeliveryError
import test_completed_native_transition as native_fixture

ROOT=Path(__file__).resolve().parents[2]


class NativePublicationProducerTests(unittest.TestCase):
    def setUp(self):
        f=native_fixture.CompletedNativeTransitionTests(methodName='runTest');f.setUp();self.addCleanup(f.doCleanups)
        f.test_completed_control_review_and_same_runtime_v1_contribution();self.f=f;self.current=c=f.current
        self.guard=patch.object(c,'guard');self.guard.start();self.addCleanup(self.guard.stop)
        self.issue=SimpleNamespace(identifier='UIF-102',id=f.entry['issue_id'])
        selected=adapter.read_record(f.runtime/'validation-bindings.json')['issues'][self.issue.identifier]
        self.journal=operations.Journal(f.runtime/'operations');self.key=selected['operation_key']
        self.spec,self.state=self.journal.read(self.key);spec=self.spec
        self.receipt=dict(status='succeeded',exit_code=0,child_tree_gone=True,reconcile_required=False,
            job_id=self.state['logical_job_id'],runner_sha256=spec['runner_sha256'],
            capacity_policy_sha256=spec['policy_sha256'],command_sha256=helper.sha(operations.bridge_arguments(spec)['command'].encode()))
        f.write(f.runtime/'validation-receipt.json',self.receipt)
        self.state.update(status='succeeded',accepted_output_sha256=spec['outputs'],acceptance_sha256=spec['acceptance_sha256'],
            receipt_sha256=adapter.digest(self.receipt));self.journal.save(self.key,self.state,'SYNTHETIC terminal')
        self.unit=c.gate_binding(self.issue,observation=True)
        policy=contract.load_release_policy(ROOT/'config/delivery-release-policy.json')
        self.source=dict(repository='maldous/offmenu',head=spec['head'],base=spec['base'],
            tree=f.git(f.candidate,'rev-parse','HEAD^{tree}'),branch=spec['branch'],target='develop',policy_sha256=contract.fingerprint(policy))
        native_ref=dict(path=str(f.directory/'receipt.json'),sha256=adapter.file_sha(f.directory/'receipt.json'))
        validation_ref=dict(path=str(f.runtime/'validation-receipt.json'),sha256=adapter.file_sha(f.runtime/'validation-receipt.json'))
        handoff=dict(version=1,kind='delivery-handoff-v1',issue_id=self.issue.id,project_id=f.manifest['project_id'],
            owner=c.config['owner'],origin=dict(kind='native-coding-v1',evidence=native_ref),source=self.source,
            outputs=[dict(path=p,sha256=h) for p,h in spec['outputs'].items()],evidence=[native_ref,validation_ref],
            operation=dict(id=self.key,backend='windmill',job_id=self.receipt['job_id'],status='succeeded',
                command_sha256=self.receipt['command_sha256'],runner_sha256=spec['runner_sha256'],
                policy_sha256=spec['policy_sha256'],receipt=validation_ref))
        self.packet=dict(policy=policy,handoff=handoff,candidate=None,linear={},release=None)
        f.write(f.runtime/'native-publication-packet.json',self.packet)
        self.review=dict(version=1,origin='native-readonly-review-v1',issue=self.issue.identifier,unit_binding=self.unit,
            source=dict(root=str(f.candidate),**{k:self.source[k] for k in ('head','base','tree','branch')},outputs=spec['outputs']),
            verdict='accept',findings=[],native_session_id='SYNTHETIC independent session',
            policy=dict(path=str(f.runtime/'original-review-policy.json'),sha256=''),
            receipt=dict(path=str(f.runtime/'original-review-receipt.json'),sha256=''))
        for name,value in (('policy',dict(reviewer_owner='SYNTHETIC independent owner',model='unknown',provider='unknown')),
                           ('receipt',dict(resolved_model=None))):
            f.write(Path(self.review[name]['path']),value);self.review[name]['sha256']=adapter.file_sha(self.review[name]['path'])
        # Native reviewer/host custody are independently tested original readers;
        # this focused producer fixture supplies their already-qualified boundary.
        reader=patch.object(reviews,'qualify_native_review',return_value=self.review)
        reader.start();self.addCleanup(reader.stop)
        c.state['tasks'][self.issue.identifier]['unit_gate']=dict(binding=self.unit,disposition='approved',
            review_sha256=adapter.digest(self.review))
        self.policy=dict(version=1,kind='native-source-publication-policy-v1',owner=c.config['owner'],
            automatic_integration_enabled=True,
            project_ids=['ce60c1ab-a732-4a71-8471-14c9dc393886','ffb6c7d9-4eff-46eb-a805-99f0cc2edfa0'],controller_runtime='/home/user/src/offmenu/.delivery/stokowski/coordinator',
            source_head=c.config['source_head'],owner_python_sha256='a'*64,
            source_sha256={'tools/delivery/native_publisher_invocation.py':'b'*64},
            profiles={'enrichment-resilience-focused':dict(allowed_paths=[f.output]),
                      'delivery-unit-focused':dict(allowed_paths=['tools/delivery/stokowski_adapter.py'])})
        self.base=dict(version=1,appId=5554359,installationId=177187048,repositoryId=1416253963,publisherUid=984,publisherGid=976,
            logicalOwner=c.config['owner'],sourceHead=c.config['source_head'],pythonSha256='c'*64,
            codePins={n:'d'*64 for n in ('tools/delivery/github-app-publisher.mjs','tools/delivery/github-app-adapter.mjs',
                'tools/delivery/integration-gateway.mjs','src/offmenu/delivery/integration.py','src/offmenu/delivery/engine.py',
                'src/offmenu/__init__.py','src/offmenu/delivery/__init__.py')},
            binding={},snapshot={},plan={},workspace='/unused',integration_admission={},native_policy=self.policy)
        self.request=dict(version=1,mode='prepare',issue=self.issue.identifier,issue_id=self.issue.id,
            project_id=f.manifest['project_id'],owner=self.policy['owner'],unit_sha256=helper.fingerprint(self.unit),
            packet_sha256=helper.fingerprint(self.packet))
        self.root=f.root/'publisher';self.root.mkdir(mode=0o700)

    def qualify(self):
        # Only the configured actor runtime path is synthetic; original native
        # context, source ancestry, lease, receipt, Journal and review consumer run.
        with patch.object(self.current,'runtime',Path(self.policy['controller_runtime'])):
            return helper.qualify_native_publication(self.base,self.request,self.current)

    def test_real_objects_normal_controller_prepare_and_exact_idempotent_receipt(self):
        before={p:p.read_bytes() for p in (self.f.directory/'receipt.json',self.f.runtime/'validation-receipt.json',
            self.f.runtime/'native-publication-packet.json',self.f.runtime/'validation-bindings.json')}
        value=self.qualify();config=value['config'];objects=value['objects']
        self.assertNotIn('source_projection',config['binding'])
        prepare=lambda:_publisher_transaction_request(config,{'op':'prepare'},self.root)
        result=helper.commit_native_preparation(config,self.request,'e'*64,objects=objects,root=self.root,uid=os.getuid(),prepare=prepare)
        self.assertEqual(result['operation_id'],helper.fingerprint(config['binding']))
        self.assertEqual(helper.commit_native_preparation(config,self.request,'e'*64,objects=objects,root=self.root,
            uid=os.getuid(),prepare=lambda:self.fail('no replay')),result)
        file=self.f.root/'qualified.json';file.write_text(json.dumps(value))
        script="import fs from 'node:fs';import {validateConfig,qualifyPreparedObjects} from './tools/delivery/github-app-publisher.mjs';const v=JSON.parse(fs.readFileSync(process.argv[1]));validateConfig(v.config,{uid:984,euid:984,gid:976,egid:976});await qualifyPreparedObjects(v.config,v.objects);"
        result=subprocess.run(['/usr/bin/node','--input-type=module','-e',script,str(file)],cwd=ROOT,capture_output=True)
        self.assertEqual(result.returncode,0,result.stderr.decode())
        for p,raw in before.items():self.assertEqual(p.read_bytes(),raw)

    def test_unknown_validation_review_rework_scope_and_wire_selectors_hold(self):
        for changed in (dict(status='unknown'),dict(cancel_requested=True),dict(observation_intent=True)):
            self.journal.save(self.key,dict(self.state,**changed),'SYNTHETIC hold')
            with self.subTest(changed=changed),self.assertRaises((helper.InvocationHold,adapter.AdmissionError)):
                self.qualify()
        self.journal.save(self.key,self.state,'SYNTHETIC restored')
        self.review['verdict']='rework'
        with self.assertRaises(helper.InvocationHold):self.qualify()
        self.review['verdict']='accept'
        self.policy['profiles']['enrichment-resilience-focused']['allowed_paths']=['tests/web/foreign.mjs']
        with self.assertRaises(helper.InvocationHold):self.qualify()
        for field in ('path','config','command','claim_root'):
            with self.subTest(field=field),self.assertRaises(helper.InvocationHold):
                helper.prepare_request(dict(self.request,**{field:'/tmp/not-authority'}))
        self.assertEqual(list(self.root.iterdir()),[])

    def test_pending_claim_and_partial_admission_hold_without_replay(self):
        value=self.qualify();c=value['config'];objects=value['objects'];key=helper.fingerprint(c['binding'])
        helper.commit_native_preparation(c,self.request,'e'*64,objects=objects,root=self.root,uid=os.getuid(),
            prepare=lambda:_publisher_transaction_request(c,{'op':'prepare'},self.root))
        controller=Controller(self.root/('transaction-'+key),c['binding'],self.root)
        controller.publication_intent(0,c['plan']['operations'][0])
        other=copy.deepcopy(c);other['binding']['issue_id']='12345678-1234-1234-1234-123456789abc'
        with self.assertRaises(DeliveryError):
            helper.commit_native_preparation(other,self.request,'e'*64,objects=objects,root=self.root,uid=os.getuid(),
                prepare=lambda:_publisher_transaction_request(other,{'op':'prepare'},self.root))
        with self.assertRaisesRegex(helper.InvocationHold,'native_prepare_unknown'):
            helper.commit_native_preparation(other,self.request,'e'*64,objects=objects,root=self.root,uid=os.getuid(),
                prepare=lambda:self.fail('partial admission must not retry'))

    def test_normal_owner_transport_returns_existing_selection_shape(self):
        value=self.qualify();c=value['config'];self.current.read_only=False;self.current.stopping=False
        self.current.config['source_sha256']={'tools/delivery/native_publisher_invocation.py':adapter.file_sha(helper.__file__)}
        reply=dict(version=1,kind='native-publisher-prepared-v1',operation_id=helper.fingerprint(c['binding']),
            unit_sha256=self.request['unit_sha256'],packet_sha256=self.request['packet_sha256'],
            source_sha256=helper.fingerprint(self.source),integration_binding=c['binding'],closure_sha256='d'*64,
            host_confirmation_sha256='e'*64)
        async def transport(request):
            self.assertEqual(request,self.request);return helper.wire(reply)
        with patch.object(runtime,'fixed_invocation_wire',side_effect=transport):
            selection=asyncio.run(runtime.produce_native_publication(self.current,self.issue,self.packet))
        self.assertEqual(set(selection),{'binding','packet','context'})
        self.assertEqual(selection['context']['pending_unit_review']['publisher_review_binding'],c['binding'])
        self.assertEqual(selection['context']['native_runtime'],str(self.f.runtime))

    def test_generic_python_profile_and_dynamic_template_are_policy_bound(self):
        c=self.qualify()['config'];b=c['binding'];s=c['snapshot'];a=c['integration_admission']
        grant=copy.deepcopy(c)
        grant['native_policy']['profiles']['delivery-unit-focused']['allowed_paths'].append('docs/development/project-aware-intake.md')
        helper.native_policy(grant)
        grant['native_policy']['profiles']['delivery-unit-focused']['allowed_paths'].append('docs/development/foreign.md')
        with self.assertRaises(helper.InvocationHold):helper.native_policy(grant)
        # Codec association only: the existing profile executor and original
        # reviewer independently qualify the actual generic source in122/129.
        outputs={'tools/delivery/stokowski_adapter.py':'a'*64}
        b['outputs']=outputs;s['validation']['outputs']=outputs;s['review']['outputs']=outputs
        s['review']['evidence_sha256']=helper.fingerprint({k:v for k,v in s['review'].items() if k!='evidence_sha256'})
        a['native_origin'].update(profile='delivery-unit-focused',outputs=outputs)
        b['publication']['qualification_sha256']=helper.fingerprint(s)
        a['binding_sha256']=helper.fingerprint(b)
        installer._integration_metadata(c)
        for change in (
            lambda v:v.pop('native_policy'),
            lambda v:v['native_policy'].update(automatic_integration_enabled=False),
            lambda v:v['integration_admission'].update(permission_sha256='0'*64),
            lambda v:v['native_policy']['profiles']['delivery-unit-focused'].update(allowed_paths=['tools/delivery/foreign.py'])):
            bad=copy.deepcopy(c);change(bad)
            with self.subTest(change=change),self.assertRaises((installer.InstallError,helper.InvocationHold)):
                installer._integration_metadata(bad)
        path=self.f.root/'generic.json';path.write_text(json.dumps(c))
        script="""import fs from 'node:fs';import assert from 'node:assert/strict';
import {validateConfig,selectNativeConfig,fingerprint,qualifyNativePolicy} from './tools/delivery/github-app-publisher.mjs';
const c=JSON.parse(fs.readFileSync(process.argv[1]));c.workspace='/var/lib/offmenu-publisher/integration/transaction-'+fingerprint(c.binding);
const scoped=structuredClone(c);scoped.native_policy.profiles['delivery-unit-focused'].allowed_paths.push('docs/development/project-aware-intake.md');
qualifyNativePolicy(scoped);scoped.native_policy.profiles['delivery-unit-focused'].allowed_paths.push('docs/development/foreign.md');
assert.throws(()=>qualifyNativePolicy(scoped));
const who={uid:984,euid:984,gid:976,egid:976};validateConfig(c,who);
const base=structuredClone(c);base.binding.issue_id='12345678-1234-1234-1234-123456789abc';
const n=c.snapshot.native_runtime,request={version:1,mode:'observe',operation_id:fingerprint(c.binding),
issue_id:n.issue_id,project_id:n.project_id,owner:n.owner,unit_sha256:n.unit_sha256,packet_sha256:n.packet_sha256,
source_sha256:fingerprint(n.source)};
assert.equal(selectNativeConfig(base,request,{readAdmission:()=>c}),c);
for(const change of [v=>{v.appId=1},v=>{v.workspace='/tmp/caller'},v=>{v.codePins={}},
v=>{v.native_policy.owner='foreign'},v=>{v.integration_admission.permission_sha256='0'.repeat(64)}]) {
const bad=structuredClone(c);change(bad);assert.throws(()=>selectNativeConfig(base,request,{readAdmission:()=>bad}));}
"""
        result=subprocess.run(['/usr/bin/node','--input-type=module','-e',script,str(path)],cwd=ROOT,capture_output=True)
        self.assertEqual(result.returncode,0,result.stderr.decode())


class MaterialPublicationProducerTests(unittest.TestCase):
    """Real semantic/Git/Journal/projection caller; qualified actor boundaries.

    This fixture supplies synthetic completed native validation/review facts.
    It proves guard ordering/data binding, never actual product TAP23 acceptance.
    """
    def setUp(self):
        from test_stokowski_web_intake import MaterialContractAlignmentTests
        import stokowski_prepare as prepare
        f=MaterialContractAlignmentTests(methodName='runTest');f.setUp();self.addCleanup(f.doCleanups);self.f=f
        produced=f.produced();self.runtime=f.root/'native';self.runtime.mkdir();self.issue=f.issue
        self.write=lambda path,value:(path.parent.mkdir(parents=True,exist_ok=True),path.write_text(json.dumps(value,sort_keys=True)))
        self.native=self.runtime/'attempts'/self.issue/'receipt.json'
        self.write(self.native,dict(origin='SYNTHETIC original already-qualified coding',status='succeeded'))
        native_ref=dict(path=str(self.native),sha256=adapter.file_sha(self.native))
        branch='bugfix/native-'+self.issue.lower()+'-'+native_ref['sha256'][:16];f.git('branch','-m',branch)
        produced['candidate']['branch']=branch;produced['review']['source'].update(branch=branch,root=str(f.repo))
        task=f.record('task-contract.json',f.contract)
        self.admission=self.runtime/'current-admission.json';self.write(self.admission,dict(inputs={task['path']:task['sha256']}))
        f.details['admission']=dict(path=str(self.admission),sha256=adapter.file_sha(self.admission))
        self.unit=dict(origin='SYNTHETIC qualified original unit',admission_sha256=adapter.file_sha(self.admission))
        self.manifest=dict(project_id=f.role['project_id'],tasks={self.issue:dict(allowed_paths=f.selected['scope'])})
        output=produced['candidate']['outputs'];self.capacity=contract.fingerprint(contract.load_release_policy(ROOT/'config/delivery-release-policy.json'))
        self.spec=dict(version=1,issue=self.issue,issue_id=f.issue_id,owner='fixture-owner',stage='validate',
            head=produced['candidate']['head'],base=f.source['head'],branch=branch,tree=produced['candidate']['tree'],
            profile='delivery-javascript-focused',javascript_profile=f.profile,outputs=output,validation_targets=f.selected['test_paths'],
            validation_scope=f.selected['validation_scope'],native_receipt_sha256=native_ref['sha256'],
            acceptance_sha256='a'*64,policy_sha256=adapter.file_sha(ROOT/'tools/delivery/capacity-policy.json'),
            runner_sha256=adapter.file_sha(ROOT/'tools/delivery/windmill_runner.py'),executor_sha256=adapter.file_sha(operations.__file__))
        self.journal=operations.Journal(self.runtime/'operations');self.key=self.journal.prepare(self.spec)
        spec,state=self.journal.read(self.key)
        self.validation=dict(status='succeeded',exit_code=0,child_tree_gone=True,reconcile_required=False,
            job_id=state['logical_job_id'],runner_sha256=spec['runner_sha256'],capacity_policy_sha256=spec['policy_sha256'],
            command_sha256=helper.sha(operations.bridge_arguments(spec)['command'].encode()))
        self.write(self.runtime/'validation-receipt.json',self.validation)
        state.update(status='succeeded',accepted_output_sha256=output,acceptance_sha256=spec['acceptance_sha256'],
            receipt_sha256=adapter.digest(self.validation));self.journal.save(self.key,state,'SYNTHETIC qualified terminal')
        self.write(self.runtime/'validation-bindings.json',dict(issues={self.issue:dict(operation_key=self.key,candidate_root=str(f.repo))}))
        self.source=dict(repository='maldous/offmenu',target='develop',policy_sha256=self.capacity,
            **{k:produced['candidate'][k] for k in ('head','base','tree','branch')})
        validation_ref=dict(path=str(self.runtime/'validation-receipt.json'),sha256=adapter.file_sha(self.runtime/'validation-receipt.json'))
        handoff=dict(version=1,kind='delivery-handoff-v1',issue_id=f.issue_id,project_id=f.role['project_id'],owner='fixture-owner',
            origin=dict(kind='native-coding-v1',evidence=native_ref),source=self.source,
            outputs=[dict(path=p,sha256=h) for p,h in output.items()],evidence=[native_ref,validation_ref],
            operation=dict(id=self.key,backend='windmill',job_id=self.validation['job_id'],status='succeeded',
                command_sha256=self.validation['command_sha256'],runner_sha256=spec['runner_sha256'],
                policy_sha256=spec['policy_sha256'],receipt=validation_ref))
        self.packet=dict(policy=contract.load_release_policy(ROOT/'config/delivery-release-policy.json'),handoff=handoff,
            candidate=None,linear={},release=None);self.write(self.runtime/'native-publication-packet.json',self.packet)
        self.review=produced['review'];self.review.update(unit_binding=self.unit,native_session_id='SYNTHETIC independent reviewer')
        for name,value in (('policy',dict(reviewer_owner='independent-fixture',model='unknown',provider='unknown')),
                           ('receipt',dict(resolved_model=None))):
            path=Path(self.review[name]['path']);self.write(path,value);self.review[name]['sha256']=adapter.file_sha(path)
        policy=dict(version=1,kind='native-source-publication-policy-v1',owner='fixture-owner',automatic_integration_enabled=True,
            project_ids=[f.role['project_id']],controller_runtime='/home/user/src/offmenu/.delivery/stokowski/synthetic-material',
            source_head='8'*40,owner_python_sha256='a'*64,
            source_sha256={'tools/delivery/native_publisher_invocation.py':'b'*64,'tools/delivery/stokowski_worker.py':f.role['producer']['source_sha256']},
            profiles={'delivery-javascript-focused':dict(allowed_paths=f.role['allowed_files'])},
            web_intake=dict(version=1,roles={f.details['role']:f.role}),project_source=dict(repository='maldous/offmenu',branch='develop',
                origin='git@github.com:maldous/offmenu.git',source_repository='/home/user/src/offmenu',seed=dict(head=f.source['head'],tree=f.source['tree']),
                accepted_facts_path='/var/lib/offmenu-publisher/accepted-sources/latest.json'))
        policy['source_sha256'].update({'tools/delivery/'+name+'.py':'a'*64 for name in ('stokowski_web_intake','contract_impact',
            'native_harness_adoption','native_harness_contract','protected_owner_install','protected_publisher_install')})
        self.base=dict(version=1,publisherUid=984,publisherGid=976,logicalOwner='fixture-owner',sourceHead=policy['source_head'],native_policy=policy,
            binding={},snapshot={},plan={},workspace='/unused',integration_admission={})
        self.current=SimpleNamespace(runtime=Path(policy['controller_runtime']),owner_custody=True,config={},guard=lambda:None,
            context=lambda *a,**k:(self.runtime,self.manifest,None),gate_binding=lambda *a,**k:self.unit,
            validation_binding=lambda *a,**k:(self.runtime,'qualified'),private=lambda p:Path(p),
            entries={self.issue:dict(admission_sha256=f.details['admission']['sha256'])},
            state=dict(tasks={self.issue:dict(unit_gate=dict(binding=self.unit,disposition='approved',review_sha256=adapter.digest(self.review)))}),
            _check_unit_review=lambda review:self.unit)
        self.request=dict(version=1,mode='prepare',issue=self.issue,issue_id=f.issue_id,project_id=f.role['project_id'],owner='fixture-owner',
            unit_sha256=helper.fingerprint(self.unit),packet_sha256=helper.fingerprint(self.packet))
        for patcher in (patch.object(prepare,'owner_intake_policy',return_value={'web_intake':policy['web_intake']}),
            patch.object(prepare,'owner_policy_web_intake',side_effect=lambda *a,**k:copy.deepcopy(f.details)),
            patch.object(prepare,'owner_policy_task_source',return_value=f.source),
            patch.object(prepare,'_owner_contract_impact_runtime'),
            patch.object(reviews,'qualify_native_review',side_effect=lambda *a:copy.deepcopy(self.review))):
            patcher.start();self.addCleanup(patcher.stop)

    def qualify(self):return helper.qualify_native_publication(self.base,self.request,self.current)

    def test_actual_publication_caller_shared_guard_then_protected_python_and_node_recheck(self):
        import contract_impact
        real=contract_impact.require_contract_alignment
        with patch.object(contract_impact,'require_contract_alignment',wraps=real) as guard:
            value=self.qualify()
        self.assertIn('publication',[call.kwargs['phase'] for call in guard.call_args_list])
        c=value['config'];self.assertEqual(set(c['integration_admission']['native_origin']['web_intake']),
            {'version','role','role_sha256','qualification_sha256','source_ref','admission'})
        installer._native_source_admission(c)
        path=self.f.root/'qualified-material.json';path.write_text(json.dumps(c))
        script="import fs from 'node:fs';import {qualifyIntegrationAdmission} from './tools/delivery/github-app-publisher.mjs';const c=JSON.parse(fs.readFileSync(process.argv[1]));qualifyIntegrationAdmission(c);"
        node=subprocess.run(['/usr/bin/node','--input-type=module','-e',script,str(path)],cwd=ROOT,capture_output=True)
        self.assertEqual(node.returncode,0,node.stderr.decode())

    def test_missing_or_changed_semantic_proof_holds_before_new_preparation(self):
        import stokowski_prepare as prepare
        before={p:p.read_bytes() for p in self.runtime.rglob('*') if p.is_file()}
        for transform in (
            lambda d:d['contract']['source_outcome'].pop('contract_alignment'),
            lambda d:d['contract']['source_outcome']['contract_alignment'].update(request_sha256='0'*64),
        ):
            details=copy.deepcopy(self.f.details);transform(details)
            with patch.object(prepare,'owner_policy_web_intake',return_value=details),patch.object(helper,'native_publication_plan') as plan:
                with self.assertRaises(ValueError):self.qualify()
                plan.assert_not_called()
        self.assertEqual({p:p.read_bytes() for p in before},before)

    def test_actual_caller_rejects_semantic_authority_or_permission_drift_despite_valid_profile(self):
        import stokowski_prepare as prepare
        reader=prepare._owner_contract_impact_inputs
        for field in ('absent','getterSafety'):
            def changed(*args,**kwargs):
                records,context=reader(*args,**kwargs);records['contract']['fieldContract'][field]='incompatible behavior'
                return records,context
            with self.subTest(field=field),patch.object(prepare,'_owner_contract_impact_inputs',side_effect=changed),\
                 patch.object(helper,'native_publication_plan') as plan:
                with self.assertRaisesRegex(ValueError,'material_semantic_authority'):self.qualify()
                plan.assert_not_called()
        details=copy.deepcopy(self.f.details);details['contract']['source_outcome']['full_issue_contract']=True
        with patch.object(prepare,'owner_policy_web_intake',return_value=details),patch.object(helper,'native_publication_plan') as plan:
            with self.assertRaisesRegex(ValueError,'material_contract_alignment_required'):self.qualify()
            plan.assert_not_called()
        role=self.base['native_policy']['web_intake']['roles'][self.f.details['role']]
        descriptor=role.pop('contract_impact');details=copy.deepcopy(self.f.details);details['role_sha256']=helper.fingerprint(role)
        try:
            with patch.object(prepare,'owner_policy_web_intake',return_value=details),patch.object(helper,'native_publication_plan') as plan:
                with self.assertRaisesRegex(ValueError,'material_semantic_authority_required'):self.qualify()
                plan.assert_not_called()
        finally:role['contract_impact']=descriptor
        self.assertEqual(self.spec['javascript_profile']['tap_tests'],23)

    def test_protected_readers_recompute_original_semantics_candidate_and_alignment(self):
        c=self.qualify()['config'];cases=[
            lambda v:v['snapshot'].pop('web_intake_contract_alignment_inputs'),
            lambda v:v['snapshot']['web_intake_contract_alignment_inputs']['authority']['contract']['fieldContract'].update(absent='erase legacy'),
            lambda v:v['snapshot']['web_intake_contract_alignment_inputs']['authority']['contract']['fieldContract'].update(getterSafety='invoke getter'),
            lambda v:v['snapshot']['web_intake_contract_alignment_inputs']['details']['contract']['source_outcome']['contract_alignment'].update(request_sha256='0'*64),
            lambda v:v['snapshot']['web_intake_contract_alignment_inputs']['candidate']['context']['apps/web/src/record-policy.js'].update(sha256='0'*64),
            lambda v:v['snapshot']['web_intake_contract_alignment_inputs']['validation']['receipt'].update(child_tree_gone=False),
            lambda v:v['snapshot']['web_intake_contract_alignment']['binding'].update(request_sha256='0'*64),
        ]
        path=self.f.root/'tampered-material.json'
        script="import fs from 'node:fs';import assert from 'node:assert/strict';import {qualifyIntegrationAdmission} from './tools/delivery/github-app-publisher.mjs';const a=JSON.parse(fs.readFileSync(process.argv[1]));for(const c of a)assert.throws(()=>qualifyIntegrationAdmission(c));"
        changed=[]
        for change in cases:
            bad=copy.deepcopy(c);change(bad);changed.append(bad)
            with self.subTest(change=change),self.assertRaises(ValueError):installer._native_source_admission(bad)
        path.write_text(json.dumps(changed))
        node=subprocess.run(['/usr/bin/node','--input-type=module','-e',script,str(path)],cwd=ROOT,capture_output=True)
        self.assertEqual(node.returncode,0,node.stderr.decode())

    def test_missing_descriptor_reaches_common_guard_in_protected_publication_reader(self):
        import stokowski_web_intake as web
        c=self.qualify()['config'];role=c['native_policy']['web_intake']['roles'][self.f.details['role']]
        del role['contract_impact'];pin=helper.fingerprint(role)
        c['integration_admission']['native_origin']['web_intake']['role_sha256']=pin
        c['snapshot']['web_intake_contract_alignment_inputs']['details']['role_sha256']=pin
        c['binding']['policy_sha256']=helper.fingerprint(c['native_policy']);c['snapshot']['policy_sha256']=c['binding']['policy_sha256']
        c['integration_admission']['permission_sha256']=c['binding']['policy_sha256']
        c['binding']['publication']['qualification_sha256']=helper.fingerprint(c['snapshot'])
        c['integration_admission']['binding_sha256']=helper.fingerprint(c['binding'])
        with patch.object(web,'material_contract_alignment',wraps=web.material_contract_alignment) as guard:
            with self.assertRaisesRegex(helper.InvocationHold,'native_web_material_alignment'):
                installer._native_source_admission(c)
            guard.assert_called_once();self.assertEqual(guard.call_args.kwargs['phase'],'publication')
        path=self.f.root/'missing-descriptor.json';path.write_text(json.dumps(c))
        script="import fs from 'node:fs';import assert from 'node:assert/strict';import {qualifyIntegrationAdmission} from './tools/delivery/github-app-publisher.mjs';const c=JSON.parse(fs.readFileSync(process.argv[1]));assert.throws(()=>qualifyIntegrationAdmission(c));"
        node=subprocess.run(['/usr/bin/node','--input-type=module','-e',script,str(path)],cwd=ROOT,capture_output=True)
        self.assertEqual(node.returncode,0,node.stderr.decode())


if __name__=='__main__':unittest.main()
