"use client";

import { useState } from "react";
import type { Guest } from "../src/entities/guest";
import { EntryPage } from "../src/views/entry";
import { LobbyPage } from "../src/views/lobby";

export default function Home() {
  const [guest, setGuest] = useState<Guest>();

  return guest ? <LobbyPage guest={guest} /> : <EntryPage onEnter={setGuest} />;
}
