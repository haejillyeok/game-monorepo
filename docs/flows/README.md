# 끝말잇기 흐름도

[![사용자 분기 흐름도](map.png)](map.png)

Node.js 22 이상과 npm, Archify 3.3.5, Chrome을 준비한 뒤 저장소 루트에서 실행한다. Archify 설치 위치가 다르면 환경 변수 `ARCHIFY`에 `bin/archify.mjs`의 절대 경로를 지정한다.

```sh
npm ci --prefix docs/flows
node docs/flows/render.mjs
```

브라우저에서 `docs/flows/map.html`을 연다. React Flow와 데이터가 포함된 파일 하나로 볼 수 있다. 전체 흐름에서 노드를 선택하면 근거와 상세 화면 링크가 나온다. 화면을 이동하거나 확대했다면 오른쪽 아래 **화면 맞춤**을 누른다.

## 서버 구조

[서버 구조 탭 미리보기](server.png)에서 아래쪽 공통 객실 관리, 가운데 게임 공통 계약, 위쪽 끝말잇기 진행 방식을 확인할 수 있다. 서버 전용 처리는 FE 해당 없음으로 표시한다.

- 공통 객실 관리에서 [RoomTask](../../apps/api/docs/adr/0028-room-tasks.md)는 기한을 기다리고 RoomCoordinator는 객실 잠금 안에서 변경을 처리한다.
- [게임 공통 계약](../../apps/api/docs/adr/0035-game-contracts.md)에서 GameRegistry는 게임 종류에 맞는 구현을 찾는다. GamePolicy는 정원과 시작 조건을 정하고 GameSession은 판 ID로 이벤트를 구분한다. 게임 상태는 [객실과 함께 저장](../../apps/api/docs/adr/0036-game-session-storage.md)한다.
- [게임 결과](../../apps/api/docs/adr/0054-match-history.md)는 판이 끝날 때 객실 상태와 함께 저장한다. 재대결하거나 객실을 닫아도 지난 판의 점수와 순위는 남는다.
- [사람끼리 대결](../adr/0022-human-turns.md)은 단어 판정부터 8라운드 종료와 순위 공개까지 구현했다. [객실 태스크](../../apps/api/docs/adr/0044-word-chain.md)가 턴 마감을 처리한다. AI 행동과 추리 투표는 구현 전이다.

생성한 `map.html`에서 **서버 구조**를 선택하거나 주소 끝에 `#서버 구조`를 붙인다. 이 탭의 근거는 작업 중인 코드와 문서를 가리키므로 저장소 안에서 연다. 생성 시 각 파일이 있는지 확인한다.

[소켓 승인 대기](../../apps/api/docs/adr/0040-socket-approval.md)에서 승인이 실패하면 최초 기한과 빠른 입장 결과를 유지한다. 연결 확정 시 입장 기록을 다시 확인한다. [판 상태와 이탈 이력](../../apps/api/docs/adr/0041-game-state-validation.md)은 복원과 저장 전에 검증하고 [요청자별 공개 상태](../../apps/api/docs/adr/0039-player-game-view.md)는 해당 참가자가 요청할 때만 생성한다.

## 갱신

1. [ADR 0015](../adr/0015-user-flows.md)에 따라 웹 화면과 서버 처리를 각각 확인한다.
2. [flows.mjs](flows.mjs)의 해당 단계에서 상태와 근거 경로를 수정한다. `repository.revision`에는 근거가 포함된 커밋의 전체 해시를 적는다. 상태는 사람이 판정한다.
3. 상세 탭의 카드 위치와 색상 영역, 우회 곡선은 [detail-layouts.mjs](detail-layouts.mjs)에서 노드 ID와 경로 ID로 지정한다. 분기가 바뀌면 상세도의 경로를 수정한다. 전체 지도에 표시할 주요 단계는 [viewer.jsx](viewer.jsx)의 `overview`에서 상세 노드를 참조하고 `routes`에서 연결한다. 배열 순서를 바꾸면 연결 번호와 우회 경로도 확인한다. 노드를 옮기면 같은 좌표계를 쓰는 `regions`의 영역 경계와 제목 위치도 확인한다.
4. 생성 명령을 다시 실행한다. Archify가 상세도 5개의 배치와 사용자 흐름 4개의 고정 커밋 근거를 검증하고 [build.mjs](build.mjs)가 상세 탭의 카드 누락, 중복, 영역 배정과 경로 ID를 검사한다. 여섯 탭을 모두 열어 선과 배지를 확인한다.

