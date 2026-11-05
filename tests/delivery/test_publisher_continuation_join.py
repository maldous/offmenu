"""Actual constructor/primary-selection/fixed-caller source join.

Root custody/config/catalog/namespace/interpreter and handoff/unit/receipt actors
are explicit seams. Constructor snapshots, actual selection file pins and the
qualifier's source/identity/history/state checks execute without substitutions.

Run with the selected frozen127 files, not the historical94e Controller.
No actual Root file, sudo process, CurrentWork service or publication is used.
"""
import copy
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import test_native_adoption_runtime_v1 as runtime_fixture
import stokowski_adapter as adapter
from test_native_publisher_invocation import module,platform_fixture
import test_root_publisher_continuation as root_fixture


class ContinuationJoinTests(unittest.TestCase):
    def test_actual_fixed_caller_and_current_qualifier_compare_root_body_before_admission(self):
        for scenario in ('same','different-root-body','unknown-original','state-drift','selection-drift'):
            with self.subTest(scenario=scenario),tempfile.TemporaryDirectory() as directory:
                case=runtime_fixture.CanonicalInvocationGraphTests();case.setUp();runtime=case.runtime
                source=dict(repository='maldous/offmenu',branch='feature/continuation-join',base='b'*40,
                    head='d'*40,tree='c'*40,target='develop',policy_sha256='e'*64)
                case.binding=runtime.OwnerBinding('11111111-1111-1111-1111-111111111111',
                    'ffb6c7d9-4eff-46eb-a805-99f0cc2edfa0','owner','a'*64,'b'*64,'integration','c'*64)
                case.packet=dict(handoff=dict(source=source,issue_id=case.binding.issue_id,
                    project_id=case.binding.project_id,owner=case.binding.owner),policy={})
                binding=dict(version=1,kind='native-integration-binding-v1',repository=source['repository'],pr_number=None,
                    issue_id=case.binding.issue_id,project_id=case.binding.project_id,owner=case.binding.owner,
                    unit_sha256=module.fingerprint({'original':'native-unit'}),packet_sha256=module.fingerprint(case.packet),
                    head=source['head'],base=source['base'],tree=source['tree'],head_branch=source['branch'],
                    policy_sha256='e'*64,capacity_policy_sha256='f'*64,validation_operation_key='1'*64,
                    outputs={'src/synthetic.py':'2'*64},publication={'plan_sha256':'3'*64,'qualification_sha256':'4'*64},
                    full_issue_acceptance_sha256=None)
                case.binding=runtime.OwnerBinding(case.binding.issue_id,case.binding.project_id,case.binding.owner,
                    binding['packet_sha256'],module.fingerprint(binding),'integration',binding['unit_sha256'])
                current,selection,old,grant,unit=case.continuation_current(Path(directory))
                base=platform_fixture();base['logicalOwner']=case.binding.owner
                policy=base['native_policy'];policy['owner']=case.binding.owner
                policy['source_sha256']=copy.deepcopy(current.config['source_sha256'])
                current.config['source_head']=policy['source_head']
                # Explicit current.guard/custody seam: the real source matcher,
                # packet/selection matching and canonical history reader run.
                current.runtime=Path(policy['controller_runtime']);current.owner_custody['runtime']=str(current.runtime)
                request=runtime.publisher_request(case.binding,case.packet,'observe')
                config=copy.deepcopy(base);config.update(kind='native-publisher-unit-config-v1',binding=binding,
                    snapshot={'native_runtime':dict(issue_id=case.binding.issue_id,project_id=case.binding.project_id,
                        owner=case.binding.owner,unit_sha256=case.binding.unit_sha256,
                        packet_sha256=case.binding.packet_sha256,source=source)},plan={},workspace='/synthetic/unit',integration_admission={})
                if scenario=='unknown-original':
                    old['invocations'][0].update(status='unknown',result=None)
                    grant['previous_record_sha256']=module.fingerprint(old)
                    current.state_path.write_bytes(module.wire(current.state))
                # The fixed child must construct a REAL CurrentWork reader.
                # Only Root custody/config/catalog/interpreter/handoff/unit and
                # receipt actors are seams; constructor, primary-selection file
                # reader, source/identity/history and full-state checks execute.
                scratch=Path(directory)/'.delivery/stokowski';actual_runtime=scratch/'current'
                actual_runtime.mkdir(parents=True)
                packet_path=actual_runtime/'packet.json';packet_path.write_bytes(module.wire(case.packet))
                selection['packet']=dict(path=str(packet_path),sha256=module.sha(packet_path.read_bytes()))
                reviewed=actual_runtime/'reviewed';reviewed.mkdir()
                review=reviewed/'review.json';review.write_bytes(b'{}')
                selection['context'].update(reviewed_runtime=str(reviewed),
                    unit_review=dict(path=str(review),sha256=module.sha(review.read_bytes())))
                selected_path=actual_runtime/'selection.json';selected_path.write_bytes(module.wire(selection))
                cfg=dict(version=1,owner=case.binding.owner,runtime_root=str(scratch),catalog=str(scratch/'catalog.json'),
                    source_head=policy['source_head'],source_sha256=copy.deepcopy(policy['source_sha256']),
                    workflow_sha256='b'*64,policy_sha256='c'*64,installation_sha256='d'*64,
                    project_route={'project_id':case.binding.project_id},
                    native_harness_boundaries={'UIF-777':dict(path=str(selected_path),sha256=module.sha(selected_path.read_bytes()))})
                cfg_path=scratch/'current.json';cfg_path.write_bytes(module.wire(cfg))
                entry=dict(issue='UIF-777',issue_id=case.binding.issue_id,project_id=case.binding.project_id,
                    runtime=str(actual_runtime))
                saved=copy.deepcopy(current.state)
                saved.update(owner=case.binding.owner,config_sha256=adapter.file_sha(cfg_path),
                    bindings={'UIF-777':adapter.digest(entry)},references={'UIF-777':entry},tasks={},
                    pid=123456789,process_start='original-owner-start',accepted_delivery=True,
                    source_head=policy['source_head'],runtime=str(actual_runtime),
                    opaque_original=dict(lease='unknown',uuid='original-uuid',values=[None,False,1.0]))
                state_path=actual_runtime/'current-owner.json';state_path.write_bytes(module.wire(saved))
                custody=dict(schema='protected-current-owner-v1',runtime=str(actual_runtime),
                    config_sha256=adapter.file_sha(cfg_path),catalog_sha256='e'*64,
                    source_root=str(adapter.SOURCE),python_sha256='f'*64)
                root=root_fixture.RootContinuationTests();root.setUp();self.addCleanup(root.doCleanups)
                root.identity=request;root.closure=case.newcap['closure_sha256'];root.grant=copy.deepcopy(grant)
                if scenario=='different-root-body':root.grant['previous_selection_sha256']='0'*64
                root.path=root.root/'etc/offmenu-publisher/continuations'/request['operation_id']/(root.closure+'.json')
                root.path.parent.mkdir(mode=0o750,parents=True,exist_ok=True);root.put()
                host=module._Host();transaction=module.CLAIM/('transaction-'+request['operation_id'])
                claim=dict(binding_sha256=request['operation_id'],directory=str(transaction),owner=request['owner'])
                def read(path,*args):
                    return module.wire(binding if path.name=='binding.json' else claim if path.name=='active-owner.json' else {})
                commands=[];constructed=[];expected_disk=[state_path.read_bytes()]
                def fixed_child(argv,**kwargs):
                    commands.append(argv)
                    self.assertEqual(argv,['/usr/bin/sudo','-n','-u','#1000','--',str(module.OWNER_PYTHON),'-I','-B',
                        str(module.OWNER_SOURCE/'tools/delivery/native_publisher_invocation.py'),'--qualify-native'])
                    body=module.decode(kwargs['input'],1048576)
                    self.assertEqual(set(body),{'config','request'});self.assertEqual(body['request'],request)
                    with (patch.object(adapter,'current_config',return_value=(cfg,cfg_path,custody)),
                          patch.object(adapter,'PROTECTED_OWNER',cfg_path.parent),
                          patch.object(adapter.CurrentWork,'_qualified_project_route',side_effect=lambda route:route),
                          patch.object(adapter.CurrentWork,'_project_routes_config'),
                          patch.object(adapter.CurrentWork,'guard'),
                          patch.object(adapter.CurrentWork,'_native_harness_config'),
                          patch.object(adapter.CurrentWork,'catalog_record',return_value={'version':1,'entries':[entry]}),
                          patch.object(adapter.CurrentWork,'_active_catalog',return_value={'UIF-777':entry})):
                        reader=adapter.CurrentWork(actual_runtime,read_only=True)
                        constructed.append(reader)
                        self.assertIs(type(reader),adapter.CurrentWork)
                        self.assertEqual(state_path.read_bytes(),expected_disk[0])
                        self.assertEqual(reader._native_harness_selection('UIF-777',primary=True),selection)
                        if scenario=='state-drift':
                            changed=copy.deepcopy(saved);changed['opaque_original']['lease']='externally-changed'
                            state_path.write_bytes(module.wire(changed));expected_disk[0]=state_path.read_bytes()
                        elif scenario=='selection-drift':
                            changed=copy.deepcopy(selection);changed['context']['publisher_invocation']['host_confirmation_sha256']='0'*64
                            selected_path.write_bytes(module.wire(changed))
                        try:
                            value=module.qualify_native_continuation(body['config'],body['request'],reader)
                            return SimpleNamespace(returncode=0,stdout=module.wire(value))
                        except (runtime.RuntimeHold,adapter.AdmissionError):
                            return SimpleNamespace(returncode=1,stdout=b'')
                def file_pin(path,*args,**kwargs):
                    return policy['owner_python_sha256'] if path==module.OWNER_PYTHON else policy['source_sha256'][str(path.relative_to(module.OWNER_SOURCE))]
                root_reader=module.root_continuation;validated_policy=module.native_policy
                def namespace_policy(config):
                    # Map the validated fixed host namespace to the disposable
                    # scratch mount; no policy/identity/source fields are waived.
                    p=validated_policy(config)
                    return dict(p,controller_runtime=str(actual_runtime))
                with (patch.object(host,'_sealed',return_value=(base,root.closure)),
                      patch.object(module,'native_policy',side_effect=namespace_policy),
                      patch.object(module,'selected_config',return_value=config),patch.object(module,'_directory'),
                      patch.object(module.Path,'exists',return_value=True),patch.object(module,'_read',side_effect=read),
                      patch.object(module,'root_continuation',side_effect=lambda inner,closure:root.read(inner,closure,reader=root_reader)),
                      patch.object(module,'_file_hash',side_effect=file_pin),patch.object(module.subprocess,'run',side_effect=fixed_child),
                      patch.object(module,'validate_result',side_effect=case.validate_receipt),
                      patch.object(runtime,'validate_handoff',side_effect=lambda handoff,_:handoff),
                      patch.object(runtime,'owner_unit',return_value=unit),
                      patch.object(runtime,'fixed_invocation_wire',side_effect=AssertionError('no RPC')),
                      patch.object(module,'_write',side_effect=AssertionError('no invocation receipt write')),
                      patch.object(module.importlib,'import_module',return_value=SimpleNamespace()),
                      patch.object(sys,'path',list(sys.path))):
                    if scenario=='same':
                        self.assertEqual(host.admit(request),(transaction,'integration',root.closure))
                        self.assertEqual(host.continuation,grant)
                    else:
                        with self.assertRaises(module.InvocationHold):host.admit(request)
                        self.assertIsNone(host.continuation)
                self.assertEqual(len(commands),1);self.assertEqual(len(constructed),1)
                self.assertEqual(constructed[0].state,saved)
                self.assertEqual(state_path.read_bytes(),expected_disk[0])


if __name__=='__main__':unittest.main()
