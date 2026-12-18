import type { ComponentProps } from "react";

export function GameInput(props: Omit<ComponentProps<"input">, "className">) {
  return (
    <input
      className="block min-w-0 w-full bg-[url('/ui/input.webp')] bg-size-[100%_100%] px-3 py-2 text-wood"
      {...props}
    />
  );
}
