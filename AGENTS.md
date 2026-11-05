# OffMenu developer and agent entrypoint

## Orient before acting

1. Read the [product North Star](README.md) for the intended household loop;
   its foundations and planned connections are not a claim of shipped behavior.
2. Read the current session's OffMenu operating entrypoint at
   `/home/user/Documents/Codex/2026-10-13/task-3/OFFMENU-OPERATING-ENTRYPOINT.md`.
   Use its existing authority, native owner context and result/checkpoint contract.
   Follow its current mobile action-first chat naming and handover rules.
   The [maintainer guide](docs/maintainer.md#work-tracking-and-historical-operational-ledger)
   identifies the existing Foo ledger mapping. Missing paths require a mapping
   or exact source packet returned to the current owner, not another ledger.
3. Read current [UIF-120 intent](https://linear.app/maldous/issue/UIF-120/deliver-the-native-platform-harness-with-developmain-release-delivery)
   and [UIF-130 acceptance](https://linear.app/maldous/issue/UIF-130/verify-coherent-migration-recovery-and-operational-handover),
   then the assigned issue and exact owner/path scope. Use fresh accepted-source
   evidence; a local `origin/develop` ref, old receipt or assignment is insufficient.
4. Follow [fast orientation](docs/maintainer.md#fast-agent-orientation) to record
   actual workdir, branch, HEAD/tree, dirty paths and runtime. Keep accepted
   product source, installed controller source and your checkout distinct.
   Preserve other writers' work and loaded runtime paths; never reset or switch
   a shared checkout to make the versions look alike.
5. Use the [code map](docs/README.md#code-and-workflow-map),
   [delivery architecture](docs/development/delivery-architecture.md) and the
   smallest relevant runbook/skill. The local
   [UI skill](.agents/skills/offmenu-impeccable/SKILL.md) applies to authorized
   frontend work, not backend operations or data admission. Architecture diagrams
   describe a target; the current source and accepted receipts establish behavior.

Ordinary eligible work belongs to the existing engine, providers and domain
owners. Root/Gateway retain accountability and concrete exception handling;
do not replace the platform with chat dispatch, a new controller or invented work.
A discovery recommendation or missing-input qualification is not coding admission.
Route useful JavaScript, metadata, review and hosting work through its actual
owner/contract; absence of a generic Python defect does not make that work absent.

Read `docs/standards/repository.md`, `repository-standard.json` and the relevant
ADR before changing structure. Read `tools/delivery/README.md` for the repeatable
workflow. Discover the actual source/manifests before proposing new rules.

Use `develop` for integration, `main` for reviewed releases, and a reviewed
`feature/` or `bugfix/` branch for changes. The standardization workstream uses
`feature/langgraph-delivery-standardization`. New qualified product/backlog work
uses its own exact bound feature/bugfix branch. There is one Git integration writer.
Existing historical workers and the hourly automation remain suspended. Do not infer that
a Linear assignment or a prepared Symphony workflow permits their resumption.
Newly and specifically authorized, manifest-bound work may obtain fresh normal
provider, resource and ownership admission. This does not resume historical
workers, enable `automatic_start` or change `legacy_workers_resume`; all mandatory
platform confirmations and access/security limits still apply.

For releases, follow ADR 0009 and `config/delivery-release-policy.json`. Freeze
an exact candidate from accepted `develop`; exhaustive qualification stays bound
to its source, tree and artifacts while `develop` advances. Publish the frozen
candidate through `release/candidate-<candidate fingerprint>` into `main` only
after separate release review. Verify the resulting tree and immutable tag;
keep `main` static between approved releases. Source acceptance, installed
delivery BAU, application deployment and product acceptance are separate facts.

Select work using [task routing and tracking](docs/development/task-routing.md).
Keep immediate bounded answers and genuine decisions with the coordinating owner;
use available independent reasoning for separable analysis, owned Foo/Stokowski
branches for repository work, and resource-admitted Windmill jobs for long-running
deterministic work. Link runs and evidence to the existing Linear outcome rather
than creating issues for messages or subprocesses. Recover from durable receipts;
chat polling is not an execution or recovery mechanism. Capacity ceilings describe
available capabilities, not utilization targets or permission to resume workers.

For new origin-specific validation, retain exact source/review/workspace/output
bindings; source-only extraction is not a coding attempt. Record requested model,
effort and provider separately from observed or unknown resolution and resources.
Treat a ready-refill observation as provisional; use normal admission before work.
The proposed extension is scoped in ADR 0006 and does not relax existing gates.
For completed validation and standalone unit review, follow the [canonical runbook](tools/delivery/README.md#completed-validation-and-standalone-unit-review).

Classify source, generated files, historical evidence and private runtime data
before moving anything. Preserve data/configuration holds in the reconciliation
handoff. Keep checkpoints/logs private under ignored `.delivery/`; never add raw
datasets, credentials, screenshots or runtime receipts to Git.

Discover -> propose/record standards -> apply bounded changes -> check behavior
and accepted output hashes -> publish reviewed source -> verify remote content.
Record base/head, exact paths, checks, remaining failures and next step. A push
is not application acceptance. Changes to standards require version and ADR.

Use the already qualified environment when available; dependency installation
is setup work, not a prerequisite to reading the repository. For the applicable
source/layout checks, run `.venv-delivery/bin/python -m offmenu.delivery discover`,
`.venv-delivery/bin/python -m offmenu.delivery check` and
`.venv-delivery/bin/python scripts/check_final_layout.py`.
Use the pinned delivery environment for the graph and its tests. Runtime test
locations are `tests/web`, `tests/edge`, `tests/compat`; Python suites stay under
`tests/`. Historical pinned snapshot paths remain historical.

Linear records work/dependencies/acceptance; Stokowski provides admitted coding
sessions; Windmill executes bounded deterministic jobs; LangGraph tracks finite
workflow decisions/checkpoints. Review task command arrays as executable code.
Reconcile uncertain effects before retrying the same immutable task ID. No
recursive managers, automatic push/deploy, new schedules, new paid API charges or private telemetry are enabled by this workflow. Evidence-bound automatic integration into develop is enabled under ADR 0005 and tools/delivery/integration-policy.json; only the authenticated integration owner may consume its typed actions. Coding children cannot authorize their own merge.

No Actions execution/dispatch/retry, production deployment, live food/barcode
lookups, local model installation, force push/reset/clean or permanent data
removal is authorized. Inspect workflow triggers before publishing. Only push
this authorized feature branch; do not push the runner control branch.
