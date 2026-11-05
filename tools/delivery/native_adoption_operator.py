"""Canonical V1 adoption boundaries and the fixed UID1000 impact guard.

Only direct V1 facts are active inputs. Historical payloads are never converted,
retagged or used as a second plan. This exact Git-backed file is also the fixed stdlib-only Root program.
Application semantics run only in the separate fixed UID1000/984 processes.
"""
import argparse
import ast
import copy
import ctypes
from contextlib import contextmanager
from dataclasses import dataclass, asdict
import fcntl
import sqlite3
import time
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys


LIMIT = 16 * 1024 * 1024
TOTAL = 64 * 1024 * 1024
OPERATION_FIELDS = frozenset(('version', 'kind', 'operation_id', 'owner', 'project_scope',
    'baseline', 'target', 'current_facts', 'target_proposal', 'source_package',
    'source_acceptance', 'impact', 'alignment', 'mechanism_pins', 'artifact_namespace'))
MECHANISMS = frozenset(('assets', 'publisher_observer', 'consumer_validator',
    'validation_settings', 'sealer', 'operator', 'upgrade', 'contract_impact'))
PHASES = frozenset(('describe', 'prepare', 'baseline', 'prepared', 'installed',
    'validate', 'intake', 'seal', 'apply', 'reconcile'))
AXES = frozenset(('schema', 'source', 'scope_permissions', 'validation',
    'review_publication', 'outputs', 'recovery'))
CONSUMERS = (
    ('current-owner-code-config', 'owner-code-config'),
    ('owner-policy-new-role-profile-associations', 'policy-role-profile'),
    ('generic-current-review-template', 'review-template'),
    ('boundary-current-context-UIF-102', 'boundary-primary'),
    ('boundary-current-context-UIF-117', 'boundary-secondary'),
    ('current-state-header', 'selected-state-header'),
    ('publisher-role-capability', 'publisher-capability'),
)


class Refused(ValueError):
    """A scoped, fixed-code refusal; never a readiness or permission waiver."""


def need(value, reason):
    if not value:
        raise Refused(reason)


def wire(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=True, allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(value).hexdigest()


def fingerprint(value):
    return digest(wire(value))


def record(raw):
    need(type(raw) is bytes and len(raw) <= LIMIT, 'bounded_json')
    def pairs(items):
        value = {}
        for key, item in items:
            need(key not in value, 'duplicate_json_key')
            value[key] = item
        return value
    return json.loads(raw, object_pairs_hook=pairs,
                      parse_constant=lambda _: need(False, 'nonfinite_json'))


def reference(value):
    need(type(value) is dict and set(value) == {'path', 'sha256'}, 'exact_reference')
    need(type(value['path']) is str and Path(value['path']).is_absolute(), 'absolute_reference')
    need(type(value['sha256']) is str and re.fullmatch('[0-9a-f]{64}', value['sha256']), 'reference_sha256')
    metadata_path(value['path'])
    return value


def metadata_path(value):
    # Lexical protection precedes resolve/stat/open; no secret-path probe.
    path = Path(value)
    need(type(value) in (str, Path) or isinstance(value, Path), 'metadata_path')
    need(path.is_absolute() and str(value) == str(path) and '\\' not in str(path)
         and all(part not in ('.', '..') for part in path.parts), 'metadata_path')
    need(not path.is_relative_to('/etc/offmenu-publisher'), 'private_publisher_metadata')
    return path


def root_custody(path):
    path = metadata_path(path)
    need(path == path.resolve(), 'canonical_root_metadata')
    for entry in (path, *path.parents):
        info = entry.lstat()
        need(info.st_uid == 0 and not info.st_mode & 0o022
             and not stat.S_ISLNK(info.st_mode), 'root_metadata_custody')
        need(not any(key.startswith('system.posix_acl_') for key in os.listxattr(entry)),
             'metadata_acl_requires_owner')


def read_actual(path, *, protected=False):
    path = metadata_path(path)
    if protected:
        root_custody(path)
    need(path == path.resolve(), 'canonical_metadata')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        need(stat.S_ISREG(before.st_mode) and before.st_nlink == 1
             and 0 <= before.st_size <= LIMIT, 'bounded_regular_metadata')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            raw = stream.read(LIMIT + 1)
        after = os.fstat(fd)
        need(len(raw) == before.st_size and (before.st_size, before.st_mtime_ns, before.st_ctime_ns)
             == (after.st_size, after.st_mtime_ns, after.st_ctime_ns), 'metadata_read_drift')
        return raw
    finally:
        os.close(fd)


def pinned_raw(ref, *, protected=True):
    reference(ref)
    raw = read_actual(ref['path'], protected=protected)
    need(digest(raw) == ref['sha256'], 'metadata_pin')
    return raw


def load(ref):
    return record(pinned_raw(ref))


def v1(value, kind, fields=None):
    need(type(value) is dict and type(value.get('version')) is int and value['version'] == 1
         and value.get('kind') == kind, 'canonical_v1_kind')
    if fields is not None:
        need(set(value) == set(fields), 'canonical_v1_fields')
    return value


def epoch(value):
    need(type(value) is dict and set(value) == {'head', 'tree'}
         and all(type(v) is str and re.fullmatch('[0-9a-f]{40}', v) and v != '0' * 40
                 for v in value.values()), 'actual_epoch_required')
    return value


def validate_operation(value):
    v1(value, 'native-adoption-operation-v1', OPERATION_FIELDS)
    need(type(value['operation_id']) is str and re.fullmatch('[0-9a-f]{64}', value['operation_id']), 'operation_id')
    need(type(value['owner']) is str and value['owner'], 'operation_owner')
    epoch(value['baseline']); epoch(value['target'])
    need(value['baseline']['head'] != value['target']['head'], 'distinct_actual_epochs')
    scope = value['project_scope']
    need(type(scope) is dict and set(scope) == {'repository', 'projects', 'allowed_paths', 'allowed_outcomes'}, 'project_scope')
    need(scope['repository'] == 'maldous/offmenu' and type(scope['projects']) is list and scope['projects'], 'wrong_project')
    projects = [p['project_id'] for p in scope['projects']]
    need(all(type(p) is dict and set(p) == {'project_id', 'team_id', 'roles'}
             and all(type(p[k]) is str and p[k] for k in ('project_id', 'team_id'))
             and type(p['roles']) is list and p['roles']
             and all(type(role) is str and role for role in p['roles'])
             for p in scope['projects']) and len(projects) == len(set(projects)), 'project_role_scope')
    need(type(scope['allowed_paths']) is list and scope['allowed_paths']
         and all(type(p) is str and p and not Path(p).is_absolute()
                 and all(part not in ('.', '..') for part in p.split('/'))
                 for p in scope['allowed_paths']), 'project_allowed_paths')
    need(type(scope['allowed_outcomes']) is list and scope['allowed_outcomes']
         and set(scope['allowed_outcomes']) <= {'observe', 'prepare', 'adopt'}, 'project_allowed_outcomes')
    for key in ('current_facts', 'target_proposal', 'source_package', 'source_acceptance', 'impact', 'alignment'):
        reference(value[key])
    pins = value['mechanism_pins']
    need(type(pins) is dict and set(pins) == MECHANISMS and all(
        type(pin) is str and re.fullmatch('[0-9a-f]{64}', pin) for pin in pins.values()), 'mechanism_pins')
    namespace = value['artifact_namespace']
    need(type(namespace) is dict and set(namespace) == {'root', 'operation_directory'}, 'artifact_namespace')
    metadata_path(namespace['root'])
    need(type(namespace['operation_directory']) is str
         and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}', namespace['operation_directory'])
         and namespace['operation_directory'] not in ('.', '..'), 'operation_namespace')
    return value


def load_context(operation_ref, phase_ref):
    operation = validate_operation(load(operation_ref))
    phase = v1(load(phase_ref), 'native-adoption-phase-v1',
               ('version', 'kind', 'operation', 'phase', 'proofs'))
    need(phase['operation'] == operation_ref and phase['phase'] in PHASES
         and type(phase['proofs']) is dict, 'same_operation_phase')
    for ref in phase['proofs'].values():
        reference(ref)
    facts = v1(load(operation['current_facts']), 'native-adoption-current-facts-v1')
    need(facts['owner'] == operation['owner'] and facts['project_scope'] == operation['project_scope']
         and facts['source'] == operation['baseline'], 'current_fact_scope_epoch')
    provenance = facts['provenance']
    need(provenance['construction'] == 'direct-authoritative-v1'
         and provenance['requirements'] and provenance['current_observations'], 'direct_current_facts_required')
    for ref in provenance['requirements'] + provenance['current_observations']:
        reference(ref)
    need(operation['operation_id'] == fingerprint(dict(owner=operation['owner'],
         project_scope=operation['project_scope'], baseline=operation['baseline'],
         target=operation['target'], intent_nonce=provenance['intent_nonce'])), 'stable_intent_identity')
    return operation, phase, facts


def collect_detection_inputs(request, *, selected=()):
    """Open only protected explicitly selected V1 metadata, never scan history."""
    v1(request, 'contract-change-detection-v1')
    observed = {}
    total = 0
    def fetch(ref):
        nonlocal total
        reference(ref)
        raw = read_actual(ref['path'], protected=True)
        need(digest(raw) == ref['sha256'], 'detection_input_pin')
        if ref['path'] not in observed:
            total += len(raw)
            need(total <= TOTAL, 'detection_input_bound')
            observed[ref['path']] = raw
        else:
            need(observed[ref['path']] == raw, 'detection_input_drift')
        return record(raw)
    for stage in ('before', 'after'):
        snapshot = v1(fetch(request['snapshots'][stage]), 'contract-surface-snapshot-v1')
        fetch(snapshot['source_manifest']); fetch(snapshot['config'])
        for descriptor in snapshot['contracts'].values():
            try:
                need(set(descriptor) == {'source', 'reference'}
                     and descriptor['source'] == request[stage + '_source'], 'surface_epoch_binding')
                fetch(descriptor['reference'])
            except (OSError, ValueError, KeyError, TypeError):
                # The actual detector derives unknown only for consumers of
                # this surface. Never turn an unrelated missing declaration
                # into a whole-project gate in the wrapper.
                continue
    projections = {}
    for descriptor in request['records']:
        try:
            value = v1(fetch(descriptor['reference']), 'contract-current-record-projection-v1')
            need(value['record']['id'] == descriptor['id'], 'projection_identity')
            projections[descriptor['id']] = value
        except (OSError, ValueError, KeyError, TypeError):
            need(descriptor['id'] not in selected, 'selected_projection_unverified')
    return observed, projections


def current_readbacks(projections, selected):
    current, total = {}, 0
    for key in selected:
        row = projections[key]['record']; ref = row['reference']
        need(row['kind'] == 'current' and row['phase'] == 'adoption', 'current_adoption_consumer')
        raw = read_actual(ref['path'])
        total += len(raw)
        need(total <= TOTAL, 'current_readback_bound')
        if 'pointer' in ref:
            # Use the existing bounded V1 selected-pointer semantics in UID1000.
            from contract_impact import project_contract_record
            # snapshot_sha256 binds the original projection, not the entire
            # mutable file at effect time. Only the selected current record is
            # a CAS input; unrelated polling/history must remain independent.
            current[key] = fingerprint(project_contract_record(record(raw), ref['pointer']))
        else:
            current[key] = digest(raw)
    return current


def qualify_detection_sources(operation, request, observed):
    """Independently hash actual immutable Git objects in the UID1000 actor.

    Surface declarations stay external protected metadata. They are never
    required to exist in the installed baseline's immutable Git tree.
    """
    package = v1(load(operation['source_package']), 'native-adoption-source-package-v1')
    acceptance = v1(load(operation['source_acceptance']), 'native-adoption-source-acceptance-v1')
    need(package['source'] == operation['target'] and acceptance['source'] == operation['target']
         and acceptance['source_package'] == operation['source_package']
         and acceptance['owner'] == operation['owner']
         and acceptance['project_scope'] == operation['project_scope']
         and acceptance['decision'] == 'accepted-source-only', 'accepted_source_binding')
    evidence = v1(load(package['git_evidence']), 'native-adoption-git-evidence-v1')
    need(evidence['source'] == operation['target'], 'git_evidence_epoch')
    repository = metadata_path(evidence['repository'])
    root_custody(repository)
    need(repository == repository.resolve() and repository.is_dir(), 'git_evidence_repository')
    def git(*args):
        result = subprocess.run(['/usr/bin/git', '--no-replace-objects', '-c',
            'safe.directory='+str(repository), '-C', str(repository), *args],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=30, check=False, cwd='/', env={'PATH':'/usr/bin:/bin','LC_ALL':'C',
            'GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':'/dev/null',
            'GIT_NO_LAZY_FETCH':'1','GIT_TERMINAL_PROMPT':'0'})
        need(result.returncode == 0 and len(result.stdout) <= LIMIT, 'actual_git_object_required')
        return result.stdout
    total = 0
    for stage in ('before','after'):
        source = request[stage+'_source']; epoch(source)
        need(git('rev-parse', source['head']+'^{tree}').decode().strip() == source['tree'], 'actual_git_tree')
        snapshot = record(observed[request['snapshots'][stage]['path']])
        manifest = record(observed[snapshot['source_manifest']['path']])
        need(manifest['head'] == source['head'] and manifest['tree'] == source['tree'], 'manifest_epoch')
        index = {}
        for entry in git('ls-tree', '-rz', '--full-tree', source['head']).split(b'\0'):
            if entry:
                header, name = entry.split(b'\t',1)
                mode, kind, _ = header.decode().split(' ')
                index[name.decode()] = (mode,kind)
        for name, pin in manifest['files'].items():
            need(type(name) is str and name and not Path(name).is_absolute()
                 and all(p not in ('','.','..') for p in name.split('/'))
                 and index.get(name) in (('100644','blob'),('100755','blob')), 'git_source_member')
            raw = git('cat-file','blob',source['head']+':'+name)
            total += len(raw); need(total <= TOTAL, 'actual_git_source_bound')
            need(digest(raw) == pin, 'actual_git_source_pin')
        if stage == 'after':
            need(manifest['files'] == package['files'], 'package_manifest_source_union')


def require_v1_impact(operation, request, receipt, *, observed, current, selected):
    """Actual detector API, only in the application actor, never Root."""
    need(os.getuid() == os.geteuid() == 1000, 'UID1000_guard_only')
    need(request['before_source'] == operation['baseline'] and request['after_source'] == operation['target'], 'impact_revision_binding')
    scope = request['scope']
    projects = {p['project_id'] for p in operation['project_scope']['projects']}
    need(scope['owner'] == operation['owner'] and scope['repository'] == operation['project_scope']['repository']
         and scope['project_id'] in projects, 'impact_project_owner_binding')
    from contract_impact import require_detected_contract_alignment
    return require_detected_contract_alignment(request, receipt, phase='adoption',
        record_ids=selected, observed=observed, current=current)


def guard(operation_ref, phase_ref, *, record_ids):
    """Fixed fresh pre-effect/under-lock guard; no effect or action callback."""
    need(os.getuid() == os.geteuid() == 1000, 'UID1000_guard_only')
    operation, phase, facts = load_context(operation_ref, phase_ref)
    need(phase['phase'] in ('prepared','apply'), 'effect_or_prepared_guard_phase_required')
    request = load(operation['impact']); receipt = load(operation['alignment'])
    observed, projections = collect_detection_inputs(request, selected=record_ids)
    qualify_detection_sources(operation, request, observed)
    consumers = {row['id'] for row in facts['semantic_consumers']}
    need([(row['id'], row['role']) for row in facts['semantic_consumers']] == list(CONSUMERS)
         and all(set(row['current']) == set(row['required']) == AXES
         for row in facts['semantic_consumers']), 'seven_semantic_consumers')
    # Effect selection is separately admitted by the actual Root owner, not
    # inferred from every pending unit sharing a semantic slot. Unknown other
    # units must not become a global gate, nor can a worker JSON omit a target.
    need(type(record_ids) in (list, tuple) and record_ids
         and len(record_ids) == len(set(record_ids)), 'trusted_selected_record_ids')
    selected = list(record_ids)
    need(all(key in projections and projections[key]['consumer'] in consumers
             and projections[key]['record']['kind'] == 'current'
             and projections[key]['record']['phase'] == 'adoption' for key in selected),
         'selected_current_consumer_scope')
    current = current_readbacks(projections, selected)
    proof = require_v1_impact(operation, request, receipt, observed=observed,
                              current=current, selected=selected)
    return dict(version=1, kind='native-adoption-impact-guard-v1', operation=operation_ref,
                phase=phase_ref, uid=1000, baseline=operation['baseline'], target=operation['target'],
                owner=operation['owner'], project_scope=operation['project_scope'], proof=proof)



def validate_shape(value, definition, schema):
    """UID1000 structural check against the separately pinned ONE V1 contract.

    This checks shape only. It never turns a valid record into actor execution,
    review, authority, admission or runtime compatibility proof.
    """
    need(os.getuid() == os.geteuid() == 1000, 'UID1000_shape_only')
    from jsonschema import Draft202012Validator, FormatChecker
    need(type(schema) is dict and '$defs' in schema and definition in schema['$defs'],
         'selected_contract_definition')
    def local_refs(node):
        if isinstance(node, dict):
            for key, item in node.items():
                if key == '$ref':
                    need(type(item) is str and item.startswith('#/$defs/'), 'local_contract_reference_only')
                else:
                    local_refs(item)
        elif isinstance(node, list):
            for item in node:
                local_refs(item)
    local_refs(schema)
    validator = Draft202012Validator(dict(**{'$defs':schema['$defs'],
        '$ref':'#/$defs/'+definition}), format_checker=FormatChecker())
    need(validator.is_valid(value), 'canonical_v1_shape:'+definition)
    return value


def fresh_observation(value, freshness, policy, *, now):
    """Use current authorized provider bounds; never a caller-looser default."""
    ceiling = policy['provider_requirements']
    need(type(now) in (int, float) and type(freshness['max_age_seconds']) is int
         and 0 < freshness['max_age_seconds'] <= ceiling['max_age_seconds']
         and type(freshness['max_future_skew_seconds']) is int
         and 0 <= freshness['max_future_skew_seconds'] <= ceiling['checked_at_max_future_skew_seconds'],
         'authorized_freshness_bounds')
    try:
        observed = datetime.fromisoformat(value.replace('Z','+00:00'))
        need(observed.tzinfo is not None, 'observation_timezone')
        age = now - observed.timestamp()
    except (TypeError, ValueError, OverflowError):
        raise Refused('observation_time') from None
    need(-freshness['max_future_skew_seconds'] <= age <= freshness['max_age_seconds'],
         'fresh_actual_observation_required')
    return age


def _at(value, pointer):
    need(type(pointer) is list and 0 < len(pointer) <= 16, 'bounded_header_pointer')
    for key in pointer:
        need(type(value) is dict and type(key) is str and key in value, 'actual_header_pointer')
        value = value[key]
    return value


def _without(value, pointers):
    value = copy.deepcopy(value)
    for pointer in pointers:
        parent = value
        for key in pointer[:-1]:
            need(type(parent) is dict and key in parent, 'actual_header_pointer')
            parent = parent[key]
        need(type(parent) is dict and pointer[-1] in parent, 'actual_header_pointer')
        parent[pointer[-1]] = None
    return value


def verify_selected_header(header, *, before_state, target_state, before_selection,
                           target_selection, original_units, unit_identities, before_config, target_config):
    """Whole actual state and complete selected records, with finite headers only.

    Identity/source/generation declarations remain original. The installed
    CurrentWork/intake named readers independently verify their actual meaning.
    No old configuration/policy is parsed or converted by this function.
    """
    v1(header,'native-adoption-selected-header-v1')
    identifiers = header['selected_identifiers']
    rows = {row['identifier']:row for row in header['rows']}
    originals = {row['identifier']:row for row in original_units}
    need(len(rows) == len(header['rows']) and len(identifiers) == len(set(identifiers))
         and set(rows) == set(identifiers) and set(rows) <= set(originals), 'selected_header_identity_set')
    need(set(before_selection) == set(target_selection) and set(rows) <= set(before_selection),
         'complete_selection_identity_set')
    need(header['header_only'] is True and header['no_history_or_effect_changes'] is True,
         'header_only_required')
    need(fingerprint(before_state) == header['whole_before_fingerprint']
         and fingerprint(target_state) == header['whole_after_fingerprint'], 'complete_state_fingerprint')
    allowed_epochs = set()
    for identifier, before in before_selection.items():
        after = target_selection[identifier]
        if identifier not in rows:
            need(before == after, 'unselected_record_changed')
            continue
        row = rows[identifier]; original = originals[identifier]
        need(fingerprint(before) == row['before_fingerprint']
             and fingerprint(after) == row['after_fingerprint'], 'actual_selection_fingerprints')
        need(row['invariant_identity'] == unit_identities[identifier]['fingerprint']
             and row['invariant_source'] == original['sourceRef']['sha256']
             and row['invariant_generation'] == original['generation'], 'original_identity_source_generation')
        identity = unit_identities[identifier]
        need(identity['category'] in ('native-unit','retained-intake'), 'actual_unit_identity_category')
        if identity['category'] == 'native-unit':
            need(original['generation'] is None and row['invariant_generation'] is None
                 and identity['reader'] == 'CurrentWork.gate_binding', 'native_generation_not_applicable')
        else:
            need(type(original['generation']) is str and re.fullmatch('[0-9a-f]{64}',original['generation'])
                 and original['generation'] != '0'*64
                 and identity['reader'] == 'stokowski_prepare.owner_policy_web_intake', 'actual_retained_generation_required')
        expected = copy.deepcopy(before)
        pending = expected['context'].get('pending_unit_review')
        if pending is not None:
            need(pending['source_head'] == before_config['source_head']
                 and pending['source_sha256'] == before_config['source_sha256'], 'original_selection_source')
            pending['source_head'] = target_config['source_head']
            pending['source_sha256'] = copy.deepcopy(target_config['source_sha256'])
        need(expected == after, 'non_source_selection_change')
        allowed_epochs.add(before['binding']['operation_id'])
    pointers = []; seen = set()
    for change in header['allowed_header_changes']:
        pointer = change['pointer']; key = tuple(pointer)
        need(key not in seen, 'duplicate_header_pointer'); seen.add(key)
        allowed = pointer == ['config_sha256'] or (
            len(pointer) == 4 and pointer[0] == 'tasks' and pointer[1] in rows
            and tuple(pointer[2:]) in (('native_harness','selection_sha256'),
                                      ('native_publication','selection'))) or (
            len(pointer) == 3 and pointer[0] == 'native_harness_publisher_invocations'
            and pointer[1] in allowed_epochs and pointer[2] == 'selection_sha256')
        need(allowed, 'non_owned_state_header')
        if pointer[0] == 'native_harness_publisher_invocations':
            aggregate = before_state['native_harness_publisher_invocations'][pointer[1]]
            need(type(aggregate) is dict and set(aggregate) == {
                'version','kind','binding','selection_sha256','capability','invocations',
                'history','continuation','recovery_observation'}
                and type(aggregate['version']) is int and aggregate['version'] == 1
                and aggregate['kind'] == 'native-publisher-invocation-state-v1',
                'historical-operation-reconciliation-required')
        need(fingerprint(_at(before_state,pointer)) == change['before_fingerprint']
             and fingerprint(_at(target_state,pointer)) == change['after_fingerprint'], 'actual_header_values')
        pointers.append(pointer)
    before = _without(before_state,pointers); after = _without(target_state,pointers)
    need(before == after and fingerprint(before) == header['unchanged_projection_fingerprint'],
         'whole_state_history_or_effect_change')
    review_subject = copy.deepcopy(header); review_subject.pop('review')
    return dict(selected=list(identifiers), unchanged_projection_sha256=fingerprint(before),
                review_subject_sha256=fingerprint(review_subject))


