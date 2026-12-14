# Help search verification plan

This plan defines current acceptance requirements for contextual help and search.
It does not create help content, product actions, a new index owner or a release
gate. Use synthetic fixtures only. Never trigger purchases, confirmation,
account changes or exports while verifying help.

## Required fixture coverage

Verify these source-control topics against the actual content and search index:

| Fixture | Required distinction |
| --- | --- |
| Account backup | Account discovery and backup are not profile mutation. |
| Shopping share and copy | Sharing, copying, printing and downloading are separate actions. |
| Shopping CSV | The export includes the documented fields and is distinct from food history or stock import. |
| Receipt confirmation | Grocery addition, shelf replacement and removal are separate stock-changing modes. A completed receipt is not an active confirmation. |

For each query, record source/control pointer, content ID/hash, index revision,
ordered results, relevant and misleading matches, contextual entry, destination,
return behavior, failure states, environment and unresolved gap. A keyword match
does not establish relevance. A top result that contradicts source behavior
fails the fixture.

## Interaction and accessibility requirements

Verify empty, whitespace and no-match queries separately from index or network
failure. An unavailable destination must explain the condition and provide a
safe return path without performing a product action. Record keyboard entry,
submission, clear, result traversal, opening and return, visible focus, focus
order, accessible names and announcements for loading, count, no-result and
error changes. Test Web, tablet, foldable and mobile layouts, distinguishing
emulation from physical-device evidence.

Record browser/version, viewport, input method, locale, content/index/source
revision, screen reader/version when used, result and any unavailable equipment.
Accessibility markup or a source-only check does not establish device or
assistive-technology acceptance. Recheck only affected fixtures when source,
content, destination or index revision changes.

Existing task ownership and final acceptance remain in native Linear.
