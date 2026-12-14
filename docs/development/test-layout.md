# Test layout

The repository uses one `tests/` root, with runtime-specific suites:

| Path | Purpose | Command |
| --- | --- | --- |
| `tests/test_*.py` and existing Python subdirectories | Python package and offline-data tests | `python3 -m unittest discover -s tests -v` |
| `tests/web/*.test.mjs` | Browser models and Node-hosted contracts | `npm test` |
| `tests/edge/*.test.mjs` | Worker runtime contracts | `npm run test:locale-edge` |
| `tests/compat/pinned-schema-runtime.test.mjs` | Generated, pinned historical compatibility fixture | `node scripts/run-third-party-compatibility.mjs` |

For a bounded development change, use explicit affected paths:

```sh
npm run validate:dev -- tests/web/scanner.test.mjs --plan
npm run validate:dev -- tests/web/scanner.test.mjs
```

Use the current layout for development. The compatibility runner translates
pinned fixture paths into the test harness. Preserve the original manifest,
source identities and fixture bytes.

Some retained tests require historical Git objects, installed project
dependencies, or external acceptance evidence. A layout check does not certify
the unfinished scanner/UI work or qualify a production release.

Verify the migration against its immutable base without touching the index:

```sh
python3 scripts/check_test_layout.py
```

This checks relocated file presence, previously tracked literal relative-file
dependencies, pinned fixture bytes, and top-level Node syntax. It is separate
from behavioral tests and does not claim a full application pass.
