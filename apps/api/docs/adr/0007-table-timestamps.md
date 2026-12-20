# 0007 테이블의 시간 기록과 소프트 삭제

애플리케이션 테이블에는 다음 세 컬럼을 기본으로 둔다. [객실 참가자](0023-room-members.md)는 퇴장 시 행을 삭제하므로 `deleted_at`을 두지 않는다. 마이그레이션 도구가 관리하는 이력 테이블은 제외한다.

SQLite와 D1에서 DB의 `CURRENT_TIMESTAMP`를 사용해 UTC 시각을 초 단위로 저장한다.

| 컬럼 | 타입 | 기록 규칙 |
| --- | --- | --- |
| `created_at` | TEXT NOT NULL | 삽입 시 기록하고 이후 유지한다. |
| `updated_at` | TEXT NOT NULL | 삽입 시 생성 시각으로 설정하고 수정과 소프트 삭제 시 갱신한다. |
| `deleted_at` | TEXT NULL | 기본값은 NULL이며 소프트 삭제 시 삭제 시각을 기록한다. |

저장소는 데이터와 수정 시각을 같은 SQL 문에서 변경한다. upsert의 갱신 절에도 수정 시각을 명시한다. [D1의 문장별 커밋](0003-database-sessions.md)을 고려해 삭제 시각과 수정 시각도 한 번에 기록한다.

## 소프트 삭제 대상

독립된 식별자가 있고 참조 이력을 보존해야 하는 주요 도메인 테이블을 코어 테이블로 분류한다. [users, rooms](../../../../db/migrations/0001_initial.sql)와 [객실 폐쇄 뒤에도 결과를 보관하는 game_matches](0054-match-history.md)가 해당한다. 새 테이블을 추가할 때는 참조 이력을 보존해야 하는지 확인하고 코어 테이블이면 이 목록에 추가한다.

- 코어 테이블은 행을 유지한다. 일반 조회와 갱신은 `deleted_at IS NULL`인 행만 대상으로 한다. 삭제를 반복해도 최초 삭제 시각을 유지하며 일반 저장으로 복구할 수 없다.
- 임시 데이터나 재생성 가능한 캐시 등 비코어 테이블은 물리 삭제할 수 있다.

[공통 컬럼](../../storage/base.py)과 [사용자 저장소](../../domains/users/infrastructure/sql_repository.py)에 이 규칙을 적용한다.
