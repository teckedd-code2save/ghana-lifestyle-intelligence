# Architecture

## Product boundary

- **Agent Researcher** builds and maintains the knowledge base through reusable research goals.
- **Lifestyle Agent** consumes that maintained knowledge for discovery and planning.
- **Curation workspace** lets people verify, correct and flag information.

The Agent Researcher is a standalone knowledge service. Consumers integrate through REST and a planned MCP adapter, not direct database or vector-store access.

## Runtime architecture

Start as a modular application, not a fleet of microservices.

- PostgreSQL is canonical for research goals/runs, source observations, extracted claims, entities, branches, catalogues, booking capabilities, event schedules, verification, freshness and audit history.
- PostGIS and pg_trgm are proposed for geographic matching and duplicate candidates.
- Operator-imported PDFs and images live in a content-addressed directory. PostgreSQL stores metadata and reviewable transcripts. Managed object storage is pending.
- Milvus is a candidate derived semantic index. Benchmark it against pgvector using the expected search workload before making it mandatory. Vector rows carry canonical IDs. Revision tracking is pending.
- A PostgreSQL-backed worker queue handles long-running research and refresh jobs. Workers claim jobs with row locking, retries and idempotency.
- A planned scheduler will enqueue work due under field-level freshness policies. It does not crawl all sources on every scheduler tick.

## Research lifecycle

Goal -> plan -> discover -> inspect -> extract -> resolve identity -> evaluate -> persist source observations and claims -> human review -> update canonical records -> publish derived indexes.

Research goals are reusable definitions with scope, expected fields, status, completion, refresh policy and run history. Selecting a goal starts a run; recurring refreshes reuse the same goal.

General web discovery and browser investigation are tool integrations. Search vendors and agent frameworks are replaceable adapters, not core dependencies. The system should focus its structured extraction on useful Ghana lifestyle information, especially menus/prices, contacts, media, and actionable booking channels, forms and required fields.

Source observations, AI-extracted claims and approved canonical facts are separate. A discovered page is evidence, not verification. Preserve competing claims and observed timestamps rather than silently overwriting values.

## Distribution

- REST is the stable application integration surface.
- MCP exposes focused tools over the same domain services.
- The Lifestyle Agent is the first consumer; it does not read internal tables.
- The human workspace handles goal management and curation.
- Broader exports/public distribution require source licensing, media rights, privacy and abuse review.

See [knowledge model](knowledge-model.md), [deployment and distribution](deployment-and-distribution.md) and [consumer integration](consumer-integration.md).

## Change propagation

Claim review and entity mutations enqueue semantic index jobs in the same PostgreSQL transaction. Idempotent workers update Milvus. PostgreSQL records remain authoritative and search hydrates IDs from the current approved/active records. The reconcile CLI compares IDs and queues missing or extra records for repair. Per-revision drift detection remains future work.

## Deployment constraints

Use the same versioned application image across local, test and production environments. Configuration and secrets are environment-specific. Keep databases and source/media stores private and persistent. Production readiness requires migrations, backup/restore, access controls, observability and worker/scheduler health.

No production cloud, host, domain or paid acquisition provider is selected here.

## Deliberate non-goals

No Kafka, Kubernetes, Redis, microservice fleet, paid search dependency, autonomous booking submission or swarm of independent LLM agents.
