# Ghana Lifestyle Intelligence

Find Ghanaian venues, food and experiences. Check what a listing is based on, record new evidence and see where the inventory is thin.

[Open the live research workspace](https://ghana.128-140-12-62.sslip.io/) · [User guide](docs/workspace.md) · [API examples](docs/consumer-integration.md) · [Operations](docs/deployment-and-distribution.md) · [Tests](validation/README.md)

The live service runs the full API, research worker, PostgreSQL and Milvus on the GroundControl primary server. Sign in as edward with WORKSPACE_PASSWORD from its encrypted Environment panel. Use /health for an unauthenticated health check.

## Try it

1. Open **Explore** and choose Accra. Search for **a place to listen to a live band**. Open Zen Garden and follow the source link to check the programme.
2. Reset, search for **jollof**, then open **More filters**. Enter **Osu** and **160** as the maximum listed price. Toolo Beefy Jollof is listed at GH₵150. The menu excludes taxes and levies.
3. In **Coverage**, check cities, categories and review counts before treating empty results as evidence about a town.

The December 12, 2026 import has 24 places, 12 named cities and towns, 18 source URLs and eight weekly specials from one restaurant. All 24 profiles enter review. A listing does not guarantee opening hours, availability or a reservation.

## Choose a runtime

| Runtime | Retrieval | Data and writes |
| --- | --- | --- |
| [Snapshot app](https://ghana-intelligence.createdliving1000.chatgpt.site) | Keyword, menu filters and saved Milvus topic rankings | The owner adds places and reviews profiles. D1 stores submissions and decisions. |
| [Full service](docs/deployment-and-distribution.md#start-the-full-service) | Per-query multilingual embeddings, Milvus Standalone, SQL filters and rank fusion | PostgreSQL, worker, research goals, evidence review and media intake |
| [Single-container search](docs/deployment-and-distribution.md#run-a-read-only-search-container) | Per-query multilingual embeddings and Milvus Lite | Read-only. Rebuilds PostgreSQL and vectors from the bundled inventory at boot. |

These runtimes share the published Ghana inventory. Transfer owner decisions to PostgreSQL with the [manual importer](docs/workspace.md#transfer-owner-decisions-to-postgresql). Unstressed continues to use Qloo. See [how to compare providers](docs/architecture.md#evaluating-a-provider-change).

## Start the full service

Install Docker with Compose v2. From the repository root run the following commands.

```sh
docker compose --profile vector up --build -d --wait
docker compose exec -T app python -m lifestyle_intelligence.ghana
```

Open [Explore](http://127.0.0.1:8000) or [the interactive API](http://127.0.0.1:8000/docs). Wait for the first model download and for the queue to drain in Coverage, then run the checks.

```sh
docker compose exec -T researcher python -m lifestyle_intelligence.reconcile
python3 validation/check_inventory.py http://127.0.0.1:8000
```

The inventory check expects a fresh import. After curation, use the ID audit and your own expected records. Stop the stack with `docker compose --profile vector down`. This keeps the volumes. Keep the full API on loopback or behind authenticated private access because its write routes trust the caller.

## Engineering guides

- [Architecture and retrieval](docs/architecture.md) explains indexing, stale hits, data boundaries and evaluation.
- [Research and evidence](docs/researcher.md) covers goal execution and review.
- [Knowledge model](docs/knowledge-model.md) covers identity, branches, menus, contacts, bookings and events.
- [Validation](validation/README.md) covers isolated browser tests, real vector tests, OCR, repair and paired judgments.
