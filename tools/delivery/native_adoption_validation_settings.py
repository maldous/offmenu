"""Canonical V1 settings and proof inputs for fixed UID1000 adoption actors.

No legacy payload reader, conversion or privileged application trampoline.
Root supplies the same sealed operation and separate late phase references.
The SDK returns data; only the independently admitted operator changes runtime.
"""
import copy
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

_MODULES = str(Path(__file__).resolve().parent)
if _MODULES not in sys.path:
    sys.path.insert(0, _MODULES)

IDS = ['current-owner-code-config', 'owner-policy-new-role-profile-associations',
       'generic-current-review-template', 'boundary-current-context-UIF-102',
       'boundary-current-context-UIF-117', 'current-state-header', 'publisher-role-capability']

AXES = ('schema', 'source', 'scope_permissions', 'validation', 'review_publication', 'outputs', 'recovery')

def need(ok, reason):
    if not ok:
        raise ValueError(reason)

def wire(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode()

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def fp(value):
    return sha(wire(value))

def obj(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            need(key not in result, 'duplicate_json_key')
            result[key] = value
        return result
    return json.loads(raw, object_pairs_hook=pairs,
                      parse_constant=lambda _: need(False, 'nonfinite_json'))

def read(path, limit=16777216, *, allow_empty=False):
    path = Path(path)
    need(path.is_absolute() and path == path.resolve(), 'canonical_read')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        need(stat.S_ISREG(before.st_mode) and before.st_nlink == 1
             and (0 if allow_empty else 1) <= before.st_size <= limit, 'bounded_regular')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            raw = stream.read(limit + 1)
        after = os.fstat(fd)
        need(len(raw) == before.st_size and
             (before.st_size, before.st_mtime_ns, before.st_ctime_ns) ==
             (after.st_size, after.st_mtime_ns, after.st_ctime_ns), 'stable_read')
        return raw
    finally:
        os.close(fd)

def load(reference):
    need(type(reference) is dict and set(reference) == {'path', 'sha256'}
         and type(reference['sha256']) is str
         and re.fullmatch('[0-9a-f]{64}', reference['sha256']), 'exact_ref')
    raw = read(reference['path'])
    need(sha(raw) == reference['sha256'], 'raw_file_pin')
    return obj(raw)

OPERATION_FIELDS = frozenset(('version', 'kind', 'operation_id', 'owner',
    'project_scope', 'baseline', 'target', 'current_facts', 'target_proposal',
    'source_package', 'source_acceptance', 'impact', 'alignment',
    'mechanism_pins', 'artifact_namespace'))

OPERATION_REFS = ('current_facts', 'target_proposal', 'source_package',
                  'source_acceptance', 'impact', 'alignment')

PHASES = frozenset(('describe', 'prepare', 'baseline', 'prepared', 'installed',
                   'validate', 'intake', 'seal', 'apply', 'reconcile'))

PROOF_KEYS = frozenset(('baseline_stage', 'prepared_stage', 'installed_stage',
    'stage_capture', 'candidate_qualification', 'consumer_settings', 'python',
    'runtime', 'kernel_before', 'kernel_after', 'installed_seven', 'original_intake',
    'attempt', 'activation', 'impact_detection', 'pre_effect_alignment', 'copy_readset', 'selected_original_unit'))

MECHANISM_KEYS = frozenset(('assets', 'publisher_observer', 'consumer_validator',
    'validation_settings', 'sealer', 'operator', 'upgrade', 'contract_impact'))

FIXED_SIBLINGS = frozenset('tools/delivery/' + name for name in (
    'native_adoption_publisher_observer.py', 'native_adoption_assets.py',
    'native_adoption_consumer_validator.py', 'native_adoption_validation_settings.py',
    'native_adoption_operator.py'))

def canonical_v1_path(value):
    need(type(value) is str and '\\' not in value
         and not any(ord(character) < 32 for character in value), 'canonical_v1_reference_path')
    path = Path(value)
    need(path.is_absolute() and str(path) == value
         and path == path.resolve(), 'canonical_v1_reference_path')
    return path

def lexical_reference(reference):
    need(type(reference) is dict and set(reference) == {'path', 'sha256'}
         and type(reference['path']) is str
         and type(reference['sha256']) is str
         and re.fullmatch('[0-9a-f]{64}', reference['sha256']), 'canonical_v1_reference')
    path=reference['path']
    need('\\' not in path and not any(ord(c)<32 for c in path)
         and Path(path).is_absolute() and str(Path(path))==path
         and all(part not in ('.','..') for part in Path(path).parts), 'canonical_v1_reference_path')
    return reference


def exact_reference(reference):
    lexical_reference(reference)
    canonical_v1_path(reference['path'])
    return reference

def exact_epoch(epoch):
    need(type(epoch) is dict and set(epoch) == {'head', 'tree'}
         and all(type(value) is str and re.fullmatch('[0-9a-f]{40}', value)
                 and value != '0' * 40 for value in epoch.values()), 'canonical_v1_epoch')
    return epoch

def validate_project_scope(scope):
    need(type(scope) is dict and set(scope) == {'repository', 'projects', 'allowed_paths', 'allowed_outcomes'}
         and type(scope['repository']) is str
         and re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', scope['repository']),
         'canonical_v1_project_scope')
    need(type(scope['projects']) is list and scope['projects'], 'canonical_v1_project_scope')
    projects = set()
    for project in scope['projects']:
        need(type(project) is dict and set(project) == {'project_id', 'team_id', 'roles'},
             'canonical_v1_project_identity')
        for key in ('project_id', 'team_id'):
            need(type(project[key]) is str and re.fullmatch(
                '[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}', project[key]),
                'canonical_v1_project_identity')
        need(project['project_id'] not in projects, 'canonical_v1_project_identity')
        projects.add(project['project_id'])
        roles = project['roles']
        need(type(roles) is list and roles and all(type(role) is str
             and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}', role) for role in roles)
             and len(set(roles)) == len(roles), 'canonical_v1_project_roles')
    paths = scope['allowed_paths']; outcomes = scope['allowed_outcomes']
    need(type(paths) is list and all(type(name) is str and name and not name.startswith('/')
         and '\\' not in name and not any(ord(c) < 32 for c in name)
         and all(part not in ('', '.', '..') for part in name.split('/')) for name in paths)
         and len(set(paths)) == len(paths), 'canonical_v1_allowed_paths')
    need(type(outcomes) is list and outcomes and all(type(value) is str for value in outcomes)
         and set(outcomes) <= {'observe', 'prepare', 'adopt'}
         and len(set(outcomes)) == len(outcomes), 'canonical_v1_allowed_outcomes')
    return scope

def validate_operation_envelope(operation):
    """Check the selected outer contract; this does not accept nested records."""
    need(type(operation) is dict and set(operation) == OPERATION_FIELDS
         and type(operation['version']) is int and operation['version'] == 1
         and operation['kind'] == 'native-adoption-operation-v1', 'canonical_v1_operation')
    for field in ('operation_id', 'owner'):
        need(type(operation[field]) is str and 0 < len(operation[field]) <= 200
             and operation[field] == operation[field].strip(), 'canonical_v1_identity')
    need(re.fullmatch('[0-9a-f]{64}', operation['operation_id'])
         and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}', operation['owner']),
         'canonical_v1_identity')
    validate_project_scope(operation['project_scope'])
    exact_epoch(operation['baseline']); exact_epoch(operation['target'])
    need(operation['baseline'] != operation['target'], 'canonical_v1_successor')
    for key in OPERATION_REFS:
        exact_reference(operation[key])
    pins = operation['mechanism_pins']
    need(type(pins) is dict and set(pins) == MECHANISM_KEYS
         and all(type(pin) is str and re.fullmatch('[0-9a-f]{64}', pin) for pin in pins.values()),
         'canonical_v1_mechanism_pins')
    namespace = operation['artifact_namespace']
    need(type(namespace) is dict and set(namespace) == {'root', 'operation_directory'}
         and type(namespace['operation_directory']) is str
         and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}', namespace['operation_directory']),
         'canonical_v1_artifact_namespace')
    canonical_v1_path(namespace['root'])
    return operation

