# Canonical knowledge model

PostgreSQL is the system of record. Vector records are disposable projections and never contain the authoritative answer.

## Core records

- **KnowledgeEntity** identifies a real-world object such as a venue, branch, attraction, dish, organizer or event host. A branch is a distinct entity with a parent_id; it is not collapsed into the parent venue.
- **KnowledgeRelationship** stores typed edges between entities, such as has_branch, serves, located_in, organized_by or hosts.
- **EntityAlias** preserves alternate names and old names after a merge.
- **SourceObservation** records where and when information was observed.
- **ExtractedClaim** stores a source-backed assertion and its review state. A claim is not automatically a canonical fact.
- **EntityClaimLink** associates evidence with the entity it describes. Only approved linked claims contribute to an entity's embedding.
- **Menu** and **MenuItem** represent a venue's catalogue. price_minor is an integer in the smallest currency unit (for GHS, pesewas); currency is explicit. A null price means no listed price was captured.
- **MenuItemVariant** captures sizes, portions and options with their own price and availability.
- **ContactPoint** stores a phone, email, website or social channel with source and verification state.
- **BookingCapability** stores the booking channel and its current capability state. discovered is not inspected; submitted is not confirmed.
- **LifestyleEvent** stores an event schedule, price and venue relationship.
- **KnowledgeIndexJob** is the durable PostgreSQL queue for updating the derived semantic index.

## Evidence and freshness

Records that can change carry an observation timestamp and, where applicable, a source observation reference. Preserve the original source observation when facts change. Do not overwrite a previous menu price and claim that it was current. The GET /api/sources/{observation_id}/freshness endpoint summarizes facts captured from one observation.

Menu, contact, booking and event states currently default to unverified or unknown. Consumers must display those states rather than treating them as confirmed current availability.

## Identity and duplicate handling

Entity creation normalizes names and rejects an obvious same-type, same-parent duplicate with HTTP 409. GET /api/entities/{id}/duplicate-candidates returns fuzzy name candidates and location hints. It does not merge automatically.

An explicit POST /api/entities/{source_id}/merge-into/{target_id}:
1. verifies that both entities are active and have the same entity type;
2. preserves the retired canonical name and prior aliases on the target;
3. reassigns child branches, menus, contacts, booking capabilities, events, claim links and relationships;
4. deduplicates links and relationship edges;
5. retains the source entity as merged with merged_into_id and merged_at;
6. queues removal of the old vector and refresh of the target vector.

This is an auditable merge, not a destructive delete. Review candidates before invoking it.

## Semantic indexing

FastEmbed generates 384-dimensional multilingual sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 embeddings on CPU. Milvus stores claim IDs and entity:<id> IDs. Claim vectors are indexed only while their claims are approved. Entity vectors combine canonical name, type, description, location, attributes, aliases, menu items and variants, contacts, booking capabilities, events, relationships and approved linked claims. Changes to structured graph records enqueue entity reindexing.

Index updates are queued transactionally with review/entity changes. The worker claims one job with FOR UPDATE SKIP LOCKED. It retries up to five times, then records a failed job for explicit retry. If the worker crashes during processing, the open transaction rolls back and the job remains queued.

- /api/knowledge/semantic-search: approved claim search.
- /api/knowledge/semantic-entities: active canonical entity search.
- /api/knowledge/hybrid-search: reciprocal-rank fusion of keyword and semantic claim results.
- /api/knowledge/places: structured place search with location and listed menu price filters.
- /api/knowledge/events: scheduled event search.
- /api/knowledge/index-status: queue health.
- /api/knowledge/index-jobs/{job_id}/retry: retry a failed index job.

Run python -m lifestyle_intelligence.semantic_reindex to enqueue a full idempotent backfill of approved claims and active entities.

## Current boundaries

- Research extraction still produces evidence and reviewable claims. The workspace suggests possible entity matches and lets a curator explicitly link evidence; it does not automatically create canonical entities or promote extracted menu/contact/booking candidates into trusted structured records. Structured records can be corrected through PATCH endpoints, and each correction refreshes the entity vector.
- The API is not yet authenticated or tenant-scoped. Do not expose it publicly or use it for production writes before access control is added.
- No object-storage media pipeline, image OCR, menu-PDF ingestion or field-level scheduler is implemented yet.
- Semantic relevance has not yet been benchmarked against a Ghana-specific judged query set. Milvus is replaceable; pgvector should be benchmarked before choosing a permanent backend.
- The initial database bootstrap uses SQLAlchemy create_all plus small additive upgrades. A versioned Alembic migration history is still required before production deployments.
