"""Direct canonical V1 data validation and UID1000 read-only preparation.

propose() is pure: caller-supplied observed raw bytes, no filesystem/actors.
prepare() reads only bounded Root metadata, sealed staged copies and fixed
nonsecret owner binding/kernel metadata. It never writes or grants authority.
"""
import sys
if __name__=='__main__' and not (sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode):
    sys.stderr.write('Refused: isolated_stdlib_Python_required\n');sys.exit(2)

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import stat

LIMIT=16*1024*1024
MAX_TOTAL=256*1024*1024
MAX_DEPTH=64
CURRENT_BINDING='/etc/offmenu-stokowski-current/binding.json'
CURRENT_CONFIGURATION='/etc/offmenu-stokowski-current/current.json'
PRIVATE=('/etc/offmenu-publisher','/var/lib/offmenu-publisher','/opt/offmenu-publisher','/proc','/sys','/dev')

FIELDSETS={'native-adoption-current-facts-v1': ['version', 'kind', 'owner', 'observed_at', 'project_scope', 'source', 'configuration', 'policy', 'review_template', 'state', 'selection', 'original_units', 'semantic_consumers', 'authority', 'provenance', 'proof_freshness'], 'native-adoption-target-proposal-v1': ['version', 'kind', 'operation_id', 'owner', 'project_scope', 'baseline', 'target', 'current_facts', 'configuration', 'policy', 'review_template', 'publisher_patch', 'selected_header', 'typed_changes', 'retained_grants_fingerprint', 'retained_unknowns_fingerprint', 'retained_roles_profiles_fingerprint', 'target_state', 'target_selection'], 'native-adoption-source-package-v1': ['version', 'kind', 'source', 'files', 'static_manifest', 'git_evidence', 'import_closure', 'fixed_siblings', 'git_index', 'locations'], 'native-adoption-source-acceptance-v1': ['version', 'kind', 'decision', 'owner', 'project_scope', 'source', 'source_package', 'source_manifest_sha256', 'author_result', 'independent_review'], 'native-adoption-selected-header-v1': ['version', 'kind', 'owner', 'project_scope', 'baseline', 'target', 'current_state', 'current_configuration', 'current_selection', 'selected_identifiers', 'rows', 'whole_before_fingerprint', 'whole_after_fingerprint', 'unchanged_projection_fingerprint', 'header_only', 'no_history_or_effect_changes', 'review', 'target_state', 'target_selection', 'allowed_header_changes'], 'native-adoption-static-manifest-v1': ['version', 'kind', 'source', 'files'], 'native-adoption-git-evidence-v1': ['version', 'kind', 'source', 'repository', 'source_root'], 'native-adoption-import-closure-v1': ['version', 'kind', 'source', 'files'], 'native-adoption-git-index-v1': ['version', 'kind', 'source', 'repository', 'files'], 'native-adoption-copy-readset-v1': ['version', 'kind', 'operation', 'source_namespace', 'target_namespace', 'authority', 'static_manifest', 'git_index', 'import_closure', 'rows', 'limits']}
RUNTIME_FIELDS={'runtimeConfiguration': {'required': ['version', 'owner', 'runtime_root', 'catalog', 'source_head', 'source_sha256', 'workflow_sha256', 'policy_sha256', 'installation_sha256'], 'allowed': ['version', 'owner', 'runtime_root', 'catalog', 'source_head', 'source_sha256', 'workflow_sha256', 'policy_sha256', 'installation_sha256', 'qualified_successor', 'project_route', 'project_routes', 'normal_intake', 'completed_native_validations', 'completed_executor_revisions', 'native_review_policies', 'native_review_template', 'native_review_runtime_rework', 'catalog_versions', 'native_harness_boundaries', 'owner_intake_policy']}, 'runtimePolicy': {'required': ['schema', 'owner', 'source_head', 'source_branch', 'coordinator_runtime', 'expires_at', 'resource_ceiling', 'provider_requirements', 'installation', 'contracts'], 'allowed': ['schema', 'owner', 'source_head', 'source_branch', 'coordinator_runtime', 'expires_at', 'resource_ceiling', 'provider_requirements', 'installation', 'contracts', 'workclass', 'project_source', 'legacy_metadata', 'task_source_roles', 'javascript_validation', 'web_intake', 'project_contexts', 'new_work', 'delivery_tail']}, 'runtimeReviewTemplate': {'required': ['schema', 'owner', 'reviewer_owner', 'project_id', 'source_head', 'source_sha256', 'installation_sha256', 'source_root', 'validation_receipt_name', 'provider', 'model', 'effort', 'resources', 'acceptance', 'timeout_seconds', 'require_stopped_child', 'role', 'producer'], 'allowed': ['schema', 'owner', 'reviewer_owner', 'project_id', 'source_head', 'source_sha256', 'installation_sha256', 'source_root', 'validation_receipt_name', 'provider', 'model', 'effort', 'resources', 'acceptance', 'timeout_seconds', 'require_stopped_child', 'role', 'producer']}}
FIXED_SIBLINGS={'assets':'native_adoption_assets.py','publisher_observer':'native_adoption_publisher_observer.py',
    'consumer_validator':'native_adoption_consumer_validator.py','validation_settings':'native_adoption_validation_settings.py','operator':'native_adoption_operator.py'}
MECHANISM_KEYS=frozenset((*FIXED_SIBLINGS,'sealer','upgrade','contract_impact'))
SEMANTIC_ROLES=(('current-owner-code-config','owner-code-config'),
    ('owner-policy-new-role-profile-associations','policy-role-profile'),
    ('generic-current-review-template','review-template'),('boundary-current-context-UIF-102','boundary-primary'),
    ('boundary-current-context-UIF-117','boundary-secondary'),('current-state-header','selected-state-header'),
    ('publisher-role-capability','publisher-capability'))
AXES=frozenset(('schema','source','scope_permissions','validation','review_publication','outputs','recovery'))

class Refused(ValueError): pass

def need(ok, code):
    if not ok: raise Refused(code)

def sha(raw): return hashlib.sha256(raw).hexdigest()

def wire(value):
    return (json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False)+'\n').encode()

def fingerprint(value):return sha(wire(value)[:-1])

def path_parts(value, absolute=True):
    need(type(value) is str and 0 < len(value) <= 2048 and '\\' not in value
         and not value.startswith('//') and not any(ord(c)<32 for c in value),'canonical_path')
    p=PurePosixPath(value)
    need(str(p)==value and p.is_absolute()==absolute
         and all(v not in ('.','..','') for v in p.parts[1:] if absolute)
         and (absolute or all(v not in ('.','..','') for v in p.parts)),'canonical_path')
    return p.parts[1:] if absolute else p.parts

def reference(ref):
    need(type(ref) is dict and set(ref)=={'path','sha256'}
         and type(ref['sha256']) is str and re.fullmatch('[0-9a-f]{64}',ref['sha256']), 'exact_reference')
    path_parts(ref['path'])
    return ref

def metadata_reference(ref):
    reference(ref)
    # Lexical rejection precedes all probes; publisher-private records are never
    # nonsecret bootstrap metadata. Actual state readers belong to later actors.
    need(not any(ref['path']==p or ref['path'].startswith(p+'/') for p in
        ('/etc','/var','/proc','/sys','/dev','/opt/offmenu-publisher')), 'private_metadata_forbidden')
    return ref

def original_witness(current,original):
    """Keep the original reference as DATA; select only its sealed raw witness."""
    metadata_reference(original)
    observations=current['provenance']['current_observations']
    need(type(observations) is list,'original_witness_observations')
    for ref in observations:metadata_reference(ref)
    matches=[ref for ref in observations if ref['sha256']==original['sha256']]
    need(len(matches)==1 and matches[0]['path']!=original['path'],'original_witness_unique')
    return matches[0]

def record(value, kind):
    need(type(value) is dict and type(value.get('version')) is int and value['version']==1
         and value.get('kind')==kind,'canonical_v1_record_required')
    if kind in FIELDSETS:need(set(value)==set(FIELDSETS[kind]),'canonical_record_fields')
    return value

def epoch(value):
    need(type(value) is dict and set(value)=={'head','tree'}
         and all(type(v) is str and re.fullmatch('[0-9a-f]{40}',v) for v in value.values()), 'epoch_schema')
    return value

def pin_map(value):
    need(type(value) is dict and 0<len(value)<=128,'source_pin_map')
    for name,pin in value.items():
        path_parts(name,False)
        need(name.startswith(('tools/delivery/','src/offmenu/','config/','contracts/'))
             or name=='repository-standard.json','source_scope')
        need(type(pin) is str and re.fullmatch('[0-9a-f]{64}',pin),'source_pin')
    return value

