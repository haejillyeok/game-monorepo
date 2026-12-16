# 0022 데이터베이스 ERD 관리

SQLite와 D1은 [같은 마이그레이션](0005-schema-migrations.md)을 사용하므로 [db/erd](../../../../db/erd/)에서 ERD 하나를 관리한다.

[0007](0007-table-timestamps.md)에 따라 사용자와 객실은 코어 테이블로, 참가자는 일반 테이블로 구분한다. 관계선은 SQL에 선언한 외래 키에만 그린다.

스키마가 바뀌면 같은 PR에서 [Archify 원본](../../../../db/erd/schema.json)을 갱신한다. HTML과 검증 보고서는 로컬에서 생성한다.
