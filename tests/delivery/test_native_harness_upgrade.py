"""Executable upgrade tests on disposable filesystem and fixed fake service only."""
import copy
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile
import time
import unittest
from dataclasses import replace
from unittest.mock import patch, mock_open

import native_harness_upgrade as upgrade
import protected_owner_install as protected
import test_native_harness_adoption as preflight_tests
# Explicit test-only current owner126 source selection; no production loader.
if os.environ.get('OFFMENU_CONTRACT_IMPACT_SOURCE'):
    import importlib.util
    import sys
    spec=importlib.util.spec_from_file_location('contract_impact',os.environ['OFFMENU_CONTRACT_IMPACT_SOURCE'])
    selected_impact=importlib.util.module_from_spec(spec)
    sys.modules['contract_impact']=selected_impact
    spec.loader.exec_module(selected_impact)

from contract_impact import AXES, assess_contract_impact, require_contract_alignment
from native_harness_contract import fingerprint


def impact_request(reference, before='1'*40, after='b'*40, phase='admission'):
    values = {key: {'version': 1} for key in AXES}
    return dict(version=1, kind='consumed-contract-impact-v1', before_source=before,
        after_source=after, contracts={'native-v1':dict(before='1'*64, after='2'*64,
            axes=sorted(AXES))}, records=[dict(id='catalog-uif-142', issue='UIF-142',
            owner='root-owner', kind='current', phase=phase, reference=reference,
            consumes={'native-v1':'1'*64}, current=values, required=copy.deepcopy(values))])


def alignment_receipt(request):
    return dict(version=1, kind='consumed-contract-alignment-v1',
        assessment_sha256=fingerprint(assess_contract_impact(request)), resolutions={})


class FixtureHost(upgrade.Host):
    state = dict(ActiveState='inactive', SubState='dead', MainPID='0')
    bound = True
    moves = 0
    fail_move = None

    def service_state(self):
        return dict(self.state)

    def process_bound(self, pid, runtime):
        return self.bound

    def move(self, old, new):
        self.moves += 1
        if self.moves == self.fail_move:
            raise OSError('synthetic interrupted rename')
        super().move(old, new)


def closure(root):
    directories, files = {}, {}
    for path in (root, *root.rglob('*')):
        name = str(path.relative_to(root)) if path != root else ''
        if path.is_dir():
            path.chmod(0o755)
        info = path.stat()
        item = dict(mode=stat.S_IMODE(info.st_mode), uid=info.st_uid, gid=info.st_gid)
        if path.is_dir():
            directories[name] = item
        else:
            files[name] = dict(item, size=info.st_size, sha256=protected.sha(path.read_bytes()))
    return dict(directories=directories, files=files)


