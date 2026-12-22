const repository = {
  url: "https://github.com/haejillyeok/game-monorepo.git",
  revision: "cc7097a230a7646897a2d7f001fcd59e3f6f0bd5",
};

const source = (path, line, end_line) => ({ path, line, end_line });
const go = (file) => source(`apps/api/game/internal/${file}.go`);
const room = go("rooms/room");
const actor = go("rooms/actor");
const quickJoin = go("rooms/lobby");
const main = source("apps/api/game/main.go");
const stream = source("apps/api/bootstrap/game_stream.py");
const gateway = source("apps/api/bootstrap/game_gateway.py");
const accounts = source("apps/api/accounts.py");
const deployment = source("apps/api/docs/adr/0057-fastapi-gateway.md");
export const localSource = ({ path }) => path.startsWith("apps/api/game/") || path === stream.path || path === gateway.path || path === accounts.path || path === deployment.path;
const guest = source("apps/api/domains/users/presentation/router.py", 26, 72);
const presence = go("rooms/subscription");
const entry = source("apps/web/src/views/entry/ui/entry-page.tsx", 1, 17);
const lobby = source("apps/web/src/views/lobby/ui/lobby-page.tsx", 1, 62);
const roomClient = source("apps/web/src/entities/room/api/rooms.ts");
const roomView = source("apps/web/src/views/room/ui/room-page.tsx");
const controls = source("apps/web/src/features/room-controls/room-controls.tsx");
const roomAccess = source("apps/web/src/features/room-access/model/use-room-access.ts");
const roomList = source("apps/web/src/features/room-access/model/use-room-list.ts");
const roomConnection = source("apps/web/src/entities/room/model/use-room-connection.ts");
const roomRoute = source("apps/web/app/rooms/[roomId]/page.tsx");
const roomPolicy = source("apps/web/docs/adr/0005-room-connection.md");
const implemented = "FE 구현 / Go 구현";
const enterLobby = source("apps/web/src/features/enter-lobby/model/enter-lobby.ts", 1, 7);
const session = source("apps/web/src/entities/guest/api/guest.ts", 13, 28);
const search = go("transport/request");
const human = source("docs/adr/0021-human-play.md");
const rules = [
  "0001-play-modes",
  "0002-room-lifecycle",
  "0003-word-validation",
  "0004-word-scoring",
  "0005-ai-voting",
  "0006-ranking",
  "0007-player-departure",
  "0012-room-presence",
].map((name) => source(`docs/adr/${name}.md`));
const [mode, waiting, turn, score, vote, ranking, departure, connection] = rules;

const api = "FE 미구현 / Go 구현";
const planned = "FE 미구현 / BE 미구현";
// 웹 구현은 고정한 커밋을, 새 서버 구현은 작업 트리를 가리킨다.
const gameScreen = source("apps/web/src/features/word-chain/word-chain.tsx");
const wordChain = go("games/wordchain/match");
const lexicon = go("games/wordchain/lexicon");
const humanGame = [human, gateway, wordChain, gameScreen];

function step(id, lane, col, label, sublabel, tag, sources, href, explanation) {
  return {
    id,
    lane,
    col,
    label,
    sublabel,
    tag,
    sources,
    href,
    explanation,
    type: tag === planned ? "external" : tag.startsWith("FE 구현") || tag.startsWith("FE 일부") ? "frontend" : "backend",
  };
}

function flow(name, title, lanes, nodes, routes) {
  return {
    schema_version: 2,
    diagram_type: "workflow",
    meta: {
      title,
      locale: "ko",
      quality_profile: "showcase",
      repository: ["server", "runtime"].includes(name) ? undefined : repository,
      output: name + ".html",
      parentHref: name === "index" ? undefined : "index.html",
      legend: { mode: "hidden" },
    },
    lanes: Object.entries(lanes).map(([id, label]) => ({ id, label })),
    nodes,
    edges: routes.map(([from, to, label, role]) => ({
      id: from + "-" + to,
      from,
      to,
      label,
      role,
      variant: role === "return" ? "dashed" : role === "error" ? "security" : "default",
    })),
  };
}