def validate_phase_envelope(phase, operation_reference):
    """The same operation ref is mandatory; future proofs stay late-bound."""
    exact_reference(operation_reference)
    need(type(phase) is dict and set(phase) == {'version', 'kind', 'operation', 'phase', 'proofs'}
         and type(phase['version']) is int and phase['version'] == 1
         and phase['kind'] == 'native-adoption-phase-v1', 'canonical_v1_phase')
    need(phase['operation'] == operation_reference, 'canonical_v1_same_operation')
    need(type(phase['phase']) is str and phase['phase'] in PHASES, 'canonical_v1_phase_name')
    proofs = phase['proofs']
    need(type(proofs) is dict and set(proofs) <= PROOF_KEYS, 'canonical_v1_proof_scope')
    for reference in proofs.values():
        exact_reference(reference)
    if phase['phase'] == 'apply':
        need({'prepared_stage', 'consumer_settings', 'python', 'runtime',
              'impact_detection', 'pre_effect_alignment'} <= set(proofs),
             'canonical_v1_actual_apply_proofs')
    if phase['phase'] == 'seal':
        need('copy_readset' in proofs, 'canonical_v1_seal_copy_readset')
    if phase['phase'] == 'intake':
        need({'selected_original_unit', 'consumer_settings'} <= set(proofs),
             'canonical_v1_explicit_original_unit')
    return phase

def trusted_v1_inputs(operation_reference, phase_reference):
    """UID1000-only file boundary, never a Root application trampoline.

    This checks common envelopes/custody, not full nested semantic acceptance.
    Actual authority and whole-source review remain separately required.
    """
    need(os.getuid() == os.geteuid() == 1000, 'UID1000_required')
    for reference in (operation_reference, phase_reference):
        exact_reference(reference)
        sealed(reference['path'])
    operation = validate_operation_envelope(load(operation_reference))
    phase = validate_phase_envelope(load(phase_reference), operation_reference)
    for reference in (operation[key] for key in OPERATION_REFS):
        sealed(reference['path'])
    return operation, phase

