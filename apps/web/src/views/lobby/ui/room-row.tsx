import { capacity, type RoomSummary } from "../../../entities/room";

type Props = { room: RoomSummary; busy: boolean; select: () => void };

export function RoomRow({ room, busy, select }: Props) {
  const playing = room.status === "playing";
  const label = playing ? "놀이 중" : room.joined ? "복귀" : room.member_count >= capacity ? "만실" : "입장";
  const paper = room.is_private ? "secret" : "paper";
  const icon = room.is_private ? "lock" : "open";

  return (
    <li className="relative flex aspect-[358/78] min-h-16 items-center text-wood">
      <img className={`absolute inset-0 size-full ${playing ? "brightness-50" : ""}`}
        src={`/lobby/${paper}.png`} alt="" />
      <div className="relative min-w-0 flex-1 pl-[3%] text-left">
        <div className="flex items-center gap-[4%] font-serif text-[clamp(12px,3.6cqw,17px)] font-semibold">
          <img className="w-[10%]" src={`/lobby/${icon}.png`} alt={room.is_private ? "비공개" : "공개"} />
          <span title={room.id}>{room.id.slice(0, 8)}</span>
          <span>끝말잇기</span>
          <span>{room.member_count}/{capacity}</span>
        </div>
        <p className="truncate font-brush text-[clamp(18px,5.7cqw,28px)] leading-tight" title={room.name}>{room.name}</p>
      </div>
      <button disabled={busy} onClick={select} aria-label={`${room.name} ${label}`}
        className="relative grid aspect-[89/60] min-h-11 w-[25%] cursor-pointer place-items-center bg-[url('/lobby/ink.png')] bg-contain bg-center bg-no-repeat font-brush text-2xl text-white active:scale-95">
        {playing || label === "입장" ? (
          <img src={playing ? "/lobby/playing.png" : "/lobby/join.png"} alt=""
            className={playing ? "w-[72%]" : "w-[42%]"} />
        ) : label}
      </button>
    </li>
  );
}
