import { useEffect, useRef, useState } from "react";
import { submitWord, type RoomDetail, type WordChainState } from "../../entities/room";

type Props = {
  room: RoomDetail;
  matchId: string;
  game: WordChainState;
  me?: string;
  disabled: boolean;
};

function Turn({ room, matchId, game, me, disabled }: Props) {
  const remaining = Math.min(10000, game.remaining_ms!);
  const end = useRef(Infinity);
  const [left, setLeft] = useState(remaining / 1000);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const current = room.members[game.current!];
  const mine = current.public_id === me;
  const last = game.words.at(-1);
  const word = draft.trim();
  const blocked = !mine || disabled || sending || !left;

  useEffect(() => {
    // 같은 턴에 늦게 도착한 응답으로 제한 시간이 늘어나지 않게 한다.
    end.current = Math.min(end.current, performance.now() + remaining);
    const tick = () => setLeft(Math.max(0, end.current - performance.now()) / 1000);
    tick();
    const timer = setInterval(tick, 100);
    return () => clearInterval(timer);
  }, [remaining]);

  async function submit() {
    if (blocked || !word) return;
    if (!/^[가-힣]{2,32}$/.test(word)) {
      setError("한글 명사를 두 글자 이상 입력해 주세요.");
      return;
    }
    setSending(true);
    setError("");
    try {
      await submitWord(room.id, matchId, game.turn, word);
      setDraft("");
    } catch {
      setError("제출을 확인하지 못했어요. 차례와 점수를 확인해 주세요.");
    } finally {
      setSending(false);
    }
  }

  return <>
    <div className="flex items-center justify-between text-[5.5cqw]">
      <span>{mine ? "내 차례" : current.display_name + "님 차례"}</span>
      <span className={left <= 3 ? "text-rose-300" : "text-gold"}>{Math.ceil(left)}초</span>
    </div>
    <div className="h-1.5 overflow-hidden rounded-full bg-paper/20">
      <div className={left <= 3 ? "h-full bg-rose-300" : "h-full bg-gold"} style={{ width: left * 10 + "%" }} />
    </div>
    <div className="my-auto py-[3cqw]">
      <h3 className="break-all text-[10cqw] leading-tight text-gold">{last ?? "첫 단어"}</h3>
      <p>{last ? "‘" + last.at(-1) + "’ 글자로 시작하세요" : "두 글자 이상 명사를 입력하세요"}</p>
    </div>
    <p role="status" className="min-h-6 font-sans text-sm">{game.message}</p>
    <form className="flex min-h-12 border border-paper/40 bg-black/50 focus-within:border-gold"
      onSubmit={event => { event.preventDefault(); void submit(); }}>
      <input aria-label="끝말잇기 단어" className="min-w-0 flex-1 px-3 font-sans text-base focus-visible:outline-none"
        placeholder={mine ? "단어 입력" : "상대의 차례예요"} autoComplete="off" enterKeyHint="send"
        maxLength={32} value={draft} disabled={!mine || disabled} readOnly={sending}
        onChange={event => { setDraft(event.target.value); setError(""); }}
        onKeyDown={event => {
          if (event.key === "Enter" && (event.nativeEvent.isComposing || event.keyCode === 229)) event.preventDefault();
        }} />
      <button disabled={blocked || !word} className="bg-gold px-4 text-wood disabled:opacity-40"
        onMouseDown={event => event.preventDefault()}>제출</button>
    </form>
    {error && <p role="alert" className="font-sans text-sm text-rose-200">{error}</p>}
  </>;
}

export function WordChain(props: Props) {
  const { room, game, me } = props;
  const players = game.finished ? [...game.players].sort((a, b) => a.rank - b.rank) : game.players;
  const winners = players.filter(p => p.rank === 1);
  return (
    <section className="flex flex-1 flex-col gap-[2cqw] bg-black/75 p-[4cqw] text-paper">
      <header className="flex justify-between text-gold">
        <h2>{game.finished ? "놀이 종료" : "놀이 중"}</h2>
        <span>{game.round} / 8 라운드</span>
      </header>
      {game.finished && <h3 className="text-[8cqw] text-gold">
        {players.length === 1 ? "조기 종료" : winners.length > 1 ? "공동 우승" : "최종 순위"}
      </h3>}
      <ol className="grid gap-1">
        {players.map(player => {
          const member = player.member === null ? undefined : room.members[player.member];
          const active = !game.finished && player.member === game.current;
          return <li key={player.role} className={"flex items-center gap-2 px-3 py-1 " +
            (active || (game.finished && player.rank === 1) ? "bg-paper text-wood" : "bg-white/10")}>
            {game.finished && <strong>{player.rank}위</strong>}
            <span className="font-serif text-sm">{player.role}</span>
            <span className="min-w-0 flex-1 break-all text-left">
              {member?.display_name ?? "퇴장한 참가자"}{me && member?.public_id === me && " (나)"}
            </span>
            <span>{player.score}점</span>
          </li>;
        })}
      </ol>
      {game.finished ? <p role="status">{game.message}</p> : <Turn key={game.turn} {...props} />}
      {game.words.length > 0 && <details className="text-left font-sans text-sm">
        <summary className="cursor-pointer py-2">사용한 단어 {game.words.length}개</summary>
        <p className="break-all leading-relaxed">{game.words.join(" → ")}</p>
      </details>}
    </section>
  );
}