export const flows = [
  flow(
    "index",
    "끝말잇기 | 진입부터 결과까지",
    { entry: "서비스 진입", solo: "1인 대결", multi: "멀티플레이", exit: "이탈 처리" },
    [
      step("home", "entry", 0, "호텔 해질녘", "바로 입장", "FE 구현 / BE 해당 없음", [entry]),
      step("session", "entry", 1, "내 정보 조회", "게스트 쿠키 확인", "FE 구현 / FastAPI 구현", [enterLobby, session, guest, accounts]),
      step("create", "entry", 2, "게스트 생성", "쿠키 발급", "FE 구현 / FastAPI 구현", [enterLobby, session, guest, accounts]),
      step("choose", "entry", 3, "모드 선택", "사람끼리 먼저 지원", "FE 일부 / BE 해당 없음", [human, waiting, lobby]),
      step("solo", "solo", 3, "AI와 바로 시작", "사람 1명", planned, [mode, waiting]),
      step("room", "multi", 3, "객실 입장과 준비", "손님 준비와 취소", implemented, [lobby, controls, room], "room.html"),
      step("start", "multi", 4, "방장이 시작", "객실 상태 변경", implemented, [controls, room]),
      step("play", "solo", 4, "끝말잇기", "사람끼리 8라운드", implemented, humanGame, "game.html"),
      step("result", "solo", 5, "결과 공개", "사람끼리 점수순", implemented, humanGame),
      step(
        "leave",
        "exit",
        4,
        "연결 종료와 퇴장",
        "직접 퇴장과 연결 유예",
        implemented,
        [roomConnection, presence, connection],
        "presence.html",
      ),
      step("early", "exit", 5, "멀티 조기 종료", "현재 점수 공개", implemented, humanGame),
    ],
    [
      ["home", "session"],
      ["session", "create", "세션 없음"],
      ["create", "choose"],
      ["session", "choose", "유효", "branch"],
      ["choose", "solo", "1인"],
      ["choose", "room", "멀티"],
      ["room", "start", "전원 준비"],
      ["solo", "play"],
      ["start", "play"],
      ["play", "result", "완주"],
      ["room", "leave", "대기 중"],
      ["start", "leave", "진행 중"],
      ["leave", "early", "진행 중 1명"],
      ["early", "result", "즉시"],
    ],
  ),
  flow(
    "room",
    "객실 | 입장 경로와 시작 조건",
    { host: "방장", join: "객실 찾기", quick: "빠른 입장", fail: "입장 실패" },
    [
      step("lobby", "join", 0, "멀티플레이", "입장 방법 선택", "FE 구현 / BE 해당 없음", [waiting, lobby]),
      step("reserve", "host", 1, "객실 예약", "이름과 공개 여부", implemented, [roomAccess, roomClient, room]),
      step("settings", "host", 3, "방장 설정", "이름과 비밀번호", implemented, [controls, room]),
      step("search", "join", 1, "번호나 이름 검색", "활성 탭에서 5초마다 갱신", implemented, [
        search,
        roomList,
        go("rooms/queries"),
      ]),
      step("verify", "join", 2, "참가 여부 확인", "전원 만료 시 입장 보류", implemented,
        [roomAccess, roomClient, room], undefined,
        "기존 참가자가 모두 만료되면 퇴장 처리 중에도 새 손님을 받지 않는다. 일부만 만료됐다면 정원과 권한을 확인한다."),
      step("quick", "quick", 1, "빠른 입장", "본인 입장 결과 먼저 확인", implemented, [roomAccess, roomClient, quickJoin], undefined,
        "같은 사용자의 진행 중인 요청이나 미확인 입장이 있으면 보류한다. 성공 응답이 유실돼도 첫 연결 전까지 같은 객실을 반환하며 기한은 연장하지 않는다. 새 후보는 오래된 공개 객실부터 확인하며 다른 참가자의 퇴장 확인이 끝나지 않은 후보는 건너뛴다."),
      step(
        "reject",
        "fail",
        2,
        "입장 불가",
        "다른 객실 찾기",
        implemented,
        [roomAccess, room, quickJoin],
        undefined,
        "놀이 중이거나 정원이 찬 객실은 신규 입장을 제한한다. 기존 참가자는 다시 입장하지 않고 복귀한다. 비밀번호 오류와 빠른 입장 후보 소진도 실패로 처리한다.",
      ),
      step("wait", "join", 3, "객실 접속", "새 손님은 준비 전", implemented, [presence, waiting, source("docs/adr/0018-waiting-chat.md"), source("apps/api/docs/adr/0043-room-chat.md")], undefined,
        "대기 중 연결된 참가자는 같은 객실에서 채팅할 수 있다. 한 번에 300자까지, 3초에 5건까지 보낼 수 있다. 서버가 비속어를 가려 전달한다."),
      step("ready", "join", 4, "손님 준비와 취소", "손님만 변경 가능", implemented, [controls, room]),
      step("check", "host", 4, "방장 시작 요청", "참가자 확정 후 시작", implemented, [human, controls, room], undefined,
        "사람끼리 대결은 방장을 포함해 2~4명이 참가한다. 손님이 한 명 이상이고 모두 준비해야 한다. 입퇴장 확인이나 만료 재시도가 남아 있으면 시작을 보류한다."),
      step("start", "host", 5, "게임 진행 상태", "준비 표시 초기화", implemented, [roomView, room], "game.html"),
      step("exit", "quick", 3, "퇴장과 재접속", "참가 확인 후 복귀", implemented, [roomAccess, roomConnection, presence], "presence.html"),
    ],
    [
      ["lobby", "reserve", "생성"],
      ["reserve", "wait"],
      ["lobby", "search", "목록"],
      ["search", "verify", "선택"],
      ["verify", "wait", "입장 / 복귀"],
      ["verify", "reject", "일반 거절", "error"],
      ["lobby", "quick"],
      ["verify", "quick", "후보 탈락", "return"],
      ["quick", "verify", "후보"],
      ["quick", "reject", "보류 또는 후보 없음", "error"],
      ["reject", "lobby", "재시도", "return"],
      ["wait", "settings", "방장"],
      ["settings", "wait", "저장", "return"],
      ["wait", "ready", "손님"],
      ["wait", "exit"],
      ["ready", "check"],
      ["check", "ready", "조건 미달", "return"],
      ["check", "start", "전원 준비"],
    ],
  ),
  flow(
    "presence",
    "접속 | 연결 유지와 퇴장 확정",
    { live: "객실 연결", grace: "연결 유예", leave: "퇴장 확정", game: "게임 중 이탈" },
    [
      step("first", "live", 0, "객실 URL 열기", "참가 여부 확인", implemented, [
        roomRoute, roomConnection, presence,
      ], undefined, "처음 입장하거나 서버가 재시작하면 연결 기한은 20초다. 승인 실패나 취소 시 원래 기한과 빠른 입장 결과를 유지한다."),
      step("live", "live", 1, "객실 연결 유지", "승인 후 탭별 연결 확정", implemented, [roomClient, roomConnection, gateway, presence], undefined, "소켓을 승인한 뒤에도 같은 입장 기록과 유효한 접속 기한을 확인해야 연결이 확정된다."),
      step("grace", "grace", 1, "자동 재접속", "마지막 연결 후 10초", implemented, [roomConnection, presence, connection], undefined, "연결 장애가 계속되면 수동 재연결을 안내한다. 세션이 만료되면 진입 화면으로 이동한다."),
      step("leave", "leave", 1, "모든 탭 퇴장", "참여한 탭은 로비로", implemented, [
        roomConnection, roomPolicy, actor,
      ], undefined, "한 탭에서 나가면 다른 탭도 소켓 종료 후 참가 여부를 다시 확인한다. 퇴장이 확정되면 같은 객실을 연 모든 탭이 로비로 돌아간다. 게스트 계정은 유지한다."),
      step("closed", "leave", 0, "객실 폐쇄", "마지막 참가자 퇴장", api, [room, departure]),
      step("host", "leave", 2, "남은 참가자 확인", "방장 이탈 시 위임", implemented, [roomView, room, waiting]),
      step("wait", "grace", 2, "대기 유지", "재입장 가능", api, [waiting, room], "room.html"),
      step("skip", "game", 2, "게임 계속", "이탈자 턴 건너뛰기", implemented, humanGame, "game.html"),
      step("finish", "game", 3, "객실 즉시 종료", "투표 생략", implemented, [human, roomView, room]),
      step("result", "game", 4, "현재 점수 공개", "남은 라운드 생략", implemented, humanGame),
    ],
    [
      ["first", "live", "연결"],
      ["first", "leave", "퇴장 확인"],
      ["live", "grace", "마지막 탭 끊김"],
      ["grace", "live", "기한 내 복귀", "return"],
      ["grace", "leave", "만료"],
      ["live", "leave", "직접 퇴장"],
      ["leave", "closed", "0명"],
      ["leave", "host", "잔류"],
      ["host", "wait", "대기 중"],
      ["host", "skip", "진행 중 2명 이상"],
      ["host", "finish", "진행 중 1명"],
      ["finish", "result"],
    ],
  ),
  flow(
    "game",
    "게임 | 턴 판정부터 최종 순위까지",
    { retry: "같은 턴", play: "끝말잇기", timeout: "시간 초과와 승패", vote: "멀티 투표" },
    [
      step("start", "play", 0, "참가자 구성", "기본은 사람 2~4명", implemented, humanGame, undefined,
        "사람끼리 대결은 빈자리를 채우지 않는다. 추후 1인 대결과 AI 추리 대결에만 AI 한 명을 추가한다. 멀티플레이에서는 역할을 무작위로 배정한다."),
      step("input", "play", 1, "단어 입력", "턴당 10초", implemented, [turn, wordChain, gameScreen]),
      step(
        "judge",
        "play",
        2,
        "단어 판정",
        "길이와 사전, 끝 글자",
        implemented,
        [lexicon, wordChain, gameScreen],
        undefined,
        "두 글자 이상이어야 한다. 표준국어대사전 명사 목록, 앞 단어의 마지막 글자, 게임 내 중복 여부를 확인한다. 첫 글자와 한방 단어 판정에 모두 두음법칙을 적용한다.",
      ),
      step(
        "retry",
        "retry",
        2,
        "감점 누적",
        "한방 단어는 0점",
        implemented,
        [lexicon, wordChain, gameScreen],
        undefined,
        "중복은 -10점, 오탈자나 없는 단어는 -5점이다. 입력마다 가장 큰 감점 하나만 적용하며 타이머는 유지한다.",
      ),
      step(
        "gain",
        "play",
        3,
        "남은 시간으로 득점",
        "+1 / +3 / +5 / +10",
        implemented,
        [score, lexicon, gameScreen],
        undefined,
        "남은 시간이 8초 이상이면 10점, 5초 이상이면 5점, 3초 이상이면 3점, 0초 초과면 1점이다.",
      ),
      step("loss", "timeout", 1, "시간 초과", "10점 감점", implemented, [score, wordChain, gameScreen]),
      step("next", "play", 4, "턴 종료", "8라운드 완료 확인", implemented, [turn, wordChain, gameScreen]),
      step("solo", "timeout", 5, "1인 승패", "AI와 점수 비교", planned, [ranking]),
      step("vote", "vote", 4, "AI 후보 지목", "선택 후 투표 확정", planned, [vote]),
      step("pending", "vote", 3, "투표 대기", "미참여는 0점", planned, [vote]),
      step(
        "rank",
        "vote",
        5,
        "사람만 순위 계산",
        "기본은 단어 점수순",
        implemented,
        humanGame,
        undefined,
        "사람끼리 대결은 단어 점수가 같으면 공동 순위다. 종료 후 방장이 재대결을 선택하면 모두 같은 객실에서 다시 준비한다. AI 추리 대결에서만 동점일 때 정답자가 앞선다. AI를 맞히면 +30점, 사람을 고르면 -10점이다. 지목받은 사람은 표마다 10점을 잃는다. 단어 점수와 합산한 뒤 정답 여부도 같으면 공동 순위다.",
      ),
      step("leave", "retry", 0, "멀티 이탈", "확정 후 복귀 불가", implemented, [room, departure], "presence.html"),
    ],
    [
      ["start", "input"],
      ["start", "leave", "진행 중 이탈"],
      ["input", "judge", "제출"],
      ["judge", "retry", "무효 또는 한방"],
      ["retry", "input", "남은 시간", "return"],
      ["input", "loss", "만료"],
      ["judge", "gain", "인정"],
      ["loss", "next"],
      ["gain", "next"],
      ["next", "input", "다음 턴", "return"],
      ["next", "solo", "1인 완주"],
      ["next", "rank", "사람끼리 완주"],
      ["next", "vote", "AI 추리 완주"],
      ["vote", "pending", "미제출자 있음"],
      ["vote", "rank", "전원 제출"],
      ["pending", "rank", "전원 제출 또는 마감"],
    ],
  ),
  deploymentFlow(),
  serverFlow(),
];

