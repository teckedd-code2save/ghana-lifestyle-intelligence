# Ghana Lifestyle Intelligence

A Ghana-focused knowledge and research platform for food, venues, menus, prices, events, getaways and experiences.

The **Agent Researcher** builds and maintains the knowledge base. A future **Lifestyle Agent** will use that knowledge for discovery and planning.

## Current milestone

- Goal-driven research workspace.
- FastAPI service and PostgreSQL persistence.
- Deterministic demo researcher for exercising the workflow without paid APIs.
- Docker Compose deployment with persistent PostgreSQL storage.
- Optional Milvus profile for later semantic-index experiments.
- GitHub Actions tests.

**Important:** the current researcher emits clearly labelled workflow fixtures. It does not yet perform live web discovery or verify real businesses, menus or prices.

## Run locally

Requirements: Docker Engine and Docker Compose.

```bash
docker compose up --build -d
```

Open http://localhost:8000. API docs are at http://localhost:8000/docs and health at http://localhost:8000/health.

The default database password is for local development only. Set a strong `POSTGRES_PASSWORD` before exposing the service beyond localhost. PostgreSQL data persists in the `postgres_data` volume.

To stop without deleting data:

```bash
docker compose down
```

To deliberately delete local database data:

```bash
docker compose down -v
```

## Optional vector infrastructure

Milvus is not required for the current researcher test. It is intentionally excluded from the default startup because it adds substantial memory and storage overhead.

```bash
docker compose --profile vector up -d
```

PostgreSQL remains canonical. Milvus will be a derived index after embedding and indexing workflows are implemented.

## Deployment and distribution

The same Docker image and Compose definition are used for local testing and hosted deployment. The app listens on port 8000 and exposes `/health` for runtime checks. Keep PostgreSQL private to the Compose network and persist its volume. Do not publish database, etcd, MinIO or Milvus ports on a public host.

For a hosted demo:
1. Connect this GitHub repository to the deployment platform.
2. Point a dedicated hostname's DNS to the chosen host.
3. Set a strong database password through the platform's secret/environment manager.
4. Deploy the `app` service on port 8000 with `/health` as its health path.
5. Verify the public workspace, API docs, goal creation, research run and persisted history.

The initial release uses the demo researcher. Live discovery providers, real evidence extraction, user accounts, rate limits, backups, migrations and production security controls are not yet implemented. Do not treat this build as production-ready or publish it as a source of verified Ghana business information.

## Architecture principles

- PostgreSQL is the authoritative store.
- Vector search is replaceable and secondary.
- Research observations, extracted claims and approved facts remain distinct.
- Acquisition providers are adapters, not core dependencies.
- Human review governs uncertain or consequential changes.
- No paid API is required to run the current demo.
