"""Finite integration decisions for the authenticated cloud connector owner.

The model/coding child never supplies authority. The publisher obtains GitHub
and Linear observations through its existing authenticated connectors, and
relays only the typed action returned here. No credentials or API grants live
in this module. Normal GitHub protection applies; no review approval is emitted.
"""
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import time
from typing import TypedDict
from uuid import UUID

from .engine import atomic, DeliveryError

# Initial policy digest only. Exact authorized source and evidence stay in the
# owner's immutable adoption record, never in a self-referential source hash.
INITIAL_CONDITIONAL_POLICY_SHA256 = '642a8ae29791f7b538f542d389270569f800dee3d5f9d4317638ebb8a3b8fb56'
FOO_LOCAL_POLICY_SHA256 = 'd357ec912efcd93b0d00a3e0f123e7aa3575d02abca71dc110c45b5ddc0d60c0'
FOO_LOCAL_POLICY_SOURCE_HEAD = 'c74c8751147fce4f7d196b1919486accd5fc0da4'
FOO_LOCAL_POLICY_SOURCE_TREE = 'b5807ea098e7c384f78ab2ea815ae216fffa07ca'


def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def read_claim(path, root):
    """Read ownership without following symlinks or accepting partial pointers."""
    try:
        if path.is_symlink():
            raise ValueError('symlink claim')
        claim = json.loads(path.read_text())
        if set(claim) != {'binding_sha256','directory','owner'}:
            raise ValueError('claim fields')
        directory = Path(claim['directory'])
        if (not directory.is_absolute() or directory == root
            or not directory.is_relative_to(root) or directory.resolve() != directory
            or any(p.is_symlink() for p in (directory,*directory.parents))):
            raise ValueError('claim directory')
        binding_path = directory/'binding.json'
        if binding_path.is_symlink():
            raise ValueError('symlink binding')
        binding = json.loads(binding_path.read_text())
        if claim != dict(binding_sha256=fingerprint(binding),directory=str(directory),owner=binding['owner']):
            raise ValueError('claim binding')
        return claim
    except (OSError,ValueError,KeyError,TypeError) as exc:
        raise DeliveryError('Invalid integration claim') from exc


def claim_releasable(state):
    """Same repository ownership rule for claim acquisition and read-only view."""
    if (state.get('merge_effect') in ('pending','unknown')
        or state.get('publication', {}).get('effect') in ('pending','unknown')
        or state.get('release_effect') in ('pending','unknown')
        or state.get('tag_effect') in ('pending','unknown')):
        return False
    safe_repair = state['status']=='repair-required' and (not state.get('qualification_sha256')
        or (state.get('canonical_effect_verified') is True and state.get('merge_commit_sha')))
    metadata_only = state.get('merge_effect')=='verified' and state.get('merge_commit_sha')
    return bool(safe_repair or metadata_only or state['status'] in (
        'prepared','awaiting-independent-review','awaiting-validation','awaiting-fresh-observation',
        'awaiting-mergeability','stale-candidate','disabled','accepted','cancelled','release-verified'))


class IntegrationState(TypedDict, total=False):
    observation: dict
    result: dict


