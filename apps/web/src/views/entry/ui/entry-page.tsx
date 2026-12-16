import type { Guest } from "../../../entities/guest";
import { EnterLobbyButton } from "../../../features/enter-lobby";
import { GameScreen } from "../../../shared/ui";

type Props = { onEnter: (guest: Guest) => void };

export function EntryPage({ onEnter }: Props) {
  return (
    <GameScreen background="/entry/hotel.png" overlay="/entry/shade.png">
      <p className="mt-[13.5dvh] [@media(max-height:600px)]:mt-[5dvh] w-[69.74%] max-w-[45dvh]">
        <img src="/entry/intro.png" width="272" height="72" className="w-full"
          alt="오늘 밤 이곳에는 초대받지 못한 손님이 함께 머뭅니다." />
      </p>
      <h1 className="mt-[1.8cqw] mb-[2cqw] w-[87.69%] max-w-[56dvh]">
        <img src="/entry/logo.png" width="342" height="210" className="w-full" alt="호텔 해질녘" />
      </h1>
      <div className="w-[73.846%] max-w-[48dvh]">
        <EnterLobbyButton onEnter={onEnter} />
      </div>
      <footer className="mt-auto pt-[min(4dvh,2rem)] pb-[min(2.5dvh,1.25rem)]">
        <img src="/entry/footer.png" width="134" height="39" alt="제작 / 연락처" />
      </footer>
    </GameScreen>
  );
}