def verify_whole_v1_header(header, before_state, target_state, before_selections,
                           target_selections, *, invariants):
    """Compare complete observed bytes with only reviewed actual header paths.

    The caller resolves Root-pinned refs/review and independently measures each
    invariant through named original-unit readers. These pure comparisons do
    not turn a JSON assertion or a projection into installed runtime state.
    """
    need(type(header) is dict and type(header.get('version')) is int and header['version'] == 1
         and header.get('kind') == 'native-adoption-selected-header-v1'
         and header.get('header_only') is True and header.get('no_history_or_effect_changes') is True,
         'canonical_v1_header_contract')
    names = header['selected_identifiers']; rows = header['rows']
    need(type(names) is list and names and all(type(name) is str for name in names)
         and len(set(names)) == len(names) and type(rows) is list
         and len(rows) == len(names) and {row['identifier'] for row in rows} == set(names)
         and set(before_selections) == set(target_selections) == set(invariants) == set(names),
         'canonical_v1_header_selected_scope')
    epochs = set()
    for row in rows:
        need(set(row) == {'identifier', 'before_fingerprint', 'after_fingerprint',
             'invariant_identity', 'invariant_source', 'invariant_generation'}, 'canonical_v1_header_row')
        name = row['identifier']; before, after = before_selections[name], target_selections[name]
        need(fp(before) == row['before_fingerprint'] and fp(after) == row['after_fingerprint'],
             'canonical_v1_actual_selection_bytes')
        need(before['binding'] == after['binding'] and before['packet'] == after['packet'],
             'canonical_v1_original_unit_packet')
        records = [copy.deepcopy(before), copy.deepcopy(after)]
        for record in records:
            pending = record.get('context', {}).get('pending_unit_review')
            if pending is not None:
                pending.pop('source_head', None); pending.pop('source_sha256', None)
        need(records[0] == records[1], 'canonical_v1_original_selection_facts')
        need(set(invariants[name]) == {'identity', 'source', 'generation', 'category'}
             and all(type(invariants[name][key]) is str
                     and re.fullmatch('[0-9a-f]{64}', invariants[name][key])
                     and row['invariant_' + key] == invariants[name][key]
                     for key in ('identity', 'source')),
             'canonical_v1_measured_original_invariants')
        category = invariants[name]['category']; generation = invariants[name]['generation']
        need(category in ('native-unit', 'retained-intake')
             and ((category == 'native-unit' and generation is None)
                 or (category == 'retained-intake' and type(generation) is str
                     and re.fullmatch('[0-9a-f]{64}', generation)))
             and row['invariant_generation'] == generation, 'canonical_v1_original_generation')
        epochs.add(before['binding']['operation_id'])
    need(fp(before_state) == header['whole_before_fingerprint']
         and fp(target_state) == header['whole_after_fingerprint'], 'canonical_v1_whole_state_pin')
    before, after = copy.deepcopy(before_state), copy.deepcopy(target_state)
    changes = header['allowed_header_changes']
    need(type(changes) is list and len(changes) <= 1 + 3 * len(names), 'canonical_v1_header_change_bound')
    seen = set()
    for change in changes:
        need(type(change) is dict and set(change) == {'pointer', 'before_fingerprint', 'after_fingerprint'},
             'canonical_v1_header_change')
        pointer = change['pointer']
        need(type(pointer) is list and pointer and all(type(key) is str for key in pointer),
             'canonical_v1_header_pointer')
        pointer = tuple(pointer)
        permitted = (pointer == ('config_sha256',)
            or (len(pointer) == 4 and pointer[0] == 'tasks' and pointer[1] in names
                and pointer[2:] in (('native_harness', 'selection_sha256'), ('native_publication', 'selection')))
            or (len(pointer) == 3 and pointer[0] == 'native_harness_publisher_invocations'
                and pointer[1] in epochs and pointer[2] == 'selection_sha256'))
        need(permitted and pointer not in seen, 'canonical_v1_header_only_pointer')
        seen.add(pointer)
        left, right = before, after
        try:
            for key in pointer[:-1]:
                left, right = left[key], right[key]
            key = pointer[-1]
            need(fp(left[key]) == change['before_fingerprint']
                 and fp(right[key]) == change['after_fingerprint'], 'canonical_v1_header_pointer_pin')
            left[key] = right[key] = None
        except (KeyError, TypeError) as error:
            raise ValueError('canonical_v1_header_pointer_missing') from error
    need(before == after and fp(before) == header['unchanged_projection_fingerprint'],
         'canonical_v1_whole_history_effects_preserved')
    return {'selected_identifiers': names, 'whole_state_verified': True, 'effects': False}

def verify_source_bytes(root, repository, epoch, files, *, configured):
    """Qualify physical bytes against exact Git objects without a prepared .git.

    Independent Git provenance, source scope and fixed sibling closure are
    required. This function never checks out, materializes or imports source.
    """
    exact_epoch(epoch)
    root, repository = Path(root), Path(repository)
    need(all(path.is_absolute() and path == path.resolve() for path in (root, repository)),
         'canonical_v1_source_path')
    need(type(files) is dict and 0 < len(files) <= 4096
         and FIXED_SIBLINGS <= set(files)
         and type(configured) is dict and set(configured) <= set(files),
         'canonical_v1_source_closure')
    need(git(repository, 'rev-parse', epoch['head'] + '^{tree}').decode().strip() == epoch['tree'],
         'canonical_v1_git_tree')
    for name, pin in files.items():
        need(type(name) is str and not name.startswith('/')
             and all(part not in ('', '.', '..') for part in name.split('/'))
             and type(pin) is str and re.fullmatch('[0-9a-f]{64}', pin),
             'canonical_v1_source_pin')
        need(git(repository, 'ls-tree', epoch['head'], '--', name).split()[:2]
             in ([b'100644', b'blob'], [b'100755', b'blob']), 'canonical_v1_regular_blob')
        need(sha(git(repository, 'show', epoch['head'] + ':' + name)) == pin
             and sha(read(root / name,allow_empty=True)) == pin, 'canonical_v1_source_bytes')
    need(all(files[name] == pin for name, pin in configured.items()), 'canonical_v1_configured_source')
    return {'source': epoch, 'files': len(files), 'effects': False}

def sealed(path):
    path = Path(path)
    need(path == path.resolve(), 'sealed_path')
    for item in (path, *path.parents):
        info = item.lstat()
        need(info.st_uid == 0 and not info.st_mode & 0o022
             and not stat.S_ISLNK(info.st_mode), 'root_sealed_input')

def reconcile_artifacts(expected, references):
    """A completed generation is observed unchanged; partial/unknown is not replayed."""
    need(type(expected) is dict and expected and set(expected) == set(references), 'generation_artifact_scope')
    present = {name: Path(reference['path']).exists() for name, reference in references.items()}
    if not any(present.values()):
        return 'not-materialized'
    need(all(present.values()), 'partial_generation_no_replay')
    for name, reference in references.items():
        raw = read(reference['path'])
        need(sha(raw) == reference['sha256'] and raw == expected[name], 'unknown_generation_no_replay')
    return 'completed-no-op'


SCHEMA_MEMBER = 'contracts/native-adoption-v1.schema.json'
SEALER_MEMBER = 'tools/delivery/native_adoption_sealer.py'
SEMANTIC_ROLES = ('owner-code-config', 'policy-role-profile', 'review-template',
                  'boundary-primary', 'boundary-secondary', 'selected-state-header', 'publisher-capability')


def actor_wire(operation_reference, phase_reference):
    exact_reference(operation_reference); exact_reference(phase_reference)
    return wire({'operation_ref':operation_reference, 'phase_ref':phase_reference}) + b'\n'


def consumer_actor():
    need(os.getuid() == os.geteuid() == 1000, 'UID1000_required')
    need(sys.flags.isolated and sys.dont_write_bytecode, 'isolated_no_bytecode_actor_required')


