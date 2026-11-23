# Gold name search: generated offline contract

UIF-1310's reader and exact-path adapter are not mounted by the Worker and do
not admit or publish a package. They are independent of the app-only release.
The app and MCP must share one deployment-selected immutable release ID and
manifest SHA-256 after separate qualification. No caller supplies authority, a
source routing key, a release pin, or a field selector.

- Reserved HTTP shape: GET /api/gold/v1/names with q and locale only. The local
  reader accepts a plain two-field request. Locale is exactly en or fr. Queries
  use NFC, trim and collapse whitespace, and case-insensitive literal
  substring matching without accent stripping. The normalized query must have
  2–96 code points (raw input at most 384 UTF-16 units; controls, lone
  surrogates, and bidi controls are not accepted).
- In a verified complete package, ready contains the exact release ID and
  manifest SHA-256, selected locale, at most 24 matches, and hasMore. A
  source-record ID is opaque and is not canonical ingredient equivalence or
  product identity. Each match has its exact displayed name, locale, name
  field ID, and the matching publisher, edition, citation, attribution and
  licence reference. Names in the other locale and raw records do not leave.
  Exact duplicate display names on distinct source records stay separate.
- Empty ready results apply only to the validated selected release and locale.
  Invalid request, unsupported locale, and unavailable are separate outcomes.
  The reserved wrapper returns 200, 400, 400 and 503 respectively, no-store;
  wrong methods receive 405 (GET only), and unrelated paths are untouched.
- The exact producer/receiver handoff is compact or whitespace-formatted UTF-8
  JSON without duplicate member names. The manifest (up to 4 KiB) uses
  offmenu-gold-name-search-manifest/v1 with releaseId, languages [en, fr],
  recordCount (1–10,000), namesSha256 and noticeSha256. It is verified before
  any member beyond the manifest is read. Actual member size (up to 8 MiB
  each), byte digest and schema must match before a result can be emitted.
- The names member uses offmenu-gold-names/v1, releaseId and records. Each
  record has recordId, identityScope (source-record), and names {en, fr},
  each with name, nameFieldId, and attributionId. The notice member uses
  offmenu-gold-name-notice/v1, releaseId, attributions and bindings. Each
  attribution has id, publisher, edition, citationUrl, attribution and a
  license {label, url}. Each field binding is the exact recordId, locale,
  nameFieldId and attributionId. The receiver refuses missing/replayed fields,
  unrelated schema data, unused credits and unstable or incomplete membership.
- These schema checks are not source, rights, canonical identity, or public
  use approval. The byte reader is a local callable from a reviewed operator,
  never a URL fetch. A validated or refused immutable release is latched for
  one reader instance; withdrawal/adoption requires the separate runtime
  custodian to remove that instance. There is no automatically selected
  replacement edition or external fallback.
