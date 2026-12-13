# Using the Ghana workspace

[Open the app](https://ghana-intelligence.createdliving1000.chatgpt.site) with the owner’s ChatGPT account. The private app works on mobile and desktop. The [Compose application](deployment-and-distribution.md) has a separate database and a Research tab.

## Find a place

Start with the smallest useful query. Try **live music**, **waterfall**, **seafood**, **museum** or a dish. Use the location and category controls to narrow results. Use **More filters** for a neighbourhood or price. Clear filters with **Reset** before starting another search.

- **Browse** shows active listings alphabetically. Use **Show more** for the next twelve.
- **Indexed topics** means the query used one or more saved rankings computed by Milvus at build time. A result can also match a name, description or location. Open it to see the contributing methods.
- **Keyword & menu** means the search used text and structured menu records. Try a shorter phrase if the app lacks a topic.
- **Hybrid search** in the Python service means live vector retrieval was available. Check the individual hit for a semantic match.
- **Keyword only** in the Python service means live vector retrieval failed. The [operations guide](deployment-and-distribution.md#diagnose-a-problem) explains recovery.

A dish with a price and its restaurant are different results. Enter cedis in the form. GH₵160 means 16,000 pesewas in the API. Check the menu source, listed weekday, date, extras and availability with the venue. A budget filter alone cannot prove that a whole outing fits the budget.

## Build the inventory

1. Search the existing name, city and branch first. Use **Add place** only for a distinct location.
2. Enter the place name, category, city, optional neighbourhood and a public HTTPS source link. Prefer a venue, museum board or tourism authority. Summarise only supported facts. Leave out private contact details, tracking parameters and speculation.
3. Choose **Send for review**. New submissions remain out of Explore until approved. Duplicate checks use normalized name, town and area. Spelling variants still need manual review.
4. In **Review**, open the linked material. Check the branch, place type, description and date. Approving a profile covers the listing. Check prices and individual menu items separately.
5. Approve a supported listing or reject a conflicting one. Leave uncertain evidence pending. Use **Previous decisions → Reopen** to undo a decision. Reopening a user submission removes it from Explore until it is approved again. The original source-listed imports remain searchable while pending. Rejection removes those listings as well.
6. Open **Coverage** and download the inventory and decisions before a large review session. The JSON contains current records, sources, menus and the latest decision per profile. Keep it private. A download does not update the Compose database.

Newly approved submissions are searchable by keyword immediately. The topic builder reads the versioned Ghana dataset only. A curator must deliberately include a reviewed update in that dataset and rebuild to add it to the saved topic rankings.

## Interpret coverage

The city count excludes records without a city, while the active total includes them. A bar measures the share of recorded places, not a percentage of all venues in Ghana. Only ten locations are charted. One source can describe multiple places. A record with two sources still counts as one place.

Eight listed specials at Buka in Osu provide a price-filter test. They cannot establish price coverage for Accra. The initial import contains no events, booking capabilities or confirmed contacts. Expand coverage by finding independent sources across locations and categories before drawing conclusions about demand or availability.

## Run automated research in Compose

Open **Research**, enter a topic and location, and start the run. Refresh the activity list, then open Review. A blocked site can yield no useful evidence. Inspect the source yourself, link matching evidence to the correct branch and approve only supported claims. Use the [API](consumer-integration.md) for structured menu or entity edits. Search does not initiate web crawling, book a table or send a message.

## Transfer owner decisions to PostgreSQL

Use a trusted export from **Coverage → Download inventory and decisions**. This file is privileged input. Preserve it privately and never import one supplied by a stranger. Start the full service, load the matching Ghana inventory and take a backup first. Pause local reviews during import.

Run these commands from the repository root, replacing the file path if necessary. The first command runs a transaction and rolls it back. Read the proposed IDs and statuses before applying the second.

```bash
file="$HOME/Downloads/ghana-inventory.json"
docker compose exec -T app python -m lifestyle_intelligence.workspace_import < "$file"
docker compose exec -T app python -m lifestyle_intelligence.workspace_import --apply < "$file"
```

New submissions enter PostgreSQL only after approval. Later withdrawals archive them and queue vector removal. The original source-listed imports remain searchable when reopened. A subsequent run with the same export should return an empty changes array. Older decisions cannot overwrite newer reviews. Conflicting profile contents, local archives and possible duplicates require manual resolution. The command leaves menu data unchanged.

Wait for indexing to finish, run `docker compose exec -T researcher python -m lifestyle_intelligence.reconcile` and query the new place by name. This transfer is manual and one-way. It does not publish private additions in the public Git repository or send changes from PostgreSQL back to the private app.

## Full research workspace

The Python service provides Research, Review, Explore and Coverage together. Start a broad topic with a location. Research fans out into discovery, menus and listed prices, reservation and contact information, and experiences. It deduplicates discovered URLs and inspects up to twelve actionable links with three concurrent requests. Failed requests are counted in the run summary. Source claims remain pending.

Place details show extracted menu, booking and experience links, listed-price context, detected form fields, source text, observation date and review state. Link claims explicitly to a venue through Review. Same-site name matching can suggest evidence on place details but does not approve or merge it. PDF text extraction and English OCR are supported within the research size limit. Booking forms are inspected without submission.

Coverage includes an **Explore what we know** section. Expand categories, menus, named foods, places offering experiences, interests, events or booking methods. Select a row to open its place. Unreviewed extracted links and prices appear in a separate research findings list. Categories with no structured data are identified. Experience listings currently use non-restaurant place descriptions. Detailed experience taxonomy and food extraction into structured menu records still require curation.

Server deployment uses compose.server.yaml. All six services start, including the worker and Milvus dependencies, with persistent volumes. The app binds to loopback port 8146 and requires HTTP Basic authentication with username edward and the generated WORKSPACE_PASSWORD stored in GroundControl. The health endpoint remains accessible for the reverse proxy. Use HTTPS for the workspace. GroundControl must finish its preparation, image delivery and release operations before a URL is usable.
