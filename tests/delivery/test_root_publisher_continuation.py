"""Root metadata custody seams and real original-receipt behavior; synthetic only."""
import copy
import os
import sys
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch,Mock
from uuid import uuid4

from test_native_publisher_invocation import module,fixture,platform_fixture,SyntheticHost,terminal


class RootContinuationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='root-continuation-')
        self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.config,self.envelope=fixture();self.identity=self.envelope['request'];self.closure='2'*64
        self.path=self.root/'etc/offmenu-publisher/continuations'/self.identity['operation_id']/(self.closure+'.json')
        self.path.parent.mkdir(parents=True)
        for path in (self.path.parent,*self.path.parent.parents):
            path.chmod(0o750)
            if path==self.root:break
        self.grant=dict(version=1,operation_id=self.identity['operation_id'],unit_sha256=self.identity['unit_sha256'],
            packet_sha256=self.identity['packet_sha256'],claim_sha256=module.fingerprint(dict(
                binding_sha256=self.identity['operation_id'],directory=str(module.CLAIM/('transaction-'+self.identity['operation_id'])),
                owner=self.identity['owner'])),previous_selection_sha256='3'*64,
            previous_capability=dict(version=1,closure_sha256='1'*64,host_confirmation_sha256='4'*64),
            previous_record_sha256='5'*64,receipts=[dict(invocation_id=self.envelope['invocation_id'],
                closure_sha256='1'*64,receipt_sha256='6'*64)])
        self.fake_uid=0;self.fake_gid=976;self.acl=False

    def put(self):
        if self.path.exists():self.path.chmod(0o600)
        self.path.write_bytes(module.wire(self.grant)+b'\n');self.path.chmod(0o440)

    def read(self,identity=None,closure=None,*,reader=None):
        opened=os.open;fstat=os.fstat
        def open_(path,flags,*args,**kwargs):
            return opened(self.root if path=='/' else path,flags,*args,**kwargs)
        def stat_(fd):
            s=fstat(fd)
            values={key:getattr(s,key) for key in ('st_dev','st_ino','st_mode','st_nlink',
                'st_size','st_mtime_ns','st_ctime_ns')}
            return SimpleNamespace(**values,st_uid=self.fake_uid,st_gid=self.fake_gid)
        with (patch.object(module.os,'open',side_effect=open_),patch.object(module.os,'fstat',side_effect=stat_),
              patch.object(module.os,'listxattr',return_value=['system.posix_acl_access'] if self.acl else [])):
            return (module.root_continuation if reader is None else reader)(
                self.identity if identity is None else identity,self.closure if closure is None else closure)

    def test_missing_means_no_grant_and_valid_body_is_actual_canonical_root_metadata(self):
        self.assertIsNone(self.read());self.put();self.assertEqual(self.read(),self.grant)
        self.assertIsNone(self.read(closure='7'*64))
        self.assertIsNone(self.read(identity=dict(self.identity,operation_id='8'*64)))
        self.assertEqual(self.path.read_bytes(),module.wire(self.grant)+b'\n')

    def test_fake_root_file_gid_permissions_acl_and_symlink_refuse(self):
        self.put()
        for uid,gid,mode,acl in [(1000,976,0o440,False),(0,1000,0o440,False),
                                 (0,976,0o640,False),(0,976,0o440,True)]:
            self.fake_uid=uid;self.fake_gid=gid;self.acl=acl;self.path.chmod(mode)
            with self.subTest(uid=uid,gid=gid,mode=mode,acl=acl),self.assertRaises(module.InvocationHold):self.read()
        self.fake_uid=0;self.fake_gid=976;self.acl=False
        target=self.path.with_name('other.json');self.path.rename(target);self.path.symlink_to(target.name)
        with self.assertRaises(module.InvocationHold):self.read()

    def test_cross_operation_packet_current_epoch_and_noncanonical_body_refuse(self):
        for key,value in [('operation_id','7'*64),('packet_sha256','8'*64),('unit_sha256','9'*64)]:
            original=copy.deepcopy(self.grant);self.grant[key]=value;self.put()
            with self.subTest(key=key),self.assertRaises(module.InvocationHold):self.read()
            self.grant=original
        self.grant['previous_capability']['closure_sha256']=self.closure;self.put()
        with self.assertRaisesRegex(module.InvocationHold,'new_closure'):self.read()
        self.grant['previous_capability']['closure_sha256']='1'*64;self.put()
        self.path.chmod(0o600);self.path.write_bytes(module.wire(self.grant));self.path.chmod(0o440)
        with self.assertRaisesRegex(module.InvocationHold,'canonical_bytes'):self.read()

    def transition(self,unknown):
        claims=self.root/'claims';claims.mkdir();host=SyntheticHost(claims);host.prepare()
        with patch.object(module,'_supervise',side_effect=RuntimeError('synthetic crash') if unknown else None,
                          return_value=terminal(self.identity)):
            if unknown:
                with self.assertRaises(RuntimeError):module._invoke(module.wire(self.envelope),host)
            else:module._invoke(module.wire(self.envelope),host)
        path=next(host.directory.glob('native-invocation-*.json'));old=path.read_bytes()
        self.grant['receipts'][0]['receipt_sha256']=module.sha(module.wire(module.decode(old)))
        self.put();admit=host.admit
        def next_epoch(inner):
            directory,phase,_=admit(inner);host.continuation=self.read(inner,self.closure)
            return directory,phase,self.closure
        host.admit=next_epoch
        request=dict(self.envelope,invocation_id=str(uuid4()))
        if unknown:
            with patch.object(module,'_supervise',side_effect=AssertionError('unknown must not spawn')):
                with self.assertRaisesRegex(module.InvocationHold,'prior_invocation_unresolved'):
                    module._invoke(module.wire(request),host)
            self.assertEqual(len(list(host.directory.glob('native-invocation-*.json'))),1)
        else:
            with patch.object(module,'_supervise',return_value=terminal(self.identity)):
                result=module._invoke(module.wire(request),host)
            self.assertEqual(result['receipt']['body']['intent']['closure_sha256'],self.closure)
            self.assertEqual(result['invocation_id'],request['invocation_id'])
        self.assertEqual(path.read_bytes(),old)

    def test_independent_root_grant_preserves_original_terminal_and_capability(self):self.transition(False)
    def test_independent_root_grant_cannot_clear_original_unknown_or_create_new_attempt(self):self.transition(True)

    def test_host_requires_same_body_from_fixed_currentwork_channel_before_admission(self):
        inner=self.identity;base=platform_fixture()
        expected_dir=module.CLAIM/('transaction-'+inner['operation_id'])
        claim=dict(binding_sha256=inner['operation_id'],directory=str(expected_dir),owner=inner['owner'])
        def read(path,*args):
            if path.name=='binding.json':return module.wire(self.config['binding'])
            if path.name=='active-owner.json':return module.wire(claim)
            return b'{}'
        mismatch=dict(self.grant,previous_selection_sha256='0'*64)
        for actual in (None,mismatch,self.grant):
            host=module._Host()
            with (patch.object(host,'_sealed',return_value=(base,self.closure)),
                  patch.object(module,'selected_config',return_value=self.config),
                  patch.object(module,'_directory'),patch.object(module.Path,'exists',return_value=True),
                  patch.object(module,'_read',side_effect=read),
                  patch.object(module,'root_continuation',return_value=self.grant),
                  patch.object(host,'_owner_qualification',return_value=actual) as qualify,
                  patch.object(module.importlib,'import_module',return_value=SimpleNamespace()),
                  patch.object(sys,'path',list(sys.path))):
                if actual==self.grant:
                    self.assertEqual(host.admit(inner),(expected_dir,'integration',self.closure))
                    self.assertEqual(host.continuation,self.grant)
                else:
                    with self.assertRaisesRegex(module.InvocationHold,'current_body_mismatch'):host.admit(inner)
                    self.assertIsNone(host.continuation)
                self.assertEqual(qualify.call_args.args,(base,dict(inner,mode='observe')))
        host=module._Host()
        with (patch.object(host,'_sealed',return_value=(base,self.closure)),
              patch.object(module,'selected_config',return_value=self.config),patch.object(module,'_directory'),
              patch.object(module.Path,'exists',return_value=True),patch.object(module,'_read',side_effect=read),
              patch.object(module,'root_continuation',return_value=None),
              patch.object(host,'_owner_qualification',side_effect=AssertionError('fresh path has no continuation child')),
              patch.object(module.importlib,'import_module',return_value=SimpleNamespace()),patch.object(sys,'path',list(sys.path))):
            host.admit(inner);self.assertIsNone(host.continuation)

    def test_fixed_readonly_currentwork_dispatch_checks_owner_source_and_no_prepare(self):
        base=platform_fixture();policy=base['native_policy'];guard=Mock()
        current=SimpleNamespace(runtime=Path(policy['controller_runtime']),owner_custody=True,read_only=True,
            config=dict(source_head=policy['source_head'],source_sha256=policy['source_sha256']),guard=guard)
        qualify=Mock(return_value=self.grant);seam=SimpleNamespace(qualify_current_continuation=qualify)
        inner=dict(self.identity,mode='observe')
        with (patch.dict(sys.modules,{'native_harness_runtime':seam}),
              patch.object(module,'qualify_native_publication',side_effect=AssertionError('no preparation')),
              patch.object(module,'_write',side_effect=AssertionError('no writes'))):
            self.assertEqual(module.qualify_native_continuation(base,inner,current),self.grant)
            guard.assert_called_once();qualify.assert_called_once_with(current,inner)
            current.read_only=False
            with self.assertRaises(module.InvocationHold):module.qualify_native_continuation(base,inner,current)
            with self.assertRaises(module.InvocationHold):module.continuation_request(dict(inner,mode='prepare'))


if __name__=='__main__':unittest.main()
