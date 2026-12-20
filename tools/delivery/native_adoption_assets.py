"""Pure validation/derivation for existing publisher source transitions.

No revision, issue, project, grant count or path-set pins live in this mechanism.
Only an authenticated Root-sealed operation selects its versioned inputs.
"""
import argparse
import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from uuid import UUID

class Refused(ValueError):pass
def need(ok,code):
    if not ok:raise Refused(code)
def wire(value):return json.dumps(value,sort_keys=True,indent=2,allow_nan=False).encode()+b'\n'
def sha(raw):return hashlib.sha256(raw).hexdigest()
def same(a,b):return wire(a)==wire(b)
def unprivileged():
    need(os.getuid()==os.geteuid() and os.geteuid() not in (0,984),'unprivileged_preparation_required')
def fields(value,keys):return type(value)is dict and set(value)==set(keys.split())
def source(value):
    need(fields(value,'head tree') and all(type(x)is str and re.fullmatch('[0-9a-f]{40}',x) for x in value.values()),'source_pair')
    return value

def validate_operation_envelope(operation):
    """Validate only Root-selected canonical V1 common envelope, not readiness.

    Nested schema qualification and phase-specific actual proofs are separate.
    This function never converts earlier plans or supplies missing records.
    """
    need(fields(operation,'version kind operation_id owner project_scope baseline target current_facts target_proposal '
                'source_package source_acceptance impact alignment mechanism_pins artifact_namespace'),
         'canonical_v1_operation_fields')
    need(type(operation['version'])is int and operation['version']==1
         and operation['kind']=='native-adoption-operation-v1','canonical_v1_operation_required')
    for key in ('operation_id','owner'):
        need(type(operation[key])is str and bool(operation[key].strip()),'canonical_v1_identity')
    need(re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}',operation['owner']),'canonical_v1_owner')
    need(re.fullmatch('[0-9a-f]{64}',operation['operation_id']),'canonical_v1_operation_id')
    for key in ('baseline','target'):
        epoch=source(operation[key])
        need(all(value!='0'*40 for value in epoch.values()),'measured_epoch_required')
    validate_project_scope(operation['project_scope'])
    for key in ('current_facts','target_proposal','source_package','source_acceptance','impact','alignment'):
        reference(operation[key])
    pins=operation['mechanism_pins']
    need(fields(pins,'assets publisher_observer consumer_validator validation_settings sealer operator upgrade contract_impact')
         and all(type(v)is str and re.fullmatch('[0-9a-f]{64}',v) for v in pins.values()),'canonical_v1_mechanism_pins')
    namespace=operation['artifact_namespace']
    need(fields(namespace,'root operation_directory'),'canonical_v1_artifact_namespace')
    destination(namespace['root'])
    need(type(namespace['operation_directory'])is str
         and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}',namespace['operation_directory'])
         and namespace['operation_directory'] not in ('.','..'),'canonical_v1_operation_directory')
    return copy.deepcopy(operation)

def validate_project_scope(scope):
    need(fields(scope,'repository projects allowed_paths allowed_outcomes'),'canonical_v1_project_scope')
    need(type(scope['repository'])is str and re.fullmatch('[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',scope['repository']),
         'canonical_v1_repository')
    rows=scope['projects'];need(type(rows)is list and rows,'canonical_v1_projects')
    ids=[]
    for row in rows:
        need(fields(row,'project_id team_id roles'),'canonical_v1_project')
        for key in ('project_id','team_id'):projects([row[key]])
        roles=row['roles'];need(type(roles)is list and roles and all(type(r)is str and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}',r) for r in roles)
                              and len(roles)==len(set(roles)),'canonical_v1_roles')
        ids.append(row['project_id'])
    need(len(ids)==len(set(ids)),'canonical_v1_duplicate_project')
    paths=scope['allowed_paths'];need(type(paths)is list and len(paths)==len(set(paths)),'canonical_v1_paths')
    if paths:pinmap({path:'0'*64 for path in paths})
    outcomes=scope['allowed_outcomes']
    need(type(outcomes)is list and outcomes and set(outcomes)<={'observe','prepare','adopt'}
         and len(outcomes)==len(set(outcomes)),'canonical_v1_outcomes')
    return scope

def validate_phase(phase,operation_ref):
    need(fields(phase,'version kind operation phase proofs') and type(phase['version'])is int
         and phase['version']==1 and phase['kind']=='native-adoption-phase-v1','canonical_v1_phase')
    reference(operation_ref);reference(phase['operation'])
    need(same(phase['operation'],operation_ref),'canonical_v1_same_operation')
    need(phase['phase'] in ('describe','prepare','baseline','prepared','installed','validate','intake','seal','apply','reconcile'),
         'canonical_v1_phase_name')
    proofs=phase['proofs']
    allowed=set('baseline_stage prepared_stage installed_stage stage_capture candidate_qualification consumer_settings python '
                'runtime kernel_before kernel_after installed_seven original_intake attempt activation impact_detection pre_effect_alignment'.split())
    need(type(proofs)is dict and set(proofs)<=allowed,'canonical_v1_proofs')
    for value in proofs.values():reference(value)
    if phase['phase']=='apply':
        need(set('prepared_stage consumer_settings python runtime impact_detection pre_effect_alignment'.split())<=set(proofs),
             'canonical_v1_apply_proofs_required')
    return copy.deepcopy(phase)

