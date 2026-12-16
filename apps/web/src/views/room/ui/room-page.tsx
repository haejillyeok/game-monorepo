import { useEffect } from "react";
import { useRoomConnection } from "../../../entities/room";
import { GameScreen } from "../../../shared/ui";

type Props = { id: string; onLeave: () => void; onExpired: () => void };

export function RoomPage({ id, onLeave, onExpired }: Props) {
  const { room, state, error, leaving, leave, reconnect } = useRoomConnection(id);

  useEffect(() => {
    if (state === "left") onLeave();
    if (state === "expired") onExpired();
  }, [state, onLeave, onExpired]);

  return (
    <GameScreen background="/lobby/bg.png" overlay="/lobby/shade.png">
      <section className="my-auto w-11/12 border-4 border-double border-gold bg-wood/90 p-6 font-brush text-2xl">
        <h1 className="break-all text-4xl text-gold">{room?.name ?? "객실"}</h1>
        {state === "connecting" && <p role="status">객실 연결 중</p>}
        {state === "online" && room?.members.map(member => (
          <p key={member.public_id}>{member.public_id} {member.is_host ? "방장" : member.ready ? "준비 완료" : "준비 중"}</p>
        ))}
        {state === "offline" && <>
          <p role="alert">객실 연결이 끊겼어요.</p>
          <button className="block w-full p-3" disabled={leaving} onClick={reconnect}>다시 연결</button>
          <button className="block w-full p-3" onClick={onLeave}>로비로 돌아가기</button>
        </>}
        {error && <p role="alert">{error}</p>}
        <button className="mt-4 bg-paper px-6 py-2 text-wood" disabled={leaving} onClick={leave}>나가기</button>
      </section>
    </GameScreen>
  );
}
