"""Canonical V1 UID1000 semantic and original-intake readers.

The fixed two-reference protocol selects facts, never a callback, executable or
new admission. This module does not install, dispatch, repair or publish data.
"""
import copy
from datetime import datetime, timezone
import importlib
import os
import re
from pathlib import Path
import sys
import subprocess
from types import SimpleNamespace

_MODULES = str(Path(__file__).resolve().parent)
if _MODULES not in sys.path:
    sys.path.insert(0, _MODULES)
import native_adoption_validation_settings as settings

IDS, AXES = settings.IDS, settings.AXES
need, fp = settings.need, settings.fp


def _module(name, sample):
    """Import only already measured source; never patch SOURCE or a class."""
    root = Path(sample['source_root'])
    pins = sample['import_closure']['files']
    relative = 'tools/delivery/' + name + '.py'
    need(relative in pins, 'named_reader_not_pinned')
    settings.sealed(root / relative)
    need(settings.sha(settings.read(root / relative, allow_empty=True)) == pins[relative], 'named_reader_source_drift')
    sys.path[:0] = [str(root / 'tools/delivery'), str(root / 'src')]
    module = importlib.import_module(name)
    need(Path(module.__file__).resolve() == root / relative, 'named_reader_import_location')
    if hasattr(module, 'SOURCE'):
        need(module.SOURCE == root, 'named_reader_SOURCE_binding')
    return module


def _closure(sample):
    root = Path(sample['source_root'])
    pins = sample['import_closure']['files']
    for module in tuple(sys.modules.values()):
        name = getattr(module, '__file__', None)
        if not name:
            continue
        path = Path(name).resolve()
        if path.is_relative_to(root):
            relative = str(path.relative_to(root))
            need(relative in pins and settings.sha(settings.read(path, allow_empty=True)) == pins[relative],
                 'named_reader_import_closure_drift')


def _inputs(graph, stage):
    """Before observations are not the separately authorised V1 declarations."""
    if stage == 'baseline':
        refs = {}
        for key in ('configuration', 'policy', 'review_template'):
            facts = settings.checked_record(graph['current'][key], 'runtimeFacts', graph)
            need(facts['payload_type'] == key.replace('_', '-'), 'observed_payload_role')
            refs[key] = facts['observed']
        need(refs['configuration'] == graph['header']['current_configuration'], 'observed_config_join')
    else:
        refs = {key: graph['proposal'][key] for key in ('configuration', 'policy', 'review_template')}
    values = {key: settings.root_record(ref) for key, ref in refs.items()}
    cfg = values['configuration']
    need(cfg['owner_intake_policy']['sha256'] == refs['policy']['sha256']
         and cfg['native_review_template']['sha256'] == refs['review_template']['sha256'],
         'actual_policy_template_bytes')
    return values


def _boundaries(graph, sample):
    """Semantic slot labels are fixed; executed identifiers come from facts."""
    before = sample['stage'] == 'baseline'
    records = sample['selected_records']
    result = {}
    for index in (3, 4):
        declaration = graph['current']['semantic_consumers'][index]['current' if before else 'required']
        issue_id = declaration['scope_permissions']['issue_id']
        matches = [name for name, value in records.items() if value['binding']['issue_id'] == issue_id]
        need(len(matches) == 1, 'exact_boundary_selection')
        result[IDS[index]] = matches[0]
    need(len(set(result.values())) == 2, 'distinct_boundary_slots')
    return result


def selection_projection(value, observation=None):
    binding = value['binding']
    context = copy.deepcopy(value['context'])
    pending = context.get('pending_unit_review')
    source = {}
    if pending is not None:
        source = dict(source_head=pending.pop('source_head'), source_sha256=fp(pending.pop('source_sha256')))
    measured = dict(schema=dict(selection_fields=sorted(value), binding_fields=sorted(binding)), source=source,
        scope_permissions={key: binding[key] for key in ('owner', 'issue_id', 'project_id')},
        validation={key: binding[key] for key in ('unit_sha256', 'packet_sha256')},
        review_publication=dict(stable_context_sha256=fp(context)), outputs=dict(packet_sha256=fp(value['packet'])),
        recovery=dict(binding_sha256=fp(binding), operation_id=binding['operation_id']))
    if observation is not None:
        measured['recovery']['selected_readback'] = copy.deepcopy(observation)
    return measured