def retain_authority(before, target, before_config, target_config):
    """Direct canonical V1 authority stays literal except verified source pins.

    Grant order/count, roles, profiles, unknowns and rights are data. This is
    never a historical policy decoder or a numerical version retag operation.
    """
    need(before.get('schema') == target.get('schema') == 'offmenu-owner-policy-intake/1'
         and type(before['new_work'].get('version')) is int
         and type(target['new_work'].get('version')) is int
         and before['new_work']['version'] == target['new_work']['version'] == 1,
         'direct_role_based_V1_only')
    expected = copy.deepcopy(before)
    need(before['source_head'] == before_config['source_head']
         and target['source_head'] == target_config['source_head'], 'authority_source_epoch')
    expected['source_head'] = target['source_head']
    def producer(value):
        item = value.get('producer') if type(value) is dict else None
        if type(item) is dict and set(('kind','source_path','source_sha256')) <= set(item):
            path = item['source_path']
            need(item['source_sha256'] == before_config['source_sha256'].get(path)
                 and path in target_config['source_sha256'], 'retained_producer_source')
            item['source_sha256'] = target_config['source_sha256'][path]
    for grant in expected['new_work']['grants']:
        producer(grant)
    roles = expected.get('web_intake',{}).get('roles',{})
    need(type(roles) is dict, 'actual_authorized_roles')
    for role in roles.values():
        producer(role)
    tail = expected.get('delivery_tail')
    if tail is not None:
        need(tail['source_head'] == before_config['source_head'], 'before_tail_source')
        need(tail['review_template_sha256'] == before_config['native_review_template']['sha256']
             and target['delivery_tail']['review_template_sha256'] == target_config['native_review_template']['sha256'],
             'typed_template_pin_binding')
        tail['source_head'] = target['source_head']
        tail['review_template_sha256'] = target['delivery_tail']['review_template_sha256']
    need(expected == target, 'authority_order_rights_roles_profiles_or_unknown_change')
    return dict(grants_sha256=fingerprint(before['new_work']['grants']),
                roles_sha256=fingerprint(before.get('web_intake',{})),
                policy_before_sha256=fingerprint(before), policy_target_sha256=fingerprint(target))




def qualify_source_package(package, *, stage, schema):
    """Actual byte/static/import/Git closure, prepared without fabricated .git."""
    need(os.getuid() == os.geteuid() == 1000, 'UID1000_package_only')
    validate_shape(package,'sourcePackage',schema)
    need(stage in ('prepared','installed'), 'source_package_stage')
    source = package['source']; epoch(source)
    root = metadata_path(package['locations'][stage+'_source_root'])
    root_custody(root); need(root == root.resolve() and root.is_dir(), 'source_root_custody')
    if stage == 'prepared':
        need(not os.path.lexists(root/'.git'), 'prepared_source_has_no_git')
    static = validate_shape(load(package['static_manifest']),'staticManifest',schema)
    closure = validate_shape(load(package['import_closure']),'importClosure',schema)
    evidence = validate_shape(load(package['git_evidence']),'gitEvidence',schema)
    index = validate_shape(load(package['git_index']),'gitIndex',schema)
    need(all(value['source'] == source for value in (static,closure,evidence,index)), 'package_descriptor_epochs')
    union = dict(static['files'])
    for name,pin in closure['files'].items():
        need(name not in union or union[name] == pin, 'static_import_conflict')
        union[name] = pin
    need(union == package['files'] and set(index['files']) == set(union), 'exact_package_source_union')
    need(evidence['repository'] == index['repository'], 'independent_git_repository')
    repository = metadata_path(evidence['repository']); root_custody(repository)
    def git(at,*args):
        result = subprocess.run(['/usr/bin/git','--no-replace-objects','-c','safe.directory='+str(at),
            '-C',str(at),*args],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
            timeout=30,check=False,cwd='/',env={'PATH':'/usr/bin:/bin','LC_ALL':'C',
                'GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':'/dev/null','GIT_NO_LAZY_FETCH':'1',
                'GIT_TERMINAL_PROMPT':'0'})
        need(result.returncode == 0 and len(result.stdout) <= LIMIT,'package_actual_git_object')
        return result.stdout
    need(git(repository,'rev-parse',source['head']+'^{tree}').decode().strip() == source['tree'], 'package_actual_git_tree')
    if stage == 'installed':
        need(git(root,'rev-parse','HEAD').decode().strip() == source['head']
             and git(root,'rev-parse','HEAD^{tree}').decode().strip() == source['tree'], 'installed_actual_git_head_tree')
    actual_git = {}
    for row in git(repository,'ls-tree','-rz','--full-tree',source['head']).split(b'\0'):
        if row:
            header,name = row.split(b'\t',1); mode,kind,oid = header.decode().split(' ')
            actual_git[name.decode()] = (mode,kind,oid)
    found,total = set(),0
    for directory,directories,files in os.walk(root,followlinks=False):
        directory = Path(directory); root_custody(directory)
        if directory == root and stage == 'installed':
            directories[:] = [name for name in directories if name != '.git']
            files = [name for name in files if name != '.git']
        for name in directories:
            need(not (directory/name).is_symlink(), 'source_directory_symlink')
        for name in files:
            path = directory/name; relative = str(path.relative_to(root))
            need(relative in union and relative not in found, 'unapproved_source_member')
            found.add(relative); need(len(found) <= 50000, 'bounded_source_member_count')
            raw = read_actual(path,protected=True); total += len(raw)
            need(total <= TOTAL and digest(raw) == union[relative], 'actual_package_source_bytes')
            row = index['files'][relative]
            need(row['sha256'] == union[relative] and row['mode'] in ('100644','100755')
                 and actual_git.get(relative) == (row['mode'],'blob',row['git_oid']), 'actual_package_git_index')
            need(bool(path.stat().st_mode & 0o111) == (row['mode'] == '100755'), 'source_executable_mode')
            git_raw = git(repository,'cat-file','blob',source['head']+':'+relative)
            need(digest(git_raw) == union[relative], 'independent_git_source_bytes')
    need(found == set(union), 'missing_package_source_member')
    fixed = dict(publisher_observer='native_adoption_publisher_observer.py',assets='native_adoption_assets.py',
        consumer_validator='native_adoption_consumer_validator.py',validation_settings='native_adoption_validation_settings.py',
        operator='native_adoption_operator.py')
    need(package['fixed_siblings'] == fixed and all('tools/delivery/'+name in union for name in fixed.values()),
         'fixed_sibling_source_closure')
    return dict(source=source,stage=stage,source_root=str(root),files=len(found),bytes=total,
                source_union_sha256=fingerprint(union),git_index_sha256=package['git_index']['sha256'])


def inspect_operation(operation_ref, phase_ref, *, schema_ref, now=None):
    """Resolve the full direct V1 graph without installing declarations.

    This returns inspected facts and invariants, never admission or readiness.
    Root review and actual named actor proof remain separate requirements.
    """
    need(os.getuid() == os.geteuid() == 1000, 'UID1000_graph_only')
    operation = validate_operation(load(operation_ref))
    schema = load(schema_ref)
    validate_shape(operation,'operation',schema)
    phase = validate_shape(load(phase_ref),'phasePayload',schema)
    need(phase['operation'] == operation_ref, 'same_operation_phase')
    facts = validate_shape(load(operation['current_facts']),'currentFacts',schema)
    proposal = validate_shape(load(operation['target_proposal']),'targetProposal',schema)
    package = validate_shape(load(operation['source_package']),'sourcePackage',schema)
    acceptance = validate_shape(load(operation['source_acceptance']),'sourceAcceptance',schema)
    need(package['files'].get('contracts/native-adoption-v1.schema.json') == schema_ref['sha256'],
         'package_selected_contract_pin')
    for value in (facts,proposal,acceptance):
        need(value['owner'] == operation['owner'] and value['project_scope'] == operation['project_scope'],
             'graph_owner_project_scope')
    need(facts['source'] == operation['baseline'] and package['source'] == operation['target']
         and acceptance['source'] == operation['target']
         and acceptance['source_package'] == operation['source_package']
         and acceptance['source_manifest_sha256'] == package['static_manifest']['sha256'],
         'graph_source_acceptance_binding')
    need(proposal['operation_id'] == operation['operation_id']
         and proposal['baseline'] == operation['baseline'] and proposal['target'] == operation['target']
         and proposal['current_facts'] == operation['current_facts'], 'graph_target_binding')
    need(operation['operation_id'] == fingerprint(dict(owner=operation['owner'],
        project_scope=operation['project_scope'],baseline=operation['baseline'],target=operation['target'],
        intent_nonce=facts['provenance']['intent_nonce'])), 'stable_intent_identity')
    for ref in (facts['authority'], acceptance['author_result'], acceptance['independent_review'],
                facts['proof_freshness']['authority']):
        pinned_raw(ref)
    for ref in facts['provenance']['requirements'] + facts['provenance']['current_observations']:
        pinned_raw(ref)
    types = {'configuration':'runtimeConfiguration','policy':'runtimePolicy',
             'review_template':'runtimeReviewTemplate','state':'runtimeState','selection':'runtimeSelections'}
    names = {'review_template':'review-template'}
    current, runtime_facts = {}, {}
    for key, definition in types.items():
        envelope = validate_shape(load(facts[key]),'runtimeFacts',schema)
        need(envelope['payload_type'] == names.get(key,key)
             and envelope['source'] == operation['baseline'], 'current_runtime_fact_type_source')
        pinned_raw(envelope['observed'])
        current[key] = validate_shape(load(envelope['authorised_payload']),definition,schema)
        # Semantic pins are independently Root-authorized intent facts. The
        # fixed named actor verifies their actual meaning; do not infer either
        # semantic fingerprint from opaque installed bytes.
        need(envelope['authority'] == facts['authority']
             and envelope['canonical_requirements'] in facts['provenance']['requirements']
             and envelope['observed'] in facts['provenance']['current_observations'], 'runtime_fact_provenance')
        for ref in (envelope['canonical_requirements'],envelope['authority']):
            pinned_raw(ref)
        runtime_facts[key] = envelope
    need(facts['proof_freshness']['authority'] == runtime_facts['policy']['authority'],
         'freshness_authority_binding')
    clock = datetime.now(timezone.utc).timestamp() if now is None else now
    fresh_observation(facts['observed_at'],facts['proof_freshness'],current['policy'],now=clock)
    for envelope in runtime_facts.values():
        fresh_observation(envelope['observed_at'],facts['proof_freshness'],current['policy'],now=clock)
    need(current['policy']['expires_at'] > clock, 'current_authorized_policy_expired')
    target = {key:validate_shape(load(proposal[field]),definition,schema)
              for key,field,definition in (
                  ('configuration','configuration','runtimeConfiguration'),
                  ('policy','policy','runtimePolicy'),
                  ('review_template','review_template','runtimeReviewTemplate'),
                  ('state','target_state','runtimeState'),
                  ('selection','target_selection','runtimeSelections'))}
    normalized_config = copy.deepcopy(target['configuration'])
    for key in ('source_head','source_sha256','owner_intake_policy','native_review_template'):
        normalized_config[key] = current['configuration'][key]
    if normalized_config.get('native_harness_boundaries') != current['configuration'].get('native_harness_boundaries'):
        normalized_config['native_harness_boundaries'] = current['configuration'].get('native_harness_boundaries',{})
    need(normalized_config == current['configuration'], 'configuration_authority_preserved')
    normalized_template = copy.deepcopy(target['review_template'])
    for key in ('source_head','source_sha256'):
        normalized_template[key] = current['review_template'][key]
    need(normalized_template == current['review_template'], 'review_template_authority_preserved')
    for values, source, refs in ((current,operation['baseline'],
            {key:envelope['authorised_payload'] for key,envelope in runtime_facts.items()}),
            (target,operation['target'],dict(policy=proposal['policy'],review_template=proposal['review_template']))):
        cfg,policy,template = (values[key] for key in ('configuration','policy','review_template'))
        need(cfg['owner'] == policy['owner'] == template['owner'] == operation['owner']
             and cfg['source_head'] == policy['source_head'] == template['source_head'] == source['head']
             and cfg['source_sha256'] == template['source_sha256'], 'actual_runtime_source_owner')
        need(cfg['owner_intake_policy']['sha256'] == refs['policy']['sha256']
             and cfg['native_review_template']['sha256'] == refs['review_template']['sha256'], 'runtime_policy_template_refs')
        need(cfg['installation_sha256'] == template['installation_sha256'], 'actual_template_installation')
        if 'delivery_tail' in policy:
            need(policy['delivery_tail']['review_template_sha256'] == refs['review_template']['sha256']
                 and policy['delivery_tail']['source_head'] == source['head'], 'actual_tail_template_bytes')
    platform = validate_shape(load(proposal['publisher_patch']),'publisherPlatformConfiguration',schema)
    need(platform['sourceHead'] == operation['target']['head'] and platform['logicalOwner'] == operation['owner'],
         'direct_platform_target_owner_source')
    header = validate_shape(load(proposal['selected_header']),'selectedHeader',schema)
    need(header['owner'] == operation['owner'] and header['project_scope'] == operation['project_scope']
         and header['baseline'] == operation['baseline'] and header['target'] == operation['target']
         and header['current_configuration'] == runtime_facts['configuration']['observed']
         and header['current_state'] == runtime_facts['state']['observed']
         and header['current_selection'] == runtime_facts['selection']['observed']
         and header['target_state'] == proposal['target_state']
         and header['target_selection'] == proposal['target_selection'], 'actual_header_graph_refs')
    # Whole actual before state/selection are read only for exact preservation.
    # They do not grant authority and are never replaced by the independent
    # authorized V1 declarations. Observed config/policy/template stay opaque.
    before_state = validate_shape(record(pinned_raw(header['current_state'])),'runtimeState',schema)
    before_selection = validate_shape(record(pinned_raw(header['current_selection'])),'runtimeSelections',schema)
    need(before_state['config_sha256'] == runtime_facts['configuration']['observed']['sha256']
         and target['state']['config_sha256'] == proposal['configuration']['sha256'], 'actual_whole_state_configuration_pin')
    identities = {}
    for original in facts['original_units']:
        if original['identifier'] not in header['selected_identifiers']:
            continue
        identity = validate_shape(load(original['identityRef']),'unitIdentity',schema)
        # The actual fixed semantic actor recomputes this fingerprint from its
        # named reader. A pinned identity descriptor is not execution evidence.
        pinned_raw(identity['evidence'])
        identities[original['identifier']] = identity
        # Original task Source7 and native handoff source are distinct purposes.
        # The semantic actor independently checks actual original task readers.
        original_source=load(original['sourceRef'])
        need(type(original_source) is dict and set(original_source)=={
            'repository','head','tree','branch','checkout','accepted','ref'}
            and type(original_source['repository']) is str and original_source['repository']
            and all(type(original_source[key]) is str and re.fullmatch('[0-9a-f]{40}',original_source[key])
                    for key in ('head','tree'))
            and type(original_source['branch']) is str and original_source['branch']
            and type(original_source['checkout']) is str, 'original_source_seven_fields')
        metadata_path(original_source['checkout'])
        need(original_source['accepted'] is None or type(original_source['accepted']) is dict,
             'original_source_optional_provenance')
        if original_source['ref'] is not None:reference(original_source['ref'])
    header_result = verify_selected_header(header,before_state=before_state,target_state=target['state'],
        before_selection=before_selection,target_selection=target['selection'],original_units=facts['original_units'],unit_identities=identities,
        before_config=current['configuration'],target_config=target['configuration'])
    authority_result = retain_authority(current['policy'],target['policy'],
                                        current['configuration'],target['configuration'])
    pinned_raw(header['review'])
    for original in facts['original_units']:
        if original['identifier'] not in header['selected_identifiers']:
            continue
        for key in ('sourceRef','identityRef','original_qualification','original_attempt'):
            ref = reference(original[key]); raw = read_actual(ref['path'])
            need(digest(raw) == ref['sha256'], 'original_evidence_identity_pin')
    return dict(operation=operation,phase=phase,facts=facts,proposal=proposal,package=package,
                acceptance=acceptance,current=current,target=target,publisher_platform=platform,runtime_facts=runtime_facts,
                header=header,header_invariants=header_result,authority_invariants=authority_result,
                disposition='inspected-V1-graph-not-admission-or-actor-proof')



# Fixed stdlib Root/actor transport implementation. Never import application modules in Root.
STATE = "/var/lib/offmenu-publisher"
SERVICE = "offmenu-stokowski-current.service"

@dataclass(frozen=True)
class NativeAdoptionGuard:
    """Trusted owner capability, supplied out of band, never decoded from JSON.

    Root qualifies the accepted package/runtime and selects these exact pins.
    The child executes maintained application code only after dropping to UID1000.
    """
    operation: dict
    phase: dict
    owner: str
    project_scope: dict
    baseline: dict
    target: dict
    python: dict
    source_root: str
    source_files: dict
    record_ids: tuple

_GUARD_CHILD = '''import hashlib,json,pathlib,runpy,sys
root=pathlib.Path(sys.argv[1]); pins=json.loads(sys.argv[2])
for name,pin in pins.items():
    if hashlib.sha256((root/name).read_bytes()).hexdigest()!=pin:
        raise SystemExit('guard_source_drift')
script=root/'tools/delivery/native_adoption_operator.py'
sys.path.insert(0,str(script.parent))
sys.argv=[str(script),*sys.argv[3:]]
runpy.run_path(str(script),run_name='__main__')
'''

_GUARD_MECHANISMS = {
    'assets': 'native_adoption_assets.py',
    'publisher_observer': 'native_adoption_publisher_observer.py',
    'consumer_validator': 'native_adoption_consumer_validator.py',
    'validation_settings': 'native_adoption_validation_settings.py',
    'sealer': 'native_adoption_sealer.py',
    'operator': 'native_adoption_operator.py',
    'upgrade': 'native_harness_upgrade.py',
    'contract_impact': 'contract_impact.py',
}

def _guard_require(value, reason):
    if not value:
        raise ValueError(reason)

def _guard_sha(value):
    _guard_require(type(value) is str and re.fullmatch('[0-9a-f]{64}', value), 'guard_sha256')

def _guard_digest(value):
    raw = (json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=True, allow_nan=False) + '\n').encode()
    _guard_require(len(raw) <= 262144, 'guard_admission_bound')
    return hashlib.sha256(raw).hexdigest()

def _guard_record(raw):
    _guard_require(type(raw) is bytes and len(raw) <= 262144, 'guard_output_bound')
    def pairs(items):
        result = {}
        for key, value in items:
            _guard_require(key not in result, 'guard_duplicate_json_key')
            result[key] = value
        return result
    return json.loads(raw, object_pairs_hook=pairs,
        parse_constant=lambda _: _guard_require(False, 'guard_nonfinite_json'))

def _guard_raw(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        _guard_require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1
            and 0 <= before.st_size <= 16*1024*1024, 'guard_bounded_regular')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            raw = stream.read(16*1024*1024 + 1)
        after = os.fstat(fd)
        _guard_require(len(raw) == before.st_size and
            (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns) ==
            (after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns),
            'guard_artifact_changed')
        return raw
    finally:
        os.close(fd)

def _guard_ref(ref):
    _guard_require(type(ref) is dict and set(ref) == {'path', 'sha256'}, 'guard_reference')
    _guard_sha(ref['sha256'])
    path = Path(ref['path'])
    _guard_require(path.is_absolute() and '\\' not in ref['path']
            and all(part not in ('.', '..') for part in ref['path'].split('/'))
            and not path.is_relative_to('/etc/offmenu-publisher'), 'guard_metadata_path')
    _guard_require(path == path.resolve(), 'guard_canonical_metadata')
    return path

def _guard_protected(ref):
    """Stdlib custody and byte checks only; no maintained code import by Root."""
    path = _guard_ref(ref)
    for entry in (path, *path.parents):
        info = entry.lstat()
        _guard_require(info.st_uid == 0 and not info.st_mode & 0o022
                and not stat.S_ISLNK(info.st_mode), 'guard_root_custody')
        _guard_require(not any(key.startswith('system.posix_acl_') for key in os.listxattr(entry)),
                'guard_acl')
    raw = _guard_raw(path)
    _guard_require(hashlib.sha256(raw).hexdigest() == ref['sha256'], 'guard_artifact_drift')
    return raw

def _guard_preflight(guard, expected_sha256):
    _guard_require(type(guard) is NativeAdoptionGuard, 'native_adoption_guard_required')
    _guard_sha(expected_sha256)
    _guard_require(_guard_digest(asdict(guard)) == expected_sha256, 'native_adoption_guard_admission')
    _guard_require(os.getuid() == os.geteuid() == 0, 'native_adoption_guard_root_transport')
    operation = _guard_record(_guard_protected(guard.operation))
    for ref in (guard.phase, guard.python):
        _guard_protected(ref)
    source = _guard_ref(dict(path=guard.source_root, sha256='0'*64))
    _guard_require(type(guard.source_files) is dict and guard.source_files
            and 'tools/delivery/native_adoption_operator.py' in guard.source_files
            and 'tools/delivery/contract_impact.py' in guard.source_files,
            'guard_approved_source_closure')
    _guard_require(type(operation) is dict and type(operation.get('version')) is int
            and operation['version'] == 1 and operation.get('kind') == 'native-adoption-operation-v1'
            and type(operation.get('mechanism_pins')) is dict
            and set(operation['mechanism_pins']) == set(_GUARD_MECHANISMS), 'guard_operation_mechanisms')
    for key in ('owner','project_scope','baseline','target'):
        _guard_require(operation.get(key) == getattr(guard,key), 'guard_input_binding')
    for name, filename in _GUARD_MECHANISMS.items():
        _guard_sha(operation['mechanism_pins'][name])
        _guard_require(guard.source_files.get('tools/delivery/'+filename)
                == operation['mechanism_pins'][name], 'guard_mechanism_source_binding')
    phase = _guard_record(_guard_protected(guard.phase))
    _guard_require(phase.get('kind') == 'native-adoption-phase-v1' and phase.get('operation') == guard.operation,
                   'guard_phase_operation')
    _guard_require(type(guard.record_ids) is tuple and len(guard.record_ids) <= 128
            and (guard.record_ids or phase.get('phase') in ('prepare','baseline','prepared','installed','validate','intake','reconcile'))
            and len(guard.record_ids) == len(set(guard.record_ids)), 'guard_selected_records')
    for key in guard.record_ids:
        _guard_require(type(key) is str and re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}', key), 'guard_record_id')
    total = 0
    for name, pin in guard.source_files.items():
        _guard_require(type(name) is str and not Path(name).is_absolute()
                and all(part not in ('.', '..') for part in name.split('/')),
                'guard_source_member')
        total += len(_guard_protected(dict(path=str(source / name), sha256=pin)))
        _guard_require(total <= 64 * 1024 * 1024, 'guard_source_bound')
    return operation, source

def native_adoption_guard(guard, expected_sha256):
    """Fresh fixed-actor automatic detection before effects and under locks.

    This function cannot select a callback, arbitrary argv, user, or application
    module to import in Root. An absent/failed/ambiguous child is a refusal.
    """
    operation, source = _guard_preflight(guard, expected_sha256)
    effect_phase = _guard_record(_guard_protected(guard.phase))
    _guard_require(effect_phase.get('phase') == 'apply' and effect_phase.get('operation') == guard.operation,
                   'actual_effect_phase_required')
    args = ['/usr/bin/setpriv', '--reuid=1000', '--regid=1000', '--clear-groups',
            guard.python['path'], '-I', '-B', '-c', _GUARD_CHILD,
            str(source), json.dumps(guard.source_files, sort_keys=True),
            '--operation', guard.operation['path'], '--sha256', guard.operation['sha256'],
            '--phase', guard.phase['path'], '--phase-sha256', guard.phase['sha256']]
    for key in guard.record_ids:
        args.extend(('--record-id', key))
    result = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, timeout=120, check=False,
                            cwd='/', env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'})
    _guard_require(result.returncode == 0 and len(result.stdout) <= 262144
            and not result.stderr, 'native_adoption_guard_child_refused')
    value = _guard_record(result.stdout)
    _guard_require(type(value) is dict and set(value) == {
        'version', 'kind', 'operation', 'phase', 'uid', 'baseline', 'target',
        'owner', 'project_scope', 'proof'} and type(value['version']) is int
        and value['version'] == 1 and value['kind'] == 'native-adoption-impact-guard-v1'
        and type(value['uid']) is int and value['uid'] == 1000, 'guard_child_shape')
    for key in ('operation', 'phase', 'owner', 'project_scope', 'baseline', 'target'):
        _guard_require(value[key] == getattr(guard, key), 'guard_child_binding')
    _guard_require(type(value['proof']) is dict and set(value['proof']) == {
        'detection_sha256', 'assessment_sha256', 'receipt_sha256', 'selected', 'records'},
        'guard_detection_proof')
    for key in ('detection_sha256', 'assessment_sha256', 'receipt_sha256'):
        _guard_sha(value['proof'][key])
    selected = value['proof']['selected']
    _guard_require(type(selected) is list and selected == list(guard.record_ids)
            and set(value['proof']['records']) == set(selected), 'guard_selected_readback')
    for pin in value['proof']['records'].values():
        _guard_sha(pin)
    return value

