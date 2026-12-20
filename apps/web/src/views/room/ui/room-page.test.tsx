// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { RoomPage } from "./room-page";

const host = { public_id: "토끼#123456", display_name: "토끼", tag: "123456", is_host: true, ready: false };
const guest = { public_id: "용#654321", display_name: "용", tag: "654321", is_host: false, ready: false };
const room = { id: "r1", name: "별관", status: "waiting", members: [host, guest], game: null, is_private: true };

HTMLDialogElement.prototype.showModal = function () { this.open = true; };
HTMLDialogElement.prototype.close = function () { this.open = false; };

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function setup(player: typeof guest) {
  const request = vi.fn(async (url: string, init: RequestInit) => {
    if (init.method !== "GET") return new Response(null, { status: 204 });
    return Response.json({ data: url.endsWith("/me") ? player : room });
  });
  let socket: WebSocket | undefined;
  vi.stubGlobal("fetch", request);
  const send = vi.fn();
  vi.stubGlobal("WebSocket", class {
    static OPEN = 1;
    readyState = 1;
    send = send;
    constructor() { socket = this as unknown as WebSocket; }
    close() {}
  });

  render(<RoomPage id="r1" onLeave={vi.fn()} onExpired={vi.fn()} />);
  await waitFor(() => expect(socket?.onmessage).toBeTruthy());
  function update(data: unknown) {
    act(() => socket!.onmessage!(new MessageEvent("message", { data: JSON.stringify({ type: "room.snapshot", data }) })));
  }
  update(room);
  await screen.findByText("나");
  async function reconnect() {
    const old = socket!;
    act(() => old.onclose!(new CloseEvent("close", { code: 1000 })));
    await waitFor(() => expect(socket).not.toBe(old));
    update(room);
  }
  function chat(data: unknown) {
    act(() => socket!.onmessage!(new MessageEvent("message", { data: JSON.stringify({ type: "room.chat", data }) })));
  }
  function result(request_id: number, code: string) {
    const data = JSON.stringify({ type: "chat.result", request_id, code });
    act(() => socket!.onmessage!(new MessageEvent("message", { data })));
  }
  return { request, update, reconnect, chat, result, send };
}

test("손님은 서버가 준비를 확인한 뒤 취소할 수 있다", async () => {
  const { request, update } = await setup(guest);
  expect(screen.queryByText("놀이 시작")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "준비 완료" }));
  await waitFor(() => expect(request).toHaveBeenCalledWith("/api/v1/rooms/r1/ready",
    expect.objectContaining({ method: "PUT", body: '{"ready":true}' })));
  update({ ...room, name: "새 이름" });
  expect((screen.getByRole("button", { name: "준비 완료" }) as HTMLButtonElement).disabled).toBe(true);
  update({ ...room, members: [host, { ...guest, ready: true }] });
  fireEvent.click(screen.getByRole("button", { name: "놀이 준비 취소" }));
  await waitFor(() => expect(request.mock.calls.at(-1)?.[1].body).toBe('{"ready":false}'));
});