def projections(capture, sample, publisher, boundaries):
    """Measure all seven axes, including complete retained/unknown payload pins."""
    cfg, policy, template = (capture[k] for k in ('configuration', 'policy', 'review_template'))
    state, selections = capture['state'], sample['selected_records']
    out = {key: {axis: {} for axis in AXES} for key in IDS}
    source = lambda value: dict(source_head=value['source_head'], source_sha256=fp(value['source_sha256']),
                                installation_sha256=value['installation_sha256'])
    out[IDS[0]].update(schema=dict(version=cfg['version']), source=source(cfg),
        scope_permissions=dict(owner=cfg['owner'], runtime_root=cfg['runtime_root'], catalog=cfg['catalog'],
            catalog_versions_sha256=fp(cfg.get('catalog_versions')), project_routes_sha256=fp(cfg.get('project_routes'))),
        validation={key: cfg[key] for key in ('policy_sha256', 'workflow_sha256')},
        review_publication={key: cfg[key] for key in ('owner_intake_policy', 'native_review_template', 'native_harness_boundaries')},
        outputs=dict(completed_native_validations_sha256=fp(cfg.get('completed_native_validations'))),
        recovery=dict(configuration_sha256=fp(cfg), completed_executor_revisions_sha256=fp(cfg.get('completed_executor_revisions')),
            native_review_runtime_rework_sha256=fp(cfg.get('native_review_runtime_rework'))))
    out[IDS[1]].update(schema=dict(schema=policy['schema']),
        source={key: policy[key] for key in ('source_head', 'source_branch', 'installation')},
        scope_permissions=dict(owner=policy['owner'], contracts_sha256=fp(policy['contracts']),
            workclass_coding_sha256=fp(policy.get('workclass', {}).get('coding')),
            new_work_sha256=fp(policy.get('new_work')), project_source=policy.get('project_source'),
            web_intake_sha256=fp(policy.get('web_intake'))),
        validation={key: policy.get(key) for key in ('task_source_roles', 'javascript_validation', 'delivery_tail')},
        review_publication=dict(acceptance_sha256=fp(policy.get('workclass', {}).get('acceptance'))),
        recovery=dict(policy_sha256=fp(policy), legacy_metadata_sha256=fp(policy.get('legacy_metadata'))))
    out[IDS[2]].update(schema={key: template[key] for key in ('schema', 'role')}, source=source(template),
        scope_permissions={key: template[key] for key in ('owner', 'reviewer_owner', 'project_id', 'source_root', 'resources', 'acceptance')},
        validation=dict(require_stopped_child=template['require_stopped_child']),
        review_publication={key: template[key] for key in ('producer', 'provider', 'model', 'effort')},
        recovery=dict(template_sha256=fp(template)))
    for slot, identifier in boundaries.items():
        out[slot] = selection_projection(selections[identifier],
            sample['selection_measurements'][identifier]['observation'])
    names = sorted(selections)
    epochs = state.get('native_harness_publisher_invocations', {})
    out[IDS[5]].update(schema=dict(selected_header_version=1), source=dict(config_sha256=state['config_sha256']),
        validation=dict(selection_fingerprints={n: state['tasks'][n]['native_harness']['selection_sha256'] for n in names}),
        review_publication=dict(publication_selections={n: state['tasks'][n].get('native_publication', {}).get('selection') for n in names}),
        recovery=dict(whole_state_sha256=fp(state), selected_binding_sha256={n: fp(selections[n]['binding']) for n in names},
            epoch_selection_fingerprints={selections[n]['binding']['operation_id']:
                epochs.get(selections[n]['binding']['operation_id'], {}).get('selection_sha256') for n in names},
            selected_readback={n: copy.deepcopy(sample['selection_measurements'][n]['observation']) for n in names}))
    view = publisher['public_view']
    out[IDS[6]].update(schema=dict(capabilities=view['schema']),
        source=dict(head=view['source']['head'], source_map_sha256=fp(view['source']['sha256']),
            public_closure_sha256=publisher['publisher_closure_sha256'], source_tree=publisher['source']['tree']),
        scope_permissions=dict(owner=view['owner'], controller_runtime=view['controller_runtime'],
            project_ids=publisher['publisher_project_ids'], profiles=view['profiles']),
        validation=dict(owner_python_sha256=publisher['owner_python_sha256'], qualification_uid=publisher['actor']['uid']),
        review_publication=dict(profile_names=sorted(view['profiles'])),
        outputs=dict(profile_allowed_paths_sha256=fp(view['profiles']), meaning='Permission bounds, not produced outputs'))
    if 'web_intake' in view:
        out[IDS[6]]['scope_permissions']['web_intake'] = view['web_intake']
    return out


