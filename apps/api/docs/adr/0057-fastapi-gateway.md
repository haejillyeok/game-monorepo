# 0057 FastAPI가 외부 HTTP와 WebSocket을 받는다

> [0061 Rust API](0061-rust-api.md) 전환 전의 기록이다. 구현 링크는 당시 버전을 가리킨다.

[0055 통합 배포](0055-go-game-server.md)의 요청 방향과 종료 순서를 변경한다. 클라이언트가 사용하는 경로와 쿠키, 공개 메시지 형식은 유지한다.

## 요청과 응답

- Worker가 컨테이너 8000번의 [FastAPI](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/accounts.py)로 모든 요청을 전달한다. 계정과 상태 확인, API 문서는 FastAPI에서 처리한다.
- [GameGateway](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/bootstrap/game_gateway.py)가 `/api/v1/rooms`와 그 아래 경로를 전용 Unix 소켓으로 전달한다. Go는 객실 권한, 입장과 접속 기한, 게임 규칙과 저장, 복구를 담당한다. 객실별 순서는 Go의 대기열에 접수한 시각을 기준으로 정한다.
- HTTP는 연결을 최대 64개까지 동시에 사용한다. 내부 요청은 경로와 쿼리, 쿠키, 본문으로 다시 만들며 외부가 지정한 전송 헤더를 신뢰하지 않는다. 응답이 불확실한 쓰기는 자동으로 재시도하지 않는다.
- WebSocket은 [FastAPI](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/bootstrap/game_stream.py)가 연결별로 [Go 스트림](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/game/internal/transport/stream.go)을 연다. Go는 외부 Host와 Origin, 게스트 쿠키, 객실 참가 자격을 확인하고 내부 프로토콜을 `game-stream-v1`으로 전환한다. FastAPI가 외부 연결을 승인한 뒤에만 Go가 접속을 확정한다. 연결을 열지 못하면 기존 접속 기한이 유지된다.
- 내부에서는 4바이트 부호 있는 정수(빅 엔디언)로 UTF-8 본문 길이를 전달한다. 첫 메시지는 `accepted`이고 이후에는 기존 텍스트를 그대로 보낸다. 음수는 Go가 보낸 종료 코드다. 브라우저 입력은 16KiB, 상태 전송은 8MiB로 제한한다. 한쪽 연결이 끊어지면 나머지 연결도 닫는다. 외부 WebSocket 처리를 한 번만 수행해 [중계 비용](../../../../docs/load-test.md)을 줄인다.

## 실행과 종료

[Go 실행 파일](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/game/main.go)이 첫 프로세스로서 실행마다 임시 디렉터리에 소켓을 만들고 경로를 Uvicorn에 전달한다. Go는 TCP 포트를 열지 않는다. 두 프로세스가 같은 이미지와 CPU, 메모리 한도를 공유하므로 용량은 FastAPI를 통과하는 부하로 평가한다.

종료 신호를 받으면 외부 수신부터 중단한다. 진행 중인 요청이 내부 소켓을 사용할 수 있도록 Uvicorn의 종료를 기다린 뒤 내부 서버와 객실을 정리한다. 한 프로세스가 비정상 종료하면 컨테이너 전체를 종료한다. 재시작 때 Go만 활성 객실을 복구한다.
