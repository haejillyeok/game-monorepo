# 0020 객실 상태 실시간 동기화

[객실 연결 관리](0014-room-presence.md)와 [객실 변경](0016-room-coordination.md)의 후속 결정이다.

## 클라이언트 연결

기존 `/api/v1/rooms/{room_id}/ws` 연결을 사용한다. 서버가 보낸 텍스트 `ping`에는 매번 텍스트 `pong`으로 응답한다. 객실 변경 요청은 기존 HTTP API로 보낸다.

서버는 첫 `pong`을 받은 뒤 현재 객실 상태를 JSON 텍스트로 보낸다. 이후 공개 상태가 바뀌면 같은 형식으로 전송한다.

```json
{
  "type": "room.snapshot",
  "data": {
    "id": "example",
    "name": "별관",
    "status": "waiting",
    "is_private": false,
    "members": [
      {"public_id": "졸린 토끼#A1B2C3", "display_name": "졸린 토끼", "tag": "A1B2C3", "is_host": true, "ready": false}
    ]
  }
}
```

`data`는 객실 상세 조회와 같다. 클라이언트는 수신한 값으로 객실 상태 전체를 교체한다. 빠르게 이어진 변경은 한 번에 반영될 수 있다. 재연결하면 최신 상태부터 받는다. 퇴장이 확정되면 해당 사용자의 모든 탭에서 연결을 종료한다.

## 변경 전달

[객실 조정자](../../domains/rooms/application/coordinator.py)는 저장 성공이나 응답 유실 후 참가 여부 확인 시 해당 객실의 연결에 변경을 알린다. 접속 기한 만료로 발생한 퇴장도 같은 경로를 따른다. 객실 잠금 안에서는 소켓 전송을 기다리지 않는다.

[연결별 전송 작업](../../domains/rooms/presentation/socket.py)은 [객실별로 공유하는 상태](0021-room-sync-recovery.md)를 읽고 전송 전에 연결이 여전히 유효한지 확인한다. 이전과 같은 상태는 전송하지 않는다. 조회 중 들어온 변경은 다음 조회에 반영한다. 조회 오류로 동기화를 계속할 수 없으면 1011로 연결을 닫는다.

연결 정보와 알림은 기존 단일 API 프로세스에서 관리한다.
