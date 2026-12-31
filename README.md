# 해질녘

Next.js 웹과 [Rust 게임 서버](apps/api/README.md)를 함께 개발하는 저장소입니다.

[사용자 분기 흐름도](#사용자-분기-흐름도) | [데이터베이스 ERD](#데이터베이스-erd) | [게임 부하 테스트](#로컬-게임-부하-테스트) | [결정 기록](#결정-기록)

## 로컬 실행

mise, GNU Make와 SQLite 빌드용 C 컴파일러를 설치한 뒤 저장소 루트에서 실행합니다.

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
| `make dev` | 웹 + API | 로컬 DB 마이그레이션을 적용한 뒤 Next.js와 Rust API를 함께 실행합니다. |
| `make test` | 웹 + API + AI | 웹, Rust API, AI 추론 계약, 이전 저장 형식과 로컬 D1 배치를 검사합니다. |
| `make setup-api` | API | mise 도구를 설치하고 Rust와 Python 의존성을 잠금 파일에 맞춥니다. |
| `make migrate` | 로컬 DB | SQLite에 미적용 SQL을 실행하고 필수 테이블과 열을 확인합니다. |
| `make reset-local-db` | 로컬 DB | 기존 SQLite 파일을 같은 폴더에 백업하고 빈 DB를 만듭니다. |

`make migrate`는 [마이그레이션](db/migrations/)을 번호순으로 적용합니다. 이미 적용한 SQL은 수정해도 다시 실행되지 않습니다. 마이그레이션 후에도 이전 개발용 스키마가 호환되지 않으면 개발 서버와 Docker Compose를 종료한 뒤 `make reset-local-db`를 실행하세요. 이전 데이터는 출력된 `.bak` 파일에 남습니다.

[Rust API](apps/api/src/main.rs)가 8000번에서 HTTP와 WebSocket을 받습니다. 계정, 객실, 게임 규칙과 저장을 한 프로세스에서 처리합니다. Rust 코드를 바꾸면 개발 서버를 다시 시작합니다.

사람끼리 하는 대결에는 AI 서버가 필요하지 않습니다. AI 모드에서는 별도의 [Python 서버](apps/ai/README.md)가 추론만 맡습니다. [현재 빌드](apps/api/build_assets.py)는 기존 Python 정의에서 명사 색인과 API 명세를 만듭니다. 배포 이미지에는 Python을 포함하지 않습니다.

API를 Docker로 실행하려면 `docker compose up --build`를 사용합니다.

## 로컬 게임 부하 테스트

[Rust 서버의 lite 부하 시험](docs/load-rust.md)에서 4인 객실 35개(140명)까지 측정한 모든 구간이 10회씩 통과했습니다. 단어 제출부터 네 명의 상태 확인까지 걸린 시간의 P95가 500ms 이하면 통과입니다.

[![Rust 서버의 객실별 지연과 통과 횟수](docs/load/rust/repeat/capacity.svg)](docs/load-rust.md)

### 이전 서버 측정 기록

[이전 Python 서버 최적화 요약](docs/optimization.md) | [최적화 보고서 HTML 다운로드](.archify/explainer-optimization-20261220-151856/optimization.html?raw=true)

[HTTP 처리와 CPU 비교](docs/load/http.svg) | [이전 CPU와 메모리 측정](docs/load/usage.svg) | [FastAPI와 Go의 동시 객실 수와 지연 측정](docs/load-test.md) | [Go 통합 배포 전후 비교](docs/load-test-details.md#go-통합-배포-전후) | [이전 Python 서버 부하 테스트 HTML](.archify/explainer-capacity-20261220-004310/capacity.html) | [이전 측정 데이터](.archify/explainer-capacity-20261220-004310)

## 사용자 분기 흐름도

[![진입, 객실, 게임, 접속과 이탈에 따른 사용자 흐름과 구현 상태](docs/flows/map.png)](docs/flows/map.png)

[Rust 서버 구조](docs/flows/server.png) | [Rust 객실 내부](docs/flows/runtime.png) | [상세 흐름도 열기와 갱신 방법](docs/flows/README.md)

## 데이터베이스 ERD

[![사용자와 객실, 현재 참가자, 종료된 판과 참가자별 결과의 관계](db/erd/schema.png)](db/erd/schema.png)

[ERD 생성과 관리](db/erd/README.md)

## 결정 기록

- [끝말잇기 결정 기록](docs/adr/README.md)
- [API 아키텍처 결정 기록](apps/api/docs/adr/README.md)
- [웹 아키텍처 결정 기록](apps/web/docs/adr/README.md)
- [ADR과 구현 대조 결과 (2026년 12월 17일)](docs/adr-review.md)

## API와 인프라

HTTP 경로는 `/api/v1`로 시작합니다. 실행 중인 서버에서 Swagger UI는 `/api/docs`, HTTP 명세는 `/api/openapi.json`, WebSocket 명세는 `/api/asyncapi.json`으로 확인합니다.

웹 개발 서버를 시작하면 두 명세로 [클라이언트](apps/web/docs/adr/0006-api-contracts.md)를 갱신합니다. 작업 중에는 저장소 루트에서 다음 명령으로 다시 확인할 수 있습니다. 처음 실행할 때는 `make setup`으로 Java를 포함한 개발 도구를 설치합니다.

| 명령 | 동작 |
| --- | --- |
| `mise exec -- pnpm --dir apps/web api:check` | 빌드용 API 명세와 웹 클라이언트를 파일 수정 없이 비교합니다. |
| `mise exec -- pnpm --dir apps/web api:generate` | 최신 명세로 웹 클라이언트를 다시 생성합니다. |

두 명령에 `--origin http://127.0.0.1:8000`을 붙이면 해당 서버에서 두 명세를 가져옵니다.

- [인프라 구성도](docs/architecture/haejillyeok.svg)
- [최초 인프라 설정 가이드](docs/infra-setup.md)
