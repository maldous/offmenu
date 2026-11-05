"""Actual pinned LinearClient/HTTP transport, durable CurrentWork.save, no network."""
import asyncio
from dataclasses import dataclass, replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx
from stokowski.linear import LinearClient
from stokowski_adapter import CurrentWork
from native_harness_contract import fingerprint
from native_harness_linear import LinearEffectHold, NativeLinearAdapter, STORE, milestone_body
from linear_delivery import plan_delivery
import test_linear_delivery as planner_fixtures

ISSUE, PROJECT, SECOND = planner_fixtures.ISSUE, planner_fixtures.PROJECT, planner_fixtures.SECOND


@dataclass(frozen=True)
class Binding:
    issue_id: str
    project_id: str
    owner: str
    packet_sha256: str
    operation_id: str
    phase: str
    unit_sha256: str


class CurrentFixture:
    """Use the ORIGINAL CurrentWork.save and its atomic/fsynced file custody."""
    save = CurrentWork.save

    def __init__(self, path):
        self.state_path = path
        self.state = json.loads(path.read_text()) if path.exists() else {'owner': 'root-owner'}
        self.read_only = False
        self.stopping = False
        self.config = {'owner': 'root-owner'}
        self.route = {'project_id': PROJECT}
        self.entries = {'UIF-123': {'issue_id': ISSUE}}
        self.guard_failure = False

    def guard(self):
        if self.guard_failure:
            raise LinearEffectHold('fixture_owner_drift')


class NativeLinearTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'current-owner.json'
        self.current = CurrentFixture(self.path)
        fixture = planner_fixtures.LinearDeliveryTests()
        fixture.setUp()
        self.fixture = fixture
        self.actions = plan_delivery(fixture.request, fixture.policy)['actions']
        self.link = next(a for a in self.actions if a['kind'] == 'linear-link-pr')
        self.milestone = next(a for a in self.actions if a['kind'] == 'linear-record-source-milestone')
        self.nodes = []
        self.calls = []
        self.writes = []
        self.mode = 'normal'
        self.identity = {'id': ISSUE, 'project': {'id': PROJECT}}
        self.page_count = 0
        self.client = LinearClient(endpoint='https://linear.invalid/graphql', api_key='synthetic-test-only')
        await self.client._client.aclose()
        self.client._client = httpx.AsyncClient(transport=httpx.MockTransport(self.transport))
        self.addAsyncCleanup(self.client.close)
        self.adapter = NativeLinearAdapter(self.client)

    def binding(self, action=None):
        action = action or self.link
        return Binding(ISSUE, PROJECT, 'root-owner', 'a' * 64,
                       action['action_id'], 'linear', 'b' * 64)

    def transport(self, request):
        content = json.loads(request.content)
        self.calls.append(content)
        query, variables = content['query'], content['variables']
        if query.startswith('mutation'):
            # Assert intent reached durable ORIGINAL owner custody before request.
            disk = json.loads(self.path.read_text())
            operation = self.binding(self.active_action).operation_id
            assert disk[STORE][operation]['status'] == 'pending'
            self.writes.append(content)
            payload = variables['input']
            if 'attachmentCreate' in query:
                assert payload == {'issueId': ISSUE, 'url': self.link['url'], 'title': 'OffMenu source PR'}
                self.nodes.append({'id': 'attachment-id', 'url': payload['url']})
                key = 'attachmentCreate'
            elif 'issueRelationCreate' in query:
                assert payload == {'issueId': SECOND, 'relatedIssueId': ISSUE, 'type': 'blocks'}
                self.nodes.append({'id': 'relation-id', 'type': 'blocks',
                                   'issue': {'id': SECOND, 'state': {'type': 'started'}},
                                   'relatedIssue': {'id': ISSUE}})
                key = 'issueRelationCreate'
            else:
                assert 'commentCreate' in query and payload['issueId'] == ISSUE
                assert 'issueUpdate' not in query and 'stateId' not in payload
                self.nodes.append({'id': 'comment-id', 'body': payload['body']})
                key = 'commentCreate'
            if self.mode == 'cancel-after-effect':
                raise asyncio.CancelledError()
            if self.mode == 'lost-reply':
                raise httpx.ReadTimeout('synthetic lost response', request=request)
            if self.mode in ('unknown-no-effect', 'denied'):
                self.nodes.clear()
                if self.mode == 'denied':
                    return httpx.Response(403, json={'errors': [{'message': 'not allowed'}]})
                raise httpx.ReadTimeout('synthetic uncertain transport', request=request)
            if self.mode == 'false-success':
                self.nodes.clear()
                return httpx.Response(200, json={'data': {key: {'success': False}}})
            return httpx.Response(200, json={'data': {key: {'success': True}}})
        field = ('attachments' if 'attachments(' in query else
                 'inverseRelations' if 'inverseRelations(' in query else 'comments')
        if self.mode == 'stop-after-read':
            self.current.stopping = True
        if self.mode == 'read-error':
            return httpx.Response(200, json={'errors': [{'message': 'synthetic read failure'}]})
        if self.mode == 'paged':
            self.page_count += 1
            after = variables['after']
            nodes = [] if after is None else self.nodes
            info = {'hasNextPage': after is None, 'endCursor': 'cursor-1'}
        elif self.mode == 'cursor-loop':
            nodes, info = [], {'hasNextPage': True, 'endCursor': 'same-cursor'}
        else:
            nodes, info = self.nodes, {'hasNextPage': False, 'endCursor': None}
        connection = {'nodes': nodes, 'pageInfo': info}
        if self.mode == 'missing-pagination':
            del connection['pageInfo']
        return httpx.Response(200, json={'data': {'issue': {**self.identity, field: connection}}})

    async def step(self, action=None, binding=None):
        self.active_action = action or self.link
        return await self.adapter.step(self.current, binding or self.binding(self.active_action), self.active_action)

    def reopen(self):
        self.current = CurrentFixture(self.path)
        self.adapter = NativeLinearAdapter(self.client)

    async def test_attachment_one_write_with_intent_and_fresh_readback_reopen(self):
        result = await self.step()
        self.assertEqual(result, {'operation_id': self.link['action_id'], 'status': 'verified', 'child_tree_gone': True})
        self.reopen()
        self.assertEqual((await self.step())['status'], 'verified')
        self.assertEqual(len(self.writes), 1)
        self.assertEqual(self.current.state[STORE][self.link['action_id']]['evidence']['native_ids'], ['attachment-id'])

    async def test_read_only_observe_ready_then_native_noop_requires_no_write(self):
        binding = self.binding()
        self.assertEqual((await self.adapter.observe(self.current, binding, self.link))['status'], 'ready')
        self.assertFalse(self.path.exists())
        self.nodes = [{'id': 'existing', 'url': self.link['url']}]
        self.assertEqual((await self.step())['status'], 'verified')
        self.assertEqual(self.writes, [])

    async def test_lost_mutation_reply_reconciles_native_effect_without_retry(self):
        self.mode = 'lost-reply'
        self.assertEqual((await self.step())['status'], 'verified')
        self.reopen()
        self.assertEqual((await self.step())['status'], 'verified')
        self.assertEqual(len(self.writes), 1)

    async def test_unknown_absence_never_retries_after_persisted_reentry(self):
        self.mode = 'unknown-no-effect'
        self.assertEqual((await self.step())['status'], 'unknown')
        self.reopen()
        self.mode = 'normal'
        self.assertEqual((await self.step())['status'], 'unknown')
        self.assertEqual(len(self.writes), 1)
        self.nodes = [{'id': 'late-effect', 'url': self.link['url']}]
        self.assertEqual((await self.step())['status'], 'verified')
        self.assertEqual(len(self.writes), 1)

    async def test_cancellation_after_effect_retains_pending_intent(self):
        self.mode = 'cancel-after-effect'
        with self.assertRaises(asyncio.CancelledError):
            await self.step()
        self.assertEqual(json.loads(self.path.read_text())[STORE][self.link['action_id']]['status'], 'pending')
        self.reopen()
        self.assertEqual((await self.step())['status'], 'verified')
        self.assertEqual(len(self.writes), 1)

    async def test_save_failure_prevents_every_external_mutation(self):
        with patch.object(self.current, 'save', side_effect=OSError('synthetic fsync failure')):
            with self.assertRaises(OSError):
                await self.step()
        self.assertEqual(self.writes, [])

    async def test_read_failure_and_incomplete_pagination_never_authorize_write(self):
        for mode in ('read-error', 'missing-pagination', 'cursor-loop'):
            self.mode = mode
            self.assertEqual((await self.step())['status'], 'unknown')
        self.assertEqual(self.writes, [])
        self.assertFalse(self.path.exists())

    async def test_readback_scans_next_page_before_noop(self):
        self.mode = 'paged'
        self.nodes = [{'id': 'existing-page-two', 'url': self.link['url']}]
        self.assertEqual((await self.step())['status'], 'verified')
        self.assertEqual(self.page_count, 2)
        self.assertEqual(self.writes, [])

    async def test_scope_and_action_fingerprint_drift_fail_before_transport(self):
        for bound in (replace(self.binding(), owner='other'),
                      replace(self.binding(), project_id=SECOND),
                      replace(self.binding(), issue_id=SECOND),
                      replace(self.binding(), operation_id='f' * 64)):
            with self.assertRaises(LinearEffectHold):
                await self.step(binding=bound)
        self.assertEqual(self.calls, [])
        broken = {**self.link, 'url': self.link['url'] + '9'}
        with self.assertRaises(LinearEffectHold):
            await self.step(action=broken)
        self.assertEqual(self.calls, [])

    async def test_same_operation_cannot_rebind_owner_packet_on_restart(self):
        self.mode = 'unknown-no-effect'
        await self.step()
        self.reopen()
        with self.assertRaisesRegex(LinearEffectHold, 'custody_conflict'):
            await self.step(binding=replace(self.binding(), packet_sha256='f' * 64))
        self.assertEqual(len(self.writes), 1)

    async def test_dependency_direction_readback_is_not_completion(self):
        body = {'version': 1, 'kind': 'linear-ensure-dependency', 'issue_id': ISSUE,
                'project_id': PROJECT, 'blocked_by_id': SECOND}
        action = {**body, 'action_id': fingerprint(body)}
        self.assertEqual((await self.step(action))['status'], 'verified')
        evidence = self.current.state[STORE][action['action_id']]['evidence']
        self.assertEqual(evidence['blocker_state_type'], 'started')
        self.assertNotIn('dependencies_satisfied', evidence)
        self.reopen()
        self.assertEqual((await self.step(action))['status'], 'verified')
        self.assertEqual(len(self.writes), 1)

    async def test_milestone_exact_marker_and_structured_content_no_done(self):
        self.assertEqual((await self.step(self.milestone))['status'], 'verified')
        self.assertEqual(self.nodes[0]['body'], milestone_body(self.milestone))
        self.assertNotIn('Done', self.nodes[0]['body'])
        self.reopen()
        self.assertEqual((await self.step(self.milestone))['status'], 'verified')
        self.assertEqual(len(self.writes), 1)

    async def test_marker_alone_or_conflicting_content_cannot_qualify_or_duplicate(self):
        marker = 'native-source-milestone:' + self.milestone['milestone_id']
        for body in (marker, milestone_body(self.milestone) + '\nforged tail'):
            self.nodes = [{'id': 'conflicting', 'body': body}]
            self.assertEqual((await self.step(self.milestone))['status'], 'unknown')
        self.assertEqual(self.writes, [])

    async def test_verified_effect_removed_later_cannot_replay(self):
        await self.step()
        self.nodes.clear()
        self.reopen()
        self.assertEqual((await self.step())['status'], 'unknown')
        self.assertEqual(len(self.writes), 1)

    async def test_native_project_drift_on_readback_blocks_write(self):
        self.identity['project']['id'] = SECOND
        self.assertEqual((await self.step())['status'], 'unknown')
        self.assertEqual(self.writes, [])

    async def test_explicit_failure_is_not_permission_to_retry(self):
        self.mode = 'false-success'
        self.assertEqual((await self.step())['status'], 'failed')
        self.reopen()
        self.mode = 'normal'
        self.assertEqual((await self.step())['status'], 'failed')
        self.assertEqual(len(self.writes), 1)

    async def test_mutation_http_denial_never_replayed(self):
        self.mode = 'denied'
        self.assertEqual((await self.step())['status'], 'denied')
        self.reopen()
        self.mode = 'normal'
        self.assertEqual((await self.step())['status'], 'denied')
        self.assertEqual(len(self.writes), 1)
        self.mode = 'read-error'
        self.assertEqual((await self.step())['status'], 'denied')
        self.assertEqual(len(self.writes), 1)

    async def test_pending_intent_before_mutation_is_not_absence_permission(self):
        binding = self.binding()
        from dataclasses import asdict
        self.current.state[STORE] = {binding.operation_id: {
            'version': 1, 'binding': asdict(binding), 'action': self.link,
            'status': 'pending', 'evidence': None}}
        self.current.save()
        self.reopen()
        self.assertEqual((await self.step())['status'], 'unknown')
        self.assertEqual(self.writes, [])

    async def test_owner_stop_during_native_read_prevents_mutation(self):
        self.mode = 'stop-after-read'
        with self.assertRaisesRegex(LinearEffectHold, 'owner_stopped'):
            await self.step()
        self.assertEqual(self.writes, [])
        self.assertFalse(self.path.exists())

    async def test_duplicate_matching_milestone_is_a_hold_not_verified(self):
        self.nodes = [{'id': name, 'body': milestone_body(self.milestone)} for name in ('one', 'two')]
        self.assertEqual((await self.step(self.milestone))['status'], 'unknown')
        self.assertEqual(self.writes, [])


