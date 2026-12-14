# Documentation for maintainers

Start with [setup, checks, local run and configuration](maintainer.md), then
[operations and integration](operations.md). Use the accepted source/release
receipt for the work; dated reports do not establish current activation.

For scoped REST/MCP, schema limits and offline executable examples, use the
[developer interface reference](developer-interfaces.md).

For source-bound user guidance, see [support and optional-service preferences](support-preferences-guide.md).
The guide distinguishes reviewing a request from submitting it and separates
native help from optional third-party services.

For barcode capture, source-result inspection and session controls, see the
[source-bound scanner task guide](scanner-user-guide.md).
For a bounded control-to-task/help map and explicit remaining coverage gaps,
see the [scanner control crosswalk](scanner-control-help-map.md).

For the member's assistant name, private instructions and save/conflict states,
see [Personal AI preferences](personal-ai-guide.md).

## Source and ownership boundaries

Use native Linear to verify current assignments. Worker identifiers in source
contracts constrain review, custody and integration. They cannot establish an
active session. Keep private paths within the authorised environment.

The byte-pinned delivery ledger, type-discovery input, referenced JSON evidence,
collection manifests, service
inventory, portfolio bindings and fixture snapshots are machine inputs.
Read them only for the matching release or check. Their observations cannot
establish current runtime access, source rights or release acceptance.

## Source-bound user guides

These guides describe the pinned implementation and distinguish it from live
service, device and account qualification:

- [Account data, privacy and backup controls](account-data-guide.md).
- [Kitchen inventory and planning](kitchen-planning-guide.md).
- [Using a shared kitchen](shared-kitchen-guide.md).
- [Find and use recipes saved in your kitchen](recipe-library-guide.md).
- [Application administrator controls](administrator-controls-guide.md).
- [Food history and recorded estimates](insights-guide.md).

The OffMenu documentation owner maintains these alongside their linked source.
Contextual in-app help and search integration remain separate work.

## Code and workflow map

| Area | Entry points and guides |
| --- | --- |
| Local CLI / small Python UI | `src/offmenu/cli.py`, `src/offmenu/server.py`, `src/offmenu/web.html`; [local demo](maintainer.md#local-python-demo-and-server). |
| Browser app / Worker | `apps/web/src/`, `apps/web/assets/`, `apps/web/server/handler.mjs`, `scripts/build.mjs`; [build outputs](maintainer.md#checks-and-generated-files). |
| Retailer extension | `apps/retailer-extension/popup-source.js`; [extension guide](../apps/retailer-extension/README.md). |
| Authentication seam | [foundation](better-auth-foundation.md), [deployment-selected runtime seam](better-auth-runtime-seam.md); source integration is not activation. |
| Local originals / static delivery | [curation architecture](curation-architecture.md), [source acceptance](source-acceptance-contract.md), [refresh/acquisition](refresh-acquisition-contract.md). |
| Private source-only processing | [ingredient ingestion](ingredient-ingestion.md), [`tools/source-processing/`](source-processing/README.md) source interfaces; selected inputs and review are required. |
| Member food history and recorded estimates | [Insights guide](insights-guide.md), including record scope, missing data and full-history export. |
| Application administration | [Administrator controls](administrator-controls-guide.md) for reviewed settings and existing public source policies. |
| Work and action status | Existing OffMenu Linear issues hold active status, dependencies and acceptance; [routing and documentation homes](development/task-routing.md#documentation-homes-and-update-responsibility) define the complementary repo/ADR/AGENTS references. GitHub PRs are code review; historical ledgers preserve provenance. |

For repository layout, use the [root architecture](development/root-layout.md).
For repeatable discovery, delivery and recovery, use the
[delivery workflow](../tools/delivery/README.md).

## Archive and specialist evidence

The [documentation archive](archive/README.md) preserves dated handovers,
consolidation records, reconciliation material and review receipts. It is kept
outside the maintained navigation set. Use an archived record only when a
current guide identifies the exact record needed for provenance or compatibility.

Foo runner documentation describes a separately selected execution workflow. It
is not required to build or run the local demo. AI instruction files have their
own maintenance lane and do not replace this maintainer guide.

## Community task guides

For translation suggestions, see [how to report wording and what GitHub makes public](translation-feedback.md).

Members can use [recipe contributions and public profiles](recipe-contribution-guide.md)
for the implemented community submission, comment and voting controls.
Administrators can use [AI community review](community-ai-review-guide.md) for
settings, explicit review requests and decision states. These guides describe
the source controls; they do not establish that a live service has accepted or
published a contribution.
