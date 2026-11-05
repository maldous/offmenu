"""Synthetic consecutive source transitions, not actual actor or adoption proof."""
import copy
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import subprocess
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools/delivery'))
import native_adoption_assets as a

def fixture(old_head='a'*40,new_head='b'*40,old_pin='1'*64,new_pin='2'*64,grants=3):
    """Root custody/provider/actual Host are NOT represented by this fixture."""
    owner='synthetic-owner';runtime='/sealed/runtime'
    ids=['11111111-1111-4111-8111-111111111111','22222222-2222-4222-8222-222222222222']
    worker='tools/delivery/worker.py';entry='tools/delivery/native_publisher_invocation.py';code='tools/delivery/publisher-code.py'
    pins={worker:old_pin,entry:old_pin};npins={worker:new_pin,entry:new_pin}
    old={'head':old_head,'tree':hashlib.sha1((old_head+'-tree').encode()).hexdigest()}
    new={'head':new_head,'tree':hashlib.sha1((new_head+'-tree').encode()).hexdigest()}
    producer={'kind':'agent','source_path':worker,'source_sha256':old_pin}
    policy={'schema':'offmenu-owner-policy-intake/1','owner':owner,'source_head':old_head,'source_branch':'feature/retained',
        'expires_at':9999999999,'new_work':{'version':2,'grants':[{'producer':copy.deepcopy(producer),'ordinal':i,
            'rights':'source-only-synthetic','acceptance':['retained exact criteria'],'unknown_grant':{'keep':i}} for i in range(grants)]},
        'web_intake':{'version':1,'roles':{'synthetic-role':{'producer':copy.deepcopy(producer),'acceptance':['retained role'],
            'scope':['src/synthetic.js'],'unknown_role':True}}},
        'project_contexts':{'CircularQuay-fixture':{'rights':'source-readonly-assessment','owner':'retained-CQ-owner'}},
        'unknown_policy':{'keep':'literal'}}
    profiles={'synthetic-profile':{'allowed_paths':['src/synthetic.js']}}
    template={'version':1,'source_head':old_head,'source_sha256':pins,'unknown_template':True}
    policy['delivery_tail']={'version':1,'source_head':old_head,'review_template_sha256':a.sha(a.wire(template)),
        'owner':owner,'controller_runtime':runtime,'project_ids':ids,'profiles':profiles,'python_sha256':'9'*64,'unknown_tail':'keep'}
    cfg={'version':1,'owner':owner,'runtime_root':'/sealed','source_head':old_head,'source_sha256':pins,'policy_sha256':'f'*64,
        'owner_intake_policy':{'path':'/etc/offmenu-stokowski-current/policy-'+old_head[:8]+'.json','sha256':a.sha(a.wire(policy))},
        'native_review_template':{'path':'/sealed/template-'+old_head[:8]+'.json','sha256':a.sha(a.wire(template))},'unknown_config':'keep'}
    ntemplate=copy.deepcopy(template);ntemplate.update(source_head=new_head,source_sha256=npins)
    npolicy=copy.deepcopy(policy);npolicy['source_head']=new_head
    for g in npolicy['new_work']['grants']:g['producer']['source_sha256']=new_pin
    for role in npolicy['web_intake']['roles'].values():role['producer']['source_sha256']=new_pin
    npolicy['delivery_tail'].update(source_head=new_head,review_template_sha256=a.sha(a.wire(ntemplate)))
    ncfg=copy.deepcopy(cfg);ncfg.update(source_head=new_head,source_sha256=npins,
        owner_intake_policy={'path':'/etc/offmenu-stokowski-current/policy-'+new_head[:8]+'.json','sha256':a.sha(a.wire(npolicy))},
        native_review_template={'path':'/sealed/template-'+new_head[:8]+'.json','sha256':a.sha(a.wire(ntemplate))})
    oldview={'schema':'offmenu-native-publication-capabilities/1','owner':owner,'controller_runtime':runtime,
        'source':{'head':old_head,'sha256':pins},'profiles':profiles,'web_intake':copy.deepcopy(policy['web_intake'])}
    view=copy.deepcopy(oldview);view.update(source={'head':new_head,'sha256':npins},web_intake=copy.deepcopy(npolicy['web_intake']))
    meta={'actual_uid_gid':[984,976],'qualification':'actual-installed-closure','source_head':old_head,
        'source_tree':old['tree'],'loader_source_head':old_head,'loader_source_tree':old['tree'],
        'publisher_project_ids':ids,'publisher_code_paths':[code],'owner_python_sha256':'9'*64}
    cap={'stage':'installed','uid':984,'metadata':meta,'view':oldview}
    ref=lambda name,value:{'path':'/sealed/'+name+'.json','sha256':a.sha(a.wire(value))}
    capref=ref('capture',cap)
    before={'source_head':old_head,'source_tree':old['tree'],'capture':capref,'files':[
        {'path':'/etc/offmenu-publisher/config.json','sha256':'5'*64},
        {'path':'/opt/offmenu-publisher/native-harness-closure.json','sha256':'6'*64},
        {'path':'/etc/offmenu-stokowski-current/current.json','sha256':a.sha(a.wire(cfg))},
        {'path':'/etc/offmenu-stokowski-current/binding.json','sha256':'7'*64}]}
    public_policy={'owner':owner,'controller_runtime':runtime,'project_ids':ids,'owner_python_sha256':'9'*64,
        'source_head':new_head,'source_sha256':npins,'profiles':profiles,'web_intake':copy.deepcopy(npolicy['web_intake']),
        'project_source':{'repository':'synthetic/selected-owner-source'},'automatic_integration_enabled':True}
    public={'version':1,'logicalOwner':owner,'sourceHead':new_head,'native_policy':public_policy}
    spec={'head':new_head,'tree':new['tree'],'installed_before_head':old_head,'installed_baseline':capref,
        'old_publisher_config_sha256':'5'*64,'old_publisher_closure_sha256':'6'*64,'public_config':public}
    q={'status':'ACTUAL_UID984_CANDIDATE_PUBLIC_POLICY_QUALIFIED_NOT_INSTALLED','actual_uid_gid':[984,976],
        'old_source_head':old_head,'head':new_head,'tree':new['tree'],'public_view':ref('view',view),'spec':ref('spec',spec),
        'publisher_project_ids':ids,'owner_python_sha256':'9'*64,'publisher_owner_source_paths':sorted(npins),'publisher_code_paths':[code]}
    manifest={'head':new_head,'tree':new['tree'],'base':old_head,'current_source_pin_additions':[],
        'files':dict(npins,**{code:new_pin}),
        'publisher_owner_source_paths':sorted(npins),'publisher_code_paths':[code]}
    patch={'before_sha256':'5'*64,'closure_before_sha256':'6'*64,'preserve_all_other_fields':True,'reject_per_issue_grants':True,
        'set_fields':{'sourceHead':new_head,'codePins':{code:new_pin},'native_policy.source_head':new_head,
            'native_policy.source_sha256':npins,'native_policy.web_intake':copy.deepcopy(npolicy['web_intake'])}}
    accepted={'kind':'reviewed-source-acceptance/1','decision':'accepted-source-only','owner':owner,'source':new,
        'project_ids':ids,'author_result':ref('author',{}),'independent_review':ref('independent',{}),
        'source_manifest_sha256':a.sha(a.wire(manifest))}
    data={'baseline_capture':cap,'before':before,'old_config':cfg,'old_policy':policy,'old_template':template,
        'target_config':ncfg,'target_policy':npolicy,'target_template':ntemplate,'target_patch':patch,'target_manifest':manifest,
        'candidate_qualification':q,'public_spec':spec,'public_view':view,'source_acceptance':accepted}
    op={'version':1,'kind':'publisher-source-transition/1','owner':owner,'controller_runtime':runtime,'project_ids':ids,
        'baseline':old,'target':new,'refs':{k:ref(k,v) for k,v in data.items()},
        'mechanism':{'assets_sha256':a.sha(Path(a.__file__).read_bytes()),'observer_sha256':'8'*64},
        'candidate_source':'/sealed/candidate','artifact_root':'/sealed/artifacts'}
    # Before/candidate embedded refs identify raw bytes, independent of aliases.
    op['refs']['baseline_capture']=capref;op['refs']['public_view']=q['public_view'];op['refs']['public_spec']=q['spec']
    base=copy.deepcopy(public);base['sourceHead']=old_head;base['native_policy'].update(source_head=old_head,source_sha256=pins,
        web_intake=copy.deepcopy(policy['web_intake']));base['codePins']={code:old_pin}
    return op,data,base,{'source_head':old_head,'source_tree':old['tree']}

