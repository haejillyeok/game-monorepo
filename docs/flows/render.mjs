import { execFileSync } from "node:child_process";
import { accessSync, copyFileSync, mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { join, resolve } from "node:path";

import { bundle } from "./build.mjs";
import { flows } from "./flows.mjs";

const archify = process.env.ARCHIFY ?? join(homedir(), ".codex/skills/archify/bin/archify.mjs");
const output = resolve("docs/flows");
const folder = resolve(".archify/workflow-game");
mkdirSync(folder, { recursive: true });
const cwd = mkdtempSync(join(folder, "build-"));

for (const flow of flows) {
  const html = flow.meta.output;
  const file = html.replace(".html", ".json");
  // 서버 구조는 현재 작업 트리의 파일을 지도에서 직접 연결한다.
  const candidate = flow.meta.repository ? flow : {
    ...flow,
    nodes: flow.nodes.map(({ sources, ...node }) => {
      for (const { path } of sources) accessSync(path);
      return node;
    }),
  };
  writeFileSync(join(cwd, file), JSON.stringify(candidate, null, 2));
  execFileSync(
    process.execPath,
    [
      archify,
      "finalize",
      "workflow",
      file,
      html,
      "--repo-root",
      process.cwd(),
      "--quality",
      flow.meta.quality_profile,
      "--json",
    ],
    { cwd, stdio: "inherit" },
  );
}

await bundle(join(cwd, "map.html"));
copyFileSync(join(cwd, "map.html"), join(output, "map.html"));

for (const { meta } of flows) {
  copyFileSync(join(cwd, meta.output), join(output, meta.output));
}
