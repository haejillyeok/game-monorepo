import React, { useState } from "react";
import { createRoot } from "react-dom/client";
import { BaseEdge, ReactFlow, Background, Handle, MarkerType, ReactFlowProvider, useReactFlow } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import "./viewer.css";
import { details } from "./detail-layouts.mjs";
import { flows, localSource } from "./flows.mjs";

const titles = ["전체 흐름", "진입", "객실", "접속과 이탈", "게임", "서버 구조", "객실 내부"];
const colors = ["#4f46e5", "#2563eb", "#0d9488", "#dd7026", "#7c3aed", "#0369a1", "#107358"];
const ports = { l: "left", r: "right", t: "top", b: "bottom" };

// 영역은 전체 지도와 같은 좌표계를 사용한다. 경계는 분기선 뒤에 그린다.
const regions = [
  {
    group: 1,
    title: [0, -38],
    path: "M8 -77 H467 Q505 -77 505 -39 V492 Q505 540 457 540 H8 Q-35 540 -35 497 V-34 Q-35 -77 8 -77 Z",
  },
  {
    group: 2,
    title: [246, 597],
    path: "M6 562 H490 Q526 562 550 526 L574 492 Q590 470 620 470 H848 Q884 470 884 506 V806 Q884 844 846 844 H267 Q230 844 202 813 L158 768 Q136 746 100 746 H6 Q-35 746 -35 705 V603 Q-35 562 6 562 Z",
  },
  {
    group: 4,
    title: [569, -38],
    path: "M572 -77 H1920 Q1965 -77 1965 -32 V618 Q1965 670 1913 670 H1090 Q1045 670 1018 624 L934 485 Q910 448 865 448 H572 Q530 448 530 406 V-35 Q530 -77 572 -77 Z",
  },
  {
    group: 3,
    title: [1080, 743],
    path: "M1077 703 H1920 Q1965 703 1965 748 V1004 Q1965 1050 1919 1050 H390 Q328 1050 328 988 V908 Q328 864 372 864 H850 Q904 864 935 819 L989 740 Q1015 703 1077 703 Z",
  },
];
const regionBox = { x: -35, y: -77, width: 2000, height: 1127 };

function Regions({ data }) {
  const { x, y, width, height, areas } = data;
  return (
    <svg className="regions" width={width} height={height} viewBox={[x, y, width, height].join(" ")}>
      {areas.map(({ group, label, title, path, sections }) => (
        <g key={label ?? group} color={colors[group]}>
          <path
            d={path}
            fill="currentColor"
            fillOpacity=".065"
            stroke="currentColor"
            strokeOpacity=".35"
            strokeWidth="2"
          />
          {sections?.map(([x, y, name]) => (
            <text key={name} x={x} y={y} fill="currentColor" fontSize="21" fontWeight="700">{name}</text>
          ))}
          <g transform={`translate(${title.join(" ")})`}>
            <rect x="0" y="-13" width="6" height="26" rx="3" fill="currentColor" />
            <text x="18" y="8" fill="currentColor" fontSize="26" fontWeight="800">
              {label ?? titles[group]}
            </text>
          </g>
        </g>
      ))}
    </svg>
  );
}

// 왼쪽에서 진입해 가운데에서 합류하고 오른쪽 결과로 갈라진다.
const overview = [
  [1, "home", 0, 0],
  [1, "session", 0, 185],
  [1, "create", 260, 155],
  [1, "choose", 0, 398],
  [1, "solo", 275, 335],
  [2, "lobby", 66, 605],
  [2, "wait", 340, 670],
  [2, "ready", 645, 705],
  [2, "check", 675, 505],
  [3, "grace", 835, 870],
  [3, "leave", 1105, 905],
  [1, "early", 1450, 860],
  [4, "start", 605, 305],
  [4, "input", 880, 288],
  [4, "judge", 1155, 288],
  [4, "retry", 1050, 87],
  [4, "next", 1445, 288],
  [4, "vote", 1460, 68],
  [4, "rank", 1740, 68],
  [4, "solo", 1740, 415],
  [4, "loss", 1110, 520],
  [3, "result", 1740, 795],
];
const routes = [
  [0, 1, "bt"],
  [1, 2, "rl", "없음"],
  [1, 3, "bt", "세션 유효"],
  [2, 3, "bt"],
  [3, 4, "rl", "1인"],
  [3, 5, "bt", "멀티"],
  [5, 6, "rl", "생성 / 입장"],
  [6, 7, "rl", "손님"],
  [7, 8, "tb", "준비"],
  [8, 12, "tb", "전원 준비"],
  [4, 12, "rl", "객실 생략"],
  [12, 13, "rl"],
  [13, 14, "rl", "제출"],
  [14, 15, "tb", "무효 / 한방"],
  [15, 13, "lt", "재입력", "return"],
  [14, 16, "rl", "인정 + 득점"],
  [13, 20, "bl", "만료"],
  [20, 16, "rb", "턴 종료"],
  [16, 13, "tt", "다음 턴", "return"],
  [16, 19, "rl", "1인 완주"],
  [16, 17, "tb", "AI 추리 완주"],
  [17, 18, "rl", "집계"],
  [13, 9, "bt", "게임 중 끊김"],
  [6, 9, "bt", "연결 끊김"],
  [6, 10, "bt", "직접 퇴장"],
  [9, 6, "lb", "대기 복귀", "return"],
  [9, 13, "tb", "게임 복귀", "return"],
  [9, 10, "rl", "기한 만료"],
  [10, 11, "rl", "게임 중 한 명만 남음"],
  [11, 21, "rl", "즉시"],
  [16, 18, "tb", "사람끼리 완주"],
];

