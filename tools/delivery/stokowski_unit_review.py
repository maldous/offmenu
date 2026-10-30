"""Fixed incoming-only local review transport, JSON stdin/stdout (1 MiB).

Adoption contract: the authenticated gateway owner supplies reviewedCurrentUnit;
never accept it from a coding child/report. It pins source_head/source_sha256,
python_sha256, actor_uid, runtime, runtime_root, workspace_roots, claim_root,
controller_directory, issue, unit_binding and validation_receipt. Paths/hashes
are admitted out of band by that owner. Existing Controller binding/state/claim
and its final graph checkpoint must already exist. No new owner receipt schema
or OAuth transfer is asserted. Same-UID malicious actors are outside the private
owner boundary. Requested model/provider remain review evidence fields; unknown
observations must be recorded as unknown by the review source, never inferred.
The retained review must additionally bind requested_model, requested_provider,
resolved_model and resolution_status (observed/unknown) in its evidence hash.
"""
import json
import os
from pathlib import Path
import sqlite3
import struct
import sys

from stokowski_adapter import CurrentWork, SOURCE, file_sha, read_record
from symphony_capacity import AdmissionError, digest

LIMIT = 1024 * 1024
PYTHON = Path('/home/user/src/offmenu/.delivery/stokowski/venv/bin/python')
REQUIRED = {'tools/delivery/stokowski_unit_review.py',
            'tools/delivery/integration-gateway.mjs',
            'tools/delivery/stokowski_operations.py',
            'tools/delivery/stokowski_stage.py',
            'src/offmenu/delivery/integration.py'}


def require(ok):
    if not ok:
        raise AdmissionError('local_review_binding')


def canonical(value):
    p = Path(value)
    require(p.is_absolute() and p == p.resolve())
    return p


def custody(path, uid, *, private=False):
    path = canonical(str(path))
    st = path.stat()
    require(st.st_uid == uid and not st.st_mode & (0o077 if private else 0o022))
    return path


def checkpoint_json(raw):
    """Decode only JSON-compatible MessagePack from the existing saver schema.

    No pickle, extension objects, imports or arbitrary object constructors.
    Stokowski's pinned interpreter intentionally has no LangGraph dependency.
    """
    offset = 0
    def take(n):
        nonlocal offset
        require(0 <= n <= LIMIT and offset+n <= len(raw))
        value = raw[offset:offset+n]
        offset += n
        return value
    def unpack(depth=0):
        require(depth < 64)
        tag = take(1)[0]
        if tag <= 0x7f:
            return tag
        if tag >= 0xe0:
            return tag-256
        if 0xa0 <= tag <= 0xbf:
            return take(tag & 31).decode('utf8')
        if tag in (0xc0, 0xc2, 0xc3):
            return {0xc0:None, 0xc2:False, 0xc3:True}[tag]
        formats = {0xca:'>f',0xcb:'>d',0xcc:'>B',0xcd:'>H',0xce:'>I',0xcf:'>Q',
                   0xd0:'>b',0xd1:'>h',0xd2:'>i',0xd3:'>q'}
        if tag in formats:
            fmt = formats[tag]
            return struct.unpack(fmt,take(struct.calcsize(fmt)))[0]
        if tag in (0xd9,0xda,0xdb):
            n = int.from_bytes(take({0xd9:1,0xda:2,0xdb:4}[tag]),'big')
            return take(n).decode('utf8')
        if 0x90 <= tag <= 0x9f or tag in (0xdc,0xdd):
            n = tag & 15 if tag < 0xa0 else int.from_bytes(take(2 if tag==0xdc else 4),'big')
            require(n <= LIMIT)
            return [unpack(depth+1) for _ in range(n)]
        if 0x80 <= tag <= 0x8f or tag in (0xde,0xdf):
            n = tag & 15 if tag < 0x90 else int.from_bytes(take(2 if tag==0xde else 4),'big')
            require(n <= LIMIT)
            out = {}
            for _ in range(n):
                key = unpack(depth+1)
                require(isinstance(key,str) and key not in out)
                out[key] = unpack(depth+1)
            return out
        raise AdmissionError('local_review_checkpoint_type')
    value = unpack()
    require(offset == len(raw))
    return value


