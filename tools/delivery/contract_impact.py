"""Pure consumed-contract assessment used by existing delivery owners.

Inputs are selected nonsecret projections, not new authority or a task store.
Original records/receipts are never migrated here. Callers retain their existing
source, permission, stopped-child, review and effect gates.
"""
import json
import re

from native_harness_adoption import fields, identifier, require, sha
from native_harness_contract import fingerprint


AXES = ('schema', 'source', 'scope_permissions', 'validation',
        'review_publication', 'outputs', 'recovery')
PHASES = ('adoption', 'admission', 'validation', 'review', 'publication', 'recovery')


def _copy(value):
    fingerprint(value)  # Existing bounded canonical JSON contract.
    return json.loads(json.dumps(value, allow_nan=False))


def project_contract_record(value, pointer):
    """Select one actual consumed JSON record; unrelated polling is not drift."""
    require(type(pointer) is list and 1 <= len(pointer) <= 16, 'contract_record_pointer')
    for key in pointer:
        require((type(key) is str and 0 < len(key) <= 128)
                or (type(key) is int and 0 <= key < 10000), 'contract_record_pointer')
        require((type(value) is dict and type(key) is str and key in value)
                or (type(value) is list and type(key) is int and key < len(value)),
                'contract_record_missing')
        value = value[key]
    return value


def assess_contract_impact(request):
    """Compare only selected contracts actually consumed by each current unit.

    required/current contain stage-specific *presently knowable* projections of
    the seven axes. None in required means missing authority, never permission
    to guess a future output/job/review hash. Unchanged consumers and immutable
    history keep their old reader. An unknown unit never gates another unit.
    """
    request = _copy(request)
    fields(request, 'version kind before_source after_source contracts records')
    require(type(request['version']) is int and request['version'] == 1
            and request['kind'] == 'consumed-contract-impact-v1', 'contract_impact_version')
    for source in (request['before_source'], request['after_source']):
        require(type(source) is str and re.fullmatch('[0-9a-f]{40}', source), 'contract_source')
    contracts = request['contracts']
    require(type(contracts) is dict and 1 <= len(contracts) <= 32, 'contract_count')
    for name, change in contracts.items():
        identifier(name)
        fields(change, 'before after axes')
        sha(change['before']); sha(change['after'])
        require(type(change['axes']) is list and change['axes']
                and change['axes'] == sorted(set(change['axes']))
                and set(change['axes']) <= set(AXES), 'contract_axes')
    require(type(request['records']) is list and len(request['records']) <= 128, 'consumer_count')
    rows, seen = [], set()
    for record in request['records']:
        fields(record, 'id issue owner kind phase reference consumes current required')
        identifier(record['id']); identifier(record['owner'])
        require(record['id'] not in seen, 'duplicate_consumer')
        seen.add(record['id'])
        require(type(record['issue']) is str and re.fullmatch(r'UIF-[1-9][0-9]*', record['issue'])
                and record['kind'] in ('current', 'immutable-history')
                and record['phase'] in PHASES, 'consumer_identity')
        reference = record['reference']
        require(type(reference) is dict and set(reference) in (
            {'path','sha256'}, {'path','sha256','pointer','snapshot_sha256'}), 'consumer_reference')
        if 'pointer' in reference:
            sha(reference['snapshot_sha256'])  # Old whole-file evidence, not a live heartbeat fence.
            require(type(reference['pointer']) is list and 1 <= len(reference['pointer']) <= 16,
                    'contract_record_pointer')
            require(all((type(key) is str and 0 < len(key) <= 128)
                        or (type(key) is int and 0 <= key < 10000) for key in reference['pointer']),
                    'contract_record_pointer')
        require(type(record['reference']['path']) is str and 0 < len(record['reference']['path']) <= 1024,
                'consumer_reference')
        sha(record['reference']['sha256'])
        fields(record['current'], ' '.join(AXES)); fields(record['required'], ' '.join(AXES))
        require(type(record['consumes']) is dict and record['consumes'], 'consumed_contracts_required')
        changed, unknown = set(), []
        for name, pin in record['consumes'].items():
            sha(pin)
            change = contracts.get(name)
            if change is None:
                unknown.append('unassessed-contract:' + name)
            elif pin not in (change['before'], change['after']):
                unknown.append('unrecognized-contract-pin:' + name)
            elif change['before'] != change['after']:
                changed.update(change['axes'])
        proposals = []
        if record['kind'] == 'immutable-history':
            changed, unknown = set(), []
        for axis in sorted(changed):
            target = record['required'][axis]
            if target is None:
                unknown.append('missing-current-authority:' + axis)
            elif fingerprint(record['current'][axis]) != fingerprint(target):
                proposals.append(dict(field=axis, old=record['current'][axis], value=target))
        status = ('unknown' if unknown else 'needs-current-record-update' if proposals else 'unaffected')
        rows.append(dict(id=record['id'], issue=record['issue'], owner=record['owner'],
            phase=record['phase'], reference=record['reference'], classification=status,
            changed_axes=sorted(changed), transformations=proposals, missing=sorted(unknown),
            immutable=record['kind'] == 'immutable-history'))
    return dict(version=1, kind='consumed-contract-impact-assessment-v1',
                request_sha256=fingerprint(request), rows=rows)