class Controller:
    def __init__(self,directory,binding,claim_root=None,*,_existing_only=False):
        required = {'version','repository','pr_number','issue_id','owner','head','base','tree',
                    'policy_sha256','capacity_policy_sha256','validation_operation_key','outputs','head_branch'}
        version = binding.get('version')
        merge_only = version == 4 and binding.get('integration_mode') == 'merge-only'
        if version == 4:
            required = required | {'validation_contract'}
        if merge_only:
            required = required | {'integration_mode'}
        if version == 2:
            required = required | {'publication'}
            if 'source_projection' in binding:
                required = required | {'source_projection'}
        allowed = (required,) if merge_only else (required, required | {'project_id', 'full_issue_acceptance_sha256'})
        if (set(binding) not in allowed
            or type(version) is not int or version not in (1, 2, 4)):
            raise DeliveryError('Invalid integration binding')
        valid_pr = (type(binding['pr_number']) is int and binding['pr_number'] > 0) if version in (1, 4) else binding['pr_number'] is None
        if (binding['repository'] != 'maldous/offmenu' or not valid_pr
            or not binding['owner'] or not binding['outputs']):
            raise DeliveryError('Invalid integration identity')
        if not re.fullmatch(r'(?:feature|bugfix)/[a-z0-9][a-z0-9/-]{0,159}',str(binding['head_branch'])) or binding['head_branch'].endswith('/') or '//' in binding['head_branch']:
            raise DeliveryError('Invalid exact selected branch')
        if merge_only:
            if binding['issue_id'] is not None:
                raise DeliveryError('Merge-only binding requires null issue')
        else:
            try:
                UUID(binding['issue_id'])
            except (TypeError, ValueError, AttributeError) as exc:
                raise DeliveryError('Invalid integration issue') from exc
        if 'project_id' in binding:
            try:
                if str(UUID(binding['project_id'])) != binding['project_id']:
                    raise ValueError('noncanonical project')
            except (ValueError, TypeError, AttributeError) as exc:
                raise DeliveryError('Invalid integration project') from exc
            if (not isinstance(binding['full_issue_acceptance_sha256'], str)
                or not re.fullmatch('[0-9a-f]{64}', binding['full_issue_acceptance_sha256'])):
                raise DeliveryError('Invalid full issue acceptance pin')
        for key in ('head','base','tree','policy_sha256','capacity_policy_sha256','validation_operation_key'):
            if not re.fullmatch('[0-9a-f]{'+str(40 if key in ('head','base','tree') else 64)+'}',binding[key]):
                raise DeliveryError('Invalid '+key)
        if version == 2:
            publication = binding['publication']
            if (not isinstance(publication, dict)
                or set(publication) != {'plan_sha256', 'qualification_sha256'}
                or any(not re.fullmatch('[0-9a-f]{64}', str(v)) for v in publication.values())):
                raise DeliveryError('Invalid publication binding')
            if 'source_projection' in binding:
                from .identity_source_projection import validate_projection
                validate_projection(binding['source_projection'], binding)
        if version == 4:
            self._validate_contract(binding)
        self._bind_state(directory, binding, claim_root, existing_only=_existing_only)

    @staticmethod
    def _validate_contract(binding):
        """Version 4 is a new existing-PR contract, never a v1/v2 reinterpretation."""
        c = binding['validation_contract']
        keys = {'version', 'route', 'implementation_actors', 'source_paths',
                'receipt_sha256', 'scope_review_sha256', 'policy_adoption_sha256'}
        if (not isinstance(c, dict) or set(c) != keys or type(c['version']) is not int
            or c['version'] != 1 or c['route'] not in ('windmill', 'independent-cloud', 'foo-local')
            or not isinstance(c['implementation_actors'], list) or not c['implementation_actors']
            or not all(isinstance(a, str) and a for a in c['implementation_actors'])
            or c['implementation_actors'] != sorted(set(c['implementation_actors']))
            or not Controller._source_paths(c['source_paths'])
            or any(not re.fullmatch('[0-9a-f]{64}', str(c[k]))
                   for k in ('receipt_sha256', 'policy_adoption_sha256'))
            or (c['route'] in ('independent-cloud', 'foo-local') and
                not re.fullmatch('[0-9a-f]{64}', str(c['scope_review_sha256'])))
            or (c['route'] == 'windmill' and c['scope_review_sha256'] is not None)
            or not isinstance(binding['outputs'], dict)
            or not Controller._source_paths(sorted(binding['outputs']))
            or any(not re.fullmatch('[0-9a-f]{64}', str(v)) for v in binding['outputs'].values())):
            raise DeliveryError('Invalid conditional validation contract')

    @staticmethod
    def _source_paths(paths):
        return (isinstance(paths, list) and bool(paths)
                and all(isinstance(p, str) and p and not p.startswith('/')
                        and '\\' not in p and not any(ord(c) < 32 for c in p)
                        and not any(v in ('', '.', '..', '.git') for v in p.split('/'))
                        for p in paths) and paths == sorted(set(paths)))

    def validation_qualified(self, snapshot):
        """Consume owner-observed evidence; hashes bind bytes, not authority.

        The authenticated owner independently obtains the original receipts,
        canonical diff and adopted policy. Coding-child JSON is not an observer.
        No validator or receipt-supplied command is executed by this consumer.
        """
        b, v = self.binding, snapshot.get('validation', {})
        raw_receipt = raw_request = complete = None
        if b['version'] == 4 and b['validation_contract']['route'] == 'foo-local':
            raw_receipt, raw_request, complete = v, snapshot.get('validation_request'), snapshot.get('validation_complete')
            identity = raw_receipt.get('identity') if isinstance(raw_receipt, dict) else None
            identity_keys = {'repository', 'issue_id', 'branch', 'head', 'base', 'tree',
                             'paths', 'public_branch', 'run_id'}
            request_keys = {'version', 'identity', 'operation_key', 'route', 'executor_actor',
                            'policy_sha256', 'capacity_policy_sha256', 'implementation_actors',
                            'authority_sha256'}
            receipt_keys = {'version', 'identity', 'operation_key', 'status', 'outputs',
                            'policy_sha256', 'capacity_policy_sha256', 'route', 'child_tree_gone',
                            'reconcile_required', 'independent', 'executor_actor',
                            'environment_sha256', 'dependencies_sha256', 'source_clone_after_clean',
                            'request_sha256', 'checks', 'versions'}
            if (not isinstance(raw_request, dict) or not isinstance(complete, dict)
                    or not isinstance(raw_receipt, dict) or not isinstance(identity, dict)
                    or set(identity) != identity_keys or set(raw_request) != request_keys
                    or set(raw_receipt) != receipt_keys
                    or set(complete) != {'receipt_sha256', 'request_sha256'}
                    or fingerprint(raw_receipt) != complete.get('receipt_sha256')
                    or fingerprint(raw_request) != complete.get('request_sha256')
                    or raw_receipt.get('version') != 'offmenu-local-validation/v1'
                    or raw_request.get('version') != 'offmenu-local-request/v1'
                    or raw_request.get('identity') != identity
                    or raw_receipt.get('request_sha256') != fingerprint(raw_request)
                    or raw_request.get('route') != 'foo-local'
                    or not re.fullmatch('[0-9a-f]{64}', str(raw_request.get('authority_sha256')))
                    or identity.get('repository') != b['repository'] or identity.get('issue_id') != b['issue_id']
                    or identity.get('branch') != b['head_branch'] or identity.get('head') != b['head']
                    or identity.get('base') != b['base'] or identity.get('tree') != b['tree']
                    or identity.get('paths') != b['validation_contract']['source_paths']
                    or not all(isinstance(identity.get(key), str) and identity[key]
                               for key in ('public_branch', 'run_id'))):
                return False
            v = {**raw_receipt, 'head': identity.get('head'), 'base': identity.get('base'),
                 'tree': identity.get('tree'), 'branch': identity.get('branch'),
                 'repository': identity.get('repository'), 'source_paths': identity.get('paths')}
        source = b.get('source_projection', {}).get('source', b)
        if (not isinstance(v, dict) or v.get('operation_key') != b['validation_operation_key']
            or v.get('status') != 'succeeded' or v.get('head') != source['head']
            or v.get('base') != source['base'] or v.get('outputs') != b['outputs']
            or v.get('capacity_policy_sha256') != b['capacity_policy_sha256']
            or v.get('child_tree_gone') is not True or v.get('reconcile_required') is not False):
            return False
        if b['version'] != 4:
            # Existing unlabelled Windmill receipts remain readable. A new route
            # cannot be smuggled through the historical, less detailed schema.
            return v.get('route', 'windmill') == 'windmill'
        c = b['validation_contract']
        policy, adoption = snapshot.get('integration_policy'), snapshot.get('policy_adoption')
        if (not isinstance(policy, dict) or not isinstance(adoption, dict)
            or fingerprint(policy) != b['policy_sha256']
            or type(policy.get('version')) is not int or policy['version'] != 2
            or policy.get('repository') != b['repository'] or policy.get('base_branch') != 'develop'
            or policy.get('enabled') is not True
            or any(policy.get(k) is not False for k in ('actions_execution', 'main_promotion',
                                                        'production_deployment', 'legacy_workers_resume'))
            or policy.get('validation_routes') != {
                'default': 'windmill', 'independently_reviewed_foo_independent': 'independent-cloud',
                'independently_reviewed_foo_local_synthetic_web': 'foo-local'}
            or any(policy.get(k) is not True for k in (
                'require_independent_exact_head_review', 'require_normal_github_protection',
                'require_canonical_merge_readback', 'require_prior_policy_adoption'))
            or fingerprint(adoption) != c['policy_adoption_sha256']
            or adoption.get('kind') != 'integration-policy-adoption-v1'
            or adoption.get('decision') != 'adopted' or adoption.get('owner') != b['owner']
            or adoption.get('policy_sha256') != b['policy_sha256']
            or not re.fullmatch('[0-9a-f]{40}', str(adoption.get('policy_source_head')))
            or adoption['policy_source_head'] == b['head']
            or not adoption.get('independent_review_evidence_id')
            or not self._adoption_verified(adoption, c['route'] == 'foo-local')
            or snapshot.get('accepted_policy_at_base_sha256') != b['policy_sha256']
            or snapshot.get('changed_paths') != c['source_paths']
            or snapshot.get('implementation_actors') != c['implementation_actors']
            or (fingerprint(raw_receipt) if raw_receipt is not None else fingerprint(v)) != c['receipt_sha256']
            or v.get('route') != c['route'] or v.get('repository') != b['repository']
            or v.get('branch') != b['head_branch'] or v.get('tree') != b['tree']
            or v.get('source_paths') != c['source_paths'] or v.get('policy_sha256') != b['policy_sha256']
            or (c['route'] != 'foo-local' and v.get('validator_revision') != b['base'])
            or (c['route'] == 'foo-local' and v.get('source_clone_after_clean') is not True)
            or v.get('independent') is not True
            # The strict local wire receipt is bound by its separate request and
            # completion records; unlike the legacy/cloud envelope it carries
            # no free-form evidence identifier.
            or (c['route'] != 'foo-local' and not v.get('evidence_id'))
            or not isinstance(v.get('executor_actor'), str) or not v['executor_actor']
            or v['executor_actor'] in c['implementation_actors']
            or any(not re.fullmatch('[0-9a-f]{64}', str(v.get(k)))
                   for k in ('environment_sha256', 'dependencies_sha256'))):
            return False
        checks = v.get('checks')
        if (not isinstance(checks, list) or not checks or not all(isinstance(x, dict) for x in checks)
            or not any(x.get('required') is True for x in checks)):
            return False
        for check in checks:
            if (not isinstance(check.get('id'), str) or not check['id']
                or type(check.get('required')) is not bool
                or not isinstance(check.get('argv'), list) or not check['argv']
                or not all(isinstance(a, str) and a for a in check['argv'])
                or not re.fullmatch('[0-9a-f]{64}', str(check.get('log_sha256')))):
                return False
            passed = (check.get('status') == 'succeeded' and type(check.get('exit_code')) is int
                      and check['exit_code'] == 0 and check.get('skipped') is False)
            optional_skip = (check['required'] is False and check.get('status') == 'skipped'
                             and check.get('exit_code') is None and check.get('skipped') is True)
            if not (passed or optional_skip):
                return False
        if len({x['id'] for x in checks}) != len(checks):
            return False
        review = snapshot.get('review', {})
        if (not self._independent_reviewer(review, c['implementation_actors'])
            or review.get('validation_receipt_sha256') != c['receipt_sha256']):
            return False
        if c['route'] == 'windmill':
            return isinstance(v.get('windmill_job_id'), str) and bool(v['windmill_job_id'])
        scope = snapshot.get('scope_review')
        if c['route'] == 'foo-local':
            expected_checks = [
                ('source-0', ['npm', 'ci', '--ignore-scripts', '--no-audit', '--no-fund']),
                ('source-1', ['npm', 'test']),
            ]
            expected_versions = {'node': 'v24.22.3', 'npm': '11.19.1'}
            return (isinstance(scope, dict) and fingerprint(scope) == c['scope_review_sha256']
                    and scope.get('kind') == 'foo-local-synthetic-web-scope-review-v1'
                    and scope.get('classification') == 'foo-local-synthetic-web'
                    and scope.get('repository') == b['repository'] and scope.get('head') == b['head']
                    and scope.get('base') == b['base'] and scope.get('tree') == b['tree']
                    and scope.get('source_paths') == c['source_paths']
                    and scope.get('independent') is True and scope.get('verdict') == 'accept'
                    and scope.get('findings') == [] and bool(scope.get('evidence_id'))
                    and bool(scope.get('rationale')) and self._independent_reviewer(scope, c['implementation_actors'])
                    and review.get('scope_review_sha256') == c['scope_review_sha256']
                    and review.get('validation_receipt_sha256') == c['receipt_sha256']
                    and re.fullmatch('[0-9a-f]{64}', str(v.get('request_sha256')))
                    and scope.get('request_sha256') == v.get('request_sha256')
                    and raw_request.get('identity') == raw_receipt.get('identity')
                    and raw_request.get('operation_key') == raw_receipt.get('operation_key')
                    and raw_request.get('executor_actor') == raw_receipt.get('executor_actor')
                    and raw_request.get('policy_sha256') == raw_receipt.get('policy_sha256')
                    and raw_request.get('capacity_policy_sha256') == raw_receipt.get('capacity_policy_sha256')
                    and raw_request.get('implementation_actors') == c['implementation_actors']
                    # The only foo-local writer emits precisely these successful,
                    # required commands and pinned toolchain values.  Do not let
                    # the general optional-check rule weaken its wire contract.
                    and [(x.get('id'), x.get('argv')) for x in checks] == expected_checks
                    and all(x.get('required') is True and x.get('status') == 'succeeded'
                            and type(x.get('exit_code')) is int and x['exit_code'] == 0
                            and x.get('skipped') is False for x in checks)
                    and v.get('versions') == expected_versions)
        return (isinstance(scope, dict) and fingerprint(scope) == c['scope_review_sha256']
                and scope.get('kind') == 'foo-independence-review-v1'
                and scope.get('classification') == 'foo-independent'
                and scope.get('repository') == b['repository'] and scope.get('head') == b['head']
                and scope.get('base') == b['base'] and scope.get('tree') == b['tree']
                and scope.get('source_paths') == c['source_paths']
                and scope.get('independent') is True and scope.get('verdict') == 'accept'
                and scope.get('findings') == [] and bool(scope.get('evidence_id'))
                and self._independent_reviewer(scope, c['implementation_actors'])
                and bool(scope.get('rationale'))
                and review.get('scope_review_sha256') == c['scope_review_sha256']
                and review.get('validation_receipt_sha256') == c['receipt_sha256'])

    @staticmethod
    def _adoption_verified(adoption, require_scoped_owner_exception=False):
        previous = adoption.get('previous_policy_sha256')
        evidence = adoption.get('verification')
        if (not re.fullmatch('[0-9a-f]{64}', str(previous))
            or previous == adoption.get('policy_sha256') or not isinstance(evidence, dict)):
            return False
        if require_scoped_owner_exception:
            # The local route is a new policy byte, so it cannot borrow the
            # historical bootstrap or a generic previous-policy receipt.  Its
            # owner-issued record is exact-digest bound and independently
            # source-validated/reviewed before this controller consumes it.
            return (set(adoption) == {'kind', 'decision', 'owner', 'policy_sha256',
                                      'policy_source_head', 'independent_review_evidence_id',
                                      'previous_policy_sha256', 'owner_adoption_authentication_sha256',
                                      'verification'}
                    and adoption.get('policy_sha256') == FOO_LOCAL_POLICY_SHA256
                    and previous == INITIAL_CONDITIONAL_POLICY_SHA256
                    and adoption.get('policy_source_head') == FOO_LOCAL_POLICY_SOURCE_HEAD
                    and re.fullmatch('[0-9a-f]{64}', str(adoption.get('owner_adoption_authentication_sha256')))
                    and set(evidence) == {'kind', 'policy_sha256', 'previous_policy_sha256',
                                          'policy_source_head', 'policy_source_tree',
                                          'independent_policy_review_sha256',
                                          'independent_policy_source_validation_sha256'}
                    and evidence.get('kind') == 'scoped-owner-policy-exception-v1'
                    and evidence.get('policy_sha256') == FOO_LOCAL_POLICY_SHA256
                    and evidence.get('previous_policy_sha256') == INITIAL_CONDITIONAL_POLICY_SHA256
                    and evidence.get('policy_source_head') == FOO_LOCAL_POLICY_SOURCE_HEAD
                    and evidence.get('policy_source_tree') == FOO_LOCAL_POLICY_SOURCE_TREE
                    and all(re.fullmatch('[0-9a-f]{64}', str(evidence.get(key))) for key in (
                        'independent_policy_review_sha256',
                        'independent_policy_source_validation_sha256')))
        if evidence.get('kind') == 'prior-policy':
            return (set(evidence) == {'kind', 'policy_sha256', 'validation_receipt_sha256'}
                    and evidence['policy_sha256'] == previous
                    and bool(re.fullmatch('[0-9a-f]{64}', str(evidence['validation_receipt_sha256']))))
        # The one-time user-authorized bootstrap is not a previous-policy pass.
        # It only adopts the initial v2 policy; future policy bytes cannot reuse it.
        return (set(evidence) == {'kind', 'exception_id', 'policy_sha256', 'policy_source_head',
                                 'authorization_evidence_sha256', 'review_evidence_sha256',
                                 'cloud_validation_receipt_sha256'}
                and evidence.get('kind') == 'one-time-cloud-bootstrap'
                and evidence.get('exception_id') == 'offmenu-conditional-validation-20261111'
                and evidence.get('policy_sha256') == adoption.get('policy_sha256')
                and evidence['policy_sha256'] == INITIAL_CONDITIONAL_POLICY_SHA256
                and evidence.get('policy_source_head') == adoption.get('policy_source_head')
                and all(re.fullmatch('[0-9a-f]{64}', str(evidence.get(k))) for k in (
                    'authorization_evidence_sha256', 'review_evidence_sha256',
                    'cloud_validation_receipt_sha256')))

    @staticmethod
    def _independent_reviewer(review, authors):
        return (isinstance(review, dict) and isinstance(review.get('reviewer'), str)
                and bool(review['reviewer']) and review['reviewer'] not in authors
                and review.get('independent') is True
                and isinstance(review.get('provider'), str) and bool(review['provider'])
                and isinstance(review.get('requested_model'), str) and bool(review['requested_model'])
                and ((review.get('resolution_status') == 'unknown' and review.get('resolved_model') is None)
                     or (review.get('resolution_status') == 'observed'
                         and isinstance(review.get('resolved_model'), str) and bool(review['resolved_model']))))

    def _bind_state(self, directory, binding, claim_root, *, existing_only=False):
        self.directory = Path(directory).absolute()
        self.claim_root = Path(claim_root).absolute() if claim_root else self.directory.parent
        if self.directory == self.claim_root or not self.directory.is_relative_to(self.claim_root):
            raise DeliveryError('Integration state outside repository claim root')
        for part in (self.directory,*self.directory.parents):
            if part.is_symlink():
                raise DeliveryError('Symlink integration state')
        if existing_only:
            if not self.directory.is_dir():
                raise DeliveryError('Missing existing integration state directory')
        else:
            self.directory.mkdir(parents=True,exist_ok=True,mode=0o700)
        self.binding = binding
        self.key = fingerprint(binding)
        path = self.directory/'binding.json'
        if path.exists() and json.loads(path.read_text()) != binding:
            raise DeliveryError('Immutable integration binding conflict')
        if not path.exists():
            if existing_only:
                raise DeliveryError('Missing existing integration binding')
            atomic(path,binding)

    @contextmanager
    def ownership(self):
        readonly = getattr(self,'require_current_claim',False)
        if readonly:
            if not self.claim_root.is_dir():
                raise DeliveryError('Missing existing repository claim root')
        else:
            self.claim_root.mkdir(parents=True,exist_ok=True,mode=0o700)
        fd = os.open(self.claim_root/'repository-owner.lock',os.O_RDWR|os.O_NOFOLLOW|(0 if readonly else os.O_CREAT),0o600)
        try:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            legacy = self.claim_root/'repository-claim.json'
            active = self.claim_root/'active-owner.json'
            path = active if active.exists() or active.is_symlink() else legacy
            old = read_claim(path,self.claim_root) if path.exists() or path.is_symlink() else None
            evidence = self.directory/'repository-claim.json'
            claim = dict(binding_sha256=self.key,directory=str(self.directory),owner=self.binding['owner'])
            if evidence.exists() or evidence.is_symlink():
                if read_claim(evidence,self.claim_root) != claim:
                    raise DeliveryError('Immutable integration claim conflict')
            if readonly:
                if (old != claim or not evidence.exists()
                    or not (self.directory/'state.json').is_file()
                    or (self.directory/'state.json').is_symlink()):
                    raise DeliveryError('Read-only reconciliation requires exact current claim')
                yield  # original journal reconciliation only; never publish a claim
                return
            if old and (old['binding_sha256'] != self.key or old['directory'] != str(self.directory)):
                if evidence.exists() and self.status().get('merge_effect') != 'verified':
                    raise DeliveryError('Superseded transaction cannot reacquire repository ownership')
                previous = Path(old['directory'])
                if not previous.is_relative_to(self.claim_root):
                    raise DeliveryError('Invalid previous integration claim')
                if (previous/'state.json').is_symlink():
                    raise DeliveryError('Symlink previous integration state')
                if not (previous/'state.json').is_file():
                    raise DeliveryError('Claimed previous integration state is missing')
                state = json.loads((previous/'state.json').read_text())
                if not claim_releasable(state):
                    raise DeliveryError('Repository integration outcome must reconcile before another owner')
            state_path = self.directory/'state.json'
            if state_path.is_symlink():
                raise DeliveryError('Symlink integration state')
            if not state_path.exists():
                if evidence.exists() or (old and old['directory'] == str(self.directory)):
                    # Missing historical state is uncertain, never evidence that
                    # an already claimed transaction had no external effects.
                    raise DeliveryError('Claimed integration state is missing')
                # Publish durable prepared state BEFORE any fresh ownership
                # pointer. A status-only preflight can then rotate safely.
                atomic(state_path, self.result('prepared'))
            if not evidence.exists():
                atomic(evidence,claim)
            # Published legacy evidence is never rewritten. Only the active
            # pointer moves, under the original repository-wide owner lock.
            if not legacy.exists() and not legacy.is_symlink():
                atomic(legacy,claim)
            atomic(active,claim)
            yield
        finally:
            os.close(fd)

    def status(self):
        path = self.directory/'state.json'
        return json.loads(path.read_text()) if path.exists() else {'status':'prepared','action':None}

    @property
    def merge_only(self):
        return self.binding.get('version') == 4 and self.binding.get('integration_mode') == 'merge-only'

    def result(self,status,action=None,**extra):
        return {'status':status,'action':action,'binding_sha256':self.key,**extra}

    def decide(self,snapshot, *, _unconsumed=False):
        b = dict(self.binding)
        if b['version'] == 2:
            publication = self.status().get('publication', {})
            if publication.get('effect') != 'verified' or type(publication.get('pr_number')) is not int:
                return self.result('publication-reconciliation-required')
            b['pr_number'] = publication['pr_number']
        prior = self.status()
        if self.merge_only and (any(k in snapshot for k in ('linear', 'full_issue_acceptance'))
            or prior.get('status') == 'accepted' or prior.get('linear_effect')
            or (prior.get('action') or {}).get('kind') == 'update-linear'):
            return self.result('quarantined', reason='merge-only-linear-metadata')
        if prior['status'] == 'accepted':
            return prior
        # Observation time is issued by the trusted connector owner, not by a
        # worker report. New source/readback needs a fresh observation, while
        # content-bound review evidence does not expire merely with wall time.
        at = snapshot.get('observed_at')
        if type(at) not in (int,float) or not math.isfinite(at) or at > time.time()+5 or time.time()-at > 60:
            return self.result('awaiting-fresh-observation')
        if snapshot.get('publisher_owner') != b['owner']:
            return self.result('quarantined',reason='publisher-owner-mismatch')
        pr = snapshot.get('github',{})
        if pr.get('repository') != b['repository'] or pr.get('number') != b['pr_number']:
            return self.result('quarantined',reason='wrong-pr')
        if pr.get('merged'):
            if not prior.get('qualification_sha256'):
                return self.result('repair-required',reason='merge-without-admitted-integration-intent')
            commit = snapshot.get('merge_commit',{})
            if not re.fullmatch('[0-9a-f]{40}',str(pr.get('merge_commit_sha',''))):
                return self.result('merged-unverified',reason='awaiting-canonical-merge-id')
            if (commit.get('sha') != pr.get('merge_commit_sha')
                or snapshot.get('develop_contains_merge') is not True):
                return self.result('merged-unverified',reason='awaiting-canonical-commit-and-develop-ancestry')
            merge_tree = b.get('source_projection', {}).get('merge_tree', b['tree'])
            if (commit.get('parents') != [b['base'],b['head']] or commit.get('tree') != merge_tree):
                return self.result('repair-required',reason='merged-tree-or-parent-readback-mismatch',
                    merge_commit_sha=commit['sha'],canonical_effect_verified=True,merge_effect='verified',
                    action={'kind':'prepare-corrective-candidate','repository':b['repository'],
                            'merge_commit_sha':pr.get('merge_commit_sha'),'force':False})
            def merged_result(status,action=None,**extra):
                return self.result(status,action,merge_effect='verified',merge_commit_sha=commit['sha'],**extra)
            if self.merge_only:
                return merged_result('merge-verified', reason='merge-only-no-issue')
            linear = snapshot.get('linear',{})
            project = b.get('project_id')
            if not project:
                return merged_result('merge-verified',reason='full-issue-project-and-acceptance-unbound')
            if linear.get('id') != b['issue_id'] or linear.get('project_id') != project:
                return merged_result('merge-verified',reason='awaiting-linear-readback')
            acceptance = snapshot.get('full_issue_acceptance')
            if (not isinstance(acceptance, dict)
                or set(acceptance) != {'version', 'issue_id', 'project_id', 'owner', 'decision', 'scope', 'evidence_id'}
                or type(acceptance['version']) is not int or acceptance['version'] != 1
                or acceptance['issue_id'] != b['issue_id'] or acceptance['project_id'] != project
                or acceptance['owner'] != b['owner'] or acceptance['decision'] != 'accepted'
                or acceptance['scope'] != 'full-issue' or not isinstance(acceptance['evidence_id'], str)
                or not acceptance['evidence_id'].strip()
                or fingerprint(acceptance) != b['full_issue_acceptance_sha256']):
                return merged_result('merge-verified',reason='full-issue-acceptance-unqualified')
            if linear.get('state') == 'Done':
                return merged_result('accepted',tree=commit['tree'])
            if snapshot.get('cancel_requested'):
                return merged_result('merge-verified',reason='cancelled-after-confirmed-merge-no-new-metadata-mutation')
            if prior.get('linear_exhausted'):
                return merged_result('metadata-repair-required')
            if prior.get('linear_effect')=='refused':
                return merged_result('authority-refused',refused_kind='linear')
            retries = prior.get('linear_retry_count',0)
            if prior.get('linear_effect') in ('pending','unknown'):
                if at-prior.get('linear_requested_at',at) < 10:
                    return merged_result('linear-reconciliation-required')
                if retries >= 2:
                    return merged_result('metadata-repair-required',linear_exhausted=True)
                retries += 1
            return merged_result('linear-intent',linear_effect='pending',action={
                'kind':'update-linear','issue_id':b['issue_id'],'state':'Done',
                'merge_commit_sha':commit['sha'],'validation_operation_key':b['validation_operation_key']},
                linear_retry_count=retries,linear_requested_at=time.time())
        if prior.get('merge_effect') in ('pending','unknown'):
            # An open PR after an uncertain request is not proof of nonexecution.
            # The API owner must reconcile that immutable action explicitly.
            if not (_unconsumed and prior.get('status') == 'merge-intent'
                    and prior.get('merge_effect') == 'pending' and not prior.get('helper_consumed')
                    and b['version'] == 2):
                return self.result('reconciliation-required')
        if snapshot.get('cancel_requested'):
            return self.result('cancelled')
        if prior.get('merge_effect')=='refused':
            return self.result('authority-refused',refused_kind='merge')
        if prior['status']=='repair-required':
            return prior
        if (pr.get('state') != 'open' or pr.get('draft') is not False
            or pr.get('head') != b['head'] or pr.get('base') != b['base']
            or pr.get('head_branch') != b['head_branch']
            or pr.get('base_branch') != 'develop'):
            return self.result('stale-candidate')
        if pr.get('mergeable') is not True:
            return self.result('awaiting-mergeability')
        if (snapshot.get('policy_sha256') != b['policy_sha256']
            or snapshot.get('capacity_policy_sha256') != b['capacity_policy_sha256']):
            return self.result('quarantined',reason='policy-drift')
        validation = snapshot.get('validation',{})
        source = b.get('source_projection', {}).get('source', b)
        if not self.validation_qualified(snapshot):
            return self.result('awaiting-validation')
        review = snapshot.get('review',{})
        if (review.get('head') != source['head'] or review.get('base') != source['base']
            or review.get('independent') is not True or not review.get('evidence_id')):
            return self.result('awaiting-independent-review')
        if review.get('findings') or snapshot.get('unresolved_findings'):
            return self.result('repair-required',reason='independent-review-findings',
                action={'kind':'repair','head':b['head'],'review_evidence_id':review['evidence_id']})
        if review.get('verdict') != 'accept':
            return self.result('awaiting-independent-review')
        if (snapshot.get('source_tree') != b['tree'] or snapshot.get('source_clean') is not True
            or snapshot.get('publication_triggers_actions') is not False):
            return self.result('quarantined',reason='source-or-trigger-mismatch')
        if snapshot.get('automatic_integration_enabled') is not True:
            return self.result('disabled')
        return self.result('merge-intent',merge_effect='pending',qualification_sha256=fingerprint({
            'validation':validation,'review':review,'tree':b['tree'],'policy':b['policy_sha256']}),
            action={'kind':'merge-pr','repository':b['repository'],
            'pr_number':b['pr_number'],'expected_head_sha':b['head'],'expected_head_branch':b['head_branch'],
            'expected_base_sha':b['base'],'merge_method':'merge','bypass_protection':False,
            'operation_key':fingerprint({'binding':self.key,'action':'merge'})})

    def run(self,observation):
        from langgraph.graph import StateGraph, START, END
        from langgraph.checkpoint.sqlite import SqliteSaver
        os.environ['LANGCHAIN_TRACING_V2'] = 'false'
        os.environ['LANGSMITH_TRACING'] = 'false'
        with self.ownership():
            graph = StateGraph(IntegrationState)
            graph.add_node('decide',lambda state:{'result':self.decide(state['observation'])})
            def persist(state):
                # Durable intent exists before the API gateway receives action.
                previous = self.status()
                for field in ('qualification_sha256','authority_receipts','linear_retry_count','linear_requested_at','merge_effect','linear_effect','linear_exhausted','merge_commit_sha','canonical_effect_verified','publication','helper_consumed'):
                    if field in previous:
                        state['result'].setdefault(field,previous[field])
                atomic(self.directory/'state.json',state['result'])
                return state
            graph.add_node('persist',persist)
            graph.add_edge(START,'decide');graph.add_edge('decide','persist');graph.add_edge('persist',END)
            with SqliteSaver.from_conn_string(str(self.directory/'graph.sqlite')) as saver:
                result = graph.compile(checkpointer=saver).invoke({'observation':observation},
                    {'configurable':{'thread_id':self.key},'recursion_limit':8})
            return result['result']

    def pending_unconsumed(self, observation):
        """Requalify the SAME unconsumed intent without changing its checkpoint.

        Only the fixed original-native publisher path calls this under its
        sealed admission. Consumption remains the existing before-HTTP guard.
        """
        with self.ownership():
            prior = self.status()
            if (prior.get('status') != 'merge-intent' or prior.get('merge_effect') != 'pending'
                or prior.get('helper_consumed') or self.binding['version'] != 2):
                raise DeliveryError('No unconsumed pending native intent')
            fresh = self.decide(observation, _unconsumed=True)
            if (fresh.get('status') != 'merge-intent' or any(fresh.get(k) != prior.get(k)
                    for k in ('binding_sha256','qualification_sha256','action','merge_effect'))):
                raise DeliveryError('Pending native intent no longer qualifies')
            return prior

    def record_api_outcome(self,kind,outcome):
        if self.merge_only and kind == 'linear':
            raise DeliveryError('Merge-only integration forbids Linear outcomes')
        with self.ownership():
            current = self.status()
            if kind not in ('merge','linear') or current.get(kind+'_effect') != 'pending':
                raise DeliveryError('No matching durable API intent')
            if outcome == 'not-issued':
                current.update(status='stale-candidate' if kind=='merge' else 'merge-verified',action=None)
                current[kind+'_effect']='not-issued'
            elif outcome == 'refused':
                current.update(status='authority-refused',action=None,refused_kind=kind)
                current[kind+'_effect']='refused'
            elif outcome in ('uncertain','succeeded'):
                # Even API success requires canonical commit/ref or Linear
                # readback. Never repeat the mutation to recover metadata.
                current.update(status='merge-unknown' if kind=='merge' else 'linear-unknown',action=None)
                current[kind+'_effect']='unknown'
            else:
                raise DeliveryError('Invalid API outcome')
            atomic(self.directory/'state.json',current)
            return current

    def reauthorize_known_refusal(self,authority_receipt_sha256):
        with self.ownership():
            current = self.status()
            used = current.get('authority_receipts',[])
            if self.merge_only and current.get('refused_kind') == 'linear':
                raise DeliveryError('Merge-only integration forbids Linear reauthorization')
            if (current['status'] != 'authority-refused'
                or not re.fullmatch('[0-9a-f]{64}',str(authority_receipt_sha256))
                or authority_receipt_sha256 in used):
                raise DeliveryError('A new trusted authority receipt and known refusal are required')
            current[current['refused_kind']+'_effect']='not-issued'
            current.update(status='prepared',action=None,
                           authority_receipts=[*used,authority_receipt_sha256])
            atomic(self.directory/'state.json',current)
            return current


    def _publication_checkpoint(self, state):
        """Use the original graph/checkpoint and state file, never a side ledger."""
        from langgraph.graph import StateGraph, START, END
        from langgraph.checkpoint.sqlite import SqliteSaver
        os.environ['LANGCHAIN_TRACING_V2'] = 'false'
        os.environ['LANGSMITH_TRACING'] = 'false'
        graph = StateGraph(IntegrationState)
        def persist(_):
            atomic(self.directory/'state.json', state)
            return {'result': state}
        graph.add_node('persist-publication', persist)
        graph.add_edge(START, 'persist-publication')
        graph.add_edge('persist-publication', END)
        with SqliteSaver.from_conn_string(str(self.directory/'graph.sqlite')) as saver:
            return graph.compile(checkpointer=saver).invoke({},
                {'configurable': {'thread_id': self.key}, 'recursion_limit': 4})['result']

    def prepare_publication(self, plan, snapshot, *, source_repository=None):
        """Authenticated owner admission; no fabricated PR or merge qualification.

        The fixed helper pins the immutable binding and this entire owner-issued
        source qualification in protected configuration. JSON from coding children
        is never an authenticated invocation of this method.
        """
        with self.ownership():
            b = self.binding
            if b['version'] != 2:
                raise DeliveryError('Publication requires version 2 binding')
            pins = b['publication']
            if fingerprint(plan) != pins['plan_sha256'] or fingerprint(snapshot) != pins['qualification_sha256']:
                raise DeliveryError('Publication admission pin mismatch')
            if 'source_projection' in b:
                from .identity_source_projection import qualify_projection
                if source_repository is None:
                    raise DeliveryError('Identity projection requires protected publisher workspace')
                qualify_projection(source_repository, b['source_projection'], b)
            validation, review = snapshot.get('validation', {}), snapshot.get('review', {})
            source = b.get('source_projection', {}).get('source', b)
            if (snapshot.get('publisher_owner') != b['owner'] or snapshot.get('cancel_requested')
                or snapshot.get('policy_sha256') != b['policy_sha256']
                or snapshot.get('capacity_policy_sha256') != b['capacity_policy_sha256']
                or not self.validation_qualified(snapshot)
                or validation.get('operation_key') != b['validation_operation_key']
                or validation.get('status') != 'succeeded' or validation.get('head') != source['head']
                or validation.get('base') != source['base'] or validation.get('outputs') != b['outputs']
                or validation.get('capacity_policy_sha256') != b['capacity_policy_sha256']
                or validation.get('child_tree_gone') is not True
                or validation.get('reconcile_required') is not False
                or review.get('head') != source['head'] or review.get('base') != source['base']
                or review.get('independent') is not True or not review.get('evidence_id')
                or review.get('verdict') != 'accept' or review.get('findings') != []
                or snapshot.get('unresolved_findings') != []
                or snapshot.get('source_tree') != b['tree'] or snapshot.get('source_clean') is not True
                or snapshot.get('publication_triggers_actions') is not False):
                raise DeliveryError('Unqualified publication evidence')
            current = self.status()
            if current.get('publication'):
                return current
            if current['status'] != 'prepared' or current.get('merge_effect'):
                raise DeliveryError('Existing integration state cannot become publication')
            current.update(status='publication-ready', publication={
                'plan_sha256': pins['plan_sha256'], 'qualification_sha256': pins['qualification_sha256'],
                'next': 0, 'effect': 'ready', 'action': None, 'pr_number': None})
            return self._publication_checkpoint(current)

    def publication_intent(self, index, action):
        """Persist exact typed request before the fixed helper can consume it."""
        with self.ownership():
            current = self.status()
            pub = current.get('publication', {})
            if (self.binding['version'] != 2 or type(index) is not int or index != pub.get('next')
                or pub.get('effect') != 'ready' or not isinstance(action, dict)
                or action.get('kind') not in ('blob', 'tree', 'commit', 'ref', 'create-pr', 'update-pr')):
                raise DeliveryError('Publication intent is not ready')
            pub.update(effect='pending', action=action, intent_sha256=fingerprint(action))
            current.update(status='publication-intent', action=None)
            return self._publication_checkpoint(current)

    def consume_publisher_intent(self, expected_binding, intent, plan=None, *, protected_uif=None):
        """Reserve once under repository-owner.lock BEFORE HTTP; crash stays held.

        Protected helper admission pins expected_binding out of band. A matching
        active claim, exact durable action, plan/evidence and fresh source checks
        are required; UID alone is never sufficient. Normal callers cannot select
        this method, binding or plan through argv/stdin/config callbacks.
        """
        with self.ownership():
            current = self.status()
            if expected_binding != self.key:
                raise DeliveryError('Publisher binding mismatch')
            active = read_claim(self.claim_root/'active-owner.json', self.claim_root)
            if active['binding_sha256'] != self.key or current.get('binding_sha256', self.key) != self.key:
                raise DeliveryError('Publisher active claim mismatch')
            if intent.get('kind') == 'merge-pr':
                action = current.get('action')
                if (current.get('merge_effect') != 'pending' or not current.get('qualification_sha256')
                    or not action or action.get('kind') != 'merge-pr'
                    or intent != dict(kind='merge-pr', repository=action['repository'],
                        pr_number=action['pr_number'], expected_head_sha=action['expected_head_sha'],
                        expected_base_sha=action['expected_base_sha'],
                        expected_head_branch=action['expected_head_branch'], merge_method='merge',
                        intent_sha256=fingerprint(action))
                    or current.get('helper_consumed') == fingerprint(action)):
                    raise DeliveryError('No unconsumed durable merge intent')
                current['helper_consumed'] = fingerprint(action)
            else:
                pub = current.get('publication', {})
                if (self.binding['version'] != 2 or plan is None
                    or fingerprint(plan) != self.binding['publication']['plan_sha256']
                    or pub.get('qualification_sha256') != self.binding['publication']['qualification_sha256']
                    or pub.get('effect') != 'pending' or intent != pub.get('action')
                    or fingerprint(intent) != pub.get('intent_sha256')):
                    raise DeliveryError('No unconsumed durable publication intent')
                pub['effect'] = 'unknown'
                current['status'] = 'publication-reconciliation-required'
            if protected_uif is not None:
                from native_publication_outcome_join import ProtectedUIFPublicationConsume
                if type(protected_uif) is not ProtectedUIFPublicationConsume:
                    raise DeliveryError('Expected private UIF publication resolver')
                protected_uif.check(self)
            self._publication_checkpoint(current)
            return True

    def reconcile_publication(self, index, action, canonical, final=False):
        """Only fixed helper canonical GET readback, never a caller success flag.

        Normal helper validates canonical response against exact admitted objects,
        ref/head/base/metadata before entering this trusted seam. An absent PR or
        ref after a lost reply does NOT grant another mutation.
        """
        with self.ownership():
            current = self.status()
            pub = current.get('publication', {})
            if (self.binding['version'] != 2 or pub.get('effect') not in ('pending','unknown')
                or pub.get('next') != index or pub.get('action') != action
                or canonical != fingerprint(action)):
                raise DeliveryError('Publication canonical readback mismatch')
            if action['kind'] == 'create-pr':
                # The number is set by freeze_publication_pr after canonical GET;
                # never allocated by the candidate binding or a create reply.
                if not pub.get('pr_number'):
                    raise DeliveryError('Canonical PR number is not frozen')
            pub.update(next=index+1, effect='verified' if final else 'ready', action=None)
            current.update(status='publication-verified' if final else 'publication-ready')
            return self._publication_checkpoint(current)

    def freeze_publication_pr(self, index, action, number):
        with self.ownership():
            current = self.status()
            pub = current.get('publication', {})
            if (pub.get('effect') not in ('pending','unknown') or pub.get('next') != index
                or pub.get('action') != action or action.get('kind') != 'create-pr'
                or type(number) is not int or number < 1
                or pub.get('pr_number') not in (None, number)):
                raise DeliveryError('Canonical PR binding conflict')
            pub['pr_number'] = number
            return self._publication_checkpoint(current)


