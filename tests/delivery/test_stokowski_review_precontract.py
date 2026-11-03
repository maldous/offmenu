"""Controller Git isolation and real absence evidence; no provider calls."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'tools/delivery'))
import stokowski_adapter as adapter
import stokowski_worker as worker
from symphony_capacity import AdmissionError


class ReviewPrecontractChecks(unittest.TestCase):
    def test_sealed_source_git_ignores_injected_repository_and_configuration(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            environment=dict(PATH=os.defpath,HOME=str(root),GIT_CONFIG_NOSYSTEM='1',
                GIT_CONFIG_GLOBAL=os.devnull,GIT_CONFIG_COUNT='0')
            def repository(name):
                p=root/name;p.mkdir()
                def git(*args):
                    return subprocess.check_output(['git','-C',str(p),*args],env=environment,
                        text=True,stderr=subprocess.PIPE).strip()
                git('init','-b','feature/test');(p/'source').write_text(name)
                git('add','.')
                git('-c','user.name=Synthetic','-c','user.email=test@example.invalid',
                    '-c','commit.gpgsign=false','commit','-m',name)
                return p,git('rev-parse','HEAD')
            source,head=repository('controller');foreign,_=repository('foreign')
            poison=root/'poison.gitconfig';poison.write_text('invalid git configuration\n')
            current=adapter.CurrentWork.__new__(adapter.CurrentWork)
            current.owner_custody={'source_root':str(source)}
            injected=dict(GIT_DIR=str(foreign/'.git'),GIT_WORK_TREE=str(foreign),
                GIT_CONFIG_GLOBAL=str(poison),GIT_CONFIG_PARAMETERS='invalid',
                GIT_CONFIG_COUNT='1',GIT_CONFIG_KEY_0='core.bare',GIT_CONFIG_VALUE_0='true')
            with patch.object(adapter,'SOURCE',source),patch.dict(os.environ,injected):
                before=dict(os.environ)
                self.assertEqual(current._source_git('rev-parse','HEAD',text=True).strip(),head)
                self.assertEqual(current._source_git('show',head+':source'),b'controller')
                self.assertEqual(dict(os.environ),before)
            self.assertEqual(poison.read_text(),'invalid git configuration\n')

    def test_precontract_absence_refuses_artifact_finished_lease_and_live_process(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);runtime=root/'runtime';runtime.mkdir()
            candidate=root/'candidate';candidate.mkdir()
            owner=root/'owner';owner.mkdir();pool=root/'pool';pool.mkdir()
            database=pool/'state.sqlite'
            with sqlite3.connect(database) as db:
                db.execute('CREATE TABLE leases(id TEXT PRIMARY KEY,status TEXT)')
            (runtime/'capacity-policy.json').write_text(json.dumps({'symphony':{'pool_path':str(pool)}}))
            policy={'current_runtime':str(owner),'source':{'root':str(candidate)},'validation_identity':'v'}
            request={'policy':{'path':'synthetic-policy','sha256':'a'*64}}
            lease='review-synthetic'
            with patch.object(worker,'review_contract',return_value=(policy,{},lease)):
                proof=worker.review_precontract_absence(runtime,'UIF-1',request)
                self.assertEqual(proof['lease'],lease)
                self.assertTrue(proof['any_lease_absent'])
                directory=runtime/'attempts/review-UIF-1';directory.mkdir(parents=True)
                with self.assertRaisesRegex(AdmissionError,'precontract_artifact'):
                    worker.review_precontract_absence(runtime,'UIF-1',request)
                directory.rmdir()
                with sqlite3.connect(database) as db:
                    db.execute('INSERT INTO leases VALUES(?,?)',(lease,'finished'))
                with self.assertRaisesRegex(AdmissionError,'precontract_lease'):
                    worker.review_precontract_absence(runtime,'UIF-1',request)
                with sqlite3.connect(database) as db:db.execute('DELETE FROM leases')
                process=subprocess.Popen([sys.executable,'-c','import time;time.sleep(15)',str(candidate)])
                try:
                    with self.assertRaisesRegex(AdmissionError,'precontract_process_live'):
                        worker.review_precontract_absence(runtime,'UIF-1',request)
                finally:
                    process.terminate();process.wait(timeout=5)
                self.assertTrue(worker.review_precontract_absence(runtime,'UIF-1',request)['matching_processes_absent'])
