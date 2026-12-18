import type { ReactNode } from "react";
import { GameScreen } from "../../../shared/ui";

export function EntryPage({ children }: { children: ReactNode }) {
  return (
    <GameScreen scene="entry">
      <p className="mt-[13.5dvh] [@media(max-height:600px)]:mt-[5dvh] w-[69.74%] max-w-[45dvh]">
        <img src="/entry/intro.webp" width="272" height="72" className="w-full"
          alt="오늘 밤 이곳에는 초대받지 못한 손님이 함께 머뭅니다." />
      </p>
      <h1 className="mt-[1.8cqw] mb-[2cqw] w-[87.69%] max-w-[56dvh]">
        <img src="/entry/logo.webp" width="342" height="210" className="w-full" alt="호텔 해질녘" />
      </h1>
      <div className="w-[73.846%] max-w-[48dvh]">{children}</div>
    </GameScreen>
  );
}
