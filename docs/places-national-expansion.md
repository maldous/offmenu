# Food places and national composition

Use the selected release manifest for coverage, source counts and serving
status. Do not extrapolate from a downloaded file to a live release.

UK maps to GB; unsupported tags stay in `sourceCountryTags` and are not allocated
by country filters. Category, country, confidence and operation remain source
assertions. Ownership, inventory and diet qualification remain unknown. Farm
classification alone does not establish food production. There is no confidence
threshold, first-N cap or name-only identity merge.

## Public API attribution and notices

`GET /api/data/public?source=overture-food-places&country=AU&kind=retailer`
returns selected place references. Every record carries original source licences,
attribution, provider names and links to notices. **Foursquare source data requires
the full [publisher NOTICE](https://offmenu-corpus.netlify.app/notices/overture-food-places/2026-09-23.1/FOURSQUARE-NOTICE.txt).**
The [Apache 2.0 licence](https://offmenu-corpus.netlify.app/notices/overture-food-places/2026-09-23.1/Apache-2.0.txt)
and [CDLA Permissive 2.0 licence](https://offmenu-corpus.netlify.app/notices/overture-food-places/2026-09-23.1/CDLA-Permissive-2.0.txt)
are also served with checksummed copies. OffMenu's field selection and omissions
are disclosed. Original Parquet files, contacts, street addresses and geometry
remain local. See the authoritative [Overture attribution rules](https://docs.overturemaps.org/attribution/#places)
and [Foursquare notice](https://opensource.foursquare.com/places-notice-txt/).

National lookup source IDs are `fineli`, `foodfiles` and `sweden-food`, with
country filters FI, NZ and SE. Source nutrient values are unchanged and definitions
stay namespaced. Missing and trace values remain distinct from zero. New Zealand
fatty-acid and nitrogen denominators are not treated as per-100g whole-food values.
Its multiple energy, carbohydrate and fibre definitions remain separate locally;
canonical energy uses the explicitly identified FSANZ available-carbohydrate
calculation. Original recipe bodies and dietary assertions do not become verified
meal plans or diet rules.

[Fineli's CC BY 4.0 notice](https://fineli.fi/fineli/fi/avoin-data) requires THL
attribution without implying endorsement. Preserve the meaning of source citations and the release identity.

[FOODfiles terms](https://foodcomposition.co.nz/terms/) require unchanged source
data, attribution and downstream access subject to those terms. These conditions
remain in every curated record's provenance. The supplied Excel names table
resolves one unescaped tilde in the text sampling-description field. Treat the selected
installer and online search data as separate source versions.

[Sweden's publisher terms](https://www.livsmedelsverket.se/livsmedel-och-innehall/naringsamne/livsmedelsdatabasen/sok-naringsinnehall/)
require source/version attribution and unchanged values. The export itself names
version 2026-07-01. Recipe-derived composition entries provide nutrient references,
not quantified cooking instructions.

Keep Finnish recipe formulae, source factors and dietary flags separate
from verified planning eligibility. Unknown yield remains unknown.
