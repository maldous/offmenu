# Personal food file v1

The standalone server adapter in `apps/web/server/personal-food-file.mjs` reads and writes UTF-8 JSON with the exact format identifier `offmenu.personal-food/1`. The caller selects record kinds and supplies both endpoints. Each endpoint identifies a person and household. Both endpoints must name the same person. A household identifies the context for access checks. All records belong to the person.

| Field | v1 representation |
| --- | --- |
| Envelope | `format`, `source`, `destination`, `rows` |
| Endpoint | `person` and `household`, each a private string ID |
| Every row | `kind`, stable `id`, private lineage reference `sourceId`, `provenance` (`sourced`, `estimated`, or `user-entered`) |
| Food | `kind: "food"` and a permitted personal `name` |
| Plan and confirmed intake | `kind: "plan"` or `"intake"`, zoned ISO timestamp `occurredAt`, numeric or null `amount`, and `unit` (`g`, `ml`, `count`, or `portion`) |

Private IDs consist of the literal prefix `private:` and 1–120 ASCII letters, digits, hyphens or underscores. This release performs no identifier conversion. A null amount records an unknown quantity. Zero records a measured or otherwise explicitly supplied zero, with its original provenance. Units and timestamps retain their supplied representations. The file limit is 2,000,000 UTF-8 bytes and 1,000 rows. V1 carries a private source reference. It has no fields for nutrient totals, household pantry content, asset bodies, recording-consent IDs, or clinical observations.

**Export.** The caller receives the JSON text and rejected-row field names. The trusted transaction supplies only the selected person's permitted private projections for the requested kind. It must verify rights to export each value, including food names and private source references. Request-supplied projections or relabelled catalogue IDs cannot establish ownership. A row with extra fields is reported and omitted.

**Import.** Preview returns eligible rows with their original indices and a report for rejected rows. An unknown format returns field names and no confirm operation. Malformed JSON, oversized input, or a mismatched endpoint fails before import. Confirmation takes an explicit list of preview indices and the current session. Equal records with the same kind and ID count as duplicates. A different record under the same key is reported as a conflict and the stored value is preserved. Cancellation closes that preview. Failed confirmations require a new preview.

**Host contract.** The host supplies `transaction(session, scope, direction, callback)`. It resolves the current user and authority for both endpoints and each selected kind, with distinct export and import grants. It must fence withdrawal, expiry and account/household changes through transaction commit. Its `readKind` supplies authorized private rows from the source. Its destination `get` and `insert` share one serializable transaction, with rollback on failure and uniqueness on person, kind and ID. Including private IDs in a file grants no access. File creation and confirmed local import initiate no third-party transmission. A copy the person saves or sends outside OffMenu cannot be recalled by withdrawing consent.

This adapter is qualified on synthetic stores. App UI, persistent storage, migrations from other formats, health connectors and recipe/cookbook exchange require separate integration and qualification.
