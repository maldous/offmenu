# Project-aware current intake

The active native-adoption contract is **one canonical V1**. Earlier source and
legacy-routing descriptions below are historical evidence and security context;
they permit no active V2/V3 reader, compatibility join, conversion or relabeling.
See [the canonical contract](#canonical-v1-operation-and-current-inputs).

UIF's [general harness design](native-platform-harness.md#general-framework-and-qualified-project-bindings)
serves subprojects. The default two-route example below describes the legacy
OffMenu/UIF binding. The explicit assessment context described next is a separate,
bounded extension, not a general repository registration or publisher grant.
Adding a project UUID alone cannot qualify source, tools, rights or execution.

The [subproject contracts](delivery-architecture.md#subproject-contracts) retain
each project's purpose, toolchain, authority and privacy boundaries. Actual
CQ's verified project is `98c8070a-2fb0-438c-9358-634064bf3cca`
(`P-UIF-17`). Its unit identity, owner-selected source and exact authority still
need their own binding; the OffMenu/UIF UUIDs cannot stand in for them.
Project-bound [classification and saved views](delivery-architecture.md#classification-and-saved-views)
observe these identities without moving issues or creating execution authority.

## Explicit protected assessment context

Source A `cb2e20f49` and source B `f9d52cb39` are independently accepted scoped
components. Consumer C `16319b4aa` also has scoped independent source acceptance,
including the protected owner provider-freshness correction. These interfaces
remain distinct from actual admission/execution and owner acceptance.

A provides `validate_project_binding(value)` and
`validate_project_source(source, binding, *, project_id, role)`. The route and
manifest readers take the optional **protected caller** keyword `project_binding`.
It selects the exact project/repository/team/namespace, assessment role and
original head/tree/branch. Task/issue JSON cannot supply that context. Calls
without it retain their original two-route/v1 interpretation.

B adds optional `project_contexts[project_uuid]` to the existing protected
owner policy. Each descriptor is exactly `{binding: <A binding>,
source_repository: <absolute canonical path>}`.
`owner_policy_project_context(config, policy, project_id, identifier=...)` pins
the control readers and selects
`stokowski_source.project_assessment_context(config, policy, project_id, identifier=...)`.
That reader reopens the protected authority, verifies its raw SHA and semantic
project/source/unit/rights/executor/input/output-review constraints, and rechecks
retained input pins. `read_project_assessment_source` verifies the selected
repository and original source/input Git blobs. No task-supplied approval or
new project registry replaces these checks.

B passes `project_assessment=context` to the C readiness/boundary APIs.
Readiness runs before clone; the boundary qualifies that context before launch.
C's `_qualification_readiness` and `_qualification_boundary` retain the existing
resource/provider/intent/cleanup checks.
`adapter.project_assessment_work_branch(identifier)` derives the private job
clone branch, such as `feature/assessment-uif-179`; it does not change the owner
repository's branch. The selected seven-field source projection, original
head/tree and owner branch remain original evidence, not private-clone identity.

The assessment result returns to the CQ owner for review. It is not coding,
publisher authority, `accepted_delivery` or automatic refill. UIF-179 retains
owner-pinned `74e17dd62ac83d6504d6589e9d7a46b26ee77252` / tree
`b47d902663d55c400498d0eebe6fbc68096613be`; newer published product source such
as `e103a52b` must not silently replace that original unit selection.
Finite per-unit authority remains a continuous-CQ-BAU gap. Neither completing
CQ nor adding Go/publisher mutation support gates unrelated OffMenu restoration.

## Legacy default routing contract

The legacy protected owner can admit the two already supported exact project
pairs in one current coordinator. Stokowski 1.1.0 supplies native
`ServiceConfig.projects`, per-project polling and one shared concurrency pool.
`CurrentWork`, its owner, catalog history, coordinator root lock, resource pool
and configured global pool remain shared. The Foo-local ceiling is 64, with
eight durable workers separate; both are upper limits, not occupancy quotas.
This is source capability; only
the integration owner may seal configuration and activate it.

The optional root-sealed `current.json.project_routes` is a list of one or two
objects with exactly these fields:

```json
[
  {
    "project_id": "ce60c1ab-a732-4a71-8471-14c9dc393886",
    "project_slug": "ccd080f4f6f0",
    "normal_intake": {"path": "/absolute/private/stokowski/offmenu-intake.json", "sha256": "<exact file digest>"}
  },
  {
    "project_id": "ffb6c7d9-4eff-46eb-a805-99f0cc2edfa0",
    "project_slug": "21558318e036",
    "normal_intake": null
  }
]
```

These are OffMenu and UIF respectively. On this legacy default path no other
pair, duplicate route or extra field is admitted. Do not append CQ to this
example instead of selecting its protected context. The existing `project_route` (default OffMenu) remains the
primary route and must be present. With `project_routes`, a top-level
`normal_intake` is refused to avoid ambiguous authority. Each route has its own
private byte-pinned intake policy, or `null` to disable uncatalogued intake for
that project. The policy must bind the same owner, current source head and exact
route. Its authority references retain exact issue UUID, project, accepted
scope, acceptance and completed dependencies. An issue body can reference an
owner-approved authority; it cannot add routes or supply authority itself.
Without `project_routes`, the existing single-route configuration is unchanged.

The sealed workflow uses the native `projects` list with exactly one uniquely
named block per admitted slug. Move each project's `tracker`, `workspace`,
`hooks`, `prompts` and `states` into that block as required by Stokowski. Keep the
existing coordinator workspace root, Codex agent state, evidence gate and disabled
hooks. The adapter checks every project's runner and hooks, and the single global
agent ceiling and disabled server. It passes each native fetch's route explicitly
through candidate and intake checks; no mutable ambient polling project exists.
Admission ticks serialize within this coordinator so shared validation and native
continuation permits cannot overlap between project loops. Native coding children
still share the existing concurrency pool.

Catalog and replacement history stays append-only under existing exact snapshot
grants. A replacement must retain its refusal witness's original project, issue,
owner and prior receipt; route admission never relabels old entries. Native
harness selections must name an admitted project, and consumption checks that
project against the original pinned manifest and native unit binding. A successor
may target either explicitly admitted route while preserving the original
trigger's operation, review, custody and immediate continuation gates. Existing
per-unit native review policy selection remains available; a project-specific
static review template does not authorize another project's review.

For local verification, use the pinned delivery interpreter with
`PYTHONPATH=src:tools/delivery:tests/delivery` and run
`python -m unittest test_stokowski_project_routing`. The tests use real native
fetch/parsing and pool construction with synthetic API and OS-custody boundaries.
No live tracker writes, service changes or publication are performed. Root sealing,
new catalog versions, Linear admission and activation remain distinct owner actions.

## Bounded owner-policy compilation

The optional root-sealed `current.json.owner_intake_policy` is an exact
`{path,sha256}` reference. The referenced file and every ancestor must pass the
existing root-owned, non-writable protected-input reader. It can contain explicit
approved contracts and the bounded delegated source-only code-fix `workclass`.
Root seals this policy once. The existing native poll and native completion
boundary then qualify and compile eligible instances without new per-item Root
files or configuration. Issue prose and a bare proposal never extend authority.

Policy `schema` is `offmenu-owner-policy-intake/1`. Its exact fields are:

- `owner`, `source_head`, `source_branch`, `coordinator_runtime`: the existing
  guarded **control-code** identity. This is separate from each task's accepted
  develop base; it must not freeze every future task to the control revision.
- `expires_at`: a finite epoch deadline for new preparation/publication.
  Expiry does not remove previously admitted catalog history.
- `resource_ceiling`: positive integer CPU/memory, nonnegative integer output bytes,
  and positive I/O weights in exact eighths starting at `0.125`. Normal Pool
  admission and native concurrency limits still apply.
- `provider_requirements`: the existing publication requirement shape
  (`requested_model`, `requested_effort`, `route`, `session_ceiling`,
  `max_age_seconds`, `checked_at_max_future_skew_seconds`). This grants no probe,
  spend, credential or new model route. Publication calls the existing
  source-pinned `symphony_launch.provider_proof` through the producer's trusted
  callback. No manually refreshed proof file or per-item Root stamp is needed.
- `installation`: the exact original `{path,sha256}` installation reference.
- `contracts`: at most 32 records keyed by exact issue identifier. Each has
  `issue_id`, `project_id`, `assignee_id` (UUID or explicit null), `purpose`,
  `scope`, `input_paths`, `acceptance`, `prompt`, `timeout_seconds`, `resources`
  and `dependencies` (exact UUID list). An explicit `validation_targets` list
  binds finite contracts to safe unittest IDs; it is never filled from prose.
  Paths, immutable accepted text, resources
  and dependency identities are owner-approved typed data, never issue prose.
- Optional `workclass`: `assignee_id` (Matthew's exact UUID), `project_ids`
  (subsets of the two existing routes), `allowed_files`, `max_files:4`, the four
  resource fields in `resources`, `timeout_seconds` (at most 600), fixed
  `acceptance` and `selection_label` (the exact sealed `offmenu-source-bau` label).
  Allowed files are exactly `OWNER_CODE_FILES` in `stokowski_prepare.py`: its own
  source, the adapter, the current-dispatch/first-dispatch/owner-policy test files,
  and this guide. Acceptance must equal `OWNER_CODE_ACCEPTANCE`, not an agent's
  replacement conditions. CPU/memory/IO/output ceilings are 1000 millicores,
  1.5 GiB, one slot and 512 MiB. Requested model/effort are fixed to the existing
  `gpt-6.1-sol`/`medium` route. No other workclass is introduced.
- `project_source`: 129's sealed project-source descriptor. Its reader qualifies
  the initial accepted-develop seed and subsequent verified-publisher source
  facts. An unreviewed remote tip is never accepted. New deployments require this
  descriptor; omission retains old same-source compatibility only.

`owner_policy_task_source(config,issue,project,materialize=...,current=...)`
pins `stokowski_source.py` before calling its
`read_project_source(config,identifier,policy)` API. Artifact/catalog construction
requalifies the original per-instance selection without fetching, writing or
constructing another `CurrentWork`. Only the exact
`project_source_not_materialized` refusal allows a fresh eligible native
candidate to acquire a selection. That route requires the actual guarded owner
`CurrentWork`, pins `native_harness_linear.py`, obtains its trusted
`accepted_project_source(current,project_id)` result and passes it to
`stokowski_source.acquire_project_source(current,identifier,policy,accepted)`.
Other reader refusals propagate without repair. Both source APIs return the same
six fields: `source_checkout`, `base`, `branch`, `tree`, `evidence` and
`acquisition_ref`. The compiler maps those into its task contract. 129 owns
acquisition and its proof reader; no compiler-specific clone or source queue is
added. Root's sealed descriptor supplies the repository, develop branch, approved
origin, source repository, accepted seed head/tree and accepted-fact path using
the acquisition module's supported field names. The origin/custody descriptor
does not require private repository visibility: OffMenu has public-source intent,
while credentials, private operational/household data and restricted bodies keep
their existing rights and private custody.

The manifest, handoff, qualification request and admission source bind this task
head/branch, while control module hashes, capacity policy and provider code stay
bound to the installed control source. Source inputs are compared to exact Git
blobs at the task's accepted base. A later verified accepted head can be selected
for a new issue without changing Root's policy/configuration or retagging an old
unit. The original source selection reference is retained in admission inputs.

Postcoding producers use `owner_policy_contract` and
`owner_policy_validation_targets(config,issue,candidate_root=None)`. Targets are
only explicit sealed finite targets or the qualified plan's check, using exactly
one of the three permitted delivery-test modules, a class and a `test_` method.
No arbitrary command/argv is accepted. An optional candidate root validates the
actual class/method with AST parsing, never imports. Already admitted finite
units retain their original native source evidence; these accessors do not
manufacture qualification receipts or rewrite that source. 122/129 own the
existing postcoding candidate/validation/review wiring.

An explicit finite contract may also carry Root-sealed `source_outcome` metadata:
`full_issue_contract` (boolean), `team_id`, `description_sha256` and
`done_state_id` (UUID or null). Full-issue closure requires a Done state and is
forbidden for UIF-102 and UIF-130. The candidate reader compares the initial
description digest, actual team and completed Done state with those sealed
values. A workclass may instead seal `source_outcome:{full_issue_contract:true}`
(or false); the compiler binds the initial authoritative issue description,
actual team and single completed Done state into the original qualification
selection. Genuine qualification then carries that fixed metadata into the
derived contract. Issue text and qualification proposals cannot set this flag.
125 owns outcome consumption and fresh effect qualification; these compiler
fields do not write Linear, publish source or establish completed delivery.

`CurrentWork.candidates` calls `stokowski_prepare.owner_policy_candidate` only
for an uncatalogued issue. It checks the guarded source and fresh native Linear
identity, admitted project, assignee, Todo/In Progress state and exact completed
dependency set. A known native dependency additionally needs the original
`_reconciled_unit` boundary. It derives manifest/request/claim/config/handoff
bytes under deterministic private paths and invokes the existing
`prepare_publication` producer through an internal current-owner capability.
The local owner observation represents that guarded protected coordinator; it
does not claim a fresh GitHub login or authentication by a JSON boolean.

Without an explicit contract, the workclass requires the exact Matthew assignee,
no delegate, selected label, admitted project and completed dependencies. The
existing read-only `_qualification_boundary`/`qualification_child` creates one
source-pinned request through the same provider/Pool path. It uses 129's shared
`clone_current_workspace(source,path,head,branch)` helper, never a second clone
implementation. The proposal string encodes a strict typed plan: matching issue
UUID/head, `rights:source-only-synthetic`, at most four allowed files, only allowed
source inputs, bounded requested behavior and one affected unittest method.
Missing inputs or nonconforming plans stay held.

Promotion independently rechecks the original request/spec, output digest,
stopped successful result and exact Pool lease binding with finished/succeeded
status. Only then may the trusted owner compile it under the sealed delegation.
A bare output, label, issue body, saved diagnostic or agent-declared right cannot
replace those checks. Original intent, lease, result and input history remain;
no retained qualification is launched again.

When native harness boundaries exist, compilation requires their actual fresh
verified permit. The latest native candidate observation is consumed by one
callback inside `continue_native_harness`, before `_successor_boundary` and
before its `finally` clears the permit. Every candidate is freshly rechecked
against the tracker. Ordinary polling outside that window holds preparation;
no permit is persisted, copied, synthesized or weakened. Stokowski still owns
polling, ordering and final coding admission; this is no new queue or controller.

Existing files are immutable: conflicting or partial preparation is held for
reconciliation, never replaced with a new attempt identity. The existing producer
owns publication locking, journal, fsync, runtime materialization and catalog
write. No coding child, lease, service, external job or merge is started by this
compiler. The next native candidate pass adopts the entry and all existing
workspace/provider/resource/ownership gates remain in force.

After the existing root seed/static catalog grants, a dynamic append is accepted
only if the same sealed contract and actual immutable inputs derive its exact
manifest/request/admission entry. Prefix bytes/entries remain append-only;
repeated identities, arbitrary appends and altered admission pins refuse. This
does not grant replacements: use the existing explicit replacement protocol.
Source adoption needs a newly qualified policy at the new accepted source and
preservation of existing seed/history, never relabeling old execution receipts.

The focused fixture is
`python -m unittest test_stokowski_owner_policy_intake.OwnerPolicyIntakeTests.test_two_contracts_native_boundary_and_refusals`
with the existing pinned interpreter and `PYTHONPATH=src:tools/delivery:tests/delivery`.
It runs the real producer, catalog/admission and native candidate paths for two
synthetic units, including a delegated future UUID without a sealed per-item
contract. It exercises the actual verified native consumer/callback and checks
the permit disappears outside it. Root filesystem custody, provider metadata and
model completion are explicit fixture boundaries; original Pool request/result
verification, producer and catalog operations remain real. It performs no actual provider,
coding, service, tracker or production operation.

## Role and profile contracts in the current source

The control cut `5b8ca36e3a212d60db7b74bb8ccb37e3993bb01e` extends the finite
Python compiler above with explicitly protected source roles and JavaScript
profiles. These are source capabilities; actual adoption and repeated complete
delivery remain separate acceptance evidence in UIF-130/UIF-159.

The [maintainer toolchain](../maintainer.md) specifies the repository's Node 24
and Python 3.12 CI baseline. Actual execution additionally pins the interpreter,
Node/runtime custody and consumer source; another project's toolchain has to be
qualified separately rather than inferred from this repository's CI versions.

- `task_source_roles.control_repair` selects exact reviewed infrastructure
  source by protected issue/project/role association. Ordinary product work
  retains accepted-develop acquisition and its original reference. A missing
  test in the product tree cannot be supplied by silently using control source.
- Finite `javascript_validation` associations bind exactly `issue_id`,
  `project_id`, `source`, `scope`, `input_paths`, `test_paths`, `output_paths`
  and `tap_tests`. Source names the original repository/head/tree/branch;
  the resulting candidate has its own derived branch/head/tree and output pins.
- The reusable `web_intake` role fixes project/team, allowed files, test paths,
  TAP count, resources, timeout, acceptance, source-only-synthetic rights and
  worker source pin. Real qualification spec/authority/intent/result/output and
  Pool custody precede contract derivation. Issue text and a proposed role name
  cannot extend that policy. New warranted units inside the same approved role
  do not require a new Root seal for each issue.
- `owner_policy_web_intake(..., require_admission=True)` rechecks the original
  catalog/admission and manifest/input hashes. Publisher preparation constructs
  the six-field role proof from this reader; the worker cannot supply it.
  Complete-tail preflight checks presently knowable validation/review/publication
  capability before avoidable model/Pool/preparation effects, without demanding
  future output, review or job facts.
- `delivery-javascript-focused` uses fixed Node argv: `/bin/node --test
  --test-isolation=none --test-concurrency=1 --test-reporter=tap` followed by
  exact admitted test paths. All seven TAP summary fields must match: tests and
  pass equal the authorized count; suites/fail/cancelled/skipped/todo are zero.
  The Python unit and existing enrichment profiles keep their original readers.
- Material OffMenu ingredient-metadata work additionally binds the reviewed
  optional semantic descriptor and measured context through phase-scoped
  contract alignment. Its six-file union, two tests and declared count 23 are
  adapter authority for that contract, not universal framework defaults or
  evidence that application tests actually passed.

The source selectors, role compiler, native runtime, metadata/refill consumers
and protected publisher must agree on repository/project/owner and original
operation identity. The current source still hardcodes OffMenu in several of
those shared paths. The [multi-project verification gap](delivery-architecture.md#multi-project-verification-gap)
therefore remains explicit even when a two-route or repeated-unit fixture passes.

CQ's first [UIF-179](https://linear.app/maldous/issue/UIF-179) handover is a read-only
analyzer-version assessment. Qualify its actual source/input/output, executor,
privacy and owner-review path; do not require a Go build, GitHub mutation or
future coding/release receipts for that unit. A finite Root-pinned unit is not
the reusable admission/refill end state. Keep that remaining CQ gap independent
of legitimate OffMenu restoration and unrelated eligible work.

After verified service handover, ordinary unit selection, admission, execution
and continuation belong to the platform and existing owners, not Morgan/Gateway
manual scheduling or per-unit policy/state/publisher intervention. Their normal
user interface is [service start, stop and report](stokowski-current-service.md#supervisory-interface-after-verified-handover).
Existing change control and current authorized migration still apply; this adds
no blanket pause or another approval before every already-admitted unit.

## Versioned selection and immutable operation snapshots

Read changing project inputs from the existing protected configuration and
authoritative project state through the qualified reader. Derive selected
repository/source, role, toolchain/profile and permitted outcome from that
versioned binding; an issue description cannot supply protected context. Bind
project/team/repository identity, configuration/schema version, accepted
head/tree, authority/policy/input witnesses and admission/lease facts when the
operation is admitted. Task IDs, original revisions and concrete path hashes in
that snapshot are evidence, not a reusable mechanism's hardcoded defaults.

A later ordinary unit may resolve a newer accepted binding without a source
edit or manual rewrite per issue. Existing or unknown units keep their original
snapshot and operation identity for reconciliation. Never refresh an unresolved
unit onto current source, silently reinterpret assessment as coding/publication,
or borrow OffMenu permissions for CQ. New bindings remain limited to
the supported project, role, toolchain and owner-reviewed outcome.

Verify selection with successive eligible units whose source/configuration
changes, cross-project and wrong-role refusal, duplicate intake/retry and restart
from partial/unknown state. Unknown or incompatible active adoption schemas
hold. Current inputs are established directly under canonical V1 with reviewed
requirements and retained prior-state custody, never active legacy translation.
A changed requirement is not permission to discard old fields, waive validation or
reissue an uncertain operation under a fresh ID. Current legacy fixed routing
and finite assessment boundaries described above remain scoped restrictions
until their own reviewed replacement is qualified.
An authorized read-only/no-op reconciliation uses the original snapshot and
reports unresolved facts without editing it, allocating a new attempt or
expanding the selected project role.

## Canonical V1 operation and current inputs

[The schema](../../contracts/native-adoption-v1.schema.json) defines exact closed
record shapes: `version: 1` and the specified V1 `kind`. Unknown kinds, keys and
versions refuse. Its `x-semantic-rules` are mandatory cross-record/actor checks;
JSON Schema alone cannot prove them or grant authority. This is not a registry.

`native-adoption-operation-v1` requires `operation_id`, `owner`, `project_scope`,
`baseline`, `target`, `current_facts`, `target_proposal`, `source_package`,
`source_acceptance`, `impact`, `alignment`, `mechanism_pins` and
`artifact_namespace`, plus `version`/`kind`. Epochs have exact `head`/`tree`;
references are exactly `{path,sha256}` over raw bytes. Unknown final target
means no sealed instance yet, not a dummy hash. Future stage captures, settings
and activation/PID receipts are absent from the intent prerequisites.

`native-adoption-current-facts-v1` binds fresh authoritative requirements,
configuration, policy, review template, state, selection and original unit
identity/source/generation/qualification/attempt evidence. Provenance records
`direct-authoritative-v1`. Each configuration/policy/template/state/selection
fact reference resolves a typed `native-adoption-runtime-facts-v1` record:
fresh complete observed bytes, full authorized V1 payload, requirements,
authority and independently bound semantic fingerprints. Its authorized payload
uses the actual runtime definitions, not an abbreviated replacement file.
Only target-proposal references identify full runtime files eligible to write.
Those files validate `runtimeConfiguration`, `runtimePolicy`,
`runtimeReviewTemplate`, `runtimeState`, `runtimeSelections` and actual readers.
No generic projection or `retained_fields` decoder replaces service files/history.
Opaque old
observations are evidence only;
neither old prepared rows nor a legacy parser creates current V1 authority.

Actual role-based grants bind parent role, project/team, producer source pin,
scope, rights and acceptance, with paired optional web-role/initial-state data;
preserve their authorized order and actual role/profile associations. Inert
unknowns remain only where the validated runtime schema permits them or as
original evidence, not in a new authority envelope. Unknown permission-bearing
authority holds rather than becoming an inert default. Policy
delivery-tail source and template SHA equal the actual policy source and exact
template bytes. Qualify before and target full template bodies against their
configuration/policy/source/package references before permitting a typed hash
change. This preserves the template-pin requirement without a conversion layer.

The actual template preserves source/installation/producer/grant security bounds
and does not reference the policy file that pins it, avoiding a content-hash cycle.
Package manifests/closures
exclude their own descriptors and the operation/proofs referencing them. State
fingerprints hash the complete actual state bytes, without dropping history or
unknowns. Only the adoption header review binding excludes its own `review`
reference. Each selected-header row binds `identifier`, `before_fingerprint`,
`after_fingerprint`, `invariant_identity`, `invariant_source` and
`invariant_generation`, with exact current state/config/selection refs and
selected identifiers. Actual `target_state` and `target_selection` byte references
are required in target proposal and selected header and must agree.
`allowed_header_changes` names exact reviewed pointers and before/after hashes;
compute the unchanged projection by removing only those supported header paths.
Reject any other state/history/intake/epoch/effect change.
Whole before/after/unchanged fingerprints, Root review,
`header_only: true` and `no_history_or_effect_changes: true` are mandatory.

The seven existing semantic IDs/order remain `current-owner-code-config`,
`owner-policy-new-role-profile-associations`, `generic-current-review-template`,
`boundary-current-context-UIF-102`, `boundary-current-context-UIF-117`,
`current-state-header` and `publisher-role-capability`. Each has all seven axes:
`schema`, `source`, `scope_permissions`, `validation`, `review_publication`,
`outputs`, `recovery`. Historical issue strings are semantic slot labels; actual
selected issues/headers/project permissions come from verified facts. No fixed
head, grant count, path count or executed issue list is part of the mechanism.

## V1 actor and phase interface

All actors take the same `operation_ref={path,sha256}` and separate `phase_ref`
for `native-adoption-phase-v1`. Finite phases are `describe`, `prepare`,
`baseline`, `prepared`, `installed`, `validate`, `intake`, `seal`, `apply` and
`reconcile`; `proofs` supplies actual references at the appropriate phase. There
is no legacy `asset_plan` key bridge or separate consumer plan. Pure APIs grant
no authority. Exact actor APIs are:

| Surface | Interface |
| --- | --- |
| Assets/observer | Pure `propose(current_facts, target_proposal, source_package)` before captures; `prepare(operation_ref, phase_ref)` and `observe(operation_ref, phase_ref)`. |
| Settings/consumer | `build_settings(operation_ref, phase_ref)`; `validate(operation_ref, settings_ref, phase_ref, mode='semantic'|'intake')`. |
| Sealer | `seal(operation_ref, phase_ref)`: approved V1 operation/current-fact/package byte copies and manifest only, no old-reference rewriting or application imports. |
| Operator | `render(operation_ref, phase_ref)`, separately admitted `execute(operation_ref, phase_ref)` and read-only/no-op `reconcile(operation_ref, phase_ref)`. |

Consumer settings use that same operation/current selection/package and separate
actual stage-capture/Python/runtime proof refs. Stage proofs bind the operation,
source, actual actor and evidence. Source packages include actual static/Git/import
closure and fixed observer/assets and consumer/settings sibling filenames from
the schema. Root stdlib components never import application code. These are
source implementation obligations, not claims earlier code, fixtures or current
data already satisfy them. Root owns final integration; existing source owners
implement and reviewers qualify their own exact V1 pairs.

## Actual runtime files and late proof bodies

`runtimeConfiguration` retains the actual CurrentConfig V1 required fields:
`version`, `owner`, `runtime_root`, `catalog`, `source_head`, `source_sha256`,
`workflow_sha256`, `policy_sha256`, `installation_sha256`. Its twelve supported
optional extensions retain route/intake, completed validation/executor, catalog,
review/template/rework, boundary and owner-policy fields. The nine-field service
binding is not replaced by a generic adoption configuration or by putting
authority into `retained_fields`. Existing exact runtime reader constraints
remain mandatory in addition to the common schema.

Actual policy remains `offmenu-owner-policy-intake/1`, retaining owner/source/
branch/runtime/expiry/resources/provider/installation/contracts and typed
workclass/project-source/role/profile fields. Canonical `new_work` is solely
`{version:1,grants:[...]}` with role-based grants: `parent_role`, `project_id`,
`team_id`, `producer`, `scope`, `rights`, `acceptance`, and paired optional
`web_role`/`initial_state`. Preserve actual ordered authorized producer pins,
scope, rights and acceptance. This is direct current V1 semantics, not the old
parent-ID V1 reader or a V2 tag change; actual Python consumers must be updated
and tested for this sole meaning. Delivery-tail V1 retains controller, source,
Python, project/profile bounds and exact review-template SHA.

Actual `native-review-template-v1` keeps all existing template fields:
owner/reviewer/project, source head/pins, installation hash, derived source root/
resources/acceptance, validation receipt, provider/model/effort/timeout,
stopped-child/read-only role and Git-author/source-repository producer. Existing
source/installation/provider/reviewer independence checks are not removed.
Runtime state and selections retain their complete actual payloads, including
history and unknown fields; observation/projection records are never installed
as their replacement. Baseline/installed verification invokes actual
`stokowski_adapter.CurrentWork(...,read_only=True)`, `current_config` and
`CurrentWork.guard()`. Prepared byte-only source is explicitly static-only,
never a fabricated CurrentWork or `.git` directory.

The baseline observation calls the existing installed engine against its actual
installed files and records the result as evidence. It does not feed the new
authorized fact declaration into that engine or claim observed older nested
bytes are already canonical. Prepared/installed target checks instead use actual
canonical V1 target bytes and explicitly aligned target readers. The adoption
reader has no old-format parser, conversion, wrapper decode or dual-version
fallback. Both observed and independently authorized facts stay distinct and
source-bound; their equality or permitted semantic changes require actual proof.

Static manifest and import closure V1 records carry `source:{head,tree}` and
`files:{relative:sha256}`. Git evidence V1 carries that source, independent
`repository` and byte-only `source_root`. Actual target objects/index and exact
static/import union/fixed siblings must agree; independent repository HEAD need
not be target for prepared checks, while installed source requires actual target
Git HEAD/tree. The observed user tree and explicit Root-custodied evidence
repository are distinct existing fields, never an implicit path fallback. Actual
repository ancestors, Git metadata/config/objects and unavailable-object refusal
must qualify before Git reads, including objects-only reconciliation. Changing
that source trust boundary does not qualify the bound mutable runtime: data
purposes, exact binding, FD namespace identity, prestate capture, create-only
installation and lock conditions require their own evidence. Capture/install is
an explicit two-step gap, not an atomic content CAS; original attempts and
uncertain prefixes are retained. Keep immutable Root trust strict; see
[`native-adoption-operator.md`](native-adoption-operator.md#source-and-mutable-data-custody).
Package locations bind prepared/installed source/runtime roots,
artifact root and sibling directories as data. Operator basename is
`native_adoption_operator.py`; `native_harness_adoption.py` is the separate
unprivileged router. Root-approved `native-adoption-copy-readset-v1` binds exact
source path/hash/byte-length/UID, authority and destination-relative/UID/GID/mode
rows under fixed approved namespaces, with Git/static/import evidence. Copy
identical approved bytes without reference rewrites, overwrites or link/ACL
surprises. A stable Root operation reference can reside outside the create-only
target; every actor still consumes that same reference.

Publisher UID984/GID976 emits `native-adoption-publisher-sample-v1` with
actual stage/source/time/operation/phase, controller config raw SHA, publisher
config/closure hashes, module/dependency pins and the returned native V1 public
view. It also measures `publisher_project_ids` and `owner_python_sha256` from
the actual selected validated native policy. `publisher_policy_provenance` binds
`source_ref`, `phase`, `source_role` and `mode`: baseline uses current sealed
policy/before; prepared uses candidate approved public spec/target validated by
candidate code; installed uses actual current sealed policy/target. Code pins
bind the reader. Never derive these values from expected project scope or the
UID1000 Python proof, or describe prepared facts as installed. It cannot attest Root transport or its enclosing evidence hash. The fixed
API is `native_publisher_invocation.native_publication_capabilities(base)`;
`_Host()._sealed()` and fixed closure validation precede any fixed private
config/hash read. No private body, secret or transcript enters this sample.

Root independently constructs `native-adoption-publisher-observation-v1`, binding
`operation`, `phase`, `stage`, `source`, time, actual UID0, immutable `sample` ref
and the same measured `publisher_project_ids`, `owner_python_sha256` and
`publisher_policy_provenance` copied exactly from the sample, plus
`transport:{submitted_payload_sha256,evidence_sha256,root_actor_uid,process_pid,exit_code}`.
The first digest hashes exact submitted stdin **including its newline**; the
second hashes exact stdout sample bytes only. Neither hashes the Root composite;
stderr is excluded. Root verifies successful actual process/exit, sample actor
and matching operation/phase/source. Stage proof resolves this final observation,
not the UID984 sample alone. Kernel proof remains independent.

Both observer and consumer receive exactly
`{operation_ref:{path,sha256},phase_ref:{path,sha256}}` on stdin, encoded as
sorted compact JSON with ASCII escaping, nonfinite rejection and one final
newline. Pure assets/settings CLI takes `--operation-ref JSON --phase-ref JSON`
and a finite mode; the Root-only sealer uses the same pair. The UID1000 renderer
uses the fixed approved stdlib program and separate refs as data. Consumer
settings is exactly `phase.proofs.consumer_settings`, also equal to the API
settings ref; semantic/intake mode comes from the finite phase, not a selector.
Baseline observation never requires itself as an input.

Settings reference explicit `native-adoption-current-work-readback-v1`,
`native-adoption-python-proof-v1` and `native-adoption-runtime-proof-v1` bodies.
They bind actual APIs, interpreter/isolation/dependency and physical runtime/
source/install/Git/closure observations, not just typed JSON. Original intake evidence uses stage-truthful APIs and a prior independently
sealed baseline observation; see [the original-intake evidence contract](#stage-truthful-original-intake-evidence).
It preserves original identity/source/generation/qualification/attempt without
input rewrite or replay. Actual seven-consumer proof carries all seven IDs/axes and the same
operation, full header, CurrentWork and publisher evidence. Declared check labels
cannot substitute for executing and verifying those readers.

`operation_id` is Root's stable intent-derived SHA over owner/project scope/
baseline/target and the current-fact provenance `intent_nonce`; it is not the
operation byte SHA. Exclude operation/proposal/package/reference hashes from
that derivation. Operation impact/alignment bind pre-bootstrap current/desired
source-contract intent, with no operation-byte or future-stage reference.
Actual detection/pre-effect alignment is late phase evidence binding the same
operation. Neither operation→alignment→future-stage cycles nor template/policy
raw-hash cycles are permitted.

Actual proof freshness and future-clock skew limits are explicit Root-authorized
current facts, not defaults derived from old captures. Kernel proof bodies bind
actual observing actor UID0, the three existing locks, before/after phase,
quiescence/children and selected lease evidence. The ordered lock rows remain
closed five-field records: shared-root-coordinator and runtime-coordinator are
UID1000 at their exact bound application paths; publisher-repository stays UID0.
Physical application lock GID1000 and mode0600/0664 are independently checked;
this is not a generic owner exception. Original qualification, origin and completed Pool
references remain original evidence in intake readback; no new admission/claim
or old-proof conversion is permitted. The Root-approved copy-readset carries
explicit count/byte bounds and authority before any create-only byte copy.

Source ownership remains explicit: 129 assets/observer, 123 sealer, 127 settings/
consumer, 128 operator/hooks and 126 detection/impact. Root coordinates required
actual `protected_owner_install`/`stokowski_adapter`/`stokowski_prepare` and
`native_harness_linear` reader alignment with the existing source owners. The
bounded named-reader scan found the old template discriminator in adapter and
prepare; it did not establish a JS reader requiring an edit. Preserve applicable
JS validation/profile semantics and qualify any actual affected JS reader rather
than guessing a namespace-wide replacement. No implementation or interoperability
is accepted by these schema/docs changes.

## Existing native integration binding V1

The same Root-selected producer/reader contract is `version:1`,
`kind:native-integration-binding-v1` with `repository`, `pr_number`,
`issue_id`, `project_id`, `owner`, `unit_sha256`,
`packet_sha256`, `head`, `base`, `tree`, `head_branch`, `policy_sha256`,
`capacity_policy_sha256`, `validation_operation_key`, `outputs` and
`publication:{plan_sha256,qualification_sha256}`. Build it directly from actual
fresh admitted-unit facts. `pr_number` is null for fresh intent, or positive only
when the actual PR was independently qualified at admission with the same full
plan/qualification/source/owner/permission and journal bindings. This is not the
old PR-first body. The null intent is never mutated after creation; a subsequently
verified created PR is recorded only in its journal. There is no `source_projection` variant, old
binding retag or control-source substitution for the product unit's source.

The binding also requires `full_issue_acceptance_sha256` on every instance:
SHA or null, giving one exact 19-field shape. It is the canonical fingerprint of
the actual seven-field acceptance `{version:1,issue_id,project_id,owner,
decision:accepted,scope:full-issue,evidence_id}`, distinct from raw proof-file SHA.
Null permits unit-scoped outcome/refill only: report
`merge-verified/full-issue-acceptance-unbound`, never whole-issue Done or a missing
key exception. Non-null still requires current owner/profile full-issue authority,
all acceptance criteria, independent Root-authorized validator and raw proof,
and matching issue/project/owner/scope. Protected authority proof remains separate.
No available producer means a full-issue-only hold, not fabricated acceptance.

Publisher configuration dispatches by its explicit V1 `kind`:

- `native-publisher-platform-config-v1`: exactly `version`, `kind`, `appId`,
  `installationId`, `repositoryId`, `publisherUid`, `publisherGid`, `logicalOwner`,
  `sourceHead`, `codePins`, `pythonSha256`, `native_policy`. Actual protected-reader
  integer/safe-range and Root identity checks remain. These are fresh Root
  platform facts for capability/fixed prepare only. Refuse unit effects,
  workspace and credential use before actual unit association.
- `native-publisher-unit-config-v1`: inherits those same common facts and exact
  authorized `native_policy`, adding actual fresh complete `binding`, full
  `snapshot`, `plan`, `workspace`, current `integration_admission`.
  `snapshot.native_runtime` has exactly `issue_id`, `project_id`, `owner`,
  `unit_sha256`, `packet_sha256`, `source`, validated from the actual unit.

No platform body has unit fields or continuation. No worker expands policy or
adds continuation; a continuation is a separate actual Root same-operation grant.
`selected_config` is only the producer-owned transaction native-config for the
actual operation, with no base-binding-fingerprint fallback. `derived_config`
validates platform-to-fresh-unit purpose, full facts and policy inheritance.
Owner129 owns protected installer/loader and publisher validation; owner127 owns
fresh unit production. Actual full nested validators and custody remain mandatory;
do not export private bodies, clone an old unit, insert dummy identities or use
old binding/config branches. Separate pending `release-promotion-v1`/version1
needs its own exact frozen release authority, granting no main/tag/production action.

The pending release-promotion-v1 boundary here concerns admission through the
current publisher platform/unit configuration; it does not remove the separate
standalone ReleaseController full-authority contract. Its directly constructed
V1 inputs must retain all thirteen binding fields, complete
candidate/policy/qualification, exact ten-field authority, independent review,
canonical main-tree readback and immutable tag semantics. Standalone synthetic
tests and matching authority JSON establish no installed publisher or release
permission. Current native-publisher-unit-config-v1 still accepts only
native-integration-binding-v1; no release binding/config/producer is admitted by
this paragraph. Historical version3/config2 records remain unchanged evidence
with original reconciliation holds, never retagged or replayed.

Existing [delivery-handoff V1](../../contracts/schemas/delivery-handoff-v1.schema.json)
and native-harness security/source/validation/review semantics remain. Publisher
binding outputs are a path-to-raw-SHA map; the handoff's outputs remain its
reference array. Both are built from actual unit facts, not an old-format bridge.
Canonical fingerprints retain existing sorted compact JSON, ASCII escaping and
nonfinite rejection; raw file SHA remains a separate byte-hash domain. Root
brokers actual producer127/reader129 field agreement and required runtime source
updates. The metadata schema does not accept their code or complete the package.

## Original unit and invocation preservation

`native-adoption-original-unit-v1` retains identifier/project/role and original
qualification/attempt refs, and uses `identityRef`, `sourceRef` and nullable
`generation`. `identityRef` resolves `native-adoption-unit-identity-v1` with
`category`, `fingerprint`, `evidence` and a named fixed `reader`. For `native-unit`,
compute the fingerprint of the actual `CurrentWork.gate_binding` **dict** and
prove generation absent/null. For `retained-intake`, use the independently
qualified original intake record from the actual pinned original-source
`owner_policy_qualification_record`/original store and retain its actual generation SHA. No fabricated generation hash or
raw artifact SHA replaces semantic identity.

Header `invariant_identity` equals that verified fingerprint;
`invariant_source` equals `sourceRef` raw SHA and the loaded actual authoritative
seven-field task source where applicable, never the controller source H.
`invariant_generation` has the same category-qualified null/SHA meaning.
Intake requires `phase.proofs.selected_original_unit` resolving exactly one
current-facts entry with the same project/role/identity/source, plus the exact
consumer settings ref. No first-entry/issue/argv selector is allowed. Intake
returns that one retained-intake proof; semantic mode checks all seven slots.
Missing unit facts hold the affected unit, not all historical work.

CurrentWork invocation aggregate has one closed shape:
`{version:1,kind:native-publisher-invocation-state-v1,binding,selection_sha256,
capability,invocations,history,continuation,recovery_observation}`.
Its `binding` is actual seven-field `OwnerBinding`: `issue_id`, `project_id`,
`owner`, `packet_sha256`, `operation_id`, `phase`, `unit_sha256`. The operation ID
is the existing publisher transaction fingerprint, not a new lease. Fresh state
has `history:[]`, `continuation:null`, `recovery_observation:null`; future epochs
use this same shape. The privileged per-call immutable receipt keeps its
**distinct** existing `native-publisher-invocation-record-v1` kind and
`intent`/`terminal` body, validated by actual NPI with original capability/UUID/hash.
The withdrawn aggregate `...-record-v1` proposal is not an active alias.

History contains only canonical prior V1 states/refs with original capabilities
and receipts. Continuation needs explicit current Root same-operation authority
and known terminal/stopped calls. Narrow pre-admission refusal recovery observes
the same UUID and proves actual not-found with null receipt/response under its
original capability. Pending/running/unknown stays observe/hold on that UUID.
Historical minimal1/version2 graphs keep their original bytes, capability,
identity and unknown holds; effect selection returns
`historical-operation-reconciliation-required`. Do not convert them, create a
continuation or start a fresh same-unit attempt to bypass an existing invocation.

Resource schema uses positive integer CPU/memory, nonnegative integer output,
and finite exact-eighth I/O starting at `0.125`, matching actual
`symphony_capacity.resource_values`. Actual primitive type checks still run:
JSON Schema mathematical integers can accept `1.0`, while the Python reader
requires an integer. Never round weights or raise an authorized ceiling.

## Stage-truthful original-intake evidence

Original qualification and current admission are separate. The fixed consumer
`--capture-original` flag uses the same canonical two-reference stdin and
intake-phase settings, with stage **baseline only**. Under the actual original
source/runtime it calls `owner_policy_qualification_record` and
`_owner_qualification_proof`, requalifies the real
original Pool/intent/result association and returns only the existing raw
six-part `{spec,authority,intent,result,output,pool}` observation. It creates no
lease, job, claim or evidence file. Root's fixed parent verifies actual actor,
source/closure/custody and transport pins before sealing the observation and
constructing a prior baseline `originalIntakeProof`; unqualified stdout is not
Root proof. No generated script or Root application import is introduced.

For validation, existing `phase.proofs.original_intake` selects that independent
**baseline** proof for the same operation and exact original unit. Baseline
validation reruns the original reads and compares the entire sealed snapshot.
Installed validation reopens that proof and immutable original evidence,
qualifies the actual new runtime, and independently calls current
`stokowski_web_intake.derive_contract` with current role permissions and verified
original selection, full product Source7, plan and qualification facts. It never
runs old source against new configuration or feeds an old policy into the new
active validator. Missing permission, Source7, linkage or a failed derivation
means a selected current-admission hold; it does not erase original qualification
or permit a positive installed proof. No material-reader qualification is
implied by source tests.

The existing 19 fields and version remain. `apis` lists only the stage's actual
finite calls. `configuration` and `current_work` describe the outer stage; the
original source/Python provenance remains in the sealed baseline observation.
`current_work` is the exact existing `runtimeProof.evidence` readback carrier;
there is no `phase.proofs.current_work`. Baseline `evidence` refers to the raw
six-part observation; installed `evidence` refers to the prior baseline proof.
Original qualification/attempt/origin refs remain immutable; `finished_pool` is
the original terminal result ref only after real Pool/intent/result correlation,
not a new Pool-row file. `current_admission` remains readback-only, false and
no-new-claim. These forward references add no settings/phase slot or self/future
hash dependency.

## Retained metadata and selected reader outcomes

Retained native selections can be observed for metadata and recovery while
their actual current readers remain held. The shared settings module validates
the complete original identity, source, raw references and authority before
classifying a reader outcome. Its closed observation uses purposes
`metadata-recovery` or `current-context-validation` and reader outcomes
`returned`, `held` or `not-executed`. A returned read-only call grants no effect
admission. Only an independently declared, exact source-qualified refusal can
be witnessed as held; malformed inputs and unknown errors remain failures.

The existing state-header recovery axis carries `selected_readback` for every
selected identifier. Baseline `current` records the actual original-source
expectation; `required` contains explicit prepared and installed expectations.
The shared stage materializer selects the applicable expectation in consumer
settings, with baseline retaining installed requirements as future requirements.
Boundary recovery uses the same observation for its actual bound identifier.
Prepared remains static-only with all selected readers `not-executed`; installed
and baseline run the fixed actual selection, context and unit readers. Full
state, selections, original UUIDs, history and raw fingerprints remain intact.
The raw witness stays in `selection_measurements`, reached through the existing
runtime/readback evidence chain. No new proof slot or runtime mode is added.

## State expectations across a quiescent cut

The consumer resolves its expected state through the shared
`resolve_runtime_state(graph, stage)` before opening the runtime observation.
It checks the resolved Ref, complete body and semantic fingerprint, then
requires the raw runtime sample to use that exact Ref and stage. The shared
`state_stage_declarations(graph, stage)` supplies the same independently derived
expectation in settings. Only state-header recovery `whole_state_sha256` may
change with a validated cut; other axes and `selected_readback` remain strict.

Initial baseline F and prepared T0 stay immutable. Post-stop baseline Q and
installed TQ require the same validated operation-bound cut and qualified finite
lifecycle relation. The original intake proof remains anchored to its original
F readback. The private Root adoption attempt is opaque provenance to the SDK;
the consumer adds no attempt-body reader or alternate cut parser. This is
distinct from the original terminal Pool result used by original-intake checks.
