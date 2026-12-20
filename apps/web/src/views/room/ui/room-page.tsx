import { useState } from "react";
import { capacity, isWordChain } from "../../../entities/room";
import { createChatDraft, RoomChat } from "../../../features/room-chat";
import { RoomControls } from "../../../features/room-controls";
import { useRoomInvite } from "../../../features/room-invite";
import { useRoomSession } from "../../../features/room-session";
import { WordChain } from "../../../features/word-chain";
import { Toast } from "../../../shared/ui";
import { RoomScreen } from "./room-screen";

type Props = { id: string; onLeave: () => void; onExpired: () => void };

export function RoomPage({ id, onLeave, onExpired }: Props) {
  const { room, messages, sendChat, state, error, leaving, leave, refresh, me, unavailable } = useRoomSession(id, onLeave, onExpired);
  const { notice, setNotice, invite } = useRoomInvite(id);
  const [draft] = useState(createChatDraft);
  const waiting = room?.status === "waiting";

  return (
    <RoomScreen>
      <section className="relative flex min-h-full w-[91.8%] flex-col gap-[4cqw] pt-[5cqw] pb-[15cqw] font-brush text-xl
        group-data-[keyboard]:h-[100cqh] group-data-[keyboard]:min-h-0 group-data-[keyboard]:pb-2
        [@container_keyboard_(height<25rem)]:gap-2 [@container_keyboard_(height<22rem)]:pt-2">
        <header className="flex min-h-[18cqw] items-center bg-[url('/lobby/paper.webp')] bg-size-[100%_100%] pl-[3%] text-left text-wood [@container_keyboard_(height<22rem)]:hidden">
          <div className="min-w-0 flex-1 py-1">
            <p className="flex items-center gap-[1cqw] font-serif text-[3.2cqw] font-semibold">
              <img className="w-[5cqw]" src={room?.is_private ? "/lobby/lock.webp" : "/lobby/open.webp"} alt={room?.is_private ? "비공개" : "공개"} />
              <span title={id}>{id.slice(0, 8)}</span> 끝말잇기 {room && room.members.length + "/" + capacity}
            </p>
            <h1 className="break-all text-[5.3cqw] leading-tight">{room?.name ?? "객실"}</h1>
          </div>
          <button className="min-h-11 w-[24%] bg-[url('/lobby/ink.webp')] bg-size-[100%_100%] text-[6cqw] text-white"
            disabled={leaving} onClick={leave}>나가기</button>
        </header>
        {state === "connecting" && <p role="status">객실 연결 중</p>}
        {state === "online" && room && <>
          {waiting && <ul className="grid grid-cols-4 gap-[1cqw] [@container_keyboard_(height<25rem)]:hidden">
            {room.members.map(player => (
              <li key={player.public_id} title={player.public_id}
                className="flex min-h-[19cqw] flex-col justify-between bg-[url('/ui/input.webp')] bg-size-[100%_100%] pt-2 text-wood">
                <span className="break-all px-1 text-[4.6cqw] leading-tight">
                  {player === me && <span className="sr-only">나 </span>}{player.display_name}
                  <small className="block text-[3.4cqw]">#{player.tag}</small>
                </span>
                <span className="-rotate-10 self-end bg-[url('/lobby/ink.webp')] bg-size-[100%_100%] px-2 text-[4cqw] text-white">
                  {player.is_host ? "객실 주인" : player.ready ? "준비 완료" : "준비 중"}
                </span>
              </li>
            ))}
            {Array.from({ length: capacity - room.members.length }, (_, index) => (
              <li key={index} className="bg-white/20">
                <button className="flex size-full items-end justify-end" onClick={invite} disabled={leaving}>
                  <span className="-rotate-10 bg-paper/90 px-2 text-[4cqw] text-wood">초대하기</span>
                </button>
              </li>
            ))}
          </ul>}
          {waiting ? (
            <RoomChat draft={draft} sendChat={sendChat} messages={messages}
              me={me?.public_id} disabled={leaving || !me} />
          ) :
            room.game?.game_type === "word_chain" && isWordChain(room.game.state, room.members.length) &&
              <WordChain key={room.game.match_id} room={room} matchId={room.game.match_id}
                game={room.game.state} me={me?.public_id} disabled={leaving} />}
          {(waiting || room.status === "finished") && me && (
            <div className="contents group-data-[keyboard]:hidden">
              <RoomControls key={room.status} room={room} member={me} disabled={leaving} refresh={refresh} />
            </div>
          )}
          {unavailable && <p role="alert">내 참가 정보를 확인할 수 없어요.</p>}
        </>}
        {(state === "offline" || (state === "online" && unavailable)) && <>
          {state === "offline" && <p role="alert">객실 연결이 끊겼어요.</p>}
          <button disabled={leaving} onClick={refresh}>다시 연결</button>
          <button onClick={onLeave}>로비로 돌아가기</button>
        </>}
        {error && <p role="alert">{error}</p>}
        {notice && <Toast message={notice} clear={setNotice} />}
      </section>
    </RoomScreen>
  );
}