def root_bytes(reference):
    lexical_reference(reference)
    need(not any(reference['path'] == prefix or reference['path'].startswith(prefix + '/')
         for prefix in ('/etc', '/var', '/proc', '/sys', '/dev', '/opt/offmenu-publisher')),
         'private_metadata_forbidden')
    exact_reference(reference)
    sealed(reference['path'])
    raw = read(reference['path']); need(sha(raw) == reference['sha256'], 'raw_file_pin')
    return raw


def root_record(reference):
    return obj(root_bytes(reference))


def schema_value(value, name, schema):
    """Only the approved package's local V1 schema; no network resolver."""
    from jsonschema import Draft202012Validator
    if type(value) is dict and 'version' in value:
        need(type(value['version']) is int and value['version'] == 1, 'canonical_v1_record_version')
    validator = Draft202012Validator({'$ref':'#/$defs/' + name, '$defs':schema['$defs']})
    need(not list(validator.iter_errors(value)), 'canonical_v1_schema_' + name)
    return value


def checked_record(reference, name, graph):
    return schema_value(root_record(reference), name, graph['schema'])


def fresh(value, graph):
    stamp = datetime.fromisoformat(value['observed_at'])
    need(stamp.tzinfo is not None, 'actual_proof_timezone')
    limits = graph['current']['proof_freshness']
    age = (datetime.now(timezone.utc) - stamp).total_seconds()
    need(-limits['max_future_skew_seconds'] <= age <= limits['max_age_seconds'], 'actual_proof_stale')


def load_v1_graph(operation_reference, phase_reference):
    """Read approved metadata/Git; reuse the accepted stdlib graph validator.

    This runs solely as UID1000. Root never imports this application component.
    Observed runtime bytes remain opaque here; authorised declarations are DATA.
    """
    consumer_actor()
    operation = validate_operation_envelope(root_record(operation_reference))
    phase = validate_phase_envelope(root_record(phase_reference), operation_reference)
    package = root_record(operation['source_package'])
    need(type(package) is dict and package.get('version') == 1
         and package.get('kind') == 'native-adoption-source-package-v1'
         and package['source'] == operation['target'], 'source_package_epoch')
    root = canonical_v1_path(package['locations']['prepared_source_root'])
    evidence = root_record(package['git_evidence'])
    need(evidence['kind'] == 'native-adoption-git-evidence-v1'
         and evidence['source'] == operation['target'], 'source_package_git_evidence')
    verify_source_bytes(root, evidence['repository'], operation['target'], package['files'], configured={})
    for name in (SCHEMA_MEMBER, SEALER_MEMBER):
        need(name in package['files'], 'approved_contract_source_missing')
        sealed(root / name)
    schema = obj(read(root / SCHEMA_MEMBER))
    # The immutable approved source package supplies the schema. Reject external
    # resolvers even when a caller has supplied an otherwise well-formed graph.
    def local_refs(node):
        if type(node) is dict:
            if '$ref' in node: need(node['$ref'].startswith('#/$defs/'), 'external_schema_reference')
            for item in node.values(): local_refs(item)
        elif type(node) is list:
            for item in node: local_refs(item)
    local_refs(schema)
    for value, name in ((operation, 'operation'), (phase, 'phasePayload'), (package, 'sourcePackage')):
        schema_value(value, name, schema)
    accepted = schema_value(root_record(operation['source_acceptance']), 'sourceAcceptance', schema)
    need(accepted['decision'] == 'accepted-source-only' and accepted['source'] == operation['target']
         and accepted['owner'] == operation['owner'] and accepted['project_scope'] == operation['project_scope']
         and accepted['source_package'] == operation['source_package']
         and accepted['source_manifest_sha256'] == package['static_manifest']['sha256'], 'accepted_source_scope')
    root_bytes(accepted['author_result']); root_bytes(accepted['independent_review'])
    need(package['files'][SEALER_MEMBER] == operation['mechanism_pins']['sealer'], 'approved_sealer_pin')
    need(sha(read(Path(__file__).resolve())) == operation['mechanism_pins']['validation_settings'],
         'actual_settings_mechanism_pin')
    spec = importlib.util.spec_from_file_location('_approved_native_adoption_sealer', root / SEALER_MEMBER)
    approved = importlib.util.module_from_spec(spec); spec.loader.exec_module(approved)
    # The same approved, stdlib-only source used by Root performs the finite
    # authority/source/template/header joins. It executes no effect here.
    current = approved.bound_record(operation['current_facts'], 'native-adoption-current-facts-v1', operation)
    proposal = approved.bound_record(operation['target_proposal'], 'native-adoption-target-proposal-v1', operation)
    schema_value(current, 'currentFacts', schema); schema_value(proposal, 'targetProposal', schema)
    need(current['source'] == operation['baseline'] and proposal['baseline'] == operation['baseline']
         and proposal['target'] == operation['target'] and proposal['current_facts'] == operation['current_facts']
         and proposal['operation_id'] == operation['operation_id'], 'current_target_operation_join')
    need(operation['operation_id'] == fp({key:operation[key] for key in
         ('owner','project_scope','baseline','target')} | {'intent_nonce':current['provenance']['intent_nonce']}),
         'stable_intent_identity')
    approved.package_sources(package, operation['target'], operation['project_scope']['repository'])
    typed = approved.typed_inputs(operation, current, proposal)
    header = checked_record(proposal['selected_header'], 'selectedHeader', {'schema':schema})
    need([row['id'] for row in current['semantic_consumers']] == IDS
         and [row['role'] for row in current['semantic_consumers']] == list(SEMANTIC_ROLES), 'seven_semantic_slots')
    result = dict(operation_ref=operation_reference, phase_ref=phase_reference, operation=operation,
        phase=phase, current=current, proposal=proposal, package=package, schema=schema,
        typed=typed, header=header, approved=approved)
    fresh(current, result)
    return result


def same_operation(value, graph):
    need(value['operation'] == graph['operation_ref'], 'same_actual_operation_required')


