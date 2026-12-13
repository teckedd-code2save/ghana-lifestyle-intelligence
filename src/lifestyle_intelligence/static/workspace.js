"use strict";
const $ = (id) => document.getElementById(id);
const esc = (t) =>
  String(t ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const human = (t) =>
  String(t || "")
    .replaceAll("_", " ")
    .replace(/^./, (c) => c.toUpperCase());
const label = (kind) =>
  ({
    restaurant: "Restaurant",
    nature: "Nature",
    heritage: "Heritage",
    museum: "Museum",
    claim: "Evidence",
    menu_item: "Menu item",
    menu_variant: "Menu variant",
  })[kind] || human(kind);
const areaText = (l) =>
  [l?.area, l?.city, l?.country].filter(Boolean).join(", ");
const link = (url, title) =>
  /^https?:\/\//i.test(url)
    ? '<a target="_blank" rel="noopener noreferrer" href="' +
      esc(url) +
      '">' +
      esc(title) +
      " ↗</a>"
    : "";
const price = (r) =>
  r.price_minor == null
    ? ""
    : (r.currency === "GHS" ? "GH₵" : r.currency + " ") +
      (r.price_minor / 100).toLocaleString("en-GH", {
        maximumFractionDigits: 2,
      });
const icons = {
  museum: "M2 9h20L12 3 2 9Zm3 3v6m5-6v6m4-6v6m5-6v6M3 21h18",
  nature: "M4 20Q6 12 16 8M6 17C1 4 15 7 21 3c0 10-4 19-15 14Z",
  heritage:
    "M3 21V5h3v3h3V5h6v3h3V5h3v16H3Zm6 0v-5a3 3 0 0 1 6 0v5M6 11v1m12-1v1",
  restaurant: "M4 3v6a3 3 0 0 0 6 0V3M7 3v18m12 0V3c-3 1-5 6-5 11h5",
  other: "M6 3h9l4 4v14H5V3h1m3 8h6m-6 5h6M14 3v5h5",
};
function icon(k) {
  const key = k.startsWith("menu_") ? "restaurant" : k;
  return (
    '<span class="icon ' +
    esc(key) +
    '"><svg width="23" height="23" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="' +
    (icons[key] || icons.other) +
    '"/></svg></span>'
  );
}
async function api(path, method = "GET", body) {
  const res = await fetch("/api/" + path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok)
    throw Error(
      "Request failed (" + res.status + "). Check the service and try again.",
    );
  return res.json();
}
let timer;
function notify(msg) {
  clearTimeout(timer);
  $("notice").textContent = msg;
  $("notice").hidden = false;
  timer = setTimeout(() => ($("notice").hidden = true), 4300);
}
const empty = (text) => '<div class="panel empty">' + esc(text) + "</div>";
const options = (id, values, format = (x) => x) => {
  const el = $(id),
    old = el.value;
  el.length = 1;
  for (const v of [...new Set(values.filter(Boolean))].sort())
    el.add(new Option(format(v), v));
  if (values.includes(old)) el.value = old;
};
let places = [],
  rows = [],
  visible = 12,
  version = 0;
async function loadPlaces() {
  const all = [];
  for (;;) {
    const page = await api("entities?limit=200&offset=" + all.length);
    all.push(...page);
    if (page.length < 200) break;
  }
  places = all;
  options(
    "city",
    places.map((x) => x.location.city),
  );
  options(
    "kind",
    places.map((x) => x.entity_type),
    label,
  );
}
function describe(hit) {
  const r = hit.record,
    e = r.entity || r,
    k = r.entity_type || hit.kind;
  return {
    r,
    e,
    k,
    title: r.canonical_name || r.name || r.subject || r.title || label(k),
    description: [
      r.entity?.canonical_name,
      price(r),
      r.description || r.value?.description || r.value?.text || r.category,
    ]
      .filter(Boolean)
      .join(" · "),
  };
}
function draw() {
  $("resultTitle").textContent =
    rows.length +
    ($("q").value.trim()
      ? rows.length === 1
        ? " result"
        : " results"
      : rows.length === 1
        ? " place"
        : " places");
  $("showMore").hidden = rows.length <= visible;
  if (!rows.length) {
    $("results").innerHTML = empty(
      places.length
        ? "No matches. Change the wording or reset the filters."
        : "No places yet. Import the Ghana inventory or start a research goal.",
    );
    return;
  }
  $("results").innerHTML =
    '<div class="list">' +
    rows
      .slice(0, visible)
      .map((hit, i) => {
        const { e, k, title, description } = describe(hit),
          location = e.location || {};
        return (
          '<button class="row" data-row="' +
          i +
          '">' +
          icon(k) +
          '<span class="copy"><strong>' +
          esc(title) +
          '</strong><span class="desc">' +
          esc(description) +
          '</span></span><span class="where">' +
          esc(location.city || location.area || "Ghana") +
          "<span>" +
          esc(label(k)) +
          '</span></span><span class="arrow" aria-hidden="true">›</span></button>'
        );
      })
      .join("") +
    "</div>";
}
function filters() {
  const p = new URLSearchParams();
  for (const [field, id] of [
    ["city", "city"],
    ["entity_type", "kind"],
    ["area", "area"],
  ]) {
    if ($(id).value.trim()) p.set(field, $(id).value.trim());
  }
  if ($("budget").value !== "") {
    p.set("max_price_minor", Math.round(Number($("budget").value) * 100));
    p.set("currency", "GHS");
  }
  if ($("date").value) {
    p.set("starts_after", $("date").value + "T00:00:00Z");
    p.set("starts_before", $("date").value + "T23:59:59.999999Z");
  }
  return p;
}
async function lookup() {
  const request = ++version,
    q = $("q").value.trim(),
    p = filters();
  visible = 12;
  $("more").textContent =
    $("extra").hidden &&
    ($("area").value || $("budget").value || $("date").value)
      ? "Filters •"
      : "More filters";
  $("clear").hidden = !q && !p.size;
  for (const id of ["city", "kind"])
    $(id).classList.toggle("on", !!$(id).value);
  $("showMore").hidden = true;
  $("mode").textContent = "";
  if (
    q.length === 1 ||
    (!q && (p.has("max_price_minor") || p.has("starts_after")))
  ) {
    $("resultTitle").textContent = "Search";
    $("results").innerHTML = empty(
      "Enter at least two characters to search for a place, dish or event.",
    );
    return;
  }
  if (!q) {
    rows = places
      .filter(
        (e) =>
          (!p.has("city") || p.get("city") === e.location.city) &&
          (!p.has("entity_type") || p.get("entity_type") === e.entity_type) &&
          (!p.has("area") ||
            p.get("area").toLowerCase() ===
              (e.location.area || "").toLowerCase()),
      )
      .map((record) => ({ id: record.id, kind: "entity", record }));
    $("mode").textContent = "A–Z";
    draw();
    return;
  }
  p.set("q", q);
  p.set("limit", "100");
  $("resultTitle").textContent = "Searching…";
  $("results").replaceChildren();
  try {
    const data = await api("knowledge/search?" + p);
    if (request !== version) return;
    rows = data.results;
    $("mode").textContent = data.semantic_available
      ? "Hybrid search"
      : "Keyword only · vectors unavailable";
    draw();
  } catch (err) {
    if (request === version) {
      $("resultTitle").textContent = "Search";
      $("results").innerHTML = empty(err.message);
    }
  }
}
$("lookup").onsubmit = (e) => {
  e.preventDefault();
  lookup();
};
$("city").onchange = $("kind").onchange = lookup;
$("q").oninput = () => {
  if (!$("q").value) lookup();
  else $("clear").hidden = false;
};
$("more").onclick = () => {
  $("extra").hidden = !$("extra").hidden;
  $("more").setAttribute("aria-expanded", String(!$("extra").hidden));
  $("more").textContent =
    $("extra").hidden &&
    ($("area").value || $("budget").value || $("date").value)
      ? "Filters •"
      : "More filters";
};
$("clear").onclick = () => {
  $("lookup").reset();
  $("extra").hidden = true;
  $("more").setAttribute("aria-expanded", "false");
  lookup();
  $("q").focus();
};
$("showMore").onclick = () => {
  const first = visible;
  visible += 12;
  draw();
  document.querySelector('[data-row="' + first + '"]')?.focus();
};
let modal = 0;
$("results").onclick = async (ev) => {
  const button = ev.target.closest("[data-row]");
  if (!button) return;
  const hit = rows[button.dataset.row],
    { r, e, k, title, description } = describe(hit),
    attrs = e.attributes || {};
  const count = ++modal,
    box = $("info");
  const urls = [
    ...new Set(
      [
        ...(Array.isArray(attrs.sources) ? attrs.sources : []),
        r.source_url,
      ].filter(Boolean),
    ),
  ];
  box.innerHTML =
    icon(k) +
    '<h2 id="placeName">' +
    esc(title) +
    "</h2><p>" +
    esc([label(k), areaText(e.location)].filter(Boolean).join(" · ")) +
    "</p><p>" +
    esc(description) +
    "</p>" +
    (r.starts_at
      ? "<p>Starts " +
        esc(
          new Date(r.starts_at).toLocaleString("en-GB", {
            timeZone: "Africa/Accra",
          }),
        ) +
        " GMT</p>"
      : "") +
    (price(r)
      ? '<p class="note">Listed price only. Confirm availability and total cost with the venue.</p>'
      : "") +
    (urls.length
      ? "<h3>Sources</h3>" +
        urls
          .map((u) => "<p>" + link(u, String(u).split("/")[2]) + "</p>")
          .join("")
      : "") +
    '<div class="tags">' +
    [
      attrs.review && human(attrs.review),
      attrs.source_date && "Source checked " + attrs.source_date,
      ...(hit.retrieval_sources || []).map(human),
    ]
      .filter(Boolean)
      .map((x) => '<span class="tag">' + esc(x) + "</span>")
      .join("") +
    "</div>";
  $("details").showModal();
  $("details").scrollTop = 0;
  if (!e.canonical_name) return;
  try {
    const [graph, evidence] = await Promise.all([
      api("entities/" + e.id + "/graph"),
      api("entities/" + e.id + "/evidence")
    ]);

    if (count !== modal) return;

    const links = new Map(), foods = new Map(), pages = new Map();
    for (const f of evidence) {
      const a = f.attributes;
      for (const [kind, entries] of [["Menu", a.menu_links], ["Booking", a.booking_links], ["Experience", a.experience_links]]) {
        for (const item of entries || []) {
          try {
            const u = new URL(item.url);
            if (!["https:", "http:"].includes(u.protocol)) continue;
            u.hash = "";
            const key = kind + "|" + u.href.replace(/\/$/, "");
            if (!links.has(key)) links.set(key, {kind, url:u.href, label:item.label, review:f.review, date:f.observed_at});
          } catch {}
        }
      }
      for (const item of a.menu_items || []) {
        const key = (item.name || "").toLowerCase().trim() + "|" + item.price_minor;
        if (!foods.has(key)) foods.set(key, {...item, date:f.observed_at});
      }
      const key = f.source_url.replace(/\/$/, "");
      if (!pages.has(key)) pages.set(key, f);
    }
    let html = links.size ? "<h3>Useful links</h3>" + [...links.values()].map(x =>
      "<p>" + link(x.url, x.label || x.kind) + ' <span class="note"> · ' + esc(x.kind) +
      ' · ' + esc(human(x.review)) + '</span></p>').join("") : "";
    if (foods.size) html += "<h3>Menu items found</h3><p class='note'>Extracted candidates awaiting review. Confirm the menu and current price.</p>" +
      [...foods.values()].map(x => '<div class="between"><span>'+esc(x.name)+'</span><b>'+esc(price(x))+'</b></div>' +
        '<p class="note">'+link(x.source_url,"Source")+' · '+esc(x.date.slice(0,10))+'</p>').join("");
    if (pages.size) html += '<details><summary>Source pages · '+pages.size+'</summary>' +
      [...pages.values()].map(f=>'<p>'+link(f.source_url, f.source_url)+' · '+esc(human(f.review))+' · '+esc(f.observed_at.slice(0,10))+'</p>'+
      '<details><summary>Read extract</summary><p>'+esc(f.excerpt)+'</p></details>').join('')+'</details>';

    for (const menu of graph.menus) {
      html +=
        "<h3>" +
        esc(menu.title) +
        '</h3><p class="note">' +
        esc(human(menu.status)) +
        " · Confirm prices and availability with the venue.</p>" +
        link(menu.source_url, "Original menu");
      for (const item of menu.items) {
        html +=
          '<div class="between"><span>' +
          esc(item.name) +
          '<br><span class="note">' +
          esc(item.category || item.availability) +
          "</span></span><b>" +
          esc(price(item) || "—") +
          "</b></div>";
        for (const variant of item.variants)
          html +=
            '<div class="between">' +
            esc(variant.name) +
            "<b>" +
            esc(price(variant)) +
            "</b></div>";
      }
    }
    if (graph.contacts.length)
      html +=
        "<h3>Contacts</h3>" +
        graph.contacts
          .map(
            (x) =>
              "<p>" + esc([x.channel, x.value, x.status].join(" · ")) + "</p>",
          )
          .join("");
    if (graph.booking_capabilities.length)
      html +=
        "<h3>Booking options</h3>" +
        graph.booking_capabilities
          .map(
            (x) =>
              "<p>" +
              esc(x.channel + " · " + x.status) +
              " " +
              link(x.booking_url, "Open source") +
              "</p>",
          )
          .join("");
    if (graph.events.length)
      html +=
        "<h3>Events</h3>" +
        graph.events
          .map(
            (x) =>
              "<p>" +
              esc(
                [x.title, x.starts_at, x.status].filter(Boolean).join(" · "),
              ) +
              "</p>",
          )
          .join("");
    box.insertAdjacentHTML("beforeend", html);
  } catch {
    if (count === modal) notify("Could not load additional details.");
  }
};
$("details").onclick = (e) => {
  const rect = $("details").getBoundingClientRect();
  if (
    e.target === $("details") &&
    (e.clientX < rect.left ||
      e.clientX > rect.right ||
      e.clientY < rect.top ||
      e.clientY > rect.bottom)
  )
    $("details").close();
};
async function knowledgeDetails() {
  const data = await api("knowledge/catalogue");
  const group = (name, rows) => '<details class="panel"><summary>'+esc(human(name))+' · '+rows.length+'</summary>' +
    rows.map(x=>'<p><button class="link" data-knowledge="'+esc(x.entity_id)+'">'+esc(x.name)+'</button> · '+esc(x.place)+(x.price_minor!=null?' · '+esc(price(x)):'')+(x.status?' · '+esc(x.status):'')+'</p>').join('')+'</details>';
  $("knowledgeDetails").innerHTML = Object.entries(data.groups).map(([name,rows])=>group(name,rows)).join('') +
    '<p class="note">No structured records yet for '+esc(data.empty.map(human).join(', '))+'. Pending source findings appear separately.</p>' +
    '<details class="panel"><summary>Research findings · '+data.findings.length+'</summary>'+data.findings.map(x=>'<p>'+esc(human(x.kind))+' · '+esc(x.subject)+' · '+esc(human(x.review))+'<br>'+link(x.value.url||x.source_url,x.value.label||x.value.context||'Inspect source')+'</p>').join('')+'</details>';
}
async function coverage() {
  if ($("knowledgeDetails")) knowledgeDetails().catch(e=>notify(e.message));

  const data = await api("knowledge/coverage"),
    t = data.totals,
    g = data.geography,
    j = data.indexing;
  $("summary").textContent =
    t.active_entities +
    " places · " +
    g.cities +
    " cities and towns · " +
    t.sources +
    " sources";
  $("pending").hidden = !data.review_pipeline.needs_review;
  $("pending").textContent = data.review_pipeline.needs_review;
  const metric = (name, v) =>
    '<div class="metric"><strong>' +
    esc(v) +
    "</strong>" +
    esc(name) +
    "</div>";
  const bar = (title, n, total) =>
    '<div class="reportRow"><div>' +
    esc(title) +
    "<b>" +
    n +
    " / " +
    total +
    '</b></div><progress aria-label="' +
    esc(title) +
    '" value="' +
    n +
    '" max="' +
    Math.max(total, 1) +
    '"></progress></div>';
  $("report").innerHTML =
    '<div class="metrics">' +
    metric("Active places", t.active_entities) +
    metric("Sources", t.sources) +
    metric("Approved claims", t.approved_claims) +
    metric("Awaiting review", data.review_pipeline.needs_review) +
    "</div>" +
    '<div class="columns"><div class="panel"><h2>Place details</h2>' +
    data.entity_coverage
      .map((x) => bar(x.label, x.count, t.active_entities))
      .join("") +
    "<h3>Categories</h3>" +
    data.entity_types
      .map((x) => bar(label(x.type), x.count, t.active_entities))
      .join("") +
    "<h3>Menu prices</h3>" +
    bar("Items with a listed price", t.priced_menu_items, t.menu_items) +
    "</div>" +
    '<div class="panel geo"><h2>Top locations</h2><p class="note">Up to ten cities and towns by place count</p>' +
    g.top_cities
      .map((x) => bar(x.name, x.entities, t.active_entities))
      .join("") +
    "</div></div>" +
    '<div class="panel"><h2>Index jobs</h2><p>' +
    j.queued +
    " queued · " +
    j.running +
    " running · " +
    j.completed +
    " completed · " +
    j.failed +
    ' failed</p><p class="note">Job counts track work. Run the index audit to verify vector coverage.</p><div id="retry"></div></div>';
  if (j.failed) {
    const jobs = await api("knowledge/index-jobs?status=failed");
    $("retry").innerHTML = jobs
      .map(
        (j) =>
          '<div class="between">' +
          esc(
            human(j.record_type) +
              " · " +
              j.record_id.slice(0, 8) +
              " · " +
              j.attempts +
              " attempts",
          ) +
          '<button data-job="' +
          esc(j.id) +
          '">Retry</button></div>',
      )
      .join("");
  }
}
$("report").onclick = async (e) => {
  const job = e.target.dataset.job;
  if (!job) return;
  e.target.disabled = true;
  try {
    await api("knowledge/index-jobs/" + job + "/retry", "POST");
    await coverage();
  } catch (err) {
    e.target.disabled = false;
    notify(err.message);
  }
};
async function review() {
  const box = $("claims");
  box.innerHTML = empty("Loading evidence…");
  try {
    const claims = await api("claims?review_status=needs_review&limit=50");

    const groups = new Map();
    for (const c of claims) {
      let host;
      try { host = new URL(c.source_url).hostname.replace(/^www\./, ""); }
      catch { host = "Other sources"; }
      if (!groups.has(host)) groups.set(host, []);
      groups.get(host).push(c);
    }
    box.innerHTML = [...groups].map(([host, records]) =>
      '<details class="panel"><summary><strong>' + esc(host) + '</strong> · ' + records.length +
      ' source' + (records.length === 1 ? '' : 's') + '</summary>' +
      records.map(c => {
        const value = c.value || {}, attrs = value.extracted_attributes || {};
        const urls = Array.isArray(value.sources) ? value.sources : [c.source_url];
        const sections = [["Menu", attrs.menu_links], ["Booking", attrs.booking_links], ["Experience", attrs.experience_links]];
        const checks = [
          ["Place", !!value.location || !!attrs.place_name],
          ["Location", !!value.location?.city],
          ["Menu or dishes", !!(attrs.menu_links?.length || attrs.menu_items?.length)],
          ["Listed prices", !!(attrs.listed_prices?.length || attrs.menu_items?.length)],
          ["Booking", !!attrs.booking_links?.length],
          ["Source", !!c.source_url]
        ];
        return '<article class="panel"><label><input type="checkbox" data-claim-select="' + esc(c.id) + '"> Select evidence</label><h3>' + esc(c.subject) + '</h3><p class="note">' +
          esc([human(c.claim_type),areaText(value.location),c.observed_at?.slice(0,10)].filter(Boolean).join(" · ")) +
          '</p>' + (value.refinement_requested ? '<p class="note">Needs refinement · '+esc(value.refinement_note)+'</p>' : '') + '<p class="note">Not identified on this page: ' + esc(checks.filter(x=>!x[1]).map(x=>x[0]).join(", ") || "none of the tracked fields") + '</p><div class="tags">' + urls.map((u,i)=>link(u,"Source "+(i+1))).join("") + '</div>' +
          sections.map(([name, entries]) => (entries || []).map(x => '<p>' + link(x.url,name + ' · ' + (x.label || 'Open')) + '</p>').join('')).join('') +
          (attrs.listed_prices || []).slice(0,8).map(x => '<p>' + esc(x.context) + '</p>').join('') +
          '<details><summary>Read source extract</summary><p>' + esc(value.description || value.text || JSON.stringify(value)) + '</p></details>' +
          '<div class="filters"><button data-action="approved" data-id="' + esc(c.id) + '">Approve evidence</button>' +
          '<button data-action="rejected" data-id="' + esc(c.id) + '">Reject</button>' +
          (c.claim_type === "place_profile" ? "" :
            '<button data-action="find" data-id="' + esc(c.id) + '">Find matching places</button>' +
            (attrs.page_inspected ? '<button data-action="promote" data-id="' + esc(c.id) + '" data-title="' + esc(c.subject) + '">Add as place</button>' : '')) +
          '</div><div class="matches"></div></article>';
      }).join('') + '</details>'
    ).join('') || empty("No pending evidence.");
    $("selectAllClaims").checked = false;
    $("selectedCount").textContent = "0 selected";
  } catch (e) {
    box.innerHTML = empty(e.message);
  }
}
$("claims").onclick = async (ev) => {
  const button = ev.target.closest("button[data-action]");
  if (!button) return;
  const { id, action, entity } = button.dataset,
    card = button.closest("article");
  if (
    action === "rejected" &&
    !confirm(
      "Reject this claim? An associated imported profile will also be archived.",
    )
  )
    return;
  const buttons = card.querySelectorAll("button");
  buttons.forEach((b) => (b.disabled = true));
  try {
    if (action === "promote") {
      const form = $("promoteForm");
      form.reset();
      form.dataset.claim = id;
      form.elements.name.value = button.dataset.title;
      if (!places.length) await loadPlaces();
      options("promoteEntity", places.map(x => x.id), id => {
        const place = places.find(x => x.id === id);
        return place.canonical_name + " · " + areaText(place.location);
      });
      $("promoteError").textContent = "";
      $("promoteDialog").showModal();
    } else if (action === "find") {
      const matches = await api("claims/" + id + "/entity-candidates");
      card.querySelector(".matches").innerHTML =
        matches
          .map(
            (x) =>
              '<div class="between">' +
              esc(
                x.entity.canonical_name + " · " + areaText(x.entity.location),
              ) +
              '<button data-action="link" data-id="' +
              esc(id) +
              '" data-entity="' +
              esc(x.entity.id) +
              '">Link evidence</button></div>',
          )
          .join("") || "<p>No suggested match.</p>";
    } else if (action === "link") {
      await api("entities/" + entity + "/claims", "POST", {
        claim_id: id,
        entity_id: entity,
      });
      button.remove();
      notify("Evidence linked");
    } else {
      await api("claims/" + id + "/review", "PATCH", {
        status: action,
        note: "Reviewed in the research workspace.",
      });
      notify("Claim " + action);
      await Promise.all([coverage(), review()]);
    }
  } catch (err) {
    notify(err.message);
  } finally {
    buttons.forEach((b) => (b.disabled = false));
  }
};
async function activity() {
  const box = $("activity");
  try {
    const goals = (await api("goals")).slice(0, 12);
    box.innerHTML =
      goals
        .map(
          (g) =>
            '<details class="panel" data-id="' +
            esc(g.id) +
            '"><summary>' +
            esc(g.title) +
            ' <span class="tag">' +
            esc(human(g.status)) +
            "</span></summary><p>" +
            esc(g.scope?.area) +
            "</p><div></div></details>",
        )
        .join("") || empty("Your research runs will appear here.");
    box.querySelectorAll("details").forEach(
      (el) =>
        (el.ontoggle = async () => {
          if (!el.open) return;
          const out = el.querySelector("div");
          out.textContent = "Loading…";
          try {
            const runs = await api("goals/" + el.dataset.id + "/runs"),
              latest = runs[0];
            if (!latest) {
              out.textContent = "No runs yet.";
              return;
            }
            const items = await api("runs/" + latest.id + "/findings");
            out.innerHTML =
              "<p>" +
              esc(latest.summary || latest.error || human(latest.status)) +
              "</p>" +
              items
                .map(
                  (i) =>
                    "<h3>" +
                    esc(i.subject) +
                    "</h3><p>" +
                    esc(i.content.slice(0, 420)) +
                    "</p>" +
                    link(i.source_url, "View source"),
                )
                .join("");
          } catch (err) {
            out.textContent = err.message;
          }
        }),
    );
  } catch (err) {
    box.innerHTML = empty(err.message);
  }
}
$("topics").onclick = (e) => {
  if (e.target.matches("button")) {
    $("goal").value = e.target.textContent;
    $("goal").focus();
  }
};
$("researchForm").onsubmit = async (e) => {
  e.preventDefault();
  const button = e.submitter;
  button.disabled = true;
  try {
    const title = $("goal").value.trim(),
      area = $("region").value.trim();
    if (title.length < 3 || !area) throw Error("Enter a topic and a location.");
    const goal = await api("goals", "POST", {
      title,
      scope: { area, topic: title },
      target_schema: ["source", "finding", "confidence"],
    });
    await api("goals/" + goal.id + "/start", "POST");
    $("goal").value = "";
    notify("Research queued");
    await activity();
  } catch (err) {
    notify(err.message);
  } finally {
    button.disabled = false;
  }
};
$("refreshCoverage").onclick = () => coverage().catch((e) => notify(e.message));
$("refreshActivity").onclick = activity;
$("refreshReview").onclick = review;
async function route() {
  const hash = location.hash.slice(1),
    view = ["research", "coverage", "review"].includes(hash) ? hash : "explore";
  document
    .querySelectorAll("main>section")
    .forEach((s) => (s.hidden = s.id !== view));
  document
    .querySelectorAll("nav a")
    .forEach((a) =>
      a.hash === "#" + view
        ? a.setAttribute("aria-current", "page")
        : a.removeAttribute("aria-current"),
    );
  window.scrollTo(0, 0);
  coverage().catch((e) => {
    $("report").innerHTML = empty(e.message);
    $("summary").textContent = "Inventory unavailable.";
  });
  if (view === "explore") {
    try {
      await loadPlaces();
      await lookup();
    } catch (e) {
      $("results").innerHTML = empty(e.message);
    }
  } else if (view === "research") await activity();
  else if (view === "review") await review();
}
window.addEventListener("hashchange", route);
route();

if ($("knowledgeDetails")) $("knowledgeDetails").onclick = async ev => {
 const id=ev.target.dataset.knowledge;
 if(!id)return;
 const e=await api("entities/"+id);
 rows=[{kind:"entity",id:e.id,record:e}];
 visible=12;
 location.hash="explore";
 await loadPlaces();
 $("q").value=e.canonical_name;
 await lookup();
 document.querySelector(".row")?.click();
};

$("promoteEntity").onchange = ev => {
  const place = places.find(x => x.id === ev.target.value);
  if (!place) return;
  const form = $("promoteForm");
  form.elements.name.value = place.canonical_name;
  form.elements.city.value = place.location.city || "Ghana";
  form.elements.area.value = place.location.area || "";
  form.elements.entity_type.value = place.entity_type;
  form.elements.description.value = place.description || "";
};
$("cancelPromote").onclick = () => $("promoteDialog").close();
$("promoteForm").onsubmit = async ev => {
  ev.preventDefault();
  const form = ev.target, button = ev.submitter;
  button.disabled = true;
  try {
    const payload = Object.fromEntries(new FormData(form));
    if (!payload.entity_id) delete payload.entity_id;
    const result = await api("claims/" + form.dataset.claim + "/promote", "POST", payload);
    $("promoteDialog").close();
    notify("Place added. Semantic indexing queued.");
    await Promise.all([review(), coverage()]);
  } catch (error) {
    $("promoteError").textContent = error.message + " Check the source and look for a matching place.";
  } finally { button.disabled = false; }
};

$("selectAllClaims").onchange = ev => {
 document.querySelectorAll("[data-claim-select]").forEach(x => x.checked = ev.target.checked);
 updateSelected();
};
function updateSelected() {
 $("selectedCount").textContent = document.querySelectorAll("[data-claim-select]:checked").length + " selected";
}
$("claims").addEventListener("change", updateSelected);
$("bulkReview").onclick = async ev => {
 const action = ev.target.dataset.bulk;
 if (!action) return;
 const ids = [...document.querySelectorAll("[data-claim-select]:checked")].map(x=>x.dataset.claimSelect);
 if (!ids.length) { notify("Select evidence first."); return; }
 if (action === "rejected" && !confirm("Reject selected evidence? Imported profiles in the selection will be archived.")) return;
 let note = "";
 if (action === "refine") {
   note = prompt("What needs to be corrected or researched?");
   if (!note?.trim()) return;
 }
 ev.target.disabled = true;
 try {
   const result = await api("claims/bulk-review", "POST", {ids, action, note});
   notify(result.updated + " updated" + (result.failed.length ? " · " + result.failed.length + " could not be updated" : ""));
   await Promise.all([review(),coverage()]);
 } catch (error) { notify(error.message); }
 finally { ev.target.disabled = false; }
};