def require_contract_alignment(request, receipt, *, phase, record_ids, observed):
    """Pre-effect guard for an exact selected consumer set, never whole backlog.

    The owning caller selects request and receipt through its protected existing
    config/admission pin. observed maps record IDs to actual current file-byte
    hashes, freshly read by that owner. Validator evidence is selected by the
    owner after running the named consuming validator; a hash is not a grant.
    """
    assessment = assess_contract_impact(request)
    receipt = _copy(receipt)
    fields(receipt, 'version kind assessment_sha256 resolutions')
    require(type(receipt['version']) is int and receipt['version'] == 1
            and receipt['kind'] == 'consumed-contract-alignment-v1'
            and receipt['assessment_sha256'] == fingerprint(assessment), 'contract_alignment_binding')
    require(type(record_ids) in (list, tuple) and len(record_ids) == len(set(record_ids))
            and type(observed) is dict and set(observed) == set(record_ids), 'selected_consumers')
    require(type(receipt['resolutions']) is dict, 'alignment_resolutions')
    rows = {row['id']: row for row in assessment['rows']}
    records = {row['id']: row for row in request['records']}
    require(phase in PHASES, 'contract_alignment_phase')
    for key in record_ids:
        require(key in rows and not rows[key]['immutable'], 'current_consumer_required')
        row = rows[key]
        require(row['phase'] == phase, 'contract_alignment_phase')
        require(row['classification'] != 'unknown', 'contract_alignment_unknown')
        sha(observed[key])
        if row['classification'] == 'unaffected':
            require(observed[key] == row['reference']['sha256'], 'contract_record_drift')
            continue
        resolution = receipt['resolutions'].get(key)
        fields(resolution, 'before_sha256 after_sha256 owner values validator evidence_sha256')
        for pin in ('before_sha256', 'after_sha256', 'evidence_sha256'):
            sha(resolution[pin])
        identifier(resolution['validator'])
        expected = dict(records[key]['current'])
        expected.update({change['field']: change['value'] for change in row['transformations']})
        require(resolution['before_sha256'] == row['reference']['sha256']
                and resolution['owner'] == row['owner']
                and fingerprint(resolution['values']) == fingerprint(expected)
                and observed[key] == resolution['after_sha256'], 'contract_alignment_readback')
    return dict(assessment_sha256=fingerprint(assessment), receipt_sha256=fingerprint(receipt),
                selected=list(record_ids), records=dict(observed))


