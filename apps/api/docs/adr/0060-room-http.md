# 0060 단어 제출의 HTTP 처리 비용을 줄인다

> [0061 Rust API](0061-rust-api.md) 전환 전의 기록이다. 구현 링크는 당시 버전을 가리킨다.

[0057 외부 진입점](0057-fastapi-gateway.md)과 [0059 내부 전송](0059-game-cpu.md)의 후속 결정이다. 외부 HTTP 요청과 WebSocket은 FastAPI가 받고, 인증과 객실 처리는 Go에서 한다.

## 요청

[FastAPI를 시작할 때](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/accounts.py) OpenTelemetry SDK와 `OTEL_`, `FASTAPI_OTEL_` 환경 변수가 모두 없으면 요청별 추적, 지표, 로그 공급자 조회를 생략한다. SDK가 설치됐거나 환경 변수가 있으면 FastAPI 기본 설정을 따른다. 별도 공급자를 코드로만 주입할 때는 이 조건도 변경해야 한다.

[객실 요청](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/bootstrap/game_gateway.py)에서 메서드와 인코딩한 경로를 최대 256개 보관한다. 메서드가 12자, 경로가 128자를 넘으면 저장하지 않는다. 쿼리와 쿠키, 본문은 매번 요청에서 읽는다. 본문 크기 제한, 전송 헤더 재구성, 재시도 정책은 유지한다.

## 응답

[Go의 내부 204 응답](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/game/internal/transport/http.go)에서만 Date 생성을 생략한다. 외부 Date는 Uvicorn이 붙인다. 내부 응답을 한 번에 읽어 `HTTP/1.1 204 No Content\r\n\r\n`과 완전히 일치하면 빈 응답을 반환한다. 헤더가 있거나 분할된 경우, 오류와 본문이 있는 경우는 기존 HTTP 파서가 처리한다.

파서가 다음 응답을 준비하기 전에 완료 콜백에서 연결 재사용 여부를 읽는다. 오류와 취소 시에도 파서 참조를 해제한다.

[경계 조건 테스트](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/tests/test_game_gateway.py) | [변경 전후 부하 측정](../../../../docs/load-test-details.md#http-처리-비교)