def copy_json(value):return json.loads(json.dumps(value,allow_nan=False))

def pointer(value,path):
    need(type(path) is list and 1<=len(path)<=16,'header_pointer')
    for key in path:
        need(type(key) in (str,int) and (type(value) is dict and key in value or
             type(value) is list and type(key) is int and 0<=key<len(value)), 'header_pointer')
        value=value[key]
    return value

def whole_header(before,after,header,before_cfg,after_cfg,ids,epochs):
    need(header['whole_before_fingerprint']==fingerprint(before)
         and header['whole_after_fingerprint']==fingerprint(after),'whole_state_fingerprint')
    need(before['config_sha256']==before_cfg['sha256'] and after['config_sha256']==after_cfg['sha256'],'state_configuration_pin')
    restored=copy_json(after);masked=copy_json(before);seen=[]
    for row in header['allowed_header_changes']:
        need(type(row) is dict and set(row)=={'pointer','before_fingerprint','after_fingerprint'},'header_change_fields')
        path=row['pointer'];old=pointer(before,path);new=pointer(after,path)
        need(not any(path[:len(p)]==p or p[:len(path)]==path for p in seen),'header_pointer_overlap');seen.append(path)
        allowed=(path==['config_sha256'] or len(path)==4 and path[0]=='tasks' and path[1] in ids
            and path[2:] in (['native_harness','selection_sha256'],['native_publication','selection'])
            or len(path)==3 and path[0]=='native_harness_publisher_invocations' and path[1] in epochs and path[2]=='selection_sha256')
        need(allowed and row['before_fingerprint']==fingerprint(old) and row['after_fingerprint']==fingerprint(new),
             'reviewed_header_change_only')
        parent=pointer(restored,path[:-1]) if len(path)>1 else restored;parent[path[-1]]=copy_json(old)
        parent=pointer(masked,path[:-1]) if len(path)>1 else masked;parent[path[-1]]=None
    need(restored==before and header['unchanged_projection_fingerprint']==fingerprint(masked),'history_effect_unknown_state_changed')

def bounded(value,depth=0,budget=None):
    if budget is None:budget=[100000,0]
    budget[0]-=1
    need(budget[0]>=0 and depth<=MAX_DEPTH,'bounded_value')
    if type(value) is dict:
        need(all(type(k) is str and len(k)<=2048 for k in value),'json_object_keys')
        for k,v in value.items():
            budget[1]+=len(k.encode('utf-8'));bounded(v,depth+1,budget)
    elif type(value) is list:
        for v in value:bounded(v,depth+1,budget)
    else:
        need(value is None or type(value) in (str,int,float,bool),'json_value_type')
        if type(value) is float:need(math.isfinite(value),'nonfinite_json')
        if type(value) is str:budget[1]+=len(value.encode('utf-8'))
        if type(value) is int:need(value.bit_length()<=4096,'bounded_integer')
    need(budget[1]<=LIMIT,'bounded_record_bytes')
    return value


def obj(raw):
    need(type(raw) is bytes and 0<len(raw)<=LIMIT,'bounded_json_bytes')
    def pairs(items):
        out={}
        for k,v in items:need(k not in out,'duplicate_json_key');out[k]=v
        return out
    try:value=json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda _:need(False,'nonfinite_json'))
    except (UnicodeError,RecursionError,json.JSONDecodeError):raise Refused('invalid_json') from None
    return bounded(value)


