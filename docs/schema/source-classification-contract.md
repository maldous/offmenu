# Source classification and relationship projection

The [validator](../../apps/web/src/source-classification-contract.mjs) and
[schema](source-classification-contract.schema.json) are accepted for format
validation only. They confer no semantic, data, image, index or runtime approval.
Worker57 owns the projection, Worker56 the snapshot relationship index, Worker19
the source DTO, Worker13 the visual resolver and Worker00 serialized integration.
Gateway retains scheduling.

Use `.classificationProjection` on source carriers. Require nonempty reason
codes for nonfood, not-applicable, unresolved and conflicting records. Require
finite JSON data, explicit identity state, typed relationships and evidence pins.
Accept only ordinary objects or null prototypes for object fields. Reject arrays
as visual objects, Date, Map and Set instances. Preserve literal prototype-shaped
keys, nulls and exact decimal strings. Non-null idScope and relation strings
must contain at least one character.

`source-classification-contract.mjs` exports `offmenu-source-classification-relationships/1`, a structural validator and an explicit unresolved constructor. It performs no matching, translation, normalization, source lookup, numerical conversion or semantic qualification. Producers must actually verify backing-source/admission pins before constructing positive records. A client status flag or schema validation alone is never admission authority.

Each envelope has:

- `sourceBinding`: exact source record ID and snapshot SHA-256; preserve an existing `sourceObservationReference` verbatim when available. Null is allowed where no valid observation/2 binding exists. Never fabricate private/public observation IDs from UPCs or a different snapshot. Preserve occurrence/native binding, source pointer, language and provenance in this object where supplied.
- `classification.disposition`: `ingredient`, `type`, `nonfood`, `not-applicable`, `unresolved`, or `conflict`. Missing classification is unresolved. Nonfood/not-applicable requires explicit qualified evidence and a concrete reason, not a missing ingredient field or a product title. Books/shoes cannot be guessed into ingredients or guessed into nonfood from their names.
- `classification.ingredientApplicability`: explicit `applicable`, `nonfood`, `not-applicable`, `unresolved`, or `conflict`, kept separate from a supported type ID. A source-qualified canonical nonfood type can use disposition `type` with applicability `nonfood`; it cannot become an ingredient. Unresolved fields are not automatically nonfood or not-applicable.
- `canonicalId`, `idScope`, `relation`, and `identityEquivalence`: ingredient/type records need an existing evidence-backed ID with its actual scope and relation. The accepted Beurre source-local class IDs are source-scoped memberships with predicate `represents`; they are **not** global exact identity or a type-icon crosswalk. Do not infer taxonomy/crosswalk versions from an ID suffix. No new canonical ID is created here.
- `evidenceRefs`: existing assertion ID plus exact admission `{path,sha256}`. Keep source assertion/review/operation distinctions and snapshot/citation/context restrictions. Positive, nonfood and not-applicable decisions need qualified evidence; unresolved/conflict records retain explicit reason codes and no forced ID. Competing assertions stay separate; never select an arbitrary winner or average values.
- `relationships`: existing typed assertions **verbatim**, including subject/predicate/object or property/value, original source quantity lexemes, nutrient and unit IDs, amount state/decimal text, basis, method/date, citations, original language/variants and qualification. Do not derive a recipe edge, quantity, nutrient equivalence or unit conversion. `source-local`, existing unit-format references and global canonical relations must remain distinct. A source-pair candidate is not a declared nutrition/profile link.
- `visualClassification`: null until the same backing store supplies Worker13's separately qualified visual envelope. When present it preserves that envelope: exact observation/2 and product record binding, ingredient applicability, ingredient/type mappings, accepted concept definitions, taxonomy/crosswalk/evidence and approved presentation rights. Semantic class membership alone does not synthesize `relation:exact`, a photo, an icon mapping or its approval.

All visual consumers call the **existing** `associateProductVisual` / `selectProductVisual` path. The resolver chooses an eligible source photo, then a qualified canonical ingredient/type illustration where the exact evidence and approved presentation exist, then approved OffMenu fallback. Views do not implement another visual taxonomy or infer it from names. The current Beurre consumer calls this resolver and returns its fallback because no valid observation/2/detail/icon crosswalk is available for the curated graph.

The accepted registry covers 13 source-local aliases and six microgram
notation aliases within their exact contexts. Preserve original codepoints,
language, form and source sense. Do not infer global ingredient identity,
case, Unicode, substring, translation, unit or basis equivalence.

Bind each index to the selected operation and terminally qualified snapshot.
Worker56 supplies the denominator and counts. Worker57's two-path consumer
cannot qualify the entire corpus. Record mapped, source-local, joinable,
nonfood, not-applicable, unresolved and conflicting counts separately.
Preserve all evidenced paths and require independent source review and
admission for new semantic assertions and visual presentations.