class UpgradeTests(unittest.TestCase):
    def setUp(self):
        self.source = preflight_tests.AdoptionTests()
        self.source.setUp()
        self.addCleanup(self.source.doCleanups)
        self.temp = tempfile.TemporaryDirectory(prefix='offmenu-upgrade-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.host = FixtureHost(_synthetic=self.root)
        self.operation = '9' * 64
        self.manifest = dict(version=1, kind='native-harness-upgrade-v1',
            operation_id=self.operation, preflight_sha256='', old={}, new={}, legacy_receipts={})
        for role in upgrade.TARGETS:
            target, stage, _ = upgrade.locations(role, self.operation)
            if role == 'publisher_config':
                directory = self.root/upgrade.TARGETS[role][1:]
                directory.mkdir(parents=True)
                directory.chmod(0o750)
                self.publisher_dir = directory
                self.publisher_key = directory/upgrade.PUBLISHER_KEY
                self.key_bytes = b'SYNTHETIC ONLY private key sentinel'
                self.publisher_key.write_bytes(self.key_bytes)
                self.publisher_key.chmod(0o440)
                for side, absolute in (('old',target),('new',stage)):
                    path = self.root/absolute[1:]
                    path.write_text(json.dumps({'synthetic_config':side}))
                    path.chmod(0o440)
                    info=path.stat()
                    self.manifest[side][role]=dict(directories={'':dict(mode=0o750,uid=info.st_uid,gid=info.st_gid)},
                        files={'config.json':dict(mode=0o440,uid=info.st_uid,gid=info.st_gid,size=info.st_size,sha256=protected.sha(path.read_bytes()))})
                continue
            for side, absolute in (('old', target), ('new', stage)):
                path = self.root / absolute[1:]
                path.mkdir(parents=True)
                (path/'module.txt').write_text(side + role)
                (path/'module.txt').chmod(0o444)
                if role == 'owner_source':
                    (path/'.git').mkdir()
                    (path/'.git/HEAD').write_text(('1' if side == 'old' else 'b') * 40 + '\n')
                    (path/'.git/HEAD').chmod(0o444)
                    if side == 'new':
                        (path/'source').mkdir()
                        (path/'source/fixture.py').write_bytes(b'coherent source artifact')
                        (path/'source/fixture.py').chmod(0o444)
                if side == 'old':
                    path.chmod(0o755)
                    info=path.stat()
                    self.manifest[side][role]=dict(kind='retained-directory-v1',dev=info.st_dev,ino=info.st_ino,uid=info.st_uid,gid=info.st_gid,mode=stat.S_IMODE(info.st_mode))
                else:
                    self.manifest[side][role] = closure(path)
        source = self.source
        source.snapshot['runtime_path'] = '/private/.delivery/stokowski/current'
        for role, key in (('owner_source','source'), ('owner_venv','runtime'), ('owner_config','config')):
            ref = source.write(protected.encoded(self.manifest['old'][role]))
            source.snapshot[key+'_sha256'] = ref['sha256']
            source.rollback['artifacts'][key] = ref
        source.request['legacy_snapshot'] = source.write(source.snapshot)
        source.stop.update(snapshot_sha256=source.request['legacy_snapshot']['sha256'], observed_at=time.time())
        source.request['stop_witness'] = source.write(source.stop)
        source.rollback['snapshot_sha256'] = source.request['legacy_snapshot']['sha256']
        source.request['rollback'] = source.write(source.rollback)
        target = source.request['target']
        target['dependencies'] = source.write(protected.encoded(self.manifest['new']['owner_venv']))
        target['config'] = source.write(protected.encoded(self.manifest['new']['owner_config']))
        from native_harness_contract import fingerprint
        source.request['readback'].update(closure_sha256=fingerprint(target),
            config_sha256=target['config']['sha256'], dependencies_sha256=target['dependencies']['sha256'])
        from native_harness_adoption import prepare
        self.plan = prepare(source.request, source.policy, evidence_root=source.root,
                            accepted=source.accepted)
        self.manifest['preflight_sha256'] = protected.sha(self.plan)
        for absolute in (str(protected.RECEIPT), upgrade.STATE + '/publisher-install.jsonl'):
            path = self.root / absolute[1:]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('original permanent receipt\n')
            path.chmod(0o600)
            self.manifest['legacy_receipts'][absolute] = protected.sha(path.read_bytes())
        self.runtime = '/private/.delivery/stokowski/current'
        self.runtime_root = '/private/.delivery/stokowski'
        for absolute in (self.runtime + '/coordinator.lock', self.runtime_root + '/coordinator.lock',
                         upgrade.STATE+'/integration/repository-owner.lock'):
            path = self.root / absolute[1:]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'')
            path.chmod(0o600)
        for directory in self.root.rglob('*'):
            if directory.is_dir():
                directory.chmod(0o755)
        self.publisher_dir.chmod(0o750)
        self.admission = upgrade.OwnerAdmission('root-owner', protected.sha(self.plan),
            upgrade.upgrade_digest(self.manifest), '7'*64, time.time()+200)
        self.quiet = upgrade.Quiescence(source.request['legacy_snapshot']['sha256'],
            '8'*64, time.time(), 0, True, ())
        self.refresh_custody()
        self.refresh_publisher_custody()
        metadata = self.root/'private/contract-input.json'
        metadata.write_bytes(b'{"existing_current_metadata":true}\n')
        self.contract_metadata = metadata
        request = impact_request(dict(path='/private/contract-input.json', sha256=protected.sha(metadata.read_bytes())), phase='adoption')
        self.alignment = upgrade.ContractAlignment(request, alignment_receipt(request))
        self.repin_alignment()

    def repin_alignment(self):
        from dataclasses import asdict
        self.admission = replace(self.admission,
            contract_alignment_sha256=upgrade.upgrade_digest(asdict(self.alignment)))

    def refresh_publisher_custody(self):
        from dataclasses import asdict
        key=self.publisher_key.lstat()
        self.pub_custody=upgrade.PublisherConfigCustody(
            upgrade.identity(self.publisher_dir.lstat()),upgrade.identity(key),key.st_size,
            key.st_mtime_ns,key.st_ctime_ns,'5'*64,time.time())
        self.admission=replace(self.admission,publisher_config_custody_sha256=upgrade.upgrade_digest(asdict(self.pub_custody)))

    def refresh_custody(self, historical=False):
        roles = ('runtime-coordinator', 'shared-root-coordinator', 'publisher-repository')
        paths = (self.runtime+'/coordinator.lock', self.runtime_root+'/coordinator.lock',
                 upgrade.STATE+'/integration/repository-owner.lock')
        records = []
        for role, absolute in zip(roles, paths):
            path = self.root/absolute[1:]
            parents = tuple(upgrade.ParentCustody(str(parent),
                upgrade.identity((self.root/str(parent)[1:]).lstat()))
                for parent in reversed(Path(absolute).parents))
            old = historical and role == 'runtime-coordinator'
            policy = ('caller-historical-0664-v1' if old else
                      'publisher-existing-v1' if role == 'publisher-repository' else 'caller-private-v1')
            writers = ('uid:'+str(os.geteuid()), 'gid:'+str(os.getegid())) if old else ('uid:'+str(os.geteuid()),)
            records.append(upgrade.LockRecord(role, absolute, parents, upgrade.identity(path.lstat()), policy, writers))
        self.custody = upgrade.LockCustody(self.runtime, self.runtime_root,
            self.source.snapshot['config_sha256'], '6'*64, self.quiet.evidence_sha256,
            time.time(), tuple(records))
        from dataclasses import asdict
        self.admission = replace(self.admission, lock_custody_sha256=upgrade.upgrade_digest(asdict(self.custody)))

    def repin_custody(self):
        from dataclasses import asdict
        self.admission = replace(self.admission,
            lock_custody_sha256=upgrade.upgrade_digest(asdict(self.custody)))

    def add_selected_public_ca(self):
        from dataclasses import asdict
        from native_harness_adoption import prepare
        from native_harness_contract import fingerprint
        pins=[]
        for side in ('new',):
            for role, relative in upgrade.PUBLIC_CA_PATHS.items():
                target,stage,_=upgrade.locations(role,self.operation)
                base=self.root/(target if side=='old' else stage)[1:]
                file=base/relative
                file.parent.mkdir(parents=True)
                raw=('SYNTHETIC PUBLIC CA '+side+' '+role).encode()
                file.write_bytes(raw);file.chmod(0o444)
                selected_blob=protected.sha(raw)  # Independent fixture producer selection.
                value=closure(base)
                self.manifest[side][role]=value
                pins.append(upgrade.PublicCARecordPin(role,upgrade.upgrade_digest(value),relative,
                    selected_blob,protected.sha(('PUBLICRECORD '+side+' '+role).encode())))
        source=self.source
        old=source.write(protected.encoded(self.manifest['old']['owner_venv']))
        source.snapshot['runtime_sha256']=old['sha256']
        source.rollback['artifacts']['runtime']=old
        source.request['legacy_snapshot']=source.write(source.snapshot)
        source.stop['snapshot_sha256']=source.request['legacy_snapshot']['sha256']
        source.request['stop_witness']=source.write(source.stop)
        source.rollback['snapshot_sha256']=source.request['legacy_snapshot']['sha256']
        source.request['rollback']=source.write(source.rollback)
        source.request['target']['dependencies']=source.write(protected.encoded(self.manifest['new']['owner_venv']))
        source.request['readback'].update(closure_sha256=fingerprint(source.request['target']),
            dependencies_sha256=source.request['target']['dependencies']['sha256'])
        self.plan=prepare(source.request,source.policy,evidence_root=source.root,accepted=source.accepted)
        self.manifest['preflight_sha256']=protected.sha(self.plan)
        self.public_ca_pins=tuple(pins)
        self.admission=replace(self.admission,plan_sha256=protected.sha(self.plan),
            upgrade_sha256=upgrade.upgrade_digest(self.manifest),
            public_ca_pins_sha256=upgrade.upgrade_digest([asdict(pin) for pin in pins]))
        self.quiet=replace(self.quiet,snapshot_sha256=source.request['legacy_snapshot']['sha256'])

    def repin_public_ca(self):
        from dataclasses import asdict
        self.admission=replace(self.admission,
            public_ca_pins_sha256=upgrade.upgrade_digest([asdict(pin) for pin in self.public_ca_pins]))

    def execute(self, **kwargs):
        args = dict(admission=self.admission, quiescence=self.quiet,
                    lock_custody=self.custody, publisher_config_custody=self.pub_custody,
                    contract_alignment=self.alignment, host=self.host)
        args.update(kwargs)
        if hasattr(self,'public_ca_pins') and 'public_ca_pins' not in args:
            args['public_ca_pins']=self.public_ca_pins
        return upgrade.execute(self.plan,self.manifest,**args)

    def assert_final_guard_time_hold(self, read_kind, lifetime):
        clock=[time.time()]
        if lifetime=='native':
            self.quiet=replace(self.quiet,observed_at=clock[0]-250)
        elif lifetime=='lock':
            self.custody=replace(self.custody,observed_at=clock[0]-250)
            self.repin_custody()
        elif lifetime=='publisher':
            from dataclasses import asdict
            self.pub_custody=replace(self.pub_custody,observed_at=clock[0]-250)
            self.admission=replace(self.admission,
                publisher_config_custody_sha256=upgrade.upgrade_digest(asdict(self.pub_custody)))
        created=[0];reads=[0]
        create=self.host.create
        read=getattr(self.host,read_kind)
        def mark_intent(*args):
            result=create(*args)
            created[0]+=1
            return result
        def slow_final_read(*args):
            result=read(*args)
            if created[0]==2:
                reads[0]+=1
                if reads[0]==2:
                    clock[0]=self.admission.expires_at+1 if lifetime=='admission' else clock[0]+60
            return result
        error={'admission':'admission_expired','native':'native_quiescence_required',
               'lock':'lock_custody_stale','publisher':'publisher_custody_stale'}[lifetime]
        with patch.object(upgrade.time,'time',side_effect=lambda:clock[0]), \
             patch.object(self.host,'create',side_effect=mark_intent), \
             patch.object(self.host,read_kind,side_effect=slow_final_read):
            with self.assertRaisesRegex(ValueError,error):
                self.execute()
        self.assertEqual(created[0],2)
        self.assertEqual(self.host.moves,0)
        self.assertTrue(upgrade.observe(self.manifest,host=self.host,
            publisher_config_custody=self.pub_custody)['intent_verified'])
        with self.assertRaisesRegex(ValueError,'prior_upgrade_no_replay'):
            self.execute()

    def test_ugc1_admission_expires_after_final_key_read_before_first_rename(self):
        self.assert_final_guard_time_hold('verify_publisher_custody','admission')

    def test_ugc1_admission_expires_after_final_lock_read_before_first_rename(self):
        self.assert_final_guard_time_hold('verify_locks','admission')

    def test_ugc1_native_witness_stales_after_final_key_read(self):
        self.assert_final_guard_time_hold('verify_publisher_custody','native')

    def test_ugc1_lock_custody_stales_after_final_lock_read(self):
        self.assert_final_guard_time_hold('verify_locks','lock')

    def test_ugc1_publisher_custody_stales_after_final_key_read(self):
        self.assert_final_guard_time_hold('verify_publisher_custody','publisher')

    def test_ugc1_publisher_move_own_key_read_expiry_prevents_its_syscall(self):
        from types import SimpleNamespace
        clock=[time.time()]
        read=self.host.verify_publisher_custody
        real_rename=upgrade.ctypes.CDLL(None,use_errno=True).renameat2
        actual_rename_times=[]
        def own_slow_read():
            result=read()
            if self.host.moves==9:  # Inside first publisher file move, after 8 directory moves.
                clock[0]=self.admission.expires_at+1
            return result
        def capture_rename(*args):
            actual_rename_times.append(clock[0])
            return real_rename(*args)
        proxy=SimpleNamespace(renameat2=capture_rename)
        with patch.object(upgrade.time,'time',side_effect=lambda:clock[0]), \
             patch.object(self.host,'verify_publisher_custody',side_effect=own_slow_read), \
             patch.object(upgrade.ctypes,'CDLL',return_value=proxy):
            with self.assertRaisesRegex(ValueError,'admission_expired'):
                self.execute()
        self.assertEqual(len(actual_rename_times),8)
        self.assertTrue(all(at<self.admission.expires_at for at in actual_rename_times))
        target,stage,backup=upgrade.locations('publisher_config',self.operation)
        self.assertTrue((self.root/target[1:]).is_file())
        self.assertTrue((self.root/stage[1:]).is_file())
        self.assertFalse((self.root/backup[1:]).exists())
        with self.assertRaisesRegex(ValueError,'prior_upgrade_no_replay'):
            self.execute()

    def test_ugc1_create_path_preparation_expiry_prevents_exclusive_open(self):
        clock=[time.time()];inside_create=[False];creates=[]
        create,path,opening=self.host.create,self.host.path,os.open
        def slow_path(*args):
            result=path(*args)
            if inside_create[0]:clock[0]=self.admission.expires_at+1
            return result
        def mark_create(*args):
            inside_create[0]=True
            try:return create(*args)
            finally:inside_create[0]=False
        def capture_open(file,flags,*args,**kwargs):
            if flags&os.O_CREAT:creates.append(clock[0])
            return opening(file,flags,*args,**kwargs)
        with patch.object(upgrade.time,'time',side_effect=lambda:clock[0]), \
             patch.object(self.host,'create',side_effect=mark_create), \
             patch.object(self.host,'path',side_effect=slow_path), \
             patch.object(upgrade.os,'open',side_effect=capture_open):
            with self.assertRaisesRegex(ValueError,'admission_expired'):
                self.execute()
        self.assertEqual(creates,[])
        self.assertEqual(self.host.moves,0)

    def test_ugc1_expiry_after_exclusive_open_blocks_content_and_retains_empty_fence(self):
        clock=[time.time()];opening=os.open;write=os.write;writes=[]
        def expire_after_open(file,flags,*args,**kwargs):
            fd=opening(file,flags,*args,**kwargs)
            if flags&os.O_CREAT:clock[0]=self.admission.expires_at+1
            return fd
        def capture_write(*args):
            writes.append(clock[0]);return write(*args)
        with patch.object(upgrade.time,'time',side_effect=lambda:clock[0]), \
             patch.object(upgrade.os,'open',side_effect=expire_after_open), \
             patch.object(upgrade.os,'write',side_effect=capture_write):
            with self.assertRaisesRegex(ValueError,'admission_expired'):
                self.execute()
        self.assertEqual(writes,[])
        fence=self.root/(upgrade.STATE+'/native-upgrade-from-'+upgrade.upgrade_digest(self.manifest['old'])+'.intent.json')[1:]
        self.assertEqual(fence.read_bytes(),b'')
        self.assertEqual(self.host.moves,0)
        with self.assertRaisesRegex(ValueError,'prior_upgrade_no_replay'):
            self.execute()

    def test_ugc1_partial_content_write_expiry_blocks_next_write_and_preserves_fence(self):
        clock=[time.time()];write=os.write;writes=[]
        def short_write(fd,raw):
            writes.append(clock[0])
            result=write(fd,raw[:16])
            clock[0]=self.admission.expires_at+1
            return result
        with patch.object(upgrade.time,'time',side_effect=lambda:clock[0]), \
             patch.object(upgrade.os,'write',side_effect=short_write):
            with self.assertRaisesRegex(ValueError,'admission_expired'):
                self.execute()
        self.assertEqual(len(writes),1)
        self.assertLess(writes[0],self.admission.expires_at)
        fence=self.root/(upgrade.STATE+'/native-upgrade-from-'+upgrade.upgrade_digest(self.manifest['old'])+'.intent.json')[1:]
        self.assertEqual(fence.stat().st_size,16)
        with self.assertRaisesRegex(ValueError,'prior_upgrade_no_replay'):
            self.execute()

    def test_real_temp_moves_exact_readback_and_permanent_nonreplay(self):
        result = self.execute()
        self.assertTrue(result['installed_verified'])
        self.assertTrue(result['rollback_verified'])
        self.assertFalse(result['active_observed'])
        for path,pin in self.manifest['legacy_receipts'].items():
            self.assertEqual(protected.sha((self.root/path[1:]).read_bytes()),pin)
        with self.assertRaisesRegex(ValueError,'prior_upgrade_no_replay'):
            self.execute()
        self.host.state = dict(ActiveState='active', SubState='running', MainPID='123')
        active = upgrade.verify_active(self.manifest,publisher_config_custody=self.pub_custody,host=self.host)
        self.assertTrue(active['active_observed'])
        self.assertEqual(active['host_scope'], 'synthetic')
        self.assertFalse(active['legacy_retired'])

    def test_partial_move_keeps_intent_old_custody_and_unknown_no_retry(self):
        self.host.fail_move = 2
        with self.assertRaises(OSError):
            self.execute()
        _,stage,backup = upgrade.locations('owner_source',self.operation)
        self.assertTrue((self.root/backup[1:]).exists())
        self.assertTrue((self.root/stage[1:]).exists())
        observation = upgrade.observe(self.manifest,publisher_config_custody=self.pub_custody,host=self.host)
        self.assertFalse(observation['installed_verified'])
        self.assertFalse(observation['replay_authorized'])
        with self.assertRaisesRegex(ValueError,'prior_upgrade_no_replay'):
            self.execute()
        self.manifest['operation_id'] = 'a' * 64
        self.admission = replace(self.admission, upgrade_sha256=upgrade.upgrade_digest(self.manifest))
        with self.assertRaisesRegex(ValueError,'prior_upgrade_no_replay'):
            self.execute()

    def test_admission_unknown_inflight_and_actual_service_hold_before_intent(self):
        for quiet in (replace(self.quiet,inflight=1),replace(self.quiet,children_gone=False),
                      replace(self.quiet,observed_at=time.time()-301),
                      replace(self.quiet,unresolved_operation_ids=('original-job',))):
            with self.subTest(quiet=quiet),self.assertRaises(ValueError):
                self.execute(quiescence=quiet)
        with self.assertRaises(ValueError):
            self.execute(admission=replace(self.admission,upgrade_sha256='0'*64))
        self.host.state = dict(ActiveState='active',SubState='running',MainPID='99')
        with self.assertRaisesRegex(ValueError,'actual_service_not_stopped'):
            self.execute()
        self.assertEqual(self.host.moves,0)

    def test_stage_extra_link_mode_or_bytes_drift_refuses_before_writes(self):
        _,stage,_ = upgrade.locations('publisher',self.operation)
        path = self.root/stage[1:]/'module.txt'
        original = path.read_bytes()
        path.chmod(0o644)
        path.write_bytes(b'changed')
        path.chmod(0o444)
        with self.assertRaises(ValueError):
            self.execute()
        path.chmod(0o644);path.write_bytes(original);path.chmod(0o444)
        path.unlink();path.symlink_to('/etc/passwd')
        with self.assertRaises((ValueError,OSError)):
            self.execute()
        self.assertEqual(self.host.moves,0)

    def test_old_closure_rebinding_and_backup_conflict_never_overwrite(self):
        self.manifest['old']['owner_source']['ino']+=1
        self.admission=replace(self.admission,upgrade_sha256=upgrade.upgrade_digest(self.manifest))
        with self.assertRaisesRegex(ValueError,'old_snapshot_closure'):
            self.execute()

    def test_no_intent_is_not_installed_and_active_process_must_match(self):
        self.assertFalse(upgrade.observe(self.manifest,publisher_config_custody=self.pub_custody,host=self.host)['installed_verified'])
        self.execute()
        self.host.state=dict(ActiveState='active',SubState='running',MainPID='123')
        self.host.bound=False
        with self.assertRaisesRegex(ValueError,'active_process_binding'):
            upgrade.verify_active(self.manifest,publisher_config_custody=self.pub_custody,host=self.host)
        self.host.bound=True
        path=self.root/upgrade.TARGETS['owner_source'][1:]/'module.txt'
        path.chmod(0o644);path.write_bytes(b'wrong');path.chmod(0o444)
        with self.assertRaisesRegex(ValueError,'active_closure_mismatch'):
            upgrade.verify_active(self.manifest,publisher_config_custody=self.pub_custody,host=self.host)

    def test_no_replace_rename_and_preexisting_receipt_are_permanent_fences(self):
        target,stage,backup=upgrade.locations('owner_config',self.operation)
        (self.root/backup[1:]).mkdir(mode=0o755)
        (self.root/backup[1:]).chmod(0o755)
        with self.assertRaisesRegex(ValueError,'rollback_slot_exists'):
            self.execute()
        window=upgrade.MutationWindow(self.admission,self.quiet,self.custody,self.pub_custody)
        with self.host.mutation_window(window),self.assertRaises(OSError):
            self.host.move(stage,target)
        self.assertTrue((self.root/stage[1:]).exists())

    def test_production_host_never_available_to_unprivileged_test(self):
        with self.assertRaisesRegex(ValueError,'root_owner_required'):
            upgrade.Host()

    def test_legacy_receipt_drift_after_install_remains_unknown(self):
        self.execute()
        path=self.root/str(protected.RECEIPT)[1:]
        path.write_text('changed original receipt')
        observation=upgrade.observe(self.manifest,publisher_config_custody=self.pub_custody,host=self.host)
        self.assertFalse(observation['legacy_receipts_verified'])
        self.assertFalse(observation['installed_verified'])

    def test_permission_drift_and_contended_existing_lock_hold(self):
        import fcntl
        lock=self.root/self.runtime[1:]/'coordinator.lock'
        with lock.open('r+') as stream:
            fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError):
                self.execute()
        _,stage,_=upgrade.locations('owner_source',self.operation)
        path=self.root/stage[1:]/'module.txt'
        path.chmod(0o666)
        with self.assertRaises(ValueError):
            self.execute()
        self.assertEqual(self.host.moves,0)

    def test_expiry_during_verification_blocks_first_move_and_preserves_intent(self):
        clock = [time.time()]
        verify = self.host.verify_role
        count = [0]
        def slow_verify(*args):
            result = verify(*args)
            count[0] += 1
            if count[0] == 12:
                clock[0] = self.admission.expires_at + 1
            return result
        with patch.object(upgrade.time, 'time', side_effect=lambda: clock[0]), \
             patch.object(self.host, 'verify_role', side_effect=slow_verify):
            with self.assertRaisesRegex(ValueError, 'admission_expired'):
                self.execute()
        self.assertEqual(self.host.moves, 0)
        observed = upgrade.observe(self.manifest,publisher_config_custody=self.pub_custody,host=self.host)
        self.assertTrue(observed['intent_verified'])
        self.assertFalse(observed['installed_verified'])
        with self.assertRaisesRegex(ValueError, 'prior_upgrade_no_replay'):
            self.execute()

    def test_expiry_between_renames_prevents_second_move_retains_original_custody(self):
        clock = [time.time()]
        move = self.host.move
        def expire_after_first(*args):
            move(*args)
            clock[0] = self.admission.expires_at + 1
        with patch.object(upgrade.time, 'time', side_effect=lambda: clock[0]), \
             patch.object(self.host, 'move', side_effect=expire_after_first):
            with self.assertRaisesRegex(ValueError, 'admission_expired'):
                self.execute()
        self.assertEqual(self.host.moves, 1)
        target, stage, backup = upgrade.locations('owner_source', self.operation)
        self.assertFalse((self.root / target[1:]).exists())
        self.host.verify(stage, self.manifest['new']['owner_source'])
        self.host.verify_role('owner_source',backup, self.manifest['old']['owner_source'])
        with self.assertRaisesRegex(ValueError, 'prior_upgrade_no_replay'):
            self.execute()

    def test_witness_stales_during_verification_without_admission_expiry(self):
        clock = [time.time()]
        quiet = replace(self.quiet, observed_at=clock[0] - 250)
        verify = self.host.verify_role
        count = [0]
        def slow_verify(*args):
            result = verify(*args)
            count[0] += 1
            if count[0] == 12:
                clock[0] += 60
            return result
        with patch.object(upgrade.time, 'time', side_effect=lambda: clock[0]), \
             patch.object(self.host, 'verify_role', side_effect=slow_verify):
            with self.assertRaisesRegex(ValueError, 'native_quiescence_required'):
                self.execute(quiescence=quiet)
        self.assertEqual(self.host.moves, 0)

    def test_service_changes_during_verification_blocks_mutation(self):
        verify = self.host.verify_role
        count = [0]
        def service_changes(*args):
            result = verify(*args)
            count[0] += 1
            if count[0] == 12:
                self.host.state = dict(ActiveState='active', SubState='running', MainPID='99')
            return result
        with patch.object(self.host, 'verify_role', side_effect=service_changes):
            with self.assertRaisesRegex(ValueError, 'actual_service_not_stopped'):
                self.execute()
        self.assertEqual(self.host.moves, 0)

    def test_service_changes_between_renames_blocks_second_mutation(self):
        move = self.host.move
        def start_between_moves(*args):
            move(*args)
            self.host.state = dict(ActiveState='active', SubState='running', MainPID='99')
        with patch.object(self.host, 'move', side_effect=start_between_moves):
            with self.assertRaisesRegex(ValueError, 'actual_service_not_stopped'):
                self.execute()
        self.assertEqual(self.host.moves, 1)
        self.assertTrue(upgrade.observe(self.manifest,publisher_config_custody=self.pub_custody,host=self.host)['intent_verified'])

    def test_expiry_during_service_readback_blocks_first_intent_write(self):
        clock = [time.time()]
        count = [0]
        def slow_service():
            count[0] += 1
            if count[0] == 2:
                clock[0] = self.admission.expires_at + 1
            return dict(ActiveState='inactive', SubState='dead', MainPID='0')
        with patch.object(upgrade.time, 'time', side_effect=lambda: clock[0]), \
             patch.object(self.host, 'service_state', side_effect=slow_service):
            with self.assertRaisesRegex(ValueError, 'admission_expired'):
                self.execute()
        self.assertEqual(self.host.moves, 0)
        self.assertFalse(upgrade.observe(self.manifest,publisher_config_custody=self.pub_custody,host=self.host)['intent_verified'])

    def test_all_three_existing_locks_contend_and_acquire_in_native_order(self):
        import fcntl
        for record in self.custody.locks:
            with self.subTest(role=record.role), (self.root/record.path[1:]).open('r') as stream:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                with self.assertRaises(BlockingIOError):
                    self.execute()
        observed = []
        flock = fcntl.flock
        by_inode = {(record.identity.dev, record.identity.ino):record.role for record in self.custody.locks}
        def record_order(fd, operation):
            info = os.fstat(fd)
            observed.append(by_inode[(info.st_dev, info.st_ino)])
            return flock(fd, operation)
        with patch.object(upgrade.fcntl, 'flock', side_effect=record_order):
            self.execute()
        self.assertEqual(observed, ['runtime-coordinator', 'shared-root-coordinator', 'publisher-repository'])

    def test_historical_0664_requires_exact_admitted_policy_and_writers(self):
        path = self.root/self.runtime[1:]/'coordinator.lock'
        path.chmod(0o664)
        self.refresh_custody()  # Pinning mode alone is not a policy exemption.
        with self.assertRaisesRegex(ValueError, 'lock_mode'):
            self.execute()
        self.refresh_custody(historical=True)
        record = self.custody.locks[0]
        self.custody = replace(self.custody, locks=(replace(record, permitted_writers=('uid:1000',)),)
                               + self.custody.locks[1:])
        self.repin_custody()
        with self.assertRaisesRegex(ValueError, 'lock_permitted_writers'):
            self.execute()
        self.refresh_custody(historical=True)
        original = upgrade.identity(path.stat())
        self.assertTrue(self.execute()['installed_verified'])
        self.assertEqual(upgrade.identity(path.stat()), original)

    def test_missing_unknown_or_unadmitted_custody_never_opens_lock_path(self):
        with patch.object(upgrade.os, 'open', side_effect=AssertionError('no unknown metadata access')):
            with self.assertRaisesRegex(ValueError, 'lock_custody_required'):
                self.execute(lock_custody=None)
            with self.assertRaisesRegex(ValueError, 'lock_custody_admission'):
                self.execute(admission=replace(self.admission,lock_custody_sha256='0'*64))
        original = self.custody
        for index in (1,2):  # Actual shared-root/publisher observations are unavailable.
            records = list(original.locks)
            records[index] = replace(records[index], identity=None)
            self.custody = replace(original, locks=tuple(records))
            self.repin_custody()
            with self.subTest(role=records[index].role), \
                 patch.object(upgrade.os, 'open', side_effect=AssertionError('no unknown metadata access')):
                with self.assertRaisesRegex(ValueError,'lock_metadata'):
                    self.execute()

    def test_lock_identity_or_mode_drift_is_not_requalified_from_filesystem(self):
        path = self.root/self.runtime[1:]/'coordinator.lock'
        path.chmod(0o644)
        with self.assertRaisesRegex(ValueError,'existing_lock_drift'):
            self.execute()
        path.chmod(0o600)
        path.rename(path.with_name('old-coordinator.lock'))
        path.write_bytes(b'')
        path.chmod(0o600)
        with self.assertRaisesRegex(ValueError,'existing_lock_drift'):
            self.execute()
        self.assertEqual(self.host.moves,0)

    def test_symlink_and_hardlink_locks_are_rejected_without_replacement(self):
        path = self.root/self.runtime[1:]/'coordinator.lock'
        original = path.with_name('original.lock')
        path.rename(original)
        path.symlink_to(original)
        with self.assertRaises(OSError):
            self.execute()
        path.unlink()
        original.rename(path)
        os.link(path,path.with_name('alias.lock'))
        with self.assertRaisesRegex(ValueError,'existing_lock_drift'):
            self.execute()
        self.assertEqual(self.host.moves,0)

    def test_lock_replacement_after_verification_holds_before_rename(self):
        verify = self.host.verify_role
        count = [0]
        def replace_lock(*args):
            result = verify(*args)
            count[0] += 1
            if count[0] == 12:
                path = self.root/self.runtime[1:]/'coordinator.lock'
                path.rename(path.with_name('original.lock'))
                path.write_bytes(b'')
                path.chmod(0o600)
            return result
        with patch.object(self.host,'verify_role',side_effect=replace_lock):
            with self.assertRaisesRegex(ValueError,'lock_name_identity_drift'):
                self.execute()
        self.assertEqual(self.host.moves,0)
        self.assertTrue(upgrade.observe(self.manifest,publisher_config_custody=self.pub_custody,host=self.host)['intent_verified'])

    def test_parent_replacement_after_verification_is_detected_by_held_descriptors(self):
        verify = self.host.verify_role
        count = [0]
        def replace_parent(*args):
            result = verify(*args)
            count[0] += 1
            if count[0] == 12:
                path = self.root/self.runtime[1:]
                path.rename(path.with_name('original-runtime'))
                path.mkdir(mode=0o755)
                path.chmod(0o755)
                (path/'coordinator.lock').write_bytes(b'')
                (path/'coordinator.lock').chmod(0o600)
            return result
        with patch.object(self.host,'verify_role',side_effect=replace_parent):
            with self.assertRaisesRegex(ValueError,'lock_.*drift'):
                self.execute()
        self.assertEqual(self.host.moves,0)

    def test_static_mutation_paths_do_not_use_relaxed_lock_custody(self):
        parent = self.root/'opt/offmenu-stokowski-current'
        parent.chmod(0o775)
        with self.assertRaisesRegex(ValueError,'host_parent_custody'):
            self.execute()
        self.assertEqual(self.host.moves,0)

    def test_stale_custody_or_wrong_binding_is_not_admission(self):
        self.custody = replace(self.custody, observed_at=time.time()-301)
        self.repin_custody()
        with self.assertRaisesRegex(ValueError,'lock_custody_binding'):
            self.execute()
        self.refresh_custody()
        self.custody = replace(self.custody, protected_binding_evidence_sha256=None)
        self.repin_custody()
        with self.assertRaises(ValueError):
            self.execute()

    def test_omitted_shared_root_lock_fails_before_any_lookup(self):
        self.custody = replace(self.custody, locks=(self.custody.locks[0],self.custody.locks[2]))
        self.repin_custody()
        with patch.object(upgrade.os,'open',side_effect=AssertionError('no incomplete lock set access')):
            with self.assertRaisesRegex(ValueError,'three_existing_locks_required'):
                self.execute()

    def test_custody_expiry_during_verification_holds_before_first_move(self):
        clock = [time.time()]
        self.custody = replace(self.custody, observed_at=clock[0]-250)
        self.repin_custody()
        verify = self.host.verify_role
        count = [0]
        def slow_verify(*args):
            result = verify(*args)
            count[0] += 1
            if count[0] == 12:
                clock[0] += 60
            return result
        with patch.object(upgrade.time,'time',side_effect=lambda:clock[0]), \
             patch.object(self.host,'verify_role',side_effect=slow_verify):
            with self.assertRaisesRegex(ValueError,'lock_custody_stale'):
                self.execute()
        self.assertEqual(self.host.moves,0)

    def test_production_lock_predicates_are_fixed_not_selected_by_test_uid(self):
        # Pure metadata qualification only: no production Host construction,
        # actual privileged lookup, chown or synthetic execution as UID984.
        from types import SimpleNamespace
        prod = SimpleNamespace(synthetic=False, uid=0)
        records = []
        for record in self.custody.locks:
            publisher = record.role == 'publisher-repository'
            node = replace(record.identity, uid=984 if publisher else 1000,
                           gid=976 if publisher else 1000)
            parents = []
            for parent in record.parents:
                delegated = publisher and parent.path == upgrade.STATE+'/integration'
                parents.append(replace(parent, identity=replace(parent.identity,
                    uid=984 if delegated else 0, gid=976 if delegated else 0,
                    mode=0o700 if delegated else 0o755)))
            records.append(replace(record,identity=node,parents=tuple(parents),
                                   permitted_writers=('uid:984',) if publisher else ('uid:1000',)))
        self.custody = replace(self.custody, locks=tuple(records))
        self.repin_custody()
        upgrade.qualify_lock_custody(self.custody,self.admission,json.loads(self.plan),
                                     self.quiet,prod,time.time())
        publisher = records[-1]
        self.custody = replace(self.custody,locks=tuple(records[:-1])+(
            replace(publisher,identity=replace(publisher.identity,uid=1000)),))
        self.repin_custody()
        with self.assertRaisesRegex(ValueError,'lock_owner'):
            upgrade.qualify_lock_custody(self.custody,self.admission,json.loads(self.plan),
                                         self.quiet,prod,time.time())

    def test_fixed_config_swap_never_reads_key_or_enumerates_existing_directory(self):
        before_dir = upgrade.identity(self.publisher_dir.stat())
        before_key = self.publisher_key.stat()
        real_open, real_builtin, real_listdir = os.open, open, os.listdir
        def no_key_open(path,*args,**kwargs):
            if not isinstance(path,int):
                self.assertNotIn(upgrade.PUBLISHER_KEY,os.fsdecode(path))
            return real_open(path,*args,**kwargs)
        def no_key_builtin(path,*args,**kwargs):
            if not isinstance(path,int):
                self.assertNotIn(upgrade.PUBLISHER_KEY,os.fsdecode(path))
            return real_builtin(path,*args,**kwargs)
        def no_publisher_enumeration(path):
            info = os.fstat(path) if isinstance(path,int) else Path(path).stat()
            self.assertNotEqual((info.st_dev,info.st_ino),(before_dir.dev,before_dir.ino))
            return real_listdir(path)
        with patch.object(upgrade.os,'open',side_effect=no_key_open), \
             patch('builtins.open',side_effect=no_key_builtin), \
             patch.object(upgrade.os,'listdir',side_effect=no_publisher_enumeration):
            self.assertTrue(self.execute()['installed_verified'])
            self.host.state=dict(ActiveState='active',SubState='running',MainPID='123')
            active=upgrade.verify_active(self.manifest,host=self.host,publisher_config_custody=self.pub_custody)
            self.assertTrue(active['active_observed'])
            self.assertTrue(active['publisher_custody_verified'])
        self.assertEqual(upgrade.identity(self.publisher_dir.stat()),before_dir)
        after_key=self.publisher_key.stat()
        self.assertEqual(upgrade.identity(before_key),upgrade.identity(after_key))
        self.assertEqual((before_key.st_size,before_key.st_mtime_ns,before_key.st_ctime_ns),
                         (after_key.st_size,after_key.st_mtime_ns,after_key.st_ctime_ns))
        # Test-only read after all implementation read/open guards have exited.
        self.assertEqual(self.publisher_key.read_bytes(),self.key_bytes)
        target,stage,backup=upgrade.locations('publisher_config',self.operation)
        self.assertTrue((self.root/target[1:]).is_file())
        self.assertTrue((self.root/backup[1:]).is_file())
        self.assertFalse((self.root/stage[1:]).exists())

    def test_interrupted_second_config_file_rename_preserves_key_directory_and_receipts(self):
        before_dir=upgrade.identity(self.publisher_dir.stat())
        before_key=self.publisher_key.stat()
        self.host.fail_move=10  # Four directory roles, then the two fixed-file moves.
        with self.assertRaises(OSError):
            self.execute()
        target,stage,backup=upgrade.locations('publisher_config',self.operation)
        self.assertFalse((self.root/target[1:]).exists())
        self.assertTrue((self.root/stage[1:]).is_file())
        self.assertTrue((self.root/backup[1:]).is_file())
        self.assertEqual(upgrade.identity(self.publisher_dir.stat()),before_dir)
        self.assertEqual(upgrade.identity(self.publisher_key.stat()),upgrade.identity(before_key))
        observed=upgrade.observe(self.manifest,host=self.host,publisher_config_custody=self.pub_custody)
        self.assertTrue(observed['publisher_custody_verified'])
        self.assertTrue(observed['rollback_verified'])
        self.assertFalse(observed['installed_verified'])
        self.assertEqual(observed['closures']['publisher_config']['staged'],'verified')
        for path,pin in self.manifest['legacy_receipts'].items():
            self.assertEqual(protected.sha((self.root/path[1:]).read_bytes()),pin)
        with self.assertRaisesRegex(ValueError,'prior_upgrade_no_replay'):
            self.execute()

    def test_missing_or_unknown_publisher_custody_is_not_inferred_from_key(self):
        with patch.object(upgrade.os,'open',side_effect=AssertionError('no unqualified protected access')):
            with self.assertRaisesRegex(ValueError,'publisher_config_custody_required'):
                self.execute(publisher_config_custody=None)
            bad=replace(self.pub_custody,key=None)
            from dataclasses import asdict
            admission=replace(self.admission,publisher_config_custody_sha256=upgrade.upgrade_digest(asdict(bad)))
            with self.assertRaisesRegex(ValueError,'publisher_metadata'):
                self.execute(publisher_config_custody=bad,admission=admission)

    def test_key_metadata_drift_before_intent_holds_without_read(self):
        self.publisher_key.chmod(0o400)
        with patch('builtins.open',side_effect=AssertionError('no key or config plaintext open')):
            with self.assertRaisesRegex(ValueError,'publisher_key_drift'):
                self.execute()
        self.assertEqual(self.host.moves,0)

    def test_key_drift_after_directory_moves_blocks_file_swap_and_active_acceptance(self):
        move=self.host.move
        def mutate_key_between_roles(*args):
            move(*args)
            if self.host.moves==8:
                self.publisher_key.chmod(0o400)
        with patch.object(self.host,'move',side_effect=mutate_key_between_roles):
            with self.assertRaisesRegex(ValueError,'publisher_key_drift'):
                self.execute()
        self.assertEqual(self.host.moves,8)
        self.assertTrue((self.publisher_dir/'config.json').is_file())
        observed=upgrade.observe(self.manifest,host=self.host,publisher_config_custody=self.pub_custody)
        self.assertFalse(observed['publisher_custody_verified'])
        self.assertFalse(observed['installed_verified'])
        self.assertFalse(observed['rollback_verified'])

    def test_publisher_directory_replacement_is_detected_before_first_move(self):
        verify=self.host.verify_role
        calls=[0]
        def replace_directory(*args):
            result=verify(*args)
            calls[0]+=1
            if calls[0]==12:
                self.publisher_dir.rename(self.publisher_dir.with_name('original-publisher-config'))
                self.publisher_dir.mkdir(mode=0o750)
                self.publisher_dir.chmod(0o750)
            return result
        with patch.object(self.host,'verify_role',side_effect=replace_directory):
            with self.assertRaisesRegex(ValueError,'publisher_directory_drift'):
                self.execute()
        self.assertEqual(self.host.moves,0)

    def test_key_payload_or_wrong_config_mode_cannot_enter_special_role(self):
        descriptor=self.manifest['new']['publisher_config']['files']['config.json']
        self.manifest['new']['publisher_config']['files'][upgrade.PUBLISHER_KEY]=descriptor
        self.admission=replace(self.admission,upgrade_sha256=upgrade.upgrade_digest(self.manifest))
        with self.assertRaisesRegex(ValueError,'publisher_config_file_only'):
            self.execute()
        del self.manifest['new']['publisher_config']['files'][upgrade.PUBLISHER_KEY]
        self.admission=replace(self.admission,upgrade_sha256=upgrade.upgrade_digest(self.manifest))
        _,stage,_=upgrade.locations('publisher_config',self.operation)
        (self.root/stage[1:]).chmod(0o640)
        with self.assertRaisesRegex(ValueError,'publisher_config_file_readback'):
            self.execute()
        self.assertEqual(self.host.moves,0)

    def test_publisher_move_api_refuses_directory_and_key_or_rollback_selectors(self):
        with self.host.publisher_config(self.pub_custody):
            with self.assertRaisesRegex(ValueError,'publisher_directory_not_swappable'):
                self.host.move(upgrade.TARGETS['publisher_config'],'/etc/other')
            with self.assertRaisesRegex(ValueError,'publisher_config_fixed_move'):
                self.host.move(upgrade.TARGETS['publisher_config']+'/'+upgrade.PUBLISHER_KEY,
                               upgrade.TARGETS['publisher_config']+'/config.json')
        self.assertEqual(self.publisher_key.read_bytes(),self.key_bytes)

    def test_missing_publisher_readback_context_never_accepts_installed_or_active(self):
        self.execute()
        observed=upgrade.observe(self.manifest,host=self.host)
        self.assertFalse(observed['publisher_custody_verified'])
        self.assertFalse(observed['installed_verified'])
        with self.assertRaisesRegex(ValueError,'active_closure_mismatch'):
            upgrade.verify_active(self.manifest,host=self.host)

    def test_later_readonly_observation_keeps_original_custody_expectations_not_new_admission(self):
        self.execute()
        self.host.state=dict(ActiveState='active',SubState='running',MainPID='123')
        later=self.pub_custody.observed_at+1000
        with patch.object(upgrade.time,'time',return_value=later):
            observed=upgrade.verify_active(self.manifest,host=self.host,publisher_config_custody=self.pub_custody)
        self.assertTrue(observed['publisher_custody_verified'])
        self.assertTrue(observed['active_observed'])
        self.assertEqual(observed['publisher_observed_at'],later)
        self.assertFalse(observed['replay_authorized'])

    def test_publisher_custody_stales_during_verification_before_mutation(self):
        from dataclasses import asdict
        clock=[time.time()]
        self.pub_custody=replace(self.pub_custody,observed_at=clock[0]-250)
        self.admission=replace(self.admission,
            publisher_config_custody_sha256=upgrade.upgrade_digest(asdict(self.pub_custody)))
        verify=self.host.verify_role
        calls=[0]
        def slow_verify(*args):
            result=verify(*args)
            calls[0]+=1
            if calls[0]==12:
                clock[0]+=60
            return result
        with patch.object(upgrade.time,'time',side_effect=lambda:clock[0]), \
             patch.object(self.host,'verify_role',side_effect=slow_verify):
            with self.assertRaisesRegex(ValueError,'publisher_custody_stale'):
                self.execute()
        self.assertEqual(self.host.moves,0)

    def test_production_publisher_metadata_requires_root_key_and_fixed_group_modes(self):
        from dataclasses import asdict
        from types import SimpleNamespace
        prod=SimpleNamespace(synthetic=False,uid=0)
        custody=replace(self.pub_custody,
            directory=replace(self.pub_custody.directory,uid=0,gid=976,mode=0o750),
            key=replace(self.pub_custody.key,uid=0,gid=976,mode=0o440))
        upgrade.qualify_publisher_custody(custody,upgrade.upgrade_digest(asdict(custody)),prod,time.time())
        for key in (replace(custody.key,uid=984),replace(custody.key,gid=1000),
                    replace(custody.key,mode=0o600),replace(custody.key,nlink=2)):
            bad=replace(custody,key=key)
            with self.subTest(key=key),self.assertRaisesRegex(ValueError,'publisher_key_metadata'):
                upgrade.qualify_publisher_custody(bad,upgrade.upgrade_digest(asdict(bad)),prod,time.time())

    def test_exact_independently_selected_public_ca_allowed_in_both_dependency_roles(self):
        self.add_selected_public_ca()
        real_open=os.open
        reads=[]
        def capture(path,*args,**kwargs):
            if not isinstance(path,int):
                name=os.fsdecode(path)
                self.assertNotIn(upgrade.PUBLISHER_KEY,name)
                if name=='cacert.pem':reads.append(name)
            return real_open(path,*args,**kwargs)
        with patch.object(upgrade.os,'open',side_effect=capture):
            result=self.execute()
        self.assertTrue(result['installed_verified'])
        self.assertTrue(result['public_ca_selection_verified'])
        self.assertGreaterEqual(len(reads),4)
        observed=upgrade.observe(self.manifest,host=self.host,publisher_config_custody=self.pub_custody,
                                 public_ca_pins=self.public_ca_pins)
        self.assertTrue(observed['installed_verified'])
        self.assertEqual(self.publisher_key.read_bytes(),self.key_bytes)

    def test_public_ca_requires_selected_blob_not_just_self_pinned_payload(self):
        self.add_selected_public_ca()
        with patch.object(upgrade.os,'open',side_effect=AssertionError('no unselected dependency read')):
            with self.assertRaisesRegex(ValueError,'selected_public_ca_pins_required'):
                self.execute(public_ca_pins=None)
        bad=replace(self.public_ca_pins[0],blob_sha256='0'*64)
        self.public_ca_pins=(bad,)+self.public_ca_pins[1:]
        self.repin_public_ca()
        with patch.object(upgrade.os,'open',side_effect=AssertionError('no wrong selected blob read')):
            with self.assertRaisesRegex(ValueError,'public_ca_selected_blob'):
                self.execute()

    def test_public_ca_record_cannot_select_other_role_path_or_missing_public_record(self):
        self.add_selected_public_ca()
        originals=self.public_ca_pins
        for bad in (replace(originals[0],role='owner_source'),
                    replace(originals[0],path='elsewhere.pem'),
                    replace(originals[0],path=upgrade.PUBLISHER_KEY),
                    replace(originals[0],closure_sha256='0'*64),
                    replace(originals[0],public_record_sha256=None)):
            self.public_ca_pins=(bad,)+originals[1:]
            self.repin_public_ca()
            with self.subTest(pin=bad),self.assertRaises(ValueError):
                self.execute()
        self.assertEqual(self.host.moves,0)

    def test_private_key_and_elsewhere_pem_stay_blocked_even_with_public_ca_authority(self):
        self.add_selected_public_ca()
        self.host._public_ca_pins=self.public_ca_pins
        _,stage,_=upgrade.locations('owner_venv',self.operation)
        base=self.root/stage[1:]
        for name in ('elsewhere.pem',upgrade.PUBLISHER_KEY):
            extra=base/name
            extra.write_bytes(b'SYNTHETIC denied payload');extra.chmod(0o444)
            value=closure(base)
            selected=next(pin for pin in self.public_ca_pins if pin.role=='owner_venv'
                and pin.closure_sha256==upgrade.upgrade_digest(self.manifest['new']['owner_venv']))
            self.host._public_ca_pins=(replace(selected,closure_sha256=upgrade.upgrade_digest(value)),)
            with self.subTest(name=name),self.assertRaisesRegex(ValueError,'secret_or_log_path'):
                self.host.verify_role('owner_venv',stage,value)
            extra.unlink()
        # Correct leaf under an unrelated source role is also not an exception.
        with self.assertRaisesRegex(ValueError,'secret_or_log_path'):
            self.host.verify_role('owner_source',stage,self.manifest['new']['owner_venv'])

    def test_public_ca_actual_blob_drift_or_missing_readback_pins_holds(self):
        self.add_selected_public_ca()
        _,stage,_=upgrade.locations('owner_venv',self.operation)
        file=self.root/stage[1:]/upgrade.PUBLIC_CA_PATHS['owner_venv']
        raw=file.read_bytes();file.chmod(0o644)
        file.write_bytes(b'x'*len(raw));file.chmod(0o444)
        with self.assertRaisesRegex(ValueError,'file_drift'):
            self.execute()
        file.chmod(0o644);file.write_bytes(raw);file.chmod(0o444)
        self.execute()
        observed=upgrade.observe(self.manifest,host=self.host,publisher_config_custody=self.pub_custody)
        self.assertFalse(observed['public_ca_selection_verified'])
        self.assertFalse(observed['installed_verified'])

    def test_public_ca_selection_cannot_omit_new_dependency_role(self):
        self.add_selected_public_ca()
        self.public_ca_pins=self.public_ca_pins[1:]
        self.repin_public_ca()
        with patch.object(upgrade.os,'open',side_effect=AssertionError('no incomplete selection reads')):
            with self.assertRaisesRegex(ValueError,'public_ca_complete_selection'):
                self.execute()

    def test_bau_old_directories_retained_opaque_without_child_reads_or_lists(self):
        old_ids=set();continuity=None
        relative='.delivery/native-ssh-publication/4d589c0f73405f3fa8324bc88ec41eb59425bfb5c67fdc544a3cf5a85d6c70d2.json'
        for role in upgrade.TARGETS:
            if role=='publisher_config':continue
            target,_,_=upgrade.locations(role,self.operation)
            root=self.root/target[1:]
            old_ids.add((root.stat().st_dev,root.stat().st_ino))
            (root/'legacy.log').write_bytes(b'OLD LOG UNREAD')
            (root/'unknown.pem').write_bytes(b'OLD PEM UNREAD')
            (root/'legacy-link').symlink_to('/not-a-selected-source')
            if role=='owner_source':
                (root/'.git/HEAD').chmod(0o644)
                (root/'.git/HEAD').write_bytes(b'ref: refs/heads/legacy-format\n')
                continuity=root/relative
                continuity.parent.mkdir(parents=True)
                continuity.write_bytes(b'OLD CONTINUITY METADATA UNREAD')
        opening,listing,reading=os.open,os.listdir,os.read
        def opaque_open(path,*args,**kwargs):
            fd=kwargs.get('dir_fd')
            if fd is not None:
                info=os.fstat(fd)
                self.assertNotIn((info.st_dev,info.st_ino),old_ids,'old child open forbidden')
            return opening(path,*args,**kwargs)
        def opaque_list(fd):
            info=os.fstat(fd)
            self.assertNotIn((info.st_dev,info.st_ino),old_ids,'old root enumeration forbidden')
            return listing(fd)
        def opaque_read(fd,*args):
            info=os.fstat(fd)
            self.assertNotIn((info.st_dev,info.st_ino),old_ids,'old root byte read forbidden')
            return reading(fd,*args)
        with patch.object(upgrade.os,'open',side_effect=opaque_open), \
             patch.object(upgrade.os,'listdir',side_effect=opaque_list), \
             patch.object(upgrade.os,'read',side_effect=opaque_read):
            result=self.execute()
        self.assertTrue(result['installed_verified']);self.assertTrue(result['rollback_verified'])
        self.assertEqual(result['old_custody_coverage'],'directory-root-identity-only; publisher-old-config-file-hash')
        for role in upgrade.TARGETS:
            if role=='publisher_config':continue
            _,_,backup=upgrade.locations(role,self.operation)
            root=self.root/backup[1:]
            self.host.verify_role(role,backup,self.manifest['old'][role])
            self.assertEqual(result['closures'][role]['rollback'],'retained-identity')
            self.assertTrue((root/'legacy-link').is_symlink())
        _,_,backup=upgrade.locations('owner_source',self.operation)
        self.assertEqual((self.root/backup[1:]/relative).read_bytes(),b'OLD CONTINUITY METADATA UNREAD')
        self.assertFalse((self.root/upgrade.TARGETS['owner_source'][1:]/relative).exists())

    def test_bau_old_root_identity_or_mode_drift_refuses_without_old_audit(self):
        target,_,_=upgrade.locations('owner_venv',self.operation)
        path=self.root/target[1:];path.chmod(0o555)
        with self.assertRaisesRegex(ValueError,'retained_directory_identity'):
            self.execute()
        path.chmod(0o755)
        original=path.with_name('original-venv-retained')
        path.rename(original);path.mkdir();path.chmod(0o755)
        with self.assertRaisesRegex(ValueError,'retained_directory_identity'):
            self.execute()
        path.rmdir();path.symlink_to(original)
        with self.assertRaises(OSError):self.execute()
        self.assertEqual(self.host.moves,0)

    def test_bau_backup_root_mismatch_is_unknown_and_never_replayed(self):
        move=self.host.move
        def replace_backup(*args):
            move(*args)
            if self.host.moves==10:
                _,_,backup=upgrade.locations('owner_venv',self.operation)
                path=self.root/backup[1:]
                path.rename(path.with_name('original-old-venv'))
                path.mkdir();path.chmod(0o755)
        with patch.object(self.host,'move',side_effect=replace_backup):
            with self.assertRaisesRegex(ValueError,'installed_readback_mismatch'):
                self.execute()
        observed=upgrade.observe(self.manifest,host=self.host,publisher_config_custody=self.pub_custody)
        self.assertTrue(observed['installed_verified'])
        self.assertFalse(observed['rollback_verified'])
        self.assertEqual(observed['closures']['owner_venv']['rollback'],'unknown-or-mismatch')
        with self.assertRaisesRegex(ValueError,'prior_upgrade_no_replay'):
            self.execute()

    def test_bau_retained_identity_does_not_assert_restored_legacy_body_coverage(self):
        self.execute()
        _,_,backup=upgrade.locations('owner_venv',self.operation)
        old=self.root/backup[1:]/'module.txt'
        old.chmod(0o644);old.write_bytes(b'external fixture edit to unaudited old body')
        observed=upgrade.observe(self.manifest,host=self.host,publisher_config_custody=self.pub_custody)
        self.assertTrue(observed['rollback_verified'])
        self.assertEqual(observed['closures']['owner_venv']['rollback'],'retained-identity')
        self.assertIn('identity-only',observed['old_custody_coverage'])
        self.assertFalse(observed['legacy_retired'])

    def test_bau_new_payload_remains_full_and_public_ca_needs_new_roles_only(self):
        self.add_selected_public_ca()
        self.assertEqual(len(self.public_ca_pins),2)
        self.assertEqual({pin.role for pin in self.public_ca_pins},{'owner_venv','publisher'})
        target,stage,_=upgrade.locations('owner_source',self.operation)
        file=self.root/stage[1:]/'source/fixture.py'
        file.chmod(0o644);file.write_bytes(b'new corrupt staged source');file.chmod(0o444)
        with self.assertRaises(ValueError):self.execute()
        self.assertEqual(self.host.moves,0)


