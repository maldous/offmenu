"""Canonical V1 adoption bootstrap: pure approved bytes, no maintained imports.

Historical formats remain Git evidence only. This module has no compatibility
reader, conversion, callback, state repair, provider or service operation.
"""
import sys
if __name__=='__main__' and not (sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode):
    sys.stderr.write('Canonical V1 sealer requires isolated no-site/no-bytecode execution\n')
    raise SystemExit(2)
import argparse
import ast
import hashlib
import json
import os
from pathlib import PurePosixPath
import re
import stat
import subprocess
from datetime import datetime, timezone
from uuid import UUID

LIMIT=16*1024*1024
FIELDSETS={'native-adoption-current-facts-v1': ['version', 'kind', 'owner', 'observed_at', 'project_scope', 'source', 'configuration', 'policy', 'review_template', 'state', 'selection', 'original_units', 'semantic_consumers', 'authority', 'provenance', 'proof_freshness'], 'native-adoption-target-proposal-v1': ['version', 'kind', 'operation_id', 'owner', 'project_scope', 'baseline', 'target', 'current_facts', 'configuration', 'policy', 'review_template', 'publisher_patch', 'selected_header', 'typed_changes', 'retained_grants_fingerprint', 'retained_unknowns_fingerprint', 'retained_roles_profiles_fingerprint', 'target_state', 'target_selection'], 'native-adoption-source-package-v1': ['version', 'kind', 'source', 'files', 'static_manifest', 'git_evidence', 'import_closure', 'fixed_siblings', 'git_index', 'locations'], 'native-adoption-source-acceptance-v1': ['version', 'kind', 'decision', 'owner', 'project_scope', 'source', 'source_package', 'source_manifest_sha256', 'author_result', 'independent_review'], 'native-adoption-selected-header-v1': ['version', 'kind', 'owner', 'project_scope', 'baseline', 'target', 'current_state', 'current_configuration', 'current_selection', 'selected_identifiers', 'rows', 'whole_before_fingerprint', 'whole_after_fingerprint', 'unchanged_projection_fingerprint', 'header_only', 'no_history_or_effect_changes', 'review', 'target_state', 'target_selection', 'allowed_header_changes'], 'native-adoption-static-manifest-v1': ['version', 'kind', 'source', 'files'], 'native-adoption-git-evidence-v1': ['version', 'kind', 'source', 'repository', 'source_root'], 'native-adoption-import-closure-v1': ['version', 'kind', 'source', 'files'], 'native-adoption-git-index-v1': ['version', 'kind', 'source', 'repository', 'files'], 'native-adoption-copy-readset-v1': ['version', 'kind', 'operation', 'source_namespace', 'target_namespace', 'authority', 'static_manifest', 'git_index', 'import_closure', 'rows', 'limits']}
RUNTIME_FIELDS={'runtimeConfiguration': {'required': ['version', 'owner', 'runtime_root', 'catalog', 'source_head', 'source_sha256', 'workflow_sha256', 'policy_sha256', 'installation_sha256'], 'allowed': ['version', 'owner', 'runtime_root', 'catalog', 'source_head', 'source_sha256', 'workflow_sha256', 'policy_sha256', 'installation_sha256', 'qualified_successor', 'project_route', 'project_routes', 'normal_intake', 'completed_native_validations', 'completed_executor_revisions', 'native_review_policies', 'native_review_template', 'native_review_runtime_rework', 'catalog_versions', 'native_harness_boundaries', 'owner_intake_policy']}, 'runtimePolicy': {'required': ['schema', 'owner', 'source_head', 'source_branch', 'coordinator_runtime', 'expires_at', 'resource_ceiling', 'provider_requirements', 'installation', 'contracts'], 'allowed': ['schema', 'owner', 'source_head', 'source_branch', 'coordinator_runtime', 'expires_at', 'resource_ceiling', 'provider_requirements', 'installation', 'contracts', 'workclass', 'project_source', 'legacy_metadata', 'task_source_roles', 'javascript_validation', 'web_intake', 'project_contexts', 'new_work', 'delivery_tail']}, 'runtimeReviewTemplate': {'required': ['schema', 'owner', 'reviewer_owner', 'project_id', 'source_head', 'source_sha256', 'installation_sha256', 'source_root', 'validation_receipt_name', 'provider', 'model', 'effort', 'resources', 'acceptance', 'timeout_seconds', 'require_stopped_child', 'role', 'producer'], 'allowed': ['schema', 'owner', 'reviewer_owner', 'project_id', 'source_head', 'source_sha256', 'installation_sha256', 'source_root', 'validation_receipt_name', 'provider', 'model', 'effort', 'resources', 'acceptance', 'timeout_seconds', 'require_stopped_child', 'role', 'producer']}}
OPERATION_FIELDS=frozenset(('version','kind','operation_id','owner','project_scope','baseline','target',
    'current_facts','target_proposal','source_package','source_acceptance','impact','alignment',
    'mechanism_pins','artifact_namespace'))
RECORD_KINDS={'current_facts':'native-adoption-current-facts-v1',
    'target_proposal':'native-adoption-target-proposal-v1',
    'source_package':'native-adoption-source-package-v1',
    'source_acceptance':'native-adoption-source-acceptance-v1'}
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


def obj(raw):
    def pairs(items):
        out={}
        for key,value in items:
            need(key not in out,'duplicate_json_key');out[key]=value
        return out
    try:
        return json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda _:need(False,'nonfinite_json'))
    except (UnicodeError,RecursionError,json.JSONDecodeError): raise Refused('invalid_json') from None


def path_parts(value, absolute=True):
    need(type(value) is str and 0 < len(value) <= 2048 and '\\' not in value
         and not value.startswith('//') and not any(ord(c)<32 for c in value),'canonical_path')
    p=PurePosixPath(value)
    need(str(p)==value and p.is_absolute()==absolute
         and all(v not in ('.','..','') for v in p.parts[1:] if absolute)
         and (absolute or all(v not in ('.','..','') for v in p.parts)),'canonical_path')
    return p.parts[1:] if absolute else p.parts


def no_acl(fd):
    need(not {'system.posix_acl_access','system.posix_acl_default'} & set(os.listxattr(fd)), 'acl_requires_reconcile')


