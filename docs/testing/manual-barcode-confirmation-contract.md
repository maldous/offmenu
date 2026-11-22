# UIF-143/496: manual barcode Find must not stage an unresolved item

The accompanying deliberately red synthetic test executes the exact branded Guest
Find handler from `b804dd43`, spies on its staging boundary and supplies no
catalog, provider, stock or user data. Run it explicitly:

```sh
node --test tests/web/manual-barcode-confirmation.todo.mjs
```

The current handler fails by calling `autoAccept(code, null)` before the lookup.
It then clears typed input. The real callee stages an unknown in the receipt
draft before lookup completes; the final inventory write is a separate action.
The regression is not included in the usual `*.test.mjs` discovery until fixed.

An owner-approved adapter must acknowledge the unchanged lexical code (including
leading zeros), lookup generation, active unified Gold release and manifest
identity, and two expected lookup results. Use existing approved interfaces; this
note defines no new network endpoint. Classify only as follows:

- Complete same-generation/current-release exact match with verified provenance:
  display the match for explicit confirmation when entering a code manually.
- Both expected lookup results complete and explicitly negative on that same
  admitted release: show no match and offer manual entry as a distinct action.
  Merely rendering or selecting that offer must not add stock or draft a receipt.
- Missing catalogue/release, partial response, timeout, contradiction, ambiguity,
  or replaced release/generation: unresolved, never "no match". Preserve the code
  and other queued entries; offer a retry instead of unknown staging.
- Re-check generation, inventory/actor scope, eligibility and explicit user
  confirmation immediately before any future staging. Camera automatic acceptance
  and final stock confirmation remain separate existing behaviors.

Do not infer any of this authority from a local product-cache miss, a null product,
a provider-specific release, or the lexical shape of the barcode.