_PUBLISHER_CHILD = "import hashlib,json,pathlib,runpy,sys\nroot=pathlib.Path(sys.argv[1]); pins=json.loads(sys.argv[2])\nfor name,pin in pins.items():\n    if hashlib.sha256((root/name).read_bytes()).hexdigest()!=pin:\n        raise SystemExit('publisher_source_drift')\nscript=pathlib.Path(sys.argv[3])/'native_adoption_publisher_observer.py'\nsys.path.insert(0,str(script.parent)); sys.argv=[str(script)]\nrunpy.run_path(str(script),run_name='__main__')\n"

def _actor_sibling_directory(operation, guard, role):
    _guard_require(role in ('publisher','consumer'),'fixed_actor_sibling_role')
    package = _guard_record(_guard_protected(operation['source_package']))
    _guard_require(package['locations']['prepared_source_root'] == guard.source_root,
                   'actor_package_source_root')
    directory = _guard_ref(dict(path=package['locations'][role+'_sibling_directory'],sha256='0'*64))
    names = ('native_adoption_publisher_observer.py','native_adoption_assets.py') if role == 'publisher' else (
        'native_adoption_consumer_validator.py','native_adoption_validation_settings.py')
    for name in names:
        pin = guard.source_files['tools/delivery/'+name]
        _guard_protected(dict(path=str(directory/name),sha256=pin))
    return directory

def _publisher_provenance_ref(ref):
    """Opaque hash provenance only: never resolve, stat or read this path."""
    _guard_require(type(ref) is dict and set(ref) == {'path','sha256'}, 'publisher_provenance_reference')
    _guard_sha(ref['sha256'])
    value=ref['path']
    _guard_require(type(value) is str and 0 < len(value) <= 4096
        and '\\' not in value and not any(ord(character) < 32 for character in value),
        'publisher_provenance_lexical_path')
    path=Path(value)
    _guard_require(path.is_absolute() and str(path) == value
        and all(part not in ('.','..') for part in value.split('/')), 'publisher_provenance_lexical_path')
    return ref


def publisher_sample_transport(guard, expected_sha256):
    """Actual Root wire/raw-stdout hash domains, never Root facts from JSON.

    Return exact actor bytes and independently measured Root transport facts.
    Final proof composition must use the separately frozen sample/final schema;
    this function does not relabel the sample or manufacture kernel evidence.
    """
    operation, source = _guard_preflight(guard, expected_sha256)
    phase = _guard_record(_guard_protected(guard.phase))
    _guard_require(phase.get('kind') == 'native-adoption-phase-v1' and type(phase.get('version')) is int and phase['version'] == 1
        and phase.get('operation') == guard.operation
        and phase.get('phase') in ('baseline','prepared','installed'), 'publisher_observation_phase')
    payload = (json.dumps(dict(operation_ref=guard.operation, phase_ref=guard.phase),
        sort_keys=True,separators=(',', ':'),ensure_ascii=True,allow_nan=False)+'\n').encode('utf-8')
    siblings = _actor_sibling_directory(operation,guard,'publisher')
    args = ['/usr/bin/setpriv','--reuid=984','--regid=976','--clear-groups',
        guard.python['path'],'-I','-B','-c',_PUBLISHER_CHILD,str(source),
        json.dumps(guard.source_files,sort_keys=True),str(siblings)]
    process = subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
        cwd='/',env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
    try:
        raw_sample, errors = process.communicate(input=payload,timeout=120)
    except subprocess.TimeoutExpired:
        process.kill()  # Only this just-created fixed read-only helper, never a job.
        process.communicate(timeout=10)
        raise ValueError('publisher_actual_actor_timeout') from None
    _guard_require(process.returncode == 0 and type(process.pid) is int and process.pid > 0
        and len(raw_sample) <= 262144 and not errors, 'publisher_actual_actor_refused')
    sample = _guard_record(raw_sample)
    stage = phase['phase']; epoch = operation['baseline' if stage == 'baseline' else 'target']
    _guard_require(type(sample) is dict and type(sample.get('version')) is int and sample['version'] == 1
        and sample.get('kind') == 'native-adoption-publisher-sample-v1'
        and sample.get('operation') == guard.operation and sample.get('phase') == guard.phase and sample.get('stage') == stage
        and sample.get('source') == epoch and sample.get('actor') == dict(uid=984,gid=976),
        'publisher_sample_actual_binding')
    _guard_require(not set(sample).intersection(('transport','root_actor_uid','evidence_sha256')),
                   'publisher_sample_cannot_claim_root_transport')
    _guard_require(set(sample) == {'version','kind','operation','phase','stage','actor','source','observed_at',
        'controller_configuration','publisher_configuration_sha256','publisher_closure_sha256','module_pins',
        'dependency_pins','public_view','checks','publisher_project_ids','owner_python_sha256',
        'publisher_policy_provenance'}, 'publisher_closed_sample_fields')
    for key in ('publisher_configuration_sha256','publisher_closure_sha256'):
        _guard_sha(sample[key])
    _guard_ref(sample['controller_configuration'])
    provenance = sample['publisher_policy_provenance']
    role,mode = ('before','current-sealed-policy') if stage == 'baseline' else (
        ('target','candidate-approved-public-spec') if stage == 'prepared' else ('target','current-sealed-policy'))
    _guard_require(type(provenance) is dict and set(provenance) == {'source_ref','phase','source_role','mode'}
        and provenance['phase'] == stage and provenance['source_role'] == role and provenance['mode'] == mode,
        'publisher_actual_policy_provenance')
    _publisher_provenance_ref(provenance['source_ref'])
    _guard_require(type(sample.get('publisher_project_ids')) is list and sample['publisher_project_ids']
        and all(type(project) is str and re.fullmatch(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}',project)
            and project != '00000000-0000-0000-0000-000000000000' for project in sample['publisher_project_ids'])
        and len(sample['publisher_project_ids']) == len(set(sample['publisher_project_ids'])),
        'publisher_measured_project_ids_required')
    _guard_sha(sample.get('owner_python_sha256'))
    # No enclosing proof is in either hash domain. Whitespace/newline bytes are
    # preserved exactly; no parse/re-encoding of stdout before hashing or return.
    transport = dict(root_actor_uid=os.getuid(),process_pid=process.pid,exit_code=process.returncode,
        submitted_payload_sha256=hashlib.sha256(payload).hexdigest(),
        evidence_sha256=hashlib.sha256(raw_sample).hexdigest())
    return raw_sample, transport

def _root_evidence_bytes(directory, label, raw):
    """Create-only Root evidence with exact bytes; never a private P body."""
    _guard_require(os.getuid() == os.geteuid() == 0 and label in (
        'publisher-sample','publisher-observation','publisher-stage','kernel-before','kernel-after',
        'python-sample','python-transport','python-proof','runtime-sample','runtime-transport',
        'runtime-proof','runtime-binding','runtime-git','runtime-imports','runtime-current-work',
        'publisher-before-source','publisher-before-closure','original-capture-sample','original-capture-transport',
        'install-manifest','install-prepare-transport','original-intake-baseline','consumer-seven','consumer-intake',
        'kernel-proof-before','kernel-proof-after','kernel-leases-before','kernel-leases-after','runtime-before',
        'quiescent-state','installed-state','quiescent-cut'),
        'fixed_root_evidence_role')
    directory = _guard_ref(dict(path=str(directory),sha256='0'*64))
    for entry in (directory,*directory.parents):
        info = entry.lstat()
        _guard_require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022
            and not any(key.startswith('system.posix_acl_') for key in os.listxattr(entry)), 'root_evidence_directory_custody')
    pin = hashlib.sha256(raw).hexdigest(); path = directory/(label+'-'+pin+'.json')
    ref = dict(path=str(path),sha256=pin)
    if path.exists():
        _guard_protected(ref)
        return ref
    fd = os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o444)
    try:
        os.fchown(fd,0,0); os.fchmod(fd,0o444)
        with os.fdopen(fd,'wb',closefd=False) as stream:
            stream.write(raw); stream.flush()
        os.fsync(fd)
    finally:
        os.close(fd)
    parent = os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        os.fsync(parent)
    finally:
        os.close(parent)
    _guard_require(_guard_protected(ref) == raw, 'exact_root_evidence_readback')
    return ref

def capture_publisher_observation(guard, expected_sha256):
    """Compose distinct V1 sample/final records from actual Root transport.

    Actor bytes remain immutable and byte-exact. Final producer/clock/PID/exit
    and hash facts are measured here; actor metadata is copied without invention.
    """
    operation, _ = _guard_preflight(guard, expected_sha256)
    package = _guard_record(_guard_protected(operation['source_package']))
    namespace = operation['artifact_namespace']
    name = namespace['operation_directory']
    _guard_require(type(name) is str and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}',name)
        and name not in ('.','..'), 'evidence_operation_namespace')
    staged = Path(namespace['root'])/name
    _guard_require(str(staged) == package['locations']['artifact_root'], 'exact_artifact_namespace')
    directory = Path(namespace['root'])
    raw, transport = publisher_sample_transport(guard, expected_sha256)
    sample = _guard_record(raw)
    sample_ref = _root_evidence_bytes(directory,'publisher-sample',raw)
    observed_at = time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())
    final = dict(version=1,kind='native-adoption-publisher-observation-v1',operation=guard.operation,
        phase=guard.phase,stage=sample['stage'],source=sample['source'],observed_at=observed_at,
        actor=dict(uid=os.getuid()),sample=sample_ref,transport=transport,
        publisher_project_ids=sample['publisher_project_ids'],owner_python_sha256=sample['owner_python_sha256'],
        publisher_policy_provenance=sample['publisher_policy_provenance'])
    final_raw = (json.dumps(final,sort_keys=True,separators=(',', ':'),ensure_ascii=True,allow_nan=False)+'\n').encode()
    final_ref = _root_evidence_bytes(directory,'publisher-observation',final_raw)
    stage = dict(version=1,kind='native-adoption-stage-proof-v1',operation=guard.operation,
        stage=sample['stage'],actor=dict(role='root',uid=os.getuid(),gid=os.getgid()),source=sample['source'],
        observed_at=observed_at,current_facts=operation['current_facts'],evidence=final_ref,read_only=True)
    stage_raw = (json.dumps(stage,sort_keys=True,separators=(',', ':'),ensure_ascii=True,allow_nan=False)+'\n').encode()
    stage_ref = _root_evidence_bytes(directory,'publisher-stage',stage_raw)
    return dict(sample=sample_ref,observation=final_ref,stage=stage_ref)

_CONSUMER_CHILD = "import hashlib,json,pathlib,runpy,sys\nroot=pathlib.Path(sys.argv[1]); pins=json.loads(sys.argv[2])\nfor name,pin in pins.items():\n    if hashlib.sha256((root/name).read_bytes()).hexdigest()!=pin:\n        raise SystemExit('consumer_source_drift')\nscript=pathlib.Path(sys.argv[3])/'native_adoption_consumer_validator.py'\nsys.path.insert(0,str(script.parent)); sys.argv=[str(script)]\nrunpy.run_path(str(script),run_name='__main__')\n"

