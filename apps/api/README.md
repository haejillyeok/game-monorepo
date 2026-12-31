# 게임 서버

[서버 구조](docs/adr/0061-rust-api.md) | [객실 처리 흐름](../../docs/flows/README.md) | [부하 시험](../../docs/load-rust.md)

저장소 루트에서 `make setup` 후 `make dev`를 실행한다. API만 개발할 때는 다음 순서로 실행한다.

```sh
make setup-api
make migrate
cd apps/api
mise exec -- uv run --locked python build_assets.py
mise exec -- cargo run --locked
```

기본 주소는 `http://127.0.0.1:8000`이다. 설정은 [환경변수 예제](.env.example)를 참고한다. 명사 목록이나 API 정의가 바뀌면 자료를 다시 생성하고 서버를 재시작한다. Docker 빌드는 이 과정을 자동으로 수행한다.

| 작업 | 확인할 코드 |
| --- | --- |
| 기동, 종료와 객실 복구 | [main.rs](src/main.rs), [actor.rs](src/actor.rs) |
| HTTP 경로, 입력 검사와 오류 응답 | [http.rs](src/http.rs), [error.rs](src/error.rs) |
| 게스트 생성과 세션 검증 | [users.rs](src/users.rs) |
| WebSocket 연결과 대기 채팅 | [socket.rs](src/socket.rs) |
| 입퇴장, 방장 권한과 준비 | [room.rs](src/room.rs) |
| 한 판의 진행과 단어 판정 | [game.rs](src/game.rs), [lexicon.rs](src/lexicon.rs), [판정 테스트](src/game/tests.rs) |
| 판 상태 복원과 검증 | [game/restore.rs](src/game/restore.rs) |
| 객실 저장과 판 결과 기록 | [room/storage.rs](src/room/storage.rs), [sql.rs](src/sql.rs) |
| SQLite 트랜잭션과 D1 요청 | [db.rs](src/db.rs) |
| 명사 색인과 API 문서 생성 | [build_assets.py](build_assets.py) |

`cargo test --locked`는 Rust 단위 테스트를 실행한다. 루트의 `make test`는 [실제 서버를 시작해](tests/test_rust_migration.py) 쿠키, 저장 형식 호환성, 동시 제출, 채팅, 재시작과 D1 응답 유실도 검사한다. Python 구현을 이용하는 검사는 기존 규칙과 명세를 확인한다. 운영 이미지는 Rust 서버만 실행한다.