class Reader:
    """Pure byte resolver. Its data checks are not Root custody/actor proof."""
    def __init__(self,observed,package):
        need(type(observed) is dict and len(observed)<=2048,'bounded_observed_map')
        total=0
        for path,raw in observed.items():
            metadata_reference({'path':path,'sha256':'0'*64})
            need(type(raw) is bytes and len(raw)<=LIMIT,'bounded_observed_bytes');total+=len(raw)
        need(total<=MAX_TOTAL,'bounded_observed_total')
        self.observed=observed;self.package=package;self.cache={};self.by_sha={}
        for raw in observed.values():
            pin=sha(raw);need(pin not in self.by_sha or self.by_sha[pin]==raw,'ambiguous_raw_digest');self.by_sha[pin]=raw
    def raw(self,ref,**_):
        metadata_reference(ref)
        raw=self.observed.get(ref['path'])
        need(type(raw) is bytes and len(raw)<=LIMIT and sha(raw)==ref['sha256'],'observed_raw_reference')
        return raw
    def get(self,ref):
        raw=self.raw(ref);key=(ref['path'],ref['sha256'])
        if key not in self.cache:self.cache[key]=obj(raw)
        return self.cache[key]

    def selection_purposes(self,current,op,ids,before,after):
        """Read Root's existing paired declarations, without executing readers."""
        consumers=current['semantic_consumers']
        need(type(consumers) is list and len(consumers)==7
             and all(type(v) is dict and (v.get('id'),v.get('role'))==slot
                     for v,slot in zip(consumers,SEMANTIC_ROLES)), 'selection_declaration_slots')
        baseline=consumers[5]['current']['recovery'].get('selected_readback')
        table=consumers[5]['required']['recovery'].get('selected_readback')
        need(type(baseline) is dict and set(baseline)==set(ids) and type(table) is dict
             and set(table)=={'prepared','installed'}
             and all(type(v) is dict and set(v)==set(ids) for v in table.values()), 'selection_expectation_scope')
        originals={u['identifier']:u for u in current['original_units']}
        purposes={}
        for ident in ids:
            observations=[baseline[ident],table['prepared'][ident],table['installed'][ident]]
            for stage,value in zip(('baseline','prepared','installed'),observations):
                need(type(value) is dict and set(value)=={'purpose','authority','original_identity',
                     'original_source','observer_source','context_source','readers'}
                     and value['purpose'] in ('metadata-recovery','current-context-validation'), 'selection_observation_shape')
                unit=originals[ident]
                need(value['authority']==current['authority'] and value['original_identity']==unit['identityRef']
                     and value['original_source']==unit['sourceRef'], 'selection_original_observation_refs')
                for key in ('authority','original_identity','original_source'):
                    self.raw(metadata_reference(value[key]),sealed=True)
                need(epoch(value['observer_source'])==op['baseline' if stage=='baseline' else 'target'],
                     'selection_observer_source')
                selected=(before if stage=='baseline' else after)[ident]
                pending=selected['context'].get('pending_unit_review')
                context_source=dict(head=None,source_sha256=None)
                if pending is not None:
                    need(type(pending) is dict and type(pending.get('source_head')) is str
                         and re.fullmatch('[0-9a-f]{40}',pending['source_head']), 'selection_context_source')
                    context_source=dict(head=pending['source_head'],source_sha256=fingerprint(pin_map(pending['source_sha256'])))
                need(value['context_source']==context_source,'selection_context_source')
                readers=value['readers']
                need(type(readers) is dict and set(readers)=={'selection','context','unit'},'selection_reader_scope')
                for result in readers.values():
                    need(type(result) is dict and set(result)=={'outcome','reason'}
                         and result['outcome'] in ('returned','held','not-executed')
                         and ((result['outcome']=='held' and type(result['reason']) is str and result['reason'])
                              or (result['outcome']!='held' and result['reason'] is None)), 'selection_reader_outcome')
            need(all(v['purpose']==observations[0]['purpose'] for v in observations),'selection_stage_purpose_agreement')
            purposes[ident]=observations[1]['purpose']
        for consumer in consumers[3:5]:
            original=consumer['current']['recovery'].get('selected_readback')
            future=consumer['required']['recovery'].get('selected_readback')
            matches=[ident for ident,value in baseline.items() if value==original]
            need(len(matches)==1 and type(future) is dict and set(future)=={'prepared','installed'}
                 and all(future[stage]==table[stage][matches[0]] for stage in table),'boundary_expectation_agreement')
        return purposes

    def bound_record(self,ref, kind, op):
        value=record(self.get(ref),kind)
        need(value['owner']==op['owner'] and value['project_scope']==op['project_scope'],'record_owner_project_scope')
        return value

    def runtime_record(self,ref, name):
        value=self.get(ref);spec=RUNTIME_FIELDS[name]
        need(type(value) is dict and set(spec['required'])<=set(value)<=set(spec['allowed']), 'runtime_v1_fields')
        if name=='runtimeConfiguration':need(type(value['version']) is int and value['version']==1,'runtime_configuration_v1')
        elif name=='runtimePolicy':need(value['schema']=='offmenu-owner-policy-intake/1','runtime_policy_v1')
        else:need(value['schema']=='native-review-template-v1','runtime_template_v1')
        return value

    def current_payloads(self,op,current,*,fresh=True):
        """Resolve authorised V1 declarations and independent observed byte refs."""
        payloads={};observations={}
        required={'version','kind','payload_type','source','observed_at','observed','authorised_payload',
                  'canonical_requirements','authority','observed_semantics_fingerprint','authorised_semantics_fingerprint'}
        for key in ('configuration','policy','review_template','state','selection'):
            fact=self.get(current[key])
            need(type(fact) is dict and set(fact)==required and type(fact['version']) is int
                 and fact['version']==1 and fact['kind']=='native-adoption-runtime-facts-v1'
                 and fact['payload_type']==key.replace('_','-') and fact['source']==op['baseline'], 'runtime_fact_type_source')
            need(fact['authority']==current['authority']
                 and fact['canonical_requirements'] in current['provenance']['requirements']
                 and fact['observed'] in current['provenance']['current_observations'], 'runtime_fact_provenance')
            for name in ('observed_semantics_fingerprint','authorised_semantics_fingerprint'):
                need(type(fact[name]) is str and re.fullmatch('[0-9a-f]{64}',fact[name]),'runtime_fact_semantics_pin')
            observed=datetime.fromisoformat(fact['observed_at'])
            need(observed.tzinfo is not None,'runtime_fact_observation_time')
            if fresh:
                age=(datetime.now(timezone.utc)-observed).total_seconds();policy=current['proof_freshness']
                need(-policy['max_future_skew_seconds']<=age<=policy['max_age_seconds'],'runtime_fact_stale')
            # Configuration/policy/template observations stay opaque. Complete
            # observed state/selections are separately checked below as JSON data
            # for whole-before preservation, never translated into V1 declarations.
            for name in ('observed','canonical_requirements','authority'):
                self.raw(metadata_reference(fact[name]),sealed=True)
            payloads[key]=metadata_reference(fact['authorised_payload'])
            observations[key]=metadata_reference(fact['observed'])
        return payloads,observations

    def typed_inputs(self,op,current,proposal,*,fresh=False):
        """Check actual V1 runtime payloads as approved DATA; never install or convert."""
        before_refs,observed_refs=self.current_payloads(op,current,fresh=fresh)
        values={}
        for label,parent in (('before',before_refs),('target',proposal)):
            cfg=self.runtime_record(parent['configuration'],'runtimeConfiguration')
            policy=self.runtime_record(parent['policy'],'runtimePolicy')
            template=self.runtime_record(parent['review_template'],'runtimeReviewTemplate')
            selected=op['baseline'] if label=='before' else op['target']
            need(cfg['owner']==policy['owner']==template['owner']==op['owner']
                 and cfg['source_head']==policy['source_head']==template['source_head']==selected['head'], 'runtime_owner_epoch')
            # Root-approved snapshots retain the exact original refs inside cfg;
            # compare their raw pins, never rewrite those refs to snapshot paths or
            # read the protected originals through this bootstrap.
            for key in ('owner_intake_policy','native_review_template'):reference(cfg[key])
            need(cfg['owner_intake_policy']['sha256']==parent['policy']['sha256']
                 and cfg['native_review_template']['sha256']==parent['review_template']['sha256']
                 and template['source_sha256']==cfg['source_sha256'],'actual_template_config_binding')
            tail=policy['delivery_tail']
            need(tail['source_head']==selected['head'] and tail['review_template_sha256']==parent['review_template']['sha256'],
                 'actual_policy_template_binding')
            work=policy['new_work']
            need(type(work) is dict and set(work)=={'version','grants'} and type(work['version']) is int
                 and work['version']==1 and type(work['grants']) is list and work['grants'],'runtime_new_work_v1')
            projects={v['project_id']:v for v in op['project_scope']['projects']}
            actual_projects={r['project_id'] for r in cfg.get('project_routes',[])}
            if cfg.get('project_route'):actual_projects.add(cfg['project_route']['project_id'])
            need(actual_projects<=set(projects),'runtime_project_scope')
            for grant in work['grants']:
                required={'parent_role','project_id','team_id','producer','scope','rights','acceptance'}
                need(type(grant) is dict and required<=set(grant)<=required|{'web_role','initial_state'}
                     and grant['parent_role']=='native-coding-v1' and grant['project_id'] in projects
                     and grant['team_id']==projects[grant['project_id']]['team_id']
                     and grant['rights']=='source-only-synthetic','runtime_grant_authority')
                producer=grant['producer']
                need(type(producer) is dict and set(producer)=={'kind','source_path','source_sha256'}
                     and producer['kind'] in ('agent','code-test','windmill','service')
                     and producer['source_path'] in cfg['source_sha256']
                     and producer['source_sha256']==cfg['source_sha256'][producer['source_path']], 'runtime_producer_source')
            values[label]=(cfg,policy,template)
        cfg,policy,template=values['before'];nc,np,nt=values['target']
        targetpins=self.package['files']
        need(set(cfg['source_sha256'])<=set(nc['source_sha256'])
             and all(targetpins.get(n)==p for n,p in pin_map(nc['source_sha256']).items()),'target_consumed_source_union')
        for key in ('owner_intake_policy','native_review_template'):
            need(PurePosixPath(cfg[key]['path']).parent==PurePosixPath(nc[key]['path']).parent,'protected_metadata_namespace')
        normalized=copy_json(nc)
        for key in ('source_head','source_sha256','owner_intake_policy','native_review_template'):
            normalized[key]=cfg[key]
        if normalized.get('native_harness_boundaries')!=cfg.get('native_harness_boundaries'):
            normalized['native_harness_boundaries']=cfg.get('native_harness_boundaries',{})
        need(normalized==cfg,'configuration_authority_preserved')
        normalized=copy_json(nt)
        for key in ('source_head','source_sha256'):normalized[key]=template[key]
        need(normalized==template,'template_scope_preserved')
        normalized=copy_json(np);normalized['source_head']=policy['source_head']
        for key in ('source_head','review_template_sha256'):normalized['delivery_tail'][key]=policy['delivery_tail'][key]
        def reset_producer(old,new):
            if 'producer' not in old:
                need('producer' not in new,'role_producer_widening');return
            before=old['producer'];after=new['producer'];path=before['source_path']
            need(path==after['source_path'] and path in nc['source_sha256']
                 and after['source_sha256']==nc['source_sha256'][path],'target_producer_source')
            after['source_sha256']=before['source_sha256']
        oldgrants=policy['new_work']['grants'];newgrants=normalized['new_work']['grants']
        need(len(oldgrants)==len(newgrants),'ordered_grants')
        for old,new in zip(oldgrants,newgrants):reset_producer(old,new)
        if 'web_intake' in policy:
            need(policy['web_intake']['version']==normalized['web_intake']['version']==1
                 and set(policy['web_intake']['roles'])==set(normalized['web_intake']['roles']),'role_scope')
            for key,old in policy['web_intake']['roles'].items():reset_producer(old,normalized['web_intake']['roles'][key])
        need(normalized==policy,'policy_grants_roles_unknowns_preserved')
        # Fingerprints are independently reviewed intent data, never a substitute
        # for the full preservation comparisons above or actual effect-time proof.
        for key in ('retained_grants_fingerprint','retained_roles_profiles_fingerprint','retained_unknowns_fingerprint'):
            need(type(proposal[key]) is str and re.fullmatch('[0-9a-f]{64}',proposal[key]),'preservation_fingerprint')
        header=self.bound_record(proposal['selected_header'],'native-adoption-selected-header-v1',op)
        need(header['baseline']==op['baseline'] and header['target']==op['target']
             and header['current_state']==observed_refs['state'] and header['current_configuration']==observed_refs['configuration']
             and header['current_selection']==observed_refs['selection']
             and header['target_state']==proposal['target_state'] and header['target_selection']==proposal['target_selection']
             and header['header_only'] is True and header['no_history_or_effect_changes'] is True,'selected_header_scope')
        state=self.get(observed_refs['state']);afterstate=self.get(proposal['target_state'])
        selections=self.get(observed_refs['selection']);afterselections=self.get(proposal['target_selection'])
        declared_state=self.get(before_refs['state']);declared_selections=self.get(before_refs['selection'])
        need(type(state) is dict and type(state.get('tasks')) is dict and type(afterstate) is dict
             and type(afterstate.get('tasks')) is dict and type(selections) is dict and type(afterselections) is dict
             and type(declared_state) is dict and type(declared_state.get('tasks')) is dict
             and type(declared_selections) is dict and set(selections)==set(afterselections)==set(declared_selections), 'complete_state_selection')
        ids=header['selected_identifiers'];rows=header['rows']
        need(type(ids) is list and ids and len(ids)==len(set(ids)) and len(rows)==len(ids)
             and {r['identifier'] for r in rows}==set(ids) and set(ids)==set(selections),'selected_identifiers')
        originals={u['identifier']:u for u in current['original_units']}
        need(len(originals)==len(current['original_units']) and set(ids)<=set(originals),'original_unit_identifiers')
        purposes=self.selection_purposes(current,op,ids,selections,afterselections)
        for row in rows:
            ident=row['identifier'];before=selections[ident];after=afterselections[ident];unit=originals[ident]
            need(type(unit) is dict and set(unit)=={'version','kind','identifier','project_id','role','generation',
                 'original_qualification','original_attempt','identityRef','sourceRef'} and type(unit['version']) is int
                 and unit['version']==1 and unit['kind']=='native-adoption-original-unit-v1', 'original_unit_fields')
            projects={p['project_id']:p for p in op['project_scope']['projects']}
            need(unit['project_id'] in projects and unit['role'] in projects[unit['project_id']]['roles'],'original_unit_project_role')
            identity=self.get(unit['identityRef'])
            need(type(identity) is dict and set(identity)=={'version','kind','category','fingerprint','evidence','reader'}
                 and type(identity['version']) is int and identity['version']==1
                 and identity['kind']=='native-adoption-unit-identity-v1'
                 and type(identity['fingerprint']) is str and re.fullmatch('[0-9a-f]{64}',identity['fingerprint'])
                 and (identity['category'],identity['reader']) in (('native-unit','CurrentWork.gate_binding'),
                     ('retained-intake','stokowski_prepare.owner_policy_qualification_record')),'original_unit_identity')
            need((unit['generation'] is None if identity['category']=='native-unit' else
                 type(unit['generation']) is str and re.fullmatch('[0-9a-f]{64}',unit['generation'])), 'original_generation_category')
            for ref in (identity['evidence'],unit['sourceRef']):
                self.raw(metadata_reference(ref),sealed=True)
            for name in ('original_qualification','original_attempt'):
                self.raw(original_witness(current,unit[name]),sealed=True)
            need(set(row)=={'identifier','before_fingerprint','after_fingerprint','invariant_identity','invariant_source','invariant_generation'}
                 and row['before_fingerprint']==fingerprint(before) and row['after_fingerprint']==fingerprint(after)
                 and row['invariant_identity']==identity['fingerprint'] and row['invariant_source']==unit['sourceRef']['sha256']
                 and row['invariant_generation']==unit['generation'],'selected_header_invariants')
            for label,selected in (('observed',before),('authorised',declared_selections[ident])):
                need(type(selected) is dict and all(type(selected.get(k)) is dict for k in ('binding','context','packet')),
                     'complete_selection_record')
                expected=copy_json(selected)
                ctx=expected['context'].get('pending_unit_review')
                if ctx is not None:
                    if label=='authorised' and purposes[ident]=='current-context-validation':
                        need(ctx['source_head']==cfg['source_head'] and ctx['source_sha256']==cfg['source_sha256'],'before_selection_source')
                    if purposes[ident]=='current-context-validation':
                        ctx.update(source_head=nc['source_head'],source_sha256=nc['source_sha256'])
                need(after==expected,'selection_nonheader_changed')
        epochs={selections[i]['binding'].get('operation_id') for i in ids}
        whole_header(state,afterstate,header,observed_refs['configuration'],proposal['configuration'],ids,epochs)
        # The reviewed before proof above is about ACTUAL observed bytes. Separately
        # retain every declaration non-header field; its config hash is not evidence
        # that the declaration was the installed configuration.
        restored=copy_json(afterstate)
        for row in header['allowed_header_changes']:
            path=row['pointer'];parent=pointer(restored,path[:-1]) if len(path)>1 else restored
            parent[path[-1]]=copy_json(pointer(declared_state,path))
        need(restored==declared_state,'authorised_state_nonheader_changed')
        metadata_reference(header['review'])
        return values


