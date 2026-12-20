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
  const result = await response.json();
  if (payload.individual) assert.equal(result.sharedSql, true);
  return payload.individual ? result.results : result.written;
}

try {
  const schema = readFileSync(new URL("../../../db/migrations/0001_initial.sql", import.meta.url), "utf8");
  for (const sql of schema.split(";").filter(sql => sql.trim())) await env.DB.prepare(sql).run();
  await env.DB.prepare("INSERT INTO users(tag, display_name) VALUES ('AAAAAA','가'),('BBBBBB','나')").run();
  const [create, ready, stale, invalid, start, turn, wrongState, missingUser] = requests;
  assert.equal(await run(create), true);
  assert.equal(await run(ready), true);
  assert.equal(await run(stale), false);
  await assert.rejects(run(invalid), /malformed JSON/i);
  assert.equal(await env.DB.prepare("SELECT version FROM rooms").first("version"), 2);
  const members = await env.DB.prepare("SELECT user_id, is_ready FROM room_members ORDER BY position").raw();
  assert.deepEqual(members, [[10000001, 0], [10000000, 1]]);
  assert.equal(await run(start), true);
  const game = await env.DB.prepare("SELECT game_type, match_id, game_state FROM rooms").first();
  assert.deepEqual(game, { game_type: "word_chain", match_id: "test-match", game_state: '{"words":["사과"],"turn":1}' });
  const combined = { ...turn, individual: true, batch: [...wrongState.batch, ...turn.batch, ...turn.batch] };
  const compact = { ...combined, sharedSql: turn.batch[0].sql, batch: combined.batch.map(item => item.params) };
  assert.deepEqual(await run(compact), [false, true, false]);
  assert.deepEqual(await run(combined), [false, false, false]);
  const stored = await env.DB.prepare("SELECT game_state FROM rooms").first("game_state");
  assert.equal(stored, '{"words":["사과","과자"],"turn":2}');
  assert.equal(await run(turn), false);
  assert.equal(await run(wrongState), false);
  await env.DB.prepare("UPDATE users SET deleted_at=CURRENT_TIMESTAMP WHERE id=10000000").run();
  assert.equal(await run(missingUser), false);
  assert.equal(await env.DB.prepare("SELECT version FROM rooms").first("version"), 4);
} finally {
  await dispose();
}
