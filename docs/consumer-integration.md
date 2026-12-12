# Consumer integration contract

## Purpose

The Agent Researcher is the knowledge producer. Lifestyle Agent and other approved consumers are knowledge clients. Consumers integrate through supported interfaces, never by reading internal database tables.

## Implemented REST surface

The current branch provides the first evidence-to-review-to-consumer flow:

- `POST /api/observations`: register a source observation with URL, capture metadata, content hash, excerpt and observed time.
- `POST /api/observations/{id}/claims`: attach a structured extracted claim to that source observation.
- `GET /api/claims`: list extracted claims, optionally filtered by review status.
- `PATCH /api/claims/{id}/review`: approve, reject or return a claim to review.
- `GET /api/knowledge/claims`: return approved claims for a consuming application.
- `GET /api/knowledge/search?q=...`: keyword search across approved claim subjects and extracted values.
- `GET /api/knowledge/semantic-search?q=...`: semantic retrieval over approved claims indexed in Milvus; results are hydrated from PostgreSQL.
- `GET /api/knowledge/semantic-entities?q=...`: semantic retrieval over active canonical entities.
- `GET /api/knowledge/hybrid-search?q=...`: keyword and semantic claim retrieval combined with reciprocal-rank fusion.
- `GET /api/entities/{id}/graph`: retrieve an entity with its relationships, menus/items, contacts, booking capabilities and events.
- `GET /api/knowledge/index-status` and `GET /api/knowledge/index-jobs`: inspect queued and failed vector-index jobs; retry failed jobs through the index-jobs API.\n- `GET /api/claims/{id}/entity-candidates`: receive human-reviewed entity match suggestions for a source-backed claim.
- `GET /api/knowledge/places`: structured place search with location and listed-price filters.
- `GET /api/knowledge/events`: event search with date and location filters.
- `GET /api/sources/{id}/freshness`: inspect the observations and structured facts associated with one source.
- `GET /docs`: interactive OpenAPI contract.

Canonical entities now model venues, branches and other lifestyle records. Claims remain separate source-backed observations and can be linked to entities. Entity merge preserves aliases and reassigns related records; it does not delete the retired identity.

Research-goal endpoints support creating goals, enqueueing runs, inspecting run state and viewing findings. A separate worker performs live public-web discovery and page inspection. Findings are persisted as source observations and reviewable claims. The workspace provides basic approve/reject controls.

## Target REST resource families

The stable, versioned consumer API will grow to include:

- `/knowledge/search`: implemented as keyword search over approved claim subjects and values; geographic retrieval and richer structured filters remain future work.
- `/entities/{id}`: canonical entity and branch/location details.
- `/entities/{id}/catalogues`: menus, items, variants and listed prices with currency, source and verification dates.
- `/entities/{id}/booking-capabilities`: actionable booking channels, entry points, required fields and inspection state.
- `/events`: event discovery with schedule, venue and source freshness.
- `/sources/{id}/freshness`: source and field-level observation state for authorized consumers.
- `/contributions` and `/review`: protected submission and curation workflows.

## MCP tool surface

The MCP adapter should expose the same domain capabilities as narrow tools:

- `search_ghana_lifestyle`: search canonical knowledge using location, category, occasion, budget and supported filters.
- `get_lifestyle_entity`: retrieve one canonical entity and its branches.
- `get_menu_and_prices`: retrieve a catalogue with currency, listed/availability state, source and last-verified timestamps.
- `get_booking_options`: retrieve actionable booking channels and inspection state.
- `search_events`: find events by place, date range and type.
- `report_information`: submit a correction or flag for human review.

Research administration tools such as creating goals or starting refreshes must be separately permissioned from consumer search tools. MCP is a planned adapter, not yet implemented in this branch.

## Response trust metadata

Where relevant, consumer responses include:

- canonical ID and revision
- source references and observed timestamps
- field verification state and last-verified time
- confidence or review state where disclosure is appropriate
- availability state: listed, reported available, unavailable, or unknown

Do not collapse listed price into current price, discovered URL into working booking path, or form submission into confirmed reservation.

## Compatibility

- Version REST and MCP contracts before external production distribution.
- Keep stable canonical IDs across revisions and merges.
- Treat vector search as an implementation detail. Semantic search is backed by FastEmbed plus optional Milvus; consumers receive approved PostgreSQL claim records and active canonical entities, never raw Milvus IDs.
- Return explicit unknown or stale states rather than guessing.
- Document pagination, filtering, rate limits, errors and deprecation before external distribution.