class ReleaseController(Controller):
    """Separate owner-admitted main promotion; no coding or issue completion.

    The protected binding pins the reviewed aggregator qualification. Its schema
    remains owned by the release component; this controller binds that exact
    accepted result rather than reimplementing the profile evidence reader.
    """
    def __init__(self, directory, binding, claim_root=None, *, _existing_only=False):
        from native_harness_contract import validate_release_candidate, fingerprint as native_fingerprint
        required = {'version','kind','repository','owner','candidate','policy','qualification',
                    'authority','pr_number','main_base','tag','issue_id','project_id'}
        if (set(binding) != required or type(binding['version']) is not int or binding['version'] != 3
            or binding['kind'] != 'release-promotion-v1'
            or binding['repository'] != 'maldous/offmenu'
            or not isinstance(binding['owner'], str) or not binding['owner']
            or type(binding['pr_number']) is not int or binding['pr_number'] <= 0
            or not re.fullmatch('[0-9a-f]{40}', str(binding['main_base']))
            or not re.fullmatch(r'release/[a-z0-9][a-z0-9.-]{0,79}', str(binding['tag']))):
            raise DeliveryError('Invalid release promotion binding')
        candidate = validate_release_candidate(binding['candidate'], binding['policy'])
        candidate_id = native_fingerprint(candidate)
        authority = binding['authority']
        expected = dict(version=1, kind='release-promotion-authority-v1', owner=binding['owner'],
                        issue_id=binding['issue_id'], project_id=binding['project_id'],
                        candidate_sha256=candidate_id,
                        qualification_sha256=native_fingerprint(binding['qualification']),
                        pr_number=binding['pr_number'], main_base=binding['main_base'], tag=binding['tag'])
        if authority != expected:
            raise DeliveryError('Release authority is not bound to exact candidate and qualification')
        for key in ('issue_id','project_id'):
            if str(UUID(binding[key])) != binding[key]:
                raise DeliveryError('Invalid release issue/project identity')
        from release_qualification import validate_qualification
        q = binding['qualification']
        if not isinstance(q, dict) or set(q) != {'summary','plan','results','catalog','evidence_root'}:
            raise DeliveryError('Release qualification inputs required')
        if q['plan'].get('candidate') != candidate:
            raise DeliveryError('Release qualification candidate mismatch')
        validate_qualification(q['summary'], q['plan'], q['results'], binding['policy'],
                               q['catalog'], q['evidence_root'])
        self.candidate_id = candidate_id
        self._bind_state(directory, binding, claim_root, existing_only=_existing_only)

    def run(self, observation):
        with self.ownership():
            current = self.status()
            b, s = self.binding, self.binding['candidate']['source']
            if current['status'] == 'release-verified':
                return current
            def save(status, action=None, **extra):
                current.update(status=status, action=action, binding_sha256=self.key, **extra)
                return self._publication_checkpoint(current)
            at = observation.get('observed_at')
            if (type(at) not in (int, float) or not math.isfinite(at)
                or at > time.time()+5 or time.time()-at > 60):
                return save('awaiting-fresh-observation')
            if observation.get('publisher_owner') != b['owner']:
                return save('quarantined', reason='publisher-owner-mismatch')
            pr = observation.get('github', {})
            if (pr.get('repository') != b['repository'] or pr.get('number') != b['pr_number']
                or pr.get('head') != s['head'] or pr.get('head_branch') != 'release/candidate-'+self.candidate_id
                or pr.get('base_branch') != 'main'):
                return save('stale-candidate')
            # A matching tag is only accepted after canonical promotion readback.
            if pr.get('merged'):
                commit = observation.get('merge_commit', {})
                if (current.get('release_effect') not in ('pending','unknown','verified')
                    or commit.get('sha') != pr.get('merge_commit_sha')
                    or not re.fullmatch('[0-9a-f]{40}', str(commit.get('sha')))
                    or observation.get('main_contains_merge') is not True):
                    return save('release-reconciliation-required')
                if commit.get('parents') != [b['main_base'],s['head']] or commit.get('tree') != s['tree']:
                    return save('release-readback-mismatch', release_effect='unknown')
                current.update(release_effect='verified', merge_commit_sha=commit['sha'])
                tag = observation.get('tag')
                expected = {'ref':'refs/tags/'+b['tag'], 'object':{'type':'commit','sha':commit['sha']}}
                if tag == expected:
                    return save('release-verified', tag_effect='verified')
                if tag is not None:
                    return save('immutable-tag-conflict')
                action = dict(kind='create-release-tag', repository=b['repository'], tag=b['tag'],
                              commit_sha=commit['sha'], candidate_sha256=self.candidate_id,
                              authority_sha256=fingerprint(b['authority']))
                if current.get('tag_effect') == 'unknown':
                    return save('tag-reconciliation-required')
                if current.get('tag_effect') == 'pending':
                    # Pending has never passed consume_release_intent. Preserve
                    # its exact admitted identity across gateway invocations and
                    # transient read failures; unknown remains GET-only above.
                    retained = current.get('tag_intent', current.get('action'))
                    if retained != action:
                        return save('tag-reconciliation-required')
                return save('release-tag-intent', action, tag_effect='pending', tag_intent=action)
            if current.get('release_effect') in ('pending','unknown','verified'):
                return save('release-reconciliation-required')
            if (observation.get('cancel_requested') or pr.get('base') != b['main_base']
                or pr.get('state') != 'open' or pr.get('draft') is not False
                or pr.get('mergeable') is not True or observation.get('tag') is not None):
                return save('release-held')
            if (observation.get('qualification_sha256') != fingerprint(b['qualification'])
                or observation.get('review', {}).get('verdict') != 'accept'
                or observation['review'].get('independent') is not True
                or observation['review'].get('head') != s['head']
                or observation['review'].get('base') != b['main_base']
                or not observation['review'].get('evidence_id')
                or observation['review'].get('findings') != []
                or observation.get('unresolved_findings') != []
                or observation.get('publication_triggers_actions') is not False):
                return save('release-held')
            action = dict(kind='promote-release', repository=b['repository'], pr_number=b['pr_number'],
                          expected_head_sha=s['head'], expected_base_sha=b['main_base'],
                          expected_head_branch='release/candidate-'+self.candidate_id, candidate_sha256=self.candidate_id,
                          authority_sha256=fingerprint(b['authority']), tag=b['tag'])
            return save('release-intent', action, release_effect='pending')

    def consume_release_intent(self, action):
        with self.ownership():
            current = self.status()
            kind = action.get('kind')
            field = {'promote-release':'release_effect','create-release-tag':'tag_effect'}.get(kind)
            if (not field or current.get(field) != 'pending' or current.get('action') != action):
                raise DeliveryError('No matching unconsumed release intent')
            current.update(action=None, status='release-reconciliation-required')
            current[field] = 'unknown'
            self._publication_checkpoint(current)
            return True