def _selection_witnesses(graph, sample, current, configuration):
    """Remeasure through the shared grammar; a reader return is no admission."""
    records, witnesses = sample['selected_records'], sample['selection_measurements']
    need(set(witnesses) == set(records), 'exact_selected_measurement_scope')
    for identifier, selected in records.items():
        actual = settings.measure_selection_observation(
            graph, sample['stage'], configuration, identifier, selected, current=current)
        need(actual == witnesses[identifier], 'actual_selected_observation_drift')


def _named_checks(graph, sample, current, capture, publisher, boundaries):
    prepared = sample['stage'] == 'prepared'
    need((current is None) == prepared, 'actual_current_work_mode')
    cfg, policy, template = (capture[k] for k in ('configuration', 'policy', 'review_template'))
    adapter = _module('stokowski_adapter', sample)
    prepare = _module('stokowski_prepare', sample)
    if prepared:
        for key, name in (('configuration', 'runtimeConfiguration'), ('policy', 'runtimePolicy'), ('review_template', 'runtimeReviewTemplate')):
            settings.schema_value(capture[key], name, graph['schema'])
        adapter.canonical_native_review_template(template, cfg)
    else:
        need(current.read_only and current.config == cfg, 'actual_current_config')
        current.guard()
        need(prepare.owner_intake_policy(cfg) == policy, 'actual_owner_policy_reader')
        # The generic template is current Root data. Its selected contract is
        # separately gated: held original metadata cannot claim that it passed.
        adapter.canonical_native_review_template(template, cfg)
        identifier = boundaries[IDS[3]]
        observation = sample['selection_measurements'][identifier]['observation']
        if observation['purpose'] == 'current-context-validation':
            need(current.postcoding_template(identifier) == template, 'actual_generic_template_reader')
    need(policy['owner'] == cfg['owner'] and policy['source_head'] == cfg['source_head'], 'actual_policy_source_owner')
    if 'new_work' in policy:
        _module('native_harness_linear', sample).validate_new_work_policy(policy['new_work'])
    if 'task_source_roles' in policy:
        _module('stokowski_source', sample).validate_task_source_roles(policy['task_source_roles'], policy['contracts'])
    if 'web_intake' in policy:
        _module('stokowski_web_intake', sample).validate_policy(policy['web_intake'])
        need(publisher['public_view'].get('web_intake') == policy['web_intake'], 'actual_publisher_role_association')
    tail = policy.get('delivery_tail')
    if tail is not None:
        need(tail['owner'] == cfg['owner'] and tail['source_head'] == cfg['source_head']
             and tail['profiles'] == publisher['public_view']['profiles']
             and tail['review_template_sha256'] == cfg['native_review_template']['sha256'], 'actual_delivery_tail_association')
    _closure(sample)
    return prepare


