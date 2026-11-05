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
            proof = settings.verify_source_bytes(prepared, repository, epoch, files, configured=files)
            self.assertFalse(proof['effects'])
            self.assertEqual(before, {p: p.stat().st_mtime_ns for p in prepared.rglob('*.py')})
            missing = dict(files); missing.pop(next(iter(settings.FIXED_SIBLINGS)))
            with self.assertRaisesRegex(ValueError, 'source_closure'):
                settings.verify_source_bytes(prepared, repository, epoch, missing, configured={})
            with self.assertRaisesRegex(ValueError, 'git_tree'):
                settings.verify_source_bytes(prepared, repository, epoch | {'tree': 'f'*40}, files, configured={})
            path = prepared / 'src/extra.py'; path.write_bytes(b'# changed\n')
            with self.assertRaisesRegex(ValueError, 'source_bytes'):
                settings.verify_source_bytes(prepared, repository, epoch, files, configured={})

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
        original_setup=RuntimeBoundaryTests.setUp
        def setup(boundary):
            original_setup(boundary)
            boundary.originals=[boundary.fixture.bound_gate(n)[:2] for n in (102,138)]
        RuntimeReadbackCarrierTests.setUpClass();self.schema=RuntimeReadbackCarrierTests.schema
        with patch.object(RuntimeBoundaryTests,'setUp',setup):
            sealed=SealedCurrentFactoryTests(methodName='runTest');self.addCleanup(sealed.doCleanups);sealed.setUp()
        source=sealed.f.fixture.source;runtime=sealed.current.runtime;writer=sealed.f.fixture.write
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
            src=save(name+'-source.json',dict(repository='example/offmenu',checkout=str(source),
                head=baseline['head'],tree=baseline['tree'],branch='feature/test-current',accepted=None,ref=None))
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
        self.graph,self.cfg,self.current,self.values=graph,cfg,current,values
        self.before_state=runtime.joinpath('current-owner.json').read_bytes()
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
            python=self.save('python',{}),binding_value=self.binding,git_evidence=self.git,import_closure=self.closure)
        self.readback=dict(version=1,kind='native-adoption-current-work-readback-v1',operation=self.op,stage='prepared',
            actor={'uid':1000},observed_at=self.stamp,configuration=self.cfg,source=self.source,
            full_state=self.state,selections=self.selections,mode='prepared-static-only',apis=[])
        self.runtime={k:self.sample[k] for k in ('operation','stage','actor','source','configuration','source_root','runtime_root','install_root','python')}
        self.runtime.update(binding=self.save('binding',self.binding),git_evidence=self.save('git',self.git),
            import_closure=self.save('closure',self.closure))
        self.graph=dict(schema=self.schema,operation_ref=self.op,current={'proof_freshness':{
            'max_age_seconds':60,'max_future_skew_seconds':1}},proposal={'target_state':self.state,
            'target_selection':self.selections})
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
            header={'current_selection':self.selections},phase={'proofs':{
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
