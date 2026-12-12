# Ghana Lifestyle Intelligence

A Ghana-focused knowledge service for food, venues, menus, prices, booking methods, events, getaways and experiences.

## Product boundary

- **Agent Researcher** builds and maintains the knowledge base through reusable research goals.
- **Lifestyle Agent** consumes that knowledge for discovery and planning.
- **Curation workspace** lets people verify, correct and flag information.

The Lifestyle Agent consumes supported interfaces. It does not couple directly to researcher tables, search vendors or vector-store internals.

## Current implementation status

The live-research branch contains the goal workspace, FastAPI service, PostgreSQL persistence, a separate PostgreSQL-backed worker, a free DuckDuckGo HTML discovery adapter, public-page inspection, source observations and reviewable claims. Search results are candidate evidence, not verified facts. Websites may block automated access, and every claim remains subject to human review.

The current vertical slice performs live public-web discovery, persists source-backed claims, and supports human review. Approved claims are queued for local CPU embedding and Milvus indexing; semantic search retrieves vector matches and hydrates the authoritative approved records from PostgreSQL. The semantic layer now indexes approved claims and active canonical entities. PostgreSQL models venues and branches, relationships, menus and priced items, contacts, booking capabilities, events, source evidence, duplicate candidates and audited merges. Consumers use one unified search endpoint that combines keyword, semantic, canonical-entity, menu-item and event retrieval. A coverage endpoint reports the current knowledge inventory, information completeness, geographic distribution, review pipeline and indexing queue health. Automated conversion of raw research into curated records, automated media discovery, scheduled refresh, MCP, authentication and production operations remain outstanding.

## Local development

Requirements: Docker Engine and Docker Compose.

```bash
docker compose --profile vector up --build -d --wait
docker compose exec -T app python -m lifestyle_intelligence.ghana
```

Open [the workspace](http://localhost:8000) and choose **Explore**. Search for “a place to listen to a live band” in Accra or enter “jollof” with Osu and a maximum listed price of GH₵160. The first model download takes time. Use **Coverage** to check the index queue.

The second command imports a dated, repeatable Ghana inventory. It adds 24 source-listed places from 18 URLs and eight published weekly specials. The places are searchable in the local workspace. Profile claims await a person’s decision in **Review**. Prices exclude taxes and levies and have no guarantee of availability. Rejecting an imported profile archives its listing. Re-importing preserves prior decisions. Use **Research** to collect new source candidates. Keep the workspace local because its administrative actions have no authentication.

[Mobile view](docs/workspace-mobile.png) · [Desktop view](docs/workspace-desktop.png)

- Workspace: http://localhost:8000
- Research worker: separate `researcher` container processes research and semantic-index jobs
- Milvus: enabled by the `vector` profile; the first semantic indexing job downloads the configured FastEmbed model if it is not cached
- API documentation: http://localhost:8000/docs
- Health: http://localhost:8000/health

PostgreSQL data persists in the `postgres_data` volume. Milvus data persists in its own volume. Use `docker compose up --build -d` without `--profile vector` when you only need research and keyword search. The default password is for local development only. Set `POSTGRES_PASSWORD` through a local environment file or deployment secret manager before using a shared environment.

Stop services without deleting data:

```bash
docker compose down
```

Delete local database data only when deliberately resetting the environment:

```bash
docker compose down -v
```

After starting the vector profile, backfill approved claims and active entities:

```bash
docker compose exec researcher python -m lifestyle_intelligence.semantic_reindex
```

The researcher worker consumes queued index jobs. Consumers search through one interface: `GET /api/knowledge/search?q=...`. It combines keyword matching, multilingual Milvus retrieval, canonical entities, menu items and events, with optional `city`, `area` and `entity_type` filters. Inspect the live knowledge inventory and coverage at `GET /api/knowledge/coverage`. Indexing operations remain administrative: `GET /api/knowledge/index-status`.

## Architecture

See:
- [System architecture](docs/architecture.md)
- [Canonical knowledge model](docs/knowledge-model.md)
- [Agent Researcher](docs/researcher.md)
- [Deployment and distribution](docs/deployment-and-distribution.md)
- [Consumer integration contract](docs/consumer-integration.md)

PostgreSQL remains the canonical store. Milvus is a derived index using 384-dimensional `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` embeddings generated locally by FastEmbed. Claim approval and entity changes enqueue durable index jobs. The unified search returns current approved claims and active canonical entities hydrated from PostgreSQL, plus structured menu-item and event matches. Keyword, semantic and structured rankings are combined with reciprocal-rank fusion. Milvus remains replaceable and must be evaluated against pgvector with a Ghana-focused relevance set before becoming mandatory. Source documents and media are stored separately from vector records.

## Deployment and distribution

The application is packaged as a container and the Compose topology supports local integration. Production deployment is a separate release gate requiring migrations, persistent source/media storage, secrets, backups, access controls, monitoring, and worker/scheduler health.

The REST API is unversioned. A versioned adapter and MCP are planned. The Lifestyle Agent is the first intended consumer. Public data exports or open access are not assumed; source terms, media rights, privacy and abuse controls govern any broader distribution.

No production host, cloud, domain or paid acquisition provider is selected by this repository. Deploy only to an explicitly approved environment.

## Design constraints

- Keep the first release modular. No Kafka, Kubernetes, Redis or microservice fleet.
- Research goals describe what to learn; the orchestrator chooses how to investigate.
- General web discovery is delegated to replaceable agent/tool integrations.
- Preserve source observations, extracted claims and approved canonical facts as distinct records.
- Preserve actionable booking paths, channels, form requirements and inspection state, not merely URLs.
- Do not infer current prices or availability from old listings.
- PostgreSQL is authoritative; vector search is a derived projection.
- Semantic retrieval indexes approved claims and active canonical entities; vector metadata never replaces canonical records or source evidence.
- Branches are separate entities. Duplicate merges preserve aliases and historical entity records.
- Menu prices are stored as integer minor units with explicit currency. Listed price and availability are not assumed current without fresh evidence.
- No paid acquisition provider is a core dependency.
- Never submit a booking, order or message without explicit user approval.

## Validation and index operations

See [repeatable local validation](validation/README.md) for the PostgreSQL and Milvus Lite acceptance test, local PDF and image intake, vector ID reconciliation and paired relevance scoring. The default cosine floor of 0.35 is provisional. Calibrate it on held-out Ghanaian queries before rollout.
