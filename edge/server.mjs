// DATA, HTML, CSS and JS are bound at build time. All changes live in D1.
const json = (data, status = 200) =>
  Response.json(data, {
    status,
    headers: { "Cache-Control": "private, no-store" },
  });
const norm = (value) =>
  String(value ?? "")
    .normalize("NFKD")
    .toLowerCase()
    .replace(/\p{M}/gu, "")
    .replace(/[^\p{L}\p{N}]+/gu, " ")
    .trim();
const key = (e) =>
  JSON.stringify(
    [e.canonical_name, e.location.city, e.location.area].map(norm),
  );
const menus = (e) => DATA.menus[e.id] || [];
const items = (e) => menus(e).flatMap((m) => m.items);
const idOf = (e) => e.attributes.profile_claim_id;
function search(params, places) {
  const q = params.get("q")?.trim() || "",
    query = norm(q),
    limit = Number(params.get("limit") ?? 20);
  const low = Number(params.get("min_price_minor") ?? 0),
    high = Number(params.get("max_price_minor") ?? Number.MAX_SAFE_INTEGER);
  if (
    q.length < 2 ||
    q.length > 500 ||
    !query ||
    ![limit, low, high].every(Number.isSafeInteger) ||
    limit < 1 ||
    limit > 100 ||
    low < 0 ||
    low > high ||
    (params.has("currency") && !/^[A-Za-z]{3}$/.test(params.get("currency")))
  )
    return json({ detail: "Invalid query or filters" }, 422);
  const terms = [
    ...new Set(
      query
        .split(" ")
        .filter(
          (t) =>
            t.length > 1 &&
            !/^(an|and|the|any|for|can|where|with|near|to|in|is|me|my|on|want|like|find|some|place|places|somewhere|under|ghana|of|that|by|please|at|go|or|around|looking)$/.test(
              t,
            ),
        ),
    ),
  ];
  const weights = new Map();
  for (const term of new Set([
    ...terms,
    ...terms.slice(1).map((word, i) => terms[i] + " " + word),
  ])) {
    const list = DATA.postings[term];
    if (Array.isArray(list))
      list.forEach((index, i) => {
        const id = DATA.places[index].id;
        weights.set(
          id,
          (weights.get(id) || 0) + (term.includes(" ") ? 1.5 : 1) / (1 + i),
        );
      });
  }
  const results = [];
  const priced = ["currency", "max_price_minor", "min_price_minor"].some((x) =>
    params.has(x),
  );
  const add = (kind, record, score, retrieval_sources) =>
    results.push({
      kind,
      id: record.id,
      record,
      retrieval_sources,
      retrieval_score: Math.round(score * 10000) / 10000,
    });
  for (const e of places) {
    if (params.has("starts_after") || params.has("starts_before")) continue;
    if (
      ["city", "area", "entity_type"].some(
        (k) =>
          params.get(k) &&
          norm(params.get(k)) !==
            norm(k === "entity_type" ? e[k] : e.location[k]),
      )
    )
      continue;
    const offers = items(e).filter(
      (x) =>
        x.price_minor >= low &&
        x.price_minor <= high &&
        (!params.get("currency") ||
          x.currency === params.get("currency").toUpperCase()),
    );
    if (priced && !offers.length) continue;
    for (const offer of offers) {
      const text = norm([offer.name, offer.category].join(" "));
      if (
        text.includes(query) ||
        terms.some((t) => text.split(" ").includes(t))
      )
        add(
          "menu_item",
          { ...offer, entity: e },
          10 + (text.includes(query) ? 3 : 0),
          ["structured"],
        );
    }
    const name = norm(e.canonical_name);
    const text = norm(
      [
        name,
        e.entity_type,
        e.description,
        e.location.city,
        e.location.area,
      ].join(" "),
    );
    const matched = terms.filter((t) => text.split(" ").includes(t)).length;
    const lex =
      name === query
        ? 14
        : name.includes(query)
          ? 9
          : text.includes(query)
            ? 6
            : matched * 2;
    const vector = weights.get(e.id) || 0;
    if (lex || vector)
      add("entity", e, lex + vector, [
        ...(lex ? ["keyword"] : []),
        ...(vector ? ["milvus_snapshot"] : []),
      ]);
  }
  results.sort((a, b) => b.retrieval_score - a.retrieval_score);
  return json({
    query: q,
    semantic_available: false,
    mode: weights.size ? "Indexed topics" : "Keyword & menu",
    results: results.slice(0, limit),
  });
}
function coverage(active, all) {
  const count = (field) => {
    const map = new Map();
    for (const e of active) {
      const k = field(e);
      if (k) map.set(k, (map.get(k) || 0) + 1);
    }
    return [...map].sort((a, b) => b[1] - a[1]);
  };
  const cities = count((e) => e.location.city),
    types = count((e) => e.entity_type);
  const food = active.flatMap(items),
    sources = new Set(
      active.flatMap((e) => [
        ...e.attributes.sources,
        ...menus(e).map((x) => x.source_url),
      ]),
    );
  const countStatus = (s) =>
    all.filter((e) => e.attributes.review === s).length;
  return {
    totals: {
      active_entities: active.length,
      sources: sources.size,
      approved_claims: countStatus("approved"),
      claims: all.length,
      menu_items: food.length,
      priced_menu_items: food.filter((x) => x.price_minor != null).length,
    },
    geography: {
      cities: cities.length,
      top_cities: cities
        .slice(0, 10)
        .map(([name, entities]) => ({ name, entities })),
    },
    entity_types: types.map(([type, count]) => ({ type, count })),
    entity_coverage: [
      ["City or town", (e) => e.location.city],
      ["Neighbourhood", (e) => e.location.area],
      ["Source link", (e) => e.attributes.sources.length],
      ["Listed menu", (e) => menus(e).length],
      ["Reviewed and approved", (e) => e.attributes.review === "approved"],
    ].map(([label, f]) => ({ label, count: active.filter(f).length })),
    review_pipeline: {
      needs_review: countStatus("needs_review"),
      rejected: countStatus("rejected"),
    },
    indexing: {
      topics: Object.keys(DATA.postings).length,
      snapshot: active.filter((e) => e.attributes.inventory).length,
    },
  };
}
async function handle(request, env) {
  const { pathname: path, searchParams: p } = new URL(request.url);
  const get = request.method === "GET";
  if (get) {
    if (path === "/health")
      return json({ status: "ok", mode: "indexed_topics" });
    const asset = new Map([
      ["/", [HTML, "text/html"]],
      ["/static/workspace.js", [JS, "text/javascript"]],
      ["/static/workspace.css", [CSS, "text/css"]],
    ]).get(path);
    if (asset)
      return new Response(asset[0], {
        headers: {
          "Content-Type": asset[1] + "; charset=utf-8",
          "Cache-Control": "private, no-cache",
          "X-Content-Type-Options": "nosniff",
        },
      });
  } else if (
    !request.headers.get("content-type")?.startsWith("application/json") ||
    request.headers.get("x-workspace") !== "ghana" ||
    request.headers.get("sec-fetch-site") === "cross-site"
  )
    return json({}, 403);
  if (!path.startsWith("/api/")) return json({}, 404);
  const db = env.DB;
  const [added, reviews] = await db.batch([
    db.prepare("SELECT body FROM submissions ORDER BY rowid DESC"),
    db.prepare("SELECT * FROM decisions"),
  ]);
  const status = new Map(reviews.results.map((r) => [r.id, r.status]));
  const all = [
    ...added.results.map((x) => JSON.parse(x.body)),
    ...DATA.places,
  ].map((e) => ({
    ...e,
    attributes: {
      ...e.attributes,
      review: status.get(idOf(e)) || "needs_review",
    },
  }));
  const active = all
    .filter(
      (e) =>
        e.attributes.review === "approved" ||
        (e.attributes.inventory && e.attributes.review === "needs_review"),
    )
    .sort((a, b) => a.canonical_name.localeCompare(b.canonical_name));
  if (get) {
    if (path === "/api/knowledge/coverage") return json(coverage(active, all));
    if (path === "/api/knowledge/search") return search(p, active);
    if (path === "/api/entities") {
      const offset = Math.max(0, Number(p.get("offset") || 0));
      return json(
        active.slice(
          offset,
          offset + Math.min(Number(p.get("limit") || 50), 200),
        ),
      );
    }
    if (path === "/api/export")
      return json({
        places: all,
        decisions: reviews.results,
        menus: DATA.menus,
      });
    if (path === "/api/claims")
      return json(
        all
          .filter((e) => e.attributes.review === "needs_review")
          .slice(0, 50)
          .map((e) => ({
            id: idOf(e),
            claim_type: "place_profile",
            subject: e.canonical_name,
            value: {
              description: e.description,
              location: e.location,
              sources: e.attributes.sources,
            },
            observed_at: e.attributes.source_date,
          })),
      );
    const e = active.find((e) => path === "/api/entities/" + e.id + "/graph");
    if (e)
      return json({
        entity: e,
        menus: menus(e),
        contacts: [],
        events: [],
        booking_capabilities: [],
      });
  } else {
    const raw = await request.text();
    if (raw.length > 6000) return json({}, 413);
    let data;
    try {
      data = JSON.parse(raw);
    } catch {
      return json({}, 400);
    }
    if (!data || typeof data !== "object") return json({}, 422);
    const e = all.find((e) => path === "/api/claims/" + idOf(e) + "/review");
    if (request.method === "PATCH" && e) {
      if (!["approved", "rejected", "needs_review"].includes(data.status))
        return json({}, 422);
      await db
        .prepare(
          "INSERT INTO decisions (id,status,updated) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET status=excluded.status,updated=excluded.updated",
        )
        .bind(idOf(e), data.status, new Date().toISOString())
        .run();
      return json({ id: idOf(e), status: data.status });
    }
    if (request.method === "POST" && path === "/api/places") {
      const val = (k) => (typeof data[k] === "string" ? data[k].trim() : "");
      if (
        !["name", "city", "type", "description", "source"].every(
          (k) => val(k).length >= 2,
        ) ||
        ![
          "restaurant",
          "nature",
          "museum",
          "heritage",
          "gallery",
          "cafe",
          "market",
          "other",
        ].includes(val("type")) ||
        !URL.canParse(val("source"))
      )
        return json({}, 422);
      const url = new URL(val("source"));
      if (
        url.protocol !== "https:" ||
        url.username ||
        url.password ||
        !url.hostname.includes(".")
      )
        return json({}, 422);
      const record = {
        id: crypto.randomUUID(),
        canonical_name: val("name"),
        entity_type: val("type"),
        location: { country: "Ghana", city: val("city"), area: val("area") },
        description: val("description"),
        attributes: {
          profile_claim_id: crypto.randomUUID(),
          source_date: new Date().toISOString().slice(0, 10),
          sources: [url.href],
          review: "needs_review",
        },
      };
      if (all.some((x) => key(x) === key(record))) return json({}, 409);
      const inserted = await db
        .prepare(
          "INSERT OR IGNORE INTO submissions(id,place_key,body) VALUES(?,?,?)",
        )
        .bind(record.id, key(record), JSON.stringify(record))
        .run();
      return inserted.meta.changes ? json(record, 201) : json({}, 409);
    }
  }
  return json({}, 404);
}
export default {
  async fetch(req, env) {
    try {
      return await handle(req, env);
    } catch (err) {
      console.error(err.message);
      return json({ detail: "Service unavailable" }, 503);
    }
  },
};
