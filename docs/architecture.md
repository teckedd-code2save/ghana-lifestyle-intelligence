# Architecture

## Product split

- Agent Researcher builds and maintains knowledge through explicit research goals.
- Lifestyle Agent consumes accumulated knowledge to answer discovery requests and help people act.

## First implementation

A modular monolith with FastAPI, SQLAlchemy persistence, a research coordinator and replaceable research-tool interfaces.

- PostgreSQL is canonical for goals, runs, findings and later entities, claims, source evidence, menus, booking capabilities and media metadata.
- Milvus is a derived semantic index. Vector records carry canonical IDs; search results are resolved against PostgreSQL before presentation.
- Source documents and downloaded media belong in object/file storage, not vector records.
- Acquisition providers are adapters, never core dependencies.

## Research lifecycle

Goal -> run -> discover -> investigate -> extract -> evaluate -> persist findings -> index -> review.

The demo tool emits a clearly labelled workflow fixture, not factual business claims. Real connectors must attach source evidence and observation timestamps. Findings begin in needs_review; discovery alone does not establish truth.

## Change propagation

When canonical entities are introduced, writes should create a transactional outbox event in the same PostgreSQL transaction. Idempotent consumers update Milvus and other derived indexes. Indexed records carry the canonical revision they represent. Reconciliation detects missed or stale projections.

## Deliberate non-goals

No Kafka, Kubernetes, paid search dependency, autonomous booking submission, or swarm of independent LLM agents.
