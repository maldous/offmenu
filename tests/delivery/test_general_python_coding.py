"""Real retained qualification verification; native model transport is synthetic."""
import asyncio
import copy
import difflib
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import stokowski_adapter as adapter
import stokowski_prepare as prepare
from symphony_capacity import AdmissionError, Pool, digest
from stokowski.models import Issue


class GeneralPythonCodingTests(unittest.TestCase):
    def test_large_same_file_diffs_keep_all_hashes_and_fair_utf8_previews(self):
        paths=['tools/delivery/preview_'+str(n)+'.py' for n in range(16)]
        original={name:('old é🙂\n'*(20000 if n==0 else 600) if n<15 else 'old=1\n').encode()
            for n,name in enumerate(paths)}
        updated={name:('new 漢🙂\n'*(20000 if n==0 else 600) if n<15 else 'old=2\n').encode()
            for n,name in enumerate(paths)}
        for name,raw in original.items():(self.repo/name).write_bytes(raw)
        self.git('add','.');self.commit('large TASK');task=self.git('rev-parse','HEAD')
        for name,raw in updated.items():(self.repo/name).write_bytes(raw)
        self.git('add','.');self.commit('large CONTROL');control=self.git('rev-parse','HEAD')
        result=prepare._coding_source_comparison(dict(source_head=control),
            dict(checkout=str(self.repo),head=task),paths)
        self.assertEqual([item['path'] for item in result],sorted(paths))
        total=0;full_total=0
        for item in result:
            name=item['path'];preview=item['diff'].encode('utf-8');total+=len(preview)
            full=''.join(difflib.unified_diff(original[name].decode().splitlines(True),
                updated[name].decode().splitlines(True),fromfile='TASK/'+name,tofile='CONTROL/'+name)).encode()
            full_total+=len(full)
            self.assertEqual(item['task_sha256'],hashlib.sha256(original[name]).hexdigest())
            self.assertEqual(item['control_sha256'],hashlib.sha256(updated[name]).hexdigest())
            self.assertEqual(item['diff_bytes'],len(full))
            self.assertLessEqual(len(preview),4096);self.assertTrue(full.startswith(preview))
            self.assertEqual(item['diff_truncated'],len(full)>len(preview))
            if name!=paths[-1]:self.assertGreaterEqual(len(preview),4093)
            else:self.assertEqual(preview,full);self.assertFalse(item['diff_truncated'])
        self.assertGreater(full_total,65536);self.assertLessEqual(total,65536)

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve();self.repo=self.root/'source';self.repo.mkdir()
        self.runtime=self.root/'runtime';self.runtime.mkdir()
        self.code='tools/delivery/synthetic_unit.py'
        self.test='tests/delivery/test_synthetic_unit.py'
        self.target='test_synthetic_unit.SyntheticUnit.test_behavior'
        for name,body in ((self.code,'def behavior(): return 1\n'),(self.test,
            'import unittest\nclass SyntheticUnit(unittest.TestCase):\n    def test_behavior(self): self.assertEqual(1,1)\n')):
            path=self.repo/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(body)
        self.capacity=json.loads((prepare.SOURCE/'tools/delivery/capacity-policy.json').read_bytes())
        self.capacity['symphony']['pool_path']=str(self.root/'pool')
        self.write(self.repo/'tools/delivery/capacity-policy.json',self.capacity)
        self.write(self.runtime/'capacity-policy.json',self.capacity)
        self.git('init','-b','bugfix/general-source');self.git('add','.');self.commit('TASK')
        self.task_head=self.git('rev-parse','HEAD')
        (self.repo/self.code).write_text('def behavior(): return 2\n')
        self.git('add','.');self.commit('CONTROL')
        self.control_head=self.git('rev-parse','HEAD')
        self.owner='00000000-0000-4000-8000-000000000901'
        self.issue=Issue(id='00000000-0000-4000-8000-000000000801',identifier='UIF-801',title='Synthetic code gap',state='Todo')
        self.heavy=self.capacity['symphony']['default_resources']
        self.coding=dict(states=['Todo','In Progress'],assignee_ids=[self.owner],allow_unassigned=True,
            allowed_files=[self.code,self.test],resources=self.heavy,timeout_seconds=30,
            source_outcome=dict(full_issue_contract=False))
        self.policy=dict(schema='offmenu-owner-policy-intake/1',owner=self.owner,source_head=self.control_head,
            source_branch='bugfix/general-source',coordinator_runtime=str(self.runtime),expires_at=time.time()+300,
            resource_ceiling=self.heavy,installation={},contracts={},provider_requirements=dict(
                requested_model=adapter.MODEL,requested_effort='medium',route='codex-chatgpt',session_ceiling=64,
                max_age_seconds=300,checked_at_max_future_skew_seconds=5),workclass=dict(
                assignee_id=self.owner,project_ids=[adapter.PROJECT],allowed_files=sorted(prepare.OWNER_CODE_FILES),
                max_files=4,resources=self.capacity['symphony']['resource_profiles']['light'],timeout_seconds=30,
                acceptance=prepare.OWNER_CODE_ACCEPTANCE,selection_label='',coding=self.coding,
                discovery=dict(states=['Backlog','In Review'],assignee_ids=[self.owner],allow_unassigned=True,
                    read_files=[self.code,self.test])))
        self.config=dict(owner=self.owner,source_head=self.control_head,runtime_root=str(self.root))
        self.seal()
        self.source=dict(head=self.task_head,branch='bugfix/general-source',checkout=str(self.repo))
        self.current=SimpleNamespace(config=self.config,runtime=self.runtime,owner_custody=True,
            read_only=False,stopping=False,entries={},state={},guard=lambda:None,private=lambda p:Path(p),
            catalog_bytes=lambda:b'{"version":1,"entries":[]}')
        self.current.save=lambda:self.write(self.runtime/'current-owner.json',self.current.state)
        self.current.save();self.current._qualification_boundary=self.complete_qualification
        self.current._qualification_readiness=lambda *args,**kwargs:None
        self.remote=dict(id=self.issue.id,identifier=self.issue.identifier,title=self.issue.title,description='Exact synthetic behavior',
            project=dict(id=adapter.PROJECT),state=dict(name='Todo'),assignee=None,delegate=None,labels=dict(nodes=[]),
            inverseRelations=dict(nodes=[]),team=dict(id='00000000-0000-4000-8000-000000000902',
                states=dict(nodes=[dict(id='00000000-0000-4000-8000-000000000903',name='Done',type='completed')])))
        remote=self.remote
        class Client:
            async def _graphql(self,*args):return dict(issue=copy.deepcopy(remote))
        self.client=Client()
        self.enterContext(patch.object(prepare,'SOURCE',self.repo))
        self.enterContext(patch.object(adapter,'protected_owner_bytes',side_effect=lambda path:Path(path).read_bytes()))
        self.enterContext(patch.object(prepare,'owner_policy_task_source',return_value=self.source))
        self.enterContext(patch.object(adapter,'clone_current_workspace',side_effect=lambda source,path,*args:path.mkdir(parents=True)))
        self.publication=self.enterContext(patch.object(prepare,'owner_policy_artifacts',side_effect=AdmissionError('synthetic_publication_boundary')))

    def write(self,path,value):
        path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(prepare._publication_bytes(value))

    def git(self,*args):
        return subprocess.check_output(['git','-C',str(self.repo),*args],stderr=subprocess.DEVNULL,text=True).strip()

    def commit(self,message):
        self.git('-c','user.name=Synthetic','-c','user.email=fixture@example.invalid','-c','commit.gpgsign=false','commit','-m',message)

    def seal(self):
        path=self.root/'owner-policy.json';self.write(path,self.policy)
        self.config['owner_intake_policy']=dict(path=str(path),sha256=adapter.file_sha(path))

    def candidate(self):
        return asyncio.run(prepare.owner_policy_candidate(self.current,self.client,self.issue,dict(project_id=adapter.PROJECT)))

    def complete_qualification(self,record,limits,authority):
        spec=adapter.read_record(authority['qualification']['path']);workspace=Path(spec['workspace'])
        directory=workspace/'qualification-runtime';directory.mkdir()
        record['qualification_intent']=dict(spec=authority['qualification'])
        binding=dict(branch=spec['branch'],head=spec['head'],owner=self.owner,write_roots=[spec['output']],
            resources=spec['resources'],task_sha256=digest(spec))
        lease='qualification-'+digest(dict(runtime=str(self.runtime),reference=record['reference']))[:48]
        pool=Pool(self.root/'pool',self.capacity)
        pool.admit(lease,binding,dict(route='codex-chatgpt',available=True,checked_at=time.time(),session_ceiling=64),
            dict(cpu_millis=31000,available_memory_bytes=60*1024**3,available_disk_bytes=200*1024**3))
        self.write(directory/'intent.json',dict(lease=lease,binding=binding))
        plan=dict(schema='offmenu-owner-policy-plan/1',issue_id=self.issue.id,source_head=self.task_head,
            rights='source-only-synthetic',scope=[self.code],input_paths=[],purpose='Synthetic',behavior='Synthetic gap',check=self.target)
        output=dict(schema='offmenu-qualification-proposal/1',proposal=json.dumps(plan),missing_inputs=[])
        self.write(workspace/spec['output'],output)
        self.write(directory/'result.json',dict(lease=lease,origin='native-qualification',status='succeeded',child_tree_gone=True,
            exit_code=0,turn_completed=True,requested_model=adapter.MODEL,requested_effort='medium',provider_route='codex-chatgpt',
            authority='proposal-only',proposal=output,output_sha256=adapter.file_sha(workspace/spec['output'])))
        pool.finish(lease,True,'succeeded');self.current.save()
        raise AdmissionError('synthetic_native_qualification_completed')

    def test_finished_original_qualification_contract_postcoding_and_refusals(self):
        # Existing metadata-only hold gets fresh sealed authority without erasing its source.
        prior=dict(issue_id=self.issue.id,status='held',reason='intake_reference_missing',required_actor=self.owner,
            required_input='fresh owner-qualified private authority and exact accepted scope/handoff')
        self.current.state['intake']={self.issue.identifier:copy.deepcopy(prior)}
        with self.assertRaisesRegex(AdmissionError,'synthetic_publication_boundary'):self.candidate()
        record=self.current.state['intake'][self.issue.identifier]
        self.assertEqual(record['prior_observation'],prior)
        contract=prepare.owner_policy_contract(self.config,self.policy,self.issue.identifier)
        self.assertIsNone(contract['assignee_id']);self.assertEqual(contract['resources'],self.heavy)
        self.assertFalse(contract['source_outcome']['full_issue_contract']);self.assertIsNone(contract['source_outcome']['done_state_id'])
        spec,_=prepare.owner_qualification_spec(self.config,self.policy,record['selection'])
        self.assertIn('TASK/'+self.code,spec['prompt']);self.assertIn('CONTROL/'+self.code,spec['prompt'])
        self.assertIn('return 2',spec['prompt']);self.assertIn('Do not reimplement',spec['prompt'])
        self.assertNotEqual(spec['resources'],contract['resources'])
        self.assertEqual(prepare.owner_policy_validation_targets(self.config,self.issue.identifier,candidate_root=self.repo),[self.target])
        task=dict(issue_id=self.issue.id,owner=self.owner,allowed_paths=contract['scope'],acceptance=contract['acceptance'],resources=self.heavy)
        self.current.context=lambda *args,**kwargs:(self.runtime,dict(project_id=adapter.PROJECT,tasks={self.issue.identifier:task}),self.repo)
        _,same,selected=adapter.CurrentWork.postcoding_contract(self.current,self.issue.identifier)
        self.assertEqual(same,contract);self.assertEqual(selected['validation_scope'],sorted([self.code,self.test]))
        from stokowski_operations import unit_targets
        unit_targets(selected['validation_targets'],selected['validation_scope'])
        directory=Path(spec['workspace'])/'qualification-runtime'
        output_path=Path(spec['workspace'])/spec['output'];result_path=directory/'result.json'
        original_output=output_path.read_bytes();original_result=result_path.read_bytes()
        for change in (dict(scope=['tools/delivery/foreign_unit.py']),dict(check='test_foreign_unit.Case.test_behavior')):
            output=json.loads(original_output);plan=json.loads(output['proposal']);plan.update(change)
            output['proposal']=json.dumps(plan);self.write(output_path,output)
            result=json.loads(original_result);result.update(proposal=output,output_sha256=adapter.file_sha(output_path))
            self.write(result_path,result)
            with self.assertRaisesRegex(AdmissionError,'outside_delegation'):
                prepare.owner_policy_contract(self.config,self.policy,self.issue.identifier)
        output_path.write_bytes(original_output);result_path.write_bytes(original_result)
        (self.repo/self.test).write_text('import unittest\nclass SyntheticUnit(unittest.TestCase): pass\n')
        with self.assertRaisesRegex(AdmissionError,'ast_target'):
            prepare.owner_policy_validation_targets(self.config,self.issue.identifier,candidate_root=self.repo)
        # Native proof, not a bare plausible plan or a finished-looking JSON result.
        pool=Pool(self.root/'pool',self.capacity)
        with pool._transaction() as db:db.execute("UPDATE leases SET status='uncertain'")
        with self.assertRaisesRegex(AdmissionError,'receipt_or_missing_inputs'):
            prepare.owner_policy_contract(self.config,self.policy,self.issue.identifier)

    def test_review_discovery_owners_foreign_scope_and_legacy_finite(self):
        self.remote['assignee']=dict(id='00000000-0000-4000-8000-000000000999')
        with self.assertRaisesRegex(AdmissionError,'contract_missing'):self.candidate()
        self.remote['assignee']=None;self.remote['delegate']=dict(id=self.owner)
        with self.assertRaisesRegex(AdmissionError,'tracker_binding'):self.candidate()
        self.remote['delegate']=None;self.remote['state']['name']='In Review'
        with self.assertRaisesRegex(AdmissionError,'discovery_only'):self.candidate()
        with self.assertRaisesRegex(AdmissionError,'discovery_only'):
            prepare.owner_policy_contract(self.config,self.policy,self.issue.identifier)
        self.publication.assert_not_called()
        self.remote['state']['name']='Todo'
        self.current.state=dict(tasks={self.issue.identifier:dict(native_review=dict(status='unknown'))},
            intake={self.issue.identifier:dict(issue_id=self.issue.id,status='held',reason='intake_reference_missing',
                required_actor=self.owner,required_input='fresh owner-qualified private authority and exact accepted scope/handoff')})
        held=copy.deepcopy(self.current.state)
        with self.assertRaisesRegex(AdmissionError,'input_drift'):self.candidate()
        self.assertEqual(self.current.state,held)
        bad=copy.deepcopy(self.policy);bad['workclass']['coding']['allowed_files']=['src/offmenu/private.py']
        self.write(self.root/'bad.json',bad)
        cfg=dict(self.config,owner_intake_policy=dict(path=str(self.root/'bad.json'),sha256=adapter.file_sha(self.root/'bad.json')))
        with self.assertRaisesRegex(AdmissionError,'owner_policy_binding'):prepare.owner_intake_policy(cfg)
        # Existing finite contract authority is unchanged and needs no new class marker.
        finite=dict(issue_id='original-finite-contract')
        self.policy['contracts'][self.issue.identifier]=finite
        self.assertIs(prepare.owner_policy_contract(self.config,self.policy,self.issue.identifier),finite)
        self.assertIsNone(prepare.owner_policy_coding_class(self.config,self.policy,self.issue.identifier))
