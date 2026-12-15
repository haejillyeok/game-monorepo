# 해질녘

Next.js 웹과 FastAPI 게임 서버를 함께 개발하는 저장소입니다.

## 로컬 실행

mise와 GNU Make를 설치한 뒤 저장소 루트에서 실행합니다.

```sh
mise trust
make setup
make dev
```

기본 포트는 웹 `3000`, API `8000`입니다. 로컬 설정을 바꾸려면 웹은 [환경변수 예제](apps/web/.env.example)를 `apps/web/.env.local`로, API는 [환경변수 예제](apps/api/.env.example)를 `apps/api/.env`로 복사해 수정합니다.

## Make 명령

| 명령 | 대상 | 동작 |
| --- | --- | --- |
| `make setup` | 웹 + API | mise 도구와 두 앱의 의존성을 설치합니다. |
| `make dev` | 웹 + API | 로컬 DB 마이그레이션을 적용한 뒤 Next.js와 FastAPI 개발 서버를 함께 실행합니다. |
| `make test` | 웹 + API | 웹 타입 검사와 Vitest를 실행한 뒤 API 테스트를 pytest로 실행합니다. |
| `make setup-api` | API | mise 도구를 설치하고 API 가상환경의 의존성을 잠금 파일에 맞춥니다. |
| `make migrate` | 로컬 DB | SQLite에 아직 적용하지 않은 마이그레이션을 실행합니다. |

API를 Docker로 실행하려면 `docker compose up --build`를 사용합니다.

## 문서

- API 경로는 `/api/v1`이며, 실행 중인 서버의 `/api/docs`에서 엔드포인트를 확인할 수 있습니다.
- [인프라 구성도](docs/architecture/haejillyeok.svg)
- [최초 인프라 설정 가이드](docs/infra-setup.md)

## 방 상태 저장

[방 저장소](apps/api/domains/rooms/infrastructure/sql_repository.py)는 방마다 최신 상태 한 건을 JSON으로 저장합니다. 처음 저장할 때는 `expected_version=0`을 전달하고 이후에는 조회한 버전을 전달합니다. 다른 요청이 먼저 저장했다면 `StateConflict`가 발생합니다. 최신 상태를 다시 읽고 요청이 여전히 유효한지 판단한 뒤 반영합니다. 연결 객체와 인증 정보는 저장하지 않습니다.

## D1 통합 테스트

`make test`는 SQLite와 D1 모의 응답을 사용합니다. 원격 D1에서 검증하려면 [마이그레이션](db/migrations/)을 적용한 테스트 전용 DB를 준비하고 셸에 `TEST_D1_ACCOUNT_ID`, `TEST_DATABASE_ID`, `TEST_D1_API_TOKEN`을 설정한 뒤 `make test-d1`을 실행합니다. 운영 DB는 사용하지 마세요.

테스트는 임의의 ID로 방 상태와 사용자를 저장하고 갱신한 뒤 해당 ID의 행을 삭제합니다. 실행이 강제로 중단되면 테스트 데이터가 남을 수 있습니다.
