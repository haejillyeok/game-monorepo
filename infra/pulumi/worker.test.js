import assert from "node:assert/strict";
import test from "node:test";
import { Config, runtime } from "@pulumi/pulumi";

import { registerWorker } from "./resources/worker.js";

test("기존 Worker에 루트 도메인만 연결하고 API 네임스페이스를 유지한다", async () => {
  const resources = [];
  await runtime.setMocks({
    newResource({ type, name, inputs }) {
      resources.push({ type, inputs });
      return { id: name, state: inputs };
    },
    call: ({ inputs }) => inputs,
  }, "game", "prod");

  runtime.setAllConfig({
    "game:existingWorkerId": "worker-id",
    "game:existingNamespaceId": "api-id",
    "game:apexDomain": "haejillyeok.com",
  });
  const namespace = registerWorker("account", "game-prod", new Config("game"));
  await runtime.waitForRPCs();

  assert.equal(namespace, "api-id");
  assert.deepEqual(resources.map(r => r.type), [
    "cloudflare:index/worker:Worker",
    "cloudflare:index/workersCustomDomain:WorkersCustomDomain",
  ]);
  assert.deepEqual(resources[1].inputs, {
    accountId: "account", service: "game-prod",
    hostname: "haejillyeok.com", zoneName: "haejillyeok.com",
    enabled: true, previewsEnabled: false,
  });
});
