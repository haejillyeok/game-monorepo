"use client";

import { useRouter } from "next/navigation";
import { EntryPage } from "../src/views/entry";

export default function Home() {
  const router = useRouter();
  return <EntryPage onEnter={() => router.replace("/lobby")} />;
}