def publisher_observation(graph, capture_reference):
    capture = checked_record(capture_reference, 'stageProof', graph)
    same_operation(capture, graph); fresh(capture, graph)
    need(capture['actor']['role'] == 'root' and capture['actor']['uid'] == 0
         and capture['read_only'] is True and capture['current_facts'] == graph['operation']['current_facts'],
         'actual_stage_fact_binding')
    stage = capture['stage']; source = graph['operation']['baseline' if stage == 'baseline' else 'target']
    need(capture['source'] == source, 'actual_stage_epoch')
    observation = checked_record(capture['evidence'], 'publisherObservation', graph)
    sample = checked_record(observation['sample'], 'publisherSample', graph)
    for value in (observation, sample):
        same_operation(value, graph); fresh(value, graph)
        need(value['stage'] == stage and value['source'] == source, 'actual_publisher_stage')
    need(observation['actor'] == {'uid':0} and sample['actor'] == {'uid':984, 'gid':976}
         and observation['phase'] == sample['phase'], 'actual_separate_actor_proofs')
    capture_phase = checked_record(sample['phase'], 'phasePayload', graph)
    same_operation(capture_phase, graph)
    need(capture_phase['phase'] == stage, 'actual_capture_phase')
    raw = root_bytes(observation['sample'])
    transport = observation['transport']
    need(transport['root_actor_uid'] == 0 and transport['exit_code'] == 0
         and transport['evidence_sha256'] == observation['sample']['sha256'] == sha(raw)
         and transport['submitted_payload_sha256'] == sha(actor_wire(graph['operation_ref'], sample['phase'])),
         'actual_raw_sample_transport_domains')
    for field in ('publisher_project_ids', 'owner_python_sha256', 'publisher_policy_provenance'):
        need(observation[field] == sample[field], 'actor_metadata_not_manufactured')
    scope = graph['operation']['project_scope']
    need(set(sample['publisher_project_ids']) == {project['project_id'] for project in scope['projects']}
         and sample['public_view']['owner'] == graph['operation']['owner']
         and sample['public_view']['source']['head'] == source['head'], 'actual_publisher_owner_projects')
    provenance = sample['publisher_policy_provenance']
    need(provenance['phase'] == stage
         and provenance['source_role'] == ('before' if stage == 'baseline' else 'target')
         and provenance['mode'] == ('candidate-approved-public-spec' if stage == 'prepared' else 'current-sealed-policy'),
         'actual_publisher_policy_provenance')
    # Hash-only private facts are verified by the fixed UID984 loader/Root
    # transport. The UID1000 reader never opens publisher-private records.
    ref = provenance['source_ref']; lexical_reference(ref)
    private=any(ref['path']==prefix or ref['path'].startswith(prefix+'/')
                for prefix in ('/etc','/var','/proc','/sys','/dev','/opt/offmenu-publisher'))
    need(stage!='prepared' or not private,'candidate_public_spec_required')
    if not private:root_bytes(ref)
    return capture, observation, sample


def actual_python(graph, reference):
    proof = checked_record(reference, 'pythonProof', graph)
    same_operation(proof, graph); fresh(proof, graph)
    need(proof['actor'] == {'role':'consumer','uid':os.getuid(),'gid':os.getgid()}
         and proof['actor']['uid'] == 1000,
         'actual_python_actor')
    executable = Path(sys.executable).resolve()
    need(Path(proof['executable']['path']) == executable
         and sha(read(executable)) == proof['executable']['sha256']
         and Path(proof['prefix']) == Path(sys.prefix).resolve()
         and Path(proof['base_prefix']) == Path(sys.base_prefix).resolve()
         and proof['version_info'] == {key:getattr(sys.version_info, key) for key in
             ('major','minor','micro','releaselevel','serial')}
         and proof['isolation_flags'] == ['-I','-B'], 'actual_python_runtime')
    pins = proof['dependency_pins']; need(type(pins) is dict and pins, 'actual_dependency_pins')
    prefix = Path(proof['prefix'])
    for name, pin in pins.items():
        need(not name.startswith('/') and all(part not in ('', '.', '..') for part in name.split('/')),
             'relative_dependency_pin')
        path = prefix / name; sealed(path); need(sha(read(path,allow_empty=True)) == pin, 'actual_dependency_pin')
    sample=root_record(proof['evidence'])
    need(type(sample) is dict and sample.get('kind')=='native-adoption-python-sample-v1'
         and {key:value for key,value in sample.items() if key!='kind'}==
             {key:value for key,value in proof.items() if key not in ('kind','evidence')},
         'actual_python_raw_sample_join')
    return proof


def runtime_readback(graph, runtime):
    """Root-selected existing evidence carrier, distinct from publisher stageProof."""
    readback=checked_record(runtime['evidence'],'currentWorkReadback',graph)
    same_operation(readback,graph);fresh(readback,graph)
    stage=runtime['stage'];baseline=stage=='baseline'
    state=graph['header']['current_state'] if baseline else graph['proposal']['target_state']
    selections=graph['header']['current_selection'] if baseline else graph['proposal']['target_selection']
    need(readback['actor']=={'uid':1000} and readback['full_state']==state
         and readback['selections']==selections
         and all(readback[key]==runtime[key] for key in ('operation','stage','source','configuration')),
         'actual_current_work_readback_join')
    raw=root_record(readback['evidence'])
    need(type(raw) is dict and raw.get('version')==1 and type(raw['version']) is int
         and raw.get('kind')=='native-adoption-runtime-sample-v1'
         and raw['actor']==runtime['actor'] and raw['actor']['role']=='consumer'
         and raw['actor']['uid']==1000
         and raw['observed_at']==readback['observed_at']
         and all(raw[key]==readback[key] for key in
                 ('operation','stage','source','configuration','full_state','selections','mode','apis'))
         and all(raw[key]==runtime[key] for key in
                 ('source_root','runtime_root','install_root','python')),
         'actual_runtime_raw_sample_join')
    need(root_record(runtime['binding'])==raw['binding_value']
         and checked_record(runtime['git_evidence'],'gitEvidence',graph)==raw['git_evidence']
         and checked_record(runtime['import_closure'],'importClosure',graph)==raw['import_closure'],
         'actual_runtime_measured_records_join')
    for reference in (state,selections):root_bytes(reference)
    return readback,raw


