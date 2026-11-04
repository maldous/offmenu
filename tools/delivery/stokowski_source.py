"""Private project source acquisition; installed controller pins stay separate.

The caller supplies owner-qualified acceptance. A Git branch tip, a clone and
this module's receipt never grant source acceptance or dispatch permission.
"""
import os
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import errno
import stat
import ast
from uuid import UUID

from symphony_capacity import AdmissionError, valid_branch
from stokowski_adapter import clone_current_workspace
from stokowski_worker import child_environment


def project_assessment_context(config, policy, project_id, *, identifier=None):
    """Read a finite protected assessment grant, never a task-supplied context.

    This checks source/input authority only. Current ownership, executor and
    resource admission still belong to the existing qualification boundary.
    No repository acquisition, provider, Pool or filesystem mutation occurs.
    """
    from native_harness_contract import validate_project_binding, ContractError
    from stokowski_adapter import protected_owner_bytes
    contexts = policy.get('project_contexts', {})
    if type(contexts) is not dict:
        raise AdmissionError('project_assessment_context')
    descriptor = contexts.get(project_id)
    if descriptor is None:
        return None
    try:
        if type(descriptor) is not dict or set(descriptor) != {'binding','source_repository'}:
            raise ValueError('descriptor')
        binding = validate_project_binding(descriptor['binding'])
        if (binding['project_id'] != project_id or binding['role'] != 'assessment'
            or binding['repository'] != 'maldous/CircularQuay'):
            raise ValueError('selection')
        reference = binding['authority']
        raw = protected_owner_bytes(Path(reference['path']))
        if len(raw) > 262144 or hashlib.sha256(raw).hexdigest() != reference['sha256']:
            raise ValueError('authority pin')
        def unique(pairs):
            result = {}
            for key,value in pairs:
                if key in result: raise ValueError('duplicate authority key')
                result[key] = value
            return result
        authority = json.loads(raw,object_pairs_hook=unique)
        if (type(authority) is not dict or set(authority) != {'schema','owner','project_id',
            'repository','source','issue','rights','inputs','output_checks','executor','review_owner'}
            or authority['schema'] != 'project-readonly-authority/1'
            or authority['owner'] != config['owner']
            or any(authority[k] != binding[k] for k in ('project_id','repository','source'))
            or authority['rights'] != 'source-readonly-assessment'
            or authority['executor'] != 'native-readonly-qualification-v1'
            or type(authority['review_owner']) is not str or not authority['review_owner'].strip()
            or len(authority['review_owner']) > 256):
            raise ValueError('authority')
        issue = authority['issue']
        if (type(issue) is not dict or set(issue) != {'identifier','id','assignee_id'}
            or not re.fullmatch(r'UIF-[1-9][0-9]*',str(issue['identifier']))
            or str(UUID(issue['id'])) != issue['id']
            or issue['assignee_id'] is not None and str(UUID(issue['assignee_id'])) != issue['assignee_id']
            or identifier is not None and identifier != issue['identifier']):
            raise ValueError('unit')
        checks = authority['output_checks']
        if (type(checks) is not list or not 1 <= len(checks) <= 16
            or any(type(v) is not str or not v.strip() or len(v) > 4096 for v in checks)
            or len(set(checks)) != len(checks)):
            raise ValueError('output checks')
        inputs = authority['inputs']
        if (type(inputs) is not dict or set(inputs) != {'source','retained'}
            or type(inputs['source']) is not list or not 1 <= len(inputs['source']) <= 64
            or type(inputs['retained']) is not list or not 1 <= len(inputs['retained']) <= 8):
            raise ValueError('inputs')
        repository = Path(descriptor['source_repository'])
        if not repository.is_absolute() or repository != repository.resolve():
            raise ValueError('repository path')
        seen = set()
        for group,refs in inputs.items():
            for ref in refs:
                if (type(ref) is not dict or set(ref) != {'path','sha256'}
                    or type(ref['path']) is not str
                    or not re.fullmatch('[0-9a-f]{64}',str(ref['sha256']))
                    or (group,ref['path']) in seen):
                    raise ValueError('input ref')
                seen.add((group,ref['path']))
                path = Path(ref['path'])
                if group == 'source':
                    if (path.is_absolute() or path.as_posix() != ref['path']
                        or not path.parts or any(p in ('.','..') for p in path.parts)
                        or path.parts[0] == '.git' or '\\' in ref['path']):
                        raise ValueError('source input path')
                else:
                    data = protected_owner_bytes(path)
                    if len(data) > 1048576 or hashlib.sha256(data).hexdigest() != ref['sha256']:
                        raise ValueError('retained input pin')
        return dict(binding=binding,source_repository=str(repository),authority=authority)
    except (ContractError,ValueError,TypeError,KeyError,OSError) as error:
        raise AdmissionError('project_assessment_authority: '+str(error)) from error


