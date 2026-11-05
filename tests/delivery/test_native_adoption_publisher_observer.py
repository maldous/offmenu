"""Current V1 actor component tests; all custody/UIDs are explicit seams."""
import copy
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import native_adoption_publisher_observer as o
import native_publisher_invocation as npi
from test_native_publisher_invocation import platform_fixture


def raw(value):return json.dumps(value,sort_keys=True,separators=(",",":")).encode()


class ObserverTests(unittest.TestCase):
    def setUp(self):
        self.values={};self.files={};self.base=platform_fixture();self.target=copy.deepcopy(self.base)
        before=getattr(self,'before_head','8')*40;after=getattr(self,'after_head','9')*40
        self.before=dict(head=before,tree="a"*40);self.after=dict(head=after,tree="b"*40)
        self.base['sourceHead']=before;self.base['native_policy']['source_head']=before
        self.target["sourceHead"]=after;self.target["native_policy"]["source_head"]=after
        self.controller=b"actual original controller bytes";self.current=self.controller
        self.target_controller=b"target controller bytes";self.selected=self.base
        self.opref=dict(path="/sealed/operation.json",sha256="a"*64)
        self.phase_ref=dict(path="/sealed/phase.json",sha256="b"*64)
        self.phase=dict(phase="baseline",proofs={})
        names=set(self.target["codePins"])|set(self.target["native_policy"]["source_sha256"])
        names.add("tools/delivery/native_adoption_publisher_observer.py")
        pins={}
        root=Path(o.__file__).resolve().parents[2]
        for name in names:
            value=(root/name).read_bytes();self.files["/sealed/source/"+name]=value;pins[name]=o.sha(value)
        self.files[str(Path(o.__file__).absolute())]=Path(o.__file__).read_bytes()
        self.target["codePins"]={name:pins[name] for name in self.target["codePins"]}
        self.target["native_policy"]["source_sha256"]={name:pins[name] for name in self.target["native_policy"]["source_sha256"]}
        targetref=self.ref("platform",self.target)
        factref=self.ref("facts",dict(version=1,kind="native-adoption-current-facts-v1",source=self.before,
            configuration=self.ref("runtime-facts",dict(version=1,kind="native-adoption-runtime-facts-v1",
                payload_type="configuration",source=self.before,observed=dict(path="/sealed/observed",sha256=o.sha(self.controller))))))
        self.operation=dict(baseline=self.before,target=self.after,operation_id="1"*64,current_facts=factref,
            target_proposal=self.ref("proposal",dict(version=1,kind="native-adoption-target-proposal-v1",target=self.after,
                operation_id="1"*64,current_facts=factref,publisher_patch=targetref,
                configuration=dict(path="/sealed/target-controller",sha256=o.sha(self.target_controller)))),
            source_package=self.ref("package",dict(version=1,kind="native-adoption-source-package-v1",source=self.after,
                files=pins,fixed_siblings={"publisher_observer":Path(o.__file__).name},
                locations={"prepared_source_root":"/sealed/source"},import_closure=self.ref("imports",dict(
                    version=1,kind="native-adoption-import-closure-v1",source=self.after,
                    files={"tools/delivery/native_publisher_invocation.py":pins["tools/delivery/native_publisher_invocation.py"]})))),
            mechanism_pins={"publisher_observer":pins["tools/delivery/native_adoption_publisher_observer.py"]})

    def ref(self,name,value):
        path="/sealed/"+name;self.values[path]=value;return dict(path=path,sha256=o.sha(raw(value)))

    def read(self,path,expected=None,**kwargs):
        value=self.current if str(path)==str(o.CURRENT_CONFIG) else self.files[str(path)]
        if expected is not None:o.need(o.sha(value)==expected,"actual_ref_drift")
        return value

    def installed(self):
        epoch=self.after if self.selected is self.target else self.before
        closure=dict(source_head=epoch["head"],source_tree=epoch["tree"],files={
            "tools/delivery/native_publisher_invocation.py":"3"*64,"venv/bin/python":"2"*64,"venv/pyvenv.cfg":"4"*64})
        return npi,self.selected,closure,"5"*64,"6"*64

    def capture(self):
        with (patch.object(o,"actor"),patch.object(o,"load_actor_records",return_value=(self.operation,self.phase)),
              patch.object(o,"load_root",side_effect=lambda ref:copy.deepcopy(self.values[ref["path"]])),
              patch.object(o,"_root_bytes",side_effect=self.read),patch.object(o,"installed",side_effect=self.installed),
              patch.object(o,"candidate",return_value=npi)):
            return o.capture(dict(operation_ref=self.opref,phase_ref=self.phase_ref))

    def test_three_stages_measure_selected_policy_and_never_claim_root_transport(self):
        before=self.capture()
        observation=self.ref("baseline-observation",dict(version=1,kind="native-adoption-publisher-observation-v1",
            operation=self.opref,stage="baseline",source=self.before,actor=dict(uid=0),sample=self.ref("baseline-sample",before)))
        baseline=self.ref("baseline-stage",dict(version=1,kind="native-adoption-stage-proof-v1",
            operation=self.opref,stage="baseline",evidence=observation))
        self.phase=dict(phase="prepared",proofs={"baseline_stage":baseline});prepared=self.capture()
        self.assertEqual(prepared["publisher_policy_provenance"]["mode"],"candidate-approved-public-spec")
        self.assertEqual(prepared["publisher_configuration_sha256"],o.sha(raw(self.target)))
        self.assertEqual(prepared["publisher_closure_sha256"],"6"*64)
        self.selected=self.target;self.current=self.target_controller;self.phase=dict(phase="installed",proofs={})
        installed=self.capture();second=self.capture()
        self.assertEqual({k:v for k,v in installed.items() if k!="observed_at"},
                         {k:v for k,v in second.items() if k!="observed_at"})
        for sample,epoch in ((before,self.before),(prepared,self.after),(installed,self.after)):
            self.assertEqual(sample["kind"],"native-adoption-publisher-sample-v1")
            self.assertEqual(sample["actor"],dict(uid=984,gid=976));self.assertEqual(sample["source"],epoch)
            self.assertEqual(sample["publisher_project_ids"],self.base["native_policy"]["project_ids"])
            self.assertEqual(sample["owner_python_sha256"],self.base["native_policy"]["owner_python_sha256"])
            self.assertEqual(sample["checks"],o.CHECKS)
            self.assertFalse({"transport","root_actor_uid","evidence_sha256","native_policy","binding"}&sample.keys())

    def test_two_successive_source_epochs_use_unchanged_code(self):
        original=Path(o.__file__).read_bytes()
        for before,after in (('8','9'),('9','a')):
            case=ObserverTests('test_three_stages_measure_selected_policy_and_never_claim_root_transport')
            case.before_head=before;case.after_head=after;case.setUp()
            case.test_three_stages_measure_selected_policy_and_never_claim_root_transport()
        self.assertEqual(Path(o.__file__).read_bytes(),original)

    def test_prepared_declared_code_and_policy_pins_cannot_be_replaced_by_package_values(self):
        for policy,name in ((False,'src/offmenu/delivery/integration.py'),
                            (True,'tools/delivery/native_publisher_invocation.py')):
            with self.subTest(policy=policy,name=name):
                case=ObserverTests();case.setUp();before=case.capture()
                observed=case.ref('baseline-observation',dict(version=1,kind='native-adoption-publisher-observation-v1',
                    operation=case.opref,stage='baseline',source=case.before,actor=dict(uid=0),
                    sample=case.ref('baseline-sample',before)))
                proof=case.ref('baseline-stage',dict(version=1,kind='native-adoption-stage-proof-v1',
                    operation=case.opref,stage='baseline',evidence=observed))
                case.phase=dict(phase='prepared',proofs={'baseline_stage':proof})
                declared=case.target['native_policy']['source_sha256'] if policy else case.target['codePins']
                declared[name]='f'*64
                proposal=case.values['/sealed/proposal']
                proposal['publisher_patch']=case.ref('platform',case.target)
                case.operation['target_proposal']=case.ref('proposal',proposal)
                with self.assertRaisesRegex(o.Refused,'candidate_declared_source_pin'):case.capture()

    def test_private_aliases_have_zero_probe_and_both_refs_prequalify(self):
        for path in ("/etc/offmenu-publisher/config.json","//etc/offmenu-publisher/config.json",
                     "/opt/offmenu-publisher/closure.json","/var/lib/offmenu-publisher/claim.json","/public//file"):
            with self.subTest(path=path),patch.object(o.os,"open") as opened,patch.object(Path,"resolve") as resolve:
                with self.assertRaises(o.Refused):o.load_root(dict(path=path,sha256="a"*64))
                opened.assert_not_called();resolve.assert_not_called()
        for index in (0,1):
            refs=copy.deepcopy([self.opref,self.phase_ref]);refs[index]["path"]="//etc/offmenu-publisher/config.json"
            with patch.object(o,"load_root",side_effect=AssertionError("no read before both refs")):
                with self.assertRaises(o.Refused):o.load_actor_records(*refs)

    def test_direct_v1_operation_phase_refuses_old_shape_and_cross_operation(self):
        operation=dict(self.operation,version=1,kind='native-adoption-operation-v1',owner='fixture-owner',
            project_scope={},artifact_namespace=dict(root='/sealed',operation_directory='operation'),
            source_acceptance=dict(path='/sealed/accepted',sha256='c'*64),
            impact=dict(path='/sealed/impact',sha256='d'*64),alignment=dict(path='/sealed/alignment',sha256='e'*64))
        phase=dict(version=1,kind='native-adoption-phase-v1',operation=self.opref,phase='baseline',proofs={})
        with patch.object(o,'load_root',side_effect=[operation,phase]):
            self.assertEqual(o.load_actor_records(self.opref,self.phase_ref),(operation,phase))
        for op,ph in ((dict(operation,version=2),phase),(dict(operation,asset_plan={}),phase),
                      (operation,dict(phase,operation=dict(self.opref,sha256='0'*64)))):
            with patch.object(o,'load_root',side_effect=[op,ph]),self.assertRaises(o.Refused):
                o.load_actor_records(self.opref,self.phase_ref)

    def test_controller_drift_and_missing_actual_baseline_hold(self):
        self.current=b"drift"
        with self.assertRaises(o.Refused):self.capture()
        self.current=self.controller;self.phase=dict(phase="prepared",proofs={})
        with self.assertRaises(KeyError):self.capture()
        self.selected=copy.deepcopy(self.base);self.selected["sourceHead"]="0"*40;self.phase=dict(phase="baseline",proofs={})
        with self.assertRaises(o.Refused):self.capture()

    def test_fixed_seal_precedes_private_reads_and_real_uid1000_refuses(self):
        calls=[];closure={};closed=raw(closure)
        module=SimpleNamespace(_Host=lambda:SimpleNamespace(_sealed=lambda:(calls.append("sealed") or (self.base,o.sha(closed)))),
            validate_closure=lambda value,head:(calls.append("validated") or closure))
        def private(path):
            calls.append(str(path));return closed if path==o.CLOSURE else b"private config bytes"
        with (patch.object(o,"actor"),patch.object(o,"_module",return_value=module),patch.object(o,"_fixed_sealed_read",side_effect=private)):
            o.installed()
        self.assertEqual(calls,["sealed",str(o.CLOSURE),"validated",str(o.CONFIG)])
        with patch.object(o,"load_actor_records",side_effect=AssertionError("actor gate first")):
            with self.assertRaisesRegex(o.Refused,"UID984"):o.capture({})
        process=subprocess.run([sys.executable,"-I","-B",o.__file__],input=b"{}",capture_output=True)
        self.assertEqual((process.returncode,process.stdout,process.stderr),(2,b"",b"publisher stage qualification refused\n"))
        with patch.object(o,"actor"),patch.object(o,"installed",side_effect=AssertionError("old protocol cannot read private state")):
            with self.assertRaises(o.Refused):o.capture(dict(asset_plan=self.opref,stage="baseline",head="8"*40,tree="a"*40,candidate_source="/source"))


if __name__=="__main__":unittest.main()
