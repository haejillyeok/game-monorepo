import { useState } from "react";
import { submitWord, type RoomDetail, type WordChainState } from "../../entities/room";
import { useTurnClock } from "./use-turn-clock";

type Props = {
  room: RoomDetail;
  matchId: string;
  game: WordChainState;
  me?: string;
  disabled: boolean;
};

function Turn({ room, matchId, game, me, disabled }: Props) {
  const { bar, seconds, expired } = useTurnClock(game.remaining_ms!);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const current = room.members[game.current!];
  const mine = current.public_id === me;
  const last = game.words.at(-1);
  const letters = game.starting_letters?.length ? game.starting_letters : [last?.at(-1)];
  const word = draft.trim();
  const blocked = !mine || disabled || sending || !seconds;

  async function submit() {
    if (blocked || !word || expired()) return;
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

  const urgent = seconds <= 3;
  const feedback = game.message.replace(/ \+0점$/, "");
  const penalty = /-\d+점$/.test(feedback);

  return <>
    <div className="bg-black/70 px-4 py-2 [@container_keyboard_(height<16rem)]:py-0">
      <div className="flex items-center justify-between text-[6cqw] [@container_keyboard_(height<16rem)]:text-base">
        <span className={mine ? "text-gold" : ""}>{mine ? "내 차례" : current.display_name + "님 차례"}</span>
        <span className={urgent ? "text-rose-300" : "text-gold"}>{seconds}초</span>
      </div>
      <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-paper/20">
        <div ref={bar} className={urgent ? "h-full origin-left bg-rose-300" : "h-full origin-left bg-gold"} />
      </div>
    </div>
    <div className="my-auto bg-[url('/lobby/paper.webp')] bg-size-[100%_100%] px-6 py-[6cqw] text-wood
      group-data-[keyboard]:overflow-y-auto group-data-[keyboard]:py-2
      [@container_keyboard_(height<16rem)]:flex [@container_keyboard_(height<16rem)]:items-center
      [@container_keyboard_(height<16rem)]:justify-center [@container_keyboard_(height<16rem)]:gap-2 [@container_keyboard_(height<16rem)]:py-0">
      <h3 className="break-all text-[12cqw] leading-tight group-data-[keyboard]:text-[min(8cqw,10cqh)]">{last ?? "첫 단어"}</h3>
      <p className="mt-2 text-[5.5cqw] group-data-[keyboard]:mt-0 group-data-[keyboard]:text-[min(5.5cqw,8cqh)]">{last
        ? <><strong className="text-red-900">‘{letters.join("’ 또는 ‘")}’</strong> 글자로 시작하세요</>
        : "두 글자 이상 명사를 입력하세요"}</p>
    </div>
    <p role="status" className={`min-h-10 break-all bg-black/70 px-2 py-2 font-sans text-base
      group-data-[keyboard]:min-h-0 group-data-[keyboard]:overflow-y-auto group-data-[keyboard]:py-0
      ${penalty ? "text-rose-300" : "text-gold"}`}>
      {feedback || "방장부터 시작해요"}
    </p>
    <form className="flex min-h-14 bg-[url('/ui/input.webp')] bg-size-[100%_100%] px-2 text-wood focus-within:ring-2 focus-within:ring-gold"
      onSubmit={event => { event.preventDefault(); void submit(); }}>
      <input data-room-input aria-label="끝말잇기 단어" className="min-w-0 flex-1 px-3 font-sans text-base focus-visible:outline-none"
        placeholder={mine ? "단어 입력" : "상대의 차례예요"} autoComplete="off" enterKeyHint="send"
        maxLength={32} value={draft} disabled={!mine || disabled} readOnly={sending}
        onChange={event => { setDraft(event.target.value); setError(""); }}
        onKeyDown={event => {
          if (event.key === "Enter" && (event.nativeEvent.isComposing || event.keyCode === 229)) event.preventDefault();
        }} />
      <button disabled={blocked || !word} className="my-1 bg-[url('/lobby/ink.webp')] bg-size-[100%_100%] px-6 text-white disabled:opacity-50"
        onMouseDown={event => event.preventDefault()}>제출</button>
    </form>
    {error && <p role="alert" className="font-sans text-sm text-rose-200">{error}</p>}
  </>;
}

export function WordChain(props: Props) {
  const { room, game, me } = props;
  const players = game.finished ? [...game.players].sort((a, b) => a.rank - b.rank) : game.players;
  const winners = players.filter(p => p.rank === 1);
  const early = players.length === 1;
  const title = early ? "조기 종료" : winners.length > 1 ? "공동 우승" : "최종 순위";

  return (
    <section className="flex flex-1 flex-col gap-[3cqw] text-paper
      group-data-[keyboard]:min-h-0 group-data-[keyboard]:gap-2 [@container_keyboard_(height<16rem)]:gap-1">
      <header className="flex items-center justify-between bg-[url('/lobby/ink.webp')] bg-size-[100%_100%] px-6 py-2 text-[5.5cqw] text-gold [@container_keyboard_(height<28rem)]:hidden">
        <h2>{game.finished ? "놀이 종료" : "놀이 중"}</h2>
        <span>{game.round} / 8 라운드</span>
      </header>
      {game.finished && <div className="my-auto bg-black/65 py-4">
        <h3 className="text-[10cqw] leading-tight text-gold">{title}</h3>
        <p role="status" className="mt-2">{early ? game.message : "인정한 단어 " + game.words.length + "개"}</p>
      </div>}
      <ol className={game.finished ? "mb-auto grid gap-3" : "grid grid-cols-2 gap-2 group-data-[keyboard]:hidden"}>
        {players.map(player => {
          const member = player.member === null ? undefined : room.members[player.member];
          const active = !game.finished && player.member === game.current;
          const highlighted = game.finished ? player.rank === 1 : active;
          return <li key={player.role} aria-current={active || undefined}
            className={`flex items-center gap-2 bg-size-[100%_100%] px-3 py-2 text-wood ${highlighted
              ? "bg-[url('/lobby/paper.webp')]" : "bg-[url('/ui/input.webp')]"}`}>
            {game.finished && <strong className={highlighted
              ? "-rotate-6 border-2 border-red-900 px-1 text-red-900" : "px-1.5"}>{player.rank}위</strong>}
            <div className="min-w-0 flex-1 text-left">
              <span className="block font-serif text-xs">{player.role}{active && " 차례"}</span>
              <span className="block break-all leading-tight">
                {member?.display_name ?? "퇴장한 참가자"}{me && member?.public_id === me && " (나)"}
              </span>
            </div>
            <span className={highlighted ? "-rotate-3 bg-black px-1.5 text-gold" : ""}>{player.score}점</span>
          </li>;
        })}
      </ol>
      {!game.finished && <Turn key={game.turn} {...props} />}
      {game.words.length > 0 && <details className="bg-black/70 px-3 text-left font-sans text-sm group-data-[keyboard]:hidden">
        <summary className="cursor-pointer py-3">사용한 단어 {game.words.length}개</summary>
        <p className="break-all pb-3 leading-relaxed">{game.words.join(" → ")}</p>
      </details>}
    </section>
  );
}
