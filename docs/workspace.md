# Using Ghana Lifestyle Intelligence

Open https://ghana.128-140-12-62.sslip.io/ and sign in with username edward. The owner can retrieve WORKSPACE_PASSWORD from GroundControl, under this deployment's Environment panel. Keep all three generated credentials private. The entry page presents Open workspace. The workspace and all data routes require authentication. Public service health is available at /health.

## Research a topic

Choose Research, describe what you want to learn and specify a location. For example, research Ghanaian dining and weekend experiences in Accra. A goal can explore multiple places. It searches discovery, menus and prices, reservations and contacts, and experiences. Refresh Recent research and expand the goal to see its runs, source findings and failures.

The worker tries two discovery providers. It can also inspect up to twelve recorded source URLs for active places in the requested location. It follows discovered menu, booking and experience links, including links found on the initial source pages. The API supports explicit source_urls in a goal's scope for targeted refreshes. Every request has time and byte limits. Results can be partial, and failures remain inspectable as research_warning findings. A source without readable evidence produces no fact.

## Inspect and review findings

Open Review and follow the original source before approving a claim. Check the place and branch, source date, wording and extracted values. Use Find matching places to link evidence explicitly. Approval makes the claim searchable and queues a vector update. It does not convert free-text prices into a structured menu. Open Explore → Approved, select an inspected page and use Save place or dishes. Tick verified dishes or enter your own. The catalogue API also supports contacts, booking capabilities and events.

Imported source-listed profiles remain searchable while pending. Rejecting an imported profile archives its place. Re-importing the initial inventory preserves decisions. Research never submits a booking or sends a message.

## Find something useful

In Explore, try a place name, a dish or an English description. Select a city and category, or use More filters for area, price and event date. Reset clears previous constraints. Show more displays another twelve results.

Open a place to inspect its recorded menus and prices, contacts, events and booking capabilities. Related research findings show candidate menu, booking and experience links, source extracts, detected form fields, observation date and review status. A source candidate still needs review for the correct branch.

Hybrid search means live vector retrieval was available. Inspect each result's retrieval methods to see whether it actually matched semantically. Keyword only indicates vector retrieval failed. An empty result is a gap in the current eligible inventory.

Enter cedis in the form. GH₵160 becomes 16,000 pesewas in the API. A matching offering does not establish the full cost of an outing. Published menu prices can exclude taxes, vary by weekday or be outdated. Verify availability and the total with the venue.

## Explore coverage

Expand the named categories, menus, foods, activities, interests, events and booking methods. Select an entry to open its supporting place. For example, the source descriptions support Canopy walk at Kakum National Park and Seafood at listed restaurants. Description matches retain their source and review status. They do not prove live availability.

Extracted links and price context appear separately as research findings. Empty categories identify missing structured records. Counts describe this inventory. They do not measure all venues or experiences in Ghana. The initial dataset contains 24 places, eight listed specials at one restaurant and no confirmed bookings.

## Operations and other distributions

See [deployment and recovery](deployment-and-distribution.md), [API examples](consumer-integration.md) and [repeatable validation](../validation/README.md).

The earlier [snapshot workspace](snapshot-workspace.md) has a separate database and saved topic matches. Its manual submission flow is a legacy distribution. It is separate from the full research service described here.


## Add a new place from research

Open Review and expand a website group. Check the original page and choose Add as place. Choose an existing place to attach evidence, or enter the new place name, category and location. Submitting stores the reviewed claim, creates or links the place, records discovered booking links and queues both claim and entity for Milvus indexing. Booking links remain discovered, not confirmed. The duplicate check flags exact normalized names for manual resolution.

The API accepts reviewed named menu items in the promotion request. Extracted menu candidates remain pending until checked. The extractor recognizes Schema.org MenuItem data and a bounded price-and-add-to-cart pattern and cannot reliably parse every menu or prove availability. It records the supporting source and literal evidence.
