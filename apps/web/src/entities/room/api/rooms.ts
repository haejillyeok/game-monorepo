export type RoomSummary = {
  id: string;
  name: string;
  status: "waiting" | "playing";
  joined: boolean;
  member_count: number;
  is_private: boolean;
};

export type RoomDetail = {
  id: string;
  name: string;
  members: { public_id: string; is_host: boolean; ready: boolean }[];
};

export const capacity = 4;
const path = "/api/v1/rooms";

async function request<T>(suffix: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(path + suffix, {
    cache: "no-store",
    signal: AbortSignal.timeout(12000),
    ...init,
  });
  if (response.status === 204) return undefined as T;

  const body = await response.json();
  if (!response.ok) {
    if (body.error?.code === "ROOM_UNAVAILABLE") throw new Error("현재 입장 가능한 객실이 없습니다.");
    if (response.status === 401) throw new Error("세션이 만료됐어요. 새로고침 후 다시 입장해 주세요.");
    throw new Error(body.error?.detail || "객실 요청에 실패했어요.");
  }
  return body.data;
}

export const pageSize = 30;

export function searchRooms(q: string, offset: number, signal: AbortSignal) {
  const params = new URLSearchParams({ q, offset: String(offset), limit: String(pageSize), include_playing: "true" });
  return request<RoomSummary[]>(`?${params}`, { signal: AbortSignal.any([signal, AbortSignal.timeout(12000)]) });
}

function post<T>(suffix: string, data?: object) {
  return request<T>(suffix, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export async function reserveRoom(name: string, password?: string) {
  const room = await post<RoomDetail>("", { name, password });
  return room.id;
}

export const quickJoin = () => post<string>("/quick-join");
export const leaveRoom = (id: string) => post<void>(`/${id}/leave`);

export async function joinRoom(id: string, password?: string) {
  await post<void>(`/${id}/join`, { password });
  return id;
}

export function watchRoom(id: string, update: (room: RoomDetail) => void, disconnected: () => void) {
  const url = new URL(`${path}/${id}/ws`, location.href);
  url.protocol = location.protocol === "https:" ? "wss:" : "ws:";
  const socket = new WebSocket(url);
  socket.onmessage = ({ data }) => {
    if (data === "ping") {
      socket.send("pong");
      return;
    }

    const message = JSON.parse(data);
    if (message.type === "room.snapshot") update(message.data);
  };
  socket.onclose = disconnected;
  return () => {
    socket.onclose = null;
    socket.onmessage = null;
    socket.close();
  };
}
