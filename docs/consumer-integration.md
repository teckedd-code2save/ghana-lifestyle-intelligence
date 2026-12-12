# Consumer integration contract

## Purpose

The Agent Researcher is the knowledge producer. Lifestyle Agent and other approved consumers are knowledge clients. Consumers integrate through supported interfaces, never by reading internal database tables.

## Implemented REST surface

The consumer-facing discovery interface is deliberately consolidated:

- `GET /api/knowledge/search?q=...`: the single search entry point. It combines keyword retrieval, multilingual semantic retrieval, structured menu-item/event matches, and canonical entity results. Optional `city`, `area`, `entity_type`, `min_price_minor`, `max_price_minor`, `currency`, `starts_after` and `starts_before` filters constrain structured results. Each result identifies its record kind and retrieval sources. City and area use their own fields. A geographic or type constraint requires a matching active link for claim results. Price and date filters exclude free-text claims. Dated searches exclude menus and require a matching event within the inclusive range. A venue budget match means at least one qualifying price, not that every offering fits the budget.
- `GET /api/knowledge/coverage`: live inventory and coverage metrics, including entity types, location coverage, catalogue/pricing coverage, evidence review state, geography and indexing queue health.
- `GET /api/entities/{id}/graph`: retrieve one entity with relationships, menus/items/variants, contacts, booking capabilities and events.

Research and curation operations remain separate from consumer discovery:

- `POST /api/observations` and `POST /api/observations/{id}/claims`: record source-backed findings.
- `GET /api/claims` and `PATCH /api/claims/{id}/review`: inspect and curate extracted claims.
- `GET /api/claims/{id}/entity-candidates` and `POST /api/entities/{id}/claims`: suggest and explicitly link evidence.
- `GET /api/knowledge/index-status`, `GET /api/knowledge/index-jobs`, and `POST /api/knowledge/index-jobs/{id}/retry`: operational indexing administration.
- Research-goal and run endpoints manage discovery work. They are not part of the Lifestyle Agent's search contract.
- `GET /docs`: interactive OpenAPI contract.

PostgreSQL remains authoritative. Milvus is an internal retrieval projection and is never exposed to consumers. Search results are hydrated from current approved claims and active entities. A semantic outage degrades search to keyword and structured retrieval rather than making the entire search unavailable.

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

Target fields for the future versioned adapter include the following. Current responses vary by kind.

- canonical ID and revision
- source references and observed timestamps
- field verification state and last-verified time
- confidence or review state where disclosure is appropriate
- availability state: listed, reported available, unavailable, or unknown

Do not collapse listed price into current price, discovered URL into working booking path, or form submission into confirmed reservation.

## Compatibility

- Version REST and MCP contracts before external production distribution.
- Keep stable canonical IDs across revisions and merges.
- Treat vector search as an implementation detail. The unified search endpoint combines FastEmbed plus optional Milvus with PostgreSQL-backed keyword and structured retrieval; consumers never receive raw Milvus IDs.
- Return explicit unknown or stale states rather than guessing.
- Document pagination, filtering, rate limits, errors and deprecation before external distribution.