class ContractImpactTests(unittest.TestCase):
    def setUp(self):
        self.request = impact_request(dict(path='/private/current.json', sha256='3'*64))

    def test_changed_contract_requires_exact_transformation_and_validator_readback(self):
        record = self.request['records'][0]
        record['required']['validation'] = dict(profile='delivery-javascript-focused', tap_tests=1)
        assessment = assess_contract_impact(self.request)
        row = assessment['rows'][0]
        self.assertEqual(row['classification'], 'needs-current-record-update')
        self.assertEqual(row['transformations'], [dict(field='validation', old={'version':1},
            value=record['required']['validation'])])
        receipt = alignment_receipt(self.request)
        with self.assertRaises(ValueError):
            require_contract_alignment(self.request, receipt, phase='admission', record_ids=[record['id']], observed={record['id']:'4'*64})
        receipt['resolutions'][record['id']] = dict(before_sha256='3'*64, after_sha256='4'*64,
            owner=record['owner'], values=record['required'],
            validator='CurrentWork.validation_binding', evidence_sha256='5'*64)
        accepted = require_contract_alignment(self.request, receipt,
            phase='admission', record_ids=[record['id']], observed={record['id']:'4'*64})
        self.assertEqual(accepted['records'], {record['id']:'4'*64})
        for field, value in (('before_sha256','0'*64), ('owner','foreign-owner'),
                             ('values',record['current']), ('after_sha256','0'*64)):
            bad = copy.deepcopy(receipt); bad['resolutions'][record['id']][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                require_contract_alignment(self.request, bad, phase='admission', record_ids=[record['id']], observed={record['id']:'4'*64})
        with self.assertRaisesRegex(ValueError, 'contract_alignment_phase'):
            require_contract_alignment(self.request, receipt, phase='publication', record_ids=[record['id']], observed={record['id']:'4'*64})

    def test_unknown_unit_does_not_block_other_selected_consumer_or_rewrite_history(self):
        unknown = copy.deepcopy(self.request['records'][0]); unknown.update(id='unknown-uif-155', issue='UIF-155')
        unknown['required']['source'] = None
        history = copy.deepcopy(unknown); history.update(id='old-uif-102', issue='UIF-102', kind='immutable-history')
        self.request['records'] += [unknown, history]
        rows = assess_contract_impact(self.request)['rows']
        self.assertEqual([row['classification'] for row in rows], ['unaffected','unknown','unaffected'])
        self.assertEqual(rows[2]['transformations'], [])
        receipt = alignment_receipt(self.request)
        require_contract_alignment(self.request, receipt, phase='admission', record_ids=['catalog-uif-142'], observed={'catalog-uif-142':'3'*64})
        with self.assertRaisesRegex(ValueError, 'contract_alignment_unknown'):
            require_contract_alignment(self.request, receipt, phase='admission', record_ids=['unknown-uif-155'], observed={'unknown-uif-155':'3'*64})
        with self.assertRaisesRegex(ValueError, 'current_consumer_required'):
            require_contract_alignment(self.request, receipt, phase='admission', record_ids=['old-uif-102'], observed={'old-uif-102':'3'*64})

    def test_stale_contract_assessment_and_unknown_consumed_pin_fail_closed(self):
        receipt = alignment_receipt(self.request)
        self.request['after_source'] = 'c'*40
        with self.assertRaisesRegex(ValueError, 'contract_alignment_binding'):
            require_contract_alignment(self.request, receipt, phase='admission', record_ids=['catalog-uif-142'], observed={'catalog-uif-142':'3'*64})
        self.request['records'][0]['consumes']['native-v1'] = '9'*64
        self.assertEqual(assess_contract_impact(self.request)['rows'][0]['classification'], 'unknown')


class ContractChangeDetectionTests(unittest.TestCase):
    """Synthetic canonical V1 facts/raw refs; no Root, Git or effect authority."""
    def setUp(self):
        import contract_impact
        self.impact = contract_impact
        self.observed, self.artifacts = {}, {}
        self.scope = dict(owner='root-owner', project_id='ce60c1ab-a732-4a71-8471-14c9dc393886', repository='example/offmenu')
        self.request = self.make_request('a', 'b')

    def ref(self, path, value):
        raw = json.dumps(value, sort_keys=True, separators=(',', ':')).encode()
        self.observed[path] = raw
        return dict(path=path, sha256=hashlib.sha256(raw).hexdigest())

    def value(self, ref):
        return json.loads(self.observed[ref['path']])

    def snapshot(self, epoch):
        source = dict(head=epoch*40, tree=epoch*40)
        files = {'tools/delivery/native-producer.py': hashlib.sha256(epoch.encode()).hexdigest(),
                 'tools/delivery/native-consumer.py': 'c'*64,
                 'tools/delivery/stable-producer.py': 'd'*64,
                 'tools/delivery/stable-consumer.py': 'e'*64,
                 'tools/delivery/unregistered.py': hashlib.sha256(('extra'+epoch).encode()).hexdigest()}
        contracts = {}
        for name in ('native', 'stable'):
            paths = ['tools/delivery/'+name+'-'+part+'.py' for part in ('producer', 'consumer')]
            axes = {axis: dict(version=1) for axis in AXES}
            if name == 'native':
                axes['outputs'] = dict(field='asset_plan', meaning='source-transition' if epoch != 'a' else 'role-assets')
            surface = dict(version=1, kind='contract-surface-v1', scope=self.scope, name=name,
                           producer=paths[:1], consumers={name:dict(owner='root-owner', source_paths=paths[1:])},
                           source_sha256={p:files[p] for p in paths}, axes=axes)
            surface_ref = self.ref('/facts/'+epoch+'/'+name+'.json', surface)
            contracts[name] = dict(source=source, reference=surface_ref)
        manifest = self.ref('/facts/'+epoch+'/manifest.json', dict(version=1, **source, files=files))
        config = self.ref('/facts/'+epoch+'/config.json', dict(version=1, owner='root-owner', source_head=source['head'],
                          source_sha256=files, project_route=dict(project_id=self.scope['project_id'],project_slug='synthetic-project'), unknown={'retain':True}))
        return self.ref('/facts/'+epoch+'/snapshot.json', dict(version=1, kind='contract-surface-snapshot-v1',
                        scope=self.scope, source=source, source_manifest=manifest, config=config, contracts=contracts))

    def make_request(self, before, after):
        a, b = self.snapshot(before), self.snapshot(after)
        records = []
        for name in ('native', 'stable'):
            values = {axis:dict(version=1) for axis in AXES}
            raw = json.dumps(values, sort_keys=True).encode(); path='/current/'+name+'.json'
            self.artifacts[name] = raw
            record = dict(id=name, issue='UIF-161', owner='root-owner', kind='current', phase='adoption',
                reference=dict(path=path, sha256=hashlib.sha256(raw).hexdigest()),
                consumes={name:self.value(a)['contracts'][name]['reference']['sha256']}, current=values,
                required=copy.deepcopy(values))
            projection = dict(version=1, kind='contract-current-record-projection-v1', scope=self.scope,
                source=dict(head=before*40,tree=before*40),consumer=name,
                source_paths=['tools/delivery/'+name+'-'+part+'.py' for part in ('producer','consumer')],record=record)
            records.append(dict(id=name, reference=self.ref('/facts/'+before+'-'+after+'/'+name+'-record.json',projection)))
        return dict(version=1, kind='contract-change-detection-v1', scope=self.scope,
            before_source=dict(head=before*40,tree=before*40),after_source=dict(head=after*40,tree=after*40),
            snapshots=dict(before=a,after=b),records=records)

    def detection(self):
        return self.impact.detect_contract_changes(self.request, observed=self.observed)

    def receipt(self):
        return dict(version=1, kind='consumed-contract-alignment-v1',
                    assessment_sha256=fingerprint(self.detection()['assessment']), resolutions={})

    def guard(self, receipt, ids, current=None):
        if current is None:
            current={n:hashlib.sha256(self.artifacts[n]).hexdigest() for n in ids}
        return self.impact.require_detected_contract_alignment(self.request, receipt, phase='adoption',
                    record_ids=ids, observed=self.observed, current=current)

    def mutate_projection(self, key, change):
        item=next(r for r in self.request['records'] if r['id']==key)
        value=self.value(item['reference']);change(value)
        item['reference']=self.ref(item['reference']['path'],value)

    def mutate_after_surface(self, name, change):
        snap=self.value(self.request['snapshots']['after']);desc=snap['contracts'][name]
        value=self.value(desc['reference']);change(value)
        desc['reference']=self.ref(desc['reference']['path'],value)
        manifest=self.value(snap['source_manifest'])
        snap['source_manifest']=self.ref(snap['source_manifest']['path'],manifest)
        config=self.value(snap['config']);config['source_sha256']=manifest['files']
        snap['config']=self.ref(snap['config']['path'],config)
        self.request['snapshots']['after']=self.ref(self.request['snapshots']['after']['path'],snap)

    def test_automatic_semantic_change_blocks_effect_until_exact_alignment(self):
        proof=self.detection();rows={r['id']:r for r in proof['assessment']['rows']}
        self.assertEqual(rows['native']['classification'],'needs-current-record-update')
        self.assertIn('outputs',rows['native']['changed_axes']);self.assertIn('source',rows['native']['changed_axes'])
        self.assertEqual(rows['native']['transformations'],[]) # Same field/shape, different meaning.
        effects=[];receipt=self.receipt()
        with self.assertRaises(ValueError):
            self.guard(receipt,['native']);effects.append('forbidden')
        self.assertEqual(effects,[])
        row=rows['native'];values=proof['alignment_request']['records'][0]['current']
        after=hashlib.sha256(b'actual aligned metadata').hexdigest()
        receipt['resolutions']['native']=dict(before_sha256=row['reference']['sha256'],after_sha256=after,
            owner='root-owner',values=values,validator='actual-consumer-validator',evidence_sha256='f'*64)
        self.guard(receipt,['native'],{'native':after});effects.append('allowed')
        self.assertEqual(effects,['allowed'])
        for field,value in (('owner','other'),('before_sha256','0'*64),('values',{}),('after_sha256','0'*64)):
            wrong=copy.deepcopy(receipt);wrong['resolutions']['native'][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):self.guard(wrong,['native'],{'native':after})

    def test_unchanged_selected_proceeds_despite_unknown_other_record_and_drift_refuses(self):
        self.mutate_projection('native',lambda p:p.update(scope=dict(self.scope,project_id='foreign')))
        rows={r['id']:r for r in self.detection()['assessment']['rows']}
        self.assertEqual(rows['native']['classification'],'unknown');self.assertEqual(rows['stable']['classification'],'unaffected')
        self.guard(self.receipt(),['stable'])
        with self.assertRaisesRegex(ValueError,'contract_alignment_unknown'):self.guard(self.receipt(),['native'])
        with self.assertRaisesRegex(ValueError,'contract_record_drift'):
            self.guard(self.receipt(),['stable'],{'stable':'0'*64})

    def test_invalid_unrelated_surface_axis_bounds_are_scoped_unknown(self):
        for value in ({'oversized_description':'x'*4097}, {'too_deep':[[[[[[[[[[[[[[[[[[[[[1]]]]]]]]]]]]]]]]]]]]]}):
            with self.subTest(value_kind=next(iter(value))):
                self.setUp()
                self.mutate_after_surface('native',lambda surface:surface['axes'].update(schema=value))
                proof=self.detection();rows={row['id']:row for row in proof['assessment']['rows']}
                self.assertEqual(rows['native']['classification'],'unknown')
                self.assertEqual(rows['stable']['classification'],'unaffected')
                with self.assertRaisesRegex(ValueError,'contract_alignment_unknown'):
                    self.guard(self.receipt(),['native'])
                self.guard(self.receipt(),['stable'])

    def test_missing_or_stale_surface_source_schema_and_consumed_pin_are_scoped_unknown(self):
        for fault in ('schema','axis','surface_epoch','missing','source','pin','owner','revision'):
            with self.subTest(fault=fault):
                self.setUp()
                if fault=='schema':self.mutate_after_surface('native',lambda v:v.update(version=2))
                elif fault=='axis':self.mutate_after_surface('native',lambda v:v['axes'].update(schema=None))
                elif fault=='surface_epoch':
                    ref=self.request['snapshots']['after'];snap=self.value(ref)
                    snap['contracts']['native']['source']=self.request['before_source']
                    self.request['snapshots']['after']=self.ref(ref['path'],snap)
                elif fault=='source':self.mutate_after_surface('native',lambda v:v['source_sha256'].update({'tools/delivery/native-producer.py':'0'*64}))
                elif fault=='missing':
                    ref=self.value(self.request['snapshots']['after'])['contracts']['native']['reference'];self.observed.pop(ref['path'])
                elif fault=='pin':self.mutate_projection('native',lambda p:p['record']['consumes'].update(native='0'*64))
                elif fault=='owner':self.mutate_projection('native',lambda p:p['record'].update(owner='foreign'))
                else:self.mutate_projection('native',lambda p:p.update(source=dict(head='f'*40,tree='f'*40)))
                rows={r['id']:r for r in self.detection()['assessment']['rows']}
                self.assertEqual(rows['native']['classification'],'unknown');self.guard(self.receipt(),['stable'])
                with self.assertRaises(ValueError):self.guard(self.receipt(),['native'])

    def test_unregistered_selected_dependency_change_is_unknown_only_for_that_consumer(self):
        self.mutate_projection('stable',lambda p:p['source_paths'].append('tools/delivery/unregistered.py'))
        rows={r['id']:r for r in self.detection()['assessment']['rows']}
        self.assertIn('unregistered-selected-source-change',rows['stable']['missing'])
        with self.assertRaisesRegex(ValueError,'contract_alignment_unknown'):self.guard(self.receipt(),['stable'])

    def test_two_epochs_schema_changes_proof_pins_history_and_inputs_are_immutable(self):
        original_request=copy.deepcopy(self.request);original_bytes=dict(self.observed)
        first=self.detection();self.assertEqual(self.request,original_request);self.assertEqual(self.observed,original_bytes)
        self.mutate_after_surface('native',lambda v:v['axes'].update(schema=dict(version=1,field_meaning='new')))
        self.assertIn('schema',self.detection()['assessment']['rows'][0]['changed_axes'])
        self.assertNotEqual(first['assessment']['detection_sha256'],self.detection()['assessment']['detection_sha256'])
        self.request=self.make_request('b','c');second=self.detection()
        self.assertEqual(second['before_source']['head'],'b'*40);self.assertEqual(second['after_source']['head'],'c'*40)
        self.assertEqual(second['assessment']['rows'][0]['classification'],'needs-current-record-update')
        self.mutate_projection('native',lambda p:p['record'].update(kind='immutable-history'))
        history=copy.deepcopy(self.observed)
        rows={r['id']:r for r in self.detection()['assessment']['rows']}
        self.assertTrue(rows['native']['immutable']);self.assertEqual(rows['native']['classification'],'unaffected')
        self.assertEqual(history,self.observed)
        with self.assertRaisesRegex(ValueError,'current_consumer_required'):self.guard(self.receipt(),['native'])

    def test_semantic_schema_change_alone_is_detected_without_source_code_change(self):
        before=self.value(self.request['snapshots']['before']);after=self.value(self.request['snapshots']['after'])
        old_files=self.value(before['source_manifest'])['files'];manifest=self.value(after['source_manifest'])
        desc=after['contracts']['native'];surface=self.value(desc['reference'])
        producer='tools/delivery/native-producer.py'
        manifest['files'][producer]=old_files[producer];surface['source_sha256'][producer]=old_files[producer]
        surface['axes']['schema']=dict(version=1,field_semantics='new meaning, same V1 field')
        desc['reference']=self.ref(desc['reference']['path'],surface)
        after['source_manifest']=self.ref(after['source_manifest']['path'],manifest)
        config=self.value(after['config']);config['source_sha256']=manifest['files']
        after['config']=self.ref(after['config']['path'],config)
        self.request['snapshots']['after']=self.ref(self.request['snapshots']['after']['path'],after)
        changed=self.detection()['changed_contracts']['native']
        self.assertEqual(changed['axes'],['outputs','schema'])
        with self.assertRaises(ValueError):self.guard(self.receipt(),['native'])
        self.guard(self.receipt(),['stable'])

    def test_history_remains_immutable_even_when_current_source_proof_missing(self):
        self.mutate_projection('native',lambda p:p['record'].update(kind='immutable-history'))
        originals=dict(self.observed);self.observed.pop(self.request['snapshots']['after']['path'])
        rows={r['id']:r for r in self.detection()['assessment']['rows']}
        self.assertTrue(rows['native']['immutable']);self.assertEqual(rows['native']['classification'],'unaffected')
        self.assertEqual(rows['stable']['classification'],'unknown')
        with self.assertRaisesRegex(ValueError,'current_consumer_required'):self.guard(self.receipt(),['native'])
        for key,raw in self.observed.items():self.assertEqual(raw,originals[key])

    def test_real_git_baseline_without_surface_file_uses_separate_fresh_metadata(self):
        import subprocess
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);repo=root/'git';repo.mkdir();metadata=root/'observations';metadata.mkdir()
            def git(*args):
                return subprocess.check_output(['/usr/bin/git','-C',str(repo),*args],stderr=subprocess.DEVNULL)
            git('init','-q');git('config','user.name','Fixture');git('config','user.email','fixture@example.invalid')
            git('config','commit.gpgsign','false')
            names=['tools/delivery/'+n+'-'+part+'.py' for n in ('native','stable') for part in ('producer','consumer')]
            for name in names:
                path=repo/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('# actual code\n')
            git('add','.');git('commit','-qm','Actual immutable baseline with NO surface declaration')
            before=dict(head=git('rev-parse','HEAD').decode().strip(),tree=git('rev-parse','HEAD^{tree}').decode().strip())
            (repo/names[0]).write_text('# actual changed producer\n');git('add','.');git('commit','-qm','Producer change')
            after=dict(head=git('rev-parse','HEAD').decode().strip(),tree=git('rev-parse','HEAD^{tree}').decode().strip())
            self.assertEqual(set(git('ls-tree','-r','--name-only',before['head']).decode().splitlines()),set(names))
            self.observed={}
            def actual_ref(path,value):
                physical=metadata/path.lstrip('/');physical.parent.mkdir(parents=True,exist_ok=True)
                raw=json.dumps(value,sort_keys=True,separators=(',',':')).encode();physical.write_bytes(raw)
                return dict(path=str(physical),sha256=hashlib.sha256(raw).hexdigest())
            self.ref=actual_ref
            def snapshot(label,epoch):
                pins={n:hashlib.sha256(git('show',epoch['head']+':'+n)).hexdigest() for n in names}
                contracts={}
                for name in ('native','stable'):
                    paths=[n for n in names if '/'+name+'-' in n]
                    axes={a:dict(version=1) for a in AXES}
                    if name=='native':axes['outputs']=dict(field='asset_plan',meaning=label)
                    surface=dict(version=1,kind='contract-surface-v1',scope=self.scope,name=name,
                        producer=paths[:1],consumers={name:dict(owner='root-owner',source_paths=paths[1:])},
                        source_sha256={n:pins[n] for n in paths},axes=axes)
                    contracts[name]=dict(source=epoch,reference=actual_ref('/'+label+'/'+name+'.json',surface))
                manifest=actual_ref('/'+label+'/manifest.json',dict(version=1,**epoch,files=pins))
                config=actual_ref('/'+label+'/config.json',dict(version=1,owner='root-owner',source_head=epoch['head'],
                        source_sha256=pins,project_route=dict(project_id=self.scope['project_id'],project_slug='synthetic-project')))
                ref=actual_ref('/'+label+'/snapshot.json',dict(version=1,kind='contract-surface-snapshot-v1',scope=self.scope,
                         source=epoch,source_manifest=manifest,config=config,contracts=contracts))
                return ref,contracts
            a,old=snapshot('before',before);b,new=snapshot('after',after);records=[];current={}
            for name in ('native','stable'):
                values={axis:dict(version=1) for axis in AXES}
                artifact=actual_ref('/current/'+name+'.json',values)
                record=dict(id=name,issue='UIF-161',owner='root-owner',kind='current',phase='adoption',reference=artifact,
                            consumes={name:old[name]['reference']['sha256']},current=values,required=copy.deepcopy(values))
                projection=dict(version=1,kind='contract-current-record-projection-v1',scope=self.scope,source=before,
                    consumer=name,source_paths=[n for n in names if '/'+name+'-' in n],record=record)
                records.append(dict(id=name,reference=actual_ref('/selected/'+name+'.json',projection)))
                current[name]=hashlib.sha256(Path(artifact['path']).read_bytes()).hexdigest()
            # Only Root custody qualification is explicitly mocked. Every code
            # pin is from actual Git objects and every observed byte is freshly
            # read from a real metadata file OUTSIDE that immutable repository.
            custody=Mock(name='Root_custody_only_synthetic_seam')
            for path in metadata.rglob('*.json'):
                custody(path);self.observed[str(path)]=path.read_bytes()
            self.assertGreater(custody.call_count,8)
            self.request=dict(version=1,kind='contract-change-detection-v1',scope=self.scope,before_source=before,
                              after_source=after,snapshots=dict(before=a,after=b),records=records)
            proof=self.detection();receipt=self.receipt();effects=[]
            self.assertEqual(proof['changed_contracts']['stable']['classification'],'unchanged')
            self.guard(receipt,['stable'],{'stable':current['stable']})
            with self.assertRaises(ValueError):
                self.guard(receipt,['native'],{'native':current['native']});effects.append('forbidden')
            self.assertEqual(effects,[])
            self.assertFalse((repo/'contracts').exists())
            self.assertEqual(git('rev-parse','HEAD').decode().strip(),after['head'])

    def route_config(self, mutate):
        for stage in ('before','after'):
            ref=self.request['snapshots'][stage];snap=self.value(ref);config=self.value(snap['config'])
            mutate(config)
            snap['config']=self.ref(snap['config']['path'],config)
            self.request['snapshots'][stage]=self.ref(ref['path'],snap)

    def test_actual_v1_list_routes_preserve_unaffected_selected_work(self):
        other='ffb6c7d9-4eff-46eb-a805-99f0cc2edfa0'
        def routes(config):
            config['project_routes']=[dict(project_id=self.scope['project_id'],project_slug='synthetic-project',normal_intake=None),
                                      dict(project_id=other,project_slug='platform-project',normal_intake=None)]
        self.route_config(routes)
        rows={r['id']:r for r in self.detection()['assessment']['rows']}
        self.assertEqual(rows['stable']['classification'],'unaffected')
        self.guard(self.receipt(),['stable'])
        with self.assertRaises(ValueError):self.guard(self.receipt(),['native'])

    def test_canonical_route_list_rejects_malformed_or_ambiguous_identity(self):
        for fault in ('map','empty','scalar','missing','duplicate_project','duplicate_slug','wrong_primary',
                      'wrong_slug','bad_uuid','bad_slug','bad_intake','foreign_scope'):
            with self.subTest(fault=fault):
                self.setUp()
                def broken(config):
                    primary=dict(project_id=self.scope['project_id'],project_slug='synthetic-project',normal_intake=None)
                    other=dict(project_id='ffb6c7d9-4eff-46eb-a805-99f0cc2edfa0',project_slug='platform-project',normal_intake=None)
                    routes=[primary,other]
                    if fault=='map':routes={self.scope['project_id']:primary}
                    elif fault=='empty':routes=[]
                    elif fault=='scalar':routes=['not-a-route']
                    elif fault=='missing':primary.pop('project_slug')
                    elif fault=='duplicate_project':other['project_id']=primary['project_id']
                    elif fault=='duplicate_slug':other['project_slug']=primary['project_slug']
                    elif fault=='wrong_primary':config['project_route']['project_id']='22222222-2222-4222-8222-222222222222'
                    elif fault=='wrong_slug':config['project_route']['project_slug']='different'
                    elif fault=='bad_uuid':other['project_id']='not-a-uuid'
                    elif fault=='bad_slug':other['project_slug']='bad slug'
                    elif fault=='bad_intake':other['normal_intake']=dict(path='/private/intake.json',sha256='invalid')
                    else:
                        config.pop('project_route');routes=[other]
                    config['project_routes']=routes
                self.route_config(broken)
                proof=self.detection();rows={r['id']:r for r in proof['assessment']['rows']}
                self.assertEqual(rows['stable']['classification'],'unknown')
                with self.assertRaisesRegex(ValueError,'contract_alignment_unknown'):
                    self.guard(self.receipt(),['stable'])

    def test_canonical_routes_accept_pinned_intake_ref_without_opening_its_body(self):
        private_ref=dict(path='/private/owner/intake.json',sha256='f'*64)
        self.route_config(lambda config:config.update(project_routes=[dict(
            project_id=self.scope['project_id'],project_slug='synthetic-project',normal_intake=private_ref)]))
        self.assertNotIn(private_ref['path'],self.observed)
        proof=self.detection();self.guard(self.receipt(),['stable'])
        self.assertNotIn(private_ref['path'],{r['path'] for r in proof['inputs']})
        # The existing protected CurrentWork reader owns intake-body authority;
        # this pure impact helper verifies closed ref shape only, never opens it.

    def test_actual_snapshot_ref_drift_project_and_unknown_versions_do_not_pass(self):
        receipt=self.receipt();self.observed[self.request['snapshots']['after']['path']]+=b' '
        with self.assertRaises(ValueError):self.guard(receipt,['native'])
        self.setUp();self.request['scope']['project_id']='foreign'
        with self.assertRaises(ValueError):self.guard(self.receipt(),['stable'])
        self.setUp();self.request['contracts']={'worker-selected-change':{}}
        with self.assertRaises(ValueError):self.detection()
        for version in (2,3,True):
            self.setUp();self.request['version']=version
            with self.subTest(version=version),self.assertRaises(ValueError):self.detection()


