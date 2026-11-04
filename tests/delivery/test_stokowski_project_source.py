"""Real isolated Git acquisition; no network, provider, Pool or live control."""
from pathlib import Path
import subprocess
import hashlib
import json
from types import SimpleNamespace
from unittest.mock import Mock, patch
import sys
import tempfile
import unittest
import copy

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools/delivery'))
import stokowski_source as source
from symphony_capacity import AdmissionError


def assessment_fixture(root):
    """Synthetic CQ repo and protected documents; never real CQ bodies/rights."""
    repository=root/'cq';repository.mkdir()
    def git(*args):
        return subprocess.check_output(['git','-C',str(repository),'-c','user.name=Fixture',
            '-c','user.email=fixture@example.invalid','-c','commit.gpgsign=false',*args],
            text=True,stderr=subprocess.PIPE).strip()
    git('init','-b','feature/assessment-fixture')
    repository.chmod(0o700);(repository/'.git').chmod(0o700)
    pins=[]
    for name,body in {'.github/workflows/sonar.yml':'# synthetic scanner\n',
            'sonar-project.properties':'sonar.python.version=3.15\n',
            'sdk/python/pyproject.toml':'# synthetic SDK metadata\n',
            'docs/runtime-matrix.md':'Synthetic 3.15 matrix\n'}.items():
        path=repository/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(body)
        pins.append(dict(path=name,sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    git('add','.');git('commit','-qm','synthetic immutable assessment inputs')
    project='98c8070a-2fb0-438c-9358-634064bf3cca'
    binding=dict(version=1,kind='project-source-binding-v1',project_id=project,
        project_slug='656f1967b41c',team_id='53f584e7-70a1-4b1e-b982-b815210e47d4',
        repository='maldous/CircularQuay',issue_prefix='UIF',role='assessment',
        source=dict(head=git('rev-parse','HEAD'),tree=git('rev-parse','HEAD^{tree}'),
            branch='feature/assessment-fixture'))
    git('remote','add','origin','git@github.com:maldous/CircularQuay.git')
    retained=[]
    for name in ('warning.txt','primary-analyzer-doc.txt'):
        path=root/name;path.write_text('Synthetic retained input '+name+'\n')
        retained.append(dict(path=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    grant=dict(schema='project-readonly-authority/1',owner='fixture-owner',project_id=project,
        repository=binding['repository'],source=copy.deepcopy(binding['source']),
        issue=dict(identifier='UIF-999',id='00000000-0000-4000-8000-000000000999',assignee_id=None),
        rights='source-readonly-assessment',inputs=dict(source=pins,retained=retained),
        output_checks=['Distinguish analyzer configuration from runtime support.',
            'Preserve the entire runtime matrix; report an evidence-backed correction or upstream limitation.'],
        executor='native-readonly-qualification-v1',review_owner='synthetic-cq-owner')
    authority=root/'assessment-authority.json';authority.write_text(json.dumps(grant))
    binding['authority']=dict(path=str(authority),sha256=hashlib.sha256(authority.read_bytes()).hexdigest())
    policy=dict(project_contexts={project:dict(binding=binding,source_repository=str(repository))})
    config=dict(owner='fixture-owner',runtime_root=str(root))
    return config,policy,grant,git


class AssessmentSourceTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name).resolve()
        self.config,self.policy,self.grant,self.git=assessment_fixture(self.root)
        self.project=next(iter(self.policy['project_contexts']))
        self.binding=self.policy['project_contexts'][self.project]['binding']
        # Only this root-owned nonsecret file boundary is synthetic. Git reads,
        # pure binding validator, raw hashes and selection logic are real.
        self.enterContext(patch('stokowski_adapter.protected_owner_bytes',side_effect=lambda p:Path(p).read_bytes()))

    def test_readonly_selected_source_and_unmodified_owner_checkout(self):
        before=self.git('status','--porcelain'),self.git('show-ref')
        with patch.object(source,'clone_current_workspace',side_effect=AssertionError('no clone')):
            selected=source.read_project_assessment_source(self.config,self.policy,self.project,'UIF-999')
        self.assertEqual(selected['repository'],'maldous/CircularQuay')
        self.assertEqual(selected['head'],self.binding['source']['head'])
        self.assertEqual(selected['ref'],self.binding['authority'])
        self.assertEqual(set(selected),{'repository','head','tree','branch','checkout','accepted','ref'})
        self.assertEqual((self.git('status','--porcelain'),self.git('show-ref')),before)
        self.assertIsNone(source.project_assessment_context(self.config,self.policy,'unselected'))

    def test_crossed_binding_authority_custody_and_input_refusals(self):
        original=copy.deepcopy(self.policy)
        for field,value in (('repository','maldous/offmenu'),('role','product'),
                ('project_id','ce60d7ad-9f3f-4214-80fc-c68dbea7391d')):
            self.policy=copy.deepcopy(original)
            self.policy['project_contexts'][self.project]['binding'][field]=value
            with self.subTest(field=field),self.assertRaises(AdmissionError):
                source.read_project_assessment_source(self.config,self.policy,self.project,'UIF-999')
        self.policy=original
        self.binding=self.policy['project_contexts'][self.project]['binding']
        for change in ({'owner':'other-owner'},{'rights':'product-write'},
                {'source':dict(self.binding['source'],head='0'*40)}, {'output_checks':[]}):
            grant=dict(self.grant,**change);path=Path(self.binding['authority']['path'])
            path.write_text(json.dumps(grant));self.binding['authority']['sha256']=source._sha(path)
            with self.subTest(change=change),self.assertRaises(AdmissionError):
                source.read_project_assessment_source(self.config,self.policy,self.project,'UIF-999')
        path.write_text(json.dumps(self.grant));self.binding['authority']['sha256']=source._sha(path)
        retained=Path(self.grant['inputs']['retained'][0]['path']);retained.write_text('drift')
        with self.assertRaisesRegex(AdmissionError,'retained input pin'):
            source.read_project_assessment_source(self.config,self.policy,self.project,'UIF-999')

    def test_source_pin_origin_and_repository_custody_refusals(self):
        repository=Path(self.policy['project_contexts'][self.project]['source_repository'])
        self.git('remote','set-url','origin','git@github.com:maldous/offmenu.git')
        with self.assertRaisesRegex(AdmissionError,'repository/source binding'):
            source.read_project_assessment_source(self.config,self.policy,self.project,'UIF-999')
        self.git('remote','set-url','origin','git@github.com:maldous/CircularQuay.git')
        repository.chmod(0o777)
        with self.assertRaisesRegex(AdmissionError,'source custody'):
            source.read_project_assessment_source(self.config,self.policy,self.project,'UIF-999')
        repository.chmod(0o700)
        self.grant['inputs']['source'][0]['sha256']='0'*64
        path=Path(self.binding['authority']['path']);path.write_text(json.dumps(self.grant))
        self.binding['authority']['sha256']=source._sha(path)
        with self.assertRaisesRegex(AdmissionError,'source input pin'):
            source.read_project_assessment_source(self.config,self.policy,self.project,'UIF-999')

    def test_advanced_branch_cannot_reach_acquisition_on_an_old_source_lead(self):
        repository=Path(self.policy['project_contexts'][self.project]['source_repository'])
        (repository/'later.txt').write_text('Unaccepted later source\n')
        self.git('add','later.txt');self.git('commit','-qm','later unaccepted source')
        with patch.object(source,'clone_current_workspace') as clone:
            with self.assertRaisesRegex(AdmissionError,'repository/source binding'):
                source.read_project_assessment_source(self.config,self.policy,self.project,'UIF-999')
            clone.assert_not_called()


class ProjectSourceTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name).resolve()
        self.repository = self.root/'project'
        self.repository.mkdir()
        self.git('init','-b','develop')
        (self.repository/'file.txt').write_text('accepted\n')
        self.commit('accepted')
        self.accepted = self.git('rev-parse','HEAD')
        self.tree = self.git('rev-parse','HEAD^{tree}')
        (self.repository/'file.txt').write_text('unaccepted tip\n')
        self.commit('later unaccepted tip')
        self.later = self.git('rev-parse','HEAD')
        self.git('checkout','-b','bugfix/controller')
        (self.repository/'file.txt').write_text('different control revision\n')
        self.commit('controller')
        self.control = self.git('rev-parse','HEAD')

    def git(self,*arguments):
        return subprocess.check_output(['git','-C',str(self.repository),
            '-c','user.name=Fixture','-c','user.email=fixture@example.invalid',
            '-c','commit.gpgsign=false',*arguments],text=True,stderr=subprocess.PIPE).strip()

    def commit(self,message):
        self.git('add','file.txt');self.git('commit','-m',message)

    def context(self):
        root = self.root/'private'
        root.mkdir(exist_ok=True)
        def private(value):
            path=Path(value)
            if path != path.resolve() or not path.is_relative_to(root):
                raise AdmissionError('fixture private path')
            return path
        current=SimpleNamespace(root=root,private=private,guard=Mock(),read_only=False,
            stopping=False,owner_custody={'fixture':'protected owner'},
            config={'owner':'fixture-owner','source_head':self.control,'runtime_root':str(root)})
        self.git('remote','add','origin','git@github.com:maldous/offmenu.git')
        policy={'project_source':dict(repository='maldous/offmenu',branch='develop',
            origin='git@github.com:maldous/offmenu.git',source_repository=str(self.repository),
            seed=dict(head=self.accepted,tree=self.tree),
            accepted_facts_path=str(root/'accepted-project-source.json'))}
        return current,policy

    def evidence(self,head,tree):
        path=self.root/(head+'.json')
        path.write_text(json.dumps({'synthetic_trusted_accessor_fact':head}))
        return dict(repository='maldous/offmenu',branch='develop',head=head,tree=tree,
            evidence=dict(path=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest()))

    def test_accepted_advance_control_separation_frozen_selection_and_receipt_refusal(self):
        current,policy=self.context()
        policy['project_source']['accepted_facts_path']='/var/lib/offmenu-publisher/accepted-sources/latest.json'
        accepted=self.evidence(self.accepted,self.tree)
        (self.repository/'file.txt').write_text('preserve dirty primary work\n')
        before=(self.git('rev-parse','HEAD'),self.git('status','--porcelain'),
                self.git('show-ref','--heads'))
        first=source.acquire_project_source(current,'UIF-138',policy,accepted)
        destination=Path(first['source_checkout'])
        self.assertEqual((destination/'file.txt').read_text(),'accepted\n')
        self.assertEqual(first['base'],self.accepted)
        self.assertEqual(first['tree'],self.tree)
        self.assertEqual(first['branch'],'bugfix/owner-policy-uif-138-'+self.accepted[:12])
        self.assertEqual(destination.stat().st_mode & 0o777,0o700)
        self.assertFalse((destination/'.git/objects/info/alternates').exists())
        later_tree=self.git('rev-parse',self.later+'^{tree}')
        later=self.evidence(self.later,later_tree)
        # The authority accessor advances; an existing issue stays on its pin.
        self.assertEqual(source.acquire_project_source(current,'UIF-138',policy,later),first)
        snapshot={str(p):p.read_bytes() for p in current.root.rglob('*') if p.is_file()}
        with patch.object(source,'clone_current_workspace',side_effect=AssertionError('creation helper forbidden')):
            self.assertEqual(source.read_project_source(current.config,'UIF-138',policy),first)
            with self.assertRaisesRegex(AdmissionError,'not_materialized'):
                source.read_project_source(current.config,'UIF-999',policy)
        self.assertEqual({str(p):p.read_bytes() for p in current.root.rglob('*') if p.is_file()},snapshot)
        current.read_only=True
        self.assertEqual(source.acquire_project_source(current,'UIF-138',policy,later),first)
        current.read_only=False
        second=source.acquire_project_source(current,'UIF-139',policy,later)
        self.assertEqual(second['base'],self.later)
        self.assertEqual(current.config['source_head'],self.control)
        self.assertEqual((self.git('rev-parse','HEAD'),self.git('status','--porcelain'),
                          self.git('show-ref','--heads')),before)
        receipt=Path(first['acquisition_ref']['path'])
        receipt.write_text('{}')
        with self.assertRaisesRegex(AdmissionError,'receipt_drift'):
            source.acquire_project_source(current,'UIF-138',policy,later)
        self.assertEqual(receipt.read_text(),'{}')

    def test_evidence_drift_refuses_before_selection_or_git_writes(self):
        current,policy=self.context()
        accepted=self.evidence(self.accepted,self.tree)
        Path(accepted['evidence']['path']).write_text('changed fact')
        before=self.git('show-ref')
        with self.assertRaisesRegex(AdmissionError,'evidence_drift'):
            source.acquire_project_source(current,'UIF-138',policy,accepted)
        self.assertFalse((current.root/'project-sources').exists())
        self.assertEqual(self.git('show-ref'),before)

    def test_unknown_object_fetch_retains_intent_without_network_retry(self):
        current,policy=self.context()
        accepted=self.evidence('d'*40,self.tree)
        original=subprocess.run
        attempts=[]
        def run(command,**kwargs):
            if 'fetch' in command and 'git@github.com:maldous/offmenu.git' in command:
                attempts.append(command)
                raise subprocess.TimeoutExpired(command,90)
            return original(command,**kwargs)
        with patch.object(source.subprocess,'run',side_effect=run):
            with self.assertRaises(subprocess.TimeoutExpired):
                source.acquire_project_source(current,'UIF-138',policy,accepted)
            with self.assertRaisesRegex(AdmissionError,'fetch_requires_reconciliation'):
                source.acquire_project_source(current,'UIF-138',policy,accepted)
            with self.assertRaisesRegex(AdmissionError,'not_materialized'):
                source.read_project_source(current.config,'UIF-138',policy)
        self.assertEqual(len(attempts),1)
        self.assertFalse(list(current.root.rglob('acquisition.json')))


if __name__ == '__main__':
    unittest.main()
