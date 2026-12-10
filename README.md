# Ghana Lifestyle Intelligence

An agent-driven research and retrieval system for Ghanaian lifestyle information.

The **Agent Researcher** builds and maintains the knowledge base. The **Lifestyle Agent** uses that knowledge to answer discovery requests and help people act on them.

## Initial experiment

- Goal-driven research workspace: suggest, create, select, run, pause and inspect research goals.
- Research coordinator with reusable discovery, investigation and extraction tools.
- Structured evidence-backed records in PostgreSQL + PostGIS.
- Semantic retrieval in Milvus, linked to canonical PostgreSQL IDs.
- Provider-neutral web research and browser extraction interfaces.
- Booking, ordering, menu, contact and media intelligence.
- Human review for uncertain or consequential changes.

## Architecture principles

1. Keep the first version small and runnable.
2. Research goals describe **what to learn**; the coordinator decides **how to investigate**.
3. Preserve source evidence and observation time for every extracted claim.
4. Never treat a discovered URL or an extracted claim as verified merely because an agent found it.
5. Keep PostgreSQL authoritative; Milvus is a derived semantic index.
6. Make acquisition providers replaceable. No paid provider is a core dependency.
7. Do not submit bookings, messages or orders without explicit user approval.

## Development

See [docs/architecture.md](docs/architecture.md) and [docs/researcher.md](docs/researcher.md).

The first milestone is a local vertical slice: create/select a research goal, enqueue a run, execute a mockable research workflow, persist evidence-backed findings, index searchable content and inspect run progress.

## Status

Early implementation. No production data or live booking integrations are included yet.
