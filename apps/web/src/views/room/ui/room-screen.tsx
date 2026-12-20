import { useEffect, useRef, type ReactNode } from "react";
import { GameScreen } from "../../../shared/ui";

export function RoomScreen({ children }: { children: ReactNode }) {
  const frame = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const node = frame.current!;
    const viewport = window.visualViewport;
    if (!viewport) return;
    let inputBottom = 0;

    function reset() {
      node.removeAttribute("data-keyboard");
      node.style.height = "";
      node.style.top = "";
    }

    const sync = () => {
      if (viewport.scale !== 1 || viewport.height >= window.innerHeight - 1
          || !node.querySelector("[data-room-input]:focus")) {
        reset();
        return;
      }

      // 브라우저가 입력칸을 따라 화면을 올려도 객실 상단을 같은 위치에 둔다.
      node.style.top = `${viewport.offsetTop}px`;
      const covered = viewport.height < inputBottom + 16;
      node.toggleAttribute("data-keyboard", covered);
      node.style.height = covered ? `${viewport.height}px` : "";
    };

    function onFocus(event: FocusEvent) {
      const input = event.target;
      if (!(input instanceof HTMLInputElement) || !input.hasAttribute("data-room-input")) return;

      // 키보드가 올라오는 동안 입력칸이 가려지기 전까지 원래 배치를 유지한다.
      inputBottom = input.getBoundingClientRect().bottom;
      sync();
    }

    node.addEventListener("focusin", onFocus);
    node.addEventListener("focusout", reset);
    viewport.addEventListener("resize", sync);
    viewport.addEventListener("scroll", sync);
    return () => {
      node.removeEventListener("focusin", onFocus);
      node.removeEventListener("focusout", reset);
      viewport.removeEventListener("resize", sync);
      viewport.removeEventListener("scroll", sync);
    };
  }, []);

  return (
    <div ref={frame} className="group data-[keyboard]:@container-size/keyboard fixed inset-x-0 top-0 h-dvh">
      <GameScreen>{children}</GameScreen>
    </div>
  );
}
