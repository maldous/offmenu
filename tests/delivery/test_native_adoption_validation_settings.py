import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools/delivery'))
import native_adoption_validation_settings as settings


def independent_evidence_fixture(test,graph):
    """Real split Git store; ONLY its /tmp Root UID/ancestor custody is modeled.

    These older direct-reader fixtures do not run graph loading. Give their
    independent Git purpose the actual maintained sealer policy, rather than
    turning their installed/source trees into evidence or mocking that policy.
    """
    import os,stat,types
    from test_native_adoption_sealer import m
    temp=tempfile.TemporaryDirectory(prefix='sdk-unit-evidence-',dir='/tmp');test.addCleanup(temp.cleanup)
    namespace=Path(temp.name);destination=namespace/'repository'
    ref=graph['package']['git_evidence'];value=settings.load(ref)
    subprocess.run(['/usr/bin/git','clone','-q','--no-hardlinks',value['repository'],str(destination)],check=True)
    for path in [namespace,*namespace.rglob('*')]:path.chmod(stat.S_IMODE(path.stat().st_mode)&~0o022)
    raw=settings.wire(value|{'repository':str(destination)})
    path=namespace/'git-evidence.json';path.write_bytes(raw)
    graph['package']['git_evidence']=dict(path=str(path),sha256=settings.sha(raw))
    # Direct-reader fixtures deepcopy their graphs; retain the actual function
    # in a copyable carrier rather than placing a module in their data graph.
    graph['approved']=types.SimpleNamespace(git=m.git)
    original=os.fstat
    def info(fd):
        observed=original(fd);path=Path(os.readlink('/proc/self/fd/'+str(fd)))
        if path==namespace or namespace in path.parents or path in namespace.parents:
            fields={k:getattr(observed,k) for k in dir(observed) if k.startswith('st_')};fields['st_uid']=0
            if path==Path('/tmp'):fields['st_mode']&=~0o022
            return types.SimpleNamespace(**fields)
        return observed
    patcher=patch.object(os,'fstat',side_effect=info);patcher.start();test.addCleanup(patcher.stop)


class ApprovedEvidenceGitBootstrapTests(unittest.TestCase):
    """Actual isolated SDK -> approved sealer -> real split Git/index/imports.

    Only /tmp Root ownership/ancestor custody is modeled. No graph loader,
    parser, approved function, raw reader or Git subprocess is stubbed.
    """
    def setUp(self):
        import os,stat,types
        from contextlib import ExitStack
        from test_native_adoption_sealer import SealerTests,m
        self.assertTrue(sys.flags.isolated and sys.dont_write_bytecode,'Run pinned Python -I -B')
        x=SealerTests('runTest');self.addCleanup(x.doCleanups);x.setUp();self.x=x;self.m=m
        self.temp=tempfile.TemporaryDirectory(prefix='sdk-approved-',dir='/tmp');self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.stage=self.root/'stage'
        commit=x.commit
        def actual_source_commit():
            for name in ('tools/delivery/native_adoption_validation_settings.py','contracts/native-adoption-v1.schema.json'):
                x.files[name]=(Path(__file__).resolve().parents[2]/name).read_bytes()
            return commit()
        x.commit=actual_source_commit
        def reference(name,raw):
            try:value=json.loads(raw)
            except (ValueError,UnicodeDecodeError):value=None
            if type(value) is dict and value.get('kind')=='native-adoption-source-package-v1':
                value['locations']={key:str(self.stage/('source' if key=='prepared_source_root' else
                    'runtime' if key=='prepared_runtime_root' else key))
                    if key not in ('installed_source_root','installed_runtime_root') else path
                    for key,path in value['locations'].items()}
                value['locations']['artifact_root']=str(self.stage);raw=m.wire(value)
            if type(value) is dict and value.get('kind')=='native-adoption-operation-v1':
                value['artifact_namespace']={'root':str(self.root),'operation_directory':'stage'};raw=m.wire(value)
            path=self.root/'records'/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw);path.chmod(0o444)
            return dict(path=str(path),sha256=m.sha(raw))
        x.ref=reference
        self.opref,self.phref,*_=x.v1_fixture(web_intake=False)
        self.op=settings.load(self.opref);self.package=settings.load(self.op['source_package'])
        self.evidence=settings.load(self.package['git_evidence']);self.repository=Path(self.evidence['repository'])
        self.source=Path(self.package['locations']['prepared_source_root']);self.source.mkdir(parents=True)
        for name in self.package['files']:
            path=self.source/name;path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes((Path(self.evidence['source_root'])/name).read_bytes());path.chmod(0o444)
        for path in [self.root,*self.root.rglob('*')]:path.chmod(stat.S_IMODE(path.stat().st_mode)&~0o022)
        self.denied=set();actual_fstat=os.fstat;actual_lstat=Path.lstat
        def model(info,path):
            if any(path==root or root in path.parents or path in root.parents for root in (self.root,x.evidence)):
                fields={k:getattr(info,k) for k in dir(info) if k.startswith('st_')};fields['st_uid']=0
                if path==Path('/tmp'):fields['st_mode']&=~0o022
                if path in self.denied:fields['st_uid']=1000
                return types.SimpleNamespace(**fields)
            return info
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(os,'fstat',side_effect=lambda fd:model(
            actual_fstat(fd),Path(os.readlink('/proc/self/fd/'+str(fd))))))
        self.stack.enter_context(patch.object(Path,'lstat',lambda path,*a,**kw:model(actual_lstat(path,*a,**kw),path)))

    def calls(self):
        actual=subprocess.run;commands=[]
        def observe(args,*a,**kw):
            if args and args[0]=='/usr/bin/git':commands.append((args,kw))
            return actual(args,*a,**kw)
        return commands,patch.object(subprocess,'run',side_effect=observe)

    def test_real_graph_positive_split_executes_only_qualified_closed_network_git(self):
        commands,spy=self.calls()
        with spy:graph=settings.load_v1_graph(self.opref,self.phref)
        self.assertEqual(graph['approved'].__file__,str(self.source/settings.SEALER_MEMBER))
        self.assertNotEqual(self.repository,Path(self.evidence['source_root']))
        self.assertTrue(commands)
        for args,kw in commands:
            self.assertIn('protocol.allow=never',args)
            self.assertEqual(kw['env']['GIT_NO_LAZY_FETCH'],'1')
            self.assertEqual(kw['env']['GIT_CONFIG_GLOBAL'],'/dev/null')
        # A later independent read requalifies the same exact physical store.
        self.denied.add(self.repository);commands,spy=self.calls()
        with spy,self.assertRaisesRegex(ValueError,'root_directory_custody'):
            settings._evidence_git(graph,'rev-parse','HEAD')
        self.assertEqual(commands,[])

    def test_unqualified_owner_config_objects_and_alternates_refuse_before_any_git(self):
        config=self.repository/'.git/config';original=config.read_bytes()
        object_file=next(p for p in (self.repository/'.git/objects').rglob('*') if p.is_file())
        alternate=self.repository/'.git/objects/info/alternates'
        for case in ('owner','config','object-owner','object-write','alternate','symlink'):
            mode=object_file.stat().st_mode
            if case=='owner':self.denied.add(self.repository)
            elif case=='config':config.write_bytes(original+b'\n[include]\npath = /not/qualified\n')
            elif case=='object-owner':self.denied.add(object_file)
            elif case=='object-write':object_file.chmod(0o664)
            elif case=='alternate':alternate.write_text('/not/qualified\n')
            else:(self.repository/'.git/unqualified-link').symlink_to(config)
            commands,spy=self.calls()
            try:
                reason={'owner':'root_directory_custody','config':'git_config_subset',
                    'object-owner':'root_git_file_custody','object-write':'root_git_file_custody',
                    'alternate':'independent_git_store_required'}.get(case)
                with self.subTest(case=case),spy:
                    if reason:
                        with self.assertRaisesRegex(ValueError,reason):settings.load_v1_graph(self.opref,self.phref)
                    else:
                        with self.assertRaises(OSError):settings.load_v1_graph(self.opref,self.phref)
                self.assertEqual(commands,[],case)
            finally:
                self.denied.clear();config.write_bytes(original);object_file.chmod(mode)
                if alternate.exists():alternate.unlink()
                link=self.repository/'.git/unqualified-link'
                if link.is_symlink():link.unlink()

    def test_unapproved_source_or_mechanism_never_executes_maintained_code(self):
        sealer=self.source/settings.SEALER_MEMBER;raw=sealer.read_bytes();sealer.chmod(0o644)
        sealer.write_bytes(raw+b'\nraise AssertionError("unapproved execution")\n');sealer.chmod(0o444)
        commands,spy=self.calls()
        with spy,patch.object(settings.importlib.util,'spec_from_file_location',wraps=settings.importlib.util.spec_from_file_location) as loader:
            with self.assertRaisesRegex(ValueError,'canonical_v1_source_bytes'):
                settings.load_v1_graph(self.opref,self.phref)
            self.assertEqual(commands,[]);loader.assert_not_called()
        sealer.chmod(0o644);sealer.write_bytes(raw);sealer.chmod(0o444)
        changed=dict(self.op,mechanism_pins=self.op['mechanism_pins']|{'sealer':'0'*64})
        opref=self.x.ref('wrong-mechanism.json',self.m.wire(changed))
        phase=settings.load(self.phref);phase['operation']=opref
        phref=self.x.ref('wrong-mechanism-phase.json',self.m.wire(phase))
        commands,spy=self.calls()
        with spy,patch.object(settings.importlib.util,'spec_from_file_location',wraps=settings.importlib.util.spec_from_file_location) as loader:
            with self.assertRaisesRegex(ValueError,'approved_mechanism_pins'):
                settings.load_v1_graph(opref,phref)
            self.assertEqual(commands,[]);loader.assert_not_called()

    def test_actual_source_git_with_staged_alternates_keeps_its_distinct_purpose(self):
        shared=self.root/'actual-staged-source'
        subprocess.run(['/usr/bin/git','clone','-q','--shared',str(self.x.repo),str(shared)],check=True)
        self.assertTrue((shared/'.git/objects/info/alternates').is_file())
        self.assertEqual(settings.git(shared,'rev-parse','HEAD').decode().strip(),self.op['target']['head'])