def _measured(graph, stage):
    # Resolve sealed expected inputs BEFORE opening an observed runtime sample.
    # The shared resolver owns cut purpose/authority and Q/TQ derivation.
    resolved = settings.resolve_runtime_state(graph, stage)
    expected_state = settings.root_record(resolved['reference'])
    need(expected_state == resolved['value'] and fp(expected_state) == resolved['fingerprint'],
         'resolved_state_body_fingerprint')
    runtime = settings.checked_record(graph['phase']['proofs']['runtime'], 'runtimeProof', graph)
    need(runtime['stage'] == stage, 'resolved_runtime_stage')
    readback, original = settings.runtime_readback(graph, runtime)
    need(original['full_state'] == resolved['reference'], 'resolved_runtime_state_reference')
    sample, current = settings.measure_runtime(graph, stage, graph['operation_ref'])
    # The new actual measurement may have a new clock, never new facts/pins.
    keys = set(original) - {'observed_at'}
    need(set(sample) == set(original) and all(sample[k] == original[k] for k in keys), 'actual_runtime_sample_drift')
    need(sample['full_state'] == resolved['reference'], 'resolved_runtime_state_reference')
    return runtime, readback, sample, current


def _selected_units(graph, sample, current, prepare, policy):
    rows = {row['identifier']: row for row in graph['header']['rows']}
    for name, selection in sample['selected_records'].items():
        observation = sample['selection_measurements'][name]['observation']
        recovery = observation['purpose'] == 'metadata-recovery'
        matches = [u for u in graph['current']['original_units'] if u['identifier'] == name]
        need(len(matches) == 1, 'selected_original_identity_scope')
        unit = matches[0]
        need(observation['original_identity'] == unit['identityRef']
             and observation['original_source'] == unit['sourceRef'], 'selected_observation_original_join')
        identity = settings.checked_record(unit['identityRef'], 'unitIdentity', graph)
        body = settings.root_record(identity['evidence'])
        need(fp(body) == identity['fingerprint'], 'original_identity_evidence')
        row = rows[name]
        need(row['invariant_identity'] == identity['fingerprint']
             and row['invariant_source'] == unit['sourceRef']['sha256']
             and row['invariant_generation'] == unit['generation']
             and selection['binding']['project_id'] == unit['project_id'], 'original_header_invariants')
        if identity['category'] == 'native-unit':
            need(unit['generation'] is None, 'native_generation_absent')
            if current is not None and not recovery:
                actual = current.gate_binding(SimpleNamespace(identifier=name, id=selection['binding']['issue_id']),
                                              observation=True)
                need(type(actual) is dict and actual == body and fp(actual) == identity['fingerprint'],
                     'actual_gate_dict_identity')
        else:
            need(type(unit['generation']) is str, 'original_retained_generation')
            if current is not None:
                actual = current.state.get('intake', {}).get(name, {}).get('web_qualifications', {}).get(unit['generation'])
                need(actual == body, 'actual_original_generation_record')
        original_source = settings.root_record(unit['sourceRef'])
        if current is not None and not recovery:
            actual_source = prepare.owner_policy_task_source(current.config, name, unit['project_id'])
            need(actual_source == original_source, 'actual_original_task_source')
        need(set(original_source) == {'repository','head','tree','branch','checkout','accepted','ref'}
             and all(type(original_source[k]) is str and re.fullmatch('[0-9a-f]{40}',original_source[k])
                     for k in ('head','tree')), 'original_source_seven_fields')
        # Source/role witnesses are bounded original Git DATA, never acquisition.
        role = policy.get('web_intake', {}).get('roles', {}).get(unit['role'], {})
        descriptor = role.get('contract_impact')
        if descriptor is not None:
            pins = settings.root_record(descriptor['contract'])['sourcePins']
            need(type(pins) is list and 0 < len(pins) <= 4096
                 and len({v['path'] for v in pins}) == len(pins), 'full_source_context_pins')
            checkout = Path(original_source['checkout'])
            need(checkout == checkout.resolve()
                 and settings.git(checkout, 'rev-parse', 'HEAD').decode().strip() == original_source['head']
                 and settings.git(checkout, 'rev-parse', 'HEAD^{tree}').decode().strip() == original_source['tree'],
                 'actual_role_source_epoch')
            total = 0
            for pin in pins:
                path = pin['path']
                need(type(path) is str and not path.startswith('/') and '\\' not in path
                     and all(part and not part.startswith('.') for part in path.split('/')), 'source_context_relative_path')
                need(settings.git(checkout, 'ls-tree', original_source['head'], '--', path).split()[:2]
                     in ([b'100644', b'blob'], [b'100755', b'blob']), 'source_context_regular_blob')
                size = int(settings.git(checkout, 'cat-file', '-s', original_source['head'] + ':' + path))
                total += size
                need(size <= 1048576 and total <= 67108864, 'bounded_source_context')
                raw = settings.git(checkout, 'show', original_source['head'] + ':' + path)
                need(len(raw) == pin['bytes'] and settings.sha(raw) == pin['sha256'], 'actual_source_context_drift')