test("방장은 모두 준비하면 시작하고 진행과 종료를 실시간으로 확인한다", async () => {
  const { request, update } = await setup(host);
  const start = screen.getByText("놀이 시작") as HTMLButtonElement;
  expect(start.disabled).toBe(true);
  update({ ...room, members: [host] });
  expect(start.disabled).toBe(true);
  update({ ...room, members: [host, { ...guest, ready: true }] });
  fireEvent.click(start);
  await waitFor(() => expect(request).toHaveBeenCalledWith("/api/v1/rooms/r1/start", expect.objectContaining({ method: "POST" })));
  expect(start.disabled).toBe(true);
  const players = [{ role: "쥐", member: 0, score: 0, rank: 1 }, { role: "소", member: 1, score: 0, rank: 1 }];
  const state = { finished: false, round: 1, turn: 0, deadline: Date.now() / 1000 + 10, remaining_ms: 10000, current: 0, players, words: [], message: "" };
  const game = { game_type: "word_chain", match_id: "m", state };
  update({ ...room, status: "playing", game });
  expect(screen.queryByText("놀이 시작")).toBeNull();
  expect(screen.getByText("놀이 중")).toBeTruthy();
  const input = screen.getByLabelText("끝말잇기 단어") as HTMLInputElement;
  fireEvent.change(input, { target: { value: "사과" } });
  fireEvent.click(screen.getByText("제출"));
  await waitFor(() => expect(request).toHaveBeenCalledWith("/api/v1/rooms/r1/words",
    expect.objectContaining({ method: "POST" })));
  expect(JSON.parse(String(request.mock.calls.at(-1)?.[1].body))).toMatchObject({ word: "사과", turn: 0, match_id: "m" });
  update({ ...room, status: "playing", game: { ...game, state: { ...state, turn: 1, current: 1, words: ["사과"] } } });
  expect((screen.getByLabelText("끝말잇기 단어") as HTMLInputElement).disabled).toBe(true);
  expect(screen.getByRole("heading", { name: "사과" })).toBeTruthy();
  update({ ...room, status: "playing", game: { ...game, state: {
    ...state, turn: 2, words: ["재능", "능력"], starting_letters: ["력", "역"],
  } } });
  expect(screen.getByText("‘력’ 또는 ‘역’")).toBeTruthy();
  update({ ...room, status: "finished", game: { ...game, state: {
    ...state, round: 8, turn: 16, finished: true, current: null, deadline: null,
  } } });
  expect(screen.getByText("공동 우승")).toBeTruthy();
  expect(screen.queryByText("제출")).toBeNull();
  expect(screen.getByText("놀이 종료")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "재대결" }));
  await waitFor(() => expect(request).toHaveBeenCalledWith("/api/v1/rooms/r1/rematch",
    expect.objectContaining({ method: "POST", body: JSON.stringify({ match_id: "m" }) })));
  update(room);
  expect(screen.queryByText("공동 우승")).toBeNull();
  expect((screen.getByText("놀이 시작") as HTMLButtonElement).disabled).toBe(true);
});

test("비공개 객실 이름만 바꾸면 비밀번호를 보내지 않는다", async () => {
  const { request } = await setup(host);
  fireEvent.click(screen.getByRole("button", { name: "객실 설정" }));
  fireEvent.change(screen.getByLabelText("객실 이름"), { target: { value: "본관" } });
  fireEvent.click(screen.getByText("저장"));
  await waitFor(() => expect(request).toHaveBeenCalledWith("/api/v1/rooms/r1",
    expect.objectContaining({ method: "PATCH", body: '{"name":"본관"}' })));
});

test("초대 링크에는 객실 번호만 포함한다", async () => {
  const writeText = vi.fn().mockResolvedValue(undefined);
  vi.stubGlobal("navigator", { clipboard: { writeText } });
  await setup(guest);
  fireEvent.click(screen.getAllByText("초대하기")[0]);
  expect(await screen.findByText("초대 링크가 복사되었습니다.")).toBeTruthy();
  expect(writeText).toHaveBeenCalledWith(location.origin + "/?invite=r1");
});

test("설정 창을 연 뒤 다른 탭에서 비공개로 바꿔도 이름만 저장한다", async () => {
  const { request, update } = await setup(host);
  update({ ...room, is_private: false });
  fireEvent.click(screen.getByRole("button", { name: "객실 설정" }));
  fireEvent.change(screen.getByLabelText("객실 이름"), { target: { value: "본관" } });
  update(room);
  fireEvent.click(screen.getByText("저장"));
  await waitFor(() => expect(request.mock.calls.at(-1)?.[1].body).toBe('{"name":"본관"}'));
});

