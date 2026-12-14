# Retained-cache custody summary

Use only an approved, pinned metadata profile. Finland remains manual-only.
Keep Norway and France acquisition dates unknown without original evidence.
Do not infer access, rights, or acceptance from the inventory.

## Read-only assessment

This is a proposed profile, not an installed job or access grant. It must be reviewed and pinned before use. It must not run an existing collector or the historical reporting script, which reads normalized rows.

1. Consume this immutable candidate index and the existing sanitized run receipt. The default phase reuses existing evidence without opening or rehashing raw assets.
2. For already authorized metadata paths only, open exact files relative to the existing read-only cache root using anchored directory descriptors and no symlink following. No recursive traversal or discovery of arbitrary payloads. Missing, unreadable, unsafe, over-limit and unknown pins remain distinct outcomes.
3. Strictly parse JSON metadata only: reject duplicate keys/nonfinite values; at most 64 KiB per approved small metadata file, 2 MiB total, bounded file count and runtime. Reject oversized indexes rather than silently truncating them. No archives, spreadsheets, source JSON rows or normalized rows.
4. Compare exact byte hashes and sizes when pinned. Keep byte digest separate from legacy payload-digest fields. Join source/release identity and declared artifact hashes without opening their payloads. Report `declared-only` for unverified artifacts, never `verified`.
5. Admit an acquisition timestamp only from an explicitly identified original-download event tied to the same artifact hash and a timezone-bearing timestamp. A general `fetchedAt` inserted by a normalizer is insufficient. Conflicts or absent evidence remain `unknown`. An age beyond 30 days is a policy-review flag, never a download trigger. Reuse existing artifacts for at least 30 days; unknown age blocks automatic replacement.
6. Emit only an allowlisted compact summary: candidate ID, source/release, accessibility status, digest/size match state, provenance state, original acquisition date or null with evidence locator, rights-claim state, hold state and missing-evidence reason. No source contents, raw rows, arbitrary errors, credentials or payload copies.
7. Stop on scope violations and retain all source holds, production/CIX pauses and native-crash no-retry state. There is no download, upstream revalidation, permission modification, new mount or execution fallback.

## Access limits

Identify unresolved paths from authorised records first. If needed, obtain
review for exact read-only metadata paths. Exclude raw bodies, credentials
and the oversized blob manifest. Do not broaden mounts or copy inaccessible
content as root.
