"""Fixed incoming-only local review transport, JSON stdin/stdout (1 MiB).

Adoption contract: the authenticated gateway owner supplies reviewedCurrentUnit;
never accept it from a coding child/report. It pins source_head/source_sha256,
python_sha256, actor_uid, runtime, runtime_root, workspace_roots, claim_root,
controller_directory, issue, unit_binding and validation_receipt. Paths/hashes
are admitted out of band by that owner. The pending merge route requires existing
Controller state/checkpoint. Standalone additionally pins qualification_source
{path,sha256}, an original typed packet retained inside runtime, and requires
only the existing repository binding and claim, never Controller history. That
claim retains its actual identity; the pinned standalone packet binds the
original unit separately, even when a different PR integrated its source.
Prior-review provenance_source must already be in the owner-qualified stage
inputs; qualification_source alone cannot qualify a reviewer or supplement.
No new owner receipt schema
or OAuth transfer is asserted. Same-UID malicious actors are outside the private
owner boundary. Requested model/provider remain review evidence fields; unknown
observations must be recorded as unknown by the review source, never inferred.
The retained review must additionally bind requested_model, requested_provider,
resolved_model and resolution_status (observed/unknown) in its evidence hash.

Wire v2 is {version:2, mode:"status"|"write", payload:<JSON string>,
evidence:<JSON string>}. payload contains exactly {context,envelope}; evidence
contains the packet projection. request_sha256 and evidence_sha256 hash those
EXACT UTF-8 strings (no BOM/newline), independently of order/number spelling.
The complete outer input/output is bounded to 1 MiB. The JSON domain is bounded
to depth <64, Unicode scalar strings, finite fractions and safe integers
(abs <= 2**53-1); negative zero and nonfinite/unsafe integers are rejected.
Original Python int/float distinctions are restored ONLY from the typed graph
or pinned standalone observation and original receipt JSON. context.validation_receipt_source is an
owner-pinned {path,sha256} to a private regular artifact inside the qualified
original task runtime, in addition to the unchanged validation_receipt projection. Its bytes
must pass the original Journal receipt digest. Review/qualification/native and
packet digests remain Python v1, never recomputed from JS-normalized values.
legacy_evidence_sha256 reports that original packet digest; it is not the v2
transport evidence hash. Unversioned/v1 transport is rejected; existing v1
incoming records remain byte-identical and are accepted only by the original
packet checks, without upgrades or rewrites.
"""
import hashlib
import base64
import math
import json
import os
from pathlib import Path
import sqlite3
import struct
import subprocess
import sys

from stokowski_adapter import CurrentWork, SOURCE, file_sha, read_record
from symphony_capacity import AdmissionError, digest

LIMIT = 1024 * 1024
PYTHON = (Path('/opt/offmenu-stokowski-current/venv/bin/python')
          if SOURCE == Path('/opt/offmenu-stokowski-current/source')
          else Path('/home/user/src/offmenu/.delivery/stokowski/venv/bin/python'))
REQUIRED = {'tools/delivery/stokowski_unit_review.py',
            'tools/delivery/integration-gateway.mjs',
            'tools/delivery/stokowski_operations.py',
            'tools/delivery/stokowski_stage.py',
            'src/offmenu/delivery/integration.py'}


def qualify_native_review(current, issue):
    """Native provenance is a Pool/session receipt, never a connector snapshot."""
    import stokowski_worker as worker
    runtime, request, unit = current.native_review_context(issue)
    result = worker.qualify_review(runtime,issue,request)
    artifact = result['artifact']
    policy=worker.pinned_record(request['policy'])
    directory=worker.review_directory(runtime,issue,policy,result['lease'])
    return dict(version=1,origin=worker.REVIEW_ORIGIN,issue=issue,unit_binding=unit,
        policy=request['policy'],receipt=dict(path=str(directory/'receipt.json'),
        sha256=file_sha(directory/'receipt.json')),
        lease=result['lease'],native_session_id=result['session_id'],
        source=artifact['source'],verdict=artifact['verdict'],findings=artifact['findings'],
        accepted_delivery=False,action=None,merge_effect='not-applicable')