OPERATION_FIELDS=set('version kind operation_id owner project_scope baseline target current_facts target_proposal source_package source_acceptance impact alignment mechanism_pins artifact_namespace'.split())
RECORD_KINDS={'current_facts':'native-adoption-current-facts-v1','target_proposal':'native-adoption-target-proposal-v1',
              'source_package':'native-adoption-source-package-v1','source_acceptance':'native-adoption-source-acceptance-v1'}
PROOFS=set('baseline_stage prepared_stage installed_stage stage_capture candidate_qualification consumer_settings python runtime kernel_before kernel_after installed_seven original_intake attempt activation impact_detection pre_effect_alignment copy_readset selected_original_unit'.split())
LOCATIONS=set('prepared_source_root installed_source_root prepared_runtime_root installed_runtime_root artifact_root publisher_sibling_directory consumer_sibling_directory root_directory'.split())
PLATFORM_FIELDS=set('version kind appId installationId repositoryId publisherUid publisherGid logicalOwner sourceHead codePins pythonSha256 native_policy'.split())


def project_scope(scope):
    need(type(scope) is dict and set(scope)=={'repository','projects','allowed_paths','allowed_outcomes'}
         and type(scope['repository']) is str and re.fullmatch('[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',scope['repository']),'project_scope')
    need(type(scope['projects']) is list and 1<=len(scope['projects'])<=128,'project_scope')
    ids=[]
    for row in scope['projects']:
        need(type(row) is dict and set(row)=={'project_id','team_id','roles'},'project_scope_row')
        for key in ('project_id','team_id'):
            need(type(row[key]) is str and re.fullmatch('[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}',row[key]),'project_uuid')
        need(type(row['roles']) is list and row['roles'] and all(type(v) is str and v for v in row['roles'])
             and len(row['roles'])==len(set(row['roles'])),'project_roles');ids.append(row['project_id'])
    need(len(ids)==len(set(ids)),'duplicate_project')
    for key in ('allowed_paths','allowed_outcomes'):
        need(type(scope[key]) is list and len(scope[key])==len(set(scope[key])),'project_scope_list')
    for name in scope['allowed_paths']:path_parts(name,False)
    need(scope['allowed_outcomes'] and set(scope['allowed_outcomes'])<=set(('observe','prepare','adopt')),'project_outcomes')


def validate_operation(value):
    bounded(value);record(value,'native-adoption-operation-v1')
    need(set(value)==OPERATION_FIELDS,'canonical_operation_fields')
    epoch(value['baseline']);epoch(value['target']);need(value['baseline']!=value['target'],'successor_required')
    need(type(value['operation_id']) is str and re.fullmatch('[0-9a-f]{64}',value['operation_id']),'operation_id')
    need(type(value['owner']) is str and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}',value['owner']),'operation_owner')
    project_scope(value['project_scope'])
    for key in (*RECORD_KINDS,'impact','alignment'):metadata_reference(value[key])
    need(type(value['mechanism_pins']) is dict and set(value['mechanism_pins'])==MECHANISM_KEYS
         and all(type(v) is str and re.fullmatch('[0-9a-f]{64}',v) for v in value['mechanism_pins'].values()),'mechanism_pins')
    namespace=value['artifact_namespace']
    need(type(namespace) is dict and set(namespace)=={'root','operation_directory'},'artifact_namespace')
    path_parts(namespace['root'])
    need(type(namespace['operation_directory']) is str
         and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}',namespace['operation_directory']),'operation_directory')
    return value


def validate_phase(value,operation_ref):
    record(value,'native-adoption-phase-v1')
    need(set(value)=={'version','kind','operation','phase','proofs'} and value['operation']==operation_ref,'same_operation_reference')
    need(value['phase'] in ('describe','prepare','baseline','prepared','installed','validate','intake','seal','apply','reconcile')
         and type(value['proofs']) is dict and set(value['proofs'])<=PROOFS,'closed_phase_proofs')
    for ref in value['proofs'].values():metadata_reference(ref)
    return value


def validate_package(reader,package,scope,target):
    record(package,'native-adoption-source-package-v1')
    need(package['source']==target,'package_epoch');pins=pin_map(package['files'])
    need(package['fixed_siblings']==FIXED_SIBLINGS,'fixed_sibling_names')
    for name in FIXED_SIBLINGS.values():need('tools/delivery/'+name in pins,'fixed_sibling_source')
    for key,kind in (('static_manifest','native-adoption-static-manifest-v1'),('import_closure','native-adoption-import-closure-v1')):
        value=record(reader.get(package[key]),kind)
        need(value['source']==target and value['files']==pins,'closed_source_manifest')
    evidence=record(reader.get(package['git_evidence']),'native-adoption-git-evidence-v1')
    index=record(reader.get(package['git_index']),'native-adoption-git-index-v1')
    need(evidence['source']==index['source']==target and index['repository']==evidence['repository'],'source_git_descriptors')
    path_parts(evidence['repository']);path_parts(evidence['source_root'])
    need(type(index['files']) is dict and set(index['files'])==set(pins),'source_git_index')
    for name,item in index['files'].items():
        need(type(item) is dict and set(item)=={'git_oid','sha256','mode'} and item['sha256']==pins[name]
             and item['mode'] in ('100644','100755') and type(item['git_oid']) is str
             and re.fullmatch('[0-9a-f]{40}',item['git_oid']),'source_git_index_member')
    need(type(package['locations']) is dict and set(package['locations'])==LOCATIONS,'package_locations')
    for path in package['locations'].values():path_parts(path)