def read_project_assessment_source(config, policy, project_id, identifier):
    """Qualify immutable Git inputs without comparing them to CONTROL files."""
    from native_harness_contract import validate_project_source, ContractError
    context = project_assessment_context(config,policy,project_id,identifier=identifier)
    if context is None:
        raise AdmissionError('project_assessment_context_missing')
    binding = context['binding'];repository = Path(context['source_repository'])
    selected = dict(repository=binding['repository'],**binding['source'])
    try:
        validate_project_source(selected,binding,project_id=project_id,role='assessment')
        if (_git(repository,'rev-parse','--show-toplevel') != str(repository)
            or _git(repository,'remote','get-url','origin') != 'git@github.com:'+binding['repository']+'.git'
            or _git(repository,'rev-parse',selected['head']+'^{tree}') != selected['tree']
            or _git(repository,'rev-parse','HEAD') != selected['head']
            or _git(repository,'rev-parse','refs/heads/'+selected['branch']) != selected['head']):
            raise ValueError('repository/source binding')
        git_directory=Path(_git(repository,'rev-parse','--absolute-git-dir'))
        for path in (repository,git_directory):
            info=path.lstat()
            if (path!=path.resolve() or not stat.S_ISDIR(info.st_mode)
                or info.st_uid!=os.getuid() or info.st_mode & 0o022):
                raise ValueError('source custody')
        for ref in context['authority']['inputs']['source']:
            target = selected['head']+':'+ref['path']
            entry = _git(repository,'ls-tree',selected['head'],'--',ref['path']).split()
            if entry[:2] not in (['100644','blob'],['100755','blob']):
                raise ValueError('source input type')
            if int(_git(repository,'cat-file','-s',target)) > 1048576:
                raise ValueError('source input bound')
            # Hash raw blobs: text decoding/strip would change pinned bytes.
            data = subprocess.check_output(['git','-c','safe.directory='+str(repository),
                '-C',str(repository),'show',target],env=child_environment(os.environ),timeout=30)
            if hashlib.sha256(data).hexdigest() != ref['sha256']:
                raise ValueError('source input pin')
    except (ContractError,ValueError,OSError,subprocess.CalledProcessError) as error:
        raise AdmissionError('project_assessment_source: '+str(error)) from error
    return dict(selected,checkout=str(repository),ref=binding['authority'],
        accepted=dict(**binding['source'],evidence=binding['authority']))


def _git(repository, *arguments):
    environment = child_environment(os.environ)
    environment['GIT_TERMINAL_PROMPT'] = '0'
    return subprocess.check_output(['git','-c','safe.directory='+str(repository),
        '-C',str(repository),*arguments],text=True,env=environment).strip()