function deploymentFlow() {
  const worker = source("infra/deploy/web/worker.mjs");
  const router = go("transport/http");
  const backend = "Go 구현";
  const python = "FastAPI 구현";
  return flow(
    "server",
    "단일 컨테이너 | Go와 FastAPI의 요청 처리",
    { game: "Go / 객실과 게임", api: "HTTP와 실시간 상태", users: "FastAPI / 계정과 명세", data: "공유 저장소" },
    [
      step("edge", "api", 0, "Worker와 GameApi", "HTTP와 WebSocket", "Cloudflare", [worker], undefined,
        "Worker는 API 요청을 game이라는 같은 컨테이너로 전달한다. 나머지 웹 요청은 Next.js가 처리한다."),
      step("gateway", "api", 1, "FastAPI 진입점", "HTTP, WebSocket :8000", python, [accounts, gateway, stream, main, source("apps/api/Dockerfile"), deployment], undefined,
        "외부 요청은 모두 FastAPI에서 받는다. 객실 HTTP 요청과 WebSocket 메시지를 전용 Unix 소켓으로 Go에 전달한다. Go는 외부 포트를 열지 않는다."),
      step("auth", "game", 2, "객실 요청 인증", "쿠키와 참가 자격 확인", backend, [router, go("transport/auth"), go("transport/socket")], undefined,
        "Go가 게스트 쿠키를 검증한다. 제출은 DB 갱신 조건에서 활성 사용자와 참가자 순서를 확인한다."),
      step("queue", "game", 3, "객실별 대기열", "입퇴장, 준비, 기한 관리", backend, [actor, go("rooms/schedule"), room], "runtime.html",
        "객실마다 하나의 goroutine이 요청과 기한을 순서대로 처리한다. 객실 내부 탭에서 빠른 입장, 재접속, 저장 복구를 볼 수 있다."),
      step("play", "game", 4, "끝말잇기", "판정, 점수, 결과 계산", backend, [go("games/contracts"), wordChain, lexicon], "game.html",
        "게임 규칙은 객실 관리와 분리한다. 읽기 전용 명사 색인은 이미지에 포함한다."),
      step("save", "api", 4, "변경 확정", "버전 검사와 결과 저장", backend, [go("rooms/repository"), go("rooms/recovery"), go("storage/d1")], undefined,
        "저장 결과가 불분명하면 먼저 조회해 반영 여부를 확인한다. 판을 마칠 때 순위도 함께 기록한다."),
      step("publish", "api", 3, "실시간 전송", "HTTP 응답과 소켓 갱신", backend, [presence, go("rooms/snapshot"), go("transport/socket"), go("transport/stream"), stream], "presence.html",
        "저장이 확인된 공개 화면을 FastAPI가 브라우저로 중계한다. Go가 내부 연결에 쓰기 직전 남은 시간을 계산한다."),
      step("internal", "users", 1, "FastAPI 라우터", "계정과 문서 처리", python, [main, accounts], undefined,
        "객실 경로 외의 요청은 FastAPI가 직접 처리한다. 두 프로세스는 JWT 서명 키와 DB를 공유한다."),
      step("identity", "users", 2, "게스트 계정", "계정 생성, 조회, 쿠키 발급", python, [accounts, guest, source("apps/api/bootstrap/users.py")], "index.html",
        "FastAPI가 발급한 guest_session 쿠키는 객실 HTTP 요청과 WebSocket 연결에도 사용된다."),
      step("contracts", "data", 1, "상태 확인과 명세", "health, OpenAPI, AsyncAPI", python, [accounts, source("apps/api/main.py")], undefined,
        "기존 Python 객실 정의는 명세 생성에 사용한다. Python의 객실 처리와 복구 작업은 시작하지 않는다."),
      step("store", "data", 4, "공유 데이터베이스", "운영 D1, 로컬 SQLite", "DB", [go("storage/store"), source("apps/api/storage/database.py"), source("infra/deploy/web/d1-batch.mjs")], undefined,
        "운영에서 Go는 REST로 조회하고 Worker의 내부 배치 경로로 저장한다. FastAPI는 같은 DB의 사용자 데이터를 관리한다."),
    ],
    [
      ["edge", "gateway"], ["gateway", "auth", "객실 / Unix 소켓"], ["auth", "queue"], ["queue", "play", "게임 입력"],
      ["play", "save"], ["queue", "save", "객실 변경"], ["save", "publish", "저장 성공"], ["publish", "gateway", "HTTP 응답과 상태", "return"],
      ["gateway", "internal", "그 외 요청"], ["internal", "identity", "/api/v1/users"], ["internal", "contracts"],
      ["identity", "store", "사용자"], ["save", "store", "객실과 판"],
    ],
  );
}

