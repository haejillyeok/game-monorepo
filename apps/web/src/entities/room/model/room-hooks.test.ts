// @vitest-environment jsdom
import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { roomListLimit } from "../../../shared/api";
import { useRoomConnection } from "./use-room-connection";
import { useRoomList } from "./use-room-list";

const room = {
  id: "room-1", name: "본관", status: "playing", is_private: false,
  game: { game_type: "word_chain", match_id: "match-1", state: {
    finished: false, turn: 0, round: 1, current: 0, deadline: 123, remaining_ms: 8000, message: "", words: [],
    players: [{ role: "쥐", member: 0, score: 0, rank: 1 }],
  } },
  members: [{ public_id: "토끼#123456", display_name: "토끼", tag: "123456", ready: false, is_host: true }],
};
const summary = { ...room, member_count: 1, joined: true };
const request = vi.fn();
const sockets: Socket[] = [];

class Socket {
  onmessage?: (event: { data: string }) => void;
  onclose?: (event: { code: number }) => void;
  send = vi.fn();
  close = vi.fn();

  constructor(readonly url: URL) {
    sockets.push(this);
  }
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal("fetch", request);
  vi.stubGlobal("WebSocket", Socket);
  request.mockImplementation(async () => Response.json({ data: room }));
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  request.mockReset();
  sockets.length = 0;
});

async function tick(ms = 0) {
  await act(async () => { await vi.advanceTimersByTimeAsync(ms); });
}

test("새 검색 시 이전 요청을 취소하고 늦은 응답을 무시한다", async () => {
  const first = Promise.withResolvers<Response>();
  request.mockReturnValueOnce(first.promise).mockResolvedValueOnce(Response.json({ data: [summary] }));
  const expire = vi.fn();
  const { result } = renderHook(() => useRoomList(expire));
  act(() => result.current.search(" 본관 "));
  await tick();
  expect(request.mock.calls[0][1].signal.aborted).toBe(true);
  const [url, init] = request.mock.calls[1];
  const search = new URL(url, location.href);
  expect(search.pathname).toBe("/api/v1/rooms");
  expect(Object.fromEntries(search.searchParams)).toEqual({
    q: "본관", include_playing: "true", limit: String(roomListLimit.default), offset: "0",
  });
  expect(init).toMatchObject({ method: "GET", cache: "no-store", credentials: "same-origin" });
  first.resolve(Response.json({ data: [] }));
  await tick();
  expect(result.current.rooms).toEqual([summary]);
});

test("객실 목록의 다음 페이지는 서버가 지정한 기본 조회 수만큼 건너뛴다", async () => {
  const items = Array.from({ length: roomListLimit.default }, (_, i) => ({ ...summary, id: String(i) }));
  request.mockImplementation(async () => Response.json({ data: items }));
  const expire = vi.fn();
  const { result } = renderHook(() => useRoomList(expire));
  await tick();
  expect(result.current.more).toBe(true);
  act(() => result.current.loadMore());
  await tick();
  const next = new URL(request.mock.calls.at(-1)![0], location.href);
  expect(next.searchParams.get("offset")).toBe(String(roomListLimit.default));
});

test("목록 자동 갱신은 숨긴 탭에서 멈추고 돌아오면 즉시 실행된다", async () => {
  request.mockImplementation(async () => Response.json({ data: [] }));
  const hidden = vi.spyOn(document, "hidden", "get").mockReturnValue(false);
  const expire = vi.fn();
  renderHook(() => useRoomList(expire));
  await tick(5000);
  expect(request).toHaveBeenCalledTimes(2);
  hidden.mockReturnValue(true);
  document.dispatchEvent(new Event("visibilitychange"));
  await tick(10000);
  expect(request).toHaveBeenCalledTimes(2);
  hidden.mockReturnValue(false);
  document.dispatchEvent(new Event("visibilitychange"));
  await tick();
  expect(request).toHaveBeenCalledTimes(3);
});

test("참가자 확인 후 최신 객실 상태를 받고 연결 해제 시 소켓을 닫는다", async () => {
  const { result, unmount } = renderHook(() => useRoomConnection(room.id));
  await tick();
  const socket = sockets[0];
  expect(socket.url.pathname).toBe("/api/v1/rooms/room-1/ws");
  socket.onmessage?.({ data: "ping" });
  expect(socket.send).toHaveBeenCalledWith("pong");
  act(() => socket.onmessage?.({ data: JSON.stringify({ type: "room.snapshot", data: room }) }));
  expect(result.current.state).toBe("online");
  expect(result.current.room?.game).toEqual(room.game);
  unmount();
  expect(socket.close).toHaveBeenCalledOnce();
});