class ContractAlignmentUpgradeTests(unittest.TestCase):
    setUp = UpgradeTests.setUp
    execute = UpgradeTests.execute
    refresh_custody = UpgradeTests.refresh_custody
    repin_custody = UpgradeTests.repin_custody
    refresh_publisher_custody = UpgradeTests.refresh_publisher_custody
    repin_alignment = UpgradeTests.repin_alignment

    def use_selected_record(self):
        data = dict(selected=dict(value=1), unrelated_heartbeat=1)
        self.contract_metadata.write_bytes(protected.encoded(data))
        ref = self.alignment.request['records'][0]['reference']
        ref.update(sha256=fingerprint(data['selected']), pointer=['selected'],
            snapshot_sha256=protected.sha(self.contract_metadata.read_bytes()))
        self.alignment = upgrade.ContractAlignment(self.alignment.request, alignment_receipt(self.alignment.request))
        self.repin_alignment()

    def test_unrelated_polling_does_not_invalidate_consumed_record_alignment(self):
        self.use_selected_record()
        self.contract_metadata.write_bytes(protected.encoded(dict(selected=dict(value=1), unrelated_heartbeat=999)))
        self.assertTrue(self.execute()['installed_verified'])

    def test_selected_record_drift_still_holds_with_same_other_fields(self):
        self.use_selected_record()
        self.contract_metadata.write_bytes(protected.encoded(dict(selected=dict(value=2), unrelated_heartbeat=1)))
        with self.assertRaisesRegex(ValueError, 'contract_record_drift'):
            self.execute()
        self.assertEqual(self.host.moves, 0)

    def test_original_upgrade_observation_rechecks_alignment_without_replaying(self):
        self.use_selected_record()
        result = self.execute()
        self.assertTrue(result['contract_alignment_verified'])
        moves = self.host.moves
        self.contract_metadata.write_bytes(protected.encoded(dict(selected=dict(value=2))))
        observed = upgrade.observe(self.manifest, host=self.host, publisher_config_custody=self.pub_custody)
        self.assertFalse(observed['contract_alignment_verified'])
        self.assertFalse(observed['installed_verified'])
        self.assertEqual(self.host.moves, moves)
        with self.assertRaisesRegex(ValueError, 'evidence_pin|contract_record_drift'):
            self.execute()

    def test_legacy_upgrade_intent_keeps_original_observation_reader(self):
        self.execute()
        intent_path = self.root/(upgrade.STATE+'/native-upgrade-'+self.operation+'.intent.json')[1:]
        intent = json.loads(intent_path.read_bytes())
        for key in ('contract_alignment_sha256','contract_alignment','contract_alignment_material'):
            del intent[key]
        fence = self.root/(upgrade.STATE+'/native-upgrade-from-'+upgrade.upgrade_digest(self.manifest['old'])+'.intent.json')[1:]
        for path in (intent_path, fence):
            path.chmod(0o600); path.write_bytes(protected.encoded(intent))
        self.contract_metadata.write_bytes(b'changed later metadata')
        observed = upgrade.observe(self.manifest, host=self.host, publisher_config_custody=self.pub_custody)
        self.assertIsNone(observed['contract_alignment_verified'])
        self.assertTrue(observed['installed_verified'])
    def test_alignment_missing_or_unadmitted_rejects_before_metadata_or_host_access(self):
        with patch.object(upgrade.os, 'open', side_effect=AssertionError('no access before admission')):
            with self.assertRaisesRegex(ValueError, 'contract_alignment_required'):
                self.execute(contract_alignment=None)
            with self.assertRaisesRegex(ValueError, 'contract_alignment_admission'):
                self.execute(admission=replace(self.admission, contract_alignment_sha256='0'*64))
        self.assertEqual(self.host.moves, 0)

    def test_current_record_drift_rejects_before_upgrade_intent_or_moves(self):
        self.contract_metadata.write_bytes(b'changed current metadata')
        with self.assertRaisesRegex(ValueError, 'evidence_pin'):
            self.execute()
        self.assertEqual(self.host.moves, 0)
        self.assertFalse((self.root/(upgrade.STATE+'/native-upgrade-'+self.operation+'.intent.json')[1:]).exists())

    def test_current_record_drift_after_preflight_is_rechecked_at_mutation_boundary(self):
        original = self.host.verify_role
        def change_after_check(*args):
            result = original(*args)
            self.contract_metadata.write_bytes(b'concurrent metadata change')
            return result
        with patch.object(self.host, 'verify_role', side_effect=change_after_check):
            with self.assertRaisesRegex(ValueError, 'evidence_pin'):
                self.execute()
        self.assertEqual(self.host.moves, 0)


