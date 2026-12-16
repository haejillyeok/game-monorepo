const repository = {
  url: "https://github.com/haejillyeok/game-monorepo.git",
  revision: "15436e586f96de37031b35b9e5d2c7f0e1fc17bd",
};

const source = (path, line, end_line) => ({ path, line, end_line });
const room = (start, end) => source("apps/api/domains/rooms/domain/room.py", start, end);
const coordinator = (start, end) => source("apps/api/domains/rooms/application/coordinator.py", start, end);
const guest = source("apps/api/domains/users/presentation/router.py", 42, 62);
const presence = source("apps/api/domains/rooms/application/presence.py", 13, 130);
const entry = source("apps/web/src/views/entry/ui/entry-page.tsx", 1, 25);
const lobby = source("apps/web/src/views/lobby/ui/lobby-page.tsx", 1, 62);
const roomClient = source("apps/web/src/entities/room/api/rooms.ts", 1, 67);
const roomView = source("apps/web/src/views/room/ui/room-page.tsx", 1, 33);
const roomAccess = source("apps/web/src/features/room-access/model/use-room-access.ts");
const roomList = source("apps/web/src/entities/room/model/use-room-list.ts");
const roomConnection = source("apps/web/src/entities/room/model/use-room-connection.ts");
const roomRoute = source("apps/web/app/rooms/[roomId]/page.tsx");
const roomPolicy = source("apps/web/docs/adr/0005-room-connection.md");
const implemented = "FE 구현 / BE 구현";
const enterLobby = source("apps/web/src/features/enter-lobby/model/enter-lobby.ts", 1, 7);
const session = source("apps/web/src/entities/guest/api/guest.ts", 16, 30);
const search = source("apps/api/domains/rooms/presentation/router.py", 60, 68);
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

