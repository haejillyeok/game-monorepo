import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import Home from "./page";

test("홈 화면에 게임 로비 제목을 표시한다", () => {
  expect(renderToStaticMarkup(<Home />)).toContain("<h1>게임 로비</h1>");
});