def consumer_transport(guard, expected_sha256):
    """Fixed canonical two-Ref stdin; mode and unit come from sealed phase.

    This never picks the first original unit or makes a missing generation.
    Actual identity/category/intake/generation verification is the named fixed
    consumer implementation, not a claim made by this transport JSON reader.
    """
    operation, source = _guard_preflight(guard, expected_sha256)
    phase = _guard_record(_guard_protected(guard.phase))
    _guard_require(type(phase.get('version')) is int and phase['version'] == 1
        and phase.get('kind') == 'native-adoption-phase-v1' and phase.get('operation') == guard.operation
        and phase.get('phase') in ('validate','intake'), 'consumer_fixed_phase_mode')
    proofs = phase.get('proofs')
    _guard_require(type(proofs) is dict and 'consumer_settings' in proofs, 'consumer_settings_ref_required')
    _guard_protected(proofs['consumer_settings'])
    selected = None
    if phase['phase'] == 'intake':
        _guard_require('selected_original_unit' in proofs, 'selected_original_unit_required')
        selected = _guard_record(_guard_protected(proofs['selected_original_unit']))
        facts = _guard_record(_guard_protected(operation['current_facts']))
        _guard_require(facts.get('owner') == operation['owner']
            and facts.get('project_scope') == operation['project_scope']
            and type(facts.get('original_units')) is list
            and sum(unit == selected for unit in facts['original_units']) == 1,
                       'exact_selected_original_unit')
        generation = selected.get('generation')
        _guard_require(type(generation) is str and re.fullmatch('[0-9a-f]{64}',generation)
            and generation != '0'*64, 'retained_intake_generation_required')
    payload = (json.dumps(dict(operation_ref=guard.operation,phase_ref=guard.phase),
        sort_keys=True,separators=(',', ':'),ensure_ascii=True,allow_nan=False)+'\n').encode('utf-8')
    siblings = _actor_sibling_directory(operation,guard,'consumer')
    result = subprocess.run(['/usr/bin/setpriv','--reuid=1000','--regid=1000','--clear-groups',
        guard.python['path'],'-I','-B','-c',_CONSUMER_CHILD,str(source),
        json.dumps(guard.source_files,sort_keys=True),str(siblings)],input=payload,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
        timeout=120,check=False,cwd='/',env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
    _guard_require(result.returncode == 0 and len(result.stdout) <= 262144 and not result.stderr,
                   'consumer_actual_actor_refused')
    value = _guard_record(result.stdout)
    expected_kind = ('native-adoption-original-intake-proof-v1' if phase['phase'] == 'intake'
                     else 'actual-seven-consumer-validation-v1')
    _guard_require(type(value) is dict and type(value.get('version')) is int and value['version'] == 1
        and value.get('kind') == expected_kind and value.get('operation') == guard.operation,
        'consumer_actual_operation_kind')
    if selected is not None:
        _guard_require(value.get('original_unit') == selected and value.get('actor') == dict(uid=1000)
            and value.get('read_only') is True and value.get('no_replay') is True
            and value.get('no_input_rewrite') is True, 'consumer_original_intake_binding')
    return result.stdout

_KERNEL_PROC = Path('/proc')

_KERNEL_CGROUP = Path('/sys/fs/cgroup')

def root_kernel_observation(guard, expected_sha256, held_locks, *, mutable_data=None):
    """Fresh actual kernel/lease/process facts, independent of child assertions.

    Existing lock FDs stay held by the owner. This neither stops/starts a service
    nor mutates a lease, retries work, or treats JSON as Root/kernel evidence.
    The caller preserves the returned raw observation before composing V1 proof.
    """
    operation, source = _guard_preflight(guard, expected_sha256)
    started = time.monotonic()
    package = _guard_record(_guard_protected(operation['source_package']))
    runtime = _guard_ref(dict(path=package['locations']['installed_runtime_root'],sha256='0'*64))
    installed_source = _guard_ref(dict(path=package['locations']['installed_source_root'],sha256='0'*64))
    paths = (runtime.parent/'coordinator.lock',runtime/'coordinator.lock',
             Path(STATE)/'integration/repository-owner.lock')
    names = ('shared-root-coordinator','runtime-coordinator','publisher-repository')
    _guard_require(type(held_locks) is tuple and len(held_locks) == 3, 'three_actual_lock_fds_required')
    def locks():
        rows = []
        for index,(fd,path,name) in enumerate(zip(held_locks,paths,names)):
            _guard_require(type(fd) is int and fd > 2 and path == path.resolve(), 'actual_lock_fd_path')
            actual, declared = os.fstat(fd), path.lstat()
            application_lock=mutable_data is not None and index<2
            if application_lock:
                _,qualified=mutable_data.read(path)
                _guard_require((actual.st_dev,actual.st_ino)==(qualified['device'],qualified['inode']), 'actual_lock_identity')
                _guard_require(actual.st_uid==declared.st_uid==1000 and actual.st_gid==declared.st_gid==1000
                    and stat.S_IMODE(actual.st_mode)==stat.S_IMODE(declared.st_mode)==qualified['mode'],
                    'actual_application_lock_owner_mode')
            else:
                _guard_require(actual.st_uid==declared.st_uid==0 and not actual.st_mode&0o022,
                               'actual_lock_identity')
            _guard_require(stat.S_ISREG(actual.st_mode) and actual.st_nlink == declared.st_nlink == 1
                and (actual.st_dev,actual.st_ino) == (declared.st_dev,declared.st_ino), 'actual_lock_identity')
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            rows.append(dict(name=name,path=str(path),device=actual.st_dev,inode=actual.st_ino,uid=actual.st_uid))
        return rows
    before_locks = locks()
    result = subprocess.run(['/usr/bin/systemctl','show',SERVICE,
        '--property=MainPID,ActiveState,SubState,ControlGroup'],stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=10,check=False,
        cwd='/',env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
    _guard_require(result.returncode == 0 and len(result.stdout) <= 65536, 'actual_service_observation')
    service = dict(line.split('=',1) for line in result.stdout.decode().splitlines())
    _guard_require({key:service.get(key) for key in ('MainPID','ActiveState','SubState')}
        == dict(MainPID='0',ActiveState='inactive',SubState='dead'), 'actual_service_not_stopped')
    cgroup = service.get('ControlGroup') or '/system.slice/'+SERVICE
    _guard_require(cgroup.startswith('/') and all(part not in ('.','..') for part in cgroup.split('/')),
                   'actual_cgroup_path')
    group = _KERNEL_CGROUP/cgroup.lstrip('/')
    group_pids = []
    if group.exists():
        _guard_require(group == group.resolve() and group.is_relative_to(_KERNEL_CGROUP), 'actual_cgroup_custody')
        files = list(group.rglob('cgroup.procs')); _guard_require(len(files) <= 256, 'bounded_cgroup_readback')
        for path in files:
            raw = _guard_raw(path); _guard_require(len(raw) <= 65536, 'bounded_cgroup_pids')
            group_pids.extend(int(pid) for pid in raw.split())
    _guard_require(not group_pids, 'actual_cgroup_children_active')
    capacity = _guard_record(mutable_data.read(runtime/'capacity-policy.json')[0] if mutable_data is not None else _guard_raw(runtime/'capacity-policy.json'))
    database = _guard_ref(dict(path=str(Path(capacity['symphony']['pool_path'])/'state.sqlite'),sha256='0'*64))
    database_info = database.lstat()
    _guard_require(stat.S_ISREG(database_info.st_mode) and database_info.st_nlink == 1,
                   'existing_actual_pool_required')
    with sqlite3.connect(database.as_uri()+'?mode=ro',uri=True,timeout=2) as connection:
        rows = connection.execute('SELECT id,status FROM leases ORDER BY id').fetchmany(10001)
    _guard_require(len(rows) <= 10000 and all(row[1] in ('finished','failed') for row in rows), 'actual_pool_inflight_or_unknown')
    prefixes = (str(installed_source/'tools/delivery')+'/', '/opt/offmenu-publisher/tools/delivery/',
                str(source/'tools/delivery')+'/', str(runtime)+'/')
    actor_roots = tuple(str(Path(package['locations'][key])) for key in
        ('publisher_sibling_directory','consumer_sibling_directory','prepared_runtime_root'))+(str(source),)
    owned = []
    for process in _KERNEL_PROC.iterdir():
        if not process.name.isdecimal():
            continue
        try:
            if process.stat().st_uid not in (984,1000):
                continue
            raw = (process/'cmdline').read_bytes()
            _guard_require(len(raw) <= 262144, 'bounded_process_argv')
            arguments = raw.split(b'\0')
            belongs = any(any(arg.startswith(prefix.encode()) for prefix in prefixes)
                or any(arg == root.encode() or arg.startswith((root+'/').encode()) for root in actor_roots)
                for arg in arguments)
            if process.stat().st_uid == 1000:
                cwd = Path(os.readlink(process/'cwd'))
                belongs = belongs or cwd.is_relative_to(runtime)
            if belongs:
                owned.append(int(process.name))
        except FileNotFoundError:
            continue
        except PermissionError:
            raise ValueError('actual_process_observation_incomplete') from None
    _guard_require(not owned and locks() == before_locks and time.monotonic()-started < 30,
                   'actual_descendants_locks_or_freshness')
    return dict(actor_uid=os.getuid(),observed_at=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
        locks=before_locks,inflight=0,children_gone=True,
        actual_service=service,cgroup_path=str(group),cgroup_pids=group_pids,
        pool_path=str(database),lease_status_sha256=hashlib.sha256(json.dumps(rows,
            sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest(),owned_pids=owned)



_CURRENT_CONFIG = Path('/etc/offmenu-stokowski-current/current.json')
_CURRENT_BINDING = Path('/etc/offmenu-stokowski-current/binding.json')
_OWNER_PYTHON = Path('/opt/offmenu-stokowski-current/venv/bin/python')


def _root_context(operation_ref, phase_ref):
    need(os.getuid() == os.geteuid() == 0, 'Root_standalone_program_only')
    operation = validate_operation(record(_guard_protected(operation_ref)))
    phase = v1(record(_guard_protected(phase_ref)),'native-adoption-phase-v1',
               ('version','kind','operation','phase','proofs'))
    need(phase['operation'] == operation_ref, 'Root_same_operation_phase')
    package = v1(record(_guard_protected(operation['source_package'])),'native-adoption-source-package-v1')
    acceptance = v1(record(_guard_protected(operation['source_acceptance'])),'native-adoption-source-acceptance-v1')
    need(acceptance['decision'] == 'accepted-source-only' and acceptance['owner'] == operation['owner']
        and acceptance['project_scope'] == operation['project_scope'] and acceptance['source'] == operation['target']
        and acceptance['source_package'] == operation['source_package'], 'Root_actual_source_acceptance')
    _guard_protected(acceptance['author_result']); _guard_protected(acceptance['independent_review'])
    own = dict(path=str(Path(__file__).resolve()),sha256=operation['mechanism_pins']['operator'])
    _guard_protected(own)
    binding=record(read_actual(_CURRENT_BINDING,protected=True))
    need(set(binding)=={'schema','runtime','config_sha256','catalog_sha256','source_root','python_sha256'}
         and binding['schema']=='protected-current-owner-v1'
         and binding['runtime']==package['locations']['installed_runtime_root']
         and binding['source_root']==package['locations']['installed_source_root'], 'Root_fixed_current_owner_scope')
    binary=read_actual(_OWNER_PYTHON,protected=True)
    python_ref=dict(path=str(_OWNER_PYTHON),sha256=digest(binary))
    need(python_ref['sha256']==binding['python_sha256'], 'Root_fixed_owner_python_bytes')
    if 'python' in phase['proofs']:
        python = v1(record(_guard_protected(phase['proofs']['python'])),'native-adoption-python-proof-v1')
        need(python['operation'] == operation_ref and python['isolation_flags'] == ['-I','-B']
             and python['executable']==python_ref, 'Root_actual_python_reference')
    else:
        need(phase['phase'] in ('prepare','reconcile'), 'Root_effect_python_proof_required')
    selected=()
    if 'pre_effect_alignment' in phase['proofs']:
        alignment = v1(record(_guard_protected(phase['proofs']['pre_effect_alignment'])),
                       'native-adoption-impact-guard-v1')
        need(alignment['operation'] == operation_ref and alignment['uid'] == 1000
            and alignment['baseline'] == operation['baseline'] and alignment['target'] == operation['target']
            and alignment['owner'] == operation['owner'] and alignment['project_scope'] == operation['project_scope'],
            'Root_selected_alignment_binding')
        selected=tuple(alignment['proof']['selected'])
    else:
        need(phase['phase'] in ('prepare','reconcile'), 'Root_effect_selection_authority_required')
    cap = NativeAdoptionGuard(operation=operation_ref,phase=phase_ref,owner=operation['owner'],
        project_scope=operation['project_scope'],baseline=operation['baseline'],target=operation['target'],
        python=python_ref,source_root=package['locations']['prepared_source_root'],
        source_files=package['files'],record_ids=selected)
    pin = _guard_digest(asdict(cap)); _guard_preflight(cap,pin)
    directory = Path(operation['artifact_namespace']['root'])
    staged = directory/operation['artifact_namespace']['operation_directory']
    need(str(staged) == package['locations']['artifact_root'], 'Root_operation_artifact_namespace')
    proposal = v1(record(_guard_protected(operation['target_proposal'])),'native-adoption-target-proposal-v1')
    need(proposal['operation_id'] == operation['operation_id'] and proposal['current_facts'] == operation['current_facts']
        and proposal['baseline'] == operation['baseline'] and proposal['target'] == operation['target'], 'Root_target_proposal_binding')
    return dict(operation=operation,phase=phase,package=package,proposal=proposal,
                guard=cap,guard_pin=pin,directory=directory,staging_directory=staged)



def _root_directory(path):
    path = metadata_path(path)
    need(path == path.resolve(), 'Root_canonical_directory')
    for entry in (path,*path.parents):
        info = entry.lstat()
        need(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022
             and not any(key.startswith('system.posix_acl_') for key in os.listxattr(entry)), 'Root_directory_custody')
    return path


def _root_store(context, name, value):
    """The one existing operation namespace; create-only facts and fences."""
    need(os.getuid() == os.geteuid() == 0, 'Root_store_only')
    fixed = {'attempt.json','manifest.json','prepared.json','installed.json','activated.json','intake-phase.json','hold.json'}
    need(name in fixed or re.fullmatch(r'phase-(prepare|baseline|prepared|installed|validate|intake|apply)-[0-9a-f]{64}\.json',name),
         'fixed_operation_evidence_name')
    directory = _root_directory(context['directory']); path = _root_operation_path(context,name)
    raw = wire(value)+b'\n'
    mode = 0o400 if name in ('attempt.json','hold.json') else 0o444
    fd = os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode)
    try:
        os.fchown(fd,0,0); os.fchmod(fd,mode)
        with os.fdopen(fd,'wb',closefd=False) as stream:
            stream.write(raw); stream.flush()
        os.fsync(fd)
    finally:
        os.close(fd)
    parent = os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        os.fsync(parent)
    finally:
        os.close(parent)
    ref = dict(path=str(path),sha256=digest(raw)); need(_guard_protected(ref) == raw,'Root_evidence_readback')
    return ref


def _root_operation_path(context, name):
    # Fixed Root outputs share the declared operation namespace, outside its
    # frozen staged child. Operation prefix prevents cross-operation fences.
    return context['directory']/(context['operation']['operation_id']+'-'+name)


def _root_phase(context, purpose, *, proofs=None, fixed_name=None):
    need(purpose in ('prepare','baseline','prepared','installed','validate','intake','apply'), 'fixed_Root_phase_purpose')
    value = dict(version=1,kind='native-adoption-phase-v1',operation=context['guard'].operation,
                 phase=purpose,proofs=dict(context['phase']['proofs']) if proofs is None else proofs)
    name = fixed_name or ('phase-'+purpose+'-'+fingerprint(value)+'.json')
    path = _root_operation_path(context,name)
    if os.path.lexists(path):
        ref = dict(path=str(path),sha256=digest(wire(value)+b'\n'))
        _guard_protected(ref)
        return ref
    return _root_store(context,name,value)


def _root_cap_for_phase(context, phase_ref):
    values = asdict(context['guard']); values['phase'] = phase_ref
    cap = NativeAdoptionGuard(**values)
    return cap,_guard_digest(asdict(cap))


def _root_inspection(context):
    cap = context['guard']; _guard_preflight(cap,context['guard_pin'])
    # This same pinned file runs in the actual UID1000 actor. Application and
    # jsonschema imports cannot occur in the Root interpreter running -S.
    args = ['/usr/bin/setpriv','--reuid=1000','--regid=1000','--clear-groups',cap.python['path'],'-I','-B',
        str(Path(__file__).resolve()),'--operation-ref',wire(cap.operation).decode(),
        '--phase-ref',wire(cap.phase).decode(),'--inspect']
    result = subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
        timeout=120,check=False,cwd='/',env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
    need(result.returncode == 0 and len(result.stdout) <= LIMIT and not result.stderr,'actual_UID1000_inspection_refused')
    graph = record(result.stdout)
    need(graph['operation'] == context['operation'] and graph['phase'] == context['phase']
         and graph['disposition'] == 'inspected-V1-graph-not-admission-or-actor-proof', 'actual_inspected_graph_binding')
    return graph


def _root_build_settings(context, phase_ref):
    cap,pin = _root_cap_for_phase(context,phase_ref); _guard_preflight(cap,pin)
    sibling = _actor_sibling_directory(context['operation'],cap,'consumer')
    script = sibling/'native_adoption_validation_settings.py'
    args = ['/usr/bin/setpriv','--reuid=1000','--regid=1000','--clear-groups',cap.python['path'],'-I','-B',str(script),
            '--operation-ref',wire(cap.operation).decode(),'--phase-ref',wire(cap.phase).decode()]
    result = subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
        timeout=120,check=False,cwd='/',env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
    need(result.returncode == 0 and len(result.stdout) <= 262144 and not result.stderr,'actual_settings_actor_refused')
    settings = v1(record(result.stdout),'native-adoption-consumer-settings-v1')
    need(settings['operation'] == cap.operation and settings['source_package'] == context['operation']['source_package'],
         'actual_settings_operation_binding')
    directory = _root_directory(context['directory'])
    path = directory/('consumer-settings-'+digest(result.stdout)+'.json')
    # Exact actual output bytes are retained; no conversion or reference rewrite.
    if not path.exists():
        fd = os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o444)
        try:
            os.fchown(fd,0,0);os.fchmod(fd,0o444)
            with os.fdopen(fd,'wb',closefd=False) as stream:stream.write(result.stdout);stream.flush()
            os.fsync(fd)
        finally:os.close(fd)
        parent=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:os.fsync(parent)
        finally:os.close(parent)
    ref = dict(path=str(path),sha256=digest(result.stdout)); _guard_protected(ref)
    return ref


def _root_fresh(context, observed_at):
    facts = record(_guard_protected(context['operation']['current_facts']))
    envelope = record(_guard_protected(facts['policy']))
    policy = record(_guard_protected(envelope['authorised_payload']))
    now=datetime.now(timezone.utc).timestamp()
    need(type(policy['expires_at']) in (int,float) and policy['expires_at']>now, 'Root_current_authority_expired')
    return fresh_observation(observed_at,facts['proof_freshness'],policy,
                             now=now)


def _root_selection_observation(value):
    need(type(value) is dict and set(value)=={'purpose','authority','original_identity','original_source',
         'observer_source','context_source','readers'}
         and value['purpose'] in ('metadata-recovery','current-context-validation'), 'Root_selection_observation_shape')
    for key in ('authority','original_identity','original_source'):reference(value[key])
    epoch(value['observer_source']);source=value['context_source']
    need(type(source) is dict and set(source)=={'head','source_sha256'}
         and ((source['head'] is None and source['source_sha256'] is None) or (
             type(source['head']) is str and re.fullmatch('[0-9a-f]{40}',source['head'])
             and type(source['source_sha256']) is str and re.fullmatch('[0-9a-f]{64}',source['source_sha256']))),
         'Root_selection_context_source')
    readers=value['readers']
    need(type(readers) is dict and set(readers)=={'selection','context','unit'}, 'Root_selection_reader_scope')
    for result in readers.values():
        need(type(result) is dict and set(result)=={'outcome','reason'}
             and result['outcome'] in ('returned','held','not-executed')
             and ((result['outcome']=='held' and type(result['reason']) is str and result['reason'])
                  or (result['outcome']!='held' and result['reason'] is None)), 'Root_selection_reader_outcome')
    return value


def _root_probe(context, phase_ref, mode):
    """Run one fixed UID1000 measurement, retaining exact wire and stdout domains."""
    need(mode in ('python','runtime'), 'Root_finite_probe_mode')
    cap,pin = _root_cap_for_phase(context,phase_ref)
    operation,_ = _guard_preflight(cap,pin)
    phase = v1(record(_guard_protected(phase_ref)), 'native-adoption-phase-v1')
    need(phase['operation'] == cap.operation and phase['phase'] in ('baseline','prepared','installed'),
         'Root_probe_stage_phase')
    sibling = _actor_sibling_directory(operation,cap,'consumer')
    payload = wire(dict(operation_ref=cap.operation,phase_ref=phase_ref))+b'\n'
    args = ['/usr/bin/setpriv','--reuid=1000','--regid=1000','--clear-groups',
        cap.python['path'],'-I','-B',str(sibling/'native_adoption_validation_settings.py'),'--probe-'+mode]
    process = subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
        cwd='/',env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
    try:
        raw,errors = process.communicate(input=payload,timeout=120)
    except subprocess.TimeoutExpired:
        process.kill();process.communicate(timeout=10)
        raise Refused('Root_probe_actual_actor_timeout') from None
    need(process.returncode == 0 and type(process.pid) is int and process.pid > 0
         and len(raw) <= 1048576 and not errors, 'Root_probe_actual_actor_refused')
    sample = record(raw)
    common = {'version','kind','operation','actor','observed_at'}
    fields = {'executable','prefix','base_prefix','version_info','isolation_flags','dependency_pins','runtime_root'} if mode == 'python' else {
        'stage','configuration','source','source_root','runtime_root','install_root','python','binding_observation',
        'binding_value','git_evidence','import_closure','full_state','selections','selected_records',
        'selection_measurements','state_before_sha256','state_after_sha256','mode','apis'}
    need(type(sample) is dict and set(sample) == common|fields and type(sample['version']) is int
         and sample['version'] == 1 and sample['kind'] == 'native-adoption-'+mode+'-sample-v1'
         and sample['operation'] == cap.operation and sample['actor'] == dict(role='consumer',uid=1000,gid=1000),
         'Root_probe_closed_actual_sample')
    _root_fresh(context,sample['observed_at'])
    runtime = context['package']['locations'][('prepared' if phase['phase'] == 'prepared' else 'installed')+'_runtime_root']
    need(sample['runtime_root'] == runtime, 'Root_probe_actual_runtime_root')
    if mode == 'python':
        need(sample['executable'] == cap.python and sample['isolation_flags'] == ['-I','-B'],
             'Root_probe_actual_python_pin')
        _guard_protected(sample['executable'])
    else:
        stage = phase['phase']; epoch = operation['baseline' if stage == 'baseline' else 'target']
        proposal = context['proposal'];header = record(_guard_protected(proposal['selected_header']))
        configuration = header['current_configuration'] if stage == 'baseline' else proposal['configuration']
        state = header['current_state'] if stage == 'baseline' else proposal['target_state']
        if stage == 'installed':
            need('kernel_before' in phase['proofs'], 'Root_installed_requires_quiescent_cut')
            state = _root_cut_state(context,phase['proofs']['kernel_before'],stage)
        elif stage == 'baseline' and 'kernel_before' in phase['proofs']:
            state = _root_cut_state(context,phase['proofs']['kernel_before'],stage)
        root = context['package']['locations'][('prepared' if stage == 'prepared' else 'installed')+'_source_root']
        need(sample['stage'] == stage and sample['source'] == epoch and sample['configuration'] == configuration
             and sample['source_root'] == root and sample['python'] == phase['proofs'].get('python')
             and sample['full_state'] == state and sample['state_before_sha256'] == sample['state_after_sha256'] == state['sha256'],
             'Root_probe_actual_runtime_binding')
        selection = header['current_selection'] if stage == 'baseline' else proposal['target_selection']
        need(sample['selections'] == selection, 'Root_probe_actual_selections_reference')
        selected_records = record(_guard_protected(sample['selections']))
        need(sample['selected_records'] == selected_records and type(selected_records) is dict
             and set(selected_records) == set(header['selected_identifiers'])
             and type(sample['selection_measurements']) is dict
             and set(sample['selection_measurements']) == set(selected_records), 'Root_probe_selected_record_scope')
        rows = {row['identifier']:row for row in header['rows']}
        need(set(rows) == set(selected_records), 'Root_probe_selected_header_scope')
        facts=record(_guard_protected(operation['current_facts']))
        declared=facts['semantic_consumers'][5]
        need(declared['id']==CONSUMERS[5][0] and declared['role']==CONSUMERS[5][1], 'Root_selection_declaration_slot')
        expected=(declared['current']['recovery']['selected_readback'] if stage=='baseline' else
                  declared['required']['recovery']['selected_readback'][stage])
        need(type(expected) is dict and set(expected)==set(selected_records), 'Root_selection_declaration_scope')
        for name,selected in selected_records.items():
            witness = sample['selection_measurements'][name]
            need(type(witness) is dict and set(witness) == {'record_fingerprint','reader','observed','observation'}
                 and witness['record_fingerprint'] == fingerprint(selected)
                 == rows[name]['before_fingerprint' if stage == 'baseline' else 'after_fingerprint'],
                 'Root_probe_selected_record_measurement')
            observation=_root_selection_observation(witness['observation'])
            unit=[unit for unit in facts['original_units'] if unit['identifier']==name]
            need(len(unit)==1 and observation==_root_selection_observation(expected[name])
                 and observation['authority']==facts['authority'] and observation['observer_source']==epoch
                 and observation['original_identity']==unit[0]['identityRef']
                 and observation['original_source']==unit[0]['sourceRef'], 'Root_selection_declared_provenance')
            if stage == 'prepared':
                need(witness['reader'] == 'prepared-target-selection-bytes' and witness['observed']==selection
                     and all(result==dict(outcome='not-executed',reason=None) for result in observation['readers'].values()),
                     'Root_probe_prepared_selection_reader')
            else:
                need(witness['reader'] == 'CurrentWork.readonly-selected-context-unit',
                     'Root_probe_actual_selection_reader')
                observed = witness['observed']
                need(record(pinned_raw(observed,protected=False)) == selected, 'Root_probe_actual_selection_bytes')
        need(sample['mode'] == ('prepared-static-only' if stage == 'prepared' else 'actual-current-work')
             and sample['apis'] == ([] if stage == 'prepared' else [
                 'stokowski_adapter.CurrentWork(read_only=True)','CurrentWork.guard()','stokowski_adapter.current_config']),
             'Root_probe_actual_reader_mode')
        need(record(_guard_protected(sample['binding_observation'])) == sample['binding_value'],
             'Root_probe_actual_binding_bytes')
        need(sample['git_evidence']['source'] == epoch and sample['git_evidence']['source_root'] == root
             and sample['import_closure']['source'] == epoch, 'Root_probe_actual_source_measurements')
    transport = dict(root_actor_uid=os.getuid(),process_pid=process.pid,exit_code=process.returncode,
        submitted_payload_sha256=digest(payload),evidence_sha256=digest(raw))
    return sample,raw,transport


def _root_seal_probe(context, phase_ref, mode):
    """Seal measured records, without a future phase Ref or self hash."""
    sample,raw,transport = _root_probe(context,phase_ref,mode)
    directory = context['directory']
    evidence = _root_evidence_bytes(directory,mode+'-sample',raw)
    _root_evidence_bytes(directory,mode+'-transport',wire(transport)+b'\n')
    if mode == 'python':
        proof = dict(sample)
        proof.update(kind='native-adoption-python-proof-v1',evidence=evidence)
    else:
        refs = {key:_root_evidence_bytes(directory,'runtime-'+label,wire(sample[key])+b'\n')
                for key,label in (('binding_value','binding'),('git_evidence','git'),('import_closure','imports'))}
        keys = ('version','operation','stage','actor','observed_at','configuration','source',
                'source_root','runtime_root','install_root','python')
        proof = {key:sample[key] for key in keys}
        readback = {key:sample[key] for key in ('version','operation','stage','observed_at',
            'configuration','full_state','selections','source','mode','apis')}
        readback.update(kind='native-adoption-current-work-readback-v1',actor=dict(uid=sample['actor']['uid']),evidence=evidence)
        readback_ref = _root_evidence_bytes(directory,'runtime-current-work',wire(readback)+b'\n')
        proof.update(kind='native-adoption-runtime-proof-v1',binding=refs['binding_value'],
                     git_evidence=refs['git_evidence'],import_closure=refs['import_closure'],evidence=readback_ref)
    return _root_evidence_bytes(directory,mode+'-proof',wire(proof)+b'\n')


def _root_replace_platform(context, locks, before_evidence_ref):
    """Exact existing-slot child contract; original durable intent precedes spawn."""
    need(context['phase']['phase'] == 'apply', 'Root_platform_apply_only')
    attempt = v1(record(read_actual(_root_operation_path(context,'attempt.json'),protected=True)),
                 'native-adoption-attempt-v1')
    need(attempt['operation'] == context['guard'].operation and attempt['phase'] == context['guard'].phase,
         'Root_original_platform_effect_intent')
    need(attempt['publisher_before'] == before_evidence_ref
         and attempt['publisher_target'] == context['proposal']['publisher_patch'], 'Root_original_platform_intent_pins')
    need(len(locks) == 3 and len(set(locks)) == 3 and all(type(fd) is int and fd > 2 for fd in locks),
         'Root_exact_inherited_lock_FDs')
    old = _guard_protected(before_evidence_ref)
    need(Path(before_evidence_ref['path']).parent == Path(context['package']['locations']['artifact_root']),
         'Root_platform_before_same_namespace')
    _root_boundary(context,locks)
    source = Path(context['guard'].source_root)
    relative = 'tools/delivery/protected_publisher_install.py'
    _guard_protected(dict(path=str(source/relative),sha256=context['package']['files'][relative]))
    payload = wire(dict(operation_ref=context['guard'].operation,phase_ref=context['guard'].phase,
        expected_before_sha256=digest(old),before_evidence_ref=before_evidence_ref,lock_fds=list(locks)))+b'\n'
    result = subprocess.run([context['guard'].python['path'],'-I','-S','-B',str(source/relative),'--replace-platform-slot'],
        input=payload,stdout=subprocess.PIPE,stderr=subprocess.PIPE,pass_fds=tuple(locks),
        timeout=120,check=False,cwd='/',env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
    need(result.returncode == 0 and len(result.stdout) <= 4096 and not result.stderr, 'Root_platform_child_outcome_held')
    value = record(result.stdout)
    need(type(value) is dict and set(value) == {'status','effects','sha256'}
         and type(value['effects']) is bool and value['sha256'] == context['proposal']['publisher_patch']['sha256']
         and (value['status'],value['effects']) in (('platform-slot-replaced',True),('already-target-readonly',False)),
         'Root_platform_child_closed_result')
    return value


def _root_prepared_binding(context, python_ref):
    """Materialize only approved target binding DATA, never an installed proof."""
    need(os.getuid() == os.geteuid() == 0, 'Root_prepared_binding_only')
    locations = context['package']['locations']
    directory = _root_directory(locations['prepared_runtime_root'])
    configuration = record(_guard_protected(context['proposal']['configuration']))
    current,_ = _root_bound_runtime(context)
    python=v1(record(_guard_protected(python_ref)),'native-adoption-python-proof-v1')
    need(python['operation']==context['guard'].operation and python['actor']==dict(role='consumer',uid=1000,gid=1000)
         and python['runtime_root']==locations['prepared_runtime_root'] and python['executable']==context['guard'].python,
         'Root_prepared_binding_actual_python')
    _root_fresh(context,python['observed_at'])
    catalog = _root_data_slot(context,configuration['catalog'],'catalog')[0]
    need(digest(catalog) == current['catalog_sha256']
         and python['executable']['sha256'] == current['python_sha256'], 'Root_nonrelocating_binding_dependencies')
    value = dict(schema='protected-current-owner-v1',runtime=locations['installed_runtime_root'],
        config_sha256=context['proposal']['configuration']['sha256'],catalog_sha256=digest(catalog),
        source_root=locations['installed_source_root'],python_sha256=python['executable']['sha256'])
    raw = wire(value)+b'\n';path = directory/'binding.json'
    if os.path.lexists(path):
        # Earlier preparation is observations only. Never overwrite/recover it.
        need(read_actual(path,protected=True) == raw, 'Root_existing_prepared_binding_drift')
    else:
        _root_atomic_file(context,path,raw,uid=0,gid=0,mode=0o444,create=True)
    return dict(path=str(path),sha256=digest(raw))


class _BoundMutableData:
    """Finite application DATA, never trusted Root code or arbitrary paths.

    Directory FDs anchor each access; all ancestor identities are retained and
    revalidated. User ancestry is treated as mutable, not granted Root custody.
    The constructor is internal; production authority comes only from the fixed
    protected binding and Root-approved direct current configuration below.
    """
    def __init__(self, runtime, global_root, *, forbidden=()):
        self.runtime=metadata_path(runtime);self.global_root=metadata_path(global_root)
        need(self.global_root != Path('/') and self.runtime.is_relative_to(self.global_root)
             and self.runtime!=self.global_root, 'Root_data_bound_runtime_scope')
        self.forbidden=tuple(metadata_path(path) for path in forbidden)
        self.slots={};self.directories={};self.before_hashes={}
        self.allow(self.runtime/'current-owner.json','state')

    def allow(self, path, purpose):
        path=metadata_path(path)
        need(purpose in ('state','selection','review_template','policy','catalog','capacity','original-observation','lock'), 'Root_data_finite_purpose')
        need(path.is_relative_to(self.global_root) and path!=self.global_root
             and not any(path==root or path.is_relative_to(root) for root in self.forbidden), 'Root_data_path_scope')
        need(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}',path.name), 'Root_data_fixed_basename')
        if purpose=='state':need(path==self.runtime/'current-owner.json','Root_data_state_basename')
        if purpose=='capacity':need(path==self.runtime/'capacity-policy.json','Root_data_capacity_basename')
        if purpose=='selection':need(path.suffix=='.json' and path.name!='current-owner.json','Root_data_selection_basename')
        if purpose=='original-observation':need(path.name in _STOP_RECORDS,'Root_data_original_basename')
        if purpose=='lock':need(path in (self.runtime.parent/'coordinator.lock',self.runtime/'coordinator.lock'),
                                'Root_data_lock_basename')
        need(path not in self.slots or self.slots[path]==purpose,'Root_data_purpose_alias')
        self.slots[path]=purpose
        return path

    @staticmethod
    def attributes(fd):
        values={key:os.getxattr(fd,key) for key in os.listxattr(fd)}
        need(not any(key.startswith('system.posix_acl_') for key in values),'Root_data_ACL')
        need('security.capability' not in values and not any(key.startswith('trusted.') for key in values),
             'Root_data_privileged_attribute')
        return values

    def directory_identity(self, fd):
        info=os.fstat(fd)
        need(stat.S_ISDIR(info.st_mode), 'Root_data_directory_metadata')
        return (info.st_dev,info.st_ino,info.st_uid,info.st_gid,stat.S_IMODE(info.st_mode),
                tuple(sorted((key,digest(value)) for key,value in self.attributes(fd).items())))

    @contextmanager
    def parent(self, path, *, write=False):
        path=metadata_path(path)
        need(path in self.slots and (not write or self.slots[path] in ('state','selection','review_template','policy')), 'Root_data_unapproved_access')
        fds=[];links=[]
        try:
            fd=os.open('/',os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);fds.append(fd)
            current=Path('/')
            for part in path.parent.parts[1:]:
                child=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
                links.append((fd,part,child));fds.append(child);fd=child;current=current/part
                identity=self.directory_identity(fd)
                if current==self.global_root or current.is_relative_to(self.global_root):
                    need(identity[2] in (0,1000) and identity[3] in (0,1000) and not identity[4]&0o002,
                         'Root_data_directory_permission')
                need(current not in self.directories or self.directories[current]==identity,
                     'Root_data_namespace_changed')
                self.directories.setdefault(current,identity)
            def verify():
                for parent,name,child in links:
                    actual=os.stat(name,dir_fd=parent,follow_symlinks=False);opened=os.fstat(child)
                    need(stat.S_ISDIR(actual.st_mode) and (actual.st_dev,actual.st_ino)==(opened.st_dev,opened.st_ino),
                         'Root_data_namespace_changed')
                cursor=Path('/')
                for (_,name,child) in links:
                    cursor=cursor/name
                    need(self.directory_identity(child)==self.directories[cursor], 'Root_data_namespace_changed')
            verify()
            yield fd,path.name,verify
            verify()
        finally:
            for fd in reversed(fds):os.close(fd)

    def read_at(self, parent, name, path, *, lock=False):
        fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent)
        try:
            before=os.fstat(fd);attrs=self.attributes(fd)
            need(stat.S_ISREG(before.st_mode) and before.st_nlink==1 and before.st_uid in (0,1000)
                 and before.st_gid in (0,1000) and not before.st_mode&(0o111|(0o002 if lock else 0o022))
                 and before.st_size<=LIMIT, 'Root_data_file_metadata')
            if lock:need((before.st_uid,before.st_gid)==(1000,1000)
                         and stat.S_IMODE(before.st_mode) in (0o600,0o664),'Root_data_application_lock_owner_mode')
            with os.fdopen(fd,'rb',closefd=False) as stream:raw=stream.read(LIMIT+1)
            after=os.fstat(fd);named=os.stat(name,dir_fd=parent,follow_symlinks=False)
            keys=('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')
            need(len(raw)==before.st_size and all(getattr(before,k)==getattr(after,k)==getattr(named,k) for k in keys)
                 and attrs==self.attributes(fd), 'Root_data_file_changed')
            metadata=dict(reference=dict(path=str(path),sha256=digest(raw)),uid=after.st_uid,gid=after.st_gid,
                mode=stat.S_IMODE(after.st_mode),device=after.st_dev,inode=after.st_ino,
                attribute_pins={key:digest(value) for key,value in attrs.items()})
            return raw,metadata,attrs
        finally:os.close(fd)

    def read(self, path):
        path=metadata_path(path)
        with self.parent(path) as (parent,name,verify):
            raw,metadata,_=self.read_at(parent,name,path,lock=self.slots[path]=='lock');verify()
            if self.slots[path]=='capacity':
                need(digest(raw)==self.capacity_sha256,'Root_data_capacity_pin')
            return raw,metadata

    def open_lock(self, path):
        path=self.allow(path,'lock');fd=None
        try:
            with self.parent(path) as (parent,name,verify):
                _,metadata,_=self.read_at(parent,name,path,lock=True)
                fd=os.open(name,os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent)
                info=os.fstat(fd)
                need((info.st_dev,info.st_ino)==(metadata['device'],metadata['inode']), 'Root_data_lock_changed')
                fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);verify()
            return fd
        except BaseException:
            if fd is not None:os.close(fd)
            raise

    @contextmanager
    def mutation_exclusion(self, parent, name, path, metadata):
        original=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent)
        previous=signal.pthread_sigmask(signal.SIG_BLOCK,{signal.SIGIO});attempted=False
        try:
            need(len(list(Path('/proc/self/task').iterdir()))==1
                 and signal.SIGIO not in signal.sigpending(),'Root_data_lease_signal_context')
            info=os.fstat(original)
            need((info.st_dev,info.st_ino)==(metadata['device'],metadata['inode']),
                 'Root_data_full_CAS')
            # A permission check alone cannot exclude a previously opened
            # writable handle/mapping. Linux refuses this lease in that case;
            # unsupported filesystems also HOLD, never fall back to flock.
            attempted=True
            try:fcntl.fcntl(original,fcntl.F_SETLEASE,fcntl.F_RDLCK)
            except OSError:raise Refused('Root_data_kernel_lease_unproved') from None
            # No asynchronous handler or process-global signal policy. Poll
            # the kernel's break-pending state at each boundary instead.
            fcntl.fcntl(original,fcntl.F_SETOWN,0)
            def verify():
                need(fcntl.fcntl(original,fcntl.F_GETLEASE)==fcntl.F_RDLCK,
                     'Root_data_write_lease_changed')
            verify()
            yield verify
            verify()
        finally:
            os.close(original)
            if attempted:signal.sigtimedwait({signal.SIGIO},0)
            signal.pthread_sigmask(signal.SIG_SETMASK,previous)

    def private_capture_custody(self, fd):
        info=os.fstat(fd)
        need(stat.S_ISDIR(info.st_mode) and info.st_uid==0 and stat.S_IMODE(info.st_mode)==0o700,
             'Root_data_private_capture_custody')
        self.attributes(fd)

    @contextmanager
    def capture_directory(self, context, path):
        # One finite create-only child inside the EXISTING Root operation
        # namespace. UID1000 prestate/candidate ownership is retained, while
        # this private directory prevents unprivileged pathname access.
        root=_root_directory(context['directory'])
        parent=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        child=None
        try:
            name=context['operation']['operation_id']+'-data-'+digest(str(path).encode())
            os.mkdir(name,0o700,dir_fd=parent)
            child=os.open(name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=parent)
            self.private_capture_custody(child);os.fsync(parent)
            yield child
        finally:
            if child is not None:os.close(child)
            os.close(parent)

    @staticmethod
    def rename_no_replace(source, name, target, destination):
        # Linux conditional namespace operation, not a content-CAS assertion.
        function=getattr(ctypes.CDLL(None,use_errno=True),'renameat2',None)
        need(function is not None,'Root_data_create_only_rename_unavailable')
        function.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint]
        function.restype=ctypes.c_int
        if function(source,os.fsencode(name),target,os.fsencode(destination),1)!=0:
            raise OSError(ctypes.get_errno(),'Root DATA create-only rename held')
        os.fsync(source);os.fsync(target)

    def replace(self, context, path, raw, *, uid,gid,mode,before,expected_metadata):
        need(os.getuid()==os.geteuid()==0, 'Root_data_writer_only')
        path=metadata_path(path)
        need(type(raw) is bytes and len(raw)<=LIMIT and expected_metadata is not None,
             'Root_data_full_CAS_required')
        with self.parent(path,write=True) as (parent,name,verify):
            old,metadata,attrs=self.read_at(parent,name,path)
            need(metadata==expected_metadata and digest(old)==before
                 and (uid,gid,mode)==(metadata['uid'],metadata['gid'],metadata['mode']), 'Root_data_full_CAS')
            with self.mutation_exclusion(parent,name,path,metadata) as excluded:
                # Re-read AFTER acquiring the kernel exclusion, not just before.
                need(self.read_at(parent,name,path)[1]==metadata, 'Root_data_full_CAS')
                with self.capture_directory(context,path) as capture:
                    fd=os.open('candidate.json',os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=capture)
                    try:
                        with os.fdopen(fd,'wb',closefd=False) as stream:stream.write(raw);stream.flush()
                        os.fchown(fd,uid,gid);os.fchmod(fd,mode)
                        for key,value in attrs.items():os.setxattr(fd,key,value)
                        os.fsync(fd);sealed=os.fstat(fd)
                        verify();excluded()
                        need(self.read_at(parent,name,path)[1]==metadata,'Root_data_full_CAS')
                        # Capture the ACTUAL named prestate without discarding
                        # it. A last-interval substitution is retained here and
                        # causes HOLD; never overwrite it with candidate bytes.
                        self.rename_no_replace(parent,name,capture,'original.json')
                        verify();excluded()
                        captured,captured_metadata,_=self.read_at(capture,'original.json',path)
                        need(captured==old and captured_metadata==metadata,'Root_data_captured_prestate_changed')
                        named=os.stat('candidate.json',dir_fd=capture,follow_symlinks=False)
                        need(stat.S_ISREG(named.st_mode) and named.st_nlink==sealed.st_nlink==1
                             and (named.st_dev,named.st_ino)==(sealed.st_dev,sealed.st_ino),'Root_data_temporary_substituted')
                        excluded();verify()
                        # A concurrent creation during the deliberate absence
                        # window wins: EEXIST holds with all three data versions
                        # retained. No rollback, repair, replay or overwrite.
                        self.rename_no_replace(capture,'candidate.json',parent,name)
                        verify();excluded()
                        observed,installed,actual_attrs=self.read_at(parent,name,path)
                        need(observed==raw and (installed['device'],installed['inode'])==(sealed.st_dev,sealed.st_ino)
                             and (installed['uid'],installed['gid'],installed['mode'])==(uid,gid,mode)
                             and actual_attrs==attrs,'Root_data_exact_readback')
                    finally:os.close(fd)


