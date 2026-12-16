import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { build } from "esbuild";

import { flows } from "./flows.mjs";

export async function bundle(file, folder) {
  const { outputFiles } = await build({
    entryPoints: ["docs/flows/viewer.jsx"],
    bundle: true,
    minify: true,
    write: false,
    outfile: "viewer.js",
    define: {
      LAYOUTS: JSON.stringify(flows.map((flow) => layout(flow, folder))),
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

// Archify가 검증한 상세도의 카드 위치와 우회 경로를 React Flow 좌표로 변환한다.
function layout(flow, folder) {
  const html = readFileSync(join(folder, flow.meta.output), "utf8");
  const svg = html.split("<!-- Edge labels -->")[1];
  const nodes = {};
  for (const node of flow.nodes) {
    const block = html.split(`id="node-${node.id}"`)[1].split("</g>")[0];
    const [, x, y, w, h] = block.match(/<rect x="([^"]+)" y="([^"]+)" width="([^"]+)" height="([^"]+)"/);
    nodes[node.id] = { x: x * 2.1, y: y * 1.72, w: w * 2.1, h: h * 1.72 };
  }
  const edges = {};
  for (const edge of flow.edges) {
    const key = `data-edge-id="${edge.id}"`;
    const path = html
      .split(key)[1]
      .split("/>")[0]
      .match(/ d="([^"]+)"/)[1];
    let i = 0;
    const d = path.replace(/[\d.]+/g, (n) => n * (i++ % 2 ? 1.72 : 2.1));
    const label = edge.label && svg.split(key)[1].match(/<text x="([^"]+)" y="([^"]+)"/);
    edges[edge.id] = { d, x: label && label[1] * 2.1, y: label && (label[2] - 3) * 1.72 };
  }
  return { nodes, edges };
}
