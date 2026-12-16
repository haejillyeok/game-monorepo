# 0012 의존성 조립과 계층별 책임

DB 연결이나 저장 형식이 바뀌어도 라우터와 게임 규칙을 유지할 수 있도록 다음과 같이 책임을 나눈다.

| 계층 | 책임 |
| --- | --- |
| [bootstrap](../../bootstrap/users.py) | 요청 세션에 연결된 저장소와 트랜잭션을 서비스에 주입한다. 테스트에서는 FastAPI 의존성을 교체할 수 있다. |
| [라우터](../../domains/users/presentation/router.py) | 요청을 검증하고 주입받은 서비스를 호출해 HTTP 응답을 만든다. |
| [애플리케이션](../../domains/rooms/application/) | 저장소 계약을 정의한다. 서비스는 레코드에서 도메인 객체를 복원하고 동작을 요청한 뒤 변경을 저장한다. |
| [도메인](../../domains/rooms/domain/room.py) | 준비, 시작 등 동작별 조건을 확인하고 관련 값을 함께 바꾼다. 호출자가 필드를 직접 수정하지 않는다. |
| [SQL 저장소](../../domains/rooms/infrastructure/sql_repository.py) | 레코드와 DB 행을 변환한다. 조회 결과, 발급된 ID 또는 쓰기 성공 여부를 반환하며 도메인 객체를 만들거나 세션을 커밋하지 않는다. |

예를 들어 [객실 서비스](0010-room-storage.md)는 입장과 시작을 각각 메서드로 제공한다. [매퍼](../../domains/rooms/application/mapper.py)가 참가자 목록을 복원하고 객실이 [방장 권한과 준비 상태](../../../../docs/adr/0002-room-lifecycle.md)를 확인한다. 저장 데이터가 유효하지 않으면 [사용자 복원 오류](0008-api-responses.md)와 [객실 격리](0018-room-availability.md)를 구분한다.

서비스마다 커밋하던 방식은 [최상위 호출이 트랜잭션을 관리하는 방식](0013-transaction-ownership.md)으로 바뀌었다.
