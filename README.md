# game-monorepo
mise와 GNU Make를 설치한 뒤 저장소 루트에서 실행합니다.

```sh
mise trust
make setup
make dev
```

[웹](http://localhost:3000)과 [API 문서](http://localhost:8000/docs)를 열 수 있습니다. Ctrl+C로 두 서버를 종료합니다.
`make test`는 웹 타입 검사와 홈 화면 테스트, API 상태 확인 테스트를 실행합니다.

도구 버전은 루트 `mise.toml`에서 관리합니다. 의존성을 변경하면 해당 앱의 `pnpm-lock.yaml` 또는 `uv.lock`도 함께 커밋합니다.
기본 포트가 사용 중이면 `PORT=3300 API_PORT=8300 make dev`로 변경할 수 있습니다.
