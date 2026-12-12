# Search (Sprint 3)

## Index
`search_documents` holds one row per **active shop** and per **active item**: normalised
`search_text` (lower-case, `unaccent`, apostrophes folded; shop name + description + area names +
category names in rw/en/fr; items add title, description, attributes), `category_ids` (with
ancestors), `district_id`, `location` (pin, or area centre when unpinned), `tier`, `boosted`.
Indexes: trigram GIN on text, GiST on location, GIN on categories. Rows are written by
`businesses.service.indexing.reindex` and `catalog.service.index_item` inside the writing transaction.

## Query
1. The query is normalised and split into ≤6 words. Each word expands to its synonym group
   (seeded rw/en/fr groups in `search_synonyms`, ≤8 variants, synonym weight 0.92).
2. A document is a candidate if **any** variant of **any** word has `word_similarity ≥ 0.40`
   (tolerates one transposition or dropped letter); the text score is the mean of each word's
   best variant, floored at 0.30.
3. Filters: district, category (ancestors included), minimum tier, item type, radius.

## Ranking
| Inputs | Score |
|---|---|
| text + point | 0.50 text + 0.35 proximity + 0.15 tier |
| text only | 0.85 text + 0.15 tier |
| point only | 0.75 proximity + 0.25 tier |
| neither | tier |

`proximity = exp(-d / 4 km)`, `tier = tier_rank / 3`, plus +0.03 for the `search.priority_boost`
capability (a nudge, never a jump over a better match). `sort=distance` orders by metres.
Pagination is keyset on `(score, business_id)`. Unpinned shops report `distance_is_approximate`.

## Not in v1
`open_now`, district centroids for unpinned shops (arrive with the NISR import), an external engine.
