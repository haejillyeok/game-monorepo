import assert from "node:assert/strict";
import test from "node:test";
import { addLegend } from "./legend.mjs";

for (const [width, expected] of [[550, [298, 298]], [450, [298, 322]], [350, [322, 322]]]) {
  test(`범례 너비 ${width}`, () => {
    const html = `<svg viewBox="0 0 ${width} 314" data-erd-ui="cards">
      <g data-legend=""><g data-legend-x="24" data-legend-baseline="298" data-legend-width="270"></g></g>
    </svg>`;
    const result = addLegend(html, { 코어: "blue", 일반: "orange" });
    assert.deepEqual([...result.matchAll(/<text x="\d+" y="(\d+)"/g)].map(m => Number(m[1])), expected);
    assert.ok(result.includes(`viewBox="0 0 ${width} ${expected.at(-1) + 16}"`));
  });
}
