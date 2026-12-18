"use client";

import { useEffect, useId, useRef, type ReactNode } from "react";

type Props = {
  title: ReactNode;
  busy: boolean;
  dismiss: () => void;
  children: ReactNode;
};

export function GameDialog({ title, busy, dismiss, children }: Props) {
  const titleId = useId();
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const element = dialog.current!;
    element.showModal();
    return () => element.close();
  }, []);

  return (
    <dialog ref={dialog} aria-labelledby={titleId}
      className="m-auto max-h-[95dvh] w-[98%] max-w-[382px] overflow-y-auto overscroll-contain bg-transparent text-paper backdrop:bg-black/70 [@media(max-height:30rem)]:max-w-game"
      onCancel={event => { event.preventDefault(); if (!busy) dismiss(); }}>
      <div className="@container relative bg-[url('/ui/panel.webp')] bg-size-[100%_100%] px-[min(13vw,51px)] pt-[min(15dvh,5rem)] pb-[min(13dvh,4rem)]">
        <button type="button" className="absolute top-[min(7dvh,2.5rem)] right-8 size-11 text-3xl"
          disabled={busy} aria-label="닫기" onClick={dismiss}>×</button>
        <h2 id={titleId} className="mb-3 text-center font-brush text-4xl text-gold">{title}</h2>
        {children}
      </div>
    </dialog>
  );
}