_CURRENT_FIELDS={
    'current-facts':'owner observed_at project_scope source configuration policy review_template state selection original_units semantic_consumers authority provenance',
    'configuration':'owner project_scope source source_package policy review_template runtime authority retained_fields',
    'policy':'owner project_scope source new_work roles_profiles review_template authority retained_fields delivery_tail',
    'review-template':'owner project_scope source source_package required_checks original_units authority retained_fields policy_grants_fingerprint',
    'new-work':'grants authority',
    'grant':'id project_id role profile authority permissions source_constraints retained_fields',
    'role-profile':'role project_id profile validation authority retained_fields',
    'delivery-tail':'source review_template_sha256 retained_fields',
    'state':'owner project_scope configuration selected_units whole_state_fingerprint original_observation authority',
    'selection':'owner project_scope configuration state selected_identifiers rows authority',
}

_SEMANTIC_SLOTS=(
    ('current-owner-code-config','owner-code-config'),
    ('owner-policy-new-role-profile-associations','policy-role-profile'),
    ('generic-current-review-template','review-template'),
    ('boundary-current-context-UIF-102','boundary-primary'),
    ('boundary-current-context-UIF-117','boundary-secondary'),
    ('current-state-header','selected-state-header'),
    ('publisher-role-capability','publisher-capability'),
)

def validate_semantic_consumers(rows):
    # These are schema slot labels, never actual selected issue identifiers.
    need(type(rows)is list and len(rows)==len(_SEMANTIC_SLOTS),'canonical_v1_semantic_slots')
    for row,(ident,role) in zip(rows,_SEMANTIC_SLOTS):
        need(fields(row,'id role current required') and (row['id'],row['role'])==(ident,role),
             'canonical_v1_semantic_slot_identity')
        for key in ('current','required'):
            need(fields(row[key],'schema source scope_permissions validation review_publication outputs recovery')
                 and all(type(v)is dict for v in row[key].values()),'canonical_v1_semantic_axes')
    return rows

def canonical_record(value,name):
    """Specific current-record shape checks; no historic record conversion."""
    need(fields(value,'version kind '+_CURRENT_FIELDS[name]) and type(value['version'])is int
         and value['version']==1 and value['kind']=='native-adoption-'+name+'-v1','canonical_v1_'+name)
    return value

def observed_record(ref,name,observed):
    """Pure exact raw-byte lookup; caller supplies independently read bytes."""
    reference(ref);raw=observed.get(ref['path'])
    need(type(raw)is bytes and 0<len(raw)<=16*1024*1024 and sha(raw)==ref['sha256'],'canonical_v1_observed_reference')
    def pairs(rows):
        result={}
        for key,value in rows:
            need(key not in result,'canonical_v1_duplicate_json_key');result[key]=value
        return result
    try:value=json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda _:need(False,'canonical_v1_nonfinite_json'))
    except (UnicodeError,RecursionError,json.JSONDecodeError):raise Refused('canonical_v1_json') from None
    return canonical_record(value,name)

def qualify_current_facts(facts,*,observed):
    """Qualify direct canonical current facts, never parse installed old bodies.

    Raw requirement/authority/original-observation evidence stays opaque. These
    pure checks do not establish Root custody, fresh actual state or permission.
    """
    canonical_record(facts,'current-facts');validate_project_scope(facts['project_scope']);source(facts['source'])
    validate_semantic_consumers(facts['semantic_consumers'])
    provenance=facts['provenance']
    need(fields(provenance,'requirements current_observations construction retained_fact_fingerprint')
         and provenance['construction']=='direct-authoritative-v1','canonical_v1_direct_facts_required')
    for key in ('requirements','current_observations'):
        need(type(provenance[key])is list and provenance[key],'canonical_v1_facts_provenance')
        for ref in provenance[key]:reference(ref)
    reference(facts['authority'])
    records={key:observed_record(facts[key],kind,observed) for key,kind in
             [('configuration','configuration'),('policy','policy'),('review_template','review-template'),
              ('state','state'),('selection','selection')]}
    for value in records.values():
        need(value['owner']==facts['owner'] and same(value['project_scope'],facts['project_scope']),
             'canonical_v1_current_owner_project')
        reference(value['authority'])
    cfg,policy,template,state,selection=(records[k] for k in ('configuration','policy','review_template','state','selection'))
    for value in (cfg,policy,template):need(same(value['source'],facts['source']),'canonical_v1_current_source')
    need(same(cfg['policy'],facts['policy']) and same(cfg['review_template'],facts['review_template'])
         and same(policy['review_template'],facts['review_template']),'canonical_v1_current_template_policy_binding')
    need(same(cfg['source_package'],template['source_package']),'canonical_v1_current_template_package')
    reference(cfg['source_package']);reference(cfg['runtime'])
    need(same(state['configuration'],facts['configuration']) and same(selection['configuration'],facts['configuration'])
         and same(selection['state'],facts['state']),'canonical_v1_current_selection_configuration')
    reference(state['original_observation'])
    work=canonical_record(policy['new_work'],'new-work');reference(work['authority'])
    need(type(work['grants'])is list,'canonical_v1_current_grants')
    ids={row['project_id'] for row in facts['project_scope']['projects']};seen=set()
    for grant in work['grants']:
        canonical_record(grant,'grant')
        need(grant['project_id'] in ids and grant['id'] not in seen,'canonical_v1_current_grant_scope')
        seen.add(grant['id']);reference(grant['authority']);reference(grant['source_constraints'])
        need(type(grant['retained_fields'])is dict and type(grant['permissions'])is list and grant['permissions'],
             'canonical_v1_current_grant_fields')
    need(type(policy['roles_profiles'])is list,'canonical_v1_current_roles')
    for role in policy['roles_profiles']:
        canonical_record(role,'role-profile');need(role['project_id'] in ids,'canonical_v1_current_role_scope')
        reference(role['authority']);reference(role['validation'])
    need(template['policy_grants_fingerprint']==sha(wire(work['grants'])),'canonical_v1_current_template_grants')
    tail=canonical_record(policy['delivery_tail'],'delivery-tail')
    need(same(tail['source'],facts['source']) and tail['review_template_sha256']==facts['review_template']['sha256'],
         'canonical_v1_current_tail_template')
    need(same(state['selected_units'],facts['original_units']) and same(template['original_units'],facts['original_units']),
         'canonical_v1_original_units_preserved')
    return copy.deepcopy(records)