class _DetectionInputs:
    """Facts read by the existing protected caller; never a filesystem reader."""
    def __init__(self, observed):
        require(type(observed) is dict, 'detection_observed')
        self.observed, self.inputs, self.total = observed, {}, 0

    def load(self, ref):
        from hashlib import sha256
        from pathlib import PurePosixPath
        fields(ref, 'path sha256'); sha(ref['sha256'])
        path = ref['path']
        require(type(path) is str and path.startswith('/') and len(path) <= 2048
                and not path.startswith('//') and str(PurePosixPath(path)) == path and '..' not in PurePosixPath(path).parts
                and '\\' not in path and not any(ord(c) < 32 for c in path), 'detection_reference')
        raw = self.observed.get(path)
        actual = sha256(raw).hexdigest() if type(raw) is bytes and len(raw) <= 4 * 1024 * 1024 else None
        item = dict(path=path, sha256=ref['sha256'], actual_sha256=actual)
        prior = self.inputs.get(path)
        require(prior is None or prior == item, 'detection_conflicting_reference')
        self.inputs[path] = item
        require(type(raw) is bytes and 0 < len(raw) <= 4 * 1024 * 1024, 'detection_missing_bytes')
        if prior is None:
            self.total += len(raw)
        require(len(self.inputs) <= 512 and self.total <= 64 * 1024 * 1024, 'detection_input_bound')
        require(actual == ref['sha256'], 'detection_reference_drift')
        def pairs(values):
            result = {}
            for key, value in values:
                require(key not in result, 'detection_duplicate_key')
                result[key] = value
            return result
        try:
            return json.loads(raw, object_pairs_hook=pairs,
                              parse_constant=lambda _: require(False, 'detection_nonfinite_json'))
        except (UnicodeError, json.JSONDecodeError, RecursionError):
            require(False, 'detection_json')


def _detection_epoch(value):
    fields(value, 'head tree')
    require(all(type(v) is str and re.fullmatch('[0-9a-f]{40}', v) for v in value.values()),
            'detection_source')


def _detection_paths(paths):
    require(type(paths) is list and 0 < len(paths) <= 4096
            and len(paths) == len(set(paths)), 'detection_paths')
    for path in paths:
        require(type(path) is str and 0 < len(path) <= 1024 and not path.startswith('/')
                and '\\' not in path and not any(ord(c) < 32 for c in path)
                and all(p not in ('', '.', '..') for p in path.split('/')), 'detection_relative_path')


def _detection_pins(pins):
    require(type(pins) is dict and 0 < len(pins) <= 4096, 'detection_source_manifest')
    _detection_paths(list(pins))
    for pin in pins.values():
        sha(pin)


def _detection_projects(config):
    """Actual current V1 routing fields, never a translated ID-keyed map."""
    from pathlib import PurePosixPath
    from uuid import UUID
    def identity(route):
        project = route['project_id']
        require(type(project) is str and str(UUID(project)) == project and UUID(project).int != 0,
                'detection_route_project')
        identifier(route['project_slug'])
        return project, route['project_slug']
    primary = None
    if 'project_route' in config:
        fields(config['project_route'], 'project_id project_slug')
        primary = identity(config['project_route'])
    if 'project_routes' not in config:
        return {primary[0]} if primary is not None else set()
    routes = config['project_routes']
    # Match the existing CurrentWork V1 finite route grant boundary.
    require(type(routes) is list and 1 <= len(routes) <= 2, 'detection_route_list')
    projects, slugs, identities = set(), set(), set()
    for route in routes:
        fields(route, 'project_id project_slug normal_intake')
        project, slug = identity(route)
        require(project not in projects and slug not in slugs, 'detection_route_ambiguity')
        projects.add(project); slugs.add(slug); identities.add((project, slug))
        ref = route['normal_intake']
        if ref is not None:
            fields(ref, 'path sha256'); sha(ref['sha256'])
            path = ref['path']
            require(type(path) is str and path.startswith('/') and not path.startswith('//')
                    and len(path) <= 2048 and str(PurePosixPath(path)) == path
                    and '..' not in PurePosixPath(path).parts and '\\' not in path
                    and not any(ord(c) < 32 for c in path), 'detection_route_intake_reference')
    require(primary is None or primary in identities, 'detection_primary_route')
    return projects


