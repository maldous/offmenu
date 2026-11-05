"""Create one external nonsecret staging tree; never execute maintained code.

Root reviews this source and the complete input manifest before execution.
Root-approved versioned operation data; no per-upgrade code constants.
Only fixed read-only Git commands; no maintained imports or live effects.
"""
import argparse
import ast
import copy
import hashlib
import json
import os
from pathlib import PurePosixPath
import re
import stat
import sys
import subprocess

LIMIT = 16 * 1024 * 1024
REWRITES = {'actual_manifest': ('metadata/source-manifest.json', ['actual_manifest', 'path']), 'bundle': ('metadata/accepted-source.bundle', ['files', 'bundle', 'path']), 'config': ('metadata/config.json', ['files', 'config', 'path']), 'delta': ('metadata/source-delta.json', ['files', 'delta', 'path']), 'grant': ('metadata/js-grant.json', ['Root_refill_workflow', 'grant_source', 'path']), 'ingredient_context': ('metadata/ingredient-context.json', ['files', 'ingredient_context', 'path']), 'installed_baseline': ('metadata/installed-baseline.json', ['actual_old_publisher', 'source', 'path']), 'old_hashes': ('metadata/old-installed-hashes.json', ['actual_installed_before', 'source', 'path']), 'operator_source_pins': ('metadata/operator-source-pins.json', ['files', 'operator_source_pins', 'path']), 'policy': ('metadata/policy.json', ['files', 'policy', 'path']), 'publisher_patch': ('metadata/publisher_patch.json', ['files', 'publisher_patch', 'path']), 'qualification': ('metadata/candidate-registry-qualification.json', ['uid984_qualification_receipt', 'path']), 'root_role': ('metadata/root-role.json', ['Root_selected_role', 'path']), 'selections': ('metadata/selections.json', ['files', 'selections', 'path']), 'template': ('metadata/native-review-template.json', ['files', 'template', 'path']), 'workflow': ('metadata/workflow.json', ['Root_refill_workflow', 'reference', 'path'])}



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


def read_ref(ref, *, live=False):
    need(type(ref) is dict and set(ref)=={'path','sha256','bytes','uid'}
         and type(ref['sha256']) is str and re.fullmatch('[0-9a-f]{64}',ref['sha256'])
         and type(ref['bytes']) is int and 0<=ref['bytes']<=LIMIT
         and type(ref['uid']) is int and 0<=ref['uid']<4294967295,'exact_input_ref')
    parts=path_parts(ref['path']);need(parts,'input_file_required')
    need(parts[0]!='etc' or live and ref['path'] in LIVE_PATHS,'private_config_read_forbidden')
    parent=directory(str(PurePosixPath(ref['path']).parent))
    try: fd=os.open(parts[-1],os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent)
    finally: os.close(parent)
    try:
        before=os.fstat(fd)
        need(stat.S_ISREG(before.st_mode) and before.st_nlink==1 and before.st_uid==ref['uid']
             and before.st_size==ref['bytes'],'input_custody_or_bound')
        raw=b''
        while len(raw)<=ref['bytes']:
            chunk=os.read(fd,min(1048576,ref['bytes']+1-len(raw)))
            if not chunk: break
            raw+=chunk
        after=os.fstat(fd)
        keys=('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')
        need(all(getattr(before,k)==getattr(after,k) for k in keys)
             and len(raw)==ref['bytes'] and sha(raw)==ref['sha256'],'unstable_or_changed_input')
        return raw
    finally: os.close(fd)


def plain_ref(ref): return {k:ref[k] for k in ('path','sha256')}


def at(value, pointer):
    need(type(pointer) is list and 1<=len(pointer)<=16,'bounded_pointer')
    for key in pointer:
        need(type(value) is dict and type(key) is str and key in value,'missing_pointer')
        value=value[key]
    return value


def replace(value, pointer, expected, new):
    need(at(value,pointer)==expected,'rewrite_original_mismatch')
    parent=value
    for key in pointer[:-1]: parent=parent[key]
    parent[pointer[-1]]=new


def epoch(value):
    need(type(value) is dict and set(value)=={'head','tree'}
         and all(type(v) is str and re.fullmatch('[0-9a-f]{40}',v) for v in value.values()), 'epoch_schema')
    return value


def target_path(head):
    epoch({'head':head,'tree':head})
    return '/opt/offmenu-adoption-'+head[:12]


