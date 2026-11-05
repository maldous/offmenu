"""Bounded role derivation for the existing qualified intake, never admission.

Root owns the role table. Callers must first qualify the original acquisition,
qualification files and Pool row through the existing owner reader. This module
cross-checks their data; neither a role name nor a producer proposal is authority.
It owns no files, effects, queue, command execution, or retry identities.
"""
import copy
import json
import re
from uuid import UUID

from symphony_capacity import digest, resource_values, valid_branch


class WebIntakeHold(ValueError):
    pass


def need(value, reason):
    if not value:
        raise WebIntakeHold(reason)


def uuid(value):
    try:
        need(isinstance(value,str) and str(UUID(value)) == value, 'web_identity')
    except (ValueError,TypeError,AttributeError):
        raise WebIntakeHold('web_identity') from None


def paths(value, minimum=0, maximum=16):
    need(isinstance(value,list) and minimum <= len(value) <= maximum
        and all(isinstance(v,str) for v in value) and value == sorted(set(value)), 'web_paths')
    for name in value:
        need(re.fullmatch(r'(?:apps/web/(?:src|server)|src|tests/(?:web|edge|compat))/[A-Za-z0-9_./-]+\.(?:js|mjs)',name)
            and all(p and not p.startswith('.') for p in name.split('/')) and len(name) <= 256, 'web_path')


def _proposal_paths(value, minimum, maximum):
    """Proposal order grants no rights; policy paths() remains canonical-strict."""
    need(isinstance(value,list) and minimum <= len(value) <= maximum
        and all(isinstance(v,str) for v in value) and len(set(value)) == len(value), 'web_paths')
    ordered=sorted(value)
    paths(ordered,minimum,maximum)
    return ordered


def proposal_record(raw):
    need(isinstance(raw,str) and len(raw.encode('utf-8')) <= 65536, 'web_proposal_bound')
    def unique(pairs):
        result={}
        for key,value in pairs:
            need(key not in result, 'web_duplicate_proposal_key')
            result[key]=value
        return result
    try:
        return json.loads(raw,object_pairs_hook=unique)
    except json.JSONDecodeError as error:
        raise WebIntakeHold('web_proposal_json') from error


def validate_policy(value):
    need(isinstance(value,dict) and set(value) == {'version','roles'}
        and type(value['version']) is int and value['version'] == 1
        and isinstance(value['roles'],dict) and 1 <= len(value['roles']) <= 16, 'web_policy')
    for name,role in value['roles'].items():
        need(isinstance(name,str) and re.fullmatch(r'[a-z][a-z0-9-]{0,63}',name), 'web_role_name')
        need(isinstance(role,dict) and set(role)-{'contract_impact'} == {'project_id','team_id','allowed_files','test_paths',
            'tap_tests','resources','timeout_seconds','acceptance','rights','producer'}, 'web_role')
        if 'contract_impact' in role:
            _material_descriptor(role['contract_impact'])
        uuid(role['project_id']);uuid(role['team_id'])
        paths(role['allowed_files'],1);paths(role['test_paths'],1,4)
        need(set(role['test_paths']) <= set(role['allowed_files'])
            and all(re.fullmatch(r'tests/(?:web|edge|compat)/[A-Za-z0-9_-]+\.test\.(?:js|mjs)',p) for p in role['test_paths'])
            and type(role['tap_tests']) is int and 1 <= role['tap_tests'] <= 10000, 'web_tests')
        resource_values(role['resources'])
        need(type(role['timeout_seconds']) is int and 1 <= role['timeout_seconds'] <= 600
            and role['rights'] == 'source-only-synthetic', 'web_rights_or_timeout')
        acceptance=role['acceptance']
        need(isinstance(acceptance,list) and 1 <= len(acceptance) <= 7
            and all(isinstance(v,str) and 0 < len(v.strip()) <= 1024 for v in acceptance)
            and len(set(acceptance)) == len(acceptance), 'web_acceptance')
        producer=role['producer']
        need(isinstance(producer,dict) and set(producer) == {'kind','source_path','source_sha256'}
            and producer['kind'] == 'agent' and producer['source_path'] == 'tools/delivery/stokowski_worker.py'
            and isinstance(producer['source_sha256'],str)
            and re.fullmatch('[0-9a-f]{64}',producer['source_sha256']), 'web_producer')
    return copy.deepcopy(value)


