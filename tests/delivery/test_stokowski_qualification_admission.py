"""Isolated actual Pool/Git; no provider, worker process or live state."""
import asyncio
import ast
from contextlib import ExitStack, nullcontext
from contextlib import contextmanager
import copy
import errno
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import MethodType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools/delivery'))
import stokowski_adapter as adapter
import stokowski_prepare as prepare
import stokowski_worker as worker
import symphony_capacity as capacity
import symphony_launch
import coding_child_launch as confinement
import test_stokowski_current_dispatch as fixtures
from stokowski.orchestrator import MultiOrchestrator
from symphony_workspace import checkpoint

REAL_POPEN=subprocess.Popen


class QualificationAdmissionTests(unittest.TestCase):
    def test_actual_coding_producer_bypasses_discovery_recovery_and_reaches_existing_consumer(self):
        team='00000000-0000-4000-8000-000000000950';done='00000000-0000-4000-8000-000000000951'
        coding=dict(states=['Todo'],assignee_ids=['fixture-owner'],allow_unassigned=False,
            allowed_files=['README.md'],resources=self.resources,timeout_seconds=5,
            source_outcome=dict(full_issue_contract=False))
        policy=dict(schema='offmenu-owner-policy-intake/1',owner=self.authority['owner'],source_head='c'*40,
            coordinator_runtime=str(self.runtime),contracts={},workclass=dict(assignee_id='fixture-owner',
                project_ids=[adapter.PROJECT],selection_label='',allowed_files=['README.md'],resources=self.resources,
                acceptance=['Synthetic qualification'],timeout_seconds=5,coding=coding,
                discovery=dict(states=['In Review'],assignee_ids=[],allow_unassigned=True,read_files=['README.md'])))
        ref=dict(path='/etc/offmenu/coding-policy.json',sha256=hashlib.sha256(json.dumps(policy).encode()).hexdigest())
        self.current.config['owner_intake_policy']=ref
        selection=dict(identifier=self.issue.identifier,issue_id=self.issue.id,project_id=adapter.PROJECT,
            assignee_id='fixture-owner',dependencies=[],title='Fixture',description='Source only',state='Todo',
            coding_class_sha256=capacity.digest(coding),source_outcome=dict(full_issue_contract=False,
                team_id=team,done_state_id=None,description_sha256=hashlib.sha256(b'Source only').hexdigest()))
        source=dict(head=self.spec['head'],branch=self.spec['branch'],checkout=str(self.workspace))
        with patch.object(prepare,'owner_policy_task_source',return_value=source), \
             patch.object(prepare,'_coding_source_comparison',return_value=[]):
            produced,authority=prepare.owner_qualification_spec(self.current.config,policy,selection)
            discovery_selection={k:v for k,v in selection.items() if k not in ('coding_class_sha256','source_outcome')}
            discovery_selection.update(discovery_only=True,assignee_id=None,state='In Review')
            discovery,_=prepare.owner_qualification_spec(self.current.config,policy,discovery_selection)
        self.assertNotIn('Root-sealed CONTROL head:',produced['prompt'])
        self.assertIn('Accepted TASK head: '+source['head']+'. CONTROL head: '+'c'*40+'.',produced['prompt'])
        self.assertIn('Root-sealed CONTROL head: '+'c'*40+'.',discovery['prompt'])
        candidate=Path(produced['workspace']);adapter.qualification_mkdirs(self.root,candidate.parent)
        self.workspace.rename(candidate);self.workspace=candidate;self.spec=produced;self.authority=authority
        Path(authority['qualification']['path']).write_bytes(prepare._publication_bytes(produced))
        self.current._private_pin=MethodType(adapter.CurrentWork._private_pin,self.current)
        self.reference='owner-policy:'+ref['sha256']+':'+self.issue.identifier
        self.record.update(reference=self.reference,owner_policy=ref,selection=selection,authority=authority,issue_id=self.issue.id)
        child=SimpleNamespace(pid=os.getpid()+100000,poll=lambda:0,wait=Mock())
        with patch.object(adapter.subprocess,'Popen',return_value=child),patch.object(capacity,'host_snapshot',return_value=self.host):
            with self.assertRaisesRegex(capacity.AdmissionError,'qualification_proposal_pending'):
                self.boundary(self.record,{'resources':self.resources},authority)
        directory=Path(self.record['qualification_intent']['directory']);intent=self.record['qualification_intent']
        lease=intent['reservation']['lease']
        checkpoint(directory/'worker-start.json',dict(lease=lease,pid=child.pid,parent_pid=os.getpid(),
            intent_sha256=intent['reservation']['intent_sha256']))
        core=dict(schema='offmenu-qualification-proposal/1',proposal='Bounded coding qualification',missing_inputs=['Exact coding inputs'])
        checkpoint(candidate/produced['output'],core)
        result=dict(status='succeeded',origin='native-qualification',lease=lease,child_tree_gone=True,exit_code=0,
            turn_completed=True,requested_model=adapter.MODEL,requested_effort='medium',provider_route='codex-chatgpt',
            authority='proposal-only',output_sha256=adapter.file_sha(candidate/produced['output']),proposal=core)
        checkpoint(directory/'result.json',result)
        capacity.Pool(self.policy['symphony']['pool_path'],self.policy).finish(lease,True,'succeeded')
        remote=dict(id=self.issue.id,identifier=self.issue.identifier,title='Fixture',description='Source only',
            state={'name':'Todo'},project={'id':adapter.PROJECT},assignee={'id':'fixture-owner'},delegate=None,
            labels={'nodes':[]},inverseRelations={'nodes':[]},team={'id':team,'states':{'nodes':[
                {'id':done,'name':'Done','type':'completed'}]}})
        client=SimpleNamespace(_graphql=AsyncMock(return_value={'issue':remote}))
        with patch.object(self.current,'_qualification_terminal_evidence',side_effect=AssertionError('discovery-only validator')), \
             patch.object(prepare,'owner_intake_policy',return_value=policy),patch.object(prepare,'owner_policy_permit'), \
             patch.object(prepare,'owner_policy_task_source',return_value=source), \
             patch.object(prepare,'_coding_source_comparison',return_value=[]), \
             patch.object(prepare,'owner_policy_contract',wraps=prepare.owner_policy_contract) as consumer:
            self.assertIsNone(self.current.recover_qualification(self.issue.identifier))
            with self.assertRaisesRegex(capacity.AdmissionError,'owner_policy_qualification_receipt_or_missing_inputs'):
                asyncio.run(prepare.owner_policy_candidate(self.current,client,self.issue,{'project_id':adapter.PROJECT}))
            consumer.assert_called_once()  # Genuine pre-existing strict consumer, not a stub.
            # Applicability also precedes coding prelaunch status parsing; the
            # unchanged existing consumer still owns all receipt validation.
            self.record['qualification_result']['record'].update(status='failed',child_started=False,
                error_type='ConfinementError',launch_classification='confinement-prelaunch-refusal')
            self.assertIsNone(self.current.recover_qualification(self.issue.identifier))
            self.current.config['owner_intake_policy']=dict(path='/etc/offmenu/new.json',sha256='b'*64)
            self.assertEqual(self.current.recover_qualification(self.issue.identifier)['kind'],'unsupported-migration')

    def test_qualified_writable_startup_preserves_old_stop_reader_keeps_original(self):
        fixture=fixtures.CurrentDispatchTests('test_native_qualification_intent_once_readonly_proposal_no_approval')
        fixture.setUp();self.addCleanup(fixture.doCleanups)
        state=adapter.read_record(fixture.current.state_path)
        state.update(stopped=True,fatal='old source failure',pid=99999,process_start='old-start')
        checkpoint(fixture.current.state_path,state);original=fixture.current.state_path.read_bytes()
        with patch.object(adapter.CurrentWork,'guard',side_effect=capacity.AdmissionError('unqualified source')):
            with self.assertRaisesRegex(capacity.AdmissionError,'unqualified source'):
                adapter.CurrentWork(fixture.runtime)
        self.assertEqual(fixture.current.state_path.read_bytes(),original)
        reader=adapter.CurrentWork(fixture.runtime,read_only=True,qualification_only=True)
        self.assertTrue(reader.state['stopped']);self.assertEqual(reader.state['fatal'],'old source failure')
        self.assertEqual(fixture.current.state_path.read_bytes(),original)
        writer=adapter.CurrentWork(fixture.runtime)
        self.assertFalse(writer.state['stopped']);self.assertNotIn('fatal',writer.state)
        previous=writer.state['owner_stop_history'][-1]
        self.assertEqual(previous['pid'],99999);self.assertEqual(previous['process_start'],'old-start')
        self.assertTrue(previous['stopped']);self.assertEqual(previous['fatal'],'old source failure')

    def recovery_fixture(self, *, status='failed', envelope=True, prelaunch=False):
        self.reference='owner-policy:'+'a'*64+':'+self.issue.identifier
        selection=dict(identifier=self.issue.identifier,issue_id=self.issue.id,project_id=adapter.PROJECT,
            assignee_id=None,dependencies=[],state='In Review',discovery_only=True,title='Fixture',description='Source only')
        self.spec['prompt']='Root-sealed CONTROL head: '+'c'*40+'. Accepted TASK source head: '+self.spec['head']+'. Requested metadata: '+json.dumps(selection,sort_keys=True)
        spec_path=Path(self.authority['qualification']['path']);checkpoint(spec_path,self.spec)
        self.authority.update(issue_id=self.issue.id,project_id=adapter.PROJECT,
            qualification=dict(path=str(spec_path),sha256=adapter.file_sha(spec_path)))
        old_policy=dict(schema='offmenu-owner-policy-intake/1',owner=self.authority['owner'],
            coordinator_runtime=str(self.runtime),source_head='c'*40,workclass=dict(resources=self.resources,
                project_ids=[adapter.PROJECT],discovery=dict(states=['Todo','In Review'],assignee_ids=[],allow_unassigned=True)))
        policy_raw=json.dumps(old_policy).encode()
        old_ref=dict(path='/etc/offmenu-stokowski-current/fixture-policy.json',sha256=hashlib.sha256(policy_raw).hexdigest())
        # Reference identity is derived from the sealed policy, never prose.
        self.reference='owner-policy:'+old_ref['sha256']+':'+self.issue.identifier
        self.record.update(reference=self.reference,issue_id=self.issue.id,selection=selection,owner_policy=old_ref)
        self.current.config['owner_intake_policy']=old_ref
        self.current._private_pin=MethodType(adapter.CurrentWork._private_pin,self.current)
        pid=os.getpid()+100000
        child=SimpleNamespace(pid=pid,poll=lambda:0,wait=Mock())
        with patch.object(adapter.subprocess,'Popen',return_value=child),patch.object(capacity,'host_snapshot',return_value=self.host):
            with self.assertRaisesRegex(capacity.AdmissionError,'qualification_proposal_pending'):
                self.boundary(self.record,{'resources':self.resources},self.authority)
        directory=Path(self.record['qualification_intent']['directory'])
        reservation=self.record['qualification_intent']['reservation'];lease=reservation['lease']
        checkpoint(directory/'worker-start.json',dict(lease=lease,pid=pid,parent_pid=os.getpid(),intent_sha256=reservation['intent_sha256']))
        result=dict(status=status,origin='native-qualification',lease=lease,child_tree_gone=True,
            session_id='fixture-session',turn_completed=True,exit_code=0,reason='qualification_output_schema',
            requested_model=adapter.MODEL,resolved_model=None,resolution_status='unknown')
        result.update(requested_effort='medium',provider_route='codex-chatgpt',authority='proposal-only',accepted_delivery=False)
        core=dict(schema='offmenu-qualification-proposal/1',proposal='Discovery, never coding authority',missing_inputs=['Exact review contract'])
        raw=dict(core,**{key:selection[key] for key in ('identifier','issue_id','project_id','assignee_id','dependencies')}) if envelope else core
        if prelaunch:
            result.update(child_started=False,error_type='ConfinementError',launch_classification='confinement-prelaunch-refusal',
                reason='confinement_runtime_owner',exit_code=None)
        else:
            output=directory/'attempts'/'qualification'/'final-message.txt';output.parent.mkdir(parents=True)
            checkpoint(output,raw)
            (directory/'stdout.jsonl').write_text(json.dumps(dict(type='thread.started',thread_id='fixture-session'))+'\n'+
                json.dumps(dict(type='turn.completed'))+'\n')
        if status=='succeeded':
            checkpoint(self.workspace/self.spec['output'],core)
            result.update(output_sha256=adapter.file_sha(self.workspace/self.spec['output']),proposal=core)
        checkpoint(directory/'result.json',result)
        self.record['qualification_result']=dict(path=str(directory/'result.json'),sha256=adapter.file_sha(directory/'result.json'),record=result)
        pool=capacity.Pool(self.policy['symphony']['pool_path'],self.policy)
        if status!='uncertain':pool.finish(lease,True,'succeeded' if status=='succeeded' else 'failed')
        return directory,policy_raw,core,pool

    def test_versioned_discovery_migration_preserves_failed_originals_and_is_idempotent(self):
        directory,policy_raw,core,pool=self.recovery_fixture()
        originals={p:p.read_bytes() for p in (directory/'intent.json',directory/'worker-start.json',directory/'result.json',
            directory/'stdout.jsonl',directory/'attempts/qualification/final-message.txt')}
        with patch.object(adapter,'protected_owner_bytes',return_value=policy_raw), \
             patch.object(capacity.Pool,'finish',side_effect=AssertionError('no Pool rewrite')), \
             patch.object(capacity.Pool,'admit',side_effect=AssertionError('no model rerun')), \
             patch.object(worker,'supervise',side_effect=AssertionError('no model')):
            first=self.current.recover_qualification(self.issue.identifier)
            self.assertEqual(first['kind'],'derived-discovery-only')
            pin=self.record['qualification_derived'];derived=adapter.read_record(pin['path'])
            stamp=Path(pin['path']).stat().st_mtime_ns
            self.assertEqual(derived['core'],core);self.assertEqual(derived['original_status'],'failed')
            self.assertEqual(self.current.recover_qualification(self.issue.identifier),first)
            self.assertEqual(Path(pin['path']).stat().st_mtime_ns,stamp)
            events=directory/'stdout.jsonl'
            events.write_bytes(originals[events]+b'{"type":"thread.started","thread_id":"different-session"}\n')
            self.assertEqual(self.current.recover_qualification(self.issue.identifier)['kind'],'unknown-effect')
            events.write_bytes(originals[events])
            raw_path=directory/'attempts/qualification/final-message.txt'
            raw=adapter.read_record(raw_path);raw['unknown_permission']='anything';checkpoint(raw_path,raw)
            self.assertEqual(self.current.recover_qualification(self.issue.identifier)['kind'],'unsupported-migration')
            raw_path.write_bytes(originals[raw_path])
            raw=adapter.read_record(raw_path);raw['issue_id']='different';checkpoint(raw_path,raw)
            self.assertEqual(self.current.recover_qualification(self.issue.identifier)['kind'],'evidence-conflict')
            raw_path.write_text('{"schema":"offmenu-qualification-proposal/1","schema":"duplicate"}')
            self.assertEqual(self.current.recover_qualification(self.issue.identifier)['kind'],'unsupported-migration')
            raw_path.write_bytes(originals[raw_path])
        for path,raw in originals.items():self.assertEqual(path.read_bytes(),raw)
        self.assertEqual(pool.status()[0]['status'],'failed')

    def test_valid_three_field_history_is_not_migrated_or_requeued(self):
        directory,policy_raw,core,pool=self.recovery_fixture(status='succeeded',envelope=False)
        with patch.object(adapter,'protected_owner_bytes',return_value=policy_raw), \
             patch.object(worker,'supervise',side_effect=AssertionError('no replay')):
            self.assertEqual(self.current.recover_qualification(self.issue.identifier)['kind'],'valid-discovery-history')
        self.assertNotIn('qualification_derived',self.record)
        self.assertEqual(pool.status()[0]['status'],'finished')

    def test_unknown_model_effect_remains_held(self):
        directory,policy_raw,core,pool=self.recovery_fixture(status='uncertain')
        with patch.object(adapter,'protected_owner_bytes',return_value=policy_raw):
            self.assertEqual(self.current.recover_qualification(self.issue.identifier)['kind'],'unknown-effect')
        self.assertEqual(pool.status()[0]['status'],'running')
        self.assertNotIn('qualification_derived',self.record)

    def test_failed_migration_isolated_from_next_eligible_normal_job_and_done_not_requeued(self):
        directory,policy_raw,core,pool=self.recovery_fixture()
        raw_path=directory/'attempts/qualification/final-message.txt'
        raw=adapter.read_record(raw_path);raw['unsupported']=True;checkpoint(raw_path,raw)
        self.current.config['owner_intake_policy']=dict(path='/etc/offmenu/new-policy.json',sha256='b'*64)
        self.current.refresh=Mock();self.current.admitted_route=lambda route:dict(project_id=route)
        self.current.defer=MethodType(adapter.CurrentWork.defer,self.current)
        self.current._reconciled_unit=lambda issue:False
        policy=dict(contracts={},coordinator_runtime=str(self.runtime),workclass=dict(assignee_id='fixture-owner',
            project_ids=[adapter.PROJECT],selection_label='',resources=self.resources,allowed_files=['README.md'],
            acceptance=['Source discovery only'],timeout_seconds=5,
            discovery=dict(states=['Todo','In Review'],assignee_ids=[],allow_unassigned=True,read_files=['README.md'])))
        fresh_issue=SimpleNamespace(id='00000000-0000-4000-8000-000000000942',identifier='UIF-942')
        done=SimpleNamespace(id='00000000-0000-4000-8000-000000000943',identifier='UIF-943')
        async def graphql(query,variables):
            item={self.issue.id:self.issue,fresh_issue.id:fresh_issue,done.id:done}[variables['id']]
            return {'issue':dict(id=item.id,identifier=item.identifier,title='Source',description='Discovery',
                state={'name':'Done' if item is done else 'In Review'},project={'id':adapter.PROJECT},assignee=None,
                delegate=None,labels={'nodes':[]},inverseRelations={'nodes':[]})}
        client=SimpleNamespace(_graphql=graphql);spawned=Mock(return_value=SimpleNamespace(pid=os.getpid()+100001))
        def launch(command,*args,**kwargs):
            return spawned(command,*args,**kwargs) if command[0]==sys.executable and '-c' in command else REAL_POPEN(command,*args,**kwargs)
        with patch.object(adapter,'protected_owner_bytes',return_value=policy_raw), \
             patch.object(prepare,'owner_intake_policy',return_value=policy),patch.object(prepare,'owner_policy_permit'), \
             patch.object(prepare,'owner_policy_task_source',return_value=dict(head=self.spec['head'],branch=self.spec['branch'],checkout=str(self.workspace))), \
             patch.object(capacity,'host_snapshot',return_value=self.host),patch.object(adapter.subprocess,'Popen',side_effect=launch):
            selected=asyncio.run(adapter.CurrentWork.candidates(self.current,client,[self.issue,done,fresh_issue],{'project_id':adapter.PROJECT}))
        self.assertEqual(selected,[]);spawned.assert_called_once()
        self.assertEqual(self.current.state['tasks'][self.issue.identifier]['qualification_disposition']['kind'],'unsupported-migration')
        self.assertIn('qualification_intent',self.current.state['intake'][fresh_issue.identifier])
        self.assertNotIn(done.identifier,self.current.state['intake'])
        self.assertEqual(self.current.state['tasks'][done.identifier]['qualification_disposition']['kind'],'tracker-terminal-preserved')
        self.current.defer('UIF-944','qualification_admission_deferred:capacity-sessions')
        self.assertEqual(self.current.state['tasks']['UIF-944']['qualification_disposition']['kind'],'capacity-deferred')
        self.assertEqual(sorted(r['status'] for r in pool.status()),['failed','running'])

    def test_normal_poll_archives_proven_old_prelaunch_once_then_refills_fresh_identity(self):
        directory,policy_raw,core,pool=self.recovery_fixture(prelaunch=True)
        old_ref=self.reference;old_record=copy.deepcopy(self.record)
        self.current.config['owner_intake_policy']=dict(path='/etc/offmenu/new-policy.json',sha256='b'*64)
        policy=dict(contracts={},coordinator_runtime=str(self.runtime),workclass=dict(assignee_id='fixture-owner',
            project_ids=[adapter.PROJECT],selection_label='',resources=self.resources,allowed_files=['README.md'],
            acceptance=['Source discovery only'],timeout_seconds=5,
            discovery=dict(states=['Todo','In Review'],assignee_ids=[],allow_unassigned=True,read_files=['README.md'])))
        remote=dict(id=self.issue.id,identifier=self.issue.identifier,title='Fixture',description='Source only',
            state={'name':'In Review'},project={'id':adapter.PROJECT},assignee=None,delegate=None,
            labels={'nodes':[]},inverseRelations={'nodes':[]})
        client=SimpleNamespace(_graphql=AsyncMock(return_value={'issue':remote}))
        fresh=SimpleNamespace(pid=os.getpid()+100001,poll=lambda:None,wait=Mock())
        spawned=Mock(return_value=fresh)
        def launch(command,*args,**kwargs):
            if command[0]==sys.executable and '-c' in command:
                return spawned(command,*args,**kwargs)
            return REAL_POPEN(command,*args,**kwargs)
        with patch.object(adapter,'protected_owner_bytes',return_value=policy_raw), \
             patch.object(prepare,'owner_intake_policy',return_value=policy),patch.object(prepare,'owner_policy_permit'), \
             patch.object(prepare,'owner_policy_task_source',return_value=dict(head=self.spec['head'],branch=self.spec['branch'],checkout=str(self.workspace))), \
             patch.object(capacity,'host_snapshot',return_value=self.host),patch.object(adapter.subprocess,'Popen',side_effect=launch):
            with self.assertRaisesRegex(capacity.AdmissionError,'owner_policy_recovery_retry-backoff'):
                asyncio.run(prepare.owner_policy_candidate(self.current,client,self.issue,{'project_id':adapter.PROJECT}))
            spawned.assert_not_called()
            retry=self.current.state['tasks'][self.issue.identifier]['qualification_retry']
            with patch.object(adapter.time,'time',return_value=retry['not_before']+1):
                with self.assertRaisesRegex(capacity.AdmissionError,'owner_policy_discovery_only'):
                    asyncio.run(prepare.owner_policy_candidate(self.current,client,self.issue,{'project_id':adapter.PROJECT}))
            spawned.assert_called_once()
            self.assertEqual(self.current.state['qualification_refusal_history'][0]['record'],old_record)
            new_record=self.current.state['intake'][self.issue.identifier]
            self.assertNotEqual(new_record['reference'],old_ref)
            self.assertEqual(sorted(r['status'] for r in pool.status()),['failed','running'])
            with self.assertRaisesRegex(capacity.AdmissionError,'owner_policy_recovery_unknown-effect'):
                asyncio.run(prepare.owner_policy_candidate(self.current,client,self.issue,{'project_id':adapter.PROJECT}))
            spawned.assert_called_once()

    def test_default_acl_closure_changes_only_new_qualification_directories(self):
        # Real POSIX default ACL reproduces the host's 775 intermediates even
        # with umask077; no synthetic permission/UID metadata for this check.
        previous=os.umask(0o077);self.addCleanup(os.umask,previous)
        subprocess.run(['/bin/setfacl','-m','d:u::rwx,d:g::rwx,d:o::rx',str(self.root)],
            check=True,capture_output=True)
        anchor_acl=os.getxattr(self.root,'system.posix_acl_default')
        retained=self.root/'retained-history'/'contributions'/'UIF-941'
        retained.mkdir(mode=0o700,parents=True)
        unsafe=self.root/'retained-history'
        self.assertEqual(unsafe.stat().st_mode & 0o777,0o775)
        unsafe_acl=os.getxattr(unsafe,'system.posix_acl_default')
        with self.assertRaisesRegex(capacity.AdmissionError,'qualification_directory_permissions'):
            adapter.qualification_mkdirs(self.root,retained)
        self.assertEqual(unsafe.stat().st_mode & 0o777,0o775)
        self.assertEqual(os.getxattr(unsafe,'system.posix_acl_default'),unsafe_acl)
        base=self.root/'qualification-fresh'
        candidate_parent=base/'contributions'/'UIF-941'
        adapter.qualification_mkdirs(self.root,candidate_parent)
        os.umask(0o002)  # New intermediates stay700 even without inherited ACLs.
        attempt=base/'workspace'/'qualification-runtime'/'attempts'/'qualification'
        adapter.qualification_mkdirs(self.root,attempt,exclusive_leaf=True)
        for path in (base,*base.rglob('*')):
            self.assertEqual(path.stat().st_mode & 0o777,0o700)
            with self.assertRaises(OSError) as caught:
                os.getxattr(path,'system.posix_acl_default')
            self.assertEqual(caught.exception.errno,errno.ENODATA)
        self.assertEqual(os.getxattr(self.root,'system.posix_acl_default'),anchor_acl)
        with self.assertRaisesRegex(capacity.AdmissionError,'qualification_retained_attempt'):
            adapter.qualification_mkdirs(self.root,attempt,exclusive_leaf=True)

    def test_qualification_uses_existing_readonly_confinement_and_preserves_primary_refusal(self):
        # Use the producer's actual new spec; no privileged guard/policy edits.
        self.reference='owner-policy:'+'a'*64+':'+self.issue.identifier
        self.record['reference']=self.reference
        self.record['owner_policy']=dict(path='/etc/offmenu/old.json',sha256='a'*64)
        self.current.config.update(owner=self.authority['owner'],owner_intake_policy=self.record['owner_policy'])
        self.policy['symphony']['cpu_budget_millis']=8000
        self.policy['host']['cpu_reserve']=2
        checkpoint(self.runtime/'capacity-policy.json',self.policy)
        previous_umask=os.umask(0o077);self.addCleanup(os.umask,previous_umask)
        for path in self.root.rglob('*'):
            if path.is_dir():path.chmod(0o700)
        config=dict(runtime_root=str(self.root),owner='fixture-owner',source_head='c'*40,
            owner_intake_policy=dict(sha256='a'*64))
        selected=dict(identifier=self.issue.identifier,issue_id=self.issue.id,project_id=adapter.PROJECT,dependencies=[])
        workclass=dict(allowed_files=['README.md'],resources=self.resources,acceptance=['fixture'])
        with patch.object(prepare,'owner_policy_task_source',return_value=dict(head=self.spec['head'],branch=self.spec['branch'])):
            produced,authority=prepare.owner_qualification_spec(config,dict(workclass=workclass),selected)
        candidate=Path(produced['workspace']);candidate.parent.mkdir(parents=True)
        self.workspace.rename(candidate);self.workspace=candidate
        self.spec.update(workspace=str(candidate))
        directory=adapter.qualification_directory(candidate)
        self.assertEqual(directory,candidate.parents[2]/'workspace'/'qualification-runtime')
        with patch.object(confinement,'RUNTIME',self.root):
            self.assertTrue(confinement.source_allowed('read-only',str(candidate)))
            self.assertFalse(confinement.source_allowed('workspace-write',str(candidate)))
        # Existing exact legacy spec retains its path and pin, never relocated.
        legacy=dict(produced,workspace=str(candidate.parents[2]/'workspace'))
        Path(authority['qualification']['path']).write_bytes(prepare._publication_bytes(legacy))
        with patch.object(prepare,'owner_policy_task_source',return_value=dict(head=self.spec['head'],branch=self.spec['branch'])):
            retained,_=prepare.owner_qualification_spec(config,dict(workclass=workclass),selected)
        self.assertEqual(retained,legacy)
        parent=os.getpid();pid=parent+100000
        with patch.object(adapter.subprocess,'Popen',return_value=SimpleNamespace(pid=pid)), \
             patch.object(capacity,'host_snapshot',return_value=self.host):
            with self.assertRaisesRegex(capacity.AdmissionError,'qualification_proposal_pending'):
                self.boundary(self.record,{'resources':self.resources},self.authority)
        @contextmanager
        def environment(base,attempt):
            home=attempt/'codex-home-fixture';home.mkdir(mode=0o700)
            (home/'auth.json').symlink_to('/home/user/.codex/auth.json')
            yield dict(CODEX_HOME=str(home),CODEX_SQLITE_HOME=str(attempt/'codex-state'))
        real_lstat=Path.lstat
        def fixture_owner(path,*args,**kwargs):
            info=real_lstat(path,*args,**kwargs)
            return os.stat_result((*info[:4],1000,*info[5:])) if path==self.root or self.root in path.parents else info
        commands=[];real_supervise=worker.supervise
        def refused(command,prompt,workspace,env,*args):
            # Actual read-only Python binder validates all source/output/home
            # shapes. Its returned privileged command is NEVER executed.
            argv,_=confinement.bind_native(command,workspace,env)
            self.assertEqual(argv[4],'read-only');commands.append(command)
            with patch.object(worker,'bind_native',side_effect=confinement.ConfinementError('confinement_attempt_paths')):
                return real_supervise(command,prompt,workspace,env,*args)
        with patch.object(adapter,'CurrentWork',return_value=self.current), \
             patch.object(adapter.os,'getpid',return_value=pid),patch.object(adapter.os,'getppid',return_value=parent), \
             patch.object(confinement,'RUNTIME',self.root),patch.object(confinement,'installed_policy'), \
             patch.object(Path,'lstat',autospec=True,side_effect=fixture_owner), \
             patch.object(adapter.os,'sched_getaffinity',return_value=set(range(31))), \
             patch.object(adapter.os,'sched_setaffinity') as affinity, \
             patch('symphony_codex.isolated_codex_environment',side_effect=environment), \
             patch.object(worker,'supervise',side_effect=refused):
            # Save the real supervisor before mocking its call from the wrapper.
            result=adapter.qualification_child(self.runtime,self.reference)
        self.assertEqual(len(commands),1,result)
        affinity.assert_called_once_with(0,list(range(2,10)))
        self.assertEqual(result['reason'],'confinement_attempt_paths')
        self.assertFalse(result['child_started']);self.assertTrue(result['child_tree_gone'])
        self.assertEqual(result['launch_classification'],'confinement-prelaunch-refusal')
        self.assertFalse((self.workspace/self.spec['output']).exists())
        self.assertNotIn('proposal',result);self.assertNotIn('output_sha256',result)
        self.assertEqual(capacity.Pool(self.policy['symphony']['pool_path'],self.policy).status()[0]['status'],'failed')
        # Already-terminal genuine refusal: archive only after exact new policy,
        # original marker/result/Pool proof and original wrapper reaping. The
        # Pool is never finished/admitted/reset by this operation.
        parent_child=self.current._qualification_children[str(directory)]
        parent_child.poll=lambda:0;parent_child.wait=Mock()
        with self.assertRaisesRegex(capacity.AdmissionError,'retained intent forbids replay'):
            self.boundary(self.record,{'resources':self.resources},self.authority)
        archive=MethodType(adapter.CurrentWork.archive_qualification_confinement_refusal,self.current)
        with self.assertRaisesRegex(capacity.AdmissionError,'new_policy_or_original_required'):
            archive(self.issue.identifier)
        self.current.config['owner_intake_policy']=dict(path='/etc/offmenu/new.json',sha256='c'*64)
        original_ref=copy.deepcopy(self.record['qualification_result'])
        self.record['qualification_result']['sha256']='0'*64
        with self.assertRaisesRegex(capacity.AdmissionError,'archive_binding'):archive(self.issue.identifier)
        with self.assertRaisesRegex(capacity.AdmissionError,'archive_binding'):
            archive(self.issue.identifier,observed_result_ref={k:original_ref[k] for k in ('path','sha256')})
        self.record['qualification_result']=original_ref
        raw=(directory/'result.json').read_bytes()
        started=dict(result,child_started=True);checkpoint(directory/'result.json',started)
        self.record['qualification_result']=dict(path=str(directory/'result.json'),
            sha256=adapter.file_sha(directory/'result.json'),record=started)
        with self.assertRaisesRegex(capacity.AdmissionError,'not_bound_prelaunch_refusal'):archive(self.issue.identifier)
        (directory/'result.json').write_bytes(raw);self.record['qualification_result']=original_ref
        (directory/'stdout.jsonl').write_text('synthetic model evidence')
        with self.assertRaisesRegex(capacity.AdmissionError,'not_bound_prelaunch_refusal'):archive(self.issue.identifier)
        (directory/'stdout.jsonl').unlink()
        live=SimpleNamespace(pid=pid,poll=lambda:None)
        self.current._qualification_children[str(directory)]=live
        with self.assertRaisesRegex(capacity.AdmissionError,'wrapper_not_reaped'):archive(self.issue.identifier)
        live.poll=lambda:0;live.wait=Mock()
        with patch.object(capacity.Pool,'finish',side_effect=AssertionError('already terminal; no finish')), \
             patch.object(capacity.Pool,'admit',side_effect=AssertionError('normal poll owns new admission')):
            archived=archive(self.issue.identifier)
        self.assertIs(archived['record'],self.record)
        self.assertEqual(archived['record']['qualification_result'],original_ref)
        self.assertEqual(archived['result_observation']['origin'],'existing-owner-receipt-cache')
        self.assertNotIn(self.issue.identifier,self.current.state['intake'])
        self.assertEqual((directory/'result.json').read_bytes(),raw)
        self.assertEqual(capacity.Pool(self.policy['symphony']['pool_path'],self.policy).status()[0]['status'],'failed')
        # Missing historical cache remains missing. A new explicit exact owner
        # custody observation can qualify the already-existing genuine receipt.
        uncached=copy.deepcopy(self.record);uncached.pop('qualification_result')
        self.current.state['intake'][self.issue.identifier]=uncached
        with self.assertRaisesRegex(capacity.AdmissionError,'archive_binding'):archive(self.issue.identifier)
        operator_ref={k:original_ref[k] for k in ('path','sha256')}
        with self.assertRaisesRegex(capacity.AdmissionError,'archive_binding'):
            archive(self.issue.identifier,observed_result_ref=dict(operator_ref,sha256='0'*64))
        with patch.object(capacity.Pool,'finish',side_effect=AssertionError('already terminal; no finish')), \
             patch.object(capacity.Pool,'admit',side_effect=AssertionError('normal poll owns new admission')):
            observed=archive(self.issue.identifier,observed_result_ref=operator_ref)
        self.assertNotIn('qualification_result',observed['record'])
        self.assertEqual(observed['result_observation']['origin'],'current-owner-custody-observation')
        self.assertEqual(observed['result_observation']['result'],operator_ref)
        self.assertEqual(archived['record']['qualification_result'],original_ref)
        self.assertEqual((directory/'result.json').read_bytes(),raw)

    def test_root_protocol_refusal_releases_exact_binding_then_archives_for_new_policy(self):
        self.reference='owner-policy:'+'a'*64+':'+self.issue.identifier
        self.record['reference']=self.reference
        old_policy=dict(path='/etc/offmenu-stokowski-current/old-policy.json',sha256='a'*64)
        self.record['owner_policy']=old_policy
        self.current.config['owner']=self.authority['owner']
        self.current.config['owner_intake_policy']=old_policy
        child=SimpleNamespace(pid=os.getpid()+100000,poll=lambda:1,wait=Mock())
        with patch.object(adapter.subprocess,'Popen',return_value=child), \
             patch.object(capacity,'host_snapshot',return_value=self.host):
            with self.assertRaisesRegex(capacity.AdmissionError,'qualification_proposal_pending'):
                self.boundary(self.record,{'resources':self.resources},self.authority)
        directory=self.workspace/'qualification-runtime';original=(directory/'intent.json').read_bytes()
        intent=json.loads(original);reserved=self.record['qualification_intent']['reservation']
        proof=dict(schema='offmenu-root-qualification-startup-refusal/1',
            original=dict(runtime=str(self.runtime),issue=self.issue.identifier,reference=self.reference,
                directory=str(directory),pid=child.pid,parent_pid=os.getpid(),
                intent_sha256=reserved['intent_sha256'],binding_sha256=reserved['binding_sha256'],lease=intent['lease']),
            terminal=dict(origin='original-owned-supervisor',exit_code=1,pid=child.pid,parent_pid=os.getpid()),
            launch_source=dict(head='9e74240154d5b8aad4e15169c36ba7b5016a11bd',
                adapter_sha256='e47ad336017fbc9a4b66cdfef24929f54f62ef6b3b308eedc2a1685bc1ac7142'),
            launch_config_sha256='b'*64,operator_evidence={'synthetic':'Original owned terminal1 + source/custody evidence'},
            protocol=dict(exclusive_start_before_any_model=True,no_marker_deletion_path=True,
                original_artifact_custody_continuous=True,original_process_tree_gone=True,
                faithful_startup_only_reproduction='ModuleNotFoundError: offmenu.delivery'))
        method=MethodType(adapter.CurrentWork.reconcile_qualification_startup_refusal,self.current)
        pool=capacity.Pool(self.policy['symphony']['pool_path'],self.policy)
        def apply(value,archive=False):
            raw=json.dumps(value).encode();ref=dict(path='/etc/offmenu-stokowski-current/refusal.json',
                sha256=hashlib.sha256(raw).hexdigest())
            with patch.object(adapter,'protected_owner_bytes',return_value=raw):
                return method(self.issue.identifier,ref,archive_for_fresh_policy=archive)
        # No kernel starttime is required: positive original ownership/source
        # protocol/custody proof replaces it; mere absent marker never does.
        invalid=copy.deepcopy(proof);invalid['protocol']['original_artifact_custody_continuous']=False
        with self.assertRaisesRegex(capacity.AdmissionError,'positive_protocol_proof'):apply(invalid)
        child.poll=lambda:None
        with self.assertRaisesRegex(capacity.AdmissionError,'owned_terminal_conflict'):apply(proof)
        child.poll=lambda:1
        marker=directory/'worker-start.json';checkpoint(marker,{'pid':child.pid})
        with self.assertRaisesRegex(capacity.AdmissionError,'model_or_result_evidence'):apply(proof)
        marker.unlink()
        self.assertEqual(pool.status()[0]['status'],'running')
        reaped=copy.deepcopy(proof)
        reaped['terminal'].update(origin='original-owned-wrapper-exited-reaped',exit_code=None)
        with self.assertRaisesRegex(capacity.AdmissionError,'positive_protocol_proof'):apply(reaped)
        reaped['deterministic_startup']=dict(argv=[sys.executable,str(adapter.SOURCE/'tools/delivery/stokowski_adapter.py'),
            '--runtime',str(self.runtime),'--qualification-reference',self.reference],
            sanitized_environment=True,native_config_import_unconditional=True,immutable_launch_closure_qualified=True)
        # New owner has no old in-memory handle; truthful unknown exit code plus
        # qualified original argv/closure/source/barrier/custody proof suffices.
        self.current._qualification_children.pop(str(directory))
        wrong=copy.deepcopy(reaped);wrong['deterministic_startup']['argv'][-1]='different-reference'
        with self.assertRaisesRegex(capacity.AdmissionError,'positive_protocol_proof'):apply(wrong)
        proof=reaped
        with self.assertRaisesRegex(capacity.AdmissionError,'fresh_policy_required'):apply(proof,True)
        arbitrary=copy.deepcopy(proof)
        arbitrary['protocol']['faithful_startup_only_reproduction']='ModuleNotFoundError: unrelated'
        with self.assertRaisesRegex(capacity.AdmissionError,'positive_protocol_proof'):apply(arbitrary)
        proof['protocol']['faithful_startup_only_reproduction']='ModuleNotFoundError: offmenu'
        with self.assertRaisesRegex(capacity.AdmissionError,'fresh_policy_required'):apply(proof,True)
        self.assertEqual(pool.status()[0]['status'],'running')
        receipt=apply(proof)
        self.assertTrue(receipt['no_model_proven']);self.assertEqual(pool.status()[0]['status'],'failed')
        self.assertNotIn('qualification_result',self.record)
        self.assertEqual((directory/'intent.json').read_bytes(),original)
        # Same proof is idempotent after release, still cannot replay a child.
        self.assertEqual(apply(proof),receipt)
        self.current.config['owner_intake_policy']=dict(path='/etc/offmenu-stokowski-current/new-policy.json',sha256='c'*64)
        apply(proof,True)
        archived=self.current.state['qualification_refusal_history'][0]['record']
        self.assertIs(archived,self.record)
        self.assertNotIn(self.issue.identifier,self.current.state['intake'])
        self.assertEqual(archived['qualification_intent']['reservation'],reserved)
        next_ref='owner-policy:'+'c'*64+':'+self.issue.identifier
        self.assertNotEqual(intent['lease'],'qualification-'+capacity.digest(dict(runtime=str(self.runtime),reference=next_ref))[:48])

    def test_real_bootstrap_imports_packages_once_without_pythonpath_no_model(self):
        command=adapter.qualification_command(self.runtime,self.reference)
        # Execute the actual -I/-B bootstrap prefix; replace only the terminal
        # model-capable call with startup import/identity checks, never a child.
        prefix,call=command[4].rsplit(';m.qualification_child',1)
        self.assertEqual(call,'(Path(sys.argv[2]),sys.argv[3])')
        check=(";import native_harness_runtime,stokowski_prepare;"
               "assert m.CurrentWork is stokowski_prepare.CurrentWork;"
               "assert Path(native_harness_runtime.__file__).resolve()==source/'tools/delivery/native_harness_runtime.py';"
               "print('startup-only: canonical adapter and offmenu.delivery imported')")
        command[4]=prefix+check
        env=worker.child_environment(os.environ)
        self.assertNotIn('PYTHONPATH',env)
        env['PYTHONPATH']=str(self.root/'untrusted-import-root')  # -I ignores it.
        done=subprocess.run(command,cwd=self.root,env=env,capture_output=True,text=True,timeout=15)
        self.assertEqual(done.returncode,0,done.stderr)
        self.assertIn('startup-only:',done.stdout)
        # Without the sealed src root, this development venv's editable install
        # selects another checkout (installed service has no such fallback).
        command[4]=command[4].replace(",str(source/'src')",'')
        broken=subprocess.run(command,cwd=self.root,env=env,capture_output=True,text=True,timeout=15)
        self.assertNotEqual(broken.returncode,0)
        self.assertRegex(broken.stderr,'ModuleNotFoundError|ImportError')
        self.assertIn('offmenu',broken.stderr)

    def test_bounded_stderr_keeps_exited_unknown_and_model_started_leases_held(self):
        directory=self.workspace/'qualification-runtime'
        fake=SimpleNamespace(pid=os.getpid()+100000,poll=lambda:None,wait=Mock())
        with patch.object(adapter.subprocess,'Popen',return_value=fake), \
             patch.object(capacity,'host_snapshot',return_value=self.host):
            with self.assertRaisesRegex(capacity.AdmissionError,'qualification_proposal_pending'):
                self.boundary(self.record,{'resources':self.resources},self.authority)
        original=(directory/'intent.json').read_bytes()
        # Real finite process emits excessive stderr; it is not a qualifier or
        # model and has no provider/config/lease access.
        process=REAL_POPEN([sys.executable,'-I','-B','-c',
            "import os;os.write(2,b'SYNTHETIC-STARTUP-REFUSAL:'+b'x'*100000);raise SystemExit(1)"],
            stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        self.addCleanup(lambda:process.poll() is None and process.kill())
        os.set_blocking(process.stderr.fileno(),False)
        self.record['qualification_intent']['pid']=process.pid
        self.current._qualification_children[str(directory)]=process
        deadline=time.monotonic()+5
        while process.poll() is None and time.monotonic()<deadline:
            adapter.qualification_stderr(process,directory,self.record['qualification_intent'])
            time.sleep(.005)
        self.assertEqual(process.wait(timeout=1),1)
        for _ in range(3):
            adapter.qualification_stderr(process,directory,self.record['qualification_intent'])
        diagnostic=json.loads((directory/'startup-stderr.json').read_bytes())
        self.assertTrue(diagnostic['truncated']);self.assertEqual(len(diagnostic['stderr']),4096)
        self.assertFalse(diagnostic['no_model_proven'])
        pool=capacity.Pool(self.policy['symphony']['pool_path'],self.policy)
        for started in (False,True):
            if started:
                checkpoint(directory/'worker-start.json',{'pid':process.pid})
            with self.assertRaisesRegex(capacity.AdmissionError,'retained intent forbids replay'):
                self.boundary(self.record,{'resources':self.resources},self.authority)
            self.assertIn(str(directory),self.current._qualification_children)
            self.assertEqual(pool.status()[0]['status'],'running')
            self.assertNotIn('qualification_result',self.record)
            self.assertFalse((directory/'result.json').exists())
            self.assertEqual((directory/'intent.json').read_bytes(),original)

    def setUp(self):
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        original_affinity=os.sched_getaffinity(0);self.addCleanup(os.sched_setaffinity,0,original_affinity)
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name).resolve()
        self.runtime=self.root/'current';self.runtime.mkdir()
        self.workspace=self.root/'qualification'/'workspace'
        adapter.qualification_mkdirs(self.root,self.workspace)
        subprocess.run(['git','init','-b','feature/qualification-fixture',str(self.workspace)],
                       check=True,capture_output=True)
        (self.workspace/'README.md').write_text('Synthetic source only\n')
        def git(*args):
            return subprocess.check_output(['git','-C',str(self.workspace),'-c','user.name=Fixture',
                '-c','user.email=fixture@example.invalid','-c','commit.gpgsign=false',*args],text=True).strip()
        git('add','.');git('commit','-m','fixture')
        self.issue=SimpleNamespace(identifier='UIF-941',id='00000000-0000-4000-8000-000000000941')
        self.resources=dict(cpu_millis=125,memory_bytes=536870912,io_slots=.125,output_bytes=16777216)
        self.policy=copy.deepcopy(json.loads((adapter.SOURCE/'tools/delivery/capacity-policy.json').read_bytes()))
        self.policy['symphony'].update(pool_path=str(self.root/'pool'),max_concurrent_agents=1,
            provider_session_ceiling=1,cpu_budget_millis=1000,memory_budget_bytes=2147483648,io_slots=1)
        self.policy['host'].update(cpu_reserve=0,memory_reserve_bytes=0,disk_reserve_bytes=100)
        checkpoint(self.runtime/'capacity-policy.json',self.policy)
        self.proof=dict(route='codex-chatgpt',available=True,checked_at=time.time(),session_ceiling=1,
                        requested_model=adapter.MODEL)
        checkpoint(self.runtime/'provider-proof.json',self.proof)
        self.spec=dict(workspace=str(self.workspace),branch='feature/qualification-fixture',head=git('rev-parse','HEAD'),
            prompt='Synthetic read-only qualification',resources=self.resources,output='qualification-output-UIF-941.json')
        spec_path=self.root/'qualification'/'spec.json';checkpoint(spec_path,self.spec)
        self.authority=dict(issue=self.issue.identifier,owner='fixture-owner',decision='qualification-only',
            source_head=self.spec['head'],qualification=dict(path=str(spec_path),sha256=adapter.file_sha(spec_path)))
        self.reference='owner/qualification-fixture'
        self.record=dict(reference=self.reference,authority=self.authority)
        state=dict(intake={self.issue.identifier:self.record},tasks={},references={})
        source='tools/delivery/symphony_launch.py'
        self.current=SimpleNamespace(root=self.root,runtime=self.runtime,state=state,entries={},
            config=dict(source_sha256={source:adapter.file_sha(adapter.SOURCE/source)}),
            state_path=self.runtime/'current-owner.json',read_only=False,stopping=False,
            owner_custody={'fixture':'Root-authority boundary'},guard=Mock())
        def private(value):
            path=Path(value)
            if path!=path.resolve() or not path.is_relative_to(self.root):
                raise capacity.AdmissionError('fixture private path')
            return path
        self.current.private=private
        self.current._private_pin=lambda ref:self.spec
        self.current._intake_authority=lambda reference:({'resources':self.resources,'timeout_seconds':5},self.authority)
        self.current.save=lambda:checkpoint(self.current.state_path,self.current.state)
        self.current._qualification_readiness=MethodType(adapter.CurrentWork._qualification_readiness,self.current)
        self.current._drain_qualification_children=MethodType(adapter.CurrentWork._drain_qualification_children,self.current)
        self.current._qualification_boundary=MethodType(adapter.CurrentWork._qualification_boundary,self.current)
        self.current.config.update(owner=self.authority['owner'],source_head='c'*40,runtime_root=str(self.root))
        for name in ('qualification_disposition','_qualification_terminal_evidence','recover_qualification',
                     'archive_qualification_confinement_refusal'):
            setattr(self.current,name,MethodType(getattr(adapter.CurrentWork,name),self.current))
        self.current.observe=Mock()
        self.current.routes=[adapter.project_route(adapter.PROJECT)]
        self.boundary=MethodType(adapter.CurrentWork._qualification_boundary,self.current)
        self.current.save()
        self.host=dict(cpu_millis=4000,available_memory_bytes=4294967296,available_disk_bytes=1073741824)

    def test_pressure_defers_before_acquisition_then_reserves_single_child_and_never_replays_unknown(self):
        # Coordinator preparation need not contain a provider-proof file.
        (self.runtime/'provider-proof.json').unlink()
        pool=capacity.Pool(self.policy['symphony']['pool_path'],self.policy)
        blocker=dict(branch='feature/other-fixture',head='b'*40,owner='other',write_roots=['other.json'],
                     resources=self.resources,task_sha256='a'*64)
        pool.admit('other-fixture',blocker,self.proof,self.host)
        workclass=dict(project_ids=[adapter.PROJECT],assignee_id='fixture-assignee',selection_label='',
                       resources=self.resources)
        policy=dict(contracts={},coordinator_runtime=str(self.runtime),workclass=workclass)
        remote=dict(id=self.issue.id,identifier=self.issue.identifier,project={'id':adapter.PROJECT},
            state={'name':'Todo'},delegate=None,inverseRelations={'nodes':[]},
            assignee={'id':'fixture-assignee'},labels={'nodes':[]})
        client=SimpleNamespace(_graphql=AsyncMock(return_value={'issue':remote}))
        directory=self.workspace/'qualification-runtime'
        with patch.object(capacity,'host_snapshot',side_effect=lambda where:dict(self.host)), \
             patch.object(symphony_launch,'provider_proof',return_value=self.proof) as provider, \
             patch.object(adapter.subprocess,'Popen') as spawn, \
             patch.object(prepare,'owner_intake_policy',return_value=policy), \
             patch.object(prepare,'owner_policy_permit'), \
             patch.object(prepare,'owner_policy_task_source',side_effect=AssertionError('no acquisition')) as acquire, \
             patch.object(adapter,'clone_current_workspace',side_effect=AssertionError('no clone')) as clone:
            # A legacy/unknown launch stays untouched and cannot become retryable.
            legacy=dict(reference=self.reference,qualification_intent={'legacy':'unknown'})
            with self.assertRaisesRegex(capacity.AdmissionError,'retained intent forbids replay'):
                self.boundary(legacy,{'resources':self.resources},self.authority)
            self.assertEqual(legacy['qualification_intent'],{'legacy':'unknown'})
            for pressure in ('sessions','disk'):
                if pressure=='disk':
                    pool.finish('other-fixture',True,'stopped')
                    self.host['available_disk_bytes']=100
                with self.assertRaisesRegex(capacity.AdmissionError,'qualification_admission_deferred'):
                    asyncio.run(prepare.owner_policy_candidate(self.current,client,self.issue,{'project_id':adapter.PROJECT}))
                with self.assertRaisesRegex(capacity.AdmissionError,'qualification_admission_deferred'):
                    self.boundary(self.record,{'resources':self.resources},self.authority)
                self.assertNotIn('qualification_intent',self.record)
                self.assertFalse(directory.exists())
                acquire.assert_not_called();clone.assert_not_called();spawn.assert_not_called()
            # Fresh capacity permits the existing acquisition callsite again.
            self.host['available_disk_bytes']=1073741824
            broken=copy.deepcopy(self.policy);broken['symphony']['pool_path']=str(self.root/'broken-pool')
            (self.root/'broken-pool').mkdir();(self.root/'broken-pool'/'state.sqlite').write_bytes(b'not a database')
            checkpoint(self.runtime/'capacity-policy.json',broken)
            with self.assertRaisesRegex(capacity.AdmissionError,'qualification_pool_unavailable'):
                asyncio.run(prepare.owner_policy_candidate(self.current,client,self.issue,{'project_id':adapter.PROJECT}))
            acquire.assert_not_called();clone.assert_not_called();spawn.assert_not_called()
            checkpoint(self.runtime/'capacity-policy.json',self.policy)
            acquire.side_effect=capacity.AdmissionError('fixture-ready-for-acquisition')
            with self.assertRaisesRegex(capacity.AdmissionError,'fixture-ready-for-acquisition'):
                asyncio.run(prepare.owner_policy_candidate(self.current,client,self.issue,{'project_id':adapter.PROJECT}))
            acquire.assert_called_once();clone.assert_not_called();spawn.assert_not_called()
            parent_pid=os.getpid();child_pid=parent_pid+100000
            spawn.return_value=SimpleNamespace(pid=child_pid,poll=lambda:None,wait=Mock())
            with self.assertRaisesRegex(capacity.AdmissionError,'qualification_proposal_pending'):
                self.boundary(self.record,{'resources':self.resources},self.authority)
            spawn.assert_called_once()
            intent_raw=(directory/'intent.json').read_bytes()
            lease=json.loads(intent_raw)['lease']
            reserved=next(r for r in pool.status() if r['id']==lease)
            self.assertEqual(reserved['status'],'running')
            self.assertEqual(self.record['qualification_intent']['pid'],child_pid)
            # A row without its original owner intent is not adoptable.
            with self.assertRaisesRegex(capacity.AdmissionError,'qualification_retained_runtime|qualification_retained_lease'):
                self.boundary({'reference':self.reference},{'resources':self.resources},self.authority)
            commands=[]
            def supervise(command,*args):
                commands.append(command)
                checkpoint(directory/'attempts'/'qualification'/'final-message.txt',dict(schema='offmenu-qualification-proposal/1',
                    proposal='{}',missing_inputs=[]))
                return dict(status='succeeded',child_tree_gone=True,exit_code=0,turn_completed=True)
            with patch.object(adapter.subprocess,'Popen',REAL_POPEN), \
                 patch.object(adapter,'CurrentWork',return_value=self.current), \
                 patch.object(adapter.os,'getppid',return_value=parent_pid), \
                 patch.object(adapter.os,'getpid',return_value=child_pid+1), \
                 patch.object(capacity.Pool,'admit',side_effect=AssertionError('child must not re-admit')), \
                 patch.object(worker,'codex_command',return_value=['synthetic','--sandbox','read-only']), \
                 patch.object(worker,'supervise',side_effect=supervise) as model, \
                 patch('symphony_codex.isolated_codex_environment',side_effect=lambda *a:nullcontext({})):
                with self.assertRaisesRegex(capacity.AdmissionError,'qualification_reservation_launch'):
                    adapter.qualification_child(self.runtime,self.reference)
                model.assert_not_called()
                with patch.object(adapter.os,'getpid',return_value=child_pid):
                    result=adapter.qualification_child(self.runtime,self.reference)
                    self.assertEqual(result['status'],'succeeded')
                    with self.assertRaises(capacity.AdmissionError):
                        adapter.qualification_child(self.runtime,self.reference)
                model.assert_called_once()
            self.assertEqual(commands[0][commands[0].index('--sandbox')+1],'read-only')
            self.assertEqual((directory/'intent.json').read_bytes(),intent_raw)
            self.assertEqual(next(r['status'] for r in pool.status() if r['id']==lease),'finished')
            spawn.return_value.poll=lambda:0
            with self.assertRaisesRegex(capacity.AdmissionError,'retained intent forbids replay'):
                self.boundary(self.record,{'resources':self.resources},self.authority)
            self.assertFalse(self.current._qualification_children)
            spawn.assert_called_once();provider.assert_called_once()

    def test_explicit_host_pressure_terminals_reap_exact_failed_lease_without_replay(self):
        for status in ('host_memory_pressure','host_disk_pressure','host_observation_incomplete'):
            with self.subTest(status=status):
                f=QualificationAdmissionTests('runTest');f.setUp();self.addCleanup(f.doCleanups)
                child=SimpleNamespace(pid=os.getpid()+100000,poll=lambda:None,wait=Mock())
                with patch.object(capacity,'host_snapshot',return_value=f.host), \
                     patch.object(symphony_launch,'provider_proof',return_value=f.proof), \
                     patch.object(adapter.subprocess,'Popen',return_value=child) as launch:
                    with self.assertRaisesRegex(capacity.AdmissionError,'qualification_proposal_pending'):
                        f.boundary(f.record,{'resources':f.resources},f.authority)
                    directory=adapter.qualification_directory(f.workspace)
                    before=(directory/'intent.json').read_bytes();lease=json.loads(before)['lease']
                    result=dict(status=status,origin='native-qualification',lease=lease,child_tree_gone=True)
                    checkpoint(directory/'result.json',result)
                    pool=capacity.Pool(f.policy['symphony']['pool_path'],f.policy);pool.finish(lease,True,'failed')
                    child.poll=lambda:0
                    with self.assertRaisesRegex(capacity.AdmissionError,'retained intent forbids replay'):
                        f.boundary(f.record,{'resources':f.resources},f.authority)
                    self.assertFalse(f.current._qualification_children)
                    self.assertEqual((directory/'intent.json').read_bytes(),before)
                    self.assertEqual(f.record['qualification_result']['record'],result)
                    self.assertEqual([(r['status'],r['outcome']) for r in pool.status()],[('failed','failed')])
                    launch.assert_called_once()


    def test_legacy_child_keeps_unknown_lease_and_never_replays_model(self):
        directory=self.workspace/'qualification-runtime';directory.mkdir(mode=0o700)
        self.record['qualification_intent']=dict(spec=self.authority['qualification'],directory=str(directory))
        self.current.save()
        def supervise(*args):
            checkpoint(self.workspace/self.spec['output'],dict(schema='offmenu-qualification-proposal/1',
                proposal='{}',missing_inputs=[]))
            return dict(status='uncertain',child_tree_gone=False,exit_code=None)
        with patch.object(adapter,'CurrentWork',return_value=self.current), \
             patch.object(capacity,'host_snapshot',return_value=self.host), \
             patch.object(symphony_launch,'provider_proof',return_value=self.proof) as provider, \
             patch.object(worker,'codex_command',return_value=['synthetic','--sandbox','read-only']), \
             patch.object(worker,'supervise',side_effect=supervise) as model, \
             patch('symphony_codex.isolated_codex_environment',side_effect=lambda *a:nullcontext({})):
            result=adapter.qualification_child(self.runtime,self.reference)
            self.assertEqual(result['status'],'uncertain')
            with self.assertRaises(capacity.AdmissionError):
                adapter.qualification_child(self.runtime,self.reference)
            model.assert_called_once();provider.assert_called_once()
        pool=capacity.Pool(self.policy['symphony']['pool_path'],self.policy)
        self.assertEqual(next(r['status'] for r in pool.status() if r['id']==result['lease']),'running')

    def test_shutdown_preserves_unresolved_qualifier_and_rejects_false_completion(self):
        process=SimpleNamespace(pid=os.getpid()+100000,returncode=None,terminate=Mock(),kill=Mock(),wait=Mock())
        process.poll=lambda:process.returncode
        with patch.object(capacity,'host_snapshot',return_value=self.host), \
             patch.object(symphony_launch,'provider_proof',side_effect=AssertionError('no provider')), \
             patch.object(adapter.subprocess,'Popen',return_value=process):
            with self.assertRaisesRegex(capacity.AdmissionError,'qualification_proposal_pending'):
                self.boundary(self.record,{'resources':self.resources},self.authority)
        directory=self.workspace/'qualification-runtime'
        original_intent=copy.deepcopy(self.record['qualification_intent'])
        lease=original_intent['reservation']['lease']
        pool=capacity.Pool(self.policy['symphony']['pool_path'],self.policy)
        native,_,_=fixtures.CurrentDispatchTests.adapted(self)
        close=AsyncMock()
        owner=SimpleNamespace(_retry_timers={},_tasks={},_linear=SimpleNamespace(close=close))
        owner.stop=MethodType(native.Orchestrator.stop,owner)
        coordinator=MultiOrchestrator.__new__(MultiOrchestrator)
        coordinator._stop_event=None;coordinator.orchestrators={'fixture':owner};coordinator._tasks=[]
        # Execute the actual finalizer so the vendor's return_exceptions=True
        # cannot hide a per-project drain failure behind stopped/cleanup flags.
        tree=ast.parse(Path(adapter.__file__).read_text())
        run=next(n for n in tree.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='_run')
        ending=next(n.finalbody for n in ast.walk(run) if isinstance(n,ast.Try) and any(
            isinstance(v,ast.Expr) and isinstance(v.value,ast.Await)
            and isinstance(v.value.value,ast.Call) and isinstance(v.value.value.func,ast.Attribute)
            and isinstance(v.value.value.func.value,ast.Name) and v.value.value.func.value.id=='coordinator'
            and v.value.value.func.attr=='stop' for v in n.finalbody))
        function=ast.AsyncFunctionDef(name='finish',args=ast.arguments(posonlyargs=[],args=[],
            kwonlyargs=[],kw_defaults=[],defaults=[]),body=ending,decorator_list=[])
        namespace=dict(adapter.__dict__,current=self.current,coordinator=coordinator,runtime=self.runtime,
            route={'project_id':adapter.PROJECT},route_evidence={},loop=SimpleNamespace(remove_signal_handler=Mock()))
        exec(compile(ast.fix_missing_locations(ast.Module(body=[function],type_ignores=[])),
                     '<actual qualification shutdown finalizer>','exec'),namespace)
        async def finish():
            namespace['service']=asyncio.create_task(asyncio.sleep(0))
            await namespace['finish']()
        with self.assertRaisesRegex(capacity.AdmissionError,'qualification_shutdown_unresolved'):
            asyncio.run(finish())
        self.assertIs(self.current._qualification_children[str(directory)],process)
        self.assertEqual(self.record['qualification_intent'],original_intent)
        self.assertEqual(next(r['status'] for r in pool.status() if r['id']==lease),'running')
        self.assertNotIn('stopped',self.current.state)
        self.assertNotIn('child_cleanup_proven',self.current.state)
        self.assertFalse((self.runtime/'coordinator-finished.json').exists())
        close.assert_not_awaited();process.kill.assert_not_called()
        # A later acknowledgment belongs to that same original supervisor.
        def supervisor_cleanup():
            checkpoint(directory/'result.json',dict(origin='native-qualification',lease=lease,
                status='failed',child_tree_gone=True))
            pool.finish(lease,True,'failed')
            process.returncode=0
        process.terminate.side_effect=supervisor_cleanup
        asyncio.run(finish())
        self.assertFalse(self.current._qualification_children)
        self.assertTrue(self.current.state['stopped'])
        self.assertTrue(self.current.state['child_cleanup_proven'])
        self.assertTrue((self.runtime/'coordinator-finished.json').is_file())
        self.assertEqual(self.record['qualification_intent'],original_intent)
        process.kill.assert_not_called();close.assert_awaited_once()


if __name__=='__main__':
    unittest.main()
