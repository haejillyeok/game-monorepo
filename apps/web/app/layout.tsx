import "@fontsource/nanum-brush-script";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata = { title: "호텔 해질녘" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return <html lang="ko"><body>{children}</body></html>;
}