def product_source(source):
    """Recheck the selected source projection; acquisition custody stays with140."""
    need(isinstance(source,dict) and set(source) == {'repository','head','tree','branch','checkout','accepted','ref'}, 'web_source')
    accepted=source['accepted'];ref=source['ref']
    need(source['repository'] == 'maldous/offmenu' and valid_branch(source['branch'])
        and all(isinstance(source[k],str) and re.fullmatch('[0-9a-f]{40}',source[k]) for k in ('head','tree'))
        and isinstance(accepted,dict) and set(accepted) == {'branch','head','tree','evidence'}
        and accepted['branch'] == 'develop' and all(accepted[k] == source[k] for k in ('head','tree'))
        and isinstance(ref,dict) and set(ref) == {'path','sha256'}
        and isinstance(ref['path'],str) and ref['path'].startswith('/')
        and isinstance(ref['sha256'],str) and re.fullmatch('[0-9a-f]{64}',ref['sha256']), 'web_accepted_product_source')
    return {k:source[k] for k in ('repository','head','tree','branch')}


def select_role(policy, project_id, team_id, scope, inputs, tests=None, producer=None):
    """Content selects within protected limits; overlapping roles refuse."""
    validate_policy(policy);uuid(project_id);uuid(team_id);paths(scope,1,4);paths(inputs,0,6)
    matches=[]
    for name,role in policy['roles'].items():
        if (role['project_id'] == project_id and role['team_id'] == team_id
            and set(scope + inputs) <= set(role['allowed_files'])
            and set(role['test_paths']) <= set(scope + inputs)
            and len(set(scope + inputs)) <= 6
            and (tests is None or tests == role['test_paths'])
            and (producer is None or producer == role['producer'])):
            matches.append((name,role))
    need(len(matches) == 1, 'web_unique_role_required')
    return matches[0]


