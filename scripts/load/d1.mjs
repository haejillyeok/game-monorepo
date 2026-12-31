import { createServer } from "node:http";
import { createRequire } from "node:module";
import { readdirSync, readFileSync, writeFileSync } from "node:fs";
import { setTimeout as wait } from "node:timers/promises";
import { executeBatch } from "../../infra/deploy/web/d1-batch.mjs";

const requireWeb = createRequire(new URL("../../apps/web/package.json", import.meta.url));
const { getPlatformProxy } = requireWeb("wrangler");
const configPath = "wrangler.test.json";
writeFileSync(configPath, JSON.stringify({
  name: "load-test",
  compatibility_date: "2026-12-01",
  d1_databases: [{ binding: "DB", database_id: "00000000-0000-4000-8000-000000000000" }],
  vars: { DATABASE_ID: "database" },
}));
const { env, dispose } = await getPlatformProxy({ configPath, persist: false });
const migrations = new URL("../../db/migrations/", import.meta.url);
for (const name of readdirSync(migrations).filter(n => n.endsWith(".sql")).sort()) {
  const schema = readFileSync(new URL(name, migrations), "utf8");
  for (const sql of schema.split(";").filter(s => s.trim())) await env.DB.prepare(sql).run();
}

const delay = Number(process.argv[2]);
const durations = [];
const server = createServer(async (req, res) => {
  try {
    if (req.method !== "POST" || req.headers["x-load-key"] !== process.env.LOAD_KEY) {
      return res.writeHead(403).end();
    }
    if (req.url === "/timings") {
      return res.end(JSON.stringify(durations.splice(0)));
    }
    const start = performance.now();
    let body = "";
    for await (const chunk of req.setEncoding("utf8")) body += chunk;
    if (delay) await wait(delay);
    res.setHeader("content-type", "application/json");
    if (req.url === "/batch") {
      const response = await executeBatch(new Request("http://d1.internal/batch", {method: "POST", body}), env);
      const data = await response.text();
      if (process.env.LOAD_TIMING && JSON.parse(body).individual) durations.push(performance.now() - start);
      return res.writeHead(response.status).end(data);
    }
    if (req.url !== "/raw") return res.writeHead(404).end();
    const { sql, params = [] } = JSON.parse(body);
    const statement = env.DB.prepare(sql);
    const bound = params.length ? statement.bind(...params) : statement;
    const [columns = [], ...rows] = await bound.raw({columnNames: true});
    res.end(JSON.stringify({ success: true, result: [{ results: { columns, rows } }] }));
  } catch (error) {
    console.error(error.message);
    res.writeHead(500).end();
  }
});
server.listen(0, "127.0.0.1", () => console.log(server.address().port));
process.on("SIGTERM", async () => {
  server.close();
  await dispose();
  process.exit();
});
