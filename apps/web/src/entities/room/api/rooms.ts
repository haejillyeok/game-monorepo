import { roomListLimit, roomsApi, roomSocket } from "../../../shared/api";
import type { RoomDetail } from "../model/room";
import { isRoomId, roomDetail, roomList } from "./parse";

export const pageSize = roomListLimit.default;

export async function searchRooms(q: string, offset: number, signal: AbortSignal) {
  const params = { q, offset, limit: pageSize, includePlaying: true };
  const { data } = await roomsApi.listRoomsApiV1RoomsGet(params, { signal });
  return roomList(data);
}

export async function getRoom(id: string, signal: AbortSignal) {
  const { data } = await roomsApi.getRoomApiV1RoomsRoomIdGet({ roomId: id }, { signal });
  return roomDetail(data, id);
}

export async function reserveRoom(name: string, password?: string) {
  const { data } = await roomsApi.createRoomApiV1RoomsPost({ createRoomRequest: { name, password } });
  return roomDetail(data).id;
}

export async function quickJoin() {
  const { data } = await roomsApi.quickJoinApiV1RoomsQuickJoinPost();
  if (!isRoomId(data)) throw new Error("잘못된 객실 번호");
  return data;
}

export async function leaveRoom(id: string) {
  await roomsApi.leaveRoomApiV1RoomsRoomIdLeavePost({ roomId: id });
}

export async function joinRoom(id: string, password?: string) {
  await roomsApi.joinRoomApiV1RoomsRoomIdJoinPost({ roomId: id, joinRoomRequest: { password } });
  return id;
}

export function watchRoom(id: string, update: (room: RoomDetail) => void, disconnected: (code: number) => void) {
  const path = roomSocket.address.replace("{room_id}", encodeURIComponent(id));
  const url = new URL(path, location.href);
  url.protocol = location.protocol === "https:" ? "wss:" : "ws:";
  const socket = new WebSocket(url);
  socket.onmessage = ({ data }) => {
    if (data === roomSocket.ping) {
      socket.send(roomSocket.pong);
      return;
    }

    try {
      const message = JSON.parse(data);
      if (message.type === roomSocket.snapshot) update(roomDetail(message.data, id));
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

export function setReady(roomId: string, ready: boolean) {
  return roomsApi.setReadyApiV1RoomsRoomIdReadyPut({ roomId, readyRequest: { ready } });
}

export function startRoom(roomId: string) {
  return roomsApi.startRoomApiV1RoomsRoomIdStartPost({ roomId });
}

export type RoomChanges = { name?: string; password?: string | null };

export function configureRoom(roomId: string, changes: RoomChanges) {
  return roomsApi.configureRoomApiV1RoomsRoomIdPatch({ roomId, configureRoomRequest: changes });
}