def projects(value):
    need(type(value)is list and value and value==sorted(set(value)),'project_scope')
    for item in value:
        try:need(str(UUID(item))==item,'project_scope')
        except (TypeError,ValueError):raise Refused('project_scope') from None
    return value
def pinmap(value):
    need(type(value)is dict and value,'source_pin_map')
    for path,pin in value.items():
        need(type(path)is str and not path.startswith('/') and '\\' not in path
             and not any(ord(c)<32 for c in path)
             and all(p not in ('','.','..') for p in path.split('/'))
             and type(pin)is str and re.fullmatch('[0-9a-f]{64}',pin),'source_pin_map')
    return value
def destination(value):
    need(type(value)is str and value.startswith('/') and not value.startswith('//') and '\\' not in value
         and not any(ord(c)<32 for c in value)
         and all(p not in ('','.','..') for p in value.split('/')[1:]),'destination_syntax')
    path=Path(value)
    need(not any(path.is_relative_to(Path(p)) for p in ('/etc/offmenu-publisher','/var/lib/offmenu-publisher','/opt/offmenu-publisher')),
         'private_metadata_destination_forbidden')
    return path
def reference(value):
    need(fields(value,'path sha256') and type(value['sha256'])is str
         and re.fullmatch('[0-9a-f]{64}',value['sha256']),'reference_schema')
    destination(value['path']);return value

def rebind_producers(value,oldpins,newpins):
    result=copy.deepcopy(value)
    producer=result.get('producer')
    if producer is not None:
        need(type(producer)is dict and producer.get('kind')=='agent','producer_schema_migration_required')
        path=producer.get('source_path')
        need(path in oldpins and path in newpins and producer.get('source_sha256')==oldpins[path],'producer_source_binding')
        producer['source_sha256']=newpins[path]
    return result

def baseline_template(cfg,template):
    # Maintained templates use wire() bytes. Bind the whole preservation body,
    # not just its source fields; sealed copies may have a different path.
    need(sha(wire(template))==cfg['native_review_template']['sha256'],
         'actual_baseline_template_body_pin')
    need(template['source_head']==cfg['source_head']
         and same(template['source_sha256'],cfg['source_sha256']),
         'actual_baseline_template_source_binding')