test("비밀번호만 해제할 때 다른 탭이 바꾼 이름을 덮어쓰지 않는다", async () => {
  const { request, update } = await setup(host);
  fireEvent.click(screen.getByRole("button", { name: "객실 설정" }));
  fireEvent.click(screen.getByLabelText("비공개 객실"));
  update({ ...room, name: "본관" });
  fireEvent.click(screen.getByText("저장"));
  await waitFor(() => expect(request.mock.calls.at(-1)?.[1].body).toBe('{"password":null}'));
});

test("손님이 방장을 위임받으면 준비 버튼이 사라진다", async () => {
  const { update } = await setup(guest);
  update({ ...room, members: [{ ...guest, is_host: true }] });
  expect(screen.queryByRole("button", { name: "준비 완료" })).toBeNull();
  expect(screen.getByRole("button", { name: "객실 설정" })).toBeTruthy();
});

test("재접속 중 본인 조회가 실패하면 조작을 막고 다음 연결에서 복구한다", async () => {
  const { request, reconnect } = await setup(guest);
  request.mockResolvedValueOnce(Response.json({ data: room })).mockRejectedValueOnce(new Error());
  await reconnect();
  await screen.findByText("내 참가 정보를 확인할 수 없어요.");
  expect(screen.queryByRole("button", { name: "준비 완료" })).toBeNull();
  await reconnect();
  await screen.findByRole("button", { name: "준비 완료" });
  expect(screen.queryByRole("alert")).toBeNull();
});

test("준비 응답 후 소켓 알림이 없으면 객실을 다시 조회한다", async () => {
  const { request } = await setup(guest);
  vi.useFakeTimers();
  try {
    fireEvent.click(screen.getByRole("button", { name: "준비 완료" }));
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    await act(async () => { await vi.advanceTimersByTimeAsync(3001); });
    expect(request.mock.calls.filter(([url, init]) => url === "/api/v1/rooms/r1" && init.method === "GET")).toHaveLength(2);
  } finally {
    vi.useRealTimers();
  }
});

test("채팅 입력 중에만 키보드 위 공간을 쓰고 브라우저가 화면을 올린 만큼 보정한다", async () => {
  const viewport = Object.assign(new EventTarget(), { height: innerHeight, offsetTop: 0, scale: 1 });
  vi.stubGlobal("visualViewport", viewport);
  await setup(guest);
  const frame = screen.getByRole("main").parentElement!;
  const input = screen.getByLabelText("객실 채팅");
  vi.spyOn(input, "getBoundingClientRect").mockReturnValue(new DOMRect(20, 560, 320, 44));
  input.focus();
  expect(frame.style.height).toBe("");

  viewport.height = 680;
  viewport.offsetTop = 12;
  viewport.dispatchEvent(new Event("resize"));
  expect(frame.style.height).toBe("");
  expect(frame.style.top).toBe("12px");

  viewport.height = 450;
  viewport.dispatchEvent(new Event("resize"));
  expect(frame.style.height).toBe("450px");
  viewport.offsetTop = 84;
  viewport.dispatchEvent(new Event("scroll"));
  expect(frame.style.top).toBe("84px");

  viewport.scale = 2;
  viewport.dispatchEvent(new Event("resize"));
  expect(frame.style.height).toBe("");
  viewport.scale = 1;
  viewport.dispatchEvent(new Event("resize"));
  expect(frame.style.height).toBe("450px");

  viewport.height = innerHeight;
  viewport.offsetTop = 0;
  viewport.dispatchEvent(new Event("resize"));
  expect(frame.style.height).toBe("");
  expect(frame.style.top).toBe("");
  expect(document.activeElement).toBe(input);
});

