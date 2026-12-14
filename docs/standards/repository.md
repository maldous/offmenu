# Repository standard 2.5.7

The [machine-readable contract](../../repository-standard.json) marks this
edition as a **candidate**. Apply accepted project requirements and existing
holds. Proposed changes do not grant runtime or integration authority.
Use [project instructions](../../AGENTS.md) for task scope and the reviewed
GitFlow process for changes to `develop`.

The design system, validated sidecar and shared Live configuration are
described in [ADR 0017](../adr/0017-impeccable-design-system-record.md).
Preserve the product context, source constraints and all pending review gates.

## Repository layout

[ADR 0003](../adr/0003-final-repository-layout.md) defines the installed
package and application boundaries. Verify packaging and consumers separately
from filename checks.

| Location | Responsibility |
| --- | --- |
| `src/offmenu/`, `src/offmenu_ciqual/`, `src/offmenu_norway/` | Installed Python packages with explicit resource packaging. |
| `apps/web/{src,assets,server}/`, `apps/retailer-extension/` | Browser/Worker application and retailer extension. |
| `deploy/netlify/public/`, `deploy/auth-return/` | Hosting adapters; published routes remain compatible. |
| `integrations/staged/`, `integrations/candidates/` | Inactive source seams; moving them does not activate them. |
| `contracts/{corpus,schemas}/`, `config/source-bindings/` | Source/provenance schemas and reviewed non-secret configuration. |
| `tools/` | Delivery, source-processing, corpus, data-processing, diagnostics and operations programs. |
| `scripts/` | Small build/bootstrap/validation entrypoints. |
| `tests/` | Python suites and `web/`, `edge/`, `compat/`, `support/` runtime verification. |
| `docs/`, `examples/`, `archive/` | Current guides and ADRs, offline examples, and explicitly frozen custody. |
| `DESIGN.md`, `.impeccable/design.json` | Portable design-system record and its panel-only extensions; tokens in `DESIGN.md` are normative. |

Root manifests/configuration remain where their tools require them. Ignored
`node_modules/`, `dist/`, `build/`, virtual environments, package metadata and
caches remain generated local state. Private `data/`, `output/` and `.delivery/`
remain excluded from Git and preserve existing access/consumers. The exact 49
held operational files retain their paths. Other retired generated directories
are recoverably relocated, with a private restore journal. See
[root disposition](../development/root-layout.md) and the
[tracked migration map](layout-migration-v2.json). Dated evidence paths remain
historical; no raw datasets, secrets or private receipts are published.

Run both `python -m offmenu.delivery check` and
`python scripts/check_final_layout.py` in the bootstrapped environment. The former
checks classification/names; the latter enforces required architecture and
rejects retired maintained roots or tracked private artifacts. Neither replaces
behavior, packaging or accepted-output checks.

## Naming and coding conventions

New Python modules and tests use `snake_case.py` and `test_<behavior>.py`.
JavaScript modules, styles, schemas and prose use descriptive lower kebab case;
JS tests use `<behavior>.test.mjs`. Python package directory underscores remain
correct. JSON field casing follows its existing public schema, not its filename.
Keep platform conventions such as `README.md`, `MANIFEST.in`, `SKILL.md`, `DESIGN.md`,
`__init__.py` and lockfile names. Never rename an externally specified path just
to satisfy a generic regular expression.

Use UTF-8, LF, one final newline, four spaces in Python and two in new JSON.
Follow the adjacent JavaScript module style when changing existing code; use
ES modules in this `type: module` project. Changes must keep Python's declared
supported version and the Node version documented in the maintainer guide.
Do not reformat unrelated files. Python tests use `unittest`; JavaScript tests
use `node:test`. Check the smallest materially affected command surface, then
expand only for dependencies or failures. Installation alone is not validation.

The exact `legacy_paths` list retains only imported, historic custody and pinned
fixture identities, with a reason for each path. Authored Python CLI names now
use snake case under `tools/`; their current callers moved with them. New
exceptions require an ADR. Migration updates imports, packaging, build/routing
consumers and tests together. Logical provenance identities and dataset
qualification are not silently replaced by current physical source paths.

## Branch and merge discipline

`develop` is the integration branch; `main` is the reviewed release branch.
Create `feature/<purpose>` or `bugfix/<purpose>` from freshly checked `develop`.
Use `hotfix/<purpose>` only for a selected release repair and reconcile its
accepted change back to `develop`. Only the LangGraph standardization
workstream uses `feature/langgraph-delivery-standardization`. Keep other
work on its assigned branch with one integration writer. Existing suspended
workers and branches remain held.

Before acceptance, record the base/head, exact changed paths, check results,
unrun checks and blockers. A clean checkout, pushed commit or preserved source
is not proof that application behavior works. Confirm the remote feature ref
and reviewed file content after pushing. Merge feature work into `develop`
through review. Freeze the accepted release candidate from `develop`, and promote
that exact candidate through `release/candidate-<candidate fingerprint>` to
`main` with separate release review. Exhaustive release checks remain bound to
the candidate's source, tree and artifacts while `develop` advances. A repair
creates a new candidate; it never rewrites prior evidence. Verify the resulting
`main` tree and immutable release tag. Keep `main` static between approved releases.
Never merge unqualified historical work simply because its branch exists.

Inspect the selected workflow triggers before publication. Preserve the
narrow `offmenu-runner-jobs` push trigger in `foo-runner.yml`. Do not push
to that control branch, dispatch Actions or add broad release gates to fixes.

