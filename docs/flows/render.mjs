import { execFileSync } from "node:child_process";
import { accessSync, copyFileSync, mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { join, resolve } from "node:path";

import { bundle } from "./build.mjs";
import { flows, localSource } from "./flows.mjs";

const archify = process.env.ARCHIFY ?? join(homedir(), ".codex/skills/archify/bin/archify.mjs");
const output = resolve("docs/flows");
const folder = resolve(".archify/workflow-game");
mkdirSync(folder, { recursive: true });
const cwd = mkdtempSync(join(folder, "build-"));

for (const flow of flows) {
  const html = flow.meta.output;
  const file = html.replace(".html", ".json");
  // 커밋된 근거는 Archify가 검증한다. 작업 트리의 근거는 존재를 검사하고 지도에서 직접 연결한다.
  const candidate = {
    ...flow,
    nodes: flow.nodes.map(({ sources, ...node }) => {
      for (const { path } of sources) accessSync(path);
      if (!flow.meta.repository) return node;
      const committed = sources.filter((s) => !localSource(s));
      if (!committed.length) throw new Error(node.id + "의 커밋 근거가 없습니다.");
      return { ...node, sources: committed };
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
