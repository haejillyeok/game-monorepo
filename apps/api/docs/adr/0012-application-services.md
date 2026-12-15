# 0012 저장소와 애플리케이션 서비스의 책임

객실 변경 방식과 트랜잭션 범위는 [0013](0013-transaction-ownership.md)에서 변경했다.

[의존성 조립](0001-dependency-management.md), [세션 관리](0003-database-sessions.md), [도메인 상태 관리](0006-domain-state.md), [오류 처리](0008-api-responses.md), [객실 저장](0010-room-storage.md), [게스트 생성](0011-user-identity.md)의 후속 결정이다.

요청마다 같은 세션을 저장소와 서비스에 주입한다. 라우터는 서비스를 호출한다. 저장소 계약은 application에 두고 SQL 구현은 레코드, 발급된 ID, 쓰기 성공 여부만 반환한다. 저장소는 도메인 객체를 생성하거나 세션을 커밋하지 않는다.

[사용자 서비스](../../domains/users/application/service.py)는 닉네임을 한 번 생성하고 태그가 중복되면 최대 10회까지 삽입을 시도한다. DB가 발급한 ID로 사용자를 만든다. 조회한 레코드가 도메인 검증에 실패하면 원인을 보존한 내부 오류로 변환한다.

[객실 서비스](../../domains/rooms/application/service.py)는 새 객실을 버전 1로 저장한다. 수정할 때는 edit 블록에 [매퍼](../../domains/rooms/application/mapper.py)가 복원한 객실을 전달한다. 활성 객실이 없으면 ROOM_NOT_FOUND로 처리한다. 블록이 정상적으로 끝나면 조회한 버전을 조건으로 한 번 갱신한다. ID 중복이나 갱신 실패는 ROOM_VERSION_CONFLICT로 처리한다.

[트랜잭션](../../domains/transaction.py)은 서비스의 쓰기 작업 단위로 관리한다. 성공하면 커밋하고 예외가 발생하면 롤백한 뒤 다시 전달한다. 여러 저장소를 함께 사용할 때는 한 서비스의 트랜잭션 안에서 같은 세션의 저장소들을 호출한다. D1은 이미 실행한 문장을 되돌릴 수 없으므로 함께 반영해야 하는 변경은 한 문장으로 처리한다.
