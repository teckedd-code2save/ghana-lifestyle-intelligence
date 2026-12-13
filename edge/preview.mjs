// Isolated local preview adapter. Deployment uses the native D1 binding.
import { DatabaseSync } from "node:sqlite";
import { readFileSync } from "node:fs";
import { createServer } from "node:http";
import worker from "./dist/server/index.js";
export function environment() {
  const db = new DatabaseSync(":memory:");
  db.exec(readFileSync("drizzle/0000_inventory.sql", "utf8"));
  return {
    DB: {
      prepare: (sql) => ({
        all: () => db.prepare(sql).all(),
        bind: (...v) => ({ run: () => ({ meta: db.prepare(sql).run(...v) }) }),
      }),
      batch: (queries) => queries.map((q) => ({ results: q.all() })),
    },
  };
}
if (process.argv[1]?.endsWith("preview.mjs")) {
  const env = environment();
  createServer(async (req, res) => {
    const chunks = [];
    for await (const chunk of req) chunks.push(chunk);
    const response = await worker.fetch(
      new Request("http://localhost" + req.url, {
        method: req.method,
        headers: req.headers,
        body: chunks.length ? Buffer.concat(chunks) : undefined,
      }),
      env,
    );
    res.writeHead(response.status, Object.fromEntries(response.headers));
    res.end(Buffer.from(await response.arrayBuffer()));
  }).listen(
    Number(
      process.env.PORT ||
        (process.argv.includes("--port") &&
          process.argv[process.argv.indexOf("--port") + 1]) ||
        3000,
    ),
    "127.0.0.1",
  );
}
