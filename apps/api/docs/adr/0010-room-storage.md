# 0010 객실 저장과 버전 충돌

[D1의 문장별 커밋 제약](0003-database-sessions.md) 때문에 [객실 한 행](../../../../db/migrations/0001_initial.sql)에 참가자와 준비한 손님의 ID 목록을 JSON으로 저장한다. 참가자 목록의 첫 사람이 방장이다. 비공개 객실은 솔트와 비밀번호 해시만 보관한다.

## 객실 변경

[객실 서비스](../../domains/rooms/application/service.py)는 입장, 퇴장, 준비, 시작, 설정 변경을 각각 메서드로 제공한다. [매퍼](../../domains/rooms/application/mapper.py)로 활성 객실을 복원하고, 대상이 없으면 `ROOM_NOT_FOUND`로 처리한다. 변경 전후의 상태가 같으면 버전과 수정 시각을 유지하고, 달라지면 한 번만 갱신한다.

## 버전 충돌

새 객실의 버전은 1이다. [객실 저장소](../../domains/rooms/infrastructure/sql_repository.py)는 조회한 버전과 일치하는 활성 행만 갱신하고 버전을 1 올린다. 생성 시 ID가 겹치거나 갱신할 행이 없으면 기존 데이터를 유지하고 서비스가 `ROOM_VERSION_CONFLICT`를 반환한다. 호출자는 최신 상태에서 요청이 여전히 유효한지 다시 확인해야 한다.

게임이 조기 종료되어도 남은 사람이 결과를 확인할 수 있도록 객실을 유지한다. 마지막 사람이 나가면 같은 갱신 문에서 [소프트 삭제](0007-table-timestamps.md)한다.