def publisher_directory(root, binding):
    """Resume the exact historical transaction; fresh admissions get fresh state."""
    root = Path(root)
    legacy = root/'current'
    path = legacy/'binding.json'
    if legacy.is_symlink() or path.is_symlink():
        raise DeliveryError('Symlink historical publisher binding')
    if path.exists():
        try:
            if not path.is_file() or path.stat().st_size > 1048576:
                raise ValueError('Invalid legacy binding size/type')
            previous = json.loads(path.read_text())
            if previous == binding:
                return legacy
        except (OSError, ValueError) as exc:
            raise DeliveryError('Invalid historical publisher binding') from exc
    return root/('transaction-'+fingerprint(binding))


def publisher_observe(config, root):
    """Read the selected original journal without mkdir, claim writes or init.

    root is fixed by publisher_request; explicit injection is in-process tests
    only. This does not authorize an effect or fabricate a stopped-child fact.
    """
    import stat
    root = Path(root).absolute()
    binding = config['binding']
    if binding['owner'] != config['logicalOwner']:
        raise DeliveryError('Publisher observation owner mismatch')
    directory = publisher_directory(root,binding)
    def record(path):
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or info.st_size > 1048576):
            raise DeliveryError('Invalid publisher journal file')
        return json.loads(path.read_text())
    lock = root/'repository-owner.lock'
    fd = None
    try:
        try:
            fd = os.open(lock,os.O_RDONLY|os.O_NOFOLLOW)
            fcntl.flock(fd,fcntl.LOCK_SH|fcntl.LOCK_NB)
        except FileNotFoundError:
            if any((root/name).exists() or (root/name).is_symlink()
                   for name in ('active-owner.json','repository-claim.json')):
                raise DeliveryError('Missing publisher ownership lock')
        active = root/'active-owner.json'
        legacy = root/'repository-claim.json'
        path = active if active.exists() or active.is_symlink() else legacy
        claim = read_claim(path,root) if path.exists() or path.is_symlink() else None
        selected = bool(claim and claim['binding_sha256'] == fingerprint(binding)
                        and claim['directory'] == str(directory))
        available = not claim or selected
        if claim and not selected:
            available = claim_releasable(record(Path(claim['directory'])/'state.json'))
        if directory.is_symlink() or directory.resolve() != directory:
            raise DeliveryError('Invalid publisher journal directory')
        binding_path = directory/'binding.json'
        if binding_path.exists() or binding_path.is_symlink():
            if record(binding_path) != binding:
                raise DeliveryError('Immutable publisher observation binding mismatch')
        elif directory.exists() and any(directory.iterdir()):
            raise DeliveryError('Missing publisher journal binding')
        evidence = directory/'repository-claim.json'
        claimed = selected or evidence.exists() or evidence.is_symlink()
        if evidence.exists() or evidence.is_symlink():
            expected = dict(binding_sha256=fingerprint(binding),directory=str(directory),owner=binding['owner'])
            if read_claim(evidence,root) != expected:
                raise DeliveryError('Publisher observation claim mismatch')
            if not selected and record(directory/'state.json').get('merge_effect') != 'verified':
                available = False  # superseded transaction cannot reacquire
        state_path = directory/'state.json'
        if state_path.exists() or state_path.is_symlink():
            state = record(state_path)
        elif claimed:
            raise DeliveryError('Claimed publisher observation state is missing')
        else:
            state = dict(status='prepared',action=None,binding_sha256=fingerprint(binding))
        if state.get('binding_sha256',fingerprint(binding)) != fingerprint(binding):
            raise DeliveryError('Publisher journal state binding mismatch')
        return dict(state=state,claim_current=selected,claim_available=bool(available))
    finally:
        if fd is not None:
            os.close(fd)


