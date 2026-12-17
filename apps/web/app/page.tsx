"use client";

import { useRouter } from "next/navigation";
import { isRoomId } from "../src/entities/room";
import { EntryPage } from "../src/views/entry";

export default function Home() {
  const router = useRouter();
  return <EntryPage onEnter={() => {
    const invite = new URLSearchParams(location.search).get("invite");
    router.replace(isRoomId(invite) ? "/lobby?invite=" + invite : "/lobby");
  }} />;
}
