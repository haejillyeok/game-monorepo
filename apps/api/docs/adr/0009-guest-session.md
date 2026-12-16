# 0009 게스트 JWT와 본인 확인

`POST /api/v1/users`는 새 사용자 ID를 `sub`에 넣고 발급 시각 `iat`와 만료 시각 `exp`를 포함한 JWT를 HS256으로 서명한다. 유효기간은 7일이다. DB에 토큰을 저장하지 않고 갱신 토큰도 발급하지 않는다. 쿠키를 잃거나 토큰이 만료되면 새 게스트를 만들어야 한다.

토큰은 응답 본문에서 제외하고 `guest_session` 쿠키로만 전달한다. 경로는 `/api`이며 HttpOnly와 SameSite=Lax를 적용한다. 로컬 루프백 주소의 HTTP 요청을 제외하고 Secure를 적용한다.

[CurrentUserId](../../bootstrap/users.py)는 DB 조회 없이 토큰을 검증한다. 이 방식으로는 사용자 삭제나 개별 토큰 폐기를 감지할 수 없다. 본인 조회를 포함한 보호 경로는 [공통 인증](0015-guest-auth.md)으로 활성 사용자까지 확인한다.

[환경 설정](0004-runtime-settings.md)의 `JWT_SECRET`에는 `openssl rand -hex 32`로 생성한 키를 사용한다. D1 환경에서는 모든 인스턴스에 같은 키를 설정한다. 키를 교체하면 기존 토큰이 모두 무효화된다. SQLite 환경에서 키를 생략하면 프로세스마다 임시 키를 생성한다.
