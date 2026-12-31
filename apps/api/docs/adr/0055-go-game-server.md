# 0055 객실과 게임은 Go가 맡고 FastAPI와 한 컨테이너에 배포한다

> [0061 Rust API](0061-rust-api.md) 전환 전의 기록이다. 구현 링크는 당시 버전을 가리킨다.

[라우팅](0002-http-routing.md), [서비스 조립](0012-application-services.md), [객실별 실행](0028-room-tasks.md), [게임 계약](0035-game-contracts.md)과 [D1 저장](0050-async-game-writes.md)의 후속 결정이다. 게임 규칙과 DB 스키마는 유지한다.

## 프로세스와 배포

> 아래는 최초 배포 결정이다. 이후 [0057 FastAPI 진입점](0057-fastapi-gateway.md)에 따라 FastAPI가 모든 외부 요청을 받고 내부 Go에 객실 처리를 맡긴다.

[Dockerfile](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/Dockerfile)은 Go 실행 파일과 Python 가상환경, 읽기 전용 명사 색인을 한 이미지에 넣는다. 기존 GitHub Actions의 빌드 경로와 Worker의 컨테이너 이름, 8000번 포트를 유지한다.

1. [Go 진입점](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/game/main.go)이 컨테이너의 첫 프로세스로 시작한다. 내부 Uvicorn을 루프백 8001번에 띄우고 상태 확인에 성공하면 외부 요청을 받는다. 두 프로세스는 같은 JWT 키와 DB를 쓴다. SQLite에서 키를 생략하면 Go가 한 번만 생성한다.
2. [라우터](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/game/internal/transport/http.go)는 기존 객실 HTTP와 WebSocket 경로를 처리하고 나머지 요청을 [FastAPI](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/accounts.py)에 전달한다. FastAPI는 사용자 생성과 조회, 상태 확인과 명세 제공을 맡는다. 기존 Python 객실 구현은 명세 생성과 호환성 검증에 남긴다. 통합 서버에서는 Python 객실 라우터를 등록하거나 복구 작업을 시작하지 않는다.
3. Uvicorn이 비정상 종료되면 Go도 종료한다. 종료 신호를 받으면 새 요청을 차단하고 진행 중인 요청과 객실 작업을 정리한 뒤 Uvicorn을 종료한다. 재시작 시 [저장된 객실을 복구](0018-room-availability.md)한다.

기존과 같이 한 시점에 서버 한 개가 객실을 관리한다. 연결과 대기열은 프로세스 메모리에 있으므로 여러 복제본을 동시에 운영하려면 객실별 요청과 연결을 같은 인스턴스로 보내고 실행 권한을 조정해야 한다. 같은 DB에 기존 Python 서버를 별도로 띄우지 않는다.

## 객실 처리

[객실 관리자](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/game/internal/rooms/actor.go)는 객실마다 goroutine 하나를 실행한다. 전역 잠금 안에서 접수 시각과 대기열 순서를 함께 정한다. 잠금을 풀고 나서 각 객실이 자기 대기열을 처리한다. 단어 제출과 마감은 [접수 순서](0046-game-event-order.md)를 따른다. 대기열에 들어온 입력의 접수 시각보다 늦은 마감은 그 입력을 먼저 처리한 뒤 적용한다.

- [실행 일정](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/game/internal/rooms/schedule.go)은 접속 만료, 턴 마감, 저장 재확인 중 가장 이른 기한을 사용한다. [미확인 퇴장](0031-room-work-retries.md)은 참가자별로 관리한다.
- [소켓 승인](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/game/internal/rooms/subscription.go) 전후에 같은 입장 기록인지 다시 확인한다. 핸드셰이크와 전송은 객실 대기열 밖에서 실행한다. 각 소켓은 최신 상태 한 개와 최근 채팅 64개를 보관한다.
- [게임 계약](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/game/internal/games/contracts.go)은 시작과 복원, 입력, 이탈, 마감, 결과와 공개 화면을 분리한다. 현재 지원하는 [끝말잇기](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/game/internal/games/wordchain/match.go)는 모든 참가자에게 공개된 상태만 공유한다. 개인별 정보가 필요한 게임은 전송 경로를 먼저 분리해야 한다.

## 지연과 자원 한도

이 절의 묶음 대기 시간과 캐시 크기, 아래 저장 전 복원 방식은 [0056 판 저장과 복원 검사](0056-go-submission-cost.md)에서 변경했다.

[D1 전송](0052-d1-batch-transport.md)에서 단어 제출을 최대 10건까지 묶되 첫 요청부터 기다리는 시간을 10ms에서 3ms로 줄인다. 요청이 적을 때의 대기 시간을 줄이는 대신 D1 호출 수가 늘 수 있다. 검증된 기본 게스트 토큰은 최대 128개까지 캐시하고 매번 발급 시각과 만료 시각을 확인한다.

컨테이너는 lite 사양에 맞춰 `GOMAXPROCS=1`, `GOGC=200`, `GOMEMLIMIT=64MiB`로 시작한다. Go 런타임의 메모리 목표와 컨테이너 전체 한도는 별개다. 배포 사양을 바꾸면 환경 변수로 조정하고 두 프로세스의 합산 사용량을 다시 측정한다.

## 저장과 검증

[저장소](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/game/internal/rooms/repository.go)는 변경한 복사본을 직렬화하고 다시 복원해 검증한다. 객실 버전과 쓰기 식별자로 [참가자 변경](0024-room-batch.md)과 [종료 결과](0054-match-history.md)를 한 번에 저장한다. 단어 제출은 [조건부 갱신](0049-word-submission.md)에서 참가자 순서, 활성 계정과 직전 판을 확인한다. 저장 성공을 확인한 뒤에만 메모리 상태를 교체하고 소켓에 알린다.

D1은 기존 REST 조회와 내부 Worker 배치 주소를 사용한다. [응답 유실](0019-room-recovery.md) 시 같은 쓰기를 반복하지 않는다. [복구 코드](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/game/internal/rooms/recovery.go)가 버전과 쓰기 식별자, 저장 내용을 대조한다. 손상된 판은 해당 객실만 격리한다.

[호환성 테스트](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/tests/test_go_migration.py)는 Python에서 시작한 판을 Go가 이어서 처리하고 Python에서 다시 읽는다. [부하 테스트](../../../../docs/load-test.md)는 두 프로세스를 합한 컨테이너 CPU 시간과 메모리를 비교한다.