def propose_assets(cfg,policy,template,before,manifest,code_pins,*,policy_path,template_path,controller_boundaries=None):
    """Derive four unqualified DATA proposals from versioned before/target data.

    This pure API is useful before candidate qualification exists. It grants no
    source acceptance, Root custody, installed state or effect authority. Final
    derive()/observer still require the Root-sealed complete operation and actual
    candidate receipt. Paths/pins are operation data, never mechanism edits.
    """
    baseline_template(cfg,template)
    oldpins=pinmap(cfg['source_sha256']);head=manifest['head']
    need(before['source_head']==cfg['source_head']==policy['source_head']
         and manifest['base']==cfg['source_head'],'proposal_baseline_identity')
    source({'head':head,'tree':manifest['tree']})
    need(policy.get('schema')=='offmenu-owner-policy-intake/1' and policy.get('new_work',{}).get('version')==2,
         'proposal_schema_migration_required')
    additions=manifest['current_source_pin_additions']
    need(type(additions)is list and len(additions)==len(set(additions)) and not set(additions)&set(oldpins),
         'proposal_source_additions')
    need(all(path in manifest['files'] for path in additions),'proposal_new_source_pin')
    newpins={path:manifest['files'].get(path,oldpins.get(path)) for path in sorted(set(oldpins)|set(additions))}
    pinmap(newpins);pinmap(code_pins)
    need(set(code_pins)==set(manifest['publisher_code_paths']),'proposal_publisher_code_paths')
    for path,pin in code_pins.items():
        if path in manifest['files']:need(pin==manifest['files'][path],'proposal_changed_code_pin')
    need(destination(policy_path).parent==destination(cfg['owner_intake_policy']['path']).parent
         and destination(template_path).parent==destination(cfg['native_review_template']['path']).parent,'proposal_destinations')
    ntemplate=copy.deepcopy(template);ntemplate.update(source_head=head,source_sha256=newpins)
    npolicy=copy.deepcopy(policy);npolicy['source_head']=head
    npolicy['new_work']['grants']=[rebind_producers(g,oldpins,newpins) for g in policy['new_work']['grants']]
    if 'web_intake' in policy:
        need(policy['web_intake'].get('version')==1,'role_schema_migration_required')
        npolicy['web_intake']['roles']={k:rebind_producers(v,oldpins,newpins) for k,v in policy['web_intake']['roles'].items()}
    npolicy['delivery_tail'].update(source_head=head,review_template_sha256=sha(wire(ntemplate)))
    ncfg=copy.deepcopy(cfg);ncfg.update(source_head=head,source_sha256=newpins,
        native_review_template={'path':template_path,'sha256':sha(wire(ntemplate))},
        owner_intake_policy={'path':policy_path,'sha256':sha(wire(npolicy))})
    if controller_boundaries is not None:ncfg['native_harness_boundaries']=copy.deepcopy(controller_boundaries)
    paths=manifest['publisher_owner_source_paths']
    need(paths==sorted(set(paths)) and set(paths)<=set(newpins),'proposal_publisher_source_paths')
    pins={r['path']:r['sha256'] for r in before['files']}
    fields={'sourceHead':head,'codePins':copy.deepcopy(code_pins),'native_policy.source_head':head,
        'native_policy.source_sha256':{p:newpins[p] for p in paths}}
    if 'web_intake' in policy:fields['native_policy.web_intake']=copy.deepcopy(npolicy['web_intake'])
    patch={'before_sha256':pins['/etc/offmenu-publisher/config.json'],
        'closure_before_sha256':pins['/opt/offmenu-publisher/native-harness-closure.json'],
        'set_fields':fields,'preserve_all_other_fields':True,'reject_per_issue_grants':True}
    return {'config':ncfg,'policy':npolicy,'template':ntemplate,'publisher_patch':patch}