test("단어 입력을 마치면 화면 위치를 복원하고 객실 설정에는 적용하지 않는다", async () => {
  const viewport = Object.assign(new EventTarget(), { height: 370, offsetTop: 65, scale: 1 });
  vi.stubGlobal("visualViewport", viewport);
  const { update } = await setup(host);
  const frame = screen.getByRole("main").parentElement!;
  fireEvent.click(screen.getByRole("button", { name: "객실 설정" }));
  const name = screen.getByLabelText("객실 이름");
  vi.spyOn(name, "getBoundingClientRect").mockReturnValue(new DOMRect(20, 500, 320, 44));
  name.focus();
  expect(frame.style.height).toBe("");

  const players = [{ role: "쥐", member: 0, score: 0, rank: 1 }, { role: "소", member: 1, score: 0, rank: 1 }];
  const state = { finished: false, round: 1, turn: 0, deadline: 100, remaining_ms: 10000, current: 0, players, words: [], message: "" };
  update({ ...room, status: "playing", game: { game_type: "word_chain", match_id: "m", state } });
  const word = screen.getByLabelText("끝말잇기 단어");
  vi.spyOn(word, "getBoundingClientRect").mockReturnValue(new DOMRect(20, 600, 320, 56));
  word.focus();
  expect(frame.style.height).toBe("370px");
  expect(frame.style.top).toBe("65px");
  word.blur();
  expect(frame.style.height).toBe("");
  expect(frame.style.top).toBe("");
});

test("키보드로 대화 영역이 줄어도 마지막 대화를 따라가고 이전 대화를 읽을 때는 위치를 유지한다", async () => {
  let resize: () => void;
  vi.stubGlobal("ResizeObserver", class {
    constructor(callback: () => void) { resize = callback; }
    observe() {}
    disconnect() {}
  });
  await setup(guest);
  const log = screen.getByRole("log");
  Object.defineProperties(log, { scrollHeight: { value: 900 }, clientHeight: { value: 200 } });
  resize!();
  expect(log.scrollTop).toBe(700);

  log.scrollTop = 120;
  fireEvent.scroll(log);
  resize!();
  expect(log.scrollTop).toBe(120);
});

test("채팅은 수신한 본문만 표시하고 재접속하면 비운다", async () => {
  const { request, chat, reconnect, result, send } = await setup(guest);
  const input = screen.getByRole("textbox", { name: "객실 채팅" }) as HTMLInputElement;
  const button = screen.getByRole("button", { name: "전송" }) as HTMLButtonElement;
  fireEvent.change(input, { target: { value: "  " } });
  expect(button.disabled).toBe(true);
  fireEvent.change(input, { target: { value: "가".repeat(301) } });
  expect(button.disabled).toBe(true);
  fireEvent.change(input, { target: { value: " 안녕 " } });
  fireEvent.click(button);
  expect(send).toHaveBeenCalledWith(JSON.stringify({ type: "chat.send", request_id: 1, text: "안녕" }));
  expect(request.mock.calls.every(([, init]) => init.method === "GET")).toBe(true);
  result(2, "OK");
  expect(input.value).toBe(" 안녕 ");
  expect(button.disabled).toBe(true);
  result(1, "OK");
  await waitFor(() => expect(input.value).toBe(""));
  expect(screen.getByRole("log").textContent).toBe("");
  chat({ public_id: guest.public_id, text: "안녕" });
  chat({ public_id: host.public_id, text: "반가워" });
  expect(screen.getByRole("log").textContent).toBe("용: 안녕토끼: 반가워");
  await reconnect();
  expect(screen.getByRole("log").textContent).toBe("");
});

test("전송 실패 시 작성한 메시지를 보존한다", async () => {
  const { result } = await setup(host);
  const input = screen.getByRole("textbox", { name: "객실 채팅" }) as HTMLInputElement;
  fireEvent.change(input, { target: { value: "🌇".repeat(300) } });
  fireEvent.click(screen.getByRole("button", { name: "전송" }));
  result(1, "RATE_LIMITED");
  await screen.findByText("잠시 후 다시 보내 주세요.");
  expect(input.value).toBe("🌇".repeat(300));
});

