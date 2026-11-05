"""UID984 canonical V1 publisher sample; Root separately attests transport.

The only input is operation_ref and phase_ref. No old plan/adapter reader,
effects, Root transport assertions or enclosing evidence hash is produced.
"""
from datetime import datetime, timezone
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
    need(type(operation)is dict and set(operation)==set(('version kind operation_id owner project_scope baseline target '
         'current_facts target_proposal source_package source_acceptance impact alignment mechanism_pins artifact_namespace').split())
         and type(operation.get('version'))is int and operation['version']==1
         and operation.get('kind')=='native-adoption-operation-v1',
         'canonical_v1_operation_required')
    need(type(phase)is dict and set(phase)=={'version','kind','operation','phase','proofs'} and type(phase.get('version'))is int
         and phase['version']==1 and phase.get('kind')=='native-adoption-phase-v1',
         'canonical_v1_phase_required')
    need(phase['operation']==operation_ref and phase['phase'] in ('baseline','prepared','installed')
         and type(phase['proofs'])is dict,'same_operation_stage_phase')
    for name in ('baseline','target'):
        epoch=operation[name]
        need(type(epoch)is dict and set(epoch)=={'head','tree'}
             and all(type(value)is str and re.fullmatch('[0-9a-f]{40}',value) for value in epoch.values()),'source_epoch')
    for name in ('current_facts','target_proposal','source_package','source_acceptance','impact','alignment'):
        exact_ref(operation[name])
    return operation,phase

def v1(value,kind):
    need(type(value)is dict and type(value.get('version'))is int and value['version']==1
         and value.get('kind')==kind,'canonical_record_purpose')
    return value

def pinmap(value):
    need(type(value)is dict and value,'source_pins')
    for name,pin in value.items():
        need(type(name)is str and not name.startswith('/') and '\\' not in name
             and all(part not in ('','.','..') for part in name.split('/'))
             and type(pin)is str and re.fullmatch('[0-9a-f]{64}',pin),'source_pin')
    return value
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
        before=os.fstat(fd);need(stat.S_ISREG(before.st_mode) and before.st_nlink==1 and before.st_uid==0
            and before.st_gid==(976 if path==CONFIG else 0) and not before.st_mode&0o022
            and 0<before.st_size<=LIMIT,'fixed_file_bound');no_acl(fd)
        with os.fdopen(fd,'rb',closefd=False) as stream:raw=stream.read(LIMIT+1)
        after=os.fstat(fd)
        keys=('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')
        need(all(getattr(before,key)==getattr(after,key) for key in keys)
             and len(raw)==before.st_size,'fixed_file_changed');return raw
    finally:os.close(fd)
def installed():
    actor();module=_module(ENTRY,installed=True)
    base,pin=module._Host()._sealed()
    raw=_fixed_sealed_read(CLOSURE);need(sha(raw)==pin,'actual_closed_source_pin')
    closure=module.validate_closure(raw,base['sourceHead'])
    return module,base,closure,sha(_fixed_sealed_read(CONFIG)),pin
def candidate(path,pins):
    path=metadata_path(path)
    need(not any(path.is_relative_to(Path(root)) for root in ('/opt/offmenu-stokowski-current','/etc/offmenu-stokowski-current')),
         'external_candidate_required')
    name='tools/delivery/native_publisher_invocation.py'
    return _module(path/name,pin=pins[name])

CHECKS=['actual-uid984-gid976','Host._sealed-before-private-read',
    'fixed-closure-validated-before-private-read','fixed-private-config-hash-only',
    'native_publication_capabilities-actual-call']

