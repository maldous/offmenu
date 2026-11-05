"""Direct current V1 grants/templates. Synthetic private custody; no live effects."""
import copy
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import native_harness_linear as linear
import stokowski_prepare as prepare
from native_harness_contract import fingerprint
from symphony_capacity import AdmissionError
import test_stokowski_current_dispatch as dispatch_fixtures
import test_native_harness_linear as linear_fixtures


class CanonicalV1GrantTests(unittest.TestCase):
    def policy(self):
        producer=dict(kind='code-test',source_path='tools/delivery/native_harness_linear.py',source_sha256='a'*64)
        first=dict(parent_role='native-coding-v1',project_id=linear_fixtures.PROJECT,
            team_id=linear_fixtures.planner_fixtures.TEAM,producer=producer,
            scope=['tools/delivery/example.py'],rights='source-only-synthetic',
            acceptance=['Independent focused validation and source review.'])
        second=copy.deepcopy(first);second['project_id']='22222222-2222-4222-8222-222222222222'
        third=copy.deepcopy(first);third.update(scope=['apps/web/src/model.js'],web_role='identity-basis',
            initial_state=dict(id='33333333-3333-4333-8333-333333333333',name='Todo',type='unstarted'))
        return dict(version=1,grants=[first,second,third])

    def test_direct_v1_three_ordered_role_grants_are_preserved_without_conversion(self):
        value=self.policy();original=copy.deepcopy(value)
        result=linear.validate_new_work_policy(value)
        self.assertEqual(value,original);self.assertEqual(result,original)
        self.assertIsNot(result,value)
        self.assertEqual([g['project_id'] for g in result['grants']],
                         [g['project_id'] for g in original['grants']])
        self.assertTrue(all('parent_id' not in g for g in result['grants']))

    def test_old_parent_selector_unsupported_versions_and_self_widening_are_refused(self):
        for fault in ('parent','mixed','role','version','bool','rights','path','producer','webstate','overlap'):
            value=self.policy();grant=value['grants'][0]
            if fault=='parent':grant['parent_id']=linear_fixtures.ISSUE;grant.pop('parent_role')
            elif fault=='mixed':grant['parent_id']=linear_fixtures.ISSUE
            elif fault=='role':grant['parent_role']='*'
            elif fault=='version':value['version']=2
            elif fault=='bool':value['version']=True
            elif fault=='rights':grant['rights']='production'
            elif fault=='path':grant['scope']=['tools/*']
            elif fault=='producer':grant['producer']['source_sha256']='invalid'
            elif fault=='webstate':value['grants'][2]['initial_state']['name']='Backlog'
            else:value['grants'].append(copy.deepcopy(grant))
            with self.subTest(fault=fault),self.assertRaises(linear.LinearEffectHold):
                linear.validate_new_work_policy(value)
    def test_existing_outer_v1_owner_policy_reads_current_nested_v1_and_preserves_bytes(self):
        import time
        import stokowski_adapter as adapter
        import stokowski_worker as worker
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);config=dict(owner='canonical-owner',source_head='a'*40,runtime_root=str(root))
            resources=dict(cpu_millis=1000,memory_bytes=1610612736,io_slots=1,output_bytes=536870912)
            grant=dict(parent_role='native-coding-v1',project_id=prepare.PROJECT,
                team_id=linear_fixtures.planner_fixtures.TEAM,
                producer=dict(kind='agent',source_path='tools/delivery/stokowski_worker.py',source_sha256='b'*64),
                scope=['tests/delivery/test_canonical_v1_current_intake.py'],rights='source-only-synthetic',
                acceptance=['Independent validation and exact source review.'])
            contract=dict(issue_id=linear_fixtures.ISSUE,project_id=prepare.PROJECT,purpose='Synthetic source check',
                scope=grant['scope'],input_paths=[],acceptance=grant['acceptance'],prompt='Synthetic source check',
                timeout_seconds=30,resources=resources,dependencies=[],assignee_id=None)
            policy=dict(schema='offmenu-owner-policy-intake/1',owner=config['owner'],source_head=config['source_head'],
                source_branch='feature/canonical-v1',coordinator_runtime=str(root),expires_at=time.time()+60,
                resource_ceiling=resources,provider_requirements=dict(requested_model=worker.MODEL,requested_effort='medium',
                    route='codex-chatgpt',session_ceiling=1,max_age_seconds=60,checked_at_max_future_skew_seconds=0),
                installation={},contracts={'UIF-161':contract},new_work=dict(version=1,grants=[grant]))
            path=root/'current-owner-policy.json';raw=json.dumps(policy,sort_keys=True).encode();path.write_bytes(raw)
            config['owner_intake_policy']=dict(path=str(path),sha256=hashlib.sha256(raw).hexdigest())
            with patch.object(adapter,'protected_owner_bytes',side_effect=lambda p:Path(p).read_bytes()):
                self.assertEqual(prepare.owner_intake_policy(config),policy)
                self.assertEqual(path.read_bytes(),raw)
                wrong=copy.deepcopy(policy);wrong['new_work']['version']=2
                invalid=json.dumps(wrong,sort_keys=True).encode();path.write_bytes(invalid)
                config['owner_intake_policy']['sha256']=hashlib.sha256(invalid).hexdigest()
                with self.assertRaisesRegex(AdmissionError,'owner_policy_new_work'):
                    prepare.owner_intake_policy(config)



