import { useRef, useState } from "react";
import { joinRoom, quickJoin, reserveRoom, roomAction, type RoomSummary } from "../../../entities/room";
import { ApiError, RoomErrorCode } from "../../../shared/api";

export function useRoomAccess(onEnter: (id: string) => void, onExpired: () => void) {
  const [dialog, setDialog] = useState<{ room?: RoomSummary }>();
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const pending = useRef(false);

  async function enter(request: () => Promise<string>) {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setError("");
    setNotice("");

    try {
      onEnter(await request());
    } catch (cause) {
      pending.current = false;
      setBusy(false);
      if (cause instanceof ApiError && cause.status === 401) return onExpired();
      let message = "객실에 연결하지 못했어요. 다시 시도해 주세요.";
      if (cause instanceof ApiError) {
        message = cause.code === RoomErrorCode.RoomUnavailable ? "현재 입장 가능한 객실이 없습니다." : cause.message;
      }
      if (dialog) setError(message);
      else setNotice(message);
    }
  }

  function select(room: RoomSummary) {
    switch (roomAction(room)) {
      case "복귀": return onEnter(room.id);
      case "놀이 중": return setNotice("지금은 입장할 수 없습니다.");
      case "만실": return setNotice("객실에 빈자리가 없습니다.");
      case "입장":
        if (room.is_private) setDialog({ room });
        else void enter(() => joinRoom(room.id));
    }
  }

  function action(key: "quick" | "reserve" | "solo" | "settings") {
    if (key === "quick") return void enter(quickJoin);
    if (key === "reserve") return setDialog({});
    setNotice("아직 준비 중인 기능입니다.");
  }

  function submit(name: string, password?: string) {
    void enter(() => dialog?.room ? joinRoom(dialog.room.id, password) : reserveRoom(name, password));
  }

  function dismiss() {
    setDialog(undefined);
    setError("");
  }

  return { busy, select, action, notice, setNotice, dialog, error, submit, dismiss };
}
