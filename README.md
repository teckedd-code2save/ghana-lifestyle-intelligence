# Ghana Lifestyle Intelligence

A Ghana-focused knowledge service for food, venues, menus, prices, booking methods, events, getaways and experiences.

## Product boundary

- **Agent Researcher** builds and maintains the knowledge base through reusable research goals.
- **Lifestyle Agent** consumes that knowledge for discovery and planning.
- **Curation workspace** lets people verify, correct and flag information.

The Lifestyle Agent consumes supported interfaces. It does not couple directly to researcher tables, search vendors or vector-store internals.

## Current implementation status

The live-research branch contains the goal workspace, FastAPI service, PostgreSQL persistence, a separate PostgreSQL-backed worker, a free DuckDuckGo HTML discovery adapter, public-page inspection, source observations and reviewable claims. Search results are candidate evidence, not verified facts. Websites may block automated access, and every claim remains subject to human review.

The current vertical slice now performs live public-web discovery, inspects accessible result pages, extracts candidate contact/price/booking signals, queues work for a separate PostgreSQL worker, and exposes claim review plus keyword search over approved claims. It is not yet the full product: canonical venue/branch records, reliable menu catalogues, robust booking workflows, worker lease recovery and scheduling, MCP, and production deployment remain outstanding.

## Local development

Requirements: Docker Engine and Docker Compose.

```bash
docker compose up --build -d
```

- Workspace: http://localhost:8000
- Research worker: separate `researcher` container polls the PostgreSQL queue
- API documentation: http://localhost:8000/docs
- Health: http://localhost:8000/health

PostgreSQL data persists in the `postgres_data` volume. The default password is for local development only. Set `POSTGRES_PASSWORD` through a local environment file or deployment secret manager before using a shared environment.

Stop services without deleting data:

```bash
docker compose down
```

Delete local database data only when deliberately resetting the environment:

```bash
docker compose down -v
```

## Architecture

See:
- [System architecture](docs/architecture.md)
- [Agent Researcher](docs/researcher.md)
- [Deployment and distribution](docs/deployment-and-distribution.md)
- [Consumer integration contract](docs/consumer-integration.md)

PostgreSQL remains the canonical store. PostGIS and pg_trgm support geographic and duplicate matching. The vector index remains replaceable and derived; Milvus must be evaluated against pgvector with the actual workload before becoming mandatory. Source documents and media are stored separately from vector records.

## Deployment and distribution

The application is packaged as a container and the Compose topology supports local integration. Production deployment is a separate release gate requiring migrations, persistent source/media storage, secrets, backups, access controls, monitoring, and worker/scheduler health.

The service is distributed to consuming applications through versioned REST and MCP interfaces. The Lifestyle Agent is the first intended consumer. Public data exports or open access are not assumed; source terms, media rights, privacy and abuse controls govern any broader distribution.

No production host, cloud, domain or paid acquisition provider is selected by this repository. Deploy only to an explicitly approved environment.

## Design constraints

- Keep the first release modular. No Kafka, Kubernetes, Redis or microservice fleet.
- Research goals describe what to learn; the orchestrator chooses how to investigate.
- General web discovery is delegated to replaceable agent/tool integrations.
- Preserve source observations, extracted claims and approved canonical facts as distinct records.
- Preserve actionable booking paths, channels, form requirements and inspection state, not merely URLs.
- Do not infer current prices or availability from old listings.
- PostgreSQL is authoritative; vector search is a derived projection.
- No paid acquisition provider is a core dependency.
- Never submit a booking, order or message without explicit user approval.
