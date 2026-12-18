import { useAnimate } from "motion/react-mini";
import { useEffect, useRef, useState } from "react";

const TURN_MS = 10_000;

export function useTurnClock(remainingMs: number) {
  const remaining = Math.min(TURN_MS, remainingMs);
  const end = useRef(Infinity);
  const [seconds, setSeconds] = useState(Math.ceil(remaining / 1000));
  const [bar, animate] = useAnimate<HTMLDivElement>();

  useEffect(() => {
    // 같은 턴에 늦게 도착한 응답으로 제한 시간이 늘어나지 않게 한다.
    const now = performance.now();
    end.current = Math.min(end.current, now + remaining);
    const duration = Math.max(0, end.current - now);
    const element = bar.current;
    const moving = duration > 0 && typeof element.animate === "function"
      && !window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    const animation = moving ? animate(element, {
      transform: [`scaleX(${duration / TURN_MS})`, "scaleX(0)"],
    }, { duration: duration / 1000, ease: "linear" }) : undefined;

    let timer: ReturnType<typeof setTimeout>;
    function tick() {
      const left = Math.max(0, end.current - performance.now());
      setSeconds(Math.ceil(left / 1000));
      if (!moving) element.style.transform = `scaleX(${left / TURN_MS})`;
      if (left > 0) timer = setTimeout(tick, Math.ceil(left % 1000 || 1000));
    }

    tick();
    return () => {
      clearTimeout(timer);
      animation?.stop();
    };
  }, [animate, bar, remaining]);

  return { bar, seconds, expired: () => performance.now() >= end.current };
}