def materialize_accepted_project_source(repository, destination, *, head, tree, branch):
    """Bundle only the immutable accepted ref; checkout its exact revision.

    No source checkout/HEAD changes; only the scoped immutable ref is used.
    The existing proven clone helper normalizes the final private workspace.
    """
    repository,destination = Path(repository),Path(destination)
    if (not repository.is_absolute() or repository != repository.resolve()
        or not destination.is_absolute() or destination != destination.resolve()
        or repository.is_relative_to(destination)
        or not re.fullmatch('[0-9a-f]{40}',str(head))
        or not re.fullmatch('[0-9a-f]{40}',str(tree)) or not valid_branch(branch)):
        raise AdmissionError('project_source_path_or_identity')
    if _git(repository,'rev-parse','--show-toplevel') != str(repository):
        raise AdmissionError('project_source_repository_root')
    if _git(repository,'rev-parse',head+'^{tree}') != tree:
        raise AdmissionError('project_source_tree')
    reference = 'refs/offmenu/accepted/'+head
    if _git(repository,'rev-parse',reference) != head:
        raise AdmissionError('project_source_accepted_ref')
    if destination.exists():
        clone_current_workspace(repository,destination,head,branch)
        return
    destination.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    preparation = Path(tempfile.mkdtemp(prefix='.'+destination.name+'-accepted-',
                                       dir=destination.parent))
    bundle = preparation/'develop.bundle'
    subprocess.run(['git','-c','safe.directory='+str(repository),'-C',str(repository),
        'bundle','create',str(bundle),reference],check=True,
        capture_output=True,env=child_environment(os.environ),timeout=90)
    selected = preparation/'selected'
    subprocess.run(['git','init','--quiet',str(selected)],
        check=True,capture_output=True,env=child_environment(os.environ),timeout=90)
    subprocess.run(['git','-C',str(selected),'fetch','--no-tags','--no-write-fetch-head',
        str(bundle),reference+':refs/heads/'+branch],check=True,capture_output=True,
        env=child_environment(os.environ),timeout=90)
    subprocess.run(['git','-C',str(selected),'-c','core.hooksPath=/dev/null',
        'checkout',branch],check=True,capture_output=True,
        env=child_environment(os.environ))
    clone_current_workspace(selected,destination,head,branch)
    if (_git(destination,'rev-parse','HEAD') != head
        or _git(destination,'rev-parse','HEAD^{tree}') != tree):
        raise AdmissionError('project_source_acquisition_drift')


def _bytes(value):
    return (json.dumps(value,sort_keys=True,separators=(',',':'))+'\n').encode()


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _record(path):
    if path != path.resolve() or not path.is_file() or path.stat().st_uid != os.getuid():
        raise AdmissionError('project_source_private_record')
    return json.loads(path.read_bytes())


def _immutable(path, value):
    raw = _bytes(value)
    if path.exists():
        if path != path.resolve() or path.read_bytes() != raw:
            raise AdmissionError('project_source_immutable_drift')
        return
    fd = os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'wb') as stream:
        os.fchmod(stream.fileno(),0o600)
        stream.write(raw);stream.flush();os.fsync(stream.fileno())
    directory = os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try: os.fsync(directory)
    finally: os.close(directory)


def _accepted(value):
    if (not isinstance(value,dict) or set(value) != {'repository','branch','head','tree','evidence'}
        or value['repository'] != 'maldous/offmenu' or value['branch'] != 'develop'
        or any(not re.fullmatch('[0-9a-f]{40}',str(value[k])) for k in ('head','tree'))
        or not isinstance(value['evidence'],dict) or set(value['evidence']) != {'path','sha256'}):
        raise AdmissionError('project_source_accepted_shape')
    evidence = value['evidence'];path = Path(evidence['path'])
    if (not path.is_absolute() or path != path.resolve() or not path.is_file()
        or not re.fullmatch('[0-9a-f]{64}',str(evidence['sha256']))
        or _sha(path) != evidence['sha256']):
        raise AdmissionError('project_source_accepted_evidence_drift')
    # Semantic acceptance is exclusively the trusted native accessor's job.
    return value


def _snapshot(repository):
    return dict(head=_git(repository,'rev-parse','HEAD'),
        branch=_git(repository,'branch','--show-current'),
        tracked_status=_git(repository,'--no-optional-locks','status','--porcelain','--untracked-files=no'))