def require(ok):
    if not ok:
        raise AdmissionError('local_review_binding')


def wire_value(value, depth=0):
    """v2 JSON domain. Legacy digest() remains completely unchanged.

    Safe integral numbers and finite fractions only; reject negative zero,
    nonfinite, unsafe integral values, surrogate codepoints and deep trees.
    Original Python int/float distinctions come only from retained artifacts.
    """
    require(depth < 64)
    if value is None or type(value) is bool:
        return
    if type(value) in (int, float):
        require(math.isfinite(value) and not (value == 0 and math.copysign(1, value) < 0)
                and (value % 1 != 0 or abs(value) <= 9007199254740991))
    elif isinstance(value, str):
        require(not any(0xd800 <= ord(c) <= 0xdfff for c in value))
    elif isinstance(value, list):
        for item in value:
            wire_value(item, depth+1)
    elif isinstance(value, dict):
        for key, item in value.items():
            require(isinstance(key, str))
            wire_value(key, depth+1)
            wire_value(item, depth+1)
    else:
        require(False)


def same_wire(a, b):
    """Compare projections without Python's bool/int equality ambiguity."""
    wire_value(a)
    wire_value(b)
    if type(a) in (int, float) and type(b) in (int, float):
        return a == b
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same_wire(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(same_wire(x,y) for x,y in zip(a,b))
    return a == b


def decode(raw):
    def unique(pairs):
        out = {}
        for k, v in pairs:
            require(k not in out)
            out[k] = v
        return out
    return json.loads(raw, object_pairs_hook=unique,
                      parse_constant=lambda _: require(False))


def canonical(value):
    p = Path(value)
    require(p.is_absolute() and p == p.resolve())
    return p


def custody(path, uid, *, private=False):
    path = canonical(str(path))
    st = path.stat()
    require(st.st_uid == uid and not st.st_mode & (0o077 if private else 0o022))
    return path


def control_custody(current, uid, paths):
    """Installed owner selection already validated root config/code/interpreter.

    Runtime, claims and original evidence retain their caller-owned private
    contracts. Only the selected installed source/catalog use root custody.
    """
    protected = current.owner_custody is not None
    for path in paths:
        custody(path, 0 if protected else uid)
    granted = protected and 'catalog_versions' in getattr(current,'config',{})
    if granted:
        current.catalog_record()  # Capture and check the exact root-granted bytes.
    custody(current.catalog, 0 if protected and not granted else uid, private=not protected or granted)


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


def protected_checkpoint(request):
    """Fixed privileged reader, never an observation supplied by the caller.

    Exact sudo permission and installed/root-sealed native identity authenticate
    this boundary. The original checkpoint restores legacy Python number types.
    No command, path, executable, config or claim selector comes from stdin.
    """
    require(set(request) == {'version','mode','invocation_id','request'}
            and type(request['version']) is int and request['version'] == 1
            and request['mode'] == 'review' and request['request'].get('mode') == 'observe')
    raw = json.dumps(request, sort_keys=True, separators=(',', ':')).encode()
    require(len(raw) <= 16384)
    result = subprocess.run(['/usr/bin/sudo', '-n', '-u', '#984', '-g', '#976', '--',
        '/opt/offmenu-publisher/venv/bin/python', '-I', '-B',
        '/opt/offmenu-publisher/tools/delivery/native_publisher_invocation.py'],
        input=raw, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=8,
        cwd='/opt/offmenu-stokowski-current/source',
        env={'PATH':'/usr/bin:/bin', 'LANG':'C.UTF-8'}, check=False)
    require(result.returncode == 0 and len(result.stdout) <= LIMIT)
    reply = decode(result.stdout)
    if (set(reply) == {'version','kind','status','request_sha256','closure_sha256'}
        and type(reply['version']) is int and reply['version'] == 1
        and reply['kind'] == 'native-publisher-unit-review-v1' and reply['status'] == 'not-ready'
        and reply['request_sha256'] == digest(request['request'])):
        raise AdmissionError('local_review_pending')
    require(set(reply) == {'version','kind','request_sha256','closure_sha256',
                           'binding','decision','checkpoint'}
            and type(reply['version']) is int and reply['version'] == 1
            and reply['kind'] == 'native-publisher-unit-review-v1'
            and reply['request_sha256'] == digest(request['request'])
            and digest(reply['binding']) == request['request']['operation_id']
            and reply['decision'].get('status') == 'merge-intent'
            and reply['decision'].get('merge_effect') == 'pending'
            and not reply['decision'].get('helper_consumed'))
    channels = checkpoint_json(base64.b64decode(reply['checkpoint'], validate=True))['channel_values']
    # Restore the actual state from the original graph, compare typed semantics
    # with the separately read state file, never JS-normalize its legacy digest.
    require(same_wire(channels['result'], reply['decision']))
    return reply['binding'], channels['result'], channels


def publish_protected_pending(context):
    """Normal sealed-owner adapter: fixed v2 status/write/readback only.

    Called under the existing coordinator lock. The privileged observation is
    read directly, and the child repeats that read before accepting anything.
    This function does not consume a gate or invoke a publisher mutation.
    """
    b,decision,channels = protected_checkpoint(context['publisher_review'])
    envelope = dict(snapshot=channels['observation'],decision=decision)
    packet = dict(issue=context['issue'],unit_binding=context['unit_binding'],integration_binding=b,
                  snapshot=channels['observation'],decision=decision,
                  validation_receipt=context['validation_receipt'])
    # Python retains original float/int spelling; hashes remain wire-v2 hashes.
    payload = json.dumps(dict(context=context,envelope=envelope),sort_keys=True,separators=(',',':'))
    evidence = json.dumps(packet,sort_keys=True,separators=(',',':'))
    def invoke(mode):
        raw=json.dumps(dict(version=2,mode=mode,payload=payload,evidence=evidence)).encode()
        require(len(raw) <= LIMIT)
        result=subprocess.run([str(PYTHON),'-B',str(SOURCE/'tools/delivery/stokowski_unit_review.py')],
            input=raw,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=10,cwd=str(SOURCE),
            env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','PYTHONPATH':str(SOURCE/'src'),
                'GIT_CONFIG_COUNT':'1','GIT_CONFIG_KEY_0':'safe.directory','GIT_CONFIG_VALUE_0':str(SOURCE)},check=False)
        require(result.returncode == 0 and len(result.stdout) <= LIMIT)
        reply=decode(result.stdout)
        require(reply.get('version') == 2 and type(reply['version']) is int
            and reply.get('request_sha256') == hashlib.sha256(payload.encode()).hexdigest()
            and reply.get('evidence_sha256') == hashlib.sha256(evidence.encode()).hexdigest()
            and reply.get('issue') == context['issue'] and reply.get('source_head') == context['source_head']
            and reply.get('unit_binding') == context['unit_binding']
            and reply.get('operation_key') == b['validation_operation_key'])
        return reply
    prior=invoke('status')
    if prior['status'] == 'retained':
        return prior
    require(prior['status'] == 'absent')
    try:
        reply=invoke('write')
    except Exception:
        # communicate/run has reaped the direct writer. No second write.
        reply=invoke('status')
    require(reply['status'] == 'retained')
    return reply


