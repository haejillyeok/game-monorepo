"use client";

import { useState } from "react";
import type { Guest } from "../src/entities/guest";
import { EntryPage } from "../src/views/entry";
import { LobbyPage } from "../src/views/lobby";
import { RoomPage } from "../src/views/room";

export default function Home() {
  const [guest, setGuest] = useState<Guest>();
  const [room, setRoom] = useState<string>();

  if (room) return <RoomPage id={room} onLeave={() => setRoom(undefined)} />;

  return guest ? <LobbyPage guest={guest} onEnter={setRoom} /> : <EntryPage onEnter={setGuest} />;
}
