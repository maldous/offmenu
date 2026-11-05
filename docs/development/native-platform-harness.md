# Native-platform harness contract

The next coherent native adoption uses **one canonical V1**, specified by
[the common schema](../../contracts/native-adoption-v1.schema.json) and
[the field/actor contract](project-aware-intake.md#canonical-v1-operation-and-current-inputs).
There is no active adoption adapter, conversion or dual-version reader. Earlier
source cuts and accepted components below are historical scoped evidence, not
canonical V1 readiness. The installed service is unchanged by this specification;
final composed source and actual stage proofs remain unknown until qualified.

Retained-intake baseline identity uses the actual pinned original-source
`stokowski_prepare.owner_policy_qualification_record` reader. Its baseline proof
names that reader and `stokowski_prepare._owner_qualification_proof`, preserving
the original six-part proof, references and finished Pool joins. It does not
derive the old web role. Current-role qualification remains a separate mandatory
installed-stage `stokowski_web_intake.derive_contract` check. Keep the historical
old `web_paths` refusal as failure evidence; this attribution correction does not
rewrite historical records or establish runtime acceptance.

This maintained guide implements the source decision in ADR 0009 and
`config/delivery-release-policy.json`. Source adoption and runtime readiness are
separate. UIF-120 owns the outcome; UIF-121–130 divide the reviewed implementation.

## Lifecycle and handover

Deliver the intended end state first and fix actual failures forward. After
verified handover, Morgan/Gateway and the normal assistant interface supervise
through user-directed **START SERVICE**, **STOP SERVICE** and **REPORT ON SERVICE**;
the [service lifecycle](stokowski-current-service.md) defines their boundary.
These are not standing start/stop permissions or a routine manual dispatch,
coding, policy/state-editing or publisher workflow. Current authorized restoration
continues separately; normal BAU is not established by this source guide.

Acceptance needs actual ordinary intake, admitted coding or qualification,
independent review, publication/authorized outcome, a genuine successor/refill
and supported recovery without manual pokes, under exact permissions. Preserve
integrity, original unknown operations and denied-action holds. Recovery custody
is retained; repeated fallback/reversal is not the delivery strategy. The 64
Foo-local ceiling and separate eight durable ceiling are upper limits, not quotas.

## General framework and qualified project bindings

The product display name is CQ and its CLI is `cq`. Verified repository, package,
configuration and API identifiers retain their bindings; display naming does not
authorize a blanket namespace rename or change CQ ownership/admission.

UIF is the general delivery harness for subprojects, including OffMenu and
CQ. Its design covers source selection, admitted execution, validation,
independent review, publication and recovery under each project's authority.
The implementation in this repository currently qualifies specific OffMenu/UIF
bindings. Two Linear project routes do not establish two repository adapters or
general multi-project delivery. OffMenu checks cannot establish CQ
support, toolchain compatibility or permission to operate that project.

Each project's existing coordinator retains its requirements and subtasks;
CQ's ultimate coordinator continues to own CQ work. Root/Gateway
use the established owner routes for framework changes and exceptions. This
design adds no planner, controller, queue or competing project coordinator.

The source audit at control cut `5b8ca36e3a212d60db7b74bb8ccb37e3993bb01e`
distinguishes these contracts and current bindings; it is not installed readback:

| Contract carried by the framework | Current binding and evidence boundary |
| --- | --- |
| Project, issue and repository identity | `symphony_tasks.PROJECT_ROUTES` permits the OffMenu/UIF UUID/slug pairs and `UIF-` identifiers. `native_harness_contract._policy` requires `maldous/offmenu`, `develop` and `main`; those are implementation restrictions, not a general UIF repository contract. |
| Task source and custody by role | `owner_policy_task_source` separates reviewed control-repair source from acquired accepted product source. `stokowski_source` and `accepted_project_source` still enforce OffMenu repository/origin and accepted-fact paths. A new repository needs its own reviewed binding and custody proof. |
| Toolchain, fixed checks and outputs | Current consumers recognize fixed Python delivery and Node TAP profiles, exact test paths, source/output hashes and stopped-child evidence. A project must qualify the complete path before coding; a file extension or a successful OffMenu test grants no new profile. |
| Rights and isolation | Protected policies select owner, project/team, source scope, inputs, resources, provider capability and rights. The reusable web role is source-only synthetic OffMenu work. Admission, workspace/Pool custody and independent review remain required for every unit. |
| Publication and recovery | The protected publisher binds one OffMenu GitHub repository/installation and Foo actor/path layout. Original receipts, claims, unknown effects and old readers retain their identities; another project cannot inherit or relabel them. |

See [project-aware intake](project-aware-intake.md) for current role/profile
contracts and [architecture](delivery-architecture.md#multi-project-verification-gap)
for the remaining multi-project proof. Product-specific semantic descriptors,
paths and test counts belong to the OffMenu adapter's reviewed authority. Shared
contract, source, lifecycle and publisher code that rejects other repositories
is a separate generalization gap; renaming those constants would not qualify it.

This clarification does not admit CQ, extend rights or alter runtime
policy. It proceeds independently of the current OffMenu adoption cut. Further
implementation needs a bounded unit with actual second-project inputs, exact
owner and source/profile/publication contracts, followed by independent review.

The independently accepted `cb2e20f49` identity/source/routing component adds an
explicit CQ assessment context without rewriting v1 handoffs. It is a source
component, not installed or continuous multi-project delivery evidence. The first
CQ unit is read-only [UIF-179](https://linear.app/maldous/issue/UIF-179); full Go
validation and publisher mutation support are independent later capabilities.
Finite per-unit Root binding still leaves a reusable CQ admission/BAU gap.

The [explicit assessment-context contract](project-aware-intake.md#explicit-protected-assessment-context)
records independently accepted A `cb2e20f49`, B `f9d52cb39` and C `16319b4aa` source
interfaces. Protected policy selection, original
source identity, private job branch and owner-reviewed assessment output remain
distinct. These source milestones do not establish live CQ admission or BAU.

The [subproject contracts](delivery-architecture.md#subproject-contracts) describe
OffMenu and CQ purposes, repositories, toolchains and authority/privacy
boundaries. Concrete CQ configuration preparation runs now alongside OffMenu
fixes. Shared code changes require an explicitly appointed smallest source cut;
the existing Go1.27.3/profile and repository restrictions cannot be resolved by
relabeling a JavaScript task. Draft fields, synthetic callsite evidence, installed
capability and real delivery remain separate facts.

## Source and release flow

1. Select an eligible canonical Linear outcome and an accepted `develop` base.
2. Admit one coding attempt in an isolated feature/bugfix worktree with an exact
   owner, allowed paths and fresh provider/resource proof.
3. Validate the candidate's exact source and outputs through the existing finite
   graph and bounded Windmill backend. Obtain independent exact-source review.
4. The sole integration owner publishes/merges with current head/base and reads
   back canonical commit/tree/ancestry. Reconcile unknown effects before retry.
5. At a release cut, freeze candidate base/head/tree, policy, required profiles
   and artifact hashes. Test that candidate while `develop` continues.
6. The release owner promotes the accepted result to `main`, verifies its tree
   and immutable tag, and preserves the previous release. Main then remains
   static until the next approved release. Product deployment is separate.

Linear status must name the acceptance actually established: source integrated,
released source, delivery BAU accepted and product/deployment accepted are not
synonyms. Promotion explicitly links its constituent issues. A branch name is
navigation, not the identity of an issue, attempt, operation or release.

## Shared boundary API for component work

UIF-122 owns `tools/delivery/native_harness_contract.py` and the versioned handoff
schema. It must provide deterministic `fingerprint(value)`,
`load_release_policy(path)`, `validate_handoff(value, policy)` and
`validate_release_candidate(value, policy)` entry points. Validation returns the
qualified value or raises a bounded contract error; it performs no network,
claim, dispatch, receipt migration or credential access. Exact schema fields are
defined by UIF-122's reviewed contract and are consumed by component owners,
not copied as competing validator definitions.

The contract keeps canonical issue/project UUID, owner, typed execution origin,
exact source branch/base/head/tree/target and policy pin distinct from optional
attempt/lease, operation/backend job, review/effect and release references. An
origin without coding never fabricates a coding attempt. Evidence is linked by
bounded immutable references/hashes; raw logs, secrets and transcripts remain
in their existing private custody.

## Parallel ownership

UIF-123 owns Linear action planning; UIF-124 owns the Stokowski adapter/worker
and coding admission; UIF-125 owns the delivery graph engine; UIF-126 owns
Windmill dispatcher/runner/bridge; UIF-127 owns the integration controller and
GitHub publisher; UIF-128 owns the release-cut/profile/aggregation path;
UIF-129 owns read-only observation projection. UIF-130 owns coherent adoption
and final maintained standard/entrypoint reconciliation. The Linear issue lists
exact owned files; a shared-file change requires explicit owner reconciliation.

All component workers use already installed dependencies and bounded affected
checks. They preserve other workers' edits, old runtime/catalog files and all
uncertain effects. Root retains the serialized shared mutation, integration and
activation role for the current restoration/migration; available capacity never
grants extra authority. After verified handover, qualified platform actors perform
routine intake/state/publication/recovery/contract-impact work under their existing
contracts, with Morgan/Gateway/the assistant supervising. Exceptional source or
configuration changes keep their qualified change-control boundary.

## Public source and private evidence

OffMenu's intended repository visibility is public, as explicitly directed by the
human owner. This guide changes no visibility setting. An older private-origin
instruction does not override that public-source intent. Only authorized,
reviewed source and permitted documentation may follow the publication route;
credentials, private operational records, household/customer information,
restricted raw datasets and unapproved source bodies remain out of Git and public
reports. Public source grants no production deployment or main/tag permission.

## Durable behavior across workflow components

The dynamic, durable requirement applies to every workflow component and fix:
intake and classification, configuration and source selection, admission,
execution and validation, review, publication, contract-impact processing,
refill, observation and recovery. Resolve changing inputs through the existing
verified, versioned project configuration and authoritative state. Routine work
must not require issue-, project- or revision-specific mechanism edits, repeated
manual dispatch or reconstruction of state by the supervisor. This is a required
behavior, not a claim that all current adapters already qualify it.

Exact project/repository/role security boundaries and immutable operation pins
remain mandatory data. A successor may select newly accepted source or policy
through its qualified configuration; an in-flight or unknown operation retains
its original source, inputs, authority, effect identity and evidence. Do not
replace a protected allowlist with task-supplied identity or weaken a schema
check in the name of dynamism. Adding another project, profile or schema version
requires genuine rights and schema qualification. Current adoption inputs are
established directly as canonical V1, not translated from historical payloads.

Acceptance is scoped to the changed path and affected project contracts. Show a
first ordinary cycle and a warranted successor using changed configuration or
accepted source, plus supported upgrade, retry/idempotency, partial/unknown
reconciliation and wrong-project refusal evidence. Keep source tests, synthetic
checks, installed behavior and real effects distinct. OffMenu evidence does not
qualify CQ; the CQ coordinator retains its units and handover. This
adds no controller, queue, broad audit or gate on unaffected eligible work.
Read-only or no-op reconciliation must remain available within the supported
boundary: report original state and unknown effects without manufacturing a new
operation or claiming an external change. This guidance does not qualify a
generic implementation, its tests or live adoption; concurrent source work and
future composed artifacts retain their own review and adoption evidence.

Every active project-owned operation, current fact, configuration, policy, grant,
review template, selected header, package, settings and proof follows the V1
definitions. A historical `new_work.version=2` or `native-review-template-v2`
body is evidence only: construct new V1 data directly from authoritative
requirements and fresh authorized grant facts, not a numeric tag replacement.
Retain ordered grants, roles/profiles and inert unknowns; refuse unknown
authority. External language/library/provider/standard versions are untouched.

The operation is intent and present facts. It has no mandatory future stage
capture, rendered settings, activated receipt or PID prerequisite. All actors
consume the same operation reference, with actual phase proofs supplied later.
Fixed sibling closure, Root custody and identity boundaries, seven-consumer and
whole-header checks remain required. Schema-valid data establishes no permission,
implementation, test success or live adoption.

## Current unit authority and actor evidence

The [intake contract](project-aware-intake.md#original-unit-and-invocation-preservation)
binds original identity to the actual gate dict or qualified retained-intake
record, with raw source refs and category-qualified generation. An intake phase
selects exactly one original unit explicitly; it cannot guess from issue IDs.

UID984 samples and Root transport observations are separate records. Every actor
consumes the exact operation/phase reference pair; final stage evidence binds
raw stdin including newline and raw stdout sample only, without self-hashing.
Platform publisher configuration grants capability/fixed prepare only; fresh
unit configuration requires the full qualified unit and exact inherited policy.

Invocation state uses only `native-publisher-invocation-state-v1`; privileged
per-call receipts retain `native-publisher-invocation-record-v1`. Original UUIDs,
capabilities and unknown holds survive observation and recovery. Unit merge/
refill never implies full-issue Done: the nullable full-issue acceptance pin and
separate qualified authority/proof must pass before whole-issue completion.