class CanonicalV1ActualParentTests(unittest.TestCase):
    """Actual CurrentWork gate/context; only protected policy/owner custody mocked."""
    select_parent=linear_fixtures.ReusableAdmittedParentTests.select_parent
    pin=linear_fixtures.ReusableAdmittedParentTests.pin

    def setUp(self):
        self.linear=linear
        self.fixture=dispatch_fixtures.CurrentDispatchTests(methodName='runTest')
        self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        self.parents=[self.fixture.bound_gate(321),self.fixture.bound_gate(322)]
        self.current=self.fixture.current;self.owner=self.current.config['owner']
        self.project=self.current.route['project_id'];self.team=linear_fixtures.planner_fixtures.TEAM
        source='tools/delivery/stokowski_adapter.py'
        self.producer=dict(kind='code-test',source_path=source,source_sha256=self.current.config['source_sha256'][source])
        # Fresh current requirements, not a mutated/relabelled historical policy.
        self.grant=dict(parent_role='native-coding-v1',project_id=self.project,team_id=self.team,
            producer=self.producer,scope=[source],rights='source-only-synthetic',
            acceptance=['Independent focused validation and source review.'])
        self.policy=dict(new_work=dict(version=1,grants=[copy.deepcopy(self.grant)]))
        self.enterContext(patch.object(linear,'_source_policy',side_effect=lambda current:self.policy))
        from stokowski_adapter import CurrentWork
        def selected(identifier):
            with patch.object(self.current,'owner_custody',{'fixture':'qualified owner'}):
                return CurrentWork._native_harness_selection(self.current,identifier)
        self.enterContext(patch.object(self.current,'_native_harness_selection',side_effect=selected))

    def test_one_current_v1_role_policy_serves_two_actual_admitted_parents_without_effects(self):
        before=fingerprint(self.policy);ids=[]
        for index in (0,1):
            unit=self.select_parent(index);ids.append(self.action['proposal']['parent_id'])
            self.assertEqual(unit['issue_id'],self.parents[index][0].id)
            self.assertEqual(self.action['proposal']['parent_id'],unit['issue_id'])
            self.assertEqual(fingerprint(self.policy),before)
        self.assertEqual(len(set(ids)),2)

    def test_unadmitted_or_wrong_owner_unit_source_cannot_claim_role(self):
        self.select_parent(0)
        for changed in (replace(self.bound,owner='foreign'),replace(self.bound,unit_sha256='0'*64)):
            with self.subTest(changed=changed),self.assertRaises(linear.LinearEffectHold):
                linear._admitted_native_parent(self.current,changed,self.packet['handoff'])
        with self.assertRaisesRegex(linear.LinearEffectHold,'new_work_native_parent_source'):
            self.select_parent(0,source_base='e'*40)
        self.current.entries.pop(self.issue.identifier)
        with self.assertRaisesRegex(linear.LinearEffectHold,'new_work_native_parent_admission'):
            linear._admitted_native_parent(self.current,self.bound,self.packet['handoff'])


