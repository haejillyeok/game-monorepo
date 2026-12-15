import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import RootLayout, { metadata } from "./layout";
import Home from "./page";

test("한국어 문서에 게임 로비를 표시한다", () => {
  const html = renderToStaticMarkup(<RootLayout><Home /></RootLayout>);
  expect(html).toContain('<html lang="ko">');
  expect(html).toContain("<main><h1>게임 로비</h1></main>");
});

test("브라우저 탭 제목은 게임 로비다", () => {
  expect(metadata.title).toBe("게임 로비");
});