def pin_map(value):
    need(type(value) is dict and 0<len(value)<=128,'source_pin_map')
    for name,pin in value.items():
        path_parts(name,False)
        need(name.startswith(('tools/delivery/','src/offmenu/','config/','contracts/'))
             or name=='repository-standard.json','source_scope')
        need(type(pin) is str and re.fullmatch('[0-9a-f]{64}',pin),'source_pin')
    return value


def git(root,*args):
    # No shell, filters, hooks, user config, pager, fsmonitor or replace objects.
    result=subprocess.run(['/usr/bin/git','--no-pager','--no-replace-objects',
        '-c','safe.directory='+root,'-c','core.fsmonitor=false',
        '-c','core.hooksPath=/dev/null','-C',root,*args],
        env={'PATH':'/usr/bin:/bin','HOME':'/nonexistent','GIT_CONFIG_NOSYSTEM':'1',
             'GIT_CONFIG_GLOBAL':'/dev/null','GIT_TERMINAL_PROMPT':'0'},
        stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=30,check=False)
    need(result.returncode==0 and len(result.stdout)<=LIMIT,'source_git_evidence')
    return result.stdout


def source_bytes(index, expected, head, tree):
    need(type(index) is dict and set(index)=={'head','tree','source_root','files'}
         and index['head']==head and index['tree']==tree,'source_index_epoch')
    root=index['source_root'];path_parts(root)
    need(root.startswith('/home/user/src/') and '/.git' not in root.split('/src/',1)[1], 'source_root_scope')
    fd=directory(root);os.close(fd)
    need(git(root,'rev-parse','--show-toplevel').decode().strip()==root
         and git(root,'rev-parse','HEAD').decode().strip()==head
         and git(root,'rev-parse','HEAD^{tree}').decode().strip()==tree,'actual_source_epoch')
    need(type(index['files']) is dict and set(index['files'])==set(expected),'closed_source_closure')
    inventory=set(git(root,'ls-tree','-r','--name-only',head).decode().splitlines())
    raws={}
    for name,ref in index['files'].items():
        need(ref['path']==root+'/'+name and ref['sha256']==expected[name], 'source_root_binding')
        raw=read_ref(ref)
        need(git(root,'show',head+':'+name)==raw,'actual_git_blob')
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


def preserve_policy(old,new,head,pins,template_pin):
    need(old.get('schema')==new.get('schema')=='offmenu-owner-policy-intake/1','policy_schema_migration_held')
    need(new.get('source_head')==head and new['delivery_tail']['source_head']==head
         and new['delivery_tail']['review_template_sha256']==template_pin,'policy_target_bindings')
    normalized=copy.deepcopy(new)
    normalized['source_head']=old['source_head']
    for field in ('source_head','review_template_sha256'):
        normalized['delivery_tail'][field]=old['delivery_tail'][field]
    old_grants=old['new_work']['grants'];new_grants=normalized['new_work']['grants']
    need(type(old_grants) is list and len(old_grants)==len(new_grants),'ordered_grants')
    for previous,current in zip(old_grants,new_grants):
        producer=current['producer']
        need(producer['source_sha256']==pins[producer['source_path']], 'grant_producer_pin')
        producer['source_sha256']=previous['producer']['source_sha256']
    need(normalized==old,'policy_grants_or_unknown_drift')


def metadata_outputs(safe,plan,raws,target):
    rows={row['name']:row for row in safe['metadata_readset']}
    need(len(rows)==len(safe['metadata_readset']) and set(rows)==set(REWRITES)|
         {'asset_plan_original','qualified_view','qualified_spec','role_source_policy','import_manifest'}, 'metadata_schema_migration_held')
    need(set(raws)==set(rows) and rows['asset_plan_original']['source']==safe['source_plan'], 'closed_metadata_readset')
    qualification=obj(raws['qualification'])
    need(plan['qualified_candidate_public_view']==rows['qualified_view']['source']
         and qualification['public_view']==rows['qualified_view']['source']
         and qualification['spec']==rows['qualified_spec']['source'],'immutable_qualification_refs')
    derived=copy.deepcopy(plan);outputs={}
    for name,(relative,pointer) in REWRITES.items():
        row=rows[name]
        need(row['destination_relative']==relative and row['outer_plan_path_rewrites']==[pointer]
             and row['mode']=='copy_unchanged_bytes' and row['sha256_unchanged'] is True,'rewrite_allowlist')
        outputs[relative]=raws[name]
        replace(derived,pointer,row['source']['path'],target+'/'+relative)
    for name,leaf in (('qualified_spec','candidate_public_spec'),('role_source_policy','role_source_policy')):
        relative='metadata/'+name.replace('_','-')+'.json'
        outputs[relative]=raws[name]
        need(leaf not in derived or derived[leaf]==rows[name]['source'],'original_optional_ref')
        derived[leaf]={'path':target+'/'+relative,'sha256':sha(raws[name])}
    # All payloads stay byte-identical; opaque histories and original refs remain.
    outputs['metadata/publisher-asset-plan.json']=wire(derived)
    return outputs


