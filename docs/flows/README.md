# 끝말잇기 흐름도

[![웹, Go, FastAPI의 처리 단계와 분기](map.png)](map.png)

보라색 FE 배지는 웹, 파란색 Go 배지는 객실과 게임, 초록색 FastAPI 배지는 외부 진입점과 계정, 명세를 나타낸다. 회색 배지는 아직 구현하지 않았거나 해당 계층에서 처리할 일이 없는 단계다. 각 카드를 선택하면 분기 조건과 근거 코드를 볼 수 있다.

## 서버 구조

[![Worker에서 단일 컨테이너로 전달된 요청을 Go와 FastAPI가 처리하는 경로](server.png)](server.png)

[배포 구조](../../apps/api/docs/adr/0057-fastapi-gateway.md)에서 Worker는 같은 컨테이너의 8000번 포트로 요청을 전달한다. FastAPI가 외부 HTTP와 WebSocket을 받는다. 객실과 게임은 Unix 소켓으로 연결된 Go가 처리하고 응답과 상태를 FastAPI로 돌려준다. FastAPI가 발급한 게스트 쿠키를 Go도 검증한다. 두 프로세스는 JWT 키와 DB를 공유한다. [인프라 구성도](../architecture/haejillyeok.svg)에서 이미지 배포와 운영 DB 연결을 함께 볼 수 있다.

## 객실 내부

[![Go의 객실 관리와 게임 계약](runtime.png)](runtime.png)

- [Manager](../../apps/api/game/internal/rooms/actor.go)가 객실마다 대기열을 하나씩 만든다. 접수 시각까지 도래한 [기한](../../apps/api/game/internal/rooms/schedule.go)을 처리한 뒤 다음 요청을 실행한다. [연결 승인](../../apps/api/game/internal/rooms/subscription.go) 직후에도 참가 자격과 최초 입장 기록을 확인한다.
- [빠른 입장](../../apps/api/game/internal/rooms/lobby.go)은 기존 성공 결과와 미확정 상태를 먼저 확인한다. [저장 결과 확인](../../apps/api/game/internal/rooms/recovery.go)은 응답을 잃었을 때 같은 쓰기를 다시 보내지 않고 버전과 쓰기 ID, 내용을 대조한다.
- [게임 계약](../../apps/api/game/internal/games/contracts.go)에서 게임별 시작 조건과 한 판의 상태를 구분한다. [끝말잇기](../../apps/api/game/internal/games/wordchain/match.go)가 차례와 점수를 결정하고, [객실 저장소](../../apps/api/game/internal/rooms/repository.go)가 종료한 판과 순위를 함께 저장한다. AI 차례와 투표는 미구현이다.

## 지도 열기와 갱신

Node.js 22 이상과 npm, Archify 3.3.5, Chrome을 사용한다. Archify 설치 위치가 다르면 환경 변수 `ARCHIFY`에 `bin/archify.mjs`의 절대 경로를 지정한다. 저장소 루트에서 실행한다.

```sh
npm ci --prefix docs/flows
node docs/flows/render.mjs
```

브라우저에서 `docs/flows/map.html`을 연다. 전체 흐름, 진입, 객실, 접속과 이탈, 게임, 서버 구조, 객실 내부 탭이 있다. 주소 끝에 `#서버 구조` 또는 `#객실 내부`를 붙여 바로 열 수 있다. 이동이나 확대 후 오른쪽 아래 **화면 맞춤**을 누르면 초기 배치로 돌아간다.

1. [ADR 0015](../adr/0015-user-flows.md)에 따라 웹 화면과 서버 동작을 확인한다. [flows.mjs](flows.mjs)에서 상태와 설명, 근거 파일을 갱신한다. 사용자 흐름의 커밋 근거는 `repository.revision`으로 고정한다. 작업 중인 Go와 FastAPI 진입점, 서버 전용 탭은 현재 저장소 파일에 직접 연결한다.
2. [detail-layouts.mjs](detail-layouts.mjs)에서 상세 탭의 카드 위치, 영역과 경로를 맞춘다. [viewer.jsx](viewer.jsx)의 전체 흐름은 `overview`의 배열 순서로 `routes`와 `detours`가 연결되므로 카드를 바꾸면 번호와 영역 경계도 확인한다.
3. 생성 명령으로 [build.mjs](build.mjs)의 카드 누락, 중복, 영역과 경로 검사 및 Archify 검증을 실행한다. 생성한 JSON과 검증 기록은 `.archify/workflow-game/` 아래에 남는다. Archify 원본인 `index.html`, `room.html`, `presence.html`, `game.html`, `server.html`, `runtime.html`은 지도와 배치가 다르다.
4. 일곱 탭에서 선과 배지를 확인한다. 전체 흐름, 서버 구조, 객실 내부 탭을 Chrome에서 2080×1280 크기와 2배 해상도로 캡처해 `map.png`, `server.png`, `runtime.png`를 갱신한다. HTML은 로컬에서 생성하고 PNG는 저장소에 남긴다.