class CanonicalV1BoundaryTests(unittest.TestCase):
    """Actual synthetic files/Git; never sealed input or actor qualification."""
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def operation(self):
        reference = {'path': str(self.root / 'input.json'), 'sha256': 'a' * 64}
        return dict(version=1, kind='native-adoption-operation-v1', operation_id='a'*64,
            owner='owner', project_scope={'repository':'example/offmenu','projects':[{'project_id':'11111111-1111-1111-1111-111111111111','team_id':'22222222-2222-2222-2222-222222222222','roles':['review']}],'allowed_paths':['code.py'],'allowed_outcomes':['observe']}, baseline={'head': 'a'*40, 'tree': 'b'*40},
            target={'head': 'c'*40, 'tree': 'd'*40},
            **{key: copy.deepcopy(reference) for key in settings.OPERATION_REFS},
            mechanism_pins={key:'a'*64 for key in settings.MECHANISM_KEYS}, artifact_namespace={'root':str(self.root),'operation_directory':'synthetic'})

    def test_exact_common_operation_refuses_old_and_future_payloads(self):
        operation = self.operation()
        self.assertIs(settings.validate_operation_envelope(operation), operation)
        for change in ({'version': 3}, {'version': True}, {'kind': 'publisher-source-transition/1'},
                       {'asset_plan': {}}, {'settings': {}}, {'activated_receipt': {}},
                       {'baseline': {'head': None, 'tree': 'b'*40}},
                       {'target': {'head': '0'*40, 'tree': 'd'*40}}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                settings.validate_operation_envelope(operation | change)
        for field in settings.OPERATION_FIELDS:
            bad = copy.deepcopy(operation); del bad[field]
            with self.subTest(missing=field), self.assertRaises(ValueError):
                settings.validate_operation_envelope(bad)

    def test_references_refuse_aliases_and_symlinks_before_loading(self):
        file = self.root / 'fact'; file.write_text('{}')
        reference = {'path': str(file), 'sha256': settings.sha(file.read_bytes())}
        self.assertEqual(settings.exact_reference(reference), reference)
        link = self.root / 'link'; link.symlink_to(file)
        for path in (str(link), str(self.root) + '/./fact', str(self.root) + '//fact',
                     str(self.root) + '/folder/../fact', 'fact'):
            with self.subTest(path=path), self.assertRaises(ValueError):
                settings.exact_reference(reference | {'path': path})
        for pin in (None, 'a'*40, 'A'*64):
            with self.subTest(pin=pin), self.assertRaises(ValueError):
                settings.exact_reference(reference | {'sha256': pin})

    def test_phase_uses_identical_operation_and_no_future_bootstrap_proofs(self):
        operation_ref={'path':str(self.root/'operation'),'sha256':'a'*64}
        phase=dict(version=1,kind='native-adoption-phase-v1',operation=operation_ref,phase='describe',proofs={})
        self.assertEqual(settings.validate_phase_envelope(phase,operation_ref),phase)
        for change in ({'operation':operation_ref|{'sha256':'b'*64}}, {'version':2},
                       {'asset_plan':operation_ref}, {'proofs':{'arbitrary_callback':operation_ref}},
                       {'phase':'apply'}, {'phase':'seal'}, {'phase':'intake'}):
            with self.subTest(change=change),self.assertRaises(ValueError):
                settings.validate_phase_envelope(phase|change,operation_ref)
        with patch.object(settings.os,'getuid',return_value=0),patch.object(settings.os,'geteuid',return_value=0),patch.object(settings,'read') as reader:
            with self.assertRaisesRegex(ValueError,'UID1000_required'):
                settings.trusted_v1_inputs(operation_ref,operation_ref)
            reader.assert_not_called()

    def test_complete_state_header_proof_preserves_unknown_leases_history_and_unit(self):
        name='UIF-777';operation='original-operation';unit={'operation_id':operation,'unit_sha256':'a'*64}
        selection={'binding':unit,'packet':{'path':'/original/packet','sha256':'b'*64},
            'context':{'unknown_permission':{'keep':False},'pending_unit_review':{'source_head':'a'*40,'source_sha256':{'code.py':'c'*64}}}}
        target=copy.deepcopy(selection);target['context']['pending_unit_review']['source_head']='d'*40
        before={'config_sha256':'a'*64,'tasks':{name:{'native_harness':{'selection_sha256':settings.fp(selection)}}},
            'native_harness_publisher_invocations':{operation:{'selection_sha256':settings.fp(selection),'invocations':[{'status':'unknown','uuid':'original'}]}},
            'intake':{'original':{'lease':'unknown','attempt':'original'}},'unselected':{'opaque':[True,None]}}
        after=copy.deepcopy(before);after['config_sha256']='d'*64
        after['tasks'][name]['native_harness']['selection_sha256']=settings.fp(target)
        after['native_harness_publisher_invocations'][operation]['selection_sha256']=settings.fp(target)
        invariants={name:{'identity':'1'*64,'source':'2'*64,'generation':None,'category':'native-unit'}}
        pointers=[['config_sha256'],['tasks',name,'native_harness','selection_sha256'],
            ['native_harness_publisher_invocations',operation,'selection_sha256']]
        def at(value,pointer):
            for key in pointer:value=value[key]
            return value
        mask=copy.deepcopy(before);changes=[]
        for pointer in pointers:
            changes.append({'pointer':pointer,'before_fingerprint':settings.fp(at(before,pointer)),
                'after_fingerprint':settings.fp(at(after,pointer))})
            value=mask
            for key in pointer[:-1]:value=value[key]
            value[pointer[-1]]=None
        header=dict(version=1,kind='native-adoption-selected-header-v1',header_only=True,no_history_or_effect_changes=True,
            selected_identifiers=[name],rows=[dict(identifier=name,before_fingerprint=settings.fp(selection),
                after_fingerprint=settings.fp(target),**{'invariant_'+key:pin for key,pin in invariants[name].items() if key!='category'})],
            whole_before_fingerprint=settings.fp(before),whole_after_fingerprint=settings.fp(after),
            unchanged_projection_fingerprint=settings.fp(mask),allowed_header_changes=changes)
        result=settings.verify_whole_v1_header(header,before,after,{name:selection},{name:target},invariants=invariants)
        self.assertTrue(result['whole_state_verified']);self.assertFalse(result['effects'])
        wrong=copy.deepcopy(invariants);wrong[name]['generation']='3'*64
        h=copy.deepcopy(header);h['rows'][0]['invariant_generation']='3'*64
        with self.assertRaisesRegex(ValueError,'original_generation'):
            settings.verify_whole_v1_header(h,before,after,{name:selection},{name:target},invariants=wrong)
        retained=copy.deepcopy(invariants);retained[name].update(category='retained-intake',generation='3'*64)
        settings.verify_whole_v1_header(h,before,after,{name:selection},{name:target},invariants=retained)
        retained[name]['generation']=None
        with self.assertRaisesRegex(ValueError,'original_generation'):
            settings.verify_whole_v1_header(header,before,after,{name:selection},{name:target},invariants=retained)
        for section in ('intake','unselected'):
            bad=copy.deepcopy(after);bad[section]['changed']='not-allowed'
            h=header|{'whole_after_fingerprint':settings.fp(bad)}
            with self.subTest(section=section),self.assertRaisesRegex(ValueError,'whole_history_effects'):
                settings.verify_whole_v1_header(h,before,bad,{name:selection},{name:target},invariants=invariants)
        h=copy.deepcopy(header);h['allowed_header_changes'].append({'pointer':['intake'],
            'before_fingerprint':settings.fp(before['intake']),'after_fingerprint':settings.fp(after['intake'])})
        with self.assertRaisesRegex(ValueError,'header_only_pointer'):
            settings.verify_whole_v1_header(h,before,after,{name:selection},{name:target},invariants=invariants)
        bad=copy.deepcopy(target);bad['context']['unknown_permission']['keep']=True
        h=copy.deepcopy(header);h['rows'][0]['after_fingerprint']=settings.fp(bad)
        with self.assertRaisesRegex(ValueError,'original_selection_facts'):
            settings.verify_whole_v1_header(h,before,after,{name:selection},{name:bad},invariants=invariants)

    def test_two_git_epochs_same_fixed_siblings_byte_only_prepared(self):
        repository = self.root / 'repo'; repository.mkdir()
        def git(*args):
            return subprocess.check_output(['/usr/bin/git', '-C', str(repository), *args],
                stderr=subprocess.DEVNULL).decode().strip()
        git('init', '-q'); git('config', 'user.name', 'Synthetic'); git('config', 'user.email', 'synthetic@example.invalid')
        for epoch_number in (1, 2):
            files = {}
            prepared = self.root / ('prepared-' + str(epoch_number)); prepared.mkdir()
            for name in sorted(settings.FIXED_SIBLINGS | {'src/extra.py'}):
                raw = ('# synthetic source ' + name + ' ' + str(epoch_number) + '\n').encode()
                for root in (repository, prepared):
                    path = root / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(raw)
                files[name] = settings.sha(raw)
            git('add', '.'); git('commit', '-qm', 'synthetic epoch')
            epoch = {'head': git('rev-parse', 'HEAD'), 'tree': git('rev-parse', 'HEAD^{tree}')}
            self.assertFalse((prepared / '.git').exists())
            before = {p: p.stat().st_mtime_ns for p in prepared.rglob('*.py')}
            proof = settings.verify_source_bytes(prepared, repository, epoch, files, configured=files,git_reader=settings.git)
            self.assertFalse(proof['effects'])
            self.assertEqual(before, {p: p.stat().st_mtime_ns for p in prepared.rglob('*.py')})
            missing = dict(files); missing.pop(next(iter(settings.FIXED_SIBLINGS)))
            with self.assertRaisesRegex(ValueError, 'source_closure'):
                settings.verify_source_bytes(prepared, repository, epoch, missing, configured={},git_reader=settings.git)
            with self.assertRaisesRegex(ValueError, 'git_tree'):
                settings.verify_source_bytes(prepared, repository, epoch | {'tree': 'f'*40}, files, configured={},git_reader=settings.git)
            path = prepared / 'src/extra.py'; path.write_bytes(b'# changed\n')
            with self.assertRaisesRegex(ValueError, 'source_bytes'):
                settings.verify_source_bytes(prepared, repository, epoch, files, configured={},git_reader=settings.git)

class PublisherObservationBoundaryTests(unittest.TestCase):
    """Synthetic actor records; custody/schema are explicit unit-test seams.

    These checks exercise raw transport domains and measured metadata. They do
    not qualify an actual Root/UID984 observation or installed runtime.
    """
    def setUp(self):
        from datetime import datetime, timezone
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name); self.stamp=datetime.now(timezone.utc).isoformat()
        self.operation_ref=self.save('operation', {'intent':'synthetic'})
        self.phase_ref=self.save('phase', dict(version=1,kind='native-adoption-phase-v1',
            operation=self.operation_ref,phase='prepared',proofs={}))
        self.epoch={'head':'a'*40,'tree':'b'*40}
        self.project='11111111-1111-1111-1111-111111111111'
        self.provenance=dict(phase='prepared',source_role='target',mode='candidate-approved-public-spec',
            source_ref=self.save('public-spec', {'synthetic':True}))
        self.graph=dict(operation_ref=self.operation_ref,operation={
            'baseline':{'head':'c'*40,'tree':'d'*40},'target':self.epoch,'owner':'owner',
            'current_facts':self.save('current-facts', {'synthetic':True}),
            'project_scope':{'projects':[{'project_id':self.project}]}},
            current={'proof_freshness':{'max_age_seconds':60,'max_future_skew_seconds':1}})
        self.sample=dict(operation=self.operation_ref,stage='prepared',source=self.epoch,
            observed_at=self.stamp,actor={'uid':984,'gid':976},phase=self.phase_ref,
            publisher_project_ids=[self.project],owner_python_sha256='f'*64,
            publisher_policy_provenance=self.provenance,
            public_view={'owner':'owner','source':{'head':'a'*40}})
        self.observation=dict(operation=self.operation_ref,stage='prepared',source=self.epoch,
            observed_at=self.stamp,actor={'uid':0},phase=self.phase_ref,
            publisher_project_ids=[self.project],owner_python_sha256='f'*64,
            publisher_policy_provenance=self.provenance)
        self.capture=dict(operation=self.operation_ref,stage='prepared',source=self.epoch,
            observed_at=self.stamp,actor={'role':'root','uid':0,'gid':0},read_only=True,
            current_facts=self.graph['operation']['current_facts'])
        self.patchers=[patch.object(settings,'sealed'),patch.object(settings,'checked_record',
            side_effect=lambda ref,_name,_graph:settings.load(ref))]
        for patcher in self.patchers:patcher.start();self.addCleanup(patcher.stop)

    def save(self,name,value):
        path=self.root/name;raw=settings.wire(value);path.write_bytes(raw)
        return {'path':str(path),'sha256':settings.sha(raw)}

    def capture_ref(self, *, transport=None):
        sample_ref=self.save('sample',self.sample)
        self.observation.update(sample=sample_ref,transport=transport or dict(
            submitted_payload_sha256=settings.sha(settings.actor_wire(self.operation_ref,self.phase_ref)),
            evidence_sha256=sample_ref['sha256'],root_actor_uid=0,process_pid=123,exit_code=0))
        self.capture['evidence']=self.save('observation',self.observation)
        return self.save('capture',self.capture)

    def test_ascii_wire_includes_exact_final_newline(self):
        ref=self.operation_ref|{'path':str(self.root/'caf\u00e9')}
        raw=settings.actor_wire(ref,self.phase_ref)
        self.assertTrue(raw.endswith(b'\n'));self.assertIn(b'\\u00e9',raw)
        self.assertEqual(json.loads(raw),{'operation_ref':ref,'phase_ref':self.phase_ref})
        self.assertNotEqual(settings.sha(raw),settings.sha(raw[:-1]))

    def test_actual_sample_metadata_and_root_raw_wire_are_separate(self):
        ref=self.capture_ref()
        _,observed,sample=settings.publisher_observation(self.graph,ref)
        self.assertEqual(observed['sample']['sha256'],settings.sha((self.root/'sample').read_bytes()))
        self.assertEqual(sample['publisher_project_ids'],[self.project])
        self.assertEqual(sample['owner_python_sha256'],'f'*64)
        # A canonical JSON fingerprint of the actor body is not the submitted
        # two-reference stdin transport hash, including its final newline.
        self.observation['transport']['submitted_payload_sha256']=settings.fp(self.sample)
        self.capture['evidence']=self.save('observation',self.observation)
        with self.assertRaisesRegex(ValueError,'transport_domains'):
            settings.publisher_observation(self.graph,self.save('capture',self.capture))

    def test_unmeasured_metadata_wrong_actor_or_policy_source_are_rejected(self):
        changes=[('sample',{'actor':{'uid':0,'gid':976}}),
            ('capture',{'actor':{'role':'consumer','uid':1000,'gid':1000}}),
            ('observation',{'owner_python_sha256':'e'*64}),
            ('sample',{'publisher_project_ids':['22222222-2222-2222-2222-222222222222']}),
            ('sample',{'publisher_policy_provenance':self.provenance|{'source_role':'before'}})]
        for target,change in changes:
            with self.subTest(target=target,change=change):
                original=copy.deepcopy(getattr(self,target));getattr(self,target).update(change)
                with self.assertRaises(ValueError):
                    settings.publisher_observation(self.graph,self.capture_ref())
                setattr(self,target,original)

    def test_actual_raw_sample_mutation_and_newline_omission_refuse(self):
        ref=self.capture_ref();(self.root/'sample').write_bytes(b'{}')
        with self.assertRaisesRegex(ValueError,'raw_file_pin'):
            settings.publisher_observation(self.graph,ref)
        ref=self.capture_ref()
        self.observation['transport']['submitted_payload_sha256']=settings.sha(
            settings.actor_wire(self.operation_ref,self.phase_ref)[:-1])
        self.capture['evidence']=self.save('observation',self.observation)
        with self.assertRaisesRegex(ValueError,'transport_domains'):
            settings.publisher_observation(self.graph,self.save('capture',self.capture))

    def test_private_policy_hash_reference_never_probes_publisher_paths(self):
        private={'path':'/etc/offmenu-publisher/current.json','sha256':'a'*64}
        with patch.object(settings,'exact_reference',side_effect=AssertionError('private path probe')):
            with self.assertRaisesRegex(ValueError,'private_metadata_forbidden'):settings.root_bytes(private)
        source=self.graph['operation']['baseline']
        phase=self.save('phase',dict(version=1,kind='native-adoption-phase-v1',operation=self.operation_ref,phase='baseline',proofs={}))
        provenance=dict(phase='baseline',source_role='before',mode='current-sealed-policy',source_ref=private)
        for value in (self.capture,self.observation,self.sample):value.update(stage='baseline',source=source)
        self.observation.update(phase=phase,publisher_policy_provenance=provenance)
        self.sample.update(phase=phase,publisher_policy_provenance=provenance)
        self.sample['public_view']['source']['head']=source['head'];self.phase_ref=phase
        original=settings.exact_reference
        def public_only(reference):
            self.assertNotEqual(reference['path'],private['path'])
            return original(reference)
        ref=self.capture_ref()
        with patch.object(settings,'exact_reference',side_effect=public_only):
            settings.publisher_observation(self.graph,ref)



class BootstrapProbeTests(unittest.TestCase):
    """Synthetic custody/authority seams; real temp bytes and independent Git.

    No test here claims actual Root/UID984 or installed-service qualification.
    """
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.operation_ref=self.save('op',{'synthetic':True})
        self.phase_ref=self.save('phase',{'synthetic':True})

    def save(self,name,value):
        path=self.root/name;raw=settings.wire(value);path.write_bytes(raw)
        return dict(path=str(path),sha256=settings.sha(raw))

    def test_probe_same_ascii_wire_no_settings_or_future_proofs(self):
        raw=settings.actor_wire(self.operation_ref,self.phase_ref)
        with patch.object(settings,'consumer_actor'),patch.object(settings,'probe_python',return_value={'actual':'sample'}) as probe:
            self.assertEqual(settings.probe_wire(raw,'python'),{'actual':'sample'})
            probe.assert_called_once_with(self.operation_ref,self.phase_ref)
        for bad in (raw[:-1],raw+b'\n',settings.wire({'operation_ref':self.operation_ref,
                    'phase_ref':self.phase_ref,'consumer_settings':self.operation_ref})+b'\n'):
            with patch.object(settings,'consumer_actor'),patch.object(settings,'probe_python') as probe:
                with self.assertRaises(ValueError):settings.probe_wire(bad,'python')
                probe.assert_not_called()
        with patch.object(settings.os,'getuid',return_value=0),patch.object(settings.os,'geteuid',return_value=0),\
             patch.object(settings,'load_v1_graph') as reader:
            with self.assertRaisesRegex(ValueError,'UID1000_required'):settings.probe_wire(raw,'python')
            reader.assert_not_called()

    def test_python_probe_measures_interpreter_without_any_late_proof(self):
        executable=Path(sys.executable).resolve()
        graph=dict(phase={'phase':'prepared','proofs':{}},package={'locations':{'prepared_runtime_root':str(self.root)}})
        with patch.object(settings,'load_v1_graph',return_value=graph),patch.object(settings,'sealed'),\
             patch.object(settings,'measured_dependencies',return_value={'lib/synthetic.py':'a'*64}):
            value=settings.probe_python(self.operation_ref,self.phase_ref)
        self.assertEqual(value['kind'],'native-adoption-python-sample-v1')
        self.assertEqual(value['executable'],{'path':str(executable),'sha256':settings.sha(executable.read_bytes())})
        self.assertEqual(value['actor']['uid'],settings.os.getuid())
        self.assertEqual(value['operation'],self.operation_ref)
        self.assertNotIn('evidence',value);self.assertNotIn('phase',value)

    def test_actual_cli_rejects_bad_wire_and_missing_isolation_before_metadata(self):
        command=[sys.executable,'-I','-B',str(Path(settings.__file__).resolve()),'--probe-python']
        result=subprocess.run(command,input=b'{}\n',capture_output=True,timeout=5)
        self.assertNotEqual(result.returncode,0);self.assertEqual(result.stdout,b'')
        self.assertIn(b'exact_actor_wire',result.stderr)
        result=subprocess.run([sys.executable,'-B',*command[3:]],
            input=settings.actor_wire(self.operation_ref,self.phase_ref),capture_output=True,timeout=5)
        self.assertNotEqual(result.returncode,0);self.assertEqual(result.stdout,b'')
        self.assertIn(b'isolated_no_bytecode_actor_required',result.stderr)

    def test_empty_package_source_is_pinned_but_empty_metadata_stays_invalid(self):
        from types import SimpleNamespace
        prefix=self.root/'python';site=prefix/'lib'/('python'+str(sys.version_info.major)+'.'+str(sys.version_info.minor))/'site-packages'
        file=site/'package/__init__.py';file.parent.mkdir(parents=True);file.write_bytes(b'')
        distribution=SimpleNamespace(files=['package/__init__.py'],locate_file=lambda member:site/member)
        with patch('importlib.metadata.distributions',return_value=[distribution]),patch.object(settings,'sealed'):
            pins=settings.measured_dependencies(prefix)
        self.assertEqual(pins,{str(file.relative_to(prefix)):settings.sha(b'')})
        with self.assertRaisesRegex(ValueError,'bounded_regular'):settings.read(file)

    def prepared(self):
        repository=self.root/'repo';repository.mkdir();prepared=self.root/'prepared';prepared.mkdir()
        runtime=self.root/'runtime';runtime.mkdir();installed=self.root/'installed'
        def git(*args):
            return subprocess.check_output(['/usr/bin/git','-C',str(repository),*args],stderr=subprocess.DEVNULL).decode().strip()
        git('init','-q');git('config','user.name','Synthetic');git('config','user.email','synthetic@example.invalid')
        raw=b'# actual target byte-only source\n';name='tools/delivery/controller.py'
        for directory in (repository,prepared):
            path=directory/name;path.parent.mkdir(parents=True);path.write_bytes(raw)
        git('add','.');git('commit','-qm','synthetic target')
        epoch={'head':git('rev-parse','HEAD'),'tree':git('rev-parse','HEAD^{tree}')}
        catalog=self.root/'catalog';catalog.write_text('{"entries":[]}')
        cfg=dict(source_head=epoch['head'],source_sha256={name:settings.sha(raw)},catalog=str(catalog))
        configuration=self.save('target-config',cfg)
        full_state=self.save('target-state',{'tasks':{},'intake':{'retain':'all-originals'}})
        executable=Path(sys.executable).resolve()
        python=dict(runtime_root=str(runtime),executable={'path':str(executable),'sha256':settings.sha(executable.read_bytes())})
        binding=dict(schema='protected-current-owner-v1',runtime=str(installed),source_root=str(installed/'source'),
            config_sha256=configuration['sha256'],catalog_sha256=settings.sha(catalog.read_bytes()),
            python_sha256=python['executable']['sha256'])
        (runtime/'binding.json').write_bytes(settings.wire(binding))
        selected={'binding':{'operation_id':'a'*64},'packet':{'sha256':'b'*64},
            'context':{'pending_unit_review':{'source_head':epoch['head'],'source_sha256':cfg['source_sha256']}}}
        selections=self.save('target-selections',{'UIF-777':selected})
        graph=dict(operation={'target':epoch},phase={'phase':'prepared','proofs':{'python':self.save('python',{})}},
            package={'locations':{'prepared_runtime_root':str(runtime),'installed_runtime_root':str(installed),
                'prepared_source_root':str(prepared),'installed_source_root':str(installed/'source')},
                'git_evidence':self.save('git',{'repository':str(repository)})},
            header={'whole_after_fingerprint':settings.fp(settings.load(full_state)),
                'selected_identifiers':['UIF-777'],'rows':[{'identifier':'UIF-777','after_fingerprint':settings.fp(selected)}]},
            proposal={'configuration':configuration,'target_state':full_state,'target_selection':selections})
        # Bootstrap tests isolate Python/Git/binding/whole-byte transport. The
        # complete source-qualified selection graph is tested separately below.
        def selection_seam(graph,stage,configuration,name,value,**kwargs):
            pending=value['context']['pending_unit_review']
            settings.need(pending['source_head']==configuration['source_head']
                and pending['source_sha256']==configuration['source_sha256'],'synthetic_selection_source')
            return {'record_fingerprint':settings.fp(value),'reader':'explicit-bootstrap-selection-seam'}
        selected_patcher=patch.object(settings,'measure_selection_observation',side_effect=selection_seam)
        selected_patcher.start();self.addCleanup(selected_patcher.stop)
        independent_evidence_fixture(self,graph)
        return graph,python,prepared,runtime

    def test_prepared_runtime_measures_data_and_git_without_installed_apis(self):
        graph,python,prepared,runtime=self.prepared()
        with patch.object(settings,'load_v1_graph',return_value=graph),patch.object(settings,'actual_python',return_value=python),\
             patch.object(settings,'sealed'),patch.object(settings,'installed_probe_reader',side_effect=AssertionError('installed callback')) as installed:
            value=settings.probe_runtime(self.operation_ref,self.phase_ref)
            self.assertEqual(value['mode'],'prepared-static-only');self.assertEqual(value['apis'],[])
            self.assertFalse((prepared/'.git').exists());installed.assert_not_called()
            self.assertEqual(value['binding_observation']['sha256'],settings.sha((runtime/'binding.json').read_bytes()))
            self.assertEqual(value['state_before_sha256'],value['state_after_sha256'])
            self.assertEqual(value['selections'],graph['proposal']['target_selection'])
            self.assertEqual(value['selection_measurements']['UIF-777']['record_fingerprint'],
                             settings.fp(value['selected_records']['UIF-777']))
            (prepared/'tools/delivery/controller.py').write_text('# drift')
            with self.assertRaisesRegex(ValueError,'actual_probe_import_bytes'):
                settings.probe_runtime(self.operation_ref,self.phase_ref)
            installed.assert_not_called()

    def test_runtime_probe_needs_earlier_python_and_real_prepared_binding(self):
        graph,python,prepared,runtime=self.prepared()
        with patch.object(settings,'load_v1_graph',return_value=graph),patch.object(settings,'actual_python',return_value=python),\
             patch.object(settings,'sealed'),patch.object(settings,'installed_probe_reader') as installed:
            graph['phase']['proofs']={}
            with self.assertRaisesRegex(ValueError,'earlier_actual_python'):
                settings.probe_runtime(self.operation_ref,self.phase_ref)
            graph['phase']['proofs']={'python':self.save('python',{})}
            binding=json.loads((runtime/'binding.json').read_bytes());binding['config_sha256']='f'*64
            (runtime/'binding.json').write_bytes(settings.wire(binding))
            with self.assertRaisesRegex(ValueError,'prepared_probe_binding_data'):
                settings.probe_runtime(self.operation_ref,self.phase_ref)
            installed.assert_not_called()

    def test_prepared_probe_refuses_wrong_source_ref_state_and_selection(self):
        graph,python,_,_=self.prepared();original=copy.deepcopy(graph)
        with patch.object(settings,'load_v1_graph',side_effect=lambda *_:graph),\
             patch.object(settings,'actual_python',return_value=python),patch.object(settings,'sealed'),\
             patch.object(settings,'installed_probe_reader',side_effect=AssertionError('installed callback')):
            for case in ('source','reference','state','selection'):
                graph=copy.deepcopy(original)
                if case=='source':graph['operation']['target']['head']='f'*40
                elif case=='reference':graph['proposal']['target_selection']['sha256']='f'*64
                elif case=='state':graph['proposal']['target_state']=self.save('wrong-state',{'tasks':{},'unknown':'changed'})
                else:
                    records=settings.load(graph['proposal']['target_selection'])
                    records['UIF-777']['context']['pending_unit_review']['source_head']='f'*40
                    graph['proposal']['target_selection']=self.save('wrong-selection',records)
                    graph['header']['rows'][0]['after_fingerprint']=settings.fp(records['UIF-777'])
                with self.subTest(case=case),self.assertRaises(ValueError):
                    settings.probe_runtime(self.operation_ref,self.phase_ref)