def publisher_request(config, request):
    """Fixed publisher RPC implementation; config is protected owner admission.

    Test callers may inject synthetic protected configuration. The executable
    entry below obtains it only at the fixed root-owned path, checks identity,
    and never accepts a config/path/key/action selector on the wire.
    """
    return _publisher_transaction_request(config,request,Path('/var/lib/offmenu-publisher/integration'))


def _publisher_transaction_request(config,request,root,*,protected_uif=None):
    # Trusted in-process test seam; no wire/config-selected root or executable.
    pins = {'native_binding_sha256','native_runtime_sha256'}
    if isinstance(request,dict) and pins.intersection(request):
        if (not pins.issubset(request)
            or request['native_binding_sha256'] != fingerprint(config['binding'])
            or request['native_runtime_sha256'] != fingerprint(config['snapshot'].get('native_runtime'))):
            raise DeliveryError('Native publisher admission changed')
        request = {key:value for key,value in request.items() if key not in pins}
    binding = config['binding']
    if isinstance(request,dict) and str(request.get('op','')).startswith('observe') and request.get('op') not in (
        'observe','observe-step','observe-freeze-pr','observe-reconcile'):
        raise DeliveryError('Unsupported publisher observe operation')
    readonly = isinstance(request,dict) and request.get('op') in (
        'observe','observe-step','observe-freeze-pr','observe-reconcile')
    if isinstance(request,dict) and request.get('op') == 'observe':
        if request != {'op':'observe'}:
            raise DeliveryError('Invalid publisher observe request')
        return publisher_observe(config,root)
    if readonly and not publisher_observe(config,root)['claim_current']:
        raise DeliveryError('Read-only reconciliation requires exact current claim')
    directory = publisher_directory(root, binding)
    if readonly and ((directory/'graph.sqlite').is_symlink() or not (directory/'graph.sqlite').is_file()):
        raise DeliveryError('Missing existing reconciliation checkpoint')
    # A trusted in-process test boundary can construct a Controller directly;
    # runtime directories cannot be selected in this JSON protocol.
    controller = (ReleaseController if binding['version'] == 3 else Controller)(
        directory,binding,root,_existing_only=readonly)
    if readonly:
        controller.require_current_claim = True
        request = dict(request,op=request['op'].removeprefix('observe-'))
    return _publisher_request(controller, config, request, protected_uif=protected_uif)


