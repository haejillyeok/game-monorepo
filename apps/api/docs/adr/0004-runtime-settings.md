# 0004 API 환경 설정과 기본값 관리

서버와 로컬 마이그레이션이 같은 DB 파일을 열도록 설정의 타입, 검증 규칙, 기본값을 Pydantic `Settings`에 정의한다. 프로세스 환경변수가 있으면 그 값을 사용하고, 없으면 `apps/api/.env`, 코드 기본값 순으로 읽는다. 웹은 자체 설정 파일을 사용한다. [설정 정의](../../config.py), [API 환경변수 예제](../../.env.example)

기본 포트는 `8000`이고 SQLite 상대 경로는 저장소 루트를 기준으로 해석한다. 기본 DB 파일은 `db/data/game.sqlite3`다. 운영 컨테이너에는 `DB_BACKEND=d1`과 계정 ID, DB ID, API 토큰을 주입하며 `Settings`가 필수값을 검증한다. [운영 환경변수 주입](../../../../infra/deploy/api/release-api.mjs)
