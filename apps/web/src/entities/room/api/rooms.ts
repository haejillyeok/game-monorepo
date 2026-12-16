import { request } from "../../../shared/api";
import type { RoomDetail } from "../model/room";
import { isRoomId, roomDetail, roomList } from "./parse";

const path = "/api/v1/rooms";
export const pageSize = 30;

export async function searchRooms(q: string, offset: number, signal: AbortSignal) {
  const params = new URLSearchParams({ q, offset: String(offset), limit: String(pageSize), include_playing: "true" });
  return roomList(await request(`${path}?${params}`, { signal }));
}

export async function getRoom(id: string, signal: AbortSignal) {
  return roomDetail(await request(`${path}/${id}`, { signal }), id);
}

function post(suffix: string, data?: object) {
  return request(path + suffix, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export async function reserveRoom(name: string, password?: string) {
  return roomDetail(await post("", { name, password })).id;
}

export async function quickJoin() {
  const id = await post("/quick-join");
  if (!isRoomId(id)) throw new Error("잘못된 객실 번호");
  return id;
}

export async function leaveRoom(id: string) {
  await post(`/${id}/leave`);
}

export async function joinRoom(id: string, password?: string) {
  await post(`/${id}/join`, { password });
  return id;
}

export function watchRoom(id: string, update: (room: RoomDetail) => void, disconnected: (code: number) => void) {
  const url = new URL(`${path}/${id}/ws`, location.href);
  url.protocol = location.protocol === "https:" ? "wss:" : "ws:";
  const socket = new WebSocket(url);
  socket.onmessage = ({ data }) => {
    if (data === "ping") {
      socket.send("pong");
      return;
    }

    try {
      const message = JSON.parse(data);
      if (message.type === "room.snapshot") update(roomDetail(message.data, id));
    } catch {
      socket.close(4001, "Invalid snapshot");
    }
  };
  socket.onclose = event => disconnected(event.code);
  return () => {
    socket.onclose = null;
    socket.onmessage = null;
    socket.close();
  };
}