def _detection_snapshot(inputs, ref, scope, epoch):
    value = inputs.load(ref)
    fields(value, 'version kind scope source source_manifest config contracts')
    require(type(value['version']) is int and value['version'] == 1
            and value['kind'] == 'contract-surface-snapshot-v1', 'detection_snapshot_schema')
    require(value['scope'] == scope and value['source'] == epoch, 'detection_snapshot_scope_source')
    manifest = inputs.load(value['source_manifest'])
    fields(manifest, 'version head tree files')
    require(type(manifest['version']) is int and manifest['version'] == 1
            and {k: manifest[k] for k in ('head', 'tree')} == epoch, 'detection_manifest_epoch')
    _detection_pins(manifest['files'])
    config = inputs.load(value['config'])
    require(type(config) is dict and type(config.get('version')) is int and config['version'] == 1
            and config.get('owner') == scope['owner'] and config.get('source_head') == epoch['head'],
            'detection_config_owner_source_schema')
    require(scope['project_id'] in _detection_projects(config), 'detection_config_project')
    _detection_pins(config['source_sha256'])
    require(all(manifest['files'].get(n) == pin for n, pin in config['source_sha256'].items()),
            'detection_config_source_manifest')
    require(type(value['contracts']) is dict and len(value['contracts']) <= 32, 'detection_contract_count')
    for name in value['contracts']:
        identifier(name)
    return value, manifest['files']


def _detection_surface(inputs, descriptor, name, scope, epoch, files):
    fields(descriptor, 'source reference')
    require(descriptor['source'] == epoch, 'detection_surface_epoch')
    value = inputs.load(descriptor['reference'])
    fields(value, 'version kind scope name producer consumers source_sha256 axes')
    require(type(value['version']) is int and value['version'] == 1
            and value['kind'] == 'contract-surface-v1' and value['name'] == name
            and value['scope'] == scope, 'detection_surface_schema_scope')
    _detection_paths(value['producer'])
    require(type(value['consumers']) is dict and 0 < len(value['consumers']) <= 128,
            'detection_consumers')
    paths = set(value['producer'])
    for consumer, binding in value['consumers'].items():
        identifier(consumer); fields(binding, 'owner source_paths'); identifier(binding['owner'])
        _detection_paths(binding['source_paths']); paths.update(binding['source_paths'])
    _detection_pins(value['source_sha256'])
    require(set(value['source_sha256']) == paths
            and all(files.get(n) == pin for n, pin in value['source_sha256'].items()),
            'detection_undeclared_source_surface')
    fields(value['axes'], ' '.join(AXES))
    # Canonical bounds must fail inside this contract's scoped boundary.
    for axis in AXES:
        fingerprint(value['axes'][axis])
    return value


def _detection_history_row(record):
    fields(record, 'id issue owner kind phase reference consumes current required')
    identifier(record['id']); identifier(record['owner'])
    require(type(record['issue']) is str and re.fullmatch(r'UIF-[1-9][0-9]*', record['issue'])
            and record['phase'] in PHASES, 'consumer_identity')
    ref = record['reference']
    require(type(ref) is dict and set(ref) in ({'path', 'sha256'},
            {'path', 'sha256', 'pointer', 'snapshot_sha256'}), 'consumer_reference')
    sha(ref['sha256'])
    require(type(ref['path']) is str and 0 < len(ref['path']) <= 1024, 'consumer_reference')
    fields(record['current'], ' '.join(AXES)); fields(record['required'], ' '.join(AXES))
    require(type(record['consumes']) is dict and record['consumes'], 'consumed_contracts_required')
    for pin in record['consumes'].values():
        sha(pin)
    return dict(id=record['id'], issue=record['issue'], owner=record['owner'], phase=record['phase'],
                reference=ref, classification='unaffected', changed_axes=[], transformations=[],
                missing=[], immutable=True)


