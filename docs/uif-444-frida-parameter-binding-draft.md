# UIF-444: synthetic Frida 5.5 field-binding test proposal

This draft never opens Frida files, reads real records, assigns a real
ParameterID or authorizes a field. The synthetic permission set cannot be
used for production. Use the edition accession 10.11583/DTU.29500682.v8 as
metadata only.

The [DTU research record][dtu] establishes the table roles: Food identifies
foods, Data_Normalised provides measurement observations and source references,
and Parameter carries chemical data and reference identifiers. DTU's public
presentation distinguishes a per-100g column from a percentage column in some
nutrient groups. That display is not a v8 workbook parameter dictionary.
The fixture's percentage matrix is intentionally fictional. The independent
native run-3 checks of FoodID/ParameterID structure and number formats do not
prove semantic equivalence, workbook-wide unit assignment, or field rights.

This draft exercises a release-specific FoodID and Data_Normalised ParameterID
join to exactly one Parameter record carrying an explicit unit/basis and a
source reference. Reject a transposition even if the units or numerical
representations look alike; reject ambiguous duplicate joins or metadata from
another edition. A later private mapping must also bind immutable workbook
custody, exact coordinates, authority for the denominator and matrix,
operation-specific field permission and a named consumer. No real
observation was promoted or read.

[dtu]: https://orbit.dtu.dk/en/datasets/f55019c6-9d39-444b-b427-2a0fb4d1fff9/
