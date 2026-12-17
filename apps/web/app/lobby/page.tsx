"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { getGuest, type Guest } from "../../src/entities/guest";
import { isRoomId } from "../../src/entities/room";
import { LobbyPage } from "../../src/views/lobby";
import { GameScreen } from "../../src/shared/ui";

export default function Lobby() {
  const router = useRouter();
  const onExpired = useCallback(() => router.replace("/"), [router]);
  const [guest, setGuest] = useState<Guest>();
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(12000)]);
    getGuest(signal).then(user => {
      if (signal.aborted) return;
      if (user) setGuest(user);
      else router.replace("/");
    }).catch(() => {
      if (!controller.signal.aborted) setFailed(true);
    });
    return () => controller.abort();
  }, [router]);

  if (!guest) return (
    <GameScreen background="/lobby/bg.png" overlay="/lobby/shade.png">
      {failed ? <button className="my-auto p-6" onClick={() => location.reload()}>연결 실패. 다시 시도</button>
        : <p className="my-auto" role="status">로비 연결 중</p>}
    </GameScreen>
  );

  const invite = new URLSearchParams(location.search).get("invite");
  return <LobbyPage invite={isRoomId(invite) ? invite : ""} guest={guest} onEnter={id => router.replace(`/rooms/${id}`)} onExpired={onExpired} />;
}
