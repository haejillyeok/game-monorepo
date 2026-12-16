import type { Guest } from "../../../entities/guest";
import { GameScreen } from "../../../shared/ui";

export function LobbyPage({ guest }: { guest: Guest }) {
  return (
    <GameScreen background="/entry/hotel.png" overlay="/entry/shade.png">
      <section className="my-auto w-5/6 border border-gold bg-wood/95 p-8" aria-live="polite">
        <h1 className="font-brush text-4xl">로비</h1>
        <p className="mt-4">{guest.publicId}</p>
      </section>
    </GameScreen>
  );
}
