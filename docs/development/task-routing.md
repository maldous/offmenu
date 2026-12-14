# OffMenu task routing and tracking

This runbook applies the existing ADR 0004 resource policy and ADR 0005 integration
boundaries. It changes neither admission ceilings nor publication authority and
introduces no manager, scheduler, provider entitlement or service dependency.

## Reuse frameworks while preserving project semantics

Keep USF routing separate. UIF supplies common infrastructure and OffMenu
owns product decisions and acceptance.

Prefer an appropriate existing framework capability for graph execution, typed
integration or checkpoint persistence when it satisfies the actual OffMenu contract.
Do not grow another custom universal framework merely to recreate those features.
Retain valuable domain definitions, provenance, source eligibility and acceptance
semantics. LangGraph checkpoints alone do not replace the operation journal's
external-effect reconciliation or the authenticated integration owner's authority.
Any replacement needs an explicit mapping of responsibilities and evidence that
the relevant behavior is preserved; framework availability alone is insufficient.

This guidance is scoped to OffMenu. It does not authorize rewriting USF, UIF or
CIX, importing their entire backlog, or migrating an active operation. OffMenu
remains within UIF; no team transfer is required. Resolve current tracker bindings
through the Linear owner rather than hardcoding a new team identity. Keep existing
issue/run/operation/job identifiers and running work stable.

## Documentation homes and update responsibility

The UIF team is the umbrella for sibling projects. Allocate by the outcome being
accepted, not by the repository containing an adapter or by an inherited issue
prefix:

| Project | Subject home |
| --- | --- |
| [UIF](https://linear.app/maldous/project/uif-21558318e036) | Current reusable infrastructure, orchestration and governance, including reusable harnesses, adapters, recovery and routing. |
| [OffMenu](https://linear.app/maldous/project/offmenu-ccd080f4f6f0) | Product outcomes, product defects and their acceptance. |
| [CIX](https://linear.app/maldous/project/cix-36ab0f59f007) | Future product realization; organizational placement does not implement or activate it. |

Link product issues to reusable UIF work through dependencies and acceptance
references. Do not copy the same outcome into competing queues. Classification,
project creation and legacy-archive status belong in Linear; this source map is
the durable allocation rule, not a mirror of those changing statuses. Resolve
canonical project links through the Linear owner. Preserve existing issue/run/
operation/job identities and running bindings; organizational classification alone
does not authorize a migration, generic framework rewrite or CIX implementation.
An already-admitted issue keeps its current project/filter binding until the
operation owner reconciles a safe checkpoint with the Linear/integration owners.
For example, UIF-106's subject allocation does not itself move its active binding.

| Subject | Canonical home | Who updates it and what other homes reference |
| --- | --- | --- |
| Active outcomes, bugs, owner, status, dependencies and acceptance | Applicable existing Linear project and its issues under the allocation above, for example [UIF-106](https://linear.app/maldous/issue/UIF-106) | The issue owner records work/evidence; the Linear owner maintains project organization and reconciles duplicates. Repo handovers link the active issue and evidence, not a copied active queue. |
| Architecture, source/interface contracts, setup and runbooks | Versioned repository, indexed by [docs/README.md](../README.md); [maintainer setup](../maintainer.md), [layout](root-layout.md), [protocols](execution-protocols.md) and [delivery workflow](../../tools/delivery/README.md) | The source-change owner updates affected maintained guides/interfaces in the same reviewed candidate. Linear links the relevant path and source revision instead of copying the full document. |
| Decisions, rationale and supersession | [Repository ADRs](../adr/), including [ADR 0004](../adr/0004-resource-aware-parallel-capacity.md) and [ADR 0005](../adr/0005-autonomous-integration.md) | The decision owner proposes a new ADR when required; review records adoption/supersession. Preserve old rationale and mark superseded decisions with a successor reference rather than rewriting history. Standards changes still require the normal version/ADR process. |
| Actionable agent entry rules | [AGENTS.md](../../AGENTS.md) | The repo-doc/source owner maintains concise actions and links to canonical guides. AGENTS does not duplicate architecture prose, the Linear queue or private receipts; new instructions remain subject to the existing authority boundaries. |
| Product intent and longer-term direction | [Product README](../../README.md) and linked versioned plans | The product/source owner labels intended, implemented and verified behavior separately. Current acceptance comes from the issue and its evidence, not an aspirational feature list. |
| Execution details, checkpoint and effect evidence | Private `.delivery/` records and existing Windmill/GitHub readback | The operation/integration owner retains exact identifiers, hashes and receipts. Linear gets suitable references and the accepted source revision; no raw private runtime data is copied into Git or project documents. |

Use one subject home and short complementary summaries elsewhere. Stable links
should identify the issue/document or repo path; evidence about a particular source
state also names its immutable commit. Label summaries with an as-of revision/date
and whether they are current, historical, planned, proposed or accepted. A dated
report's old pending status does not override a newer verified issue/readback.
Mutable branch links are useful navigation, not immutable acceptance evidence.

Use the [UIF Home](https://linear.app/maldous/document/uif-home-build-first-delivery-model-96eeea3357ee)
for shared infrastructure context. Project membership cannot alter task
filters, credentials, effect authority or ownership.

At each handoff, the change owner checks affected references and reports any
unresolved mismatch. A source/interface change updates its canonical guide and the
entry/index links it invalidates. A status-only change belongs in Linear and need
not create a prose commit. The Linear owner owns changes to Linear's home/docs;
the repository writer owns repo docs and AGENTS. Cross-home changes coordinate
those owners rather than letting either silently overwrite the other's records.
If one side cannot be updated, record the exact pending reference correction on
the existing issue without blocking unrelated product publication.

Use native Linear as the sole live intake. Preserve the custody of receipts,
ledger entries and USF or CIX obligations. A guide cannot reassign them.

## Select the smallest useful execution lane

| Work | Execution owner and route | Completion evidence |
| --- | --- | --- |
| Immediate bounded answer, communication or genuine product/access decision | Coordinating owner; inspect the relevant source/receipt directly | Answer or explicit decision, linked to an existing issue when it changes durable work |
| Separable analysis or independent review | An available reasoning worker with a finite question, read scope and immutable candidate; use the existing qualified GitHub review route where appropriate | Findings against exact source/evidence; implementing workers cannot certify their own merge |
| Repository-heavy coding, builds or focused tests | An available dedicated project-cloud checkout or an admitted Foo/Stokowski session; isolated exact feature/bugfix branch, allowed paths, resources and accepted outputs | Actual executor/attempt evidence, stopped child tree where applicable, scope check, commit and affected behavior checks |
| Long-running deterministic validation or computation | Independent cloud validation for independently reviewed Foo-independent scope under ADR 0011; otherwise the existing resource-admitted Windmill MCP/API route and Foo runner | Exact-source operation/receipt, Windmill job ID when used, terminal result, child-tree cleanup and accepted output hashes |
| Integration | Sole authenticated integration owner through existing controller/gateway | Exact-base/head independent review, persisted intent, GitHub merge/tree/ancestry readback |

The dedicated project-cloud checkout, CPU and storage are independent of Foo.
Optional MCP execution is additive and must identify the correct host, project,
worktree, branch and owner; it does not relocate cloud Git work to Foo. Follow the
[shared worker policy](../agents/uif-worker-policy.md) and preserve normal admission,
resource limits and writer ownership on either route. The general Cloud role has
no Git configuration or repository binding.

Do not delegate a trivial answer merely to fill slots. Do not start a second owner
for an issue/attempt because one channel is slow. Check provider availability,
quota, dependencies and the existing ownership receipt first. A model selection
or configured slot does not establish a usable provider session. Existing paid
session allowances and verified free routes remain subject to their actual limits;
there are no new API charges or credentials authorized by this runbook.

## Durable work and the handoff chain

Linear owns product outcomes, reproducible bugs, dependencies, acceptance criteria
and evidence references. Reuse an existing matching issue before creating one.
Create a bounded issue only when there is a distinct outcome needing durable
ownership or acceptance. An utterance, tool call, check command, retry or subprocess
is not itself an issue. An issue can own several finite attempts.

Link the existing identifiers, rather than inventing another universal run ID:

`Linear issue → admitted coding run/attempt → operation key and executor receipt (Windmill job when used) → candidate commit → validation/review → integration readback → acceptance evidence`

Record the owner, source base/head, exact branch, allowed paths, accepted output
hashes, acceptance revision and resource declaration at the relevant handoff.
For the Foo/Windmill route, the operation journal binds the issue, stage, source
identities, profile, policy, runner/executor hashes and outputs. It persists submit intent and deterministic
job identity before network submission. Changing the owner does not manufacture
a new operation key. A changed semantic candidate needs a new bound attempt after
the previous effect is reconciled; it is not a retry shortcut.

Project handovers and working context should link to the active Linear issue,
current owner and latest evidence/checkpoint. Historical ledgers provide provenance;
they are not a second active queue. Keep private receipts under ignored `.delivery/`
and publish only reviewed source and suitable provenance summaries.

## Conversation-origin deliverables and checkpoint imports

Every requested application, repository, functionality or other deliverable maps
to a matching canonical Linear issue/task and accountable harness owner, with
request, operation, artifact, review, effect, closure and refill references linked
as applicable. Reuse the [subject homes](#documentation-homes-and-update-responsibility)
above. The conversation owner handles communication, bounded answers and genuine
decisions, not a private parallel delivery queue; do not create an issue per
utterance or tool call. Current conversation-to-issue creation/update invocation
remains with the coordinating owner and sole Linear owner; automatic conversation
ingest is not implemented.

Record the origin channel and message reference/link, hash and privacy
classification as provenance in the canonical issue/private handoff. Keep secrets
and household-private message bodies out of shared Git. If only a delegated
excerpt hash is available, label its hash scope; original message/audio bytes
remain unknown. Origin metadata grants neither admission nor approval and does
not change the strict actual execution origin (native, reviewed source, etc.).

Existing manual or uncertain work retains its real owner, operation, lease and
status. Import metadata only at a clean, reconciled checkpoint, preserving original
receipt, source, output, review and effect references; migration alone creates no
fresh lease or coding replay. Running, unknown, cancellation-pending or refused
work stays held until supported owner reconciliation. Unsupported private/platform
routes stay explicitly held with the exact missing capability recorded; this
guidance claims no universal manager, service or automatic transport. Sole source
publisher and Linear mutator exclusivity and all access holds remain in force;
use the existing [delivery runbook](../../tools/delivery/README.md) for recovery.

## One finite outcome from intake to closure

1. Select or refine the existing Linear outcome, its subject project, owner,
   dependencies and acceptance. Preserve active bindings; project placement is
   neither execution admission nor permission to migrate historical work.
2. Select the lane above using actual task/provider and executor availability.
   Use the dedicated project-cloud checkout for eligible independent work, or an
   admitted Foo/Stokowski session when appropriate. Either route needs an owned
   branch, finite scope, resource budget and explicit acceptance revision.
3. Classify validation scope under ADR 0011. Independently reviewed Foo-independent
   changes may use the accepted v4 cloud-validation contract; Foo-dependent or
   unclassified work retains Windmill. For Windmill work, preserve the existing
   operation journal and persist intent/job identity before submission. On either
   route retain exact source, command/output and cleanup evidence and applicable
   LangGraph checkpoints. Recover from the actual executor receipts.
4. Review the immutable candidate independently, route findings to bounded repair,
   and let the sole integration owner validate exact base/head and consume the
   controller action. GitHub source review and canonical merge readback establish
   source integration; neither establishes that a deployed feature works.
5. Where separately authorized, the designated publisher handles deployment under
   its existing custody, configuration and platform approval boundaries, then
   verifies served behavior against the issue's acceptance criteria. Preserve
   existing routes/modules and private configuration. A publication blocker is
   recorded precisely; it does not invalidate independently accepted source work.
6. Close the applicable acceptance phase in Linear with commit, operation/job,
   independent review and readback references. Distinguish local validation,
   accepted source and production-served acceptance. Do not close unknown effects.
7. Update affected canonical repo guidance with the reviewed change; the Linear
   owner maintains project/home/status references. Subsequent maintenance starts
   from the same evidence and issue dependencies, not a duplicate queue or an
   assumption that an earlier successful job still proves current behavior.

This sequence connects existing owners and finite interfaces. It adds no automatic
deployment, scheduler, manager or background supervision service.

## Origin and execution observations

Reviewed immutable source extractions have a distinct origin. Retain actual
mapping/review evidence, without inventing a coding receipt. A fixed mapping/import
profile uses the declared service-owned candidate checkout, accepted-base
validators and bound output hashes.

Choose task-fit lane/model before admission; record requested model, effort and
provider separately from observed or unknown resolution. The existing Foo/Stokowski
coding route requests `gpt-6.1-sol`/`medium` via its existing ChatGPT session.
Reasoning slots are not provider/cloud-task availability. An unavailable route
does not authorize paid fallback or a duplicate owner. Separate resource budgets
from sampled process/RSS/affinity observations.

At terminal/dependency phase boundaries the existing stage can persist a
ready-refill observation from its manifest, active scopes/resources and provider
proof. It does not start work. Recheck normal admission before consuming a
suggestion. No-ready-work refers to that admitted scope, not all of Linear.
Unknown effects remain owned.

On an uncertain backend response, reconcile with the same owner. Verify
the current route before retrying. Do not infer a placement change or use
a different owner to bypass a gate. Apply the
accepted ADR 0011 classification: independently reviewed Foo-independent scope may
use exact-source cloud evidence; Foo-dependent or unclassified scope retains the
typed, resource-admitted Windmill path. Keep phase/checkpoint evidence and do not
replay already accepted checks solely to relabel their execution placement.

## Recovery at phase boundaries

The executor persists terminal receipts whether or not the coordinating owner is
watching. The admitted stage/controller consumer reads those receipts at its next
finite phase boundary. A chat status request or repeated root polling does not
establish success, release a resource reservation or authorize a retry.

1. Read the original operation/job identity and last durable intent. Inspect the
   exact existing backend job before deciding whether submission occurred.
2. For running, uncertain, timed-out or cancelled commands, establish the actual
   effect and stopped child tree before reconciliation or reservation release.
   Keep unknown effects owned; do not create a replacement ID to bypass them.
3. Resume the same immutable LangGraph task from its private SQLite checkpoint.
   The runner revalidates source, command receipts and accepted output bytes;
   completed effects are not automatically replayed.
4. For integration, persist intent before an API mutation and require canonical
   readback afterwards. Retry metadata only after a verified merge; do not re-merge
   to repair a failed Linear update. Honor refusals and required platform approval.
5. If no admitted consumer is active, record the exact paused phase, evidence and
   next permitted operation in Linear/handoff. Do not claim unattended supervision.

`python -m offmenu.delivery inspect TASK` is an observation aid: it separates
recorded acceptance from current output hashes, identifies command reconciliation
holds and reports checkpoint availability without taking ownership or replaying
commands. It does not verify full source/check evidence, read checkpoint contents,
authorize recovery or substitute for the runner/controller's acceptance checks.

## Capacity is capability, not a target

The table below describes this repository's retained adapter configuration.
The [environment policy](../agents/uif-worker-policy.md) owns the multi-project
64 Foo-local-session target and quota-mode transitions; verify installed policy,
resource headroom and ownership before admission. Do not equate the final row's
64 subprocesses with 64 model sessions or change this adapter's configuration to
match an unverified host observation.

| Resource | What is established | What it does not establish |
| --- | --- | --- |
| Native reasoning collaboration | The current tool session may expose a root plus six independent slots | Availability of cloud durable tasks, provider quota, or permission to duplicate work |
| Coding sessions | Eight configured admitted coding agents in capacity-policy.json; Stokowski is the selected orchestration route | Eight currently authenticated/available provider sessions or resumed legacy workers |
| Windmill service | Sixteen configured workers, supported by retained service readback | Sixteen simultaneously useful tasks |
| Foo deterministic jobs | Thirty-two resource-admitted job slots | Admission without aggregate CPU, memory, disk, I/O and scope checks |
| Computation in one job | Sixty-four declared subprocesses plus up to eight overhead processes | Hard cgroup enforcement or permission to generate load |

Use [capacity-policy.json](../../tools/delivery/capacity-policy.json) and
[admission details](parallel-capacity.md), not a copied numeric queue. Live resource
pressure, disjoint write scope and provider limits can reduce admission. Suspended
legacy workers and the hourly automation stay suspended.

## Verify the handoff

Match the accepted source and output digests to the issue, owner and original
execution. Check independent review, child termination and destination readback
separately. Preserve ambiguous outcomes and continue only eligible work.
