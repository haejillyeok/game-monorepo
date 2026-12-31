# 끝말잇기 흐름도

[![웹과 Rust 서버의 처리 단계와 분기](map.png)](map.png)

보라색 FE 배지는 웹, 파란색 Rust 또는 BE 배지는 게임 서버를 나타낸다. 회색은 아직 구현하지 않았거나 해당 계층에서 처리할 일이 없는 단계다. 카드를 선택하면 분기 조건과 근거 코드를 볼 수 있다.

## 서버 구조

[![Worker에서 Rust API로 전달된 요청의 처리 경로](server.png)](server.png)

[Worker](../../infra/deploy/web/worker.mjs)는 GameApi 컨테이너의 8000번 포트로 요청을 보낸다. [Rust API](../../apps/api/src/http.rs)가 HTTP와 WebSocket을 받아 게스트 인증, 객실, 게임과 저장을 처리한다. [별도 Python 서버](../../apps/api/docs/adr/0061-rust-api.md)는 AI 모드에서 추론만 맡는다. [인프라 구성도](../architecture/haejillyeok.svg)에서 배포와 DB 연결을 확인할 수 있다.

## 객실 내부

[![Rust의 객실 관리와 게임 진행](runtime.png)](runtime.png)

- [객실별 태스크](../../apps/api/src/actor.rs)가 요청의 접수 시각까지 도래한 기한을 처리한 뒤 요청을 실행한다. [소켓 승인](../../apps/api/src/socket.rs) 직후에도 참가 자격과 최초 입장 기록을 확인한다.
- 빠른 입장은 이전 시도의 진행 여부와 저장 결과를 먼저 확인한다. 응답을 잃으면 같은 쓰기를 반복하지 않고 버전과 쓰기 ID, 내용을 대조한다.
- [끝말잇기](../../apps/api/src/game.rs)가 차례와 점수를 결정하고 [객실](../../apps/api/src/room.rs)이 종료한 판과 순위를 [한 번에 저장](../../apps/api/src/db.rs)한다. 현재 플레이할 수 있는 모드는 사람끼리 대결이다.

## 지도 열기와 갱신

Node.js 22 이상과 npm, Archify 3.3.5, Chrome을 사용한다. Archify 설치 위치가 다르면 환경 변수 `ARCHIFY`에 `bin/archify.mjs`의 절대 경로를 지정한다. 저장소 루트에서 실행한다.

```sh
npm ci --prefix docs/flows
node docs/flows/render.mjs
```

브라우저에서 `docs/flows/map.html`을 연다. 전체 흐름, 진입, 객실, 접속과 이탈, 게임, 서버 구조, 객실 내부 탭이 있다. 주소 끝에 `#서버 구조` 또는 `#객실 내부`를 붙여 바로 열 수 있다. 이동이나 확대 후 오른쪽 아래 **화면 맞춤**을 누르면 초기 배치로 돌아간다.

1. [ADR 0015](../adr/0015-user-flows.md)에 따라 웹 화면과 서버 동작을 확인한다. [flows.mjs](flows.mjs)에서 상태와 설명, 근거 파일을 갱신한다. 사용자 흐름의 커밋 근거는 `repository.revision`으로 고정한다. 작업 중인 Rust 서버, 서버 전용 탭은 현재 저장소 파일에 직접 연결한다.
2. [detail-layouts.mjs](detail-layouts.mjs)에서 상세 탭의 카드 위치, 영역과 경로를 맞춘다. [viewer.jsx](viewer.jsx)의 전체 흐름은 `overview`의 배열 순서로 `routes`와 `detours`가 연결되므로 카드를 바꾸면 번호와 영역 경계도 확인한다.
3. 생성 명령으로 [build.mjs](build.mjs)의 카드 누락, 중복, 영역과 경로 검사 및 Archify 검증을 실행한다. 생성한 JSON과 검증 기록은 `.archify/workflow-game/` 아래에 남는다. Archify 원본인 `index.html`, `room.html`, `presence.html`, `game.html`, `server.html`, `runtime.html`은 지도와 배치가 다르다.
4. 일곱 탭에서 선과 배지를 확인한다. 전체 흐름, 서버 구조, 객실 내부 탭을 Chrome에서 2080×1280 크기와 2배 해상도로 캡처해 `map.png`, `server.png`, `runtime.png`를 갱신한다. HTML은 로컬에서 생성하고 PNG는 저장소에 남긴다.
