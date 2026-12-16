import type { RoomSnapshot, RoomSummary as ApiRoomSummary } from "../../../shared/api";

export type RoomSummary = ApiRoomSummary & { status: "waiting" | "playing" };

export type RoomDetail = RoomSnapshot["data"] & { status: RoomSummary["status"] | "finished" };

export const capacity = 4;

export function roomAction(room: RoomSummary) {
  if (room.joined) return "복귀";
  if (room.status === "playing") return "놀이 중";
  if (room.member_count >= capacity) return "만실";
  return "입장";
}