def _derive(operation,data):
    """Validate immutable inputs and derive data assets, never dispatch effects."""
    need(fields(operation,'version kind owner controller_runtime project_ids baseline target refs mechanism candidate_source artifact_root'),'operation_fields')
    need(type(operation['version'])is int and operation['version']==1
         and operation['kind']=='publisher-source-transition/1','operation_schema_migration_required')
    old=source(operation['baseline']);new=source(operation['target']);need(old!=new,'successor_required')
    ids=projects(operation['project_ids']);owner=operation['owner'];runtime=operation['controller_runtime']
    need(type(owner)is str and owner.strip() and type(runtime)is str and runtime.startswith('/'),'owner_runtime')
    destination(operation['artifact_root']);destination(operation['candidate_source'])
    required={'baseline_capture','before','old_config','old_policy','old_template','target_config','target_policy',
              'target_template','target_patch','target_manifest','candidate_qualification','public_spec','public_view','source_acceptance'}
    need(required<=set(data)<=required|{'selection_projection'},'operation_input_set')
    cap=data['baseline_capture'];before=data['before'];cfg=data['old_config'];policy=data['old_policy']
    ncfg=data['target_config'];npolicy=data['target_policy'];template=data['target_template'];patch=data['target_patch']
    manifest=data['target_manifest'];q=data['candidate_qualification'];spec=data['public_spec'];view=data['public_view']
    accepted=data['source_acceptance'];meta=cap['metadata'];oldview=cap['view']
    need(set(oldview)==({'schema','owner','controller_runtime','source','profiles'}
         | ({'web_intake'} if 'web_intake' in policy else set()))
         and oldview['schema']=='offmenu-native-publication-capabilities/1','safe_view_schema_migration_required')
    need(accepted.get('kind')=='reviewed-source-acceptance/1' and accepted.get('decision')=='accepted-source-only'
         and accepted.get('owner')==owner and accepted.get('source')==new
         and accepted.get('project_ids')==ids and accepted.get('independent_review') and accepted.get('author_result'),
         'Root_reviewed_source_acceptance_required')
    need(accepted.get('source_manifest_sha256')==operation['refs']['target_manifest']['sha256'],
         'accepted_source_manifest_pin')
    reference(accepted['author_result']);reference(accepted['independent_review'])
    need(type(cfg.get('version'))is int and type(ncfg.get('version'))is int and cfg['version']==ncfg['version']==1
         and policy.get('schema')==npolicy.get('schema')=='offmenu-owner-policy-intake/1'
         and policy.get('new_work',{}).get('version')==2,'input_schema_migration_required')
    need(cap.get('stage')=='installed' and cap.get('uid')==984 and meta.get('actual_uid_gid')==[984,976]
         and meta.get('qualification')=='actual-installed-closure'
         and meta.get('source_head')==meta.get('loader_source_head')==old['head']
         and meta.get('source_tree')==meta.get('loader_source_tree')==old['tree'],'installed_baseline_required')
    need(before['source_head']==old['head'] and before['source_tree']==old['tree']
         and before['capture']['sha256']==operation['refs']['baseline_capture']['sha256'],'before_capture_identity')
    need(cfg['source_head']==policy['source_head']==oldview['source']['head']==old['head']
         and cfg['owner']==policy['owner']==oldview['owner']==owner
         and oldview['controller_runtime']==runtime and meta['publisher_project_ids']==ids,'wrong_owner_project_baseline')
    need(operation['refs']['old_template']['sha256']==cfg['native_review_template']['sha256'],
         'actual_baseline_template_reference_pin')
    baseline_template(cfg,data['old_template'])
    oldpins=pinmap(cfg['source_sha256']);newpins=pinmap(ncfg['source_sha256'])
    need(oldview['source']['sha256'] and all(oldpins.get(k)==v for k,v in oldview['source']['sha256'].items()),
         'baseline_publisher_current_source_closure')
    for key in ('owner_intake_policy','native_review_template'):
        need(destination(ncfg[key]['path']).parent==destination(cfg[key]['path']).parent,'metadata_destination_boundary')
    additions=manifest['current_source_pin_additions']
    need(type(additions)is list and len(additions)==len(set(additions))
         and set(newpins)==set(oldpins)|set(additions) and not set(additions)&set(oldpins),
         'consumed_source_closure_only')
    need(manifest['head']==new['head'] and manifest['tree']==new['tree']
         and all(path in manifest['files'] for path in additions),'target_manifest_identity')
    for path,pin in newpins.items():
        need(pin==manifest['files'].get(path,oldpins.get(path)),'target_current_source_pin')
    proposed=propose_assets(cfg,policy,data['old_template'],before,manifest,patch['set_fields']['codePins'],
        policy_path=ncfg['owner_intake_policy']['path'],template_path=ncfg['native_review_template']['path'],
        controller_boundaries=ncfg.get('native_harness_boundaries'))
    if not same(cfg.get('native_harness_boundaries',{}),ncfg.get('native_harness_boundaries',{})):
        projection=data.get('selection_projection',{})
        need(projection.get('kind')=='reviewed-controller-header-projection/1'
             and projection.get('owner')==owner and projection.get('baseline')==old and projection.get('target')==new
             and projection.get('before_config_sha256')==operation['refs']['old_config']['sha256']
             and projection.get('after_config_sha256')==operation['refs']['target_config']['sha256']
             and same(projection.get('before'),cfg.get('native_harness_boundaries',{}))
             and same(projection.get('after'),ncfg.get('native_harness_boundaries',{}))
             and projection.get('no_history_or_effect_changes') is True
             and projection.get('status')=='review-only-source-headers-not-installed' and projection.get('independent_review'),
             'Root_reviewed_header_projection_required')
        need(set(projection['before'])==set(projection['after']),'no_new_unit_boundary')
        reference(projection['independent_review'])
        for ident,oldref in projection['before'].items():
            newref=projection['after'][ident]
            need(destination(oldref['path']).parent==destination(newref['path']).parent
                 and type(newref.get('sha256'))is str and re.fullmatch('[0-9a-f]{64}',newref['sha256']),
                 'selection_header_reference_boundary')
    expected_template=proposed['template'];expected_policy=proposed['policy'];expected_cfg=proposed['config']
    need(same(template,expected_template),'review_template_source_only')
    need(same(npolicy,expected_policy),'grants_roles_policy_preservation')
    need(same(ncfg,expected_cfg),'config_only_source_template_policy_no_widening')
    need(projects(q['publisher_project_ids'])==ids and q['actual_uid_gid']==[984,976]
         and q['status']=='ACTUAL_UID984_CANDIDATE_PUBLIC_POLICY_QUALIFIED_NOT_INSTALLED'
         and q['old_source_head']==old['head'] and q['head']==new['head'] and q['tree']==new['tree']
         and q['public_view']['sha256']==operation['refs']['public_view']['sha256']
         and q['spec']['sha256']==operation['refs']['public_spec']['sha256'],'candidate_qualification_identity')
    beforepins={r['path']:r['sha256'] for r in before['files']}
    need(len(beforepins)==len(before['files'])==4 and set(beforepins)=={
        '/etc/offmenu-publisher/config.json','/opt/offmenu-publisher/native-harness-closure.json',
        '/etc/offmenu-stokowski-current/current.json','/etc/offmenu-stokowski-current/binding.json'}
         and beforepins['/etc/offmenu-stokowski-current/current.json']==operation['refs']['old_config']['sha256']
         and cfg['owner_intake_policy']['sha256']==operation['refs']['old_policy']['sha256'], 'before_pin_set')
    need(spec['installed_before_head']==old['head'] and spec['head']==new['head'] and spec['tree']==new['tree']
         and spec['installed_baseline']['sha256']==operation['refs']['baseline_capture']['sha256']
         and spec['old_publisher_config_sha256']==patch['before_sha256']
         and spec['old_publisher_closure_sha256']==patch['closure_before_sha256'], 'public_spec_before_binding')
    need(patch['before_sha256']==beforepins['/etc/offmenu-publisher/config.json']
         and patch['closure_before_sha256']==beforepins['/opt/offmenu-publisher/native-harness-closure.json'], 'patch_before_hashes')
    target=spec['public_config'];need(fields(target,'version logicalOwner sourceHead native_policy'),'public_config_fields')
    p=target['native_policy'];ppaths=manifest['publisher_owner_source_paths'];codepaths=manifest['publisher_code_paths']
    need(ppaths==sorted(set(ppaths)) and set(oldview['source']['sha256'])<=set(ppaths)<=set(newpins)
         and q['publisher_owner_source_paths']==ppaths,'publisher_source_closure')
    need(codepaths==sorted(set(codepaths)) and set(meta['publisher_code_paths'])<=set(codepaths)
         and q['publisher_code_paths']==codepaths,'publisher_code_closure')
    need(projects(p['project_ids'])==ids and p['owner']==owner and p['controller_runtime']==runtime
         and p['owner_python_sha256']==meta['owner_python_sha256']==q['owner_python_sha256'], 'wrong_owner_project_target')
    need(target['sourceHead']==p['source_head']==new['head']
         and p['source_sha256']=={k:newpins[k] for k in ppaths}
         and same(p['profiles'],oldview['profiles']),'target_source_profiles')
    if 'web_intake' in expected_policy:need(same(p['web_intake'],expected_policy['web_intake']),'target_role')
    expected_view=copy.deepcopy(oldview);expected_view['source']={'head':new['head'],'sha256':copy.deepcopy(p['source_sha256'])}
    if 'web_intake' in expected_policy:expected_view['web_intake']=copy.deepcopy(expected_policy['web_intake'])
    need(same(view,expected_view),'exact_safe_public_view')
    desired={'sourceHead':new['head'],'codePins':patch['set_fields']['codePins'],
             'native_policy.source_head':new['head'],'native_policy.source_sha256':p['source_sha256']}
    if 'web_intake' in expected_policy:desired['native_policy.web_intake']=expected_policy['web_intake']
    need(patch['set_fields']==desired and set(desired['codePins'])==set(codepaths)
         and patch['preserve_all_other_fields'] is True and patch['reject_per_issue_grants'] is True,'bounded_source_patch')
    pinmap(desired['codePins'])
    return {'config':expected_cfg,'policy':expected_policy,'template':expected_template,'publisher_patch':copy.deepcopy(patch)}

