// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import Lobby from "./page";

const router = vi.hoisted(() => ({ replace: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

afterEach(() => {
  cleanup();
  router.replace.mockClear();
  vi.unstubAllGlobals();
});

test("세션이 없으면 게스트를 만들거나 객실을 조회하지 않고 진입 화면으로 돌아간다", async () => {
  const request = vi.fn().mockResolvedValueOnce(
    Response.json({ error: { code: "USER_SESSION_REQUIRED" } }, { status: 401 }),
  );
  vi.stubGlobal("fetch", request);
  render(<Lobby />);

  await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/"));
  expect(request).toHaveBeenCalledExactlyOnceWith("/api/v1/users/me", expect.objectContaining({ method: "GET" }));
});

test("본인 조회 실패 후 화면을 새로 고치지 않고 재시도할 수 있다", async () => {
  const request = vi.fn()
    .mockRejectedValueOnce(new TypeError("연결 끊김"))
    .mockResolvedValueOnce(Response.json({ data: { public_id: "토끼#123456" } }))
    .mockResolvedValueOnce(Response.json({ data: [] }));
  vi.stubGlobal("fetch", request);
  render(<Lobby />);

  fireEvent.click(await screen.findByRole("button", { name: "연결 실패. 다시 시도" }));
  await screen.findByText("현재 입장 가능한 객실이 없습니다.");
  expect(request.mock.calls.map(([url]) => url.split("?")[0])).toEqual([
    "/api/v1/users/me", "/api/v1/users/me", "/api/v1/rooms",
  ]);
  expect(router.replace).not.toHaveBeenCalled();
});