def _publisher_request(controller, config, request, *, protected_uif=None):
    if not isinstance(request, dict) or not isinstance(request.get('op'), str):
        raise DeliveryError('Invalid publisher request')
    operation = request['op']
    shapes = {'prepare': {'op'}, 'intent': {'op','index','action'},
        'consume': {'op','intent'}, 'freeze-pr': {'op','index','action','number'},
        'reconcile': {'op','index','action','canonical','final'},
        'step': {'op','observation'}, 'outcome': {'op','kind','outcome'}, 'status': {'op'}}
    if operation not in shapes or set(request) != shapes[operation]:
        raise DeliveryError('Unsupported publisher request field')
    if isinstance(controller, ReleaseController):
        if protected_uif is not None:
            raise DeliveryError('Private UIF publication resolver is integration-only')
        if (config.get('version') != 2 or controller.binding['owner'] != config.get('logicalOwner')
            or fingerprint(controller.binding) != fingerprint(config['binding'])):
            raise DeliveryError('Release admission changed')
        if operation == 'status':
            with controller.ownership():
                return controller.status()
        if operation == 'step':
            observation = request['observation']
            for name in ('qualification_sha256','review','unresolved_findings','publication_triggers_actions','publisher_owner'):
                if observation.get(name) != config['snapshot'].get(name):
                    raise DeliveryError('Release qualified observation changed')
            return controller.run(observation)
        if operation == 'consume':
            return {'authorized': controller.consume_release_intent(request['intent'])}
        raise DeliveryError('Unsupported release operation')
    binding, plan = controller.binding, config['plan']
    if (fingerprint(binding) != fingerprint(config['binding'])
        or binding['owner'] != config['logicalOwner']
        or fingerprint(plan) != binding['publication']['plan_sha256']
        or fingerprint(config['snapshot']) != binding['publication']['qualification_sha256']):
        raise DeliveryError('Publisher admission changed')
    state = controller.status()
    pub = state.get('publication', {})
    index = pub.get('next', 0)
    expected = None
    if index < len(plan['operations']):
        expected = dict(plan['operations'][index])
        if expected['kind'] == 'update-pr':
            number = pub.get('pr_number')
            if type(number) is not int or number < 1:
                raise DeliveryError('Canonical PR number unavailable')
            expected['path'] = expected['path'].replace('{canonical}', str(number))
            expected['readPath'] = expected['readPath'].replace('{canonical}', str(number))
    if operation in ('intent','freeze-pr','reconcile'):
        if request['index'] != index or request['action'] != expected:
            raise DeliveryError('Publisher exact admitted action mismatch')
    if operation == 'prepare':
        return controller.prepare_publication(plan, config['snapshot'],
            **({'source_repository': config['workspace']} if 'source_projection' in binding else {}))
    if operation == 'status':
        with controller.ownership():
            return controller.status()
    if operation == 'intent':
        return controller.publication_intent(index, expected)
    if operation == 'consume':
        intent = request['intent']
        if intent.get('kind') != 'merge-pr' and intent != expected:
            raise DeliveryError('Publisher exact consume mismatch')
        return {'authorized': controller.consume_publisher_intent(
            fingerprint(binding), intent, plan, **({'protected_uif': protected_uif} if protected_uif is not None else {}))}
    if operation == 'freeze-pr':
        return controller.freeze_publication_pr(index, expected, request['number'])
    if operation == 'reconcile':
        if request['final'] is not (index == len(plan['operations'])-1):
            raise DeliveryError('Publisher final phase mismatch')
        return controller.reconcile_publication(index, expected, request['canonical'], request['final'])
    if operation == 'step':
        observation = request['observation']
        # Remote facts may change. Static validation/review/source/policy facts
        # must remain the exact root-admitted evidence, never arbitrary JSON true.
        for name in ('validation','review','source_tree','source_clean','policy_sha256',
                     'capacity_policy_sha256','publication_triggers_actions','publisher_owner'):
            if observation.get(name) != config['snapshot'].get(name):
                raise DeliveryError('Publisher qualified observation changed')
        if (config.get('integration_admission', {}).get('kind') == 'native-source-reviewed-integration-v1'
            and state.get('status') == 'merge-intent' and state.get('merge_effect') == 'pending'
            and not state.get('helper_consumed')):
            return controller.pending_unconsumed(observation)
        return controller.run(observation)
    if operation == 'outcome':
        if request['kind'] != 'merge':
            raise DeliveryError('Publisher does not own Linear effects')
        return controller.record_api_outcome('merge', request['outcome'])
    raise DeliveryError('Unsupported publisher request')