// 곡선의 시작점과 끝점은 각 카드의 경계에 맞춘다.
const detours = {
  "2-3": { d: "M355 270 C355 325 155 290 155 398" },
  "16-13": { d: "M1480 288 C1420 -60 915 -60 915 288", x: 1200, y: 27 },
  "16-18": { d: "M1630 288 C1650 212 1845 282 1845 183", x: 1742, y: 244 },
  "16-17": { d: "M1570 288 C1570 235 1555 232 1555 183", x: 1560, y: 234 },
  "13-9": { d: "M956 403 C968 590 995 715 995 870", x: 989, y: 733 },
  "9-13": { d: "M888 870 C888 689 903 535 912 403", x: 895, y: 615 },
  "9-6": { d: "M835 962 C500 962 370 995 370 785", x: 568, y: 960 },
  "6-10": { d: "M545 785 C625 895 1195 786 1195 905", x: 1050, y: 846 },
  "6-9": { d: "M475 785 C475 898 635 893 835 903", x: 623, y: 894 },
};

const starts = ["home", "home", "lobby", "first", "start", "edge", "register"];
const ends = [["rank", "solo", "result"], ["result"], [], ["closed", "result"], ["rank", "solo"], [], ["stop"]];

function Route({ data, style, markerEnd, label, labelStyle, labelBgStyle }) {
  return (
    <BaseEdge
      path={data.d}
      style={style}
      markerEnd={markerEnd}
      label={label}
      labelX={data.x}
      labelY={data.y}
      labelStyle={labelStyle}
      labelBgStyle={labelBgStyle}
    />
  );
}
const edgeTypes = { route: Route };

function graph(page) {
  const flow = flows[page - 1];
  const layout = flow && details[flow.meta.output];
  const nodes = (
    flow ? flow.nodes.map((n) => [page, n.id, ...layout.nodes[n.id]]) : overview
  ).map(([group, id, x, y], i) => {
    const node = flows[group - 1].nodes.find((n) => n.id === id);
    const area = layout?.regions.find((r) => r.members.includes(id));
    const terminal =
      id === starts[page]
        ? "start"
        : ends[page].includes(id) && !(group === 1 && id === "solo")
          ? "end"
          : node.href && page
            ? "link"
            : undefined;
    return {
      style: layout && { width: 210, height: 115 },
      id: flow ? id : String(i),
      type: "step",
      position: { x, y },
      data: { ...node, group, terminal, region: area?.group ?? (!page && id === "early" ? 3 : group) },
    };
  });
  const links = flow
    ? flow.edges.map((e) => {
        const a = nodes.find((n) => n.id === e.from).position;
        const b = nodes.find((n) => n.id === e.to).position;
        const vertical = Math.abs(a.x - b.x) < Math.abs(a.y - b.y);
        const sides = vertical ? (a.y < b.y ? "bt" : "tb") : a.x < b.x ? "rl" : "lr";
        return [e.from, e.to, sides, e.label, e.role];
      })
    : routes;
  const edges = links.map(([a, b, sides, label, role], i) => {
    const color = role === "return" ? "#805ad5" : role === "error" ? "#dc5462" : "#8291a9";
    const key = a + "-" + b;
    const curve = layout?.curves[key];
    const data = curve ? { d: curve[0], x: curve[1], y: curve[2] } : !page ? detours[key] : undefined;
    return {
      data,
      id: String(i),
      source: String(a),
      target: String(b),
      sourceHandle: sides[0],
      targetHandle: sides[1],
      type: data ? "route" : "default",
      pathOptions: { borderRadius: 16, offset: 26 },
      label,
      labelStyle: { fontSize: 15, fontWeight: 600, fill: "#435169" },
      labelBgStyle: { fill: "#f7f9fc" },
      style: { stroke: color, strokeWidth: 2.5, strokeDasharray: role === "return" ? "6 4" : undefined },
      markerEnd: { type: MarkerType.ArrowClosed, color, width: 17, height: 17 },
    };
  });
  const bounds = layout ? { x: 0, y: 0, width: layout.width, height: layout.height } : regionBox;
  nodes.unshift({
    id: "regions",
    type: "regions",
    data: { ...bounds, areas: layout?.regions ?? regions },
    position: { x: bounds.x, y: bounds.y },
    style: { width: bounds.width, height: bounds.height, pointerEvents: "none" },
    zIndex: -1,
    selectable: false,
    focusable: false,
    draggable: false,
  });
  return { nodes, edges, bounds };
}

