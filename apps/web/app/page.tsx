"use client";

import { useState } from "react";
import { enterLobby } from "./guest";
import { GameButton } from "./ui/game-button";
import { GameScreen } from "./ui/game-screen";

export default function Home() {
  const [guest, setGuest] = useState<string>();
  const [status, setStatus] = useState<"idle" | "pending" | "error">("idle");

  async function enter() {
    setStatus("pending");
    try {
      setGuest(await enterLobby());
    } catch {
      setStatus("error");
    }
  }

  if (guest) {
    return (
      <GameScreen>
        <section className="my-auto w-5/6 border border-gold bg-wood/95 p-8" aria-live="polite">
          <h1 className="font-brush text-4xl">로비</h1>
          <p className="mt-4">{guest}</p>
        </section>
      </GameScreen>
    );
  }

  const pending = status === "pending";
  return (
    <GameScreen>
      <p className="mt-[13.5dvh] w-[69.74%]">
        <img src="/entry/intro.png" width="272" height="72" className="w-full"
          alt="오늘 밤 이곳에는 초대받지 못한 손님이 함께 머뭅니다." />
      </p>
      <h1 className="mt-[1.8cqw] mb-[2cqw] w-[87.69%]">
        <img src="/entry/logo.png" width="342" height="210" className="w-full" alt="호텔 해질녘" />
      </h1>
      <GameButton onClick={enter} disabled={pending} aria-busy={pending}>
        {pending ? "입장 중" : (
          <img src="/entry/button.png" width="90" height="22" className="w-[31.08%]" alt="바로 입장" />
        )}
      </GameButton>
      {status === "error" && (
        <p role="alert" className="mt-4 bg-night/90 px-4 py-2 text-sm">
          입장하지 못했어요. 잠시 후 다시 눌러 주세요.
        </p>
      )}
      <footer className="mt-auto translate-y-5 pt-8">
        <img src="/entry/footer.png" width="134" height="39" alt="제작 / 연락처" />
      </footer>
    </GameScreen>
  );
}
