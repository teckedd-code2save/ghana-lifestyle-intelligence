# Agent Researcher

## Goal model

A goal describes what should be learned, its scope and expected information. It does not prescribe a search vendor or browser.

Starter goals:
- Discover restaurants in Greater Accra.
- Collect restaurant menus and listed prices.
- Investigate booking and ordering methods.
- Map Ghanaian dishes and places that serve them.
- Discover weekend getaways and attractions.

## Research result requirements

Every factual finding from a real connector should include subject, finding type, extracted content, source URL and identity, observed timestamp, confidence, extraction method and review state.

Keep observations distinct from approved canonical facts. Preserve competing claims rather than silently overwriting them.

## Booking intelligence

Represent booking as a capability, not merely a URL:
- channel: website form, third-party provider, phone, WhatsApp, email, walk-in or unknown
- entry URL and provider
- required form fields
- submission and confirmation behaviour
- last inspected time
- evidence and confidence

Distinguish discovered, inspected, preparable, submitted and confirmed. Never claim a booking is confirmed merely because a form was found or submitted.

## Current live execution path

The live-research branch uses a separate worker process and a PostgreSQL-backed run queue. The API enqueues work; the worker claims queued runs with row locking and `SKIP LOCKED`, then invokes the provider adapter. The default adapter uses DuckDuckGo's HTML results and attempts to inspect each public result page. It has no paid API-key requirement.

Each inspected result is persisted as a research finding, source observation and extracted claim. Claims enter `needs_review`; only approved claims are returned by the approved knowledge feed. Search snippets are lower-confidence evidence than successfully inspected pages. A failed or blocked page is not silently represented as inspected.

Run the research-only stack with `docker compose up --build -d`. To enable semantic indexing and retrieval, start the vector profile with `docker compose --profile vector up --build -d`. The API and researcher worker use `MILVUS_URI=http://milvus:19530` inside Compose. FastEmbed downloads `BAAI/bge-small-en-v1.5` on first indexing and generates 384-dimensional CPU embeddings.

## Semantic knowledge indexing and retrieval

- PostgreSQL remains authoritative. Milvus stores vectors keyed by extracted-claim ID only; search results are reloaded from PostgreSQL and filtered to claims that are still approved.
- The first embedding implementation uses FastEmbed with `BAAI/bge-small-en-v1.5` on CPU. It has no paid API dependency; the model must be downloaded and cached on first use.
- Approving a claim creates a durable PostgreSQL index job. Rejecting a claim or returning it to review creates a removal job. The researcher worker processes these jobs independently from research runs.
- `GET /api/knowledge/semantic-search?q=...` embeds the query, searches Milvus and returns approved claim records with their source URLs and observed timestamps.
- The Milvus collection uses a 384-dimensional cosine vector. Changing the embedding model or dimension requires a new collection/reindex plan; do not mix vectors from different models in one collection.
- The first version records failed index jobs after bounded retries. Index jobs are claimed under a database row lock so a worker crash rolls the claim back to queued. Automated lease recovery and dead-letter operations remain to be built.
- Backfill already-approved records with `python -m lifestyle_intelligence.semantic_reindex` inside the API or researcher container. The command queues idempotent upserts; the researcher worker performs the actual embedding and Milvus writes.

## Known limitations

- The first live adapter uses one free search provider. Search engine throttling, bot checks, network restrictions and site terms can limit coverage.
- Extraction captures page text and candidate emails, Ghanaian phone numbers, listed-price strings with nearby context, menu-page signals, booking links and mentioned booking channels. These are heuristic candidates, not normalized catalogue entries or verified booking capabilities.
- Findings are evidence-backed claims, not canonical venue records. Entity resolution, branch modelling and catalogues remain outstanding.
- The worker queue is durable in PostgreSQL, but lease expiry, retry policy, dead-letter handling and scheduler-driven refresh are not implemented yet.
- No booking is submitted. Discovered links are not represented as confirmed reservations.

## Next engineering steps

1. Add structured extraction for venue identity, menus, prices, contact details, media and booking channels.
2. Add canonical entities, branches, catalogues and field-level freshness.
3. Add worker leases, retries, run cancellation and scheduler refresh.
4. Add canonical entity/branch identity and normalized menu catalogues.
5. Add robust booking capability inspection and form-field extraction.
6. Add index-health reporting and relevance evaluation against a Ghana-focused query set.
7. Add MCP adapters over the approved knowledge service.
