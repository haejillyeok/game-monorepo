# 0059 실시간 상태 전송과 D1 요청 생성 비용을 줄인다

> [0061 Rust API](0061-rust-api.md) 전환 전의 기록이다. 구현 링크는 당시 버전을 가리킨다.

[0058 실시간 전송](0058-lite-socket-delivery.md)과 [0056 판 저장](0056-go-submission-cost.md)의 후속 결정이다. [CPU 측정 기록](../../../../docs/load-test-details.md#프로세스별-cpu-측정)을 근거로 변경했다.

## FastAPI

[내부 스트림](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/bootstrap/game_stream.py)에서 한 번에 완성된 메시지 한 개를 받으면 대기 중인 읽기 태스크를 깨우지 않고 [Uvicorn 전송 함수](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/bootstrap/game_protocol.py)를 호출한다. 외부 연결을 승인하고 Go에 접속을 확정한 뒤에만 동작한다.

메시지가 잘리거나 여러 개가 붙어서 도착하면 표준 읽기 방식으로 순서대로 보낸다. 전송 중 새로 도착한 바이트까지 모두 처리하면 다시 직접 전송한다. 쓰기 지연과 종료 코드, 확장을 지원하지 않는 서버도 표준 경로를 따른다. 크기 제한과 전송 시간 제한을 유지한다.

[HTTP 중계](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/bootstrap/game_gateway.py)에서는 본문 조각이 하나일 때 추가 복사를 생략한다. 응답 파서를 지역 변수로 두어 콜백 객체와의 순환 참조를 없앴다. 전달할 헤더가 없는 204 응답만 재사용한다.

## Go

[D1 전송](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/game/internal/storage/d1.go) 시 먼저 같은 SQL을 공유할 수 있는지 확인한다. 공유할 수 있으면 매개변수 배열만 만들고, 나머지는 SQL과 매개변수를 함께 담는다. 묶음의 대기 시간, 입력 순서, 저장 성공 확인 절차는 유지한다.

## 검증

[전송 테스트](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/tests/test_game_protocol.py)에서 분할, 병합, 쓰기 지연, 종료 순서, 크기 초과를 확인한다. [저장 테스트](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/game/internal/storage/d1_test.go)에서는 같은 SQL과 서로 다른 SQL을 모두 검사한다. Go CPU 프로파일러는 `loadprofile` 빌드에서만 동작하며 로컬 시험용 Unix 소켓을 사용한다.
