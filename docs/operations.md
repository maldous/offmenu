# OffMenu operations

Use the [maintainer guide](maintainer.md) for supported local setup, checks and
handoff. Work from the accepted repository baseline and preserve a held runtime
until its owner records a safe handoff; documentation work does not authorise a
reset, repoint, deployment or service change.

Use native Linear for live UIF work. Preserve the existing ledger for its
[operation records](maintainer.md#automatic-work-tracking). Pull requests
are code-review records, not a replacement action tracker. Preserve distinct
transport, pickup and completion evidence.

Current operations retain these boundaries:

- Install declared dependencies and run the checks applicable to the change.
- Treat deployment as a separately reviewed release action under current holds.
- Keep credentials, private documents and production snapshots out of logs and
  evidence.
- Enforce active source-policy, account and consent boundaries before reads and
  writes; unknown permissions deny the affected action.
- Do not widen private health/history access through kitchen membership or an
  omitted API scope.

## Runtime and acceptance boundaries

Verify the selected runtime and production bindings with their owner. Retain
the configured D1 binding, identity provider, vault key, redaction and maintenance
settings. Never overwrite private credentials or change authentication as a
side effect of publishing code. Check the release identity at `/api/health`
separately from feature acceptance.

Resolver leases prevent equivalent public misses from sharing in-flight request promises across Workers requests. Keys partition by source, exact query, source policy document and normalizer version. Expired leases are reclaimable; failures back off. Policy checks occur before reads and before writes. Source withdrawal immediately denies reads; maintenance removes expired cache, leases and explicitly expired private retained records. Shared contribution and behavioural aggregates remain disabled.

Private imported records retain original rights. Reviewed open sources permit private processing under their attached notices. Unknown provider persistence/export/derivation is denied until a reviewed active source policy permits the action/audience/market. `source_policies` is operator-maintained, not writable by anonymous import payloads. User-confirmed personal/retailer imports remain private and unverified. Provider disconnect removes account-owned source records; external credentials must be revoked at the provider separately. Sensitive unified kinds use dedicated consented health/history workflows, not generic data scopes.

Read-only REST and MCP use separately scoped tokens. Sensitive health scope is never automatically requested when the caller omits scopes. APIs remain account-scoped; a kitchen membership does not grant private measurements/history. Household-scoped delegated integrations and external-client certification remain acceptance work, not an implicit widening of existing token permissions.

Deployment acceptance: verify release commit, catalogue completeness, country/source pagination, special territory behaviour, synthetic calculations/comparisons, company candidates and warm cache, auth-required private routes, identity settings, OpenAPI/OAuth metadata, and browser demo. Recheck D1 counts, account aggregate revision/size and secret binding. Do not include private documents, credential values or production snapshots in logs or evidence files.

Public food-place API attribution: Overture/Foursquare references retain the full [Foursquare publisher NOTICE](https://offmenu-corpus.netlify.app/notices/overture-food-places/2026-09-23.1/FOURSQUARE-NOTICE.txt), Apache 2.0 and CDLA Permissive 2.0 licence copies. See [public lookup contracts and notices](places-national-expansion.md).
