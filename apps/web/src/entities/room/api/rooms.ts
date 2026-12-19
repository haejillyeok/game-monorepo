import { type ChatMessage, type ChatSend, roomListLimit, roomsApi, roomSocket } from "../../../shared/api";
import type { RoomDetail } from "../model/room";
import { chatMessage, isRoomId, roomDetail, roomList } from "./parse";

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

export const chatLimit = roomSocket.chatLimit;

export function watchRoom(
  id: string, update: (room: RoomDetail) => void, disconnected: (code: number) => void,
  receive?: (message: ChatMessage) => void,
) {
  const path = roomSocket.address.replace("{room_id}", encodeURIComponent(id));
  const url = new URL(path, location.href);
  url.protocol = location.protocol === "https:" ? "wss:" : "ws:";
  const socket = new WebSocket(url);
  let sequence = 0;
  let pending: { id: number; finish: (code: string) => void } | undefined;

  function sendChat(text: string): Promise<string> {
    if (pending || socket.readyState !== WebSocket.OPEN) return Promise.resolve("UNAVAILABLE");
    const command: ChatSend = { type: roomSocket.chatSend, request_id: ++sequence, text };
    return new Promise(resolve => {
      const timer = setTimeout(() => finish("TIMEOUT"), 5000);
      function finish(code: string) {
        clearTimeout(timer);
        pending = undefined;
        resolve(code);
      }
      pending = { id: command.request_id, finish };
      try {
        socket.send(JSON.stringify(command));
      } catch {
        finish("UNAVAILABLE");
      }
    });
  }

  socket.onmessage = ({ data }) => {
    if (data === roomSocket.ping) {
      socket.send(roomSocket.pong);
      return;
    }

    try {
      const message = JSON.parse(data);
      if (message.type === roomSocket.snapshot) update(roomDetail(message.data, id));
      if (message.type === roomSocket.chatResult) {
        if (typeof message.code !== "string" || !Number.isSafeInteger(message.request_id)) {
          throw new Error("잘못된 채팅 응답");
        }
        if (pending && pending.id === message.request_id) pending.finish(message.code);
      }
      if (message.type === roomSocket.chat) receive?.(chatMessage(message.data));
    } catch {
      socket.close(4001, "Invalid room event");
    }
  };
  socket.onclose = event => {
    pending?.finish("UNAVAILABLE");
    disconnected(event.code);
  };

  function close() {
    pending?.finish("UNAVAILABLE");
    socket.onclose = null;
    socket.onmessage = null;
    socket.close();
  }
  return { close, sendChat };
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

export function submitWord(roomId: string, matchId: string, turn: number, word: string) {
  const wordRequest = { match_id: matchId, turn, word, request_id: crypto.randomUUID() };
  return roomsApi.submitWordApiV1RoomsRoomIdWordsPost({ roomId, wordRequest });
}

export function rematch(roomId: string, matchId: string) {
  return roomsApi.rematchApiV1RoomsRoomIdRematchPost({ roomId, rematchRequest: { match_id: matchId } });
}