def validate_facts(reader,current,proposal,package):
    for value,kind in ((current,'native-adoption-current-facts-v1'),(proposal,'native-adoption-target-proposal-v1'),
                       (package,'native-adoption-source-package-v1')):bounded(value);record(value,kind)
    scope=current['project_scope'];project_scope(scope)
    need(type(current['owner']) is str and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}',current['owner']),'current_owner')
    need(current['owner']==proposal['owner'] and proposal['project_scope']==scope
         and current['source']==proposal['baseline'] and package['source']==proposal['target']
         and proposal['baseline']!=proposal['target'],'current_target_binding')
    epoch(proposal['baseline']);epoch(proposal['target'])
    need(reader.get(proposal['current_facts'])==current,'current_facts_reference')
    provenance=current['provenance'];fresh=current['proof_freshness']
    need(type(provenance) is dict and set(provenance)=={'requirements','current_observations','construction','retained_fact_fingerprint','intent_nonce'}
         and provenance['construction']=='direct-authoritative-v1','direct_fact_provenance')
    for name in ('requirements','current_observations'):
        need(type(provenance[name]) is list and provenance[name],'fact_provenance_refs')
        for ref in provenance[name]:reader.raw(ref)
    for name in ('retained_fact_fingerprint','intent_nonce'):
        need(type(provenance[name]) is str and re.fullmatch('[0-9a-f]{64}',provenance[name]),'fact_provenance_pin')
    reader.raw(current['authority'])
    need(type(fresh) is dict and set(fresh)=={'max_age_seconds','max_future_skew_seconds','authority'}
         and type(fresh['max_age_seconds']) is int and fresh['max_age_seconds']>0
         and type(fresh['max_future_skew_seconds']) is int and fresh['max_future_skew_seconds']>=0,'freshness_policy')
    reader.raw(fresh['authority'])
    at=datetime.fromisoformat(current['observed_at']);need(at.tzinfo is not None,'observation_timezone')
    consumers=current['semantic_consumers']
    need(type(consumers) is list and len(consumers)==len(SEMANTIC_ROLES),'seven_semantic_slots')
    for row,(ident,role) in zip(consumers,SEMANTIC_ROLES):
        need(type(row) is dict and set(row)=={'id','role','current','required'} and row['id']==ident and row['role']==role,'semantic_slot')
        for name in ('current','required'):
            need(type(row[name]) is dict and set(row[name])==AXES and all(type(v) is dict for v in row[name].values()),'semantic_axes')
    op={key:proposal[key] for key in ('operation_id','owner','project_scope','baseline','target','current_facts')}
    need(op['operation_id']==fingerprint({key:op[key] for key in ('owner','project_scope','baseline','target')}|
         {'intent_nonce':provenance['intent_nonce']}),'operation_intent_identity')
    validate_package(reader,package,scope,proposal['target'])
    values=reader.typed_inputs(op,current,proposal,fresh=False)
    runtime_shapes(values,op)
    return op,values


def runtime_shapes(values,op):
    for label,(cfg,policy,template) in values.items():
        for key in ('runtime_root','catalog'):path_parts(cfg[key])
        for key in ('workflow_sha256','policy_sha256','installation_sha256'):
            need(type(cfg[key]) is str and re.fullmatch('[0-9a-f]{64}',cfg[key]),'configuration_pin')
        need(type(policy['expires_at']) in (int,float) and type(policy['contracts']) is dict,'policy_runtime_fields')
        path_parts(policy['coordinator_runtime']);reference(policy['installation'])
        resources=policy['resource_ceiling'];provider=policy['provider_requirements']
        need(type(resources) is dict and set(resources)=={'cpu_millis','memory_bytes','io_slots','output_bytes'},'policy_resource_fields')
        need(all(type(resources[k]) is int and resources[k]>=n for k,n in
                 (('cpu_millis',1),('memory_bytes',1),('output_bytes',0))),'policy_resource_ceiling')
        io=resources['io_slots']
        need(type(io) in (int,float) and io>=0.125 and (io*8)%1==0,'policy_io_slots')
        need(type(provider) is dict and set(provider)==set('requested_model requested_effort route session_ceiling max_age_seconds checked_at_max_future_skew_seconds'.split())
             and type(provider['requested_model']) is str and provider['requested_model']
             and provider['requested_effort']=='medium' and provider['route']=='codex-chatgpt'
             and all(type(provider[k]) is int for k in ('session_ceiling','max_age_seconds','checked_at_max_future_skew_seconds'))
             and provider['session_ceiling']>=1 and 1<=provider['max_age_seconds']<=300
             and 0<=provider['checked_at_max_future_skew_seconds']<=5,'policy_provider_requirements')
        tail=policy['delivery_tail']
        need(type(tail) is dict and set(tail)==set('version owner controller_runtime source_head review_template_sha256 python_sha256 project_ids profiles'.split())
             and type(tail['version']) is int and tail['version']==1 and tail['owner']==op['owner']
             and type(tail['python_sha256']) is str and re.fullmatch('[0-9a-f]{64}',tail['python_sha256']),'policy_delivery_tail')
        path_parts(tail['controller_runtime'])
        need(type(tail['profiles']) is dict and type(tail['project_ids']) is list and tail['project_ids']
             and len(tail['project_ids'])==len(set(tail['project_ids']))
             and set(tail['project_ids'])<={p['project_id'] for p in op['project_scope']['projects']},'tail_project_scope')
        for name,profile in tail['profiles'].items():
            need(type(name) is str and name and type(profile) is dict and set(profile)=={'allowed_paths'}
                 and type(profile['allowed_paths']) is list and profile['allowed_paths']
                 and len(profile['allowed_paths'])==len(set(profile['allowed_paths'])),'profile_scope')
            for path in profile['allowed_paths']:path_parts(path,False)
        for grant in policy['new_work']['grants']:
            need(('web_role' in grant)==('initial_state' in grant),'grant_web_role_state_pair')
            if 'web_role' in grant:
                initial=grant['initial_state']
                need(type(grant['web_role']) is str and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}',grant['web_role'])
                     and type(initial) is dict and set(initial)=={'id','name','type'}
                     and initial['name']=='Todo' and initial['type']=='unstarted'
                     and type(initial['id']) is str and re.fullmatch('[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}',initial['id']),
                     'grant_web_role_initial_state')
            for name in ('scope','acceptance'):
                need(type(grant[name]) is list and grant[name] and all(type(v) is str and v for v in grant[name])
                     and len(grant[name])==len(set(grant[name])),'grant_scope_acceptance')
            for path in grant['scope']:path_parts(path,False)
        need(all(template[k]=='derived' for k in ('project_id','source_root','resources','acceptance'))
             and template['validation_receipt_name']=='validation-receipt.json' and template['provider']=='codex-chatgpt'
             and template['role']=='native-review-read-only' and template['require_stopped_child'] is True
             and template['installation_sha256']==cfg['installation_sha256'] and template['reviewer_owner']!=op['owner']
             and type(template['timeout_seconds']) is int and 1<=template['timeout_seconds']<=600
             and all(type(template[k]) is str and template[k] for k in ('reviewer_owner','model','effort')),'generic_review_template')
        producer=template['producer']
        need(type(producer) is dict and set(producer)=={'git_author','source_repository'}
             and type(producer['git_author']) is dict and set(producer['git_author'])=={'name','email'}
             and all(type(v) is str and v for v in producer['git_author'].values()),'template_producer')
        path_parts(producer['source_repository'])


