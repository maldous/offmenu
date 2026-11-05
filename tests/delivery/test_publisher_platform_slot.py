"""Existing-slot replacement in a disposable tree; no actual Root/984 effects."""
import copy
import fcntl
import os
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest
from unittest.mock import patch

from test_protected_publisher_install import SyntheticHost, p
from test_native_publisher_invocation import platform_fixture


class SlotTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='platform-slot-')
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.host=SyntheticHost(self.root);self.host.ids=(0,0)
        self.config=platform_fixture();self.config.update(appId=5554359,installationId=177187048)
        self.target=dict(head=self.config['sourceHead'],tree='7'*40)
        self.old=b'\xffopaque old publisher metadata: never JSON parsed\n'
        self.put('/etc/offmenu-publisher/config.json',self.old,0o440,976)
        self.local('/etc/offmenu-publisher').chmod(0o750)
        self.host.owners[self.local('/etc/offmenu-publisher').stat().st_ino]=(0,976)
        self.before=self.ref('before.bin',self.old)
        self.config_ref=self.ref('platform.json',p._wire(self.config))
        proposal=dict(version=1,kind='native-adoption-target-proposal-v1',target=self.target,
            operation_id='a'*64,current_facts={'path':'/synthetic/facts','sha256':'b'*64},publisher_patch=self.config_ref)
        package=dict(version=1,kind='native-adoption-source-package-v1',source=self.target,
            files=self.config['codePins'],locations=dict(artifact_root='/synthetic',installed_runtime_root='/runtime/current'))
        operation=dict(version=1,kind='native-adoption-operation-v1',operation_id='a'*64,
            target=self.target,current_facts=proposal['current_facts'],
            source_package=self.ref('package.json',p._wire(package)),target_proposal=self.ref('proposal.json',p._wire(proposal)))
        self.operation_ref=self.ref('operation.json',p._wire(operation))
        sample_phase=dict(version=1,kind='native-adoption-phase-v1',operation=self.operation_ref,phase='prepared',proofs={})
        self.sample_phase_ref=self.ref('prepared-phase.json',p._wire(sample_phase))
        policy=self.config['native_policy']
        provenance=dict(source_ref=self.config_ref,phase='prepared',source_role='target',mode='candidate-approved-public-spec')
        self.sample=dict(version=1,kind='native-adoption-publisher-sample-v1',operation=self.operation_ref,
            phase=self.sample_phase_ref,stage='prepared',actor=dict(uid=984,gid=976),source=self.target,
            publisher_configuration_sha256=self.config_ref['sha256'],
            dependency_pins={'bin/python':self.config['pythonSha256'],'pyvenv.cfg':'3'*64},
            publisher_project_ids=policy['project_ids'],owner_python_sha256=policy['owner_python_sha256'],
            publisher_policy_provenance=provenance)
        self.observation=dict(version=1,kind='native-adoption-publisher-observation-v1',operation=self.operation_ref,
            phase=self.sample_phase_ref,stage='prepared',actor=dict(uid=0),source=self.target,
            publisher_project_ids=policy['project_ids'],owner_python_sha256=policy['owner_python_sha256'],
            publisher_policy_provenance=provenance)
        self.lock_fds=[]
        for path in ('/runtime/coordinator.lock','/runtime/current/coordinator.lock',p.STATE+'/integration/repository-owner.lock'):
            self.put(path,b'',0o600)
            fd=os.open(self.local(path),os.O_RDWR);self.lock_fds.append(fd);self.addCleanup(os.close,fd)
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        self.request=dict(operation_ref=self.operation_ref,expected_before_sha256=p._hash(self.old),
            before_evidence_ref=self.before,lock_fds=self.lock_fds)
        self.phase()

    def local(self,path):
        return self.root/path.lstrip('/')

    def put(self,path,raw,mode=0o444,gid=0):
        dest=self.local(path);dest.parent.mkdir(parents=True,exist_ok=True)
        for directory in (dest.parent,*dest.parent.parents):
            if directory==self.root:break
            if directory!=self.local(p.CONFIG_DIR):directory.chmod(0o755)
        if dest.exists():dest.chmod(0o600)
        dest.write_bytes(raw);dest.chmod(mode);self.host.owners[dest.stat().st_ino]=(0,gid)

    def ref(self,name,raw):
        path='/synthetic/'+name;self.put(path,raw)
        return dict(path=path,sha256=p._hash(raw))

    def phase(self):
        raw=p._wire(self.sample)+b'\n'
        self.observation['sample']=self.ref('sample.json',raw)
        self.observation['transport']=dict(root_actor_uid=0,process_pid=123,exit_code=0,evidence_sha256=p._hash(raw),
            submitted_payload_sha256=p._hash(p._wire(dict(operation_ref=self.operation_ref,phase_ref=self.sample_phase_ref))+b'\n'))
        stage=dict(version=1,kind='native-adoption-stage-proof-v1',operation=self.operation_ref,stage='prepared',
            source=self.target,evidence=self.ref('observation.json',p._wire(self.observation)))
        phase=dict(version=1,kind='native-adoption-phase-v1',operation=self.operation_ref,phase='apply',
            proofs={'prepared_stage':self.ref('stage.json',p._wire(stage))})
        self.request['phase_ref']=self.ref('apply.json',p._wire(phase))

    def replace(self,request=None):
        with (patch.object(p,'prepare',side_effect=AssertionError('historical prepare')),
              patch.object(p,'install',side_effect=AssertionError('historical install'))):
            return p.replace_platform_slot(self.request if request is None else request,_host=self.host)

    def test_replaces_only_existing_slot_and_reconciles_target_readonly(self):
        before={str(v.relative_to(self.root)):v.read_bytes() for v in self.root.rglob('*') if v.is_file()}
        self.assertEqual(self.replace()['status'],'platform-slot-replaced')
        self.assertEqual(self.local(p.CONFIG_DIR+'/config.json').read_bytes(),p._wire(self.config))
        after={str(v.relative_to(self.root)):v.read_bytes() for v in self.root.rglob('*') if v.is_file()}
        expected=dict(before);expected['etc/offmenu-publisher/config.json']=p._wire(self.config)
        self.assertEqual(after,expected)
        inode=self.local(p.CONFIG_DIR+'/config.json').stat().st_ino
        self.assertFalse(self.replace()['effects'])
        self.assertEqual(self.local(p.CONFIG_DIR+'/config.json').stat().st_ino,inode)

    def test_wrong_before_missing_slot_and_foreign_lock_hold(self):
        for change in ({'expected_before_sha256':'0'*64},{'lock_fds':self.lock_fds[:2]},
                       {'unexpected':'permission'}):
            with self.subTest(change=change),self.assertRaises((p.InstallError,FileNotFoundError)):
                self.replace(dict(self.request,**change))
        self.put('/runtime/foreign.lock',b'',0o600)
        foreign=os.open(self.local('/runtime/foreign.lock'),os.O_RDWR);self.addCleanup(os.close,foreign)
        with self.assertRaises(p.InstallError):self.replace(dict(self.request,lock_fds=[foreign,*self.lock_fds[1:]]))
        self.local(p.CONFIG_DIR+'/config.json').unlink()
        with self.assertRaises(FileNotFoundError):self.replace()

    def test_wrong_slot_custody_and_unprivileged_fixed_cli_hold(self):
        current=self.local(p.CONFIG_DIR+'/config.json');current.chmod(0o640)
        with self.assertRaises(p.InstallError):self.replace()
        # Actual unprivileged process refuses before any referenced/fixed FS read.
        self.assertNotEqual(os.getuid(),0)
        child=subprocess.run([sys.executable,'-I','-S','-B',p.__file__,'--replace-platform-slot'],
            input=p._wire(self.request)+b'\n',stdout=subprocess.PIPE,stderr=subprocess.PIPE,
            cwd=self.root,timeout=10,check=False)
        self.assertEqual(child.returncode,1);self.assertEqual(child.stdout,b'')
        self.assertEqual(child.stderr,b'publisher-slot-held\n')

    def test_supplied_private_references_refuse_before_any_filesystem_probe(self):
        paths=[p.CONFIG_DIR+'/config.json',p.CONFIG_DIR+'/github-app-private-key.pem',
               p.TARGET+'/closure.json',p.STATE+'/integration/active-owner.json']
        aliases=[]
        for path in paths:
            aliases.extend([path,'/'+path,'//'+path,path.replace('/','//'),path+'/',
                path.replace('/config.json','/./config.json') if path.endswith('/config.json') else path+'/../alias',
                '/approved/../'+path.lstrip('/'),path.replace('/','\\',1),path+'\n'])
        for path in aliases:
            with self.subTest(path=path),patch.object(self.host,'directory',side_effect=AssertionError('private probe')):
                with self.assertRaises(p.InstallError):p._slot_ref(self.host,dict(path=path,sha256='0'*64))
        self.assertEqual(p._slot_ref(self.host,self.before),self.old)

    def test_wrong_actor_policy_transport_or_source_never_writes(self):
        original=copy.deepcopy(self.sample)
        for key,value in (('actor',dict(uid=1000,gid=976)),('publisher_project_ids',['foreign']),
                          ('publisher_configuration_sha256','0'*64),('source',dict(head='1'*40,tree='2'*40))):
            self.sample=copy.deepcopy(original);self.sample[key]=value;self.phase()
            with self.subTest(key=key),self.assertRaises(p.InstallError):self.replace()
            self.assertEqual(self.local(p.CONFIG_DIR+'/config.json').read_bytes(),self.old)

    def test_partial_replace_preserves_unknown_temp_and_refuses_retry(self):
        with patch.object(p.os,'replace',side_effect=OSError('synthetic lost replace')):
            with self.assertRaises(OSError):self.replace()
        with self.assertRaises(FileExistsError):self.replace()
        self.assertEqual(self.local(p.CONFIG_DIR+'/config.json').read_bytes(),self.old)


if __name__=='__main__':unittest.main()
