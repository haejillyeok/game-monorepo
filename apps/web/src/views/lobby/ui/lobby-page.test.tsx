// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { QueryProvider } from "../../../shared/api/query-provider";
import { LobbyPage } from "./lobby-page";

// jsdom은 네이티브 대화상자 열기와 닫기를 지원하지 않는다.
HTMLDialogElement.prototype.showModal = function () { this.open = true; };
HTMLDialogElement.prototype.close = function () { this.open = false; };

const room = { id: "room-1", name: "동쪽 별관", status: "waiting", member_count: 1, is_private: false, joined: false };
const guest = { publicId: "토끼#123456" };

function setup(items = [room]) {
  const request = vi.fn().mockResolvedValueOnce(Response.json({ data: items }));
  vi.stubGlobal("fetch", request);
  const onEnter = vi.fn();
  render(<LobbyPage guest={guest} onEnter={onEnter} onExpired={vi.fn()} />, { wrapper: QueryProvider });
  return { request, onEnter };
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("진행 중이거나 가득 찬 방도 기존 참가자는 재입장 요청 없이 복귀한다", async () => {
  const { request, onEnter } = setup([{ ...room, joined: true, status: "playing", member_count: 4 }]);
  fireEvent.click(await screen.findByRole("button", { name: "동쪽 별관 복귀" }));
  expect(request).toHaveBeenCalledTimes(1);
  expect(onEnter).toHaveBeenCalledWith(room.id);
});

test.each([
  ["playing", 2, "놀이 중", "지금은 입장할 수 없습니다."],
  ["waiting", 4, "만실", "객실에 빈자리가 없습니다."],
] as const)("신규 참가자에게 %s 객실의 입장 제한을 알린다", async (status, count, label, message) => {
  const { request } = setup([{ ...room, status, member_count: count }]);
  fireEvent.click(await screen.findByRole("button", { name: room.name + " " + label }));
  expect(screen.getByRole("status").textContent).toBe(message);
  expect(request).toHaveBeenCalledTimes(1);
});

test("공개 객실은 바로 입장한다", async () => {
  const { request, onEnter } = setup();
  request.mockResolvedValueOnce(new Response(null, { status: 204 }));
  fireEvent.click(await screen.findByRole("button", { name: "동쪽 별관 입장" }));
  await waitFor(() => expect(onEnter).toHaveBeenCalledWith(room.id));
  expect(request.mock.calls[1][0]).toBe("/api/v1/rooms/room-1/join");
});

test("비공개 객실은 비밀번호 오류 후 다시 시도할 수 있다", async () => {
  const { request, onEnter } = setup([{ ...room, is_private: true }]);
  request.mockResolvedValueOnce(Response.json({ error: { code: "ROOM_INVALID_PASSWORD", detail: "암호 오류" } }, { status: 422 }))
    .mockResolvedValueOnce(new Response(null, { status: 204 }));
  fireEvent.click(await screen.findByRole("button", { name: "동쪽 별관 입장" }));
  const input = screen.getByLabelText("비밀번호");
  fireEvent.change(input, { target: { value: "0011" } });
  fireEvent.click(screen.getByRole("button", { name: "입장" }));
  expect((await screen.findByRole("alert")).textContent).toBe("암호 오류");
  fireEvent.change(input, { target: { value: "0022" } });
  fireEvent.click(screen.getByRole("button", { name: "입장" }));
  await waitFor(() => expect(onEnter).toHaveBeenCalledWith(room.id));
  expect(JSON.parse(request.mock.calls[2][1].body)).toEqual({ password: "0022" });
});

test("예약 응답 대기 중 중복 제출을 막는다", async () => {
  const { request } = setup([]);
  request.mockReturnValueOnce(new Promise(() => {}));
  await screen.findByText("현재 입장 가능한 객실이 없습니다.");
  fireEvent.click(screen.getByRole("button", { name: "객실 예약" }));
  fireEvent.change(screen.getByLabelText("객실 이름"), { target: { value: "동쪽" } });
  const form = screen.getByRole("button", { name: "예약 완료" }).closest("form")!;
  fireEvent.submit(form);
  fireEvent.submit(form);
  await waitFor(() => expect(request).toHaveBeenCalledTimes(2));
  expect(request).toHaveBeenLastCalledWith("/api/v1/rooms", expect.objectContaining({
    method: "POST",
    body: JSON.stringify({ name: "동쪽" }),
  }));
});

test("빠른 입장 응답에 유효한 객실 번호가 없으면 화면을 유지한다", async () => {
  const { request, onEnter } = setup([]);
  request.mockResolvedValueOnce(Response.json({ data: {} }));
  await screen.findByText("현재 입장 가능한 객실이 없습니다.");
  fireEvent.click(screen.getByRole("button", { name: "빠른 입장" }));
  await screen.findByText(/객실에 연결하지 못했어요/);
  expect(onEnter).not.toHaveBeenCalled();
});

test("초대받은 객실을 검색하고 비공개 입장 절차를 유지한다", async () => {
  const request = vi.fn().mockResolvedValueOnce(Response.json({ data: [{ ...room, is_private: true }] }));
  vi.stubGlobal("fetch", request);
  render(<LobbyPage guest={guest} invite={room.id} onEnter={vi.fn()} onExpired={vi.fn()} />, { wrapper: QueryProvider });
  fireEvent.click(await screen.findByRole("button", { name: "동쪽 별관 입장" }));
  expect(request.mock.calls[0][0]).toContain("q=room-1");
  expect(screen.getByLabelText("비밀번호")).toBeTruthy();
  expect(request).toHaveBeenCalledTimes(1);
});

test("초대된 객실이 사라지면 이름이 검색된 다른 객실은 표시하지 않는다", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => Response.json({ data: [{ ...room, id: "other", name: room.id }] })));
  render(<LobbyPage guest={guest} invite={room.id} onEnter={vi.fn()} onExpired={vi.fn()} />, { wrapper: QueryProvider });
  await screen.findByText("초대받은 객실을 찾을 수 없어요.");
  expect(screen.queryByRole("button", { name: "room-1 입장" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "찾기" }));
  await screen.findByRole("button", { name: "room-1 입장" });
});