class WarrantedWorkTests(unittest.IsolatedAsyncioTestCase):
    """Real CurrentWork/gate/save; disposable Source/Git/custody and HTTP seams."""
    def setUp(self):
        self.provider_fetch=LinearClient.fetch_candidate_issues
        ReusableAdmittedParentTests.setUp(self)
        import stokowski_adapter as adapter
        custody={'fixture':'qualified owner'}
        # Real config/catalog bytes and actual constructor checks; only the
        # protected Root namespace/custody qualification is a synthetic seam.
        catalog=self.current.catalog
        self.enterContext(patch.object(adapter,'PROTECTED_OWNER',catalog.parent))
        def selected_config(runtime):
            path=runtime/'current.json'
            return adapter.read_record(path),path,custody
        def protected_bytes(path):
            self.assertEqual(Path(path),catalog)
            return catalog.read_bytes()
        self.enterContext(patch.object(adapter,'protected_owner_bytes',side_effect=protected_bytes))
        self.enterContext(patch.object(adapter,'current_config',side_effect=selected_config))
        self.current.owner_custody=custody
        fixture_git=self.fixture.git.side_effect
        def source_git(argv,**kwargs):
            # Root-owned SOURCE uses Git's explicit-directory trust form. The
            # existing disposable source fixture recognizes its normalized form.
            if argv[:4]==['git','-c','safe.directory='+str(self.fixture.source),'-C']:
                argv=['git',*argv[3:]]
            return fixture_git(argv,**kwargs)
        self.fixture.git.side_effect=source_git
        # A genuine restart qualifies the native-harness controller closure,
        # not only the gate files used by the original admitted-parent fixture.
        import shutil
        import stokowski_adapter as current_adapter
        source=Path(__file__).resolve().parents[2]
        for name in ('tools/delivery/native_harness_runtime.py','tools/delivery/native_harness_contract.py',
                     'tools/delivery/linear_delivery.py','tools/delivery/release_qualification.py',
                     'src/offmenu/delivery/engine.py','src/offmenu/delivery/status.py'):
            target=self.fixture.source/name;target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(source/name,target)
            self.current.config['source_sha256'][name]=current_adapter.file_sha(target)
        self.fixture.write(self.current.config_path,self.current.config)
        self.current.config_sha=current_adapter.file_sha(self.current.config_path)
        self.current.state['config_sha256']=self.current.config_sha
        self.current.save();self.current.guard()

    async def asyncSetUp(self):
        import copy
        self.root=self.current.runtime;self.path=self.current.state_path
        self.source_pins=self.current.config['source_sha256']
        self.nodes=[];self.writes=[];self.calls=[];self.mode='normal'
        self.created_id='a30e157c-49d6-4e25-b53c-4dfe2f1fafed'
        self.client=LinearClient(endpoint='https://linear.invalid/graphql',api_key='synthetic-test-only')
        await self.client._client.aclose()
        self.client._client=httpx.AsyncClient(transport=httpx.MockTransport(self.transport))
        self.addAsyncCleanup(self.client.close)
        self.unit=ReusableAdmittedParentTests.select_parent(self,0)
        self.signal=self.proposal['signal']
        self.baseline_entries=copy.deepcopy(self.current.entries)
        self.baseline_intake=copy.deepcopy(self.current.state.get('intake',{}))
        self.rebind()

    def pin(self,name,value):
        import hashlib
        path=self.root/name;self.fixture.write(path,value)
        return dict(path=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest())

    def rebind(self):
        from dataclasses import asdict
        from stokowski_adapter import file_sha
        ref=self.pin('proposal-'+fingerprint(self.proposal)+'.json',self.proposal)
        self.packet['handoff']['evidence']=[self.signal,ref]
        self.packet['linear']['new_work']=ref
        self.packet['linear']['changes'][0]['handoff']=self.packet['handoff']
        preliminary=Binding(self.issue.id,self.project,self.owner,fingerprint(self.packet),'0'*64,
                            'linear',fingerprint(self.unit))
        actions=self.linear.plan_native_linear(self.current,preliminary,self.packet)['actions']
        self.action=next(a for a in actions if a['kind']=='linear-ensure-issue')
        self.bound=replace(preliminary,operation_id=self.action['action_id'])
        self.selected=dict(binding=asdict(self.bound),packet=self.pin('packet-'+self.bound.packet_sha256+'.json',self.packet),context={})
        selected_ref=self.pin('selection-'+self.bound.operation_id+'.json',self.selected)
        self.current.config['native_harness_boundaries'][self.issue.identifier]=selected_ref
        self.fixture.write(self.current.config_path,self.current.config)
        self.current.config_sha=file_sha(self.current.config_path);self.current.state['config_sha256']=self.current.config_sha
        self.current.save();self.current.guard();self.adapter=NativeLinearAdapter(self.client)

    def reopen(self):
        self.current=CurrentWork(self.current.runtime)
        def selected(identifier):
            with patch.object(self.current,'owner_custody',{'fixture':'qualified owner'}):
                return CurrentWork._native_harness_selection(self.current,identifier)
        self.current._native_harness_selection=selected
        self.source_pins=self.current.config['source_sha256']
        self.adapter=NativeLinearAdapter(self.client)

    def node(self, identifier=None):
        return dict(id=identifier or self.created_id, identifier='UIF-999', title=self.proposal['title'],
                    description=self.linear.new_work_body(self.proposal), project={'id': self.project},
                    team={'id': planner_fixtures.TEAM}, parent={'id': self.issue.id})

    def transport(self, request):
        content = json.loads(request.content); self.calls.append(content)
        query, variables = content['query'], content['variables']
        if query.startswith('mutation'):
            disk = json.loads(self.path.read_text())
            assert disk[STORE][self.bound.operation_id]['status'] == 'pending'
            assert 'issueCreate' in query
            payload = variables['input']
            assert set(payload) == {'teamId', 'projectId', 'parentId', 'title', 'description'}
            assert payload['description'] == self.linear.new_work_body(self.proposal)
            self.writes.append(content)
            if self.mode == 'denied':
                return httpx.Response(403, json={'errors': [{'message': 'synthetic denial'}]})
            if self.mode == 'unknown-no-effect':
                raise httpx.ReadTimeout('synthetic timeout', request=request)
            self.nodes.append(self.node())
            if self.mode == 'cancel-after-effect':
                raise asyncio.CancelledError()
            if self.mode == 'lost-reply':
                raise httpx.ReadTimeout('synthetic lost reply', request=request)
            return httpx.Response(200, json={'data': {'issueCreate': {'success': True, 'issue': {'id': self.created_id}}}})
        if 'projectSlug' in variables:
            # The real provider candidate reader observes only eligible native
            # state later; the creation adapter never dispatches this issue.
            nodes = [{**node, 'state': {'name': 'Backlog'}, 'labels': {'nodes': []},
                      'inverseRelations': {'nodes': []}} for node in self.nodes
                     if 'Backlog' in variables['states']]
            return httpx.Response(200, json={'data': {'issues': {'nodes': nodes,
                'pageInfo': {'hasNextPage': False, 'endCursor': None}}}})
        assert 'NativeWorkRead' in query and 'includeArchived:true' in query
        if self.mode == 'read-error':
            return httpx.Response(200, json={'errors': [{'message': 'synthetic unavailable'}]})
        if self.mode == 'stop-after-read':
            self.current.stopping = True
        after = variables['after']
        nodes = [] if self.mode == 'paged' and after is None else self.nodes
        info = {'hasNextPage': self.mode == 'paged' and after is None, 'endCursor': 'page-two'}
        return httpx.Response(200, json={'data': {
            'issue': {'id': self.issue.id, 'project': {'id': self.project}, 'team': {'id': planner_fixtures.TEAM}},
            'issues': {'nodes': nodes, 'pageInfo': info}}})

    async def step(self):
        return await self.adapter.step(self.current, self.bound, self.action)

    async def test_first_creation_is_durable_and_only_native_readback_verifies(self):
        result = await self.step()
        self.assertEqual(result['status'], 'verified')
        self.assertEqual(len(self.writes), 1)
        self.assertEqual(self.current.state[STORE][self.bound.operation_id]['evidence']['native_ids'], [self.created_id])
        self.reopen(); self.assertEqual((await self.step())['status'], 'verified')
        self.assertEqual(len(self.writes), 1)
        # Creation starts no coding and adds no local catalog entry or queue.
        self.assertEqual(self.current.entries,self.baseline_entries)
        self.assertEqual(self.current.state.get('intake',{}),self.baseline_intake)

    async def test_semantic_native_duplicate_on_later_page_is_reused(self):
        self.nodes = [self.node()]; self.mode = 'paged'
        self.assertEqual((await self.step())['status'], 'verified')
        self.assertEqual(self.writes, [])
        self.assertEqual(len(self.calls), 2)

    async def test_later_native_provider_poll_still_applies_state_selection(self):
        self.assertEqual((await self.step())['status'],'verified')
        # Exercise the real product provider reader captured before the gate
        # fixture installs its Orchestrator fetch mock. Fetching metadata is
        # separate from CurrentWork admission: it never creates a local child.
        route=self.current.route['project_slug']
        self.assertEqual(await self.provider_fetch(self.client,route,['Todo']),[])
        candidates=await self.provider_fetch(self.client,route,['Backlog'])
        self.assertEqual([issue.id for issue in candidates],[self.created_id])
        self.assertEqual(self.current.entries,self.baseline_entries)
        self.assertEqual(len(self.writes),1)

    async def test_lost_reply_is_resolved_by_original_native_identity(self):
        self.mode = 'lost-reply'
        self.assertEqual((await self.step())['status'], 'verified')
        self.reopen(); self.mode = 'normal'
        self.assertEqual((await self.step())['status'], 'verified')
        self.assertEqual(len(self.writes), 1)

    async def test_supported_4096_warrant_verifies_native_body_and_reopen_once(self):
        self.proposal['warrant'] = 'w'*4096
        self.rebind()
        body = self.linear.new_work_body(self.proposal)
        self.assertGreater(len(body), 4096)
        self.assertEqual((await self.step())['status'], 'verified')
        evidence = self.current.state[STORE][self.bound.operation_id]['evidence']
        self.assertEqual(evidence['native_ids'], [self.created_id])
        self.assertEqual(evidence['native_body_sha256'], self.linear.native_text_digest(body))
        self.reopen()
        self.assertEqual((await self.step())['status'], 'verified')
        self.assertEqual(len(self.writes), 1)

    async def test_native_body_digest_failure_holds_before_intent_or_create(self):
        with patch.object(self.linear, 'new_work_body', return_value='x'*262145):
            with self.assertRaisesRegex(LinearEffectHold, 'new_work_native_text_bounds'):
                await self.step()
        self.assertEqual(self.writes, [])
        self.assertNotIn(self.bound.operation_id,json.loads(self.path.read_text()).get(STORE,{}))

    async def test_body_digest_precedes_create_and_returned_uuid_precedes_read_hash(self):
        digest = self.linear.native_text_digest
        before_create = 0

        def checked_digest(body):
            nonlocal before_create
            if not self.writes:
                self.assertNotIn(self.bound.operation_id,json.loads(self.path.read_text()).get(STORE,{}))
                before_create += 1
            else:
                record = json.loads(self.path.read_text())[STORE][self.bound.operation_id]
                self.assertEqual(record['evidence']['created_id'], self.created_id)
            return digest(body)

        with patch.object(self.linear, 'native_text_digest', side_effect=checked_digest):
            self.assertEqual((await self.step())['status'], 'verified')
        self.assertEqual(before_create, 1)
        self.assertEqual(len(self.writes), 1)

    async def test_verified_identity_and_full_content_cannot_silently_rebind(self):
        self.assertEqual((await self.step())['status'], 'verified')
        self.mode = 'read-error'
        self.assertEqual((await self.step())['status'], 'unknown')
        self.reopen(); self.mode = 'normal'
        old = self.nodes[0]
        self.nodes = [{**old, 'id': '34ef9e1d-f5e8-42e8-abd7-e6459d4c668c'}]
        with self.assertRaisesRegex(LinearEffectHold, 'created_identity'):
            await self.step()
        content = json.loads(old['description'].split('\n\n', 1)[1])
        content['provenance']['warrant'] = 'Changed provenance after verification.'
        self.nodes = [{**old, 'description': old['description'].split('\n\n', 1)[0] + '\n\n' + json.dumps(content)}]
        with self.assertRaisesRegex(LinearEffectHold, 'created_content'):
            await self.step()
        self.assertEqual(len(self.writes), 1)

    async def test_lost_reply_and_cancelled_effect_reconcile_without_second_create(self):
        self.mode = 'cancel-after-effect'
        with self.assertRaises(asyncio.CancelledError):
            await self.step()
        self.assertEqual(json.loads(self.path.read_text())[STORE][self.bound.operation_id]['status'], 'pending')
        self.reopen(); self.mode = 'normal'
        self.assertEqual((await self.step())['status'], 'verified')
        self.assertEqual(len(self.writes), 1)

    async def test_unknown_no_effect_and_changed_signal_never_replays(self):
        self.mode = 'unknown-no-effect'
        self.assertEqual((await self.step())['status'], 'unknown')
        self.reopen(); self.mode = 'normal'
        self.assertEqual((await self.step())['status'], 'unknown')
        # A new producer observation cannot bypass the same semantic hold.
        self.proposal['warrant'] += ' Newly observed evidence; original effect still unknown.'
        self.rebind()
        self.assertEqual((await self.step())['status'], 'unknown')
        self.assertEqual(len(self.writes), 1)
        self.nodes = [self.node()]
        self.assertEqual((await self.step())['status'], 'verified')
        self.assertEqual(len(self.writes), 1)

    async def test_acceptance_reordering_cannot_repeat_unknown_creation(self):
        import copy
        self.proposal['acceptance'].append('Retain uncertain creation evidence.')
        self.rebind()
        first_id = self.bound.operation_id
        self.mode = 'unknown-no-effect'
        self.assertEqual((await self.step())['status'], 'unknown')
        original = copy.deepcopy(json.loads(self.path.read_text())[STORE][first_id])
        first_body = self.linear.new_work_body(self.proposal)
        self.reopen(); self.mode = 'normal'
        self.proposal['acceptance'] = list(reversed(self.proposal['acceptance']))
        self.rebind()
        self.assertNotEqual(first_id, self.bound.operation_id)
        self.assertEqual((await self.step())['status'], 'unknown')
        self.assertEqual(len(self.writes), 1)
        self.assertEqual(self.linear.new_work_body(self.proposal), first_body)
        self.assertEqual(json.loads(self.path.read_text())[STORE][first_id], original)

    async def test_post_effect_save_failure_retains_returned_uuid_before_readback(self):
        mismatched = self.node('34ef9e1d-f5e8-42e8-abd7-e6459d4c668c')
        original_save = self.current.save
        saves = 0

        def fail_only_receipt_save():
            nonlocal saves
            saves += 1
            if saves == 2:  # Intent is durable; only the post-effect save fails.
                raise OSError('synthetic post-effect receipt save failure')
            original_save()

        with patch.object(self.current, 'save', side_effect=fail_only_receipt_save), \
             patch.object(self, 'node', return_value=mismatched):
            with self.assertRaisesRegex(LinearEffectHold, 'new_work_created_identity'):
                await self.step()
        record = json.loads(self.path.read_text())[STORE][self.bound.operation_id]
        self.assertEqual(record['status'], 'unknown')
        self.assertEqual(record['evidence']['created_id'], self.created_id)
        self.assertEqual(record['evidence']['native_body_sha256'],
                         fingerprint(self.linear.new_work_body(self.proposal)))
        self.assertEqual(len(self.writes), 1)
        self.reopen()
        with self.assertRaisesRegex(LinearEffectHold, 'new_work_created_identity'):
            await self.step()
        self.assertEqual(len(self.writes), 1)

    async def test_denial_and_removed_verified_issue_do_not_create_again(self):
        self.mode = 'denied'
        self.assertEqual((await self.step())['status'], 'denied')
        self.reopen(); self.mode = 'normal'
        self.assertEqual((await self.step())['status'], 'denied')
        self.nodes = [self.node()]
        self.assertEqual((await self.step())['status'], 'verified')
        self.nodes.clear(); self.reopen()
        self.assertEqual((await self.step())['status'], 'unknown')
        self.assertEqual(len(self.writes), 1)

    async def test_ambiguous_title_and_conflicting_or_duplicate_marker_hold(self):
        for nodes in ([{**self.node(), 'description': 'An existing outcome requiring owner reconciliation.'}],
                      [{**self.node(), 'title': 'Changed content'}],
                      [self.node(), self.node('34ef9e1d-f5e8-42e8-abd7-e6459d4c668c')]):
            with self.subTest(nodes=nodes):
                self.nodes = nodes
                with self.assertRaises(LinearEffectHold):
                    await self.step()
        self.assertEqual(self.writes, [])

    async def test_rights_source_scope_and_acceptance_cannot_self_authorize(self):
        for key, value in (('rights', 'production'), ('scope', ['apps/web/src/index.js']),
                           ('acceptance', ['Agent says accepted.'])):
            original = self.proposal[key]; self.proposal[key] = value
            with self.subTest(key=key), self.assertRaises(LinearEffectHold):
                self.rebind()
            self.proposal[key] = original
        self.assertEqual(self.calls, [])

    async def test_missing_delegation_duplicate_grants_and_changed_producer_pin_refuse(self):
        import copy
        original = copy.deepcopy(self.policy)
        self.policy.clear()
        with self.assertRaisesRegex(LinearEffectHold, 'not_delegated'):
            self.rebind()
        self.policy.update(copy.deepcopy(original))
        self.policy['new_work']['grants'] *= 2
        with self.assertRaisesRegex(LinearEffectHold, 'grant_scope'):
            self.rebind()
        self.policy = original
        self.source_pins[self.producer['source_path']] = '9'*64
        with self.assertRaisesRegex(LinearEffectHold, 'producer_pin'):
            self.rebind()
        self.assertEqual(self.calls, [])

    async def test_signal_and_selected_packet_hashes_are_rechecked_before_transport(self):
        Path(self.signal['path']).write_text('{}')
        from symphony_capacity import AdmissionError
        with self.assertRaises((LinearEffectHold,AdmissionError)):
            await self.step()
        self.assertEqual(self.calls, [])

    async def test_read_failure_stop_or_fsync_failure_never_creates(self):
        self.mode = 'read-error'
        self.assertEqual((await self.step())['status'], 'unknown')
        self.mode = 'stop-after-read'
        with self.assertRaises(LinearEffectHold):
            await self.step()
        self.current.stopping = False; self.mode = 'normal'
        with patch.object(self.current, 'save', side_effect=OSError('synthetic fsync failure')):
            with self.assertRaises(OSError):
                await self.step()
        self.assertEqual(self.writes, [])