def _semantic(graph, value):
    stage = value['stage']
    declarations = settings.state_stage_declarations(graph, stage)
    need(value['semantic_consumers'] == declarations, 'exact_state_stage_declarations')
    runtime, readback, sample, current = _measured(graph, stage)
    capture = _inputs(graph, stage)
    capture['state'] = settings.root_record(sample['full_state'])
    need(capture['configuration'] == settings.root_record(sample['configuration']), 'actual_config_bytes')
    _selection_witnesses(graph, sample, current, capture['configuration'])
    boundaries = _boundaries(graph, sample)
    publisher = settings.publisher_observation(graph, value['proofs']['stage_capture'])[2]
    prepare = _named_checks(graph, sample, current, capture, publisher, boundaries)
    _selected_units(graph, sample, current, prepare, capture['policy'])
    if current is not None:
        need(settings.sha(settings.read(Path(sample['runtime_root']) / 'current-owner.json'))
             == sample['state_after_sha256'], 'actual_semantic_state_read_drift')
    else:
        settings.root_bytes(sample['full_state'])
    measured = projections(capture, sample, publisher, boundaries)
    consumers = []
    for declared in value['semantic_consumers']:
        observed = measured[declared['id']]
        need(set(observed) == set(AXES), 'exact_seven_axes')
        expected = declared['current' if stage == 'baseline' else 'required']
        need(observed == expected, 'actual_semantic_drift_' + declared['id'])
        consumers.append(dict(id=declared['id'], role=declared['role'], current=observed,
                              required=copy.deepcopy(declared['required'])))
    result = dict(version=1, kind='actual-seven-consumer-validation-v1', operation=graph['operation_ref'],
        stage=stage, source=sample['source'], current_work=runtime['evidence'],
        publisher_observation=settings.root_record(value['proofs']['stage_capture'])['evidence'],
        selected_header=graph['proposal']['selected_header'], consumers=consumers,
        observed_at=datetime.now(timezone.utc).isoformat(), evidence=readback['evidence'])
    again, _ = settings.runtime_readback(graph, runtime)
    need(again == readback, 'current_work_readback_drift')
    return settings.schema_value(result, 'sevenConsumerProof', graph['schema'])


def _intake_unit(graph):
    ref = graph['phase']['proofs'].get('selected_original_unit')
    need(ref is not None, 'selected_original_unit_required')
    unit = settings.checked_record(ref, 'originalUnit', graph)
    need(sum(candidate == unit for candidate in graph['current']['original_units']) == 1, 'exact_selected_original_unit')
    need(any(p['project_id'] == unit['project_id'] and unit['role'] in p['roles']
             for p in graph['operation']['project_scope']['projects']), 'selected_unit_project_role')
    identity = settings.checked_record(unit['identityRef'], 'unitIdentity', graph)
    need(identity['category'] == 'retained-intake' and type(unit['generation']) is str,
         'selected_retained_intake_generation')
    record = settings.root_record(identity['evidence'])
    need(fp(record) == identity['fingerprint'] and record['selection']['project_id'] == unit['project_id'],
         'original_intake_identity')
    return unit, identity, record


