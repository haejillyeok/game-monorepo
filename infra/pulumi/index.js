import * as pulumi from "@pulumi/pulumi";

import { ContainerApplication } from "./resources/container.js";
import { createDatabase } from "./resources/d1.js";
import { registerStateBucket } from "./resources/state-bucket.js";
import { registerWorker } from "./resources/worker.js";

if (pulumi.getStack() !== "prod") {
  throw new Error("prod 스택을 선택하세요.");
}

const config = new pulumi.Config();
const name = config.require("name");
const accountId = config.require("accountId");
export const initialImage = config.require("initialImage");

const database = createDatabase(accountId, name);
registerStateBucket(accountId);

// 컨테이너를 Worker의 GameApi 네임스페이스에 연결한다.
const namespace = registerWorker(accountId, name, config);
const application = new ContainerApplication("api", {
  account: accountId, name: name + "-gameapi", namespace,
  size: config.require("containerSize"), limit: config.requireNumber("containerLimit"),
  initialImage,
});

export const databaseId = database.id;
export const containerId = application.id;