def platform_payload(reader,ref,op,package,values):
    value=reader.get(ref)
    need(type(value) is dict and set(value)==PLATFORM_FIELDS and type(value['version']) is int and value['version']==1
         and value['kind']=='native-publisher-platform-config-v1','platform_configuration_purpose')
    need(all(type(value[k]) is int and 1<=value[k]<=9007199254740991 for k in ('appId','installationId','repositoryId'))
         and type(value['publisherUid']) is int and value['publisherUid']==984
         and type(value['publisherGid']) is int and value['publisherGid']==976,'platform_actor_identity')
    need(value['logicalOwner']==op['owner'] and value['sourceHead']==op['target']['head'],'platform_owner_source')
    need(type(value['pythonSha256']) is str and re.fullmatch('[0-9a-f]{64}',value['pythonSha256']),'platform_python_pin')
    pins=pin_map(value['codePins']);need(all(package['files'].get(k)==v for k,v in pins.items()),'platform_code_pins')
    policy=value['native_policy'];required=set('version kind owner project_ids controller_runtime source_head source_sha256 owner_python_sha256 profiles automatic_integration_enabled'.split())
    optional={'project_source','javascript_validation','web_intake'}
    need(type(policy) is dict and required<=set(policy)<=required|optional
         and type(policy['version']) is int and policy['version']==1
         and policy['kind']=='native-source-publication-policy-v1' and policy['owner']==op['owner']
         and policy['automatic_integration_enabled'] is True,'platform_native_policy')
    cfg,target_policy,_=values['target'];tail=target_policy['delivery_tail']
    need(type(policy['project_ids']) is list and policy['project_ids'] and len(policy['project_ids'])==len(set(policy['project_ids']))
         and set(policy['project_ids'])<={p['project_id'] for p in op['project_scope']['projects']}
         and policy['project_ids']==tail['project_ids'] and policy['source_head']==cfg['source_head']
         and policy['source_sha256']==cfg['source_sha256'] and policy['profiles']==tail['profiles']
         and policy['controller_runtime']==tail['controller_runtime']==package['locations']['installed_runtime_root']
         and policy['owner_python_sha256']==tail['python_sha256']
         and type(policy['owner_python_sha256']) is str and re.fullmatch('[0-9a-f]{64}',policy['owner_python_sha256']),
         'platform_current_policy_binding')
    for name in optional:
        need((name in policy)==(name in target_policy) and (name not in policy or policy[name]==target_policy[name]),'platform_optional_policy_scope')
    return value


def selection_body(body,owner,project):
    need(type(body) is dict and set(body)=={'binding','context','packet'}
         and type(body['binding']) is dict and type(body['context']) is dict,'runtime_selection_body')
    b=body['binding']
    need(set(b)==set('issue_id project_id owner packet_sha256 operation_id phase unit_sha256'.split())
         and b['owner']==owner and b['project_id']==project and b['phase'] in ('linear','integration','release')
         and type(b['issue_id']) is str and re.fullmatch('[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}',b['issue_id'])
         and b['issue_id']!='00000000-0000-0000-0000-000000000000'
         and all(type(b[k]) is str and re.fullmatch('[0-9a-f]{64}',b[k]) for k in ('packet_sha256','operation_id','unit_sha256')),
         'runtime_selection_identity')
    reference(body['packet']);return b


def propose(current_facts,target_proposal,source_package,*,observed):
    """Pure validation; return a detached, unchanged canonical target proposal.

    Supplied observations are byte evidence, not actor/custody/permission proof.
    Actual Git/consumer/native-policy authority remains its named owner's check.
    """
    try:
        reader=Reader(observed,source_package)
        op,values=validate_facts(reader,current_facts,target_proposal,source_package)
        platform_payload(reader,target_proposal['publisher_patch'],op,source_package,values)
        cfg=values['target'][0];state=reader.get(target_proposal['target_state']);selected=reader.get(target_proposal['target_selection'])
        header=reader.get(target_proposal['selected_header'])
        originals={u['identifier']:u for u in current_facts['original_units']}
        for ident in header['selected_identifiers']:
            selection_body(selected[ident],op['owner'],originals[ident]['project_id'])
            destination=_selected_destination(cfg,state,ident);raw=reader.by_sha.get(destination['sha256'])
            need(raw is not None and obj(raw)==selected[ident],'individual_selection_raw_bytes_required')
        return copy_json(target_proposal)
    except Refused:raise
    except (KeyError,TypeError,ValueError,IndexError,AttributeError,RecursionError):raise Refused('canonical_v1_data') from None


def actor():need(os.getuid()==os.geteuid()==1000,'actual_UID1000_required')


def no_acl(fd):
    need(not {'system.posix_acl_access','system.posix_acl_default'}&set(os.listxattr(fd)),'ACL_requires_actual_qualification')


def _directory(path,*,root_custody):
    parts=path_parts(path);fd=os.open('/',os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        for part in ('',*parts):
            if part:
                child=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd);os.close(fd);fd=child
            no_acl(fd)
            if root_custody:
                info=os.fstat(fd);need(info.st_uid==0 and not info.st_mode&0o022,'Root_parent_custody')
        return fd
    except BaseException:os.close(fd);raise


def _root_bytes(path,expected=None,*,fixed_binding=False):
    if fixed_binding:need(path==CURRENT_BINDING,'fixed_binding_path')
    else:metadata_reference({'path':path,'sha256':expected or '0'*64})
    parts=path_parts(path);need(parts,'metadata_file')
    parent=_directory(str(PurePosixPath(path).parent),root_custody=True)
    try:fd=os.open(parts[-1],os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent)
    finally:os.close(parent)
    try:
        before=os.fstat(fd)
        need(stat.S_ISREG(before.st_mode) and before.st_uid==0 and before.st_nlink==1
             and stat.S_IMODE(before.st_mode)==0o444 and 0<=before.st_size<=LIMIT,'Root_metadata_custody')
        no_acl(fd);raw=b''
        while len(raw)<=before.st_size:
            part=os.read(fd,min(1048576,before.st_size+1-len(raw)))
            if not part:break
            raw+=part
        after=os.fstat(fd);keys=('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')
        need(all(getattr(before,k)==getattr(after,k) for k in keys) and len(raw)==before.st_size,'changed_metadata')
        need(expected is None or sha(raw)==expected,'Root_reference_pin')
        return raw
    finally:os.close(fd)


def _destination_metadata(path):
    # Root selected these exact destinations through fixed slots/current binding
    # and target config/state refs. This reads metadata, never old file bodies.
    path_parts(path)
    need(not any(path==p or path.startswith(p+'/') for p in PRIVATE),'private_destination_forbidden')
    parent=_directory(str(PurePosixPath(path).parent),root_custody=False)
    try:
        a=os.stat(PurePosixPath(path).name,dir_fd=parent,follow_symlinks=False)
        need(stat.S_ISREG(a.st_mode) and a.st_nlink==1 and not a.st_mode&0o022,'unqualified_destination_metadata')
        fd=os.open(PurePosixPath(path).name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent)
        try:no_acl(fd);b=os.fstat(fd)
        finally:os.close(fd)
        need(all(getattr(a,k)==getattr(b,k) for k in ('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')),
             'changed_destination_metadata')
        return {'uid':a.st_uid,'gid':a.st_gid,'mode':stat.S_IMODE(a.st_mode)}
    finally:os.close(parent)


class RootReader:
    """Read only the explicitly traversed common graph, never generic ref walk."""
    def __init__(self):self.observed={};self.total=0;self.original_paths=set()
    def raw(self,ref):
        metadata_reference(ref)
        need(ref['path'] not in self.original_paths,'original_path_is_data_only')
        raw=_root_bytes(ref['path'],ref['sha256'])
        if ref['path'] in self.observed:need(self.observed[ref['path']]==raw,'reference_path_ambiguity')
        else:self.total+=len(raw)
        need(self.total<=MAX_TOTAL and len(self.observed)<2048,'Root_readset_bound')
        self.observed[ref['path']]=raw;return raw
    def get(self,ref):return obj(self.raw(ref))


