"""Normal factory glue: real source/packet gates, offline Linear transport only."""
import asyncio
import copy
from dataclasses import asdict,replace
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

import httpx
import native_harness_linear as linear
import stokowski_prepare as prepare
import test_native_harness_runtime as fixtures
from symphony_capacity import AdmissionError


class WarrantedRuntimeGlueTests(unittest.TestCase):
    def setUp(self):
        # Reuse accepted b655's fixture; no local guard/Git/context override.
        self.f=fixtures.SealedCurrentFactoryTests(methodName='runTest')
        self.f.setUp();self.addCleanup(self.f.doCleanups)

    def pin(self,name,value):
        path=self.f.current.runtime/name
        path.write_text(json.dumps(value,sort_keys=True))
        return dict(path=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest())

    def test_real_factory_warranted_action_reaches_provider_once_and_reopens(self):
        f=self.f;current=f.current;fixture=f.f
        packet=copy.deepcopy(fixture.packet)
        source_root=fixture.fixture.source
        # Load the same installed bytes under the canonical module identities.
        for name in ('native_harness_linear','native_harness_runtime'):
            spec=importlib.util.spec_from_file_location(name,source_root/'tools/delivery'/(name+'.py'))
            module=importlib.util.module_from_spec(spec)
            holder=patch.dict(sys.modules,{name:module});holder.start();self.addCleanup(holder.stop)
            spec.loader.exec_module(module)
        adapter_module=sys.modules['native_harness_linear'];runtime=sys.modules['native_harness_runtime']
        legacy=adapter_module.plan_native_linear(current,fixture.binding,packet)
        self.assertEqual(legacy,fixtures.runtime.plan_delivery(packet['linear'],packet['policy']))
        signal=self.pin('warranted-signal.json',dict(check='Synthetic focused source regression'))
        producer=dict(kind='code-test',source_path='tools/delivery/native_harness_linear.py',
            source_sha256=current.config['source_sha256']['tools/delivery/native_harness_linear.py'])
        team=packet['linear']['projects'][0]['team_id']
        proposal=dict(schema='offmenu-new-work-proposal/1',parent_id=fixture.issue.id,
            project_id=fixture.binding.project_id,team_id=team,title='Fix the demonstrated bounded source gap',
            behavior='Preserve valid history when one bounded input is rejected.',
            scope=['tools/delivery/native_harness_linear.py'],rights='source-only-synthetic',
            acceptance=['Independent focused validation and review.'],source=packet['handoff']['source'],
            producer=producer,signal=signal,warrant='Retained focused test evidence establishes distinct useful work.')
        proposal_ref=self.pin('warranted-proposal.json',proposal)
        packet['handoff']['origin']['evidence']=signal
        packet['handoff']['evidence']=[signal,proposal_ref]
        packet['linear']['changes'][0]['handoff']=packet['handoff']
        packet['linear']['new_work']=proposal_ref
        resources=dict(cpu_millis=1000,memory_bytes=1610612736,io_slots=1,output_bytes=16777216)
        contract=dict(issue_id=fixture.issue.id,project_id=fixture.binding.project_id,purpose='Synthetic source evidence',
            scope=['README.md'],input_paths=[],acceptance=['Independent validation'],prompt='Source only',
            timeout_seconds=30,resources=resources,dependencies=[],assignee_id=None)
        policy=dict(schema='offmenu-owner-policy-intake/1',owner=current.config['owner'],source_head=current.config['source_head'],
            source_branch='feature/test-current',coordinator_runtime=str(current.runtime),expires_at=time.time()+300,
            resource_ceiling=resources,installation={},contracts={fixture.issue.identifier:contract},
            provider_requirements=dict(requested_model='gpt-6.1-sol',requested_effort='medium',route='codex-chatgpt',
                session_ceiling=1,max_age_seconds=300,checked_at_max_future_skew_seconds=5),
            new_work=dict(version=1,grants=[{k:proposal[k] for k in
                ('parent_id','project_id','team_id','producer','scope','rights','acceptance')}]))
        policy_path=f.protected/'owner-policy.json';policy_path.write_text(json.dumps(policy))
        config=copy.deepcopy(current.config)
        config['owner_intake_policy']=dict(path=str(policy_path),sha256=hashlib.sha256(policy_path.read_bytes()).hexdigest())
        published=current.root/'published-catalog.json';published.write_bytes(current.catalog.read_bytes())
        config['catalog']=str(published)
        # The sealed optional grant is separate from the untrusted packet.
        parsed=prepare.owner_intake_policy(config)
        self.assertEqual(parsed['new_work'],policy['new_work'])
        legacy_policy=copy.deepcopy(policy);legacy_policy.pop('new_work')
        with patch('stokowski_adapter.protected_owner_bytes',return_value=json.dumps(legacy_policy).encode()):
            legacy_config=dict(config,owner_intake_policy=dict(path=str(policy_path),
                sha256=hashlib.sha256(json.dumps(legacy_policy).encode()).hexdigest()))
            self.assertNotIn('new_work',prepare.owner_intake_policy(legacy_config))
        invalid=copy.deepcopy(policy);invalid['new_work']['grants'][0]['rights']='unbounded'
        invalid_raw=json.dumps(invalid).encode()
        with patch('stokowski_adapter.protected_owner_bytes',return_value=invalid_raw):
            invalid_config=dict(config,owner_intake_policy=dict(path=str(policy_path),sha256=hashlib.sha256(invalid_raw).hexdigest()))
            with self.assertRaisesRegex(AdmissionError,'owner_policy_new_work'):
                prepare.owner_intake_policy(invalid_config)
        def seal(value):
            config_path=f.protected/'current.json';config_path.write_text(json.dumps(value))
            binding_path=f.protected/'binding.json';custody=json.loads(binding_path.read_bytes())
            custody['config_sha256']=hashlib.sha256(config_path.read_bytes()).hexdigest();binding_path.write_text(json.dumps(custody))
            state=json.loads(current.state_path.read_bytes());state['config_sha256']=custody['config_sha256']
            current.state_path.write_text(json.dumps(state))
            return f.native.CurrentWork(current.runtime)
        # Admit the reusable sealed grant before a producer supplies new data.
        current=seal(config)
        # Publish exact packet/binding/config in the synthetic sealed fixture.
        preliminary=replace(fixture.binding,packet_sha256=fixtures.contract.fingerprint(packet))
        action=next(a for a in adapter_module.plan_native_linear(current,preliminary,packet)['actions']
                    if a['kind']=='linear-ensure-issue')
        bound=replace(preliminary,operation_id=action['action_id'])
        selection=dict(binding=asdict(bound),packet=self.pin('warranted-packet.json',packet),context={})
        f.selection_path.write_text(json.dumps(selection))
        config['native_harness_boundaries'][fixture.issue.identifier]['sha256']=hashlib.sha256(f.selection_path.read_bytes()).hexdigest()
        current=seal(config)
        nodes=[];writes=[];created='a30e157c-49d6-4e25-b53c-4dfe2f1fafed'
        def transport(request):
            payload=json.loads(request.content);query=payload['query']
            if query.startswith('mutation'):
                pending=json.loads(current.state_path.read_bytes())['native_harness_linear'][bound.operation_id]
                self.assertEqual(pending['status'],'pending')
                self.assertEqual(payload['variables']['input']['parentId'],fixture.issue.id)
                writes.append(payload)
                nodes.append(dict(id=created,identifier='UIF-999',title=proposal['title'],
                    description=adapter_module.new_work_body(proposal),project={'id':bound.project_id},
                    team={'id':team},parent={'id':bound.issue_id}))
                data={'issueCreate':{'success':True,'issue':nodes[-1]}}
            else:
                data=dict(issue=dict(id=bound.issue_id,project={'id':bound.project_id},team={'id':team}),
                    issues=dict(nodes=nodes,pageInfo=dict(hasNextPage=False,endCursor=None)))
            return httpx.Response(200,json={'data':data})
        from stokowski.linear import LinearClient
        client=LinearClient(endpoint='https://linear.invalid/graphql',api_key='offline-only')
        asyncio.run(client._client.aclose());client._client=httpx.AsyncClient(transport=httpx.MockTransport(transport))
        self.addCleanup(lambda:asyncio.run(client.close()))
        asyncio.run(current.continue_native_harness(linear_client=client))
        projection=current.state['tasks'][fixture.issue.identifier]['native_harness']['projection']
        self.assertEqual(projection['status'],'advanced',projection)
        self.assertEqual(projection['effect']['status'],'verified',projection)
        self.assertEqual(len(writes),1)
        reopened=f.native.CurrentWork(current.runtime)
        asyncio.run(reopened.continue_native_harness(linear_client=client))
        self.assertEqual(len(writes),1)


if __name__=='__main__':unittest.main()
