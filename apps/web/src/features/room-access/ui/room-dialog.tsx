import { useEffect, useRef, useState } from "react";
import { capacity, type RoomSummary } from "../../../entities/room";

type Props = {
  room?: RoomSummary;
  busy: boolean;
  error: string;
  dismiss: () => void;
  submit: (name: string, password?: string) => void;
};

export function RoomDialog({ room, busy, error, dismiss, submit }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [name, setName] = useState("");
  const [locked, setLocked] = useState(Boolean(room));
  const [password, setPassword] = useState("");
  const valid = room ? password.length > 0 : name.trim() && (!locked || /^\d{4}$/.test(password));

  useEffect(() => {
    const element = dialog.current!;
    element.showModal();
    return () => element.close();
  }, []);

  return (
    <dialog ref={dialog} aria-labelledby="dialog-title"
      className="m-auto w-[min(90%,22rem)] border-4 border-double border-gold bg-wood bg-[url('/lobby/bg.png')] bg-cover text-paper shadow-xl backdrop:bg-black/70"
      onCancel={event => { event.preventDefault(); if (!busy) dismiss(); }}>
      <form className="grid gap-4 bg-wood/80 px-7 py-9 font-brush text-xl"
        onSubmit={event => { event.preventDefault(); if (valid && !busy) submit(name.trim(), locked ? password : undefined); }}>
        <button type="button" className="absolute top-0 right-0 size-11 text-3xl" disabled={busy}
          aria-label="닫기" onClick={dismiss}>×</button>
        <h2 id="dialog-title" className="text-center text-4xl text-gold">{room ? "비공개 객실" : "객실 예약"}</h2>
        {room ? <p className="break-all">{room.name}</p> : (
          <label>객실 이름
            <input required value={name} onChange={e => setName(e.target.value)} maxLength={15}
              className="block w-full bg-paper p-2 text-wood" placeholder="최대 15자" />
          </label>
        )}
        <div>
          <div className="flex justify-between">
            <label htmlFor="room-password">비밀번호</label>
            {!room && <label>비공개 객실 <input type="checkbox" checked={locked}
              onChange={e => setLocked(e.target.checked)} /></label>}
          </div>
          <input id="room-password" type="password" autoComplete="off" disabled={!locked}
            value={locked ? password : ""} onChange={e => setPassword(e.target.value)}
            inputMode={room ? "text" : "numeric"} maxLength={room ? undefined : 4}
            className="w-full bg-paper p-2 text-wood disabled:opacity-60"
            placeholder={room ? "비밀번호 입력" : "숫자 네 자리"} />
        </div>
        {!room && <>
          <p>객실 정원 <span className="block bg-paper p-1 text-center text-wood">{capacity}명</span></p>
          <p>놀이 종류 <span className="block bg-paper p-1 text-center text-wood">끝말잇기</span></p>
        </>}
        {error && <p role="alert" className="text-gold">{error}</p>}
        <button disabled={busy || !valid} className="min-h-11 text-2xl disabled:opacity-50">
          {busy ? "입장 중" : room ? "입장" : "예약 완료"}
        </button>
      </form>
    </dialog>
  );
}