def settings_value(graph):
    """Derive settings from one already qualified operation/phase graph."""
    proofs = graph['phase']['proofs']
    need({'stage_capture','python','runtime'} <= set(proofs), 'late_actual_consumer_proofs_required')
    capture, observation, sample = publisher_observation(graph, proofs['stage_capture'])
    python = actual_python(graph, proofs['python'])
    runtime = checked_record(proofs['runtime'], 'runtimeProof', graph)
    same_operation(runtime, graph); fresh(runtime, graph)
    expected_configuration = (graph['header']['current_configuration'] if capture['stage'] == 'baseline'
                              else graph['proposal']['configuration'])
    locations=graph['package']['locations'];prepared=capture['stage']=='prepared'
    need(runtime['stage'] == capture['stage'] and runtime['source'] == capture['source']
         and runtime['python'] == proofs['python'] and runtime['actor']['uid'] == 1000
         and runtime['actor']['role'] == 'consumer'
         and runtime['configuration'] == expected_configuration
         and runtime['runtime_root'] == python['runtime_root']
         and runtime['runtime_root']==locations['prepared_runtime_root' if prepared else 'installed_runtime_root']
         and runtime['source_root']==locations['prepared_source_root' if prepared else 'installed_source_root']
         and runtime['install_root']==python['prefix']
         and sample['owner_python_sha256'] == python['executable']['sha256'], 'actual_consumer_stage_runtime')
    root_bytes(runtime['binding']); root_bytes(runtime['evidence'])
    closure = checked_record(runtime['import_closure'], 'importClosure', graph)
    git_evidence = checked_record(runtime['git_evidence'], 'gitEvidence', graph)
    need(closure['source'] == git_evidence['source'] == runtime['source'], 'actual_runtime_source_proofs')
    runtime_readback(graph,runtime)
    value = dict(version=1, kind='native-adoption-consumer-settings-v1', operation=graph['operation_ref'],
        current_selection=graph['header']['current_selection'], source_package=graph['operation']['source_package'],
        stage=capture['stage'], proofs={key:proofs[key] for key in ('stage_capture','python','runtime')},
        semantic_consumers=copy.deepcopy(graph['current']['semantic_consumers']))
    return schema_value(value, 'consumerSettings', graph['schema'])


def build_settings(operation_reference, phase_reference):
    """Derive one exact V1 settings value; no file/runtime changes or callbacks."""
    return settings_value(load_v1_graph(operation_reference, phase_reference))



def probe_stage(graph):
    stage = graph['phase']['phase']
    need(stage in ('baseline', 'prepared', 'installed'), 'probe_stage_phase_required')
    return stage


def measured_dependencies(prefix):
    """Bounded installed distribution sources; no imports, writes or installs."""
    import importlib.metadata
    prefix = canonical_v1_path(str(prefix)); sealed(prefix)
    sites = [prefix/'lib'/('python'+str(sys.version_info.major)+'.'+str(sys.version_info.minor))/'site-packages']
    distributions = list(importlib.metadata.distributions(path=[str(path) for path in sites if path.is_dir()]))
    need(0 < len(distributions) <= 256, 'bounded_python_distributions')
    result = {}; total = 0
    for distribution in distributions:
        for member in distribution.files or ():
            name = str(member)
            if not (name.endswith(('.py','.pyc','.pth','.so','.json'))
                    or name.endswith(('/METADATA','/RECORD','/entry_points.txt'))):
                continue
            path = Path(distribution.locate_file(member))
            need(path.is_absolute() and path == path.resolve() and path.is_relative_to(prefix),
                 'python_distribution_source_scope')
            relative = str(path.relative_to(prefix))
            if relative in result: continue
            sealed(path); raw = read(path,allow_empty=True); total += len(raw)
            need(len(result) < 8192 and total <= 134217728, 'bounded_python_dependency_sources')
            result[relative] = sha(raw)
    need(result, 'actual_python_dependencies_missing')
    return result


def probe_python(operation_reference, phase_reference):
    """Actual UID1000 measurement sample; Root adds a raw-sample evidence Ref.

    This is deliberately NOT a pythonProof: it has no self-referential evidence
    field or claim that a Root actor ran. No settings/runtime proof is needed.
    """
    graph = load_v1_graph(operation_reference, phase_reference); stage = probe_stage(graph)
    locations = graph['package']['locations']
    runtime = canonical_v1_path(locations['prepared_runtime_root' if stage == 'prepared' else 'installed_runtime_root'])
    need(runtime.is_dir(), 'actual_probe_runtime_directory')
    executable = Path(sys.executable).resolve(); sealed(executable)
    prefix = Path(sys.prefix).resolve(); base = Path(sys.base_prefix).resolve()
    return dict(version=1, kind='native-adoption-python-sample-v1', operation=operation_reference,
        actor=dict(role='consumer',uid=os.getuid(),gid=os.getgid()),
        observed_at=datetime.now(timezone.utc).isoformat(),
        executable=dict(path=str(executable),sha256=sha(read(executable))),prefix=str(prefix),base_prefix=str(base),
        version_info={key:getattr(sys.version_info,key) for key in ('major','minor','micro','releaselevel','serial')},
        isolation_flags=['-I','-B'],dependency_pins=measured_dependencies(prefix),runtime_root=str(runtime))