def derive_contract(policy, identifier, selection, source, plan, qualification):
    """Pure continuation AFTER the real owner qualification/source reader.

    qualification contains the actual spec/intent/result/output/Pool projection,
    not a boolean qualification assertion. The existing reader must verify its
    immutable file pins and database custody before invoking this function.
    """
    need(isinstance(identifier,str) and re.fullmatch(r'UIF-[1-9][0-9]*',identifier), 'web_issue')
    selected_source=product_source(source)
    need(isinstance(plan,dict) and set(plan) == {'schema','issue_id','source_head','rights','scope',
        'input_paths','purpose','behavior','test_paths'} and plan['schema'] == 'offmenu-owner-web-plan/1', 'web_plan')
    need(plan['rights'] == 'source-only-synthetic' and plan['issue_id'] == selection['issue_id']
        and plan['source_head'] == source['head'] and selection.get('discovery_only') is not True
        and selection['identifier'] == identifier and selection['state'] in ('Todo','In Progress')
        and isinstance(selection.get('dependencies'),list), 'web_eligibility')
    for key in ('purpose','behavior'):
        need(isinstance(plan[key],str) and 0 < len(plan[key].strip()) <= 4096, 'web_plan_text')
    ordered={key:_proposal_paths(plan[key],minimum,maximum)
        for key,minimum,maximum in (('scope',1,4),('input_paths',0,6),('test_paths',1,4))}
    spec,intent,result,output,pool,authority=(qualification[k] for k in ('spec','intent','result','output','pool','authority'))
    binding=intent['binding'];lease=intent['lease']
    need(authority.get('schema') == 'offmenu-intake-authority/1'
        and authority.get('decision') == 'qualification-only'
        and authority['issue'] == identifier and authority['issue_id'] == selection['issue_id']
        and authority['project_id'] == selection['project_id'] and authority['source_head'] == source['head']
        and authority['dependencies'] == [dict(id=v,state='Done') for v in selection['dependencies']]
        and set(plan['scope'] + plan['input_paths']) <= set(authority['accepted_scope'])
        and spec['head'] == source['head'] and spec['branch'] == source['branch']
        and result.get('origin') == 'native-qualification' and result.get('status') == 'succeeded'
        and result.get('exit_code') == 0 and result.get('child_tree_gone') is True
        and result.get('turn_completed') is True and result.get('authority') == 'proposal-only'
        and result.get('lease') == lease == pool['id']
        and pool['status'] == 'finished' and pool['outcome'] == 'succeeded'
        and pool['binding'] == binding and pool['fingerprint'] == digest(binding)
        and binding['head'] == source['head'] and binding['branch'] == source['branch']
        and binding['task_sha256'] == digest(spec) and binding['owner'] == authority['owner']
        and binding['resources'] == spec['resources'] and binding['write_roots'] == [spec['output']]
        and result.get('proposal') == output and output.get('missing_inputs') == []
        and output.get('schema') == 'offmenu-qualification-proposal/1'
        and proposal_record(output['proposal']) == plan, 'web_qualification_binding')
    outcome=selection.get('source_outcome')
    need(isinstance(outcome,dict) and outcome.get('full_issue_contract') is False, 'web_source_only_outcome')
    # The equality above binds the ORIGINAL raw proposal. Only this detached
    # downstream view is canonicalized; retained output/proof hashes stay raw.
    plan=copy.deepcopy(plan)
    plan.update(ordered)
    team_id=outcome.get('team_id')
    name,role=select_role(policy,selection['project_id'],team_id,plan['scope'],
        plan['input_paths'],plan['test_paths'])
    need(set(role['acceptance']) <= set(authority['acceptance']), 'web_qualification_acceptance')
    profile=dict(issue_id=selection['issue_id'],project_id=selection['project_id'],source=selected_source,
        scope=plan['scope'],input_paths=plan['input_paths'],test_paths=role['test_paths'],
        output_paths=plan['scope'],tap_tests=role['tap_tests'])
    contract=dict(issue_id=selection['issue_id'],project_id=selection['project_id'],assignee_id=selection['assignee_id'],
        purpose=plan['purpose'],scope=plan['scope'],input_paths=plan['input_paths'],
        acceptance=['Requested bounded behavior: '+plan['behavior'],*role['acceptance']],
        resources=role['resources'],timeout_seconds=role['timeout_seconds'],dependencies=selection['dependencies'],validation_targets=[],
        source_outcome=outcome,
        prompt='Implement ONLY the approved source-only synthetic JavaScript change. No other paths, data bodies, network, credentials, deployment or self approval. '+json.dumps(plan,sort_keys=True))
    return copy.deepcopy(dict(contract=contract,javascript_profile=profile,role=name,
        role_sha256=digest(role),qualification_sha256=digest(qualification),source_ref=source['ref']))


def constrain_followup(policy, project_id, team_id, candidate, producer):
    """Extra bound after original parent validation/review/publication, no effect."""
    scope=candidate['scope']
    # A follow-up may change only source files; its fixed test files can remain
    # read inputs. Qualification later determines that exact per-unit split.
    validate_policy(policy)
    matches=[]
    for name,role in policy['roles'].items():
        if role['project_id'] == project_id and role['team_id'] == team_id and producer == role['producer']:
            paths(scope,1,4)
            if set(scope) <= set(role['allowed_files']):matches.append((name,role))
    need(len(matches) == 1, 'web_followup_unique_role')
    name,role=matches[0]
    need(candidate['rights'] == role['rights'] and isinstance(candidate['acceptance'],list)
        and set(role['acceptance']) <= set(candidate['acceptance'])
        and isinstance(candidate.get('warrant'),str) and bool(candidate['warrant'].strip()), 'web_followup_limits')
    return dict(role=name,role_sha256=digest(role))


