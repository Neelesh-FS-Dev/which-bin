# Matching approach

Goal: map what a user types to an item, and never guess between items.

## Pipeline

1. **Normalise.** NFKD, casefold, strip accents, replace non-alphanumerics with spaces, collapse whitespace.
2. **Tokenise and drop filler words.** Remove `the, a, an, my, some, of, and, please, bin, what, which, where, do, i, put`. Note that `bin` is removed from queries but kept as the alias `black bin` for general waste.
3. **Singularise tokens.** `ies` becomes `y`. `es` after `x/ch/sh/ss` is dropped. Trailing `s` is dropped unless the token ends in `ss`, is 3 letters or fewer, or is in the `NO_STRIP` list in `app/normalise.py`. Irregular plurals (`glasses`, `nappies`) are handled by aliases.
4. **Longest-phrase alias match.** Try the longest phrase first. `paint tin` beats `tin`, and `yogurt pot` beats `pot`.
5. **Decide.**
   - Exactly one item for the matched alias: `match` (method `exact` or `synonym`).
   - Two or more items share the alias (for example `foil`, `bottle`, `bag`, `glass`): `candidates` (method `ambiguous_alias`). The user chooses.
   - No alias match: fuzzy match with `rapidfuzz.fuzz.WRatio` against all normalised aliases. Accept candidates with score >= 78. Return the top 5 as `candidates` (method `fuzzy`). Fuzzy-only results are never returned as a `match`, so a typo still needs a tap to confirm.
   - No candidate at score >= 78: `unknown` with reason `no_item_match`.
6. **Attach rules.** For each returned item, attach the approved rule for the region. If none exists, the answer is `unknown` with reason `item_known_no_rule`. The item is known, but there is no approved rule to show. Candidates without a rule are still listed, with `rule: null`.

## Thresholds

| Setting | Value | Reason |
|---|---|---|
| fuzzy_min_score | 78 | Tuned on the cases in `backend/tests/test_normalise_and_matching.py`. Raise it if false candidates appear. |
| max_candidates | 5 | More than five is not a choice a user can make. |
| autocomplete_min_score | 70 | Autocomplete is permissive because the user is still typing. |

Thresholds are constants in `backend/app/matching.py`. Changing one must come with a test change.

## Product names

A barcode lookup gives a product name, not a query. `Index.map_product_name` finds the longest alias contained in the name, for example `baked beans` in `Heinz Baked Beans 400g`. It never uses fuzzy scoring. One item is a `match` with method `product_name`; several items are `candidates`. The app must show the product name and make it easy to correct the item, because a product called 'Glass Bottle Cleaner' would match `glass bottle`.

## Synonyms and ambiguity

- Synonyms are stored in `data/items.json`, one list per item. An alias may appear on more than one item.
- Ambiguous aliases are a feature, not a bug. The `foil` test: clean kitchen foil is recycling; crisp and sweet packets are general waste. The app must show both and let the user choose.

## Edge cases covered by tests

- Plurals: `tins`, `batteries`, `nappies`, `glasses`.
- Brand-like names: `Pringles tube`, `Heinz tin`. The brand word is not an alias and falls through to fuzzy matching or `unknown`. This is deliberate: a brand name does not tell us the packaging.
- Ambiguous items: `foil`, `bottle`, `bag`, `glass`. A vague word such as `wrapper` must never auto-match (`test_vague_words_never_auto_match`).
- Typos: `alumium foil`, `batterys`, `nappys`.
- Unknown: `xyzzy`. Known item with no rule: `cooking oil`.
- Empty or whitespace-only query: 400.

## Offline matcher (mobile)

`mobile/src/matching/` ports steps 1 to 4 and the exact-alias decision. It has no fuzzy step, so an offline query that is not an exact alias returns unknown. `mobile/src/matching/__fixtures__/normalise-cases.json` holds outputs from `backend/app/normalise.py`, and a Jest test fails if the two drift.

## Limits (documented, accepted for launch)

- No language model. Coverage is whatever the item aliases cover. The `unknown` response and the report flow are the safety net.
- Brand names, product codes, and multi-item phrases ("crisps and a tin") are not parsed.