def handle(request):
    require(set(request) == {'mode', 'context', 'envelope'} and request['mode'] in ('status', 'write'))
    c, envelope = request['context'], request['envelope']
    require(set(c) == {'source_head', 'source_sha256', 'python_sha256', 'actor_uid',
        'runtime', 'runtime_root', 'workspace_roots', 'claim_root', 'controller_directory',
        'issue', 'unit_binding', 'validation_receipt'})
    uid = c['actor_uid']
    require(type(uid) is int and os.getuid() == os.geteuid() == uid)
    # Kernel parent identity, not a caller-provided authenticated/owner string.
    parent = Path('/proc')/str(os.getppid())
    require(parent.stat().st_uid == uid)
    require(file_sha(PYTHON.resolve()) == c['python_sha256'])
    require(Path('/proc/self/exe').resolve() == PYTHON.resolve())
    root = custody(c['runtime_root'], uid, private=True)
    runtime = custody(c['runtime'], uid, private=True)
    claim = custody(c['claim_root'], uid, private=True)
    directory = custody(c['controller_directory'], uid, private=True)
    require(root.name == 'stokowski' and root.parent.name == '.delivery'
            and runtime.is_relative_to(root) and directory.is_relative_to(claim)
            and claim.name == 'integration' and claim.parent == root.parent)
    # Only exact consumed files: no runtime traversal, refresh, chmod or repair.
    for p in (runtime/'current.json', runtime/'current-owner.json',
              runtime/'installation.json', runtime/'workflow.yaml',
              runtime/'capacity-policy.json', directory/'binding.json',
              directory/'state.json', directory/'graph.sqlite',
              claim/'repository-claim.json'):
        custody(p, uid, private=True)
    current = CurrentWork(runtime, read_only=True)
    require(current.root == root and current.config['source_head'] == c['source_head']
            and current.config['source_sha256'] == c['source_sha256']
            and REQUIRED.issubset(c['source_sha256']))
    # guard() checks every source hash against exact accepted Git bytes.
    for p in (SOURCE, *[SOURCE/n for n in c['source_sha256']]):
        custody(p, uid)
    entry = current.entries[c['issue']]
    task_runtime, _, source = current.context(c['issue'], review=True)
    custody(task_runtime, uid, private=True)
    for name in ('current-admission.json','manifest.json','capacity-policy.json',
                 'installation.json','provider-proof.json','validation-bindings.json',
                 'operations/operations.sqlite','requests/'+c['issue']+'.json',
                 *['attempts/'+c['issue']+'/'+n for n in
                   ('intent.json','dispatch-intent.json','receipt.json')]):
        custody(task_runtime/name, uid, private=True)
    custody(current.catalog, uid, private=True)
    roots = [custody(p, uid, private=True) for p in c['workspace_roots']]
    require(roots and any(source.is_relative_to(p) for p in roots))
    b = read_record(directory/'binding.json')
    decision = read_record(directory/'state.json')
    owner_claim = read_record(claim/'repository-claim.json')
    require(owner_claim == dict(binding_sha256=digest(b), directory=str(directory), owner=b['owner']))
    require(b['owner'] == current.config['owner'] and b['issue_id'] == entry['issue_id'])
    # Read the existing controller's final checkpoint through SQLite RO. Avoid
    # SqliteSaver setup (DDL/PRAGMA writes) and Controller construction entirely.
    with sqlite3.connect((directory/'graph.sqlite').as_uri()+'?mode=ro', uri=True) as db:
        row = db.execute("SELECT type,checkpoint FROM checkpoints WHERE thread_id=? AND checkpoint_ns='' ORDER BY checkpoint_id DESC LIMIT 1", (digest(b),)).fetchone()
    require(row is not None)
    require(row[0] == 'msgpack' and len(row[1]) <= LIMIT)
    channels = checkpoint_json(row[1])['channel_values']
    require(channels['result'] == decision == envelope['decision']
            and channels['observation'] == envelope['snapshot'])
    packet = dict(issue=c['issue'], unit_binding=c['unit_binding'], integration_binding=b,
                  snapshot=envelope['snapshot'], decision=decision,
                  validation_receipt=c['validation_receipt'])
    current._check_unit_review(packet)
    gate = current.state['tasks'][c['issue']].get('unit_gate', {})
    require(gate.get('binding') == packet['unit_binding']
            and gate.get('disposition') in ('waiting','approved')
            and gate.get('accepted_delivery', False) is False)
    review = packet['snapshot']['review']
    require(review.get('requested_model') and review.get('requested_provider')
            and review.get('resolution_status') in ('observed','unknown')
            and ((review['resolution_status'] == 'unknown' and review.get('resolved_model') is None)
                 or (review['resolution_status'] == 'observed' and review.get('resolved_model'))))
    for name in b['outputs']:
        custody(task_runtime/'workspaces'/c['issue']/name, uid, private=True)
    incoming = runtime/('unit-review-' + c['issue'] + '.json')
    raw = json.dumps(packet, sort_keys=True, separators=(',', ':')).encode()
    if incoming.exists():
        custody(incoming, uid, private=True)
        require(incoming.read_bytes() == raw)
        status = 'retained'
    elif request['mode'] == 'status':
        status = 'absent'
    else:
        current.unit_review_writer(lambda _: packet)(envelope)
        status = 'retained'
    return dict(status=status, request_sha256=digest(dict(context=c, envelope=envelope)),
                evidence_sha256=digest(packet), operation_key=b['validation_operation_key'],
                issue=c['issue'], source_head=c['source_head'], unit_binding=c['unit_binding'])


def main():
    try:
        raw = sys.stdin.buffer.read(LIMIT + 1)
        require(len(raw) <= LIMIT)
        def unique(pairs):
            out = {}
            for k, v in pairs:
                require(k not in out)
                out[k] = v
            return out
        result = handle(json.loads(raw, object_pairs_hook=unique))
        print(json.dumps(result, sort_keys=True, separators=(',', ':')))
    except Exception:
        # No payloads, paths, logs, credentials or exception strings escape.
        print('{"error":"local_review_refused"}')
        raise SystemExit(1)


if __name__ == '__main__':
    main()
