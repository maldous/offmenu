# Using Global data in OffMenu

OffMenu search is a names-only prototype for an independently approved Gold
edition. This prototype does not activate an edition or look for a replacement
provider. An unavailable catalogue is not evidence that a food does not exist.

- [Check availability](#check-availability)
- [Save a measured basket](#save-a-measured-basket)
- [Keep private measurements separate](#keep-private-measurements-separate)
- [Evaluate a rule or save a contribution preference](#evaluate-a-rule-or-save-a-contribution-preference)

See the [data import guide](data-import-guide.md) for keeping private or
user-provided records separate from the public catalogue.

## Check availability

**OffMenu search** submits the name and selected food-name language, not a
provider, country, or edition. **Same as interface language** chooses only the
actual interface language. To search available name fields in another language,
explicitly choose English or French. Barcode and nutrition are not supported.

A response shows either an unavailable lookup, no name matches in a qualified
edition, an unsupported input/language, or the returned names. Use **Edition
fingerprint** to inspect the exact manifest digest. A name is a source record,
not ingredient equivalence or proof of barcode, nutrition or complete coverage.
See each result's original source link, licence, and attribution. No item is
added to your kitchen. Use **My kitchen** to return. System appearance remains
independent of food data.

## Save a measured basket

In **Advanced private and technical tools**, enter the basket in the measured
basket editor. Sign in through **My kitchen** before saving it privately. The
workspace does not calculate or compare a basket against public nutrient data.

## Keep private measurements separate

Sign in and review the consent field before saving a measurement or importing a
measurement file. Use history to review those records, export the complete
paginated history, or delete one returned group; reload the history after
deletion to refresh the totals.

## Evaluate a rule or save a contribution preference

Rules evaluate the evidence you supply. They do not fetch public evidence or
certify a claim. A signed-in contribution preference is not publication. The
browser uses a local download anchor for export; it does not transfer the file.

## Control and evidence map

H refers to the current workspace markup; J refers to its entry script; G refers
to the names-only search controller.

| Source locator | Source | Audience, task and guide lookup |
| --- | --- | --- |
| `a.workspace-brand[href="/"]` | H1 | Any reader: select the OffMenu brand to return to the app home. |
| `workspace-language` | H1 | Any reader: change the interface language (English/Arabic). This is not a source-data translation. |
| `href:/` | H1 | Any reader: return to My kitchen, including for account sign-in. |
| `button[data-theme-toggle]` | H1 | Any reader: switch the interface between light and dark appearance. This does not change data or language. |
| `gold-name-query` | H2 | Any reader: enter a food name. Typing does not look it up. |
| `gold-name-language` | H2 | Any reader: choose UI language or explicitly request English or French labels. No translation is inferred. |
| `gold-name-submit` | H2, J4 | Any reader: submit one name search. No other provider is called. |
| `summary:Edition fingerprint` | H2 | Any reader: disclose the manifest fingerprint only for the edition that answered the search. |
| `dynamic:gold-name-results/source-links` | H2, G | Any reader: open the selected record's original source or licence. No publisher link is opened automatically. |
| `summary:Advanced private and technical tools` | H3 | Any reader: expand/collapse advanced measured, private and technical inputs. Opening it does not sign in or send data. |
| `basket-json` | H3 | Basket analyst: enter measurements as JSON. This action does not look up or calculate public nutrients. |
| `save-basket` | H3, J12 | Signed-in user: send the current basket for private storage. |
| `health-consent` | H4 | Private account holder: authorize storage before a manual save or file selection. |
| `health-type` | H4 | Private account holder: select the measurement and unit together. |
| `health-value` | H4 | Private account holder: enter a value in the selected unit. |
| `health-date` | H4 | Private account holder: check local observation date/time before saving. |
| `health-source` | H4 | Private account holder: identify the source of the observation. |
| `save-health` | H4, J14 | Private account holder: save the new measurement group. |
| `health-file` | H4, J15 | Private account holder: selecting JSON starts the consent-gated import. |
| `health-history` | H4, J16 | Private account holder: load group deletion controls and descriptive statistics. |
| `health-export` | H4, J16 | Private account holder: export the paginated history, not just the displayed page. |
| `evidence-json` | H5 | Evidence reviewer: supply rule, market and assertions. |
| `evaluate` | H5, J17 | Evidence reviewer: evaluate the supplied claims, not independent verification. |
| `contribute` | H6 | Account holder: choose whether eligible facts may be considered. |
| `save-settings` | H6, J17 | Account holder: store the preference; this does not publish facts. |
| `href:/openapi.json` | H6 | Developer: open the personal API specification (not an authorization). |
| `dynamic:health-results/delete-group` | J16 | Private account holder: delete one returned group; reload to refresh totals. |
