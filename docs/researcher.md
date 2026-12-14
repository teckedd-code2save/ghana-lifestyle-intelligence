# Agent Researcher

## Discovery and source inspection

The worker runs LiveWebResearchTool. With a Website supplied, it skips broad discovery and reads that URL and relevant linked pages. For open research it tries these routes concurrently.

- OpenStreetMap via Overpass looks for tagged venues with websites near a matching Ghanaian settlement for supported topics. The 12 km radius is a discovery boundary. Check the address before publishing. Map evidence links to [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). Public Overpass has variable availability and should be replaced with a dedicated service before high volume use.
- If TAVILY_API_KEY is configured on the researcher service, one basic Tavily search runs per broad goal. Its use consumes provider credits. Set the key in the deployment environment and recreate the worker to enable it. Never put a provider key in the web form.
- DuckDuckGo HTML searches four aspects of the goal. Empty result lists fall back to Bing RSS. These public interfaces may block or throttle requests.
- The worker inspects returned URLs and known local sources, then follows a bounded set of menu, booking and activity links. Each new record reports its route, language and inspection status. A snippet can support discovery but cannot be promoted as an inspected page.

The worker requests English and checks page language using text detection and HTML metadata. It retains uncertain short text and selected Ghanaian language tags for review. Detection can misclassify mixed pages. Earlier records retain their original text and decisions. A refinement queues a fresh page inspection. No automatic translation is performed.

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

The full Compose service uses a separate worker process and a PostgreSQL-backed run queue. The API enqueues work; the worker claims queued runs with row locking and `SKIP LOCKED`, then invokes the provider adapter. The default LiveWebResearchTool combines the providers described below. It has no paid API-key requirement.

Each inspected result is persisted as a research finding, source observation and extracted claim. Claims enter `needs_review`; only approved claims are returned by the approved knowledge feed. Search snippets are lower-confidence evidence than successfully inspected pages. A failed or blocked page is not silently represented as inspected.

Run the research-only stack with `docker compose up --build -d`. To enable semantic indexing and retrieval, start the vector profile with `docker compose --profile vector up --build -d`. The API and researcher worker use `MILVUS_URI=http://milvus:19530` inside Compose. FastEmbed downloads `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` on first indexing and generates 384-dimensional CPU embeddings.

## Semantic knowledge indexing and retrieval

- PostgreSQL remains authoritative. Milvus stores vectors for approved claims and active canonical entities. Claim results are reloaded from PostgreSQL and filtered to currently approved claims; entity results are reloaded and filtered to active entities.
- The first embedding implementation uses FastEmbed with `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` on CPU. It has no paid API dependency; the model must be downloaded and cached on first use.
- Approving a claim creates a durable PostgreSQL index job. Rejecting a claim or returning it to review creates a removal job. The researcher worker processes these jobs independently from research runs.
- `GET /api/knowledge/search?q=...` is the single consumer search entry point. It combines keyword, multilingual semantic, canonical entity, menu-item and event retrieval, supports location, price and date filters, and falls back to keyword plus structured retrieval if Milvus is unavailable. `GET /api/knowledge/coverage` reports the live inventory, information completeness, geographic distribution, review pipeline and indexing queue health.
- The Milvus collection uses a 384-dimensional cosine vector. Changing the embedding model or dimension requires a new collection/reindex plan; do not mix vectors from different models in one collection.
- The first version records failed index jobs after bounded retries. Index jobs are claimed under a database row lock so a worker crash rolls the claim back to queued. Automated lease recovery and dead-letter operations remain to be built.
- Backfill approved claims and active entities with `python -m lifestyle_intelligence.semantic_reindex` inside the API or researcher container. The command queues idempotent upserts; the researcher worker performs the actual embedding and Milvus writes.
- Canonical entities distinguish venues from branches, preserve parent-child structure, and link to source-backed claims. Entity graph endpoints expose menus, items and variants (prices stored in minor currency units, e.g. pesewas), contacts, booking capabilities and events. Structured edits enqueue fresh entity embeddings.
- Duplicate candidates and claim-to-entity suggestions are surfaced for human review. Curators can link claims explicitly. Explicit entity merge preserves the retired name as an alias, reassigns linked records and relationships, retains the merged entity record, and refreshes semantic indexing.
- Index health is available at `GET /api/knowledge/index-status`; failed jobs can be retried through `POST /api/knowledge/index-jobs/{job_id}/retry`.

## Known limitations

- Discovery relies on free search providers and bounded crawling. Search engine throttling, bot checks, network restrictions and site terms can limit coverage.
- Extraction captures page text and candidate emails, Ghanaian phone numbers, listed-price strings with nearby context, menu-page signals, booking links and mentioned booking channels. These are heuristic candidates, not normalized catalogue entries or verified booking capabilities.
- Research extraction creates reviewable claims rather than automatically creating or merging canonical entities. A reviewer can promote an inspected claim to a place and submit reviewed menu items via the promotion API. Automatic catalogue mapping remains outstanding.
- The worker queue is durable in PostgreSQL, but lease expiry, retry policy, dead-letter handling and scheduler-driven refresh are not implemented yet.
- No booking is submitted. Discovered links are not represented as confirmed reservations.

## Next engineering steps

1. Add structured extraction for venue identity, menus, prices, contact details, media and booking channels.
2. Add automated claim-to-entity resolution and structured extraction into menu, contact, booking and event records.
3. Add field-level freshness, worker leases, run cancellation and scheduler refresh.
4. Add robust booking capability inspection and form-field extraction.
5. Run the paired evaluator on a reviewed Ghana-focused query set.
6. Add MCP adapters over the approved knowledge service.

The researcher now tries DuckDuckGo HTML and an independent Bing RSS fallback. If discovery is unavailable, the coordinator can use up to twelve recorded public source URLs for active places in the requested location. It then follows menu, reservation and experience links found on those pages in a second bounded wave. With three parallel requests and size/time limits, a run can still be partial. Failed requests are retained as a research_warning finding. Explicit source URLs are supported by the goal API. Unsupported or inaccessible sources remain gaps.

Coverage names specific activities and interests when the stored description contains a supported phrase. These rows are labelled description_match and retain the listing's review status and source. They describe recorded evidence, not live availability.

New discovery results must have geographic and topical support, or come from a recorded source domain for the selected scope. Command words such as Research are removed from the search phrase. Run python -m lifestyle_intelligence.researcher.audit_relevance after upgrading an existing inventory to exclude unrelated, unreviewed machine findings. This retains source and research history. Excluded claims are available through GET /api/claims?include_excluded=true. An explicit approval can override the automated exclusion.
