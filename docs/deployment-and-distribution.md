# Deployment and distribution

## Product boundary

Ghana Lifestyle Intelligence is a standalone knowledge service.

- The Agent Researcher builds and maintains the knowledge base from reusable research goals.
- The Lifestyle Agent consumes the resulting knowledge to answer discovery and planning requests.
- The curation workspace is the human control surface for reviewing, correcting and flagging information.

The Lifestyle Agent must not need to know which search, browser, extraction or embedding provider produced a record.

## Runtime shape

Keep the first release a modular application, not a fleet of microservices.

- Research API and curation workspace: one application process.
- PostgreSQL: canonical records, research goals/runs, source observations, claims, review decisions, freshness state and audit history. Use PostGIS and pg_trgm for geographic and duplicate matching.
- Source/media storage: original pages, documents and images live in object storage or an equivalent durable file store. PostgreSQL stores metadata and references.
- Vector index: a replaceable derived index. Evaluate Milvus against PostgreSQL/pgvector using the actual search workload before making vector infrastructure mandatory. Vector rows carry canonical IDs and revisions; PostgreSQL remains authoritative.
- Research execution: durable PostgreSQL-backed jobs. The web process accepts work and reports status; workers claim jobs with row locking and retry safely. Do not hold HTTP requests open while agents browse or extract.
- Scheduler: enqueues due refresh work according to per-field freshness policies. It does not crawl every source on every scheduler tick.

Do not introduce Kafka, Kubernetes, Redis or a separate service per workflow at this stage.

## Deployment contract

The service must be deployable independently of a specific cloud, search vendor or agent framework.

- Package the application as a versioned container image.
- Keep configuration in environment variables and secrets in the deployment platform's secret store.
- Keep PostgreSQL, object storage and vector infrastructure private to the application network.
- Persist database and source/media data independently of container lifetimes.
- Expose a health endpoint and version/build information for runtime checks.
- Provide database migrations, backup/restore instructions, structured logs and worker/scheduler health before calling a deployment production-ready.
- Run the same application image locally, in a test environment and in production; change configuration, not source code.
- CI validates tests, image build and Compose configuration. Releases are versioned and traceable to a source commit.

The current Compose file is a development/test topology. It is not a production deployment recipe until secrets, migrations, backups, storage, access controls and operational checks are in place.

## Distribution and consumers

Distribution means other applications and agents can consume the maintained knowledge without coupling to internal tables.

1. **REST API** is the stable application integration surface. It exposes search, entity details, menus/catalogues, booking capabilities, events, source freshness and review-safe metadata.
2. **MCP server** exposes a focused set of tools over the same application services. It is an adapter over the REST/domain layer, not a second implementation of business logic.
3. **Human workspace** supports research-goal management and curation. Public contributions and reports enter a review queue; they do not write approved facts directly.
4. **Future exports** may provide documented snapshots or feeds where licensing permits. Do not distribute scraped source material or media without rights to do so.

The Lifestyle Agent consumes the API/MCP contract. It must not connect directly to the researcher's database or Milvus collection.

## Security and trust boundaries

- Separate public read access, authenticated contribution, reviewer and administrator permissions.
- Rate-limit public endpoints and validate all submitted URLs and uploaded files.
- Never expose credentials, internal source fetch logs or private media URLs through public responses.
- Keep source observations, extracted claims and approved facts distinct.
- A source being discovered is not verification. Booking discovery is not booking submission or confirmation.
- Respect source terms, robots policies, licensing and personal-data obligations.
- Do not perform booking, ordering or messaging actions without explicit user approval.

## Rollout gates

### Local integration
Run the researcher, database and worker locally; exercise a goal from creation through evidence capture, review and retrieval.

### Shared test environment
Deploy a tagged image with persistent storage, migrations, backup/restore verification, access controls and observability. Connect a test Lifestyle Agent through REST and MCP.

### Public distribution
Publish stable API/MCP documentation, versioning and compatibility rules. Add quotas, abuse controls, privacy disclosures and a source/media rights review before opening public access.

## Not decided by this document

No production cloud, domain, hosting provider, paid acquisition vendor, public dataset licence or production vector engine is selected here. Those choices must follow the cost, workload, rights and deployment constraints rather than being silently assumed.
