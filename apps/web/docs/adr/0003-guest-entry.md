# 0003 게스트 입장과 세션 재사용

화면을 열기만 한 방문자에게 계정이 생기지 않도록 [바로 입장 버튼](../../src/features/enter-lobby/ui/enter-lobby-button.tsx)을 누른 뒤 [세션 조회](../../src/entities/guest/api/guest.ts)를 시작한다. 요청이 진행되는 동안 버튼을 비활성화한다.

[게스트 인증 계약](../../../api/docs/adr/0015-guest-auth.md)에 따라 `GET /api/v1/users/me`로 본인을 확인한다. 성공하면 기존 게스트를 사용하고 HTTP 상태가 `401`이고 `error.code`가 `USER_SESSION_REQUIRED`인 경우에만 `POST /api/v1/users`로 게스트를 만든다. 통신 장애나 서버 오류가 발생하면 입장 화면에서 재시도할 수 있게 한다.

인증 쿠키는 [동일 출처 통신](0002-api-routing.md)을 통해 브라우저가 관리한다. 화면에는 서버가 반환한 [공개 ID](../../../../docs/adr/0011-guest-profile.md)를 표시한다.