def detect_contract_changes(request, *, observed):
    """Derive scoped V1 impact from verified current facts, never a changed map.

    The caller selects a protected request and freshly reads its exact refs with
    its existing no-follow/Git/owner checks. `observed` supplies those bytes, NOT
    authority. No files are opened, rewritten, scanned or executed by this helper.
    Missing evidence is unknown for its consumers, never an unaffected result.
    Historical artifacts retain their original identity and cannot grant effects.
    """
    request = _copy(request)
    fields(request, 'version kind scope before_source after_source snapshots records')
    require(type(request['version']) is int and request['version'] == 1
            and request['kind'] == 'contract-change-detection-v1', 'detection_request_version')
    scope = request['scope']; fields(scope, 'owner project_id repository')
    require(all(type(v) is str and 0 < len(v) <= 200 for v in scope.values()), 'detection_scope')
    identifier(scope['owner'])
    for key in ('before_source', 'after_source'):
        _detection_epoch(request[key])
    fields(request['snapshots'], 'before after')
    require(type(request['records']) is list and len(request['records']) <= 128, 'detection_record_count')
    inputs = _DetectionInputs(observed)
    snapshots, snapshot_errors = {}, []
    for stage in ('before', 'after'):
        try:
            snapshots[stage] = _detection_snapshot(inputs, request['snapshots'][stage], scope,
                                                   request[stage + '_source'])
        except (ValueError, KeyError, TypeError):
            snapshot_errors.append('unverified-' + stage + '-snapshot')
    surfaces, changes, contracts = {}, {}, {}
    names = set().union(*(set(s[0]['contracts']) for s in snapshots.values()))
    for name in sorted(names):
        pair, missing = {}, list(snapshot_errors)
        for stage in ('before', 'after'):
            try:
                snapshot, pins = snapshots[stage]
                descriptor = snapshot['contracts'][name]
                pair[stage] = (_detection_surface(inputs, descriptor, name, scope, request[stage + '_source'], pins),
                               descriptor['reference']['sha256'])
            except (ValueError, KeyError, TypeError):
                missing.append('unverified-' + stage + '-surface:' + name)
        if missing:
            changes[name] = dict(classification='unknown', missing=sorted(set(missing)))
            continue
        a, b = (pair[s][0] for s in ('before', 'after'))
        axes = {axis for axis in AXES if fingerprint(a['axes'][axis]) != fingerprint(b['axes'][axis])}
        if a['source_sha256'] != b['source_sha256'] or a['producer'] != b['producer']:
            axes.add('source')
        if a['consumers'] != b['consumers']:
            axes.update(('source', 'scope_permissions'))
        unknown_axes = [axis for axis in AXES if a['axes'][axis] is None or b['axes'][axis] is None]
        surfaces[name] = pair
        before, after = pair['before'][1], pair['after'][1]
        # A changed declaration with no modeled difference is not silently safe.
        if before != after and not axes:
            axes.add('schema')
        contracts[name] = dict(before=before, after=after, axes=sorted(axes or AXES))
        changes[name] = dict(before=before, after=after, axes=sorted(axes),
                             classification='unknown' if unknown_axes else 'changed' if before != after else 'unchanged',
                             missing=['unknown-surface-axis:' + n for n in unknown_axes])
    derived = dict(version=1, kind='consumed-contract-impact-v1',
                   before_source=request['before_source']['head'], after_source=request['after_source']['head'],
                   contracts=contracts, records=[])
    rows, seen = [], set()
    changed_paths = set()
    if len(snapshots) == 2:
        a, b = snapshots['before'][1], snapshots['after'][1]
        changed_paths = {n for n in set(a) | set(b) if a.get(n) != b.get(n)}
    for descriptor in request['records']:
        fields(descriptor, 'id reference'); key = descriptor['id']; identifier(key)
        require(key not in seen, 'duplicate_consumer'); seen.add(key)
        missing, record = list(snapshot_errors), None
        try:
            projection = inputs.load(descriptor['reference'])
            fields(projection, 'version kind scope source consumer source_paths record')
            require(type(projection['version']) is int and projection['version'] == 1
                    and projection['kind'] == 'contract-current-record-projection-v1', 'detection_record_schema')
            record = projection['record']
            require(record['id'] == key, 'detection_record_identity')
            # Reuse exact existing V1 record/consumes/7-axis validation. Unknown
            # contracts in this single row do not invalidate another consumer.
            if record['kind'] == 'immutable-history':
                row = _detection_history_row(record)
            elif contracts:
                one = dict(derived, records=[record])
                row = assess_contract_impact(one)['rows'][0]
            else:
                require(False, 'detection_no_verified_contracts')
            if record['kind'] != 'immutable-history':
                require(projection['scope'] == scope, 'detection_record_scope')
                _detection_epoch(projection['source'])
                require(projection['source'] in (request['before_source'], request['after_source']), 'detection_record_source')
                identifier(projection['consumer']); _detection_paths(projection['source_paths'])
                stage = 'after' if projection['source'] == request['after_source'] else 'before'
                require(all(n in snapshots[stage][1] for n in projection['source_paths']), 'detection_record_source_paths')
                selected_paths = set()
                for name in record['consumes']:
                    if name not in changes or changes[name]['classification'] == 'unknown':
                        missing.append('unverified-consumed-contract:' + name)
                        continue
                    for selected_stage, (surface, _) in surfaces[name].items():
                        selected_paths.update(surface['source_sha256'])
                        binding = surface['consumers'].get(projection['consumer'])
                        require(binding is not None and binding['owner'] == record['owner']
                                and set(binding['source_paths']) <= set(projection['source_paths']),
                                'detection_record_consumer_owner_source')
                if changed_paths.intersection(projection['source_paths']) - selected_paths:
                    missing.append('unregistered-selected-source-change')
                missing.extend(row['missing'])
                row['missing'] = sorted(set(missing))
                if missing:
                    row['classification'] = 'unknown'
                elif row['changed_axes']:
                    # Meaning/schema changes need revalidation even when the
                    # existing record's target JSON shape happens to be equal.
                    row['classification'] = 'needs-current-record-update'
            derived['records'].append(record)
        except (ValueError, KeyError, TypeError):
            row = dict(id=key, issue=None, owner=None, phase=None, reference=descriptor['reference'],
                       classification='unknown', changed_axes=[], transformations=[],
                       missing=sorted(set(missing + ['unverified-current-record'])), immutable=False)
        rows.append(row)
    material = dict(version=1, kind='contract-change-detection-proof-v1', request_sha256=fingerprint(request),
                    before_source=request['before_source'], after_source=request['after_source'],
                    inputs=sorted(inputs.inputs.values(), key=lambda r: r['path']), changed_contracts=changes)
    assessment = dict(version=1, kind='consumed-contract-impact-assessment-v1',
                      request_sha256=fingerprint(derived), rows=rows, detection_sha256=fingerprint(material))
    return dict(material, alignment_request=derived, assessment=assessment)


