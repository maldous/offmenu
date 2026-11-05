"""Real sealed owner/factory/LinearClient, original documentary origin, no coding."""
import asyncio
import copy
import errno
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

import httpx
from stokowski.linear import LinearClient
import test_native_harness_runtime as fixtures
import test_native_warranted_runtime_glue as glue
import test_native_new_work_chain as new_work_chain

ROOT=Path(__file__).resolve().parents[2]
ISSUE='e7839332-ed65-4168-82b8-60ea24f4b689'


class LegacyMetadataTests(unittest.TestCase):
    setUp=glue.WarrantedRuntimeGlueTests.setUp

    def write(self,path,value):
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(value,sort_keys=True))
        return dict(path=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest())

    def git(self,repo,*args):
        return fixtures.REAL_CHECK_OUTPUT(['git','-C',str(repo),'-c','user.name=Test',
            '-c','user.email=test@example.invalid',*args],text=True).strip()

    def build(self, genuine=None):
        f=self.f;old=f.current;old.root.chmod(0o700);old.runtime.chmod(0o700)
        source=f.f.fixture.source
        release=source/'config/delivery-release-policy.json';release.parent.mkdir(exist_ok=True)
        shutil.copyfile(ROOT/'config/delivery-release-policy.json',release)
        self.git(source,'add','.');self.git(source,'commit','-qm','Metadata release policy fixture')
        self.config=copy.deepcopy(old.config);self.config['source_head']=self.git(source,'rev-parse','HEAD')
        for name in ('native_harness_linear','native_harness_runtime'):
            spec=importlib.util.spec_from_file_location(name,source/'tools/delivery'/(name+'.py'))
            module=importlib.util.module_from_spec(spec);holder=patch.dict(sys.modules,{name:module})
            holder.start();self.addCleanup(holder.stop);spec.loader.exec_module(module)
        self.runtime=sys.modules['native_harness_runtime'];self.linear=sys.modules['native_harness_linear']
        if genuine is None:
            repo=old.root/'original-documentary-source';repo.mkdir()
            self.git(repo,'init','-q','-b','develop');(repo/'README.md').write_text('Original source\n')
            self.git(repo,'add','.');self.git(repo,'commit','-qm','Base');base=self.git(repo,'rev-parse','HEAD')
            self.git(repo,'checkout','-qb','feature/integrate-documentary')
            before='docs/disposition/UPPER.md';after='docs/disposition/canonical.md'
            path=repo/before;path.parent.mkdir(parents=True);path.write_text('Original reviewed documentary content; no implementation acceptance.\n')
            sha=hashlib.sha256(path.read_bytes()).hexdigest()
            self.git(repo,'add','.');self.git(repo,'commit','-qm','Original documentary content')
            original=self.git(repo,'rev-parse','HEAD');blob=self.git(repo,'rev-parse',original+':'+before)
            self.git(repo,'mv',before,after);self.git(repo,'commit','-qm','Reviewed rename only')
            head=self.git(repo,'rev-parse','HEAD');tree=self.git(repo,'rev-parse','HEAD^{tree}')
            self.git(repo,'checkout','develop');self.git(repo,'merge','--no-ff','-qm','Canonical merge','feature/integrate-documentary')
            merge=self.git(repo,'rev-parse','HEAD')
            review=dict(schema_version=1,decision='accept',findings=[],head=head,base=base,
                original_reviewed_head=original,source_path=before,destination_path=after,document_sha256=sha,
                original_blob=blob,head_blob=blob,evidence={k:True for k in (
                    'only_tree_change_is_exact_rename','bytes_identical','head_parent_is_original_reviewed_commit',
                    'base_is_ancestor','policy_unchanged')})
            review_ref=self.write(repo/'.delivery/product-delivery/rename-review.json',review)
            integration=dict(pr='https://github.com/maldous/offmenu/pull/158',candidate=head,base=base,tree=tree,
                merge=merge,parents=[base,head],original_candidate=original,outputs={after:sha},
                rename_review_sha256=review_ref['sha256'],path_transformation=dict(
                    kind='R100 path-only',content_sha256=sha,original_frozen_author_snapshot_unchanged=True,
                    **{'from':before,'to':after}))
            integration_ref=self.write(repo/'.delivery/product-delivery/integration.json',integration)
            # Original evidence permissions are preserved, not repaired by migration.
            for ref in (review_ref,integration_ref):Path(ref['path']).chmod(0o664)
            policy=self.runtime.load_release_policy(release)
            milestone=dict(stage='source-integrated',target='develop',source=dict(repository='maldous/offmenu',
                target='develop',policy_sha256=self.runtime.fingerprint(policy),head=head,base=base,tree=tree,
                branch='feature/integrate-documentary'),pull_request=integration['pr'],merge_commit=merge)
            body=dict(version=1,kind='linear-record-source-milestone',issue_id=ISSUE,
                project_id=old.route['project_id'],milestone_id=self.runtime.fingerprint(milestone),milestone=milestone)
            action=dict(body,action_id=self.runtime.fingerprint(body))
            origin=dict(schema='offmenu-legacy-documentary-metadata/1',origin='reviewed-source-v1',
                rights='metadata-source-only',issue='UIF-109',issue_id=ISSUE,project_id=old.route['project_id'],
                team_id=fixtures.TEAM,owner=old.config['owner'],repository_root=str(repo),
                accepted_head=merge,accepted_tree=tree,integration=integration_ref,review=review_ref,action=action)
        else:
            origin=copy.deepcopy(genuine);origin['owner']=old.config['owner'];repo=Path(origin['repository_root'])
        self.origin=origin;self.before={r['path']:Path(r['path']).read_bytes() for r in (origin['integration'],origin['review'])}
        self.source_ref=self.write(old.runtime/'legacy-source-contract.json',origin)
        resources=dict(cpu_millis=1000,memory_bytes=1610612736,io_slots=1,output_bytes=16777216)
        contract=dict(issue_id=f.f.issue.id,project_id=old.route['project_id'],purpose='Fixture',scope=['README.md'],input_paths=[],
            acceptance=['Independent validation'],prompt='Synthetic source only',timeout_seconds=30,resources=resources,dependencies=[],assignee_id=None)
        self.policy=dict(schema='offmenu-owner-policy-intake/1',owner=old.config['owner'],source_head=self.config['source_head'],
            source_branch='feature/test-current',coordinator_runtime=str(old.runtime),expires_at=time.time()+300,
            resource_ceiling=resources,installation={},contracts={f.f.issue.identifier:contract},
            provider_requirements=dict(requested_model='gpt-6.1-sol',requested_effort='medium',route='codex-chatgpt',session_ceiling=1,max_age_seconds=300,checked_at_max_future_skew_seconds=5),
            project_source=dict(source_repository=str(repo)),legacy_metadata=dict(version=1,grants=[dict(
                issue='UIF-109',issue_id=ISSUE,project_id=origin['project_id'],team_id=origin['team_id'],
                rights='metadata-source-only',source=self.source_ref)]))
        published=old.root/'published-catalog.json';published.write_bytes(old.catalog.read_bytes());self.config['catalog']=str(published)
        self.state=copy.deepcopy(old.state);self.state.setdefault('intake',{})['UIF-109']=dict(issue_id=ISSUE)
        self.state['tasks']['UIF-109']=dict(qualification_disposition=dict(kind='valid-discovery-history'))
        self.state['native_harness_cursor']='UIF-109'
        self.current=self.seal()
        self.writes=[];self.nodes=[];self.mode='normal';self.visible=True
        self.client=LinearClient(endpoint='https://linear.invalid/graphql',api_key='offline-only')
        asyncio.run(self.client._client.aclose());self.client._client=httpx.AsyncClient(transport=httpx.MockTransport(self.transport))
        self.addCleanup(lambda:asyncio.run(self.client.close()))
        return self.current

    def seal(self):
        f=self.f
        self.config['owner_intake_policy']=self.write(f.protected/'owner-policy.json',self.policy)
        self.write(f.protected/'current.json',self.config)
        custody=json.loads((f.protected/'binding.json').read_bytes())
        custody['config_sha256']=f.native.file_sha(f.protected/'current.json');self.write(f.protected/'binding.json',custody)
        self.state['config_sha256']=custody['config_sha256'];self.write(f.current.state_path,self.state)
        return f.native.CurrentWork(f.current.runtime)

    def transport(self,request):
        payload=json.loads(request.content)
        if payload['query'].startswith('mutation'):
            saved=json.loads(self.current.state_path.read_bytes());record=saved['tasks']['UIF-109']['native_legacy_metadata']
            op=saved['native_harness_linear'][record['native_harness']['operation_id']]
            self.assertEqual(op['status'],'pending');self.assertIn('selection',record)
            self.writes.append(payload)
            self.nodes.append(dict(id='791a509a-3978-4f3e-a9ee-246c8c7a2f70',body=payload['variables']['input']['body']))
            if self.mode=='lost-reply':raise httpx.ReadTimeout('offline lost reply',request=request)
            return httpx.Response(200,json={'data':{'commentCreate':{'success':True,'comment':self.nodes[-1]}}})
        nodes=self.nodes if self.visible else []
        return httpx.Response(200,json={'data':{'issue':dict(id=ISSUE,project={'id':self.origin['project_id']},
            team={'id':ISSUE if self.mode=='foreign-team' else self.origin['team_id']},
            comments=dict(nodes=nodes,pageInfo=dict(hasNextPage=False,endCursor=None)))}})

    def poll(self):
        self.current.state['native_harness_cursor']='UIF-109'
        asyncio.run(self.current.continue_native_harness(linear_client=self.client))
        return self.current.state['tasks']['UIF-109']['native_legacy_metadata']

    def test_existing_factory_consumes_documentary_metadata_without_native_unit(self):
        self.build();before=copy.deepcopy(self.current.state['tasks'][self.f.f.issue.identifier])
        result=self.poll();self.assertEqual(result['status'],'verified',result)
        self.assertEqual(len(self.writes),1);self.assertNotIn('UIF-109',self.current.entries)
        self.assertEqual(self.current.state['tasks'][self.f.f.issue.identifier],before)
        self.assertIsNone(self.current._native_harness_refill)
        self.assertNotIn('native_new_work',self.current.state['tasks']['UIF-109'])
        self.current=self.f.native.CurrentWork(self.current.runtime);self.poll()
        self.assertEqual(len(self.writes),1)
        for path,raw in self.before.items():self.assertEqual(Path(path).read_bytes(),raw)

    def test_private_runtime_anchor_preserves_retained_acl_and_closes_new_children(self):
        self.build()
        anchors=(self.current.root,self.current.runtime)
        for anchor in anchors:
            subprocess.run(['/bin/setfacl','-m','d:u::rwx,d:g::rwx,d:o::rx',str(anchor)],
                check=True,capture_output=True)
            anchor.chmod(0o700)
        def acls(path):
            return {name:os.getxattr(path,name) for name in
                ('system.posix_acl_access','system.posix_acl_default')
                if name in os.listxattr(path)}
        retained={path:acls(path) for path in anchors}
        # The existing helper must still reject a writable runtime anchor,
        # before creating a packet, selection or metadata intent.
        self.current.runtime.chmod(0o770)
        held=self.poll()
        self.assertIn(held['native_harness']['reason'],
            ('qualification_directory_custody','qualification_directory_permissions'),held)
        self.assertNotIn('selection',held);self.assertEqual(self.writes,[])
        self.assertFalse((self.current.runtime/'legacy-metadata').exists())
        self.current.runtime.chmod(0o700)
        result=self.poll()
        self.assertEqual(result.get('status'),'verified',result)
        self.assertEqual(len(self.writes),1)
        base=self.current.runtime/'legacy-metadata'
        for path in (base,*[p for p in base.rglob('*') if p.is_dir()]):
            self.assertEqual(path.stat().st_uid,os.getuid())
            self.assertEqual(path.stat().st_mode & 0o777,0o700)
            with self.assertRaises(OSError) as caught:
                os.getxattr(path,'system.posix_acl_default')
            self.assertEqual(caught.exception.errno,errno.ENODATA)
        for path,before in retained.items():
            self.assertEqual(acls(path),before)
            self.assertEqual(path.stat().st_mode & 0o777,0o700)
        for path,raw in self.before.items():self.assertEqual(Path(path).read_bytes(),raw)

    def test_unknown_reopens_same_operation_and_existing_comment_is_noop(self):
        self.build();self.mode='lost-reply';self.visible=False
        first=self.poll();self.assertEqual(first['native_harness']['projection']['effect']['status'],'unknown',first)
        selection=copy.deepcopy(first['selection']);self.current=self.f.native.CurrentWork(self.current.runtime)
        self.visible=True;second=self.poll();self.assertEqual(second['status'],'verified',second)
        self.assertEqual(second['selection'],selection);self.assertEqual(len(self.writes),1)
        self.current=self.f.native.CurrentWork(self.current.runtime);self.poll();self.assertEqual(len(self.writes),1)

    def test_typed_new_work_uses_private_runtime_anchor_without_changing_retained_acl(self):
        case=new_work_chain.NormalProducerChainTests(methodName='runTest')
        case.f=self.f;self.addCleanup(case.doCleanups)
        original=case.f.native.qualification_mkdirs
        observed=[]
        def with_retained_acl(root,path,**kwargs):
            path=Path(path)
            if 'new-work' not in path.parts:return original(root,path,**kwargs)
            anchor=case.f.current.runtime
            subprocess.run(['/bin/setfacl','-m','d:u::rwx,d:g::rwx,d:o::rx',str(anchor)],
                check=True,capture_output=True)
            anchor.chmod(0o700)
            retained={name:os.getxattr(anchor,name) for name in os.listxattr(anchor)
                if name in ('system.posix_acl_access','system.posix_acl_default')}
            result=original(root,path,**kwargs)
            for name,value in retained.items():self.assertEqual(os.getxattr(anchor,name),value)
            for child in (anchor/'new-work',*[p for p in (anchor/'new-work').rglob('*') if p.is_dir()]):
                self.assertEqual(child.stat().st_mode & 0o777,0o700)
                with self.assertRaises(OSError) as caught:
                    os.getxattr(child,'system.posix_acl_default')
                self.assertEqual(caught.exception.errno,errno.ENODATA)
            observed.append(path)
            return result
        with patch.object(case.f.native,'qualification_mkdirs',side_effect=with_retained_acl):
            facts=case.check_chain()
        self.assertTrue(observed)
        self.assertEqual(facts['native_create_calls'],1)
        self.assertTrue(facts['same_selected_continuation'])

    def test_existing_native_milestone_is_noop_before_any_create(self):
        self.build()
        self.nodes=[dict(id='791a509a-3978-4f3e-a9ee-246c8c7a2f70',
            body=self.linear.milestone_body(self.origin['action']))]
        result=self.poll();self.assertEqual(result['status'],'verified',result)
        self.assertEqual(self.writes,[]);self.assertIsNone(self.current._native_harness_refill)

    def test_expired_grant_holds_new_intent_but_reconciles_existing_unknown(self):
        self.build();expires=self.policy['expires_at'];self.policy['expires_at']=0
        self.state=copy.deepcopy(self.current.state);self.current=self.seal()
        held=self.poll();self.assertEqual(held['native_harness']['reason'],'owner_policy_binding',held)
        self.assertNotIn('selection',held);self.assertEqual(self.writes,[])
        self.policy['expires_at']=expires;self.state=copy.deepcopy(self.current.state);self.current=self.seal()
        self.mode='lost-reply';self.visible=False
        first=self.poll();self.assertEqual(first['native_harness']['projection']['effect']['status'],'unknown',first)
        self.state=copy.deepcopy(self.current.state);self.policy['expires_at']=0;self.current=self.seal()
        self.visible=True;self.assertEqual(self.poll()['status'],'verified');self.assertEqual(len(self.writes),1)

    def test_foreign_native_team_never_obtains_a_metadata_intent(self):
        self.build();self.mode='foreign-team'
        result=self.poll();self.assertEqual(result['native_harness']['projection']['reason'],'legacy_metadata_native_team',result)
        self.assertEqual(self.writes,[]);self.assertFalse(self.current.state.get('native_harness_linear'))

    def test_wrong_origin_source_review_and_missing_canonical_facts_refuse(self):
        self.build();original=copy.deepcopy(self.origin)
        for key,value in [('origin','native-coding-v1'),('accepted_tree','0'*40),('accepted_head',None)]:
            with self.subTest(key=key):
                changed=dict(original,**{key:value});ref=self.write(self.current.runtime/'legacy-source-contract.json',changed)
                self.policy['legacy_metadata']['grants'][0]['source']=ref
                self.state=copy.deepcopy(self.current.state);self.current=self.seal()
                held=self.poll();self.assertEqual(held['native_harness']['status'],'held',held)
                self.assertNotIn('selection',held);self.assertEqual(self.writes,[])
        self.origin=original;bad_review=json.loads(Path(original['review']['path']).read_bytes());bad_review['decision']='rework'
        ref=self.write(Path(original['repository_root'])/'.delivery/product-delivery/rejected-review.json',bad_review)
        changed=dict(original,review=ref);integration=json.loads(Path(original['integration']['path']).read_bytes())
        integration['rename_review_sha256']=ref['sha256']
        changed['integration']=self.write(Path(original['repository_root'])/'.delivery/product-delivery/rejected-integration.json',integration)
        ref=self.write(self.current.runtime/'legacy-source-contract.json',changed);self.policy['legacy_metadata']['grants'][0]['source']=ref
        self.state=copy.deepcopy(self.current.state);self.current=self.seal()
        held=self.poll();self.assertEqual(held['native_harness']['reason'],'legacy_metadata_review',held)
        self.assertNotIn('selection',held);self.assertEqual(self.writes,[])
