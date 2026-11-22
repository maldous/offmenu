# UIF-437: CoFID 2021 synthetic denominator admission draft

This is a **synthetic fixture, not a pipeline, mapping approval, workbook
inspection or Gold promotion**. No downloaded or real custody records are
referenced by fixture inputs. The baseline is
b804dd43b8355c2d4f0ed723358376d940247238.

The [official CoFID publication][publisher] identifies Public Health England's
19 March 2021 edition (GW-2010). The [user guide][guide], pp. 7, 9 and 14,
distinguishes reporting per 100 g food, 100 mL specifically for alcoholic
beverages, and 100 g fatty-acid methyl esters for the appropriate profile
worksheets. The Gold contract must keep the matrix and denominator with the
source column, not derive them from the measurement unit or from a generic
component name. Specifically, the fixture's edible-food mass classification
requires independent row/column basis evidence; do not default every food to
edible or convert a beverage between volume and mass. EDPOR is a distinct
edible conversion factor, not a serving, and its presence alone does not
authorize a conversion.

CoFID guide-defined **Tr** and **N** are trace and present without a reliable
amount. Unknown/blank, not detected, and numeric zero must not collapse to
one another. Not detected appears only as a synthetic case with separate
verified-method evidence; this draft does not make a universal CoFID ND
claim. No historical vitamin/fraction cells, ambiguous Inorganics fields,
or duplicate-token join were exercised.

The existing normalization already preserves qualifiers and distinguishable
source-unit strings; see tests/test_source_observations_v2.py and
contracts/corpus/common-source-mappings.json. This draft adds a proposed
acceptance case for the remaining exact matrix distinction: the legacy
generic "g-fatty-acids" alone is not sufficient evidence for a FAME mapping.
It neither alters nor replaces the existing generic validator. Bind exact
edition, worksheet, cells, typed denominator and field rights before adapting
the real path. Where any field is not rights-cleared, it remains held; ensure
publisher credit and appropriate third-party attribution and never rehost
originals.

Run only these synthetic fixtures:
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p test_cofid_basis_admission_draft.py

[publisher]: https://www.gov.uk/government/publications/composition-of-foods-integrated-dataset-cofid
[guide]: https://assets.publishing.service.gov.uk/media/60538e66d3bf7f03249bac58/McCance_and_Widdowsons_Composition_of_Foods_integrated_dataset_2021.pdf