def _source_paths(config, identifier, policy):
    if not re.fullmatch(r'UIF-[1-9][0-9]*',identifier):
        raise AdmissionError('project_source_issue')
    if (Path(config['runtime_root'])/'role-sources'/(identifier+'.json')).exists():
        raise AdmissionError('task_source_role_conflict')
    descriptor = policy.get('project_source',{})
    if (set(descriptor) != {'repository','branch','origin','source_repository','seed','accepted_facts_path'}
        or descriptor['repository'] != 'maldous/offmenu' or descriptor['branch'] != 'develop'
        or descriptor['origin'] != 'git@github.com:maldous/offmenu.git'
        or not isinstance(descriptor['seed'],dict) or set(descriptor['seed']) != {'head','tree'}
        or any(not re.fullmatch('[0-9a-f]{40}',str(descriptor['seed'][k])) for k in ('head','tree'))):
        raise AdmissionError('project_source_owner_policy')
    repository = Path(descriptor['source_repository'])
    if (not repository.is_absolute() or repository != repository.resolve()
        or _git(repository,'rev-parse','--show-toplevel') != str(repository)
        or _git(repository,'remote','get-url','origin') != descriptor['origin']):
        raise AdmissionError('project_source_repository_binding')
    private_root = Path(config['runtime_root'])
    root = private_root/'project-sources'
    selection_path = root/(identifier+'.json')
    facts = Path(descriptor['accepted_facts_path'])
    if (not private_root.is_absolute() or private_root != private_root.resolve()
        or any(path != path.resolve() or not path.is_relative_to(private_root)
               for path in (root,selection_path))
        or not facts.is_absolute() or facts != facts.resolve()
        or (facts != Path('/var/lib/offmenu-publisher/accepted-sources/latest.json')
            and not facts.is_relative_to(private_root))):
        raise AdmissionError('project_source_private_path')
    route = {k:descriptor[k] for k in ('repository','branch','origin','source_repository')}
    return descriptor,repository,root,selection_path,route


def _read_checkout(checkout, head, tree, branch):
    """Retained custody/identity checks without a creation-capable code path."""
    if checkout != checkout.resolve() or not checkout.is_dir():
        raise AdmissionError('project_source_not_materialized')
    fd = os.open(checkout,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        for _,_,files,directory in os.fwalk('.',dir_fd=fd,follow_symlinks=False):
            info = os.fstat(directory)
            if info.st_uid != os.getuid() or info.st_mode & 0o022:
                raise AdmissionError('project_source_checkout_custody')
            try: os.getxattr(directory,'system.posix_acl_default')
            except OSError as error:
                if error.errno != errno.ENODATA: raise
            else: raise AdmissionError('project_source_checkout_custody')
            for name in files:
                info = os.stat(name,dir_fd=directory,follow_symlinks=False)
                if stat.S_ISLNK(info.st_mode): continue
                if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or info.st_nlink != 1 or info.st_mode & 0o022):
                    raise AdmissionError('project_source_checkout_custody')
    finally: os.close(fd)
    if (_git(checkout,'rev-parse','HEAD') != head
        or _git(checkout,'rev-parse','HEAD^{tree}') != tree
        or _git(checkout,'branch','--show-current') != branch
        or _git(checkout,'--no-optional-locks','status','--porcelain','--untracked-files=all')
        or (checkout/'.git/objects/info/alternates').exists()):
        raise AdmissionError('project_source_checkout_drift')


def validation_target_source(repository, head, targets):
    """Check real target bytes at the selected commit before acquisition/effects."""
    if not isinstance(targets,list) or not 1 <= len(targets) <= 4 or len(set(targets)) != len(targets):
        raise AdmissionError('task_source_validation_targets')
    for target in targets:
        if not isinstance(target,str) or not re.fullmatch(
                r'test_[A-Za-z0-9_]+\.[A-Za-z_][A-Za-z0-9_]*\.test_[A-Za-z0-9_]+',target):
            raise AdmissionError('task_source_validation_targets')
        module,cls,method=target.split('.')
        name='tests/delivery/'+module+'.py'
        try:
            entry=_git(repository,'ls-tree',head,'--',name).split()
            if entry[:2] not in (['100644','blob'],['100755','blob']):
                raise AdmissionError('task_source_validation_source')
            if int(_git(repository,'cat-file','-s',head+':'+name)) > 1048576:
                raise AdmissionError('task_source_validation_source')
            tree=ast.parse(_git(repository,'show',head+':'+name))
        except (OSError,subprocess.CalledProcessError,ValueError,SyntaxError) as error:
            raise AdmissionError('task_source_validation_source') from error
        if not any(isinstance(c,ast.ClassDef) and c.name==cls and any(
                isinstance(f,(ast.FunctionDef,ast.AsyncFunctionDef)) and f.name==method for f in c.body)
                for c in tree.body):
            raise AdmissionError('task_source_validation_target_missing')


