import { useState } from "react";
import type { Guest } from "../../../entities/guest";
import { GameButton } from "../../../shared/ui";
import { enterLobby } from "../model/enter-lobby";

type Props = { onEnter: (guest: Guest) => void };

export function EnterLobbyButton({ onEnter }: Props) {
  const [status, setStatus] = useState<"idle" | "pending" | "error">("idle");
  const pending = status === "pending";

  async function enter() {
    setStatus("pending");
    try {
      onEnter(await enterLobby());
    } catch {
      setStatus("error");
    }
  }

  return (
    <>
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
    </>
  );
}
