import { useState } from "react";
import { capacity, type RoomSummary } from "../../../entities/room";
import { GameDialog, GameInput } from "../../../shared/ui";

const bookingTitle = (
  <span className="relative mx-auto block w-[71%] max-w-[min(45dvh,198px)]">
    <img src="/ui/booking.webp" width="198" height="53" alt="객실 예약" />
    <img className="absolute top-0 left-full w-1/4" src="/ui/brush.webp" width="51" height="64" alt="" />
  </span>
);

type Props = {
  room?: RoomSummary;
  busy: boolean;
  error: string;
  dismiss: () => void;
  submit: (name: string, password?: string) => void;
};

export function RoomDialog({ room, busy, error, dismiss, submit }: Props) {
  const [name, setName] = useState("");
  const [locked, setLocked] = useState(Boolean(room));
  const [password, setPassword] = useState("");
  const valid = room ? password.length > 0 : name.trim() && (!locked || /^\d{4}$/.test(password));

  return (
    <GameDialog title={room ? "비공개 객실" : bookingTitle} busy={busy} dismiss={dismiss}>
      <form className="grid grid-cols-1 gap-2 text-left font-brush text-xl @xs:grid-cols-2"
        onSubmit={event => { event.preventDefault(); if (valid && !busy) submit(name.trim(), locked ? password : undefined); }}>
        {room ? <p className="break-all">{room.name}</p> : (
          <label>객실 이름
            <GameInput required value={name} onChange={e => setName(e.target.value)} maxLength={15}
              placeholder="문자, 숫자, 최대 15자" />
          </label>
        )}
        <div>
          <div className="flex justify-between">
            <label htmlFor="room-password">비밀번호</label>
            {!room && <label>비공개 객실 <input type="checkbox" className="accent-red-900" checked={locked}
              onChange={e => setLocked(e.target.checked)} /></label>}
          </div>
          <GameInput id="room-password" type="password" autoComplete="off" disabled={!locked}
            value={locked ? password : ""} onChange={e => setPassword(e.target.value)}
            inputMode={room ? "text" : "numeric"} maxLength={room ? undefined : 4}
            placeholder={room ? "비밀번호 입력" : "숫자 네 자리"} />
        </div>
        {!room && <p className="col-span-full text-center text-gold">끝말잇기, 최대 {capacity}명</p>}
        {error && <p role="alert" className="col-span-full text-gold">{error}</p>}
        <button disabled={busy || !valid} className="col-span-full min-h-11 text-2xl disabled:opacity-50">
          {busy ? "입장 중" : room ? "입장" : "예약 완료"}
        </button>
      </form>
    </GameDialog>
  );
}