def validate_task_source_roles(value, contracts):
    """Root-sealed finite control grants; issue text and paths cannot select a role."""
    if (type(value) is not dict or set(value)!={'version','control_repair'}
        or type(value['version']) is not int or value['version']!=1
        or type(value['control_repair']) is not dict or not 1<=len(value['control_repair'])<=32):
        raise AdmissionError('task_source_roles_schema')
    for name,grant in value['control_repair'].items():
        contract=contracts.get(name,{})
        if (type(name) is not str or not re.fullmatch(r'UIF-[1-9][0-9]*',name)
            or type(grant) is not dict or set(grant)!={'repository','role','issue_id','project_id',
                'head','tree','branch','validation_targets'}
            or grant['repository']!='maldous/offmenu' or grant['role']!='control-repair'
            or any(type(grant[k]) is not str or not re.fullmatch('[0-9a-f]{40}',grant[k]) for k in ('head','tree'))
            or not valid_branch(grant['branch'])
            or grant['issue_id']!=contract.get('issue_id') or grant['project_id']!=contract.get('project_id')
            or grant['validation_targets']!=contract.get('validation_targets')):
            raise AdmissionError('task_source_role_binding')
        for key in ('issue_id','project_id'):
            if type(grant[key]) is not str or str(UUID(grant[key]))!=grant[key]:
                raise AdmissionError('task_source_role_binding')
        targets=grant['validation_targets']
        if (type(targets) is not list or not 1<=len(targets)<=4 or len(set(targets))!=len(targets)
            or any(type(t) is not str or not re.fullmatch(
                r'test_[A-Za-z0-9_]+\.[A-Za-z_][A-Za-z0-9_]*\.test_[A-Za-z0-9_]+',t) for t in targets)):
            raise AdmissionError('task_source_validation_targets')
    return value['control_repair']


def _control_role(config, identifier, policy, source):
    grants=validate_task_source_roles(policy['task_source_roles'],policy['contracts'])
    if identifier not in grants:
        raise AdmissionError('task_source_role_not_granted')
    grant=grants[identifier]
    source=Path(source)
    # The protected caller pins this module and SOURCE, never a caller path.
    if (not source.is_absolute() or source!=source.resolve()
        or _git(source,'rev-parse','--show-toplevel')!=str(source)
        or _git(source,'rev-parse','HEAD')!=config['source_head']
        or _git(source,'rev-parse',grant['head']+'^{tree}')!=grant['tree']):
        raise AdmissionError('task_source_control_custody')
    try: _git(source,'merge-base','--is-ancestor',grant['head'],config['source_head'])
    except subprocess.CalledProcessError as error:
        raise AdmissionError('task_source_control_ancestry') from error
    validation_target_source(source,grant['head'],grant['validation_targets'])
    private=Path(config['runtime_root']);root=private/'role-sources'
    selection=root/(identifier+'.json')
    if (not private.is_absolute() or private!=private.resolve()
        or any(q!=q.resolve() or not q.is_relative_to(private) for q in (root,selection))
        or (private/'project-sources'/(identifier+'.json')).exists()):
        raise AdmissionError('task_source_role_conflict')
    return grant,source,root,selection


def read_control_task_source(config, identifier, policy, source):
    """Pure retained-source reader; never constructs a new selection or checkout."""
    grant,source,root,selection_path=_control_role(config,identifier,policy,source)
    if not selection_path.exists(): raise AdmissionError('task_source_not_materialized')
    selection=_record(selection_path)
    if (set(selection)!={'version','owner','issue','grant','source_repository','owner_policy'}
        or type(selection['version']) is not int or selection['version']!=1
        or selection['owner']!=config['owner'] or selection['issue']!=identifier
        or selection['grant']!=grant or selection['source_repository']!=str(source)):
        raise AdmissionError('task_source_role_selection_drift')
    # Original policy reference is retained provenance, not rebound to a new policy.
    ref=selection['owner_policy']
    from stokowski_adapter import protected_owner_bytes
    if type(ref) is not dict or set(ref)!={'path','sha256'}:
        raise AdmissionError('task_source_role_authority_drift')
    original=protected_owner_bytes(Path(ref['path']))
    if hashlib.sha256(original).hexdigest()!=ref['sha256']:
        raise AdmissionError('task_source_role_authority_drift')
    authority=json.loads(original)
    if (authority.get('owner')!=config['owner'] or authority.get('task_source_roles',{}).get(
            'control_repair',{}).get(identifier)!=grant):
        raise AdmissionError('task_source_role_authority_drift')
    directory=root/grant['head']/identifier;checkout=directory/'checkout';path=directory/'acquisition.json'
    if directory!=directory.resolve() or not path.exists():
        raise AdmissionError('task_source_role_acquisition_incomplete')
    expected=dict(version=1,selection_sha256=_sha(selection_path),source_checkout=str(checkout),
        base=grant['head'],tree=grant['tree'],branch=grant['branch'],source_repository=str(source),
        role='control-repair')
    if _record(path)!=expected: raise AdmissionError('task_source_role_acquisition_drift')
    _read_checkout(checkout,grant['head'],grant['tree'],grant['branch'])
    return dict(repository=grant['repository'],head=grant['head'],tree=grant['tree'],
        branch=grant['branch'],checkout=str(checkout),accepted=None,
        ref=dict(path=str(path),sha256=_sha(path)))


