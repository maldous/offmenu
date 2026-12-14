# Places checkpoint and recovery

## Checkpoint contract

`align-places-common.py --resume` only continues its own pinned state. A sibling
`OUTPUT.checkpoint.sqlite` holds the source/file/line cursor, a disk-backed unique
(source ID, record ID) index, counters and compressed packet buffer. Input paths,
all input-file hashes, output path, schema, contract, implementations and packet
options are pinned. SQLite commits identities and cursor together at packet
boundaries; uncommitted records are replayed. Resume skips prior input files and
reads the cursor file to the saved line boundary.

Compressed assets retain the existing deterministic packet encoding and grouping.
They are fsynced and renamed atomically. A closed file left between rename and
checkpoint commit is reusable only if it equals the exact saved buffer. Other
extra/missing/corrupt files fail closed. An interrupted `.pending` write or stale
writer lock requires explicit custody reconciliation; neither is deleted or
reclaimed by resume. Final package bytes/schema are not altered by checkpoint
sidecars; the creation timestamp is retained across resume. Previously accepted
packages remain immutable and cannot be resumed.

The writer lock guards one output destination, not all possible destinations.
Morgan must maintain one-writer allocation across paths. An abrupt process death
leaves this lock intentionally held. Full-run throughput, filesystem power-loss
behavior and production-scale SQLite usage have not been qualified. Pins require
rehashing inputs on resume. Concurrent mutation of admitted inputs is prohibited.

## Storage and admission

Verify the selected partial inventory, source equivalence and identity
state before reuse. Retain partial and truncated assets unchanged. A count
cannot establish which files changed. Account for current free space,
output copies, SQLite journals, scratch, publication and reserve before
admission. Do not discount retained bytes. Keep the 35 GiB launcher held.
Require Morgan review, approved peak allocation, explicit new-run custody
and the all-eight-package acceptance gate. An inventory read cannot admit
a writer or grant publication.
