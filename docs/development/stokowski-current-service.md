# Current Stokowski service lifecycle

This guide describes the intended service lifecycle and its handover boundary.
The existing [UIF-120](https://linear.app/maldous/issue/UIF-120) and
[UIF-130](https://linear.app/maldous/issue/UIF-130) records hold current acceptance;
source, installation, an active PID and useful autonomous delivery are separate
facts. At this documentation handoff, restoration is still in progress and normal
BAU acceptance has not been established. This guide is not a live service probe.

## Supervisory interface after verified handover

Morgan, Gateway and the normal assistant interface supervise and report after
verified handover. The user-facing commands are:

| Command | Required behavior |
| --- | --- |
| **START SERVICE** | On the user's direction, the existing authorized service owner starts the qualified current service under its exact source/configuration and ownership contract. Check current state and original uncertain effects first; do not launch a duplicate coordinator or reinterpret an old operation as a fresh attempt. |
| **STOP SERVICE** | On the user's direction, stop further admission through the supported service owner, retain leases/intents/results and obtain actual child-cleanup and effect-reconciliation evidence. A signal or inactive PID alone does not settle an uncertain remote effect. |
| **REPORT ON SERVICE** | Report the observed installed source/configuration, service state, admitted work, actual model/job activity, useful reviewed outcomes, recovery and next eligible refill separately. Give the exact blocker, owner and next supported transition; keep private bodies and credentials out of the report. |

These commands are user-directed actions, not standing permission to start or
stop arbitrarily. The currently authorized restoration and migration may
continue under their existing scope. Normal service operation must not require
Morgan/Gateway to schedule each unit, code fixes, refresh policy, edit state or
manually consume publisher steps. Existing platform/provider owners perform
ordinary intake, execution, validation, review, publication/outcome and refill.
No second service manager, polling controller, task queue or ledger is introduced.

## End-state delivery and fix-forward recovery

Attempt the intended end state first and fix demonstrated failures forward.
Preserve exact source, permission, integrity and independent-review checks;
this direction does not authorize blind retries, privilege changes or invented
success. Diagnose whether the failure belongs to shared code, stale current
attributes, the selected project/toolchain or a genuine missing authority.
Apply the correction through the existing owner and verify the affected path.
Do not turn each failure into another incremental fallback or rollback workstream.

Retain snapshots, prior bytes and recovery/rollback custody required by accepted
policy. Custody preserves evidence and safety; it does not establish automatic
rollback or permission to restart an obsolete lane. Reconcile unknown operations
through their original identity before any repeat. Keep supported bounded
recovery and unrelated eligible work moving independently.

Verified handover requires actual ordinary intake through coding or the admitted
qualification route, independent review, publication or the authorized outcome,
a genuinely warranted successor/refill and recovery without manual pokes. Bind
source, inputs, output hashes, permissions, operation/lease and effect readbacks
at their actual stages. Do not require future job/output/review facts before the
stage that produces them, and do not count a prepared fixture or manual repair
sequence as accepted BAU.

The Foo-local ceiling is **64**, with **eight durable workers separate**. Both
are upper limits, not occupancy quotas, target activity or permission to fill
slots. Actual concurrency depends on eligible work, current ownership, resources
and provider admission. Requested capacity/model identity and observed activity
remain distinct.

## Qualified service and project boundaries

The current service target is `offmenu-stokowski-current.service`. Its historical
name does not limit the intended UIF framework to OffMenu. Qualified project
bindings must retain their own repository/source, toolchain, rights, workspace,
review, outcome/publication and recovery identities; see the
[subproject contracts](delivery-architecture.md#subproject-contracts).

CircularQuay's coordinator retains active product source, tasks and leases until
a verified per-unit handover. Its first selected unit, [UIF-179](https://linear.app/maldous/issue/UIF-179),
is a narrowly read-only Sonar analyzer-version assessment. It does not require a
Go build or publisher mutation. Exact inputs, assessment executor/output checks
and owner review remain necessary. A finite Root pin for one CQ unit does not
establish continuous CQ BAU; that remaining reusable-admission gap does not gate
unrelated OffMenu restoration.

The [current A/B/C source interfaces](project-aware-intake.md#explicit-protected-assessment-context)
keep accepted A/B components separate from C's pending independent review and
from live admission. The first unit retains its original owner-selected
`74e17dd`/tree `b47d9026`, even when CQ's published product source advances.
Readiness and private-clone isolation do not themselves establish an accepted
assessment result or continuous service delivery.

During the **current restoration and migration**, shared source integration and
controller/policy/publisher/state mutations stay with Root's existing serialized
ownership route. After verified handover, qualified existing platform actors own
routine intake, state, publication, recovery and contract-impact processing;
Morgan/Gateway/the assistant supervise through the three-command interface above.
There is no perpetual manual Root mutation step for normal units. Exceptional
source/configuration changes still require qualified change control and their
actual permissions; privacy, main/tag and production rights do not expand.

The canonical ownership/in-flight map
is the existing harness pivot receipt's
`bau_parallelism_20261104.ownership_and_inflight` field; CQ's canonical task and
migration record remains its own `docs/session-handoff.md`. Read their exact
current owner evidence; do not create a parallel map or infer active execution
from a reviewed artifact. This documentation task changes neither record.

The qualified unit, interpreter, runtime/installation, protected configuration,
credential references, source closure and exclusive ownership must agree before
activation. Runtime readback and normal functional acceptance remain separate.
Boot enablement, restart policy and exact unit bytes belong to the separately
reviewed service configuration; this guide changes none of them. Preserve
existing service accounts, isolation and action-time permission boundaries.

## Historical template and source checks

The [original unit template](../../deploy/stokowski/offmenu-stokowski-current.service.in)
and the UIF-106 proposal at `165523b64e7f3bf7a691edf858d5a5877820442a`
remain historical source evidence. The proposal's manual-start/no-enable and
reversal procedure are not the current lifecycle contract. Do not install the
literal template or substitute its old paths/owner for the qualified current
operator packet. Retain the historical runner/layout services and their receipts;
service naming alone grants no right to stop, replace or resume them.

Credential values, raw logs and runtime/private data remain in existing custody.
Environment filtering alone never proves isolation from same-UID children.
Stopped-child proof is distinct from external-effect readback. Source inspection
and repository/layout/link checks qualify documentation only: they do not
install a unit, start/stop a service, read credentials or prove autonomous BAU.
Production deployment, CIX execution, main/tag promotion and new credential/spend
permissions remain outside this work.