def _root_mutable(context):
    """Only the actual fixed Root binding plus approved direct current data.

    Old configuration observations remain opaque. No caller-supplied path or
    JSON capability creates permission; this is reached only inside Root's
    qualified existing operation and retains binding/source nonrelocation.
    """
    need(os.getuid()==os.geteuid()==0,'Root_data_authority_only')
    binding=record(read_actual(_CURRENT_BINDING,protected=True));locations=context['package']['locations']
    need(set(binding)=={'schema','runtime','config_sha256','catalog_sha256','source_root','python_sha256'}
         and binding['schema']=='protected-current-owner-v1'
         and binding['runtime']==locations['installed_runtime_root']
         and binding['source_root']==locations['installed_source_root'], 'Root_runtime_or_source_relocation_held')
    if '_mutable_data' not in context:
        facts=record(_guard_protected(context['operation']['current_facts']))
        envelope=record(_guard_protected(facts['configuration']))
        need(envelope['kind']=='native-adoption-runtime-facts-v1' and envelope['payload_type']=='configuration'
             and envelope['source']==context['operation']['baseline']
             and envelope['authority']==facts['authority'], 'Root_data_direct_current_authority')
        cfg=record(_guard_protected(envelope['authorised_payload']))
        forbidden=[locations[key] for key in ('prepared_source_root','installed_source_root','artifact_root',
            'root_directory','publisher_sibling_directory','consumer_sibling_directory') if key in locations]
        scope=_BoundMutableData(binding['runtime'],cfg['runtime_root'],forbidden=forbidden)
        scope.allow(cfg['catalog'],'catalog')
        scope.allow(Path(binding['runtime'])/'capacity-policy.json','capacity')
        for cfg_ref,state_ref in ((envelope['authorised_payload'],record(_guard_protected(context['proposal']['selected_header']))['current_state']),
                                  (context['proposal']['configuration'],context['proposal']['target_state'])):
            declared=record(_guard_protected(cfg_ref));state=record(_guard_protected(state_ref))
            header=record(_guard_protected(context['proposal']['selected_header']))
            for key,purpose in (('owner_intake_policy','policy'),('native_review_template','review_template')):
                if key in declared:
                    ref=reference(declared[key])
                    if Path(ref['path']).is_relative_to(scope.global_root):scope.allow(ref['path'],purpose)
            for identifier in header['selected_identifiers']:
                ref=declared.get('native_harness_boundaries',{}).get(identifier)
                if ref is None:ref=state['tasks'][identifier]['native_publication']['selection']
                scope.allow(reference(ref)['path'],'selection')
        initial=record(_guard_protected(record(_guard_protected(context['proposal']['selected_header']))['current_state']))
        for issue,entry in initial.get('references',{}).items():
            need(type(issue) is str and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}',issue),'Root_data_original_issue')
            for name in _STOP_RECORDS:scope.allow(metadata_path(entry['runtime'])/'attempts'/issue/name,'original-observation')
        scope.catalog_sha256=binding['catalog_sha256']
        scope.capacity_sha256=cfg['policy_sha256']
        for key,fact_name in (('owner_intake_policy','policy'),('native_review_template','review_template')):
            if key in cfg and Path(cfg[key]['path']) in scope.slots:
                fact=record(_guard_protected(facts[fact_name]))
                need(fact['payload_type']==('review-template' if fact_name=='review_template' else fact_name),
                     'Root_data_observed_fact_purpose')
                scope.before_hashes[Path(cfg[key]['path'])]=reference(fact['observed'])['sha256']
        for identifier in header['selected_identifiers']:
            ref=cfg.get('native_harness_boundaries',{}).get(identifier)
            if ref is None:ref=initial['tasks'][identifier]['native_publication']['selection']
            scope.before_hashes[Path(ref['path'])]=reference(ref)['sha256']
        scope.allow(scope.runtime.parent/'coordinator.lock','lock');scope.allow(scope.runtime/'coordinator.lock','lock')
        context['_mutable_data']=scope
    scope=context['_mutable_data']
    need(type(scope) is _BoundMutableData and str(scope.runtime)==binding['runtime']
         and scope.catalog_sha256==binding['catalog_sha256'], 'Root_data_binding_changed')
    return scope


def _root_data_slot(context,path,purpose):
    scope=_root_mutable(context);path=metadata_path(path)
    need(scope.slots.get(path)==purpose,'Root_data_unapproved_access')
    result=scope.read(path)
    if purpose=='catalog':need(digest(result[0])==scope.catalog_sha256,'Root_data_catalog_binding')
    return result


def _root_existing_slot(path, *, protected):
    """Read actual bytes and kernel metadata; this grants no write permission."""
    path = metadata_path(path)
    _root_directory(path.parent)
    before = path.lstat()
    raw = read_actual(path,protected=protected)
    after = path.lstat()
    keys = ('st_dev','st_ino','st_uid','st_gid','st_mode','st_nlink','st_size','st_mtime_ns','st_ctime_ns')
    need(all(getattr(before,key) == getattr(after,key) for key in keys)
         and stat.S_ISREG(after.st_mode) and after.st_nlink == 1, 'Root_actual_slot_metadata_drift')
    return raw,dict(reference=dict(path=str(path),sha256=digest(raw)),uid=after.st_uid,gid=after.st_gid,
        mode=stat.S_IMODE(after.st_mode),device=after.st_dev,inode=after.st_ino,
        attribute_pins={name:digest(os.getxattr(path,name)) for name in os.listxattr(path)})


def _root_bound_runtime(context):
    """Nonrelocating scope comes from the actual fixed protected owner binding."""
    need(os.getuid() == os.geteuid() == 0, 'Root_actual_binding_only')
    raw,metadata = _root_existing_slot(_CURRENT_BINDING,protected=True)
    binding = record(raw)
    names = {'schema','runtime','config_sha256','catalog_sha256','source_root','python_sha256'}
    need(type(binding) is dict and set(binding) == names and binding['schema'] == 'protected-current-owner-v1',
         'Root_actual_six_field_owner_binding')
    locations = context['package']['locations']
    need(binding['runtime'] == locations['installed_runtime_root']
         and binding['source_root'] == locations['installed_source_root'], 'Root_runtime_or_source_relocation_held')
    _root_mutable(context);_root_directory(binding['source_root'])
    raw_config,config_metadata = _root_existing_slot(_CURRENT_CONFIG,protected=True)
    header = record(_guard_protected(context['proposal']['selected_header']))
    need(digest(raw_config) == binding['config_sha256'] == header['current_configuration']['sha256'],
         'Root_actual_current_configuration_binding')
    return binding,dict(binding=metadata,configuration=config_metadata)


def _root_install_destinations(context, target_binding_ref):
    """Observe approved slots; never derive paths from byte-source snapshots.

    This is not the pending owner129 install manifest or permission to write.
    UID/GID/mode below are measured existing metadata, not proposed defaults.
    """
    current,observed = _root_bound_runtime(context)
    proposal = context['proposal'];configuration = record(_guard_protected(proposal['configuration']))
    target_binding = record(_guard_protected(reference(target_binding_ref)))
    expected = dict(current,config_sha256=proposal['configuration']['sha256'])
    catalog = _root_data_slot(context,configuration['catalog'],'catalog')[0]
    need(digest(catalog) == current['catalog_sha256'] and context['guard'].python['sha256'] == current['python_sha256']
         and target_binding == expected, 'Root_explicit_target_binding_data')
    header = record(_guard_protected(proposal['selected_header']))
    state_path = metadata_path(current['runtime'])/'current-owner.json'
    raw_state,state_metadata = _root_data_slot(context,state_path,'state')
    need(digest(raw_state) == header['current_state']['sha256'], 'Root_actual_current_state_binding')
    slots = dict(configuration=dict(source=proposal['configuration'],destination=dict(path=str(_CURRENT_CONFIG),
        sha256=proposal['configuration']['sha256']),before=observed['configuration']),
        binding=dict(source=target_binding_ref,destination=dict(path=str(_CURRENT_BINDING),sha256=target_binding_ref['sha256']),
            before=observed['binding']),
        state=dict(source=proposal['target_state'],destination=dict(path=str(state_path),
            sha256=proposal['target_state']['sha256']),before=state_metadata))
    for name,key in (('policy','owner_intake_policy'),('review_template','native_review_template')):
        destination = reference(configuration[key]);source = reference(proposal[name])
        need(destination['sha256'] == source['sha256'], 'Root_direct_runtime_destination_hash')
        _guard_protected(source)
        slots[name] = dict(source=source,destination=destination)
    target_state = record(_guard_protected(proposal['target_state']))
    selections = record(_guard_protected(proposal['target_selection']))
    need(set(selections) == set(header['selected_identifiers']), 'Root_selected_destination_scope')
    selected = {}
    for identifier in header['selected_identifiers']:
        destination = configuration.get('native_harness_boundaries',{}).get(identifier)
        if destination is None:
            destination = target_state['tasks'][identifier]['native_publication']['selection']
        # Individual byte SOURCE is deliberately absent until approved readset /
        # sealed staged bytes establish it. Never serialize this body as a source.
        selected[identifier] = reference(destination)
    paths = [row['destination']['path'] for row in slots.values()]+[ref['path'] for ref in selected.values()]
    need(len(paths) == len(set(paths)), 'Root_ambiguous_install_destination')
    def before_metadata(ref,purpose):
        path = metadata_path(ref['path']);scope=_root_mutable(context)
        if path not in scope.slots:_root_directory(path.parent)
        need(path == path.resolve(), 'Root_canonical_install_destination')
        if not os.path.lexists(path):return None
        raw,metadata=(_root_data_slot(context,path,purpose) if path in scope.slots else _root_existing_slot(path,protected=True))
        if path in scope.before_hashes:need(digest(raw)==scope.before_hashes[path],'Root_data_original_observed_pin')
        return metadata
    for name in ('policy','review_template'):
        slots[name]['before'] = before_metadata(slots[name]['destination'],name)
    selected_before = {name:before_metadata(ref,'selection') for name,ref in selected.items()}
    return dict(slots=slots,selected_destinations=selected,runtime=current['runtime'],read_only=True,
                selected_before=selected_before,install_manifest_qualified=False)


def _root_install_manifest(context, manifest_ref, prepare_phase_ref, target_binding_ref):
    """Read-only exact current producer ABI; no alternate row or byte decoder."""
    op=context['operation'];package=context['package'];proposal=context['proposal']
    manifest=v1(record(_guard_protected(manifest_ref)),'native-adoption-install-manifest-v1',
        ('version','kind','operation','phase','source_package','target_proposal','current_facts','source','authority',
         'copy_readset','seal_receipt','current_binding','runtime','before','files','publisher_configuration'))
    prepare=v1(record(_guard_protected(prepare_phase_ref)),'native-adoption-phase-v1',
               ('version','kind','operation','phase','proofs'))
    need(prepare['operation']==context['guard'].operation and prepare['phase']=='prepare'
         and manifest['operation']==context['guard'].operation and manifest['phase']==prepare_phase_ref,
         'Root_manifest_operation_prepare_phase')
    for name in ('source_package','target_proposal','current_facts'):
        need(manifest[name]==op[name],'Root_manifest_graph_binding')
    need(manifest['source']==op['target'] and manifest['publisher_configuration']==proposal['publisher_patch']
         and manifest['copy_readset']==prepare['proofs']['copy_readset'], 'Root_manifest_target_readset_binding')
    readset=v1(record(_guard_protected(manifest['copy_readset'])),'native-adoption-copy-readset-v1',
        ('version','kind','operation','source_namespace','target_namespace','authority','static_manifest',
         'git_index','import_closure','rows','limits'))
    staged_directory=Path(package['locations']['artifact_root'])
    need(readset['operation']==context['guard'].operation and readset['target_namespace']==str(staged_directory)
         and readset['authority']==manifest['authority'], 'Root_manifest_copy_namespace')
    evidence=record(_guard_protected(package['git_evidence']))
    need(readset['source_namespace']==evidence['source_root']
         and all(readset[name]==package[name] for name in ('static_manifest','git_index','import_closure')),
         'Root_manifest_copy_package_binding')
    _guard_protected(readset['authority'])
    limits=readset['limits']
    need(type(limits) is dict and set(limits)=={'max_files','max_file_bytes','max_total_bytes','authority'}
         and all(type(limits[name]) is int and 0<limits[name]<=bound for name,bound in
             (('max_files',128),('max_file_bytes',LIMIT),('max_total_bytes',16*LIMIT))), 'Root_manifest_copy_limits')
    _guard_protected(limits['authority'])
    receipt_ref=reference(manifest['seal_receipt'])
    need(receipt_ref['path']==str(staged_directory/'seal-receipt.json'), 'Root_manifest_fixed_seal_receipt')
    receipt=v1(record(_guard_protected(receipt_ref)),'native-adoption-seal-receipt-v1',
               ('version','kind','operation','seal_phase','files','scope'))
    seal=v1(record(_guard_protected(receipt['seal_phase'])),'native-adoption-phase-v1',
            ('version','kind','operation','phase','proofs'))
    need(receipt['operation']==context['guard'].operation and seal['operation']==context['guard'].operation
         and seal['phase']=='seal' and seal['proofs']==dict(copy_readset=manifest['copy_readset']),
         'Root_manifest_original_seal_phase')
    rows=readset['rows'];copies={};total=0
    need(type(rows) is list and 0<len(rows)<=limits['max_files'] and type(receipt['files']) is dict,
         'Root_manifest_closed_copy_rows')
    for row in rows:
        need(type(row) is dict and set(row)=={'source','destination_relative','destination_uid','destination_gid',
             'destination_mode','authority'}, 'Root_manifest_copy_row_shape')
        relative=row['destination_relative']
        need(type(relative) is str and relative and not Path(relative).is_absolute() and '\\' not in relative
             and all(part not in ('','.','..') for part in relative.split('/')) and relative not in copies,
             'Root_manifest_copy_destination')
        source=row['source']
        need(type(source) is dict and set(source)=={'path','sha256','bytes','uid'}
             and type(source['uid']) is int and source['uid']>=0 and type(source['bytes']) is int
             and 0<=source['bytes']<=limits['max_file_bytes']
             and row['authority']==readset['authority']
             and all(type(row[key]) is int and row[key]==value for key,value in
                 (('destination_uid',0),('destination_gid',0),('destination_mode',0o444))), 'Root_manifest_copy_custody')
        original=reference({key:source[key] for key in ('path','sha256')})
        staged=dict(path=str(staged_directory/relative),sha256=original['sha256'])
        raw,staged_metadata=_root_existing_slot(staged['path'],protected=True);total+=len(raw)
        need(staged_metadata['uid']==staged_metadata['gid']==0 and staged_metadata['mode']==0o444
             and digest(raw)==staged['sha256'] and len(raw)==source['bytes'] and total<=limits['max_total_bytes']
             and receipt['files'].get(relative)==dict(sha256=original['sha256'],bytes=len(raw)),
             'Root_manifest_actual_staged_copy')
        copies[relative]=dict(source=original,staged=staged,raw=raw,uid=source['uid'])
    need(set(copies)==set(receipt['files']), 'Root_manifest_extra_seal_copy')
    destinations=_root_install_destinations(context,target_binding_ref)
    need(manifest['runtime']==destinations['runtime'] and manifest['current_binding']==
         destinations['slots']['binding']['before']['reference'], 'Root_manifest_actual_owner_binding')
    facts=record(_guard_protected(op['current_facts']));before={}
    _root_fresh(context,facts['observed_at'])
    for name in ('configuration','policy','review_template','state','selection'):
        envelope=record(_guard_protected(facts[name]))
        need(envelope['kind']=='native-adoption-runtime-facts-v1'
             and envelope['payload_type']==('review-template' if name=='review_template' else name),
             'Root_manifest_observed_fact_type')
        before[name]=envelope['observed']
    need(manifest['before']==before,'Root_manifest_actual_before_refs')
    expected={(name,None):destinations['slots'][name] for name in ('configuration','policy','review_template','state')}
    selected=record(_guard_protected(proposal['target_selection']));header=record(_guard_protected(proposal['selected_header']))
    original_units={unit['identifier']:unit for unit in facts['original_units']}
    runtime_prefix=Path(package['locations']['prepared_runtime_root']).relative_to(staged_directory).as_posix()
    for identifier,destination in destinations['selected_destinations'].items():
        copy=copies.get(runtime_prefix+'/selections/'+identifier+'.json')
        need(copy is not None and copy['uid']==0 and copy['staged']['sha256']==destination['sha256'],
             'Root_manifest_selected_raw_source')
        need(_guard_protected(copy['source'])==copy['raw'], 'Root_manifest_retained_selection_source')
        body=record(copy['raw']);binding=body['binding'];unit=original_units[identifier]
        need(body==selected[identifier] and type(binding) is dict
             and set(binding)==set('issue_id project_id owner packet_sha256 operation_id phase unit_sha256'.split())
             and binding['owner']==op['owner'] and binding['project_id']==unit['project_id'],
             'Root_manifest_selected_identity_body')
        header_row=[row for row in header['rows'] if row['identifier']==identifier]
        need(len(header_row)==1 and header_row[0]['after_fingerprint']==fingerprint(body), 'Root_manifest_selected_header')
        expected['selection',identifier]=dict(source=copy['staged'],destination=destination,
            before=destinations['selected_before'][identifier])
    files=manifest['files'];seen=set();checked=[];total=0
    need(type(files) is list and len(files)==len(expected), 'Root_manifest_closed_install_rows')
    for row in files:
        need(type(row) is dict and set(row)=={'purpose','identifier','source','destination','uid','gid','mode'},
             'Root_manifest_install_row_shape')
        need(type(row['purpose']) is str and row['purpose'] in ('configuration','policy','review_template','state','selection')
             and ((row['purpose']=='selection' and type(row['identifier']) is str
                   and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}',row['identifier']))
                  or (row['purpose']!='selection' and row['identifier'] is None)), 'Root_manifest_install_row_purpose')
        key=(row['purpose'],row['identifier'])
        need(key in expected and key not in seen, 'Root_manifest_extra_or_duplicate_install_row');seen.add(key)
        actual=expected[key];metadata=actual['before']
        need(metadata is not None and not any(name.startswith('system.posix_acl_') for name in metadata['attribute_pins']),
             'Root_manifest_missing_or_unqualified_destination_metadata')
        need(row['source']==actual['source'] and row['destination']==actual['destination']
             and all(type(row[name]) is int and row[name]==metadata[name] for name in ('uid','gid','mode'))
             and not row['mode']&0o022, 'Root_manifest_exact_source_destination_metadata')
        raw=_guard_protected(reference(row['source']));total+=len(raw)
        need(digest(raw)==reference(row['destination'])['sha256'] and total<=TOTAL, 'Root_manifest_exact_install_bytes')
        checked.append(dict(row=row,raw=raw,before=metadata))
    return dict(manifest=manifest,reference=manifest_ref,files=checked,destinations=destinations,
                read_only=True,effects=False)


