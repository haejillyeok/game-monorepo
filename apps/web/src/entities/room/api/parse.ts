import type { ChatMessage } from "../../../shared/api";
import { capacity, type RoomDetail, type RoomSummary } from "../model/room";

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function text(value: unknown): value is string {
  return typeof value === "string" && Boolean(value.trim());
}

export function isRoomId(value: unknown): value is string {
  return text(value) && /^[a-zA-Z0-9_-]+$/.test(value);
}

function summary(value: unknown): value is RoomSummary {
  return record(value) && isRoomId(value.id) && text(value.name)
    && (value.status === "waiting" || value.status === "playing")
    && typeof value.joined === "boolean" && typeof value.is_private === "boolean"
    && typeof value.member_count === "number" && Number.isInteger(value.member_count)
    && value.member_count >= 1 && value.member_count <= capacity;
}

export function roomList(data: unknown): RoomSummary[] {
  if (!Array.isArray(data) || !data.every(summary)) throw new Error("잘못된 객실 목록");
  return data;
}

function gameView(value: unknown, status: unknown): boolean {
  if (status === "waiting") return value === null;
  return record(value) && text(value.game_type) && text(value.match_id)
    && record(value.state) && !Array.isArray(value.state)
    && (value.game_type !== "word_chain" || value.state.finished === (status === "finished"));
}

function detail(value: unknown): value is RoomDetail {
  return record(value) && isRoomId(value.id) && text(value.name)
    && (value.status === "waiting" || value.status === "playing" || value.status === "finished")
    && typeof value.is_private === "boolean" && gameView(value.game, value.status)
    && Array.isArray(value.members) && value.members.length > 0 && value.members.length <= capacity
    && value.members.every(member => record(member) && text(member.public_id)
      && text(member.display_name) && text(member.tag)
      && typeof member.is_host === "boolean" && typeof member.ready === "boolean");
}

export function chatMessage(data: unknown): ChatMessage {
  if (!record(data) || !text(data.public_id) || !text(data.text)) throw new Error("잘못된 객실 채팅");
  return { public_id: data.public_id, text: data.text };
}

export function roomDetail(data: unknown, expectedId?: string): RoomDetail {
  if (!detail(data) || (expectedId && data.id !== expectedId)) throw new Error("잘못된 객실 정보");
  return data;
}
