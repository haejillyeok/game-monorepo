"use client";

import { useEffect } from "react";

export function Toast({ message, clear }: { message: string; clear: (value: string) => void }) {
  useEffect(() => {
    const timer = setTimeout(() => clear(""), 3000);
    return () => clearTimeout(timer);
  }, [message, clear]);

  return (
    <p role="status" className="pointer-events-none fixed bottom-[12dvh] max-w-[90vw] rounded-md bg-paper px-5 py-3 font-brush text-2xl text-wood shadow-md">
      {message}
    </p>
  );
}
