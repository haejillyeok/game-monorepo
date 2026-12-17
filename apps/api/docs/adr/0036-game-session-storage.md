# 0036 객실과 게임 상태를 한 번에 저장한다

한 객실이 한 번에 한 판을 진행하므로 [게임 세션](0035-game-contracts.md)을 객실 행에 저장한다. [객실 버전 검사](0010-room-storage.md)와 [참가자 일괄 저장](0024-room-batch.md)을 그대로 사용한다. 판 상태를 별도 트랜잭션으로 기록하면 이탈 처리와 게임 종료 중 한쪽만 저장될 수 있다.

| rooms 열 | 대기 중 | 진행 중과 종료 후 |
| --- | --- | --- |
| game_type | 객실 생성 시 선택한 게임 종류 | 생성 시의 값 유지 |
| match_id | NULL | 시작할 때 발급한 판 ID |
| game_state | NULL | [게임별 상태와 처리 기록](0038-game-state-and-events.md)을 담은 JSON 객체 |

[매퍼](../../domains/rooms/application/mapper.py)는 상태를 일정한 키 순서로 직렬화한다. [저장소](../../domains/rooms/infrastructure/sql_repository.py)는 변경 전 버전과 게임 종류를 확인하고 판 상태를 객실과 함께 갱신한다. 저장 결과가 불확실하면 판 ID와 상태까지 포함한 레코드를 비교한다. 공개 정보와 저장 데이터는 구분한다.

## 스키마 관리

[0005 초기 스키마 관리](0005-schema-migrations.md)에 따라 세 열을 [0001_initial.sql](../../../../db/migrations/0001_initial.sql)의 rooms 정의에 포함한다. 이미 초기 SQL을 적용한 DB에는 변경이 자동으로 반영되지 않는다. 기존 로컬 DB의 스키마가 다르면 [백업과 초기화 절차](../../../../README.md#로컬-실행)를 따른다.
