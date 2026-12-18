"use client";

import "@fontsource/nanum-brush-script";
import { use } from "react";
import { notFound, useRouter } from "next/navigation";
import { isRoomId } from "../../../src/entities/room";
import { RoomPage } from "../../../src/views/room";

export default function Room({ params }: { params: Promise<{ roomId: string }> }) {
  const { roomId } = use(params);
  const router = useRouter();
  if (!isRoomId(roomId)) notFound();

  return <RoomPage key={roomId} id={roomId}
    onLeave={() => router.replace("/lobby")} onExpired={() => router.replace("/")} />;
}
