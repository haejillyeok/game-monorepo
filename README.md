# 해질녘

Next.js 웹과 FastAPI 게임 서버를 함께 개발하는 저장소입니다.

[사용자 분기 흐름도](#사용자-분기-흐름도) | [데이터베이스 ERD](#데이터베이스-erd) | [게임 부하 테스트](#로컬-게임-부하-테스트) | [결정 기록](#결정-기록)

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
| `make test` | 웹 + API | ERD 범례, 웹, API, 로컬 D1 배치 테스트를 실행합니다. |
| `make setup-api` | API | mise 도구를 설치하고 API 가상환경의 의존성을 잠금 파일에 맞춥니다. |
| `make migrate` | 로컬 DB | SQLite에 미적용 SQL을 실행하고 필수 테이블과 열을 확인합니다. |
| `make reset-local-db` | 로컬 DB | 기존 SQLite 파일을 같은 폴더에 백업하고 빈 DB를 만듭니다. |

`make migrate`는 [마이그레이션](db/migrations/)을 번호순으로 적용합니다. 이미 적용한 SQL은 수정해도 다시 실행되지 않습니다. 마이그레이션 후에도 이전 개발용 스키마가 호환되지 않으면 개발 서버와 Docker Compose를 종료한 뒤 `make reset-local-db`를 실행하세요. 이전 데이터는 출력된 `.bak` 파일에 남습니다.

API를 Docker로 실행하려면 `docker compose up --build`를 사용합니다.

## 로컬 게임 부하 테스트

[서버 최적화 요약](docs/optimization.md) | [최적화 보고서 HTML 다운로드](.archify/explainer-optimization-20261220-151856/optimization.html?raw=true)

[부하 테스트 결과와 실행 방법](docs/load-test.md) | [부하 테스트 HTML](.archify/explainer-capacity-20261220-004310/capacity.html) | [측정 데이터](.archify/explainer-capacity-20261220-004310)

## 사용자 분기 흐름도

[![진입, 객실, 게임, 접속과 이탈에 따른 사용자 흐름과 구현 상태](docs/flows/map.png)](docs/flows/map.png)

[서버 구조 보기](docs/flows/server.png) | [상세 흐름도 열기와 갱신 방법](docs/flows/README.md)

## 데이터베이스 ERD

[![사용자와 객실, 현재 참가자, 종료된 판과 참가자별 결과의 관계](db/erd/schema.png)](db/erd/schema.png)

[ERD 생성과 관리](db/erd/README.md)

## 결정 기록

- [끝말잇기 결정 기록](docs/adr/README.md)
- [FastAPI 아키텍처 결정 기록](apps/api/docs/adr/README.md)
- [웹 아키텍처 결정 기록](apps/web/docs/adr/README.md)
- [ADR과 구현 대조 결과 (2026년 12월 17일)](docs/adr-review.md)

## API와 인프라

HTTP 경로는 `/api/v1`로 시작합니다. 실행 중인 서버에서 Swagger UI는 `/api/docs`, HTTP 명세는 `/api/openapi.json`, WebSocket 명세는 `/api/asyncapi.json`으로 확인합니다.

웹 개발 서버를 시작하면 두 명세로 [클라이언트](apps/web/docs/adr/0006-api-contracts.md)를 갱신합니다. 작업 중에는 저장소 루트에서 다음 명령으로 다시 확인할 수 있습니다. 처음 실행할 때는 `make setup`으로 Java를 포함한 개발 도구를 설치합니다.

| 명령 | 동작 |
| --- | --- |
| `mise exec -- pnpm --dir apps/web api:check` | 현재 FastAPI 코드와 생성 결과를 파일 수정 없이 비교합니다. |
| `mise exec -- pnpm --dir apps/web api:generate` | 최신 명세로 웹 클라이언트를 다시 생성합니다. |

두 명령에 `--origin http://127.0.0.1:8000`을 붙이면 해당 서버에서 두 명세를 가져옵니다.

- [인프라 구성도](docs/architecture/haejillyeok.svg)
- [최초 인프라 설정 가이드](docs/infra-setup.md)
