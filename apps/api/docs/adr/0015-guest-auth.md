# 0015 HTTP와 WebSocket의 공통 게스트 인증

[0009](0009-guest-session.md)와 [0014](0014-room-presence.md)의 후속 결정이다. 인증이 필요한 HTTP와 WebSocket 경로는 [진입점](../../main.py)의 `protected` 라우터에 등록한다. 상태 확인, 게스트 생성, 공개 프로필 조회는 인증 없이 사용할 수 있다. 본인 조회 경로 `/users/me`는 공개 프로필의 경로 변수보다 먼저 등록한다.

[require_guest](../../bootstrap/auth.py)는 FastAPI 라우터 의존성으로 핸들러 실행 전후에 동작한다. 실행 전에 쿠키의 JWT 서명, 사용자 ID, 만료 시각과 사용자 활성 여부를 확인한다. 핸들러가 요청하는 `CurrentUser`는 같은 요청에서 검증한 사용자를 재사용한다. `GET /api/v1/users/me`는 이 프로필을 반환한다.

[잠금 순서](0017-top-down-locking.md)를 지키기 위해 인증 조회의 트랜잭션을 끝내고 DB 커넥션을 반납한 뒤 핸들러를 실행한다. [HTTP 요청에서는 세션 객체를 재사용한다](../../tests/test_room_regressions.py). WebSocket은 대기 중에 커넥션을 점유하지 않고 [연결 등록과 상태 조회](../../bootstrap/connections.py)마다 별도 세션을 연다.

HTTP 인증 실패는 401과 `USER_SESSION_REQUIRED`로 응답한다. WebSocket은 Origin도 검사하며 인증 실패 시 연결을 승인하지 않는다. 운영에서는 같은 HTTPS 출처만 허용한다. 로컬에서는 양쪽 모두 루프백 주소일 때 HTTP 출처도 허용한다. 연결이 유지되는 동안에는 최초 JWT의 만료 시각에 코드 1008로 연결을 닫는다. 연결을 다시 열 때 새로 인증한다. 연결 중 계정 삭제나 브라우저 쿠키 변경을 실시간 감지하지 않는다.
