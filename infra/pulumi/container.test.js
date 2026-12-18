import assert from "node:assert/strict";
import test from "node:test";

import { provider } from "./resources/container.js";

const inputs = {
  account: "account", name: "game-prod-gameapi", namespace: "api",
  size: "lite", limit: 1, initialImage: "registry.example/game-api:initial",
};
const app = {
  id: "existing-id", name: inputs.name, durable_objects: { namespace_id: "api" },
  max_instances: 1, configuration: { vcpu: 0.0625, memory_mib: 256, disk: { size_mb: 2000 } },
};

function reply(result) {
  return Response.json({ success: true, result });
}

test("새 컨테이너의 CPU, 메모리, 디스크 수치를 Pulumi 크기 이름으로 저장한다", async t => {
  t.mock.method(globalThis, "fetch", async (_, { method }) => reply(method === "GET" ? [] : app));
  const result = await provider.create(inputs);
  assert.deepEqual(result, { id: "existing-id", outs: inputs });
});

test("생성 후 상태 저장이 실패해도 일치하는 컨테이너를 그대로 연결한다", async t => {
  t.mock.method(globalThis, "fetch", async (_, { method }) => {
    assert.equal(method, "GET");
    return reply([app]);
  });
  assert.deepEqual(await provider.create(inputs), { id: "existing-id", outs: inputs });
});

test("다른 크기나 네임스페이스의 컨테이너를 인수하지 않는다", async t => {
  t.mock.method(globalThis, "fetch", async () => reply([app]));
  for (const change of [{ size: "basic" }, { namespace: "other" }, { limit: 2 }]) {
    await assert.rejects(provider.create({ ...inputs, ...change }), /기존 컨테이너/);
  }
});

test("조회 시 명시된 크기를 보존하고 알 수 없는 크기는 오류로 처리한다", async t => {
  const fetch = t.mock.method(globalThis, "fetch", async () => reply({
    ...app, configuration: { instance_type: "basic" },
  }));
  assert.equal((await provider.read(app.id, inputs)).props.size, "basic");
  fetch.mock.mockImplementation(async () => reply({ ...app, configuration: {} }));
  await assert.rejects(provider.read(app.id, inputs), /크기/);
});
