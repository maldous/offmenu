"""Root-selected, revision-independent publisher stage observer; no effects.

The existing five-key stdin wire remains. asset_plan now selects an explicitly
versioned Root-sealed operation, never a worker-authored authority statement.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import sys

LIMIT=16*1024*1024
ENTRY=Path('/opt/offmenu-publisher/tools/delivery/native_publisher_invocation.py')
CONFIG=Path('/etc/offmenu-publisher/config.json')
CLOSURE=Path('/opt/offmenu-publisher/native-harness-closure.json')
CURRENT_CONFIG=Path('/etc/offmenu-stokowski-current/current.json')
PRIVATE=('/etc/offmenu-publisher','/var/lib/offmenu-publisher','/opt/offmenu-publisher')

class Refused(ValueError):pass
def need(ok,code):
    if not ok:raise Refused(code)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def actor():
    need((os.getuid(),os.geteuid(),os.getgid(),os.getegid())==(984,984,976,976),'actual_UID984_GID976_required')
def metadata_path(value,*,installed_code=False):
    # Before normalization/resolve/stat/open: aliases never route private files.
    need(type(value)is str and value.startswith('/') and not value.startswith('//')
         and '\\' not in value and not any(ord(c)<32 for c in value)
         and all(p not in ('','.','..') for p in value.split('/')[1:]),'metadata_path_syntax')
    path=Path(value)
    need(installed_code and path==ENTRY or not any(path.is_relative_to(Path(root)) for root in PRIVATE),
         'private_metadata_reference_forbidden')
    return path
def exact_ref(ref):
    need(type(ref)is dict and set(ref)=={'path','sha256'} and type(ref['sha256'])is str
         and re.fullmatch('[0-9a-f]{64}',ref['sha256']),'exact_reference')
    metadata_path(ref['path']);return ref
def no_acl(fd):
    need(not {'system.posix_acl_access','system.posix_acl_default'}&set(os.listxattr(fd)),'Root_custody_acl')
def _root_bytes(path,expected=None,*,installed_code=False):
    path=metadata_path(str(path),installed_code=installed_code)
    fd=os.open('/',os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        for part in ('',*path.parts[1:-1]):
            if part:
                child=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd);os.close(fd);fd=child
            info=os.fstat(fd);need(info.st_uid==0 and not info.st_mode&0o022,'Root_parent_custody');no_acl(fd)
        leaf=os.open(path.name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
    finally:os.close(fd)
    try:
        before=os.fstat(leaf)
        need(stat.S_ISREG(before.st_mode) and before.st_uid==0 and before.st_nlink==1
             and not before.st_mode&0o022 and 0<before.st_size<=LIMIT,'Root_metadata_custody')
        no_acl(leaf);raw=b''
        while len(raw)<=before.st_size:
            chunk=os.read(leaf,min(1048576,before.st_size+1-len(raw)))
            if not chunk:break
            raw+=chunk
        after=os.fstat(leaf)
        keys=('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')
        need(all(getattr(before,k)==getattr(after,k) for k in keys) and len(raw)==before.st_size,'unstable_Root_metadata')
        if expected is not None:need(sha(raw)==expected,'Root_reference_pin')
        return raw
    finally:os.close(leaf)
def record(raw):
    need(type(raw)is bytes and 0<len(raw)<=LIMIT,'bounded_json')
    def pairs(items):
        out={}
        for key,value in items:need(key not in out,'duplicate_json_key');out[key]=value
        return out
    try:return json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda _:need(False,'nonfinite_json'))
    except (UnicodeError,RecursionError,json.JSONDecodeError):raise Refused('invalid_json') from None
def load_root(ref):
    exact_ref(ref);return record(_root_bytes(ref['path'],ref['sha256']))

def load_actor_records(operation_ref,phase_ref):
    """Read the two canonical V1 actor records, never a legacy plan.

    Boundary/custody and record identity only; callers must still qualify the
    full common/nested schemas and actual phase proofs before using the data.
    Both input paths are checked before either metadata read occurs.
    """
    exact_ref(operation_ref);exact_ref(phase_ref)
    operation=load_root(operation_ref);phase=load_root(phase_ref)
    need(type(operation)is dict and type(operation.get('version'))is int
         and operation['version']==1 and operation.get('kind')=='native-adoption-operation-v1',
         'canonical_v1_operation_required')
    need(type(phase)is dict and type(phase.get('version'))is int
         and phase['version']==1 and phase.get('kind')=='native-adoption-phase-v1',
         'canonical_v1_phase_required')
    return operation,phase
def load_operation(ref):
    operation=load_root(ref)
    need(type(operation)is dict and operation.get('kind')=='publisher-source-transition/1'
         and type(operation.get('version'))is int and operation['version']==1,'operation_schema_migration_required')
    need(type(operation.get('refs'))is dict,'operation_references')
    metadata_path(operation['candidate_source'])
    metadata_path(operation['artifact_root'])
    # Qualify ALL direct/transitive public refs before loading any other input.
    for reference in operation['refs'].values():exact_ref(reference)
    data={key:load_root(value) for key,value in operation['refs'].items()}
    return operation,data
def load_assets(operation):
    selected=operation['mechanism']
    need(type(selected)is dict and set(selected)=={'assets_sha256','observer_sha256'}
         and all(type(v)is str and re.fullmatch('[0-9a-f]{64}',v) for v in selected.values()),'mechanism_version')
    _root_bytes(Path(__file__).absolute(),selected['observer_sha256'])
    path=Path(__file__).absolute().with_name('native_adoption_assets.py')
    raw=_root_bytes(path,selected['assets_sha256'])
    # Fixed sibling only, byte-verified through Root directory/FD custody.
    namespace={'__name__':'Root_native_adoption_assets','__file__':str(path)}
    exec(compile(raw,str(path),'exec'),namespace)
    return namespace
def _module(path,*,pin=None,installed=False):
    actor();_root_bytes(path,pin,installed_code=installed)
    spec=importlib.util.spec_from_file_location('actual_publisher_'+('installed' if installed else 'candidate'),str(path))
    value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value
def _fixed_sealed_read(path):
    # ONLY called by installed(), after the actual fixed Host._sealed validates
    # its own private config and closed imports. Never reachable from load_root.
    need(path in (CONFIG,CLOSURE),'fixed_loader_read')
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        before=os.fstat(fd);need(stat.S_ISREG(before.st_mode) and before.st_nlink==1 and 0<before.st_size<=LIMIT,'fixed_file_bound')
        with os.fdopen(fd,'rb',closefd=False) as stream:raw=stream.read(LIMIT+1)
        after=os.fstat(fd)
        need((before.st_size,before.st_mtime_ns,before.st_ctime_ns)==(after.st_size,after.st_mtime_ns,after.st_ctime_ns)
             and len(raw)==before.st_size,'fixed_file_changed');return raw
    finally:os.close(fd)
def installed():
    actor();module=_module(ENTRY,installed=True)
    base,pin=module._Host()._sealed()
    raw=_fixed_sealed_read(CLOSURE);need(sha(raw)==pin,'actual_closed_source_pin')
    closure=module.validate_closure(raw,base['sourceHead'])
    return module,base,closure,sha(_fixed_sealed_read(CONFIG)),pin
def candidate(path,cfg):
    path=metadata_path(path)
    need(not any(path.is_relative_to(Path(root)) for root in ('/opt/offmenu-stokowski-current','/etc/offmenu-stokowski-current')),
         'external_candidate_required')
    name='tools/delivery/native_publisher_invocation.py'
    return _module(path/name,pin=cfg['source_sha256'][name])
def current_config(pin):return load_root({'path':str(CURRENT_CONFIG),'sha256':pin})
def capture(request):
    actor()
    need(type(request)is dict and set(request)=={'asset_plan','candidate_source','stage','head','tree'},'fixed_operator_protocol')
    operation,data=load_operation(request['asset_plan']);assets=load_assets(operation)
    target=operation['target']
    need(request['head']==target['head'] and request['tree']==target['tree']
         and request['candidate_source']==operation['candidate_source'],'selected_target_identity')
    assets['derive'](operation,data)
    stage=request['stage'];need(stage in ('baseline','prepared','installed'),'stage')
    key='target_config' if stage=='installed' else 'old_config'
    need(current_config(operation['refs'][key]['sha256'])==data[key],'actual_current_controller_config')
    old,base,closure,config_pin,closure_pin=installed()
    assets['validate_installed'](operation,data,stage,base,closure,config_pin,closure_pin)
    if stage=='installed':view=old.native_publication_capabilities(base)
    else:
        new=candidate(request['candidate_source'],data['target_config'])
        view=new.native_publication_capabilities(base if stage=='baseline' else data['public_spec']['public_config'])
    result=assets['classify_observation'](operation,data,stage,base,closure,config_pin,closure_pin,view)
    result.update(uid=os.getuid(),provenance={'asset_plan':request['asset_plan'],
        'installed_baseline':operation['refs']['baseline_capture'],'old_hashes':operation['refs']['before'],
        'candidate_qualification':operation['refs']['candidate_qualification']})
    return result
def main(argv=None):
    try:
        actor();need(argv in (None,[]),'fixed_stdin_mode_only')
        result=capture(record(sys.stdin.buffer.read(LIMIT+1)))
        raw=json.dumps(result,sort_keys=True,separators=(',',':'),allow_nan=False).encode()+b'\n'
        need(len(raw)<=LIMIT,'bounded_output');sys.stdout.buffer.write(raw);return 0
    except Exception:
        sys.stderr.write('publisher stage qualification refused\n');return 2
if __name__=='__main__':raise SystemExit(main(sys.argv[1:]))