class AssetTests(unittest.TestCase):
    def test_two_consecutive_epochs_same_mechanism_and_three_ordered_grants(self):
        checksum=hashlib.sha256(Path(a.__file__).read_bytes()).hexdigest()
        first,one,_,_=fixture();derived=a.derive(first,one)
        second,two,_,_=fixture('b'*40,'c'*40,'2'*64,'3'*64)
        # The new baseline is the previous output, including all unknown fields.
        for key in ('config','policy','template'):self.assertEqual(derived[key],two['old_'+key])
        self.assertEqual(first['target'],second['baseline'])
        final=a.derive(second,two)
        for initial,out in [(one,derived),(two,final)]:
            proposed=a.propose_assets(initial['old_config'],initial['old_policy'],initial['old_template'],initial['before'],
                initial['target_manifest'],initial['target_patch']['set_fields']['codePins'],
                policy_path=initial['target_config']['owner_intake_policy']['path'],
                template_path=initial['target_config']['native_review_template']['path'])
            for key in ('config','policy','template'):self.assertEqual(proposed[key],out[key])
            self.assertEqual(proposed['publisher_patch'],out['publisher_patch'])
            grants=out['policy']['new_work']['grants'];self.assertEqual([g['ordinal'] for g in grants],[0,1,2])
            for old,new in zip(initial['old_policy']['new_work']['grants'],grants):
                restored=copy.deepcopy(new);restored['producer']=old['producer'];self.assertEqual(restored,old)
            for key in ('project_contexts','unknown_policy'):self.assertEqual(out['policy'][key],initial['old_policy'][key])
            self.assertEqual(out['policy']['delivery_tail']['unknown_tail'],'keep')
        self.assertEqual(checksum,hashlib.sha256(Path(a.__file__).read_bytes()).hexdigest())

    def test_retained_grant_count_is_data_not_mechanism(self):
        op,data,_,_=fixture(grants=4);self.assertEqual(len(a.derive(op,data)['policy']['new_work']['grants']),4)

    def test_old_template_bound_to_actual_config_before_deriving_targets(self):
        op,data,_,_=fixture()
        original_cfg=copy.deepcopy(data['old_config'])
        data['old_template']['unknown_template']='unrelated-preservation-baseline'
        # Regenerate internally coherent targets from the wrong template, as
        # in GENERIC124-1, leaving actual old config and capture pins intact.
        alternative=copy.deepcopy(original_cfg)
        alternative['native_review_template']['sha256']=a.sha(a.wire(data['old_template']))
        proposed=a.propose_assets(alternative,data['old_policy'],data['old_template'],data['before'],
            data['target_manifest'],data['target_patch']['set_fields']['codePins'],
            policy_path=data['target_config']['owner_intake_policy']['path'],
            template_path=data['target_config']['native_review_template']['path'])
        for key in ('config','policy','template'):
            data['target_'+key]=proposed[key]
            op['refs']['target_'+key]['sha256']=a.sha(a.wire(proposed[key]))
        data['target_patch']=proposed['publisher_patch']
        op['refs']['target_patch']['sha256']=a.sha(a.wire(data['target_patch']))
        op['refs']['old_template']['sha256']=alternative['native_review_template']['sha256']
        self.assertEqual(data['old_config'],original_cfg)
        with self.assertRaisesRegex(a.Refused,'actual_baseline_template_reference_pin'):a.derive(op,data)
        # Keeping the original ref cannot hide a changed in-memory body either.
        op['refs']['old_template']['sha256']=original_cfg['native_review_template']['sha256']
        with self.assertRaisesRegex(a.Refused,'actual_baseline_template_body_pin'):a.derive(op,data)
        with self.assertRaisesRegex(a.Refused,'actual_baseline_template_body_pin'):
            a.propose_assets(original_cfg,data['old_policy'],data['old_template'],data['before'],
                data['target_manifest'],data['target_patch']['set_fields']['codePins'],
                policy_path=data['target_config']['owner_intake_policy']['path'],
                template_path=data['target_config']['native_review_template']['path'])
        for key,value in [('source_head','f'*40),('source_sha256',{'other.py':'f'*64})]:
            op,data,_,_=fixture();data['old_template'][key]=value
            pin=a.sha(a.wire(data['old_template']))
            data['old_config']['native_review_template']['sha256']=pin
            op['refs']['old_template']['sha256']=pin
            with self.subTest(key=key),self.assertRaisesRegex(a.Refused,'actual_baseline_template_source_binding'):
                a.derive(op,data)
        op,data,_,_=fixture();op['refs']['old_template']['path']='/sealed/byte-identical-template-copy.json'
        self.assertEqual(a.derive(op,data)['template'],data['target_template'])

    def test_complete_noop_readonly_and_partial_unknown_refuse_without_repair(self):
        op,data,_,_=fixture();assets=a.derive(op,data)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);path=root/'prepared'
            self.assertEqual(a.materialize(path,assets)['status'],'created-data-only')
            original=(path/'config.json').read_bytes()
            with patch.object(a.os,'open',side_effect=AssertionError('no write')),patch.object(Path,'mkdir',side_effect=AssertionError('no mkdir')):
                self.assertEqual(a.materialize(path,assets)['status'],'reconciled-no-writes')
            (path/'policy.json').unlink()
            with self.assertRaisesRegex(a.Refused,'partial_or_unknown'):a.materialize(path,assets)
            self.assertEqual((path/'config.json').read_bytes(),original)
            self.assertFalse((path/'policy.json').exists())

    def test_wrong_project_role_rights_extra_grant_and_schema_hold(self):
        for kind in ('project','role','rights','grant','schema','acceptance'):
            op,data,_,_=fixture()
            if kind=='project':op['project_ids']=['33333333-3333-4333-8333-333333333333']
            if kind=='role':data['target_policy']['web_intake']['roles']['synthetic-role']['scope'].append('private')
            if kind=='rights':data['target_policy']['new_work']['grants'][0]['rights']='publisher-write'
            if kind=='grant':data['target_policy']['new_work']['grants'].append({})
            if kind=='schema':data['target_policy']['schema']='future-unreviewed-schema/2'
            if kind=='acceptance':data['source_acceptance']['decision']='worker-ready'
            with self.subTest(kind=kind),self.assertRaises(a.Refused):a.derive(op,data)

    def test_wrong_bool_version_or_changed_unknown_field_is_not_preservation(self):
        for change in ('bool-version','unknown-type','missing'):
            op,data,_,_=fixture()
            if change=='bool-version':data['target_config']['version']=True
            if change=='unknown-type':
                data['old_policy']['unknown_policy']['typed']=1
                data['target_policy']['unknown_policy']['typed']=True
            if change=='missing':data['candidate_qualification'].pop('head')
            with self.subTest(change=change),self.assertRaises(a.Refused):a.derive(op,data)

    def test_private_artifact_output_aliases_refuse_before_resolution(self):
        for path in ['/etc/offmenu-publisher/new','/etc/../etc/offmenu-publisher/new','/public//new']:
            with self.subTest(path=path),patch.object(Path,'resolve') as resolve,patch.object(Path,'stat') as stat,\
                 patch.object(a.os,'open') as opened:
                with self.assertRaises(a.Refused):a.materialize(path,{'config':{}})
                for spy in (resolve,stat,opened):spy.assert_not_called()

    def test_changed_controller_headers_need_separate_Root_reviewed_projection(self):
        op,data,_,_=fixture()
        oldref={'path':'/sealed/old-selection.json','sha256':'4'*64};newref={'path':'/sealed/new-selection.json','sha256':'5'*64}
        data['old_config']['native_harness_boundaries']={'existing-unit':oldref}
        data['target_config']['native_harness_boundaries']={'existing-unit':newref}
        op['refs']['old_config']['sha256']=a.sha(a.wire(data['old_config']))
        op['refs']['target_config']['sha256']=a.sha(a.wire(data['target_config']))
        data['before']['files'][2]['sha256']=op['refs']['old_config']['sha256']
        with self.assertRaisesRegex(a.Refused,'Root_reviewed_header_projection_required'):a.derive(op,data)
        projection={'kind':'reviewed-controller-header-projection/1','owner':op['owner'],'baseline':op['baseline'],'target':op['target'],
            'before_config_sha256':op['refs']['old_config']['sha256'],'after_config_sha256':op['refs']['target_config']['sha256'],
            'before':data['old_config']['native_harness_boundaries'],'after':data['target_config']['native_harness_boundaries'],
            'no_history_or_effect_changes':True,'status':'review-only-source-headers-not-installed',
            'independent_review':{'path':'/sealed/review.json','sha256':'7'*64}}
        data['selection_projection']=projection;op['refs']['selection_projection']={'path':'/sealed/projection.json','sha256':a.sha(a.wire(projection))}
        self.assertEqual(a.derive(op,data)['config']['native_harness_boundaries'],{'existing-unit':newref})

    def test_partial_unknown_stage_and_unchanged_source_schema_hold(self):
        op,data,base,closure=fixture()
        closure['source_head']='f'*40
        with self.assertRaisesRegex(a.Refused,'partial_or_unknown_installed_epoch'):
            a.classify_observation(op,data,'baseline',base,closure,'5'*64,'6'*64,data['baseline_capture']['view'])
        op['version']=2
        with self.assertRaisesRegex(a.Refused,'schema_migration_required'):a.derive(op,data)

    def test_opaque_history_qualification_unknowns_and_epoch_survive_projection(self):
        op,data,_,_=fixture();cfg=data['old_config'];new=data['target_config'];ref={'path':'/sealed/selection.json','sha256':'4'*64}
        selection={'binding':{'operation_id':'original-operation'},'context':{'pending_unit_review':{
            'source_head':cfg['source_head'],'source_sha256':cfg['source_sha256']},'publisher_invocation':{'original':'capability'}}}
        fp=lambda value:a.sha(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode())
        original={'config_sha256':'5'*64,'tasks':{'selected-unit':{'native_harness':{'selection_sha256':fp(selection)},
            'native_publication':{'selection':ref},'unknown_effect':'keep'},'retained-unit':{
                'qualification_refs':['54e3','a2','d8','6e'],'typed_origin':{'version':1,'complete':'opaque preserved'}}},
            'intake':{'original':'history'},'cancel':{'keep':True},'native_harness_publisher_invocations':{
                'original-operation':{'selection_sha256':fp(selection),'binding':selection['binding'],
                    'capability':selection['context']['publisher_invocation']}}}
        result=a.state_headers(original,cfg,new,{'selected-unit':{'ref':ref,'record':selection,'target':'/sealed/new-selection.json'}})
        self.assertEqual(result['state_review_only']['tasks']['retained-unit'],original['tasks']['retained-unit'])
        self.assertEqual(result['state_review_only']['tasks']['selected-unit']['unknown_effect'],'keep')
        self.assertEqual(result['state_review_only']['intake'],original['intake'])
        self.assertEqual(result['state_review_only']['cancel'],original['cancel'])
        self.assertEqual(result['selections'][0]['after']['binding'],selection['binding'])
        self.assertEqual(original['tasks']['selected-unit']['native_publication']['selection'],ref)

    def test_unprivileged_cli_fixed_modes_and_reconcile_no_creation(self):
        import native_adoption_publisher_observer as reader
        op,data,_,_=fixture()
        op['mechanism']['observer_sha256']=a.sha(Path(reader.__file__).read_bytes())
        opref={'path':'/sealed/operation.json','sha256':a.sha(a.wire(op))}
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'prepared';stdout=SimpleNamespace(buffer=io.BytesIO())
            op['artifact_root']=str(Path(directory));opref['sha256']=a.sha(a.wire(op))
            with patch.object(reader,'load_operation',return_value=(op,data)),patch.object(sys,'stdout',stdout),patch.object(sys,'stderr',io.StringIO()):
                args=['--operation-ref',json.dumps(opref),'--output-directory',str(path)]
                self.assertEqual(a.main(['reconcile',*args]),2);self.assertFalse(path.exists())
                self.assertEqual(a.main(['prepare',*args]),0)
                self.assertEqual(a.main(['reconcile',*args]),0)
                self.assertEqual(a.main(['prepare','--operation-ref',json.dumps(opref),'--output-directory','/other-project/prepared']),2)
                with patch.object(a.os,'geteuid',return_value=0):self.assertEqual(a.main(['describe','--operation-ref',json.dumps(opref)]),2)
        self.assertIn(b'created-data-only',stdout.buffer.getvalue());self.assertIn(b'reconciled-no-writes',stdout.buffer.getvalue())

    def test_no_revision_or_project_identity_literals_in_mechanism(self):
        import ast
        import native_adoption_publisher_observer as reader
        import re
        for module in (a,reader):
            tree=ast.parse(Path(module.__file__).read_bytes())
            for node in ast.walk(tree):
                if isinstance(node,ast.Constant) and isinstance(node.value,str):
                    self.assertFalse(re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}|[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}',node.value))

    def test_source_packaging_two_actual_temporary_Git_epochs_same_function(self):
        with tempfile.TemporaryDirectory() as directory:
            repo=Path(directory)
            def git(*args):return subprocess.check_output(['git','-C',str(repo),'-c','user.name=Fixture',
                '-c','user.email=fixture@example.invalid','-c','commit.gpgsign=false',*args],stderr=subprocess.PIPE).decode().strip()
            git('init','-b','feature/synthetic')
            worker='tools/delivery/worker.py';capacity='tools/delivery/capacity-policy.json'
            (repo/'tools/delivery').mkdir(parents=True)
            (repo/capacity).write_bytes(b'{"synthetic":"unchanged"}\n')
            epochs=[]
            for i in range(3):
                (repo/worker).write_text('# source only, never executed '+str(i)+'\n')
                git('add','.');git('commit','-qm','synthetic epoch '+str(i))
                epochs.append((git('rev-parse','HEAD'),git('rev-parse','HEAD^{tree}'),a.sha((repo/worker).read_bytes())))
            cap=a.sha((repo/capacity).read_bytes());first_function=a.source_payloads
            for old,new in zip(epochs,epochs[1:]):
                oldcfg={'source_head':old[0],'source_sha256':{worker:old[2]},'policy_sha256':cap}
                newcfg={'source_head':new[0],'source_sha256':{worker:new[2]},'policy_sha256':cap}
                manifest={'base':old[0],'head':new[0],'tree':new[1],'files':{worker:new[2]},
                    'publisher_code_paths':[worker],'operator_consumed_paths':[worker]}
                result=a.source_payloads(repo,manifest,oldcfg,newcfg)
                self.assertEqual(result['delta'][0]['old_sha256'],old[2]);self.assertEqual(result['delta'][0]['new_sha256'],new[2])
                self.assertEqual(result['publisher_code_pins'][worker],new[2]);self.assertIs(a.source_payloads,first_function)

if __name__=='__main__':unittest.main()