def derive(operation,data):
    try:return _derive(operation,data)
    except (KeyError,TypeError,IndexError):raise Refused('operation_input_shape_or_schema') from None

def source_payloads(repository,manifest,oldcfg,newcfg,*,installed_source=None):
    """Unprivileged immutable Git-object packaging, never target execution.

    Returns the existing delta/source/operator metadata shapes for the Root
    sealer. Exact changed paths, all consumed hashes and tree are verified;
    working-tree files, network acquisition and mutable branch following are not
    used. This is a closed subset archive, not a new full-project acceptance.
    """
    unprivileged()
    repo=destination(os.fspath(repository));need(repo==repo.resolve(),'canonical_repository')
    old=oldcfg['source_head'];head=manifest['head'];source({'head':head,'tree':manifest['tree']})
    need(manifest['base']==old and newcfg['source_head']==head,'source_pack_epoch')
    environment={k:v for k,v in os.environ.items() if not k.startswith('GIT_')}
    environment.update(GIT_OPTIONAL_LOCKS='0',GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL='/dev/null',GIT_CONFIG_COUNT='0')
    def git(*args):
        return subprocess.check_output(['git','-c','core.fsmonitor=false','-c','core.hooksPath=/dev/null','-C',str(repo),*args],
            env=environment,stderr=subprocess.PIPE,timeout=30)
    need(git('rev-parse',head+'^{tree}').decode().strip()==manifest['tree'],'source_pack_tree')
    git('merge-base','--is-ancestor',old,head)
    changed=git('diff','--name-only',old,head).decode().splitlines()
    need(set(changed)==set(manifest['files']),'source_pack_exact_delta')
    pinmap(manifest['files']);pinmap(newcfg['source_sha256'])
    names=set(changed)|set(newcfg['source_sha256'])|set(manifest['publisher_code_paths'])|set(manifest.get('operator_consumed_paths',[]))
    names.add('tools/delivery/capacity-policy.json')
    pinmap({n:'0'*64 for n in names})
    blobs={};entries={}
    for name in sorted(names):
        parts=git('ls-tree',head,'--',name).split()
        need(parts[:2] in ([b'100644',b'blob'],[b'100755',b'blob']),'source_pack_regular_git_blob')
        need(int(git('cat-file','-s',head+':'+name))<=16*1024*1024,'source_blob_bound')
        raw=git('show',head+':'+name);need(len(raw)<=16*1024*1024,'source_blob_bound')
        pin=sha(raw)
        if name in manifest['files']:need(pin==manifest['files'][name],'source_pack_delta_pin')
        if name in newcfg['source_sha256']:need(pin==newcfg['source_sha256'][name],'source_pack_consumed_pin')
        blobs[name]=raw;entries[name]={'sha256':pin,'bytes':len(raw),'data':base64.b64encode(raw).decode()}
    need(sha(blobs['tools/delivery/capacity-policy.json'])==oldcfg['policy_sha256']==newcfg['policy_sha256'],
         'no_unqualified_capacity_migration')
    installed=destination(os.fspath(installed_source)) if installed_source is not None else None
    delta=[]
    for name in changed:
        prior_entry=git('ls-tree',old,'--',name).split()
        need(not prior_entry or prior_entry[:2] in ([b'100644',b'blob'],[b'100755',b'blob']), 'source_type_migration_required')
        prior=git('show',old+':'+name) if prior_entry else None
        if installed is not None:
            path=installed/name
            if prior is None:need(not path.exists(),'new_installed_source_must_be_absent')
            else:need(path==path.resolve() and path.is_file() and path.read_bytes()==prior,'actual_installed_source_before')
        delta.append({'path':name,'old_sha256':sha(prior) if prior is not None else None,
            'new_sha256':sha(blobs[name]),'data':base64.b64encode(blobs[name]).decode()})
    return {'delta':delta,'source_files':entries,
        'operator_source_pins':{n:entries[n]['sha256'] for n in manifest.get('operator_consumed_paths',[])},
        'publisher_code_pins':{n:entries[n]['sha256'] for n in manifest['publisher_code_paths']},
        'head':head,'tree':manifest['tree'],'base':old,'status':'source-data-only-not-installed'}