def acquire_control_task_source(current, identifier, policy, source):
    """Acquire only a protected finite control grant, without changing SOURCE."""
    current.guard()
    if current.read_only or current.stopping or not current.owner_custody:
        raise AdmissionError('task_source_role_owner_required')
    grant,source,root,selection_path=_control_role(current.config,identifier,policy,source)
    if selection_path.exists():
        # Partial/unknown acquisition is retained and never retried here.
        return read_control_task_source(current.config,identifier,policy,source)
    directory=current.private(str(root/grant['head']/identifier))
    checkout=directory/'checkout'
    if directory.exists(): raise AdmissionError('task_source_role_retained_acquisition')
    root.mkdir(parents=True,exist_ok=True,mode=0o700)
    selection=dict(version=1,owner=current.config['owner'],issue=identifier,grant=grant,
        source_repository=str(source),owner_policy=current.config['owner_intake_policy'])
    _immutable(selection_path,selection)  # Intent BEFORE any clone; never replay partials.
    directory.mkdir(parents=True,mode=0o700)
    before=_snapshot(source)
    # Bundle the guarded installed head (including the granted ancestor). Select
    # the exact granted commit/branch privately, never create a ref in SOURCE.
    preparation=Path(tempfile.mkdtemp(prefix='.control-source-',dir=directory))
    bundle=preparation/'control.bundle';selected=preparation/'selected'
    environment=child_environment(os.environ)
    subprocess.run(['git','-c','safe.directory='+str(source),'-C',str(source),'bundle','create',
        str(bundle),'HEAD'],check=True,capture_output=True,env=environment,timeout=90)
    subprocess.run(['git','init','--quiet',str(selected)],check=True,capture_output=True,env=environment,timeout=90)
    subprocess.run(['git','-C',str(selected),'fetch','--no-tags','--no-write-fetch-head',str(bundle),
        'HEAD:refs/offmenu/control/current'],check=True,capture_output=True,env=environment,timeout=90)
    subprocess.run(['git','-C',str(selected),'-c','core.hooksPath=/dev/null','checkout','-b',
        grant['branch'],grant['head']],check=True,capture_output=True,env=environment,timeout=90)
    clone_current_workspace(selected,checkout,grant['head'],grant['branch'])
    if _snapshot(source)!=before: raise AdmissionError('task_source_control_changed')
    current.guard()
    _immutable(directory/'acquisition.json',dict(version=1,selection_sha256=_sha(selection_path),
        source_checkout=str(checkout),base=grant['head'],tree=grant['tree'],branch=grant['branch'],
        source_repository=str(source),role='control-repair'))
    return read_control_task_source(current.config,identifier,policy,source)


def _task_validation_source(config, identifier, policy, repository, selected):
    contract=policy.get('contracts',{}).get(identifier,{})
    if identifier in policy.get('javascript_validation',{}).get('contracts',{}):
        from stokowski_prepare import owner_policy_javascript_profile
        source=dict(repository='maldous/offmenu',head=selected['head'],tree=selected['tree'],
            branch='bugfix/owner-policy-'+identifier.lower()+'-'+selected['head'][:12])
        profile=owner_policy_javascript_profile(config,policy,identifier,contract,source)
        if profile is None: raise AdmissionError('task_source_javascript_profile_missing')
        for name in profile['test_paths']:
            try:
                if (_git(repository,'ls-tree',selected['head'],'--',name).split()[:2]
                    not in (['100644','blob'],['100755','blob'])
                    or int(_git(repository,'cat-file','-s',selected['head']+':'+name))>1048576):
                    raise AdmissionError('task_source_javascript_test_missing')
            except (OSError,subprocess.CalledProcessError,ValueError) as error:
                raise AdmissionError('task_source_javascript_test_missing') from error
    elif contract.get('validation_targets') is not None:
        validation_target_source(repository,selected['head'],contract['validation_targets'])


