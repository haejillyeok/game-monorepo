import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";

import { executeBatch } from "./d1-batch.mjs";

const requireWeb = createRequire(new URL("../../../apps/web/package.json", import.meta.url));
const { getPlatformProxy } = requireWeb("wrangler");
const requests = JSON.parse(readFileSync(0, "utf8"));
const configPath = "wrangler.test.json";
writeFileSync(configPath, JSON.stringify({
  name: "room-test",
  compatibility_date: "2026-12-01",
  d1_databases: [{ binding: "DB", database_id: "00000000-0000-4000-8000-000000000000" }],
  vars: { DATABASE_ID: "database" },
}));
const { env, dispose } = await getPlatformProxy({ configPath, persist: false });

async function run(payload) {
  const request = new Request("http://d1.internal/batch", {
    method: "POST", body: JSON.stringify(payload),
  });
  const response = await executeBatch(request, env);
  assert.equal(response.status, 200);
  return (await response.json()).written;
}

try {
  const schema = readFileSync(new URL("../../../db/migrations/0001_initial.sql", import.meta.url), "utf8");
  for (const sql of schema.split(";").filter(sql => sql.trim())) await env.DB.prepare(sql).run();
  await env.DB.prepare("INSERT INTO users(tag, display_name) VALUES ('AAAAAA','가'),('BBBBBB','나')").run();
  const [create, ready, stale, invalid, start] = requests;
  assert.equal(await run(create), true);
  assert.equal(await run(ready), true);
  assert.equal(await run(stale), false);
  await assert.rejects(run(invalid), /malformed JSON/i);
  assert.equal(await env.DB.prepare("SELECT version FROM rooms").first("version"), 2);
  const members = await env.DB.prepare("SELECT user_id, is_ready FROM room_members ORDER BY position").raw();
  assert.deepEqual(members, [[10000001, 0], [10000000, 1]]);
  assert.equal(await run(start), true);
  const game = await env.DB.prepare("SELECT game_type, match_id, game_state FROM rooms").first();
  assert.deepEqual(game, { game_type: "word_chain", match_id: "test-match", game_state: '{"finished":false}' });
} finally {
  await dispose();
}
