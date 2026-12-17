import { useEffect, useState } from "react";
import { getGuest } from "../../entities/guest";
import { useRoomConnection } from "../../entities/room";

export function useRoomSession(id: string, onLeave: () => void, onExpired: () => void) {
  const { room, messages, sendChat, state, error, leaving, leave, reconnect } = useRoomConnection(id);
  const [publicId, setPublicId] = useState<string>();
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (state === "left") onLeave();
    if (state === "expired") onExpired();
  }, [state, onLeave, onExpired]);

  useEffect(() => {
    setPublicId(undefined);
    setFailed(false);
    if (state !== "online") return;
    const controller = new AbortController();
    getGuest(controller.signal).then(guest => {
      if (controller.signal.aborted) return;
      if (guest) setPublicId(guest.publicId);
      else onExpired();
    }).catch(() => {
      if (!controller.signal.aborted) setFailed(true);
    });
    return () => controller.abort();
  }, [state, onExpired]);

  const me = room?.members.find(player => player.public_id === publicId);
  const unavailable = failed || (publicId && !me);

  return { room, messages, sendChat, state, error, leaving, leave, refresh: reconnect, me, unavailable };
}
