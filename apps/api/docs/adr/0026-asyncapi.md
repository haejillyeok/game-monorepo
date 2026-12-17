# 0026 객실 WebSocket의 AsyncAPI 명세

[HTTP 경로](0002-http-routing.md)와 [객실 상태 동기화](0020-room-snapshots.md)의 후속 결정이다. 웹이 [객실 연결](0014-room-presence.md)에 필요한 경로와 메시지 형식을 가져올 수 있도록 [서버](../../main.py)가 `/api/asyncapi.json`에서 [AsyncAPI 3.1](https://www.asyncapi.com/docs/reference/specification/v3.1.0) 문서를 제공한다.

채널 주소는 등록된 WebSocket 경로에서 구한다. 송수신 방향은 서버 기준이다. 서버가 텍스트 `ping`과 JSON 상태 메시지를 보내고 브라우저가 텍스트 `pong`으로 응답한다. 첫 응답 후에는 같은 채널에서 [채팅 요청과 전송 결과, 객실 채팅](0043-room-chat.md)도 주고받는다.

[명세와 전송 코드](../../domains/rooms/presentation/asyncapi.py)는 같은 상수와 `RoomSnapshot` 모델을 사용한다. 상태 본문은 HTTP 상세 조회와 같은 `RoomDetail`이다. [통합 테스트](../../tests/test_presence.py)에서 명세에 따라 연결하고 실제 메시지와 HTTP 응답을 비교한다.