def require_detected_contract_alignment(request, receipt, *, phase, record_ids, observed, current):
    """Fixed selected pre-effect guard; the owner freshly reads current hashes.

    Invoke before first stop/effect and under existing locks. No effect callback,
    loader or Root trampoline is accepted. Receipt validators remain selected
    and qualified by the existing owner, not by the JSON or this pure function.
    """
    detection = detect_contract_changes(request, observed=observed)
    assessment = detection['assessment']; receipt = _copy(receipt)
    fields(receipt, 'version kind assessment_sha256 resolutions')
    require(type(receipt['version']) is int and receipt['version'] == 1
            and receipt['kind'] == 'consumed-contract-alignment-v1'
            and receipt['assessment_sha256'] == fingerprint(assessment), 'contract_alignment_binding')
    require(phase in PHASES, 'contract_alignment_phase')
    require(type(record_ids) in (list, tuple) and 0 < len(record_ids) <= 128
            and len(record_ids) == len(set(record_ids)) and type(current) is dict
            and set(current) == set(record_ids), 'selected_consumers')
    require(type(receipt['resolutions']) is dict, 'alignment_resolutions')
    rows = {row['id']: row for row in assessment['rows']}
    records = {row['id']: row for row in detection['alignment_request']['records']}
    for key in record_ids:
        require(key in rows and not rows[key]['immutable'], 'current_consumer_required')
        row = rows[key]
        require(row['classification'] != 'unknown', 'contract_alignment_unknown')
        require(row['phase'] == phase, 'contract_alignment_phase'); sha(current[key])
        if row['classification'] == 'unaffected':
            require(current[key] == row['reference']['sha256'], 'contract_record_drift')
            continue
        resolution = receipt['resolutions'].get(key)
        fields(resolution, 'before_sha256 after_sha256 owner values validator evidence_sha256')
        for pin in ('before_sha256', 'after_sha256', 'evidence_sha256'):
            sha(resolution[pin])
        identifier(resolution['validator'])
        expected = dict(records[key]['current'])
        expected.update({change['field']: change['value'] for change in row['transformations']})
        require(resolution['before_sha256'] == row['reference']['sha256']
                and resolution['owner'] == row['owner'] and fingerprint(resolution['values']) == fingerprint(expected)
                and current[key] == resolution['after_sha256'], 'contract_alignment_readback')
    return dict(detection_sha256=assessment['detection_sha256'], assessment_sha256=fingerprint(assessment),
                receipt_sha256=fingerprint(receipt), selected=list(record_ids), records=dict(current))
