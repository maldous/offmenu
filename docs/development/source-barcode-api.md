# Source barcode API request budget

The scanner allows 40 seconds per request. The index uses one
absolute 30-second deadline across manifest, shard fetch, SHA verification,
stream parsing and response validation. Caller cancellation still aborts it
immediately. There is no retry, alternative source, cache, larger data limit,
identity promotion or change to the existing facts hydration budget.

## Source and deployment boundary

The source lives in `apps/web/server/source-barcode-api/`. Verify the selected
module and custody mapping in [the provenance record](source-barcode-api-provenance.json).
Keep private packets and populated datasets outside the checkout.

The canonical application build and the deployed modular application currently
have different source closures. This component is not added to the canonical
dispatcher here. Build its replacement module with:

```sh
node scripts/build_source_barcode_api.mjs
```

It writes the standalone ESM endpoint bundle and build metadata under ignored
`.delivery/source-barcode-api/`. The public factory and nine named exports match
the accepted 207 module. Only the existing integration publisher may reconcile
the active module hash and replace `source-barcode-handler-205.mjs` while
preserving the fixed selection, dispatcher, bindings, auth, scanner and other
modules. A whole normal app build is not an appropriate production replacement.
No deployment occurs from this build command.

## Acceptance evidence

Use synthetic fixtures and fake clocks to verify expiry and cancellation.

```sh
node --test --test-isolation=none tests/edge/source-barcode-index-budget.test.mjs tests/edge/source-barcode-facts-api.test.mjs
```

They preserve candidate-only response parity, exact source/citation/asset
verification, zero/unknown values, ambiguity, scoped misses, complete stream
boundaries, finite expiry and cancellation. A 33-second cumulative index delay
still fails without claiming absence. A noncooperative fetch expires without a
duplicate request. These tests use explicit synthetic fixtures and fake clocks.
Keep source data and runtime receipts private. Test the actual selected
runtime and verify the served module independently. A deadline regression
cannot identify the cause of a live failure without matching request evidence.
Require independent review and actual [scanner acceptance](scanner-lookup-availability.md).
