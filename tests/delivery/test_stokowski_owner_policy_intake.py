"""Two sealed contracts through the native candidate and real publication seam."""
import asyncio
import copy
import json
import subprocess
import sys
from types import SimpleNamespace, MethodType
from pathlib import Path
import time
import tempfile
import unittest
from unittest.mock import patch

import stokowski_adapter as adapter
import stokowski_prepare as prepare
import stokowski_source as task_sources
from symphony_capacity import AdmissionError, digest, Pool
from stokowski.models import Issue
import test_stokowski_current_dispatch as fixtures


class OwnerPolicyIntakeTests(unittest.TestCase):
    def test_cq_protected_selection_compiler_and_candidate_effect_order(self):
        import os
        import importlib.util
        pair=os.environ.get('OFFMENU_CQ_EXECUTOR_PAIR')
        if not pair:
            self.skipTest('Requires explicit independently owned127 CQ adapter/output pair')
        def paired_module(name):
            spec=importlib.util.spec_from_file_location('cq_pair_'+name,Path(pair)/'tools/delivery'/(name+'.py'))
            module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
            return module
        executor=paired_module('stokowski_adapter')
        operations=paired_module('stokowski_operations')
        # Exercise the actual127 helper and clone, never a copied branch rule.
        self.enterContext(patch.object(adapter,'project_assessment_work_branch',
            executor.project_assessment_work_branch,create=True))
        from test_stokowski_project_source import assessment_fixture
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            config,policy,grant,git=assessment_fixture(root,branch='main')
            project=grant['project_id'];binding=policy['project_contexts'][project]['binding']
            owner='00000000-0000-4000-8000-000000000901'
            resources=dict(cpu_millis=1000,memory_bytes=1610612736,io_slots=1,output_bytes=536870912)
            config.update(source_head='b'*40,source_sha256={
                'tools/delivery/'+name:adapter.file_sha(prepare.SOURCE/'tools/delivery'/name)
                for name in ('stokowski_source.py','native_harness_contract.py')})
            policy.update(schema='offmenu-owner-policy-intake/1',owner=config['owner'],source_head=config['source_head'],
                source_branch='feature/fixture-controller',coordinator_runtime=str(root),expires_at=time.time()+300,
                resource_ceiling=resources,installation={},contracts={},
                provider_requirements=dict(requested_model=adapter.MODEL,requested_effort='medium',route='codex-chatgpt',
                    session_ceiling=8,max_age_seconds=300,checked_at_max_future_skew_seconds=5),
                workclass=dict(project_ids=[project],resources=resources,timeout_seconds=60,
                    discovery=dict(states=['Todo'],assignee_ids=[],allow_unassigned=True)))
            sealed=root/'policy.json';sealed.write_text(json.dumps(policy))
            config['owner_intake_policy']=dict(path=str(sealed),sha256=adapter.file_sha(sealed))
            # Root-owned document custody and authoritative tracker are explicit
            # synthetic seams. Real source selector/compiler/Git/pin checks run.
            with patch.object(adapter,'protected_owner_bytes',side_effect=lambda p:Path(p).read_bytes()):
                self.assertEqual(prepare.owner_intake_policy(config),policy)
                selected=prepare.owner_policy_task_source(config,'UIF-999',project,preflight_only=True)
                self.assertEqual(selected['repository'],'maldous/CircularQuay')
                selection=dict(identifier='UIF-999',issue_id=grant['issue']['id'],project_id=project,
                    assignee_id=None,dependencies=[],title='Synthetic assessment',description='Untrusted request',
                    discovery_only=True,state='Todo')
                spec,authority=prepare.owner_qualification_spec(config,policy,selection)
                self.assertEqual(selected['branch'],'main')
                self.assertEqual((spec['head'],spec['branch']),
                    (selected['head'],executor.project_assessment_work_branch('UIF-999')))
                self.assertNotEqual(spec['branch'],selected['branch'])
                # Parse the ACTUAL compiled prompt's report contract. Model
                # fixture knowledge alone cannot establish the requested shape.
                shape=json.loads(spec['prompt'].split('Required report shape: ',1)[1].split('. Selected context: ',1)[0])
                self.assertEqual(set(shape),{'schema','project_id','issue_id','source','rights','review_owner','checks'})
                self.assertEqual(shape['schema'],'project-readonly-assessment/1')
                self.assertEqual(shape['source'],dict(repository=selected['repository'],**binding['source']))
                self.assertEqual(shape['source']['branch'],'main')
                self.assertEqual([row['check'] for row in shape['checks']],grant['output_checks'])
                self.assertIn('exactly once',spec['prompt'])
                self.assertIn('cover ALL authorized source and retained inputs',spec['prompt'])
                context=prepare.owner_policy_project_context(config,policy,project,identifier='UIF-999')
                refs=[r for group in grant['inputs'].values() for r in group]
                for row in shape['checks']:
                    row.update(observation='Synthetic source-bound observation.',evidence=refs)
                output=dict(schema='offmenu-qualification-proposal/1',proposal=json.dumps(shape),missing_inputs=[])
                self.assertTrue(operations.project_assessment_output(output,context)['assessment_complete'])
                changed=copy.deepcopy(shape);changed['source']['branch']=spec['branch']
                with self.assertRaises(ValueError):
                    operations.project_assessment_output(dict(output,proposal=json.dumps(changed)),context)
                self.assertEqual(authority['accepted_scope'],[v['path'] for v in grant['inputs']['source']])
                self.assertEqual(authority['acceptance'],grant['output_checks'])
                self.assertIn('missing_inputs may be empty',spec['prompt'])
                self.assertNotIn('Compare those same relative paths',spec['prompt'])
                self.assertNotIn('missing_inputs as a nonempty list',spec['prompt'])
                current=SimpleNamespace(config=config,owner_custody=True,read_only=False,stopping=False,
                    runtime=root,root=root,entries={},state={},guard=lambda:None,save=lambda:None,
                    private=lambda p:Path(p))
                self.bind_candidate_owner(current)
                effects=[]
                def readiness(identifier,resources,*,project_assessment):
                    self.assertEqual(project_assessment['binding'],binding)
                    effects.append('readiness')
                def boundary(record,limits,authority,*,project_assessment):
                    effects.append('boundary')
                    self.assertEqual(project_assessment['authority']['review_owner'],'synthetic-cq-owner')
                    raise AdmissionError('qualification_proposal_pending')
                current._qualification_readiness=readiness;current._qualification_boundary=boundary
                remote=dict(id=selection['issue_id'],identifier='UIF-999',title='Synthetic assessment',description='',
                    project=dict(id=project),assignee=None,delegate=None,labels=dict(nodes=[]),state=dict(name='Todo'),
                    team=dict(id=binding['team_id']),inverseRelations=dict(nodes=[]))
                class Client:
                    async def _graphql(self,*args):return dict(issue=copy.deepcopy(remote))
                issue=Issue(id=selection['issue_id'],identifier='UIF-999',title='Synthetic assessment',state='Todo')
                route=prepare.project_route(project,project_binding=binding)
                def run():return asyncio.run(prepare.owner_policy_candidate(current,Client(),issue,route))
                real_clone=executor.clone_current_workspace
                owner_before=git('show-ref'),git('status','--porcelain')
                def clone(source,workspace,*args,project_assessment=None):
                    self.assertEqual(project_assessment,context)
                    effects.append('clone');real_clone(source,workspace,*args,project_assessment=project_assessment)
                    self.assertEqual(subprocess.check_output(['git','-C',str(workspace),'branch','--show-current'],
                        text=True).strip(),spec['branch'])
                with patch.object(prepare,'owner_policy_permit'), \
                     patch.object(adapter,'clone_current_workspace',side_effect=clone) as cloning, \
                     patch.object(prepare,'owner_policy_delivery_preflight') as tail, \
                     patch.object(prepare,'owner_policy_artifacts') as publication:
                    for field,value in (('team',dict(id=owner)),('assignee',dict(id=owner)),
                                        ('delegate',dict(id=owner)),('project',dict(id=adapter.PROJECT))):
                        before=copy.deepcopy(remote);remote[field]=value
                        with self.subTest(field=field),self.assertRaises(AdmissionError):run()
                        remote.clear();remote.update(before)
                        self.assertEqual(effects,[])
                    pin=binding['authority']['sha256'];binding['authority']['sha256']='0'*64
                    # Policy byte pin is updated only in this synthetic sealed
                    # fixture: malformed selected authority still fails before effects.
                    sealed.write_text(json.dumps(policy));config['owner_intake_policy']['sha256']=adapter.file_sha(sealed)
                    with self.assertRaises(AdmissionError):run()
                    self.assertEqual(effects,[])
                    binding['authority']['sha256']=pin
                    sealed.write_text(json.dumps(policy));config['owner_intake_policy']['sha256']=adapter.file_sha(sealed)
                    # An unextended actual executor is an explicit hold, never
                    # a legacy call that silently skips CQ isolation checks.
                    current._qualification_readiness=lambda *args:None
                    with self.assertRaisesRegex(AdmissionError,'executor_missing'):run()
                    self.assertEqual(effects,[])
                    current._qualification_readiness=readiness
                    with self.assertRaisesRegex(AdmissionError,'qualification_proposal_pending'):run()
                    self.assertEqual(effects,['readiness','clone','boundary'])
                    self.assertTrue(current.state['intake']['UIF-999']['selection']['discovery_only'])
                    tail.assert_not_called();publication.assert_not_called()
                    self.assertEqual(cloning.call_count,1)
                    self.assertEqual((git('show-ref'),git('status','--porcelain')),owner_before)
                    self.assertEqual(git('branch','--show-current'),'main')

    @staticmethod
    def bind_candidate_owner(current):
        # Keep the fake's filesystem/model seams, but use the real current
        # recovery and disposition contract exercised by normal candidate intake.
        current.root=Path(current.config['runtime_root'])
        for name in ('recover_qualification','qualification_disposition','_qualification_terminal_evidence'):
            setattr(current,name,MethodType(getattr(adapter.CurrentWork,name),current))

    def bind_tail_capabilities(self, current, policy, fixture, source_repository):
        """Explicit synthetic protected-module/publisher namespace boundaries."""
        import shutil
        import stokowski_operations as operations
        import stokowski_worker as worker
        import native_publisher_invocation as publisher
        actual=Path(__file__).resolve().parents[2]
        for module,name in ((operations,'stokowski_operations.py'),(worker,'stokowski_worker.py'),
                            (publisher,'native_publisher_invocation.py')):
            path=fixture.source/'tools/delivery'/name;path.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(actual/'tools/delivery'/name,path)
            current.config['source_sha256']['tools/delivery/'+name]=adapter.file_sha(path)
            self.enterContext(patch.object(module,'__file__',str(path)))
        template=dict(schema='native-review-template-v2',role='native-review-read-only',
            owner=current.config['owner'],reviewer_owner='synthetic-independent-owner',
            project_id='derived',source_root='derived',resources='derived',acceptance='derived',
            validation_receipt_name='validation-receipt.json',provider='codex-chatgpt',model=worker.MODEL,
            effort='medium',timeout_seconds=30,require_stopped_child=True,
            producer=dict(git_author=dict(name='Synthetic',email='fixture@example.invalid'),
                source_repository=str(source_repository)),
            **{k:copy.deepcopy(current.config[k]) for k in ('source_head','source_sha256','installation_sha256')})
        path=current.runtime/'tail-review-template.json';fixture.write(path,template);path.chmod(0o600)
        current.config['native_review_template']=dict(path=str(path),sha256=adapter.file_sha(path))
        current.owner_custody['python_sha256']='a'*64
        view=dict(version=1,owner=current.config['owner'],project_ids=[adapter.PROJECT],
            controller_runtime=str(current.runtime),source_head=current.config['source_head'],
            review_template_sha256=current.config['native_review_template']['sha256'],python_sha256='a'*64,
            profiles={'delivery-unit-focused':dict(allowed_paths=sorted(prepare.OWNER_CODE_FILES))})
        policy['delivery_tail']=view
        current.config_sha=adapter.file_sha(current.config_path)
        return template,view

    def test_material_contract_authority_and_current_context_readers(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);repo=root/'accepted';repo.mkdir()
            def git(*args):
                return subprocess.check_output(['git','-C',str(repo),*args],text=True,stderr=subprocess.PIPE).strip()
            git('init','-b','develop')
            pins=[]
            for index in range(18):
                name='apps/web/src/context-'+str(index)+'.js'
                path=repo/name;path.parent.mkdir(parents=True,exist_ok=True)
                # Git bytes are data. This must never execute as application code.
                path.write_text('throw new Error("must never execute source context");\n')
                pins.append(dict(path=name,sha256=adapter.file_sha(path),bytes=path.stat().st_size))
            git('add','.');git('-c','user.name=Synthetic','-c','user.email=fixture@example.invalid',
                '-c','commit.gpgsign=false','commit','-qm','Synthetic accepted context')
            source=dict(checkout=str(repo),head=git('rev-parse','HEAD'),tree=git('rev-parse','HEAD^{tree}'))
            records={'contract':dict(sourcePins=pins),'review':{'synthetic':'reviewed metadata'},
                'input_binding':{'synthetic':'input metadata'}}
            descriptor=dict(version=1,kind='optional-ingredient-metadata-v1')
            for name,value in records.items():
                path=root/(name+'.json');path.write_text(json.dumps(value))
                descriptor[name]=dict(path=str(path),sha256=adapter.file_sha(path))
            actual,context=prepare._owner_contract_impact_inputs(descriptor,source)
            self.assertEqual(actual,records)
            self.assertEqual(context,{p['path']:{k:p[k] for k in ('sha256','bytes')} for p in pins})
            # Current context is measured independently of provenance pins.
            stale=copy.deepcopy(records['contract']);stale['sourcePins'][0]['sha256']='0'*64
            path=Path(descriptor['contract']['path']);path.write_text(json.dumps(stale))
            descriptor['contract']['sha256']=adapter.file_sha(path)
            self.assertNotEqual(prepare._owner_contract_impact_inputs(descriptor,source)[1][pins[0]['path']]['sha256'],'0'*64)
            path.write_text('{}')
            with self.assertRaisesRegex(AdmissionError,'authority_pin'):
                prepare._owner_contract_impact_inputs(descriptor,source)
            path.write_text('{"sourcePins":[],"sourcePins":[]}')
            descriptor['contract']['sha256']=adapter.file_sha(path)
            with self.assertRaisesRegex(AdmissionError,'duplicate_key'):
                prepare._owner_contract_impact_inputs(descriptor,source)
            path.write_text('x'*262145);descriptor['contract']['sha256']=adapter.file_sha(path)
            with self.assertRaisesRegex(AdmissionError,'authority_bound'):
                prepare._owner_contract_impact_inputs(descriptor,source)
            path.write_text(json.dumps(records['contract']));descriptor['contract']['sha256']=adapter.file_sha(path)
            bad=dict(source,tree='0'*40)
            with self.assertRaisesRegex(AdmissionError,'source_tree'):
                prepare._owner_contract_impact_inputs(descriptor,bad)
        names=['tools/delivery/'+n+'.py' for n in ('contract_impact','native_harness_adoption','native_harness_contract',
            'protected_owner_install','protected_publisher_install')]+['contracts/schemas/delivery-handoff-v1.schema.json']
        config=dict(source_sha256={n:adapter.file_sha(prepare.SOURCE/n) for n in names})
        self.assertTrue(callable(prepare._owner_contract_impact_runtime(config).require_contract_alignment))
        bad=copy.deepcopy(config);bad['source_sha256'][names[0]]='0'*64
        with patch('importlib.import_module',side_effect=AssertionError('unqualified import')):
            with self.assertRaisesRegex(AdmissionError,'runtime_pin'):
                prepare._owner_contract_impact_runtime(bad)

    def test_web_role_candidates_real_qualification_admission_and_next_child(self):
        self.check_web_role_candidates_real_qualification_admission_and_next_child()

    def test_material_role_real_admission_and_semantic_refusals(self):
        import os
        policy_path=os.environ.get('OFFMENU_MATERIAL_CONTRACT_FIXTURE')
        if not policy_path:
            self.skipTest('Supply Root-selected descriptor fixture for source-bound semantic authority test')
        self.check_web_role_candidates_real_qualification_admission_and_next_child(material_policy=Path(policy_path))

    def check_web_role_candidates_real_qualification_admission_and_next_child(self, *, material_policy=None):
        try:
            import stokowski_web_intake as web
        except ImportError:
            self.skipTest('Requires independently owned159 web module in coherent source composition')
        import shutil
        import stokowski_operations as operations
        real_git_output=subprocess.check_output
        fixture=fixtures.CurrentDispatchTests('runTest');fixture.setUp();self.addCleanup(fixture.doCleanups)
        fixture.root.chmod(0o700);current=fixture.current
        original_git=fixture.git.side_effect
        def observations(argv,**kwargs):
            if argv[0]=='git':
                # Real isolated product/acquisition/qualification Git; only the
                # existing control SOURCE boundary stays synthetic.
                if str(fixture.source) not in argv and '-C' in argv:
                    return real_git_output(argv,**kwargs)
                if argv[:4]==['git','-c','safe.directory='+str(fixture.source),'-C']:
                    argv=['git',*argv[3:]]
            return original_git(argv,**kwargs)
        fixture.git.side_effect=observations
        project=fixture.root/'product';project.mkdir()
        def git(*args):
            return real_git_output(['git','-C',str(project),*args],text=True,stderr=subprocess.PIPE).strip()
        git('init','-b','develop');git('remote','add','origin','git@github.com:maldous/offmenu.git')
        paths=['apps/web/src/role.js','tests/web/role.test.mjs']
        scope_paths=[paths[0]];input_paths=[paths[1]];test_paths=[paths[1]]
        material_role=None
        if material_policy is not None:
            selected_policy=json.loads(material_policy.read_bytes())
            material_role=copy.deepcopy(selected_policy['roles']['ingredient-identity-persistence'])
            descriptor=material_role['contract_impact']
            semantic=json.loads(Path(descriptor['contract']['path']).read_bytes())
            input_record=json.loads(Path(descriptor['input_binding']['path']).read_bytes())
            selected=input_record['proposedNormalBinding']
            scope_paths=selected['scope'];input_paths=selected['input_paths'];test_paths=selected['test_paths']
            paths=material_role['allowed_files']
            # These are existing reviewed metadata/Git fixtures, never application
            # imports, corpus data or invented future candidate evidence.
            origin=Path(descriptor['contract']['path']).parents[3]
            for pin in semantic['sourcePins']:
                raw=real_git_output(['git','-C',str(origin),'show',semantic['baseline']['acceptedProduct']+':'+pin['path']])
                self.assertEqual(adapter.hashlib.sha256(raw).hexdigest(),pin['sha256'])
                path=project/pin['path'];path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
        else:
            for name in paths:
                path=project/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('// synthetic accepted source\n')
        git('add','.');git('-c','user.name=Synthetic','-c','user.email=fixture@example.invalid',
            '-c','commit.gpgsign=false','commit','-m','Synthetic product')
        head=git('rev-parse','HEAD');tree=git('rev-parse','HEAD^{tree}')
        accepted_ref=fixture.root/'accepted.json';fixture.write(accepted_ref,dict(head=head,tree=tree))
        accepted=dict(repository='maldous/offmenu',branch='develop',head=head,tree=tree,
            evidence=dict(path=str(accepted_ref),sha256=adapter.file_sha(accepted_ref)))
        # Exact reviewed module-location boundary only; real source acquisition,
        # profile/role validators, qualification reader and Pool run below.
        for module,name in ((web,'stokowski_web_intake.py'),(task_sources,'stokowski_source.py')):
            target=fixture.source/'tools/delivery'/name;shutil.copyfile(module.__file__,target)
            current.config['source_sha256']['tools/delivery/'+name]=adapter.file_sha(target)
            self.enterContext(patch.object(module,'__file__',str(target)))
        linear=fixture.source/'tools/delivery/native_harness_linear.py';linear.write_text('# synthetic trusted acceptance boundary\n')
        current.config['source_sha256']['tools/delivery/native_harness_linear.py']=adapter.file_sha(linear)
        self.enterContext(patch.dict(sys.modules,native_harness_linear=SimpleNamespace(__file__=str(linear),
            accepted_project_source=lambda *args:copy.deepcopy(accepted))))
        owner='00000000-0000-4000-8000-000000000901';team='00000000-0000-4000-8000-000000000902'
        resources=dict(cpu_millis=1000,memory_bytes=1610612736,io_slots=1,output_bytes=536870912)
        role=dict(project_id=adapter.PROJECT,team_id=team,allowed_files=paths,test_paths=[paths[1]],tap_tests=1,
            resources=resources,timeout_seconds=30,acceptance=['Exact synthetic role acceptance'],rights='source-only-synthetic',
            producer=dict(kind='agent',source_path='tools/delivery/stokowski_worker.py',
                source_sha256=current.config['source_sha256']['tools/delivery/stokowski_worker.py']))
        if material_role is not None:
            role=material_role;team=role['team_id']
        policy=dict(schema='offmenu-owner-policy-intake/1',owner=current.config['owner'],source_head=current.config['source_head'],
            source_branch='feature/test-current',coordinator_runtime=str(current.runtime),expires_at=time.time()+300,
            resource_ceiling=resources,installation=dict(path=str(fixture.root/'installation.json'),sha256=adapter.file_sha(fixture.root/'installation.json')),
            provider_requirements=dict(requested_model=adapter.MODEL,requested_effort='medium',route='codex-chatgpt',session_ceiling=8,
                max_age_seconds=300,checked_at_max_future_skew_seconds=5),contracts={},
            project_source=dict(repository='maldous/offmenu',branch='develop',origin='git@github.com:maldous/offmenu.git',source_repository=str(project),
                seed=dict(head=head,tree=tree),accepted_facts_path=str(fixture.root/'accepted-pointer.json')),
            workclass=dict(assignee_id=owner,project_ids=[adapter.PROJECT],allowed_files=sorted(prepare.OWNER_CODE_FILES),max_files=4,
                resources=resources,timeout_seconds=60,acceptance=prepare.OWNER_CODE_ACCEPTANCE,selection_label='synthetic-role',
                discovery=dict(states=['Todo'],assignee_ids=[owner],allow_unassigned=False,read_files=paths)),
            web_intake=dict(version=1,roles={'synthetic-web':role}))
        current.owner_custody={'synthetic-root-boundary':True}
        template,view=self.bind_tail_capabilities(current,policy,fixture,project)
        # Use the imported composed operations implementation, while retaining
        # the fixture's already pinned physical source location.
        operations_path=fixture.source/'tools/delivery/stokowski_operations.py'
        composed_operations=Path(operations.__spec__.origin)
        shutil.copyfile(composed_operations,operations_path)
        current.config['source_sha256']['tools/delivery/stokowski_operations.py']=adapter.file_sha(operations_path)
        role['producer']['source_sha256']=current.config['source_sha256']['tools/delivery/stokowski_worker.py']
        if material_role is not None:
            import importlib
            for name in ('contract_impact','native_harness_adoption','native_harness_contract','protected_owner_install','protected_publisher_install'):
                module=importlib.import_module(name)
                target=fixture.source/('tools/delivery/'+name+'.py')
                shutil.copyfile(module.__file__,target)
                current.config['source_sha256']['tools/delivery/'+name+'.py']=adapter.file_sha(target)
                self.enterContext(patch.object(module,'__file__',str(target)))
            import native_harness_contract
            schema=fixture.source/'contracts/schemas/delivery-handoff-v1.schema.json'
            schema.parent.mkdir(parents=True);shutil.copyfile(native_harness_contract._SCHEMA_PATH,schema)
            current.config['source_sha256']['contracts/schemas/delivery-handoff-v1.schema.json']=adapter.file_sha(schema)
            self.enterContext(patch.object(native_harness_contract,'_SCHEMA_PATH',schema))
        template['source_sha256']=copy.deepcopy(current.config['source_sha256'])
        fixture.write(Path(current.config['native_review_template']['path']),template)
        current.config['native_review_template']['sha256']=adapter.file_sha(Path(current.config['native_review_template']['path']))
        view['review_template_sha256']=current.config['native_review_template']['sha256']
        view['profiles']={'delivery-javascript-focused':dict(allowed_paths=paths)}
        protected=fixture.temp/'sealed';protected.mkdir();(protected/'catalog.json').write_bytes(current.catalog.read_bytes())
        fixture.write(protected/'binding.json',dict(runtime=str(current.runtime)))
        policy_path=protected/'owner-policy.json';fixture.write(policy_path,policy)
        current.config['owner_intake_policy']=dict(path=str(policy_path),sha256=adapter.file_sha(policy_path))
        fixture.write(current.config_path,current.config);current.config_sha=adapter.file_sha(current.config_path)
        current.state['config_sha256']=current.config_sha;current.save()
        custody=current.owner_custody
        self.enterContext(patch.object(adapter,'PROTECTED_OWNER',protected))
        self.enterContext(patch.object(adapter,'protected_owner_bytes',side_effect=lambda p:Path(p).read_bytes()))
        self.enterContext(patch.object(adapter,'current_config',return_value=(current.config,current.config_path,custody)))
        proof=dict(route='codex-chatgpt',available=True,checked_at=time.time(),requested_model=adapter.MODEL,session_ceiling=8)
        host=dict(cpu_millis=31000,available_memory_bytes=60*1024**3,available_disk_bytes=200*1024**3)
        current._qualification_provider_proof=proof
        self.enterContext(patch('symphony_capacity.host_snapshot',return_value=host))
        self.enterContext(patch.object(prepare,'owner_policy_provider_proof',return_value=proof))
        issues=[Issue(id='00000000-0000-4000-8000-00000000080'+str(n),identifier='UIF-80'+str(n),title='Synthetic',state='Todo') for n in (1,2)]
        states={i.id:'Todo' for i in issues}
        class Client:
            async def _graphql(self,query,variables):
                issue=next(i for i in issues if i.id==variables['id'])
                deps=[] if issue==issues[0] else [dict(type='blocks',issue=dict(id=issues[0].id,state=dict(name=states[issues[0].id])))]
                return dict(issue=dict(id=issue.id,identifier=issue.identifier,title='Bounded web behavior',description='Synthetic only',
                    project=dict(id=adapter.PROJECT),team=dict(id=team),assignee=dict(id=owner),delegate=None,
                    state=dict(name=states[issue.id]),inverseRelations=dict(nodes=deps),labels=dict(nodes=[])))
        launches=[]
        def qualification(record,limits,authority):
            if record.get('qualification_intent'):
                raise AdmissionError('retained_qualification_no_replay')
            spec=current._private_pin(authority['qualification']);workspace=Path(spec['workspace'])
            directory=adapter.qualification_directory(workspace);directory.mkdir(parents=True)
            binding=dict(branch=spec['branch'],head=spec['head'],owner=current.config['owner'],write_roots=[spec['output']],
                resources=spec['resources'],task_sha256=digest(spec))
            lease='qualification-'+digest(dict(runtime=str(current.runtime),reference=record['reference']))[:48]
            pool=Pool(fixture.policy['symphony']['pool_path'],fixture.policy);pool.admit(lease,binding,proof,host)
            fixture.write(directory/'intent.json',dict(lease=lease,binding=binding))
            record['qualification_intent']=dict(spec=authority['qualification'],directory=str(directory))
            plan=dict(schema='offmenu-owner-web-plan/1',issue_id=record['issue_id'],source_head=spec['head'],rights='source-only-synthetic',
                scope=scope_paths,input_paths=input_paths,purpose='Synthetic role behavior',behavior='Retain bounded behavior',test_paths=test_paths)
            output=dict(schema='offmenu-qualification-proposal/1',missing_inputs=[],proposal=json.dumps(plan))
            fixture.write(workspace/spec['output'],output)
            fixture.write(directory/'result.json',dict(lease=lease,origin='native-qualification',status='succeeded',child_tree_gone=True,exit_code=0,
                turn_completed=True,requested_model=adapter.MODEL,requested_effort='medium',provider_route='codex-chatgpt',authority='proposal-only',
                proposal=output,output_sha256=adapter.file_sha(workspace/spec['output'])))
            pool.finish(lease,True,'succeeded');current.save();launches.append(lease)
            raise AdmissionError('synthetic_native_model_boundary')
        self.enterContext(patch.object(current,'_qualification_boundary',side_effect=qualification))
        client=Client();selected=lambda values:asyncio.run(current.candidates(client,values))
        # Retained discovery is an original completed attempt, not a coding
        # proposal to relabel. Build its real custody/Pool proof and keep every
        # original field while a separate web contract generation is admitted.
        source=prepare.owner_policy_task_source(current.config,issues[0].identifier,adapter.PROJECT,materialize=True,current=current)
        old_selection=dict(identifier=issues[0].identifier,issue_id=issues[0].id,project_id=adapter.PROJECT,assignee_id=owner,
            dependencies=[],title='Original discovery',description='Synthetic only',state='Todo',discovery_only=True)
        old_spec,old_authority=prepare.owner_qualification_spec(current.config,policy,old_selection)
        old_workspace=Path(old_spec['workspace']);adapter.qualification_mkdirs(current.root,old_workspace.parent)
        adapter.clone_current_workspace(Path(source['checkout']),old_workspace,old_spec['head'],old_spec['branch'])
        old_directory=adapter.qualification_directory(old_workspace);old_directory.mkdir(parents=True)
        Path(old_authority['qualification']['path']).write_bytes(prepare._publication_bytes(old_spec))
        old_reference='owner-policy:'+prepare.config_reference(current.config)+':'+issues[0].identifier
        old_binding=dict(branch=old_spec['branch'],head=old_spec['head'],owner=current.config['owner'],write_roots=[old_spec['output']],
            resources=old_spec['resources'],task_sha256=digest(old_spec))
        old_lease='qualification-'+digest(dict(runtime=str(current.runtime),reference=old_reference))[:48]
        old_pool=Pool(fixture.policy['symphony']['pool_path'],fixture.policy);old_pool.admit(old_lease,old_binding,proof,host)
        fixture.write(old_directory/'intent.json',dict(lease=old_lease,binding=old_binding))
        old_intent_sha=adapter.file_sha(old_directory/'intent.json')
        old_pid=123456789;old_parent=123456788
        fixture.write(old_directory/'worker-start.json',dict(lease=old_lease,pid=old_pid,parent_pid=old_parent,intent_sha256=old_intent_sha))
        old_output=dict(schema='offmenu-qualification-proposal/1',proposal='Discovery only',missing_inputs=['Separate coding qualification'])
        fixture.write(old_workspace/old_spec['output'],old_output)
        old_result=dict(lease=old_lease,origin='native-qualification',status='succeeded',child_tree_gone=True,exit_code=0,turn_completed=True,
            requested_model=adapter.MODEL,requested_effort='medium',provider_route='codex-chatgpt',authority='proposal-only',accepted_delivery=False,
            proposal=old_output,output_sha256=adapter.file_sha(old_workspace/old_spec['output']))
        fixture.write(old_directory/'result.json',old_result);old_pool.finish(old_lease,True,'succeeded')
        old_record=dict(issue_id=issues[0].id,reference=old_reference,owner_policy=current.config['owner_intake_policy'],selection=old_selection,
            authority=old_authority,qualification_intent=dict(spec=old_authority['qualification'],directory=str(old_directory),pid=old_pid,
                reservation=dict(lease=old_lease,binding_sha256=digest(old_binding),intent_sha256=old_intent_sha,parent_pid=old_parent)))
        current.state.setdefault('intake',{})[issues[0].identifier]=old_record;current.save();preserved=copy.deepcopy(old_record)
        fixture.write(old_directory/'result.json',dict(old_result,child_tree_gone=False))
        with self.assertRaisesRegex(AdmissionError,'original_unreconciled'):
            asyncio.run(prepare.owner_policy_candidate(current,client,issues[0],current.route))
        self.assertEqual(old_record,preserved);self.assertEqual(launches,[])
        fixture.write(old_directory/'result.json',old_result)
        self.bind_candidate_owner(current)
        self.assertEqual(current.recover_qualification(issues[0].identifier)['kind'],'valid-discovery-history',current.state)
        self.assertEqual(selected([issues[0]]),[])
        self.assertEqual({k:v for k,v in old_record.items() if k!='web_qualifications'},preserved)
        entries=current.catalog_record()['entries']
        self.assertEqual([e['issue'] for e in entries],[issues[0].identifier],current.state)
        details=prepare.owner_policy_web_intake(current.config,issues[0].identifier,require_admission=True)
        self.assertEqual(set(details),{'contract','javascript_profile','role','role_sha256','qualification_sha256','source_ref','qualification_refs','admission'})
        self.assertEqual(set(details['qualification_refs']),{'spec','authority','intent','result','output'})
        self.assertEqual(details['admission']['sha256'],entries[0]['admission_sha256'])
        if material_role is not None:
            task_contract=next(Path(name) for name in json.loads(Path(details['admission']['path']).read_bytes())['inputs']
                if name.endswith('/task-contract.json'))
            persisted=json.loads(task_contract.read_bytes())
            self.assertEqual(persisted['source_outcome']['contract_alignment'],details['contract']['source_outcome']['contract_alignment'])
            self.assertNotIn('source_outcome',json.loads((Path(entries[0]['runtime'])/'manifest.json').read_bytes())['tasks'][issues[0].identifier])
            self.assertEqual(set(details),{'contract','javascript_profile','role','role_sha256','qualification_sha256','source_ref','qualification_refs','admission'})
            before=task_contract.read_bytes();bad=json.loads(before);bad['source_outcome']['contract_alignment']['phase']='publication'
            task_contract.write_text(json.dumps(bad))
            with self.assertRaisesRegex(AdmissionError,'admission_input_drift'):
                prepare.owner_policy_web_intake(current.config,issues[0].identifier,require_admission=True)
            task_contract.write_bytes(before)
            source=prepare.owner_policy_task_source(current.config,issues[0].identifier,adapter.PROJECT)
            clean=copy.deepcopy(details);clean['admission']=None
            clean['contract']['source_outcome'].pop('contract_alignment')
            original_descriptor=copy.deepcopy(role['contract_impact'])
            import contract_impact
            with patch.object(contract_impact,'require_contract_alignment',wraps=contract_impact.require_contract_alignment) as guard:
                prepare._owner_policy_contract_alignment(current.config,issues[0].identifier,source,copy.deepcopy(clean),policy)
                self.assertTrue(guard.called)
            # Actual common projection/guard refuses semantic drift even though
            # role/profile/TAP declarations are still otherwise valid.
            for changed in ('missing','absence','getter','rights'):
                changed_policy=copy.deepcopy(policy);changed_role=changed_policy['web_intake']['roles'][details['role']]
                changed_details=copy.deepcopy(clean)
                if changed=='missing': changed_role.pop('contract_impact')
                elif changed=='rights': changed_role['rights']='export-permitted'
                else:
                    changed_authority,context=prepare._owner_contract_impact_inputs(original_descriptor,source)
                    field='absent' if changed=='absence' else 'getterSafety'
                    changed_authority['contract']['fieldContract'][field]='Incompatible changed semantics'
                changed_details['role_sha256']=digest(changed_role)
                from contextlib import nullcontext
                seam=(patch.object(prepare,'_owner_contract_impact_inputs',return_value=(changed_authority,context))
                      if changed in ('absence','getter') else nullcontext())
                real_popen=subprocess.Popen;native_spawns=[]
                def guarded_spawn(command,*args,**kwargs):
                    if command[0]=='git':return real_popen(command,*args,**kwargs)
                    native_spawns.append(command);raise AssertionError('Native spawn before semantic alignment')
                with seam,patch.object(prepare,'owner_policy_provider_proof') as provider,patch.object(Pool,'admit') as pool,\
                     patch.object(subprocess,'Popen',side_effect=guarded_spawn):
                    with self.assertRaisesRegex(AdmissionError,'material_contract_alignment'):
                        prepare._owner_policy_contract_alignment(current.config,issues[0].identifier,source,changed_details,changed_policy)
                    provider.assert_not_called();pool.assert_not_called();self.assertEqual(native_spawns,[])
            self.assertEqual(len(launches),1)

        self.assertIsNone(prepare.owner_policy_web_intake(current.config,issues[0].identifier)['admission'])
        self.assertEqual(selected([issues[0]]),[issues[0]])
        # Dependent child stays held until both authoritative and original
        # native reconciliation agree. No publication/review effects are faked.
        self.assertEqual(selected([issues[1]]),[]);self.assertEqual(len(launches),1)
        states[issues[0].id]='Done'
        with patch.object(current,'_reconciled_unit',return_value=True):
            self.assertEqual(selected([issues[1]]),[])
        self.assertEqual(len(launches),2,current.state)
        self.assertEqual(len(current.catalog_record()['entries']),2)
        if material_role is not None:
            third=Issue(id='00000000-0000-4000-8000-000000000803',identifier='UIF-803',title='Material held',state='Todo')
            issues.append(third);states[third.id]='Todo'
            original_inputs=prepare._owner_contract_impact_inputs
            def incompatible_inputs(*args):
                authority,context=original_inputs(*args)
                if third.identifier in Path(args[1]['checkout']).parts:
                    authority['contract']['fieldContract']['absent']='Incompatible legacy absence'
                return authority,context
            # First pass produces only a real retained qualification, then the
            # admission guard refuses. No coding catalog/admission is exposed.
            with patch.object(prepare,'_owner_contract_impact_inputs',side_effect=incompatible_inputs),\
                 patch.object(current,'_reconciled_unit',return_value=True),\
                 patch.object(prepare,'owner_policy_provider_proof') as provider:
                self.assertEqual(selected([third]),[])
                provider.assert_not_called()
            self.assertEqual(len(launches),3)
            self.assertEqual(len(current.catalog_record()['entries']),2)
            self.assertIn('material_contract_alignment',current.state['tasks'][third.identifier]['defer'])
            # Same actual candidates/prepare/getter route now reopens ORIGINAL
            # qualification; incompatible semantics still cause no new effects.
            with patch.object(prepare,'_owner_contract_impact_inputs',side_effect=incompatible_inputs),\
                 patch.object(current,'_reconciled_unit',return_value=True),\
                 patch.object(prepare,'owner_policy_provider_proof') as provider,\
                 patch.object(Pool,'admit') as pool,patch.object(subprocess,'Popen',side_effect=guarded_spawn):
                self.assertEqual(selected([third]),[])
                provider.assert_not_called();pool.assert_not_called();self.assertEqual(native_spawns,[])
            self.assertEqual(len(launches),3)
            self.assertEqual(len(current.catalog_record()['entries']),2)
        # Real receipt/Pool/custody reader refuses drift, without any model retry.
        result=Path(details['qualification_refs']['result']['path']);raw=result.read_bytes()
        bad=json.loads(raw);bad['lease']='unrelated';fixture.write(result,bad)
        with self.assertRaisesRegex(AdmissionError,'qualification_receipt'):
            prepare.owner_policy_web_intake(current.config,issues[0].identifier,require_admission=True)
        result.write_bytes(raw)
        admission=Path(details['admission']['path']);raw=admission.read_bytes();admission.write_text('{}')
        with self.assertRaisesRegex(AdmissionError,'original_admission'):
            prepare.owner_policy_web_intake(current.config,issues[0].identifier,require_admission=True)
        admission.write_bytes(raw)
        self.assertEqual(len(launches),3 if material_role is not None else 2)

    def test_discovery_record_cannot_promote_through_contract_accessor(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime=Path(directory)
            ref=dict(path='sealed-owner-policy.json',sha256='a'*64)
            config=dict(owner_intake_policy=ref)
            record=dict(owner_policy=ref,selection=dict(discovery_only=True),
                qualification_result=dict(status='succeeded',child_tree_gone=True))
            (runtime/'current-owner.json').write_text(json.dumps(dict(intake={'UIF-801':record})))
            policy=dict(contracts={},workclass={},coordinator_runtime=str(runtime))
            with patch.object(prepare,'owner_qualification_spec',side_effect=AssertionError('must not promote')):
                with self.assertRaisesRegex(AdmissionError,'owner_policy_discovery_only'):
                    prepare.owner_policy_contract(config,policy,'UIF-801')
            # A separately sealed finite contract remains an independent authority,
            # never derived by promoting the retained discovery result.
            sealed=dict(issue_id='explicit-owner-contract')
            policy['contracts']['UIF-801']=sealed
            self.assertIs(prepare.owner_policy_contract(config,policy,'UIF-801'),sealed)

    def test_weak_observation_can_enter_discovery_without_resetting_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);owner='00000000-0000-4000-8000-000000000901'
            issue=Issue(id='00000000-0000-4000-8000-000000000801',identifier='UIF-801',title='Synthetic',state='Review')
            resources=dict(cpu_millis=1000,memory_bytes=1610612736,io_slots=1,output_bytes=536870912)
            discovery=dict(states=['Review'],assignee_ids=[owner],allow_unassigned=False,
                read_files=['src/offmenu/delivery/engine.py'])
            policy=dict(contracts={},coordinator_runtime=str(root),workclass=dict(assignee_id=owner,
                project_ids=[adapter.PROJECT],selection_label='',discovery=discovery,resources=resources,
                timeout_seconds=60,allowed_files=sorted(prepare.OWNER_CODE_FILES),acceptance=prepare.OWNER_CODE_ACCEPTANCE))
            weak=dict(issue_id=issue.id,status='held',
                reason='intake_authoritative_identity_or_state',
                required_actor=owner,required_input='fresh owner-qualified private authority and exact accepted scope/handoff')
            current=SimpleNamespace(config=dict(owner=owner,owner_intake_policy=dict(path='sealed',sha256='a'*64),
                source_head='b'*40,runtime_root=str(root)),owner_custody=True,read_only=False,stopping=False,
                runtime=root,entries={},state={'intake':{issue.identifier:copy.deepcopy(weak)}},
                guard=lambda:None,save=lambda:None,private=lambda path:Path(path))
            record=current.state['intake'][issue.identifier];launches=[]
            def boundary(observed,limits,authority):
                launches.append(copy.deepcopy(observed))
                observed['qualification_intent']=dict(spec=authority['qualification'])
                raise AdmissionError('qualification_proposal_pending')
            current._qualification_boundary=boundary
            current._qualification_readiness=lambda *args,**kwargs:None
            self.bind_candidate_owner(current)
            remote=dict(id=issue.id,identifier=issue.identifier,project={'id':adapter.PROJECT},
                assignee={'id':owner},delegate=None,state={'name':'Review'},title='Synthetic review',
                description='Observe only',inverseRelations={'nodes':[]},labels={'nodes':[]})
            class Client:
                after_read=None
                async def _graphql(self,*args):
                    value=copy.deepcopy(remote)
                    if self.after_read:self.after_read()
                    return {'issue':value}
            client=Client()
            def run():
                return asyncio.run(prepare.owner_policy_candidate(current,client,issue,{'project_id':adapter.PROJECT}))
            with patch.object(prepare,'owner_intake_policy',return_value=policy), \
                 patch.object(prepare,'owner_policy_permit'), \
                 patch.object(prepare,'owner_policy_task_source',return_value=dict(head='c'*40,
                     branch='bugfix/discovery',checkout=str(root/'source'))), \
                 patch.object(adapter,'clone_current_workspace',side_effect=lambda source,workspace,*args:
                     workspace.mkdir(parents=True)) as clone, \
                 patch.object(prepare,'owner_policy_contract') as promote, \
                 patch.object(prepare,'owner_policy_artifacts') as publication:
                with self.assertRaisesRegex(AdmissionError,'owner_policy_discovery_only'):run()
                self.assertIs(current.state['intake'][issue.identifier],record)
                self.assertEqual({k:record[k] for k in weak},weak)
                self.assertEqual(record['prior_observation'],weak)
                self.assertIsNot(record['prior_observation'],record)
                self.assertTrue(record['selection']['discovery_only'])
                self.assertEqual(record['owner_policy'],current.config['owner_intake_policy'])
                self.assertEqual(len(launches),1);self.assertEqual(clone.call_count,1)
                # Any authority, effect, attempt or unknown metadata stays held;
                # no old record is cleared or normalized to admit discovery.
                for extra in ({'effect':{'status':'unknown'}},
                    {'authority':{},'reference':'original-reference'},
                    {'qualification_intent':{},'qualification_result':{'status':'uncertain'}},
                    {'issue_id':'different-id'},{'unknown_future_effect':None},
                    {'reason':'source_ownership_denied'}):
                    prior=dict(weak,**extra);current.state['intake'][issue.identifier]=prior
                    before=copy.deepcopy(prior)
                    with self.assertRaisesRegex(AdmissionError,'owner_policy_qualification_input_drift'):run()
                    self.assertEqual(prior,before)
                # Fresh tracker and stop checks precede metadata conversion.
                prior=copy.deepcopy(weak);current.state['intake'][issue.identifier]=prior
                remote['delegate']={'id':'other'}
                with self.assertRaises(AdmissionError):run()
                self.assertEqual(prior,weak);remote['delegate']=None
                current.state['intake'][issue.identifier]=copy.deepcopy(weak)
                client.after_read=lambda:setattr(current,'stopping',True)
                # Recovery now checks this freshly observed stop before the
                # later metadata-conversion guard; the record must still stay exact.
                with self.assertRaisesRegex(AdmissionError,'qualification_recovery_owner_required'):run()
                self.assertEqual(current.state['intake'][issue.identifier],weak)
                current.stopping=False;client.after_read=None
                # The same weak observation cannot be converted on coding route.
                policy['workclass'].pop('discovery');remote['state']={'name':'Todo'}
                with self.assertRaisesRegex(AdmissionError,'owner_policy_qualification_input_drift'):run()
                self.assertEqual(current.state['intake'][issue.identifier],weak)
                self.assertEqual(len(launches),1);self.assertEqual(clone.call_count,1)
                promote.assert_not_called();publication.assert_not_called()

    def test_broad_discovery_preserves_ownership_and_never_promotes_coding(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            owner='00000000-0000-4000-8000-000000000901'
            other='00000000-0000-4000-8000-000000000902'
            resources=dict(cpu_millis=1000,memory_bytes=1610612736,io_slots=1,output_bytes=536870912)
            discovery=dict(states=['Backlog','Todo','In Progress','In Review','Review'],
                assignee_ids=[owner],allow_unassigned=True,read_files=['src/offmenu/delivery/engine.py'])
            policy=dict(contracts={},coordinator_runtime=str(root),workclass=dict(
                assignee_id=owner,project_ids=[adapter.PROJECT],selection_label='',discovery=discovery,
                resources=resources,timeout_seconds=60,allowed_files=sorted(prepare.OWNER_CODE_FILES),
                acceptance=prepare.OWNER_CODE_ACCEPTANCE))
            current=SimpleNamespace(config=dict(owner=owner,owner_intake_policy=dict(path='sealed',sha256='a'*64),
                source_head='b'*40,runtime_root=str(root),native_harness_boundaries={'UIF-102':{}}),
                owner_custody=True,read_only=False,stopping=False,runtime=root,entries={},state={},
                guard=lambda:None,save=lambda:None,private=lambda path:Path(path))
            launches=[]
            def boundary(record,limits,authority):
                launches.append(record['selection'])
                raise AdmissionError('qualification_proposal_pending')
            current._qualification_boundary=boundary
            current._qualification_readiness=lambda *args,**kwargs:None
            self.bind_candidate_owner(current)
            remote={}
            class Client:
                async def _graphql(self,*args):return dict(issue=copy.deepcopy(remote))
            with patch.object(prepare,'owner_intake_policy',return_value=policy), \
                 patch.object(prepare,'owner_policy_task_source',return_value=dict(
                     head='c'*40,branch='bugfix/discovery',checkout=str(root/'source'))), \
                 patch.object(adapter,'clone_current_workspace',side_effect=lambda source,workspace,*args:
                     workspace.mkdir(parents=True)) as clone, \
                 patch.object(prepare,'owner_policy_contract') as promote, \
                 patch.object(prepare,'owner_policy_artifacts') as publication:
                # An unrelated unknown legacy boundary cannot block readonly discovery.
                prepare.owner_policy_permit(current)
                for number,state in enumerate(discovery['states'],801):
                    issue=Issue(id=f'00000000-0000-4000-8000-{number:012d}',
                        identifier=f'UIF-{number}',title='Inspect existing source',state=state)
                    remote.update(id=issue.id,identifier=issue.identifier,title=issue.title,
                        description='Inspect exact behavior without coding replay.'+'x'*16384,project=dict(id=adapter.PROJECT),
                        assignee=None,delegate=None,labels=dict(nodes=[]),state=dict(name=state),
                        inverseRelations=dict(nodes=[]))
                    with self.assertRaisesRegex(AdmissionError,'owner_policy_discovery_only'):
                        asyncio.run(prepare.owner_policy_candidate(current,Client(),issue,dict(project_id=adapter.PROJECT)))
                    record=current.state['intake'][issue.identifier]
                    self.assertTrue(record['selection']['discovery_only'])
                    self.assertIsNone(record['selection']['assignee_id'])
                    spec,_=prepare.owner_qualification_spec(current.config,policy,record['selection'])
                    self.assertIn('src/offmenu/delivery/engine.py',spec['prompt'])
                    self.assertIn('never propose replaying coding',spec['prompt'])
                    self.assertIn('CONTROL checkout '+str(prepare.SOURCE),spec['prompt'])
                    self.assertIn('an older TASK snapshot alone',spec['prompt'])
                self.assertEqual(len(launches),5)
                self.assertEqual(clone.call_count,5)
                promote.assert_not_called();publication.assert_not_called()
                # Other owners, delegates and incomplete dependencies stay held before launch.
                for changes in (dict(assignee=dict(id=other)),dict(delegate=dict(id=other)),
                    dict(inverseRelations=dict(nodes=[dict(type='blocks',issue=dict(id=other,state=dict(name='Todo')))]))):
                    original=copy.deepcopy(remote);remote.update(changes)
                    with self.assertRaises(AdmissionError):
                        asyncio.run(prepare.owner_policy_candidate(current,Client(),issue,dict(project_id=adapter.PROJECT)))
                    remote.clear();remote.update(original)
                self.assertEqual(len(launches),5)

    def check_role_source_selection_is_explicit_immutable_and_pre_effect(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);private=root/'.delivery'/'stokowski';private.mkdir(parents=True)
            control=root/'control';product=root/'product'
            target='test_stokowski_owner_policy_intake.OwnerPolicyIntakeTests.test_two_contracts_native_boundary_and_refusals'
            relative='tests/delivery/test_stokowski_owner_policy_intake.py'
            def git(repo,*args):
                return subprocess.check_output(['git','-C',str(repo),*args],text=True,stderr=subprocess.PIPE).strip()
            def commit(repo,message):
                git(repo,'add','.')
                git(repo,'-c','user.name=Synthetic','-c','user.email=fixture@example.invalid',
                    '-c','commit.gpgsign=false','commit','-m',message)
                return git(repo,'rev-parse','HEAD')
            for repo in (control,product):
                subprocess.run(['git','init','-b','develop',str(repo)],check=True,capture_output=True)
                (repo/'README.md').write_text('Synthetic source only\n')
                if repo==control:
                    path=repo/relative;path.parent.mkdir(parents=True)
                    path.write_text('import unittest\nclass OwnerPolicyIntakeTests(unittest.TestCase):\n    def test_two_contracts_native_boundary_and_refusals(self): pass\n')
                    helper=repo/'tools/delivery/stokowski_source.py';helper.parent.mkdir(parents=True)
                    helper.write_text('# Synthetic pinned module-location boundary\n')
                    (repo/'tools/delivery/capacity-policy.json').write_text((prepare.SOURCE/'tools/delivery/capacity-policy.json').read_text())
                commit(repo,'Synthetic initial source')
            original=git(control,'rev-parse','HEAD');tree=git(control,'rev-parse','HEAD^{tree}')
            # Grant an ancestor, not an alias for the currently installed control tip.
            (control/'README.md').write_text('Later reviewed control\n');tip=commit(control,'Later control')
            git(product,'remote','add','origin','git@github.com:maldous/offmenu.git')
            evidence=private/'accepted.json';evidence.write_text('{}\n')
            accepted=dict(repository='maldous/offmenu',branch='develop',head=git(product,'rev-parse','HEAD'),
                tree=git(product,'rev-parse','HEAD^{tree}'),evidence=dict(path=str(evidence),sha256=adapter.file_sha(evidence)))
            issue='UIF-801';issue_id='00000000-0000-4000-8000-000000000801'
            contract=dict(issue_id=issue_id,project_id=adapter.PROJECT,validation_targets=[target])
            grant=dict(repository='maldous/offmenu',role='control-repair',issue_id=issue_id,
                project_id=adapter.PROJECT,head=original,tree=tree,branch='bugfix/control-801',validation_targets=[target])
            policy=dict(owner='synthetic-owner',contracts={issue:contract},project_source=dict(repository='maldous/offmenu',branch='develop',
                origin='git@github.com:maldous/offmenu.git',source_repository=str(product),
                seed=dict(head=accepted['head'],tree=accepted['tree']),accepted_facts_path=str(evidence)),
                task_source_roles=dict(version=1,control_repair={issue:grant}))
            sealed=private/'sealed-policy.json';sealed.write_text(json.dumps(policy))
            config=dict(owner='synthetic-owner',source_head=tip,runtime_root=str(private),
                owner_intake_policy=dict(path=str(sealed),sha256=adapter.file_sha(sealed)),
                source_sha256={'tools/delivery/stokowski_source.py':adapter.file_sha(helper)})
            current=object.__new__(adapter.CurrentWork);current.config=config;current.root=private
            current.runtime=private/'current';current.runtime.mkdir();current.owner_custody={'synthetic':True}
            current.guard=lambda:None;current.read_only=False;current.stopping=False;current.entries={}
            before=git(control,'status','--porcelain');head=git(control,'rev-parse','HEAD')
            with patch.object(prepare,'SOURCE',control),patch.object(task_sources,'__file__',str(helper)), \
                 patch.object(prepare,'owner_intake_policy',return_value=policy), \
                 patch.object(adapter,'protected_owner_bytes',side_effect=lambda p:Path(p).read_bytes()):
                # Real compiler selector + actual Git/AST proof, no writes/probe/clone.
                self.assertIsNone(prepare.owner_policy_task_source(config,issue,adapter.PROJECT,
                    preflight_only=True,current=current))
                self.assertFalse((private/'role-sources').exists())
                for change in ({'tree':'a'*40},{'issue_id':'00000000-0000-4000-8000-000000000802'},
                               {'role':'product'},{'validation_targets':[target.replace('refusals','absent')]}):
                    old=copy.deepcopy(grant);grant.update(change)
                    with self.subTest(change=change),self.assertRaises((AdmissionError,subprocess.CalledProcessError)):
                        prepare.owner_policy_task_source(config,issue,adapter.PROJECT,preflight_only=True,current=current)
                    grant.clear();grant.update(old)
                    self.assertFalse((private/'role-sources').exists())
                current.entries={issue:dict(issue_id=issue_id)}
                with self.assertRaisesRegex(AdmissionError,'existing_admission'):
                    prepare.owner_policy_task_source(config,issue,adapter.PROJECT,preflight_only=True,current=current)
                current.entries={}
                # Real candidate/compiler must expose the source failure before any
                # provider proof, acquisition clone, Pool/coding intent or catalog write.
                contract.update(assignee_id=None,dependencies=[])
                policy['coordinator_runtime']=str(current.runtime)
                current.entries={};current.state={'tasks':{},'intake':{}}
                native_issue=Issue(id=issue_id,identifier=issue,title='Synthetic control',state='Todo')
                class Client:
                    async def _graphql(self,*args):
                        return dict(issue=dict(id=issue_id,identifier=issue,project={'id':adapter.PROJECT},
                            state={'name':'Todo'},assignee=None,delegate=None,inverseRelations={'nodes':[]}))
                grant['tree']='a'*40
                with patch.object(prepare,'owner_policy_permit'), \
                     patch.object(prepare,'owner_policy_delivery_preflight'), \
                     patch.object(prepare,'owner_policy_provider_proof') as provider, \
                     patch.object(task_sources,'clone_current_workspace') as clone:
                    with self.assertRaisesRegex(AdmissionError,'control_custody'):
                        asyncio.run(prepare.owner_policy_candidate(current,Client(),native_issue,{'project_id':adapter.PROJECT}))
                    provider.assert_not_called();clone.assert_not_called()
                grant['tree']=tree
                self.assertEqual(current.state,{'tasks':{},'intake':{}})
                self.assertFalse((private/'role-sources').exists())
                # A matching sealed target name still needs a real method at that head.
                contract['validation_targets']=grant['validation_targets']=[target.replace('refusals','absent')]
                with self.assertRaisesRegex(AdmissionError,'target_missing|delivery_preflight_validation'):
                    prepare.owner_policy_task_source(config,issue,adapter.PROJECT,preflight_only=True,current=current)
                contract['validation_targets']=grant['validation_targets']=[target]
                selected=prepare.owner_policy_task_source(config,issue,adapter.PROJECT,materialize=True,current=current)
                self.assertEqual((selected['head'],selected['tree'],selected['branch']),(original,tree,grant['branch']))
                self.assertIsNone(selected['accepted'])
                self.assertEqual(git(Path(selected['checkout']),'rev-parse','HEAD'),original)
                self.assertEqual((git(control,'rev-parse','HEAD'),git(control,'status','--porcelain')),(head,before))
                self.assertEqual(prepare.owner_policy_task_source(config,issue,adapter.PROJECT),selected)
                # The real immutable compiler carries role head/branch/custody into
                # manifest, task contract and admission; no catalog/provider effect.
                installation=private/'installation.json'
                installation.write_text(json.dumps(dict(source_revision=tip,installed_source_sha256={})))
                policy['installation']=dict(path=str(installation),sha256=adapter.file_sha(installation))
                policy['provider_requirements']=dict(route='codex-chatgpt')
                config['catalog']=str(private/'catalog.json')
                before=prepare._publication_bytes(dict(version=1,entries=[]))
                Path(config['catalog']).write_bytes(before)
                contract.update(purpose='Synthetic control role',scope=[relative],input_paths=[],
                    acceptance=['Exact selected source'],prompt='Source-only synthetic correction',
                    timeout_seconds=30,resources=dict(cpu_millis=1000,memory_bytes=1610612736,io_slots=1,output_bytes=536870912))
                artifacts=prepare.owner_policy_artifacts(config,issue,before)
                compiled=json.loads(artifacts['files'][Path(artifacts['packet']['manifest']['path'])])
                self.assertEqual((compiled['base_revision'],compiled['branch']),(original,grant['branch']))
                self.assertEqual(artifacts['admission']['source'],selected['checkout'])
                self.assertEqual(artifacts['admission']['inputs'][selected['ref']['path']],selected['ref']['sha256'])
                self.assertEqual(artifacts['packet']['source']['base'],original)
                self.assertEqual(Path(config['catalog']).read_bytes(),before)
                # Existing source selection cannot be repointed, reclassified or repaired.
                raw=(private/'role-sources'/(issue+'.json')).read_bytes()
                grant['branch']='bugfix/changed'
                with self.assertRaisesRegex(AdmissionError,'selection_drift'):
                    prepare.owner_policy_task_source(config,issue,adapter.PROJECT,materialize=True,current=current)
                grant['branch']='bugfix/control-801'
                policy['task_source_roles']['control_repair']={}
                with self.assertRaisesRegex(AdmissionError,'role_conflict'):
                    prepare.owner_policy_task_source(config,issue,adapter.PROJECT)
                policy['task_source_roles']['control_repair']={issue:grant}
                self.assertEqual((private/'role-sources'/(issue+'.json')).read_bytes(),raw)
                receipt=Path(selected['ref']['path']);original_receipt=receipt.read_bytes()
                receipt.write_text('{}')
                with self.assertRaisesRegex(AdmissionError,'acquisition_drift'):
                    prepare.owner_policy_task_source(config,issue,adapter.PROJECT)
                receipt.write_bytes(original_receipt)
                # Product remains selected by the accepted-develop descriptor, never control.
                product_issue='UIF-802';policy['contracts'][product_issue]=dict(contract,issue_id='00000000-0000-4000-8000-000000000802')
                with patch.object(task_sources,'clone_current_workspace') as clone:
                    with self.assertRaisesRegex(AdmissionError,'validation_source'):
                        task_sources.preflight_project_source(config,product_issue,policy,accepted)
                    clone.assert_not_called()
                self.assertFalse((private/'project-sources'/(product_issue+'.json')).exists())
                # A real target in the product commit qualifies normally with no role fallback.
                path=product/relative;path.parent.mkdir(parents=True)
                path.write_text('import unittest\nclass OwnerPolicyIntakeTests(unittest.TestCase):\n    def test_two_contracts_native_boundary_and_refusals(self): pass\n')
                accepted['head']=commit(product,'Product target');accepted['tree']=git(product,'rev-parse','HEAD^{tree}')
                task_sources.preflight_project_source(config,product_issue,policy,accepted)
                acquired=task_sources.acquire_project_source(current,product_issue,policy,accepted)
                self.assertEqual(acquired['base'],accepted['head']);self.assertNotEqual(acquired['base'],original)
                self.assertEqual(task_sources.read_project_source(config,product_issue,policy),acquired)
                # Adding a control role to an original product selection is a conflict.
                policy['task_source_roles']['control_repair'][product_issue]=dict(grant,issue_id=policy['contracts'][product_issue]['issue_id'])
                with self.assertRaisesRegex(AdmissionError,'role_conflict'):
                    prepare.owner_policy_task_source(config,product_issue,adapter.PROJECT,preflight_only=True,current=current)

    def check_optional_javascript_profile_boundary(self):
        import stokowski_operations as operations
        issue='UIF-803';test='tests/web/shopping.test.mjs'
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);repo=root/'project';repo.mkdir()
            subprocess.run(['git','init','-b','develop',str(repo)],check=True,capture_output=True)
            path=repo/test;path.parent.mkdir(parents=True);path.write_text('// Synthetic fixed test source\n')
            def git(*args):return subprocess.check_output(['git','-C',str(repo),*args],text=True).strip()
            git('add','.');git('-c','user.name=Synthetic','-c','user.email=fixture@example.invalid',
                '-c','commit.gpgsign=false','commit','-qm','Synthetic source')
            selected=dict(repository='maldous/offmenu',head=git('rev-parse','HEAD'),tree=git('rev-parse','HEAD^{tree}'),
                branch='bugfix/owner-policy-uif-803-'+git('rev-parse','HEAD')[:12])
            contract=dict(issue_id='00000000-0000-4000-8000-000000000803',project_id=adapter.PROJECT,
                scope=[test],input_paths=[],validation_targets=[],acceptance=['Exact JS contract'],resources={})
            association={k:contract[k] for k in ('issue_id','project_id','scope','input_paths')}
            association.update(source=selected,test_paths=[test],output_paths=[test],tap_tests=1)
            policy=dict(contracts={issue:contract},javascript_validation=dict(version=1,contracts={issue:association}))
            config=dict(owner='synthetic-owner',source_head='a'*40,source_sha256={
                'tools/delivery/stokowski_operations.py':adapter.file_sha(operations.__file__)})
            import shutil
            helper=root/'tools/delivery/stokowski_operations.py';helper.parent.mkdir(parents=True)
            shutil.copyfile(operations.__spec__.origin,helper)
            config['source_sha256']['tools/delivery/stokowski_operations.py']=adapter.file_sha(helper)
            with patch.object(prepare,'SOURCE',root), patch.object(operations,'__file__',str(helper)):
                # Missing capability is explicit even after142 is composed.
                with patch.object(operations,'javascript_profile',None,create=True):
                    with self.assertRaisesRegex(AdmissionError,'helper_missing_or_unpinned'):
                        prepare.owner_policy_javascript_profile(config,policy,issue,contract,selected)
                if callable(getattr(operations,'javascript_profile',None)):
                    # Exercise the real composed helper with its actual source pin.
                    with patch.object(prepare,'SOURCE',Path(operations.__file__).resolve().parents[2]):
                        self.assertEqual(prepare.owner_policy_javascript_profile(config,policy,issue,contract,selected,
                            candidate_root=repo),association)
                        unpinned=copy.deepcopy(config);unpinned['source_sha256']['tools/delivery/stokowski_operations.py']='0'*64
                        with self.assertRaisesRegex(AdmissionError,'helper_missing_or_unpinned'):
                            prepare.owner_policy_javascript_profile(unpinned,policy,issue,contract,selected)
                def validate(value):
                    if (set(value)!={'issue_id','project_id','scope','input_paths','source','test_paths','output_paths','tap_tests'}
                        or type(value['tap_tests']) is not int or value['tap_tests']<1):
                        raise operations.OperationError('Synthetic invalid profile')
                    return value
                def profile(pol,identifier,c,source,*,candidate_root=None):
                    value=pol['javascript_validation']['contracts'].get(identifier)
                    if value is None:return None
                    validate(value)
                    if value['source']!={k:source[k] for k in selected} or any(value[k]!=c[k] for k in ('issue_id','project_id','scope','input_paths')):
                        raise operations.OperationError('Synthetic association mismatch')
                    return copy.deepcopy(value)
                # Explicit helper seam for 142; real composed helper is verified separately.
                with patch.object(operations,'javascript_profile',side_effect=profile,create=True), \
                     patch.object(operations,'validate_javascript_profile',side_effect=validate,create=True), \
                     patch.object(prepare,'owner_intake_policy',return_value=policy), \
                     patch.object(prepare,'owner_policy_task_source',return_value=dict(selected,checkout=str(repo),accepted=None,ref=None)):
                    self.assertEqual(prepare.owner_policy_validation_targets(config,issue),[])
                    actual=prepare.owner_policy_task_contract(config,issue)
                    self.assertEqual(actual['validation_profile'],'delivery-javascript-focused')
                    self.assertEqual(actual['javascript_profile'],association)
                    self.assertEqual(actual['validation_targets'],[])
                    task_sources._task_validation_source(config,issue,policy,repo,selected)
                    for change in ({'head':'b'*40},{'tree':'b'*40},{'branch':'bugfix/foreign'}):
                        with self.subTest(change=change),self.assertRaisesRegex(AdmissionError,'javascript_profile'):
                            prepare.owner_policy_javascript_profile(config,policy,issue,contract,dict(selected,**change))
                    association['test_paths']=['tests/web/missing.test.mjs']
                    with self.assertRaisesRegex(AdmissionError,'test_missing'):
                        task_sources._task_validation_source(config,issue,policy,repo,selected)
                    association['test_paths']=[test];association['tap_tests']=True
                    with self.assertRaisesRegex(AdmissionError,'javascript_profile'):
                        prepare.owner_policy_validation_targets(config,issue)
                    association['tap_tests']=1
                    with patch.object(operations,'javascript_profile',return_value=None,create=True):
                        with self.assertRaisesRegex(AdmissionError,'profile_missing'):
                            prepare.owner_policy_validation_targets(config,issue)
                    # Removing the explicit association cannot make [] a Python success.
                    policy.pop('javascript_validation')
                    with self.assertRaisesRegex(AdmissionError,'validation_targets_missing'):
                        prepare.owner_policy_validation_targets(config,issue)


    def test_two_contracts_native_boundary_and_refusals(self):
        self.check_role_source_selection_is_explicit_immutable_and_pre_effect()
        self.check_optional_javascript_profile_boundary()
        real_git_output=subprocess.check_output
        fixture = fixtures.CurrentDispatchTests('runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.root.chmod(0o700)  # Match the existing private qualification anchor contract.
        original_fixture_git=fixture.git_read
        def fixture_git(argv,**kwargs):
            # CurrentWork's sealed source reader adds exact-directory trust;
            # normalize that argv shape for this existing synthetic Git seam.
            if argv[:4]==['git','-c','safe.directory='+str(fixture.source),'-C']:
                argv=['git',*argv[3:]]
            return original_fixture_git(argv,**kwargs)
        fixture.git.side_effect=fixture_git
        native = fixture.native_harness_fixture()
        current = fixture.current
        protected = fixture.temp/'sealed'
        protected.mkdir()
        seed = current.catalog.read_bytes()
        seed_count=len(json.loads(seed)['entries'])
        current.catalog.write_bytes(seed)
        (protected/'catalog.json').write_bytes(seed)
        fixture.write(protected/'binding.json', dict(runtime=str(current.runtime)))
        policy_path = protected/'owner-policy.json'
        proof_path = fixture.root/'fresh-provider.json'
        fixture.write(proof_path, dict(route='codex-chatgpt',available=True,
            checked_at=time.time(),requested_model=adapter.MODEL,session_ceiling=8))
        # Host/provider observations are synthetic at both the early readiness
        # check and the model seam's real Pool admission, never live entitlement.
        current._qualification_provider_proof=json.loads(proof_path.read_bytes())
        host=dict(cpu_millis=31000,available_memory_bytes=60*1024**3,available_disk_bytes=200*1024**3)
        self.enterContext(patch('symphony_capacity.host_snapshot',return_value=host))
        resources = dict(cpu_millis=1000,memory_bytes=1610612736,io_slots=1,output_bytes=536870912)
        matthew='00000000-0000-4000-8000-000000000901'
        team='00000000-0000-4000-8000-000000000902'
        done='00000000-0000-4000-8000-000000000903'
        first = Issue(id='00000000-0000-4000-8000-000000000801',identifier='UIF-801',title='Synthetic',state='Todo')
        second = Issue(id='00000000-0000-4000-8000-000000000802',identifier='UIF-802',title='Synthetic',state='Todo')
        project=fixture.root/'project-origin'
        subprocess.run(['git','init','-b','develop',str(project)],check=True,capture_output=True)
        test_path='tests/delivery/test_stokowski_owner_policy_intake.py'
        def git(*args):
            return real_git_output(['git','-C',str(project),*args],text=True).strip()
        for version in (1,2,3):
            p=project/test_path;p.parent.mkdir(parents=True,exist_ok=True)
            p.write_text('import unittest\nclass OwnerPolicyIntakeTests(unittest.TestCase):\n    def test_two_contracts_native_boundary_and_refusals(self): pass\n# version '+str(version)+'\n')
            git('add','.');git('-c','user.name=Synthetic','-c','user.email=fixture@example.invalid',
                '-c','commit.gpgsign=false','commit','-m','Synthetic accepted-source fixture')
            if version==1:seed_head=git('rev-parse','HEAD')
            if version==2:next_head=git('rev-parse','HEAD')
        unreviewed_tip=git('rev-parse','HEAD');accepted=[seed_head];sources={}
        original_git=fixture.git.side_effect
        def observations(argv,**kwargs):
            normalized=argv
            if argv[:2]==['git','-c'] and argv[2].startswith('safe.directory='):
                normalized=['git',*argv[3:]]
            if normalized[:2]==['git','-C'] and (str(normalized[2]).startswith(str(fixture.root/'task-sources'))
                or str(normalized[2])==str(project)):
                return real_git_output(argv,**kwargs)
            return original_git(argv,**kwargs)
        fixture.git.side_effect=observations
        def project_source(config,identifier,verified):
            if identifier not in sources:
                head=verified['head'];branch='bugfix/source-'+identifier.lower()
                checkout=fixture.root/'task-sources'/identifier;checkout.parent.mkdir(exist_ok=True)
                subprocess.run(['git','clone','--no-hardlinks','--no-checkout',str(project),str(checkout)],
                    check=True,capture_output=True)
                real_git_output(['git','-C',str(checkout),'checkout','-b',branch,head],stderr=subprocess.PIPE)
                tree=git('rev-parse',head+'^{tree}')
                value=dict(repository='maldous/offmenu',head=head,tree=tree,branch=branch,checkout=str(checkout),
                    accepted=verified)
                ref=fixture.root/(identifier+'-task-source.json');fixture.write(ref,value)
                sources[identifier]=dict(value,ref=dict(path=str(ref),sha256=adapter.file_sha(ref)))
            return sources[identifier]
        def shape(value):
            return dict(source_checkout=value['checkout'],base=value['head'],branch=value['branch'],
                tree=value['tree'],evidence=value['accepted']['evidence'],acquisition_ref=value['ref'])
        def read(config,identifier,policy):
            if identifier not in sources:
                raise AdmissionError('project_source_not_materialized')
            return shape(sources[identifier])
        def acquire(owner,identifier,policy,verified):
            return shape(project_source(owner.config,identifier,verified))
        accepted_calls=[]
        def verified_source(owner,project_id):
            head=accepted[0];tree=git('rev-parse',head+'^{tree}')
            evidence=fixture.root/(head+'-accepted-evidence.json')
            if not evidence.exists():
                fixture.write(evidence,dict(head=head,tree=tree,kind='synthetic-verified-publisher-readback'))
            accepted_calls.append(head)
            return dict(repository='maldous/offmenu',branch='develop',head=head,tree=tree,
                evidence=dict(path=str(evidence),sha256=adapter.file_sha(evidence)))
        helper=fixture.source/'tools/delivery/stokowski_source.py'
        helper.write_text('# Synthetic trusted acquisition component boundary.\n')
        current.config['source_sha256']['tools/delivery/stokowski_source.py']=adapter.file_sha(helper)
        outcome=fixture.source/'tools/delivery/native_harness_linear.py'
        outcome.write_text('# Synthetic trusted verified accepted-source accessor boundary.\n')
        current.config['source_sha256']['tools/delivery/native_harness_linear.py']=adapter.file_sha(outcome)
        self.enterContext(patch.dict(sys.modules,stokowski_source=SimpleNamespace(
            __file__=str(helper),read_project_source=read,acquire_project_source=acquire,
            preflight_project_source=lambda *args: None),
            native_harness_linear=SimpleNamespace(__file__=str(outcome),accepted_project_source=verified_source)))
        def contract(issue, dependencies):
            return dict(issue_id=issue.id,project_id=adapter.PROJECT,purpose='Approved synthetic regression',
                scope=['tests/delivery/test_stokowski_owner_policy_intake.py'],input_paths=[],acceptance=['Exact sealed synthetic acceptance'],
                prompt='Implement only the sealed synthetic regression.',timeout_seconds=30,
                resources=resources,dependencies=dependencies,assignee_id=matthew,
                validation_targets=['test_stokowski_owner_policy_intake.OwnerPolicyIntakeTests.test_two_contracts_native_boundary_and_refusals'])
        policy = dict(schema='offmenu-owner-policy-intake/1',owner=current.config['owner'],
            source_head=current.config['source_head'],source_branch='feature/test-current',
            coordinator_runtime=str(current.runtime),expires_at=time.time()+300,
            resource_ceiling=resources,
            project_source=dict(repository='maldous/offmenu',branch='develop',
                origin='git@github.com:maldous/offmenu.git',source_repository=str(project),
                seed=dict(head=seed_head,tree=git('rev-parse',seed_head+'^{tree}')),
                accepted_facts_path=str(fixture.root/'accepted-source-pointer.json')),
            installation=dict(path=str(fixture.root/'installation.json'),sha256=adapter.file_sha(fixture.root/'installation.json')),
            provider_requirements=dict(requested_model=adapter.MODEL,requested_effort='medium',route='codex-chatgpt',
                session_ceiling=8,max_age_seconds=300,checked_at_max_future_skew_seconds=5),
            contracts={first.identifier:contract(first,[])},workclass=dict(assignee_id=matthew,
                project_ids=[adapter.PROJECT],allowed_files=sorted(prepare.OWNER_CODE_FILES),max_files=4,
                resources=resources,timeout_seconds=60,acceptance=prepare.OWNER_CODE_ACCEPTANCE,selection_label='offmenu-source-bau'))
        policy['contracts'][first.identifier]['source_outcome']=dict(full_issue_contract=True,
            team_id=team,done_state_id=done,
            description_sha256=adapter.hashlib.sha256(b'Qualify one bounded code path.').hexdigest())
        policy['workclass']['source_outcome']=dict(full_issue_contract=True)
        fixture.write(policy_path,policy)
        current.config['owner_intake_policy']=dict(path=str(policy_path),sha256=adapter.file_sha(policy_path))
        fixture.write(current.config_path,current.config)
        current.config_sha=adapter.file_sha(current.config_path)
        custody={'synthetic-root-boundary':True}
        current.owner_custody=custody
        template,native_capability=self.bind_tail_capabilities(current,policy,fixture,project)
        fixture.write(policy_path,policy)
        current.config['owner_intake_policy']=dict(path=str(policy_path),sha256=adapter.file_sha(policy_path))
        fixture.write(current.config_path,current.config)
        current.config_sha=adapter.file_sha(current.config_path)
        current.state['config_sha256']=current.config_sha
        current.save()
        self.enterContext(patch.object(adapter,'PROTECTED_OWNER',protected))
        # Only the root-owned filesystem boundary is synthetic. Source checks,
        # compiler, manifest/admission hashes, publication locks/journal, catalog
        # derivation and native candidate selection all execute their real code.
        self.enterContext(patch.object(adapter,'protected_owner_bytes',side_effect=lambda p:Path(p).read_bytes()))
        self.enterContext(patch.object(adapter,'current_config',return_value=(current.config,current.config_path,custody)))
        states={first.id:'Todo',second.id:'Todo'}
        class Client:
            async def _graphql(self, query, variables):
                selected=next((i for i in (first,second) if i.id==variables['id']),None)
                if selected is None:
                    return dict(issue=dict(id=variables['id'],identifier='UIF-899',project=dict(id='foreign'),
                        state=dict(name='Todo'),inverseRelations=dict(nodes=[])))
                deps=[] if selected==first else [dict(type='blocks',issue=dict(id=first.id,state=dict(name=states[first.id])))]
                return dict(issue=dict(id=selected.id,identifier=selected.identifier,project=dict(id=adapter.PROJECT),
                    title='Source-only synthetic regression',description='Qualify one bounded code path.',delegate=None,
                    labels=dict(nodes=[dict(name='offmenu-source-bau')]),
                    team=dict(id=team,states=dict(nodes=[dict(id=done,name='Done',type='completed')])),
                    assignee=dict(id=matthew),state=dict(name=states[selected.id]),inverseRelations=dict(nodes=deps)))
        client=Client()
        # Actual finite/reusable compiler callsite: missing knowable tails hold
        # before preparation, provider, Pool or any child. Future receipts absent.
        import stokowski_worker as worker
        baseline_state=copy.deepcopy(current.state)
        def refuses_without_effect(badpolicy,component,*,review_unavailable=False,review_override=None):
            from contextlib import ExitStack
            with ExitStack() as check:
                check.enter_context(patch.object(prepare,'owner_intake_policy',return_value=badpolicy))
                check.enter_context(patch.object(prepare,'owner_policy_permit'))
                provider=check.enter_context(patch.object(prepare,'owner_policy_provider_proof'))
                readiness=check.enter_context(patch.object(current,'_qualification_readiness'))
                producer=check.enter_context(patch.object(prepare,'owner_policy_artifacts'))
                clone=check.enter_context(patch.object(task_sources,'clone_current_workspace'))
                pool=check.enter_context(patch.object(Pool,'admit'))
                process=check.enter_context(patch.object(subprocess,'Popen'))
                if review_unavailable:check.enter_context(patch.object(worker,'pinned_record',side_effect=OSError('Synthetic unavailable review')))
                if review_override is not None:check.enter_context(patch.object(worker,'pinned_record',return_value=review_override))
                with self.assertRaises(prepare.DeliveryPreflightHold) as held:
                    asyncio.run(prepare.owner_policy_candidate(current,client,first,current.route))
                self.assertEqual(held.exception.component,component)
                self.assertTrue(held.exception.required_actor);self.assertTrue(held.exception.required_input)
                for effect in (provider,readiness,producer,clone,pool,process):effect.assert_not_called()
                self.assertEqual(current.state,baseline_state)
        bad=copy.deepcopy(policy);bad['contracts'][first.identifier]['scope']=['apps/web/shopping.js']
        refuses_without_effect(bad,'validation')
        # Reusable coding envelope is checked before its qualification model.
        bad=copy.deepcopy(policy);bad['contracts']={};bad['workclass']['allowed_files']=['apps/web/shopping.js']
        refuses_without_effect(bad,'validation')
        refuses_without_effect(policy,'review',review_unavailable=True)
        for change in ({'reviewer_owner':current.config['owner']},{'source_head':'c'*40},
                       {'validation_receipt_name':'unproduced-receipt.json'}):
            with self.subTest(review_change=change):
                refuses_without_effect(policy,'review',review_override=dict(template,**change))
        bad=copy.deepcopy(policy);bad.pop('delivery_tail')
        refuses_without_effect(bad,'publication')
        for change in ({'version':True},{'owner':'foreign'}, {'controller_runtime':'/unqualified'},
            {'source_head':'c'*40},{'review_template_sha256':'c'*64},{'python_sha256':'c'*64},
            {'project_ids':[]},{'project_ids':[{}]},
            {'profiles':{'delivery-unit-focused':{'allowed_paths':['apps/*']}}},
            {'profiles':{'delivery-unit-focused':{'allowed_paths':['tests/delivery/unrelated.py']}}}):
            bad=copy.deepcopy(policy);bad['delivery_tail'].update(change)
            with self.subTest(view_change=change):refuses_without_effect(bad,'publication')
        supported=prepare.owner_policy_delivery_preflight(current,policy,first.identifier,policy['contracts'][first.identifier])
        self.assertEqual((supported['status'],supported['profile']),('supported','delivery-unit-focused'))
        self.assertFalse(set(supported)&{'outputs','lease','job','review_verdict','effect','operation_id'})
        # Metadata provider boundary only; production calls the existing pinned
        # symphony_launch.provider_proof, never a manually refreshed file.
        self.enterContext(patch.object(prepare,'owner_policy_provider_proof',side_effect=lambda *args:
            dict(route='codex-chatgpt',available=True,checked_at=time.time(),requested_model=adapter.MODEL,session_ceiling=8)))
        selected=lambda issues:asyncio.run(current.candidates(client,issues))
        callbacks=[]
        original_refill=prepare.owner_policy_refill
        async def observed_refill(owner, client):
            self.assertTrue(owner._native_harness_refill_allowed(native.issue.identifier))
            callbacks.append(True)
            await original_refill(owner,client)
        self.enterContext(patch.object(prepare,'owner_policy_refill',new=observed_refill))
        consume=lambda:asyncio.run(current.continue_native_harness(native.factory,linear_client=client))
        self.assertEqual(selected([first]),[])
        self.assertEqual(len(current.catalog_record()['entries']),seed_count)
        self.assertFalse(current._native_harness_refill_allowed(native.issue.identifier))
        consume()
        self.assertEqual(len(current.catalog_record()['entries']),seed_count+1,
            (callbacks,current.state['tasks'][first.identifier]))
        self.assertFalse(current._native_harness_refill_allowed(native.issue.identifier))
        self.assertEqual(selected([second]),[])
        self.assertEqual(len(current.catalog_record()['entries']),seed_count+1)
        # Native terminal reconciliation remains an independent authority. A
        # tracker Done alone is insufficient; no fixture launches a child.
        states[first.id]='Done'
        accepted[0]=next_head  # Only a verified publisher readback advances acceptance.
        reconciled=set()
        self.enterContext(patch.object(current,'_reconciled_unit',side_effect=lambda issue:issue in reconciled))
        self.assertEqual(selected([second]),[])
        consume()
        self.assertEqual(len(current.catalog_record()['entries']),seed_count+1)
        reconciled.add(first.identifier)
        def clone(source,path,head,branch):
            path.mkdir(parents=True,mode=0o700)
        self.enterContext(patch.object(adapter,'clone_current_workspace',new=clone,create=True))
        launches=[]
        def qualification(record, delegated, authority):
            spec=current._private_pin(authority['qualification']);workspace=Path(spec['workspace'])
            directory=adapter.qualification_directory(workspace);directory.mkdir(parents=True)
            record['qualification_intent']=dict(spec=authority['qualification'],directory=str(directory))
            binding=dict(branch=spec['branch'],head=spec['head'],owner=current.config['owner'],
                write_roots=[spec['output']],resources=spec['resources'],task_sha256=digest(spec))
            lease='qualification-'+digest(dict(runtime=str(current.runtime),reference=record['reference']))[:48]
            pool=Pool(fixture.policy['symphony']['pool_path'],fixture.policy)
            pool.admit(lease,binding,json.loads(proof_path.read_bytes()),host)
            fixture.write(directory/'intent.json',dict(lease=lease,binding=binding))
            proposal=dict(schema='offmenu-owner-policy-plan/1',issue_id=second.id,source_head=spec['head'],
                rights='source-only-synthetic',scope=contract(second,[])['scope'],input_paths=[],
                purpose='Synthetic delegated regression',behavior='Preserve approved synthetic behavior',
                check='test_stokowski_owner_policy_intake.OwnerPolicyIntakeTests.test_two_contracts_native_boundary_and_refusals')
            output=dict(schema='offmenu-qualification-proposal/1',proposal=json.dumps(proposal),missing_inputs=[])
            fixture.write(workspace/spec['output'],output)
            fixture.write(directory/'result.json',dict(lease=lease,origin='native-qualification',status='succeeded',
                child_tree_gone=True,exit_code=0,turn_completed=True,requested_model=adapter.MODEL,requested_effort='medium',provider_route='codex-chatgpt',
                authority='proposal-only',proposal=output,output_sha256=adapter.file_sha(workspace/spec['output'])))
            pool.finish(lease,True,'succeeded');current.save();launches.append(lease)
            raise AdmissionError('synthetic_native_qualification_completed')
        # Native model execution is the explicit fixture seam. The original
        # Pool lease/binding/receipt/output verifier and promotion are real.
        self.enterContext(patch.object(current,'_qualification_boundary',side_effect=qualification))
        consume()
        entries=current.catalog_record()['entries']
        self.assertEqual([e['issue'] for e in entries][seed_count:],[first.identifier,second.identifier],current.state)
        # A newly catalogued but unstarted unit must recheck capability before
        # context can refresh provider metadata or dispatch coding.
        bad=copy.deepcopy(policy);bad.pop('delivery_tail')
        original_context=current.context
        def coding_context(identifier,*args,**kwargs):
            if identifier==second.identifier and not kwargs:
                raise AssertionError('unsupported tail reached coding/provider context')
            return original_context(identifier,*args,**kwargs)
        with patch.object(prepare,'owner_intake_policy',return_value=bad), \
             patch.object(current,'context',side_effect=coding_context), \
             patch.object(prepare,'owner_policy_provider_proof') as provider, \
             patch.object(Pool,'admit') as pool:
            self.assertEqual(selected([second]),[])
            self.assertIn('delivery_preflight_publication',current.state['tasks'][second.identifier]['defer'])
            provider.assert_not_called();pool.assert_not_called()
        self.assertEqual(selected([second]),[second])
        runtime=Path(entries[-1]['runtime'])
        self.assertEqual(adapter.load_manifest(runtime/'manifest.json',expected_branch=None)['tasks'][second.identifier]['allowed_paths'],
                         contract(second,[])['scope'])
        self.assertEqual(len(launches),1)
        first_manifest=adapter.load_manifest(Path(entries[-2]['runtime'])/'manifest.json',expected_branch=None)
        second_manifest=adapter.load_manifest(runtime/'manifest.json',expected_branch=None)
        self.assertEqual(first_manifest['base_revision'],seed_head)
        self.assertEqual(second_manifest['base_revision'],next_head)
        self.assertNotEqual(second_manifest['base_revision'],unreviewed_tip)
        self.assertEqual(current.config['source_head'],'a'*40)
        self.assertEqual(accepted_calls,[seed_head,seed_head,next_head,next_head])
        issued=prepare.owner_policy_contract(current.config,policy,second.identifier)
        self.assertEqual(issued['source_outcome'],policy['contracts'][first.identifier]['source_outcome'])
        # Closure of historical parent obligations is never granted by metadata.
        bad=copy.deepcopy(policy);bad['contracts']['UIF-102']=bad['contracts'].pop(first.identifier)
        with patch.object(adapter,'protected_owner_bytes',return_value=prepare._publication_bytes(bad)):
            cfg=dict(current.config,owner_intake_policy=dict(path=str(policy_path),
                sha256=adapter.hashlib.sha256(prepare._publication_bytes(bad)).hexdigest()))
            with self.assertRaisesRegex(AdmissionError,'owner_policy_binding'):
                prepare.owner_intake_policy(cfg)
        targets=prepare.owner_policy_validation_targets(current.config,second.identifier,
            candidate_root=Path(sources[second.identifier]['checkout']))
        self.assertEqual(targets,contract(second,[])['validation_targets'])
        self.assertEqual(adapter.file_sha(current.config_path),current.config_sha)
        self.assertEqual(adapter.file_sha(policy_path),current.config['owner_intake_policy']['sha256'])
        self.assertEqual(current.state.get('successor_request'),None)
        before=current.catalog.read_bytes()
        with self.assertRaises(AdmissionError):
            asyncio.run(prepare.owner_policy_candidate(current,client,first,current.route))
        foreign=Issue(id='00000000-0000-4000-8000-000000000899',identifier='UIF-899',title='Unapproved',state='Todo')
        selected([foreign]);consume()
        self.assertIn('tracker_binding',current.state['tasks'][foreign.identifier]['defer'])
        changed=copy.deepcopy(entries);changed[-1]['admission_sha256']='0'*64
        with self.assertRaises(AdmissionError):
            current.catalog_transition(before,prepare._publication_bytes(dict(version=1,entries=changed)))
        self.assertEqual(current.catalog.read_bytes(),before)
        with patch.object(prepare.time,'time',return_value=policy['expires_at']+1):
            # Expiry closes new compilation, never rewrites admitted history.
            self.assertEqual(current.catalog_bytes(),before)
            with self.assertRaisesRegex(AdmissionError,'owner_policy_binding'):
                asyncio.run(prepare.owner_policy_candidate(current,client,foreign,current.route))


    def test_qualification_outputs_parallel_pool_limit_and_retained_legacy(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            capacity=json.loads((prepare.SOURCE/'tools/delivery/capacity-policy.json').read_bytes())
            self.assertEqual(capacity['symphony']['max_concurrent_agents'],64)
            self.assertEqual(capacity['symphony']['provider_session_ceiling'],64)
            # This retained-legacy reservation regression explicitly selects
            # its original accounting, independently of current observed mode.
            capacity.pop('resource_accounting',None)
            capacity['symphony'].update(cpu_budget_millis=8000,io_slots=8)
            resources=capacity['symphony']['default_resources']
            config=dict(owner='synthetic-owner',runtime_root=str(root/'runtime'),source_head='1'*40,
                owner_intake_policy={'sha256':'a'*64})
            policy=dict(workclass=dict(allowed_files=sorted(prepare.OWNER_CODE_FILES),
                resources=resources,acceptance=prepare.OWNER_CODE_ACCEPTANCE))
            source=dict(branch='bugfix/qualification-source',head='2'*40)
            def selection(number):
                return dict(identifier='UIF-'+str(number),issue_id='00000000-0000-4000-8000-'+str(number).zfill(12),
                    project_id=adapter.PROJECT,dependencies=[])
            def binding(spec):
                return dict(branch=spec['branch'],head=spec['head'],owner=config['owner'],
                    write_roots=[spec['output']],resources=spec['resources'],task_sha256=digest(spec))
            # Only source selection/provider/host observations are synthetic;
            # output production, both guards and the existing SQLite Pool run.
            provider=dict(route='codex-chatgpt',available=True,checked_at=time.time(),session_ceiling=64)
            host=dict(cpu_millis=capacity['host']['cpu_reserve']*1000+capacity['symphony']['cpu_budget_millis'],
                available_memory_bytes=capacity['host']['memory_reserve_bytes']+capacity['symphony']['memory_budget_bytes'],
                available_disk_bytes=capacity['host']['disk_reserve_bytes']+resources['output_bytes']*8+1)
            pool=Pool(root/'isolated-pool',capacity)
            with patch.object(prepare,'owner_policy_task_source',return_value=source):
                specs=[prepare.owner_qualification_spec(config,policy,selection(n))[0] for n in range(801,810)]
                self.assertEqual(specs[0]['output'],'qualification-output-UIF-801.json')
                self.assertNotEqual(specs[0]['output'],specs[1]['output'])
                pool.admit('qualifier-801',binding(specs[0]),provider,host)
                pool.admit('qualifier-802',binding(specs[1]),provider,host)
                same_issue=prepare.owner_qualification_spec(dict(config,owner_intake_policy={'sha256':'b'*64}),policy,selection(801))[0]
                self.assertNotEqual(same_issue['workspace'],specs[0]['workspace'])
                self.assertEqual(same_issue['output'],specs[0]['output'])
                with self.assertRaisesRegex(AdmissionError,'ownership_conflict'):
                    pool.admit('same-issue-other-workspace',binding(same_issue),provider,host)
                for number,spec in zip(range(803,809),specs[2:8]):
                    pool.admit('qualifier-'+str(number),binding(spec),provider,host)
                with self.assertRaisesRegex(AdmissionError,'capacity_cpu_millis'):
                    pool.admit('qualifier-809',binding(specs[8]),provider,host)
                # A retained old spec selects exactly its old output/hash. No
                # lease, intent, spec or proposal is migrated to the new name.
                legacy_new,legacy_authority=prepare.owner_qualification_spec(config,policy,selection(820))
                legacy=dict(legacy_new,output='qualification-output.json')
                path=Path(legacy_authority['qualification']['path']);path.parent.mkdir(parents=True)
                old_bytes=prepare._publication_bytes(legacy);path.write_bytes(old_bytes)
                legacy_spec,legacy_authority=prepare.owner_qualification_spec(config,policy,selection(820))
                self.assertEqual(legacy_spec,legacy)
                self.assertEqual(legacy_authority['qualification']['sha256'],adapter.hashlib.sha256(old_bytes).hexdigest())
                self.assertEqual(path.read_bytes(),old_bytes)
                self.assertEqual(digest(binding(legacy_spec)),digest(binding(legacy)))
                modern,modern_authority=prepare.owner_qualification_spec(config,policy,selection(821))
                launch='tools/delivery/symphony_launch.py'
                current=SimpleNamespace(config={'source_sha256':{launch:adapter.file_sha(prepare.SOURCE/launch)}},
                    private=lambda value:Path(value),_private_pin=lambda ref:active_spec,
                    state={'intake':{}},_intake_authority=lambda reference:({'resources':resources},active_authority))
                # Retained owner intent must hold before any Popen. The child
                # similarly stops at missing owner intent after its name guard.
                for active_spec,active_authority in ((modern,modern_authority),(legacy_spec,legacy_authority)):
                    workspace=Path(active_spec['workspace']);adapter.qualification_directory(workspace).mkdir(parents=True)
                    with patch.object(adapter.subprocess,'Popen',side_effect=AssertionError('No provider launch')):
                        with self.assertRaisesRegex(AdmissionError,'qualification_proposal_requires_owner_handoff'):
                            adapter.CurrentWork._qualification_boundary(current,{'qualification_intent':True},
                                {'resources':resources},active_authority)
                    def observed_git(where,*args):
                        if args==('rev-parse','HEAD'):return active_spec['head']
                        if args==('branch','--show-current'):return active_spec['branch']
                        raise AssertionError('Unexpected Git operation')
                    with patch.object(adapter,'CurrentWork',return_value=current),patch('stokowski_worker.git',side_effect=observed_git):
                        with self.assertRaisesRegex(AdmissionError,'qualification_owner_intent'):
                            adapter.qualification_child(root,'synthetic-reference')
                active_spec=dict(modern,output='qualification-output-UIF-999.json');active_authority=modern_authority
                with self.assertRaisesRegex(AdmissionError,'intake_qualification_spec'):
                    adapter.CurrentWork._qualification_boundary(current,{}, {'resources':resources},active_authority)
                with patch.object(adapter,'CurrentWork',return_value=current),patch('stokowski_worker.git',side_effect=observed_git):
                    with self.assertRaisesRegex(AdmissionError,'qualification_spec_or_cancellation'):
                        adapter.qualification_child(root,'synthetic-reference')


if __name__ == '__main__':
    unittest.main()
