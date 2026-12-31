# 0058 lite에서 CPU 배치와 실시간 전송 비용을 줄인다

> [0061 Rust API](0061-rust-api.md) 전환 전의 기록이다. 구현 링크는 당시 버전을 가리킨다.

[0057 FastAPI 진입점](0057-fastapi-gateway.md)과 [0053 소켓 전송](0053-word-and-socket-cpu.md)의 후속 결정이다. 외부 연결은 FastAPI가 관리하고 Go는 내부 Unix 소켓으로 객실과 게임을 처리한다.

## 컨테이너 시작

[컨테이너 시작 코드](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/bootstrap/container.py)는 `GAME_SINGLE_CPU=1`일 때 실행 가능한 논리 CPU 중 첫 번째를 선택한다. exec로 Go를 시작하기 전에 설정하므로 Go의 스레드와 자식 Uvicorn이 같은 CPU를 사용한다. 컨테이너의 CPU 시간 한도는 변경하지 않는다. 호스트에서 지정을 허용하지 않으면 경고를 남기고 원래 설정으로 시작한다.

1/16 vCPU의 짧은 실행 구간에서 두 프로세스가 함께 깨어나는 경우가 많다. [같은 이미지에서 CPU 배치만 바꿔 측정](../../../../docs/load-test.md)한 결과를 근거로 lite 이미지에 이 설정을 적용한다. 호스트가 다르거나 다른 사양에서 여러 CPU를 활용할 때는 `GAME_SINGLE_CPU=0`으로 비교한다.

## 실시간 상태 전송

[GameProtocol](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/bootstrap/game_protocol.py)은 Uvicorn의 WebSocket 프로토콜을 확장한다. 압축을 끈 연결에 한해 Go에서 온 UTF-8을 단일 텍스트 프레임으로 전송한다. Go의 출력은 JSON 인코더가 만든 공개 상태, 채팅과 응답 또는 고정된 ping이다. 브라우저에서 받은 임의 바이트를 이 경로에 전달하지 않는다.

- 승인과 입력, 크기 검사, 제어 프레임과 종료는 Uvicorn에서 처리한다. 전송 버퍼가 가득 차면 다시 쓸 수 있을 때까지 최대 5초 기다린 뒤 연결 상태를 확인한다.
- 확장을 제공하지 않는 ASGI 서버나 압축을 켠 연결에서는 [표준 텍스트 전송](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/bootstrap/game_stream.py)을 사용한다.
- Uvicorn을 갱신할 때는 프로토콜의 연결 상태와 쓰기 제어가 유지되는지 [실제 WebSocket 연결](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/tests/test_go_migration.py)과 [프레임 길이 경계](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/tests/test_game_protocol.py)를 검사한다.
