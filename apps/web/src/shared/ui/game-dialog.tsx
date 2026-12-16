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
      className="m-auto max-h-[95dvh] w-[min(98%,382px)] max-w-full overscroll-contain bg-transparent bg-[url('/ui/panel.png')] bg-size-[100%_100%] px-[min(13vw,51px)] pt-20 pb-16 text-paper backdrop:bg-black/70"
      onCancel={event => { event.preventDefault(); if (!busy) dismiss(); }}>
      <button type="button" className="absolute top-10 right-8 size-11 text-3xl" disabled={busy}
        aria-label="닫기" onClick={dismiss}>×</button>
      <h2 id={titleId} className="mb-3 text-center font-brush text-4xl text-gold">{title}</h2>
      {children}
    </dialog>
  );
}