검증용 Archify 원본은 지도와 배치가 다르다. 원본 HTML은 같은 디렉터리의 `index.html`, `room.html`, `presence.html`, `game.html`, `server.html`이다. 생성한 JSON과 검증 기록은 `.archify/workflow-game/` 아래 실행별 폴더에 남는다.

README에 표시할 [map.png](map.png)는 갱신한 map.html의 첫 화면을 Chrome에서 2080×1280 크기로 열고 2배 해상도로 캡처해 교체한다.

서버 구조 탭도 같은 크기와 해상도로 캡처해 `server.png`를 갱신한다.

[작업별 재시도](../../apps/api/docs/adr/0031-room-work-retries.md)는 RoomTask가 맡는다. 변경 알림이 이어져도 이미 도래한 작업부터 확인하고, 실패한 작업만 1초 뒤로 미룬다. 퇴장 저장 응답이 유실되면 최초 확인 기한을 유지하고 재조회한다. 기한 이후에 시작한 조회에서 미반영이 확인되면 접속 기한을 다시 검사한다.

[HTTP와 RoomTask의 공통 만료 기준](../../apps/api/docs/adr/0032-shared-expiry-policy.md)은 서버 구조 탭의 만료 실행 판단에서 확인한다. 두 경로는 같은 퇴장 재시도 시각을 사용한다. 객실 탭의 빠른 입장과 방장 시작 요청을 선택하면 참가자 확인이 끝나지 않았을 때의 동작을 볼 수 있다.

오른쪽 RoomMatchmakingService가 RoomRecovery에서 사용자별 진행 상태를 확인해 [빠른 입장 재요청](../adr/0016-room-entry-retries.md)을 처리한다. 같은 사용자의 진행 중인 요청과 미확인 입장은 409로 보류한다. 최초 연결 전에는 정상 성공과 지연 성공 모두 같은 객실로 안내한다. [API 결정 0033](../../apps/api/docs/adr/0033-quick-join-recovery.md)에 따라 기존 참가자가 모두 만료된 객실은 새 손님을 받지 않는다.

[객실 서비스와 실행 정책](../../apps/api/docs/adr/0034-room-services-and-scheduling.md)에 따라 RoomRecoveryService가 시작 시 복구와 저장 결과 재확인을 맡는다. RoomCoordinator는 객실 잠금 안에서 후보 입장과 만료 처리를 조율한다. RoomSchedule은 각 작업이 지정한 첫 실행 시각과 재시도 정책을 토대로 다음 작업을 선택한다.

[GameSession](../../apps/api/docs/adr/0038-game-state-and-events.md)은 한 판에서 같은 종류, 참가자, 요청 ID의 이벤트를 한 번만 적용한다. 판 상태와 처리 기록은 함께 저장한다. 왼쪽 아래 [참가자별 공개 상태](../../apps/api/docs/adr/0039-player-game-view.md)는 저장용 데이터에서 분리해 HTTP와 소켓으로 전달한다.

## 객실별 게임 진행

서버 구조 탭은 끝말잇기를 예로 든다. [API 결정 0030](../../apps/api/docs/adr/0030-game-specific-rules.md)에 따라 다른 게임도 같은 RoomTask를 사용하며, 각 게임이 다음 실행 시각과 진행 규칙을 정한다.

[API 결정 0029](../../apps/api/docs/adr/0029-room-game-progression.md)에 따라 게임이 시작되면 기존 객실 태스크가 접속 기한과 턴 마감을 함께 관리한다. 가장 이른 기한이나 상태 변경을 기다리며, 단어 제출이 없어도 시간이 지나면 다음 차례로 넘어간다. 접속이 끊겨도 턴 마감은 바뀌지 않는다. AI 모드를 추가할 때는 같은 태스크가 AI 차례와 투표 마감도 관리한다.

서버는 [객실별 접수 순서](../../apps/api/docs/adr/0046-game-event-order.md)에 따라 마감 전에 접수한 단어를 시간 초과보다 먼저 판정한다. [사람끼리 대결](../adr/0021-human-play.md)을 먼저 지원한다. 사람 2~4명이 8라운드를 마치면 단어 점수로 바로 순위를 정한다. AI 추리 대결에서만 완주 후 전원이 투표하거나 기한이 끝나면 결과를 공개한다. 구체적인 판정과 종료 조건은 게임 탭에서 확인한다.