def _collect(root,op,phase):
    current=root.get(op['current_facts']);proposal=root.get(op['target_proposal']);package=root.get(op['source_package'])
    originals=[unit[name] for unit in current['original_units'] for name in ('original_qualification','original_attempt')]
    witnesses=[original_witness(current,ref) for ref in originals]
    root.original_paths.update(ref['path'] for ref in originals)
    # Do not traverse arbitrary refs inside runtime config/packets/history: they
    # include actual install destinations and opaque historical evidence.
    for name in ('configuration','policy','review_template','state','selection'):
        fact=root.get(current[name])
        for key in ('observed','authorised_payload','canonical_requirements','authority'):root.raw(fact[key])
    root.raw(current['authority']);root.raw(current['proof_freshness']['authority'])
    for name in ('requirements','current_observations'):
        for ref in current['provenance'][name]:root.raw(ref)
    for unit in current['original_units']:
        identity=root.get(unit['identityRef']);root.raw(identity['evidence'])
        root.raw(unit['sourceRef'])
    for ref in witnesses:root.raw(ref)
    for name in ('configuration','policy','review_template','target_state','target_selection','publisher_patch'):root.raw(proposal[name])
    header=root.get(proposal['selected_header']);root.raw(header['review'])
    for name in ('static_manifest','git_evidence','git_index','import_closure'):root.raw(package[name])
    accepted=record(root.get(op['source_acceptance']),'native-adoption-source-acceptance-v1')
    need(accepted['decision']=='accepted-source-only' and accepted['owner']==op['owner']
         and accepted['project_scope']==op['project_scope'] and accepted['source']==op['target']
         and accepted['source_package']==op['source_package'] and accepted['source_manifest_sha256']==package['static_manifest']['sha256'],
         'accepted_source_binding')
    for name in ('author_result','independent_review'):root.raw(accepted[name])
    for name in ('impact','alignment'):
        value=root.get(op[name]);need(type(value) is dict and type(value.get('version')) is int and value['version']==1
            and type(value.get('kind')) is str and value['kind'].endswith('-v1'),'impact_alignment_purpose')
    need('copy_readset' in phase['proofs'],'approved_copy_readset_required')
    readset=record(root.get(phase['proofs']['copy_readset']),'native-adoption-copy-readset-v1')
    need(readset['operation']==phase['operation'] and readset['target_namespace']==package['locations']['artifact_root']
         and all(readset[k]==package[k] for k in ('static_manifest','git_index','import_closure')),'copy_readset_binding')
    root.raw(readset['authority'])
    target=package['locations']['artifact_root'];runtime=package['locations']['prepared_runtime_root']
    need(runtime.startswith(target+'/'),'prepared_runtime_namespace');prefix=runtime[len(target)+1:]
    cfg=root.get(proposal['configuration']);state=root.get(proposal['target_state'])
    for ident in header['selected_identifiers']:
        name=prefix+'/selections/'+ident+'.json'
        matches=[r for r in readset['rows'] if r.get('destination_relative')==name]
        need(len(matches)==1,'runtime_selection_copy_row');row=matches[0];source=row['source']
        need(type(source) is dict and set(source)=={'path','sha256','bytes','uid'} and type(source['uid']) is int and source['uid']==0
             and row['authority']==readset['authority'] and source['sha256']==_selected_destination(cfg,state,ident)['sha256'],
             'selection_source_authority')
        root.raw({k:source[k] for k in ('path','sha256')})
    return current,proposal,package


def _selected_destination(cfg,state,identifier):
    boundaries=cfg.get('native_harness_boundaries',{})
    need(type(boundaries) is dict,'selection_destination_map')
    publication=state['tasks'][identifier].get('native_publication',{})
    need(type(publication) is dict,'selection_destination_task')
    refs=[r for r in (boundaries.get(identifier),publication.get('selection')) if r is not None]
    need(refs and all(reference(r)==refs[0] for r in refs),'ambiguous_selection_destination')
    return refs[0]


def _closed_copies(root,op,operation_ref,phase,package,proposal,reader):
    readset_ref=phase['proofs']['copy_readset'];readset=record(root.get(readset_ref),'native-adoption-copy-readset-v1')
    locations=package['locations'];target=op['artifact_namespace']['root']+'/'+op['artifact_namespace']['operation_directory']
    need(target==locations['artifact_root'],'artifact_namespace')
    def relative(path):
        path_parts(path);need(path.startswith(target+'/'),'prepared_namespace');part=path[len(target)+1:];path_parts(part,False);return part
    source_prefix=relative(locations['prepared_source_root']);runtime_prefix=relative(locations['prepared_runtime_root'])
    evidence=reader.get(package['git_evidence'])
    need(readset['operation']==operation_ref and readset['source_namespace']==evidence['source_root']
         and readset['target_namespace']==target and all(readset[k]==package[k] for k in ('static_manifest','git_index','import_closure')),'copy_readset_binding')
    root.raw(readset['authority']);limits=readset['limits']
    need(type(limits) is dict and set(limits)=={'max_files','max_file_bytes','max_total_bytes','authority'}
         and all(type(limits[k]) is int and limits[k]>0 for k in ('max_files','max_file_bytes','max_total_bytes'))
         and limits['max_files']<=128 and limits['max_file_bytes']<=LIMIT and limits['max_total_bytes']<=MAX_TOTAL,'copy_limits')
    root.raw(limits['authority'])
    expected={}
    def add(name,ref,root_source):
        path_parts(name,False);need(name not in expected,'copy_destination_collision');reference(ref);expected[name]=(ref,root_source)
    for name,pin in package['files'].items():add(source_prefix+'/'+name,{'path':evidence['source_root']+'/'+name,'sha256':pin},False)
    for key,name in FIXED_SIBLINGS.items():
        source='tools/delivery/'+name;folder='publisher_sibling_directory' if key in ('assets','publisher_observer') else ('root_directory' if key=='operator' else 'consumer_sibling_directory')
        add(relative(locations[folder])+'/'+name,{'path':evidence['source_root']+'/'+source,'sha256':package['files'][source]},False)
        need(op['mechanism_pins'][key]==package['files'][source],'mechanism_source_pin')
    for pin in op['mechanism_pins'].values():need(pin in package['files'].values(),'mechanism_package_pin')
    for key in (*RECORD_KINDS,'impact','alignment'):add('metadata/'+key+'.json',op[key],True)
    add('metadata/operation.json',operation_ref,True)
    header=reader.get(proposal['selected_header']);cfg=reader.get(proposal['configuration']);state=reader.get(proposal['target_state']);selected=reader.get(proposal['target_selection'])
    rows=readset['rows'];need(type(rows) is list and 1<=len(rows)<=limits['max_files'],'copy_rows_bound')
    selections={};destinations=set()
    for ident in header['selected_identifiers']:
        need(type(ident) is str and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}',ident),'selection_identifier')
        destination=_selected_destination(cfg,state,ident)
        need(destination['path'] not in destinations,'duplicate_selection_destination');destinations.add(destination['path'])
        name=runtime_prefix+'/selections/'+ident+'.json';matches=[r for r in rows if r.get('destination_relative')==name]
        need(len(matches)==1,'runtime_selection_copy_row');source=matches[0]['source']
        ref={k:source[k] for k in ('path','sha256')};metadata_reference(ref)
        need(ref['sha256']==destination['sha256'],'runtime_selection_raw_pin')
        add(name,ref,True);selections[ident]=(name,destination)
    need(len(rows)==len(expected),'closed_copy_readset')
    # Root writes this receipt last. It binds the ORIGINAL seal phase, not a new
    # operation identity or a fabricated installation receipt.
    receipt_path=target+'/seal-receipt.json';receipt_raw=_root_bytes(receipt_path);receipt_value=obj(receipt_raw)
    need(type(receipt_value) is dict and set(receipt_value)=={'version','kind','operation','seal_phase','files','scope'}
         and type(receipt_value['version']) is int and receipt_value['version']==1
         and receipt_value['kind']=='native-adoption-seal-receipt-v1' and receipt_value['operation']==operation_ref
         and type(receipt_value['files']) is dict and set(receipt_value['files'])==set(expected),'seal_receipt_binding')
    seal_phase=validate_phase(root.get(receipt_value['seal_phase']),operation_ref)
    need(seal_phase['phase']=='seal' and set(seal_phase['proofs'])=={'copy_readset'}
         and seal_phase['proofs']['copy_readset']==readset_ref,'same_seal_copy_readset')
    total=0;actual={}
    for row in rows:
        need(type(row) is dict and set(row)=={'source','destination_relative','destination_uid','destination_gid','destination_mode','authority'},'copy_row_fields')
        name=row['destination_relative'];path_parts(name,False);need(name in expected and name not in actual,'closed_copy_destination')
        ref,is_root=expected[name];source=row['source']
        need(type(source) is dict and set(source)=={'path','sha256','bytes','uid'}
             and {k:source[k] for k in ('path','sha256')}==ref and type(source['bytes']) is int and 0<=source['bytes']<=limits['max_file_bytes']
             and type(source['uid']) is int and source['uid']>=0 and (not is_root or source['uid']==0),'copy_source_binding')
        need(row['authority']==readset['authority'] and all(type(row[k]) is int and row[k]==v for k,v in
            (('destination_uid',0),('destination_gid',0),('destination_mode',0o444))),'copy_target_custody')
        total+=source['bytes'];need(total<=limits['max_total_bytes'],'copy_total_bound')
        need(receipt_value['files'][name]=={'sha256':ref['sha256'],'bytes':source['bytes']},'receipt_copy_pin')
        stage={'path':target+'/'+name,'sha256':ref['sha256']};raw=root.raw(stage)
        need(len(raw)==source['bytes'],'staged_raw_bytes');actual[name]=(stage,raw)
    _staged_inventory(target,set(expected)|{'seal-receipt.json'})
    originals={u['identifier']:u for u in root.get(op['current_facts'])['original_units']};issues=set()
    for ident,(name,destination) in selections.items():
        body=obj(actual[name][1]);need(body==selected[ident],'staged_selection_body')
        b=selection_body(body,op['owner'],originals[ident]['project_id'])
        need(b['issue_id'] not in issues,'duplicate_selection_identity')
        issues.add(b['issue_id'])
        if 'selection_sha256' in state['tasks'][ident].get('native_harness',{}):
            need(state['tasks'][ident]['native_harness']['selection_sha256']==fingerprint(body),'staged_selection_header')
    return readset,actual,selections,{'path':receipt_path,'sha256':sha(receipt_raw)}