function serverFlow() {
  const manager = actor;
  const state = presence;
  const work = go("rooms/schedule");
  const recovery = go("rooms/recovery");
  const retryPolicy = source("apps/api/docs/adr/0033-quick-join-recovery.md");
  const services = go("rooms/service");
  const restore = go("games/wordchain/restore");
  const matching = quickJoin;
  const timing = work;
  const policy = source("apps/api/docs/adr/0032-shared-expiry-policy.md");
  const retries = source("apps/api/docs/adr/0031-room-work-retries.md");
  const actions = actor;
  const decision = deployment;
  const gamePlan = go("games/wordchain/match");
  const contract = go("games/contracts");
  const gameRecord = go("rooms/repository");
  const events = source("apps/api/docs/adr/0038-game-state-and-events.md");
  const approval = source("apps/api/docs/adr/0040-socket-approval.md");
  const validation = go("games/wordchain/restore");
  const gameView = go("games/wordchain/view");
  const backend = "FE 해당 없음 / Go 구현";
  const future = "FE 해당 없음 / BE 미구현";

  return flow(
    "runtime",
    "Go 객실 내부 | 공통 관리와 게임별 규칙",
    { limit: "시간 초과", game: "게임별 규칙 예시", bridge: "게임 실행과 응답", lifecycle: "객실 관리", timer: "접속 기한", storage: "변경 요청과 저장", recovery: "빠른 입장 복구", games: "게임 공통 계약" },
    [
      step("register", "lifecycle", 0, "객실 등록", "생성 또는 복구", backend,
        [main, recovery, actions, services], undefined,
        "Manager가 활성 객실을 100개씩 읽고 객실별로 복구한다. 복구가 끝나기 전에 들어온 요청에도 같은 재접속 기한을 적용한다."),
      step("manager", "lifecycle", 1, "rooms.Manager", "등록, 깨우기, 종료", backend,
        [manager, decision, retries], undefined,
        "첫 참가자나 미확인 저장 결과가 생기면 태스크를 만든다. 이미 등록된 객실이면 해당 태스크만 깨운다. 실행 순서와 재시도는 각 객실의 goroutine이 관리한다."),
      step("wait", "lifecycle", 2, "actor.next", "가장 이른 작업 선택", backend,
        [timing, manager, state, retries, services], undefined,
        "접속 만료, 턴 마감과 저장 재확인 중 가장 이른 시각을 선택한다. 변경 알림이 이어져도 이미 도래한 작업을 먼저 확인한다. 남은 기한이 없으면 상태 변경까지 기다린다."),
      step("stop", "lifecycle", 3, "태스크 정리", "빈 객실 또는 격리", backend,
        [manager, state], undefined, "마지막 참가자가 나간 뒤 미확인 저장 결과가 없으면 태스크를 해제한다. 격리된 객실도 정리한다."),
      step("connect", "timer", 0, "소켓 승인 대기", "입장 20초, 복귀 10초", backend,
        [state, connection, approval, go("transport/socket")], undefined,
        "참가 자격을 확인하고 객실 대기열 밖에서 소켓 승인을 기다린다. 실패하거나 취소되면 기한을 연장하지 않고 빠른 입장 결과를 유지한다."),
      step("resume", "timer", 1, "연결 확정", "입장 기록과 기한 재검사", backend,
        [actions, state, approval], undefined,
        "승인 후 같은 입장 기록이 유효하면 토큰을 등록하고 빠른 입장 결과와 기한을 해제한다. 재입장 전의 소켓은 1008로 닫는다. 다른 탭의 토큰은 유지한다."),
      step("guard", "recovery", 1, "빠른 입장 기록", "중복 요청과 지연 성공 확인", backend,
        [recovery, matching, retryPolicy, services], undefined,
        "같은 사용자의 빠른 입장이 실행 중이거나 입장 저장 결과가 미확인이면 새 후보를 조회하지 않는다. 다른 사용자의 요청은 계속 처리한다."),
      step("match", "recovery", 2, "빠른 입장 후보 조회", "오래된 객실부터 20개씩", backend,
        [matching, actions, services], undefined,
        "Manager.QuickJoin이 후보를 조회한 뒤 객실별 대기열에 입장을 요청한다. 버전 충돌은 한 번 재시도하고, 참가자 확인 중인 후보는 건너뛴다."),
      step("reuse", "recovery", 3, "기존 객실 안내", "승인 실패 시 결과 유지", backend,
        [recovery, matching, retryPolicy, services], undefined,
        "정상 저장, 즉시 확인, 지연 확인 모두 같은 객실을 반환한다. 원래 기한을 유지하고 첫 연결, 퇴장, 격리 또는 만료 시 결과를 정리한다."),
      step("request", "storage", 2, "HTTP 변경 요청", "입장, 준비, 설정, 시작", backend,
        [actions, policy, retryPolicy], undefined,
        "전원이 만료되면 신규 입장을 보류한다. 일부만 만료된 경우 다른 참가자의 일반 입장이나 준비 변경을 허용한다. 빠른 입장은 미확인 후보를 건너뛰고, 게임 시작은 참가자 확정까지 보류한다."),
      step("check", "timer", 2, "만료 실행 판단", "전원 만료 시 입장 보류", backend,
        [work, actions, retries, policy, retryPolicy], undefined,
        "HTTP 요청과 타이머가 같은 객실 대기열에서 퇴장 재시도 시각을 확인한다. 실패한 퇴장은 1초간 보류하고 다른 참가자의 기한을 처리한다. 재시도 대기가 접속 기한을 연장하지 않는다."),
      step("leave", "timer", 3, "퇴장 처리", "참가자와 방장 상태 변경", backend,
        [actions, room], undefined,
        "기한을 확인한 뒤 객실 복사본에 퇴장 규칙을 적용한다."),
      step("save", "storage", 3, "판과 이탈 이력 검증", "판 검사 후 일괄 저장", backend,
        [gameRecord, events, validation, room, source("apps/api/docs/adr/0024-room-batch.md")], undefined,
        "현재 참가자에게 이탈 이력이 있거나 판을 복원할 수 없으면 저장을 거부한다. 이전 정상 레코드는 유지한다. 게임 상태와 처리한 이벤트 키를 같은 객실 버전으로 저장한다. 재시작해도 이미 반영된 요청을 다시 처리하지 않는다. 객실을 갱신하고 퇴장자를 삭제한 뒤 남은 참가자 상태를 반영한다. 같은 저장 요청의 write_id가 확인될 때만 참가자를 변경한다."),
      step("db", "storage", 4, "DB 일괄 실행", "운영 D1, 로컬 SQLite", backend,
        [go("storage/d1"), go("storage/sqlite"), source("infra/deploy/web/d1-batch.mjs"), source("apps/api/docs/adr/0054-match-history.md")], undefined,
        "운영에서는 Worker가 D1 배치로 실행한다. 로컬 SQLite에서는 트랜잭션으로 처리한다. 판이 끝나면 객실 상태와 참가자별 결과를 함께 저장한다. 한 문장이라도 실패하면 배치 전체를 취소한다. 재대결하거나 객실을 닫아도 지난 판의 기록은 남는다."),
      step("publish", "storage", 5, "FastAPI로 전송", "내 공개 상태만 수신", implemented,
        [gameView, state, go("transport/socket"), source("apps/web/src/entities/room/api/parse.ts")], undefined,
        "대기 중에는 game이 null이다. 게임 중과 종료 후에는 판 ID, 게임 종류와 해당 참가자에게 허용한 상태만 전송한다. 웹은 잘못된 판 정보를 거부한다."),
      step("retry", "timer", 4, "저장 결과 재확인", "조회 시작 시각 기준", backend,
        [restore, recovery, services, work, retries, policy, retryPolicy, source("apps/api/docs/adr/0019-room-recovery.md")], undefined,
        "객실이 DB를 다시 읽어 변경 버전과 쓰기 ID, 저장 내용을 비교한다. 만료 퇴장 저장과 확인 조회가 모두 실패하면 해당 후보를 건너뛰고 재조회한다. 최초 20초 기한을 유지하고 1초 간격으로 확인한다. 조회 실패 시 쓰기를 보류한다. 20초 기한 이후에 시작한 조회에서 미반영이 확인되면 접속 기한을 다시 검사한다."),
      step("confirmed", "timer", 5, "공개 화면 생성", "전송 직전 남은 시간 계산", backend,
        [gameView, go("rooms/snapshot"), state, actions], undefined,
        "공개 정보만 있는 끝말잇기에서는 확정된 판의 화면을 직렬화해 공유한다. 저장용 데이터와 처리한 요청 ID는 전송하지 않는다."),
      step("registry", "games", 0, "게임 규칙 주입", "시작과 복원에 같은 규칙", backend,
        [main, validation, contract, deployment], undefined,
        "Go 진입점이 끝말잇기 규칙을 주입한다. 다른 종류의 게임과 손상된 판은 복구할 때 해당 객실만 격리한다."),
      step("policy", "games", 1, "games.Policy", "정원과 시작 조건", backend,
        [contract, room, matching], undefined,
        "방장 권한과 참가자 관리는 객실이 맡는다. 최소 인원, 정원, 손님 준비 조건은 게임별로 다르다. 로비와 빠른 입장도 같은 게임 종류와 정원을 사용한다."),
      step("session", "games", 2, "games.Session", "중복과 종료 후 입력 무시", backend,
        [contract, room, gameRecord, events], undefined,
        "시작할 때 판 ID를 만든다. 이전 판의 입력과 종료 후 이벤트는 무시한다. 같은 판에서는 종류, 참가자, 요청 ID 조합을 한 번만 반영한다. 게임 종류, 판 ID와 상태를 객실 버전과 함께 저장한다."),
      step("rules", "games", 3, "games.Rules", "자료형과 불변성 검사", backend,
        [contract, wordChain, gameRecord, validation], undefined,
        "판을 저장하거나 복원할 때 같은 규칙으로 상태를 검증한다. 손상된 상태는 저장하지 않고 복원에 실패하면 해당 객실만 격리한다."),
      step("wordChain", "games", 4, "끝말잇기 정책", "2~4명, 손님 전원 준비", backend,
        [wordChain, room, departure], undefined,
        "멀티플레이 중 사람이 한 명 남으면 조기 종료한다. 사람끼리 하는 끝말잇기의 단어 판정과 점수 계산을 구현했다. AI와 투표는 이후에 추가한다."),
      step("dispatch", "bridge", 0, "게임 이벤트 전달", "현재 판과 참가자 확인", backend,
        [contract, actions, deployment, state, source("apps/api/docs/adr/0046-game-event-order.md")], undefined,
        "같은 객실의 입력과 마감 작업을 접수 순서대로 처리한다. 앞선 입력이 끝나면 객실 대기열에서 판과 기한을 다시 확인한다. 마감 전에 접수한 단어는 대기열에서 기다린 시간에 관계없이 접수 시각으로 판정한다."),
      step("schedule", "bridge", 4, "다음 실행 시각 결정", "기한이 없으면 예약 해제", backend,
        [gamePlan], undefined,
        "끝말잇기는 턴이나 투표의 마감, 동시 응답 퀴즈는 문제 마감을 알려 준다. 시간 제한이 없는 게임은 다음 입력을 기다린다. 게임이 종료되면 해당 판의 예약을 해제한다."),
      step("turn", "game", 0, "턴 시작", "제출과 10초 기한 대기", backend, [turn, gamePlan], "game.html",
        "객실별 goroutine이 접속 기한과 턴 마감 중 먼저 도래하는 시각을 기다린다. 재접속 유예 중에도 턴 시간은 흐른다."),
      step("ai", "bridge", 1, "AI 차례", "10초 안에 단어 선택", future, [turn, score, wordChain], undefined,
        "AI의 응답을 기다리는 중에도 턴 기한을 확인한다. 시간 안에 제출하지 못하면 사람과 같이 감점한다."),
      step("timeout", "limit", 2, "시간 초과", "사람끼리 대결 -10점", backend, [turn, score, wordChain], undefined,
        "사용자가 입력하지 않아도 기한이 지나면 해당 턴을 마치고 다음 차례로 넘긴다."),
      step("round", "game", 3, "다음 차례 결정", "8라운드 완료 확인", backend, [human, turn, departure], undefined,
        "유효한 단어를 제출했거나 시간이 초과되면 이탈자를 건너뛰고 다음 차례를 정한다. 사람끼리 완주하면 단어 점수로 즉시 순위를 정한다. 1인 대결은 완주하면 투표 없이 승패를 계산한다."),
      step("vote", "game", 4, "AI 추리 투표", "전원 제출 또는 마감", future, [vote, gamePlan], undefined,
        "AI 추리 대결을 완주하고 사람이 두 명 이상 남으면 투표한다. 전원이 제출하면 마감 시각까지 기다리지 않는다."),
    ],
    [
      ["register", "manager"], ["manager", "wait"], ["wait", "stop", "종료"],
      ["register", "connect"], ["connect", "resume", "승인 성공"],
      ["resume", "wait", "기한 해제"], ["wait", "check", "기한 도래"],
      ["guard", "match", "신규 요청"], ["match", "request", "입장 시도"], ["guard", "reuse", "기존 성공"],
      ["request", "check", "변경 전 검사"], ["check", "leave", "실행 가능"], ["leave", "save"], ["save", "db"], ["db", "confirmed", "저장 완료"],
      ["db", "retry", "응답 유실"], ["retry", "wait", "미반영 재검사", "return"], ["retry", "confirmed", "반영 확인"], ["confirmed", "publish"],
      ["registry", "policy", "등록 규칙"], ["policy", "session", "시작 허용"],
      ["session", "rules", "상태 요청"], ["rules", "wordChain", "등록 구현"],
      ["wait", "dispatch", "게임 기한 도래"], ["dispatch", "session", "판 확인"], ["dispatch", "turn", "현재 턴 확인"],
      ["turn", "schedule", "턴 마감"], ["vote", "schedule", "투표 마감"], ["schedule", "wait", "다음 실행 시각", "return"],
      ["turn", "ai", "AI 순서"], ["ai", "round", "단어 인정"],
      ["turn", "round", "사용자 단어 인정"], ["turn", "timeout", "기한 만료"], ["timeout", "round"],
      ["round", "turn", "다음 턴", "return"], ["round", "vote", "추리 완주"],
    ],
  );
}