def _original_ref(reference):
    """Original immutable bytes are evidence, never a current policy parser."""
    settings.lexical_reference(reference)
    path = reference['path']
    need(not any(path == prefix or path.startswith(prefix + '/') for prefix in
        ('/etc/offmenu-publisher', '/opt/offmenu-publisher', '/var/lib/offmenu-publisher',
         '/proc', '/sys', '/dev')), 'private_original_reference')
    settings.exact_reference(reference)
    raw = settings.read(path)
    need(settings.sha(raw) == reference['sha256'], 'original_raw_reference_drift')
    return raw


def _baseline_original(graph, value):
    """Actual ORIGINAL namespace only; also used by the finite raw producer."""
    need(value['stage'] == 'baseline', 'original_capture_baseline_only')
    unit, identity, expected = _intake_unit(graph)
    runtime, readback, sample, current = _measured(graph, 'baseline')
    need(sample['source'] == graph['operation']['baseline'] and current is not None
         and current.read_only, 'actual_original_source_current_work')
    prepare = _module('stokowski_prepare', sample)
    need(all(callable(getattr(prepare, name, None)) for name in (
        'owner_policy_qualification_record', 'owner_policy_web_intake', '_owner_qualification_proof')),
         'original_intake_source_api_unavailable')
    identifier = unit['identifier']
    original = current.state.get('intake', {}).get(identifier, {})
    before = fp(original)
    need(original.get('web_qualifications', {}).get(unit['generation']) == expected, 'actual_original_generation')
    record = prepare.owner_policy_qualification_record(current.config, expected['reference'], state=current.state)
    need(record == expected and record['owner_policy'] == current.config['owner_intake_policy'], 'actual_original_record_reader')
    details = prepare.owner_policy_web_intake(current.config, identifier, require_admission=False)
    need(type(details) is dict and details['admission'] is None and details['role'] == unit['role'],
         'actual_original_intake_reader')
    source = prepare.owner_policy_task_source(current.config, identifier, unit['project_id'])
    need(set(source) == {'repository','head','tree','branch','checkout','accepted','ref'}
         and settings.root_record(unit['sourceRef']) == source, 'original_task_source')
    policy = prepare.owner_intake_policy(current.config)  # Original source reading ORIGINAL active C only.
    proof, refs = prepare._owner_qualification_proof(current.config, policy, record)
    need(type(proof) is dict and set(proof) == {'spec','authority','intent','result','output','pool'},
         'exact_original_six_part_observation')
    result_ref = refs['result']
    need(result_ref == details['qualification_refs']['result'] == unit['original_attempt']
         and unit['original_qualification'] in refs.values()
         and settings.obj(_original_ref(result_ref)) == proof['result']
         and proof['pool']['status'] == 'finished' and proof['pool']['outcome'] == 'succeeded'
         and proof['pool']['id'] == proof['result']['lease'] == proof['intent']['lease'],
         'actual_original_finished_pool_result')
    for reference in list(refs.values()) + [record['owner_policy']]:
        _original_ref(reference)
    after = settings.obj(settings.read(Path(current.runtime) / 'current-owner.json')).get('intake', {}).get(identifier, {})
    need(fp(after) == before, 'original_intake_read_drift')
    need(settings.sha(settings.read(Path(sample['runtime_root']) / 'current-owner.json'))
         == sample['state_after_sha256'], 'actual_original_state_read_drift')
    settings.root_bytes(sample['selections'])
    _closure(sample)
    return unit, identity, record, runtime, readback, sample, proof, refs