def directory(value, sealed=False):
    """Open each path component with O_NOFOLLOW, retaining no user config."""
    parts=path_parts(value);fd=os.open('/',os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        for part in ('',*parts):
            if part:
                child=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
                os.close(fd);fd=child
            if sealed:
                info=os.fstat(fd)
                need(info.st_uid==0 and not info.st_mode&0o022,'root_directory_custody');no_acl(fd)
        return fd
    except BaseException:
        os.close(fd);raise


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


def read_ref(ref, *, sealed=False, expected_uid=None, expected_bytes=None):
    reference(ref)
    if sealed:metadata_reference(ref)
    parts=path_parts(ref['path'])
    need(parts,'input_file_required')
    parent=directory(str(PurePosixPath(ref['path']).parent),sealed=sealed)
    try:fd=os.open(parts[-1],os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent)
    finally:os.close(parent)
    try:
        before=os.fstat(fd)
        need(stat.S_ISREG(before.st_mode) and before.st_nlink==1 and 0<=before.st_size<=LIMIT,'input_custody_or_bound')
        need(expected_uid is None or before.st_uid==expected_uid,'input_owner')
        need(expected_bytes is None or before.st_size==expected_bytes,'input_bytes')
        if sealed:
            need(before.st_uid==0 and stat.S_IMODE(before.st_mode)==0o444,'root_approval_custody')
            no_acl(fd)
        raw=b''
        while len(raw)<=before.st_size:
            chunk=os.read(fd,min(1048576,before.st_size+1-len(raw)))
            if not chunk:break
            raw+=chunk
        after=os.fstat(fd)
        keys=('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')
        need(all(getattr(before,k)==getattr(after,k) for k in keys)
             and len(raw)==before.st_size and sha(raw)==ref['sha256'],'unstable_or_changed_input')
        return raw
    finally:os.close(fd)


def record(value, kind):
    need(type(value) is dict and type(value.get('version')) is int and value['version']==1
         and value.get('kind')==kind,'canonical_v1_record_required')
    if kind in FIELDSETS:need(set(value)==set(FIELDSETS[kind]),'canonical_record_fields')
    return value


def load_root(ref):
    return obj(read_ref(metadata_reference(ref),sealed=True))


def operation(value):
    record(value,'native-adoption-operation-v1')
    need(set(value)==OPERATION_FIELDS,'canonical_operation_fields')
    epoch(value['baseline']);epoch(value['target'])
    need(value['baseline']!=value['target'],'successor_required')
    need(type(value['operation_id']) is str and re.fullmatch('[0-9a-f]{64}',value['operation_id']),'operation_id')
    for name in ('owner',):
        need(type(value[name]) is str and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}',value[name]),'operation_identity')
    for name in (*RECORD_KINDS,'impact','alignment'):metadata_reference(value[name])
    project_scope(value['project_scope'])
    need(type(value['mechanism_pins']) is dict and set(value['mechanism_pins'])==MECHANISM_KEYS
         and all(type(p) is str and re.fullmatch('[0-9a-f]{64}',p) for p in value['mechanism_pins'].values()),'mechanism_pins')
    return value


def fingerprint(value):return sha(wire(value)[:-1])


def project_scope(scope):
    need(type(scope) is dict and set(scope)=={'repository','projects','allowed_paths','allowed_outcomes'}
         and type(scope['repository']) is str and re.fullmatch('[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',scope['repository']),
         'project_scope')
    need(type(scope['projects']) is list and scope['projects'],'project_scope')
    ids=[]
    for row in scope['projects']:
        need(type(row) is dict and set(row)=={'project_id','team_id','roles'},'project_binding')
        for key in ('project_id','team_id'):
            try:need(type(row[key]) is str and str(UUID(row[key]))==row[key],'project_uuid')
            except ValueError:raise Refused('project_uuid') from None
        need(type(row['roles']) is list and row['roles'] and all(type(r) is str and r for r in row['roles'])
             and len(row['roles'])==len(set(row['roles'])),'project_roles')
        ids.append(row['project_id'])
    need(len(ids)==len(set(ids)),'duplicate_project')
    need(type(scope['allowed_paths']) is list and len(scope['allowed_paths'])==len(set(scope['allowed_paths'])),'project_paths')
    for path in scope['allowed_paths']:path_parts(path,False)
    outcomes=scope['allowed_outcomes']
    need(type(outcomes) is list and outcomes and all(v in ('observe','prepare','adopt') for v in outcomes)
         and len(outcomes)==len(set(outcomes)),'project_outcomes')


def phase(value, operation_ref):
    record(value,'native-adoption-phase-v1')
    need(set(value)=={'version','kind','operation','phase','proofs'} and value['operation']==operation_ref,
         'same_operation_reference')
    need(value['phase'] in ('describe','seal','reconcile') and type(value['proofs']) is dict
         and set(value['proofs'])=={'copy_readset'},'bootstrap_phase_copy_readset_only')
    metadata_reference(value['proofs']['copy_readset'])
    return value


def namespace(value):
    need(type(value) is dict and set(value)=={'root','operation_directory'},'artifact_namespace')
    root=value['root'];path_parts(root)
    name=value['operation_directory'];path_parts(name,False)
    need('/' not in name and len(name)<=200,'operation_directory')
    target=root+'/'+name
    metadata_reference({'path':target+'/seal-receipt.json','sha256':'0'*64})
    return target


def package_sources(package, expected_source, repository, *, objects_only=False):
    record(package,'native-adoption-source-package-v1')
    need(package['source']==expected_source and package['fixed_siblings']==FIXED_SIBLINGS,'source_package_fields')
    pins=pin_map(package['files'])
    # These are finite bootstrap data descriptors, not executable schema hooks.
    static=load_root(package['static_manifest']);closure=load_root(package['import_closure']);evidence=load_root(package['git_evidence'])
    record(static,'native-adoption-static-manifest-v1');record(closure,'native-adoption-import-closure-v1')
    record(evidence,'native-adoption-git-evidence-v1')
    need(set(static)==set(closure)=={'version','kind','source','files'}
         and static['source']==closure['source']==expected_source and static['files']==pins
         and pin_map(closure['files'])==pins,'source_package_closed_manifests')
    need(evidence['source']==expected_source,'source_package_git_evidence')
    root=evidence['source_root'];repo=evidence['repository'];path_parts(repo)
    index=dict(**expected_source,source_root=root,files={n:{'path':root+'/'+n,'sha256':p} for n,p in pins.items()})
    outputs=source_bytes(index,pins,expected_source['head'],expected_source['tree'],repository=repo,objects_only=objects_only)
    git_index=record(load_root(package['git_index']),'native-adoption-git-index-v1')
    need(git_index['source']==expected_source and git_index['repository']==repo
         and set(git_index['files'])==set(pins),'source_package_git_index')
    for name in pins:
        entry=git(repo,'ls-tree',expected_source['head'],'--',name).split()
        need(entry[:2] in ([b'100644',b'blob'],[b'100755',b'blob']),'regular_git_source')
        need(git_index['files'][name]=={'git_oid':entry[2].decode(),'sha256':pins[name],'mode':entry[0].decode()},'git_index_blob_identity')
    for name in FIXED_SIBLINGS.values():need('tools/delivery/'+name in pins,'fixed_sibling_source_closure')
    return outputs,pins


def bound_record(ref, kind, op):
    value=record(load_root(ref),kind)
    need(value['owner']==op['owner'] and value['project_scope']==op['project_scope'],'record_owner_project_scope')
    return value


def runtime_record(ref, name):
    value=load_root(ref);spec=RUNTIME_FIELDS[name]
    need(type(value) is dict and set(spec['required'])<=set(value)<=set(spec['allowed']), 'runtime_v1_fields')
    if name=='runtimeConfiguration':need(type(value['version']) is int and value['version']==1,'runtime_configuration_v1')
    elif name=='runtimePolicy':need(value['schema']=='offmenu-owner-policy-intake/1','runtime_policy_v1')
    else:need(value['schema']=='native-review-template-v1','runtime_template_v1')
    return value


def current_payloads(op,current,*,fresh=True):
    """Resolve authorised V1 declarations and independent observed byte refs."""
    payloads={};observations={}
    required={'version','kind','payload_type','source','observed_at','observed','authorised_payload',
              'canonical_requirements','authority','observed_semantics_fingerprint','authorised_semantics_fingerprint'}
    for key in ('configuration','policy','review_template','state','selection'):
        fact=load_root(current[key])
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
            read_ref(metadata_reference(fact[name]),sealed=True)
        payloads[key]=metadata_reference(fact['authorised_payload'])
        observations[key]=metadata_reference(fact['observed'])
    return payloads,observations


def original_metadata_witness(current, original):
    """Retain the getter Ref; read only its unique sealed byte witness."""
    metadata_reference(original)
    matches=[]
    for ref in current['provenance']['current_observations']:
        metadata_reference(ref)
        if ref['sha256']==original['sha256']:matches.append(ref)
    need(len(matches)==1,'original_metadata_unique_witness')
    witness=matches[0]
    need(witness['path']!=original['path'],'original_metadata_separate_witness')
    return read_ref(witness,sealed=True)


def selection_purposes(current, identifiers):
    """Join existing Root stage intent; this does not qualify SDK observations."""
    consumers=current['semantic_consumers']
    need(type(consumers) is list and len(consumers)==len(SEMANTIC_ROLES)
         and all(type(v) is dict and (v.get('id'),v.get('role'))==slot
                 for v,slot in zip(consumers,SEMANTIC_ROLES)), 'selection_purpose_slots')
    def readback(value, side):
        axes=value.get(side)
        need(type(axes) is dict and type(axes.get('recovery')) is dict,'selection_purpose_declaration')
        return axes['recovery'].get('selected_readback')
    baseline=readback(consumers[5],'current');stages=readback(consumers[5],'required')
    need(type(baseline) is dict and set(baseline)==set(identifiers)
         and type(stages) is dict and set(stages)=={'prepared','installed'}
         and all(type(v) is dict and set(v)==set(identifiers) for v in stages.values()),
         'selection_purpose_scope')
    purposes={}
    for identifier in identifiers:
        observations=[baseline[identifier],stages['prepared'][identifier],stages['installed'][identifier]]
        need(all(type(v) is dict and v.get('purpose') in
                 ('metadata-recovery','current-context-validation') for v in observations),
             'selection_purpose_required')
        need(all(v['purpose']==observations[0]['purpose'] for v in observations),'selection_purpose_stage_agreement')
        purposes[identifier]=observations[0]['purpose']
    for consumer in consumers[3:5]:
        original=readback(consumer,'current');future=readback(consumer,'required')
        matches=[name for name,value in baseline.items() if value==original]
        need(len(matches)==1 and type(future) is dict and set(future)==set(stages)
             and all(future[stage]==stages[stage][matches[0]] for stage in stages),
             'selection_purpose_boundary_agreement')
    return purposes


def typed_inputs(op,current,proposal,*,fresh=True):
    """Check actual V1 runtime payloads as approved DATA; never install or convert."""
    before_refs,observed_refs=current_payloads(op,current,fresh=fresh)
    values={}
    for label,parent in (('before',before_refs),('target',proposal)):
        cfg=runtime_record(parent['configuration'],'runtimeConfiguration')
        policy=runtime_record(parent['policy'],'runtimePolicy')
        template=runtime_record(parent['review_template'],'runtimeReviewTemplate')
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
    evidence=load_root(load_root(op['source_package'])['git_evidence']);repo=evidence['repository']
    need(git(repo,'rev-parse',op['baseline']['head']+'^{tree}').decode().strip()==op['baseline']['tree'],'actual_baseline_git_epoch')
    git(repo,'merge-base','--is-ancestor',op['baseline']['head'],op['target']['head'])
    for name,pin in pin_map(cfg['source_sha256']).items():
        need(sha(git(repo,'show',op['baseline']['head']+':'+name))==pin,'actual_baseline_source_pin')
    targetpins=load_root(op['source_package'])['files']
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
    header=bound_record(proposal['selected_header'],'native-adoption-selected-header-v1',op)
    need(header['baseline']==op['baseline'] and header['target']==op['target']
         and header['current_state']==observed_refs['state'] and header['current_configuration']==observed_refs['configuration']
         and header['current_selection']==observed_refs['selection']
         and header['target_state']==proposal['target_state'] and header['target_selection']==proposal['target_selection']
         and header['header_only'] is True and header['no_history_or_effect_changes'] is True,'selected_header_scope')
    state=load_root(observed_refs['state']);afterstate=load_root(proposal['target_state'])
    selections=load_root(observed_refs['selection']);afterselections=load_root(proposal['target_selection'])
    declared_state=load_root(before_refs['state']);declared_selections=load_root(before_refs['selection'])
    need(type(state) is dict and type(state.get('tasks')) is dict and type(afterstate) is dict
         and type(afterstate.get('tasks')) is dict and type(selections) is dict and type(afterselections) is dict
         and type(declared_state) is dict and type(declared_state.get('tasks')) is dict
         and type(declared_selections) is dict and set(selections)==set(afterselections)==set(declared_selections), 'complete_state_selection')
    ids=header['selected_identifiers'];rows=header['rows']
    need(type(ids) is list and ids and len(ids)==len(set(ids)) and len(rows)==len(ids)
         and {r['identifier'] for r in rows}==set(ids) and set(ids)==set(selections),'selected_identifiers')
    purposes=selection_purposes(current,ids)
    originals={u['identifier']:u for u in current['original_units']}
    need(len(originals)==len(current['original_units']) and set(ids)<=set(originals),'original_unit_identifiers')
    for row in rows:
        ident=row['identifier'];before=selections[ident];after=afterselections[ident];unit=originals[ident]
        need(type(unit) is dict and set(unit)=={'version','kind','identifier','project_id','role','generation',
             'original_qualification','original_attempt','identityRef','sourceRef'} and type(unit['version']) is int
             and unit['version']==1 and unit['kind']=='native-adoption-original-unit-v1', 'original_unit_fields')
        projects={p['project_id']:p for p in op['project_scope']['projects']}
        need(unit['project_id'] in projects and unit['role'] in projects[unit['project_id']]['roles'],'original_unit_project_role')
        identity=load_root(unit['identityRef'])
        need(type(identity) is dict and set(identity)=={'version','kind','category','fingerprint','evidence','reader'}
             and type(identity['version']) is int and identity['version']==1
             and identity['kind']=='native-adoption-unit-identity-v1'
             and type(identity['fingerprint']) is str and re.fullmatch('[0-9a-f]{64}',identity['fingerprint'])
             and (identity['category'],identity['reader']) in (('native-unit','CurrentWork.gate_binding'),
                 ('retained-intake','stokowski_prepare.owner_policy_qualification_record')),'original_unit_identity')
        need((unit['generation'] is None if identity['category']=='native-unit' else
             type(unit['generation']) is str and re.fullmatch('[0-9a-f]{64}',unit['generation'])), 'original_generation_category')
        for ref in (identity['evidence'],unit['sourceRef']):
            read_ref(metadata_reference(ref),sealed=True)
        for ref in (unit['original_qualification'],unit['original_attempt']):
            original_metadata_witness(current,ref)
        need(set(row)=={'identifier','before_fingerprint','after_fingerprint','invariant_identity','invariant_source','invariant_generation'}
             and row['before_fingerprint']==fingerprint(before) and row['after_fingerprint']==fingerprint(after)
             and row['invariant_identity']==identity['fingerprint'] and row['invariant_source']==unit['sourceRef']['sha256']
             and row['invariant_generation']==unit['generation'],'selected_header_invariants')
        for label,selected in (('observed',before),('authorised',declared_selections[ident])):
            need(type(selected) is dict and all(type(selected.get(k)) is dict for k in ('binding','context','packet')),
                 'complete_selection_record')
            expected=copy_json(selected)
            ctx=expected['context'].get('pending_unit_review')
            if ctx is not None and purposes[ident]=='current-context-validation':
                if label=='authorised':
                    need(ctx['source_head']==cfg['source_head'] and ctx['source_sha256']==cfg['source_sha256'],'before_selection_source')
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


def runtime_selection_copies(op,proposal,readset,runtime_prefix):
    """Exact raw inputs for selected runtime records; never read installed refs."""
    cfg=runtime_record(proposal['configuration'],'runtimeConfiguration')
    state=load_root(proposal['target_state']);selected=load_root(proposal['target_selection'])
    header=bound_record(proposal['selected_header'],'native-adoption-selected-header-v1',op)
    originals={u['identifier']:u for u in load_root(op['current_facts'])['original_units']}
    boundaries=cfg.get('native_harness_boundaries',{})
    need(type(boundaries) is dict,'selection_destination_map')
    copies={};destinations=set();issues=set()
    for ident in header['selected_identifiers']:
        need(type(ident) is str and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}',ident),'selection_identifier')
        task=state['tasks'][ident];publication=task.get('native_publication',{})
        need(type(publication) is dict,'selection_destination_task')
        refs=[r for r in (boundaries.get(ident),publication.get('selection')) if r is not None]
        need(refs and all(reference(r)==refs[0] for r in refs),'ambiguous_selection_destination')
        destination=refs[0]
        need(destination['path'] not in destinations,'duplicate_selection_destination')
        destinations.add(destination['path'])
        body=selected[ident]
        need(type(body) is dict and set(body)=={'binding','context','packet'}
             and type(body['binding']) is dict and type(body['context']) is dict,'runtime_selection_body')
        binding=body['binding']
        need(set(binding)=={'issue_id','project_id','owner','packet_sha256','operation_id','phase','unit_sha256'}
             and binding['owner']==op['owner'] and binding['project_id']==originals[ident]['project_id']
             and binding['phase'] in ('linear','integration','release')
             and type(binding['issue_id']) is str and re.fullmatch('[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}',binding['issue_id'])
             and binding['issue_id']!='00000000-0000-0000-0000-000000000000'
             and all(type(binding[k]) is str and re.fullmatch('[0-9a-f]{64}',binding[k])
                     for k in ('packet_sha256','operation_id','unit_sha256')),'runtime_selection_identity')
        need(binding['issue_id'] not in issues,'duplicate_selection_identity');issues.add(binding['issue_id'])
        reference(body['packet'])
        if 'selection_sha256' in task.get('native_harness',{}):
            need(task['native_harness']['selection_sha256']==fingerprint(body),'runtime_selection_header')
        name=runtime_prefix+'/selections/'+ident+'.json'
        rows=[r for r in readset['rows'] if r.get('destination_relative')==name]
        need(len(rows)==1,'runtime_selection_copy_row')
        row=rows[0];source=row['source']
        need(type(source) is dict and set(source)=={'path','sha256','bytes','uid'}
             and type(source['uid']) is int and source['uid']==0
             and type(source['bytes']) is int and 0<=source['bytes']<=LIMIT
             and source['sha256']==destination['sha256'] and row['authority']==readset['authority']
             and all(type(row[k]) is int and row[k]==v for k,v in
                 (('destination_uid',0),('destination_gid',0),('destination_mode',0o444))), 'runtime_selection_copy_authority')
        ref=metadata_reference({k:source[k] for k in ('path','sha256')})
        raw=read_ref(ref,sealed=True,expected_uid=0,expected_bytes=source['bytes'])
        need(obj(raw)==body,'runtime_selection_exact_body')
        copies[name]=(ref,raw,True)
    return copies


def _prepare(operation_ref, phase_ref):
    """Read only canonical Root-approved metadata and immutable Git bytes."""
    metadata_reference(operation_ref);metadata_reference(phase_ref)
    opraw=read_ref(operation_ref,sealed=True);op=operation(obj(opraw))
    ph=phase(load_root(phase_ref),operation_ref)
    readset=record(load_root(ph['proofs']['copy_readset']),'native-adoption-copy-readset-v1')
    limits=readset['limits']
    need(type(limits) is dict and set(limits)=={'max_files','max_file_bytes','max_total_bytes','authority'}
         and all(type(limits[k]) is int and limits[k]>0 for k in ('max_files','max_file_bytes','max_total_bytes'))
         and limits['max_files']<=128 and limits['max_file_bytes']<=LIMIT and limits['max_total_bytes']<=16*LIMIT,'copy_readset_limits')
    rows=readset['rows']
    need(type(rows) is list and len(rows)<=limits['max_files'],'copy_readset_file_bound')
    declared=0
    for row in rows:
        source=row['source'];reference({k:source[k] for k in ('path','sha256')})
        need(type(source['bytes']) is int and 0<=source['bytes']<=limits['max_file_bytes'],'copy_readset_byte_bound')
        declared+=source['bytes']
    need(declared<=limits['max_total_bytes'],'copy_readset_total_bound')
    read_ref(metadata_reference(limits['authority']),sealed=True)
    target=namespace(op['artifact_namespace'])
    data={key:load_root(op[key]) for key in RECORD_KINDS}
    for key,kind in RECORD_KINDS.items():record(data[key],kind)
    current=data['current_facts'];proposal=data['target_proposal'];package=data['source_package'];accepted=data['source_acceptance']
    for value in (current,proposal,accepted):
        need(value['owner']==op['owner'] and value['project_scope']==op['project_scope'],'current_owner_project_scope')
    need(current['source']==op['baseline'] and current['provenance']['construction']=='direct-authoritative-v1'
         and current['provenance']['requirements'] and current['provenance']['current_observations'], 'direct_fresh_current_facts')
    need(set(current['provenance'])=={'requirements','current_observations','construction','retained_fact_fingerprint','intent_nonce'}
         and all(type(current['provenance'][k]) is str and re.fullmatch('[0-9a-f]{64}',current['provenance'][k])
                 for k in ('intent_nonce','retained_fact_fingerprint')),'current_intent_provenance')
    need(op['operation_id']==fingerprint({k:op[k] for k in ('owner','project_scope','baseline','target')} |
         {'intent_nonce':current['provenance']['intent_nonce']}),'operation_intent_identity')
    freshness=current['proof_freshness']
    need(type(freshness) is dict and set(freshness)=={'max_age_seconds','max_future_skew_seconds','authority'}
         and type(freshness['max_age_seconds']) is int and freshness['max_age_seconds']>0
         and type(freshness['max_future_skew_seconds']) is int and freshness['max_future_skew_seconds']>=0,'current_fact_freshness_policy')
    metadata_reference(freshness['authority'])
    if ph['phase']!='reconcile':
        observed=datetime.fromisoformat(current['observed_at'])
        need(observed.tzinfo is not None,'current_fact_timezone')
        age=(datetime.now(timezone.utc)-observed).total_seconds()
        need(-freshness['max_future_skew_seconds']<=age<=freshness['max_age_seconds'],'current_facts_stale')
    consumers=current['semantic_consumers']
    need(type(consumers) is list and len(consumers)==len(SEMANTIC_ROLES),'seven_semantic_slots')
    for value,(ident,role) in zip(consumers,SEMANTIC_ROLES):
        need(type(value) is dict and set(value)=={'id','role','current','required'}
             and value['id']==ident and value['role']==role,'semantic_slot_identity')
        for key in ('current','required'):
            need(type(value[key]) is dict and set(value[key])==AXES
                 and all(type(v) is dict for v in value[key].values()),'seven_semantic_axes')
    need(proposal['operation_id']==op['operation_id'] and proposal['baseline']==op['baseline']
         and proposal['target']==op['target'] and proposal['current_facts']==op['current_facts'],'target_proposal_binding')
    need(accepted['decision']=='accepted-source-only' and accepted['source']==op['target']
         and accepted['source_package']==op['source_package']
         and accepted['source_manifest_sha256']==package['static_manifest']['sha256'],'reviewed_source_package')
    # Witnesses are pinned Root metadata, not interpreted old application inputs.
    for ref in [accepted['author_result'],accepted['independent_review'],current['authority'],
                *current['provenance']['requirements'],*current['provenance']['current_observations']]:
        metadata_reference(ref)
    code,pins=package_sources(package,op['target'],op['project_scope']['repository'],objects_only=ph['phase']=='reconcile')
    typed_inputs(op,current,proposal,fresh=ph['phase']!='reconcile')
    read_ref({'path':os.path.abspath(__file__),'sha256':op['mechanism_pins']['sealer']})
    locations=package['locations']
    need(type(locations) is dict and set(locations)=={'prepared_source_root','installed_source_root','prepared_runtime_root',
         'installed_runtime_root','artifact_root','publisher_sibling_directory','consumer_sibling_directory','root_directory'},'package_locations')
    for path in locations.values():path_parts(path)
    need(locations['artifact_root']==target,'package_artifact_namespace')
    def relative(path):
        need(path.startswith(target+'/'),'prepared_output_namespace')
        value=path[len(target)+1:];path_parts(value,False);return value
    prefix=relative(locations['prepared_source_root']);runtime_prefix=relative(locations['prepared_runtime_root'])
    expected={};evidence=load_root(package['git_evidence']);source_root=evidence['source_root']
    for name,pin in pins.items():
        expected[prefix+'/'+name]=(dict(path=source_root+'/'+name,sha256=pin),code['candidate-source/'+name],False)
    for key,pin in op['mechanism_pins'].items():
        need(pin in pins.values(),'mechanism_not_in_source_package')
        if key in FIXED_SIBLINGS:
            name='tools/delivery/'+FIXED_SIBLINGS[key]
            need(pins[name]==pin,'fixed_mechanism_source_pin')
            folder='publisher_sibling_directory' if key in ('assets','publisher_observer') else (
                'root_directory' if key=='operator' else 'consumer_sibling_directory')
            dest=relative(locations[folder])+'/'+FIXED_SIBLINGS[key]
            expected[dest]=(dict(path=source_root+'/'+name,sha256=pin),code['candidate-source/'+name],False)
    # Semantic/effect-time impact and alignment guards remain the UID1000 actor's
    # responsibility. Merely copying their approved refs never grants effects.
    for name in ('impact','alignment'):
        raw=read_ref(op[name],sealed=True);value=obj(raw)
        need(type(value) is dict and type(value.get('version')) is int and value['version']==1
             and type(value.get('kind')) is str and value['kind'].endswith('-v1'),'canonical_impact_record')
        expected['metadata/'+name+'.json']=(op[name],raw,True)
    for name in RECORD_KINDS:expected['metadata/'+name+'.json']=(op[name],read_ref(op[name],sealed=True),True)
    expected['metadata/operation.json']=(operation_ref,opraw,True)
    need(readset['operation']==operation_ref and readset['source_namespace']==source_root
         and readset['target_namespace']==target and all(readset[k]==package[k] for k in
         ('static_manifest','git_index','import_closure')),'copy_readset_binding')
    read_ref(metadata_reference(readset['authority']),sealed=True)
    runtime_copies=runtime_selection_copies(op,proposal,readset,runtime_prefix)
    need(not set(runtime_copies)&set(expected),'runtime_copy_output_collision')
    expected.update(runtime_copies)
    need(len(rows)==len(expected),'closed_copy_readset')
    outputs={}
    for row in rows:
        need(type(row) is dict and set(row)=={'source','destination_relative','destination_uid','destination_gid',
             'destination_mode','authority'},'copy_row_fields')
        name=row['destination_relative'];path_parts(name,False)
        need(name in expected and name not in outputs,'closed_copy_destination')
        ref,raw,is_root=expected[name];source=row['source']
        need(type(source) is dict and set(source)=={'path','sha256','bytes','uid'}
             and {k:source[k] for k in ('path','sha256')}==ref
             and type(source['bytes']) is int and source['bytes']==len(raw)
             and type(source['uid']) is int and source['uid']>=0
             and (not is_root or source['uid']==0),'copy_source_custody')
        need(type(row['destination_uid']) is int and row['destination_uid']==0
             and type(row['destination_gid']) is int and row['destination_gid']==0
             and type(row['destination_mode']) is int and row['destination_mode']==0o444
             and row['authority']==readset['authority'],'immutable_root_copy_custody')
        outputs[name]=raw if ph['phase']=='reconcile' and not is_root else read_ref(
            ref,sealed=is_root,expected_uid=source['uid'],expected_bytes=source['bytes'])
    validate_output_names(outputs)
    return op,ph,target,outputs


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


def evidence_repository(root):
    """Qualify a self-contained Root evidence store before invoking Git.

    The user source tree supplies observations only. Git may read configuration,
    refs and objects, so custody covers the physical metadata tree as well as
    the declared working directory. Linked worktrees and external stores are
    deliberately not evidence repositories for this purpose.
    """
    path_parts(root)
    fd=directory(root,sealed=True)
    try:
        metadata=os.open('.git',os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
    finally:os.close(fd)
    count=0
    def inspect(parent,relative=''):
        nonlocal count
        info=os.fstat(parent)
        need(info.st_uid==0 and not info.st_mode&0o022,'root_git_directory_custody');no_acl(parent)
        with os.scandir(parent) as entries:
            names=sorted(entry.name for entry in entries)
        for name in names:
            count+=1;need(count<=100000,'git_metadata_bound')
            path=relative+'/'+name if relative else name
            need(path not in ('commondir','gitdir','shallow','config.worktree','info/grafts',
                             'objects/info/alternates','objects/info/http-alternates')
                 and not name.endswith('.promisor'),'independent_git_store_required')
            child=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent)
            try:
                before=os.fstat(child)
                need(before.st_uid==0 and not before.st_mode&0o022,'root_git_file_custody');no_acl(child)
                if stat.S_ISDIR(before.st_mode):inspect(child,path)
                else:
                    need(stat.S_ISREG(before.st_mode) and before.st_nlink==1,'git_regular_single_link')
                    if path=='config':
                        need(before.st_size<=LIMIT,'git_config_bound')
                        raw=b''
                        while len(raw)<=before.st_size:
                            chunk=os.read(child,min(1048576,before.st_size+1-len(raw)))
                            if not chunk:break
                            raw+=chunk
                        after=os.fstat(child)
                        need(len(raw)==before.st_size and all(getattr(before,k)==getattr(after,k) for k in
                            ('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')),
                            'unstable_git_config')
                        evidence_git_config(raw)
            finally:os.close(child)
        if not relative:
            need({'HEAD','config','objects','refs'}<=set(names),'standard_git_repository_required')
    try:inspect(metadata)
    finally:os.close(metadata)


def evidence_git_config(raw):
    # Parse only the inert standard working-repository subset, without asking
    # Git to interpret includes, extensions, worktree pointers or helpers first.
    try:text=raw.decode('utf-8')
    except UnicodeError:raise Refused('git_config_subset') from None
    section=None;values={}
    for line in text.splitlines():
        line=line.strip()
        if not line or line.startswith(('#',';')):continue
        need('\\' not in line and not any(ord(c)<32 and c!='\t' for c in line),'git_config_subset')
        if line.startswith('['):
            need(line in ('[core]','[user]') or re.fullmatch(r'\[(?:remote|branch) "[A-Za-z0-9_./-]+"\]',line),
                 'git_config_subset')
            section=line;continue
        match=re.fullmatch(r'([A-Za-z][A-Za-z0-9]*)\s*=\s*(.*)',line)
        need(match is not None and section is not None,'git_config_subset')
        key,value=match.groups();key=key.lower()
        allowed={'[core]':{'repositoryformatversion','filemode','bare','logallrefupdates'},
                 '[user]':{'name','email'}}.get(section,
                 {'url','fetch'} if section.startswith('[remote ') else {'remote','merge'})
        need(key in allowed and (section,key) not in values,'git_config_subset')
        values[section,key]=value
        if section=='[core]':
            allowed_values={'repositoryformatversion':('0',),'bare':('false',),
                            'filemode':('true','false'),'logallrefupdates':('true','false')}
            need(value in allowed_values[key],'git_config_subset')
    need(values.get(('[core]','repositoryformatversion'))=='0'
         and values.get(('[core]','bare'))=='false','standard_git_repository_required')


def git(root,*args):
    evidence_repository(root)
    # No shell, filters, hooks, user config, pager, replace objects or network.
    result=subprocess.run(['/usr/bin/git','--no-pager','--no-replace-objects',
        '-c','safe.directory='+root,'-c','core.fsmonitor=false',
        '-c','core.hooksPath=/dev/null','-c','protocol.allow=never','-C',root,*args],
        env={'PATH':'/usr/bin:/bin','HOME':'/nonexistent','GIT_CONFIG_NOSYSTEM':'1',
             'GIT_CONFIG_GLOBAL':'/dev/null','GIT_TERMINAL_PROMPT':'0','GIT_NO_LAZY_FETCH':'1',
             'GIT_OPTIONAL_LOCKS':'0','GIT_ATTR_NOSYSTEM':'1'},
        stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=30,check=False)
    need(result.returncode==0 and len(result.stdout)<=LIMIT,'source_git_evidence')
    return result.stdout


def source_bytes(index, expected, head, tree, *, repository=None, objects_only=False):
    need(type(index) is dict and set(index)=={'head','tree','source_root','files'}
         and index['head']==head and index['tree']==tree,'source_index_epoch')
    root=index['source_root'];path_parts(root)
    need(root.startswith('/home/user/src/') and '/.git' not in root.split('/src/',1)[1], 'source_root_scope')
    if not objects_only:
        fd=directory(root);os.close(fd)
    need(repository is not None and repository!=root,'explicit_independent_repository_required')
    path_parts(repository)
    need(git(repository,'rev-parse','--show-toplevel').decode().strip()==repository
         and git(repository,'rev-parse',head+'^{tree}').decode().strip()==tree,'actual_source_epoch')
    need(type(index['files']) is dict and set(index['files'])==set(expected),'closed_source_closure')
    inventory=set(git(repository,'ls-tree','-r','--name-only',head).decode().splitlines())
    raws={}
    for name,ref in index['files'].items():
        need(ref['path']==root+'/'+name and ref['sha256']==expected[name], 'source_root_binding')
        blob=git(repository,'show',head+':'+name)
        raw=blob if objects_only else read_ref(ref)
        need(blob==raw and sha(raw)==ref['sha256'],'actual_git_blob')
        raws[name]=raw
    # Check local static imports against actual Git inventory, not caller claims.
    def require_module(module, sibling, attribute=False):
        bases=[module.replace('.','/')]
        if not module.startswith('offmenu.') and module!='offmenu':
            bases=[sibling+'/'+module.replace('.','/')]
        else:bases=['src/'+bases[0]]
        for base in bases:
            candidates=[base+'.py',base+'/__init__.py']
            local=next((v for v in candidates if v in inventory),None)
            if local:
                need(local in raws,'missing_local_import')
                for parent in PurePosixPath(local).parents:
                    init=str(parent/'__init__.py')
                    if init in inventory:need(init in raws,'missing_package_init')
                return
        need(attribute or not module.startswith('offmenu.'),'unresolved_offmenu_import')
    def relative_module(base):
        # Git inventory distinguishes a local file/package from a namespace.
        # Include both candidates on ambiguous layouts rather than guess loaders.
        path_parts(base,False)
        files=[v for v in (base+'.py',base+'/__init__.py') if v in inventory]
        for local in files:need(local in raws,'missing_local_import')
        namespace=any(v.startswith(base+'/') for v in inventory)
        need(files or namespace,'unresolved_relative_import')
        return files

    def exported_names(files):
        # Bounded static attribute support, without importing package initializers.
        names=set()
        for local in files:
            for item in ast.parse(raws[local],filename=local).body:
                if isinstance(item,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                    names.add(item.name)
                elif isinstance(item,(ast.Assign,ast.AnnAssign)):
                    targets=item.targets if isinstance(item,ast.Assign) else [item.target]
                    names.update(n.id for target in targets for n in ast.walk(target)
                                 if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Store))
                elif isinstance(item,(ast.Import,ast.ImportFrom)):
                    names.update(n.asname or n.name.split('.')[0] for n in item.names)
        return names

    def require_relative(node, importer):
        parts=list(PurePosixPath(importer).parent.parts)
        # src is a source root, not an importable parent of offmenu packages.
        minimum=1 if parts[0]=='src' else 0
        keep=len(parts)-node.level+1
        need(keep>minimum,'relative_import_escape')
        base='/'.join(parts[:keep])
        if node.module:base+='/'+node.module.replace('.','/')
        files=relative_module(base)
        exports=exported_names(files)
        for alias in node.names:
            if alias.name=='*':
                need(files,'unresolved_relative_star_import')
                continue
            child=base+'/'+alias.name.replace('.','/')
            if any(v in inventory for v in (child+'.py',child+'/__init__.py')) or any(v.startswith(child+'/') for v in inventory):
                relative_module(child)
            else:need(alias.name in exports,'unresolved_relative_import')

    def require_js(dep, importer):
        need('\\' not in dep and '%' not in dep and '?' not in dep and '#' not in dep
             and not any(ord(c)<32 for c in dep),'unsupported_relative_js_import')
        parts=list(PurePosixPath(importer).parent.parts)
        for part in dep.split('/'):
            if part=='.':continue
            if part=='..':
                need(parts,'relative_import_escape');parts.pop()
            else:
                need(part,'unresolved_relative_js_import');parts.append(part)
        resolved='/'.join(parts);path_parts(resolved,False)
        need(resolved in inventory,'unresolved_relative_js_import')
        need(resolved in raws,'missing_js_import')

    for name,raw in raws.items():
        if name.endswith('.py'):
            for parent in PurePosixPath(name).parents:
                init=str(parent/'__init__.py')
                if init in inventory:need(init in raws,'missing_package_init')
            for node in ast.walk(ast.parse(raw,filename=name)):
                if isinstance(node,ast.Import):
                    for item in node.names:require_module(item.name,str(PurePosixPath(name).parent))
                elif isinstance(node,ast.ImportFrom):
                    if node.level:
                        require_relative(node,name)
                    elif node.module:
                        sibling=str(PurePosixPath(name).parent)
                        require_module(node.module,sibling)
                        for item in node.names:
                            # `from package import submodule` can name either an
                            # attribute or an actual local module; check the latter.
                            require_module(node.module+'.'+item.name,sibling,attribute=True)
        elif name.endswith(('.mjs','.js')):
            for dep in re.findall(r"(?:from\s*|import\s*\(?\s*)['\"](\.{1,2}/[^'\"]+)['\"]",raw.decode()):
                require_js(dep,name)
    return {'candidate-source/'+name:raw for name,raw in raws.items()}


def validate_output_names(outputs):
    need(type(outputs) is dict and 1<=len(outputs)<=128,'bounded_output_set')
    for name,raw in outputs.items():
        need(not any(str(parent) in outputs for parent in PurePosixPath(name).parents),'output_prefix_collision')
        path_parts(name,False)
        need(type(raw) is bytes and len(raw)<=LIMIT and name!='seal-receipt.json','bounded_output')


def root_actor():need(os.getuid()==os.geteuid()==0,'Root_required')


def receipt(operation_ref, seal_phase_ref, outputs):
    return wire({'version':1,'kind':'native-adoption-seal-receipt-v1','operation':operation_ref,
        'seal_phase':seal_phase_ref,'files':{n:{'sha256':sha(r),'bytes':len(r)} for n,r in sorted(outputs.items())},
        'scope':'Approved immutable source/metadata copies only; no installation or adoption proof.'})


def write_tree(target, outputs, operation_ref, phase_ref):
    """Create only; a failure leaves visible partial custody, never a repair."""
    validate_output_names(outputs)
    metadata_reference({'path':target+'/seal-receipt.json','sha256':'0'*64})
    parent=directory(str(PurePosixPath(target).parent),sealed=True)
    try:
        try:os.mkdir(PurePosixPath(target).name,0o755,dir_fd=parent)
        except FileExistsError:raise Refused('prior_directory_requires_reconcile') from None
    finally:os.close(parent)
    directories={target}
    all_outputs=dict(outputs,**{'seal-receipt.json':receipt(operation_ref,phase_ref,outputs)})
    for name,raw in sorted(all_outputs.items(),key=lambda item:item[0]=='seal-receipt.json'):
        parts=path_parts(name,False);current=target
        for part in parts[:-1]:
            child=current+'/'+part
            if child not in directories:
                fd=directory(current,sealed=True)
                try:os.mkdir(part,0o755,dir_fd=fd)
                finally:os.close(fd)
                directories.add(child)
            current=child
        fd=directory(current,sealed=True)
        try:out=os.open(parts[-1],os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
        finally:os.close(fd)
        try:
            no_acl(out);os.fchown(out,0,0)
            with os.fdopen(out,'wb',closefd=False) as stream:
                stream.write(raw);stream.flush();os.fchmod(out,0o444);os.fsync(out)
        finally:os.close(out)
    for name in sorted(directories,key=len,reverse=True):
        fd=directory(name,sealed=True)
        try:os.fchmod(fd,0o755);os.fsync(fd)
        finally:os.close(fd)
    return {'path':target+'/seal-receipt.json','sha256':sha(all_outputs['seal-receipt.json'])}


def reconcile_tree(target, outputs, operation_ref):
    """Verify exact complete copies read-only; unknown/partial never replays."""
    validate_output_names(outputs)
    expected=set(outputs)|{'seal-receipt.json'}
    allowed_dirs={str(p) for n in expected for p in PurePosixPath(n).parents if str(p)!='.'}
    found=set();count=[0]
    def visit(fd,prefix=''):
        need(stat.S_IMODE(os.fstat(fd).st_mode)==0o755,'sealed_directory_mode');no_acl(fd)
        for name in os.listdir(fd):
            count[0]+=1;need(count[0]<=256,'bounded_stage_reconciliation')
            item=prefix+name;info=os.stat(name,dir_fd=fd,follow_symlinks=False)
            if stat.S_ISDIR(info.st_mode):
                need(item in allowed_dirs and info.st_uid==0,'unexpected_stage_directory')
                child=os.open(name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
                try:visit(child,item+'/')
                finally:os.close(child)
            else:
                need(item in expected and stat.S_ISREG(info.st_mode) and info.st_uid==0
                     and info.st_nlink==1 and stat.S_IMODE(info.st_mode)==0o444,'sealed_file_set_or_custody')
                found.add(item)
    fd=directory(target,sealed=True)
    try:visit(fd)
    finally:os.close(fd)
    need(found==expected,'partial_stage_no_replay')
    for name,raw in outputs.items():read_ref({'path':target+'/'+name,'sha256':sha(raw)},sealed=True)
    fd=directory(target,sealed=True)
    try:
        f=os.open('seal-receipt.json',os.O_RDONLY|os.O_NOFOLLOW,dir_fd=fd)
        try:
            no_acl(f);need(os.fstat(f).st_size<=LIMIT,'receipt_bound');raw=os.read(f,LIMIT+1)
        finally:os.close(f)
    finally:os.close(fd)
    value=obj(raw)
    need(type(value) is dict and value.get('operation')==operation_ref,'receipt_operation')
    original_phase=load_root(value['seal_phase'])
    need(phase(original_phase,operation_ref)['phase']=='seal','original_seal_phase')
    rebuilt=receipt(operation_ref,value['seal_phase'],outputs)
    read_ref({'path':target+'/seal-receipt.json','sha256':sha(rebuilt)},sealed=True)
    return {'path':target+'/seal-receipt.json','sha256':sha(rebuilt),'status':'reconciled-existing-no-writes'}


def seal(operation_ref, phase_ref):
    root_actor()
    op,ph,target,outputs=_prepare(operation_ref,phase_ref)
    if ph['phase']=='describe':return {'status':'source-only-no-writes','operation':operation_ref,
        'phase':phase_ref,'target':target,'files':{n:sha(r) for n,r in outputs.items()}}
    if ph['phase']=='seal':return write_tree(target,outputs,operation_ref,phase_ref)
    return reconcile_tree(target,outputs,operation_ref)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--operation-ref',required=True)
    parser.add_argument('--phase-ref',required=True)
    args=parser.parse_args(argv)
    try:
        root_actor()
        need(len(args.operation_ref)<=4096 and len(args.phase_ref)<=4096,'argument_bound')
        value=seal(obj(args.operation_ref),obj(args.phase_ref))
        sys.stdout.buffer.write(wire(value));return 0
    except Exception:
        sys.stderr.write('Canonical V1 sealing refused; no overwrite, translation or replay attempted\n');return 2


if __name__=='__main__':raise SystemExit(main())
