"use client";

import "@fontsource/nanum-brush-script";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useCallback, useEffect } from "react";
import { getGuest } from "../../src/entities/guest";
import { isRoomId } from "../../src/entities/room";
import { QueryProvider } from "../../src/shared/api/query-provider";
import { GameScreen } from "../../src/shared/ui";
import { LobbyPage } from "../../src/views/lobby";

export default function Lobby() {
  return <QueryProvider><LobbySession /></QueryProvider>;
}

function LobbySession() {
  const router = useRouter();
  const onExpired = useCallback(() => router.replace("/"), [router]);
  const { data: guest, isError, refetch } = useQuery({
    queryKey: ["guest"],
    queryFn: ({ signal }) => getGuest(signal),
  });

  useEffect(() => {
    if (guest === null) onExpired();
  }, [guest, onExpired]);

  if (!guest) return (
    <GameScreen>
      {isError ? <button className="my-auto p-6" onClick={() => refetch()}>연결 실패. 다시 시도</button>
        : <p className="my-auto" role="status">로비 연결 중</p>}
    </GameScreen>
  );

  const invite = new URLSearchParams(location.search).get("invite");
  return <LobbyPage invite={isRoomId(invite) ? invite : ""} guest={guest}
    onEnter={id => router.replace(`/rooms/${id}`)} onExpired={onExpired} />;
}
