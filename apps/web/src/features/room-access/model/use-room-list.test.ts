// @vitest-environment jsdom
import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { roomListLimit } from "../../../shared/api";
import { QueryProvider } from "../../../shared/api/query-provider";
import { useRoomList } from "./use-room-list";

const summary = {
  id: "room-1", name: "본관", status: "playing", member_count: 1, joined: true, is_private: false,
};
const request = vi.fn();

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal("fetch", request);
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  request.mockReset();
});

async function tick(ms = 0) {
  await act(async () => { await vi.advanceTimersByTimeAsync(ms); });
}

test("새 검색 시 이전 요청을 취소하고 늦은 응답을 무시한다", async () => {
  const first = Promise.withResolvers<Response>();
  request.mockReturnValueOnce(first.promise).mockResolvedValueOnce(Response.json({ data: [summary] }));
  const expire = vi.fn();
  const { result } = renderHook(() => useRoomList(expire), { wrapper: QueryProvider });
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
  const { result } = renderHook(() => useRoomList(expire), { wrapper: QueryProvider });
  await tick();
  expect(result.current.more).toBe(true);
  act(() => result.current.loadMore());
  await tick();
  expect(request).toHaveBeenCalledTimes(2);
  expect(result.current.rooms).toHaveLength(items.length);
  const next = new URL(request.mock.calls.at(-1)![0], location.href);
  expect(next.searchParams.get("offset")).toBe(String(roomListLimit.default));
});

test("목록 자동 갱신은 숨긴 탭에서 멈추고 돌아오면 즉시 실행된다", async () => {
  request.mockImplementation(async () => Response.json({ data: [] }));
  const hidden = vi.spyOn(document, "hidden", "get").mockReturnValue(false);
  const expire = vi.fn();
  renderHook(() => useRoomList(expire), { wrapper: QueryProvider });
  await tick(5000);
  expect(request).toHaveBeenCalledTimes(2);
  hidden.mockReturnValue(true);
  act(() => { document.dispatchEvent(new Event("visibilitychange")); });
  await tick(10000);
  expect(request).toHaveBeenCalledTimes(2);
  hidden.mockReturnValue(false);
  act(() => { document.dispatchEvent(new Event("visibilitychange")); });
  await tick();
  expect(request).toHaveBeenCalledTimes(3);
});

test("탭을 숨기면 진행 중인 조회를 취소하고 복귀할 때 한 번만 요청한다", async () => {
  const hidden = vi.spyOn(document, "hidden", "get").mockReturnValue(false);
  request.mockReturnValueOnce(new Promise(() => {}))
    .mockResolvedValueOnce(Response.json({ data: [summary] }));
  const expire = vi.fn();
  const { result } = renderHook(() => useRoomList(expire), { wrapper: QueryProvider });

  hidden.mockReturnValue(true);
  act(() => { document.dispatchEvent(new Event("visibilitychange")); });
  await tick(6000);
  expect(request.mock.calls[0][1].signal.aborted).toBe(true);
  expect(request).toHaveBeenCalledTimes(1);

  hidden.mockReturnValue(false);
  act(() => { document.dispatchEvent(new Event("visibilitychange")); });
  await tick();
  expect(request).toHaveBeenCalledTimes(2);
  expect(result.current.rooms).toEqual([summary]);
});

test("더 보기에 실패하면 기존 객실을 유지하고 다음 페이지만 재시도한다", async () => {
  const items = Array.from({ length: roomListLimit.default }, (_, i) => ({ ...summary, id: String(i) }));
  request.mockResolvedValueOnce(Response.json({ data: items }))
    .mockRejectedValueOnce(new TypeError("연결 끊김"))
    .mockResolvedValueOnce(Response.json({ data: [summary] }));
  const expire = vi.fn();
  const { result } = renderHook(() => useRoomList(expire), { wrapper: QueryProvider });
  await tick();
  act(() => result.current.loadMore());
  await tick();
  expect(result.current.failed).toBe(true);
  expect(result.current.rooms).toEqual(items);

  act(() => result.current.retry());
  await tick();
  expect(request).toHaveBeenCalledTimes(3);
  expect(request.mock.calls[2][0]).toBe(request.mock.calls[1][0]);
  expect(result.current.rooms).toEqual([...items, summary]);
  expect(result.current.more).toBe(false);
});

test("목록 조회에서 인증이 만료되면 즉시 알리고 재시도하지 않는다", async () => {
  request.mockResolvedValueOnce(Response.json({ error: { code: "USER_SESSION_REQUIRED" } }, { status: 401 }));
  const expire = vi.fn();
  renderHook(() => useRoomList(expire), { wrapper: QueryProvider });
  await tick();
  expect(expire).toHaveBeenCalledOnce();
  await tick(6000);
  expect(request).toHaveBeenCalledOnce();
});

test("목록 자동 갱신 중에도 더 보기를 누르면 다음 페이지를 불러온다", async () => {
  const items = Array.from({ length: roomListLimit.default }, (_, i) => ({ ...summary, id: String(i) }));
  request.mockResolvedValueOnce(Response.json({ data: items }))
    .mockReturnValueOnce(new Promise(() => {}))
    .mockResolvedValueOnce(Response.json({ data: [summary] }));
  const expire = vi.fn();
  const { result } = renderHook(() => useRoomList(expire), { wrapper: QueryProvider });
  await tick(5001);
  act(() => result.current.loadMore());
  await tick();
  expect(request.mock.calls[1][1].signal.aborted).toBe(true);
  expect(result.current.rooms).toEqual([...items, summary]);
});