class CanonicalV1ReviewPreflightTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);repo=self.root/'product';repo.mkdir()
        subprocess.check_call(['/usr/bin/git','init','-q',str(repo)])
        import stokowski_operations as operations
        import stokowski_worker as worker
        import native_publisher_invocation as publisher
        self.worker=worker
        pins={name:prepare.file_sha(prepare.SOURCE/name) for name in (
            'tools/delivery/stokowski_operations.py','tools/delivery/stokowski_worker.py',
            'tools/delivery/native_publisher_invocation.py')}
        config=dict(owner='canonical-owner',source_head='a'*40,source_sha256=pins,installation_sha256='b'*64)
        resources=dict(cpu_millis=1000,memory_bytes=1610612736,io_slots=1,output_bytes=536870912)
        self.current=SimpleNamespace(config=config,runtime=self.root,owner_custody=dict(python_sha256='c'*64),
                                     private=lambda path:Path(path).relative_to(self.root))
        self.scope=['tests/delivery/test_canonical_v1_current_intake.py']
        self.policy=dict(workclass=dict(allowed_files=self.scope,resources=resources,project_ids=[prepare.PROJECT]))
        self.template=dict(schema='native-review-template-v1',role='native-review-read-only',owner=config['owner'],
            reviewer_owner='independent-owner',project_id='derived',source_root='derived',resources='derived',acceptance='derived',
            validation_receipt_name='validation-receipt.json',provider='codex-chatgpt',model=worker.MODEL,effort='medium',
            timeout_seconds=30,require_stopped_child=True,
            producer=dict(git_author=dict(name='Fixture',email='fixture@example.invalid'),source_repository=str(repo)),
            **{k:copy.deepcopy(config[k]) for k in ('source_head','source_sha256','installation_sha256')})
        self.bind()
        self.policy['delivery_tail']=dict(version=1,owner=config['owner'],controller_runtime=str(self.root),
            source_head=config['source_head'],review_template_sha256=config['native_review_template']['sha256'],
            python_sha256='c'*64,project_ids=[prepare.PROJECT],profiles={'delivery-unit-focused':dict(allowed_paths=self.scope)})

    def bind(self):
        path=self.root/'current-template.json';raw=json.dumps(self.template,sort_keys=True).encode();path.write_bytes(raw);path.chmod(0o600)
        self.current.config['native_review_template']=dict(path=str(path),sha256=hashlib.sha256(raw).hexdigest())
        if 'delivery_tail' in self.policy:
            self.policy['delivery_tail']['review_template_sha256']=self.current.config['native_review_template']['sha256']

    def test_current_generic_v1_static_inputs_reach_supported_preflight(self):
        original=copy.deepcopy(self.template)
        result=prepare.owner_policy_delivery_preflight(self.current,self.policy,'UIF-161')
        self.assertEqual(result['status'],'supported');self.assertEqual(result['profile'],'delivery-unit-focused')
        self.assertEqual(self.template,original)
        self.assertFalse(set(result)&{'outputs','lease','job','review_verdict','effect'})

    def test_old_template_foreign_source_reviewer_producer_and_unstopped_refuse_before_effect(self):
        original=copy.deepcopy(self.template)
        for change in ({'schema':'native-review-template-v2'},{'source_head':'d'*40},
                       {'reviewer_owner':'canonical-owner'},{'require_stopped_child':False},
                       {'project_id':'another-project'},{'producer':{}},{'provider':'other'},
                       {'validation_receipt_name':'unproduced.json'}):
            self.template=dict(original,**change);self.bind();effects=[]
            with self.subTest(change=change),self.assertRaises(prepare.DeliveryPreflightHold):
                prepare.owner_policy_delivery_preflight(self.current,self.policy,'UIF-161');effects.append('forbidden')
            self.assertEqual(effects,[])


if __name__=='__main__':unittest.main()
