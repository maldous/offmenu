"""Reviewed eight-task manifests and native configuration; no provider calls."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import UUID
from tools.delivery import symphony_launch as launch
from tools.delivery.symphony_tasks import load_manifest, task_for_workspace
from tools.delivery.symphony_capacity import AdmissionError


class ManifestContracts(unittest.TestCase):
    def manifest(self):
        d=launch.default_manifest('a'*40);prototype=d['tasks'].pop('UIF-90')
        for n in range(1,9):
            task=copy.deepcopy(prototype);task['issue_id']=str(UUID(int=n));task['owner']='lane-'+str(n);task['allowed_paths']=['tests/lane-'+str(n)]
            d['tasks']['UIF-'+str(n)]=task
        return d

    def test_eight_tasks_prepare_under_configured_local_ceiling(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);p=root/'reviewed.json';p.write_text(json.dumps(self.manifest()))
            manifest=load_manifest(p,expected_head='a'*40)
            self.assertEqual(len(manifest['tasks']),8)
            self.assertEqual(task_for_workspace(manifest,'UIF-8')['owner'],'lane-8')
            facts={'source_branch':launch.BRANCH,'source_head':'a'*40,'tracked_source_clean':True,'native_bundle_hash_matches':True,'vendor_codex_exists':True}
            with patch.object(launch,'prerequisite',return_value=facts):
                workflow,receipt=launch.prepare(root/'runtime','gpt-6.1-sol',p)
                config=json.loads(workflow.read_text().split('---',2)[1]);self.assertEqual(config['agent']['max_concurrent_agents'],64)
                self.assertEqual(len(receipt['admitted_issue_names']),8)
                self.assertIn('--manifest',config['hooks']['before_run'])
                with self.assertRaisesRegex(RuntimeError,'already prepared'):launch.prepare(root/'runtime','gpt-6.1-sol',p)

    def test_actual_uif119_project_manifest_preserves_identity_and_hash(self):
        from tools.delivery.symphony_tasks import manifest_digest
        d = self.manifest()
        task = d['tasks']['UIF-1']
        task['issue_id'] = '3e6839ad-2f22-4ab1-8f6f-973c882daabd'
        d['tasks'] = {'UIF-119': task}
        legacy = manifest_digest(d)
        d['project_id'] = 'ffb6c7d9-4eff-46eb-a805-99f0cc2edfa0'
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory)/'manifest.json'
            p.write_text(json.dumps(d))
            self.assertEqual(load_manifest(p), d)
            self.assertNotEqual(manifest_digest(d), legacy)
            d['project_id'] = '00000000-0000-4000-8000-000000000001'
            p.write_text(json.dumps(d))
            with self.assertRaisesRegex(AdmissionError, 'manifest_identity'):
                load_manifest(p)

    def test_source_paths_and_duplicate_keys_fail_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/'manifest.json'
            for mutate in [lambda d:d.update(branch='feature/other'),lambda d:d['tasks']['UIF-1'].update(allowed_paths=['../outside']),lambda d:d['tasks']['UIF-1'].update(resources={'cpu_millis':True,'memory_bytes':1,'io_slots':1,'output_bytes':0})]:
                d=self.manifest();mutate(d);p.write_text(json.dumps(d))
                with self.assertRaises(AdmissionError):load_manifest(p,expected_head='a'*40)
            p.write_text('{"version":1,"version":1}')
            with self.assertRaisesRegex(AdmissionError,'duplicate'):load_manifest(p)

    def test_explicit_assessment_context_loads_only_bound_readonly_manifest(self):
        from test_native_harness_contract import project_binding
        binding=project_binding()
        d=self.manifest();task=d['tasks']['UIF-1']
        task.update(allowed_paths=[],stage='review',input_paths=['.github/workflows/sonar.yml','sonar-project.properties'],
            stage_binding=dict(entry={'origin':'reviewed-source-v1'},identity='d'*64,inputs={}))
        d.update(project_id=binding['project_id'],branch=binding['source']['branch'],
                 base_revision=binding['source']['head'],tasks={'UIF-1':task})
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/'manifest.json';p.write_text(json.dumps(d))
            self.assertEqual(load_manifest(p,expected_branch=None,project_binding=binding),d)
            with self.assertRaisesRegex(AdmissionError,'manifest_identity'):load_manifest(p,expected_branch=None)
            for mutate in [lambda v:v.update(project_id=launch.PROJECT_ID),
                           lambda v:v.update(base_revision='0'*40),
                           lambda v:v.update(branch='feature/wrong'),
                           lambda v:v['tasks']['UIF-1'].update(allowed_paths=['internal/cli/cli.go']),
                           lambda v:v['tasks']['UIF-1'].update(stage='coding')]:
                bad=copy.deepcopy(d);mutate(bad);p.write_text(json.dumps(bad))
                with self.assertRaises(AdmissionError):
                    load_manifest(p,expected_branch=None,project_binding=binding)
            bad=copy.deepcopy(d)
            for name in ('stage','input_paths','stage_binding'):bad['tasks']['UIF-1'].pop(name)
            bad['tasks']['UIF-1']['allowed_paths']=['internal/cli/cli.go'];p.write_text(json.dumps(bad))
            with self.assertRaisesRegex(AdmissionError,'manifest_assessment_read_only'):
                load_manifest(p,expected_branch=None,project_binding=binding)

    def test_explicit_binding_cannot_be_supplied_by_manifest_or_change_lease_identity(self):
        from test_native_harness_contract import project_binding
        from tools.delivery.symphony_tasks import manifest_digest,runtime_lease_ids
        d=self.manifest();identity=manifest_digest(d);leases=runtime_lease_ids('/synthetic/original',d)
        binding=project_binding('offmenu','product');binding['source'].update(head=d['base_revision'],branch=d['branch'])
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/'manifest.json';p.write_text(json.dumps(d))
            self.assertEqual(load_manifest(p,project_binding=binding),d)
            self.assertEqual(manifest_digest(d),identity)
            self.assertEqual(runtime_lease_ids('/synthetic/original',d),leases)
            p.write_text(json.dumps({**d,'project_binding':binding}))
            with self.assertRaisesRegex(AdmissionError,'manifest_fields'):load_manifest(p)

    def test_same_issue_in_two_project_contexts_keeps_disjoint_lease_identities(self):
        from test_native_harness_contract import project_binding
        from tools.delivery.symphony_tasks import runtime_lease_ids
        manifests=[]
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'manifest.json'
            for project in ('cq','offmenu'):
                binding=project_binding(project)
                d=self.manifest();task=d['tasks']['UIF-1']
                task.update(allowed_paths=[],stage='review',input_paths=['sonar-project.properties'],
                    stage_binding=dict(entry={'origin':'reviewed-source-v1'},identity='d'*64,inputs={}))
                d.update(project_id=binding['project_id'],base_revision=binding['source']['head'],
                    branch=binding['source']['branch'],tasks={'UIF-1':task})
                path.write_text(json.dumps(d))
                manifests.append(load_manifest(path,expected_branch=None,project_binding=binding))
            original=copy.deepcopy(manifests[1])
            self.assertNotEqual(runtime_lease_ids('/synthetic/shared',manifests[0]),
                                runtime_lease_ids('/synthetic/shared',manifests[1]))
            bad=project_binding();bad['repository']='maldous/offmenu'
            with self.assertRaises(AdmissionError):
                load_manifest(path,expected_branch=None,project_binding=bad)
            self.assertEqual(manifests[1],original)


if __name__=='__main__':unittest.main()
