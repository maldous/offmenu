"""Weighted native workload admission, without child/provider execution."""
import copy
import json
from pathlib import Path
import tempfile
import time
import unittest

from tools.delivery.symphony_capacity import AdmissionError, Pool, digest, io_weight
from tools.delivery import symphony_launch as launch
from tools.delivery import windmill_runner as runner
from tools.delivery.symphony_tasks import load_manifest
import stokowski_refill as refill
import stokowski_performance as performance

POLICY=json.loads((Path(__file__).resolve().parents[2]/'tools/delivery/capacity-policy.json').read_text())


class WeightedNativeCapacity(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.provider=dict(route='codex-chatgpt',available=True,checked_at=time.time(),session_ceiling=64)
        self.host=dict(cpu_millis=31000,available_memory_bytes=60*1024**3,available_disk_bytes=200*1024**3)
        self.heavy=POLICY['symphony']['default_resources']
        self.light=POLICY['symphony']['resource_profiles']['light']

    def binding(self,n,resources):
        return dict(branch='feature/weighted',head='a'*40,owner='owner-'+str(n),
            write_roots=['tests/owned-'+str(n)],resources=dict(resources),task_sha256=digest({'n':n}))

    def test_partition_conservation_and_windmill_policy_readback(self):
        self.assertEqual(POLICY['symphony']['memory_budget_bytes'],32*1024**3)
        self.assertEqual(runner.MEMORY_BUDGET,22*1024**3)
        self.assertEqual(POLICY['symphony']['memory_budget_bytes']+runner.MEMORY_BUDGET,
            POLICY['host']['memory_budget_bytes'])
        self.assertEqual((runner.NATIVE_CPU_RESERVATION,runner.IO_BUDGET),(8000,32))
        self.assertEqual((POLICY['host']['cpu_reserve'],POLICY['host']['memory_reserve_bytes'],
            POLICY['host']['disk_reserve_bytes']),(4,8*1024**3,70*1024**3))
        self.assertEqual(self.heavy,dict(cpu_millis=1000,memory_bytes=1610612736,
            io_slots=1,output_bytes=536870912))

    def test_mixed_workloads_share_original_cpu_and_io_partitions(self):
        for heavy,light in ((0,64),(1,56),(4,32),(7,8),(8,0)):
            with self.subTest(heavy=heavy,light=light):
                pool=Pool(self.root/str(heavy),POLICY)
                for n,resources in enumerate([self.heavy]*heavy+[self.light]*light):
                    pool.admit('work-'+str(n),self.binding(n,resources),self.provider,self.host)
                expected='capacity_sessions' if heavy==0 else 'capacity_cpu_millis'
                with self.assertRaisesRegex(AdmissionError,expected):
                    pool.admit('extra',self.binding(99,self.light),self.provider,self.host)
                self.assertEqual(len(pool.status()),heavy+light)

    def test_exact_positive_eighth_weights_and_legacy_integer_cost(self):
        for value in (1,2,.125,.25,.375,1.0):self.assertEqual(io_weight(value),value)
        for value in (0,-1,True,False,None,'0.125',.0625,.1,float('inf'),float('nan')):
            with self.subTest(value=value),self.assertRaises(AdmissionError):io_weight(value)
        pool=Pool(self.root/'legacy',POLICY)
        for n in range(8):
            old=self.binding(n,dict(self.heavy,cpu_millis=1,memory_bytes=1))
            admitted=pool.admit('old-'+str(n),old,self.provider,self.host)
            self.assertEqual(admitted['fingerprint'],digest(old))
            if n in (0,1):pool.cancel('old-'+str(n))
        with pool._transaction() as db:
            db.execute("UPDATE leases SET status='uncertain' WHERE id='old-2'")
        # Cancellation still consumes full legacy weight; no reservation is
        # rewritten or divided by eight when this policy is selected.
        with self.assertRaisesRegex(AdmissionError,'capacity_io_slots'):
            pool.admit('new-light',self.binding(99,self.light),self.provider,self.host)

    def test_host_pressure_and_provider_remain_independent(self):
        cases=[('cpu',dict(self.host,cpu_millis=5000),64,8,'capacity_cpu_millis'),
            ('memory',dict(self.host,available_memory_bytes=24*1024**3),64,32,'capacity_memory_bytes'),
            ('provider',self.host,3,3,'capacity_sessions'),
            ('disk',dict(self.host,available_disk_bytes=POLICY['host']['disk_reserve_bytes']-1),64,0,'capacity_output_bytes')]
        for name,host,ceiling,maximum,reason in cases:
            with self.subTest(name=name):
                pool=Pool(self.root/name,POLICY);proof=dict(self.provider,session_ceiling=ceiling)
                for n in range(maximum):pool.admit('work-'+str(n),self.binding(n,self.light),proof,host)
                with self.assertRaisesRegex(AdmissionError,reason):
                    pool.admit('extra',self.binding(99,self.light),proof,host)
                self.assertEqual(len(pool.status()),maximum)

    def test_manifest_refill_and_projection_keep_explicit_light_reservation(self):
        manifest=launch.default_manifest('a'*40)
        task=manifest['tasks']['UIF-90'];task['resources']=dict(self.light)
        path=self.root/'manifest.json';path.write_text(json.dumps(manifest))
        self.assertEqual(load_manifest(path),manifest)
        rows=[dict(id='other-'+str(n),status='running',binding=self.binding(n,self.light)) for n in range(63)]
        # The pending task uses its own disjoint logical scope.
        task['allowed_paths']=['tests/pending']
        result=refill.ready_refill(manifest,self.provider,rows,self.host,POLICY)
        self.assertEqual(result['status'],'ready-refill')
        self.assertEqual(result['resources'],self.light)
        rows.append(dict(id='last',status='uncertain',binding=self.binding(63,self.light)))
        self.assertEqual(refill.ready_refill(manifest,self.provider,rows,self.host,POLICY)['status'],'no-ready-work')
        projected=performance.project_observation(dict(declared_resources=self.light))
        self.assertEqual(projected['declared_resources']['io_slots'],.125)
        for bad in (0,True,.1,float('nan')):
            invalid=copy.deepcopy(manifest);invalid['tasks']['UIF-90']['resources']['io_slots']=bad
            path.write_text(json.dumps(invalid))
            with self.assertRaises(AdmissionError):load_manifest(path)