function Step({ data }) {
  const { region: group, label, tag, sublabel } = data;
  return (
    <article data-terminal={data.terminal} style={{ "--accent": colors[group] }}>
      {Object.entries(ports).map(([key, position]) => (
        <Handle key={key} type="source" id={key} position={position} />
      ))}
      <small>
        {data.terminal === "start"
          ? "▶　시작"
          : data.terminal === "end"
            ? "⚑　종료"
            : data.terminal === "link"
              ? "↗　상세 이동"
              : data.group === 5 ? tag.split(" ")[0] : titles[group]}
      </small>
      <strong>{label}</strong>
      <div>{sublabel}</div>
      <footer>
        {tag.split(" / ").map((value) => (
          <span key={value} data-runtime={value.split(" ")[0]} data-status={value.slice(value.indexOf(" ") + 1)}>
            {value}
          </span>
        ))}
      </footer>
    </article>
  );
}
const nodeTypes = { step: Step, regions: Regions };
const maps = titles.map((_, i) => graph(i));
function MapView({ page, change }) {
  const [detail, setDetail] = useState(null);
  const { setViewport, zoomIn, zoomOut } = useReactFlow();
  const container = React.useRef(null);
  const { nodes, edges, bounds } = maps[page];
  const resize = React.useCallback(() => {
    const { clientWidth: w, clientHeight: h } = container.current;
    const zoom = Math.min((w - 40) / bounds.width, (h - 48) / bounds.height, 1.35);
    setViewport({
      zoom,
      x: (w - bounds.width * zoom) / 2 - bounds.x * zoom,
      y: (h - bounds.height * zoom) / 2 - bounds.y * zoom,
    });
  }, [bounds, setViewport]);
  React.useEffect(() => {
    const observer = new ResizeObserver(resize);
    observer.observe(container.current);
    return () => observer.disconnect();
  }, [resize]);
  return (
    <main ref={container}>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        edgeTypes={edgeTypes}
        nodeTypes={nodeTypes}
        connectionMode="loose"
        onInit={resize}
        minZoom={0.05}
        nodesDraggable={false}
        nodesConnectable={false}
        deleteKeyCode={null}
        onNodeClick={(_, node) => setDetail(node.type === "step" ? node.data : null)}
        onPaneClick={() => setDetail(null)}
      >
        <Background gap={18} color="#bfccde" size={1.1} />
      </ReactFlow>
      <section>
        <button onClick={() => zoomOut()}>−</button>
        <button onClick={resize}>화면 맞춤</button>
        <button onClick={() => zoomIn()}>+</button>
      </section>
      {detail && (
        <aside>
          <button onClick={() => setDetail(null)}>닫기</button>
          <h3>{detail.label}</h3>
          {detail.tag}
          <p>{detail.sublabel}</p>
          <p>{detail.explanation}</p>
          {detail.sources.filter((s, i, all) => all.findIndex((other) => other.path === s.path) === i).map((s) => (
            <a
              key={s.path}
              href={localSource(s) || !flows[detail.group - 1].meta.repository ? "../../" + s.path :
                flows[0].meta.repository.url.replace(/\.git$/, "") +
                "/blob/" +
                flows[0].meta.repository.revision +
                "/" +
                s.path +
                (s.line ? "#L" + s.line + "-L" + s.end_line : "")
              }
              target="_blank"
              rel="noreferrer"
            >
              {s.path}
            </a>
          ))}
          {(!page || detail.href) && (
            <button
              onClick={() =>
                change(detail.href ? flows.findIndex((f) => f.meta.output === detail.href) + 1 : detail.group)
              }
            >
              상세 흐름 보기 →
            </button>
          )}
        </aside>
      )}
    </main>
  );
}

function App() {
  const [page, change] = useState(Math.max(0, titles.indexOf(decodeURIComponent(location.hash.slice(1)))));
  return (
    <>
      <header>
        <b>
          해질녘 <em>/</em> 끝말잇기
        </b>
        <nav>
          {titles.map((title, i) => (
            <button key={title} aria-pressed={i === page} onClick={() => change(i)}>
              {title}
            </button>
          ))}
        </nav>
        <div className="legend">
          <span data-runtime="FE">FE 웹</span>
          <span data-runtime="Go">Go 객실과 게임</span>
          <span data-runtime="FastAPI">FastAPI 외부 진입과 계정</span>
        </div>
      </header>
      <ReactFlowProvider key={page}>
        <MapView page={page} change={change} />
      </ReactFlowProvider>
    </>
  );
}
createRoot(document.querySelector("#root")).render(<App />);