LIVE_PATHS={'/etc/offmenu-stokowski-current/current.json',
            '/etc/offmenu-stokowski-current/binding.json',
            '/etc/offmenu-publisher/config.json',
            '/opt/offmenu-publisher/native-harness-closure.json'}


def read_live(ref):
    # Hash only private publisher bytes; never return or export them.
    need(ref.get('path') in LIVE_PATHS and ref.get('uid')==0,'live_before_scope')
    fd=directory(str(PurePosixPath(ref['path']).parent),sealed=True);os.close(fd)
    raw=read_ref(ref,live=True)
    return raw if ref['path']=='/etc/offmenu-stokowski-current/current.json' else None


def preflight(manifest, *, verify_live=True):
    need(type(manifest) is dict and set(manifest)=={'version','kind','project','baseline','target',
         'safe_manifest','source_plan','source_index','metadata_inputs','publisher_helper','runtime_files','live_before'},'complete_manifest_required')
    need(type(manifest['version']) is int and manifest['version']==2
         and manifest['kind']=='root-bootstrap-sealing' and manifest['project']=='offmenu','operation_schema_or_project')
    before=epoch(manifest['baseline']);after=epoch(manifest['target'])
    need(before!=after,'no_upgrade_epoch')
    target=target_path(after['head'])
    safe=obj(read_ref(manifest['safe_manifest']))
    need(safe['version']==2 and safe['kind']=='root-bootstrap-readset' and safe['project']=='offmenu'
         and safe['head']==after['head'] and safe['tree']==after['tree']
         and safe['source_plan']==plain_ref(manifest['source_plan'])
         and safe['helper']==plain_ref(manifest['publisher_helper']),'approved_safe_bindings')
    rows={r['name']:r for r in safe['metadata_readset']};inputs=manifest['metadata_inputs']
    need(set(inputs)==set(rows),'closed_metadata_inputs')
    raws={}
    for name,row in rows.items():
        need(plain_ref(inputs[name])==row['source'] and inputs[name]['bytes']==row['bytes'], 'approved_metadata_ref')
        raws[name]=read_ref(inputs[name])
    need(inputs['asset_plan_original']==manifest['source_plan'],'original_plan_ref')
    plan=obj(raws['asset_plan_original'])
    need(plan['head']==after['head'] and plan['tree']==after['tree']
         and plan['actual_source']==before['head'],'plan_epoch')
    capture=obj(raws['installed_baseline']);before_packet=obj(raws['old_hashes'])
    need(capture['stage']=='installed' and capture['head']==before['head'] and capture['tree']==before['tree']
         and before_packet['source_head']==before['head'] and before_packet['source_tree']==before['tree'], 'actual_baseline_capture')
    live=manifest['live_before']
    need(type(live) is list and len(live)==len(LIVE_PATHS) and {r['path'] for r in live}==LIVE_PATHS,'four_live_before')
    need({r['path']:r['sha256'] for r in live}==plan['actual_installed_before']['pins'],'plan_live_before')
    need({r['path']:r['sha256'] for r in before_packet['files']}==plan['actual_installed_before']['pins']
         and before_packet['capture']==rows['installed_baseline']['source'], 'baseline_packet_binding')
    cfg=obj(raws['config']);patch=obj(raws['publisher_patch'])
    need(cfg['version']==1 and cfg['source_head']==after['head'],'config_schema_migration_held')
    need(sha(raws['role_source_policy'])==plan['actual_installed_before']['policy_preserved']['reference']['sha256'],
         'installed_policy_binding')
    if verify_live:
        live_raw={r['path']:read_live(r) for r in live}
        current=obj(live_raw['/etc/offmenu-stokowski-current/current.json'])
        need(current['version']==cfg['version'] and current['source_head']==before['head']
             and current['owner_intake_policy']['sha256']==sha(raws['role_source_policy'])
             and all(cfg.get(k)==current.get(k) for k in ('owner','project_route','project_routes','runtime_root')),
             'current_schema_owner_project_epoch')
    fields=patch['set_fields']
    need(fields['native_policy.source_head']==after['head'],'publisher_target_epoch')
    pins={}
    imports=obj(raws['import_manifest'])
    need(imports['version']==1 and imports['head']==after['head'] and imports['tree']==after['tree'],'import_manifest_epoch')
    for declared in (cfg['source_sha256'],fields['native_policy.source_sha256'],fields['codePins'],imports['files']):
        for name,pin in pin_map(declared).items():
            need(name not in pins or pins[name]==pin,'conflicting_source_pins');pins[name]=pin
    preserve_policy(obj(raws['role_source_policy']),obj(raws['policy']),after['head'],pins,sha(raws['template']))
    outputs=metadata_outputs(safe,plan,raws,target)
    outputs.update(source_bytes(obj(read_ref(manifest['source_index'])),pins,after['head'],after['tree']))
    helper=manifest['publisher_helper'];outputs['helpers/publisher-stage-helper.py']=read_ref(helper)
    need(type(manifest['runtime_files']) is list and 1<=len(manifest['runtime_files'])<=8,'runtime_readset')
    for ref in manifest['runtime_files']:
        need(ref['uid']==0,'root_runtime_custody');read_ref(ref)
    validate_output_names(outputs)
    return target,outputs