# One Root-selected, independently reviewed semantic contract version. Raw
# pins are checked by the caller's bounded metadata reader; these separate
# canonical pins prevent a parsed-record substitution without assuming JSON
# serialization preserves the original file bytes.
_MATERIAL_AUTHORITY = {
    'contract': ('51e8daac153d91fa21eefc4d7b38158ea645af64a3307fc427a413d099b7830b',
                 '85ecd800cfbbd6b2b299b8e3405ecb155079e383d4dd3e421dfc3ef039738893'),
    'review': ('7c09fe56b11011c761f376f9d264f0cca0bdf31c2cc1db2c9cf392720a8e8da2',
               'cb704a5fde3204464baa7f1350d99490996c600c0b552914c1dd417aeab7da43'),
    'input_binding': ('6376b3f7912d50672f6155f884fc6969d5a53fe25305bc5c4f7061a8429f7504',
                      '7463bf8afea6b5b9b1b177a20632e7d1e6dc0906a72294b3057548e73a19810c'),
}
_MATERIAL_CONSUMERS = {'apps/web/src/model.js','apps/web/src/recipe-review.js'}


def _material_descriptor(value):
    need(type(value) is dict and set(value)=={'version','kind',*_MATERIAL_AUTHORITY}
        and type(value['version']) is int and value['version']==1
        and value['kind']=='optional-ingredient-metadata-v1', 'material_descriptor')
    for name,(raw_pin,_) in _MATERIAL_AUTHORITY.items():
        ref=value[name]
        need(type(ref) is dict and set(ref)=={'path','sha256'} and type(ref['path']) is str
            and ref['path'].startswith('/') and len(ref['path'])<=1024
            and all(p not in ('.','..') for p in ref['path'].split('/'))
            and ref['sha256']==raw_pin, 'material_authority_reference')


def _material_authority(descriptor, authority):
    from native_harness_contract import fingerprint
    _material_descriptor(descriptor)
    need(type(authority) is dict and set(authority)==set(_MATERIAL_AUTHORITY), 'material_authority_records')
    for name,(_,canonical_pin) in _MATERIAL_AUTHORITY.items():
        need(fingerprint(authority[name])==canonical_pin, 'material_semantic_authority')
    contract,review,inputs=(authority[k] for k in ('contract','review','input_binding'))
    need(contract['schema']=='offmenu-source-leaf-contract-preparation/1'
        and contract['runtimeAdmission'] is False
        and review['schemaVersion']=='offmenu-independent-leaf-contract-review/1'
        and review['verdict']=='CONTRACT_ACCEPTED_SCOPED_ONLY' and review['findings']==[]
        and review['reviewedPacket']==descriptor['contract'] and review['reviewedContractId']==contract['id']
        and inputs['schema']=='offmenu-source-leaf-admission-clarification/1'
        and inputs['immutableContract']==descriptor['contract']
        and inputs['review']['sha256']==descriptor['review']['sha256']
        and all(inputs['baseline'][k]==contract['baseline'][k] for k in ('acceptedProduct','tree')),
        'material_authority_crosslink')
    original={p['path']:dict(sha256=p['sha256'],bytes=p['bytes']) for p in contract['sourcePins']}
    need(len(original)==18 and len(contract['sourcePins'])==18
        and [{k:v for k,v in p.items() if k!='verified'} for p in review['sourcePinsVerified']]==contract['sourcePins']
        and all(p['verified'] is True for p in review['sourcePinsVerified']), 'material_original_context')
    selected=inputs['proposedNormalBinding']
    need(len(selected['scope'])==4 and len(selected['input_paths'])==2 and len(selected['test_paths'])==2
        and selected['scope']==sorted(contract['leaf']['proposedWritablePaths'])
        and selected['output_paths']==selected['scope']
        and selected['validation_scope']==sorted(selected['scope']+selected['input_paths'])
        and selected['tap_tests']==contract['validationPlan']['plannedTotalTopLevelTests']==23,
        'material_input_binding')
    return contract,review,inputs,original,selected