def _root_capture_prepare(context, prepare_phase_ref):
    """Run exact accepted assets CLI before any fixed late staged output."""
    cap,pin=_root_cap_for_phase(context,prepare_phase_ref);operation,_=_guard_preflight(cap,pin)
    phase=v1(record(_guard_protected(prepare_phase_ref)),'native-adoption-phase-v1')
    need(phase['phase']=='prepare' and phase['operation']==cap.operation and 'copy_readset' in phase['proofs'],
         'Root_early_prepare_phase')
    sibling=_actor_sibling_directory(operation,cap,'publisher')
    args=['/usr/bin/setpriv','--reuid=1000','--regid=1000','--clear-groups',cap.python['path'],'-I','-B',
        str(sibling/'native_adoption_assets.py'),'--operation-ref',wire(cap.operation).decode(),
        '--phase-ref',wire(prepare_phase_ref).decode(),'--mode','prepare']
    process=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
        cwd='/',env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
    try:raw,errors=process.communicate(timeout=120)
    except subprocess.TimeoutExpired:
        process.kill();process.communicate(timeout=10)
        raise Refused('Root_assets_prepare_actual_actor_timeout') from None
    need(process.returncode==0 and type(process.pid) is int and process.pid>0 and len(raw)<=LIMIT and not errors,
         'Root_assets_prepare_actual_actor_refused')
    value=record(raw)
    need(value.get('kind')=='native-adoption-install-manifest-v1' and value.get('operation')==cap.operation
         and value.get('phase')==prepare_phase_ref and value.get('source_package')==operation['source_package']
         and value.get('target_proposal')==operation['target_proposal'], 'Root_actual_prepare_output_binding')
    manifest=_root_evidence_bytes(context['directory'],'install-manifest',raw)
    transport=dict(root_actor_uid=os.getuid(),process_pid=process.pid,exit_code=process.returncode,
        operation=cap.operation,phase=prepare_phase_ref,stdout_sha256=digest(raw),
        assets_sha256=operation['mechanism_pins']['assets'])
    transport_ref=_root_evidence_bytes(context['directory'],'install-prepare-transport',wire(transport)+b'\n')
    return dict(manifest=manifest,transport=transport_ref,prepare_phase=prepare_phase_ref)


def _root_original_bytes(ref):
    reference(ref)
    path=Path(ref['path'])
    need(not any(path==Path(prefix) or path.is_relative_to(prefix) for prefix in (
        '/etc/offmenu-publisher','/var/lib/offmenu-publisher','/opt/offmenu-publisher','/proc','/sys','/dev')),
        'Root_private_original_reference')
    return pinned_raw(ref,protected=False)


def _root_baseline_original_proof(context, intake_phase_ref):
    captured=_root_capture_original_sample(context,intake_phase_ref)
    phase=record(_guard_protected(intake_phase_ref));proofs=phase['proofs']
    unit=record(_guard_protected(proofs['selected_original_unit']))
    identity=record(_guard_protected(unit['identityRef']));record_value=record(_guard_protected(identity['evidence']))
    need(identity['category']=='retained-intake' and fingerprint(record_value)==identity['fingerprint']
         and record_value['selection']['project_id']==unit['project_id'], 'Root_actual_original_record_identity')
    sample=record(_guard_protected(captured['sample']))
    result=record(_root_original_bytes(unit['original_attempt']))
    qualified=record(_root_original_bytes(unit['original_qualification']))
    need(sample['result']==result and qualified in [sample[key] for key in ('spec','authority','intent','result','output')]
         and sample['pool']['status']=='finished' and sample['pool']['outcome']=='succeeded'
         and sample['pool']['id']==sample['result']['lease']==sample['intent']['lease'], 'Root_actual_original_pool_link')
    _root_original_bytes(record_value['owner_policy'])
    settings=record(_guard_protected(proofs['consumer_settings']))
    runtime=record(_guard_protected(settings['proofs']['runtime']))
    original=dict(version=1,kind='native-adoption-original-intake-proof-v1',operation=context['guard'].operation,
        stage='baseline',actor=dict(uid=1000),current_work=runtime['evidence'],original_unit=unit,
        configuration=runtime['configuration'],record_fingerprint=identity['fingerprint'],
        observed_at=datetime.now(timezone.utc).isoformat(),apis=['stokowski_prepare.owner_policy_qualification_record',
            'stokowski_prepare.owner_policy_web_intake(require_admission=False)'],read_only=True,no_replay=True,no_input_rewrite=True,
        evidence=captured['sample'],original_qualification=unit['original_qualification'],finished_pool=unit['original_attempt'],
        original_origin=record_value['owner_policy'],current_admission=dict(mode='original-readback-only',require_admission=False,no_new_claim=True))
    return _root_evidence_bytes(context['directory'],'original-intake-baseline',wire(original)+b'\n')


def _root_capture_original_sample(context, intake_phase_ref):
    """Fixed baseline-only producer transport, never a typed intake proof.

    Exact six-part bytes remain evidence. Proof assembly additionally requires
    the frozen producer's complete actual original-reference/source/API joins.
    """
    cap,pin=_root_cap_for_phase(context,intake_phase_ref)
    operation,_=_guard_preflight(cap,pin)
    phase=v1(record(_guard_protected(intake_phase_ref)),'native-adoption-phase-v1',
             ('version','kind','operation','phase','proofs'))
    need(phase['operation']==cap.operation and phase['phase']=='intake', 'Root_capture_original_intake_phase')
    proofs=phase['proofs'];settings=v1(record(_guard_protected(proofs['consumer_settings'])),
        'native-adoption-consumer-settings-v1')
    need(settings['operation']==cap.operation and settings['source_package']==operation['source_package']
         and settings['stage']=='baseline', 'Root_capture_original_baseline_only')
    runtime=v1(record(_guard_protected(settings['proofs']['runtime'])),'native-adoption-runtime-proof-v1')
    need(runtime['operation']==cap.operation and runtime['stage']=='baseline' and runtime['source']==operation['baseline'],
         'Root_capture_original_actual_baseline_runtime')
    current=v1(record(_guard_protected(runtime['evidence'])),'native-adoption-current-work-readback-v1')
    need(current['operation']==cap.operation and current['stage']=='baseline' and current['source']==operation['baseline']
         and current['actor']==dict(uid=1000) and current['mode']=='actual-current-work'
         and current['apis']==['stokowski_adapter.CurrentWork(read_only=True)','CurrentWork.guard()','stokowski_adapter.current_config'],
         'Root_capture_original_actual_current_work')
    facts=record(_guard_protected(operation['current_facts']))
    selected_ref=proofs['selected_original_unit'];selected=record(_guard_protected(selected_ref))
    need(sum(unit==selected for unit in facts['original_units'])==1, 'Root_capture_original_exact_selected_unit')
    identity=v1(record(_guard_protected(selected['identityRef'])),'native-adoption-unit-identity-v1')
    need(identity['category']=='retained-intake' and type(selected['generation']) is str
             and re.fullmatch('[0-9a-f]{64}',selected['generation']) and selected['generation']!='0'*64,
         'Root_capture_original_actual_generation')
    source=record(_guard_protected(selected['sourceRef']))
    source_fields={'repository','head','tree','branch','checkout','ref','accepted'}
    need(type(source) is dict and set(source)==source_fields,
         'Root_capture_original_direct_Source7_required')
    _root_fresh(context,current['observed_at'])
    siblings=_actor_sibling_directory(operation,cap,'consumer')
    payload=wire(dict(operation_ref=cap.operation,phase_ref=intake_phase_ref))+b'\n'
    args=['/usr/bin/setpriv','--reuid=1000','--regid=1000','--clear-groups',cap.python['path'],'-I','-B',
          str(siblings/'native_adoption_consumer_validator.py'),'--capture-original']
    process=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
        cwd='/',env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
    try:
        raw,errors=process.communicate(input=payload,timeout=120)
    except subprocess.TimeoutExpired:
        process.kill();process.communicate(timeout=10)
        raise Refused('Root_capture_original_actual_actor_timeout') from None
    need(process.returncode==0 and type(process.pid) is int and process.pid>0 and len(raw)<=LIMIT and not errors,
         'Root_capture_original_actor_refused')
    sample=record(raw)
    need(type(sample) is dict and set(sample)=={'spec','authority','intent','result','output','pool'},
         'Root_capture_original_exact_six_parts')
    transport=dict(root_actor_uid=os.getuid(),process_pid=process.pid,exit_code=process.returncode,
        submitted_payload_sha256=digest(payload),evidence_sha256=digest(raw),source=operation['baseline'],
        consumer_sha256=operation['mechanism_pins']['consumer_validator'],selected_original_unit=selected_ref,
        source_ref=selected['sourceRef'],current_work=runtime['evidence'])
    sample_ref=_root_evidence_bytes(context['directory'],'original-capture-sample',raw)
    transport_ref=_root_evidence_bytes(context['directory'],'original-capture-transport',wire(transport)+b'\n')
    return dict(sample=sample_ref,transport=transport_ref,typed_proof_constructed=False,effects=False)


def _root_stage_inputs(context, stage, *, kernel_before=None):
    """Actual finite bootstrap order, with each late Ref in a new immutable phase.

    This acquires read-only observations and settings. It does not claim seven
    consumers, original intake, installation, activation or permission to act.
    """
    need(stage in ('baseline','prepared','installed'), 'Root_finite_stage')
    need(stage != 'prepared' or kernel_before is None, 'Root_prepared_retains_T0_purpose')
    if stage == 'installed' or kernel_before is not None:
        need(kernel_before is not None, 'Root_installed_requires_quiescent_cut')
        _root_cut_state(context,kernel_before,stage)
    inherited = {} if kernel_before is None else dict(kernel_before=kernel_before)
    python_phase = _root_phase(context,stage,proofs=dict(inherited))
    python = _root_seal_probe(context,python_phase,'python')
    if stage == 'prepared':
        _root_prepared_binding(context,python)
    runtime_phase = _root_phase(context,stage,proofs=dict(inherited,python=python))
    runtime = _root_seal_probe(context,runtime_phase,'runtime')
    publisher_phase = _root_phase(context,stage,proofs=dict(inherited,python=python,runtime=runtime))
    cap,pin = _root_cap_for_phase(context,publisher_phase)
    capture = capture_publisher_observation(cap,pin)
    proofs = dict(inherited,python=python,runtime=runtime,stage_capture=capture['stage'])
    settings_phase = _root_phase(context,stage,proofs=proofs)
    settings = _root_build_settings(context,settings_phase)
    return dict(stage=stage,phase=settings_phase,proofs=dict(proofs,consumer_settings=settings),
                publisher=capture)


def _root_consumer_result(context, inputs, *, original=None, selected=None, fixed_name=None):
    intake=original is not None
    proofs=dict(inputs['proofs'])
    if intake:
        need(selected is not None, 'Root_explicit_original_intake_selection')
        proofs.update(original_intake=original,selected_original_unit=selected)
    phase=_root_phase(context,'intake' if intake else 'validate',proofs=proofs,fixed_name=fixed_name)
    cap,pin=_root_cap_for_phase(context,phase)
    raw=consumer_transport(cap,pin);value=record(raw)
    need(value['operation']==context['guard'].operation and value['stage']==inputs['stage'], 'Root_consumer_actual_stage')
    runtime=record(_guard_protected(proofs['runtime']))
    need(value['current_work']==runtime['evidence'], 'Root_consumer_actual_runtime_carrier')
    if intake:
        unit=record(_guard_protected(selected))
        need(value['original_unit']==unit and value['read_only'] is True and value['no_replay'] is True
             and value['no_input_rewrite'] is True, 'Root_consumer_exact_original_intake')
    else:
        need(value['source']==context['operation']['baseline' if inputs['stage']=='baseline' else 'target']
             and value['selected_header']==context['proposal']['selected_header']
             and value['publisher_observation']==inputs['publisher']['observation']
             and [(row['id'],row['role']) for row in value['consumers']]==list(CONSUMERS), 'Root_actual_seven_consumer_join')
    _root_fresh(context,value['observed_at'])
    ref=_root_evidence_bytes(context['directory'],'consumer-intake' if intake else 'consumer-seven',raw)
    return dict(proof=ref,phase=phase)


def _root_prepare_transaction(context):
    """Complete read-only preparation, preserving the initial frozen inventory."""
    need(context['phase']['phase']=='prepare' and 'prepare' in context['operation']['project_scope']['allowed_outcomes'],
         'Root_prepare_authority')
    completed=_root_operation_path(context,'prepared.json')
    if os.path.lexists(completed):
        raw=read_actual(completed,protected=True);prior=record(raw)
        need(prior['operation']==context['guard'].operation and prior['source_package']==context['operation']['source_package'],
             'Root_original_preparation_identity')
        return prior,dict(path=str(completed),sha256=digest(raw))
    pointer=_root_operation_path(context,'manifest.json')
    if os.path.lexists(pointer):
        receipt=record(read_actual(pointer,protected=True))
        need(receipt['operation']==context['guard'].operation, 'Root_original_manifest_identity')
        captured=receipt['captured'];_guard_protected(captured['manifest']);_guard_protected(captured['transport'])
    else:
        # First actual assets call precedes late binding data. Actor evidence
        # and this pointer live outside the frozen child and change no inputs.
        captured=_root_capture_prepare(context,context['guard'].phase)
        _root_store(context,'manifest.json',dict(operation=context['guard'].operation,captured=captured))
    graph=_root_inspection(context)
    baseline=_root_stage_inputs(context,'baseline')
    baseline_seven=_root_consumer_result(context,baseline)
    selected=context['phase']['proofs'].get('selected_original_unit')
    need(selected is not None, 'Root_original_unit_input_required')
    capture_phase=_root_phase(context,'intake',proofs=dict(baseline['proofs'],selected_original_unit=selected))
    baseline_original=_root_baseline_original_proof(context,capture_phase)
    baseline_intake=_root_consumer_result(context,baseline,original=baseline_original,selected=selected)
    prepared=_root_stage_inputs(context,'prepared')
    prepared_seven=_root_consumer_result(context,prepared)
    binding_path=Path(context['package']['locations']['prepared_runtime_root'])/'binding.json'
    binding_raw=read_actual(binding_path,protected=True);binding_ref=dict(path=str(binding_path),sha256=digest(binding_raw))
    _root_install_manifest(context,captured['manifest'],captured['prepare_phase'],binding_ref)
    result=dict(operation=context['guard'].operation,source_package=context['operation']['source_package'],
        captured=captured,baseline=baseline,prepared=prepared,baseline_seven=baseline_seven['proof'],
        prepared_seven=prepared_seven['proof'],baseline_original=baseline_original,baseline_intake=baseline_intake['proof'],
        selected_original_unit=selected,target_binding=binding_ref,effects=False)
    ref=_root_store(context,'prepared.json',result)
    return result,ref


# One reviewed stop-persistence code closure, independent of source head or
# unrelated adapter methods. Full raw files still match the ACTUAL baseline
# config/Git/filesystem pins. No source version dispatch or alternate parser.
_STOP_ADAPTER = 'tools/delivery/stokowski_adapter.py'
_STOP_WORKSPACE = 'tools/delivery/symphony_workspace.py'
_STOP_WORKSPACE_SHA = '8793d71670c08782ef43639859920fa4fb9bef9a1f66deb59cec9ec63c0bd850'
_STOP_AST_PINS = {
    'imports': 'b56691eb182ff1f99ec3c0d1d213410145a7f1257465013ae53b5d5c679683a4',
    'file_sha': '9e077b6e6eaddfff6b7a71d39f4dc315871c273db092d33bc40ee720583829d1',
    'read_record': '256e98f968ae1546e55d45393ac43263996dc7a08b74ba8fe6c20b794c824411',
    '_run': 'f085051e0896cf8cd9cb63a384b1bb08e4ad1a99d129b4526c35c5f66357b9ed',
    'CurrentWork.save': 'e891484cd8a7a8aeb7bf13448288f8c8dd5bc945aa5b6973cd2a7926505d849d',
    'CurrentWork.observe': '91d33b7e37a1917d9da19cdbf5357e53868b70f57e4d9f6ed39af3f1c3900e03',
    'CurrentWork.private': 'c18d13db5b0a3772661ba05c521391b9df2ef5ab5e100b375aba2b6301a9573d',
}


def qualify_stop_sources(source_pins, source_bytes):
    """Hash actual baseline blobs, then qualify one finite persistence closure.

    AST is parsed as data, never executed/imported by Root. The complete _run
    sequence and its observe/private/read/hash/save/checkpoint dependencies
    have one reviewed meaning. All other Q mutations still fail the structural
    relation, regardless of what other coordinator code may have run.
    """
    need(type(source_pins) is dict and type(source_bytes) is dict
         and set(source_bytes)=={_STOP_ADAPTER,_STOP_WORKSPACE}, 'Root_stop_source_closure')
    for name,raw in source_bytes.items():
        need(type(raw) is bytes and len(raw)<=LIMIT and source_pins.get(name)==digest(raw),
             'Root_stop_actual_implementation_pin')
    need(digest(source_bytes[_STOP_WORKSPACE])==_STOP_WORKSPACE_SHA, 'Root_unreviewed_checkpoint_implementation')
    module=ast.parse(source_bytes[_STOP_ADAPTER]);nodes={}
    imports=[node for node in module.body if isinstance(node,(ast.Import,ast.ImportFrom))]
    nodes['imports']=ast.Module(body=imports,type_ignores=[])
    definitions={}
    for node in module.body:
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
            need(node.name not in definitions, 'Root_stop_duplicate_definition')
            definitions[node.name]=node
    for name in ('file_sha','read_record','_run'):
        need(name in definitions, 'Root_stop_missing_definition');nodes[name]=definitions[name]
    owner=definitions.get('CurrentWork')
    need(isinstance(owner,ast.ClassDef) and not owner.decorator_list and not owner.bases
         and not owner.keywords, 'Root_stop_owner_definition')
    methods={}
    for node in owner.body:
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
            need(node.name not in methods, 'Root_stop_duplicate_method');methods[node.name]=node
    for name in ('save','observe','private'):
        need(name in methods, 'Root_stop_missing_method');nodes['CurrentWork.'+name]=methods[name]
    measured={name:digest(ast.dump(node,include_attributes=False).encode()) for name,node in nodes.items()}
    need(measured==_STOP_AST_PINS, 'Root_unreviewed_stop_implementation')
    protected={'Path','json','hashlib','checkpoint','CurrentWork','file_sha','read_record','_run',
               'asyncio','signal','time','all','getattr'}
    # Refuse explicit replacement/shadowing of the qualified bindings. Source
    # acceptance and actual raw Git/config pins remain separately mandatory;
    # this syntactic check is not a general Python sandbox or source approval.
    for node in ast.walk(module):
        need(not (isinstance(node,ast.Global) and set(node.names)&protected), 'Root_stop_global_rebinding')
        if node in module.body and isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
            need(node.name not in protected or node.name in ('CurrentWork','file_sha','read_record','_run'),
                 'Root_stop_binding_replaced')
        if isinstance(node,(ast.Assign,ast.AnnAssign,ast.AugAssign,ast.Delete)):
            targets=node.targets if isinstance(node,(ast.Assign,ast.Delete)) else [node.target]
            for target in targets:
                for member in ast.walk(target):
                    need(not (isinstance(member,ast.Attribute) and isinstance(member.ctx,(ast.Store,ast.Del))
                         and member.attr in ('save','observe','private')
                         and isinstance(member.value,ast.Name) and member.value.id in ('CurrentWork','self')),
                         'Root_stop_method_rebinding')
        if node in module.body and isinstance(node,(ast.Assign,ast.AnnAssign,ast.AugAssign,ast.Delete)):
            targets=node.targets if isinstance(node,(ast.Assign,ast.Delete)) else [node.target]
            need(not any(isinstance(member,ast.Name) and member.id in protected
                 for target in targets for member in ast.walk(target)), 'Root_stop_binding_replaced')
    return measured
_STOP_RECORDS = ('dispatch-intent.json','intent.json','receipt.json')
_CUT_FIELDS = frozenset(('operation','attempt','selected_header','early_manifest',
    'initial_state','initial_target_state','quiescent_state','installed_state','kernel_observation'))


def quiescent_target(initial, target, quiescent, header, *, source_pins, source_bytes,
                     service_before, observations):
    """Finite old-source shutdown relation and independent complete TQ value.

    No general progress/history mask: cases beyond the final observe/save
    sequence are held. Observations contain independently reopened actual raw
    attempt records, never declarations copied unchecked out of Q.
    """
    qualify_stop_sources(source_pins,source_bytes)
    need(type(initial) is dict and type(target) is dict and type(quiescent) is dict,
         'Root_cut_complete_states')
    need(fingerprint(initial)==header['whole_before_fingerprint']
         and fingerprint(target)==header['whole_after_fingerprint'], 'Root_cut_original_fingerprints')
    pointers=[]
    for change in header['allowed_header_changes']:
        pointer=change['pointer']
        need(type(pointer) is list and pointer and all(type(part) is str for part in pointer), 'Root_cut_finite_pointer')
        need(pointer==['config_sha256'] or (len(pointer)==4 and pointer[0]=='tasks'
             and pointer[1] in header['selected_identifiers'] and tuple(pointer[2:]) in
             (('native_harness','selection_sha256'),('native_publication','selection')))
             or (len(pointer)==3 and pointer[0]=='native_harness_publisher_invocations'
                 and pointer[2]=='selection_sha256' and pointer[1] in initial.get(pointer[0],{})),
             'Root_cut_non_owned_pointer')
        need(pointer not in pointers, 'duplicate_header_pointer');pointers.append(pointer)
    need(header['header_only'] is True and header['no_history_or_effect_changes'] is True
         and _without(initial,pointers)==_without(target,pointers)
         and fingerprint(_without(initial,pointers))==header['unchanged_projection_fingerprint'],
         'Root_cut_original_header_only')
    expected=copy.deepcopy(initial)
    if service_before == dict(ActiveState='inactive',SubState='dead',MainPID='0'):
        need(not observations and quiescent==initial, 'Root_inactive_state_changed')
    else:
        need(set(service_before)=={'ActiveState','SubState','MainPID'}
             and service_before['ActiveState']=='active' and service_before['SubState']=='running'
             and service_before['MainPID'].isdecimal() and int(service_before['MainPID'])>0
             and type(initial.get('pid')) is int and initial['pid']==int(service_before['MainPID'])
             and initial.get('stopped') is False,
             'Root_original_active_owner_identity')
        refs=initial.get('references',{})
        need(type(refs) is dict and set(observations)==set(refs), 'Root_stop_observation_scope')
        need(type(expected.get('tasks')) is dict, 'Root_stop_tasks')
        for issue,entry in refs.items():
            need(type(entry) is dict and type(observations[issue]) is dict
                 and set(observations[issue]) <= set(_STOP_RECORDS), 'Root_stop_observation_fields')
            task=expected['tasks'].setdefault(issue,{})
            need(type(task) is dict, 'Root_stop_task')
            for name,observed in observations[issue].items():
                need(type(observed) is dict and set(observed)=={'path','sha256','record'}
                     and observed['path']==str(metadata_path(entry['runtime'])/'attempts'/issue/name)
                     and type(observed['record']) is dict, 'Root_stop_actual_record_binding')
                # Existing retained observations cannot be rewritten by this
                # lifecycle route, even if the old observe method could do so.
                need(name not in task or task[name]==observed, 'Root_stop_retained_record_rewritten')
                task[name]=copy.deepcopy(observed)
        expected['stopped']=True
        expected['child_cleanup_proven']=all(
            task.get('receipt.json',{}).get('record',{}).get('child_tree_gone') is True
            for task in expected['tasks'].values()
            if 'dispatch-intent.json' in task or 'intent.json' in task)
        need(quiescent==expected, 'Root_unsupported_stop_state_transition')
    derived=copy.deepcopy(quiescent);seen=set()
    for change in header['allowed_header_changes']:
        pointer=change['pointer'];key=tuple(pointer)
        need(key not in seen, 'duplicate_header_pointer');seen.add(key)
        # The full original header/selection/identity relation is independently
        # qualified before stop; retain its exact before and after leaves here.
        need(fingerprint(_at(initial,pointer))==change['before_fingerprint']
             ==fingerprint(_at(quiescent,pointer))
             and fingerprint(_at(target,pointer))==change['after_fingerprint'], 'Root_cut_reviewed_leaf')
        parent=derived
        for part in pointer[:-1]:parent=parent[part]
        parent[pointer[-1]]=copy.deepcopy(_at(target,pointer))
    need(_without(derived,[list(key) for key in seen])==_without(quiescent,[list(key) for key in seen]),
         'Root_cut_extra_target_mutation')
    return derived