def validate_output_names(outputs):
    need(type(outputs) is dict and 1<=len(outputs)<=128,'bounded_output_set')
    for name,raw in outputs.items():
        need(not any(str(parent) in outputs for parent in PurePosixPath(name).parents),'output_prefix_collision')
        path_parts(name,False)
        need(type(raw) is bytes and len(raw)<=LIMIT and name!='seal-receipt.json','bounded_output')


def stage_target(target):
    need(type(target) is str and re.fullmatch('/opt/offmenu-adoption-[0-9a-f]{12}',target),
         'derived_stage_target_only')


def write_tree(target, outputs, manifest_pin):
    """Called only after complete preflight; failures leave a visible partial tree."""
    stage_target(target)
    validate_output_names(outputs)
    parent=directory(str(PurePosixPath(target).parent),sealed=True)
    try:
        try: os.mkdir(PurePosixPath(target).name,0o755,dir_fd=parent)
        except FileExistsError: raise Refused('prior_directory_requires_reconcile') from None
    finally: os.close(parent)
    directories={target}
    for name,raw in sorted(outputs.items()):
        parts=path_parts(name,False);current=target
        for part in parts[:-1]:
            child=current+'/'+part
            if child not in directories:
                fd=directory(current,sealed=True)
                try: os.mkdir(part,0o755,dir_fd=fd)
                finally: os.close(fd)
                directories.add(child)
            current=child
        fd=directory(current,sealed=True)
        try: out=os.open(parts[-1],os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
        finally: os.close(fd)
        try:
            no_acl(out);os.fchown(out,0,0)
            with os.fdopen(out,'wb',closefd=False) as stream:
                stream.write(raw);stream.flush();os.fchmod(out,0o444);os.fsync(out)
        finally: os.close(out)
    receipt=wire({'version':1,'kind':'root-bootstrap-sealing-receipt-v2','manifest_sha256':manifest_pin,
                  'target':target,
                  'files':{name:{'sha256':sha(raw),'bytes':len(raw)} for name,raw in sorted(outputs.items())},
                  'scope':'Bootstrap immutable nonsecret copies only; no helper executed; no validator/settings/operator or installed/adopted claim.'})
    fd=directory(target,sealed=True)
    try:
        out=os.open('seal-receipt.json',os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
        try:
            no_acl(out);os.fchown(out,0,0)
            with os.fdopen(out,'wb',closefd=False) as stream:
                stream.write(receipt);stream.flush();os.fchmod(out,0o444);os.fsync(out)
        finally: os.close(out)
    finally: os.close(fd)
    for name in sorted(directories,key=len,reverse=True):
        fd=directory(name,sealed=True)
        try: os.fchmod(fd,0o755);os.fsync(fd)
        finally: os.close(fd)
    return {'path':target+'/seal-receipt.json','sha256':sha(receipt)}


def reconcile(target, outputs, manifest_pin):
    """Read-only verification; even an exact prior tree never triggers copying."""
    stage_target(target)
    validate_output_names(outputs)
    fd=directory(target,sealed=True)
    try:
        need(stat.S_IMODE(os.fstat(fd).st_mode)==0o755,'sealed_directory_mode')
        found=set();seen=[0]
        allowed_dirs={str(PurePosixPath(name).parent) for name in outputs}
        allowed_dirs |= {str(parent) for name in outputs for parent in PurePosixPath(name).parents if str(parent)!='.'}
        def visit(directory_fd,prefix=''):
            for name in os.listdir(directory_fd):
                seen[0]+=1;need(seen[0]<=256,'bounded_stage_reconciliation')
                info=os.stat(name,dir_fd=directory_fd,follow_symlinks=False)
                relative=prefix+name
                if stat.S_ISDIR(info.st_mode):
                    need(relative in allowed_dirs,'unexpected_stage_directory')
                    need(info.st_uid==0 and stat.S_IMODE(info.st_mode)==0o755,'sealed_directory_mode')
                    child=os.open(name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=directory_fd)
                    try:no_acl(child);visit(child,relative+'/')
                    finally:os.close(child)
                else:
                    need(stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1
                         and stat.S_IMODE(info.st_mode)==0o444,'sealed_file_custody')
                    item=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=directory_fd)
                    try:no_acl(item)
                    finally:os.close(item)
                    found.add(relative)
        visit(fd)
        need(found==set(outputs)|{'seal-receipt.json'},'reconcile_exact_file_set')
    finally:os.close(fd)
    for name,raw in outputs.items():
        read_ref(dict(path=target+'/'+name,sha256=sha(raw),bytes=len(raw),uid=0))
    p=target+'/seal-receipt.json';parts=path_parts(p);fd=directory(target,sealed=True)
    try:info=os.stat(parts[-1],dir_fd=fd,follow_symlinks=False)
    finally:os.close(fd)
    need(info.st_size<=LIMIT,'receipt_bound')
    # Rebuild expected receipt rather than trust a prior directory's assertions.
    expected=wire({'version':1,'kind':'root-bootstrap-sealing-receipt-v2','manifest_sha256':manifest_pin,
                   'target':target,
                   'files':{name:{'sha256':sha(raw),'bytes':len(raw)} for name,raw in sorted(outputs.items())},
                   'scope':'Bootstrap immutable nonsecret copies only; no helper executed; no validator/settings/operator or installed/adopted claim.'})
    read_ref(dict(path=p,sha256=sha(expected),bytes=len(expected),uid=0))
    return {'path':p,'sha256':sha(expected),'status':'reconciled-existing-no-writes'}


def read_approval(path,pin,size):
    ref=dict(path=path,sha256=pin,bytes=size,uid=0)
    fd=directory(str(PurePosixPath(path).parent),sealed=True)
    try:
        item=os.open(PurePosixPath(path).name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
        try:
            need(stat.S_IMODE(os.fstat(item).st_mode)==0o444,'root_approval_mode');no_acl(item)
        finally:os.close(item)
    finally:os.close(fd)
    return read_ref(ref)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation',choices=['preflight','seal','reconcile'])
    parser.add_argument('--manifest',required=True);parser.add_argument('--sha256',required=True)
    parser.add_argument('--bytes',type=int,required=True)
    args=parser.parse_args(argv)
    try:
        need(os.getuid()==os.geteuid()==0,'Root_required')
        # Approval data itself must be Root-sealed, not merely a worker hash claim.
        fd=directory(str(PurePosixPath(args.manifest).parent),sealed=True);os.close(fd)
        manifest=obj(read_approval(args.manifest,args.sha256,args.bytes))
        target,outputs=preflight(manifest,verify_live=args.operation!='reconcile')
        if args.operation=='preflight':
            value={'status':'preflight-only-no-writes','target':target,
                   'outputs':{n:{'path':target+'/'+n,'sha256':sha(r),'bytes':len(r)} for n,r in outputs.items()}}
        elif args.operation=='seal':value=write_tree(target,outputs,args.sha256)
        else:value=reconcile(target,outputs,args.sha256)
        sys.stdout.buffer.write(wire(value));return 0
    except Exception:
        sys.stderr.write('Root sealing preparation refused; no overwrite or repair attempted\n');return 2


if __name__=='__main__':raise SystemExit(main())
