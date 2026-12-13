import assert from "node:assert/strict";
import { environment } from "./preview.mjs";
import worker from "./dist/server/index.js";
import { Script } from "node:vm";
const env = environment();
async function call(path, body, status = 200, auth = true) {
  const request = new Request("https://app.example" + path, {
    method: !body ? "GET" : path.includes("review") ? "PATCH" : "POST",
    headers: auth
      ? { "Content-Type": "application/json", "X-Workspace": "ghana" }
      : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  const response = await worker.fetch(request, env);
  assert.equal(response.status, status, path);
  return path.startsWith("/api") ? response.json() : response.text();
}
new Script(await call("/static/workspace.js"));
assert.match(await call("/"), /Send for review/);
const coverage = () => call("/api/knowledge/coverage");
const initial = await coverage();
assert.equal(initial.totals.active_entities, 24);
assert.equal(initial.geography.cities, 12);
assert.equal(initial.totals.sources, 18);
assert.equal(initial.totals.menu_items, 8);
const search = (q) => call("/api/knowledge/search?q=" + q);
const band = await search(
  "a place to listen to a live band&city=Accra&entity_type=restaurant",
);
assert.equal(band.results[0].record.canonical_name, "Zen Garden");
assert.ok(band.results[0].retrieval_sources.includes("milvus_snapshot"));
assert.equal(band.semantic_available, false);
const result = await search(
  "jollof&area=Osu&max_price_minor=16000&currency=GHS",
);
assert.deepEqual(
  result.results.map((x) => x.record.name),
  ["Toolo Beefy Jollof"],
);
const graph = await call(
  "/api/entities/" + result.results[0].record.entity.id + "/graph",
);
assert.equal(graph.menus[0].items.length, 8);
assert.equal(
  (await search("jollof&area=Osu&max_price_minor=14999")).results.length,
  0,
);
await call("/api/knowledge/search?q=a", undefined, 422);
const example = {
  name: "Temporary gallery",
  type: "gallery",
  city: "Tema",
  source: "https://example.org/",
  description: "Textile gallery for a test",
};
await call("/api/places", example, 403, false);
await call("/api/places", { ...example, source: "javascript:bad" }, 422);
const place = await call("/api/places", example, 201);
await call("/api/places", example, 409);
assert.ok(!(await search("temporary gallery")).results.some(x=>x.record.id===place.id))
const vote = (e, status) =>
  call("/api/claims/" + e.attributes.profile_claim_id + "/review", { status });
await vote(place, "approved");
assert.equal(
  (await search("temporary gallery")).results[0].record.id,
  place.id,
);
assert.equal((await coverage()).totals.active_entities, 25);
await vote(place, "needs_review");
assert.equal((await coverage()).totals.active_entities, 24);
await vote(band.results[0].record, "rejected");
assert.equal(
  (await search("live band")).results.some(
    (x) => x.record.canonical_name === "Zen Garden",
  ),
  false,
);
await vote(band.results[0].record, "needs_review");
assert.equal((await call("/api/export")).decisions.length, 2);
console.log(
  "Passed inventory, topic search, structured prices, inputs, approval, withdrawal, recovery and export",
);
