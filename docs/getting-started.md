# Setup and use

This guide starts the **full local service**: the web workspace and API, PostgreSQL, the research/indexing worker and Milvus. It also explains how to use the existing hosted workspace. Commands are run from the repository root in a terminal. The local stack is for a trusted machine; do not expose it to the internet without the protections in the [deployment guide](deployment-and-distribution.md).

## 1. Prerequisites

- Git, Docker Engine or Docker Desktop, and Docker Compose v2. Start Docker before running the commands below.
- Internet access to download container images and the embedding model, and for live research. The first start may take several minutes and requires sufficient disk space for images, model files and persistent data.
- An available local port 8000 and ports 19530 and 9091. Compose binds these ports to `127.0.0.1`.

Check your installation:

```sh
git --version
docker --version
docker compose version
docker info
```

If `docker info` fails, start Docker or resolve your Docker permissions first. No paid API key is required for the default research or embedding configuration. Research sources can still block requests, and model downloads can fail if the network is restricted.

## 2. Clone and start

```sh
git clone https://github.com/teckedd-code2save/ghana-lifestyle-intelligence.git
cd ghana-lifestyle-intelligence
docker compose --profile vector up --build -d --wait
```

`--wait` waits for configured service health checks; it does **not** wait for the model download, research or indexing jobs to finish. To use a different web port, for example 8001, set `APP_PORT=8001` in your shell before starting and use that port in the URLs below.

## 3. Load the starter inventory

```sh
docker compose exec -T app python -m lifestyle_intelligence.ghana
```

Open <http://127.0.0.1:8000>. The initial import contains 24 place profiles and eight named menu specials for one restaurant. These are starter records, not comprehensive Ghana coverage or proof of current availability. Re-running the importer preserves existing review decisions; it is not a substitute for a database backup.

## 4. Check the index and search

The worker downloads an embedding model on first use and then processes queued jobs. Check health and queue progress:

```sh
curl -fsS http://127.0.0.1:8000/health
curl -fsS http://127.0.0.1:8000/api/knowledge/coverage
curl -fsS http://127.0.0.1:8000/api/knowledge/index-status
```

Wait until queued and running indexing jobs drain; investigate failed jobs rather than assuming all data was indexed. For a **fresh, unmodified seed only**, run:

```sh
python3 validation/check_inventory.py http://127.0.0.1:8000
```

This checks initial record counts and exercises semantic and structured search. It is not suitable after adding or reviewing data. For an ID-level check of the current inventory, run:

```sh
docker compose exec -T researcher python -m lifestyle_intelligence.reconcile
```

The audit reports expected, actual, missing and extra IDs and returns a nonzero exit status if there are differences. While work is queued, differences can be temporary. For a configured dedicated collection, adding `--repair` queues corrective jobs; wait for the worker and audit again. It does not itself perform the writes.

Try the single consumer search endpoint:

```sh
curl -fsS -G http://127.0.0.1:8000/api/knowledge/search \
  --data-urlencode 'q=jollof' --data-urlencode 'area=Osu' \
  --data-urlencode 'currency=GHS' --data-urlencode 'max_price_minor=16000'
```

Amounts are in minor units: 16,000 pesewas is GH₵160. `semantic_available` indicates whether vector retrieval was available; individual results list their retrieval sources. The API can still return keyword/structured matches when Milvus is unavailable. A result is not a promise that a price or offering is current. Interactive endpoint documentation is at <http://127.0.0.1:8000/docs>.

## 5. Research, review and add knowledge