class BaselinePersistedStateTests(unittest.TestCase):
    """Actual original constructor/Git; synthetic sealed-file/Python custody."""
    def old_source_fixture(self):
        import importlib.util,os
        from contextlib import ExitStack
        from test_native_harness_runtime import SealedCurrentFactoryTests
        repository=Path(__file__).resolve().parents[2]
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);root=Path(temp.name)
        old=root/'original-source';(old/'tools/delivery').mkdir(parents=True)
        names=('stokowski_adapter.py','stokowski_worker.py','stokowski_prepare.py','symphony_capacity.py',
            'symphony_tasks.py','symphony_workspace.py','symphony_codex.py','symphony_protocol.py','windmill_runner.py',
            'stokowski_operations.py','stokowski_stage.py','stokowski_unit_review.py','integration-gateway.mjs','capacity-policy.json')
        for name in names:(old/'tools/delivery'/name).write_bytes((repository/'tools/delivery'/name).read_bytes())
        target=old/'src/offmenu/delivery/integration.py';target.parent.mkdir(parents=True)
        target.write_bytes((repository/'src/offmenu/delivery/integration.py').read_bytes())
        # Immutable original source is used only as a test fixture, never an
        # active mechanism selector or a head/version branch in the SDK.
        original=subprocess.check_output(['/usr/bin/git','-C',str(repository),'show',
            '5b8ca36e3a212d60db7b74bb8ccb37e3993bb01e:tools/delivery/stokowski_adapter.py'])
        (old/'tools/delivery/stokowski_adapter.py').write_bytes(original)
        stack=ExitStack();self.addCleanup(stack.close)
        stack.enter_context(patch.dict(os.environ,OFFMENU_TEST_CURRENT_ADAPTER=str(old/'tools/delivery/stokowski_adapter.py')))
        fixture=SealedCurrentFactoryTests(methodName='runTest')
        # Restore our later module patches before the inner fixture restores
        # its original module table. Reversing those two cleanups resurrects
        # an adapter whose temporary source directory has already been deleted.
        stack.callback(fixture.doCleanups);fixture.setUp()
        source=fixture.f.fixture.source;runtime=fixture.current.runtime
        # Import the physically copied accepted source. SOURCE is inferred from
        # __file__; no class/SOURCE/current.json overlay is used by the reader.
        spec=importlib.util.spec_from_file_location('stokowski_adapter',source/'tools/delivery/stokowski_adapter.py')
        adapter=importlib.util.module_from_spec(spec);spec.loader.exec_module(adapter)
        stack.enter_context(patch.dict(sys.modules,stokowski_adapter=adapter))
        stack.enter_context(patch.object(adapter,'PROTECTED_OWNER',fixture.protected))
        stack.enter_context(patch.object(adapter,'protected_owner_bytes',side_effect=fixture.native.protected_owner_bytes))
        stack.enter_context(patch.object(adapter,'protected_owner_tree'))
        stack.enter_context(patch.object(settings,'sealed'))
        def save(name,value):
            file=runtime/name;raw=settings.wire(value);file.write_bytes(raw)
            return dict(path=str(file),sha256=settings.sha(raw))
        def snapshot(name,file):
            raw=file.read_bytes();copy=runtime/name;copy.write_bytes(raw)
            return dict(path=str(copy),sha256=settings.sha(raw))
        state=json.loads(fixture.current.state_path.read_bytes())
        state.update(pid=987654321,process_start='original-owner',accepted_delivery=True)
        fixture.f.fixture.write(fixture.current.state_path,state)
        cfg=json.loads((fixture.protected/'current.json').read_bytes())
        epoch={'head':cfg['source_head'],'tree':settings.git(source,'rev-parse','HEAD^{tree}').decode().strip()}
        cfgref=snapshot('observed-configuration.json',fixture.protected/'current.json')
        stateref=snapshot('observed-state.json',fixture.current.state_path)
        selection=fixture.selection;name=fixture.f.issue.identifier
        selectionref=save('observed-selections.json',{name:selection})
        graph=dict(operation={'baseline':epoch,'target':epoch},phase={'proofs':{'python':save('python-proof.json',{})}},
            package={'locations':{'installed_source_root':str(source),'installed_runtime_root':str(runtime)},
                'git_evidence':save('git-evidence.json',{'repository':str(source)})},
            header={'current_configuration':cfgref,'current_state':stateref,'current_selection':selectionref,
                'whole_before_fingerprint':settings.fp(state),'selected_identifiers':[name],
                'rows':[{'identifier':name,'before_fingerprint':settings.fp(selection),'after_fingerprint':settings.fp(selection)}],
                'whole_after_fingerprint':settings.fp(state)},
            proposal={'configuration':cfgref,'target_state':stateref,'target_selection':selectionref})
        stack.enter_context(patch.object(settings,'actual_python',return_value={'runtime_root':str(runtime)}))
        # This fixture tests immutable old constructor memory versus persisted
        # bytes. Original-reader source-purpose coverage is separate below.
        def selection_seam(graph,stage,configuration,name,selected,*,current):
            self.assertEqual(current._native_harness_selection(name,primary=True),selected)
            return {'record_fingerprint':settings.fp(selected),'reader':'actual-original-selection-test-seam'}
        stack.enter_context(patch.object(settings,'measure_selection_observation',side_effect=selection_seam))
        # Old-constructor memory semantics are independent of the separately
        # tested quiescent-cut contract. This fixture remains F/T0-only.
        def state_seam(graph,stage):
            ref=graph['header']['current_state'] if stage=='baseline' else graph['proposal']['target_state']
            value=settings.root_record(ref)
            return dict(reference=ref,value=value,fingerprint=settings.fp(value),cut=None)
        stack.enter_context(patch.object(settings,'resolve_runtime_state',side_effect=state_seam))
        independent_evidence_fixture(self,graph)
        return fixture,graph,save('operation.json',{}),source,state

    def test_original_reader_memory_is_observed_without_replacing_full_persisted_state(self):
        fixture,graph,opref,_,state=self.old_source_fixture();path=fixture.current.state_path;before=path.read_bytes()
        sample,current=settings.measure_runtime(graph,'baseline',opref)
        self.assertNotEqual(current.state,state)
        self.assertEqual(path.read_bytes(),before)
        self.assertEqual(sample['full_state'],graph['header']['current_state'])
        self.assertEqual(settings.load(sample['full_state']),state)
        self.assertEqual(sample['state_before_sha256'],sample['state_after_sha256'])
        self.assertNotIn('reader_state_fingerprint',sample)
        with self.assertRaisesRegex(ValueError,'actual_probe_current_work_state'):
            settings.measure_runtime(graph,'installed',opref)

    def test_old_source_fixture_cleanup_restores_live_adapter_for_next_consumer(self):
        import stokowski_adapter
        original=sys.modules['stokowski_adapter']
        result=unittest.TestResult()
        BaselinePersistedStateTests(
            'test_original_reader_memory_is_observed_without_replacing_full_persisted_state').run(result)
        self.assertTrue(result.wasSuccessful(),result.errors or result.failures)
        self.assertIs(sys.modules['stokowski_adapter'],original)
        self.assertTrue(Path(original.__file__).is_file())

    def test_original_baseline_persisted_source_config_and_selection_drift_still_refuse(self):
        fixture,graph,opref,source,_=self.old_source_fixture()
        cases=[fixture.current.state_path,source/'tools/delivery/stokowski_worker.py',
               fixture.protected/'current.json',fixture.selection_path]
        for file in cases:
            before=file.read_bytes()
            with self.subTest(file=file.name):
                if file.suffix=='.py':file.write_bytes(before+b'\n# drift\n')
                else:
                    value=json.loads(before);value['unexpected_drift']=True;file.write_bytes(settings.wire(value))
                try:
                    with self.assertRaises((ValueError,RuntimeError)):
                        settings.measure_runtime(graph,'baseline',opref)
                finally:file.write_bytes(before)