def publisher_main():
    """Isolated Python bridge. No keys, HTTP, general runner or auth API."""
    import stat
    import sys
    try:
        os.umask(0o077)
        uid, gid = os.getuid(), os.getgid()
        if uid in (0, 1000) or uid != os.geteuid() or gid != os.getegid():
            raise DeliveryError('Publisher identity held')
        path = Path('/etc/offmenu-publisher/config.json')
        for parent in path.parents:
            entry = parent.lstat()
            if not stat.S_ISDIR(entry.st_mode) or entry.st_uid != 0 or entry.st_mode & 0o022:
                raise DeliveryError('Publisher configuration custody held')
        fd = os.open(path, os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        try:
            entry = os.fstat(fd)
            if (not stat.S_ISREG(entry.st_mode) or entry.st_uid != 0 or entry.st_gid != gid
                or stat.S_IMODE(entry.st_mode) != 0o440 or entry.st_nlink != 1
                or not 0 < entry.st_size <= 1048576):
                raise DeliveryError('Publisher configuration custody held')
            with os.fdopen(fd, 'r', closefd=False) as stream:
                config = json.loads(stream.read(1048577))
        finally:
            os.close(fd)
        directory = path.parent.stat()
        if (stat.S_IMODE(directory.st_mode) != 0o750 or directory.st_gid != gid
            or config['publisherUid'] != uid or config['publisherGid'] != gid):
            raise DeliveryError('Publisher configuration identity held')
        root = Path('/var/lib/offmenu-publisher/integration')
        for part in root.parents:
            entry = part.lstat()
            if (not stat.S_ISDIR(entry.st_mode) or entry.st_uid != 0 or entry.st_mode & 0o022):
                raise DeliveryError('Publisher state ancestry held')
        entry = root.lstat()
        if (root.resolve() != root or not stat.S_ISDIR(entry.st_mode) or entry.st_uid != uid
            or entry.st_gid != gid or stat.S_IMODE(entry.st_mode) != 0o700):
            raise DeliveryError('Publisher state custody held')
        raw = sys.stdin.buffer.read(1048577)
        if len(raw) > 1048576:
            raise DeliveryError('Publisher request too large')
        request = json.loads(raw)
        selected = publisher_directory(root, config['binding'])
        # Observe never creates a transaction or acquires repository ownership.
        observing = isinstance(request,dict) and request.get('op','').startswith('observe')
        if not observing:
            selected.mkdir(mode=0o700, exist_ok=True)
        directories = (root, selected) if selected.exists() else (root,)
        for part in directories:
            entry = part.lstat()
            if (part.resolve() != part or not stat.S_ISDIR(entry.st_mode) or entry.st_uid != uid
                or entry.st_gid != gid or stat.S_IMODE(entry.st_mode) != 0o700):
                raise DeliveryError('Publisher state custody held')
        # State and immutable bindings may be modified only by the publisher.
        # No symlink/hardlink/special file can redirect a privileged bridge read.
        for directory in directories:
            for part in directory.iterdir():
                entry = part.lstat()
                if directory == root and (part.name == 'current' or re.fullmatch(r'transaction-[0-9a-f]{64}', part.name)):
                    if (not stat.S_ISDIR(entry.st_mode) or part.resolve() != part
                        or entry.st_uid != uid or entry.st_gid != gid or stat.S_IMODE(entry.st_mode) != 0o700):
                        raise DeliveryError('Publisher transaction custody held')
                    continue
                if (not stat.S_ISREG(entry.st_mode) or entry.st_uid != uid or entry.st_gid != gid
                    or entry.st_nlink != 1 or stat.S_IMODE(entry.st_mode) != 0o600
                    or entry.st_size > (67108864 if part.name == 'graph.sqlite' else 1048576)):
                    raise DeliveryError('Publisher state file custody held')
        result = publisher_request(config, request)
        output = json.dumps(result)
        if len(output.encode()) > 1048576:
            raise DeliveryError('Publisher result too large')
        print(output)
    except Exception:
        print('publisher-held', file=sys.stderr)
        raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['step','status','api-outcome','reauthorize'])
    parser.add_argument('--directory',type=Path,required=True)
    parser.add_argument('--binding',type=Path,required=True)
    parser.add_argument('--observation',type=Path)
    parser.add_argument('--kind',choices=['merge','linear'])
    parser.add_argument('--outcome',choices=['succeeded','uncertain','refused','not-issued'])
    parser.add_argument('--authority-receipt-sha256')
    parser.add_argument('--claim-root',type=Path)
    args = parser.parse_args()
    controller = Controller(args.directory,json.loads(args.binding.read_text()),args.claim_root)
    if args.action=='step':
        result = controller.run(json.loads(args.observation.read_text()))
    elif args.action=='api-outcome':
        result = controller.record_api_outcome(args.kind,args.outcome)
    elif args.action=='reauthorize':
        result = controller.reauthorize_known_refusal(args.authority_receipt_sha256)
    else:
        result = controller.status()
    print(json.dumps(result))


if __name__ == '__main__':
    main()
