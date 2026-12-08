# 0003 DB 연결과 세션 관리

로컬에서는 SQLite 파일을 열고 운영에서는 D1 REST 드라이버를 사용한다. SQLAlchemy 엔진은 프로세스에서 재사용하고 세션은 FastAPI 요청마다 열고 닫는다. 두 환경에서 같은 저장소 구현을 사용하되 DB별 동작은 각각 검증한다. [엔진 선택](../../storage/database.py), [요청별 세션](../../bootstrap/database.py)

D1 REST 드라이버는 문장마다 커밋한다. 여러 쓰기 중 마지막 문장이 실패하면 세션을 롤백해도 앞서 성공한 쓰기는 남는다. 현재 저장 연산은 단일 upsert로 수행한다. 저장소 테스트는 실제 SQLite 파일과 HTTP 응답을 모의한 D1 dialect에서 조회, 갱신, 롤백 동작을 확인한다. [저장소 구현](../../domains/users/infrastructure/sql_repository.py), [저장소 테스트](../../tests/test_user_repository.py)
