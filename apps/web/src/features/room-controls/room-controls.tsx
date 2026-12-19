import { useEffect, useState } from "react";
import { configureRoom, setReady, startRoom, rematch, type RoomChanges, type RoomDetail } from "../../entities/room";
import { ApiError } from "../../shared/api";
import { GameButton, GameDialog, GameInput } from "../../shared/ui";

type Props = {
  room: RoomDetail;
  member: RoomDetail["members"][number];
  disabled: boolean;
  refresh: () => void;
};

export function RoomControls({ room, member, disabled, refresh }: Props) {
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [pending, setPending] = useState<boolean | "transition">();

  const guests = room.members.filter(player => !player.is_host);
  const canStart = guests.length > 0 && guests.every(player => player.ready);
  const locked = disabled || busy || pending !== undefined;

  // 시작과 재대결은 객실 상태가 바뀌면 완료된다. 상태 알림이 늦으면 객실을 다시 조회한다.
  useEffect(() => {
    if (pending === undefined) return;
    if (pending !== "transition" && (member.is_host || member.ready === pending)) {
      setPending(undefined);
      return;
    }
    const timer = setTimeout(refresh, 3000);
    return () => clearTimeout(timer);
  }, [pending, member.ready, member.is_host, refresh]);

  async function submit(action: () => Promise<void>, expected?: boolean | "transition") {
    if (locked) return;
    setBusy(true);
    setError("");
    try {
      await action();
      setPending(expected);
      setEditing(false);
    } catch (cause) {
      if (cause instanceof ApiError && [401, 403, 404].includes(cause.status)) return refresh();
      setError(cause instanceof ApiError ? cause.message : "요청을 확인하지 못했어요. 객실 상태를 다시 확인해 주세요.");
    } finally {
      setBusy(false);
    }
  }

  const warning = error && <p role="alert" className="text-gold">{error}
    <button className="block w-full py-2 underline" onClick={refresh}>다시 확인</button>
  </p>;

  if (room.status === "finished" && room.game) {
    const matchId = room.game.match_id;
    return (
      <div className="mx-auto grid w-full max-w-72 gap-2">
        <p className="bg-black/65 py-1 text-paper">{member.is_host
          ? "대기실로 돌아가 다시 준비해요"
          : "객실 주인이 재대결을 열면 대기실로 돌아가요"}</p>
        {member.is_host && <GameButton disabled={locked}
          onClick={() => submit(() => rematch(room.id, matchId), "transition")}>
          {locked ? "준비 중" : "재대결"}
        </GameButton>}
        {warning}
      </div>
    );
  }

  return (
    <div className="mx-auto grid w-full max-w-72 gap-2">
      {member.is_host ? <>
        <button aria-label="객실 설정" className="absolute top-[5cqw] right-[26%] min-h-9 font-brush text-lg text-wood" disabled={locked} onClick={() => {
          setError("");
          setEditing(true);
        }}>설정</button>
        <p className="text-lg" role="status">{!guests.length ? "손님을 기다리고 있어요" :
          canStart ? "모두 준비했어요" : "손님이 모두 준비하면 시작할 수 있어요"}</p>
        <div className={canStart ? "" : "opacity-50"}>
          <GameButton disabled={locked || !canStart} onClick={() => submit(() => startRoom(room.id), "transition")}>놀이 시작</GameButton>
        </div>
        {editing && <Settings room={room} busy={locked} dismiss={() => {
          setEditing(false);
          setError("");
        }} save={changes => submit(() => configureRoom(room.id, changes))} error={error} />}
      </> : (
        <GameButton aria-label={member.ready ? "놀이 준비 취소" : "준비 완료"} disabled={locked} onClick={() => submit(() => setReady(room.id, !member.ready), !member.ready)}>
          {member.ready ? "놀이 준비" : "준비 완료"}
        </GameButton>
      )}
      {!editing && warning}
    </div>
  );
}

type SettingsProps = {
  room: RoomDetail;
  busy: boolean;
  dismiss: () => void;
  save: (changes: RoomChanges) => void;
  error: string;
};

function Settings({ room, busy, dismiss, save, error }: SettingsProps) {
  const [draftName, setName] = useState<string>();
  const [privacy, setLocked] = useState<boolean>();
  const [password, setPassword] = useState("");

  const name = draftName ?? room.name;
  const locked = privacy ?? room.is_private;
  const changes: RoomChanges = {};
  if (draftName !== undefined && name.trim() !== room.name) changes.name = name.trim();
  if (locked && password) changes.password = password;
  if (privacy === false && room.is_private) changes.password = null;

  const passwordValid = !locked || (room.is_private && !password) || /^\d{4}$/.test(password);
  const valid = Object.keys(changes).length > 0 && name.trim() && passwordValid;

  return (
    <GameDialog title="객실 설정" busy={busy} dismiss={dismiss}>
      <form className="grid gap-3 text-left font-brush text-xl" onSubmit={event => {
        event.preventDefault();
        if (valid) save(changes);
      }}>
        <label>객실 이름<GameInput maxLength={15} value={name} onChange={e => setName(e.target.value)} /></label>
        <label><input type="checkbox" checked={locked} onChange={e => setLocked(e.target.checked)} /> 비공개 객실</label>
        {locked && <label>비밀번호<GameInput type="password" inputMode="numeric" maxLength={4}
          placeholder={room.is_private ? "비워 두면 기존 번호 유지" : "숫자 네 자리"}
          value={password} onChange={e => { setLocked(true); setPassword(e.target.value); }} /></label>}
        {error && <p role="alert" className="text-gold">{error}</p>}
        <button disabled={busy || !valid} className="min-h-11 text-2xl disabled:opacity-50">저장</button>
      </form>
    </GameDialog>
  );
}
