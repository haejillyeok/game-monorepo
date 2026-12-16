# 해질녘

Next.js 웹과 FastAPI 게임 서버를 함께 개발하는 저장소입니다.

[사용자 분기 흐름도](#사용자-분기-흐름도) | [데이터베이스 ERD](#데이터베이스-erd) | [결정 기록](#결정-기록)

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

이미 적용한 [초기 SQL](db/migrations/0001_initial.sql)은 수정해도 다시 실행되지 않습니다. 스키마가 다르면 개발 서버와 Docker Compose를 종료한 뒤 `make reset-local-db`를 실행하세요. 이전 데이터는 출력된 `.bak` 파일에 남습니다.

API를 Docker로 실행하려면 `docker compose up --build`를 사용합니다.

## 사용자 분기 흐름도

[![진입, 객실, 게임, 접속과 이탈에 따른 사용자 흐름과 구현 상태](docs/flows/map.png)](docs/flows/map.png)

[상세 흐름도 열기와 갱신 방법](docs/flows/README.md)

## 데이터베이스 ERD

[![사용자와 객실을 연결하는 객실 참가자 테이블과 외래 키](db/erd/schema.png)](db/erd/schema.png)

[ERD 생성과 관리](db/erd/README.md)

## 결정 기록

- [끝말잇기 결정 기록](docs/adr/README.md)
- [FastAPI 아키텍처 결정 기록](apps/api/docs/adr/README.md)
- [웹 아키텍처 결정 기록](apps/web/docs/adr/README.md)

## API와 인프라

- API 경로는 `/api/v1`이며, 실행 중인 서버의 `/api/docs`에서 엔드포인트를 확인할 수 있습니다.
- [인프라 구성도](docs/architecture/haejillyeok.svg)
- [최초 인프라 설정 가이드](docs/infra-setup.md)
