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
        need(isinstance(role,dict) and set(role) == {'project_id','team_id','allowed_files','test_paths',
            'tap_tests','resources','timeout_seconds','acceptance','rights','producer'}, 'web_role')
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
