import { writeFileSync } from "node:fs";
import { build } from "esbuild";

import { details } from "./detail-layouts.mjs";
import { flows } from "./flows.mjs";

function checkLayout({ meta, nodes, edges }) {
  const layout = details[meta.output];
  const members = layout.regions.flatMap((area) => area.members);
  const ids = nodes.map((node) => node.id).sort().join(" ");
  if (ids !== members.sort().join(" ") || ids !== Object.keys(layout.nodes).sort().join(" ")) {
    throw new Error(`${meta.output}의 카드마다 위치와 영역을 하나씩 지정하세요.`);
  }

  for (const [i, { id }] of nodes.entries()) {
    const [x, y] = layout.nodes[id];
    if (x < 0 || y < 0 || x + 210 > layout.width || y + 115 > layout.height) {
      throw new Error(`${meta.output}에서 ${id} 카드가 화면을 벗어납니다.`);
    }
    for (const other of nodes.slice(i + 1)) {
      const [a, b] = layout.nodes[other.id];
      if (Math.abs(x - a) < 210 && Math.abs(y - b) < 115) {
        throw new Error(`${meta.output}에서 ${id}와 ${other.id} 카드가 겹칩니다.`);
      }
    }
  }
  for (const key of Object.keys(layout.curves)) {
    if (!edges.some((edge) => edge.id === key)) {
      throw new Error(`${meta.output}에 ${key} 경로가 없습니다.`);
    }
  }
}

export async function bundle(file) {
  flows.forEach(checkLayout);
  const { outputFiles } = await build({
    entryPoints: ["docs/flows/viewer.jsx"],
    bundle: true,
    minify: true,
    write: false,
    outfile: "viewer.js",
    define: {
      "process.env.NODE_ENV": '"production"',
    },
  });
  const content = (ext) => outputFiles.find((f) => f.path.endsWith(ext)).text;
  writeFileSync(
    file,
    `<!doctype html><html lang="ko"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>해질녘 | 끝말잇기 흐름도</title><style>${content(".css")}</style>
    <div id="root"></div><script>${content(".js")}</script></html>`,
  );
}
