import { useState } from "react";
import type { Guest } from "../../../entities/guest";
import { RoomRow, useRoomList } from "../../../entities/room";
import { RoomDialog, useRoomAccess } from "../../../features/room-access";
import { GameScreen, Toast } from "../../../shared/ui";

type Props = { invite?: string; guest: Guest; onEnter: (id: string) => void; onExpired: () => void };

const actions = [
  ["solo", "1:1 대결"], ["settings", "설정"],
  ["quick", "빠른 입장"], ["reserve", "객실 예약"],
] as const;

export function LobbyPage({ invite = "", guest, onEnter, onExpired }: Props) {
  const [term, setTerm] = useState(invite);
  const { rooms, q, exact, loading, failed, more, search, retry, loadMore } = useRoomList(onExpired, invite);
  const { busy, select, action, notice, setNotice, dialog, error, submit, dismiss } = useRoomAccess(onEnter, onExpired);

  return (
    <GameScreen background="/lobby/bg.png" overlay="/lobby/shade.png">
      <h1 className="mt-[8cqw] mb-[7.4cqw] w-[12.82%]">
        <img src="/lobby/title.png" alt="로비" width="50" height="28" className="w-full" />
      </h1>
      <span className="sr-only">{guest.publicId}</span>
      <div className="grid w-[91.8%] grid-cols-2 gap-[2.56cqw]">
        {actions.map(([key, title]) => (
          <button key={key} disabled={busy} onClick={() => action(key)}
            className="min-h-11 cursor-pointer transition hover:brightness-125 active:scale-95 disabled:opacity-60">
            <img src={`/lobby/${key}.png`} width="174" height="45" className="w-full" alt={title} />
          </button>
        ))}
      </div>
      <form role="search" className="mt-[3cqw] flex min-h-11 w-[91%] items-center bg-[url('/lobby/search.png')] bg-contain bg-center bg-no-repeat text-wood"
        onSubmit={event => { event.preventDefault(); search(term); }}>
        <input type="search" aria-label="객실 찾기" placeholder="객실 찾기" value={term}
          onChange={e => setTerm(e.target.value)} className="min-w-0 flex-1 px-3 text-base placeholder:text-wood/65" />
        <button className="grid size-11 cursor-pointer place-items-center">
          <img src="/lobby/find.png" width="29" height="15" alt="찾기" />
        </button>
      </form>
      <section aria-labelledby="rooms-title" className="mt-[4.5cqw] flex min-h-32 w-[91.8%] flex-1 flex-col">
        <h2 id="rooms-title" className="mb-[3.5cqw] w-[23.2%]">
          <img src="/lobby/list.png" width="83" height="21" className="w-full" alt="객실 목록" />
        </h2>
        <div className="overflow-y-auto overscroll-contain [scrollbar-width:none] pb-6" key={q} aria-busy={loading}>
          <ul className="grid gap-[2cqw]">
            {rooms.map(room => <RoomRow key={room.id} room={room} busy={busy} select={() => select(room)} />)}
          </ul>
          {loading ? <p role="status">객실을 찾고 있어요.</p> : failed ? (
            <button className="bg-wood p-3" onClick={retry}>목록을 불러오지 못했어요. 다시 시도</button>
          ) : !rooms.length && !more ? (
            <p className="bg-wood/80 py-4 font-brush text-2xl">{exact ? "초대받은 객실을 찾을 수 없어요." : q ? "검색 결과가 없습니다." : "현재 입장 가능한 객실이 없습니다."}</p>
          ) : more && (
            <button className="bg-wood p-3" onClick={loadMore}>더 보기</button>
          )}
        </div>
      </section>
      {notice && <Toast message={notice} clear={setNotice} />}
      {dialog && <RoomDialog room={dialog.room} busy={busy} error={error} dismiss={dismiss} submit={submit} />}
    </GameScreen>
  );
}
