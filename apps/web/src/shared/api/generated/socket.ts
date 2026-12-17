// AsyncAPI에서 생성한 파일입니다.
export const roomSocket = {
  "address": "/api/v1/rooms/{room_id}/ws",
  "ping": "ping",
  "pong": "pong",
  "chat": "room.chat",
  "chatSend": "chat.send",
  "chatResult": "chat.result",
  "chatLimit": 300,
  "snapshot": "room.snapshot"
} as const;
