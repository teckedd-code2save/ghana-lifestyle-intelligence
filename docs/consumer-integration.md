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
- `GET /api/knowledge/search?q=...`: keyword search across approved claim subjects and extracted values.\n- `GET /api/knowledge/semantic-search?q=...`: semantic retrieval over approved claims indexed in Milvus; results are hydrated from PostgreSQL.
- `GET /docs`: interactive OpenAPI contract.

Claims are not canonical entities yet. This first consumer feed intentionally exposes approved claims with their source URL and observation timestamp. It does not claim to be the final Lifestyle Agent search API.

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
- Treat vector search as an implementation detail. Semantic search is currently backed by FastEmbed plus optional Milvus; consumers receive approved PostgreSQL claim records and source evidence, never raw Milvus IDs.
- Return explicit unknown or stale states rather than guessing.
- Document pagination, filtering, rate limits, errors and deprecation before external distribution.
