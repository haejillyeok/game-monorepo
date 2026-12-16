// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import Home from "./page";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const guest = { data: { public_id: "졸린 토끼#A1B2C3" } };

test("입장 전에는 요청하지 않고 응답을 기다리는 동안 중복 클릭을 막는다", async () => {
  const lookup = Promise.withResolvers<Response>();
  const request = vi.fn().mockReturnValueOnce(lookup.promise).mockResolvedValue(Response.json({ data: [] }));
  vi.stubGlobal("fetch", request);
  render(<Home />);

  expect(screen.getByRole("heading", { name: "호텔 해질녘" })).toBeTruthy();
  expect(request).not.toHaveBeenCalled();

  fireEvent.click(screen.getByRole("button", { name: "바로 입장" }));
  const pending = screen.getByRole("button", { name: "입장 중" });
  expect(pending.hasAttribute("disabled")).toBe(true);
  fireEvent.click(pending);
  expect(request).toHaveBeenCalledTimes(1);

  lookup.resolve(Response.json(guest));
  await screen.findByRole("heading", { name: "로비" });
  expect(screen.getByText(guest.data.public_id)).toBeTruthy();
});

test("생성이 실패하면 오류를 알리고 재시도할 때 세션부터 다시 확인한다", async () => {
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json({ error: { code: "USER_SESSION_REQUIRED" } }, { status: 401 }))
    .mockRejectedValueOnce(new TypeError("연결 끊김"))
    .mockResolvedValueOnce(Response.json(guest))
    .mockResolvedValueOnce(Response.json({ data: [] }));
  vi.stubGlobal("fetch", request);
  render(<Home />);

  fireEvent.click(screen.getByRole("button", { name: "바로 입장" }));
  await screen.findByRole("alert");
  fireEvent.click(screen.getByRole("button", { name: "바로 입장" }));

  await screen.findByRole("heading", { name: "로비" });
  expect(screen.queryByRole("alert")).toBeNull();
  expect(request.mock.calls.map(([url]) => url)).toEqual([
    "/api/v1/users/me", "/api/v1/users", "/api/v1/users/me", expect.stringMatching(/^\/api\/v1\/rooms\?/),
  ]);
});
