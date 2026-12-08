# 해질녘

Next.js 웹과 FastAPI 게임 서버를 함께 개발하는 저장소입니다.

## 로컬 실행

mise와 GNU Make를 설치한 뒤 저장소 루트에서 실행합니다.

```sh
mise trust
make setup
make dev
```

FastAPI 의존성만 설치하려면 `make setup-api`를 실행합니다. 가상환경은 `apps/api/.venv`에 생성됩니다.

로컬 설정은 각 앱에서 관리합니다. 웹은 `apps/web/.env.example`을 `apps/web/.env.local`로,
API는 `apps/api/.env.example`을 `apps/api/.env`로 복사합니다.
API 설정의 타입과 기본값은 `apps/api/config.py`의 `Settings`에서 관리합니다.
파일이나 값이 없으면 웹 포트 3000, API 포트 8000, 로컬 SQLite를 사용합니다.
셸에서 지정한 값이 우선하며 `.env`는 Git에서 제외됩니다.
`GAME_SQLITE_PATH`는 호스트 실행용이며 상대 경로는 저장소 루트 기준입니다.
Compose에서 API 포트 설정을 적용하려면 `docker compose --env-file apps/api/.env up --build`를 사용합니다. Compose는 DB는 `db/data/`를 마운트합니다.

포트 변경은 `PORT=3300 API_PORT=8300 make dev`, 테스트는 `make test`로 실행합니다.

로컬 사용자 데이터는 `db/data/game.sqlite3`에 저장합니다. `make dev`는 시작 전에
`db/migrations/`의 SQL을 적용합니다. `make migrate`로 이 단계만 실행할 수 있습니다.
API를 Docker로 실행하려면 `docker compose up --build`를 사용합니다. 호스트와
컨테이너는 같은 DB 파일을 사용합니다.

DB 연결은 `apps/api/storage/`에서 선택합니다. 기본값은 SQLite이며 운영 배포에서 `DB_BACKEND=d1`과 D1 자격 증명을 주입합니다. FastAPI가 요청별 SQLAlchemy 세션을 도메인 저장소에 주입합니다.
D1 REST 드라이버는 문장마다 커밋하므로 사용자 저장은 단일 upsert로 처리합니다.
여러 쓰기를 실행한 뒤 세션을 롤백해도 D1에 성공한 문장은 남습니다.

마이그레이션 진입점은 `infra/storage/migrate.py`입니다. `make migrate`는 SQLite에 적용하고,
DB 배포 워크플로는 같은 진입점에서 `d1 local`로 검증한 뒤 승인 후 `d1 remote`로 적용합니다.

## 인프라와 배포

![해질녘 인프라와 배포](docs/architecture/haejillyeok.svg)

[최초 인프라 설정 가이드](docs/infra-setup.md)
