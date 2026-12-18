import { capacity, roomAction, type RoomSummary } from "../model/room";

type Props = { room: RoomSummary; busy: boolean; select: () => void };

export function RoomRow({ room, busy, select }: Props) {
  const label = roomAction(room);
  const playing = label === "놀이 중";
  const paper = room.is_private ? "secret" : "paper";
  const icon = room.is_private ? "lock" : "open";

  return (
    <li className="relative flex min-h-[max(4rem,20cqw)] items-center text-wood">
      <img className={`absolute inset-0 size-full ${playing ? "brightness-75" : ""}`}
        src={`/lobby/${paper}.webp`} alt="" />
      <div className="relative min-w-0 flex-1 pl-[3%] text-left py-2">
        <div className="flex items-center gap-[4%] font-serif text-[clamp(12px,3.6cqw,17px)] font-semibold">
          <img className="w-[10%]" src={`/lobby/${icon}.webp`} alt={room.is_private ? "비공개" : "공개"} />
          <span title={room.id}>{room.id.slice(0, 8)}</span>
          <span>끝말잇기</span>
          <span>{room.member_count}/{capacity}</span>
        </div>
        <p className="break-all font-brush text-[clamp(18px,5.7cqw,28px)] leading-tight" title={room.name}>{room.name}</p>
      </div>
      <button disabled={busy} onClick={select} aria-label={`${room.name} ${label}`}
        className="relative grid aspect-[89/60] min-h-11 w-[25%] cursor-pointer place-items-center bg-[url('/lobby/ink.webp')] bg-contain bg-center bg-no-repeat font-brush text-2xl text-white active:scale-95">
        {playing || label === "입장" ? (
          <img src={playing ? "/lobby/playing.webp" : "/lobby/join.webp"} alt=""
            className={playing ? "w-[72%]" : "w-[42%]"} />
        ) : label}
      </button>
    </li>
  );
}
