# Architecture and retrieval

The engine owns its inventory, ranking and evaluation. A consumer such as Unstressed should pass a query and constraints through one search interface, translate the returned records into its own types and retain the provider choice behind an adapter. The app does not switch Unstressed traffic.

## How an English query becomes a result

When a person asks for “a place to listen to a live band”, the API embeds the query on the CPU with FastEmbed and multilingual MiniLM. Milvus compares that 384-dimensional vector with stored vectors using cosine similarity. A venue described as featuring bands and live music can match even without the exact sentence.

1. PostgreSQL supplies eligible active places, approved evidence, menu items, variants and events. Dates, currency, prices and locations are applied as database constraints. SQL also finds literal matches and aliases.
2. Milvus returns up to five times the requested limit in ranked IDs. The adapter filters scores below the configured floor of 0.35. This value is provisional.
3. The API reloads those IDs through the same eligible SQL queries. A rejected claim or archived venue cannot be revived by a stale vector. A missing vector can still cause a missed result. Filtering after the candidate limit can reduce recall under narrow constraints.
4. Each independent ranking contributes 1 / (60 + rank) per record. The service orders the sums and returns the top results with their retrieval methods. Scores express relative rank within one response. They are unsuitable as probabilities or booking confidence.

If Milvus or embedding fails, SQL continues and the response carries `semantic_available=false`. A successful call with no hits is distinct from an outage. Confirm that an expected hit actually includes `semantic` before reporting a successful semantic test.

## How inventory changes reach search

| Component | Responsibility | Failure boundary |
| --- | --- | --- |
| [FastAPI](../src/lifestyle_intelligence/api.py) | Accept goals, evidence, decisions and structured edits. Serve the workspace and search API. | HTTP health alone cannot prove worker or index health. |
| [PostgreSQL](../src/lifestyle_intelligence/models.py) | Own place identity, source observations, claims, review state, prices, events and work queues. | Database loss requires a backup. Vectors cannot restore the facts. |
| [Research worker](../src/lifestyle_intelligence/researcher/worker.py) | Alternate between durable index work and goal execution. Inspect discovered public pages and persist candidate evidence. | Discovery can be blocked. A research run committed as running may need operator intervention after a crash. |
| [Media importer](../src/lifestyle_intelligence/ingest_media.py) | Retain permitted PNG, JPEG and PDF bytes by SHA-256. Extract text or use OCR and create a pending transcript. | English OCR can misread names, prices and columns. Raw audio, video and image embeddings are unsupported. |
| [Vector adapter](../src/lifestyle_intelligence/semantic.py) | Store claim IDs and entity-prefixed IDs in a dedicated collection. Derive entity text from descriptions, aliases, approved links and structured records. | Milvus Standalone uses etcd and MinIO. A model change requires a new collection and backfill. |

Review and structured changes enqueue index work in the same transaction. A worker locks a job, rereads the current state and upserts or removes the vector. An interrupted transaction releases the lock. After five unsuccessful attempts the job requires a retry. The audit compares exact ID membership, so a stale vector under a correct ID still requires reindexing.

The [published inventory](../src/lifestyle_intelligence/ghana.py) is an explicit exception to approval-before-display. Dated profiles appear as active places with pending review. Only approved claims enter the separate claim index. A rejected imported profile archives the place. The repeatable import preserves existing records and flags normalized-name collisions.

## Private web distribution

The private host runs JavaScript with D1. The [exporter](../edge/export.py) builds a clean seed database, drains the real indexing worker into Milvus Lite and checks every expected ID. It embeds a bounded vocabulary, then saves the top five above-threshold matches per term. The deployed worker combines term and adjacent-pair matches with text and menu retrieval, removes withdrawn places and enforces structured filters. Its [ranking code](../edge/server.mjs) is independent of the live service’s reciprocal-rank fusion.

The app stores private submissions and last decisions in D1. There is no automated replication between D1 and PostgreSQL. It has no online model, gRPC server, automatic crawler or OCR worker. Its search response always reports live semantic availability as false. Do not use its scores to evaluate the standalone engine.

## Evaluating a provider change

These are proposed release criteria. No paired Qloo study or production trial has been completed.

1. Freeze at least 300 answerable Ghana queries, with at least 50 per agreed segment. Include Accra and non-Accra dining, heritage, outdoor experiences, price constraints and local vocabulary. Keep 50 additional unanswerable queries for abstention. Separate tuning queries from evaluation.
2. Send the same constraints to both providers. Collapse branches only when they are the same physical location. Pool both top tens and independently known positives. Have two reviewers grade relevance from 0 to 3 without provider labels and resolve disagreements. Run the [paired scorer](../validation/README.md#score-frozen-paired-search-outputs).
3. Require a lower paired 95% confidence bound of at least −0.02 for mean nDCG@10 difference, no segment point estimate below −0.05, pooled Recall@10 ≥ 0.80, Precision@5 ≥ 0.70 and answerable zero-result rate ≤ 5%. Report MRR@10. Require at least 90% correct abstentions and zero hard-filter violations.
4. Verify source links for at least 95% of returned places, evidence no older than 30 days for all displayed prices and zero invented booking confirmations. Verify permission to use each source. Measure these independently of the ranking scorer.
5. Before any cutover, implement the consumer adapter, version its contract, and shadow the live service for 14 days with at least 1,000 permitted queries. Require p95 ≤ 750 ms, errors below 1%, successful semantic retrieval availability ≥ 99% and no unresolved index drift. Rehearse fallback to Qloo in under five minutes. Enable a 5% canary only after approval and roll back on a breached gate.

Highest-priority work is to connect private edits to a reviewed publishing pipeline, expand independently verified sources, add scheduled refresh and research lease recovery, and collect the benchmark. Versioned migrations, authenticated roles and a tested disaster recovery plan are required before sharing the full write surface.
