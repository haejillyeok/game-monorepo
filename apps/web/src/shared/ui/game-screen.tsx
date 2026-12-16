import type { ReactNode } from "react";

type Props = {
  background: string;
  overlay?: string;
  children: ReactNode;
};

export function GameScreen({ background, overlay, children }: Props) {
  const backgroundImage = [overlay, background].filter(Boolean).map(path => `url("${path}")`).join(", ");

  return (
    <main
      className="@container mx-auto flex min-h-dvh max-w-game flex-col items-center bg-cover bg-center text-center"
      style={{ backgroundImage }}
    >
      {children}
    </main>
  );
}
