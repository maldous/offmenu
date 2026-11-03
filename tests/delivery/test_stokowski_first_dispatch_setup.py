"""First coding setup only: synthetic provider authority and real local Git.

No real provider, protected writer, service or coding child is invoked.
Pool lifecycle checks use only disposable fixture custody.
"""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import test_stokowski_current_dispatch as fixtures
import stokowski_adapter as adapter
from symphony_capacity import AdmissionError
from symphony_capacity import Pool

REAL_CHECK_OUTPUT = subprocess.check_output


class FirstDispatchSetupTests(unittest.TestCase):
    def fixture(self):
        fixture = fixtures.CurrentDispatchTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        return fixture

    def provider_fixture(self):
        f = self.fixture()
        issue, runtime = f.qualify(934)
        c = f.current
        # These seams represent separately qualified protected publication;
        # immutable task/admission checks and the actual refresh code still run.
        f.stack.enter_context(patch.object(c, 'guard'))
        f.stack.enter_context(patch.object(c, '_check_task_control_source'))
        producer = f.source/'tools/delivery/symphony_launch.py'
        shutil.copyfile(Path(__file__).resolve().parents[2]/'tools/delivery/symphony_launch.py', producer)
        c.config['source_sha256']['tools/delivery/symphony_launch.py'] = adapter.file_sha(producer)
        task = json.loads((runtime/'manifest.json').read_text())['tasks'][issue.identifier]
        authority = dict(decision='owner-qualified', issue_id=issue.id,
                         accepted_scope=task['allowed_paths'], acceptance=task['acceptance'],
                         handoff={'fixture':'handoff'})
        c.state['intake'] = {issue.identifier:dict(reference='fixture',status='qualified',authority=authority)}
        c.state['successor_request'] = dict(status='published',handoff=authority['handoff'])
        f.stack.enter_context(patch.object(c,'_intake_authority',return_value=(None,authority)))
        f.stack.enter_context(patch.object(c,'_private_pin',side_effect=[
            {'task_packet':{'fixture':'packet'}},
            dict(selected_current=dict(task_runtime=str(runtime)),
                 execution_outcome=dict(uuid=issue.id),expires_at=time.time()+600)]))
        probe = Mock(side_effect=lambda *args:dict(route='codex-chatgpt',available=True,
            requested_model=adapter.MODEL,checked_at=time.time(),session_ceiling=1))
        f.stack.enter_context(patch.dict(sys.modules, symphony_launch=SimpleNamespace(
            __file__=str(producer), provider_proof=probe)))
        f.write(runtime/'provider-proof.json',dict(route='codex-chatgpt',available=True,
            checked_at=time.time()-600,session_ceiling=1))
        return f, issue.identifier, runtime, probe

    def test_stale_published_first_coding_refreshes_and_archives_exact_bytes(self):
        f, issue, runtime, probe = self.provider_fixture()
        original = (runtime/'provider-proof.json').read_bytes()
        immutable = {name:(runtime/name).read_bytes() for name in
                     ('current-admission.json','manifest.json','requests/'+issue+'.json')}
        selected, _, _ = f.current.context(issue)
        self.assertEqual(selected,runtime)
        probe.assert_called_once_with(adapter.MODEL,f.policy['symphony']['provider_session_ceiling'])
        archived = runtime/'provider-proof-history'/(hashlib.sha256(original).hexdigest()+'.json')
        self.assertEqual(archived.read_bytes(),original)
        self.assertEqual(json.loads((runtime/'provider-proof.json').read_text())['requested_model'],adapter.MODEL)
        self.assertEqual(immutable,{name:(runtime/name).read_bytes() for name in immutable})

    def test_retained_attempt_and_readonly_do_not_probe(self):
        f, issue, runtime, probe = self.provider_fixture()
        original = (runtime/'provider-proof.json').read_bytes()
        f.current.read_only = True
        with self.assertRaisesRegex(AdmissionError,'provider_unavailable_or_stale'):
            f.current.context(issue)
        f.current.read_only = False
        (runtime/'attempts'/issue).mkdir()
        with self.assertRaisesRegex(AdmissionError,'provider_unavailable_or_stale'):
            f.current.context(issue)
        probe.assert_not_called()
        self.assertEqual((runtime/'provider-proof.json').read_bytes(),original)
        self.assertFalse((runtime/'provider-proof-history').exists())

    def test_producer_pin_and_review_do_not_probe(self):
        f, issue, runtime, probe = self.provider_fixture()
        f.current.context(issue,review=True)
        f.current.config['source_sha256']['tools/delivery/symphony_launch.py'] = '0'*64
        with self.assertRaisesRegex(AdmissionError,'provider_source_pin'):
            f.current.context(issue)
        probe.assert_not_called()

    def test_failed_terminal_pool_lease_does_not_reserve_first_dispatch_scope(self):
        f, issue, runtime, probe = self.provider_fixture()
        task = json.loads((runtime/'manifest.json').read_text())['tasks'][issue]
        binding = dict(branch='bugfix/terminal-lease', head='a'*40, owner='previous-unit',
            write_roots=task['allowed_paths'], resources=task['resources'], task_sha256='b'*64)
        pool = Pool(f.policy['symphony']['pool_path'], f.policy)
        provider = dict(route='codex-chatgpt',available=True,checked_at=time.time(),session_ceiling=1)
        host = dict(cpu_millis=64000,available_memory_bytes=128*1024**3,available_disk_bytes=1024**4)
        pool.admit('previous-failed-unit',binding,provider,host)
        pool.finish('previous-failed-unit',True,'failed')
        self.assertEqual(pool.status()[0]['status'],'failed')
        f.current.context(issue)
        probe.assert_called_once()
        pool.admit('different-active-unit',binding,provider,host)
        with self.assertRaisesRegex(AdmissionError,'current_first_dispatch_ownership_conflict'):
            f.current.context(issue)
        pool.cancel('different-active-unit')
        with self.assertRaisesRegex(AdmissionError,'current_first_dispatch_ownership_conflict'):
            f.current.context(issue)
        self.assertEqual(pool.status()[1]['status'],'failed')

    def test_owner_policy_first_dispatch_refreshes_only_same_frozen_contract(self):
        f, issue, runtime, probe = self.provider_fixture()
        c = f.current
        manifest = json.loads((runtime/'manifest.json').read_text())
        task = manifest['tasks'][issue]
        request = json.loads((runtime/'requests'/(issue+'.json')).read_text())
        c.config['owner_intake_policy'] = dict(path=str(f.temp/'sealed-policy'),sha256='c'*64)
        contract = dict(issue_id=task['issue_id'],project_id=manifest['project_id'],
            scope=task['allowed_paths'],acceptance=task['acceptance'],resources=task['resources'],
            prompt=request['prompt'],timeout_seconds=request['timeout_seconds'])
        selected = dict(head=manifest['base_revision'],branch=manifest['branch'],
            checkout=json.loads((runtime/'current-admission.json').read_text())['source'])
        import stokowski_prepare as prepare
        authority = f.stack.enter_context(patch.object(prepare,'owner_intake_policy',
            return_value=dict(coordinator_runtime=str(c.runtime))))
        f.stack.enter_context(patch.object(prepare,'owner_policy_contract',return_value=contract))
        f.stack.enter_context(patch.object(prepare,'owner_policy_task_source',return_value=selected))
        legacy = f.stack.enter_context(patch.object(c,'_intake_authority',
            side_effect=AssertionError('Owner policy must not use legacy intake')))
        before = (runtime/'provider-proof.json').read_bytes()
        immutable = {name:(runtime/name).read_bytes() for name in
                     ('current-admission.json','manifest.json','requests/'+issue+'.json')}
        c.context(issue)
        authority.assert_called_once_with(c.config,creating=True)
        probe.assert_called_once()
        legacy.assert_not_called()
        self.assertEqual((runtime/'provider-proof-history'/
            (hashlib.sha256(before).hexdigest()+'.json')).read_bytes(),before)
        self.assertEqual(immutable,{name:(runtime/name).read_bytes() for name in immutable})
        (runtime/'provider-proof.json').write_bytes(before)
        selected['head'] = 'd'*40
        with self.assertRaisesRegex(AdmissionError,'current_first_dispatch_owner_policy_binding'):
            c.context(issue)
        self.assertEqual((runtime/'provider-proof.json').read_bytes(),before)
        probe.assert_called_once()
        selected['head'] = manifest['base_revision']
        authority.side_effect = AdmissionError('owner_policy_binding')
        with self.assertRaisesRegex(AdmissionError,'owner_policy_binding'):
            c.context(issue)
        probe.assert_called_once()

    def test_normal_workspace_seam_uses_self_contained_bundle_and_refuses_dirty_retained(self):
        f = self.fixture()
        issue, runtime = f.qualify(935)
        source = f.temp/'real-source'
        source.mkdir()
        def git(*args):
            return REAL_CHECK_OUTPUT(['git','-C',str(source),*args],text=True).strip()
        git('init','-b','bugfix/first-dispatch-test')
        (source/'owned.txt').write_text('source\n')
        git('add','owned.txt')
        git('-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','-m','fixture')
        head, tree = git('rev-parse','HEAD'), git('rev-parse','HEAD^{tree}')
        manifest = json.loads((runtime/'manifest.json').read_text())
        manifest.update(base_revision=head,branch='bugfix/first-dispatch-test')
        f.adapted()
        import stokowski.workspace as workspace
        with patch.object(f.current,'context',return_value=(runtime,manifest,source)), \
             patch.object(subprocess,'check_output',REAL_CHECK_OUTPUT):
            result = asyncio.run(workspace.ensure_workspace(f.runtime/'workspaces',issue.identifier,None))
            target = runtime/'workspaces'/issue.identifier
            self.assertEqual(result.path,target)
            self.assertEqual(REAL_CHECK_OUTPUT(['git','-C',str(target),'rev-parse','HEAD^{tree}'],text=True).strip(),tree)
            self.assertFalse((target/'.git/objects/info/alternates').exists())
            self.assertEqual(target.stat().st_mode & 0o777,0o700)
            self.assertFalse(adapter.clone_current_workspace(source,target,head,manifest['branch']))
            (target/'owned.txt').write_text('retained edit\n')
            with self.assertRaisesRegex(AdmissionError,'needs reconciliation'):
                adapter.clone_current_workspace(source,target,head,manifest['branch'])
            self.assertEqual((target/'owned.txt').read_text(),'retained edit\n')
            self.assertEqual(git('rev-parse','HEAD'),head)

    def test_frozen_controller_input_reopens_original_git_blob_without_rewriting_unit(self):
        f, issue, runtime, probe = self.provider_fixture()
        c = f.current
        manifest = json.loads((runtime/'manifest.json').read_bytes())
        task = manifest['tasks'][issue]
        request = json.loads((runtime/'requests'/(issue+'.json')).read_bytes())
        relative = 'tools/delivery/stokowski_adapter.py'
        controller = f.source/relative
        old_sha = adapter.file_sha(controller)
        def git(*args):
            return REAL_CHECK_OUTPUT(['git','-C',str(f.source),*args],text=True).strip()
        git('init','-b','bugfix/frozen-controller')
        git('add','.')
        git('-c','user.name=Fixture','-c','user.email=fixture@example.invalid',
            '-c','commit.gpgsign=false','commit','-m','Original controller')
        old_head = git('rev-parse','HEAD')
        controller.write_bytes(controller.read_bytes()+b'\n# Reviewed controller update fixture\n')
        git('add',relative)
        git('-c','user.name=Fixture','-c','user.email=fixture@example.invalid',
            '-c','commit.gpgsign=false','commit','-m','Reviewed descendant')
        c.config['source_head'] = git('rev-parse','HEAD')
        c.config['source_sha256'][relative] = adapter.file_sha(controller)
        protected = adapter.PROTECTED_OWNER
        protected.mkdir()
        old_path = protected/'owner-policy-original.json'
        target_prefix = 'test_stokowski_current_dispatch.CurrentDispatchTests.'
        contract = dict(issue_id=task['issue_id'],project_id=manifest['project_id'],
            scope=task['allowed_paths'],acceptance=task['acceptance'],resources=task['resources'],
            prompt=request['prompt'],timeout_seconds=request['timeout_seconds'],
            validation_targets=[target_prefix+'test_missing'])
        old_policy = dict(source_head=old_head,coordinator_runtime=str(c.runtime),contracts={issue:contract})
        f.write(old_path,old_policy)
        old_ref = dict(path=str(old_path),sha256=adapter.file_sha(old_path))
        current_policy = json.loads(json.dumps(dict(old_policy,source_head=c.config['source_head'])))
        current_policy['contracts'][issue]['validation_targets'] = [target_prefix+'test_correct']
        c.config['owner_intake_policy'] = dict(path=str(protected/'owner-policy-current.json'),sha256='e'*64)
        c.owner_custody = {'fixture':'separately qualified protected owner'}
        admission = json.loads((runtime/'current-admission.json').read_bytes())
        admission['inputs'] = {str(controller):old_sha,str(old_path):old_ref['sha256']}
        def bind_admission():
            f.write(runtime/'current-admission.json',admission)
            c.entries[issue]['admission_sha256'] = adapter.file_sha(runtime/'current-admission.json')
        bind_admission()
        import stokowski_prepare as prepare
        # Root file/custody qualification is an explicit fixture seam; the
        # actual context consumer, historical Git blob and ancestry are real.
        f.stack.enter_context(patch.object(adapter,'protected_owner_bytes',side_effect=lambda p:Path(p).read_bytes()))
        f.stack.enter_context(patch.object(prepare,'owner_intake_policy',side_effect=lambda config:
            old_policy if config['owner_intake_policy']==old_ref else current_policy))
        f.git.side_effect = lambda args,**kw: (REAL_CHECK_OUTPUT(args,**kw)
            if args[:3]==['git','-C',str(f.source)] else f.git_read(args,**kw))
        before = (runtime/'current-admission.json').read_bytes()
        self.assertEqual(c.context(issue,review=True)[0],runtime)
        self.assertEqual((runtime/'current-admission.json').read_bytes(),before)
        self.assertNotEqual(adapter.file_sha(controller),old_sha)
        candidate = f.temp/'candidate'
        validation_file = 'tests/delivery/test_stokowski_current_dispatch.py'
        (candidate/validation_file).parent.mkdir(parents=True)
        (candidate/validation_file).write_text('class CurrentDispatchTests:\n def test_correct(self): pass\n')
        selected = dict(validation_targets=[target_prefix+'test_correct'],validation_scope=[validation_file])
        failure = dict(spec=dict(profile='delivery-unit-focused',validation_targets=contract['validation_targets'],
            validation_scope=[validation_file]),selected=dict(candidate_root=str(candidate)))
        with patch.object(c,'postcoding_contract',return_value=({}, {},selected)):
            c._qualified_failed_validation_target_correction(issue,failure)
            failure['spec']['validation_targets'] = [target_prefix+'test_foreign']
            with self.assertRaisesRegex(AdmissionError,'native_failed_validation_target_authority'):
                c._qualified_failed_validation_target_correction(issue,failure)
        current_policy['contracts'][issue]['prompt'] = 'Changed authority'
        with self.assertRaisesRegex(AdmissionError,'current_declared_input_unavailable'):
            c.context(issue,review=True)
        current_policy['contracts'][issue]['prompt'] = request['prompt']
        admission['inputs'][str(controller)] = '0'*64
        bind_admission()
        with self.assertRaisesRegex(AdmissionError,'current_declared_input_unavailable'):
            c.context(issue,review=True)
        admission['inputs'][str(controller)] = old_sha
        data = f.temp/'ordinary-task-input.txt'
        data.write_text('changed task input')
        admission['inputs'][str(data)] = '0'*64
        bind_admission()
        with self.assertRaisesRegex(AdmissionError,'current_declared_input_unavailable'):
            c.context(issue,review=True)
        probe.assert_not_called()


if __name__ == '__main__':
    unittest.main()
