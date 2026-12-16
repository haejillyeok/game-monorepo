import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, expect, test, vi } from "vitest";
import { enterLobby } from "./guest";
import Home from "./page";

afterEach(() => vi.unstubAllGlobals());

test("첫 화면은 입장 요청 없이 호텔과 입장 버튼을 표시한다", () => {
  const request = vi.fn();
  vi.stubGlobal("fetch", request);
  const html = renderToStaticMarkup(<Home />);

  expect(html).toContain('alt="호텔 해질녘"');
  expect(html).toMatch(/<button[^>]*>.*alt="바로 입장"/);
  expect(request).not.toHaveBeenCalled();
});

const guest = { data: { public_id: "졸린 토끼#A1B2C3" } };

test("기존 게스트는 그대로 입장한다", async () => {
  const request = vi.fn().mockResolvedValue(Response.json(guest));
  vi.stubGlobal("fetch", request);

  await expect(enterLobby()).resolves.toBe(guest.data.public_id);
  expect(request).toHaveBeenCalledExactlyOnceWith("/api/v1/users/me", expect.anything());
});

test("인증 실패 시 게스트를 한 번 생성한다", async () => {
  const request = vi.fn()
    .mockResolvedValueOnce(new Response(null, { status: 401 }))
    .mockResolvedValueOnce(Response.json(guest, { status: 201 }));
  vi.stubGlobal("fetch", request);

  await expect(enterLobby()).resolves.toBe(guest.data.public_id);
  expect(request).toHaveBeenCalledTimes(2);
  expect(request).toHaveBeenLastCalledWith("/api/v1/users", expect.objectContaining({ method: "POST" }));
});

test("조회 장애가 발생하면 게스트를 만들지 않는다", async () => {
  const request = vi.fn().mockResolvedValue(new Response(null, { status: 500 }));
  vi.stubGlobal("fetch", request);

  await expect(enterLobby()).rejects.toThrow();
  expect(request).toHaveBeenCalledTimes(1);
});
