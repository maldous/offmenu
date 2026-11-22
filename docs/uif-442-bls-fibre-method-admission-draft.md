# UIF-442: BLS 4.0 synthetic fibre-method admission draft

This fixture implements only the proposed identity and provenance check. It
does not open a BLS file, use real row coordinates or references, or
calculate a fibre amount. The only provider data used are public metadata
and a published component identifier.

The [MRI BLS FAQ][faq] distinguishes six fibre fractions from total fibre
and describes FIBHMW as a high-molecular-weight fibre sum that is only
partly calculated. [MRI's methodological update][mri] explains how BLS 4.0
changed fibre definitions and analytical coverage. Therefore a publisher
value may have a documented formula origin or some other supported direct
origin; the field's family and symbol do not prove the method for an
individual triplet. The fixture's direct and formula branches are
fictional acceptance scenarios, not verified public rows.

A later authorized private mapping must prove the exact 4.0 component
value/origin/reference triplet, coordinate-bound applicable method and
version, citation and field rights, with a determinate named consumer.
Keep origin category and reference; when the scope of the method is not
verified, retain source evidence and mark it non-comparable. Do not merge
FIBHMW with total fibre from an older BLS edition or another source simply
because it has a similar label or common denominator. Reuse the existing
private component-correction receipts; this draft does not solve the
418-column discrepancy, unresolved formula-use entries, four mass holds,
or rights of linked third parties. No ingest or Gold release.

[faq]: https://www.blsdb.de/faq
[mri]: https://www.mri.bund.de/de/aktuelles/meldungen/meldungen-einzelansicht/ballaststoff-definition-aktualisiert/
