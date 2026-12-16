# 0002 브라우저와 API의 동일 출처 통신

게스트 인증은 서버가 발급한 HttpOnly 쿠키를 사용한다. 브라우저가 쿠키를 같은 출처로 보낼 수 있도록 웹은 [API 경로 규칙](../../../api/docs/adr/0002-http-routing.md)에 따라 `/api/v1`로 시작하는 상대 경로를 사용한다.

개발 환경에서는 [Next.js 설정](../../next.config.mjs)이 `/api` 요청을 FastAPI로 전달한다. API 포트를 변경하면 [웹 환경변수](../../.env.example)의 `API_ORIGIN`도 같은 주소와 포트로 맞춘다. 경로는 포함하지 않는다.

운영 환경에서는 [Cloudflare Worker](../../../../infra/deploy/web/worker.mjs)가 API 요청을 컨테이너로 전달한다. Next.js 프로덕션 서버만 따로 실행하면 이 전달 경로가 없으므로 통합 검증에는 개발 서버 조합이나 Worker가 필요하다.
