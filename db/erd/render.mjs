import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join } from "node:path";

import { addLegend } from "./legend.mjs";

const archify = process.env.ARCHIFY ?? join(homedir(), ".codex/skills/archify/bin/archify.mjs");
const source = new URL("./schema.json", import.meta.url);
const spec = JSON.parse(readFileSync(source, "utf8"));
// Archify의 tag는 영역도 그리므로 표 안에서만 색을 지정한다.
const colors = { 코어: "#3478df", 일반: "#ed8725" };
const rules = spec.entities.map(entity => {
  const color = colors[entity.tag];
  if (!color) throw new Error(`분류를 확인하세요. ${entity.id}`);
  delete entity.tag;
  return `svg[data-erd-ui="cards"] [data-node-id="${entity.id}"] {
    --er-hue: ${color};
    --er-wash: color-mix(in srgb, var(--er-hue) 27%, var(--mask));
  }`;
}).join("\n");

const work = mkdtempSync(join(tmpdir(), "game-erd-"));
try {
  spec.meta.output = "schema.html";
  writeFileSync(join(work, "schema.json"), JSON.stringify(spec));
  execFileSync(process.execPath, [archify, "finalize", "erd", "schema.json", "schema.html",
    "--quality", spec.meta.quality_profile], { cwd: work, stdio: "inherit" });

  const css = `${rules}
    svg[data-erd-ui="cards"] [data-node-id] .er-table {
      fill: color-mix(in srgb, var(--er-hue) 6%, var(--mask));
      stroke: color-mix(in srgb, var(--er-hue) 75%, var(--lane-stroke));
    }`;
  const html = readFileSync(join(work, "schema.html"), "utf8");
  const marker = 'svg[data-erd-ui="cards"] .er-table-header';
  if (!html.includes(marker)) throw new Error("Archify의 ERD 스타일을 확인하세요.");
  const output = addLegend(html.replace(marker, css + "\n" + marker), colors);
  writeFileSync(join(work, "final.html"), output);
  execFileSync(process.execPath, [archify, "browser-check", "final.html"],
    { cwd: work, stdio: "inherit" });
  writeFileSync(new URL("./schema.html", import.meta.url), output);
} finally {
  rmSync(work, { recursive: true, force: true });
}
