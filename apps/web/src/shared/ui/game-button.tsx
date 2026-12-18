import type { ComponentProps } from "react";

type Props = Omit<ComponentProps<"button">, "className">;

export function GameButton(props: Props) {
  return (
    <button
      type="button"
      className="grid aspect-72/17 min-h-12 w-full cursor-pointer place-items-center bg-[url('/ui/button-frame.webp')] bg-contain bg-center bg-no-repeat font-brush text-action text-white transition hover:brightness-115 active:scale-95 disabled:cursor-wait disabled:brightness-90 motion-reduce:transition-none"
      {...props}
    />
  );
}
