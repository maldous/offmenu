# Scanner lookup availability

Distinguish missing source facts from a failed lookup. When the selected lookup
is unavailable, Category and Ingredient match say **Lookup unavailable**. A
qualified field already loaded from a source remains visible during incomplete
coverage. A completed lookup without a qualified mapping retains its existing
unknown classification. Original barcode characters and qualification rules are
unchanged.

## Source and deployment

Apply the same labels in `apps/web/src/shelf-scanner.js` and
`apps/web/src/production-scanner/shelf-scanner.js`. Keep the generated
English messages and tests aligned with both renderers.

The normal repository build currently uses `apps/web/src/shelf-scanner.js`.
Production209 is separately composed and has additional source consumers.
Publishing the normal build over that deployment is not justified by this fix.
`scripts/patch_scanner_lookup_state.py` prepares exactly two label edits in each
preserved209 scanner asset, refusing different baseline bytes or nonunique
preimages. It writes private candidates and hashes beneath `.delivery/`; it does
not deploy or change the rest of the application graph. Reconcile the currently
served asset hashes before applying those candidates through the existing owner.

## Verification and limits

Run the focused checks with the pinned dependencies.

```sh
node --test --test-isolation=none tests/web/scanner-lookup-failure-state.test.mjs tests/web/production-scanner-queue-selection.test.mjs
npm run build
```

Use synthetic inputs to test a successful lookup, incomplete coverage,
an unavailable index and an unmapped result. Confirm qualified fields and
citations survive. Keep raw receipts and screenshots private. Check the
[API request budget](source-barcode-api.md) independently of the UI.

Require separate evidence for source integration, published bytes, authenticated
routing, live layout and physical camera use. Local rendering cannot resolve
the original scanner issue or establish the cause of a production error.
