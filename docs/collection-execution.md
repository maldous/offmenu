# Collection execution

Collection work is governed by the current
[curation architecture](curation-architecture.md), source notices and the
selected Linear issue. Treat each source, licence, acquisition, transformation,
consumer check and publication decision as separately evidenced work.

## Current constraints

- Keep source data, rights, retention, attribution and access restrictions with
  the selected source record.
- Do not infer worldwide coverage, food identity, household suitability, diet
  qualification or publication authority from collection structure or sample
  checks.
- Keep private imports, raw archives, credentials and provider receipts out of
  public source and the shared product corpus unless their actual policy permits
  it.
- Reconcile any incomplete, failed or uncertain acquisition before another run.

Use the active source contract and collection records for operational detail.

## Capacity and data integrity

Check account-wide capacity and reserve writes for user data before any
bulk import. Count index writes as well as rows. Preserve quota stops and
unactivated releases. A staged count does not establish activation.
Optional cache failure must not erase a valid upstream response. Report a
failed private save explicitly and retain the local copy. No quota bypass,
plan change or new provider follows from a capacity failure.
