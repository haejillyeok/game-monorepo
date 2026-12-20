# ERD

[![데이터베이스 ERD](schema.png)](schema.png)

## 현재 판과 지난 판

한 객실에서 한 번에 한 판을 진행한다. 재대결 때마다 새 판 ID를 발급한다.

| 테이블 | 저장 내용 |
| --- | --- |
| `rooms` | 현재 판 ID와 시작 시각, 턴, 마감 시각, 점수, 인정 단어, 처리한 요청 키를 담은 판 상태 |
| `room_members` | 현재 객실에 남아 있는 참가자와 준비 상태 |
| `game_matches` | 종료한 판마다 객실 ID, 게임 종류, 시작과 종료 시각, 종료 사유, 참가자별 결과 JSON |

진행 중에는 아직 `game_matches` 행이 없으므로 `rooms.match_id`에 외래 키를 두지 않는다. [종료 시점](../../apps/api/docs/adr/0054-match-history.md)에 객실과 결과를 함께 저장한다. 이탈자는 순위를 비우고, 종료 후 퇴장한 사람은 확정된 순위를 유지한다.

`game_matches.results`는 시작할 때의 자리 순서로 저장한 JSON 배열이다. 배열 인덱스가 자리 번호이고 `rank`가 `null`이면 중도 이탈이다. 게스트 계정 ID를 저장하지 않으며 `users`와 연결하지 않는다.

```json
[
  { "role": "토끼", "score": 60, "rank": 1 },
  { "role": "양", "score": -5, "rank": null },
  { "role": "용", "score": 60, "rank": 1 }
]
```

## 로컬에서 보기

저장소 루트에서 실행한 뒤 브라우저로 `db/erd/schema.html`을 연다. Node.js 18 이상과 Chrome이 필요하다.

```sh
node db/erd/render.mjs
```

코어 테이블은 파란색, 일반 테이블은 주황색이다. 각 테이블의 `tag`에 `코어` 또는 `일반`을 지정한다.

범례가 한 줄에 들어가지 않으면 다음 줄에 표시한다. Chrome에서 최종 HTML 검사를 통과한 뒤 파일을 갱신한다.

## 갱신 방법

[마이그레이션](../migrations/)을 추가하면 같은 PR에서 [schema.json](schema.json)의 테이블과 키, 관계선을 맞추고 위 명령으로 검증한다.

[ADR 0022 데이터베이스 ERD 관리](../../apps/api/docs/adr/0022-database-erd.md)

README에 표시할 [schema.png](schema.png)는 갱신한 schema.html을 Chrome에서 1300×750 크기로 열고 상단 1300×540 영역을 2배 해상도로 캡처해 교체한다.