const api = "FE 미구현 / BE 구현";
const planned = "FE 미구현 / BE 미구현";
const partial = "FE 미구현 / BE 일부";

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
    type: tag === api ? "backend" : tag === planned ? "external" : "frontend",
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
      repository,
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
      step("session", "entry", 1, "내 정보 조회", "게스트 쿠키 확인", "FE 구현 / BE 구현", [enterLobby, session, guest]),
      step("create", "entry", 2, "게스트 생성", "쿠키 발급", "FE 구현 / BE 구현", [enterLobby, session, guest]),
      step("choose", "entry", 3, "모드 선택", "1인 대결 준비 중", "FE 일부 / BE 해당 없음", [waiting, mode, lobby]),
      step("solo", "solo", 3, "AI와 바로 시작", "사람 1명", planned, [mode, waiting]),
      step("room", "multi", 3, "객실 입장과 준비", "입장 가능, 준비 미구현", "FE 일부 / BE 구현", [lobby, roomView, room(122, 168)], "room.html"),
      step("start", "multi", 4, "방장이 시작", "객실 상태 변경", api, [room(160, 168)]),
      step("play", "solo", 4, "끝말잇기", "AI 포함 8라운드", planned, [mode, turn], "game.html"),
      step("result", "solo", 5, "결과 공개", "승패 또는 순위", planned, [ranking, vote]),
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
      step("early", "exit", 5, "멀티 조기 종료", "객실 종료만 구현", partial, [departure, room(146, 147)]),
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
      step("reserve", "host", 1, "객실 예약", "이름과 공개 여부", implemented, [roomAccess, roomClient, room(98, 120)]),
      step("settings", "host", 3, "방장 설정", "이름과 비밀번호", api, [room(98, 120)]),
      step("search", "join", 1, "번호나 이름 검색", "활성 탭에서 5초마다 갱신", implemented, [
        search,
        roomList,
        source("apps/api/domains/rooms/application/query.py", 55, 61),
      ]),
      step("verify", "join", 2, "참가 여부 확인", "신규 입장 또는 복귀", implemented, [roomAccess, roomClient, room(122, 134)]),
      step("quick", "quick", 1, "빠른 입장", "오래된 공개 객실부터", implemented, [roomAccess, roomClient, coordinator(229, 249)]),
      step(
        "reject",
        "fail",
        2,
        "입장 불가",
        "다른 객실 찾기",
        implemented,
        [roomAccess, room(122, 134), coordinator(229, 249)],
        undefined,
        "놀이 중이거나 정원이 찬 객실은 신규 입장을 제한한다. 기존 참가자는 다시 입장하지 않고 복귀한다. 비밀번호 오류와 빠른 입장 후보 소진도 실패로 처리한다.",
      ),
      step("wait", "join", 3, "객실 접속", "새 손님은 준비 전", implemented, [roomView, room(122, 134), waiting]),
      step("ready", "join", 4, "손님 준비와 취소", "손님만 변경 가능", api, [room(149, 158)]),
      step("check", "host", 4, "방장 시작 요청", "손님 1명 이상 필요", api, [room(160, 168)]),
      step("start", "host", 5, "게임 진행 상태", "준비 표시 초기화", api, [room(160, 168)], "game.html"),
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
      ["quick", "reject", "후보 없음", "error"],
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
      ], undefined, "처음 입장하거나 서버가 재시작하면 연결 기한은 20초다. 새로고침은 기존 참가 여부를 확인하고 연결한다."),
      step("live", "live", 1, "객실 연결 유지", "탭마다 소켓 연결", implemented, [roomClient, roomConnection, presence]),
      step("grace", "grace", 1, "자동 재접속", "마지막 연결 후 10초", implemented, [roomConnection, presence, connection], undefined, "연결 장애가 계속되면 수동 재연결을 안내한다. 세션이 만료되면 진입 화면으로 이동한다."),
      step("leave", "leave", 1, "모든 탭 퇴장", "참여한 탭은 로비로", implemented, [
        roomConnection, roomPolicy, coordinator(168, 171),
      ], undefined, "한 탭에서 나가면 다른 탭도 소켓 종료 후 참가 여부를 다시 확인한다. 퇴장이 확정되면 같은 객실을 연 모든 탭이 로비로 돌아간다. 게스트 계정은 유지한다."),
      step("closed", "leave", 0, "객실 폐쇄", "마지막 참가자 퇴장", api, [room(136, 143)]),
      step("host", "leave", 2, "남은 참가자 확인", "방장 이탈 시 위임", api, [room(86, 88), room(136, 147), waiting]),
      step("wait", "grace", 2, "대기 유지", "재입장 가능", api, [waiting, room(122, 145)], "room.html"),
      step("skip", "game", 2, "게임 계속", "이탈자 턴 건너뛰기", partial, [departure, room(136, 147)], "game.html"),
      step("finish", "game", 3, "객실 즉시 종료", "투표 생략", api, [departure, room(146, 147)]),
      step("result", "game", 4, "현재 점수 공개", "남은 라운드 생략", planned, [departure]),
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
      step("start", "play", 0, "AI 1명 추가", "멀티는 역할 무작위", planned, [mode]),
      step("input", "play", 1, "단어 입력", "턴당 10초", planned, [turn]),
      step(
        "judge",
        "play",
        2,
        "단어 판정",
        "길이와 사전, 끝 글자",
        planned,
        [turn],
        undefined,
        "두 글자 이상이어야 한다. 사전과 추가 카테고리, 앞 단어의 마지막 글자, 게임 내 중복 여부를 확인한다.",
      ),
      step(
        "retry",
        "retry",
        2,
        "감점 누적",
        "한방 단어는 0점",
        planned,
        [turn, score],
        undefined,
        "중복은 -10점, 오탈자나 없는 단어는 -5점이다. 입력마다 가장 큰 감점 하나만 적용하며 타이머는 유지한다.",
      ),
      step(
        "gain",
        "play",
        3,
        "남은 시간으로 득점",
        "+1 / +3 / +5 / +10",
        planned,
        [score],
        undefined,
        "남은 시간이 8초 이상이면 10점, 5초 이상이면 5점, 3초 이상이면 3점, 0초 초과면 1점이다.",
      ),
      step("loss", "timeout", 1, "시간 초과", "AI도 10점 감점", planned, [score]),
      step("next", "play", 4, "턴 종료", "8라운드 완료 확인", planned, [turn]),
      step("solo", "timeout", 5, "1인 승패", "AI와 점수 비교", planned, [ranking]),
      step("vote", "vote", 4, "AI 후보 지목", "선택 후 투표 확정", planned, [vote]),
      step("pending", "vote", 3, "투표 대기", "미참여는 0점", planned, [vote]),
      step(
        "rank",
        "vote",
        5,
        "사람만 순위 계산",
        "동점은 정답자 우선",
        planned,
        [vote, ranking],
        undefined,
        "AI를 맞히면 +30점, 사람을 고르면 -10점이다. 지목받은 사람은 표마다 10점을 잃는다. 단어 점수와 합산한 뒤 정답 여부도 같으면 공동 순위다.",
      ),
      step("leave", "retry", 0, "멀티 이탈", "확정 후 복귀 불가", api, [room(122, 147), departure], "presence.html"),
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
      ["next", "vote", "멀티 완주"],
      ["vote", "pending", "미제출자 있음"],
      ["vote", "rank", "전원 제출"],
      ["pending", "rank", "전원 제출 또는 마감"],
    ],
  ),
];
