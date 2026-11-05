"""Only disposable, unprivileged Python fixtures; no sudo/installed publisher."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

import native_publisher_invocation as module


ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('invocation_test_runner', ROOT/'tools/delivery/windmill_runner.py')
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


def fixture():
    source = dict(repository='maldous/offmenu', branch='feature/synthetic', base='a'*40,
                  head='b'*40, tree='c'*40, target='develop', policy_sha256='d'*64)
    binding = dict(version=1,kind='native-integration-binding-v1',pr_number=None,
                   repository=source['repository'], owner='fixture-owner',
                   issue_id='12345678-1234-1234-1234-123456789abc', project_id='ffb6c7d9-4eff-46eb-a805-99f0cc2edfa0',
                   unit_sha256='e'*64,packet_sha256='f'*64,full_issue_acceptance_sha256=None,head_branch=source['branch'],
                   policy_sha256='d'*64,capacity_policy_sha256='c'*64,validation_operation_key='4'*64,
                   outputs={'src/synthetic.py':'5'*64},publication={'plan_sha256':'6'*64,'qualification_sha256':'7'*64},
                   **{k: source[k] for k in ('base', 'head', 'tree')})
    native = dict(issue_id=binding['issue_id'], project_id=binding['project_id'], owner=binding['owner'],
                  unit_sha256='e'*64, packet_sha256='f'*64, source=source)
    config = dict(version=1,kind='native-publisher-unit-config-v1',appId=12,installationId=34,repositoryId=1416253963,
                  publisherUid=984,publisherGid=976,logicalOwner=binding['owner'],sourceHead='8'*40,
                  codePins=platform_fixture()['codePins'],pythonSha256='2'*64,
                  binding=binding,snapshot={'native_runtime': native},plan={},workspace='/synthetic/candidate',
                  native_policy=platform_fixture()['native_policy'],integration_admission={})
    inner = dict(version=1, mode='step', operation_id=module.fingerprint(binding),
                 issue_id=native['issue_id'], project_id=native['project_id'], owner=native['owner'],
                 unit_sha256=native['unit_sha256'], packet_sha256=native['packet_sha256'],
                 source_sha256=module.fingerprint(source))
    envelope = dict(version=1, mode='invoke', invocation_id=str(uuid4()), request=inner)
    return config, envelope


def platform_fixture():
    """Direct synthetic platform facts: no unit exists or is retagged here."""
    pins={p:'2'*64 for p in ('tools/delivery/github-app-publisher.mjs','tools/delivery/github-app-adapter.mjs',
        'tools/delivery/integration-gateway.mjs','src/offmenu/delivery/integration.py',
        'src/offmenu/delivery/engine.py','src/offmenu/__init__.py','src/offmenu/delivery/__init__.py')}
    policy=dict(version=1,kind='native-source-publication-policy-v1',owner='fixture-owner',
        project_ids=['ffb6c7d9-4eff-46eb-a805-99f0cc2edfa0'],
        controller_runtime='/home/user/src/offmenu/.delivery/stokowski/synthetic',source_head='8'*40,
        source_sha256={'tools/delivery/native_publisher_invocation.py':'1'*64},owner_python_sha256='9'*64,
        profiles={'enrichment-resilience-focused':{'allowed_paths':['tools/delivery/synthetic.py']}},
        automatic_integration_enabled=True)
    return dict(version=1,kind='native-publisher-platform-config-v1',appId=12,installationId=34,
        repositoryId=1416253963,publisherUid=984,publisherGid=976,logicalOwner='fixture-owner',
        sourceHead='8'*40,codePins=pins,pythonSha256='2'*64,native_policy=policy)


def javascript_fixture():
    """Sealed synthetic policy plus original native admission, no host effects."""
    c,_=fixture();b=c['binding'];b.update(validation_operation_key='4'*64,
        outputs={'apps/web/src/focused.js':'5'*64},policy_sha256='6'*64,capacity_policy_sha256='7'*64)
    c['sourceHead']='8'*40
    js=dict(issue_id=b['issue_id'],project_id=b['project_id'],
        source=dict(repository='maldous/offmenu',head=b['base'],tree='9'*40,branch='bugfix/original-source'),
        scope=['apps/web/src/focused.js'],input_paths=['tests/web/focused.test.mjs'],
        test_paths=['tests/web/focused.test.mjs'],output_paths=['apps/web/src/focused.js'],tap_tests=1)
    policy=dict(version=1,kind='native-source-publication-policy-v1',owner=c['logicalOwner'],
        project_ids=[b['project_id']],controller_runtime='/home/user/src/offmenu/.delivery/stokowski/synthetic',
        source_head=c['sourceHead'],source_sha256={'tools/delivery/native_publisher_invocation.py':'a'*64},
        owner_python_sha256='b'*64,profiles={'delivery-javascript-focused':{'allowed_paths':js['output_paths']}},
        automatic_integration_enabled=True,javascript_validation=dict(version=1,contracts={'UIF-142':js}))
    c['native_policy']=policy;b['policy_sha256']=module.fingerprint(policy)
    native=dict(path='/private/original-native.json',sha256='a'*64)
    receipt=dict(path='/private/original-validation.json',sha256='b'*64)
    review=dict(head=b['head'],base=b['base'],outputs=b['outputs'],independent=True,verdict='accept',findings=[],
        evidence_id='original-independent-review',reviewer='independent-reviewer',author=b['owner'],
        evidence_source=dict(path='/private/original-review.json',sha256='c'*64),model='unknown',provider='unknown',
        requested_model='fixture',requested_provider='fixture',resolution_status='unknown',resolved_model=None)
    review['evidence_sha256']=module.fingerprint(review)
    c['snapshot'].update(publisher_owner=b['owner'],source_tree=b['tree'],source_clean=True,
        policy_sha256=b['policy_sha256'],capacity_policy_sha256=b['capacity_policy_sha256'],publication_triggers_actions=False,
        unresolved_findings=[],review=review,native_receipt_source=native,validation_receipt_source=receipt,
        validation=dict(operation_key=b['validation_operation_key'],status='succeeded',head=b['head'],base=b['base'],
            outputs=b['outputs'],capacity_policy_sha256=b['capacity_policy_sha256'],child_tree_gone=True,reconcile_required=False))
    c['integration_admission']=dict(version=1,kind='native-source-reviewed-integration-v1',
        binding_sha256=module.fingerprint(b),unit_sha256=c['snapshot']['native_runtime']['unit_sha256'],
        review_sha256=review['evidence_source']['sha256'],permission_sha256=module.fingerprint(policy),automatic_integration_enabled=True,
        native_origin=dict(version=1,kind='native-v1',profile='delivery-javascript-focused',
            source_sha256=module.fingerprint(c['snapshot']['native_runtime']['source']),
            packet_sha256=c['snapshot']['native_runtime']['packet_sha256'],validation_operation_key=b['validation_operation_key'],
            outputs=b['outputs'],native_receipt=native,validation_receipt=receipt,javascript_profile=copy.deepcopy(js)))
    return c


def web_role_fixture():
    c=javascript_fixture();p=c['native_policy'];v=c['integration_admission']['native_origin']['javascript_profile']
    del p['javascript_validation']
    p['source_sha256']['tools/delivery/stokowski_worker.py']='a'*64
    role=dict(project_id=v['project_id'],team_id='53f584e7-70a1-4b1e-b982-b815210e47d4',
        allowed_files=sorted(v['scope']+v['input_paths']),test_paths=v['test_paths'],tap_tests=v['tap_tests'],
        resources=dict(cpu_millis=1000,memory_bytes=1610612736,io_slots=1,output_bytes=16777216),
        timeout_seconds=300,acceptance=['Independent exact-source validation and review'],rights='source-only-synthetic',
        producer=dict(kind='agent',source_path='tools/delivery/stokowski_worker.py',source_sha256='a'*64))
    p['web_intake']=dict(version=1,roles={'web-source':role})
    p['profiles']['delivery-javascript-focused']['allowed_paths']=role['allowed_files']
    p['project_source']=dict(repository='maldous/offmenu',branch='develop',origin='git@github.com:maldous/offmenu.git',
        source_repository='/home/user/src/offmenu',seed=dict(head=v['source']['head'],tree=v['source']['tree']),
        accepted_facts_path='/var/lib/offmenu-publisher/accepted-sources/latest.json')
    origin=c['integration_admission']['native_origin']
    native=dict(path='/home/user/src/offmenu/.delivery/stokowski/synthetic-native/attempts/UIF-142/receipt.json',sha256='b'*64)
    origin['native_receipt']=native;c['snapshot']['native_receipt_source']=native
    origin['web_intake']=dict(version=1,role='web-source',role_sha256=module.fingerprint(role),qualification_sha256='c'*64,
        source_ref=dict(path='/home/user/src/offmenu/.delivery/stokowski/project-sources/synthetic/acquisition.json',sha256='d'*64),
        admission=dict(path='/home/user/src/offmenu/.delivery/stokowski/synthetic-native/current-admission.json',sha256='e'*64))
    c['snapshot']['web_intake_qualification_sources']={k:dict(
        path='/home/user/src/offmenu/.delivery/stokowski/synthetic-qualification/'+k+'.json',sha256='f'*64)
        for k in ('spec','authority','intent','result','output')}
    c['binding']['policy_sha256']=module.fingerprint(p);c['snapshot']['policy_sha256']=module.fingerprint(p)
    c['integration_admission']['binding_sha256']=module.fingerprint(c['binding'])
    c['integration_admission']['permission_sha256']=module.fingerprint(p)
    return c


def origin_web_role_fixture(root):
    """Actual Python projection, synthetic already-qualified owner/Root view."""
    from types import SimpleNamespace
    import stokowski_adapter as adapter
    import stokowski_prepare as prepare
    c=web_role_fixture();p=c['native_policy'];role=p['web_intake']['roles']['web-source']
    runtime=root/'owner';runtime.mkdir();protected=root/'protected';protected.mkdir()
    def record(path,value):
        path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(module.wire(value,262144))
        return dict(path=str(path),sha256=module.sha(path.read_bytes()))
    def private(path):
        value=Path(path)
        if value!=value.resolve() or not value.is_relative_to(runtime):raise ValueError('private fixture path')
        return value
    old=dict(schema='offmenu-owner-policy-intake/1',owner=p['owner'],coordinator_runtime=p['controller_runtime'],source_head='7'*40,
        web_intake=p['web_intake'],project_source=p['project_source'],
        workclass=dict(resources=role['resources'],timeout_seconds=role['timeout_seconds'],project_ids=p['project_ids']),
        provider_requirements=dict(route='codex-chatgpt',requested_model='synthetic-model',requested_effort='medium'))
    old_ref=record(protected/'old-policy.json',old)
    current=copy.deepcopy(old);current['source_head']=p['source_head'];current_ref=record(protected/'current-policy.json',current)
    refs={k:record(runtime/(k+'.json'),{'synthetic':k}) for k in ('spec','authority','intent','result','output')}
    refs['origin_policy']=old_ref
    proof=c['integration_admission']['native_origin']['web_intake']
    inputs={r['path']:r['sha256'] for r in [*refs.values(),current_ref,proof['source_ref']]}
    proof['admission']=record(runtime/'current-admission.json',dict(inputs=inputs))
    native=dict(path=str(runtime/'attempts/UIF-142/receipt.json'),sha256='b'*64)
    c['integration_admission']['native_origin']['native_receipt']=native;c['snapshot']['native_receipt_source']=native
    details=dict(qualification_refs=refs,admission=proof['admission'])
    actor=SimpleNamespace(config={'owner_intake_policy':current_ref},private=private)
    with patch.object(adapter,'protected_owner_bytes',side_effect=lambda p:Path(p).read_bytes()), \
         patch.object(prepare,'owner_policy_web_origin_ref',return_value=old_ref):
        sources,origin=module.prepare_web_qualification_sources(actor,'UIF-142',details)
    proof['qualification_origin']=origin;c['snapshot']['web_intake_qualification_sources']=sources
    c['binding']['policy_sha256']=module.fingerprint(p);c['snapshot']['policy_sha256']=module.fingerprint(p)
    c['integration_admission']['permission_sha256']=module.fingerprint(p)
    c['integration_admission']['binding_sha256']=module.fingerprint(c['binding'])
    return c


def semantic_descriptor_fixture():
    return dict(version=1,kind='optional-ingredient-metadata-v1',
        contract=dict(path='/sealed/semantic/contract.json',sha256='51e8daac153d91fa21eefc4d7b38158ea645af64a3307fc427a413d099b7830b'),
        review=dict(path='/sealed/semantic/review.json',sha256='7c09fe56b11011c761f376f9d264f0cca0bdf31c2cc1db2c9cf392720a8e8da2'),
        input_binding=dict(path='/sealed/semantic/input-binding.json',sha256='6376b3f7912d50672f6155f884fc6969d5a53fe25305bc5c4f7061a8429f7504'))


def semantic_role_fixture():
    c=web_role_fixture();p=c['native_policy'];role=p['web_intake']['roles']['web-source']
    tests=['tests/web/collection.test.mjs','tests/web/core.test.mjs']
    scope=['apps/web/src/model.js','apps/web/src/recipe-review.js',*tests]
    inputs=['apps/web/server/state.mjs','apps/web/src/record-policy.js']
    role.update(contract_impact=semantic_descriptor_fixture(),allowed_files=sorted(scope+inputs),test_paths=tests,tap_tests=23)
    p['source_sha256'].update({'tools/delivery/'+name+'.py':'a'*64 for name in ('stokowski_web_intake','contract_impact',
        'native_harness_adoption','native_harness_contract','protected_owner_install','protected_publisher_install')})
    p['profiles']['delivery-javascript-focused']['allowed_paths']=role['allowed_files']
    origin=c['integration_admission']['native_origin'];origin['web_intake']['role_sha256']=module.fingerprint(role)
    origin['javascript_profile'].update(scope=scope,input_paths=inputs,test_paths=tests,output_paths=scope,tap_tests=23)
    outputs={name:'5'*64 for name in scope};c['binding']['outputs']=outputs;origin['outputs']=outputs
    c['snapshot']['validation']['outputs']=outputs;c['snapshot']['review']['outputs']=outputs
    c['snapshot']['review']['evidence_sha256']=module.fingerprint({k:v for k,v in c['snapshot']['review'].items() if k!='evidence_sha256'})
    c['binding']['policy_sha256']=module.fingerprint(p);c['snapshot']['policy_sha256']=module.fingerprint(p)
    c['integration_admission']['permission_sha256']=module.fingerprint(p)
    c['integration_admission']['binding_sha256']=module.fingerprint(c['binding'])
    return c


def response(inner):
    return dict(version=1, kind='native-publisher-response-v1', phase='integration', status='ready',
                request_sha256=module.fingerprint(inner),
                **{key: inner[key] for key in module.INNER - {'version', 'mode'}})


def terminal(inner):
    result = response(inner)
    return dict(outcome='succeeded', child_started=True, child_pid=123, child_starttime=1,
                subreaper_verified=True, direct_child_reaped=True, waitpid_echild=True,
                child_tree_gone=True, response=result, response_sha256=module.fingerprint(result))


class SyntheticHost:
    """In-process test fixture only, never selected through a request or CLI."""
    uid = os.getuid()
    runner = runner
    timeout = .25

    def __init__(self, root, scenario='normal'):
        self.root = Path(root).resolve()
        self.cwd = self.root
        self.config, _ = fixture()
        self.directory = self.root/'prepared-original-transaction'
        self.scenario = scenario
        body = '''import os,sys,json,time
from pathlib import Path
q=json.load(sys.stdin)
root=Path(ROOT)
(root/'computation-count').open('a').write('once\\n')
if SCENARIO in ('escape','doublefork','cancel'):
    child=os.fork()
    if child==0:
        os.setsid()
        if SCENARIO=='doublefork':
            descendant=os.fork()
            if descendant!=0: os._exit(0)
        (root/'descendant-pid').write_text(str(os.getpid()))
        time.sleep(30)
    (root/'direct-ready').write_text(str(os.getpid()))
    time.sleep(30)
if SCENARIO=='flood':
    sys.stdout.write('x'*20000);sys.stdout.flush();time.sleep(30)
if SCENARIO=='bad':
    print('private invalid output');sys.exit(0)
if SCENARIO=='nonzero':
    sys.stderr.write('private stderr');sys.exit(2)
r={k:v for k,v in q.items() if k not in ('mode','version')}
r.update(version=1,kind='native-publisher-response-v1',phase='integration',status='ready',request_sha256=HASH)
print(json.dumps(r))
'''
        self._body = body.replace('ROOT', repr(str(self.root))).replace('SCENARIO', repr(scenario))

    def prepare(self):
        self.directory.mkdir(mode=0o700)
        (self.directory/'binding.json').write_text('original binding\n')
        (self.directory/'binding.json').chmod(0o600)

    def admit(self, inner):
        phase = module.association(self.config, inner)
        module.require(self.directory.is_dir(), 'prepared_transaction_missing')
        self.command = [sys.executable, '-I', '-B', '-c', self._body.replace('HASH', repr(module.fingerprint(inner)))]
        return self.directory, phase, '1'*64


def isolated(raw, root, scenario):
    host = SyntheticHost(root, 'escape' if scenario == 'falsecleanup' else scenario)
    if scenario == 'crash':
        with patch.object(module, '_supervise', side_effect=lambda *_: os._exit(99)):
            module._invoke(raw, host)
    if scenario == 'falsecleanup':
        original = runner.cleanup
        def false_cleanup(proc):
            proc.kill(); proc.wait()
            return True
        try:
            runner.cleanup = false_cleanup
            result = module._invoke(raw, host)
        finally:
            runner.cleanup = original
            # Fixture-only cleanup after recording the real failed proof; do
            # not upgrade that receipt using this later observation.
            from types import SimpleNamespace
            pid = int((host.root/'direct-ready').read_text())
            original(SimpleNamespace(pid=pid, poll=lambda: 0))
    else:
        result = module._invoke(raw, host)
    print(json.dumps(result), flush=True)


class InvocationTests(unittest.TestCase):
    def test_fresh_prepare_cannot_bypass_same_unit_historical_or_current_graph(self):
        _,outer=fixture();unit=outer['request']
        binding={k:unit[k] for k in ('issue_id','project_id','owner','packet_sha256','operation_id','unit_sha256')}
        binding['phase']='integration'
        for record,reason in [({'version':1,'binding':binding},'historical-operation'),
                              ({'version':2,'binding':binding},'historical-operation'),
                              ({'version':1,'kind':'native-publisher-invocation-state-v1','binding':binding},'original-operation')]:
            state={'native_harness_publisher_invocations':{binding['operation_id']:record}}
            original=copy.deepcopy(state)
            with self.subTest(record=record),self.assertRaisesRegex(module.InvocationHold,reason):
                module.require_fresh_unit_invocation(state,unit)
            self.assertEqual(state,original)
        other={'version':2,'binding':dict(binding,unit_sha256='0'*64,packet_sha256='1'*64)}
        module.require_fresh_unit_invocation({'native_harness_publisher_invocations':{'other':other}},unit)
        module.require_fresh_unit_invocation({},unit)

    def test_direct_platform_has_no_unit_and_cannot_authorize_unit_association(self):
        platform=platform_fixture();before=copy.deepcopy(platform)
        self.assertEqual(module.publisher_config_purpose(platform),'native-publisher-platform-config-v1')
        view=module.native_publication_capabilities(platform)
        self.assertEqual(view['owner'],platform['logicalOwner']);self.assertNotIn('binding',platform)
        self.assertNotIn('appId',view);self.assertEqual(platform,before)
        _,request=fixture()
        with self.assertRaises(module.InvocationHold):module.association(platform,request['request'])
        for key,value in [('binding',{}),('nativeContinuation',{}),('workspace','/invented')]:
            with self.subTest(key=key),self.assertRaises(module.InvocationHold):
                module.publisher_config_purpose(dict(platform,**{key:value}))
        # No legacy binding lookup. This synthetic test only proves fixed
        # admission routing; derived_config authority remains separately tested.
        with patch.object(module,'_directory'),patch.object(module,'_read',return_value=b'{}') as read,\
             patch.object(module,'derived_config',side_effect=module.InvocationHold('fixture-not-qualified')):
            with self.assertRaisesRegex(module.InvocationHold,'fixture-not-qualified'):
                module.selected_config(platform,request['request'])
            self.assertEqual(read.call_args.args[0].name,'native-config.json')

    def test_one_canonical_binding_rejects_history_and_rebound_unit(self):
        config,envelope=fixture();binding=config['binding']
        self.assertEqual(module.native_integration_binding(binding),binding)
        missing=copy.deepcopy(binding);missing.pop('full_issue_acceptance_sha256')
        with self.assertRaises(module.InvocationHold):module.native_integration_binding(missing)
        self.assertEqual(module.association(config,envelope['request']),'integration')
        release=copy.deepcopy(config)
        release['binding']={'version':1,'kind':'release-promotion-v1'}
        with self.assertRaises(module.InvocationHold):module.publisher_config_purpose(release)
        with self.assertRaises(module.InvocationHold):module.association(release,envelope['request'])
        for change in ({'version':2},{'version':True},{'kind':'historical-binding'},
                       {'pr_number':True},{'pr_number':0},{'source_projection':{}},{'project_id':None},
                       {'full_issue_acceptance_sha256':True}):
            with self.subTest(change=change),self.assertRaises(module.InvocationHold):
                module.native_integration_binding(dict(binding,**change))
        self.assertEqual(module.native_integration_binding(dict(binding,pr_number=145))['pr_number'],145)
        self.assertEqual(module.require_binding_pr(dict(binding,pr_number=145),145),145)
        with self.assertRaisesRegex(module.InvocationHold,'journal_pr'):
            module.require_binding_pr(dict(binding,pr_number=145),146)
        for key in ('unit_sha256','packet_sha256','project_id'):
            wrong=copy.deepcopy(config);wrong['binding'][key]='0'*64
            request=dict(envelope['request'],operation_id=module.fingerprint(wrong['binding']))
            with self.subTest(key=key),self.assertRaises(module.InvocationHold):module.association(wrong,request)
        for version in (2,True):
            with self.subTest(version=version),self.assertRaises(module.InvocationHold):
                module.association(dict(config,version=version),envelope['request'])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='publisher-invocation-')
        self.addCleanup(self.temp.cleanup)
        self.host = SyntheticHost(self.temp.name)
        self.host.prepare()
        self.config, self.envelope = fixture()

    def test_role_publication_bounds_original_admission_and_reusable_capabilities(self):
        c=web_role_fixture();before=copy.deepcopy(c)
        self.assertEqual(module.javascript_publication(c),c['integration_admission']['native_origin']['javascript_profile'])
        self.assertEqual(module.native_publication_capabilities(c)['web_intake'],c['native_policy']['web_intake'])
        self.assertEqual(c,before)
        # Another genuinely admitted unit can use the same sealed role table;
        # these synthetic facts exercise readers, not live admission or effects.
        second=copy.deepcopy(c);new_id='00000000-0000-4000-8000-000000000143'
        second['binding']['issue_id']=new_id;second['snapshot']['native_runtime']['issue_id']=new_id
        origin=second['integration_admission']['native_origin'];origin['javascript_profile']['issue_id']=new_id
        native=dict(path='/home/user/src/offmenu/.delivery/stokowski/synthetic-next/attempts/UIF-143/receipt.json',sha256='f'*64)
        origin['native_receipt']=native;second['snapshot']['native_receipt_source']=native
        origin['web_intake']['admission']=dict(path='/home/user/src/offmenu/.delivery/stokowski/synthetic-next/current-admission.json',sha256='1'*64)
        origin['web_intake']['qualification_sha256']='2'*64
        self.assertEqual(module.javascript_publication(second),origin['javascript_profile'])
        self.assertEqual(second['native_policy'],c['native_policy'])
        overlap=copy.deepcopy(c)
        overlap['native_policy']['web_intake']['roles']['overlap']=dict(
            copy.deepcopy(overlap['native_policy']['web_intake']['roles']['web-source']),tap_tests=2)
        with self.assertRaisesRegex(module.InvocationHold,'native_web_role_bounds'):
            module.javascript_publication(overlap)
        for change in (
            lambda c:c['integration_admission']['native_origin'].pop('web_intake'),
            lambda c:c['integration_admission']['native_origin']['web_intake'].update(role='payload-role'),
            lambda c:c['integration_admission']['native_origin']['web_intake'].update(role_sha256='0'*64),
            lambda c:c['integration_admission']['native_origin']['web_intake'].update(qualification_sha256=''),
            lambda c:c['snapshot'].pop('web_intake_qualification_sources'),
            lambda c:c['integration_admission']['native_origin']['web_intake']['admission'].update(path='/other/admission.json'),
            lambda c:c['integration_admission']['native_origin']['javascript_profile'].update(test_paths=['tests/web/foreign.test.mjs']),
            lambda c:c['integration_admission']['native_origin']['javascript_profile'].update(tap_tests=2),
            lambda c:c['native_policy']['web_intake']['roles']['web-source']['producer'].update(source_sha256='0'*64),
            lambda c:c['native_policy']['web_intake']['roles']['web-source'].update(rights='arbitrary'),
        ):
            candidate=copy.deepcopy(before);change(candidate)
            with self.subTest(change=change),self.assertRaises(module.InvocationHold):module.javascript_publication(candidate)

    def test_continued_origin_python_projection_and_snapshot_consumers(self):
        import stokowski_adapter as adapter
        import stokowski_prepare as prepare
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as directory:
            c=origin_web_role_fixture(Path(directory).resolve())
            c['workspace']=str(module.CLAIM/('transaction-'+module.fingerprint(c['binding'])))
            original_unit=copy.deepcopy(c)
            before=platform_fixture();before['native_policy']=copy.deepcopy(c['native_policy'])
            profile=c['integration_admission']['native_origin']['javascript_profile']
            self.assertEqual(module.javascript_publication(c),profile)
            n=c['snapshot']['native_runtime'];inner=dict(version=1,mode='observe',operation_id=module.fingerprint(c['binding']),
                **{k:n[k] for k in ('issue_id','project_id','owner','unit_sha256','packet_sha256')},source_sha256=module.fingerprint(n['source']))
            self.assertEqual(module.derived_config(before,c,inner),c)
            self.assertEqual(c,original_unit)
            # Actual Host prepare application with sealed actor/UID/closure,
            # fixed reader subprocess and final commit as explicit seams.
            host=module._Host();p=c['native_policy']
            request=dict(version=1,mode='prepare',issue='UIF-142',
                **{k:n[k] for k in ('issue_id','project_id','owner','unit_sha256','packet_sha256')})
            def file_pin(path,*args,**kwargs):
                if path==module.OWNER_PYTHON:return p['owner_python_sha256']
                return p['source_sha256'][str(path.relative_to(module.OWNER_SOURCE))]
            with patch.object(host,'_sealed',return_value=(before,'a'*64)), \
                 patch.object(module,'_directory'),patch.object(module,'_file_hash',side_effect=file_pin), \
                 patch.object(module.subprocess,'run',return_value=SimpleNamespace(returncode=0,
                    stdout=module.wire({'config':c,'objects':{}},module.PREPARE_REPLY_LIMIT))) as rpc, \
                 patch.object(module,'commit_native_preparation',return_value={'synthetic':'prepared'}) as commit, \
                 patch.dict(sys.modules,{'offmenu.delivery.integration':SimpleNamespace(
                    publisher_request=lambda *args,**kwargs: self.fail('commit seam must not execute Controller'))}), \
                 patch.object(sys,'path',list(sys.path)):
                self.assertEqual(host.prepare(request),{'synthetic':'prepared'})
                self.assertEqual(commit.call_args.args[0],c)
                self.assertIn('--qualify-native',rpc.call_args.args[0])
            # Actual protected transaction-data recovery reader, disposable
            # UID-local namespace only; no claim or original mutation replay.
            base=copy.deepcopy(before)
            claims=Path(directory)/'claims';claims.mkdir(mode=0o700)
            transaction=claims/('transaction-'+inner['operation_id']);transaction.mkdir(mode=0o700)
            config_path=transaction/'native-config.json';config_path.write_bytes(module.wire(c,1048576));config_path.chmod(0o600)
            self.assertEqual(module.selected_config(base,inner,root=claims,uid=os.getuid()),c)
            for change in ('extra','hash','path','raw','admission','authority'):
                bad=copy.deepcopy(c);proof=bad['integration_admission']['native_origin']['web_intake'];q=proof['qualification_origin']
                if change=='extra':bad['snapshot']['web_intake_qualification_sources']['foreign']={'path':'/foreign','sha256':'0'*64}
                if change=='hash':q['policy']['sha256']='0'*64
                if change=='path':q['policy']['path']='/substituted/policy.json'
                if change=='raw':q['policy_raw']+=' '
                if change=='admission':q['admission_raw']='{}'
                if change=='authority':
                    value=json.loads(q['current_policy_raw']);value['provider_requirements']['requested_effort']='high'
                    q['current_policy_raw']=module.wire(value,262144).decode();q['current_policy']['sha256']=module.sha(q['current_policy_raw'].encode())
                with self.subTest(change=change),self.assertRaises(module.InvocationHold):module.javascript_publication(bad)
                config_path.write_bytes(module.wire(bad,1048576))
                with self.assertRaises(module.InvocationHold):module.selected_config(base,inner,root=claims,uid=os.getuid())
            proof=c['integration_admission']['native_origin']['web_intake'];q=proof['qualification_origin']
            root=Path(directory).resolve();owner=root/'owner'
            def private(path):
                value=Path(path)
                if not value.is_relative_to(owner):raise ValueError('private custody')
                return value
            actor=SimpleNamespace(config={'owner_intake_policy':q['current_policy']},private=private)
            details={'qualification_refs':c['snapshot']['web_intake_qualification_sources'],'admission':proof['admission']}
            actual_protected=adapter.protected_owner_bytes
            with patch.object(prepare,'owner_policy_web_origin_ref',return_value=q['policy']), \
                 patch.object(adapter,'protected_owner_bytes',side_effect=lambda p:Path(p).read_bytes()):
                projected,_=module.prepare_web_qualification_sources(actor,'UIF-142',details)
                self.assertEqual(projected,details['qualification_refs'])
                wrong=copy.deepcopy(details);wrong['qualification_refs']['origin_policy']['path']=str(root/'protected/current-policy.json')
                with self.assertRaises(module.InvocationHold):module.prepare_web_qualification_sources(actor,'UIF-142',wrong)
            with patch.object(prepare,'owner_policy_web_origin_ref',return_value=q['policy']), \
                 patch.object(adapter,'protected_owner_bytes',side_effect=actual_protected):
                with self.assertRaises(ValueError):module.prepare_web_qualification_sources(actor,'UIF-142',details)

    def test_semantic_descriptor_is_exact_optional_reusable_role_authority(self):
        c=semantic_role_fixture();role=c['native_policy']['web_intake']['roles']['web-source']
        # Only role schema is qualified here; this creates no semantic proof.
        self.assertIs(module.native_policy(c),c['native_policy'])
        c['integration_admission']['native_origin']['web_intake']['role_sha256']=module.fingerprint(role)
        with self.assertRaisesRegex(module.InvocationHold,'native_web_contract_alignment_required'):
            module.javascript_publication(c)
        for change in (
            lambda v:v.update(version=True),
            lambda v:v.update(kind='worker-plan'),
            lambda v:v.update(accepted=True),
            lambda v:v['contract'].update(sha256='0'*64),
            lambda v:v['review'].update(path='/sealed/../foreign.json'),
            lambda v:v['input_binding'].update(path='/sealed/input.json\n'),
            lambda v:v.pop('review'),
        ):
            bad=copy.deepcopy(c);change(bad['native_policy']['web_intake']['roles']['web-source']['contract_impact'])
            with self.subTest(change=change),self.assertRaises(module.InvocationHold):module.native_policy(bad)
        self.assertNotIn('contract_impact',web_role_fixture()['native_policy']['web_intake']['roles']['web-source'])
        for fields in (dict(tap_tests=22),dict(allowed_files=['apps/web/src/foreign.js']),
                       dict(test_paths=['tests/web/foreign.test.mjs'])):
            bad=copy.deepcopy(c);bad['native_policy']['web_intake']['roles']['web-source'].update(fields)
            with self.subTest(fields=fields),self.assertRaisesRegex(module.InvocationHold,'native_web_semantic_scope'):
                module.native_policy(bad)

    def test_public_capabilities_are_detached_policy_data_without_private_config(self):
        c=javascript_fixture()
        c.update(appId=12345,keyPath='/private/synthetic.pem',workspace='/private/claim')
        expected=dict(schema='offmenu-native-publication-capabilities/1',owner=c['logicalOwner'],
            controller_runtime=c['native_policy']['controller_runtime'],
            source=dict(head=c['sourceHead'],sha256=c['native_policy']['source_sha256']),
            profiles=c['native_policy']['profiles'])
        view=module.native_publication_capabilities(c)
        self.assertEqual(view,expected)
        self.assertEqual(set(view),{'schema','owner','controller_runtime','source','profiles'})
        self.assertNotIn('/private/',json.dumps(view))
        view['profiles']['delivery-javascript-focused']['allowed_paths'].append('mutated')
        self.assertEqual(module.native_publication_capabilities(c),expected)
        broken=copy.deepcopy(c);broken['native_policy']['source_head']='0'*40
        with self.assertRaises(module.InvocationHold):module.native_publication_capabilities(broken)

    def test_javascript_policy_and_publication_require_exact_sealed_association(self):
        c=javascript_fixture()
        c['workspace']=str(module.CLAIM/('transaction-'+module.fingerprint(c['binding'])))
        original_unit=copy.deepcopy(c)
        before=platform_fixture();before['native_policy']=copy.deepcopy(c['native_policy'])
        self.assertEqual(module.javascript_publication(c),c['native_policy']['javascript_validation']['contracts']['UIF-142'])
        self.assertEqual(c,original_unit)
        n=c['snapshot']['native_runtime']
        inner=dict(version=1,mode='observe',operation_id=module.fingerprint(c['binding']),
            **{k:n[k] for k in ('issue_id','project_id','owner','unit_sha256','packet_sha256')},
            source_sha256=module.fingerprint(n['source']))
        self.assertEqual(module.derived_config(before,c,inner),c)
        forged=copy.deepcopy(c)
        forged['native_policy']['javascript_validation']['contracts']['UIF-142']['tap_tests']=2
        forged['integration_admission']['native_origin']['javascript_profile']['tap_tests']=2
        with self.assertRaisesRegex(module.InvocationHold,'native_prepare_template'):
            module.derived_config(before,forged,inner)
        for change in (
            lambda c:c['native_policy'].pop('javascript_validation'),
            lambda c:c['native_policy']['profiles']['delivery-javascript-focused']['allowed_paths'].append('apps/web/src/foreign.js'),
            lambda c:c['integration_admission']['native_origin']['javascript_profile'].update(tap_tests=2),
            lambda c:c['binding'].update(base='0'*40),
            lambda c:c['binding']['outputs'].update({'apps/web/src/foreign.js':'f'*64}),
            lambda c:c['snapshot']['native_runtime'].update(issue_id='00000000-0000-0000-0000-000000000001'),
            lambda c:c['native_policy']['javascript_validation']['contracts']['UIF-142'].update(test_paths=['tests/web/*.mjs']),
        ):
            candidate=copy.deepcopy(original_unit);change(candidate)
            with self.subTest(change=change),self.assertRaises((module.InvocationHold,KeyError)):
                module.javascript_publication(candidate)

    def invoke(self, envelope=None):
        return module._invoke(module.wire(envelope or self.envelope), self.host)

    def driver(self, scenario='normal', envelope=None):
        data = module.wire(envelope or self.envelope)
        code = ('from test_native_publisher_invocation import isolated; '
                f'isolated({data!r},{self.temp.name!r},{scenario!r})')
        return subprocess.Popen([sys.executable, '-B', '-c', code], cwd=ROOT,
                                env={**module.ENV, 'PYTHONPATH': str(ROOT/'tools/delivery')+':'+str(ROOT/'tests/delivery')},
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def finish(self, process):
        out, err = process.communicate(timeout=8)
        self.assertEqual(process.returncode, 0, err)
        self.assertNotIn('private', out)
        return json.loads(out)

    def test_production_identity_refuses_before_protected_reads(self):
        with patch.object(module.os, 'getuid', return_value=1000), \
             patch.object(module.Path, 'lstat', side_effect=AssertionError('protected read')):
            with self.assertRaisesRegex(module.InvocationHold, 'publisher_identity'):
                module.invoke(module.wire(self.envelope))

    def test_pending_review_exports_original_checkpoint_readonly_and_restores_numbers(self):
        # Real graph/checkpoint, synthetic private custody and subprocess only.
        from offmenu.delivery.integration import Controller
        import stokowski_unit_review as consumer
        # Fresh canonical V1 declarations, not a retagged PR-first fixture.
        declared,_=fixture();binding=copy.deepcopy(declared['binding'])
        n=copy.deepcopy(declared['snapshot']['native_runtime'])
        snapshot=dict(observed_at=time.time(),publisher_owner=binding['owner'],native_runtime=n,
            github=dict(repository=binding['repository'],number=145,merged=False,state='open',draft=False,
                head=binding['head'],base=binding['base'],head_branch=binding['head_branch'],base_branch='develop',mergeable=True),
            policy_sha256=binding['policy_sha256'],capacity_policy_sha256=binding['capacity_policy_sha256'],
            validation=dict(operation_key=binding['validation_operation_key'],status='succeeded',head=binding['head'],
                base=binding['base'],outputs=binding['outputs'],capacity_policy_sha256=binding['capacity_policy_sha256'],
                child_tree_gone=True,reconcile_required=False),
            review=dict(head=binding['head'],base=binding['base'],independent=True,evidence_id='original-review',
                verdict='accept',findings=[]),unresolved_findings=[],source_tree=binding['tree'],source_clean=True,
            publication_triggers_actions=False,automatic_integration_enabled=True,original_numeric=1.0)
        plan={'operations':[],'changedFiles':binding['outputs']}
        binding['publication']=dict(plan_sha256=module.fingerprint(plan),qualification_sha256=module.fingerprint(snapshot))
        root=Path(self.temp.name)/'integration';root.mkdir(mode=0o700)
        directory = root/('transaction-'+module.fingerprint(binding))
        controller = Controller(directory,binding,root)
        controller.prepare_publication(plan,snapshot)
        state = controller.status()
        state['publication'].update(effect='verified',pr_number=145)
        controller._publication_checkpoint(state)  # Fixture publication, no API.
        controller.run(snapshot)
        for p in root.rglob('*'):
            p.chmod(0o700 if p.is_dir() else 0o600)
        n = dict(issue_id=binding['issue_id'],project_id=binding['project_id'],owner=binding['owner'],
            unit_sha256='e'*64,packet_sha256='f'*64,
            source=dict(repository=binding['repository'],branch=binding['head_branch'],
                base=binding['base'],head=binding['head'],tree=binding['tree'],target='develop',
                policy_sha256=binding['policy_sha256']))
        self.host.directory = directory
        self.host.config.update(binding=binding,logicalOwner=binding['owner'],snapshot={'native_runtime':n})
        inner = dict(version=1,mode='observe',operation_id=module.fingerprint(binding),
            **{k:n[k] for k in ('issue_id','project_id','owner','unit_sha256','packet_sha256')},
            source_sha256=module.fingerprint(n['source']))
        envelope = dict(version=1,mode='review',invocation_id=str(uuid4()),request=inner)
        self.host.review = lambda d,i,c: module.pending_review(d,i,c,root=root,uid=os.getuid())
        def retained():
            return {str(p.relative_to(root)):(p.read_bytes(),p.stat().st_mtime_ns,p.stat().st_mode)
                    for p in root.rglob('*') if p.is_file()}
        before = retained()
        with patch.object(module,'_supervise',side_effect=AssertionError('no child')):
            reply = self.invoke(envelope)
        self.assertEqual(retained(),before)
        calls = []
        def fixed_read(argv,**kwargs):
            calls.append((argv,kwargs))
            return subprocess.CompletedProcess(argv,0,stdout=module.wire(reply,1048576),stderr=b'')
        with patch.object(consumer.subprocess,'run',side_effect=fixed_read):
            b,decision,channels = consumer.protected_checkpoint(envelope)
        self.assertEqual(b,binding)
        self.assertEqual(decision['status'],'merge-intent')
        self.assertIs(type(channels['observation']['original_numeric']),float)
        self.assertEqual(channels['observation']['original_numeric'],1.0)
        self.assertEqual(calls[0][0],['/usr/bin/sudo','-n','-u','#984','-g','#976','--',
            '/opt/offmenu-publisher/venv/bin/python','-I','-B',
            '/opt/offmenu-publisher/tools/delivery/native_publisher_invocation.py'])
        self.assertEqual(json.loads(calls[0][1]['input']),envelope)
        # The later normal step requalifies this exact unconsumed intent;
        # observation never overwrites it with reconciliation-required.
        reader=Controller(directory,binding,root,_existing_only=True)
        reader.require_current_claim=True
        self.assertEqual(reader.pending_unconsumed(snapshot),decision)
        self.assertEqual(retained(),before)
        changed=copy.deepcopy(snapshot);changed['cancel_requested']=True
        with self.assertRaises(Exception):reader.pending_unconsumed(changed)
        self.assertEqual(retained(),before)
        # A reader response with a conflicting state cannot become unit evidence.
        original = copy.deepcopy(reply)
        reply['decision']['status']='merge-verified'
        with patch.object(consumer.subprocess,'run',side_effect=fixed_read):
            with self.assertRaises(Exception):consumer.protected_checkpoint(envelope)
        reply = original
        for path,mutate,reason in (
            (root/'active-owner.json',lambda d:d.update(binding_sha256='0'*64),'review_current_claim'),
            (directory/'repository-claim.json',lambda d:d.update(owner='foreign'),'review_immutable_claim'),
            (directory/'state.json',lambda d:d.update(merge_effect='verified'),'review_pending')):
            raw=path.read_bytes(); value=json.loads(raw);mutate(value);path.write_bytes(module.wire(value))
            with self.subTest(reason=reason):
                with self.assertRaisesRegex(module.InvocationHold,reason):self.invoke(envelope)
            path.write_bytes(raw)
        with sqlite3.connect(directory/'graph.sqlite') as db:
            db.execute("UPDATE checkpoints SET type='pickle'")
        db.close()
        with self.assertRaisesRegex(module.InvocationHold,'review_checkpoint'):self.invoke(envelope)
        with sqlite3.connect(directory/'graph.sqlite') as db:
            db.execute("UPDATE checkpoints SET type='msgpack'")
        db.close()
        # UR1: the REAL reservation updates both state and original graph.
        # State-only tampering would fail same_wire and miss this regression.
        action=controller.status()['action']
        intent={k:action[k] for k in ('kind','repository','pr_number','expected_head_sha',
                                     'expected_base_sha','expected_head_branch','merge_method')}
        intent['intent_sha256']=module.fingerprint(action)
        self.assertTrue(controller.consume_publisher_intent(inner['operation_id'],intent))
        consumed=controller.status()
        self.assertEqual(consumed['helper_consumed'],module.fingerprint(action))
        with sqlite3.connect((directory/'graph.sqlite').as_uri()+'?mode=ro&immutable=1',uri=True) as db:
            row=db.execute("SELECT checkpoint FROM checkpoints WHERE thread_id=? AND checkpoint_ns='' ORDER BY checkpoint_id DESC LIMIT 1",
                           (inner['operation_id'],)).fetchone()
        reply={**original,'decision':consumed,'checkpoint':module.base64.b64encode(row[0]).decode('ascii')}
        self.assertTrue(consumer.same_wire(consumer.checkpoint_json(row[0])['channel_values']['result'],consumed))
        after_consume=retained()
        with self.assertRaisesRegex(module.InvocationHold,'review_pending'):self.invoke(envelope)
        with patch.object(consumer.subprocess,'run',side_effect=fixed_read):
            with self.assertRaisesRegex(consumer.AdmissionError,'local_review_binding'):
                consumer.protected_checkpoint(envelope)
        self.assertEqual(retained(),after_consume)
        invalid=copy.deepcopy(envelope);invalid['request']['mode']='step'
        with self.assertRaisesRegex(module.InvocationHold,'review_read_only'):self.invoke(invalid)

    def test_wire_rejects_extra_duplicate_path_and_bad_identity(self):
        self.assertEqual(module.request(module.wire(self.envelope)), self.envelope)
        values = [{**self.envelope, 'path': '/etc/config'},
                  {**self.envelope, 'invocation_id': '../x'},
                  {**self.envelope, 'version': True},
                  {**self.envelope, 'mode': 'run'},
                  {**self.envelope, 'request': {**self.envelope['request'], 'command': 'arbitrary'}},
                  {**self.envelope, 'request': {**self.envelope['request'], 'issue_id': 'UIF-130'}}]
        for value in values:
            with self.subTest(value=value.keys()), self.assertRaises(module.InvocationHold):
                module.request(module.wire(value))
        raw = module.wire(self.envelope).replace(b'"mode":"invoke"', b'"mode":"invoke","mode":"observe"')
        with self.assertRaises(module.InvocationHold):
            module.request(raw)
        with self.assertRaises(module.InvocationHold):
            module.request(b'x'*16385)

    def test_exact_root_sealed_config_source_and_policy_association(self):
        self.assertEqual(module.association(self.config, self.envelope['request']), 'integration')
        for key in ('operation_id', 'unit_sha256', 'packet_sha256', 'source_sha256'):
            value = {**self.envelope['request'], key: '0'*64}
            with self.subTest(key=key), self.assertRaises(module.InvocationHold):
                module.association(self.config, value)
        for key in ('head', 'tree', 'policy_sha256', 'target'):
            config = copy.deepcopy(self.config)
            config['snapshot']['native_runtime']['source'][key] = '0'*64
            with self.subTest(key=key), self.assertRaises(module.InvocationHold):
                module.association(config, self.envelope['request'])
        for key, value in [('publisherUid', 1000), ('publisherGid', 1000), ('version', True)]:
            with self.subTest(key=key), self.assertRaises(module.InvocationHold):
                module.association({**self.config, key: value}, self.envelope['request'])

    def manifest(self):
        files = {name: 'a'*64 for name in (
            'tools/delivery/native_publisher_invocation.py', 'tools/delivery/windmill_runner.py',
            'tools/delivery/capacity-policy.json', 'tools/delivery/github-app-publisher.mjs',
            'tools/delivery/github-app-adapter.mjs', 'tools/delivery/integration-gateway.mjs',
            'src/offmenu/delivery/integration.py', 'venv/bin/python')}
        return dict(version=1, kind='native-publisher-closure-v1', source_head='b'*40,
                    source_tree='c'*40, node_sha256='d'*64, files=files)

    def test_shared_manifest_bytes_and_large_dependency_map(self):
        value = self.manifest()
        for i in range(1200):
            value['files']['venv/lib/python3.12/site-packages/fixture/module'+str(i)+'.py'] = 'e'*64
        raw = json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()+b'\n'
        self.assertGreater(len(raw), module.LIMIT)
        self.assertEqual(module.validate_closure(raw, 'b'*40), value)
        self.assertEqual(module.sha(raw), module.hashlib.sha256(raw).hexdigest())
        with self.assertRaisesRegex(module.InvocationHold, 'closure_canonical_bytes'):
            module.validate_closure(json.dumps(value).encode(), 'b'*40)

    def test_manifest_forbids_source_drift_self_reference_and_private_pem(self):
        value = self.manifest()
        with self.assertRaises(module.InvocationHold):
            module.validate_closure(module.wire(value), 'c'*40)
        for path in ('native-harness-closure.json', '../secret', '/etc/key',
                     'etc/offmenu-publisher/github-app-private-key.pem', 'other.pem'):
            changed = copy.deepcopy(value)
            changed['files'][path] = 'f'*64
            with self.subTest(path=path), self.assertRaises(module.InvocationHold):
                module.validate_closure(module.wire(changed), 'b'*40)
        changed = copy.deepcopy(value)
        changed['files'][module.PUBLIC_CA] = 'f'*64
        self.assertEqual(module.validate_closure(module.wire(changed), 'b'*40), changed)
        del value['files']['tools/delivery/windmill_runner.py']
        with self.assertRaisesRegex(module.InvocationHold, 'closure_required'):
            module.validate_closure(module.wire(value), 'b'*40)

    def test_public_ca_exception_requires_pinned_record_and_exact_size(self):
        import base64
        cert = self.host.root/module.PUBLIC_CA
        cert.parent.mkdir(parents=True)
        cert.write_bytes(b'PUBLIC SYNTHETIC CA')
        record_name = 'venv/lib/python3.12/site-packages/certifi-2026.1.dist-info/RECORD'
        record = self.host.root/record_name
        record.parent.mkdir(parents=True)
        pin = module.sha(cert.read_bytes())
        encoded = base64.urlsafe_b64encode(bytes.fromhex(pin)).rstrip(b'=').decode()
        record.write_text('certifi/cacert.pem,sha256='+encoded+','+str(cert.stat().st_size)+'\n')
        record.chmod(0o644)
        files = {module.PUBLIC_CA: pin, record_name: module.sha(record.read_bytes())}
        module._public_ca_record(self.host.root, files, self.host.uid)
        with self.assertRaisesRegex(module.InvocationHold, 'public_ca_record'):
            module._public_ca_record(self.host.root, {module.PUBLIC_CA: pin}, self.host.uid)
        record.write_text('certifi/cacert.pem,sha256='+encoded+',999\n')
        files[record_name] = module.sha(record.read_bytes())
        with self.assertRaisesRegex(module.InvocationHold, 'public_ca_record_pin'):
            module._public_ca_record(self.host.root, files, self.host.uid)

    def test_same_invocation_id_cannot_rebind_changed_inner_request(self):
        with patch.object(module, '_supervise', return_value=terminal(self.envelope['request'])):
            self.invoke()
        changed = copy.deepcopy(self.envelope)
        changed['request']['mode'] = 'observe'
        with patch.object(module, '_supervise', side_effect=AssertionError('replay')):
            with self.assertRaises(module.InvocationHold):
                self.invoke(changed)

    def test_missing_transaction_is_explicit_hold_no_controller_init(self):
        self.host.directory.rename(self.host.root/'preserved')
        with patch.object(module.subprocess, 'Popen', side_effect=AssertionError('spawn')):
            with self.assertRaisesRegex(module.InvocationHold, 'prepared_transaction_missing'):
                self.invoke()
        self.assertFalse(self.host.directory.exists())

    def test_intent_exists_before_spawn_and_exact_terminal_is_durable(self):
        def supervise(inner, phase, host):
            path = next(host.directory.glob('native-invocation-*.json'))
            record = module.decode(path.read_bytes())
            self.assertIsNone(record['terminal'])
            self.assertEqual(record['intent']['request'], inner)
            return terminal(inner)
        with patch.object(module, '_supervise', side_effect=supervise):
            result = self.invoke()
        path = next(self.host.directory.glob('native-invocation-*.json'))
        self.assertEqual(module.sha(path.read_bytes()), result['receipt']['sha256'])
        self.assertTrue(result['receipt']['body']['terminal']['child_tree_gone'])
        self.assertEqual(result['response'], response(self.envelope['request']))
        self.assertEqual(module.validate_result(result, self.envelope, '1'*64), result)

    def test_no_replay_and_observe_only_reads_same_terminal_record(self):
        with patch.object(module, '_supervise', return_value=terminal(self.envelope['request'])):
            result = self.invoke()
        before = {p.name: p.read_bytes() for p in self.host.directory.iterdir()}
        with patch.object(module, '_supervise', side_effect=AssertionError('new proof')), \
             patch.object(module, '_write', side_effect=AssertionError('write')), \
             patch.object(module, '_echild', side_effect=AssertionError('new observer ECHILD')):
            self.assertEqual(self.invoke(), result)
            self.assertEqual(self.invoke({**self.envelope, 'mode': 'observe'}), result)
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.host.directory.iterdir()})

    def test_crash_missing_terminal_and_new_observer_echild_never_clear_old_intent(self):
        with patch.object(module, '_supervise', side_effect=RuntimeError('simulated crash')):
            with self.assertRaises(RuntimeError):
                self.invoke()
        before = {p.name: p.read_bytes() for p in self.host.directory.iterdir()}
        with patch.object(module, '_echild', side_effect=AssertionError('cannot prove old children')), \
             patch.object(module, '_supervise', side_effect=AssertionError('replay')):
            result = self.invoke({**self.envelope, 'mode': 'observe'})
            self.assertEqual(result['status'], 'unknown')
            self.assertIsNone(result['receipt']['body']['terminal'])
            self.assertEqual(self.invoke()['status'], 'unknown')
            with self.assertRaisesRegex(module.InvocationHold, 'prior_invocation_unresolved'):
                self.invoke({**self.envelope, 'invocation_id': str(uuid4())})
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.host.directory.iterdir()})

    def test_observe_not_found_never_creates_lock_receipt_or_child(self):
        before = list(self.host.directory.iterdir())
        with patch.object(module.os, 'open', wraps=module.os.open) as opens, \
             patch.object(module, '_supervise', side_effect=AssertionError('spawn')):
            result = self.invoke({**self.envelope, 'mode': 'observe'})
        self.assertEqual(result['status'], 'not-found')
        self.assertIsNone(result['receipt'])
        self.assertFalse(opens.called)
        self.assertEqual(before, list(self.host.directory.iterdir()))

    def test_terminal_write_failure_keeps_prior_intent_no_success(self):
        real = module._write
        count = []
        def write(path, value):
            count.append(1)
            if len(count) == 2:
                raise OSError('simulated fsync failure')
            return real(path, value)
        with patch.object(module, '_write', side_effect=write), \
             patch.object(module, '_supervise', return_value=terminal(self.envelope['request'])):
            with self.assertRaises(OSError):
                self.invoke()
        self.assertEqual(self.invoke({**self.envelope, 'mode': 'observe'})['status'], 'unknown')

    def test_source_receipt_response_and_boolean_tampering_rejected(self):
        with patch.object(module, '_supervise', return_value=terminal(self.envelope['request'])):
            result = self.invoke()
        changes = []
        for field in ('invocation_id', 'operation_id', 'request_sha256'):
            changes.append({**result, field: 'wrong'})
        changes.append({**result, 'receipt': {**result['receipt'], 'sha256': '0'*64}})
        for value in changes:
            with self.subTest(field=value.keys()), self.assertRaises(module.InvocationHold):
                module.validate_result(value, self.envelope, '1'*64)
        with self.assertRaises(module.InvocationHold):
            module.validate_result(result, self.envelope, '2'*64)
        value = copy.deepcopy(result)
        value['receipt']['body']['terminal']['waitpid_echild'] = False
        value['receipt']['sha256'] = module.sha(module.wire(value['receipt']['body']))
        with self.assertRaisesRegex(module.InvocationHold, 'terminal_proof'):
            module.validate_result(value, self.envelope, '1'*64)

    def test_private_custody_rejects_symlink_hardlink_and_permissive_receipts(self):
        with patch.object(module, '_supervise', return_value=terminal(self.envelope['request'])):
            self.invoke()
        path = next(self.host.directory.glob('native-invocation-*.json'))
        path.chmod(0o644)
        with self.assertRaises(module.InvocationHold):
            self.invoke({**self.envelope, 'mode': 'observe'})
        path.chmod(0o600)
        os.link(path, self.host.root/'hardlink')
        with self.assertRaises(module.InvocationHold):
            self.invoke({**self.envelope, 'mode': 'observe'})

    def test_real_normal_lifecycle_same_process_kernel_proof_and_recovery(self):
        result = self.finish(self.driver())
        proof = result['receipt']['body']['terminal']
        self.assertEqual(proof['outcome'], 'succeeded')
        self.assertTrue(proof['subreaper_verified'])
        self.assertTrue(proof['direct_child_reaped'])
        self.assertTrue(proof['waitpid_echild'])
        self.assertTrue(proof['child_tree_gone'])
        self.assertEqual((self.host.root/'computation-count').read_text(), 'once\n')
        self.assertEqual(self.finish(self.driver(envelope={**self.envelope, 'mode': 'observe'})), result)
        self.assertEqual((self.host.root/'computation-count').read_text(), 'once\n')

    def test_real_timeout_reaps_setsided_and_doubleforked_descendants(self):
        for scenario in ('escape', 'doublefork'):
            envelope = {**self.envelope, 'invocation_id': str(uuid4())}
            result = self.finish(self.driver(scenario, envelope))
            proof = result['receipt']['body']['terminal']
            self.assertEqual(proof['outcome'], 'timed_out')
            self.assertTrue(proof['child_tree_gone'])
            pid = (self.host.root/'descendant-pid').read_text()
            self.assertFalse(Path('/proc', pid).exists())
            self.assertIsNone(result['response'])

    def test_real_false_cleanup_success_cannot_claim_stopped_descendants(self):
        result = self.finish(self.driver('falsecleanup'))
        terminal = result['receipt']['body']['terminal']
        self.assertTrue(terminal['direct_child_reaped'])
        self.assertFalse(terminal['waitpid_echild'])
        self.assertFalse(terminal['child_tree_gone'])
        self.assertEqual(result['status'], 'unknown')
        self.assertFalse(Path('/proc', (self.host.root/'descendant-pid').read_text()).exists())
        # Later fixture cleanup did not replace the recorded missing proof.
        recovered = self.finish(self.driver(envelope={**self.envelope, 'mode': 'observe'}))
        self.assertEqual(recovered, result)

    def test_real_process_crash_preserves_intent_and_recovery_never_replays(self):
        process = self.driver('crash')
        _, err = process.communicate(timeout=8)
        self.assertEqual(process.returncode, 99, err)
        result = self.finish(self.driver(envelope={**self.envelope, 'mode': 'observe'}))
        self.assertEqual(result['status'], 'unknown')
        self.assertIsNone(result['receipt']['body']['terminal'])
        self.assertFalse((self.host.root/'computation-count').exists())
        self.assertEqual(self.finish(self.driver()), result)

    def test_real_cancel_reaps_same_owner_descendant(self):
        process = self.driver('cancel')
        deadline = time.monotonic()+3
        while not (self.host.root/'descendant-pid').exists() and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertTrue((self.host.root/'descendant-pid').exists())
        process.send_signal(signal.SIGTERM)
        result = self.finish(process)
        proof = result['receipt']['body']['terminal']
        self.assertEqual(proof['outcome'], 'cancelled')
        self.assertTrue(proof['child_tree_gone'])
        self.assertFalse(Path('/proc', (self.host.root/'descendant-pid').read_text()).exists())

    def test_real_invalid_nonzero_and_unbounded_output_have_no_inner_success(self):
        for scenario, outcome in [('bad', 'invalid_response'), ('nonzero', 'publisher_error'), ('flood', 'output_limit')]:
            envelope = {**self.envelope, 'invocation_id': str(uuid4())}
            result = self.finish(self.driver(scenario, envelope))
            self.assertEqual(result['receipt']['body']['terminal']['outcome'], outcome)
            self.assertTrue(result['receipt']['body']['terminal']['child_tree_gone'])
            self.assertIsNone(result['response'])

    def test_kernel_live_child_refuses_false_cleanup_success(self):
        child = subprocess.Popen([sys.executable, '-c', 'import time;time.sleep(30)'])
        try:
            self.assertFalse(module._echild())
        finally:
            child.kill(); child.wait()
        self.assertTrue(module._echild())
        proof = terminal(self.envelope['request'])
        proof.update(waitpid_echild=False, child_tree_gone=False)
        with patch.object(module, '_supervise', return_value=proof):
            result = self.invoke()
        self.assertEqual(result['status'], 'unknown')


if __name__ == '__main__':
    unittest.main()