def material_contract_alignment(role, identifier, source, details, *, phase, authority,
                                context, candidate=None, validation=None, review=None):
    """Pure phase guard on facts measured by the existing qualified owner.

    authority is {contract,review,input_binding} from actual bounded raw-pin
    readers. context maps all18 paths to measured accepted Git {sha256,bytes}.
    Publication candidate adds its measured context to head/base/tree/branch/
    outputs/checkout. Original caller retains native custody, independence,
    command/output/receipt verification. No app code or I/O runs here.
    """
    descriptor=role.get('contract_impact')
    contract=copy.deepcopy(details['contract'])
    if descriptor is None:
        need(not (_MATERIAL_CONSUMERS & set(contract['scope'])), 'material_semantic_authority_required')
        return None
    need(phase in ('admission','publication'), 'material_phase')
    from native_harness_contract import fingerprint
    from contract_impact import assess_contract_impact,require_contract_alignment,AXES
    from native_harness_adoption import Refused
    original_binding=contract['source_outcome'].pop('contract_alignment',None)
    semantic,semantic_review,inputs,original,selected=_material_authority(descriptor,authority)
    product_source(source)
    need(type(details) is dict and set(details)=={'contract','javascript_profile','role','role_sha256',
        'qualification_sha256','source_ref','qualification_refs','admission'}
        and details['role_sha256']==fingerprint(role) and details['source_ref']==source['ref'], 'material_role_source')
    need(type(context) is dict and set(context)==set(original), 'material_current_context')
    for value in context.values():
        need(type(value) is dict and set(value)=={'sha256','bytes'}
            and type(value['sha256']) is str and re.fullmatch('[0-9a-f]{64}',value['sha256'])
            and type(value['bytes']) is int and 0<=value['bytes']<=1048576, 'material_context_blob')
    readonly={p:v for p,v in original.items() if p not in selected['scope']}
    need(all(context[p]==v for p,v in readonly.items()), 'material_readonly_context_drift')
    profile=details['javascript_profile']
    need(profile['source']=={k:source[k] for k in ('repository','head','tree','branch')}
        and profile['scope']==contract['scope'] and profile['input_paths']==contract['input_paths']
        and profile['issue_id']==contract['issue_id'] and profile['project_id']==contract['project_id'],
        'material_profile_binding')
    # All facts here exist before coding. In particular admission=None versus
    # its later ref, and this binding's own field, never change this identity.
    current=dict(
        schema=dict(kind=descriptor['kind'],version=descriptor['version'],semantics=semantic['fieldContract']),
        source=dict(repository=source['repository'],head=source['head'],tree=source['tree'],branch=source['branch'],
                    acquisition=source['ref'],context=context),
        scope_permissions=dict(project=contract['project_id'],team=contract['source_outcome']['team_id'],
            rights=role['rights'],allowed_files=role['allowed_files'],scope=contract['scope'],inputs=contract['input_paths'],
            full_issue_contract=contract['source_outcome']['full_issue_contract']),
        validation=dict(test_paths=profile['test_paths'],declared_tests=profile['tap_tests'],
            role_test_paths=role['test_paths'],role_declared_tests=role['tap_tests']),
        review_publication=dict(authority=descriptor,scope='contract-review-only',candidate_review='independent-exact-source-required'),
        outputs=dict(paths=profile['output_paths']),
        recovery=dict(issue=identifier,issue_id=contract['issue_id'],qualification=details['qualification_sha256'],
                      qualification_refs=details['qualification_refs'],rules=semantic['recovery']))
    required=copy.deepcopy(current)
    required['scope_permissions'].update(project=role['project_id'],team=role['team_id'],rights='source-only-synthetic',
        allowed_files=selected['validation_scope'],scope=selected['scope'],inputs=selected['input_paths'],full_issue_contract=False)
    required['validation']=dict(test_paths=selected['test_paths'],declared_tests=selected['tap_tests'],
        role_test_paths=selected['test_paths'],role_declared_tests=selected['tap_tests'])
    required['outputs']=dict(paths=selected['output_paths'])
    def guarded(current,required,selected_phase,after_source):
        record_id='web-material-'+selected_phase
        request=dict(version=1,kind='consumed-contract-impact-v1',before_source=semantic['baseline']['acceptedProduct'],
            after_source=after_source,contracts={'optional-ingredient-metadata':dict(before=descriptor['contract']['sha256'],
                after=descriptor['input_binding']['sha256'],axes=sorted(AXES))},records=[dict(id=record_id,issue=identifier,
            owner='native-web-owner',kind='current',phase=selected_phase,reference=descriptor['input_binding'],
            consumes={'optional-ingredient-metadata':descriptor['contract']['sha256']},current=current,required=required)])
        assessment=assess_contract_impact(request)
        receipt=dict(version=1,kind='consumed-contract-alignment-v1',assessment_sha256=fingerprint(assessment),resolutions={})
        try:
            checked=require_contract_alignment(request,receipt,phase=selected_phase,record_ids=[record_id],
                observed={record_id:descriptor['input_binding']['sha256']})
        except Refused as error:
            raise WebIntakeHold('material_contract_alignment_required') from error
        binding=dict(version=1,kind='web-material-contract-alignment-v1',phase=selected_phase,
            request_sha256=fingerprint(request),**checked)
        return dict(request=request,receipt=receipt,binding=binding)
    admission=guarded(current,required,'admission',source['head'])
    if phase=='admission':
        need(candidate is None and validation is None and review is None, 'material_no_future_facts')
        return admission
    need(original_binding==admission['binding'], 'material_original_admission_binding')
    need(type(details['admission']) is dict and set(details['admission'])=={'path','sha256'}, 'material_original_admission')
    need(type(candidate) is dict and set(candidate)=={'checkout','head','base','tree','branch','outputs','context'}
        and candidate['base']==source['head'] and valid_branch(candidate['branch'])
        and all(type(candidate[k]) is str and re.fullmatch('[0-9a-f]{40}',candidate[k]) for k in ('head','base','tree')),
        'material_candidate')
    need(type(candidate['context']) is dict and set(candidate['context'])==set(original)
        and all(candidate['context'][p]==context[p] for p in readonly)
        and type(candidate['outputs']) is dict
        and set(candidate['outputs'])==set(selected['scope']), 'material_candidate_context')
    for value in candidate['context'].values():
        need(type(value) is dict and set(value)=={'sha256','bytes'}
            and type(value['sha256']) is str and re.fullmatch('[0-9a-f]{64}',value['sha256'])
            and type(value['bytes']) is int and 0<=value['bytes']<=1048576, 'material_candidate_blob')
    need(all(type(pin) is str and re.fullmatch('[0-9a-f]{64}',pin) for pin in candidate['outputs'].values()),
        'material_candidate_outputs')
    need(all(candidate['context'][p]['sha256']==pin for p,pin in candidate['outputs'].items()),
        'material_candidate_context')
    need(type(validation) is dict and set(validation)=={'operation_key','receipt'}
        and type(review) is dict and review.get('origin')=='native-readonly-review-v1', 'material_produced_evidence')
    need(type(validation['operation_key']) is str and re.fullmatch('[0-9a-f]{64}',validation['operation_key'])
        and type(validation['receipt']) is dict, 'material_validation')
    receipt=validation['receipt']
    facts={k:candidate[k] for k in ('head','base','tree','branch','outputs')}
    need(all(review['source'].get(k)==v for k,v in facts.items()), 'material_exact_source_review')
    current['source'].update(candidate=facts,context=candidate['context'])
    need(type(review.get('findings')) is list, 'material_review_findings')
    current['validation'].update(operation_key=validation['operation_key'],receipt_sha256=digest(receipt))
    current['review_publication'].update(verdict=review.get('verdict'),finding_count=len(review['findings']),
        findings_sha256=digest(review['findings']),
        receipt=review['receipt'],policy=review['policy'],admission=details['admission'],original_alignment=admission['binding'])
    current['outputs']=dict(paths=sorted(candidate['outputs']),hashes=candidate['outputs'])
    current['recovery'].update(status=receipt.get('status'),stopped=receipt.get('child_tree_gone'),
        reconcile_required=receipt.get('reconcile_required'),exit_code=receipt.get('exit_code'))
    required=copy.deepcopy(current)
    required['review_publication'].update(verdict='accept',finding_count=0,findings_sha256=digest([]))
    required['recovery'].update(status='succeeded',stopped=True,reconcile_required=False,exit_code=0)
    return guarded(current,required,'publication',candidate['head'])