def _staged_inventory(target,expected_files):
    expected_dirs={''}
    for name in expected_files:
        for parent in PurePosixPath(name).parents:
            if str(parent)!='.':expected_dirs.add(str(parent))
    files=set();dirs=set()
    def walk(fd,prefix):
        before=os.fstat(fd);no_acl(fd)
        need(before.st_uid==0 and before.st_gid==0 and stat.S_IMODE(before.st_mode)==0o755,'staged_directory_custody')
        dirs.add(prefix)
        with os.scandir(fd) as entries:
            for entry in entries:
                name=prefix+'/'+entry.name if prefix else entry.name;path_parts(name,False)
                info=entry.stat(follow_symlinks=False)
                if stat.S_ISDIR(info.st_mode):
                    need(name in expected_dirs,'extra_staged_directory')
                    child=os.open(entry.name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
                    try:walk(child,name)
                    finally:os.close(child)
                else:
                    need(name in expected_files and stat.S_ISREG(info.st_mode) and info.st_nlink==1
                         and info.st_uid==info.st_gid==0 and stat.S_IMODE(info.st_mode)==0o444,'extra_or_unqualified_staged_file')
                    files.add(name)
        after=os.fstat(fd)
        need(all(getattr(before,k)==getattr(after,k) for k in ('st_dev','st_ino','st_mode','st_uid','st_gid','st_mtime_ns','st_ctime_ns')),
             'changed_staged_directory')
    fd=_directory(target,root_custody=True)
    try:walk(fd,'')
    finally:os.close(fd)
    need(files==expected_files and dirs==expected_dirs,'complete_staged_inventory')


def prepare(operation_ref,phase_ref):
    """UID1000 read-only manifest; no apply, writer, selector, or replay path."""
    actor();metadata_reference(operation_ref);metadata_reference(phase_ref)
    try:
        root=RootReader();op=validate_operation(root.get(operation_ref));phase=validate_phase(root.get(phase_ref),operation_ref)
        need(phase['phase']=='prepare' and 'copy_readset' in phase['proofs'],'prepare_phase_copy_readset')
        current,proposal,package=_collect(root,op,phase)
        need(current['owner']==proposal['owner']==op['owner'] and current['project_scope']==proposal['project_scope']==op['project_scope']
             and current['source']==op['baseline'] and proposal['baseline']==op['baseline'] and proposal['target']==package['source']==op['target']
             and proposal['operation_id']==op['operation_id'] and proposal['current_facts']==op['current_facts'],'operation_graph')
        propose(current,proposal,package,observed=root.observed)
        reader=Reader(root.observed,package);_,values=validate_facts(reader,current,proposal,package)
        reader.current_payloads(op,current,fresh=True)
        at=datetime.fromisoformat(current['observed_at']);age=(datetime.now(timezone.utc)-at).total_seconds();fresh=current['proof_freshness']
        need(-fresh['max_future_skew_seconds']<=age<=fresh['max_age_seconds'],'current_facts_stale')
        name='tools/delivery/native_adoption_assets.py'
        need(package['files'][name]==op['mechanism_pins']['assets'],'assets_source_pin')
        _root_bytes(str(Path(__file__).absolute()),op['mechanism_pins']['assets'])
        readset,actual,selections,receipt_ref=_closed_copies(root,op,operation_ref,phase,package,proposal,reader)
        # This is the one explicit nonsecret fixed binding read authorised by
        # the existing protected-owner install contract. Never a metadata argv.
        binding_raw=_root_bytes(CURRENT_BINDING,fixed_binding=True);binding=obj(binding_raw)
        need(type(binding) is dict and set(binding)==set('schema runtime config_sha256 catalog_sha256 source_root python_sha256'.split())
             and binding['schema']=='protected-current-owner-v1','actual_protected_owner_binding')
        for key in ('config_sha256','catalog_sha256','python_sha256'):
            need(type(binding[key]) is str and re.fullmatch('[0-9a-f]{64}',binding[key]),'actual_binding_pin')
        path_parts(binding['runtime']);path_parts(binding['source_root'])
        need(binding['runtime']==package['locations']['installed_runtime_root'],'nonrelocating_runtime_required')
        need(values['target'][1]['expires_at']>datetime.now(timezone.utc).timestamp(),'target_policy_expired')
        before_refs,observed_refs=reader.current_payloads(op,current,fresh=False)
        need(binding['config_sha256']==observed_refs['configuration']['sha256'],'actual_before_configuration_binding')
        cfg=values['target'][0];runtime=binding['runtime']
        need(runtime.startswith(cfg['runtime_root']+'/'),'current_runtime_parent')
        files=[];seen=set()
        def install(purpose,identifier,source,destination):
            reference(source);reference(destination)
            need(source['sha256']==destination['sha256'] and destination['path'] not in seen,'install_ref_binding')
            need(not destination['path'].startswith(package['locations']['artifact_root']+'/'),'installed_destination_not_stage')
            seen.add(destination['path']);metadata=_destination_metadata(destination['path'])
            need(type(metadata) is dict and set(metadata)=={'uid','gid','mode'}
                 and all(type(v) is int and v>=0 for v in metadata.values()) and metadata['mode']<=0o777,'actual_destination_metadata')
            files.append(dict(purpose=purpose,identifier=identifier,source=source,destination=destination,**metadata))
        install('configuration',None,proposal['configuration'],{'path':CURRENT_CONFIGURATION,'sha256':proposal['configuration']['sha256']})
        for purpose,key in (('policy','owner_intake_policy'),('review_template','native_review_template')):
            install(purpose,None,proposal[purpose],cfg[key])
        install('state',None,proposal['target_state'],{'path':runtime+'/current-owner.json','sha256':proposal['target_state']['sha256']})
        for ident,(name,destination) in sorted(selections.items()):
            need(destination['path'].startswith(cfg['runtime_root']+'/'),'selection_runtime_scope')
            install('selection',ident,actual[name][0],destination)
        # No binding target row without an explicit Root-authored input ref.
        # No private publisher row: only its fixed Root writer may replace P.
        result=dict(version=1,kind='native-adoption-install-manifest-v1',operation=operation_ref,phase=phase_ref,
            source_package=op['source_package'],target_proposal=op['target_proposal'],current_facts=op['current_facts'],
            source=op['target'],authority=readset['authority'],copy_readset=phase['proofs']['copy_readset'],seal_receipt=receipt_ref,
            current_binding={'path':CURRENT_BINDING,'sha256':sha(binding_raw)},runtime=runtime,
            before={key:observed_refs[key] for key in ('configuration','policy','review_template','state','selection')},
            files=files,publisher_configuration=proposal['publisher_patch'])
        bounded(result);return result
    except Refused:raise
    except (OSError,KeyError,TypeError,ValueError,IndexError,AttributeError,RecursionError):raise Refused('canonical_prepare_hold') from None


def main():
    try:
        actor();parser=argparse.ArgumentParser(description='Read-only canonical V1 assets')
        parser.add_argument('--operation-ref',required=True);parser.add_argument('--phase-ref',required=True)
        parser.add_argument('--mode',required=True,choices=('propose','prepare'));args=parser.parse_args()
        need(len(args.operation_ref)<=8192 and len(args.phase_ref)<=8192,'bounded_actor_refs')
        operation_ref=obj(args.operation_ref.encode());phase_ref=obj(args.phase_ref.encode())
        if args.mode=='prepare':result=prepare(operation_ref,phase_ref)
        else:
            root=RootReader();op=validate_operation(root.get(operation_ref));phase=validate_phase(root.get(phase_ref),operation_ref)
            need(phase['phase'] in ('describe','prepare'),'propose_phase')
            current,proposal,package=_collect(root,op,phase)
            need(current['owner']==proposal['owner']==op['owner'] and current['project_scope']==proposal['project_scope']==op['project_scope']
                 and current['source']==op['baseline'] and proposal['current_facts']==op['current_facts']
                 and proposal['operation_id']==op['operation_id'] and proposal['target']==op['target']
                 and proposal['baseline']==op['baseline'],'operation_graph')
            result=propose(current,proposal,package,observed=root.observed)
        sys.stdout.buffer.write(wire(result));return 0
    except (Refused,OSError,KeyError,TypeError,ValueError,IndexError,AttributeError,RecursionError):
        sys.stderr.write('Refused: canonical_v1_assets_hold\n');return 2


if __name__=='__main__':sys.exit(main())
