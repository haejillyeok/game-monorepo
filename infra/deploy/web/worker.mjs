import { Container, getContainer } from "@cloudflare/containers";

import { executeBatch } from "./d1-batch.mjs";
export { ContainerProxy } from "@cloudflare/containers";

import next from "../.open-next/worker.js";

// HTTP와 WebSocket 요청이 같은 컨테이너의 방 상태를 공유한다.
const containerName = "game";
const apiPrefix = "/api";

export class GameApi extends Container {
  defaultPort = 8000;
}

GameApi.outboundByHost = { "d1.internal": executeBatch };

export default {
  fetch(request, env, ctx) {
    const url = new URL(request.url);

    if (url.pathname === apiPrefix || url.pathname.startsWith(apiPrefix + "/")) {
      return getContainer(env.API, containerName).fetch(request);
    }

    if (url.pathname === "/ws" || url.pathname.startsWith("/ws/")) {
      return getContainer(env.API, containerName).fetch(request);
    }

    return next.fetch(request, env, ctx);
  },
};
