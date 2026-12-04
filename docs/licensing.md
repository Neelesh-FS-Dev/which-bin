# Data sources and licensing

Last reviewed: 2026-12-04. Council website terms and OFF terms of use read in full; OFF forum thread 443 read. This is engineering research, not legal advice. Items marked **BLOCKER** must be resolved before public release.

## 1. Launch region: Guildford Borough Council (GB)

| Item | Detail |
|---|---|
| Source | Find out what goes in your bins, https://guildford.gov.uk/whatgoesinmybins |
| Source type | `council_website` (confidence: medium) |
| What we use | The material lists under the green recycling bin, the black refuse bin and the food caddy, plus the garden-waste, battery, and bin-contamination notes. Each rule keeps a short `source_excerpt`. |
| Retrieved | 2026-12-04 |
| Licence | **Unverified.** The search did not find the council's copyright or reuse statement. The council's own terms page was not confirmed as published under the Open Government Licence (OGL). |
| How we use it | Facts are recorded as structured rules. We do not republish the page text. Each rule is attributed to the council page. |

**BLOCKER (still open):** Before public release, either (a) get written confirmation from the council that the rules can be reused with attribution, or (b) confirm an open licence. Checked 2026-12-04: the council's [website terms](https://www.guildford.gov.uk/article/25230/The-terms-and-conditions-of-Guildford-Borough-Council-s-website) state ownership and disclaimers only. They grant no reuse licence and do not mention the Open Government Licence. So option (b) is not met. Until (a) is done, the rules are for development and internal testing only. The regional dataset is not published, and `regions publish` refuses it without the development-only flag.

Coverage: postcode districts GU1 to GU5 are a seed list, and it is incomplete. Checked 2026-12-04:
- GU23 (Ripley, Send) is in the Guildford council area, per two sources (crystalroof area data, Gazetteer). It is not added yet. A postcode district can straddle a boundary, and the schema has no finer unit, so adding a whole district could give wrong bins to people outside the borough. Add it only after a postcode-level check.
- GU12 (Ash) is not confirmed by the sources checked. Do not add it until it is.
- GU1 to GU5 are the Guildford town districts. Each one can also straddle the boundary. Confirm against the council's boundary data before launch.

Note: the council page's bin-collection calendar and its recollect widget are not used.

## 2. Barcode data: Open Food Facts

| Item | Detail |
|---|---|
| Source | https://world.openfoodfacts.org (API) |
| Database licence | ODbL (Open Database Licence) |
| Content | Database Contents License (DbCL) per the terms page. Product images: CC BY-SA. |
| Attribution | Show "Product data from Open Food Facts" with a link on every screen where product data appears. The API response includes an attribution string. |
| Share-alike | If we publish a database derived from OFF data, that database must also be ODbL. We do not publish an OFF dump. We cache only the lookups users make, with TTLs. |
| Caching | Checked 2026-12-04 against the [terms of use](https://world.openfoodfacts.org/terms-of-use). The terms set no limit on caching lookups and define no bulk-cache rule. They require the ODbL licence to be named, attribution to Open Food Facts with a link to the product page, and share-alike for derivative databases. We cache single-product lookups for 7 days (found) or 1 hour (not found), and publish no database, so no share-alike duty arises. The app links each product to its page. An Open Food Facts maintainer answered the caching question in the forum (raphael0202, 27 Sep 2024, [thread 443](https://forum.openfoodfacts.org/t/conditions-to-use-the-open-food-facts-api/443)). They called an intermediate server cache "a good idea" that larger third-party apps use, and recommend the JSONL export for bulk population. This is maintainer guidance, not a licence term. Our per-lookup cache fits it. The API documentation page (openfoodfacts.github.io/openfoodfacts-server/api/) was not read; check it before launch. |
| User-Agent | `WhichBin/<version>` plus a generic contact address set by `OFF_CONTACT`. No personal data is sent. |

The official terms are at https://world.openfoodfacts.org/terms-of-use. Re-read them before launch.

## 3. Licences for code and fonts

- Application code: to be chosen by the project owner. Not decided in this phase.
- Dependencies: checked at install time. Keep licences in `THIRD_PARTY.md` when dependencies are added.

## 4. Attribution that the app must show

- On every result: the source name, its URL, the verified date, and the confidence label.
- On the settings "Data sources" screen: each council source and its licence status, plus the Open Food Facts attribution.