1. Open **Research**, enter a goal and location, select the desired research areas and start the run. Expand **Recent research** to inspect progress and warnings. Searches fan out across discovery and available source pages, but are bounded and can miss or fail pages.
2. Open **Review**, expand a source group and follow the original link. Compare the actual place, branch, location and extracted evidence. The missing-field hints describe what the extraction detected on that page; they are not proof that a business lacks a field.
3. Approve only supported evidence, reject irrelevant evidence, or select items and choose **Needs refinement** with a note. Refinement currently records the request for human follow-up; it does not automatically research or correct it. The select-all control applies to the currently loaded review items, not the entire database. Rejecting an imported profile also archives its associated place.
4. For an inspected page, **Add as place** lets you create a place or attach it to an existing one. Verify the name, category and location against the source. This queues indexing and records discovered booking links, which are not confirmed bookings. Exact normalized-name duplicates are flagged, but different spellings and branches still need care.
5. Open **Explore** to search and **Coverage** to inspect named recorded information and gaps. Approving a text extract does not automatically create structured dishes or prices. The promotion API accepts reviewed menu items; the current interface does not yet offer a complete structured menu editor. Candidate extraction is heuristic and needs source verification.

See [workspace details](workspace.md) and [research limitations](researcher.md). The project still needs stronger deduplication, structured extraction and a more complete review/refinement workflow; the results are not a verified or complete catalogue.

### Add a reviewed dish through the API

Until the menu editor is available, use an inspected evidence record and verify the dish and price on its original source first. Find the evidence ID in `GET /api/claims?review_status=needs_review` and an existing place ID in `GET /api/entities`. Replace the placeholders below; omit `entity_id` only when creating a new place after checking for duplicates. This example uses fictional placeholders, not a claim about an actual menu.

```sh
curl -fsS -X POST 'http://127.0.0.1:8000/api/claims/REPLACE_CLAIM_ID/promote' \
  -H 'Content-Type: application/json' \
  -d '{"entity_id":"REPLACE_ENTITY_ID","name":"Place name","entity_type":"restaurant","city":"Accra","area":"Osu","items":[{"name":"Reviewed dish name","price_minor":12500,"currency":"GHS"}]}'
```

The request approves the evidence, links it to the place, records the item against that source observation, and queues indexing. It requires a successfully inspected source page. If the source has no verified price, omit `price_minor`. The response returns the entity and claim IDs; check the queue and then search for the dish. A menu created this way is labelled unverified and its availability unknown. This API does not by itself check that the supplied name or price is correct.

## 6. Stop, restart and update

```sh
docker compose --profile vector down
docker compose --profile vector up -d --wait
```

Stopping this way keeps named volumes. **Do not use `down -v`** unless you intend to delete local database, Milvus and other volume data. Back up persistent volumes before upgrading or moving a deployment. To update an existing checkout, inspect local changes, pull the intended revision, then rebuild with `docker compose --profile vector up --build -d --wait`; check the queue and audit afterward. See [deployment and recovery](deployment-and-distribution.md).

## Hosted workspace

Open [the hosted workspace](https://ghana.128-140-12-62.sslip.io/). Sign in as `edward` using the owner-managed `WORKSPACE_PASSWORD` in the GroundControl deployment's Environment panel. Do not post the password in an issue or commit it to Git. The hosted database is separate from a local installation. Its public `/health` endpoint checks service health; the workspace and data routes require sign-in. Hosting and recovery instructions are in the [deployment guide](deployment-and-distribution.md).

## Troubleshooting

| Symptom | Check or next action |
| --- | --- |
| Docker command or daemon unavailable | Install/start Docker and run `docker info`. |
| Port already allocated | Stop the conflicting process or set `APP_PORT` for the web port; Milvus ports are also bound locally. |
| App starts but semantic search is unavailable | Run `docker compose --profile vector ps` and `docker compose logs --tail=100 milvus researcher`; check connectivity and model download, then inspect index status. |
| Missing vectors or failed jobs | Inspect `/api/knowledge/index-status` and worker logs. Wait for queued work, retry failed jobs as described in [researcher operations](researcher.md), then run the ID audit. |
| Research has few or no findings | Expand the run for warnings; pages may block automated requests or discovery may be throttled. Try a more specific goal or provide source URLs through the API. |
| Empty search or coverage | Check filters and whether records have been added and reviewed. Empty results mean the current inventory has no matching eligible records, not that no such place exists. |
| Hosted login fails | Verify the username and deployment environment password; local credentials and local data do not transfer automatically. |
