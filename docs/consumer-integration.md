# Consumer integration contract

## Purpose

The Agent Researcher is the knowledge producer. Lifestyle Agent and other approved consumers are knowledge clients. Consumers integrate through supported interfaces, never by reading internal database tables.

## REST resource families

The API will expose versioned resources under `/api/v1`:

- `/research/goals`, `/research/runs`: create reusable goals, start runs, inspect progress and results.
- `/knowledge/search`: keyword, geographic and eventually semantic retrieval with structured filters.
- `/entities/{id}`: canonical entity and branch/location details.
- `/entities/{id}/catalogues`: menus, items, variants and listed prices with source and verification dates.
- `/entities/{id}/booking-capabilities`: discovered booking channels, entry points, required fields and inspection state.
- `/events`: event discovery with schedule, venue and source freshness.
- `/sources/{id}/freshness`: source and field-level observation state for authorized consumers.
- `/contributions` and `/review`: protected submission and curation workflows.

These are target contracts. Endpoints must not return invented entities or fixtures as real Ghana knowledge.

## MCP tool surface

The MCP adapter should expose the same capabilities as narrow tools:

- `search_ghana_lifestyle`: search canonical knowledge using location, category, occasion, budget and other supported filters.
- `get_lifestyle_entity`: retrieve one canonical entity and its branches.
- `get_menu_and_prices`: retrieve a catalogue with currency, listed/availability state, source and last-verified timestamps.
- `get_booking_options`: retrieve actionable booking channels and the state of each inspection.
- `search_events`: find events by place, date range and type.
- `report_information`: submit a correction or flag for human review.

Research administration tools such as creating goals or starting refreshes should be separately permissioned from consumer search tools.

## Response trust metadata

Where relevant, consumer responses include:

- canonical ID and revision
- source references and observed timestamps
- field verification state and last-verified time
- confidence or review state where disclosure is appropriate
- availability state: listed, reported available, unavailable, or unknown

Do not collapse listed price into current price, discovered URL into working booking path, or form submission into confirmed reservation.

## Compatibility

- Version the REST and MCP contracts.
- Keep stable canonical IDs across revisions and merges.
- Treat vector search as an implementation detail. Consumers receive canonical records, not Milvus IDs.
- Return explicit unknown or stale states rather than guessing.
- Document pagination, filtering, rate limits, errors and deprecation before external distribution.
