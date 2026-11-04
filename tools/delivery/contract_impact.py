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
