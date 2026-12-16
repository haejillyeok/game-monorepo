import { useEffect, useState } from "react";
import type { Guest } from "../../../entities/guest";
import { capacity, joinRoom, pageSize, quickJoin, reserveRoom, searchRooms, type RoomSummary } from "../../../entities/room";
import { RoomDialog } from "../../../features/room-access";
import { GameScreen } from "../../../shared/ui";
import { RoomRow } from "./room-row";

type Props = { guest: Guest; onEnter: (id: string) => void };
type Dialog = { room?: RoomSummary };
const actions = [
  ["solo", "1:1 대결"], ["settings", "설정"],
  ["quick", "빠른 입장"], ["reserve", "객실 예약"],
] as const;

export function LobbyPage({ guest, onEnter }: Props) {
  const [term, setTerm] = useState("");
  const [query, setQuery] = useState({ q: "", offset: 0 });
  const [rooms, setRooms] = useState<RoomSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(false);
  const [more, setMore] = useState(false);
  const [busy, setBusy] = useState(false);
  const [dialog, setDialog] = useState<Dialog>();
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    setLoading(true);
    setFailed(false);
    if (!query.offset) setRooms([]);

    searchRooms(query.q, query.offset, signal).then(items => {
      if (signal.aborted) return;
      setMore(items.length === pageSize);
      setRooms(previous => query.offset ? [...previous, ...items] : items);
    }).catch(() => {
      if (!signal.aborted) setFailed(true);
    }).finally(() => {
      if (!signal.aborted) setLoading(false);
    });

    return () => controller.abort();
  }, [query]);

  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(""), 3000);
    return () => clearTimeout(timer);
  }, [notice]);

  async function enter(request: () => Promise<string>) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      onEnter(await request());
    } catch (cause) {
      const message = cause instanceof Error && cause.name === "Error"
        ? cause.message : "객실에 연결하지 못했어요. 다시 시도해 주세요.";
      if (dialog) setError(message);
      else setNotice(message);
    } finally {
      setBusy(false);
    }
  }

  function select(room: RoomSummary) {
    if (room.status === "playing") return setNotice("지금은 입장할 수 없습니다.");
    if (room.joined) return onEnter(room.id);
    if (room.member_count >= capacity) return setNotice("객실에 빈자리가 없습니다.");
    if (room.is_private) setDialog({ room });
    else void enter(() => joinRoom(room.id));
  }

  function action(key: typeof actions[number][0]) {
    if (key === "quick") return void enter(quickJoin);
    if (key === "reserve") return setDialog({});
    setNotice("아직 준비 중인 기능입니다.");
  }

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
        onSubmit={event => { event.preventDefault(); setQuery({ q: term.trim(), offset: 0 }); }}>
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
        <div className="overflow-y-auto overscroll-contain [scrollbar-width:none] pb-6" key={query.q} aria-busy={loading}>
          <ul className="grid gap-[2cqw]">
            {rooms.map(room => <RoomRow key={room.id} room={room} busy={busy} select={() => select(room)} />)}
          </ul>
          {loading ? <p role="status">객실을 찾고 있어요.</p> : failed ? (
            <button className="bg-wood p-3" onClick={() => setQuery({ ...query })}>목록을 불러오지 못했어요. 다시 시도</button>
          ) : !rooms.length ? (
            <p className="bg-wood/80 py-4 font-brush text-2xl">{query.q ? "검색 결과가 없습니다." : "현재 입장 가능한 객실이 없습니다."}</p>
          ) : more && (
            <button className="bg-wood p-3" onClick={() => setQuery({ ...query, offset: query.offset + pageSize })}>더 보기</button>
          )}
        </div>
      </section>
      {notice && <p role="status" className="fixed bottom-[12dvh] rounded-md bg-paper px-5 py-3 font-brush text-2xl text-wood shadow-md">{notice}</p>}
      {dialog && <RoomDialog room={dialog.room} busy={busy} error={error}
        dismiss={() => { setDialog(undefined); setError(""); }}
        submit={(name, password) => void enter(() => dialog.room ? joinRoom(dialog.room.id, password) : reserveRoom(name, password))} />}
    </GameScreen>
  );
}