def preflight_project_source(config, identifier, policy, accepted):
    """Pure accepted-source/target proof before provider or source acquisition."""
    _,repository,_,selection_path,_=_source_paths(config,identifier,policy)
    if selection_path.exists():
        read_project_source(config,identifier,policy)  # Partial custody is not new work.
        return
    selected=_accepted(accepted)
    if _git(repository,'rev-parse',selected['head']+'^{tree}')!=selected['tree']:
        raise AdmissionError('project_source_tree')
    _task_validation_source(config,identifier,policy,repository,selected)


def read_project_source(config, identifier, policy):
    """Read a frozen task source during protected configuration construction.

    The caller has qualified control policy; this cannot construct CurrentWork,
    choose a new accepted revision, create a lock/receipt, fetch or repair data.
    """
    _,repository,root,selection_path,route = _source_paths(config,identifier,policy)
    if not selection_path.exists():
        raise AdmissionError('project_source_not_materialized')
    selection = _record(selection_path)
    if (set(selection) != {'version','owner','issue','route','accepted','control_source_head','source_before'}
        or selection['version'] != 1 or selection['owner'] != config['owner']
        or selection['issue'] != identifier or selection['route'] != route):
        raise AdmissionError('project_source_selection_drift')
    selected = _accepted(selection['accepted'])
    directory = root/selected['head']/identifier
    checkout = directory/'checkout'
    path = directory/'acquisition.json'
    if directory != directory.resolve() or not path.exists():
        raise AdmissionError('project_source_not_materialized')
    branch = 'bugfix/owner-policy-'+identifier.lower()+'-'+selected['head'][:12]
    expected = dict(version=1,selection_sha256=hashlib.sha256(_bytes(selection)).hexdigest(),
        source_checkout=str(checkout),base=selected['head'],tree=selected['tree'],branch=branch,
        evidence=selected['evidence'],source_repository=str(repository),
        source_ref='refs/offmenu/accepted/'+selected['head'])
    if _record(path) != expected:
        raise AdmissionError('project_source_acquisition_receipt_drift')
    _read_checkout(checkout,selected['head'],selected['tree'],branch)
    return {k:expected[k] for k in ('source_checkout','base','branch','tree','evidence')} | dict(
        acquisition_ref=dict(path=str(path),sha256=_sha(path)))