def _root_stop_observations(context, initial):
    observations={}
    config=record(_guard_protected(record(_guard_protected(context['proposal']['selected_header']))['current_configuration']))
    private_root=metadata_path(config['runtime_root'])
    for issue,entry in initial.get('references',{}).items():
        need(type(issue) is str and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}',issue),
             'Root_stop_issue_path')
        runtime=metadata_path(entry['runtime'])
        need(runtime.is_relative_to(private_root) and runtime==runtime.resolve(), 'Root_stop_original_runtime')
        rows={}
        for name in _STOP_RECORDS:
            path=runtime/'attempts'/issue/name
            if os.path.lexists(path):
                raw,metadata=_root_data_slot(context,path,'original-observation')
                need(metadata['uid'] in (0,1000) and not metadata['mode']&0o022
                     and not any(key.startswith('system.posix_acl_') for key in metadata['attribute_pins']),
                     'Root_stop_record_custody')
                rows[name]=dict(path=str(path),sha256=digest(raw),record=record(raw))
        observations[issue]=rows
    return observations


def _root_stop_sources(context, source_pins, *, actual_installed=False):
    """Reopen baseline code from the already bound independent Git repository.

    This source remains available after the installed directory is replaced;
    the original producer additionally compares actual before-source filesystem
    bytes and HEAD/tree. No later source map is reminted as the old baseline.
    """
    op=context['operation'];package=context['package']
    evidence=record(_guard_protected(package['git_evidence']))
    need(evidence['source']==op['target'], 'Root_stop_independent_repository_binding')
    repository=metadata_path(evidence['repository'])
    need(_root_git(repository,'rev-parse',op['baseline']['head']+'^{tree}').decode().strip()==op['baseline']['tree'],
         'Root_stop_original_Git_tree')
    source_bytes={name:_root_git(repository,'show',op['baseline']['head']+':'+name)
                  for name in (_STOP_ADAPTER,_STOP_WORKSPACE)}
    qualify_stop_sources(source_pins,source_bytes)
    if actual_installed:
        source=Path(package['locations']['installed_source_root'])
        need(_root_git(source,'rev-parse','HEAD').decode().strip()==op['baseline']['head']
             and _root_git(source,'rev-parse','HEAD^{tree}').decode().strip()==op['baseline']['tree'],
             'Root_stop_actual_original_source')
        for name,raw in source_bytes.items():
            need(read_actual(source/name,protected=True)==raw, 'Root_stop_actual_implementation_pin')
    return source_bytes


def _root_quiescent_cut(context, qualified, attempt_ref, locks):
    """Capture Q once, derive TQ before installed reads, then seal raw cut.

    Original manifest qualification is deliberately not rerun against Q. Its
    original rows stay immutable; only the effective state write tuple changes.
    """
    attempt_raw,attempt_metadata=_root_existing_slot(_root_operation_path(context,'attempt.json'),protected=True)
    need(attempt_ref==attempt_metadata['reference'] and attempt_metadata['uid']==attempt_metadata['gid']==0
         and attempt_metadata['mode']==0o400 and not attempt_metadata['attribute_pins'], 'Root_cut_private_attempt_custody')
    attempt=record(attempt_raw);op=context['operation'];proposal=context['proposal']
    header=record(_guard_protected(proposal['selected_header']))
    need(attempt['operation']==context['guard'].operation and attempt['phase']==context['guard'].phase
         and attempt['source_package']==op['source_package'] and attempt['install_manifest']==qualified['reference']
         and attempt['target_binding']==qualified['destinations']['slots']['binding']['source']
         and attempt['publisher_target']==proposal['publisher_patch'] and attempt['no_replay'] is True,
         'Root_cut_original_attempt')
    prepared=record(_guard_protected(attempt['prepared']))
    need(prepared['operation']==context['guard'].operation and prepared['source_package']==op['source_package']
         and prepared['captured']['manifest']==qualified['reference']
         and prepared['target_binding']==attempt['target_binding']
         and context['phase']['proofs']['prepared_stage']==prepared['prepared']['proofs']['stage_capture'],
         'Root_cut_original_prepared_join')
    config=record(_guard_protected(header['current_configuration']))
    source_bytes=_root_stop_sources(context,config['source_sha256'],actual_installed=True)
    state=[item for item in qualified['files'] if item['row']['purpose']=='state']
    need(len(state)==1, 'Root_cut_single_state_row');item=state[0]
    path=Path(item['row']['destination']['path'])
    need(path==Path(context['package']['locations']['installed_runtime_root'])/'current-owner.json',
         'Root_cut_fixed_current_state_path')
    first=_root_boundary(context,locks)
    raw,metadata=_root_data_slot(context,path,'state')
    need(all(metadata[key]==item['before'][key] for key in ('uid','gid','mode','attribute_pins')),
         'Root_cut_state_metadata_changed')
    initial=record(_guard_protected(header['current_state']))
    target=record(_guard_protected(proposal['target_state']));q=record(raw)
    observations={} if attempt['service_before']['ActiveState']=='inactive' else _root_stop_observations(context,initial)
    tq=quiescent_target(initial,target,q,header,source_pins=config['source_sha256'],source_bytes=source_bytes,
        service_before=attempt['service_before'],observations=observations)
    # Old current writer's JSON encoding, computed from sealed source bodies,
    # independently of any installed target observation.
    tqraw=(json.dumps(tq,indent=2,ensure_ascii=True,allow_nan=False)+'\n').encode()
    qref=_root_evidence_bytes(context['directory'],'quiescent-state',raw)
    tqref=_root_evidence_bytes(context['directory'],'installed-state',tqraw)
    second=_root_boundary(context,locks)
    raw_after,metadata_after=_root_data_slot(context,path,'state')
    need(raw_after==raw and metadata_after==metadata and first['locks']==second['locks']
         and first['pool_path']==second['pool_path']
         and first['lease_status_sha256']==second['lease_status_sha256'], 'Root_cut_unstable_state_or_kernel')
    for other in qualified['files']:
        if other is item:continue
        _,actual=(_root_data_slot(context,other['row']['destination']['path'],other['row']['purpose']) if Path(other['row']['destination']['path']) in _root_mutable(context).slots else _root_existing_slot(other['row']['destination']['path'],protected=False))
        need(actual==other['before'], 'Root_cut_nonstate_destination_drift')
    rawkernel=_root_evidence_bytes(context['directory'],'kernel-before',wire(second)+b'\n')
    cut=dict(operation=context['guard'].operation,attempt=attempt_ref,selected_header=proposal['selected_header'],
        early_manifest=qualified['reference'],initial_state=header['current_state'],
        initial_target_state=proposal['target_state'],quiescent_state=qref,installed_state=tqref,
        kernel_observation=rawkernel)
    need(set(cut)==_CUT_FIELDS and len({ref['path'] for ref in cut.values()})==len(cut), 'Root_cut_distinct_refs')
    cutref=_root_evidence_bytes(context['directory'],'quiescent-cut',wire(cut)+b'\n')
    kernel=_root_kernel_proof(context,locks,'before',observation=second,evidence=cutref)
    effective=copy.deepcopy(qualified)
    for changed in effective['files']:
        if changed['row']['purpose']=='state':
            # Qualified rows alias manifest.files. Break that in-memory alias
            # as well as retaining the original manifest bytes on disk.
            changed['row']=copy.deepcopy(changed['row'])
            changed['row']['source']=tqref
            changed['row']['destination']=dict(path=str(path),sha256=tqref['sha256'])
            changed['raw']=tqraw;changed['before']=metadata
    return kernel,effective


def _root_kernel_proof(context, locks, phase, *, observation=None, evidence=None):
    need(phase in ('before','after'), 'Root_kernel_finite_proof_phase')
    observation=_root_boundary(context,locks) if observation is None else observation
    if evidence is None:
        need(phase=='after', 'Root_before_requires_validated_cut')
        evidence=_root_evidence_bytes(context['directory'],'kernel-'+phase,wire(observation)+b'\n')
    leases=dict(pool_path=observation['pool_path'],lease_status_sha256=observation['lease_status_sha256'],
                inflight=observation['inflight'],observed_at=observation['observed_at'])
    lease_ref=_root_evidence_bytes(context['directory'],'kernel-leases-'+phase,wire(leases)+b'\n')
    value=dict(version=1,kind='native-adoption-kernel-proof-v1',operation=context['guard'].operation,
        phase=phase,actor_uid=observation['actor_uid'],observed_at=observation['observed_at'],locks=observation['locks'],
        inflight=observation['inflight'],children_gone=observation['children_gone'],selected_lease_evidence=lease_ref,evidence=evidence)
    return _root_evidence_bytes(context['directory'],'kernel-proof-'+phase,wire(value)+b'\n')


def _root_cut_public(ref):
    reference(ref)
    raw,metadata=_root_existing_slot(ref['path'],protected=True)
    need(metadata['reference']==ref and metadata['uid']==metadata['gid']==0 and metadata['mode']==0o444
         and not metadata['attribute_pins'], 'Root_cut_public_reference_custody')
    return raw


def _root_cut_state(context, kernel_ref, stage):
    """Strict independent Root raw-sample expectation; no malformed fallback."""
    need(stage in ('baseline','installed'), 'Root_cut_state_purpose')
    proof=v1(record(_root_cut_public(kernel_ref)),'native-adoption-kernel-proof-v1',
        ('version','kind','operation','phase','actor_uid','observed_at','locks','inflight',
         'children_gone','selected_lease_evidence','evidence'))
    need(proof['operation']==context['guard'].operation and proof['phase']=='before'
         and proof['actor_uid']==0 and proof['inflight']==0 and proof['children_gone'] is True,
         'Root_cut_before_kernel')
    _root_fresh(context,proof['observed_at'])
    cut=record(_root_cut_public(proof['evidence']))
    need(type(cut) is dict and set(cut)==_CUT_FIELDS, 'Root_closed_quiescent_cut')
    for ref in cut.values():reference(ref)
    need(len({ref['path'] for ref in cut.values()})==len(cut)
         and all(ref not in (kernel_ref,proof['evidence']) for ref in cut.values()), 'Root_cut_aliased_or_cyclic')
    proposal=context['proposal'];header=record(_root_cut_public(proposal['selected_header']))
    need(cut['operation']==context['guard'].operation and cut['selected_header']==proposal['selected_header']
         and cut['initial_state']==header['current_state']
         and cut['initial_target_state']==proposal['target_state']==header['target_state'], 'Root_cut_original_graph')
    attempt_raw,attempt_metadata=_root_existing_slot(_root_operation_path(context,'attempt.json'),protected=True)
    need(attempt_metadata['uid']==attempt_metadata['gid']==0 and attempt_metadata['mode']==0o400
         and not attempt_metadata['attribute_pins'], 'Root_cut_private_attempt_custody')
    need(cut['attempt']==dict(path=str(_root_operation_path(context,'attempt.json')),sha256=digest(attempt_raw)),
         'Root_cut_original_attempt_ref')
    attempt=record(attempt_raw);prepared=record(_guard_protected(attempt['prepared']))
    need(attempt['operation']==cut['operation'] and attempt['source_package']==context['operation']['source_package']
         and attempt['install_manifest']==cut['early_manifest']==prepared['captured']['manifest']
         and attempt['target_binding']==prepared['target_binding']
         and attempt['publisher_target']==proposal['publisher_patch']
         and attempt['no_replay'] is True
         and record(_guard_protected(attempt['phase']))['operation']==cut['operation']
         and record(_guard_protected(attempt['phase']))['phase']=='apply', 'Root_cut_original_preparation')
    manifest=record(_root_cut_public(cut['early_manifest']))
    need(manifest['operation']==cut['operation'] and manifest['target_proposal']==context['operation']['target_proposal']
         and manifest['current_facts']==context['operation']['current_facts']
         and manifest['source_package']==context['operation']['source_package']
         and manifest['phase']==prepared['captured']['prepare_phase']
         and manifest['before']['state']==cut['initial_state'], 'Root_cut_early_manifest')
    rows=[row for row in manifest['files'] if row['purpose']=='state']
    need(len(rows)==1 and rows[0]['identifier'] is None and rows[0]['source']==cut['initial_target_state']
         and rows[0]['destination']==dict(path=str(Path(context['package']['locations']['installed_runtime_root'])/
             'current-owner.json'),sha256=cut['initial_target_state']['sha256']), 'Root_cut_original_state_row')
    rawkernel=record(_root_cut_public(cut['kernel_observation']))
    need(all(proof[name]==rawkernel[name] for name in ('actor_uid','observed_at','locks','inflight','children_gone'))
         and rawkernel['actual_service']['MainPID']=='0'
         and rawkernel['actual_service']['ActiveState']=='inactive' and rawkernel['actual_service']['SubState']=='dead'
         and rawkernel['cgroup_pids']==rawkernel['owned_pids']==[] and len(proof['locks'])==3,
         'Root_cut_raw_kernel_join')
    leases=record(_root_cut_public(proof['selected_lease_evidence']))
    need(leases=={key:rawkernel[key] for key in ('pool_path','lease_status_sha256','inflight','observed_at')},
         'Root_cut_raw_lease_join')
    initial=record(_root_cut_public(cut['initial_state']));target=record(_root_cut_public(cut['initial_target_state']))
    q=record(_root_cut_public(cut['quiescent_state']))
    config=record(_guard_protected(header['current_configuration']))
    observations={} if attempt['service_before']['ActiveState']=='inactive' else _root_stop_observations(context,initial)
    tq=quiescent_target(initial,target,q,header,source_pins=config['source_sha256'],
        source_bytes=_root_stop_sources(context,config['source_sha256']),
        service_before=attempt['service_before'],observations=observations)
    expected=(json.dumps(tq,indent=2,ensure_ascii=True,allow_nan=False)+'\n').encode()
    need(_root_cut_public(cut['installed_state'])==expected, 'Root_cut_independent_installed_bytes')
    return cut['quiescent_state' if stage=='baseline' else 'installed_state']


def _root_install_runtime(context, qualified, target_binding_ref, locks, *, kernel_before=None):
    attempt=record(read_actual(_root_operation_path(context,'attempt.json'),protected=True))
    need(attempt['operation']==context['guard'].operation and attempt['phase']==context['guard'].phase
         and attempt['install_manifest']==qualified['reference'] and attempt['target_binding']==target_binding_ref,
         'Root_runtime_original_intent')
    need(kernel_before is not None, 'Root_state_write_requires_cut')
    tqref=_root_cut_state(context,kernel_before,'installed')
    proof=record(_guard_protected(kernel_before));cut=record(_guard_protected(proof['evidence']))
    original=record(_guard_protected(qualified['reference']))
    need(len(original['files'])==len(qualified['files']), 'Root_runtime_original_row_count')
    for item,row in zip(qualified['files'],original['files']):
        expected=copy.deepcopy(row)
        if row['purpose']=='state':
            expected['source']=tqref;expected['destination']=dict(row['destination'],sha256=tqref['sha256'])
            need(item['before']['reference']['sha256']==cut['quiescent_state']['sha256'], 'Root_state_whole_Q_CAS')
        need(item['row']==expected and digest(item['raw'])==expected['source']['sha256'],
             'Root_runtime_exact_effective_row')
    for item in qualified['files']:
        _root_boundary(context,locks);row=item['row'];before=item['before'];path=Path(row['destination']['path'])
        old,actual=(_root_data_slot(context,path,row['purpose']) if Path(path) in _root_mutable(context).slots else _root_existing_slot(path,protected=False))
        need(actual==before, 'Root_runtime_original_before_metadata_drift')
        need(row['purpose'] in ('configuration','policy','review_template','state','selection')
             and not path.is_relative_to('/etc/offmenu-publisher'), 'Root_no_generic_publisher_write')
        if old==item['raw']:continue
        _root_evidence_bytes(context['directory'],'runtime-before',old)
        _root_boundary(context,locks)
        _root_atomic_file(context,path,item['raw'],uid=row['uid'],gid=row['gid'],mode=row['mode'],
                          before=before['reference']['sha256'],expected_metadata=before)
        need((_root_data_slot(context,path,row['purpose'])[0] if Path(path) in _root_mutable(context).slots else read_actual(path))==item['raw'], 'Root_runtime_exact_installed_bytes')
    _root_boundary(context,locks)
    raw=_guard_protected(target_binding_ref)
    binding_before=qualified['destinations']['slots']['binding']['before']
    old,actual=_root_existing_slot(_CURRENT_BINDING,protected=True)
    need(actual==binding_before, 'Root_runtime_original_binding_drift')
    _root_evidence_bytes(context['directory'],'runtime-before',old)
    _root_atomic_file(context,_CURRENT_BINDING,raw,uid=actual['uid'],gid=actual['gid'],mode=actual['mode'],
                      before=actual['reference']['sha256'])


