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

export type WordChainState = {
  finished: boolean;
  round: number;
  turn: number;
  current: number | null;
  deadline: number | null;
  remaining_ms?: number;
  message: string;
  words: string[];
  starting_letters?: string[];
  players: { role: string; score: number; rank: number; member: number | null }[];
};

function integer(value: unknown, min: number, max: number): value is number {
  return typeof value === "number" && Number.isSafeInteger(value) && value >= min && value <= max;
}

export function isWordChain(value: unknown, count: number): value is WordChainState {
  if (!record(value) || typeof value.finished !== "boolean" || !integer(value.round, 1, 8)
      || !integer(value.turn, 0, 32) || typeof value.message !== "string"
      || !Array.isArray(value.words) || !value.words.every(text) || value.words.length > value.turn
      || !Array.isArray(value.players) || value.players.length < count || value.players.length > capacity) return false;

  const letters = value.starting_letters;
  if (letters !== undefined && (!Array.isArray(letters) || letters.length > 2
      || !letters.every(letter => text(letter) && /^[가-힣]$/.test(letter)))) return false;

  const members = new Set<number>();
  for (const player of value.players) {
    if (!record(player) || !text(player.role) || !Number.isSafeInteger(player.score)
        || !integer(player.rank, 1, value.players.length)) return false;
    if (value.finished && player.member === null) continue;
    if (!integer(player.member, 0, count - 1) || members.has(player.member)) return false;
    members.add(player.member);
  }
  if (members.size !== count) return false;
  return value.finished ? value.current === null && value.deadline === null
    : integer(value.current, 0, count - 1) && Number.isFinite(value.deadline)
      && integer(value.remaining_ms, 0, Number.MAX_SAFE_INTEGER);
}

function gameView(value: unknown, status: unknown, count: number): boolean {
  if (status === "waiting") return value === null;
  return record(value) && text(value.game_type) && text(value.match_id)
    && record(value.state) && !Array.isArray(value.state)
    && (value.game_type !== "word_chain" || (isWordChain(value.state, count) && value.state.finished === (status === "finished")));
}

function detail(value: unknown): value is RoomDetail {
  return record(value) && isRoomId(value.id) && text(value.name)
    && (value.status === "waiting" || value.status === "playing" || value.status === "finished")
    && typeof value.is_private === "boolean"
    && Array.isArray(value.members) && value.members.length > 0 && value.members.length <= capacity
    && gameView(value.game, value.status, value.members.length)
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