test("다른 객실의 상태를 받으면 화면에 반영하지 않고 연결을 닫는다", async () => {
  const { result } = renderHook(() => useRoomConnection(room.id));
  await tick();
  const message = { type: "room.snapshot", data: { ...room, id: "room-2" } };
  act(() => sockets[0].onmessage?.({ data: JSON.stringify(message) }));
  expect(sockets[0].close).toHaveBeenCalledWith(4001, "Invalid room event");
  expect(result.current.room?.id).toBe(room.id);
});

test.each([
  [1000, 409, "ROOM_NOT_MEMBER", "left"],
  [1008, 401, "USER_SESSION_REQUIRED", "expired"],
  [1006, 404, "ROOM_NOT_FOUND", "left"],
] as const)("종료 코드 %i 수신 후 참가 상태를 재확인한다", async (code, status, error, expected) => {
  const { result } = renderHook(() => useRoomConnection(room.id));
  await tick();
  request.mockResolvedValueOnce(Response.json({ error: { code: error } }, { status }));
  act(() => sockets[0].onclose?.({ code }));
  await tick(400);
  expect(result.current.state).toBe(expected);
  expect(sockets).toHaveLength(1);
});

test("네트워크 단절은 10초 유예 안에 자동 재접속한다", async () => {
  const { result } = renderHook(() => useRoomConnection(room.id));
  await tick();
  act(() => sockets[0].onclose?.({ code: 1006 }));
  await tick(300);
  expect(sockets).toHaveLength(2);
  act(() => sockets[1].onmessage?.({ data: JSON.stringify({ type: "room.snapshot", data: room }) }));
  expect(result.current.state).toBe("online");
});

test("서버 오류가 반복되면 두 번만 재시도한다", async () => {
  const { result } = renderHook(() => useRoomConnection(room.id));
  await tick();
  for (const delay of [300, 700, 5000]) {
    act(() => sockets.at(-1)?.onclose?.({ code: 1011 }));
    await tick(delay);
  }
  expect(sockets).toHaveLength(3);
  expect(result.current.state).toBe("offline");
});

test("통신 장애로 재시도한 횟수는 연속 서버 오류에 포함하지 않는다", async () => {
  const { result } = renderHook(() => useRoomConnection(room.id));
  await tick();
  for (const [code, delay] of [[1011, 300], [1006, 700], [1011, 1500], [1011, 2500]]) {
    act(() => sockets.at(-1)?.onclose?.({ code }));
    await tick(delay);
  }
  expect(sockets).toHaveLength(5);
  act(() => sockets.at(-1)?.onmessage?.({ data: JSON.stringify({ type: "room.snapshot", data: room }) }));
  expect(result.current.state).toBe("online");
});

test.each([null, { ...room.game, match_id: "" }, { ...room.game, state: [] }])(
  "잘못된 판 상태를 수신하면 현재 화면을 유지하고 소켓을 닫는다 (%#)",
  async game => {
    const { result } = renderHook(() => useRoomConnection(room.id));
    await tick();
    const message = { type: "room.snapshot", data: { ...room, game } };
    act(() => sockets[0].onmessage?.({ data: JSON.stringify(message) }));
    expect(sockets[0].close).toHaveBeenCalledWith(4001, "Invalid room event");
    expect(result.current.room?.game).toEqual(room.game);
  },
);

test("직접 퇴장하면 소켓이 먼저 닫혀도 객실을 다시 조회하지 않는다", async () => {
  const { result } = renderHook(() => useRoomConnection(room.id));
  await tick();
  const leave = Promise.withResolvers<Response>();
  request.mockReturnValueOnce(leave.promise);

  act(() => {
    void result.current.leave();
    void result.current.leave();
    sockets[0].onclose?.({ code: 1000 });
  });
  await tick();
  expect(result.current.leaving).toBe(true);
  expect(request).toHaveBeenCalledTimes(2);

  leave.resolve(new Response(null, { status: 204 }));
  await tick(5000);
  expect(result.current.state).toBe("left");
  expect(request).toHaveBeenCalledTimes(2);
});

test("소켓이 끊긴 뒤 퇴장 응답까지 유실되면 참가 여부를 확인한다", async () => {
  const { result } = renderHook(() => useRoomConnection(room.id));
  await tick();
  request.mockRejectedValueOnce(new TypeError("연결 끊김"));

  act(() => {
    void result.current.leave();
    sockets[0].onclose?.({ code: 1000 });
  });
  await tick();
  expect(result.current.leaving).toBe(false);
  expect(request).toHaveBeenLastCalledWith("/api/v1/rooms/room-1", expect.objectContaining({ method: "GET" }));
  expect(sockets).toHaveLength(2);
});
