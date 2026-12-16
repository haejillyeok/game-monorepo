import { useEffect, useState } from "react";
import { leaveRoom, watchRoom, type RoomDetail } from "../../../entities/room";
import { GameScreen } from "../../../shared/ui";

export function RoomPage({ id, onLeave }: { id: string; onLeave: () => void }) {
  const [room, setRoom] = useState<RoomDetail>();
  const [offline, setOffline] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [error, setError] = useState(false);

  useEffect(() => {
    setOffline(false);
    return watchRoom(id, setRoom, () => setOffline(true));
  }, [id, attempt]);

  async function leave() {
    try {
      await leaveRoom(id);
      onLeave();
    } catch {
      setError(true);
    }
  }

  return (
    <GameScreen background="/lobby/bg.png" overlay="/lobby/shade.png">
      <section className="my-auto w-11/12 border-4 border-double border-gold bg-wood/90 p-6 font-brush text-2xl">
        <h1 className="break-all text-4xl text-gold">{room?.name ?? "객실 연결 중"}</h1>
        {room?.members.map(member => (
          <p key={member.public_id}>{member.public_id} {member.is_host ? "방장" : member.ready ? "준비 완료" : "준비 중"}</p>
        ))}
        {offline && <button className="block w-full p-3" onClick={() => setAttempt(attempt + 1)}>다시 연결</button>}
        {error && <p role="alert">퇴장을 확인하지 못했어요.</p>}
        <button className="mt-4 bg-paper px-6 py-2 text-wood" onClick={leave}>나가기</button>
        {offline && <button className="block w-full p-3" onClick={onLeave}>로비로 돌아가기</button>}
      </section>
    </GameScreen>
  );
}