def measured_imports(root, repository, source, configured):
    """Verify existing controller Python sources against independent Git objects.

    Nothing is imported until all materialized local Python files and configured
    code have been checked. Files absent from this installed source tree are not
    represented as installed; a later import must still belong to this map.
    """
    root=canonical_v1_path(str(root));repository=canonical_v1_path(str(repository))
    exact_epoch(source)
    need(git(repository,'rev-parse',source['head']+'^{tree}').decode().strip()==source['tree'],
         'actual_probe_git_tree')
    names=set(configured)
    inventory=git(repository,'ls-tree','-r','--name-only',source['head']).decode().splitlines()
    need(len(inventory)<=65536,'bounded_git_inventory')
    for name in inventory:
        if (name.endswith('.py') and name.startswith(('tools/delivery/','src/offmenu/'))
            and (root/name).exists()): names.add(name)
    need(0 < len(names) <= 4096,'bounded_probe_import_closure')
    pins={}
    for name in sorted(names):
        need(type(name) is str and not name.startswith('/') and '\\' not in name
             and all(part not in ('','.','..') for part in name.split('/')), 'relative_probe_import')
        path=root/name;sealed(path)
        need(git(repository,'ls-tree',source['head'],'--',name).split()[:2]
             in ([b'100644',b'blob'],[b'100755',b'blob']),'regular_probe_git_blob')
        raw=read(path,allow_empty=True);pin=sha(raw)
        need(pin==sha(git(repository,'show',source['head']+':'+name)), 'actual_probe_import_bytes')
        if name in configured:need(pin==configured[name],'actual_probe_configured_pin')
        pins[name]=pin
    return pins


def installed_probe_reader(root, runtime, pins, expected_configuration):
    """Use actual installed source; never patch SOURCE, classes or current.json."""
    import importlib
    sys.path[:0]=[str(root/'tools/delivery'),str(root/'src')]
    adapter=importlib.import_module('stokowski_adapter')
    need(Path(adapter.__file__).resolve()==root/'tools/delivery/stokowski_adapter.py'
         and adapter.SOURCE==root,'actual_probe_installed_reader_location')
    current=adapter.CurrentWork(runtime,read_only=True)
    current.guard()
    config,path,binding=adapter.current_config(runtime)
    need(binding is not None and config==current.config==expected_configuration
         and current.runtime==runtime and current.owner_custody==binding,'actual_probe_current_config')
    for module in list(sys.modules.values()):
        filename=getattr(module,'__file__',None)
        if not filename:continue
        file=Path(filename).resolve()
        if file.is_relative_to(root):
            name=str(file.relative_to(root))
            need(name in pins and sha(read(file,allow_empty=True))==pins[name],'actual_probe_loaded_import_closure')
    binding_path=adapter.PROTECTED_OWNER/'binding.json'
    raw_binding=adapter.protected_owner_bytes(binding_path)
    need(obj(raw_binding)==binding,'actual_probe_binding_bytes')
    return current, path, dict(path=str(binding_path),sha256=sha(raw_binding)), binding


def measured_selections(graph, stage, configuration, *, current=None):
    """Reopen the raw pinned map and measure each selected actual record."""
    reference=(graph['header']['current_selection'] if stage=='baseline'
               else graph['proposal']['target_selection'])
    raw=root_bytes(reference);records=obj(raw);header=graph['header']
    need(type(records) is dict and set(records)==set(header['selected_identifiers']),
         'probe_selected_identifier_scope')
    rows={row['identifier']:row for row in header['rows']};witness={}
    need(set(rows)==set(records),'probe_selected_header_scope')
    for name,selected in records.items():
        need(fp(selected)==rows[name]['before_fingerprint' if stage=='baseline' else 'after_fingerprint'],
             'probe_selection_header_pin')
        pending=selected['context'].get('pending_unit_review')
        if pending is not None:
            need(pending['source_head']==configuration['source_head']
                 and pending['source_sha256']==configuration['source_sha256'],'probe_selection_source')
        if stage=='prepared':
            need(current is None,'prepared_no_current_work_reader')
            witness[name]={'record_fingerprint':fp(selected),'reader':'prepared-target-selection-bytes'}
        else:
            need(current is not None,'actual_selection_reader_required')
            actual=current._native_harness_selection(name,primary=True)
            need(actual==selected,'probe_actual_selection_drift')
            original=current.config.get('native_harness_boundaries',{}).get(name)
            if original is None:
                original=current.state['tasks'][name].get('native_publication',{}).get('selection')
            exact_reference(original)
            actual_raw=read(current.private(original['path']))
            need(sha(actual_raw)==original['sha256'] and obj(actual_raw)==actual,'probe_actual_selection_bytes')
            witness[name]={'record_fingerprint':fp(actual),'observed':original,
                           'reader':'CurrentWork._native_harness_selection(primary=True)'}
    need(sha(root_bytes(reference))==sha(raw),'probe_selection_map_drift')
    return dict(path=reference['path'],sha256=sha(raw)),records,witness


def probe_runtime(operation_reference, phase_reference):
    """Measure runtime after an earlier Root-sealed actual Python sample.

    Prepared mode reads only approved target bytes/Git objects and the fixed
    prepared binding.json data. It never calls installed CurrentWork APIs.
    Root seals the returned binding/import/Git measurement bodies separately,
    then assembles runtimeProof with Refs and raw-sample evidence (no cycles).
    """
    graph=load_v1_graph(operation_reference,phase_reference)
    return measure_runtime(graph,probe_stage(graph),operation_reference)[0]


