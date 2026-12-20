"""Dynamic observer: two successive epochs with explicit custody/actor seams."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools/delivery'))
import native_adoption_assets as a
import native_adoption_publisher_observer as o
from test_native_adoption_assets import fixture

class ObserverTests(unittest.TestCase):
    def test_canonical_actor_records_prequalify_both_refs_and_never_translate(self):
        operation={'version':1,'kind':'native-adoption-operation-v1'}
        phase={'version':1,'kind':'native-adoption-phase-v1'}
        opref={'path':'/sealed/operation.json','sha256':'a'*64}
        phref={'path':'/sealed/phase.json','sha256':'b'*64}
        for slot in (0,1):
            for path in ('/etc/offmenu-publisher/config.json','/etc/../etc/offmenu-publisher/config.json'):
                refs=copy.deepcopy([opref,phref]);refs[slot]['path']=path
                with self.subTest(slot=slot,path=path),patch.object(o,'load_root') as load:
                    with self.assertRaises(o.Refused):o.load_actor_records(*refs)
                    load.assert_not_called()
        with patch.object(o,'load_root',side_effect=[operation,phase]):
            self.assertEqual(o.load_actor_records(opref,phref),(operation,phase))
        for which in ('operation','phase'):
            oldop=copy.deepcopy(operation);oldphase=copy.deepcopy(phase)
            (oldop if which=='operation' else oldphase)['kind']='historical-unaccepted-kind'
            with self.subTest(which=which),patch.object(o,'load_root',side_effect=[oldop,oldphase]):
                with self.assertRaises(o.Refused):o.load_actor_records(opref,phref)

    @staticmethod
    def public(base):
        p=base['native_policy']
        return {'schema':'offmenu-native-publication-capabilities/1','owner':p['owner'],
            'controller_runtime':p['controller_runtime'],'source':{'head':p['source_head'],'sha256':p['source_sha256']},
            'profiles':p['profiles'],'web_intake':p['web_intake']}

    def test_two_consecutive_upgrades_and_installed_noop_same_code(self):
        code_before={m.__name__:hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest() for m in (a,o)}
        snapshots=[]
        for args in [(),('b'*40,'c'*40,'2'*64,'3'*64)]:
            operation,data,base,closure=fixture(*args)
            base['credential']='PRIVATE_SENTINEL';base['binding']={'secret':'NEVER_TRANSPORT'}
            snapshots.append((operation,data))
            opref={'path':'/sealed/operation.json','sha256':a.sha(a.wire(operation))}
            request={'asset_plan':opref,'candidate_source':'/sealed/candidate','head':operation['target']['head'],
                     'tree':operation['target']['tree'],'stage':'baseline'}
            installed_module=SimpleNamespace(native_publication_capabilities=self.public)
            new_module=SimpleNamespace(native_publication_capabilities=self.public)
            observed=[base,closure]
            controller=[data['old_config']]
            with patch.object(o,'actor'),patch.object(o.os,'getuid',return_value=984),\
                 patch.object(o,'load_operation',return_value=(operation,data)),\
                 patch.object(o,'load_assets',return_value=a.__dict__),\
                 patch.object(o,'current_config',side_effect=lambda pin:copy.deepcopy(controller[0])),\
                 patch.object(o,'installed',side_effect=lambda:(installed_module,copy.deepcopy(observed[0]),copy.deepcopy(observed[1]),'5'*64,'6'*64)),\
                 patch.object(o,'candidate',return_value=new_module) as candidate:
                baseline=o.capture(request);self.assertEqual(baseline['metadata']['loader_source_head'],operation['baseline']['head'])
                prepared=o.capture(dict(request,stage='prepared'));self.assertEqual(prepared['view'],data['public_view'])
                self.assertEqual(prepared['metadata']['qualification'],'candidate-not-installed')
                observed[0]=copy.deepcopy(data['public_spec']['public_config']);observed[0]['codePins']=data['target_patch']['set_fields']['codePins']
                observed[1]={'source_head':operation['target']['head'],'source_tree':operation['target']['tree']}
                controller[0]=data['target_config']
                before_calls=candidate.call_count
                first=o.capture(dict(request,stage='installed'));second=o.capture(dict(request,stage='installed'))
                self.assertEqual(first,second);self.assertEqual(candidate.call_count,before_calls)
                self.assertEqual(first['metadata']['qualification'],'actual-installed-closure')
                self.assertNotIn('refill_workflow',first['provenance'])
                self.assertIn('installed_baseline',first['provenance']);self.assertIn('old_hashes',first['provenance'])
                raw=json.dumps(first);self.assertNotIn('codePins',raw)
                self.assertNotIn('PRIVATE_SENTINEL',raw);self.assertNotIn('NEVER_TRANSPORT',raw)
        self.assertEqual(snapshots[0][0]['target'],snapshots[1][0]['baseline'])
        self.assertEqual(a.derive(*snapshots[0])['policy'],snapshots[1][1]['old_policy'])
        self.assertEqual(code_before,{m.__name__:hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest() for m in (a,o)})

    def test_no_worker_file_can_be_authority_and_private_refs_have_no_fs_probe(self):
        for path in ['/etc/offmenu-publisher/config.json','/var/lib/offmenu-publisher/installed.json',
                     '/opt/offmenu-publisher/native-harness-closure.json','/etc/../etc/offmenu-publisher/config.json',
                     '/etc/./offmenu-publisher/config.json','//etc/offmenu-publisher/config.json','/public//file.json']:
            with self.subTest(path=path),patch.object(o.os,'open') as opened,patch.object(Path,'resolve') as resolve,\
                 patch.object(Path,'stat') as stat,patch.object(Path,'lstat') as lstat:
                with self.assertRaises(o.Refused):o.load_root({'path':path,'sha256':'a'*64})
                for spy in (opened,resolve,stat,lstat):spy.assert_not_called()
        # A real developer-owned source file is not Root-sealed metadata. The
        # strict directory/FD custody check is intentionally NOT adapted to65534.
        with self.assertRaises((o.Refused,PermissionError)):
            o.load_root({'path':str(Path(__file__).absolute()),'sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()})

    def test_transitive_ref_boundary_before_any_transitive_open(self):
        operation,data,_,_=fixture()
        for slot in operation['refs']:
            bad=copy.deepcopy(operation);bad['refs'][slot]['path']='/etc/../etc/offmenu-publisher/config.json'
            with self.subTest(slot=slot),patch.object(o,'load_root',return_value=bad) as load:
                with self.assertRaisesRegex(o.Refused,'metadata_path_syntax'):
                    o.load_operation({'path':'/sealed/op.json','sha256':'a'*64})
                self.assertEqual(load.call_count,1)

    def test_wrong_project_and_partial_installed_state_never_select_candidate_or_effect(self):
        op,data,base,closure=fixture();op['project_ids']=['33333333-3333-4333-8333-333333333333']
        request={'asset_plan':{'path':'/sealed/op.json','sha256':'a'*64},'candidate_source':'/sealed/candidate',
                 'head':op['target']['head'],'tree':op['target']['tree'],'stage':'prepared'}
        with patch.object(o,'actor'),patch.object(o,'load_operation',return_value=(op,data)),\
             patch.object(o,'load_assets',return_value=a.__dict__),patch.object(o,'installed') as installed,patch.object(o,'candidate') as candidate:
            with self.assertRaises(a.Refused):o.capture(request)
            installed.assert_not_called();candidate.assert_not_called()
        op,data,base,closure=fixture();closure['source_tree']='f'*40
        with self.assertRaisesRegex(a.Refused,'partial_or_unknown'):
            a.classify_observation(op,data,'prepared',base,closure,'5'*64,'6'*64,data['public_view'])
        with patch.object(o,'actor'),patch.object(o,'load_operation',return_value=(op,data)),\
             patch.object(o,'load_assets',return_value=a.__dict__),patch.object(o,'current_config',return_value=data['old_config']),\
             patch.object(o,'installed',return_value=(None,base,closure,'5'*64,'6'*64)),patch.object(o,'candidate') as candidate:
            for _ in range(2):
                with self.assertRaisesRegex(a.Refused,'partial_or_unknown'):o.capture(request)
            candidate.assert_not_called()

    def test_actual_unprivileged_entry_refuses_before_operation_or_loader(self):
        with patch.object(o,'load_operation') as load,patch.object(o,'installed') as installed:
            with self.assertRaisesRegex(o.Refused,'UID984'):o.capture({})
            load.assert_not_called();installed.assert_not_called()
        result=subprocess.run([sys.executable,'-I','-B',o.__file__],input=b'{}',capture_output=True)
        self.assertEqual((result.returncode,result.stdout,result.stderr),(2,b'',b'publisher stage qualification refused\n'))

    def test_wrong_old_template_refuses_before_installed_or_candidate_loader(self):
        op,data,_,_=fixture();data['old_template']['unknown_template']='wrong-baseline'
        op['refs']['old_template']['sha256']=a.sha(a.wire(data['old_template']))
        request={'asset_plan':{'path':'/sealed/op.json','sha256':'a'*64},
                 'candidate_source':op['candidate_source'],'head':op['target']['head'],
                 'tree':op['target']['tree'],'stage':'prepared'}
        with patch.object(o,'actor'),patch.object(o,'load_operation',return_value=(op,data)),\
             patch.object(o,'load_assets',return_value=a.__dict__),patch.object(o,'current_config') as current,\
             patch.object(o,'installed') as installed,patch.object(o,'candidate') as candidate:
            with self.assertRaisesRegex(a.Refused,'actual_baseline_template_reference_pin'):o.capture(request)
            current.assert_not_called();installed.assert_not_called();candidate.assert_not_called()

    def test_renamed_isolated_helper_requires_exact_fixed_sibling(self):
        # Deployment topology only: real -I interpreter and copied source bytes;
        # Root custody is explicitly mocked, never claimed as actual /opt proof.
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);helper=root/'publisher-stage-helper.py'
            helper.write_bytes(Path(o.__file__).read_bytes())
            sibling=root/'native_adoption_assets.py';sibling.write_bytes(Path(a.__file__).read_bytes())
            script='''import hashlib, importlib.util, pathlib, sys
p=pathlib.Path(sys.argv[1])
s=importlib.util.spec_from_file_location('relocated_observer',p)
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
def checked(path,expected,**kwargs):
 raw=pathlib.Path(path).read_bytes()
 assert hashlib.sha256(raw).hexdigest()==expected
 return raw
m._root_bytes=checked
pins={'observer_sha256':sys.argv[2],'assets_sha256':sys.argv[3]}
loaded=m.load_assets({'mechanism':pins})
assert callable(loaded['derive']) and callable(loaded['validate_installed'])
'''
            command=[sys.executable,'-I','-B','-c',script,str(helper),a.sha(helper.read_bytes()),a.sha(sibling.read_bytes())]
            result=subprocess.run(command,cwd='/',capture_output=True)
            self.assertEqual(result.returncode,0,result.stderr)
            sibling.unlink()
            result=subprocess.run(command,cwd='/',capture_output=True)
            self.assertNotEqual(result.returncode,0)
            self.assertIn(b'native_adoption_assets.py',result.stderr)

    def test_fixed_private_config_read_remains_after_actual_closed_loader(self):
        events=[]
        def module(path,**kwargs):
            self.assertEqual(path,o.ENTRY)
            def closed():events.append('closed');return {'sourceHead':'a'*40},o.sha(b'closure')
            return SimpleNamespace(_Host=lambda:SimpleNamespace(_sealed=closed),validate_closure=lambda raw,head:{'source_head':head})
        def read(path):
            self.assertIn('closed',events);events.append(str(path));return b'closure' if path==o.CLOSURE else b'private-not-exported'
        with patch.object(o,'actor'),patch.object(o,'_module',side_effect=module),patch.object(o,'_fixed_sealed_read',side_effect=read):o.installed()
        self.assertLess(events.index('closed'),events.index(str(o.CONFIG)))

if __name__=='__main__':unittest.main()