class SelectedRecoveryObservationTests(unittest.TestCase):
    """Actual source/Git/constructor/native receipts; explicit OS/Python custody.

    Synthetic original 102/138 are produced before the new control epoch, not
    reminted from historical effect bodies. No Root operation or service claim.
    """
    def fixture(self,installation_drift=False):
        import importlib.util,shutil
        from test_native_harness_runtime import SealedCurrentFactoryTests,RuntimeBoundaryTests,REAL_CHECK_OUTPUT
        from test_stokowski_current_dispatch import CurrentDispatchTests
        original_setup=RuntimeBoundaryTests.setUp
        original_qualify=CurrentDispatchTests.qualify
        def real_native_source(fixture,number,inputs=None):
            checkout=fixture.temp/('checkout-'+str(number));checkout.mkdir()
            def task_git(*args):return REAL_CHECK_OUTPUT(['git','-C',str(checkout),*args],text=True).strip()
            task_git('init','-q','-b','feature/test-current')
            (checkout/'original.py').write_text('# synthetic original native '+str(number)+'\n')
            task_git('add','.');task_git('-c','user.name=Test','-c','user.email=test@example.invalid',
                'commit','-qm','Original native source before controller upgrade')
            fixture.task_head=task_git('rev-parse','HEAD')
            fixture.git.side_effect=lambda args,**kw:(REAL_CHECK_OUTPUT(args,**kw)
                if args[:2]==['git','-C'] and (Path(args[2])/'.git').is_dir() else fixture.git_read(args,**kw))
            return original_qualify(fixture,number,inputs)
        def setup(boundary):
            with patch.object(CurrentDispatchTests,'qualify',real_native_source):
                original_setup(boundary)
                boundary.originals=[boundary.fixture.bound_gate(n)[:2] for n in (102,138)]
        RuntimeReadbackCarrierTests.setUpClass();self.schema=RuntimeReadbackCarrierTests.schema
        with patch.object(RuntimeBoundaryTests,'setUp',setup):
            sealed=SealedCurrentFactoryTests(methodName='runTest');self.addCleanup(sealed.doCleanups);sealed.setUp()
        source=sealed.f.fixture.source;runtime=sealed.current.runtime;writer=sealed.f.fixture.write
        sealed.real_task_git_roots.update(str(p) for p in sealed.f.fixture.temp.glob('checkout-*') if (p/'.git').is_dir())
        self.root=runtime;self.sealed=sealed
        def save(name,value):
            path=runtime/name;raw=settings.wire(value);path.write_bytes(raw)
            return dict(path=str(path),sha256=settings.sha(raw))
        self.save=save
        def git(*args):return REAL_CHECK_OUTPUT(['git','-C',str(source),*args],text=True).strip()
        cfg=json.loads((sealed.protected/'current.json').read_bytes())
        baseline=dict(head=cfg['source_head'],tree=git('rev-parse','HEAD^{tree}'))
        values={sealed.f.issue.identifier:copy.deepcopy(sealed.selection)}
        bodies={sealed.f.issue.identifier:sealed.current.gate_binding(sealed.f.issue,observation=True)}
        for issue,task_runtime in sealed.f.originals:
            body=sealed.current.gate_binding(issue,observation=True);bodies[issue.identifier]=body
            packet=copy.deepcopy(sealed.f.packet);packet['handoff']['issue_id']=issue.id
            packet['linear']['outcomes'][0].update(id=issue.id,identifier=issue.identifier)
            packet['linear']['changes'][0]['handoff']=copy.deepcopy(packet['handoff'])
            binding=dict(issue_id=issue.id,project_id=cfg.get('project_route',{}).get('project_id',sealed.f.binding.project_id),
                owner=cfg['owner'],packet_sha256=settings.fp(packet),operation_id=settings.fp(issue.identifier),
                phase='integration',unit_sha256=settings.fp(body))
            values[issue.identifier]=dict(binding=binding,packet=save(issue.identifier+'-packet.json',packet),context={
                'native_runtime':str(task_runtime),'pending_unit_review':{'runtime':str(runtime),
                    'issue':issue.identifier,'actor_uid':1000,'source_head':baseline['head'],
                    'source_sha256':copy.deepcopy(cfg['source_sha256']),
                    'unit_binding':copy.deepcopy(body),
                    'publisher_review_binding':{'version':2,'original':'opaque-original-purpose'},
                    'publisher_review':{'version':1,'mode':'review','invocation_id':str(issue.id),
                        'request':{'original_operation':binding['operation_id']}}},
                'publisher_invocation':{'version':1,'closure_sha256':'a'*64,'host_confirmation_sha256':'b'*64}})
        cfg['native_harness_boundaries']={name:save(name+'-selection.json',v) for name,v in values.items()}
        state=json.loads(sealed.current.state_path.read_bytes())
        state['native_harness_publisher_invocations']={v['binding']['operation_id']:{'version':2,
            'binding':copy.deepcopy(v['binding']),'history':[],'invocations':[{'status':'unknown',
                'envelope':{'invocation_id':'00000000-0000-4000-8000-'+str(n).zfill(12)}}]}
            for n,(name,v) in enumerate(values.items(),1) if name in ('UIF-102','UIF-138')}
        def seal_config(config,state):
            writer(sealed.protected/'current.json',config)
            custody=json.loads((sealed.protected/'binding.json').read_bytes())
            custody['config_sha256']=settings.sha((sealed.protected/'current.json').read_bytes())
            writer(sealed.protected/'binding.json',custody)
            state['config_sha256']=custody['config_sha256'];writer(sealed.current.state_path,state)
        seal_config(cfg,state)
        def state_snapshot(name):
            path=runtime/name;raw=sealed.current.state_path.read_bytes();path.write_bytes(raw)
            return dict(path=str(path),sha256=settings.sha(raw))
        def config_snapshot(name):
            path=runtime/name;raw=(sealed.protected/'current.json').read_bytes();path.write_bytes(raw)
            return dict(path=str(path),sha256=settings.sha(raw))
        before_cfg=config_snapshot('root-before-config.json');before_state=state_snapshot('root-before-state.json')
        before_selections=save('root-before-selections.json',values)
        # New actual control Git epoch, leaving every original unit/receipt and
        # pending context untouched. There is no old-body conversion or replay.
        worker=source/'tools/delivery/stokowski_worker.py';worker.write_bytes(worker.read_bytes()+b'\n# next control epoch\n')
        git('add','.');git('-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','Next control epoch')
        target=dict(head=git('rev-parse','HEAD'),tree=git('rev-parse','HEAD^{tree}'))
        cfg['source_head']=target['head'];cfg['source_sha256']['tools/delivery/stokowski_worker.py']=settings.sha(worker.read_bytes())
        if installation_drift:
            installed=runtime/'installation.json';installed.write_bytes(installed.read_bytes()+b'\n')
            cfg['installation_sha256']=settings.sha(installed.read_bytes())
        seal_config(cfg,state)
        cfgref=config_snapshot('root-target-config.json');stateref=state_snapshot('root-target-state.json')
        selectedref=save('root-target-selections.json',values)
        authority=save('root-authority.json',{'scope':'original source-qualified native receipt observations'})
        requirement=save('root-requirements.json',{'selected_identifiers':sorted(values)})
        units=[];observations=[before_cfg,before_state,before_selections]
        for name,value in values.items():
            evidence=save(name+'-identity-body.json',bodies[name])
            identity=save(name+'-identity.json',dict(version=1,kind='native-adoption-unit-identity-v1',category='native-unit',
                fingerprint=settings.fp(bodies[name]),evidence=evidence,reader='CurrentWork.gate_binding'))
            original_admission=Path(sealed.current.entries[name]['runtime'])/'current-admission.json'
            source_snapshot=runtime/(name+'-source.json');source_snapshot.write_bytes(original_admission.read_bytes())
            src=dict(path=str(source_snapshot),sha256=settings.sha(source_snapshot.read_bytes()))
            units.append(dict(version=1,kind='native-adoption-original-unit-v1',identifier=name,
                project_id=value['binding']['project_id'],role='native',generation=None,
                identityRef=identity,sourceRef=src,original_qualification=identity,original_attempt=evidence))
            observations.extend([identity,evidence,src])
        original_facts=save('root-selection-facts.json',dict(version=1,kind='native-adoption-runtime-facts-v1',
            payload_type='selection',source=baseline,observed_at='2026-11-05T00:00:00Z',observed=before_selections,
            authorised_payload=before_selections,canonical_requirements=requirement,authority=authority,
            observed_semantics_fingerprint=settings.fp(values),authorised_semantics_fingerprint=settings.fp(values)))
        observations.append(original_facts)
        def observation(name,stage):
            old=name in ('UIF-102','UIF-138');unit=next(u for u in units if u['identifier']==name)
            purpose='metadata-recovery' if old or installation_drift else 'current-context-validation'
            readers={k:dict(outcome='not-executed' if stage=='prepared' else 'returned',reason=None)
                     for k in ('selection','context','unit')}
            if stage=='installed':
                if old:readers['selection']=dict(outcome='held',reason='native_harness_pending_unit_context')
                if installation_drift:
                    for k in ('context','unit'):readers[k]=dict(outcome='held',reason='current_policy_drift')
            context=values[name]['context']
            pending=context.get('pending_unit_review')
            return dict(purpose=purpose,authority=authority,original_identity=unit['identityRef'],original_source=unit['sourceRef'],
                observer_source=baseline if stage=='baseline' else target,
                context_source=dict(head=pending['source_head'],source_sha256=settings.fp(pending['source_sha256']))
                    if pending else dict(head=None,source_sha256=None),readers=readers)
        declarations=[dict(id=name,role=role,current={a:{} for a in settings.AXES},required={a:{} for a in settings.AXES})
                      for name,role in zip(settings.IDS,settings.SEMANTIC_ROLES)]
        base={n:observation(n,'baseline') for n in values}
        table={s:{n:observation(n,s) for n in values} for s in ('prepared','installed')}
        declarations[5]['current']['recovery']['selected_readback']=base
        declarations[5]['required']['recovery']['selected_readback']=table
        for i,name in ((3,'UIF-102'),(4,'UIF-138')):
            for part in ('current','required'):declarations[i][part]['scope_permissions']['issue_id']=values[name]['binding']['issue_id']
            declarations[i]['current']['recovery']['selected_readback']=copy.deepcopy(base[name])
            declarations[i]['required']['recovery']['selected_readback']={s:copy.deepcopy(table[s][name]) for s in table}
        graph=dict(schema=self.schema,operation={'baseline':baseline,'target':target,'owner':cfg['owner'],
            'project_scope':{'projects':[{'project_id':sealed.f.binding.project_id}]}},
            phase={'proofs':{'python':save('python-proof.json',{})}},
            current={'source':baseline,'selection':original_facts,'authority':authority,'original_units':units,
                'proof_freshness':{'max_age_seconds':60,'max_future_skew_seconds':1},
                'provenance':{'requirements':[requirement],'current_observations':observations},'semantic_consumers':declarations},
            package={'locations':{'installed_source_root':str(source),'installed_runtime_root':str(runtime)},
                     'git_evidence':save('git-evidence.json',{'repository':str(source)})},
            header={'current_configuration':before_cfg,'current_state':before_state,'current_selection':before_selections,
                'selected_identifiers':list(values),'whole_before_fingerprint':settings.fp(settings.load(before_state)),
                'whole_after_fingerprint':settings.fp(state),'rows':[dict(identifier=n,before_fingerprint=settings.fp(v),
                    after_fingerprint=settings.fp(v)) for n,v in values.items()]},
            proposal={'configuration':cfgref,'target_state':stateref,'target_selection':selectedref})
        # Actual physically copied adapter, no SOURCE/class/config patch in SDK.
        spec=importlib.util.spec_from_file_location('stokowski_adapter',source/'tools/delivery/stokowski_adapter.py')
        actual=importlib.util.module_from_spec(spec);spec.loader.exec_module(actual)
        patcher=patch.dict(sys.modules,stokowski_adapter=actual);patcher.start();self.addCleanup(patcher.stop)
        for name,patch_value in (('PROTECTED_OWNER',sealed.protected),('protected_owner_bytes',sealed.native.protected_owner_bytes)):
            patcher=patch.object(actual,name,patch_value);patcher.start();self.addCleanup(patcher.stop)
        patcher=patch.object(actual,'protected_owner_tree');patcher.start();self.addCleanup(patcher.stop)
        patcher=patch.object(settings,'sealed');patcher.start();self.addCleanup(patcher.stop)
        current=actual.CurrentWork(runtime,read_only=True)
        independent_evidence_fixture(self,graph)
        self.graph,self.cfg,self.current,self.values=graph,cfg,current,values
        self.before_state=runtime.joinpath('current-owner.json').read_bytes()
        # 901 tests exercise source-qualified observations and actual runtime
        # Ref chains. Full cut validation has its own independent fixtures.
        def state_seam(graph,stage):
            ref=graph['header']['current_state'] if stage=='baseline' else graph['proposal']['target_state']
            value=settings.root_record(ref)
            return dict(reference=ref,value=value,fingerprint=settings.fp(value),cut=None)
        patcher=patch.object(settings,'resolve_runtime_state',side_effect=state_seam)
        patcher.start();self.addCleanup(patcher.stop)
        return graph,cfg,current,values

    def test_old_102_138_hold_truthfully_all_readers_run_and_unrelated_context_returns(self):
        graph,cfg,current,values=self.fixture()
        from unittest.mock import Mock
        readers={name:Mock(wraps=getattr(current,name)) for name in ('_native_harness_selection','context','gate_binding')}
        with patch.object(current,'_native_harness_selection',readers['_native_harness_selection']),\
             patch.object(current,'context',readers['context']),patch.object(current,'gate_binding',readers['gate_binding']):
            refs,records,witness=settings.measured_selections(graph,'installed',cfg,current=current)
        self.assertEqual(records,values)
        for name in ('UIF-102','UIF-138'):
            observation=witness[name]['observation']
            self.assertEqual(observation['readers']['selection'],{'outcome':'held','reason':'native_harness_pending_unit_context'})
            self.assertEqual(observation['readers']['context']['outcome'],'returned')
            self.assertEqual(observation['observer_source'],graph['operation']['target'])
        fresh=witness['UIF-221']['observation']
        self.assertEqual(fresh['purpose'],'current-context-validation')
        self.assertTrue(all(r['outcome']=='returned' for r in fresh['readers'].values()))
        self.assertEqual(readers['_native_harness_selection'].call_count,3)
        self.assertEqual(readers['gate_binding'].call_count,3)
        self.assertGreaterEqual(readers['context'].call_count,6)
        self.assertEqual(current.state_path.read_bytes(),self.before_state)
        self.assertEqual(refs,graph['proposal']['target_selection'])

    def test_exact_installation_policy_hold_is_not_current_context_success(self):
        graph,cfg,current,values=self.fixture(installation_drift=True)
        for name in ('UIF-102','UIF-138'):
            witness=settings.measure_selection_observation(graph,'installed',cfg,name,values[name],current)
            self.assertEqual({v['outcome'] for v in witness['observation']['readers'].values()},{'held'})
        self.assertEqual(current.state_path.read_bytes(),self.before_state)

    def test_prepared_static_and_stage_materializer_never_claims_api_execution(self):
        graph,cfg,current,values=self.fixture();declarations=copy.deepcopy(graph['current']['semantic_consumers'])
        material=settings.selection_stage_declarations(declarations,'prepared')
        self.assertEqual(graph['current']['semantic_consumers'],declarations)
        self.assertEqual(material[5]['required']['recovery']['selected_readback'],
            declarations[5]['required']['recovery']['selected_readback']['prepared'])
        with patch.object(current,'_native_harness_selection',side_effect=AssertionError('prepared reader')):
            for name,selected in values.items():
                witness=settings.measure_selection_observation(graph,'prepared',cfg,name,selected)
                self.assertTrue(all(v==dict(outcome='not-executed',reason=None)
                    for v in witness['observation']['readers'].values()))
                self.assertEqual(set(witness),{'record_fingerprint','observed','reader','observation'})
        self.assertEqual(current.state_path.read_bytes(),self.before_state)

    def test_authority_original_reader_source_and_raw_metadata_corruption_refuse(self):
        graph,cfg,current,values=self.fixture();name='UIF-102';selected=values[name]
        for case in ('authority','original-provenance','reader-source','unit','source','history','cause','expected-return'):
            g=copy.deepcopy(graph);v=copy.deepcopy(selected)
            table=g['current']['semantic_consumers'][5]['required']['recovery']['selected_readback']
            if case=='authority':
                for stage in table:table[stage][name]['authority']=self.save('foreign-authority.json',{'nonempty':True})
            elif case=='original-provenance':g['current']['provenance']['current_observations']=[graph['header']['current_selection']]
            elif case=='reader-source':g['current']['source']['head']='f'*40
            elif case=='unit':v['binding']['unit_sha256']='f'*64
            elif case=='source':
                v['context']['pending_unit_review']['source_sha256']['different.py']='e'*64
            elif case=='history':
                state=settings.load(g['header']['current_state']);state['native_harness_publisher_invocations'][v['binding']['operation_id']]['history']={}
                g['header']['current_state']=self.save('bad-history.json',state)
            elif case=='cause':v['context']['pending_unit_review']['actor_uid']=0
            else:
                for stage in table:
                    if stage=='installed':table[stage][name]['readers']['selection']=dict(outcome='returned',reason=None)
            # Keep duplicate boundary declarations in agreement to reach the
            # targeted original/reader check, never leave a stale fixture gate.
            for stage in table:g['current']['semantic_consumers'][3]['required']['recovery']['selected_readback'][stage]=copy.deepcopy(table[stage][name])
            with self.subTest(case=case),self.assertRaises((ValueError,KeyError)):
                settings.measure_selection_observation(g,'installed',cfg,name,v,current)
        entry=current.entries[name];receipt=Path(entry['runtime'])/'attempts'/name/'receipt.json';raw=receipt.read_bytes()
        try:
            receipt.write_bytes(raw+b' ')
            with self.assertRaisesRegex(ValueError,'original_metadata_pin_or_provenance'):
                settings.measure_selection_observation(graph,'prepared',cfg,name,selected)
        finally:receipt.write_bytes(raw)

    def test_unknown_wrong_project_unjustified_hold_and_unexpected_return_are_not_positive(self):
        from symphony_capacity import AdmissionError
        graph,cfg,current,values=self.fixture();name='UIF-102'
        expected=settings.selection_stage_declarations(graph['current']['semantic_consumers'],'installed')[5]['required']['recovery']['selected_readback'][name]
        for error in (AdmissionError('unknown_reason'),AdmissionError('native_harness_binding'),RuntimeError('unexpected')):
            with self.subTest(error=str(error)),patch.object(current,'_native_harness_selection',side_effect=error),\
                 self.assertRaises((ValueError,RuntimeError)):
                settings.measure_selected_current_readers(current,name,expected)
        wrong=copy.deepcopy(values[name]);wrong['binding']['project_id']='00000000-0000-4000-8000-000000000999'
        with self.assertRaisesRegex(ValueError,'selection_packet_original_identity'):
            settings.measure_selection_observation(graph,'installed',cfg,name,wrong,current)
        with patch.object(current,'_native_harness_selection',return_value=values[name]),\
             self.assertRaisesRegex(ValueError,'selection_expected_reader_outcome'):
            settings.measure_selected_current_readers(current,name,expected)
        current.config['source_head']='f'*40
        with self.assertRaises(AdmissionError):current.guard()

    def test_actual_installed_and_prepared_runtime_samples_join_raw_readback_without_state_changes(self):
        import io,tarfile
        from test_native_harness_runtime import REAL_CHECK_OUTPUT
        graph,cfg,current,_=self.fixture();runtime=current.runtime;source=Path(graph['package']['locations']['installed_source_root'])
        op=self.save('measurement-operation.json',{'synthetic':'direct runtime reader, not sealed OP'})
        with patch.object(settings,'actual_python',return_value={'runtime_root':str(runtime)}):
            installed,actual=settings.measure_runtime(graph,'installed',op)
        self.assertEqual(type(actual).__name__,'CurrentWork')
        self.assertEqual(installed['mode'],'actual-current-work')
        self.assertEqual(installed['state_before_sha256'],installed['state_after_sha256'])
        static_source=runtime/'prepared-source';static_source.mkdir()
        with tarfile.open(fileobj=io.BytesIO(REAL_CHECK_OUTPUT(['git','-C',str(source),'archive','HEAD']))) as archive:
            archive.extractall(static_source,filter='data')
        static_runtime=runtime/'prepared-runtime';static_runtime.mkdir()
        graph['package']['locations'].update(prepared_source_root=str(static_source),prepared_runtime_root=str(static_runtime))
        binding=dict(schema='protected-current-owner-v1',runtime=str(runtime),source_root=str(source),
            config_sha256=graph['proposal']['configuration']['sha256'],catalog_sha256=settings.sha(Path(cfg['catalog']).read_bytes()),
            python_sha256='e'*64)
        (static_runtime/'binding.json').write_bytes(settings.wire(binding))
        python={'runtime_root':str(static_runtime),'executable':{'sha256':'e'*64}}
        with patch.object(settings,'actual_python',return_value=python),\
             patch.object(settings,'installed_probe_reader',side_effect=AssertionError('prepared CurrentWork')):
            prepared,none=settings.measure_runtime(graph,'prepared',op)
        self.assertIsNone(none);self.assertEqual(prepared['apis'],[])
        self.assertEqual(prepared['mode'],'prepared-static-only')
        for sample in (prepared,installed):
            stage=sample['stage']
            readback=dict(version=1,kind='native-adoption-current-work-readback-v1',actor={'uid':1000},
                **{key:sample[key] for key in ('operation','stage','observed_at','configuration','full_state','selections','source','mode','apis')},
                evidence=self.save(stage+'-raw-sample.json',sample))
            proof={key:sample[key] for key in ('operation','stage','actor','source','configuration','source_root','runtime_root','install_root','python')}
            proof.update(binding=self.save(stage+'-binding.json',sample['binding_value']),
                git_evidence=self.save(stage+'-git.json',sample['git_evidence']),
                import_closure=self.save(stage+'-closure.json',sample['import_closure']),
                evidence=self.save(stage+'-readback.json',readback))
            graph['operation_ref']=op
            value,raw=settings.runtime_readback(graph,proof)
            self.assertEqual(raw['selection_measurements'],sample['selection_measurements'])
            self.assertEqual(value['evidence'],readback['evidence'])
            outcome='not-executed' if stage=='prepared' else 'held'
            self.assertEqual(raw['selection_measurements']['UIF-102']['observation']['readers']['selection']['outcome'],outcome)
        self.assertEqual(current.state_path.read_bytes(),self.before_state)

    def test_stage_tables_and_boundary_declarations_are_not_a_wildcard_hold(self):
        graph,_,_,_=self.fixture();original=graph['current']['semantic_consumers']
        for change in ('extra-stage','extra-name','conflict','admitted','missing-reader','bad-reason'):
            bad=copy.deepcopy(original)
            table=bad[5]['required']['recovery']['selected_readback']
            if change=='extra-stage':table['future']=copy.deepcopy(table['installed'])
            elif change=='extra-name':table['installed']['UIF-999']=copy.deepcopy(table['installed']['UIF-102'])
            elif change=='conflict':bad[3]['required']['recovery']['selected_readback']['installed']['purpose']='current-context-validation'
            elif change=='admitted':table['installed']['UIF-102']['readers']['selection']['outcome']='admitted'
            elif change=='missing-reader':del table['installed']['UIF-102']['readers']['unit']
            else:table['prepared']['UIF-102']['readers']['selection']['reason']='not a call'
            with self.subTest(change=change),self.assertRaises(ValueError):
                settings.selection_stage_declarations(bad,'installed')

    def test_original_actor_path_packet_custody_and_history_are_strict_in_prepared_data(self):
        graph,cfg,_,values=self.fixture();name='UIF-102'
        for change in ('actor','path','packet-pin','packet-unit','original-source-pin'):
            value=copy.deepcopy(values[name]);g=copy.deepcopy(graph)
            if change=='actor':value['context']['pending_unit_review']['actor_uid']=0
            elif change=='path':value['context']['native_runtime']=str(self.root.parent.parent)
            elif change=='packet-pin':value['packet']['sha256']='f'*64
            elif change=='packet-unit':value['binding']['packet_sha256']='f'*64
            else:g['current']['original_units'][1]['sourceRef']['sha256']='f'*64
            with self.subTest(change=change),self.assertRaises((ValueError,KeyError)):
                settings.measure_selection_observation(g,'prepared',cfg,name,value)

    def test_original_constructor_reader_calls_keep_their_actual_source_attribution(self):
        # The immutable old constructor fixture's bootstrap selection seam is
        # irrelevant here: exercise the new fixed reader-call helper directly.
        fixture_test=BaselinePersistedStateTests('runTest');self.addCleanup(fixture_test.doCleanups)
        fixture,_,_,_,_=fixture_test.old_source_fixture()
        current=fixture.native.CurrentWork(fixture.current.runtime,read_only=True);name=fixture.f.issue.identifier
        identity=self._save_at(current.runtime/'reader-identity.json',dict(evidence=self._save_at(
            current.runtime/'reader-body.json',current.gate_binding(fixture.f.issue,observation=True))))
        expected=dict(purpose='current-context-validation',authority=identity,original_identity=identity,
            original_source=identity,observer_source=dict(head=current.config['source_head'],tree='a'*40),
            context_source=dict(head=None,source_sha256=None),
            readers={k:dict(outcome='returned',reason=None) for k in ('selection','context','unit')})
        with patch.object(settings,'sealed'):
            self.assertEqual(settings.measure_selected_current_readers(current,name,expected),expected['readers'])

    def test_fresh_native19_and_original_source7_keep_all_native6_associations(self):
        graph,_,_,values=self.fixture();binding=copy.deepcopy(values['UIF-221']['binding'])
        packet=settings.load(values['UIF-221']['packet']);source=packet['handoff']['source']
        packet['handoff']['outputs']=[dict(path='tests/task221.py',sha256='a'*64)]
        binding.update(phase='integration',packet_sha256=settings.fp(packet))
        b=dict(version=1,kind='native-integration-binding-v1',repository=source['repository'],pr_number=None,
            **{k:binding[k] for k in ('issue_id','project_id','owner','unit_sha256','packet_sha256')},
            **{k:source[k] for k in ('head','base','tree')},head_branch=source['branch'],
            policy_sha256='d'*64,capacity_policy_sha256='e'*64,validation_operation_key='f'*64,
            outputs={'tests/task221.py':'a'*64},publication={'plan_sha256':'1'*64,'qualification_sha256':'2'*64},
            full_issue_acceptance_sha256=None)
        binding['operation_id']=settings.fp(b)
        settings._current_native_context(binding,{'publisher_review_binding':b},packet,graph)
        self.assertNotEqual(b['policy_sha256'],source['policy_sha256'])
        for change in ('old-binding','missing-full-issue','foreign-unit','foreign-project','source-extra','wrong-target','outputs'):
            changed=copy.deepcopy(b);p=copy.deepcopy(packet)
            if change=='old-binding':changed['version']=2
            elif change=='missing-full-issue':del changed['full_issue_acceptance_sha256']
            elif change=='foreign-unit':changed['unit_sha256']='0'*64
            elif change=='foreign-project':changed['project_id']='00000000-0000-4000-8000-000000000999'
            elif change=='source-extra':p['handoff']['source']['unqualified']='no'
            elif change=='wrong-target':p['handoff']['source']['target']='main'
            else:changed['outputs']={'other.py':'a'*64}
            with self.subTest(change=change),self.assertRaises(ValueError):
                settings._current_native_context(binding,{'publisher_review_binding':changed},p,graph)

    def test_next_baseline_keeps_the_older_context_epoch_as_exact_historical_provenance(self):
        graph,cfg,current,values=self.fixture();old_epoch=copy.deepcopy(graph['operation']['baseline'])
        old_configuration=graph['header']['current_configuration']
        graph['operation']['baseline']=copy.deepcopy(graph['operation']['target'])
        graph['current']['source']=copy.deepcopy(graph['operation']['baseline'])
        graph['header']['current_configuration']=graph['proposal']['configuration']
        graph['header']['current_state']=graph['proposal']['target_state']
        facts=settings.load(graph['current']['selection']);facts['source']=copy.deepcopy(graph['operation']['baseline'])
        graph['current']['selection']=self.save('next-selection-facts.json',facts)
        historical=dict(version=1,kind='native-adoption-runtime-facts-v1',payload_type='configuration',
            source=old_epoch,observed_at='2026-11-05T00:00:00Z',observed=old_configuration,
            authorised_payload=old_configuration,canonical_requirements=graph['current']['provenance']['requirements'][0],
            authority=graph['current']['authority'],observed_semantics_fingerprint=settings.fp(settings.load(old_configuration)),
            authorised_semantics_fingerprint=settings.fp(settings.load(old_configuration)))
        ref=self.save('original-controller-facts.json',historical)
        graph['current']['provenance']['current_observations'].append(ref)
        for name in ('UIF-102','UIF-138'):
            witness=settings.measure_selection_observation(graph,'installed',cfg,name,values[name],current)
            self.assertEqual(witness['observation']['context_source']['head'],old_epoch['head'])
            self.assertNotEqual(witness['observation']['context_source']['head'],graph['operation']['baseline']['head'])
            self.assertEqual(witness['observation']['readers']['selection']['outcome'],'held')
        graph['current']['provenance']['current_observations'].remove(ref)
        with self.assertRaisesRegex(ValueError,'selection_original_controller_provenance'):
            settings.measure_selection_observation(graph,'prepared',cfg,'UIF-102',values['UIF-102'])

    @staticmethod
    def _save_at(path,value):
        raw=settings.wire(value);path.write_bytes(raw)
        return dict(path=str(path),sha256=settings.sha(raw))


