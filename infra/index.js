import { D1Database, Worker, WorkerVersion, R2Bucket } from "@pulumi/cloudflare/index.js";
import * as pulumi from "@pulumi/pulumi";

import { ContainerApplication } from "./container.js";

if (pulumi.getStack() !== "prod") {
  throw new Error("prod 스택을 선택하세요.");
}

const config = new pulumi.Config();
const name = config.require("name");
const accountId = config.require("accountId");

const database = new D1Database(
  "database",
  { accountId, name, primaryLocationHint: "apac" },
  { protect: true },
);

export const databaseId = database.id;

const bucketName = "haejillyeok-pulumi-state";
new R2Bucket("state", {
  accountId, name: bucketName, jurisdiction: "default", storageClass: "Standard",
}, { import: `${accountId}/${bucketName}/default`, protect: true, retainOnDelete: true });

const worker = new Worker("web", {
  accountId, name, subdomain: { enabled: true },
}, { protect: true, import: config.get("existingWorkerId") });

// 기존 Worker는 현재 서비스 중인 버전과 네임스페이스를 그대로 사용한다.
const existingNamespace = config.get("existingNamespaceId");
if (Boolean(existingNamespace) !== Boolean(config.get("existingWorkerId"))) {
  throw new Error("기존 Worker ID와 GameApi 네임스페이스 ID를 함께 설정하세요.");
}
const bootstrap = existingNamespace ? undefined : new WorkerVersion("initial-version", {
  accountId, workerId: worker.id, mainModule: "bootstrap.mjs", compatibilityDate: "2026-12-01",
  modules: [{
    name: "bootstrap.mjs", contentType: "application/javascript+module",
    contentBase64: Buffer.from('import { DurableObject } from "cloudflare:workers"; export class GameApi extends DurableObject {} export default { fetch() { return new Response(null, { status: 503 }); } };').toString("base64"),
  }],
  containers: [{ className: "GameApi" }],
  bindings: [{ name: "API", type: "durable_object_namespace", className: "GameApi" }],
  migrations: { newTag: "v1", newSqliteClasses: ["GameApi"] },
  deploy: true,
}, { protect: true });

const namespace = existingNamespace || bootstrap.bindings.apply(bindings => {
  const id = bindings.find(binding => binding.name === "API")?.namespaceId;
  if (!id) throw new Error("GameApi 네임스페이스 ID를 확인할 수 없습니다.");
  return id;
});

const application = new ContainerApplication("api", {
  account: accountId, name: name + "-gameapi", namespace,
  size: config.require("containerSize"), limit: config.requireNumber("containerLimit"),
  initialImage: config.require("initialImage"),
});

export const containerId = application.id;