test("전송 응답과 재연결은 다음 메시지 초안을 지우지 않는다", async () => {
  const { result, reconnect } = await setup(host);
  const input = screen.getByRole("textbox", { name: "객실 채팅" });
  fireEvent.change(input, { target: { value: "첫 메시지" } });
  fireEvent.click(screen.getByRole("button", { name: "전송" }));
  fireEvent.change(input, { target: { value: "두 번째" } });
  result(1, "OK");
  await waitFor(() => expect((screen.getByRole("button", { name: "전송" }) as HTMLButtonElement).disabled).toBe(false));
  fireEvent.click(screen.getByRole("button", { name: "전송" }));
  await reconnect();
  await screen.findByText("나");
  expect((screen.getByRole("textbox", { name: "객실 채팅" }) as HTMLInputElement).value).toBe("두 번째");
});

test("재접속 후 게스트가 달라지면 이전 사용자의 초안을 표시하지 않는다", async () => {
  const { request, reconnect } = await setup(host);
  fireEvent.change(screen.getByLabelText("객실 채팅"), { target: { value: "아직 안 보낸 메시지" } });
  request.mockResolvedValueOnce(Response.json({ data: room }))
    .mockResolvedValueOnce(Response.json({ data: guest }));

  await reconnect();
  await screen.findByRole("button", { name: "준비 완료" });
  expect((screen.getByLabelText("객실 채팅") as HTMLInputElement).value).toBe("");
});

test("응답 기한이 지나도 자동 재전송하지 않고 늦은 성공 응답을 무시한다", async () => {
  const { result, send } = await setup(host);
  const input = screen.getByRole("textbox", { name: "객실 채팅" }) as HTMLInputElement;
  const button = screen.getByRole("button", { name: "전송" }) as HTMLButtonElement;
  vi.useFakeTimers();
  try {
    fireEvent.change(input, { target: { value: "확인" } });
    fireEvent.click(button);
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    expect(send).toHaveBeenCalledTimes(1);
    expect(input.value).toBe("확인");
    expect(button.disabled).toBe(false);
    fireEvent.click(button);
    result(1, "OK");
    expect(button.disabled).toBe(true);
    await act(async () => result(2, "OK"));
    expect(input.value).toBe("");
  } finally {
    vi.useRealTimers();
  }
});

test.each([-60000, 60000])("기기 시계가 %i ms 어긋나도 서버 잔여 시간으로 제출한다", async skew => {
  const { update, request } = await setup(host);
  const serverNow = Date.now();
  vi.useFakeTimers();
  const clock = vi.spyOn(Date, "now").mockReturnValue(serverNow + skew);
  try {
    const state = {
      finished: false, round: 1, turn: 0, deadline: serverNow / 1000 + 6, remaining_ms: 6000,
      current: 0, words: [], message: "",
      players: [{ role: "쥐", member: 0, score: 0, rank: 1 }, { role: "소", member: 1, score: 0, rank: 1 }],
    };
    const game = { game_type: "word_chain", match_id: "m", state };
    update({ ...room, status: "playing", game });
    expect(screen.getByText("6초")).toBeTruthy();
    clock.mockReturnValue(serverNow - skew);
    await act(async () => { await vi.advanceTimersByTimeAsync(2000); });
    expect(screen.getByText("4초")).toBeTruthy();
    update({ ...room, status: "playing", game: { ...game, state: { ...state, remaining_ms: 5500 } } });
    expect(screen.getByText("4초")).toBeTruthy();
    const input = screen.getByLabelText("끝말잇기 단어") as HTMLInputElement;
    fireEvent.change(input, { target: { value: "사과" } });
    request.mockResolvedValueOnce(Response.json({}, { status: 409 }));
    await act(async () => { fireEvent.click(screen.getByText("제출")); });
    expect(screen.getByRole("alert")).toBeTruthy();
    expect(input.value).toBe("사과");
    await act(async () => { await vi.advanceTimersByTimeAsync(4000); });
    expect(screen.getByText("0초")).toBeTruthy();
    expect((screen.getByText("제출") as HTMLButtonElement).disabled).toBe(true);
  } finally {
    clock.mockRestore();
    vi.useRealTimers();
  }
});
