import { useEffect, useRef, useState } from "react";
import { useStore } from "zustand";
import { chatLimit, type ChatMessage } from "../../entities/room";
import type { ChatDraft } from "./draft";

type ComposerProps = {
  sendChat: (text: string) => Promise<string>;
  me?: string;
  disabled: boolean;
  draft: ChatDraft;
};

type Props = ComposerProps & { messages: ChatMessage[] };

export function RoomChat({ messages, ...composer }: Props) {
  const { me } = composer;
  const log = useRef<HTMLDivElement>(null);
  const follow = useRef(true);

  useEffect(() => {
    const node = log.current;
    if (node && (follow.current || messages.at(-1)?.public_id === me)) node.scrollTop = node.scrollHeight;
  }, [messages, me]);

  useEffect(() => {
    const node = log.current;
    if (!node || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => {
      if (follow.current) node.scrollTop = node.scrollHeight - node.clientHeight;
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  return (
    <section className="flex min-h-48 flex-1 flex-col gap-2 bg-black/75 p-[3cqw] text-paper group-data-[keyboard]:min-h-0">
      <h2 className="text-[5cqw] leading-tight">객실 채팅</h2>
      <div className="relative min-h-20 flex-1 group-data-[keyboard]:min-h-0">
        <div ref={log} role="log" aria-label="객실 대화" className="absolute inset-0 overflow-y-auto overscroll-contain text-left font-sans text-[max(14px,3.6cqw)]"
          onScroll={event => {
            const node = event.currentTarget;
            follow.current = node.scrollHeight - node.scrollTop - node.clientHeight < 24;
          }}>
          <div className="flex min-h-full flex-col justify-end gap-2">
            {messages.map(({ public_id, text }, index) => (
              <p key={index} className="whitespace-pre-wrap wrap-anywhere">
                <span title={public_id} className={public_id === me ? "text-gold" : "text-rose-100"}>
                  {public_id.split("#")[0]}</span>: {text}
              </p>
            ))}
          </div>
        </div>
      </div>
      <ChatComposer {...composer} />
    </section>
  );
}

function ChatComposer({ draft, sendChat, me, disabled }: ComposerProps) {
  const entry = useStore(draft);
  const value = entry.owner === me ? entry.text : "";
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const text = value.trim();
  const tooLong = Array.from(text).length > chatLimit;
  const blocked = disabled || sending || !text || tooLong;

  async function submit() {
    if (blocked) return;
    setSending(true);
    setError("");
    const code = await sendChat(text);
    setSending(false);
    if (code === "OK") {
      if (draft.getState() === entry) draft.setState(draft.getInitialState());
    } else if (code === "RATE_LIMITED") setError("잠시 후 다시 보내 주세요.");
    else setError("전송을 확인하지 못했어요. 대화 내용을 확인해 주세요.");
  }

  return (
    <>
      <form className="flex min-h-11 border border-paper/40 bg-black/60 focus-within:border-gold"
        onSubmit={event => { event.preventDefault(); void submit(); }}>
        <input data-room-input aria-label="객실 채팅" placeholder="메시지를 입력하세요" enterKeyHint="send" autoComplete="off"
          className="min-w-0 flex-1 px-2 font-sans text-base placeholder:text-paper/60 focus-visible:outline-none"
          disabled={disabled} value={value}
          onChange={event => {
            if (me) draft.setState({ owner: me, text: event.target.value });
            setError("");
          }}
          onKeyDown={event => {
            if (event.key === "Enter" && (event.nativeEvent.isComposing || event.keyCode === 229)) event.preventDefault();
          }} />
        <button type="submit" disabled={blocked} onMouseDown={event => event.preventDefault()}
          className="flex min-w-15 items-center justify-center text-2xl text-paper text-shadow-md text-shadow-rose-700 disabled:opacity-50">
          전송<span aria-hidden="true" className="text-base text-gold">➤</span>
        </button>
      </form>
      {(tooLong || error) && <p role="alert" className="font-sans text-sm text-gold">
        {tooLong ? `${chatLimit}자까지 보낼 수 있어요.` : error}
      </p>}
    </>
  );
}
