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
  status: RoomSummary["status"] | "finished";
  members: { public_id: string; is_host: boolean; ready: boolean }[];
};

export const capacity = 4;

export function roomAction(room: RoomSummary) {
  if (room.joined) return "복귀";
  if (room.status === "playing") return "놀이 중";
  if (room.member_count >= capacity) return "만실";
  return "입장";
}