class QuiescentCutStateTests(unittest.TestCase):
    """Public-byte/pure-lifecycle tests, NOT an actual Root cut/lock/transport.

    Private adoption attempt intentionally does not exist: SDK has no right to
    open it. Real Root private-body/phase/kernel execution is owner128's lane.
    """
    def setUp(self):
        from datetime import datetime,timezone
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.stamp=datetime.now(timezone.utc).isoformat()
        RuntimeReadbackCarrierTests.setUpClass();self.schema=RuntimeReadbackCarrierTests.schema
        patcher=patch.object(settings,'sealed');patcher.start();self.addCleanup(patcher.stop)
        # Explicit Root0444-custody seam only; bytes/Refs/shape/source/Cut/CAS
        # derivation remain real and every access is counted below.
        self.opened=[]
        def public(reference):
            self.opened.append(reference['path'])
            self.assertNotEqual(reference['path'],getattr(self,'attempt_path',None))
            return settings.root_bytes(reference)
        patcher=patch.object(settings,'_cut_public',side_effect=public);patcher.start();self.addCleanup(patcher.stop)

    def save(self,name,value,*,raw=None):
        path=self.root/name;path.parent.mkdir(parents=True,exist_ok=True)
        raw=settings.wire(value) if raw is None else raw;path.write_bytes(raw)
        return dict(path=str(path),sha256=settings.sha(raw))

    def fixture(self,active=True,second_baseline=False,source_mutation=None,lock_scope_mutation=None,
                native_source_advanced=True,
                operator_source=('a688afd580384bbe4ec3ddf5cbd5d503b06d0856',
                    'd14fb5b129298dd0da53a7e49c59035aad2ef7ee62594d87dc2d13ead7f74917')):
        from test_native_harness_runtime import REAL_CHECK_OUTPUT
        repo=self.root/'repo';repo.mkdir()
        def git(*args):return REAL_CHECK_OUTPUT(['git','-C',str(repo),*args],text=True).strip()
        git('init','-q');git('config','user.name','Synthetic');git('config','user.email','synthetic@example.invalid')
        worktree=Path(__file__).resolve().parents[2]
        actual_head='5bf0561a0a62d08cc7fc625e87e6e31a8a1e6f09' if second_baseline else '5b8ca36e3a212d60db7b74bb8ccb37e3993bb01e'
        source_pins={}
        for name in ('tools/delivery/stokowski_adapter.py','tools/delivery/symphony_workspace.py'):
            raw=REAL_CHECK_OUTPUT(['git','-C',str(worktree),'show',actual_head+':'+name])
            if source_mutation=='binding' and name.endswith('/stokowski_adapter.py'):
                raw+=b'\nread_record = lambda path: {}\n'
            if source_mutation=='workspace' and name.endswith('/symphony_workspace.py'):
                raw+=b'\n# unqualified checkpoint implementation\n'
            file=repo/name;file.parent.mkdir(parents=True,exist_ok=True);file.write_bytes(raw);source_pins[name]=settings.sha(raw)
        git('add','.');git('commit','-qm','Actual baseline stop source blobs')
        baseline=dict(head=git('rev-parse','HEAD'),tree=git('rev-parse','HEAD^{tree}'))
        raw=REAL_CHECK_OUTPUT(['git','-C',str(worktree),'show',
            operator_source[0]+':tools/delivery/native_adoption_operator.py'])
        self.assertEqual(settings.sha(raw),operator_source[1])
        (repo/'tools/delivery/native_adoption_operator.py').write_bytes(raw)
        git('add','.');git('commit','-qm','Exact owner128 pure lifecycle implementation test dependency')
        target=dict(head=git('rev-parse','HEAD'),tree=git('rev-parse','HEAD^{tree}'))
        artifact=self.root/'staged';prepared=artifact/'runtime';source=artifact/'source'
        (source/'tools/delivery').mkdir(parents=True);prepared.mkdir(parents=True)
        (source/'tools/delivery/native_adoption_operator.py').write_bytes(raw)
        self.operator_pin=settings.sha(raw)
        runtime=self.root/'.delivery/stokowski/current';runtime.mkdir(parents=True)
        capacity=runtime/'capacity-policy.json';capacity.write_bytes(settings.wire({'symphony':{'pool_path':str(runtime/'pool')}}))
        cfg=dict(owner='existing-owner',runtime_root=str(runtime.parent),source_head=baseline['head'],source_sha256=source_pins,
            policy_sha256=settings.sha(capacity.read_bytes()),catalog=str(self.root/'native-catalog.json'))
        if lock_scope_mutation=='runtime-parent':cfg['runtime_root']=str(runtime.parent/'unrelated')
        before_cfg=self.save('before-config.json',cfg)
        next_cfg=copy.deepcopy(cfg);next_cfg.update(source_head=target['head'],
            owner_intake_policy=self.save('policy.json',{'source':'target'}),
            native_review_template=self.save('template.json',{'source':'target'}),native_harness_boundaries={})
        selections={};units=[];refs={};tasks={};observations={}
        project='00000000-0000-4000-8000-000000000001'
        for n in (102,138):
            name='UIF-'+str(n);issue='00000000-0000-4000-8000-'+str(n).zfill(12)
            original_runtime=runtime.parent/('original-'+name);directory=original_runtime/'attempts'/name
            directory.mkdir(parents=True)
            def original(filename,value):return self.save(str((original_runtime/filename).relative_to(self.root)),value)
            request={'prompt':'Synthetic original native unit','timeout_seconds':60}
            request_ref=original('requests/'+name+'.json',request)
            task=dict(issue_id=issue,owner=cfg['owner'],allowed_paths=['tests/'+name],resources={'cpu_millis':1})
            checkout=repo;branch=git('branch','--show-current')
            if not native_source_advanced:
                checkout=self.root/('native-checkout-'+name)
                REAL_CHECK_OUTPUT(['git','clone','-q','--no-hardlinks',str(repo),str(checkout)])
                REAL_CHECK_OUTPUT(['git','-C',str(checkout),'checkout','-q','-B',branch,baseline['head']])
            manifest=dict(project_id=project,branch=branch,base_revision=baseline['head'],tasks={name:task})
            manifest_ref=original('manifest.json',manifest)
            policy_ref=original('capacity-policy.json',{'synthetic':'original-policy'})
            install_ref=original('installation.json',{'synthetic':'original-installation'})
            admission=dict(version=1,owner=cfg['owner'],issue=name,issue_id=issue,source=str(checkout),
                manifest_sha256=manifest_ref['sha256'],request_sha256=request_ref['sha256'],
                policy_sha256=policy_ref['sha256'],installation_sha256=install_ref['sha256'],inputs={})
            admission_ref=original('current-admission.json',admission)
            refs[name]=dict(issue=name,issue_id=issue,runtime=str(original_runtime),admission_sha256=admission_ref['sha256'])
            native=dict(branch=manifest['branch'],head=manifest['base_revision'],owner=task['owner'],
                write_roots=task['allowed_paths'],resources=task['resources'],
                task_sha256=settings.fp(dict(runtime=str(original_runtime),manifest=manifest,request=request)))
            lease='original-lease-'+name
            records={'intent.json':dict(lease=lease,binding=native),
                'dispatch-intent.json':dict(expected_lease=lease,entry_sha256=settings.fp(refs[name]),
                    owner=cfg['owner'],request_sha256=request_ref['sha256'],manifest_sha256=manifest_ref['sha256']),
                'receipt.json':dict(lease=lease,binding_sha256=settings.fp(native),issue=name,status='succeeded',
                    child_tree_gone=True,accepted_delivery=False,source_head=baseline['head'],final_head=baseline['head'],
                    final_branch=manifest['branch'],parent_binding=native,origin='native-coding',exit_code=0,
                    turn_completed=True,source_identity_changed=False)}
            observations[name]={}
            for filename,value in records.items():
                ref=original('attempts/'+name+'/'+filename,value)
                Path(ref['path']).chmod(0o644)
                observations[name][filename]=dict(**ref,record=value)
            body=self.save(name+'-body.json',dict(project_id=project,issue_id=issue,
                admission_sha256=admission_ref['sha256'],operation_sha256=settings.fp(native),
                request_sha256=request_ref['sha256'],native_receipt_sha256=observations[name]['receipt.json']['sha256']))
            identity=self.save(name+'-identity.json',dict(version=1,kind='native-adoption-unit-identity-v1',
                category='native-unit',fingerprint=settings.fp(settings.load(body)),evidence=body,reader='CurrentWork.gate_binding'))
            original_source=self.save(name+'-source.json',admission)
            unit=dict(version=1,kind='native-adoption-original-unit-v1',identifier=name,project_id=project,
                role='native',identityRef=identity,sourceRef=original_source,generation=None,
                original_qualification=admission_ref,original_attempt=body)
            units.append(unit)
            selection=dict(binding=dict(issue_id=issue,project_id=project,owner=cfg['owner'],phase='integration',
                operation_id=settings.fp(name),packet_sha256='a'*64,unit_sha256=settings.fp(settings.load(body))),
                packet=self.save(name+'-packet.json',{'original':name}),context={})
            selections[name]=selection
            staged=self.save('staged/runtime/selections/'+name+'.json',selection)
            next_cfg['native_harness_boundaries'][name]=dict(path=str(runtime/(name+'-selection.json')),sha256=staged['sha256'])
            tasks[name]={'native_harness':{'selection_sha256':settings.fp(selection)},'original_unknown':'UUID-'+name}
        self.save('native-catalog.json',dict(version=1,entries=list(refs.values())))
        target_cfg=self.save('target-config.json',next_cfg)
        F=dict(owner=cfg['owner'],config_sha256=before_cfg['sha256'],pid=12345,stopped=not active,
            references=refs,bindings={name:settings.fp(entry) for name,entry in refs.items()},
            tasks=tasks,native_harness_publisher_invocations={'old':{'version':2,
                'history':['original'],'invocations':[{'status':'unknown','uuid':'preserved-original-UUID'}]}},
            unselected={'lease':'unknown','permissions':[False,None]})
        T0=copy.deepcopy(F);T0['config_sha256']=target_cfg['sha256']
        f=self.save('F.json',F);t0=self.save('T0.json',T0)
        smap=self.save('selections.json',selections)
        masked=copy.deepcopy(F);masked['config_sha256']=None
        header=dict(version=1,kind='native-adoption-selected-header-v1',header_only=True,no_history_or_effect_changes=True,
            current_state=f,current_configuration=before_cfg,current_selection=smap,target_state=t0,
            selected_identifiers=list(selections),whole_before_fingerprint=settings.fp(F),whole_after_fingerprint=settings.fp(T0),
            unchanged_projection_fingerprint=settings.fp(masked),review=self.save('header-review.json',{'independent':True}),
            rows=[dict(identifier=u['identifier'],before_fingerprint=settings.fp(selections[u['identifier']]),
                after_fingerprint=settings.fp(selections[u['identifier']]),invariant_identity=settings.load(u['identityRef'])['fingerprint'],
                invariant_source=u['sourceRef']['sha256'],invariant_generation=None) for u in units],
            allowed_header_changes=[dict(pointer=['config_sha256'],before_fingerprint=settings.fp(F['config_sha256']),
                after_fingerprint=settings.fp(T0['config_sha256']))])
        header_ref=self.save('header.json',header)
        authority=self.save('authority.json',{'purpose':'source-only synthetic test'})
        current=dict(source=baseline,original_units=units,authority=authority,
            provenance={'requirements':[authority],'current_observations':
                [ref for unit in units for ref in (unit['identityRef'],settings.load(unit['identityRef'])['evidence'],unit['sourceRef'])]},
            proof_freshness={'max_age_seconds':3600,'max_future_skew_seconds':1})
        declarations=[dict(id=n,role=r,current={a:{} for a in settings.AXES},required={a:{} for a in settings.AXES})
            for n,r in zip(settings.IDS,settings.SEMANTIC_ROLES)]
        def expected_observation(unit,stage):
            return dict(purpose='metadata-recovery',authority=authority,original_identity=unit['identityRef'],
                original_source=unit['sourceRef'],observer_source=baseline if stage=='baseline' else target,
                context_source={'head':None,'source_sha256':None},readers={k:{'outcome':
                    'not-executed' if stage=='prepared' else 'returned','reason':None} for k in ('selection','context','unit')})
        base={u['identifier']:expected_observation(u,'baseline') for u in units}
        future={s:{u['identifier']:expected_observation(u,s) for u in units} for s in ('prepared','installed')}
        declarations[5]['current']['recovery'].update(whole_state_sha256=settings.fp(F),selected_readback=base,
            untouched_unknown_graph=settings.fp(F['native_harness_publisher_invocations']))
        declarations[5]['required']['recovery'].update(whole_state_sha256=settings.fp(T0),selected_readback=future,
            untouched_unknown_graph=settings.fp(F['native_harness_publisher_invocations']))
        for index,unit in zip((3,4),units):
            name=unit['identifier']
            declarations[index]['current']['recovery']['selected_readback']=copy.deepcopy(base[name])
            declarations[index]['required']['recovery']['selected_readback']={s:copy.deepcopy(future[s][name]) for s in future}
        current['semantic_consumers']=declarations
        before={}
        for key,observed in [('configuration',before_cfg),('state',f),('selection',smap),
                             ('policy',self.save('before-policy.json',{})),('review_template',self.save('before-template.json',{}))]:
            current[key]=self.save(key+'-facts.json',dict(version=1,kind='native-adoption-runtime-facts-v1',
                payload_type=key.replace('_','-'),source=baseline,observed_at=self.stamp,observed=observed,
                authorised_payload=observed,canonical_requirements=authority,authority=authority,
                observed_semantics_fingerprint=settings.fp(settings.load(observed)),authorised_semantics_fingerprint=settings.fp(settings.load(observed))))
            before[key]=observed
        original_binding=self.save('before-binding.json',dict(schema='protected-current-owner-v1',runtime=str(runtime),
            source_root=str(repo),config_sha256=before_cfg['sha256'],catalog_sha256='c'*64,python_sha256='d'*64))
        if lock_scope_mutation=='binding':
            original_binding=self.save('before-binding.json',dict(settings.load(original_binding),runtime=str(runtime/'unrelated')))
        current['provenance']['current_observations'].append(original_binding)
        proposal=dict(selected_header=header_ref,target_state=t0,configuration=target_cfg,
            policy=next_cfg['owner_intake_policy'],review_template=next_cfg['native_review_template'],
            target_selection=smap,publisher_patch=self.save('publisher-patch.json',{'nonsecret':True}))
        package=dict(files={'tools/delivery/native_adoption_operator.py':self.operator_pin},locations={
            'artifact_root':str(artifact),'prepared_runtime_root':str(prepared),'prepared_source_root':str(source),
            'installed_runtime_root':str(runtime),'installed_source_root':str(repo)},
            git_evidence=self.save('git.json',{'repository':str(repo),'source_root':str(repo)}),
            **{k:self.save(k+'.json',{'source':'synthetic'}) for k in ('static_manifest','git_index','import_closure')})
        if operator_source[0]=='d294161d981055a79666855f7346b612b77794a6':
            package['locations'].update(publisher_sibling_directory=str(artifact/'publisher'),
                consumer_sibling_directory=str(artifact/'consumer'))
        evidence_holder={'package':package};independent_evidence_fixture(self,evidence_holder)
        op=dict(operation_id='a'*64,owner=cfg['owner'],baseline=baseline,target=target,
            current_facts=self.save('current-facts.json',current),target_proposal=self.save('proposal.json',proposal),
            source_package=self.save('package.json',package),mechanism_pins={'operator':self.operator_pin,'assets':'e'*64},
            artifact_namespace={'root':str(self.root),'operation_directory':'staged'})
        opref=self.save('operation.json',op)
        copies=[];sealed_files={}
        for name in selections:
            relative='runtime/selections/'+name+'.json';file=artifact/relative;pin=settings.sha(file.read_bytes())
            copies.append(dict(source=dict(path=str(file),sha256=pin,bytes=file.stat().st_size,uid=0),
                destination_relative=relative,destination_uid=0,destination_gid=0,destination_mode=0o444,authority=authority))
            sealed_files[relative]=dict(sha256=pin,bytes=file.stat().st_size)
        readset=self.save('readset.json',dict(version=1,kind='native-adoption-copy-readset-v1',operation=opref,
            source_namespace=str(repo),target_namespace=str(artifact),authority=authority,rows=copies,
            limits={'max_files':128,'max_file_bytes':1048576,'max_total_bytes':10485760,'authority':authority},
            **{k:package[k] for k in ('static_manifest','git_index','import_closure')}))
        seal_phase=self.save('seal-phase.json',dict(version=1,kind='native-adoption-phase-v1',operation=opref,phase='seal',proofs={'copy_readset':readset}))
        receipt=self.save('staged/seal-receipt.json',dict(version=1,kind='native-adoption-seal-receipt-v1',operation=opref,
            seal_phase=seal_phase,files=sealed_files,scope='source-only'))
        prepare=self.save('prepare-phase.json',dict(version=1,kind='native-adoption-phase-v1',operation=opref,phase='prepare',proofs={'copy_readset':readset}))
        rows=[]
        for key,ref,dst in [('configuration',target_cfg,'/etc/offmenu-stokowski-current/current.json'),
                            ('state',t0,str(runtime/'current-owner.json')),
                            ('policy',proposal['policy'],proposal['policy']['path']),
                            ('review_template',proposal['review_template'],proposal['review_template']['path'])]:
            rows.append(dict(purpose=key,identifier=None,source=ref,destination={'path':dst,'sha256':ref['sha256']},uid=0,gid=0,mode=0o444))
        for name,destination in next_cfg['native_harness_boundaries'].items():
            src=dict(path=str(prepared/'selections'/(name+'.json')),sha256=destination['sha256'])
            rows.append(dict(purpose='selection',identifier=name,source=src,destination=destination,uid=0,gid=0,mode=0o444))
        manifest=self.save('manifest.json',dict(version=1,kind='native-adoption-install-manifest-v1',operation=opref,
            phase=prepare,source_package=op['source_package'],target_proposal=op['target_proposal'],current_facts=op['current_facts'],
            source=target,authority=authority,copy_readset=readset,seal_receipt=receipt,current_binding={
                'path':'/etc/offmenu-stokowski-current/binding.json','sha256':original_binding['sha256']},
            runtime=str(runtime),before=before,files=rows,publisher_configuration=proposal['publisher_patch']))
        target_binding=self.save('staged/runtime/binding.json',dict(settings.load(original_binding),config_sha256=target_cfg['sha256']))
        transport=self.save('prepare-transport.json',dict(root_actor_uid=0,process_pid=12345,exit_code=0,
            operation=opref,phase=prepare,stdout_sha256=manifest['sha256'],assets_sha256=op['mechanism_pins']['assets']))
        self.save(op['operation_id']+'-prepared.json',dict(operation=opref,source_package=op['source_package'],
            captured={'manifest':manifest,'prepare_phase':prepare,'transport':transport},baseline={'original':True},
            prepared={'original':True},baseline_seven=authority,prepared_seven=authority,baseline_original=authority,
            baseline_intake=authority,selected_original_unit=authority,target_binding=target_binding,effects=False))
        Q=copy.deepcopy(F)
        if active:
            for name,records in observations.items():Q['tasks'][name].update(records)
            Q.update(stopped=True,child_cleanup_proven=True)
        q=self.save('Q.json',Q)
        TQ=copy.deepcopy(settings.load(q));TQ['config_sha256']=T0['config_sha256']
        tq=self.save('TQ.json',TQ,raw=(json.dumps(TQ,indent=2,ensure_ascii=True,allow_nan=False)+'\n').encode())
        locks=[dict(name=n,path=str(p),uid=(1000 if i<2 else 0),device=1,inode=i+1) for i,(n,p) in enumerate(zip(
            ('shared-root-coordinator','runtime-coordinator','publisher-repository'),
            (runtime.parent/'coordinator.lock',runtime/'coordinator.lock',Path('/var/lib/offmenu-publisher/integration/repository-owner.lock'))))]
        kernel=dict(actor_uid=0,observed_at=self.stamp,locks=locks,inflight=0,children_gone=True,
            actual_service=dict(MainPID='0',ActiveState='inactive',SubState='dead',ControlGroup='/test'),cgroup_path='/sys/fs/cgroup/test',
            cgroup_pids=[],owned_pids=[],pool_path=str(runtime/'pool/state.sqlite'),lease_status_sha256='f'*64)
        rawkernel=self.save('raw-kernel.json',kernel)
        leases=self.save('leases.json',{k:kernel[k] for k in ('pool_path','lease_status_sha256','inflight','observed_at')})
        self.attempt_path=str(self.root/(op['operation_id']+'-attempt.json'))
        cut=dict(operation=opref,attempt={'path':self.attempt_path,'sha256':'d'*64},selected_header=header_ref,
            early_manifest=manifest,initial_state=f,initial_target_state=t0,quiescent_state=q,installed_state=tq,kernel_observation=rawkernel)
        self.cut=cut;self.kernel=kernel;self.proof=dict(version=1,kind='native-adoption-kernel-proof-v1',operation=opref,
            phase='before',actor_uid=0,observed_at=self.stamp,locks=locks,inflight=0,children_gone=True,selected_lease_evidence=leases)
        graph=dict(schema=self.schema,operation_ref=opref,operation=op,header=header,proposal=proposal,package=package,
            approved=evidence_holder['approved'],
            current=current,phase={'proofs':{}})
        self.graph=graph;self.refresh();return graph,F,T0,Q,TQ

    def refresh(self):
        self.proof['evidence']=self.save('cut.json',self.cut)
        self.graph['phase']['proofs']['kernel_before']=self.save('kernel-proof.json',self.proof)

    def test_application_lock_roles_join_the_actual_kernel_cut_with_root_repository_and_actor(self):
        graph,_,_,Q,TQ=self.fixture()
        self.assertEqual([row['uid'] for row in self.kernel['locks']],[1000,1000,0])
        self.assertEqual(self.kernel['actor_uid'],0)
        self.assertEqual(settings.resolve_runtime_state(graph,'baseline')['value'],Q)
        self.assertEqual(settings.resolve_runtime_state(graph,'installed')['value'],TQ)
        self.assertNotIn(self.attempt_path,self.opened)

    def test_application_lock_role_order_path_owner_and_metadata_are_closed(self):
        graph,_,_,_,_=self.fixture();original=copy.deepcopy(self.kernel);proof=copy.deepcopy(self.proof)
        for case in ('role','order','shared-path','runtime-path','repository-path','shared-root-owner',
                     'runtime-root-owner','repository-user-owner','foreign-owner','bool-owner',
                     'actor','gid-field','mode-field','inode','device','aliased-metadata'):
            kernel=copy.deepcopy(original);self.proof=copy.deepcopy(proof)
            locks=kernel['locks']
            if case=='role':locks[0]['name']='arbitrary-resource'
            elif case=='order':locks[0],locks[1]=locks[1],locks[0]
            elif case=='shared-path':locks[0]['path']=str(self.root/'coordinator.lock')
            elif case=='runtime-path':locks[1]['path']=locks[0]['path']
            elif case=='repository-path':locks[2]['path']=str(self.root/'repository-owner.lock')
            elif case=='shared-root-owner':locks[0]['uid']=0
            elif case=='runtime-root-owner':locks[1]['uid']=0
            elif case=='repository-user-owner':locks[2]['uid']=1000
            elif case=='foreign-owner':locks[0]['uid']=1001
            elif case=='bool-owner':locks[2]['uid']=False
            elif case=='actor':kernel['actor_uid']=1000
            elif case=='gid-field':locks[0]['gid']=1001
            elif case=='mode-field':locks[0]['mode']=0o666
            elif case=='inode':locks[0]['inode']=0
            elif case=='device':locks[0]['device']=False
            else:locks[1]['device']=locks[0]['device'];locks[1]['inode']=locks[0]['inode']
            self.proof['locks']=locks;self.proof['actor_uid']=kernel['actor_uid']
            self.cut['kernel_observation']=self.save('bad-role-kernel-'+case+'.json',kernel);self.refresh()
            with self.subTest(case=case),self.assertRaises(ValueError):
                settings.resolve_runtime_state(graph,'installed')
        self.assertNotIn(self.attempt_path,self.opened)

    def test_application_lock_ownership_requires_the_protected_binding_and_runtime_parent(self):
        for case,reason in (('binding','cut_original_controller_binding'),
                            ('runtime-parent','cut_application_lock_scope')):
            with self.subTest(case=case):
                # Each variant has an independently rebuilt, internally joined
                # graph; refusal cannot be satisfied by a stale record hash.
                nested=type(self)('runTest');nested.setUp()
                try:
                    graph,*_=nested.fixture(lock_scope_mutation=case)
                    with self.assertRaisesRegex(ValueError,reason):settings.resolve_runtime_state(graph,'installed')
                finally:nested.doCleanups()

    def test_active_and_inactive_exact_complete_states_never_open_private_attempt(self):
        graph,F,T0,Q,TQ=self.fixture()
        for stage,value,ref in [('baseline',Q,self.cut['quiescent_state']),('installed',TQ,self.cut['installed_state'])]:
            measured=settings.resolve_runtime_state(graph,stage)
            self.assertEqual(measured['value'],value);self.assertEqual(measured['reference'],ref)
            self.assertEqual(measured['fingerprint'],settings.fp(value))
        self.assertEqual(settings.resolve_runtime_state(graph,'prepared')['value'],T0)
        graph['phase']['proofs']={}
        self.assertEqual(settings.resolve_runtime_state(graph,'baseline')['value'],F)
        with self.assertRaisesRegex(ValueError,'installed_quiescent_cut_required'):settings.resolve_runtime_state(graph,'installed')
        self.assertNotIn(self.attempt_path,self.opened)

    def test_second_baseline_actual_new_adapter_sha_qualifies_without_old_pin_remint(self):
        graph,F,T0,Q,TQ=self.fixture(second_baseline=True)
        cfg=settings.load(graph['header']['current_configuration'])
        self.assertEqual(cfg['source_sha256']['tools/delivery/stokowski_adapter.py'],
            '8cf2459ff5743953d9f473887453cc3236072925a88ee80695b4224e45adf6c3')
        self.assertEqual(settings.resolve_runtime_state(graph,'installed')['value'],TQ)
        self.assertEqual(cfg,settings.load(graph['header']['current_configuration']))

    def test_closed_cut_namespace_phase_kernel_and_target_corruption_refuse(self):
        graph,_,_,_,_=self.fixture();original=copy.deepcopy(self.cut);proof=copy.deepcopy(self.proof)
        for case in ('missing','extra','wrong-attempt','cross-op','after','live','locks','history','raw-encoding'):
            self.cut=copy.deepcopy(original);self.proof=copy.deepcopy(proof)
            if case=='missing':del self.cut['early_manifest']
            elif case=='extra':self.cut['kind']='not permitted'
            elif case=='wrong-attempt':self.cut['attempt']['path']=str(self.root/'different-attempt.json')
            elif case=='cross-op':self.cut['operation']=self.save('other-op.json',{'different':True})
            elif case=='after':self.proof['phase']='after'
            elif case=='live':self.proof['inflight']=1
            elif case=='locks':self.proof['locks'][0]['path']='/wrong/lock'
            elif case=='history':
                q=settings.load(self.cut['quiescent_state']);q['unselected']['lease']='rewritten'
                self.cut['quiescent_state']=self.save('bad-Q.json',q)
            else:self.cut['installed_state']=self.save('wrong-encoding.json',settings.load(self.cut['installed_state']))
            self.refresh()
            with self.subTest(case=case),self.assertRaises((ValueError,KeyError)):
                settings.resolve_runtime_state(graph,'installed')
        self.assertNotIn(self.attempt_path,self.opened)

    def test_inactive_q_equals_f_uses_same_closed_cut_path(self):
        graph,F,T0,Q,TQ=self.fixture(active=False)
        self.assertEqual(Q,F);self.assertEqual(TQ,T0)
        self.assertEqual(settings.resolve_runtime_state(graph,'installed')['value'],TQ)

    def test_actual_before_source_mutation_is_not_an_accepted_old_pin_or_ast_remap(self):
        graph,_,_,_,_=self.fixture(source_mutation='binding')
        with self.assertRaises(ValueError):settings.resolve_runtime_state(graph,'installed')

    def test_any_public_ref_alias_to_private_attempt_refuses_before_open(self):
        graph,_,_,_,_=self.fixture()
        graph['phase']['proofs']['kernel_before']=copy.deepcopy(self.cut['attempt'])
        with self.assertRaisesRegex(ValueError,'private_adoption_attempt_reference'):
            settings.resolve_runtime_state(graph,'installed')
        with patch.object(settings,'read',side_effect=AssertionError('private body read')):
            with self.assertRaisesRegex(ValueError,'private_adoption_attempt_reference'):
                settings.root_bytes(self.cut['attempt'])
        # The public loader logs an attempted ROLE access, but the underlying
        # read guard must reject before any filesystem/body operation occurs.

    def test_only_whole_state_semantic_paths_change_and_prepared_remains_T0(self):
        graph,F,T0,Q,TQ=self.fixture()
        for stage in ('baseline','installed','prepared'):
            original=settings.selection_stage_declarations(graph['current']['semantic_consumers'],stage)
            expected=copy.deepcopy(original)
            if stage=='baseline':expected[5]['current']['recovery']['whole_state_sha256']=settings.fp(Q)
            if stage!='prepared':expected[5]['required']['recovery']['whole_state_sha256']=settings.fp(TQ)
            self.assertEqual(settings.state_stage_declarations(graph,stage),expected)
        self.assertEqual(settings.load(self.cut['initial_state']),F)
        self.assertEqual(settings.load(self.cut['initial_target_state']),T0)
        self.assertNotEqual(settings.fp(F),settings.fp(Q))
        self.assertNotEqual(settings.fp(T0),settings.fp(TQ))

    def test_actual_cut_refs_join_raw_readback_and_never_relabel_prior_F_T0(self):
        graph,F,T0,Q,TQ=self.fixture();runtime=graph['package']['locations']['installed_runtime_root']
        for stage in ('baseline','installed','prepared'):
            resolved=settings.resolve_runtime_state(graph,stage)
            src=graph['operation']['baseline' if stage=='baseline' else 'target']
            cfg=graph['header']['current_configuration'] if stage=='baseline' else graph['proposal']['configuration']
            mode='prepared-static-only' if stage=='prepared' else 'actual-current-work'
            apis=[] if stage=='prepared' else ['stokowski_adapter.CurrentWork(read_only=True)','CurrentWork.guard()','stokowski_adapter.current_config']
            binding=settings.load(self.root_ref('before-binding.json'))
            git=dict(version=1,kind='native-adoption-git-evidence-v1',source=src,repository=str(self.root/'repo'),source_root=str(self.root/'repo'))
            closure=dict(version=1,kind='native-adoption-import-closure-v1',source=src,files={})
            sample=dict(version=1,kind='native-adoption-runtime-sample-v1',operation=graph['operation_ref'],stage=stage,
                actor={'role':'consumer','uid':1000,'gid':1000},observed_at=self.stamp,source=src,configuration=cfg,
                full_state=resolved['reference'],selections=graph['proposal']['target_selection'],mode=mode,apis=apis,
                source_root=str(self.root/'repo'),runtime_root=runtime,install_root=str(self.root/'python'),
                python=self.save('python-'+stage+'.json',{}),binding_value=binding,git_evidence=git,import_closure=closure,
                state_before_sha256=resolved['reference']['sha256'],state_after_sha256=resolved['reference']['sha256'])
            readback=dict(version=1,kind='native-adoption-current-work-readback-v1',actor={'uid':1000},
                **{k:sample[k] for k in ('operation','stage','observed_at','configuration','full_state','selections','source','mode','apis')},
                evidence=self.save(stage+'-sample.json',sample))
            proof={k:sample[k] for k in ('operation','stage','actor','source','configuration','source_root','runtime_root','install_root','python')}
            proof.update(binding=self.save(stage+'-binding.json',binding),git_evidence=self.save(stage+'-git.json',git),
                import_closure=self.save(stage+'-closure.json',closure),evidence=self.save(stage+'-readback.json',readback))
            _,raw=settings.runtime_readback(graph,proof)
            self.assertEqual(raw['full_state'],resolved['reference'])
            if stage=='baseline':
                readback['full_state']=graph['header']['current_state']
                proof['evidence']=self.save('relabelled-F-readback.json',readback)
                with self.assertRaisesRegex(ValueError,'actual_current_work_readback_join'):
                    settings.runtime_readback(graph,proof)
            if stage=='installed':
                sample['state_before_sha256']='0'*64
                readback['evidence']=self.save('wrong-before-state.json',sample)
                proof['evidence']=self.save('wrong-before-readback.json',readback)
                with self.assertRaisesRegex(ValueError,'actual_runtime_full_state_byte_pins'):
                    settings.runtime_readback(graph,proof)
        self.assertNotIn(self.attempt_path,self.opened)

    def root_ref(self,name):
        path=self.root/name
        return dict(path=str(path),sha256=settings.sha(path.read_bytes()))

    def test_manifest_substitution_and_missing_public_original_binding_cannot_be_hidden_by_cut(self):
        graph,_,_,_,_=self.fixture();manifest=settings.load(self.cut['early_manifest'])
        manifest['files'][0]['uid']=1000
        self.cut['early_manifest']=self.save('substituted-manifest.json',manifest);self.refresh()
        with self.assertRaisesRegex(ValueError,'cut_original_preparation_capture'):
            settings.resolve_runtime_state(graph,'installed')
        # The private attempt was not opened to catch this substitution.
        self.assertNotIn(self.attempt_path,self.opened)

    def test_public_kernel_pool_and_lock_scope_are_independent_of_asserted_root_flags(self):
        graph,_,_,_,_=self.fixture();original=copy.deepcopy(self.kernel);proof=copy.deepcopy(self.proof)
        for case,reason in [('pool','cut_actual_pool_scope'),('lock','cut_fixed_kernel_locks'),
                            ('boolean','cut_raw_kernel_types'),('cgroup','cut_actual_cgroup_scope')]:
            kernel=copy.deepcopy(original);self.proof=copy.deepcopy(proof)
            if case=='pool':kernel['pool_path']=str(self.root/'foreign/state.sqlite')
            elif case=='lock':kernel['locks'][0]['path']=str(self.root/'foreign.lock');self.proof['locks']=kernel['locks']
            elif case=='boolean':kernel['actor_uid']=False
            else:kernel['cgroup_path']='/sys/fs/cgroup/foreign'
            self.cut['kernel_observation']=self.save('bad-kernel-'+case+'.json',kernel)
            self.refresh()
            with self.subTest(case=case),self.assertRaisesRegex(ValueError,reason):
                settings.resolve_runtime_state(graph,'installed')

    def test_changed_native_stop_receipt_and_reordered_unknown_history_are_not_progress_waivers(self):
        graph,_,_,Q,_=self.fixture()
        entry=next(iter(Q['references'].values()));issue=entry['issue']
        file=Path(entry['runtime'])/'attempts'/issue/'receipt.json';raw=file.read_bytes()
        file.write_bytes(settings.wire({'unknown':'new value not captured in Q'}))
        with self.assertRaises(ValueError):settings.resolve_runtime_state(graph,'installed')
        file.write_bytes(raw)
        bad=copy.deepcopy(Q);bad['native_harness_publisher_invocations']['old']['history'].append('new unsupported history')
        self.cut['quiescent_state']=self.save('rewritten-history.json',bad);self.refresh()
        with self.assertRaises(ValueError):settings.resolve_runtime_state(graph,'installed')

    def test_real_public_custody_check_does_not_accept_user_owned_mutable_json(self):
        # The positive tests explicitly isolate Root custody. Exercise the real
        # public guard independently so that seam never becomes production law.
        ref=self.save('not-root-public.json',{'actor_uid':0})
        with patch.object(settings,'_cut_public',wraps=QuiescentCutStateTests.real_public):
            with self.assertRaisesRegex(ValueError,'cut_public_custody'):
                settings._cut_public(ref)

    real_public=staticmethod(settings._cut_public)


