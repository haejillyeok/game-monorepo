import { Configuration, RoomsApi, UsersApi } from "./generated";

export { RoomErrorCode, UserErrorCode, type ChatMessage, type ChatSend, type RoomSnapshot, type RoomSummary, type UserResponse } from "./generated";
export { roomListLimit } from "./generated/roomList";
export { roomSocket } from "./generated/socket";

export class ApiError extends Error {
  constructor(readonly status: number, readonly code: string | undefined, message: string) {
    super(message);
  }
}

const configuration = new Configuration({
  basePath: "",
  credentials: "same-origin",
  middleware: [{
    async pre({ url, init }) {
      const timeout = AbortSignal.timeout(12_000);
      const signal = init.signal ? AbortSignal.any([init.signal, timeout]) : timeout;
      return { url, init: { ...init, cache: "no-store", signal } };
    },
    async post({ response }) {
      if (response.ok) return;

      const body = await response.json().catch(() => null);
      const error = body?.error;
      const code = typeof error?.code === "string" ? error.code : undefined;
      const message = typeof error?.detail === "string" ? error.detail : "요청을 처리할 수 없습니다.";
      throw new ApiError(response.status, code, message);
    },
  }],
});

export const usersApi = new UsersApi(configuration);
export const roomsApi = new RoomsApi(configuration);