class HistoricalAlignmentObservationTests(unittest.TestCase):
    """Original V1 receipt reader only; never a new execution input or adapter."""
    setUp = UpgradeTests.setUp
    refresh_custody = UpgradeTests.refresh_custody
    repin_custody = UpgradeTests.repin_custody
    refresh_publisher_custody = UpgradeTests.refresh_publisher_custody
    repin_alignment = UpgradeTests.repin_alignment

    def historical_guard(self):
        return upgrade.contract_alignment_guard(self.alignment,
            self.admission.contract_alignment_sha256,json.loads(self.plan),self.host)

    def test_original_selected_pointer_reader_preserves_unrelated_updates(self):
        data=dict(selected=dict(value=1),unrelated_heartbeat=1)
        self.contract_metadata.write_bytes(protected.encoded(data))
        ref=self.alignment.request['records'][0]['reference']
        ref.update(sha256=fingerprint(data['selected']),pointer=['selected'],
                   snapshot_sha256=protected.sha(self.contract_metadata.read_bytes()))
        self.alignment=upgrade.ContractAlignment(self.alignment.request,alignment_receipt(self.alignment.request))
        self.repin_alignment()
        self.contract_metadata.write_bytes(protected.encoded(dict(selected=dict(value=1),unrelated_heartbeat=999)))
        self.historical_guard()
        self.contract_metadata.write_bytes(protected.encoded(dict(selected=dict(value=2))))
        with self.assertRaisesRegex(ValueError,'contract_record_drift'): self.historical_guard()
        self.assertEqual(self.host.moves,0)

    def test_original_raw_record_drift_and_admission_remain_held(self):
        self.historical_guard()
        self.contract_metadata.write_bytes(b'changed current metadata')
        with self.assertRaisesRegex(ValueError,'evidence_pin'): self.historical_guard()
        self.admission=replace(self.admission,contract_alignment_sha256='0'*64)
        with self.assertRaisesRegex(ValueError,'contract_alignment_admission'): self.historical_guard()
        self.assertEqual(self.host.moves,0)

    def test_original_receipt_observation_rechecks_without_effects(self):
        from dataclasses import asdict
        binding=self.historical_guard()
        intent=dict(kind='native-upgrade-intent-v1',upgrade=self.manifest,
            contract_alignment_sha256=self.admission.contract_alignment_sha256,
            contract_alignment=binding,contract_alignment_material=asdict(self.alignment))
        paths=[upgrade.STATE+'/native-upgrade-'+self.operation+'.intent.json',
               upgrade.STATE+'/native-upgrade-from-'+upgrade.upgrade_digest(self.manifest['old'])+'.intent.json']
        for name in paths:
            path=self.root/name[1:];path.write_bytes(protected.encoded(intent));path.chmod(0o600)
        observed=upgrade.observe(self.manifest,host=self.host)
        self.assertTrue(observed['contract_alignment_verified'])
        self.contract_metadata.write_bytes(b'changed later metadata')
        observed=upgrade.observe(self.manifest,host=self.host)
        self.assertFalse(observed['contract_alignment_verified'])
        self.assertEqual(self.host.moves,0)

    def test_older_receipt_without_alignment_stays_original(self):
        intent=dict(kind='native-upgrade-intent-v1',upgrade=self.manifest)
        paths=[upgrade.STATE+'/native-upgrade-'+self.operation+'.intent.json',
               upgrade.STATE+'/native-upgrade-from-'+upgrade.upgrade_digest(self.manifest['old'])+'.intent.json']
        for name in paths:
            path=self.root/name[1:];path.write_bytes(protected.encoded(intent));path.chmod(0o600)
        observed=upgrade.observe(self.manifest,host=self.host)
        self.assertIsNone(observed['contract_alignment_verified'])
        self.assertEqual(self.host.moves,0)



