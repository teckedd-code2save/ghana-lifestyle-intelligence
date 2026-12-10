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

## Next steps

1. Add provider-neutral web search and browser interfaces.
2. Add entity identity and source-observation models.
3. Implement structured extraction for booking, menu, contact and media.
4. Add review endpoints and a curation UI.
5. Add embedding generation and Milvus indexing.
6. Move long-running research into a PostgreSQL-backed worker queue.
