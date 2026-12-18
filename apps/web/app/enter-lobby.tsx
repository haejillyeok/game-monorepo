"use client";

import { useRouter } from "next/navigation";
import { isRoomId } from "../src/entities/room";
import { EnterLobbyButton } from "../src/features/enter-lobby";

export function EnterLobby() {
  const router = useRouter();

  function openLobby() {
    const invite = new URLSearchParams(location.search).get("invite");
    router.replace(isRoomId(invite) ? `/lobby?invite=${invite}` : "/lobby");
  }

  return <EnterLobbyButton onEnter={openLobby} />;
}
