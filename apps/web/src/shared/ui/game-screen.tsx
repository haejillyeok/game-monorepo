import type { ReactNode } from "react";

const backgrounds = {
  entry: { image: "/entry/hotel.webp", shade: "#0e071247" },
  lobby: { image: "/lobby/bg.webp", shade: "#130c0442" },
};

type Props = { scene?: keyof typeof backgrounds; children: ReactNode };

export function GameScreen({ scene = "lobby", children }: Props) {
  const { image, shade } = backgrounds[scene];
  const backgroundImage = `linear-gradient(${shade}, ${shade}), url('${image}')`;

  return (
    <main
      className="@container mx-auto flex h-dvh max-w-game flex-col items-center overflow-y-auto overscroll-y-none bg-cover bg-center text-center *:shrink-0"
      style={{ backgroundImage }}
    >
      <link rel="preload" as="image" href={image} fetchPriority="high" />
      {children}
    </main>
  );
}
