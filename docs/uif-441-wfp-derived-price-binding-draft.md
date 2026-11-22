# UIF-441: WFP market/price tuple admission, synthetic proposal

This is a test-only reader/writer contract sketch, not a real market-data
operation. All identifiers, price literals, permissions and sink records in
the test are fictional. The test never looks up a market, calls an API,
computes foreign exchange or reads/imports/exports a dataset.

[WFP's Market Prices API documentation][wfp] separates market, commodity,
currency, date range, price type and price flag; the flag distinguishes
actual and aggregate observations. The retained native Libya run-2 evidence
for package edition 2026-10-11T15:38:42.994027 separately preserves local
reported price and source-reported USD as field roles. A USD-looking value
does not establish a verified conversion. Modelled prices from another
authority and aggregate estimates must not become local observations by
matching their amount or market name. Use a release-scoped native market
key and resolved field locators, not a market display name.

The existing wfp_retained.py is the native string-preserving projection,
not evidence of derived comparison. This test covers a complementary
hypothetical guard: bind the exact context and field authority at each read
and the exact same context/authorized sink at the write. Require a known
native market in the same release. Reject conflicts separately and observe
zero writes rather than assuming rollback. Positive output is an
in-memory witness, not a financial comparison or real price.
Libya’s separate UIF-144 generation, rights/sink approval and actual
private derived-operation proof remain owner gates. Do not use the
synthetic fixture permission for a source record.

[wfp]: https://github.com/WFP-VAM/DataBridgesAPIClient/blob/main/docs/MarketPricesApi.md