def _root_service():
    result = subprocess.run(['/usr/bin/systemctl','show',SERVICE,'--property=MainPID,ActiveState,SubState'],
        stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=15,check=False,
        cwd='/',env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
    need(result.returncode == 0 and len(result.stdout) <= 65536, 'Root_actual_service_readback')
    return dict(line.split('=',1) for line in result.stdout.decode().splitlines())


def _root_service_action(action):
    need(os.getuid()==os.geteuid()==0 and action in ('stop','start'), 'Root_fixed_service_action')
    result=subprocess.run(['/usr/bin/systemctl',action,SERVICE],stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=45,check=False,cwd='/',
        env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
    need(result.returncode==0, 'Root_service_action_outcome_held')


def _root_private_before(context, expected):
    """Only fixed old P bytes, opaque, retained Root-only; no generic P reader."""
    need(os.getuid()==os.geteuid()==0, 'Root_fixed_private_before_only')
    path=Path('/etc/offmenu-publisher/config.json');parent=path.parent
    need(parent==parent.resolve(), 'Root_fixed_private_parent')
    for directory in (parent,*parent.parents):
        info=directory.lstat()
        need(stat.S_ISDIR(info.st_mode) and info.st_uid==0 and not info.st_mode&0o022
             and not any(name.startswith('system.posix_acl_') for name in os.listxattr(directory)), 'Root_fixed_private_custody')
    info=parent.lstat()
    need(info.st_gid==976 and stat.S_IMODE(info.st_mode)==0o750, 'Root_fixed_private_directory_mode')
    info=path.lstat()
    need(stat.S_ISREG(info.st_mode) and (info.st_uid,info.st_gid,stat.S_IMODE(info.st_mode),info.st_nlink)==(0,976,0o440,1)
         and not any(name.startswith('system.posix_acl_') for name in os.listxattr(path)), 'Root_fixed_private_slot_mode')
    raw=_guard_raw(path)
    need(digest(raw)==expected, 'Root_fixed_private_before_hash')
    target=Path(context['package']['locations']['artifact_root'])/'publisher-before-config.bin'
    if os.path.lexists(target):
        need(read_actual(target,protected=True)==raw and stat.S_IMODE(target.stat().st_mode)==0o400,
             'Root_original_private_before_conflict')
    else:
        _root_atomic_file(context,target,raw,uid=0,gid=0,mode=0o400,create=True)
    return dict(path=str(target),sha256=digest(raw))


def _root_git(repository, *args):
    root_custody(repository)
    result = subprocess.run(['/usr/bin/git','--no-replace-objects','-c','safe.directory='+str(repository),
        '-c','core.hooksPath=/dev/null','-c','core.fsmonitor=false','-C',str(repository),*args],
        stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30,check=False,
        cwd='/',env={'PATH':'/usr/bin:/bin','LC_ALL':'C','GIT_CONFIG_NOSYSTEM':'1',
                    'GIT_CONFIG_GLOBAL':'/dev/null','GIT_NO_LAZY_FETCH':'1'})
    need(result.returncode == 0 and len(result.stdout) <= LIMIT, 'Root_actual_Git_readback')
    return result.stdout



def _root_atomic_file(context, path, raw, *, uid, gid, mode, before=None, create=False, expected_metadata=None):
    """Bounded exact bytes; DATA retains prestate then installs create-only."""
    need(os.getuid() == os.geteuid() == 0, 'Root_target_writer_only')
    path = metadata_path(path)
    scope=context.get('_mutable_data')
    if scope is not None and path in scope.slots:
        need(not create, 'Root_data_existing_destination_required')
        return scope.replace(context,path,raw,uid=uid,gid=gid,mode=mode,before=before,expected_metadata=expected_metadata)
    root_custody(path.parent)
    need(path == path.resolve() and path.parent == path.parent.resolve(), 'Root_target_path')
    need(type(raw) is bytes and len(raw) <= LIMIT, 'Root_target_byte_bound')
    if expected_metadata is not None:
        need(_root_existing_slot(path,protected=False)[1]==expected_metadata, 'Root_target_full_metadata_CAS')
    prior = None
    if os.path.lexists(path):
        need(not create, 'Root_create_only_target_exists')
        prior = path.lstat()
        need(stat.S_ISREG(prior.st_mode) and prior.st_nlink == 1
             and (prior.st_uid,prior.st_gid,stat.S_IMODE(prior.st_mode)) == (uid,gid,mode), 'Root_target_custody')
        need(before is not None and digest(read_actual(path)) == before, 'Root_target_before_drift')
    else:
        need(create and before is None, 'Root_target_missing')
    attrs = {key:os.getxattr(path,key) for key in os.listxattr(path)} if prior is not None else {}
    temporary = path.with_name('.'+path.name+'.native-'+context['operation']['operation_id'])
    fd = os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    try:
        with os.fdopen(fd,'wb',closefd=False) as stream:stream.write(raw);stream.flush()
        os.fchown(fd,uid,gid);os.fchmod(fd,mode)
        for key,value in attrs.items():os.setxattr(fd,key,value)
        os.fsync(fd)
    finally:os.close(fd)
    if prior is not None:
        actual = path.lstat()
        if expected_metadata is not None:
            need(_root_existing_slot(path,protected=False)[1]==expected_metadata, 'Root_target_full_metadata_CAS')
        need((actual.st_dev,actual.st_ino) == (prior.st_dev,prior.st_ino)
             and digest(read_actual(path)) == before, 'Root_target_changed_before_replace')
        os.replace(temporary,path)
    else:
        # Atomic create-only publication, with no overwrite/retry on collision.
        os.link(temporary,path);temporary.unlink()
    parent=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:os.fsync(parent)
    finally:os.close(parent)
    need(read_actual(path) == raw and (path.stat().st_uid,path.stat().st_gid,stat.S_IMODE(path.stat().st_mode))
         == (uid,gid,mode), 'Root_target_exact_readback')
    if prior is not None:
        need({key:os.getxattr(path,key) for key in os.listxattr(path)} == attrs, 'Root_target_ACL_changed')


def _root_rename_only(old, new):
    need(old.parent == old.parent.resolve() and new.parent == new.parent.resolve(), 'Root_rename_parents')
    function=getattr(ctypes.CDLL(None,use_errno=True),'renameat2',None)
    need(function is not None,'Root_create_only_rename_unavailable')
    function.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint]
    function.restype=ctypes.c_int
    if function(-100,os.fsencode(old),-100,os.fsencode(new),1) != 0:
        raise OSError(ctypes.get_errno(),'Root create-only rename held')
    for directory in {old.parent,new.parent}:
        fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:os.fsync(fd)
        finally:os.close(fd)


def _root_stage_source(context, graph, locks=None):
    package=context['package'];op=context['operation']
    installed=Path(package['locations']['installed_source_root'])
    stage=installed.with_name(installed.name+'.native-stage-'+op['operation_id'])
    backup=installed.with_name(installed.name+'.native-before-'+op['operation_id'])
    _root_directory(installed.parent)
    need(not os.path.lexists(stage) and not os.path.lexists(backup),'Root_prior_source_stage_or_backup')
    evidence=load(package['git_evidence']);repository=metadata_path(evidence['repository'])
    # Root never executes Git against a worker-writable repository/config.
    # The independently approved evidence repository and objects remain pinned.
    root_custody(repository)
    objects_raw=_root_git(repository,'rev-parse','--git-path','objects').decode().strip()
    objects=Path(objects_raw) if Path(objects_raw).is_absolute() else repository/objects_raw
    root_custody(objects);need(objects == objects.resolve(),'Root_canonical_independent_objects')
    if locks is not None:_root_boundary(context,locks)
    stage.mkdir(mode=0o755);os.chown(stage,0,0)
    source=Path(package['locations']['prepared_source_root']);index=load(package['git_index'])
    for name,pin in package['files'].items():
        if locks is not None:_root_boundary(context,locks)
        relative=Path(name);need(not relative.is_absolute() and '..' not in relative.parts,'Root_source_relative_member')
        target=stage/relative;target.parent.mkdir(parents=True,exist_ok=True)
        for parent in (target.parent,*target.parent.parents):
            if parent == stage.parent:break
            need(parent.is_relative_to(stage) and not parent.is_symlink(),'Root_stage_directory')
            os.chown(parent,0,0);os.chmod(parent,0o755)
        raw=_guard_protected(dict(path=str(source/relative),sha256=pin))
        mode=0o555 if index['files'][name]['mode'] == '100755' else 0o444
        _root_atomic_file(context,target,raw,uid=0,gid=0,mode=mode,create=True)
    policy=graph['target']['policy'];branch=policy['source_branch']
    _root_git(repository,'check-ref-format','--branch',branch)
    _root_git(stage,'init','--quiet','--template=','--initial-branch='+branch)
    info=stage/'.git/objects/info';info.mkdir(parents=True,exist_ok=True)
    _root_atomic_file(context,info/'alternates',(str(objects)+'\n').encode(),uid=0,gid=0,mode=0o444,create=True)
    _root_git(stage,'update-ref','refs/heads/'+branch,op['target']['head'])
    _root_git(stage,'read-tree',op['target']['head'])
    need(_root_git(stage,'rev-parse','HEAD').decode().strip() == op['target']['head']
         and _root_git(stage,'rev-parse','HEAD^{tree}').decode().strip() == op['target']['tree'],'Root_staged_actual_Git_epoch')
    for directory,dirs,files in os.walk(stage/'.git',followlinks=False):
        os.chown(directory,0,0);os.chmod(directory,0o755)
        for name in files:
            path=Path(directory)/name;need(not path.is_symlink(),'Root_git_metadata_symlink')
            os.chown(path,0,0);os.chmod(path,0o444)
    return stage,backup


def _root_open_locks(context):
    runtime=Path(context['package']['locations']['installed_runtime_root'])
    paths=(runtime.parent/'coordinator.lock',runtime/'coordinator.lock',Path(STATE)/'integration/repository-owner.lock')
    fds=[]
    try:
        for index,path in enumerate(paths):
            if index<2:fd=_root_mutable(context).open_lock(path)
            else:
                _root_directory(path.parent)
                fd=os.open(path,os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK)
            fds.append(fd)
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        root_kernel_observation(context['guard'],context['guard_pin'],tuple(fds),mutable_data=_root_mutable(context))
        return tuple(fds)
    except BaseException:
        for fd in reversed(fds):os.close(fd)
        raise


def _root_boundary(context, locks):
    facts=record(_guard_protected(context['operation']['current_facts']))
    _root_fresh(context,facts['observed_at'])
    native_adoption_guard(context['guard'],context['guard_pin'])
    return root_kernel_observation(context['guard'],context['guard_pin'],locks,mutable_data=_root_mutable(context))



def _root_publisher_plan(context, baseline_sample, prepared_sample):
    """Retain actual dependency/operational closure; select approved source only."""
    op=context['operation'];package=context['package'];platform=record(_guard_protected(context['proposal']['publisher_patch']))
    need(platform['kind'] == 'native-publisher-platform-config-v1' and platform['sourceHead'] == op['target']['head'],
         'Root_fresh_platform_payload')
    root=Path('/opt/offmenu-publisher');closure_path=root/'native-harness-closure.json'
    old_raw=read_actual(closure_path,protected=True)
    need(digest(old_raw) == baseline_sample['publisher_closure_sha256'],'Root_actual_before_publisher_closure')
    old=v1(record(old_raw),'native-publisher-closure-v1',('version','kind','source_head','source_tree','node_sha256','files'))
    need(old['source_head'] == op['baseline']['head'] and old['source_tree'] == op['baseline']['tree'],
         'Root_actual_before_publisher_epoch')
    files=package['files']
    selected=set(platform['codePins'])|set(platform['native_policy']['source_sha256'])|set(prepared_sample['module_pins'])
    selected|={name for name in old['files'] if name in files and not name.startswith('venv/')
               and name != 'tools/delivery/capacity-policy.json'}
    need(selected and all(name in files for name in selected),'Root_publisher_source_union')
    need(all(platform['codePins'][name] == files[name] for name in platform['codePins']), 'Root_platform_code_pin_bytes')
    need(all(platform['native_policy']['source_sha256'][name] == files[name]
             for name in platform['native_policy']['source_sha256']), 'Root_platform_owner_pin_bytes')
    if 'tools/delivery/capacity-policy.json' in selected:
        need(files['tools/delivery/capacity-policy.json'] == old['files']['tools/delivery/capacity-policy.json'],
             'Root_operational_capacity_change_not_adoption')
    need(platform['pythonSha256'] == old['files']['venv/bin/python'], 'Root_publisher_dependency_epoch_preserved')
    new=copy.deepcopy(old);new.update(source_head=op['target']['head'],source_tree=op['target']['tree'])
    for name in selected:new['files'][name]=files[name]
    return dict(root=root,closure_path=closure_path,before=old,before_sha256=digest(old_raw),target=new,paths=sorted(selected))


def _root_install_publisher_source(context, plan, locks):
    source=Path(context['package']['locations']['prepared_source_root']);root=plan['root']
    _root_boundary(context,locks)
    old_closure = read_actual(plan['closure_path'],protected=True)
    need(digest(old_closure) == plan['before_sha256'], 'Root_before_publisher_closure_drift')
    _root_evidence_bytes(context['directory'],'publisher-before-closure',old_closure)
    for name in plan['paths']:
        _root_boundary(context,locks)
        relative=Path(name);need(not relative.is_absolute() and '..' not in relative.parts,'Root_publisher_relative_source')
        target=root/relative
        target.parent.mkdir(parents=True,exist_ok=True)
        _root_directory(target.parent)
        raw=_guard_protected(dict(path=str(source/relative),sha256=context['package']['files'][name]))
        old=plan['before']['files'].get(name)
        if old == digest(raw):
            need(digest(read_actual(target,protected=True)) == old,'Root_unchanged_publisher_source_drift')
            continue
        if old is None:
            _root_atomic_file(context,target,raw,uid=0,gid=0,mode=0o444,create=True)
        else:
            metadata=target.lstat()
            need(metadata.st_uid == metadata.st_gid == 0 and not metadata.st_mode & 0o022,'Root_publisher_source_custody')
            before_raw=read_actual(target,protected=True)
            need(digest(before_raw) == old, 'Root_before_publisher_source_drift')
            _root_evidence_bytes(context['directory'],'publisher-before-source',before_raw)
            _root_atomic_file(context,target,raw,uid=0,gid=0,mode=stat.S_IMODE(metadata.st_mode),before=old)
    _root_boundary(context,locks)
    raw=wire(plan['target'])+b'\n'
    _root_atomic_file(context,plan['closure_path'],raw,uid=0,gid=0,mode=0o444,before=plan['before_sha256'])
    return digest(raw)


def _root_transaction(context):
    """One original intent. Unknown outcomes never authorize replay or restart."""
    op=context['operation'];phase=context['phase'];operation_ref=context['guard'].operation
    attempt_path=_root_operation_path(context,'attempt.json')
    if os.path.lexists(attempt_path):
        return _root_reconcile_context(context)
    need(phase['phase'] in ('prepare','apply'), 'Root_transaction_finite_phase')
    if phase['phase']=='prepare':
        prepared,ref=_root_prepare_transaction(context)
        return dict(status='prepared-readonly',operation=operation_ref,prepared=ref,effects=False)
    need('adopt' in op['project_scope']['allowed_outcomes'] and context['guard'].record_ids,
         'Root_effect_admission_required')
    prepared_path=_root_operation_path(context,'prepared.json')
    prepared_raw=read_actual(prepared_path,protected=True);prepared=record(prepared_raw)
    need(prepared['operation']==operation_ref and prepared['source_package']==op['source_package']
         and phase['proofs']['prepared_stage']==prepared['prepared']['proofs']['stage_capture'],
         'Root_original_preparation_for_apply')
    manifest=prepared['captured'];binding_ref=prepared['target_binding']
    graph=_root_inspection(context)
    qualified=_root_install_manifest(context,manifest['manifest'],manifest['prepare_phase'],binding_ref)
    baseline_sample=record(_guard_protected(prepared['baseline']['publisher']['sample']))
    prepared_sample=record(_guard_protected(prepared['prepared']['publisher']['sample']))
    publisher=_root_publisher_plan(context,baseline_sample,prepared_sample)
    _root_fresh(context,baseline_sample['observed_at']);_root_fresh(context,prepared_sample['observed_at'])
    native_adoption_guard(context['guard'],context['guard_pin'])
    before_private=_root_private_before(context,baseline_sample['publisher_configuration_sha256'])
    service=_root_service()
    need((service.get('ActiveState'),service.get('SubState')) in (('active','running'),('inactive','dead')),
         'Root_service_initial_outcome_unknown')
    attempt=dict(version=1,kind='native-adoption-attempt-v1',operation=operation_ref,phase=context['guard'].phase,
        source_package=op['source_package'],install_manifest=qualified['reference'],target_binding=binding_ref,
        publisher_before=before_private,publisher_target=context['proposal']['publisher_patch'],
        prepared=dict(path=str(prepared_path),sha256=digest(prepared_raw)),service_before=service,
        observed_at=datetime.now(timezone.utc).isoformat(),no_replay=True)
    attempt_ref=_root_store(context,'attempt.json',attempt)
    locks=();installed=None;kernel_after=None
    try:
        # This guard immediately precedes the first stop. Stopped-service kernel
        # evidence cannot be substituted for that earlier actual guard.
        native_adoption_guard(context['guard'],context['guard_pin'])
        if service.get('ActiveState')=='active':_root_service_action('stop')
        locks=_root_open_locks(context)
        kernel_before,qualified=_root_quiescent_cut(context,qualified,attempt_ref,locks)
        # Qualify the actual stopped OLD source/Q readers before any source,
        # runtime or publisher effect. Original F-bound intake stays unchanged.
        quiescent=_root_stage_inputs(context,'baseline',kernel_before=kernel_before)
        quiescent_seven=_root_consumer_result(context,quiescent)
        _root_boundary(context,locks)
        _root_private_before(context,baseline_sample['publisher_configuration_sha256'])
        staged,backup=_root_stage_source(context,graph,locks)
        _root_boundary(context,locks)
        _root_rename_only(Path(context['package']['locations']['installed_source_root']),backup)
        _root_boundary(context,locks)
        _root_rename_only(staged,Path(context['package']['locations']['installed_source_root']))
        _root_install_publisher_source(context,publisher,locks)
        _root_install_runtime(context,qualified,binding_ref,locks,kernel_before=kernel_before)
        _root_replace_platform(context,locks,before_private)
        installed=_root_stage_inputs(context,'installed',kernel_before=kernel_before)
        seven=_root_consumer_result(context,installed)
        intake=_root_consumer_result(context,installed,original=prepared['baseline_original'],
            selected=prepared['selected_original_unit'],fixed_name='intake-phase.json')
        kernel_after=_root_kernel_proof(context,locks,'after')
        installed_ref=_root_store(context,'installed.json',dict(operation=operation_ref,attempt=attempt_ref,
            inputs=installed,seven=seven['proof'],intake=intake['proof'],kernel_before=kernel_before,kernel_after=kernel_after,
            quiescent_inputs=quiescent,quiescent_seven=quiescent_seven['proof'],
            retained_source_backup=str(backup)))
    except BaseException:
        # Keep exact original intent and every completed prefix. No exception
        # path starts a service, retries a child, changes a UUID or rolls back.
        raise
    finally:
        for fd in reversed(locks):os.close(fd)
    need(installed is not None and kernel_after is not None, 'Root_installed_qualification_required_for_start')
    # Owner admission needs these three locks released before it can start.
    native_adoption_guard(context['guard'],context['guard_pin'])
    _root_service_action('start')
    active=_root_service()
    need(active.get('ActiveState')=='active' and active.get('SubState')=='running'
         and int(active.get('MainPID','0'))>0, 'Root_actual_activation_PID_required')
    need(digest(read_actual(_CURRENT_CONFIG,protected=True))==context['proposal']['configuration']['sha256'],
         'Root_actual_activation_configuration')
    source=Path(context['package']['locations']['installed_source_root'])
    need(_root_git(source,'rev-parse','HEAD').decode().strip()==op['target']['head']
         and _root_git(source,'rev-parse','HEAD^{tree}').decode().strip()==op['target']['tree'], 'Root_actual_activation_source')
    activation=dict(version=1,kind='native-adoption-activation-v1',operation=operation_ref,attempt=attempt_ref,
        installed_stage=installed['proofs']['stage_capture'],installed_seven=seven['proof'],original_intake=intake['proof'],
        kernel_after=kernel_after,pid=int(active['MainPID']),configuration_sha256=context['proposal']['configuration']['sha256'],
        source=op['target'],observed_at=datetime.now(timezone.utc).isoformat(),status='activated-observed')
    activation_ref=_root_store(context,'activated.json',activation)
    return dict(status='activated-observed',operation=operation_ref,activation=activation_ref,installed=installed_ref,
                pid=activation['pid'],effects=True,replayed=False)


def execute(operation_ref, phase_ref):
    """Fixed public Root route; all authority comes from qualified V1 data.

    No callback, alternate program, old body or caller-supplied capability is an
    execution input. Context/source/actor qualification precedes the original
    transaction, whose durable intent suppresses every uncertain replay.
    """
    need(os.getuid() == os.geteuid() == 0, 'Root_standalone_program_only')
    context=_root_context(operation_ref,phase_ref)
    need(context['guard'].operation==operation_ref and context['guard'].phase==phase_ref,
         'Root_public_original_refs')
    need(context['phase']['phase'] in ('prepare','apply'), 'Root_public_execution_phase')
    return _root_transaction(context)


def reconcile(operation_ref, phase_ref):
    """Read-only original receipt/current owned-header observation; never replay."""
    context = _root_context(operation_ref,phase_ref)
    need(context['phase']['phase'] == 'reconcile', 'Root_reconcile_phase_required')
    return _root_reconcile_context(context)


def _root_reconcile_context(context):
    operation_ref=context['guard'].operation
    directory = context['directory']; op = context['operation']; proposal = context['proposal']
    attempt = _root_operation_path(context,'attempt.json'); activation = _root_operation_path(context,'activated.json')
    if not os.path.lexists(attempt):
        return dict(version=1,kind='native-adoption-reconciliation-v1',operation=operation_ref,
                    status='not-started-readonly',replayed=False,effects=False)
    original_attempt=v1(record(read_actual(attempt,protected=True)),'native-adoption-attempt-v1')
    need(original_attempt['operation']==operation_ref, 'original_attempt_operation_conflict')
    if not os.path.lexists(activation):
        return dict(version=1,kind='native-adoption-reconciliation-v1',operation=operation_ref,
                    status='attempt-outcome-held',replayed=False,effects=False)
    root_custody(activation)
    completed = v1(record(read_actual(activation)),'native-adoption-activation-v1')
    need(completed['operation'] == operation_ref and completed['source'] == op['target']
         and completed['status'] == 'activated-observed', 'original_activation_identity')
    for name in ('attempt','installed_stage','installed_seven','original_intake','kernel_after'):
        pinned_raw(completed[name])
    installed_stage = v1(load(completed['installed_stage']),'native-adoption-stage-proof-v1')
    final = v1(load(installed_stage['evidence']),'native-adoption-publisher-observation-v1')
    original_sample = v1(load(final['sample']),'native-adoption-publisher-sample-v1')
    fields = asdict(context['guard']); fields['phase'] = final['phase']
    current_guard = NativeAdoptionGuard(**fields)
    raw_sample, _ = publisher_sample_transport(current_guard,_guard_digest(asdict(current_guard)))
    current_sample = v1(record(raw_sample),'native-adoption-publisher-sample-v1')
    for name in ('publisher_configuration_sha256','publisher_closure_sha256','publisher_project_ids',
                 'owner_python_sha256','public_view','module_pins','dependency_pins'):
        need(current_sample[name] == original_sample[name], 'original_actual_publisher_closure_drift')
    config_raw = read_actual(_CURRENT_CONFIG)
    need(digest(config_raw) == proposal['configuration']['sha256'] == completed['configuration_sha256'],
         'original_target_config_current_readback')
    source = Path(context['package']['locations']['installed_source_root'])
    need(_root_git(source,'rev-parse','HEAD').decode().strip() == op['target']['head']
         and _root_git(source,'rev-parse','HEAD^{tree}').decode().strip() == op['target']['tree'],
         'original_target_actual_source')
    for name,pin in context['package']['files'].items():
        need(digest(read_actual(source/name,protected=True))==pin, 'original_actual_installed_source_drift')
    header = load(proposal['selected_header']); target_state = load(proposal['target_state'])
    actual_state = record(_root_data_slot(context,Path(context['package']['locations']['installed_runtime_root'])/'current-owner.json','state')[0])
    for change in header['allowed_header_changes']:
        need(fingerprint(_at(actual_state,change['pointer'])) == fingerprint(_at(target_state,change['pointer'])),
             'original_owned_header_drift')
    target_cfg = record(pinned_raw(proposal['configuration']))
    target_selections = record(pinned_raw(proposal['target_selection']))
    for identifier in header['selected_identifiers']:
        ref = target_cfg.get('native_harness_boundaries',{}).get(identifier)
        if ref is None:
            ref = actual_state['tasks'][identifier]['native_publication']['selection']
        actual = record(_root_data_slot(context,ref['path'],'selection')[0])
        need(fingerprint(actual) == fingerprint(target_selections[identifier]), 'original_actual_selection_drift')
    original_intake = v1(load(completed['original_intake']),'native-adoption-original-intake-proof-v1')
    unit=original_intake['original_unit'];identity=record(pinned_raw(unit['identityRef']))
    need(identity['category']=='retained-intake' and fingerprint(load(identity['evidence']))==identity['fingerprint']
         ==original_intake['record_fingerprint'], 'original_intake_receipt_identity')
    current_record=actual_state.get('intake',{}).get(unit['identifier'],{}).get('web_qualifications',{}).get(unit['generation'])
    need(current_record is not None and fingerprint(current_record)==identity['fingerprint'],
         'original_actual_intake_source_generation_drift')
    # Completed-operation reconciliation is not a replay of initial installed
    # snapshot qualification: owner PID/ordinary unrelated state can progress.
    # Reopen original evidence and current scoped identity, without a new claim
    # or a synthetic fresh SDK proof over the historical target-state snapshot.
    for ref in (unit['sourceRef'],unit['original_qualification'],unit['original_attempt'],original_intake['original_origin']):
        _root_original_bytes(ref)
    target_cfg=record(pinned_raw(proposal['configuration']))
    for key in ('owner_intake_policy','native_review_template'):
        pinned_raw(target_cfg[key],protected=False)
    # Unrelated current state additions are deliberately not a whole-state CAS
    # for an already-completed operation. No service, file or lease action occurs.
    service = _root_service()
    need(service.get('ActiveState') == 'active' and service.get('SubState') == 'running'
         and int(service.get('MainPID','0')) > 0, 'original_actual_active_PID_required')
    return dict(version=1,kind='native-adoption-reconciliation-v1',operation=operation_ref,
                status='completed-current-readonly',pid=int(service['MainPID']),replayed=False,effects=False,
                original_receipt_verified=True,current_scoped_identity_verified=True,new_admission=False,
                sdk_snapshot_reexecuted=False)


def render(operation_ref, phase_ref):
    """Reference unchanged own Git bytes plus separate data; never execute Root."""
    need(os.getuid() == os.geteuid() == 1000, 'UID1000_render_only')
    operation = validate_operation(load(operation_ref))
    phase = v1(load(phase_ref),'native-adoption-phase-v1',('version','kind','operation','phase','proofs'))
    need(phase['operation'] == operation_ref and phase['phase'] in PHASES, 'render_same_operation_phase')
    package = v1(load(operation['source_package']),'native-adoption-source-package-v1')
    path = Path(__file__).resolve(); raw = read_actual(path)
    pin = digest(raw)
    need(package['source'] == operation['target']
        and operation['mechanism_pins']['operator'] == pin
        and package['files'].get('tools/delivery/native_adoption_operator.py') == pin,
        'render_exact_git_backed_operator_bytes')
    evidence = v1(load(package['git_evidence']),'native-adoption-git-evidence-v1')
    repository = metadata_path(evidence['repository'])
    result = subprocess.run(['/usr/bin/git','--no-replace-objects','-c','safe.directory='+str(repository),
        '-C',str(repository),'cat-file','blob',operation['target']['head']+':tools/delivery/native_adoption_operator.py'],
        stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=False,timeout=30,
        env={'PATH':'/usr/bin:/bin','GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':'/dev/null','GIT_NO_LAZY_FETCH':'1'})
    need(evidence['source'] == operation['target'] and result.returncode == 0
        and result.stdout == raw, 'render_actual_immutable_git_operator')
    return dict(version=1,kind='native-adoption-rendered-v1',program=dict(path=str(path),sha256=pin),
        operation_ref=operation_ref,phase_ref=phase_ref,Root_flags=['-I','-S','-B'],executed=False)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if '--operation-ref' in argv:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument('--operation-ref', required=True)
        parser.add_argument('--phase-ref', required=True)
        mode = parser.add_mutually_exclusive_group(required=True)
        mode.add_argument('--render', action='store_true')
        mode.add_argument('--inspect', action='store_true')
        mode.add_argument('--execute', action='store_true')
        mode.add_argument('--reconcile', action='store_true')
        args = parser.parse_args(argv)
        operation_ref,phase_ref = record(args.operation_ref.encode()),record(args.phase_ref.encode())
        if args.render:
            result = render(operation_ref,phase_ref)
        elif args.inspect:
            need(os.getuid() == os.geteuid() == 1000, 'UID1000_inspect_only')
            operation = validate_operation(load(operation_ref))
            package = load(operation['source_package'])
            schema_ref = dict(path=str(Path(package['locations']['prepared_source_root'])/'contracts/native-adoption-v1.schema.json'),
                sha256=package['files']['contracts/native-adoption-v1.schema.json'])
            result = inspect_operation(operation_ref,phase_ref,schema_ref=schema_ref)
            result['source_qualification'] = qualify_source_package(package,stage='prepared',schema=load(schema_ref))
        elif args.execute:
            result = execute(operation_ref,phase_ref)
        else:
            result = reconcile(operation_ref,phase_ref)
        print(json.dumps(result,sort_keys=True,allow_nan=False))
        return 0
    # Fixed internal UID1000 guard mode is a separate process, not a Root
    # application trampoline. The only extra selector is the admitted ID set.
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--operation', required=True)
    parser.add_argument('--sha256', required=True)
    parser.add_argument('--phase', required=True)
    parser.add_argument('--phase-sha256', required=True)
    parser.add_argument('--record-id', action='append', required=True)
    args = parser.parse_args(argv)
    need(os.getuid() == os.geteuid() == 1000, 'UID1000_guard_only')
    result = guard(dict(path=args.operation,sha256=args.sha256),
                   dict(path=args.phase,sha256=args.phase_sha256),record_ids=args.record_id)
    print(json.dumps(result,sort_keys=True,allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
