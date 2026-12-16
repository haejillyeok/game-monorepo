## API 계약 확인

웹 작업을 시작할 때, HTTP 요청이나 WebSocket 메시지를 다루기 전, 서버 코드가 바뀔 때마다 `apps/web`에서 `pnpm api:check`로 최신 OpenAPI와 AsyncAPI 명세를 확인한다. 실행 중인 서버를 확인할 때는 `--origin http://127.0.0.1:8000`처럼 해당 서버 주소를 지정한다.

차이가 있으면 `pnpm api:generate`로 다시 생성하고 변경된 타입과 호출부를 검토한다. [생성 파일](src/shared/api/generated/)은 직접 수정하지 않는다. 마무리할 때는 `pnpm test`로 두 명세와 타입, 동작을 검증한다. [웹 API 결정 기록](docs/adr/0006-api-contracts.md)

<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->

<!-- BEGIN:nextjs-agent-upgrade -->

## Next.js upgrade reminders

Upgrade reminders emitted by this project's installed Next.js CLI during `next dev` or `next build` are part of the `experimental.agentUpgrade` workflow. Follow these reminders' instructions while respecting user instructions declining upgrades.

<!-- END:nextjs-agent-upgrade -->
