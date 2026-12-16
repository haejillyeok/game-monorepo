import { afterEach, expect, test, vi } from "vitest";
import { enterLobby } from "./enter-lobby";

afterEach(() => vi.unstubAllGlobals());

const guest = { data: { public_id: "졸린 토끼#A1B2C3" } };

test("기존 게스트는 그대로 입장한다", async () => {
  const request = vi.fn().mockResolvedValue(Response.json(guest));
  vi.stubGlobal("fetch", request);

  await expect(enterLobby()).resolves.toEqual({ publicId: guest.data.public_id });
  expect(request).toHaveBeenCalledExactlyOnceWith("/api/v1/users/me", expect.objectContaining({
    method: "GET", cache: "no-store", credentials: "same-origin",
  }));
});

test("세션이 필요하다는 401 응답에만 게스트를 한 번 생성한다", async () => {
  const request = vi.fn()
    .mockResolvedValueOnce(Response.json({ error: { code: "USER_SESSION_REQUIRED" } }, { status: 401 }))
    .mockResolvedValueOnce(Response.json(guest, { status: 201 }));
  vi.stubGlobal("fetch", request);

  await expect(enterLobby()).resolves.toEqual({ publicId: guest.data.public_id });
  expect(request).toHaveBeenCalledTimes(2);
  expect(request).toHaveBeenLastCalledWith("/api/v1/users", expect.objectContaining({ method: "POST" }));
});

test.each([
  [401, { error: { code: "OTHER" } }],
  [401, {}],
  [500, { error: { code: "USER_SESSION_REQUIRED" } }],
  [200, { data: { public_id: " " } }],
] as const)("조회 응답이 유효하지 않으면 생성하지 않는다 (%i, %j)", async (status, body) => {
  const request = vi.fn().mockResolvedValue(Response.json(body, { status }));
  vi.stubGlobal("fetch", request);

  await expect(enterLobby()).rejects.toThrow();
  expect(request).toHaveBeenCalledTimes(1);
});
