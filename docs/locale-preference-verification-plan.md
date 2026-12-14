# Locale preference verification plan

This plan verifies the existing locale-selection contract without selecting a
new language, provider, account, browser operation or GeoIP service. All cases
require an authorised isolated fixture and preserve inputs, decision source,
selected locale, environment and residual gap.

## Required cases

| Case | Requirement |
| --- | --- |
| Precedence | Verify URL, device, cookie, profile, provider, accepted-language, country and fallback ordering with conflicting synthetic values. |
| Invalid inputs | Unsupported or malformed values fall through. Supported subtags resolve to their supported base. |
| Geography and fallback | Country is a coarse fallback hint only. It does not prove language, nationality or location. |
| Storage and cookies | Record guarded and unguarded failures separately. Do not claim universal storage-denial or offline support. |
| Account transition | Verify A-to-B and logout clearing with explicit device/URL overrides kept distinct from account hints. |
| Reload and forms | Record preservation, loss and warning behavior for safe unsaved fixture state. |
| First render and OS change | Capture first render and post-JavaScript locale/direction. Do not infer reactive OS support or no-flash behavior. |
| Catalog fallback | Check translated, missing, plural and interpolation cases. English fallback is not a complete translation claim. |

## Interface and evidence rules

Interface language remains separate from content language, country, units and
stored identifiers. Keep resource IDs, barcodes, quantities and canonical values
unchanged. User text and translation parameters are text, never HTML. Preserve
`html` language/direction, explicit fallback and source-language content.

Record browser/version, viewport, input method, locale, storage/network state,
source/catalog revision, accessible selector name, keyboard focus, selected
state, screen-reader/version and observed announcement. Distinguish physical
devices from emulation across Web, tablet, foldable and mobile layouts. Language
quality, provider activation, account continuity and publication require their
own evidence.

On a source, catalogue or caller change, rebind only affected cases. Keep prior
evidence at its original pin and do not silently broaden the locale set or label
English fallback as complete Arabic. Current ownership and final acceptance
remain in native Linear.