def protected_native_workspaces(current, issue, entry, runtime, manifest, source, roots, uid):
    """Root-owned CONTROL is already guarded; native data stays caller-owned."""
    require(current.owner_custody is not None and source == SOURCE
            and 'stage' not in manifest['tasks'][issue])
    qualified,_=current.validation_binding(issue,entry)
    require(qualified == runtime)
    selected=read_record(runtime/'validation-bindings.json')['issues'][issue]
    require('candidate_root' in selected)
    original=custody(runtime/'workspaces'/issue,uid,private=True)
    candidate=canonical(selected['candidate_root'])
    require(candidate.is_dir() and candidate.stat().st_uid == uid)
    require(roots and any(original.is_relative_to(root) for root in roots))
    # validation_binding requalifies native receipt, exact Git contribution,
    # branch/base/head and output bytes. The contribution is an untrusted
    # read-only Git mirror, not another private runtime or authority store.
    native=read_record(runtime/'attempts'/issue/'receipt.json')
    for name in native['output_sha256']:
        custody(original/name,uid)
        require(canonical(str(candidate/name)).stat().st_uid == uid)


def handle(request):
    # No v1 transport is accepted: its numeric/key canonicalization was unsafe.
    # Existing incoming packets/state retain their original legacy identities.
    require(set(request) == {'version','mode','payload','evidence'}
            and type(request['version']) is int and request['version'] == 2
            and request['mode'] in ('status', 'write'))
    require(all(isinstance(request[k],str) and len(request[k].encode('utf8')) <= LIMIT
                for k in ('payload','evidence')))
    payload = decode(request['payload'])
    require(set(payload) == {'context','envelope'})
    wire_value(payload)
    c, envelope = payload['context'], payload['envelope']
    standalone = 'qualification_source' in c
    completed = 'completed_native_source' in c
    protected = 'publisher_review' in c
    require(not (standalone and completed) and not (protected and (standalone or completed)))
    require(set(c) == {'source_head', 'source_sha256', 'python_sha256', 'actor_uid',
        'runtime', 'runtime_root', 'workspace_roots', 'claim_root', 'controller_directory',
        'issue', 'unit_binding', 'validation_receipt', 'validation_receipt_source'} |
        ({'qualification_source'} if standalone else set()) |
        ({'completed_native_source'} if completed else set()) |
        ({'publisher_review','publisher_review_binding'} if protected else set()))
    uid = c['actor_uid']
    require(type(uid) is int and os.getuid() == os.geteuid() == uid)
    # Custody checks only. Authentication is the trusted connector-owner call;
    # stdin and UID do not authenticate a caller or isolate malicious UID peers.
    parent = Path('/proc')/str(os.getppid())
    require(parent.stat().st_uid == uid)
    require(file_sha(PYTHON.resolve()) == c['python_sha256'])
    require(Path('/proc/self/exe').resolve() == PYTHON.resolve())
    root = custody(c['runtime_root'], uid, private=True)
    runtime = custody(c['runtime'], uid, private=True)
    if protected:
        require(uid == 1000 and SOURCE == Path('/opt/offmenu-stokowski-current/source'))
        claim = Path('/var/lib/offmenu-publisher/integration')
        inner = c['publisher_review']['request']
        require(isinstance(inner.get('operation_id'), str)
                and len(inner['operation_id']) == 64
                and all(v in '0123456789abcdef' for v in inner['operation_id']))
        directory = claim/('transaction-'+inner['operation_id'])
        require(c['claim_root'] == str(claim) and c['controller_directory'] == str(directory)
                and c['publisher_review']['mode'] == 'review' and inner['mode'] == 'observe'
                and c['source_sha256'].get('tools/delivery/native_publisher_invocation.py') is not None)
    else:
        claim = custody(c['claim_root'], uid, private=True)
        directory = custody(c['controller_directory'], uid, private=True)
        require(directory.is_relative_to(claim)
                and claim.name == 'integration' and claim.parent == root.parent)
    require(root.name == 'stokowski' and root.parent.name == '.delivery'
            and runtime.is_relative_to(root))
    # An invalid active pointer must never select the historical fallback.
    active = claim/'active-owner.json'
    owner_path = (None if protected else
                  active if active.exists() or active.is_symlink() else claim/'repository-claim.json')
    # Only exact consumed files: no runtime traversal, refresh, chmod or repair.
    for p in (runtime/'current.json', runtime/'current-owner.json',
              runtime/'installation.json', runtime/'workflow.yaml',
              runtime/'capacity-policy.json',
              *([] if protected else [directory/'binding.json', owner_path]),
              *([] if standalone or completed or protected else [directory/'state.json', directory/'graph.sqlite'])):
        custody(p, uid, private=True)
    current = CurrentWork(runtime, read_only=True)
    require(current.root == root and current.config['source_head'] == c['source_head']
            and current.config['source_sha256'] == c['source_sha256']
            and REQUIRED.issubset(c['source_sha256']))
    # guard() checks every source hash against exact accepted Git bytes.
    control_custody(current, uid, (SOURCE, *[SOURCE/n for n in c['source_sha256']]))
    entry = current.entries[c['issue']]
    task_runtime, manifest, source = current.context(c['issue'], review=True)
    admission_files = ('current-admission.json','manifest.json','capacity-policy.json',
                       'installation.json','provider-proof.json','requests/'+c['issue']+'.json')
    custody(task_runtime, uid, private=True)
    for name in admission_files:
        custody(task_runtime/name, uid, private=True)
    # A typed stage owns its admission, not copies of the native attempt. Only
    # stage_origin can select and requalify the owner-pinned native-v1 original.
    evidence_runtime, evidence_source = task_runtime, source
    task = manifest['tasks'][c['issue']]
    reviewed = 'stage' in task and task['stage_binding']['entry'].get('origin') == 'reviewed-source-v1'
    if reviewed:
        evidence_runtime, spec, selected, _, admission = current.reviewed_origin(c['issue'],task)
        evidence_source = Path(spec['local_source_root'])
        custody(evidence_runtime,uid,private=True)
        for name in task['stage_binding']['inputs']:
            custody(name,uid,private=True)
    elif 'stage' in task:
        original, evidence_runtime, _ = current.stage_origin(c['issue'], task)
        qualified_runtime, _, evidence_source = original.context(c['issue'], review=True)
        require(qualified_runtime == evidence_runtime)
        custody(evidence_runtime, uid, private=True)
        for name in admission_files:
            custody(evidence_runtime/name, uid, private=True)
    for name in (*([] if completed else ['validation-bindings.json','operations/operations.sqlite']),
                 *([] if reviewed else ['attempts/'+c['issue']+'/'+n for n in
                   ('intent.json','dispatch-intent.json','receipt.json')])):
        custody(evidence_runtime/name, uid, private=True)
    roots = [custody(p, uid, private=True) for p in c['workspace_roots']]
    if protected:
        require(not reviewed and 'stage' not in task and evidence_source == source)
        protected_native_workspaces(current,c['issue'],entry,evidence_runtime,manifest,source,roots,uid)
    else:
        require(roots and all(any(selected.is_relative_to(p) for p in roots)
                              for selected in (source, evidence_source)))
    if protected:
        b, decision, channels = protected_checkpoint(c['publisher_review'])
        require(same_wire(b, c['publisher_review_binding']))
    else:
        b = read_record(directory/'binding.json')
        owner_claim = read_record(owner_path)
        if owner_path == active:
            evidence = directory/'repository-claim.json'
            custody(evidence, uid, private=True)
            require(read_record(evidence) == owner_claim)
        require(owner_claim == dict(binding_sha256=digest(b), directory=str(directory), owner=b['owner']))
    require(b['owner'] == current.config['owner'])
    if standalone:
        pin = c['qualification_source']
        require(set(pin) == {'path','sha256'})
        path = custody(pin['path'], uid, private=True)
        require(path.is_relative_to(runtime) and path.is_file() and path.stat().st_size <= LIMIT)
        raw = path.read_bytes()
        require(len(raw) <= LIMIT and hashlib.sha256(raw).hexdigest() == pin['sha256'])
        retained = decode(raw)
        require(retained['decision'].get('kind') == 'standalone-validation-review-v1')
        b = retained['integration_binding']
        require(b['owner'] == current.config['owner'] and b['issue_id'] == entry['issue_id'])
        decision = retained['decision']
        channels = dict(result=decision, observation=retained['snapshot'])
    elif completed:
        decision = None
        channels = {}
    elif not protected:
        require(b['issue_id'] == entry['issue_id'])
        decision = read_record(directory/'state.json')
        # Existing final checkpoint, read-only without saver setup or Controller.
        with sqlite3.connect((directory/'graph.sqlite').as_uri()+'?mode=ro', uri=True) as db:
            row = db.execute("SELECT type,checkpoint FROM checkpoints WHERE thread_id=? AND checkpoint_ns='' ORDER BY checkpoint_id DESC LIMIT 1", (digest(b),)).fetchone()
        require(row is not None)
        require(row[0] == 'msgpack' and len(row[1]) <= LIMIT)
        channels = checkpoint_json(row[1])['channel_values']
    if protected:
        require(b['issue_id'] == entry['issue_id'])
    if completed:
        from stokowski_completed import qualify, pinned
        require(c['source_sha256'].get('tools/delivery/stokowski_completed.py') is not None
                and c['completed_native_source'] == current.config.get('completed_native_validations', {}).get(c['issue']))
        completed_packet = qualify(current, c['issue'])
        source = pinned(c['completed_native_source'], current.root.parent)
        require(c['validation_receipt_source'] == source['validation_receipt']
                and completed_packet['integration_binding']['owner'] == b['owner'])
        decision = completed_packet['decision']
        b = completed_packet['integration_binding']
        channels = dict(result=decision, observation=completed_packet['snapshot'])
    require(same_wire(channels['result'], decision)
            and same_wire(decision, envelope['decision'])
            and same_wire(channels['observation'], envelope['snapshot']))
    # Read the pinned original receipt, preserving 1.0 versus 1 for legacy
    # Journal digest verification. The authenticated owner's pin is additional
    # custody; _check_unit_review still verifies the original journal hash.
    receipt_source = c['validation_receipt_source']
    require(set(receipt_source) == {'path','sha256'})
    receipt_path = custody(receipt_source['path'], uid, private=True)
    require(receipt_path.is_relative_to(evidence_runtime) and receipt_path.is_file()
            and receipt_path.stat().st_size <= LIMIT)
    receipt_raw = receipt_path.read_bytes()
    require(len(receipt_raw) <= LIMIT
            and hashlib.sha256(receipt_raw).hexdigest() == receipt_source['sha256'])
    receipt = decode(receipt_raw)
    require(same_wire(receipt, c['validation_receipt']))
    packet = dict(issue=c['issue'], unit_binding=c['unit_binding'], integration_binding=b,
                  snapshot=channels['observation'], decision=decision,
                  validation_receipt=receipt)
    if standalone:
        require(reviewed and packet == retained)
    require(same_wire(decode(request['evidence']), packet))
    current._check_unit_review(packet)
    gate = current.state['tasks'][c['issue']].get('unit_gate', {})
    require(gate.get('binding') == packet['unit_binding']
            and gate.get('disposition') in ('waiting','approved')
            and gate.get('accepted_delivery', False) is False)
    review = packet['snapshot']['review']
    if not completed:
        require(review.get('requested_model') and review.get('requested_provider')
                and review.get('resolution_status') in ('observed','unknown')
                and ((review['resolution_status'] == 'unknown' and review.get('resolved_model') is None)
                     or (review['resolution_status'] == 'observed' and review.get('resolved_model'))))
    # Completed native evidence retains the original reviewer's explicit raw
    # unavailable fields, requalified by the owner-pinned independent artifact.

    for name in b['outputs']:
        custody((evidence_source if reviewed else evidence_runtime/'workspaces'/c['issue'])/name,
                uid, private=not protected)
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
    return dict(version=2, status=status,
                request_sha256=hashlib.sha256(request['payload'].encode('utf8')).hexdigest(),
                evidence_sha256=hashlib.sha256(request['evidence'].encode('utf8')).hexdigest(),
                legacy_evidence_sha256=digest(packet), operation_key=b['validation_operation_key'],
                issue=c['issue'], source_head=c['source_head'], unit_binding=c['unit_binding'])


def main():
    try:
        raw = sys.stdin.buffer.read(LIMIT + 1)
        require(len(raw) <= LIMIT)
        result = handle(decode(raw))
        print(json.dumps(result, sort_keys=True, separators=(',', ':')))
    except Exception:
        # No payloads, paths, logs, credentials or exception strings escape.
        print('{"error":"local_review_refused"}')
        raise SystemExit(1)


if __name__ == '__main__':
    main()