def measure_runtime(graph,stage,operation_reference):
    """Internal actual-stage reader shared by probe and final validation."""
    need(stage in ('baseline','prepared','installed'),'actual_runtime_stage')
    current=None
    proofs=graph['phase']['proofs'];need('python' in proofs,'earlier_actual_python_proof_required')
    python=actual_python(graph,proofs['python'])
    op=graph['operation'];locations=graph['package']['locations'];header=graph['header']
    baseline=stage=='baseline';prepared=stage=='prepared'
    configuration=header['current_configuration'] if baseline else graph['proposal']['configuration']
    expected=root_record(configuration)
    runtime=canonical_v1_path(locations['prepared_runtime_root' if prepared else 'installed_runtime_root'])
    root=canonical_v1_path(locations['prepared_source_root' if prepared else 'installed_source_root'])
    source=op['baseline' if baseline else 'target']
    need(expected['source_head']==source['head'],'probe_configuration_source')
    need(runtime.is_dir() and python['runtime_root']==str(runtime),'actual_probe_python_runtime_join')
    repository=root_record(graph['package']['git_evidence'])['repository']
    pins=measured_imports(root,repository,source,expected['source_sha256'])
    state_reference=header['current_state'] if baseline else graph['proposal']['target_state']
    expected_state=root_record(state_reference)
    need(fp(expected_state)==header['whole_before_fingerprint' if baseline else 'whole_after_fingerprint'],
         'probe_whole_state_pin')
    if prepared:
        need(not (root/'.git').exists(),'prepared_probe_byte_only_source')
        binding_path=runtime/'binding.json';sealed(binding_path);binding_raw=read(binding_path)
        binding_reference=dict(path=str(binding_path),sha256=sha(binding_raw));binding=obj(binding_raw)
        names={'schema','runtime','config_sha256','catalog_sha256','source_root','python_sha256'}
        need(type(binding) is dict and set(binding)==names
             and binding['schema']=='protected-current-owner-v1'
             and binding['runtime']==locations['installed_runtime_root']
             and binding['source_root']==locations['installed_source_root']
             and binding['config_sha256']==configuration['sha256']
             and binding['python_sha256']==python['executable']['sha256'],'prepared_probe_binding_data')
        catalog=canonical_v1_path(expected['catalog']);sealed(catalog)
        need(binding['catalog_sha256']==sha(read(catalog)),'prepared_probe_catalog_pin')
        mode='prepared-static-only';apis=[]
        selections,selected_records,selection_measurements=measured_selections(graph,stage,expected)
        state_before=state_reference['sha256'];state_after=sha(root_bytes(state_reference))
        need(state_after==state_before,'probe_input_rewrite_forbidden')
    else:
        need(git(root,'rev-parse','HEAD').decode().strip()==source['head']
             and git(root,'rev-parse','HEAD^{tree}').decode().strip()==source['tree'], 'actual_probe_installed_git')
        state_path=runtime/'current-owner.json';state_raw=read(state_path);state_before=sha(state_raw)
        need(state_before==state_reference['sha256'] and obj(state_raw)==expected_state,'actual_probe_full_state')
        current,path,binding_reference,binding=installed_probe_reader(root,runtime,pins,expected)
        # Baseline observes original APIs and the FULL persisted state; an old
        # reader's process-local bookkeeping is not that persisted snapshot.
        # Installed target readers must preserve snapshot equality as well.
        need(sha(read(path))==configuration['sha256']
             and (baseline or current.state==expected_state),'actual_probe_current_work_state')
        selections,selected_records,selection_measurements=measured_selections(graph,stage,expected,current=current)
        state_after=sha(read(state_path));need(state_after==state_before,'probe_input_rewrite_forbidden')
        mode='actual-current-work'
        apis=['stokowski_adapter.CurrentWork(read_only=True)','CurrentWork.guard()','stokowski_adapter.current_config']
    sample=dict(version=1,kind='native-adoption-runtime-sample-v1',operation=operation_reference,stage=stage,
        actor=dict(role='consumer',uid=os.getuid(),gid=os.getgid()),observed_at=datetime.now(timezone.utc).isoformat(),
        configuration=configuration,source=source,source_root=str(root),runtime_root=str(runtime),
        install_root=str(Path(sys.prefix).resolve()),python=proofs['python'],
        binding_observation=binding_reference,binding_value=binding,
        git_evidence=dict(version=1,kind='native-adoption-git-evidence-v1',source=source,repository=repository,source_root=str(root)),
        import_closure=dict(version=1,kind='native-adoption-import-closure-v1',source=source,files=pins),
        full_state=state_reference,selections=selections,selected_records=selected_records,
        selection_measurements=selection_measurements,
        state_before_sha256=state_before,state_after_sha256=state_after,mode=mode,apis=apis)
    return sample,current


def probe_wire(raw, mode):
    """Same exact ASCII two-Ref stdin as the publisher and final consumer."""
    consumer_actor();need(type(raw) is bytes and len(raw)<=1048576,'bounded_probe_input')
    value=obj(raw)
    need(type(value) is dict and set(value)=={'operation_ref','phase_ref'},'exact_actor_wire')
    need(raw==actor_wire(value['operation_ref'],value['phase_ref']),'canonical_actor_wire')
    need(mode in ('python','runtime'),'finite_probe_mode')
    return (probe_python if mode=='python' else probe_runtime)(value['operation_ref'],value['phase_ref'])

def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--operation-ref')
    parser.add_argument('--phase-ref')
    probes=parser.add_mutually_exclusive_group()
    probes.add_argument('--probe-python',action='store_true')
    probes.add_argument('--probe-runtime',action='store_true')
    args = parser.parse_args(argv)
    consumer_actor()
    if args.probe_python or args.probe_runtime:
        need(args.operation_ref is None and args.phase_ref is None,'probe_two_ref_stdin_only')
        result=probe_wire(sys.stdin.buffer.read(1048577),'python' if args.probe_python else 'runtime')
    else:
        need(args.operation_ref is not None and args.phase_ref is not None,'settings_two_refs_required')
        result = build_settings(obj(args.operation_ref.encode()), obj(args.phase_ref.encode()))
    encoded=wire(result) + b'\n';need(len(encoded)<=1048576,'bounded_actor_output')
    sys.stdout.buffer.write(encoded)


def git(repository, *args):
    result = subprocess.run(['/usr/bin/git', '-c', 'safe.directory=' + str(repository),
        '-c', 'core.hooksPath=/dev/null', '-c', 'core.fsmonitor=false', '-C', str(repository), *args],
        capture_output=True, check=True, timeout=15,
        env={'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8', 'GIT_CONFIG_NOSYSTEM': '1',
             'GIT_CONFIG_GLOBAL': '/dev/null', 'GIT_NO_REPLACE_OBJECTS': '1'})
    need(len(result.stdout) <= 16777216, 'bounded_git')
    return result.stdout


if __name__ == '__main__':
    main()
