import {
  readFileSync as read,
  writeFileSync as write,
  mkdirSync,
  existsSync,
  copyFileSync,
} from "node:fs";
import { fileURLToPath } from "node:url";
process.chdir(fileURLToPath(new URL(".", import.meta.url)));
const file = (p) => read(p, "utf8");
const root = existsSync("static")
  ? "static/"
  : "../src/lifestyle_intelligence/static/";
function replace(text, start, end, patch) {
  const a = text.indexOf(start),
    b = text.indexOf(end, a + 1);
  if (a < 0 || b < 0) throw Error("Workspace contract changed: " + start);
  return text.slice(0, a) + patch + text.slice(b);
}
const html = replace(
  file(root + "index.html"),
  '<section id="research"',
  '<section id="review"',
  '<section id="research" hidden>' + file("research.html") + "</section>",
)
  .replace(">Research</a", ">Add place</a")
  .replace("<label>Event date", "<label hidden>Event date")
  .replace(
    '<div id="claims"></div>',
    '<div id="claims"></div><details class="panel"><summary>Previous decisions</summary><div id="previous"></div></details>',
  )
  .replace(
    '<div id="report" aria-live="polite"></div>',
    '<div id="report" aria-live="polite"></div><p><a download="ghana-inventory.json" href="/api/export">Download inventory and decisions</a></p>',
  )
  .replace('<h2>Explore what we know</h2><div id="knowledgeDetails"></div>', "")
  .replace("Search the local inventory.", "Loading places…");
let js = replace(
  file(root + "workspace.js"),
  "async function activity()",
  '$("refreshCoverage").onclick',
  file("intake.js"),
);
js = replace(
  js,
  '    \'<div class="panel"><h2>Index jobs',
  "\n}",
  `    '<div class="panel"><h2>Search coverage</h2><p>'+j.snapshot+' active places in the Milvus snapshot · '+j.topics+' indexed terms and phrases</p><p class="note">Explore combines saved topic matches with keyword and menu search. New listings use keywords until the next index build.</p></div>'; `,
);
js = replace(
  js,
  '    $("mode").textContent = data.semantic_available',
  "    draw();",
  '    $("mode").textContent = data.mode;\n',
);
js = js
  .replace("headers: body ? {", 'headers: body ? { "X-Workspace":"ghana",')
  .replace(
    '"Request failed ("',
    'res.status===409?"This place is already recorded. Check Explore or Review.":res.status===422?"Check the fields and use an HTTPS source link.":"Request failed ("',
  )
  .replace(
    'if (!$("claims").children.length) await review();',
    "await review();",
  )
  .replace(
    "async function review() {",
    "async function review() {\n  decisions().catch(e=>notify(e.message));",
  )
  .replace('<button data-action="promote" data-id="', '<button hidden data-action="promote" data-id="')
  .replace('$("refreshActivity").onclick = activity;', "")
  .replace('else if (view === "research") await activity();', "")
  .replace("Source checked ", "Source recorded ")
  .replace('api("entities/" + e.id + "/evidence")', "Promise.resolve([])")
  .replace(
    "No places yet. Import the Ghana inventory or start a research goal.",
    "No places yet. Choose Add place to submit a listing.",
  );
const out = {
  HTML: html,
  JS: js,
  CSS: file(root + "workspace.css") + file("edge.css"),
  DATA: JSON.parse(file("inventory.json")),
};
mkdirSync("dist/server", { recursive: true });
write(
  "dist/server/index.js",
  Object.entries(out)
    .map(([k, v]) => "const " + k + "=" + JSON.stringify(v) + ";")
    .join("\n") +
    "\n" +
    file("server.mjs"),
);
if (existsSync(".openai/hosting.json")) {
  mkdirSync("dist/.openai", { recursive: true });
  copyFileSync(".openai/hosting.json", "dist/.openai/hosting.json");
}
