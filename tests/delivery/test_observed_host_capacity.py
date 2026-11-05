"""Observed host admission and real local child cleanup; no models or jobs."""
import copy
import json
import os
from pathlib import Path
import sys
import shlex
import tempfile
import time
import unittest
from unittest.mock import patch

from tools.delivery import symphony_capacity as capacity
from tools.delivery import windmill_runner as runner
import stokowski_worker as worker
import stokowski_refill as refill

POLICY=json.loads((Path(__file__).resolve().parents[2]/'tools/delivery/capacity-policy.json').read_text())


class ObservedHostCapacity(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.provider=dict(route='codex-chatgpt',available=True,checked_at=time.time(),session_ceiling=64)
        self.host=dict(cpu_millis=31000,available_memory_bytes=38*1024**3,available_disk_bytes=200*1024**3)
        self.pool=capacity.Pool(self.root/'pool',POLICY)

    def binding(self,n):
        return dict(branch='feature/observed',head='a'*40,owner='owner-'+str(n),
                    write_roots=['tests/owned-'+str(n)],task_sha256=capacity.digest(n),
                    resources=dict(POLICY['symphony']['default_resources']))

    def test_64_heavy_maxima_are_not_64_occupancy_reservations(self):
        for n in range(64):self.pool.admit('job-'+str(n),self.binding(n),self.provider,self.host)
        rows=self.pool.status()
        self.assertEqual(len(rows),64)
        self.assertEqual(sum(r['binding']['resources']['memory_bytes'] for r in rows),96*1024**3)
        with self.assertRaisesRegex(capacity.AdmissionError,'capacity_sessions'):
            self.pool.admit('job-64',self.binding(64),self.provider,self.host)
        self.assertEqual(POLICY['symphony']['cpu_budget_millis'],27000)
        self.assertEqual(POLICY['symphony']['default_resources'],dict(cpu_millis=1000,memory_bytes=1610612736,io_slots=1,output_bytes=536870912))

    def test_pressure_incomplete_observation_and_per_job_maxima(self):
        for host in (dict(self.host,available_memory_bytes=8*1024**3),
                     dict(self.host,available_disk_bytes=70*1024**3),
                     dict(self.host,cpu_millis=4000)):
            with self.assertRaises(capacity.AdmissionError):
                self.pool.admit('blocked',self.binding(0),self.provider,host)
        for key in ('cpu_millis','memory_bytes','io_slots','output_bytes'):
            binding=self.binding(0);binding['resources'][key]=10**15
            with self.assertRaisesRegex(capacity.AdmissionError,'capacity_'+key):
                self.pool.admit('oversize',binding,self.provider,self.host)
        with patch.object(capacity,'host_snapshot',return_value={}):
            self.assertEqual(capacity.host_pressure(self.root,POLICY),'host_observation_incomplete')
        with patch.object(capacity,'host_snapshot',side_effect=OSError('unavailable')):
            self.assertEqual(capacity.host_pressure(self.root,POLICY),'host_observation_incomplete')
        for field,reason in [('available_memory_bytes','host_memory_pressure'),('available_disk_bytes','host_disk_pressure')]:
            with patch.object(capacity,'host_snapshot',return_value=dict(self.host,**{field:1})):
                self.assertEqual(capacity.host_pressure(self.root,POLICY),reason)
        legacy=copy.deepcopy(POLICY);legacy.pop('resource_accounting')
        with patch.object(capacity,'host_snapshot',side_effect=AssertionError('legacy must not sample')):
            self.assertIsNone(capacity.host_pressure(self.root,legacy))
        with self.assertRaisesRegex(capacity.AdmissionError,'invalid_resource_accounting'):
            capacity.Pool(self.root/'invalid',dict(POLICY,resource_accounting='unknown'))
        self.assertFalse((self.root/'invalid').exists())

    def test_policy_upgrade_preserves_binding_cancel_unknown_and_provider_holds(self):
        legacy=copy.deepcopy(POLICY);legacy.pop('resource_accounting')
        old=capacity.Pool(self.root/'pool',legacy)
        for n in range(3):old.admit('old-'+str(n),self.binding(n),self.provider,self.host)
        old.cancel('old-0')
        with old._transaction() as db:
            db.execute("UPDATE leases SET status='uncertain' WHERE id='old-1'")
            before=db.execute('SELECT * FROM leases ORDER BY id').fetchall()
        # Merely reading with an opt-in policy never rewrites old raw bindings.
        self.assertEqual(len(self.pool.status()),3)
        with self.pool._transaction() as db:self.assertEqual(before,db.execute('SELECT * FROM leases ORDER BY id').fetchall())
        for n in (0,1):
            binding=self.binding(99);binding['write_roots']=self.binding(n)['write_roots']
            with self.assertRaisesRegex(capacity.AdmissionError,'ownership_conflict'):
                self.pool.admit('conflict',binding,self.provider,self.host)
        with self.assertRaisesRegex(capacity.AdmissionError,'capacity_sessions'):
            self.pool.admit('full',self.binding(99),dict(self.provider,session_ceiling=3),self.host)
        for proof in (dict(self.provider,available=False),dict(self.provider,checked_at=time.time()-301)):
            with self.assertRaisesRegex(capacity.AdmissionError,'provider_unavailable'):
                self.pool.admit('stale',self.binding(99),proof,self.host)
        with self.assertRaisesRegex(capacity.AdmissionError,'reconciliation'):
            self.pool.finish('old-1',False,'failed')

    def test_refill_uses_same_observation_without_dispatch_or_admission(self):
        rows=[dict(id=str(n),status='running',binding=self.binding(n)) for n in range(63)]
        task=dict(allowed_paths=['tests/new'],resources=dict(POLICY['symphony']['default_resources']))
        manifest=dict(tasks={'UIF-90':task})
        result=refill.ready_refill(manifest,self.provider,rows,self.host,POLICY)
        self.assertEqual(result['status'],'ready-refill');self.assertTrue(result['provisional']);self.assertFalse(result['dispatch'])
        self.assertEqual(self.pool.status(),[])
        rows.append(dict(id='last',status='uncertain',binding=self.binding(63)))
        self.assertEqual(refill.ready_refill(manifest,self.provider,rows,self.host,POLICY)['status'],'no-ready-work')

    def test_windmill_does_not_deduct_future_native_or_active_maxima(self):
        request=dict(workers=1,overhead_processes=8,cpu_millis=1000,memory_bytes=2*1024**3,
                     io_slots=1,output_bytes=0,read_roots=['/offmenu'],write_roots=[])
        self.assertTrue(runner.OBSERVED_HOST)
        self.assertEqual(runner.MEMORY_BUDGET,POLICY['host']['memory_budget_bytes'])
        self.assertIsNone(runner.decide(request,[request]*31,31,11*1024**3,200*1024**3))
        self.assertEqual(runner.decide(request,[],31,9*1024**3,200*1024**3),'capacity_memory_reserved')
        self.assertEqual(runner.decide(request,[request]*32,31,38*1024**3,200*1024**3),'capacity_slots_active')
        # Same real free-memory input, historical policy interpretation retained.
        with patch.multiple(runner,OBSERVED_HOST=False,NATIVE_CPU_RESERVATION=8000,
                            NATIVE_MEMORY_RESERVATION=32*1024**3,MEMORY_BUDGET=22*1024**3,IO_BUDGET=32):
            self.assertEqual(runner.decide(request,[],31,38*1024**3,200*1024**3),'capacity_memory_reserved')

    def test_actual_kernel_rss_pressure_cleanup_keeps_lease_until_proven(self):
        directory=self.root/'attempts'/'test';directory.mkdir(parents=True)
        self.pool.admit('real-child',self.binding(0),self.provider,self.host)
        policy=copy.deepcopy(POLICY)
        # Artificial policy floor exceeds actual host total; RSS itself is real.
        policy['host']['memory_reserve_bytes']=10**18
        marker=directory/'ready'
        program="import subprocess,sys,time;from pathlib import Path;data=bytearray(8*1024**2);subprocess.Popen([sys.executable,'-c','import time;time.sleep(30)'],start_new_session=True);Path(sys.argv[1]).touch();time.sleep(30)"
        def pressure(path):
            if marker.exists():return capacity.host_pressure(path,policy)
            return None
        with patch.object(worker,'host_pressure',side_effect=pressure):
            result=worker.supervise([sys.executable,'-c',program,str(marker)],'',self.root,dict(os.environ),directory,5,dict(memory_bytes=256*1024**2))
        self.assertEqual(result['status'],'host_memory_pressure')
        self.assertTrue(result['child_tree_gone'])
        self.assertGreater(result['resource_sample_count'],0)
        self.assertGreater(result['observed_resources']['peak_rss_bytes'],0)
        self.assertEqual(self.pool.status()[0]['status'],'running')
        self.pool.finish('real-child',result['child_tree_gone'],'failed')
        self.assertEqual(self.pool.status()[0]['status'],'failed')
        # Unavailable host samples also stop and clean a real local child.
        with patch.object(worker,'host_pressure',return_value='host_observation_incomplete'):
            result=worker.supervise([sys.executable,'-c','import time;time.sleep(30)'],'',self.root,dict(os.environ),directory,5,dict(memory_bytes=256*1024**2))
        self.assertEqual(result['status'],'host_observation_incomplete');self.assertTrue(result['child_tree_gone'])

    def test_windmill_local_child_affinity_pressure_and_observation_error(self):
        resources=dict(workers=1,overhead_processes=8,cpu_millis=1000,memory_bytes=256*1024**2,
                       io_slots=1,output_bytes=0,read_roots=['/offmenu'],write_roots=[])
        # Actual local subprocess, temporary coordinator only; no Windmill API.
        program="import os,json;print(json.dumps(sorted(os.sched_getaffinity(0))))"
        result=runner.run(self.root/'wm','affinity',shlex.join([sys.executable,'-c',program]),'read',5,resources)
        self.assertEqual(result['status'],'succeeded');self.assertTrue(result['child_tree_gone'])
        observed=json.loads(Path(result['logs']['stdout']).read_text())
        self.assertEqual(observed,sorted(os.sched_getaffinity(0))[POLICY['host']['cpu_reserve']:])
        marker=self.root/'windmill-ready'
        program="import sys,time;from pathlib import Path;data=bytearray(8*1024**2);Path(sys.argv[1]).touch();time.sleep(30)"
        actual_memory=runner.memory_available;actual_usage=runner.capacity_usage;samples=[]
        def measured_memory():
            value=actual_memory()
            if marker.exists():runner.MEMORY_RESERVE=10**18
            return value
        def measured_usage():
            value=actual_usage();samples.append(value);return value
        with patch.object(runner,'MEMORY_RESERVE',runner.MEMORY_RESERVE), \
             patch.object(runner,'memory_available',side_effect=measured_memory), \
             patch.object(runner,'capacity_usage',side_effect=measured_usage):
            result=runner.run(self.root/'wm','pressure',shlex.join([sys.executable,'-c',program,str(marker)]),'read',5,resources)
        self.assertEqual(result['status'],'failed');self.assertEqual(result['error_class'],'CapacityHostMemoryPressure')
        self.assertTrue(result['child_tree_gone']);self.assertGreater(max(x['rss_bytes'] for x in samples),0)
        self.assertFalse(list((self.root/'wm'/'locks').glob('*.inflight.json')))
        calls=0
        def unavailable_after_admission():
            nonlocal calls
            calls+=1
            if calls>1:raise ValueError('CapacityMemoryUnavailable')
            return actual_memory()
        with patch.object(runner,'memory_available',side_effect=unavailable_after_admission):
            result=runner.run(self.root/'wm','unavailable',shlex.join([sys.executable,'-c','import time;time.sleep(30)']),'read',5,resources)
        self.assertEqual(result['status'],'supervisor_error');self.assertTrue(result['child_tree_gone'])
        self.assertFalse(list((self.root/'wm'/'locks').glob('*.inflight.json')))