class OriginalSourcePurposeTests(unittest.TestCase):
    """Real native chains/Git and actual retained-source getter; Root DATA custody seam only."""
    def native(self,**kw):
        x=QuiescentCutStateTests('runTest');x.setUp();self.addCleanup(x.doCleanups)
        graph,*_=x.fixture(**kw)
        unit=graph['current']['original_units'][0]
        selected=settings.load(graph['header']['current_selection'])[unit['identifier']]
        return x,graph,unit,selected

    def intake(self):
        import stokowski_source as source,stokowski_prepare as prepare
        from test_stokowski_project_source import ProjectSourceTests
        x=ProjectSourceTests('runTest');x.setUp();self.addCleanup(x.doCleanups)
        current,policy=x.context();accepted=x.evidence(x.accepted,x.tree)
        # Disposable fixture production only. The measured reader below is
        # the real non-materializing retained Task7 getter, never a stub.
        source.acquire_project_source(current,'UIF-150',policy,accepted)
        current.read_only=True
        current.config['source_sha256']={'tools/delivery/stokowski_source.py':settings.sha(Path(source.__file__).read_bytes())}
        with patch.object(prepare,'owner_intake_policy',return_value=policy):
            selected=prepare.owner_policy_task_source(current.config,'UIF-150',
                'ce60c1ab-a732-4a71-8471-14c9dc393886',materialize=False)
        def save(name,value):
            path=x.root/name;path.write_bytes(settings.wire(value));return dict(path=str(path),sha256=settings.sha(path.read_bytes()))
        self.enterContext(patch.object(settings,'sealed'))
        RuntimeReadbackCarrierTests.setUpClass()
        body=save('intake-identity-body.json',{'selection':{'project_id':'ce60c1ab-a732-4a71-8471-14c9dc393886'},'generation':'a'*64})
        identity=save('intake-identity.json',dict(version=1,kind='native-adoption-unit-identity-v1',
            category='retained-intake',fingerprint=settings.fp(settings.load(body)),evidence=body,
            reader='stokowski_prepare.owner_policy_qualification_record'))
        qual=save('qualification-snapshot.json',{'original':'source-only-spec'})
        attempt=save('attempt-snapshot.json',{'original':'stopped-result'})
        unit=dict(identifier='UIF-150',generation='a'*64,identityRef=identity,sourceRef=save('task7.json',selected),
            original_qualification=dict(path=str(current.root/'old-user-qualification.json'),sha256=qual['sha256']),
            original_attempt=dict(path=str(current.root/'old-user-attempt.json'),sha256=attempt['sha256']))
        for key,snapshot in (('original_qualification',qual),('original_attempt',attempt)):
            old=Path(unit[key]['path']);old.write_bytes(Path(snapshot['path']).read_bytes());old.chmod(0o600)
        graph=dict(schema=RuntimeReadbackCarrierTests.schema,current={'provenance':{'current_observations':[qual,attempt]}})
        return x,graph,unit,selected,save

    def test_native_exact_checkout_and_advanced_controller_use_original_admission_not_task7(self):
        import stokowski_prepare as prepare
        for advanced in (False,True):
            x,g,u,s=self.native(native_source_advanced=advanced)
            with patch.object(prepare,'owner_policy_task_source',side_effect=AssertionError('native has no intake getter')):
                result=settings.qualify_original_source(g,u,s)
            self.assertEqual(result['category'],'native-unit')
            self.assertEqual(result['source'],result['admission'])
            self.assertEqual(u['sourceRef']['sha256'],result['identity']['admission_sha256'])
            self.assertEqual(result['git_source']['head'],result['manifest']['base_revision'])
            self.assertNotEqual(result['git_source']['head'],g['operation']['target']['head'])
            self.assertEqual(set(result['source']),{'version','owner','issue','issue_id','source',
                'manifest_sha256','request_sha256','policy_sha256','installation_sha256','inputs'})
            self.assertNotIn(x.attempt_path,x.opened)

    def test_native_source_ref_body_reader_category_branch_and_future_head_refuse(self):
        x,g,u,s=self.native();original=copy.deepcopy(u);refs=list(g['current']['provenance']['current_observations'])
        for case in ('source-body','source-sha','reader','category','project','manifest','input','receipt'):
            unit=copy.deepcopy(original);g['current']['provenance']['current_observations']=list(refs)
            identity=settings.load(unit['identityRef'])
            if case in ('reader','category'):
                identity['reader']='arbitrary-reader' if case=='reader' else identity['reader']
                if case=='category':identity['category']='retained-intake'
                unit['identityRef']=x.save('wrong-identity.json',identity)
            elif case in ('source-body','source-sha'):
                value=settings.load(unit['sourceRef']);value['source']=str(x.root/'foreign-source')
                unit['sourceRef']=x.save('wrong-native-source.json',value)
                if case=='source-sha':unit['sourceRef']['sha256']='f'*64
            elif case=='project':unit['project_id']='00000000-0000-4000-8000-000000000999'
            elif case in ('manifest','input'):
                value=settings.load(unit['sourceRef']);value['manifest_sha256']='f'*64
                if case=='input':value['inputs']={'/not/an/admitted/input':'f'*64}
                unit['sourceRef']=x.save('wrong-native-source.json',value)
            else:
                value=settings.load(identity['evidence']);value['native_receipt_sha256']='f'*64
                identity['evidence']=x.save('wrong-body.json',value);identity['fingerprint']=settings.fp(value)
                unit['identityRef']=x.save('wrong-identity.json',identity)
            g['current']['provenance']['current_observations'] += [unit['identityRef'],unit['sourceRef']]
            with self.subTest(case=case),self.assertRaises((ValueError,FileNotFoundError)):
                settings.qualify_original_source(g,unit,s)
        g['current']['provenance']['current_observations']=refs
        checkout=settings.load(u['sourceRef'])['source']
        from test_native_harness_runtime import REAL_CHECK_OUTPUT
        branch=REAL_CHECK_OUTPUT(['git','-C',checkout,'branch','--show-current'],text=True).strip()
        REAL_CHECK_OUTPUT(['git','-C',checkout,'branch','-m','wrong-original-branch'])
        with self.assertRaisesRegex(ValueError,'original_native_source_branch'):settings.qualify_original_source(g,u,s)
        REAL_CHECK_OUTPUT(['git','-C',checkout,'branch','-m',branch])
        REAL_CHECK_OUTPUT(['git','-C',checkout,'-c','user.name=Test','-c','user.email=test@example.invalid',
            'commit','--allow-empty','-qm','Unapproved controller tip'])
        with self.assertRaisesRegex(ValueError,'original_native_source_advanced_controller'):
            settings.qualify_original_source(g,u,s)

    def test_native_original_refs_require_unique_root_witness_and_never_open_old_paths(self):
        x,g,u,s=self.native();refs=g['current']['provenance']['current_observations']
        for key in ('original_qualification','original_attempt'):
            snapshot=x.save(key+'-snapshot.json',{'actual-like-user-metadata':key})
            old=x.root/(key+'-never-open.json');old.write_bytes(Path(snapshot['path']).read_bytes());old.chmod(0o600)
            u[key]=dict(path=str(old),sha256=snapshot['sha256']);refs.append(snapshot)
        forbidden={u[k]['path'] for k in ('original_qualification','original_attempt')};read=settings.read
        def observed(path,*a,**kw):
            self.assertNotIn(str(path),forbidden);return read(path,*a,**kw)
        with patch.object(settings,'read',side_effect=observed):settings.qualify_original_source(g,u,s)
        witness=refs.pop()
        with self.assertRaisesRegex(ValueError,'original_metadata_pin_or_provenance'):settings.qualify_original_source(g,u,s)
        refs.extend([witness,x.save('duplicate-attempt.json',settings.load(witness))])
        with self.assertRaisesRegex(ValueError,'original_metadata_pin_or_provenance'):settings.qualify_original_source(g,u,s)

    def test_retained_actual_getter_task7_preserves_nested_accepted_and_original_refs(self):
        x,g,u,actual,_=self.intake();oldrefs=copy.deepcopy([u['original_qualification'],u['original_attempt']])
        forbidden={ref['path'] for ref in oldrefs};read=settings.read
        def observed(path,*a,**kw):
            self.assertNotIn(str(path),forbidden);return read(path,*a,**kw)
        with patch.object(settings,'read',side_effect=observed),patch.object(settings,'observe_original_native_metadata',
                side_effect=AssertionError('intake cannot become native')):
            result=settings.qualify_original_source(g,u,None)
        self.assertEqual(result['category'],'retained-intake');self.assertEqual(result['source'],actual)
        self.assertEqual(set(result['source']['accepted']),{'branch','head','tree','evidence'})
        self.assertEqual([u['original_qualification'],u['original_attempt']],oldrefs)
        self.assertEqual(u['generation'],'a'*64)

    def test_retained_wrong_nested_accepted_evidence_acquisition_and_generation_refuse(self):
        x,g,u,actual,save=self.intake()
        for case in ('head','tree','branch','flatten','evidence','acquisition','acquisition-evidence','generation','reader'):
            unit=copy.deepcopy(u);value=copy.deepcopy(actual)
            if case in ('head','tree'):value['accepted'][case]='f'*40
            elif case=='branch':value['accepted']['branch']='main'
            elif case=='flatten':value['accepted']=value['accepted']['evidence']
            elif case=='evidence':value['accepted']['evidence']['sha256']='f'*64
            elif case.startswith('acquisition'):
                acquired=settings.load(value['ref'])
                if case=='acquisition':acquired['base']='f'*40
                else:acquired['evidence']=dict(path=str(x.root/'foreign-evidence'),sha256='f'*64)
                value['ref']=save('wrong-acquisition.json',acquired)
            elif case=='generation':unit['generation']=None
            else:
                identity=settings.load(unit['identityRef']);identity['reader']='CurrentWork.gate_binding'
                unit['identityRef']=save('wrong-intake-identity.json',identity)
            unit['sourceRef']=save('wrong-task7.json',value)
            with self.subTest(case=case),self.assertRaises(ValueError):settings.qualify_original_source(g,unit,None)


