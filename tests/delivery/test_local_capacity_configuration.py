"""Local count configuration, native schema and diagnostics; no provider calls."""
import asyncio
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import AsyncMock, patch

import stokowski_adapter as adapter
import stokowski_prepare as prepare
from stokowski.config import parse_workflow_file, validate_config
from symphony_capacity import AdmissionError


class LocalCapacityConfiguration(unittest.TestCase):
    def test_generated_workflow_native_schema_and_dry_run_follow_policy(self):
        for ceiling in (4,64):
            with self.subTest(ceiling=ceiling), tempfile.TemporaryDirectory() as directory:
                source=Path(directory).resolve()
                root=source/'.delivery/stokowski';root.mkdir(parents=True)
                runtime=root/'current'
                catalog=root/'catalog.json';catalog.write_text('{"version":1,"entries":[]}')
                (root/'installation.json').write_text('{}')
                policy=json.loads((prepare.SOURCE/'tools/delivery/capacity-policy.json').read_bytes())
                policy['symphony'].update(max_concurrent_agents=ceiling,provider_session_ceiling=ceiling)
                policy_path=source/'tools/delivery/capacity-policy.json'
                policy_path.parent.mkdir(parents=True);policy_path.write_text(json.dumps(policy))
                # The generated current seal is outside this test's scope. The
                # preparer and pinned native workflow parser run their real code.
                with patch.object(prepare,'SOURCE',source), patch.object(prepare,'CurrentWork'), \
                     patch.object(prepare,'file_sha',return_value='a'*64), \
                     patch.object(prepare.subprocess,'check_output',return_value='b'*40), \
                     patch.object(sys,'argv',['prepare','--current','--runtime',str(runtime),
                         '--runtime-root',str(root),'--catalog',str(catalog),'--owner','synthetic']), \
                     redirect_stdout(io.StringIO()) as output:
                    prepare.main()
                self.assertEqual(json.loads(output.getvalue())['coding_ceiling'],ceiling)
                definition=parse_workflow_file(runtime/'workflow.yaml')
                self.assertEqual(definition.config.agent.max_concurrent_agents,ceiling)
                route=adapter.project_route(adapter.PROJECT)
                with patch.dict('os.environ',{'OFFMENU_LINEAR_API_KEY':'synthetic'}):
                    errors=validate_config(definition.config)
                adapter.validate_project_workflow(definition.config,policy,[route],errors)
                definition.config.agent.max_concurrent_agents=ceiling+1
                with self.assertRaises(AdmissionError):
                    adapter.validate_project_workflow(definition.config,policy,[route],[])
                client=AsyncMock()
                client.fetch_candidate_issues.return_value=[]
                with patch.object(adapter,'SOURCE',source), patch.object(adapter,'verify_install'), \
                     patch.object(adapter,'credential',return_value='synthetic'), \
                     patch.object(adapter,'install_adapters'), \
                     patch.object(adapter,'load_manifest',return_value=dict(project_id=adapter.PROJECT,tasks={})), \
                     patch('stokowski.linear.LinearClient',return_value=client), \
                     patch.dict('os.environ',{'OFFMENU_LINEAR_API_KEY':'synthetic'}), \
                     redirect_stdout(io.StringIO()) as output:
                    asyncio.run(adapter._run(runtime,1,dry_run=True))
                self.assertEqual(json.loads(output.getvalue())['coding_ceiling'],ceiling)

    def test_owner_provider_ceiling_follows_reviewed_capacity(self):
        with tempfile.TemporaryDirectory() as directory:
            source=Path(directory).resolve()
            path=source/'tools/delivery/capacity-policy.json';path.parent.mkdir(parents=True)
            resources=dict(cpu_millis=1000,memory_bytes=1610612736,io_slots=1,output_bytes=536870912)
            light=dict(cpu_millis=125,memory_bytes=536870912,io_slots=.125,output_bytes=16777216)
            config=dict(owner='synthetic',source_head='a'*40,runtime_root=str(source))
            policy=dict(schema='offmenu-owner-policy-intake/1',owner='synthetic',source_head='a'*40,
                source_branch='feature/synthetic',coordinator_runtime=str(source/'current'),
                expires_at=time.time()+300,resource_ceiling=resources,installation={},
                provider_requirements=dict(requested_model=adapter.MODEL,requested_effort='medium',
                    route='codex-chatgpt',session_ceiling=64,max_age_seconds=300,checked_at_max_future_skew_seconds=5),
                contracts={'UIF-801':dict(issue_id='00000000-0000-4000-8000-000000000801',
                    project_id=adapter.PROJECT,purpose='Synthetic',scope=['tests/example.py'],input_paths=[],
                    acceptance=['Synthetic'],prompt='Synthetic',timeout_seconds=60,
                    resources=light,dependencies=[],assignee_id=None)})
            for ceiling in (4,64):
                path.write_text(json.dumps(dict(symphony=dict(provider_session_ceiling=ceiling))))
                for requested,accepted in ((1,True),(ceiling,True),(ceiling+1,False),(True,False)):
                    with self.subTest(ceiling=ceiling,requested=requested):
                        policy['provider_requirements']['session_ceiling']=requested
                        raw=json.dumps(policy).encode()
                        config['owner_intake_policy']=dict(path=str(source/'owner-policy.json'),
                            sha256=hashlib.sha256(raw).hexdigest())
                        with patch.object(prepare,'SOURCE',source), \
                             patch.object(adapter,'protected_owner_bytes',return_value=raw):
                            if accepted:prepare.owner_intake_policy(config,creating=True)
                            else:
                                with self.assertRaisesRegex(AdmissionError,'owner_policy_binding'):
                                    prepare.owner_intake_policy(config,creating=True)
