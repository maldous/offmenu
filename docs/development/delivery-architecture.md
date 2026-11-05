# Discovery, delivery and maintenance architecture

Current native-adoption source work follows
[one canonical V1](project-aware-intake.md#canonical-v1-operation-and-current-inputs).
Historical component/readset descriptions are evidence, not an active adapter
or permission to translate prepared inputs. Installed service and eventual
coherent V1 source remain separate facts.

The [repository standard](../standards/repository.md) and retained ADRs define
source decisions; [task routing](task-routing.md) defines accountable owners.
[ADR 0005](../adr/0005-autonomous-integration.md) adopts Stokowski for admitted
coding and evidence-bound integration. Earlier Symphony records and the existing
`symphony_*` implementation filenames remain historical provenance and compatible
interfaces, not a second current orchestrator. Standard 2.3.0 adopts
[ADR 0006](../adr/0006-typed-extraction-validation-and-refill.md), including a
separate reviewed-extraction origin that never fabricates a coding attempt.

The [developer workflow](../../tools/delivery/README.md) contains execution and
recovery commands; [verification evidence](../../tools/delivery/validation.md)
separates exercised behavior from configuration. Linear owns the current phase
and evidence links. This guide owns maintained architecture, not a duplicate queue.

## Enduring platform-owned delivery

The current intent and acceptance live in the existing
[UIF-120 parent](https://linear.app/maldous/issue/UIF-120/deliver-the-native-platform-harness-with-developmain-release-delivery).
The current acceptance target is continuous delivery of OffMenu and UIF work,
including relevant
legacy issues and genuinely warranted new work from agents, code/test findings,
Stokowski, Windmill and authorized services. An initial queue drain is one cycle,
not the lifetime of the service. New findings require provenance, deduplication,
scope, rights and an acceptance contract before becoming executable work.

Existing Foo/platform and provider capabilities own ordinary discovery, intake,
planning, execution, validation, independent review, issue lifecycle, supported
recovery and refill. Morgan, Gateway and the human-facing assistant retain
accountability, authorized bootstrap/change control and exception handling;
they are not permanent substitute schedulers, coders or service operators.
Use the existing controller and provider interfaces rather than another queue,
polling manager or orchestration bridge.

Version and classify producer data, artifacts and retained operations against
their actual consumers. Correct stale attributes at their authoritative layer,
preserving originals and migration provenance. Repair demonstrated code defects;
do not weaken a valid contract to admit a stale record. Material contract changes
require an impact assessment, corresponding record/asset migration or update,
and compatibility evidence for valid history and fresh work. A failed job remains
failed when a separate, versioned derived artifact is useful; a derived discovery
result does not become coding or publication authority.

Supported automatic recovery uses bounded retry/backoff, idempotent reconciliation,
per-job isolation and the existing refill path. Unknown effects and unsupported
migrations retain their identities and expose an owner, evidence and next action
while unrelated eligible work continues. Acceptance requires repeated
platform-owned useful delivery, including subsequent justified work, with actual
admission, implementation output, review/publication/outcome and refill evidence.
Installation, a manual repair sequence or qualification-only output cannot prove
that complete loop. Deployment status and remaining proof stay in UIF-120/UIF-130.

The Foo-local capacity ceiling is 64 workers, with eight durable workers separate.
Actual useful concurrency depends on eligible work and resource/provider admission;
there is no requirement to occupy every slot or manufacture tasks. The established
develop/main model remains: develop advances while an exact release candidate is
frozen and exhaustively tested; only an accepted release is promoted and tagged on
main. Existing production, CIX, source/data and credential boundaries still apply.

After verified handover, Morgan/Gateway and the normal assistant interface use
the supervisory [START SERVICE / STOP SERVICE / REPORT ON SERVICE](stokowski-current-service.md#supervisory-interface-after-verified-handover)
contract. Start and stop are user-directed commands, not standing authority or
routine manual scheduling/coding/policy/state/publisher work. The existing
platform must deliver normal units and recover without manual pokes. Current
authorized restoration remains in scope; this documentation establishes neither
an active service nor accepted BAU.

Attempt the end state first and fix forward on demonstrated failures. Retain
required integrity checks, source/permission boundaries, original unknown effects
and recovery custody; do not create a repeating fallback/rollback workstream.
Keep OffMenu and migrated CQ profiles progressing independently under
the general harness. CQ's active source/tasks/leases remain with its coordinator
until verified per-unit handover. Its first read-only UIF-179 assessment needs no
Go build or publisher mutation; finite per-unit Root pinning still leaves a
continuous CQ admission/refill gap, not a gate on unrelated OffMenu restoration.

## General framework and project ownership

UIF is designed as a general harness for subprojects, including OffMenu and
CQ. The [harness contract](native-platform-harness.md#general-framework-and-qualified-project-bindings)
separates that design from the specific OffMenu bindings qualified in this
repository. Source presence, two Linear routes and synthetic OffMenu checks do
not establish general multi-repository operation or CQ support.
Each project's existing coordinator remains accountable for its requirements
and subtasks; CQ's ultimate coordinator is not replaced by this harness
documentation or by another framework planner. Root/Gateway retain the existing
framework change and exception routes.

OffMenu product semantics legitimately remain adapter-specific: source-only
rights, ingredient-metadata authority, application paths and expected tests.
General framework gaps are the repository/project restrictions embedded in
shared handoff policy, source acquisition, lifecycle metadata, refill admission
and publisher consumers. The existing `offmenu` module/path names alone are not
proof of a defect; the enforced identity and custody checks determine support.

## Multi-project verification gap

### Subproject contracts

The project descriptions below identify purpose and current evidence, not new
execution grants. CQ is the canonical name; earlier “CircularKey”
wording referred to the same project and must not create another identity.

| Project | Purpose and source/toolchain evidence | Authority, privacy and publication |
| --- | --- | --- |
| OffMenu | The [product North Star](../../README.md) connects household product/ingredient knowledge, cooking, consumption, planning and shopping. It explicitly distinguishes intended experience from available behavior. Repository `maldous/offmenu`; accepted product and installed control sources have separate pins. The maintainer baseline is Node 24/Python 3.12; each admitted profile still needs its actual fixed tool/runtime and source evidence. | Existing product owners and Root's shared integration/Linear authority remain in place. Household/profile/health information and held food-source bodies retain their specific rights and custody. The current source-only synthetic role is not corpus access or live ordering authority. Develop integration, reviewed main/tag release and product deployment are separate. |
| CQ | Its [revision-scoped README](https://github.com/maldous/CircularQuay/blob/74e17dd62ac83d6504d6589e9d7a46b26ee77252/README.md) describes workload-scoped delivery of secrets from existing stores, with optional identity/MCP controls. Repository `maldous/CircularQuay`; the owner-reported public source lead is `74e17dd62ac83d6504d6589e9d7a46b26ee77252`, tree `b47d902663d55c400498d0eebe6fbc68096613be`, on `feature/initial-implementation`. Git objects were inspected locally; this is not a UIF accepted-source/admission grant. Workflows pin Go 1.27.3 while `go.mod` declares 1.27.0. SDK/native workflow matrices retain their own exact targets and evidence. | The existing “CQ — Fix code and CI” coordinator owns its canonical checklist, task tree, active leases and all CQ Linear writes. Configuration stays client-side; existing loopback/SSH previews do not authorize another listener, hosted service or remote administration. Assessment uses source and synthetic fixtures, never operational secret values or provider credentials. UIF publication/release authority and the first transferred unit are unresolved until the CQ owner supplies exact pins; public source or CI badges do not establish a qualified release. |

CQ's coordinator remains `01a1a102-5d55-7593-96ea-0c9ef716faa7`.
Root exchanges the framework configuration and source handoff through that
existing route. Transfer only an explicitly selected unclaimed unit after
qualification; current coding owners, active leases and uncertain effects stay
with their original owner. The CQ owner's canonical checklist remains its home
for CQ work; this architecture guide records the shared migration boundary.

### Configuration preparation and verification

At the audited `5b8ca36e3a212d60db7b74bb8ccb37e3993bb01e` source cut,
`native_harness_contract._policy`, `symphony_tasks.PROJECT_ROUTES`,
`stokowski_source`, `native_harness_linear` and the native runtime/publisher
still bind OffMenu repository, project/issue identities or Foo publication paths.
The [current intake contract](project-aware-intake.md#role-and-profile-contracts-in-the-current-source)
documents the qualified profiles. Neither a generic language runner nor a new
project route proves the complete second-project path.

The [A/B assessment-context extension](project-aware-intake.md#explicit-protected-assessment-context)
and its paired C consumer `16319b4aa` have scoped independent source acceptance.
Actual project admission remains unproved. The extension carries protected original CQ source/unit authority into
read-only qualification, with a separate derived private branch and output
returned for CQ owner review. It does not convert assessment into coding,
publication, accepted delivery or refill, and does not replace the current
OffMenu controller/publisher contract.

The next bounded verification proposal should use two separately owned synthetic
repositories/projects with explicit accepted sources, disjoint writable/input
scopes, fixed toolchain/test authority and publication identities. Through actual
source-selection/compiler and native consumer callsites, it should establish:

- Correct project/role source selection, accepted head/tree/acquisition and
  candidate/output binding for both projects; no control/product substitution.
- Pre-effect rejection of crossed repository, project, source, test, rights or
  publication bindings, with no provider/Pool/publisher mutation on refusal.
- Isolation of paths, resources, review and publication evidence when one unit
  is blocked; a subsequent warranted unit uses its own normal admission.
- Same-operation recovery after a simulated lost reply without duplicate effects
  or changes to either project's historical receipts/readers. Synthetic OS,
  provider and remote API boundaries must be named; their success is not live BAU.

This is a proposal, not an admitted implementation or test result. Actual second
project source, toolchain, rights, coordinator and publication inputs must be
selected before code changes. Reuse UIF-140 for source/custody, UIF-141/UIF-142
for complete-path/profile compatibility, UIF-159 for repeated delivery/refill,
UIF-161 for affected-consumer alignment, and UIF-120/UIF-130 for framework intent
and coherent verification, subject to Root's exact scope reconciliation.
UIF-139 remains the OffMenu portfolio parent, not a CQ work queue.
The gap does not gate unrelated current OffMenu adoption, admit CQ or
change CIX, production, access, data rights, credentials or spending permissions.

### Classification and saved views

Project bindings determine classification and views. Do not move issues between
projects, infer a project from its title, or substitute the OffMenu default to
make an unsupported task appear admitted. The same binding must reach source
selection, validation, metadata, publication and recovery consumers.

Required saved views select all statuses and nonarchived issues in exactly:

- UIF `P-UIF-16`, project UUID `ffb6c7d9-4eff-46eb-a805-99f0cc2edfa0`.
- OffMenu `P-UIF-14`, project UUID `ce60c1ab-a732-4a71-8471-14c9dc393886`.

Gateway owns saved-view creation/readback in the current browser workflow;
this document neither creates those views nor attests their UI state. CQ's
coordinator verifies its own project binding and owns CQ issue changes. A view
is an observation filter, not a grant to execute, publish or reassign work.
Shared changes must assess affected consumers in both projects, while each
project's failures and progress remain independently attributed.

## State and evidence ownership

| Owner | Authoritative state and required identity | Source and boundary |
| --- | --- | --- |
| Linear outcome owner | Requirement, dependencies, decision and acceptance phase; link issue, source, run and evidence identities. | [Routing and tracking](task-routing.md). An assignment or Done state alone is not execution or product acceptance. |
| Stokowski coding owner | Admitted manifest/run, native session/attempt, lease, exact branch/base/workspace/path scope, resource declarations and model request. | [Worker](../../tools/delivery/stokowski_worker.py), [task contract](../../tools/delivery/symphony_tasks.py), [capacity admission](../../tools/delivery/symphony_capacity.py). Session completion produces a candidate, not independent acceptance. |
| LangGraph runner owner | Finite decision state and same-mount SQLite checkpoint; immutable task/schema version, source, branch, command and output witnesses. Retain exact runner/behavior and policy pins for the selected operation. | [Engine](../../src/offmenu/delivery/engine.py), [integration controller](../../src/offmenu/delivery/integration.py). A checkpoint is neither an external-effect receipt nor an off-host backup. |
| Immutable operation owner | Origin, accepted base/head, workspace, review/output/policy/runner/executor hashes; intent, exact logical operation/backend IDs and observed receipt. | [Operation journal](../../tools/delivery/stokowski_operations.py), [stage binding](../../tools/delivery/stokowski_stage.py). Reconcile the same immutable operation after uncertainty; never rename an unknown effect into a new attempt. |
| Windmill/backend execution owner | Exact server job and logical backend job, resource admission, execution status, receipt and verified stopped child tree. | [Typed dispatcher](../../tools/delivery/windmill_dispatcher.py), [native MCP adapter](../../tools/delivery/stokowski_mcp.py), [Foo runner](../../tools/delivery/windmill_runner.py). Wrapper success alone is not accepted output or external-effect reconciliation. |
| GitHub and sole integration owner | Exact candidate/base/tree, independent review, bound validation, normal merge and canonical parent/tree/ancestry readback. | [Integration policy](../../tools/delivery/integration-policy.json), [controller](../../src/offmenu/delivery/integration.py), [gateway](../../tools/delivery/integration-gateway.mjs). Only the authenticated integration owner consumes typed merge actions. |
| Sole publisher | Authorized deployment intent/result and canonical version/traffic readback; separate served hashes and functional acceptance evidence. | [Publication boundary](../../tools/delivery/README.md), [protocol handover](execution-protocols.md). Source integration, deployment, served content and functional acceptance are separate phases. |
| Evidence custodian | Private facts, checkpoint/log custody and restricted source/data/configuration holds; publish only permitted references and sanitized hashes/status. | [Repository standard](../standards/repository.md). No raw datasets, credentials, private profiles or runtime receipts enter Git. |

The retained connector integration-gateway path runs in its authenticated owner's durable
execution context. It is not an independently authenticated local publisher or
an installed continuous supervisor. Loss of that owner pauses publication while
retaining intent. LangChain Core supplies LangGraph integration dependencies;
this does not install another manager. LangSmith/private telemetry remains disabled.
The native harness has its own qualified controller/protected-publisher boundary;
do not apply that legacy connector limitation as a claim that the current native
controller is absent. Use [UIF-130's current acceptance evidence](https://linear.app/maldous/issue/UIF-130/verify-coherent-migration-recovery-and-operational-handover)
and the [adoption runbook](native-harness-adoption.md) for its installed, active
and functional status; keep the two publication paths and their receipts distinct.

## Recovery and current execution limits

Checkpoint persistence is not exactly-once external execution. Reopen validates
source, schema/task identity, behavior/runner/policy bindings and output evidence;
completed effects must not be replayed merely because a caller lost its response.
A changed contract requires a new reviewed binding, while unresolved effects keep
their original operation identity until reconciled. SQLite and cooperative locks
are not distributed locks or independent backups.

Process cleanup and external effects require separate evidence. A stopped child
can leave an uncertain upload or merge; a recorded remote effect does not prove
the local child stopped. Environment disconnect, timeout, cancellation intent or
absence of chat updates never proves termination. Retain ownership until the
backend receipt, child cleanup and any external readback establish the outcome.
Retries remain bounded by the original safe-retry declaration and remaining
budget; command effects are not automatically rolled back.

[Ready-refill observations](../../tools/delivery/stokowski_refill.py) are currently
provisional and return `dispatch:false`. They neither reserve capacity nor admit
or dispatch the next task. Existing admission must recheck scope, source, provider
freshness and aggregate resources before work. There is no new polling manager,
schedule or permission to resume historical workers or the paused hourly automation.

Native coding currently requests `gpt-6.1-sol` / `medium` through `codex-chatgpt`.
Receipts distinguish that request from an observed resolution or explicit unknown.
Declared resources, affinity and sampled process/RSS observations are distinct;
they do not prove a kernel quota. Deterministic jobs have no model. The
[capacity policy and historical component budgets](parallel-capacity.md) must be
read with their source epoch. The current Foo-local ceiling is 64 with eight
durable workers separate, not the old eight-agent local limit. These are upper
limits, not utilization targets or guaranteed provider entitlement.

At the UIF-119 documentation checkpoint, compact observer correction
`0becb3a668d60910c9553118a2ff54bb0552c408` has independent candidate acceptance;
its source integration and runtime readback remain pending. This is separate from
PR152's adopted standard/extraction source. Finite restart/reopen evidence does
not establish continuous autonomous recovery or continuation after cloud-owner loss.
Current phase/readback belongs in [UIF-119](https://linear.app/maldous/issue/UIF-119),
not an assumption that this checkpoint remains current indefinitely.

One authorized native publisher route uses root systemd `LoadCredential` and
references `cloudflare-api-token` through `CREDENTIALS_DIRECTORY`; credential
values and private custody remain outside this guide. That route is distinct from
ChatGPT MCP product-scope OAuth. Native credential presence or expiry is not causal
proof of an MCP fault or repair, and this document establishes no new service,
credential transfer, access grant or failover route.

## Canonical end-state design and remaining proof

The [accepted editable graph, version 2.1](delivery-architecture/README.md)
is preserved here with its [layout JSON](delivery-architecture/layout.json),
[accepted SVG](delivery-architecture/accepted.svg) and exact Library
[source custody](delivery-architecture/source-custody.json). It contains the
24-node / 44-relation end-state design: a target model, not proof that every
path is live or enforced. The existing graph owner `/root/resume_hld_layout`
controls canonical revisions and renders. This repository copy preserves the
accepted design; it creates no competing graph or runtime acceptance claim.

Interpret its operation annotations with the corresponding state owners above:

- `022`, Windmill to integration: target handoff, not proof of an autonomous integration consumer.
- `035`, isolated coding to scoped tools: target capability, not proof that coding children hold those credentials.
- `040`, checkpoint and journal: complementary state, not exactly-once effects.
- `030`, owner-loss continuation: still requires actual supported recovery proof.

Graph labels ChatGPT/Claude and Codex/Claude describe targets. They do not establish
Claude installation, runtime entitlement or permission for paid inference. Broader
recovery and MCP consumer/task-binding acceptance remain explicit evidence gaps.
Preserve the existing no-Actions, no automatic deployment, no new spend/access or
credentials, no raw-data export, no OSM and no CIX-runtime boundaries. Historical
ADRs and accepted source evidence remain retained; new implementation increments
need their own bounded owner, source/review/output binding and normal admission.

## Change impact for dynamic durable workflows

For each workflow fix, identify only the affected existing contracts from
project/configuration selection through intake, execution, validation, review,
publication, refill and recovery. Trace changing inputs to versioned protected
configuration or authoritative state, then to the immutable operation snapshot
and original effect receipt. Separate an app-specific security restriction from
a mechanism that accidentally embeds one issue, selected revision or current
host attribute. Do not duplicate an authority store or create a second workflow
controller to compensate for a missing transition.

Qualification should establish these concrete properties at the changed
boundary: (1) an ordinary cycle and a warranted successor resolve their own
current accepted inputs; (2) a supported upgrade preserves or explicitly
migrates prior state with real schema checks; (3) repeated requests retain the
same logical identity and reuse a proven result where supported; (4) partial or
unknown effects reconcile against the original operation before retry, without
claiming certainty from a checkpoint; (5) wrong-project/repository/role or stale
authority is refused. A changed contract needs a reviewed successor binding,
not a rewrite of historical pins.

Record the exact fixtures, source/configuration versions, original and successor
identities, observed results and residual exceptions. A source-only test does not
prove provider idempotency, a live upgrade, installed service recovery or
continuous BAU. OffMenu and CQ need their own affected-contract
evidence and actual permissions; do not run an unrelated full-project matrix
or hold unaffected work. Fixed binding/schema/security limits remain explicit
until their supported replacement or migration is independently qualified.
Durability is not a zero-maintenance promise. External toolchain/provider
contracts can need genuine reviewed schema changes; retain native versions and
explicit unsupported cases rather than bypassing them. Current adoption remains
one V1 without an active old-format compatibility layer. Where only read-only or
no-op reconciliation is authorized, verify unchanged state and a truthful
unresolved outcome instead of replaying an uncertain effect.

## Canonical V1 proof and preservation boundary

The [common schema](../../contracts/native-adoption-v1.schema.json) separates
intent/current facts from late proofs. Establish current V1 directly from
authoritative requirements and fresh authorized facts, not old `72d9`/`660c`
plans, settings/readsets or historical provenance. Historical receipts retain
their original identity: no active legacy reader, relabeling or unknown-effect
replay. Observed installed bytes alone do not establish current V1 authority.

Target proposals bind exact V1 config/policy/template/patch/header records,
typed changes and retained grant/role/profile/inert-unknown fingerprints. Root
source acceptance is independent source-only review, distinct from actual
candidate/runtime qualification and later baseline/prepared/installed proofs.
Static/Git/import closure does not prove custody, UID984 observation or admission.

Every phase proof binds the same operation, source, actual actor and evidence.
Apply needs late prepared/settings/Python/runtime and V1 detection/alignment
proofs; Root kernel checks before/after, three locks and durable attempt-before-
stop remain mandatory. Completion needs actual installed seven consumers and
original intake, then observed activated PID/config/source. Partial/unknown
effects hold without replay; read-only/no-op reconciliation cannot advance them.

Existing consumed-contract-impact/alignment V1 seven-axis semantics remain.
Separately owned V1 automatic source/consumer/schema detection and pre-effect
hooks need their own implementation and independent evidence. Unknown final
source, desired data or actual proofs stay unknown at their respective stages;
no dummy pins or global history/CQ/UI gate fills them. No registry, queue,
coordinator or conversion service is introduced.

## Platform preparation and unit completion

The [current intake contract](project-aware-intake.md#existing-native-integration-binding-v1)
separates minimal Root platform publisher facts from a fully qualified fresh
unit configuration with the exact inherited policy. Capability or source
acceptance alone grants no unit effect or credential/workspace access. A binding
always carries nullable `full_issue_acceptance_sha256`; null allows unit-scoped
merge/refill and reports `merge-verified/full-issue-acceptance-unbound`. Whole-issue
Done requires matching actual qualified full-issue authority and independent proof.

Invocation state has the distinct closed `native-publisher-invocation-state-v1`
kind; privileged per-call receipt kind/body is unchanged. Historical operation
graphs retain their bytes, UUIDs, original capability and uncertainty. Unknown
calls remain observe/hold on the same UUID; no conversion or fresh unit attempt
bypasses their journal. The exact schema and actual owned validators apply
together; source specification is not installed/live acceptance.