class RuntimeReadbackCarrierTests(unittest.TestCase):
    """Real selected V1 schema/file pins; Root custody is an explicit seam."""
    @classmethod
    def setUpClass(cls):
        repository=Path(__file__).resolve().parents[2]
        schema=repository/'contracts/native-adoption-v1.schema.json'
        # This isolated source branch predates Root's schema integration. Use
        # the exact selected contract blob for local unit qualification only.
        raw=(schema.read_bytes() if schema.exists() else subprocess.check_output([
            '/usr/bin/git','-C',str(repository),'show',
            'c6151660af98d80da03454cb9cce55b423b9994a:contracts/native-adoption-v1.schema.json']))
        cls.schema=json.loads(raw)

    def setUp(self):
        from datetime import datetime,timezone
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.stamp=datetime.now(timezone.utc).isoformat();self.op=self.save('op',{'synthetic':True})
        self.cfg=self.save('cfg',{});self.state=self.save('state',{'tasks':{}});self.selections=self.save('selections',{})
        self.source={'head':'a'*40,'tree':'b'*40}
        self.git=dict(version=1,kind='native-adoption-git-evidence-v1',source=self.source,
            repository=str(self.root/'repo'),source_root=str(self.root/'source'))
        self.closure=dict(version=1,kind='native-adoption-import-closure-v1',source=self.source,files={'code.py':'a'*64})
        self.binding={'schema':'protected-current-owner-v1','runtime':str(self.root),'config_sha256':self.cfg['sha256'],
            'catalog_sha256':'a'*64,'source_root':str(self.root/'source'),'python_sha256':'b'*64}
        self.sample=dict(version=1,kind='native-adoption-runtime-sample-v1',operation=self.op,stage='prepared',
            actor={'role':'consumer','uid':1000,'gid':1000},observed_at=self.stamp,configuration=self.cfg,
            source=self.source,full_state=self.state,selections=self.selections,mode='prepared-static-only',apis=[],
            source_root=str(self.root/'source'),runtime_root=str(self.root),install_root=str(self.root/'python'),
            python=self.save('python',{}),binding_value=self.binding,git_evidence=self.git,import_closure=self.closure,
            state_before_sha256=self.state['sha256'],state_after_sha256=self.state['sha256'])
        self.readback=dict(version=1,kind='native-adoption-current-work-readback-v1',operation=self.op,stage='prepared',
            actor={'uid':1000},observed_at=self.stamp,configuration=self.cfg,source=self.source,
            full_state=self.state,selections=self.selections,mode='prepared-static-only',apis=[])
        self.runtime={k:self.sample[k] for k in ('operation','stage','actor','source','configuration','source_root','runtime_root','install_root','python')}
        self.runtime.update(binding=self.save('binding',self.binding),git_evidence=self.save('git',self.git),
            import_closure=self.save('closure',self.closure))
        self.graph=dict(schema=self.schema,operation_ref=self.op,current={'proof_freshness':{
            'max_age_seconds':60,'max_future_skew_seconds':1}},proposal={'target_state':self.state,
            'target_selection':self.selections},phase={'proofs':{}},header={
            'current_state':self.state,'current_selection':self.selections,
            'whole_before_fingerprint':settings.fp(settings.load(self.state)),
            'whole_after_fingerprint':settings.fp(settings.load(self.state))})
        patcher=patch.object(settings,'sealed');patcher.start();self.addCleanup(patcher.stop)

    def save(self,name,value):
        path=self.root/name;raw=settings.wire(value);path.write_bytes(raw)
        return {'path':str(path),'sha256':settings.sha(raw)}

    def seal(self):
        self.readback['evidence']=self.save('sample',self.sample)
        self.runtime['evidence']=self.save('readback',self.readback)

    def test_settings_builder_joins_all_actual_typed_evidence_without_future_settings(self):
        # Authority/isolated-actor qualification belongs to load_v1_graph and
        # Root. This tests the complete typed builder using real pinned files,
        # actual interpreter/dependency bytes and synthetic actor observations.
        import jsonschema
        prefix=Path(sys.prefix).resolve();dependency=Path(jsonschema.__file__).resolve()
        python=dict(version=1,kind='native-adoption-python-sample-v1',operation=self.op,
            actor={'role':'consumer','uid':settings.os.getuid(),'gid':settings.os.getgid()},observed_at=self.stamp,
            executable={'path':str(Path(sys.executable).resolve()),'sha256':settings.sha(Path(sys.executable).resolve().read_bytes())},
            prefix=str(prefix),base_prefix=str(Path(sys.base_prefix).resolve()),
            version_info={key:getattr(sys.version_info,key) for key in ('major','minor','micro','releaselevel','serial')},
            isolation_flags=['-I','-B'],dependency_pins={str(dependency.relative_to(prefix)):settings.sha(dependency.read_bytes())},
            runtime_root=str(self.root))
        proof=python|{'kind':'native-adoption-python-proof-v1','evidence':self.save('python-sample',python)}
        pyref=self.save('python-proof',proof)
        self.sample.update(python=pyref,install_root=str(prefix));self.runtime.update(python=pyref,install_root=str(prefix))
        self.seal();self.runtime.update(version=1,kind='native-adoption-runtime-proof-v1',observed_at=self.stamp)
        runtime_ref=self.save('runtime-proof',self.runtime)
        phase=self.save('actor-phase',{'version':1,'kind':'native-adoption-phase-v1','operation':self.op,'phase':'prepared','proofs':{}})
        provenance=dict(phase='prepared',source_role='target',mode='candidate-approved-public-spec',source_ref=self.save('public-spec',{}))
        project='11111111-1111-1111-1111-111111111111'
        sample=dict(version=1,kind='native-adoption-publisher-sample-v1',operation=self.op,phase=phase,
            stage='prepared',actor={'uid':984,'gid':976},source=self.source,observed_at=self.stamp,
            controller_configuration=self.cfg,publisher_configuration_sha256='a'*64,publisher_closure_sha256='b'*64,
            module_pins={'code.py':'a'*64},dependency_pins={'lib.py':'b'*64},publisher_project_ids=[project],
            owner_python_sha256=proof['executable']['sha256'],publisher_policy_provenance=provenance,
            public_view={'schema':'offmenu-native-publication-capabilities/1','owner':'owner','controller_runtime':str(self.root),
                'source':{'head':self.source['head'],'sha256':{'code.py':'a'*64}},'profiles':{}},
            checks=['actual-uid984-gid976','Host._sealed-before-private-read','fixed-closure-validated-before-private-read',
                'fixed-private-config-hash-only','native_publication_capabilities-actual-call'])
        sample_ref=self.save('publisher-sample',sample)
        observation=dict(version=1,kind='native-adoption-publisher-observation-v1',operation=self.op,phase=phase,
            stage='prepared',source=self.source,observed_at=self.stamp,actor={'uid':0},sample=sample_ref,
            publisher_project_ids=[project],owner_python_sha256=sample['owner_python_sha256'],publisher_policy_provenance=provenance,
            transport={'submitted_payload_sha256':settings.sha(settings.actor_wire(self.op,phase)),
                'evidence_sha256':sample_ref['sha256'],'root_actor_uid':0,'process_pid':123,'exit_code':0})
        facts=self.save('facts',{})
        capture=dict(version=1,kind='native-adoption-stage-proof-v1',operation=self.op,stage='prepared',
            actor={'role':'root','uid':0,'gid':0},source=self.source,observed_at=self.stamp,current_facts=facts,
            evidence=self.save('publisher-observation',observation),read_only=True)
        self.graph.update(operation={'owner':'owner','current_facts':facts,'baseline':{'head':'c'*40,'tree':'d'*40},
            'target':self.source,'source_package':self.save('package',{}),'project_scope':{'projects':[{'project_id':project}]}},
            package={'locations':{'prepared_runtime_root':str(self.root),'prepared_source_root':str(self.root/'source')}},
            header=self.graph['header']|{'current_selection':self.selections},phase={'proofs':{
                'stage_capture':self.save('capture',capture),'python':pyref,'runtime':runtime_ref}})
        self.graph['proposal']['configuration']=self.cfg
        self.graph['current']['semantic_consumers']=[{'id':name,'role':role,
            'current':{axis:{} for axis in settings.AXES},'required':{axis:{} for axis in settings.AXES}}
            for name,role in zip(settings.IDS,settings.SEMANTIC_ROLES)]
        # This older fixture isolates the typed actual-evidence Ref chain; its
        # semantic declarations are deliberately empty, not admission evidence.
        with patch.object(settings,'selection_stage_declarations',side_effect=lambda value,stage:copy.deepcopy(value)):
            value=settings.settings_value(self.graph)
        self.assertEqual(value['kind'],'native-adoption-consumer-settings-v1')
        self.assertEqual(set(value['proofs']),{'stage_capture','python','runtime'})
        self.assertEqual(value['operation'],self.op)
        self.assertEqual(value['current_selection'],self.selections)
        # A Root metadata envelope cannot substitute for its actual raw sample.
        proof['evidence']=self.save('not-python-sample',{'kind':'native-adoption-runtime-sample-v1'})
        self.graph['phase']['proofs']['python']=self.save('wrong-python-proof',proof)
        with self.assertRaisesRegex(ValueError,'actual_python_raw_sample_join'):settings.settings_value(self.graph)

    def test_same_readback_reference_points_to_raw_sample_without_cycle(self):
        self.seal();readback,sample=settings.runtime_readback(self.graph,self.runtime)
        self.assertEqual(readback,self.readback);self.assertEqual(sample,self.sample)
        self.assertNotEqual(self.runtime['evidence'],readback['evidence'])
        self.assertEqual(readback['apis'],[])

    def test_raw_sample_wrong_kind_actor_source_selection_or_measured_body_refuses(self):
        original_sample=copy.deepcopy(self.sample);original_readback=copy.deepcopy(self.readback)
        for case in ('raw-carrier','actor','source','selection','sample-source','binding'):
            with self.subTest(case=case):
                self.sample=copy.deepcopy(original_sample);self.readback=copy.deepcopy(original_readback)
                self.runtime['binding']=self.save('binding',self.binding)
                if case=='actor':self.readback['actor']={'uid':0}
                elif case=='source':self.readback['source']={'head':'c'*40,'tree':'d'*40}
                elif case=='selection':self.readback['selections']=self.save('foreign-selections',{'wrong':{}})
                elif case=='sample-source':self.sample['source']={'head':'c'*40,'tree':'d'*40}
                elif case=='binding':self.runtime['binding']=self.save('wrong-binding',self.binding|{'python_sha256':'f'*64})
                self.seal()
                if case=='raw-carrier':self.runtime['evidence']=self.readback['evidence']
                with self.assertRaises(ValueError):settings.runtime_readback(self.graph,self.runtime)

if __name__ == "__main__":
    unittest.main()
