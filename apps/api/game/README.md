# 게임 서버

[실행과 배포 결정](../docs/adr/0057-fastapi-gateway.md), [lite 전송 최적화](../docs/adr/0058-lite-socket-delivery.md)와 [부하 측정](../../../docs/load-test.md)을 함께 확인한다. 개발할 때는 저장소 루트에서 `make setup`과 `make dev`를 실행한다. Go 파일을 수정하면 `make dev`를 다시 시작한다.

## 변경할 곳

| 변경 목적 | 진입점 | 책임 |
| --- | --- | --- |
| 프로세스 시작과 종료 | [main.go](main.go) | [CPU 설정](../bootstrap/container.py), 저장소와 규칙 주입, 내부 Unix 소켓과 Uvicorn 실행 및 종료 |
| 외부 HTTP와 WebSocket | [FastAPI](../accounts.py) | [객실 요청 분기](../bootstrap/game_gateway.py), [실시간 상태 중계](../bootstrap/game_stream.py), [텍스트 전송](../bootstrap/game_protocol.py) |
| HTTP 경로와 입력 | [transport](internal/transport/http.go) | [인증](internal/transport/auth.go), [요청 검증](internal/transport/request.go), [WebSocket](internal/transport/socket.go) |
| 객실 입장과 진행 | [rooms.Manager](internal/rooms/service.go) | [빠른 입장](internal/rooms/lobby.go), [객실별 대기열](internal/rooms/actor.go), [기한](internal/rooms/schedule.go), [연결과 채팅](internal/rooms/subscription.go) |
| 방장 권한과 상태 변경 | [room](internal/rooms/room.go) | 입장, 준비, 시작, 퇴장과 재대결 조건 |
| 게임별 규칙 | [games.Rules와 games.Session](internal/games/contracts.go) | [끝말잇기 판정](internal/games/wordchain/lexicon.go), [한 판의 진행](internal/games/wordchain/match.go), [복원 검사](internal/games/wordchain/restore.go), [공개 화면](internal/games/wordchain/view.go) |
| DB 쿼리와 복구 | [객실 저장소](internal/rooms/repository.go) | [목록 조회](internal/rooms/queries.go), 조건부 변경과 결과 저장, [응답 유실 확인](internal/rooms/recovery.go) |
| DB 연결과 전송 | [storage.Store](internal/storage/store.go) | [SQLite 트랜잭션](internal/storage/sqlite.go), [D1 일괄 전송](internal/storage/d1.go) |

## 단어 제출을 따라가기

1. FastAPI가 Unix 소켓으로 요청을 전달한다. Go HTTP 처리기가 쿠키를 검증하고 입력을 `wordchain.Submission`으로 변환한다.
2. `Manager.Execute`가 접수 시각과 대기열 순서를 정한다. 객실마다 하나의 goroutine이 해당 시각까지 도래한 작업을 먼저 처리한다.
3. 객실은 판 ID와 참가 자격, 처리한 요청인지 확인한다. `Session.Submit`은 판 복사본의 점수와 차례를 바꾼다.
4. 저장소는 [복원과 같은 검사](../docs/adr/0056-go-submission-cost.md)를 통과한 판을 한 번 직렬화한다. 버전과 참가자 조건을 확인하고 판이 끝났으면 순위도 함께 저장한다. 쓰기 응답을 잃었을 때는 같은 쓰기를 다시 보내지 않는다.
5. 저장을 확인하면 복사본이 현재 판이 된다. Go는 소켓마다 최신 공개 화면을 예약하고 FastAPI가 중계한다. HTTP 응답은 소켓 전송을 기다리지 않는다.

게임을 추가할 때는 `games.Rules`와 `games.Session`을 구현한다. 현재는 진입점에서 한 게임만 주입한다. 여러 게임을 동시에 제공할 때는 생성과 복원 양쪽에서 저장된 종류에 맞는 구현을 고르도록 확장한다. 게임 전용 입력은 HTTP 처리기에서 변환하고 점수와 순위, 차례는 게임 패키지에서만 다룬다.

## 검증

저장소 루트에서 실행한다. Go 테스트는 실제 마이그레이션을 적용한 임시 SQLite와 로컬 소켓을 사용한다. Python 호환성 테스트는 임의의 로컬 포트와 전용 Unix 소켓을 사용한다.

```sh
mise exec -- env -u GOROOT go -C apps/api/game test -race ./...
mise exec -- env -u GOROOT go -C apps/api/game vet ./...
cd apps/api
TEST_GAME=1 TEST_WORKER=1 mise exec -- uv run --locked python -m pytest -q
```

HTTP 응답이나 WebSocket 메시지 형식을 바꾸면 Python의 OpenAPI와 AsyncAPI 정의도 갱신한다. [호환성 테스트](../tests/test_go_migration.py)는 두 서버 간 판과 쿠키를 확인한다. 각 응답의 모든 필드가 명세와 같은지는 별도로 검증해야 한다.