def capture(request):
    actor()
    need(type(request)is dict and set(request)=={'operation_ref','phase_ref'},'canonical_two_reference_protocol')
    op_ref,phase_ref=request['operation_ref'],request['phase_ref']
    operation,phase=load_actor_records(op_ref,phase_ref);stage=phase['phase']
    package=v1(load_root(operation['source_package']),'native-adoption-source-package-v1')
    proposal=v1(load_root(operation['target_proposal']),'native-adoption-target-proposal-v1')
    facts=v1(load_root(operation['current_facts']),'native-adoption-current-facts-v1')
    need(package['source']==proposal['target']==operation['target'] and facts['source']==operation['baseline']
         and proposal['operation_id']==operation['operation_id']
         and proposal['current_facts']==operation['current_facts'],'same_operation_inputs')
    pins=pinmap(package['files']);observer='tools/delivery/native_adoption_publisher_observer.py'
    need(package['fixed_siblings']['publisher_observer']==Path(__file__).name
         and pins[observer]==operation['mechanism_pins']['publisher_observer'],'fixed_observer_source')
    _root_bytes(Path(__file__).absolute(),pins[observer])
    if stage=='installed':expected_config=proposal['configuration']
    else:
        wrapper=v1(load_root(facts['configuration']),'native-adoption-runtime-facts-v1')
        need(wrapper['payload_type']=='configuration' and wrapper['source']==operation['baseline'],
             'actual_before_configuration_facts')
        expected_config=wrapper['observed']
    exact_ref(expected_config)
    controller_raw=_root_bytes(CURRENT_CONFIG,expected_config['sha256'])
    # Fixed Host validates actual complete closure BEFORE either private read.
    module,base,closure,config_pin,closure_pin=installed()
    actual_epoch=operation['target' if stage=='installed' else 'baseline']
    need(closure['source_head']==actual_epoch['head'] and closure['source_tree']==actual_epoch['tree']
         and base['sourceHead']==actual_epoch['head'],'actual_sealed_publisher_epoch')
    files=pinmap(closure['files'])
    dependencies={name[5:]:pin for name,pin in files.items() if name.startswith('venv/')}
    need({'bin/python','pyvenv.cfg'}<=set(dependencies),'actual_dependency_closure')
    module_pins={name:pin for name,pin in files.items() if not name.startswith('venv/')}
    selected=base;source_ref=dict(path=str(CONFIG),sha256=config_pin)
    mode='current-sealed-policy';role='before' if stage=='baseline' else 'target'
    if stage=='prepared':
        # Candidate selection is the full directly authorised V1 payload. The
        # existing private baseline remains independently measured and unchanged.
        baseline=v1(load_root(phase['proofs']['baseline_stage']),'native-adoption-stage-proof-v1')
        before=v1(load_root(baseline['evidence']),'native-adoption-publisher-observation-v1')
        sample=v1(load_root(before['sample']),'native-adoption-publisher-sample-v1')
        need(baseline['operation']==before['operation']==sample['operation']==op_ref
             and baseline['stage']==before['stage']==sample['stage']=='baseline'
             and before['actor']==dict(uid=0) and before['source']==sample['source']==operation['baseline']
             and sample['actor']==dict(uid=984,gid=976)
             and sample['publisher_configuration_sha256']==config_pin
             and sample['publisher_closure_sha256']==closure_pin,'unchanged_actual_baseline')
        source_ref=proposal['publisher_patch'];selected=load_root(source_ref)
        module=candidate(package['locations']['prepared_source_root'],pins)
        need(module.publisher_config_purpose(selected)=='native-publisher-platform-config-v1'
             and selected['sourceHead']==operation['target']['head']
             and selected['pythonSha256']==dependencies['bin/python'],'candidate_platform_dependency_epoch')
        imports=v1(load_root(package['import_closure']),'native-adoption-import-closure-v1')
        need(imports['source']==operation['target'],'candidate_import_epoch')
        module_pins=dict(pinmap(imports['files']))
        for declared in (selected['codePins'],selected['native_policy']['source_sha256']):
            for name,pin in pinmap(declared).items():
                need(name in pins and pin==pins[name],'candidate_declared_source_pin')
                need(name not in module_pins or module_pins[name]==pin,'candidate_import_declared_pin')
                module_pins[name]=pin
        root=metadata_path(package['locations']['prepared_source_root'])
        for name,pin in pinmap(module_pins).items():
            need(pins[name]==pin,'candidate_import_package_pin');_root_bytes(root/name,pin)
        config_pin=source_ref['sha256'];mode='candidate-approved-public-spec';role='target'
    view=module.native_publication_capabilities(selected)
    policy=selected['native_policy'];epoch=operation['baseline' if stage=='baseline' else 'target']
    need(view['owner']==policy['owner']==selected['logicalOwner'] and view['source']['head']==epoch['head']
         and type(policy['project_ids'])is list and policy['project_ids']
         and re.fullmatch('[0-9a-f]{64}',policy['owner_python_sha256']),'measured_actual_policy')
    return dict(version=1,kind='native-adoption-publisher-sample-v1',operation=op_ref,phase=phase_ref,
        stage=stage,actor=dict(uid=984,gid=976),source=epoch,observed_at=datetime.now(timezone.utc).isoformat(),
        controller_configuration=dict(path=str(CURRENT_CONFIG),sha256=sha(controller_raw)),
        publisher_configuration_sha256=config_pin,publisher_closure_sha256=closure_pin,
        module_pins=module_pins,dependency_pins=dependencies,public_view=view,checks=list(CHECKS),
        publisher_project_ids=list(policy['project_ids']),owner_python_sha256=policy['owner_python_sha256'],
        publisher_policy_provenance=dict(source_ref=source_ref,phase=stage,source_role=role,mode=mode))
def main(argv=None):
    try:
        actor();need(argv in (None,[]),'fixed_stdin_mode_only')
        raw=sys.stdin.buffer.read(LIMIT+1);request=record(raw)
        need(raw==json.dumps(request,sort_keys=True,separators=(',',':'),allow_nan=False).encode()+b'\n',
             'canonical_actor_input_bytes')
        result=capture(request)
        raw=json.dumps(result,sort_keys=True,separators=(',',':'),allow_nan=False).encode()+b'\n'
        need(len(raw)<=LIMIT,'bounded_output');sys.stdout.buffer.write(raw);return 0
    except Exception:
        sys.stderr.write('publisher stage qualification refused\n');return 2
if __name__=='__main__':raise SystemExit(main(sys.argv[1:]))
