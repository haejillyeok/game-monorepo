import type { ReactNode } from "react";

export function GameScreen({ children }: { children: ReactNode }) {
  return (
    <main className="@container mx-auto min-h-dvh max-w-game bg-[url('/entry/hotel.png')] bg-cover bg-center">
      <div className="flex min-h-dvh flex-col items-center bg-[url('/entry/shade.png')] bg-cover bg-center pb-10 text-center">
        {children}
      </div>
    </main>
  );
}
