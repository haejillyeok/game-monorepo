# 0023 객실 참가자 저장

[0010](0010-room-storage.md)에서 객실 한 행에 JSON으로 저장하던 참가자 목록을 [room_members](../../../../db/migrations/0001_initial.sql)로 옮겼다. 한 사용자가 여러 객실에 참가할 수 있으므로 객실과 사용자 조합당 한 행을 둔다. 두 외래 키로 객실과 사용자의 존재를 확인한다. 계정 삭제 시에는 활성 객실에 참가 중인지 사용자 ID로 조회한다.

[저장소](../../domains/rooms/infrastructure/sql_repository.py)는 조회할 때 참가자 ID와 준비한 손님 ID를 각각 JSON 배열로 모아 [매퍼](../../domains/rooms/application/mapper.py)에 전달한다.

입장 순서는 `position`, 준비 여부는 `is_ready`에 기록한다. 가장 먼저 들어온 사람이 방장이다. 다시 입장하면 맨 뒤에 추가한다.

퇴장하면 참가 행을 삭제한다. 입퇴장 이력을 보관하지 않으므로 [공통 시간 컬럼 규칙](0007-table-timestamps.md) 중 `deleted_at`은 적용하지 않는다. 격리 객실을 관리자가 폐쇄할 때는 조사에 필요한 참가 기록을 남긴다.

객실과 참가자는 [한 배치로 저장한다](0024-room-batch.md).
