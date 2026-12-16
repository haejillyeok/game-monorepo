# 0003 DB 연결과 세션 관리

로컬에서는 SQLite 파일을 열고 운영에서는 D1 REST 드라이버를 사용한다. SQLAlchemy 엔진은 프로세스에서 재사용하고 세션은 FastAPI 요청마다 열고 닫는다. 두 환경에서 같은 저장소 구현을 사용하되 DB별 동작은 각각 검증한다. [엔진 선택](../../storage/database.py), [요청별 세션](../../bootstrap/database.py)

D1 REST 드라이버는 문장마다 커밋하므로 세션을 롤백해도 앞서 성공한 쓰기는 남는다. 한 번에 반영해야 하는 변경은 한 SQL 문으로 처리하거나, 객실과 참가자처럼 여러 문장이 필요하면 [Worker의 D1 배치](0024-room-batch.md)를 사용한다.

[저장소 테스트](../../tests/test_user_repository.py)는 SQLite 파일과 D1 REST 모의 응답으로 조회, 갱신, 롤백을 검증한다. [배치 테스트](../../tests/test_worker_batch.py)는 로컬 D1에서 실행한다.