def state_headers(original,oldcfg,newcfg,selected_records):
    """Reversible metadata projection; callers must never install a cached state.

    No intake/lease/operation/history/qualification body is rewritten. Each
    selected record carries its existing ref/body and Root-selected new path.
    Fresh actual-state qualification remains the operator's responsibility.
    """
    state=copy.deepcopy(original);cfg=copy.deepcopy(newcfg);rows=[]
    for ident,item in selected_records.items():
        need(ident in state['tasks'],'selection_owner_missing')
        before=item['record'];after=copy.deepcopy(before)
        ctx=after.get('context',{}).get('pending_unit_review')
        if ctx is None:continue
        need(ctx['source_head']==oldcfg['source_head'] and ctx['source_sha256']==oldcfg['source_sha256'], 'selection_source_binding')
        ctx.update(source_head=cfg['source_head'],source_sha256=copy.deepcopy(cfg['source_sha256']))
        fingerprint=lambda v:sha(json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode())
        oldfp,newfp=fingerprint(before),fingerprint(after)
        task=state['tasks'][ident]
        need(task['native_harness']['selection_sha256']==oldfp,'selection_header')
        path=item['target'];need(destination(path).parent==destination(item['ref']['path']).parent,'selection_target')
        ref={'path':path,'sha256':sha(wire(after))}
        existing=oldcfg.get('native_harness_boundaries',{}).get(ident,task.get('native_publication',{}).get('selection'))
        need(existing==item['ref'],'original_selection_ref')
        task['native_harness']['selection_sha256']=newfp
        if ident in oldcfg.get('native_harness_boundaries',{}):cfg['native_harness_boundaries'][ident]=ref
        else:task['native_publication']['selection']=ref
        key=before['binding']['operation_id'];epoch=state.get('native_harness_publisher_invocations',{}).get(key)
        if epoch:
            need(epoch['selection_sha256']==oldfp and epoch['binding']==before['binding']
                 and epoch['capability']==before['context']['publisher_invocation'],'unknown_epoch_binding')
            epoch['selection_sha256']=newfp
        rows.append({'identifier':ident,'before':item['ref'],'old_fingerprint':oldfp,'new_fingerprint':newfp,'after':after,'after_ref':ref})
    state['config_sha256']=sha(wire(cfg));reverse=copy.deepcopy(state)
    reverse['config_sha256']=original['config_sha256']
    for row in rows:
        ident=row['identifier'];reverse['tasks'][ident]['native_harness']['selection_sha256']=row['old_fingerprint']
        if ident not in oldcfg.get('native_harness_boundaries',{}):reverse['tasks'][ident]['native_publication']['selection']=row['before']
        key=row['after']['binding']['operation_id'];epoch=reverse.get('native_harness_publisher_invocations',{}).get(key)
        if epoch:epoch['selection_sha256']=row['old_fingerprint']
    need(same(reverse,original),'history_or_unknown_state_changed')
    return {'config':cfg,'state_review_only':state,'selections':rows}

def materialize(directory,assets):
    """Create once, or reconcile exact completed artifacts without any write.

    The directory is an existing preparation artifact location, not a job or
    controller journal. Partial/extra/aliased/drifted output requires its owner;
    no repair, overwrite, resumed effect or deletion occurs here.
    """
    unprivileged();directory=destination(os.fspath(directory))
    need(directory.is_absolute() and directory==directory.resolve(),'artifact_path')
    need(directory.parent.stat().st_uid==os.getuid() and not directory.parent.stat().st_mode&0o022,'owned_artifact_parent')
    expected={name+'.json':wire(value) for name,value in sorted(assets.items())}
    need(expected and all(re.fullmatch(r'[a-z_]+\.json',n) for n in expected),'artifact_names')
    if directory.exists():
        info=directory.lstat()
        need(stat.S_ISDIR(info.st_mode) and info.st_uid==os.getuid() and not directory.is_symlink()
             and stat.S_IMODE(info.st_mode)==0o700 and set(os.listdir(directory))==set(expected), 'partial_or_unknown_artifacts')
        for name,raw in expected.items():
            path=directory/name;info=path.lstat()
            need(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and stat.S_IMODE(info.st_mode)==0o600
                 and path.read_bytes()==raw,'artifact_drift_requires_owner')
        return {'status':'reconciled-no-writes','files':{n:sha(v) for n,v in expected.items()}}
    directory.mkdir(mode=0o700)
    for name,raw in expected.items():
        fd=os.open(directory/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'wb') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
    return {'status':'created-data-only','files':{n:sha(v) for n,v in expected.items()}}