class ProcessBindingTests(unittest.TestCase):
    def test_real_process_reader_requires_exact_entrypoint_and_runtime_arguments(self):
        interpreter = upgrade.TARGETS['owner_venv'] + '/bin/python'
        script = upgrade.TARGETS['owner_source'] + '/tools/delivery/stokowski_adapter.py'
        runtime = '/private/legacy-runtime'
        correct = [interpreter, script, '--current', '--runtime', runtime]
        variants = [
            (correct, True),
            ([interpreter, '/tmp/unrelated.py', '--data', script, '--current'], False),
            ([interpreter, '-c', 'pass', script, '--current', '--runtime', runtime], False),
            ([interpreter, '-m', 'unrelated', script, '--current', '--runtime', runtime], False),
            ([interpreter, script, '--runtime', runtime, '--current'], False),
            (correct + ['--dry-run'], False),
            ([interpreter, '-I'] + correct[1:], False),
            (correct[:-1] + ['/other/runtime'], False),
        ]
        for argv, expected in variants:
            raw = b'\0'.join(os.fsencode(arg) for arg in argv) + b'\0'
            with self.subTest(argv=argv), \
                 patch.object(upgrade.os, 'readlink', return_value=interpreter), \
                 patch('builtins.open', mock_open(read_data=raw)):
                self.assertEqual(upgrade.Host.process_bound(object(), 123, runtime), expected)
        for raw, executable in ((b'\0'.join(os.fsencode(arg) for arg in correct), interpreter),
                                (b'\0'.join(os.fsencode(arg) for arg in correct) + b'\0', '/wrong/python')):
            with patch.object(upgrade.os, 'readlink', return_value=executable), \
                 patch('builtins.open', mock_open(read_data=raw)):
                self.assertFalse(upgrade.Host.process_bound(object(), 123, runtime))