## Evolving the standard

Discovery reads tracked source, manifests, build scripts, imports, tests,
current operational contracts and Git status. Classify a proposed move as source,
generated, runtime/private data or historical evidence before planning it.
Emit a specific proposal, affected consumers, reversible migration and acceptance
checks. Compare current evidence with the last accepted checkpoint.

A change to the standard requires a new version, an ADR explaining evidence and
tradeoffs, explicit exception changes and verification. An LLM may propose a
revision; it cannot silently rewrite the standard, approve its own migration,
claim completion from an intermediate job, or convert an exception into success.
Deterministic local checks remain the acceptance authority for encoded rules.
For guarantees that require judgment, preserve the reviewer decision and scope.

## Parallel execution capacity

Follow [ADR 0004](../adr/0004-resource-aware-parallel-capacity.md)
and the explicit [8/16/32/64 policy](../../tools/delivery/capacity-policy.json).
See [admission and resource limits](../development/parallel-capacity.md) and
[actual protocol boundaries](../development/execution-protocols.md). Capacity
selects ceilings; it does not activate workers, invent work or grant provider
entitlement. The single integration writer and existing pause boundaries remain.

## Autonomous integration

Apply [ADR 0005](../adr/0005-autonomous-integration.md).
The [integration policy](../../tools/delivery/integration-policy.json) enables
the deterministic controller for an authenticated connector owner. Persist intent
before mutation, compare exact head/base, require bound independent review and
[scope-appropriate validation](#conditional-validation-source-activation),
and verify canonical merge parents/tree and develop ancestry.
Linear metadata failure retries only metadata. Unknown external effects retain
repository ownership until reconciled. This authority does not enable Actions,
production deployment, main promotion or suspended historical workers.

## Origin-bound validation and continuation observations

Apply the reviewed extraction contract in
[ADR 0006](../adr/0006-typed-extraction-validation-and-refill.md). A reviewed
source-only extraction has its own origin/admission contract; it never acquires
a fabricated native coding receipt. Bind its exact mapping, review, candidate
workspace and output hashes to a fixed profile and same-base trusted validators.
The existing Windmill/integration policy and independent review remain required.

New receipts separate task-fit/model requests from actual observations and retain
parent/lease/job identity. Phase-boundary ready-refill records are provisional
observations, not new admission/dispatch authority. Missing provider or platform
capability is explicit. Active operation IDs, aggregate limits, legacy pauses and
publication permissions remain unchanged.

The completed-native evidence consumer in
[ADR 0007](../adr/0007-completed-native-validation-consumption.md) requires
independent review and integration before adoption. Original
native admission, coding receipt, Engine validation and completed integration
retain distinct identities. This does not create a Journal, replay execution,
close a parent outcome, or grant new publication, provider or service authority.

## Native-platform harness and frozen releases

Follow the source and ownership contract in
[ADR 0009](../adr/0009-native-platform-harness.md) and
[`delivery-release-policy.json`](../../config/delivery-release-policy.json).
Linear retains outcomes and dependencies, Stokowski admitted coding, LangGraph
finite workflow state, Windmill deterministic jobs, and GitHub source/review and
release facts. Shared handoffs preserve distinct origins and original operation
identities; an uncertain effect must be reconciled before another write.

Coherent source review and meaningful validation precede installation. The
[adoption procedure](../development/native-harness-adoption.md) retains original
installer receipts, rollback custody and actual host confirmations. Component
tests, source integration and a service start do not establish useful BAU or
legacy retirement. Exact installed, active and functional evidence is required
before retiring the obsolete lane. This source standard grants no product
deployment, CIX execution, Actions, new credentials or spend.

## Conditional validation source activation

[ADR 0011](../adr/0011-conditional-independent-validation.md) governs
[the integration policy](../../tools/delivery/integration-policy.json).
Only an independently reviewed, exact-source scope that is explicitly
Foo-independent may use an independent cloud receipt. Foo-dependent,
unclassified and disputed work requires Windmill. Preserve the original
semantics of v1 and v2 bindings. Source approval cannot certify its own
integration or change the installed publisher, host or security configuration.

## Shared agent instructions

For UIF maintenance, follow the [environment policy reference](../agents/uif-worker-policy.md)
and its [profile manifest](../agents/uif-worker-policy.json). Verify the
environment-owned bundle against the required version and the `offmenu`
profile. Keep cloud execution, Foo Codex and scoped MCP admission separate.
Use native Linear for UIF intake. Keep project toolchain and review contracts
self-contained. Source adoption does not establish environment installation,
runtime capacity, resource admission or publication authority.

## Explicit merge-only existing PRs

[ADR 0013](../adr/0013-merge-only-existing-pr.md) proposes the narrow amendment
to ADR 0005's issue-association requirement. A v4 existing-PR binding may select
`integration_mode: "merge-only"` with an explicit `issue_id: null` only after
this amendment/controller is accepted through its separately authorized bootstrap.
Such a binding rejects project/full-issue acceptance fields, never publishes or
completes Linear work, and ends at canonical `merge-verified`. Existing issue-bound
records and their fingerprints are unchanged. No candidate can adopt itself.

## Explicit Windmill runtime installation

[ADR 0015](../adr/0015-explicit-windmill-runtime-installation.md) defines the
proposed explicit installed `.offmenu-runtime/` location. It preserves private
`.delivery/` staging and existing runtime holds until a verified consumer handoff.
The source candidate does not install, select, or activate that runtime.