def acquire_project_source(current, issue, policy, accepted):
    """Consume trusted accepted_project_source; never derive acceptance here.

    Only the existing guarded owner boundary calls this with an accessor result.
    Per-issue selection survives later accepted-source advancement. Network
    ambiguity retains one intent and never retries credentials or the fetch.
    """
    import fcntl
    current.guard()
    identifier = issue if isinstance(issue,str) else issue.identifier
    if not re.fullmatch(r'UIF-[1-9][0-9]*',identifier):
        raise AdmissionError('project_source_issue')
    descriptor,repository,root,selection_path,route = _source_paths(current.config,identifier,policy)
    if selection_path.exists():
        selection = _record(selection_path)
        if (set(selection) != {'version','owner','issue','route','accepted','control_source_head','source_before'}
            or selection['version'] != 1 or selection['owner'] != current.config['owner']
            or selection['issue'] != identifier or selection['route'] != route):
            raise AdmissionError('project_source_selection_drift')
        selected = _accepted(selection['accepted'])
    else:
        if (getattr(current,'read_only',False) or getattr(current,'stopping',False)
            or not getattr(current,'owner_custody',None)):
            raise AdmissionError('project_source_not_materialized')
        selected = _accepted(accepted)
        _task_validation_source(current.config,identifier,policy,repository,selected)
        selection = dict(version=1,owner=current.config['owner'],issue=identifier,route=route,
            accepted=selected,control_source_head=current.config['source_head'],source_before=_snapshot(repository))
        root.mkdir(parents=True,exist_ok=True,mode=0o700)
        _immutable(selection_path,selection)
    directory = current.private(str(root/selected['head']/identifier))
    checkout = current.private(str(directory/'checkout'))
    receipt_path = current.private(str(directory/'acquisition.json'))
    branch = 'bugfix/owner-policy-'+identifier.lower()+'-'+selected['head'][:12]
    receipt = dict(version=1,selection_sha256=hashlib.sha256(_bytes(selection)).hexdigest(),
        source_checkout=str(checkout),base=selected['head'],tree=selected['tree'],branch=branch,
        evidence=selected['evidence'],source_repository=str(repository),
        source_ref='refs/offmenu/accepted/'+selected['head'])
    if getattr(current,'read_only',False) and not receipt_path.exists():
        raise AdmissionError('project_source_not_materialized')
    if not getattr(current,'read_only',False):
        directory.mkdir(parents=True,exist_ok=True,mode=0o700)
    flags = os.O_RDONLY if getattr(current,'read_only',False) else os.O_CREAT|os.O_RDWR
    fd = os.open(directory/'acquisition.lock',flags|os.O_NOFOLLOW,0o600)
    try:
        try: fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            raise AdmissionError('project_source_acquisition_owned') from None
        if receipt_path.exists():
            if _record(receipt_path) != receipt:
                raise AdmissionError('project_source_acquisition_receipt_drift')
            clone_current_workspace(repository,checkout,selected['head'],branch)
            if _git(checkout,'rev-parse','HEAD^{tree}') != selected['tree']:
                raise AdmissionError('project_source_tree')
        else:
            if getattr(current,'stopping',False) or not getattr(current,'owner_custody',None):
                raise AdmissionError('project_source_owner_required')
            before = _snapshot(repository)
            head = selected['head']
            present = subprocess.run(['git','-c','safe.directory='+str(repository),'-C',str(repository),
                'cat-file','-e',head+'^{commit}'],env=child_environment(os.environ),capture_output=True).returncode == 0
            fetch_intent = directory/'object-fetch-intent.json'
            if not present:
                if fetch_intent.exists():
                    raise AdmissionError('project_source_fetch_requires_reconciliation')
                _immutable(fetch_intent,dict(head=head,origin=descriptor['origin']))
                environment = child_environment(os.environ)
                environment.update(GIT_TERMINAL_PROMPT='0',GIT_SSH_COMMAND='ssh -o BatchMode=yes')
                subprocess.run(['git','-c','safe.directory='+str(repository),'-c','gc.auto=0',
                    '-c','maintenance.auto=false','-C',str(repository),'fetch','--no-tags',
                    '--no-write-fetch-head',descriptor['origin'],head],check=True,
                    capture_output=True,env=environment,timeout=90)
            if _git(repository,'rev-parse',head+'^{tree}') != selected['tree']:
                raise AdmissionError('project_source_tree')
            reference = receipt['source_ref']
            ref = subprocess.run(['git','-c','safe.directory='+str(repository),'-C',str(repository),
                'rev-parse','--verify','--quiet',reference],env=child_environment(os.environ),
                capture_output=True,text=True)
            if ref.returncode == 1:
                subprocess.run(['git','-c','safe.directory='+str(repository),'-C',str(repository),
                    'update-ref',reference,head,'0'*40],check=True,capture_output=True,
                    env=child_environment(os.environ))
            elif ref.returncode != 0 or ref.stdout.strip() != head:
                raise AdmissionError('project_source_accepted_ref_drift')
            materialize_accepted_project_source(repository,checkout,head=head,tree=selected['tree'],branch=branch)
            if _snapshot(repository) != before:
                raise AdmissionError('project_source_shared_checkout_changed')
            current.guard()
            _immutable(receipt_path,receipt)
        return {k:receipt[k] for k in ('source_checkout','base','branch','tree','evidence')} | dict(
            acquisition_ref=dict(path=str(receipt_path),sha256=_sha(receipt_path)))
    finally:
        fcntl.flock(fd,fcntl.LOCK_UN)
        os.close(fd)