def _prior_original(graph, unit, identity, record):
    """Reopen a prior INDEPENDENT Root-sealed baseline observation, not self."""
    ref = graph['phase']['proofs'].get('original_intake')
    need(ref is not None, 'selected_original_proof_context_hold')
    prior = settings.checked_record(ref, 'originalIntakeProof', graph)
    settings.same_operation(prior, graph)
    need(prior['stage'] == 'baseline' and prior['actor'] == {'uid':1000}
         and prior['original_unit'] == unit and prior['record_fingerprint'] == identity['fingerprint']
         and prior['original_qualification'] == unit['original_qualification']
         and prior['finished_pool'] == unit['original_attempt']
         and prior['original_origin'] == record['owner_policy'], 'exact_original_baseline_proof')
    before = settings.checked_record(prior['current_work'], 'currentWorkReadback', graph)
    settings.same_operation(before, graph)
    header = graph['header']
    need(before['stage'] == 'baseline' and before['source'] == graph['operation']['baseline']
         and before['actor'] == {'uid':1000} and before['mode'] == 'actual-current-work'
         and before['configuration'] == prior['configuration'] == header['current_configuration']
         and before['full_state'] == header['current_state'] and before['selections'] == header['current_selection'],
         'original_observer_source_binding')
    raw = settings.root_record(before['evidence'])
    need(type(raw) is dict and type(raw.get('version')) is int and raw['version'] == 1
         and raw.get('kind') == 'native-adoption-runtime-sample-v1'
         and raw['actor']['role'] == 'consumer' and raw['actor']['uid'] == 1000
         and all(raw[k] == before[k] for k in ('operation','stage','source','configuration','full_state','selections','mode','apis')),
         'original_observer_raw_runtime')
    # Historical original evidence is not assigned today's runtime freshness or
    # today's Python prefix; CURRENT runtime freshness was checked separately.
    proof = settings.root_record(prior['evidence'])
    need(type(proof) is dict and set(proof) == {'spec','authority','intent','result','output','pool'},
         'exact_original_six_part_observation')
    need(settings.obj(_original_ref(unit['original_attempt'])) == proof['result']
         and proof['pool']['status'] == 'finished' and proof['pool']['outcome'] == 'succeeded'
         and proof['pool']['id'] == proof['result']['lease'] == proof['intent']['lease'], 'sealed_original_finished_pool')
    need(settings.obj(_original_ref(unit['original_qualification'])) in [proof[k] for k in ('spec','authority','intent','result','output')],
         'sealed_original_qualification_ref')
    _original_ref(prior['original_origin'])
    return ref, prior, proof


def _intake(graph, value):
    stage = value['stage']
    need(stage in ('baseline', 'installed'), 'intake_requires_actual_current_work')
    unit, identity, record = _intake_unit(graph)
    ref, prior, sealed = _prior_original(graph, unit, identity, record)
    if stage == 'baseline':
        settings.fresh(prior, graph)
        unit, identity, record, runtime, readback, sample, actual, refs = _baseline_original(graph, value)
        need(actual == sealed, 'actual_original_observation_drift')
        evidence = prior['evidence']
        apis = ['stokowski_prepare.owner_policy_qualification_record',
                'stokowski_prepare.owner_policy_web_intake(require_admission=False)']
    else:
        runtime, readback, sample, current = _measured(graph, 'installed')
        need(current is not None and current.read_only and sample['source'] == graph['operation']['target'],
             'actual_installed_current_work')
        prepare = _module('stokowski_prepare', sample)
        web = _module('stokowski_web_intake', sample)
        # Only the CURRENT config enters its CURRENT policy validator. Never
        # feed the old origin policy/config into the new active reader.
        policy = prepare.owner_intake_policy(current.config)
        source = settings.root_record(unit['sourceRef'])
        try:
            plan = web.proposal_record(sealed['output']['proposal'])
            derived = web.derive_contract(policy['web_intake'], unit['identifier'], record['selection'], source, plan, sealed)
        except (ValueError, RuntimeError, KeyError, TypeError) as error:
            raise ValueError('selected_original_current_role_hold') from error
        need(derived['role'] == unit['role'] and derived['contract']['project_id'] == unit['project_id'],
             'selected_original_current_role_hold')
        evidence = ref
        apis = ['stokowski_web_intake.derive_contract']
        need(settings.sha(settings.read(Path(sample['runtime_root']) / 'current-owner.json'))
             == sample['state_after_sha256'], 'actual_intake_state_read_drift')
        _closure(sample)
    result = dict(version=1, kind='native-adoption-original-intake-proof-v1', operation=graph['operation_ref'],
        stage=stage, actor=dict(uid=os.getuid()), current_work=runtime['evidence'], original_unit=unit,
        configuration=sample['configuration'], record_fingerprint=fp(record),
        observed_at=datetime.now(timezone.utc).isoformat(), apis=apis, read_only=True, no_replay=True,
        no_input_rewrite=True, evidence=evidence, original_qualification=unit['original_qualification'],
        finished_pool=prior['finished_pool'], original_origin=prior['original_origin'],
        current_admission=dict(mode='original-readback-only', require_admission=False, no_new_claim=True))
    again, _ = settings.runtime_readback(graph, runtime)
    need(again == readback, 'current_work_readback_drift')
    return settings.schema_value(result, 'originalIntakeProof', graph['schema'])


