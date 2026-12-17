# 0014 객실 연결과 접속 기한 관리

## 연결과 종료

[게스트 쿠키](0009-guest-session.md)의 경로가 `/api`이므로 각 탭은 `/api/v1/rooms/{room_id}/ws`에 연결한다. [공통 인증](0015-guest-auth.md)을 거쳐 참가 여부와 접속 기한을 확인한 뒤 연결을 승인한다. 대기와 게임 진행 중 접속 확인과 [객실 상태 전송](0020-room-snapshots.md)에 같은 소켓을 쓴다. 명시적 퇴장을 포함한 변경 요청은 HTTP로 받는다.

[서버](../../domains/rooms/presentation/socket.py)는 연결 직후 텍스트 `ping`을 보내고 10초 안에 `pong`을 받으면 5초 뒤 다시 확인한다. 응답이 없거나 연결이 닫히면 [마지막 연결 종료 시점부터 재접속 유예](../../../../docs/adr/0012-room-presence.md)를 적용한다.

[현재 배포](../../../../infra/deploy/web/worker.mjs)는 단일 컨테이너와 단일 API 프로세스를 사용한다. [RoomPresence](../../domains/rooms/application/presence.py)는 객실과 사용자별로 연결 토큰과 기한을 메모리에 보관한다. 프로세스를 늘리기 전에는 연결 상태와 만료 처리 권한을 공유해야 한다.

[연결 등록과 해제](../../bootstrap/connections.py)는 소켓별 토큰을 사용한다. 작업이 취소돼도 해당 토큰을 제거한다. 재입장 전의 연결이 뒤늦게 끊겨도 새 연결은 유지한다.

## 만료와 객실 변경

[객실별 태스크](0028-room-tasks.md)는 접속 기한이나 재확인 시각에 맞춰 [미확인 저장 결과](0019-room-recovery.md)를 조회하고 기한이 지난 참가자를 찾는다. [RoomCoordinator](../../domains/rooms/application/coordinator.py)는 [객실 잠금](0017-top-down-locking.md) 안에서 기한을 다시 확인한 뒤 퇴장을 처리한다. 저장 충돌이나 일시적 오류가 발생하면 다음 검사에서 재시도한다.

검사 사이에 기한이 지날 수 있으므로 입장, 준비, 설정 변경, 시작 직전에도 같은 잠금 안에서 만료를 처리한다. 만료에 따른 퇴장은 별도로 저장한다. 예를 들어 마지막 손님의 기한이 지나 게임 시작이 거절돼도 퇴장은 유지된다.

만료 재시도 중인 참가자가 있을 때는 [요청별 처리 기준](0032-shared-expiry-policy.md)을 따른다.
