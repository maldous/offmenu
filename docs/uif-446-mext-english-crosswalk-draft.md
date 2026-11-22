# UIF-446: synthetic exact MEXT English-label admission draft

This is an executable synthetic acceptance proposal only. It opens no
workbooks, retrieves or translates no provider records, and touches no
numeric values. Every food code, name, coordinate, authority marker and
review record in the tests is fictional. Only public edition metadata is
real.

The [publisher’s corrected Eighth Revised 2023 supplement listing][current]
is not the [Seventh Revised 2015 English workbook listing][english]. The
2023 edition was corrected on 27 March 2026. The [official FoodDB][fooddb]
notes when its public web interface incorporated that correction; web
implementation timing does not create a new workbook. A scholarly citation
or an English title on a publishing page cannot bind a row.

In a production review, require a trusted reviewed registry. Lookup must
bind the corrected edition, worksheet and cell, food code, original
Japanese wording and preparation. An English publisher label may be reused
only when an authoritative cited crosswalk binds both exact edition-specific
coordinates and equivalent preparation, with attribution. An independent
review can instead approve an attributed English gloss of a named source
coordinate; mark it derived, preserve Japanese text and do not present it as
publisher-authored. Without evidence, keep Japanese source-language fallback
and exclude any proposed English mapping. Matching food codes cannot bridge
raw and cooked variants. This fixture does not infer rights, promote a Gold
record, or clear any retained numeric-basis hold.

Run the synthetic checks:
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p test_mext_english_crosswalk_draft.py

[current]: https://www.mext.go.jp/a_menu/syokuhinseibun/mext_00001.html
[english]: https://www.mext.go.jp/en/policy/science_technology/policy/title01/detail01/1374030.htm
[fooddb]: https://fooddb.mext.go.jp/
