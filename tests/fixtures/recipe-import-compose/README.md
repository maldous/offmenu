# OffMenu private / portable recipe import review (no writes)

Serve the repository as static files on a loopback-only fixture origin and
open this directory's index.html. Do not use the app, an existing browser
profile, remote APIs, or real recipes/accounts. Use the included fictional
JSON files. Both controls preview their own format, and both confirmations
end with “Review only. Nothing was saved.” No inbound or outbound app API,
account, storage or share target is attached. The receive-only flag
suppresses the portable component's preferences, polling and send controls.

- Portable source: 53796e77473821856cddf5c0f5087ffcdda1a73b, with only an
  opt-in receive-only fixture mode added. Culinary fields are allowlisted.
- Private controller: copied byte-for-byte from UIF-515
  c1be556a1b9ce2551d1aa89df6ba073de1096049. Its existing generation,
  destination and collision rules are exercised without a persistent sink.

This is not shipping integration. The real account UI must retain both
labels, pickers, previews and status regions; route both confirmations to the
approved common storage/revision contract before any shipping; rerun
keyboard/screen-reader plus no-write cancellation and callback tests on the
integrated UI. This fixture does not prove conflict safety across tabs,
reconnect, or cross-device persistence. Do not activate the separate draft
Arabic portable messages.
