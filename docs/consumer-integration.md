# Search and curation API

Use the [local interactive schema](http://127.0.0.1:8000/docs) after [starting Compose](deployment-and-distribution.md). The full REST contract is currently unversioned. Consumers should depend on the search response and place details only. Keep curation routes private.

## Search examples

```bash
base=http://127.0.0.1:8000
curl -fsSG "$base/api/knowledge/search" \
  --data-urlencode 'q=a place to listen to a live band' \
  --data-urlencode 'city=Accra' --data-urlencode 'entity_type=restaurant'
curl -fsSG "$base/api/knowledge/search" \
  --data-urlencode q=jollof --data-urlencode area=Osu \
  --data-urlencode currency=GHS --data-urlencode max_price_minor=16000
```

The second request returns a menu item with these selected fields on the original seed. Additional fields, including IDs and scores, are omitted here.

```json
{
  "query": "jollof",
  "results": [{
    "kind": "menu_item",
    "retrieval_sources": ["structured"],
    "record": {
      "name": "Toolo Beefy Jollof",
      "currency": "GHS",
      "price_minor": 15000,
      "availability": "unknown",
      "entity": {"canonical_name": "Buka Restaurant & Bar"}
    }
  }]
}
```

| GET /api/knowledge/search | Meaning |
| --- | --- |
| q | Required text, 2–500 characters. Whitespace-only queries fail validation. |
| city, area | Separate case-insensitive locality and neighbourhood constraints. Osu goes in area. |
| entity_type | Exact category such as restaurant, museum, nature or heritage. |
| min_price_minor, max_price_minor, currency | Inclusive nonnegative integers and a three-letter currency. Supply GHS when filtering in pesewas. |
| starts_after, starts_before | Inclusive ISO 8601 event start bounds. Use UTC with Z. Dated searches exclude menus. |
| limit | 1–100 results, default 20. |

A price-constrained venue has at least one qualifying offering. Only display a particular price when the returned item or event supports it. Time and price constraints exclude unstructured claims. With location or category filters, claims must link to a matching place. Text search also accepts an unlinked approved web page when its exact source URL identifies a single active listing. Use result_type=claim without filters to retrieve approved pages independently. Other options are entity, menu_item (including variants), event and all.

Read each result’s `kind`, `id`, `record`, `retrieval_sources` and `retrieval_score`. Handle entity, claim, menu_item, menu_variant and event separately. For an entity use its own ID. For an item use `record.entity.id` with `GET /api/entities/{id}/graph`. A 200 response with an empty results array means no eligible match. A 422 means invalid input. A 200 with `semantic_available=false` means keyword and structured fallback in Compose. Inspect individual retrieval methods for evidence of a vector hit.

## Operate the full service

| Action | Routes |
| --- | --- |
| Check process and inventory | GET /health, GET /api/knowledge/coverage, GET /api/entities?limit=200&offset=0 |
| Create research and start it | POST /api/goals, POST /api/goals/{id}/start |
| Follow work | GET /api/goals/{id}/runs, GET /api/runs/{id}, GET /api/runs/{id}/findings |
| Record evidence | POST /api/observations, POST /api/observations/{id}/claims, GET /api/sources/{id}/freshness |
| Link evidence | GET /api/claims/{id}/entity-candidates, POST /api/entities/{id}/claims |
| Review | GET /api/claims?review_status=needs_review, PATCH /api/claims/{id}/review |
| Create catalogue data | POST /api/entities, POST /api/entities/{id}/menus, POST /api/menus/{id}/items, POST /api/menu-items/{id}/variants |
| Check duplicates | GET /api/entities/{id}/duplicate-candidates. Inspect each branch before using the merge route. |
| Inspect indexing | GET /api/knowledge/index-status, GET /api/knowledge/index-jobs?status=failed, POST /api/knowledge/index-jobs/{id}/retry |

For a research goal, send JSON such as `{"title":"Museum opening hours","scope":{"area":"Kumasi","topic":"Museum opening hours"},"target_schema":["source","finding"]}`. Use the returned goal ID to start a run. Inspect the source before sending a review body such as `{"status":"approved","note":"Checked against the venue website"}`. Approval of extracted text does not create structured prices. Record these separately with currency, observation date and source.

## Private app differences

The private web app uses the same search path within its authenticated origin. It reports `semantic_available=false` and labels precomputed topic hits `milvus_snapshot`. It supports the seeded menu, browse, profile review, source-linked submissions via POST /api/places, and GET /api/export. It contains no scheduled events. Use the UI for writes. It has no public client credential and does not expose the full research interface. There is no MCP adapter in this release.
