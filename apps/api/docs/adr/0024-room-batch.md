# 0024 객실과 참가자의 일괄 저장

[객실 저장소](../../domains/rooms/infrastructure/sql_repository.py)에서 객실 변경, 퇴장자 삭제, 입장과 준비 상태 반영 순서로 SQL을 작성한다. SQLite는 호출자의 트랜잭션 안에 저장점을 둔다. 호출자가 예외를 처리해도 실패한 배치의 변경은 남지 않는다. 운영에서는 FastAPI가 [컨테이너 내부 경로](../../../../infra/deploy/web/worker.mjs)로 SQL과 매개변수를 보내고 [Worker](../../../../infra/deploy/web/d1-batch.mjs)가 [D1 배치](https://developers.cloudflare.com/d1/worker-api/d1-database/#batch)로 실행한다. 한 문장이라도 실패하면 D1이 배치 전체를 취소한다. 조회와 단일 문장 쓰기는 기존 REST 드라이버를 사용한다.

객실 ID가 중복되거나 버전이 달라 첫 문장이 한 행도 바꾸지 못해도 배치는 계속된다. 저장할 때마다 새 `write_id`를 발급하고 객실에 그 값이 기록된 경우에만 참가자를 변경한다. 첫 문장의 반환 행이 없으면 버전 충돌로 처리한다.

배치가 끝난 뒤에는 FastAPI 세션을 롤백해도 D1 변경이 남는다. 응답이 끊기면 [0019](0019-room-recovery.md)에 따라 저장 결과를 조회한다.
