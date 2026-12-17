# 0037 빠른 입장 성공 응답 유실에 대비한다

[0033 빠른 입장 복구](0033-quick-join-recovery.md)에서 지연 성공만 기억하면 정상 커밋 이후 HTTP 응답이 유실됐을 때 다른 객실에 들어갈 수 있다. [첫 연결 전 재요청 규칙](../../../../docs/adr/0017-quick-join-before-connection.md)에 따라 사용자별로 최초 연결 전의 성공 결과를 기억한다.

[RoomCoordinator](../../domains/rooms/application/coordinator.py)가 정상 저장을 확인하면 객실 잠금 안에서 첫 연결 기한과 결과를 등록한다. 저장 응답이 유실되면 [RoomRecoveryService](../../domains/rooms/application/recovery_service.py)가 즉시 또는 지연 조회로 입장을 확인할 때 같은 결과를 등록한다. 이미 연결을 마쳤다면 결과를 다시 만들지 않는다.

[매칭 서비스](../../domains/rooms/application/matchmaking.py)는 후보 조회 전에 기존 결과의 객실, 게임 종류, 참가 자격과 기한을 확인한다. 유효하면 같은 ID를 반환하고 새로운 쓰기를 하지 않는다. 결과는 이전 결정과 같이 단일 API 프로세스 메모리에 두며 재시작 시에는 유지하지 않는다.

[정상 성공과 연결](../../tests/test_presence.py), [저장 응답 유실](../../tests/test_room_recovery.py), [동시 요청](../../tests/test_room_locking.py)을 각각 검증한다.

[승인과 연결 확정](0040-socket-approval.md)은 나누어 처리한다. 승인 실패만으로 최초 접속 기한이나 성공 기록을 해제하지 않는다.