def _consumer_graph(operation_ref, settings_ref, phase_ref, mode):
    need(mode in ('semantic', 'intake'), 'fixed_validator_mode')
    settings.consumer_actor()
    graph = settings.load_v1_graph(operation_ref, phase_ref)
    need(graph['phase']['phase'] == ('validate' if mode == 'semantic' else 'intake'), 'phase_selected_consumer_mode')
    need(graph['phase']['proofs'].get('consumer_settings') == settings_ref, 'exact_phase_settings_ref')
    need(settings.sha(settings.read(Path(__file__).resolve())) == graph['operation']['mechanism_pins']['consumer_validator'],
         'actual_consumer_mechanism_pin')
    supplied = settings.checked_record(settings_ref, 'consumerSettings', graph)
    need(supplied == settings.settings_value(graph), 'exact_actual_settings_value')
    need([v['id'] for v in supplied['semantic_consumers']] == IDS, 'seven_semantic_slots')
    return graph, supplied


def capture_original(operation_ref, settings_ref, phase_ref):
    """Fixed baseline-only original observer; raw existing SIXpart JSON only.

    Root verifies actual transport/UID/source/custody before sealing that data
    and constructing a prior baseline proof. No proof self-reference or writes.
    """
    graph, value = _consumer_graph(operation_ref, settings_ref, phase_ref, 'intake')
    return _baseline_original(graph, value)[6]


def validate(operation_ref, settings_ref, phase_ref, *, mode='semantic'):
    graph, supplied = _consumer_graph(operation_ref, settings_ref, phase_ref, mode)
    return (_semantic if mode == 'semantic' else _intake)(graph, supplied)


def validate_wire(raw, *, capture=False):
    settings.consumer_actor()
    need(type(raw) is bytes and len(raw) <= 1048576, 'bounded_consumer_input')
    value = settings.obj(raw)
    need(type(value) is dict and set(value) == {'operation_ref', 'phase_ref'}, 'exact_actor_wire')
    need(raw == settings.actor_wire(value['operation_ref'], value['phase_ref']), 'canonical_actor_wire')
    phase = settings.root_record(value['phase_ref'])
    need(phase.get('phase') in ('validate', 'intake'), 'phase_selected_consumer_mode')
    if capture:
        need(phase['phase'] == 'intake', 'original_capture_intake_phase')
        return capture_original(value['operation_ref'], phase['proofs']['consumer_settings'], value['phase_ref'])
    return validate(value['operation_ref'], phase['proofs']['consumer_settings'], value['phase_ref'],
                    mode='intake' if phase['phase'] == 'intake' else 'semantic')


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture-original', action='store_true')
    args = parser.parse_args(argv)  # Only the selected finite baseline observer flag.
    try:
        result = validate_wire(sys.stdin.buffer.read(1048577), capture=args.capture_original)
        raw = settings.wire(result) + b'\n'
        need(len(raw) <= 262144, 'bounded_consumer_output')
        sys.stdout.buffer.write(raw)
    except (ValueError, TypeError, KeyError, OSError, RuntimeError, ImportError, subprocess.SubprocessError):
        sys.stderr.write('canonical_v1_consumer_refused\n')
        raise SystemExit(2)


if __name__ == '__main__':
    main()
