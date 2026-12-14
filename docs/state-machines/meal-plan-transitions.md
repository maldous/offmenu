# Meal-plan transitions

Check the [meal-plan adapter](../../apps/web/src/meal-plan-owner19.mjs)
and [its tests](../../tests/web/meal-plan-owner19.test.mjs) alongside
the [inventory state machines](README.md). Scope these rules to the
selected account, plan and adapter instance.

## OM-PLAN-001: copied plan and cooked-batch aggregate

**Responsibility:** domain transition adapter. Representation is distributed
across `profile.plan`, `profile.batches`, `profile.history` and inventory,
not a single status enum. The code-observed predicates below are descriptive
names, not new persisted fields.

- An eligible plan exists by `planId`; a missing plan is an error, not creation.
- An uncooked plan has no active batch for that plan and no live batch link.
- An active batch is one with matching `planId` and `!undone`.
- A plan link names a non-undone batch owned by that plan. A bad link or multiple
  active batches is a reconciliation refusal.
- A served batch has events/history managed through the imported cooking model.
  An undone batch remains retained but is no longer active.
- These are per-input predicates. There is no local durable transaction, global
  actor, background worker or terminal deletion in this adapter.

| Event | Guard and transition | Output/effect boundary |
| --- | --- | --- |
| `copy` | New bounded plan identity, capacity below 10,000, existing recipe and valid editable fields. A cooked source plan may be copied. | Appends a separate plan, deletes its live `cookBatchId`, preserves existing source evidence or captures original plan/recipe evidence, and returns `requiresReview:true`. Original plan and recipe are not rewritten or scaled. |
| `edit` | Rejects while an active or linked cooked batch exists. Only date, slot, servings, members and adjustments are editable. | Replaces the selected plan in copied state and returns `requiresReview:true`. This flag is not a persisted approval or food/rights qualification. |
| `cook` | Exact `reviewed:true`, recipe present, valid mutation identity/date matching the plan, no reused undone/other-plan batch identity, no generated-lot collision, compatible existing batch and reconciled stock. | Calls existing `cookMeal`, verifies unique inventory output, appends only a genuinely new batch with timestamp/source evidence, and sets the live plan link. A duplicate cook preserves batches and can repair a missing plan link without another raw-stock deduction. |
| `serve` | Active/linked batch and matching cooked-stock total; bounded event identity/date; selected member within plan attendance when supplied; no other-batch history collision or changed replay fields. | Calls existing `serveBatch`. A new result updates inventory, batch and one timestamped history row. A duplicate requires the matching history row and appends nothing. Batch/history disagreement refuses reconciliation rather than silently reconstructing history. |
| `undo` | Active/linked batch and matching stock; imported `undoCook` must permit compensation. | Returns restored inventory, marks the retained batch undone and clears live links to it. The imported model protects event-bearing batches; this wrapper does not weaken that guard. |
| Unsupported action or invalid aggregate | Invalid/missing/duplicate identities, invalid plan shape, broken links or unsupported action. | Throws; no returned successor is committed here. Original input state is captured into separate plain data before transition work. |

### Supporting constraints and interactions

Descriptor-based capture rejects accessor properties, symbols, unsafe keys,
sparse/custom arrays, unsupported prototypes and nonfinite values; it bounds
depth, node count, array length and total string characters. Those checks are
input-capture guards, not authentication or a universal isolation guarantee.

Plan dates are checked for actual calendar round-trip validity. Plan and
mutation/event identities are caller-supplied; the adapter does not mint a new
identity after a failure. Copy/edit are not idempotent approval operations.
Cook/serve replay handling is specific to retained plan/batch/event identity and
payload. An identical domain result does not establish durable commit idempotency.

Underlying raw allocation, serving/intake/remainder and compensation semantics
remain with `cookMeal`, `serveBatch` and `undoCook`, mapped by the existing
`OM-COOK-001` / `OM-SERVE-001` entries. Unknown completion remains null.
No purchase intention, source-rights admission, dietary recommendation or
food-safety approval follows from a copied recipe or a `reviewed` boolean.

## OM-PLAN-COMMIT-001: one adapter instance's async operation gate

**Responsibility:** caller/infrastructure boundary around the domain transition.
State is the closure's `busy` boolean plus the captured intent, selected account,
read snapshot/revision, calculated successor and awaited commit response.
The following phase names describe control flow; they are not stored statuses.

| Phase/event | Guard and successor | Failure/ownership boundary |
| --- | --- | --- |
| Idle → pending | Reject a second call when `busy`; otherwise set it before capturing intent. | Serializes only calls using this one adapter instance, not other tabs/processes/instances. |
| Capture → read | Capture the request before the asynchronous `read()`; take a bounded account identity from `scope()`. | Later caller edits do not change this captured request. Capture/scope/read errors enter `finally`. |
| Read → transition | Snapshot account and current scope match the selected account; revision is a bounded identity; `preservesPlanEvidence===true`. | Capability is required, not manufactured by this module. A scope string alone is not authentication. |
| Transition → commit | Calculate the copied successor, then recheck account scope. | Calls exactly the supplied `commit({accountId,expectedRevision,state})`. This module does not implement the actual account/revision fence or storage transaction. |
| Commit acknowledgment → return | Require exactly `saved?.committed===true`. | Returns only the domain result. It does not return the new durable revision or prove the callback's acknowledgment is truthful. |
| Success or throw → idle | `finally` sets `busy=false`. | Releasing this local gate is not rollback, effect reconciliation or a global claim release. |

There is no timeout, abort/cancel signal, automatic retry/backoff or durable
operation journal here. An unresolved read/commit keeps that instance pending;
abandoning the caller does not establish cancellation. A commit may have taken
effect before throwing or returning an unconfirmed response. The adapter cannot
undo that effect or choose a safe fresh operation identity. Actual owner-queue
reconciliation and authenticated revision/operation binding remain outside this
slice. Even a domain duplicate still proceeds through the supplied commit call.

## Persistence and privacy

Verify whether [server validation](../../apps/web/server/state.mjs) preserves
the fields required by the caller. The plan projection does not include
`sourceEvidence`. Keep copied membership and source details private.
Test each sharing, authorization and persistence boundary independently.
An unconfirmed commit requires reconciliation before another attempt.