def main(argv=None):
    """Unprivileged preparation CLI only; never a Root trampoline.

    prepare/reconcile derive the same four existing typed assets. describe
    prints only identities and output hashes. No target code or private loader
    is invoked. The operator owns any later effect and fresh-state rederivation.
    """
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('prepare','reconcile','describe'))
    parser.add_argument('--operation-ref',required=True,help='JSON {path,sha256} for Root-sealed operation')
    parser.add_argument('--output-directory')
    args=parser.parse_args(argv)
    try:
        unprivileged()
        import native_adoption_publisher_observer as reader
        operation,data=reader.load_operation(json.loads(args.operation_ref))
        need(operation['mechanism']['assets_sha256']==sha(Path(__file__).read_bytes())
             and operation['mechanism']['observer_sha256']==sha(Path(reader.__file__).read_bytes()),'mechanism_source_version')
        result=derive(operation,data)
        if args.mode=='describe':status={'status':'described-no-writes','expected_files':{k:sha(wire(v)) for k,v in result.items()}}
        else:
            need(args.output_directory is not None,'owned_output_directory_required')
            reader.metadata_path(args.output_directory)
            need(destination(args.output_directory).is_relative_to(destination(operation['artifact_root'])),'project_artifact_namespace')
            if args.mode=='reconcile':need(Path(args.output_directory).exists(),'missing_artifacts_no_replay')
            status=materialize(Path(args.output_directory),result)
            status['files']={name[:-5]:{'path':str(Path(args.output_directory)/name),'sha256':pin}
                             for name,pin in status['files'].items()}
        status.update(actual_source=operation['baseline']['head'],actual_tree=operation['baseline']['tree'],
            head=operation['target']['head'],tree=operation['target']['tree'],adoption_alignment=None,
            authority='data-only; no installation/admission',operation_ref=json.loads(args.operation_ref))
        status.update(current=operation['refs']['old_config'],actual_manifest=operation['refs']['target_manifest'],
            actual_installed_before={'source':operation['refs']['before'],
                'pins':{r['path']:r['sha256'] for r in data['before']['files']}},
            actual_old_publisher={'source':operation['refs']['baseline_capture']},
            uid984_qualification_receipt=operation['refs']['candidate_qualification'],
            qualified_candidate_public_view=operation['refs']['public_view'],
            policy_target=result['config']['owner_intake_policy']['path'],
            template_target=result['config']['native_review_template']['path'])
        sys.stdout.buffer.write(wire(status));return 0
    except Exception:
        sys.stderr.write('native adoption preparation refused; preserve original artifacts\n');return 2
if __name__=='__main__':raise SystemExit(main())

def validate_installed(operation,data,stage,base,closure,config_pin,closure_pin):
    derive(operation,data)
    need(stage in ('baseline','prepared','installed'),'stage')
    old,new=operation['baseline'],operation['target'];expected=new if stage=='installed' else old
    p=base['native_policy'];target=data['public_spec']['public_config']['native_policy']
    need(base['sourceHead']==p['source_head']==closure['source_head']==expected['head']
         and closure['source_tree']==expected['tree'],'partial_or_unknown_installed_epoch')
    need(all(p[k]==target[k] for k in ('owner','project_ids','controller_runtime','owner_python_sha256',
        'project_source','automatic_integration_enabled')),'actual_owner_project_authority')
    actual_view=data['public_view'] if stage=='installed' else data['baseline_capture']['view']
    need(p['source_sha256']==actual_view['source']['sha256'] and p['profiles']==actual_view['profiles'],
         'actual_installed_source_profiles')
    if 'web_intake' in actual_view:need(p['web_intake']==actual_view['web_intake'],'actual_installed_role')
    if stage!='installed':
        need(config_pin==data['target_patch']['before_sha256'] and closure_pin==data['target_patch']['closure_before_sha256'],
             'actual_baseline_pin_mismatch')
    else:need(base['codePins']==data['target_patch']['set_fields']['codePins'],'installed_code_pins')
    if stage!='installed':
        for path,pin in data['target_patch']['set_fields']['codePins'].items():
            need(pin==data['target_manifest']['files'].get(path,base['codePins'].get(path)),'actual_before_to_target_code_pin')
    return expected


def classify_observation(operation,data,stage,base,closure,config_pin,closure_pin,view):
    """Read-only reconciliation; never repair or retry an unknown effect."""
    expected=validate_installed(operation,data,stage,base,closure,config_pin,closure_pin)
    old,new=operation['baseline'],operation['target'];p=base['native_policy']
    expected_view=data['baseline_capture']['view'] if stage=='baseline' else data['public_view']
    need(same(view,expected_view),'actual_stage_view')
    return {'stage':stage,'head':new['head'],'tree':new['tree'],'view':copy.deepcopy(view),
        'metadata':{'source_head':old['head'] if stage=='baseline' else new['head'],
            'source_tree':old['tree'] if stage=='baseline' else new['tree'],
            'loader_source_head':expected['head'],'loader_source_tree':expected['tree'],
            'actual_uid_gid':[984,976],'publisher_code_paths':sorted(base['codePins']),
            'publisher_project_ids':sorted(p['project_ids']),'owner_python_sha256':p['owner_python_sha256'],
            'qualification':'candidate-not-installed' if stage=='prepared' else 'actual-installed-closure'}}