class ReusableAdmittedParentTests(unittest.IsolatedAsyncioTestCase):
    """Actual CurrentWork admission/gate/selected-packet readers and native client.

    Only protected policy custody is synthetic; no parent gate is inferred from
    a claimed issue UUID or a tracker query.
    """
    def setUp(self):
        import copy
        import test_stokowski_current_dispatch as fixtures
        import native_harness_linear as linear
        self.linear = linear
        self.fixture = fixtures.CurrentDispatchTests(methodName='runTest')
        self.fixture.setUp(); self.addCleanup(self.fixture.doCleanups)
        self.parents = [self.fixture.bound_gate(321), self.fixture.bound_gate(322)]
        self.current = self.fixture.current
        self.owner = self.current.config['owner']
        self.project = self.current.route['project_id']
        self.team = planner_fixtures.TEAM
        pin = 'tools/delivery/stokowski_adapter.py'
        self.producer = dict(kind='code-test', source_path=pin,
                            source_sha256=self.current.config['source_sha256'][pin])
        self.grant = dict(parent_role='native-coding-v1', project_id=self.project,
            team_id=self.team, producer=self.producer, scope=[pin], rights='source-only-synthetic',
            acceptance=['Independent focused validation and source review.'])
        self.policy = {'new_work': {'version': 1, 'grants': [copy.deepcopy(self.grant)]}}
        policy = patch('native_harness_linear._source_policy', side_effect=lambda current: self.policy)
        policy.start(); self.addCleanup(policy.stop)
        # Exercise the real selected-file reader. Protected owner identity is a
        # fixture boundary, not a substitute for admission/context/gate checks.
        def selected(identifier):
            with patch.object(self.current, 'owner_custody', {'fixture': 'qualified owner'}):
                return CurrentWork._native_harness_selection(self.current, identifier)
        selection = patch.object(self.current, '_native_harness_selection', side_effect=selected)
        selection.start(); self.addCleanup(selection.stop)

    async def asyncSetUp(self):
        self.client = LinearClient(endpoint='https://linear.invalid/graphql', api_key='synthetic-test-only')
        await self.client._client.aclose()
        self.client._client = httpx.AsyncClient(transport=httpx.MockTransport(self.transport))
        self.addAsyncCleanup(self.client.close)
        self.adapter = NativeLinearAdapter(self.client)
        self.nodes = []; self.calls = []; self.writes = []; self.native_parent = None

    def pin(self, name, value):
        import hashlib
        path = self.current.runtime/name
        self.fixture.write(path, value)
        return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}

    def select_parent(self, index, *, source_base=None):
        import copy
        from dataclasses import asdict
        from types import SimpleNamespace
        from stokowski_adapter import file_sha
        self.issue, task_runtime, _, _ = self.parents[index]
        unit = self.current.gate_binding(self.issue, observation=True)
        manifest = json.loads((task_runtime/'manifest.json').read_text())
        signal = {'path': str(task_runtime/'attempts'/self.issue.identifier/'receipt.json'),
                  'sha256': unit['native_receipt_sha256']}
        fixture = planner_fixtures.LinearDeliveryTests(); fixture.setUp()
        source = {**fixture.handoff['source'], 'base': source_base or manifest['base_revision'], 'tree': 'f'*40}
        self.proposal = dict(schema='offmenu-new-work-proposal/1', parent_id=self.issue.id,
            **{key: self.grant[key] for key in ('project_id', 'team_id', 'producer', 'scope', 'rights', 'acceptance')},
            title='Bounded finding from '+self.issue.identifier, behavior='Preserve the demonstrated native invariant.',
            source=source, signal=signal, warrant='A distinct retained native result warrants this bounded work.')
        ref = self.pin('proposal-'+fingerprint(self.proposal)+'.json', self.proposal)
        handoff = {**copy.deepcopy(fixture.handoff), 'issue_id': self.issue.id, 'project_id': self.project,
            'owner': self.owner, 'origin': {'kind': 'native-coding-v1', 'evidence': signal}, 'source': source,
            'evidence': [signal, ref], 'attempt': {'id': 'synthetic-'+self.issue.identifier,
                'lease_id': json.loads(Path(signal['path']).read_text())['lease'],
                'admission': {'path': str(task_runtime/'current-admission.json'),
                              'sha256': file_sha(task_runtime/'current-admission.json')}}}
        request = dict(version=1, projects=[dict(id=self.project, name='OffMenu', team_id=self.team)],
            outcomes=[dict(id=self.issue.id, identifier=self.issue.identifier, project_id=self.project,
                team_id=self.team, state_type='started', blocked_by=[], pr_urls=[], milestone_ids=[])],
            changes=[dict(handoff=handoff, pull_request={**{k:v for k,v in fixture.pr.items() if k != 'merge_commit'}, 'tree': 'f'*40,
                         'merged': False, 'canonical_verified': False})], dependencies=[], effects=[], new_work=ref)
        self.packet = dict(policy=fixture.policy, handoff=handoff, candidate=None, linear=request, release=None)
        preliminary = Binding(self.issue.id, self.project, self.owner, fingerprint(self.packet),
                              '0'*64, 'linear', fingerprint(unit))
        actions = self.linear.plan_native_linear(self.current, preliminary, self.packet)['actions']
        self.action = next(a for a in actions if a['kind'] == 'linear-ensure-issue')
        self.bound = replace(preliminary, operation_id=self.action['action_id'])
        self.selected = {'binding': asdict(self.bound), 'packet': self.pin('packet-'+self.bound.packet_sha256+'.json', self.packet),
                         'context': {}}
        selected_ref = self.pin('selection-'+self.bound.operation_id+'.json', self.selected)
        self.current.config.setdefault('native_harness_boundaries', {})[self.issue.identifier] = selected_ref
        self.fixture.write(self.current.config_path, self.current.config)
        self.current.config_sha = file_sha(self.current.config_path)
        self.current.state['config_sha256'] = self.current.config_sha
        self.current.save()
        self.current.guard()
        return unit

    def transport(self, request):
        content = json.loads(request.content); self.calls.append(content)
        if content['query'].startswith('query NativeWorkInitialState'):
            return httpx.Response(200,json={'data':{'team':getattr(self,'state_team',
                dict(id=self.team,states=dict(nodes=[self.initial_state])))}})
        if content['query'].startswith('mutation'):
            disk = json.loads(self.current.state_path.read_text())
            assert disk[STORE][self.bound.operation_id]['status'] == 'pending'
            self.writes.append(content)
            if getattr(self,'web_create_mode',None)=='unknown-no-effect':
                raise httpx.ReadTimeout('synthetic unknown creation without readback',request=request)
            created = 'a30e157c-49d6-4e25-b53c-'+('%012d' % len(self.writes))
            self.nodes.append(dict(id=created, identifier='UIF-'+str(900+len(self.writes)),
                title=self.proposal['title'], description=self.linear.new_work_body(self.proposal),
                project={'id': self.project}, team={'id': self.team}, parent={'id': self.issue.id}))
            if 'initial_state' in self.action:
                assert content['variables']['input']['stateId']==self.initial_state['id']
                self.nodes[-1]['state']=dict(self.initial_state)
                if getattr(self,'web_create_mode',None)=='wrong-state':
                    self.nodes[-1]['state'].update(name='Backlog',type='backlog')
            return httpx.Response(200, json={'data': {'issueCreate': {'success': True, 'issue': {'id': created}}}})
        parent = self.native_parent or dict(id=self.issue.id, project={'id': self.project}, team={'id': self.team})
        return httpx.Response(200, json={'data': {'issue': parent,
            'issues': {'nodes': self.nodes, 'pageInfo': {'hasNextPage': False, 'endCursor': None}}}})

    async def step(self):
        return await self.adapter.step(self.current, self.bound, self.action)

    async def test_historical_parent_id_v1_policy_refuses_both_actual_parents(self):
        historical = dict(version=1,grants=[dict(parent_id=self.parents[0][0].id,
            project_id=self.project,team_id=self.team,producer=self.producer,scope=self.grant['scope'],
            rights='source-only-synthetic',acceptance=self.grant['acceptance'])])
        self.policy={'new_work':historical}
        for index in (0,1):
            self.assertEqual(self.current.gate_binding(self.parents[index][0],observation=True)['issue_id'],
                             self.parents[index][0].id)
            with self.subTest(index=index),self.assertRaisesRegex(LinearEffectHold,'new_work_grant_shape'):
                self.select_parent(index)
        self.assertEqual(self.calls,[]);self.assertEqual(self.writes,[])

    async def test_historical_v2_role_policy_is_refused_before_transport(self):
        historical=dict(version=2,grants=[dict(parent_role='native-coding-v1',project_id=self.project,
            team_id=self.team,producer=self.producer,scope=self.grant['scope'],rights='source-only-synthetic',
            acceptance=self.grant['acceptance'])])
        self.policy={'new_work':historical}
        with self.assertRaisesRegex(LinearEffectHold,'new_work_not_delegated'):self.select_parent(0)
        self.assertEqual(self.calls,[]);self.assertEqual(self.writes,[])

    def canonical_policy(self):
        # Constructed from actual admitted state/source facts in setUp; never a
        # historical policy retag or converter. Each test starts with fresh V1.
        self.assertEqual(self.policy['new_work']['version'],1)
        self.assertTrue(all(g['parent_role']=='native-coding-v1' and 'parent_id' not in g
                            for g in self.policy['new_work']['grants']))

    async def test_one_v1_role_grant_serves_two_actual_admitted_selected_parents(self):
        self.canonical_policy()
        grant_pin = fingerprint(self.policy)
        for index in (0, 1):
            unit = self.select_parent(index)
            self.assertIs(type(self.current), CurrentWork)
            self.assertEqual(unit['issue_id'], self.parents[index][0].id)
            self.assertEqual(fingerprint(unit), self.bound.unit_sha256)
            self.assertEqual((await self.step())['status'], 'verified')
            self.assertEqual(fingerprint(self.policy), grant_pin)
        self.assertEqual(len(self.writes), 2)
        self.assertEqual({node['parent']['id'] for node in self.nodes},
                         {parent[0].id for parent in self.parents})

    async def test_current_v1_policy_and_action_bytes_are_exact(self):
        import copy
        original = copy.deepcopy(self.policy['new_work'])
        self.assertEqual(self.linear.validate_new_work_policy(original), original)
        self.select_parent(0)
        body = {'version': 1, 'kind': 'linear-ensure-issue', 'issue_id': self.issue.id,
                'project_id': self.project, 'proposal': self.proposal}
        self.assertEqual(self.action, {**body, 'action_id': fingerprint(body)})
        self.assertEqual(self.policy['new_work'], original)

    async def test_v1_does_not_accept_parent_wildcards_or_other_roles(self):
        self.canonical_policy()
        grant = self.policy['new_work']['grants'][0]
        grant['parent_role'] = '*'
        with self.assertRaisesRegex(LinearEffectHold, 'new_work_parent_role'):
            self.select_parent(0)
        grant['parent_role'] = 'reviewed-source-v1'
        with self.assertRaisesRegex(LinearEffectHold, 'new_work_parent_role'):
            self.select_parent(0)
        grant['parent_role'] = 'native-coding-v1'; grant['parent_id'] = self.parents[0][0].id
        with self.assertRaisesRegex(LinearEffectHold, 'new_work_grant_shape'):
            self.select_parent(0)
        self.assertEqual(self.calls, [])

    async def test_v1_unselected_binding_and_unadmitted_parent_cannot_use_existing_issue(self):
        self.canonical_policy(); self.select_parent(0)
        self.bound = replace(self.bound, unit_sha256='e'*64)
        with self.assertRaisesRegex(LinearEffectHold, 'new_work_selected_binding'):
            await self.step()
        self.current.entries.pop(self.issue.identifier)
        with self.assertRaisesRegex(LinearEffectHold, 'linear_current_issue_scope'):
            await self.step()
        self.assertEqual(self.calls, [])

    async def test_v1_changed_native_unit_receipt_is_not_an_admitted_role(self):
        self.canonical_policy(); self.select_parent(0)
        path = Path(self.proposal['signal']['path'])
        receipt = json.loads(path.read_text()); receipt['extra'] = 'changed original bytes'
        self.fixture.write(path, receipt)
        from symphony_capacity import AdmissionError
        with self.assertRaises((LinearEffectHold, AdmissionError)):
            await self.step()
        self.assertEqual(self.calls, [])

    async def test_v1_actual_admission_source_base_must_match_not_just_proposal_text(self):
        self.canonical_policy()
        with self.assertRaisesRegex(LinearEffectHold, 'new_work_native_parent_source'):
            self.select_parent(0, source_base='e'*40)
        self.assertEqual(self.calls, [])

    async def test_v1_wrong_owner_and_foreign_grant_project_team_are_held(self):
        self.canonical_policy(); self.select_parent(0)
        original = self.bound
        self.bound = replace(original, owner='other-owner')
        with self.assertRaisesRegex(LinearEffectHold, 'linear_owner_scope'):
            await self.step()
        self.bound = original
        for key in ('project_id', 'team_id'):
            value = self.grant[key]; self.grant[key] = SECOND
            with self.subTest(key=key), self.assertRaises(LinearEffectHold):
                self.select_parent(0)
            self.grant[key] = value
        self.assertEqual(self.calls, [])

    async def test_v1_authoritative_parent_project_and_team_readback_required(self):
        self.canonical_policy(); self.select_parent(0)
        for parent in (dict(id=SECOND, project={'id':self.project}, team={'id':self.team}),
                       dict(id=self.issue.id, project={'id':SECOND}, team={'id':self.team}),
                       dict(id=self.issue.id, project={'id':self.project}, team={'id':SECOND})):
            self.native_parent = parent
            with self.subTest(parent=parent), self.assertRaisesRegex(LinearEffectHold, 'new_work_native_parent'):
                await self.step()
        self.assertEqual(self.writes, [])

    async def test_v1_producer_scope_and_rights_expansion_still_refuse(self):
        import copy
        self.canonical_policy()
        original = copy.deepcopy(self.grant)
        for key, value in (('producer', {**self.producer, 'source_sha256':'e'*64}),
                           ('scope', ['apps/web/src/index.js']), ('rights', 'production')):
            self.grant = {**copy.deepcopy(original), key:value}
            with self.subTest(key=key), self.assertRaises(LinearEffectHold):
                self.select_parent(0)
        self.assertEqual(self.calls, [])

    def web_grant(self):
        self.canonical_policy()
        producer=dict(kind='agent',source_path='tools/delivery/stokowski_worker.py',
            source_sha256=self.current.config['source_sha256']['tools/delivery/stokowski_worker.py'])
        # Two direct current grants share an actual producer but retain disjoint
        # native/web scopes, role authority and explicit initial-state meaning.
        native_grant=dict(parent_role='native-coding-v1',project_id=self.project,team_id=self.team,
            producer=producer,scope=['tools/delivery/stokowski_adapter.py'],rights='source-only-synthetic',
            acceptance=['Independent focused validation and source review.'])
        self.initial_state=dict(id='00000000-0000-4000-8000-000000000777',name='Todo',type='unstarted')
        self.grant=dict(parent_role='native-coding-v1',project_id=self.project,team_id=self.team,
            producer=producer,scope=['apps/web/src/role.js','tests/web/role.test.mjs'],rights='source-only-synthetic',
            acceptance=['Independent focused validation and source review.'])
        role=dict(project_id=self.project,team_id=self.team,producer=producer,
            allowed_files=self.grant['scope'],test_paths=['tests/web/role.test.mjs'],tap_tests=1,
            resources=dict(cpu_millis=1000,memory_bytes=1610612736,io_slots=1,output_bytes=536870912),
            timeout_seconds=30,rights=self.grant['rights'],acceptance=self.grant['acceptance'])
        self.policy=dict(web_intake=dict(version=1,roles={'synthetic-web':role}),
            new_work=dict(version=1,grants=[native_grant,dict(self.grant,web_role='synthetic-web',initial_state=self.initial_state)]))

    async def test_v1_web_disjoint_grant_creates_todo_then_preserves_human_progress(self):
        self.web_grant();self.select_parent(0)
        self.assertEqual(self.action['initial_state'],self.initial_state)
        self.assertEqual((await self.step())['status'],'verified')
        evidence=self.current.state[STORE][self.bound.operation_id]['evidence']
        self.assertTrue(evidence['initial_state_verified']);self.assertEqual(evidence['native_state'],self.initial_state)
        self.nodes[0]['state']=dict(self.initial_state,name='In Progress',type='started')
        self.assertEqual((await self.step())['status'],'verified')
        self.assertEqual(self.nodes[0]['state']['type'],'started');self.assertEqual(len(self.writes),1)
        self.assertNotIn('stateId',self.proposal)
        self.grant=self.policy['new_work']['grants'][0]
        self.select_parent(1);self.assertNotIn('initial_state',self.action)

    async def test_v1_web_state_and_role_authority_refuse_before_create(self):
        import copy
        self.web_grant();original=copy.deepcopy(self.policy)
        for key,value in (('scope',['apps/web/src/foreign.js']),('team_id',SECOND),
                          ('rights','export'),('producer',dict(self.grant['producer'],source_sha256='e'*64))):
            self.policy=copy.deepcopy(original);self.policy['new_work']['grants'][1][key]=value
            with self.subTest(key=key),self.assertRaises(LinearEffectHold):self.select_parent(0)
        self.policy=copy.deepcopy(original)
        self.policy['new_work']['grants'][1]['initial_state']['type']='started'
        with self.assertRaisesRegex(LinearEffectHold,'new_work_initial_state'):self.select_parent(0)
        self.policy=copy.deepcopy(original);self.select_parent(0)
        for team in (dict(id=SECOND,states=dict(nodes=[self.initial_state])),
                     dict(id=self.team,states=dict(nodes=[dict(self.initial_state,type='backlog')])),
                     dict(id=self.team,states=dict(nodes=[]))):
            self.state_team=team
            with self.assertRaisesRegex(LinearEffectHold,'new_work_initial_state_native'):await self.step()
        self.assertEqual(self.writes,[])

    async def test_v1_web_duplicate_or_overlapping_grants_refuse(self):
        import copy
        self.web_grant();original=copy.deepcopy(self.policy)
        self.policy['new_work']['grants'].append(copy.deepcopy(self.policy['new_work']['grants'][1]))
        with self.assertRaisesRegex(LinearEffectHold,'new_work_grant_scope'):self.select_parent(0)
        self.policy=copy.deepcopy(original)
        self.policy['new_work']['grants'][0]['scope']=self.grant['scope']
        with self.assertRaisesRegex(LinearEffectHold,'new_work_grant_scope'):self.select_parent(0)
        self.assertEqual(self.calls,[])

    async def test_v1_web_unknown_absence_and_wrong_created_state_never_recreate(self):
        self.web_grant();self.select_parent(0);self.web_create_mode='unknown-no-effect'
        self.assertEqual((await self.step())['status'],'unknown')
        self.assertEqual((await self.step())['status'],'unknown');self.assertEqual(len(self.writes),1)
        self.select_parent(1);self.web_create_mode='wrong-state'
        with self.assertRaisesRegex(LinearEffectHold,'new_work_created_state'):await self.step()
        with self.assertRaisesRegex(LinearEffectHold,'new_work_created_state'):await self.step()
        self.assertEqual(len(self.writes),2)

    async def test_v1_web_state_requires_role_pair_and_rejects_historical_parent_grants(self):
        import copy
        self.web_grant();original=copy.deepcopy(self.policy)
        del self.policy['new_work']['grants'][1]['web_role']
        with self.assertRaisesRegex(LinearEffectHold,'new_work_grant_shape'):self.select_parent(0)
        self.policy=copy.deepcopy(original);self.policy['new_work']['version']=1
        for grant in self.policy['new_work']['grants']:
            del grant['parent_role'];grant['parent_id']=self.parents[0][0].id
        with self.assertRaisesRegex(LinearEffectHold,'new_work_grant_shape'):self.select_parent(0)
        self.assertEqual(self.calls,[])


class NativeTextDigestTests(unittest.TestCase):
    def test_short_escaped_and_non_ascii_text_keeps_existing_hash_meaning(self):
        from native_harness_linear import native_text_digest
        for body in ('', 'ordinary text', 'quotes" backslash\\ newline\n tab\t',
                     'café 🍲 \u2028', '\ud800', 'x'*4096):
            with self.subTest(body=repr(body[:40])):
                self.assertEqual(native_text_digest(body), fingerprint(body))

    def test_native_text_limit_does_not_change_handoff_string_bound(self):
        import hashlib
        from native_harness_linear import native_text_digest
        from native_harness_contract import ContractError
        body = 'é'*262144
        canonical = json.dumps(body, sort_keys=True, separators=(',', ':'),
                               ensure_ascii=True, allow_nan=False).encode('ascii')
        self.assertEqual(native_text_digest(body), hashlib.sha256(canonical).hexdigest())
        with self.assertRaisesRegex(ContractError, 'json_string_bounds'):
            fingerprint('x'*4097)
        for invalid in (body+'x', None, b'text'):
            with self.assertRaisesRegex(LinearEffectHold, 'new_work_native_text_bounds'):
                native_text_digest(invalid)
