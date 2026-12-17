# 0020 객실 상태 실시간 동기화

## 클라이언트 연결

[객실 연결](0014-room-presence.md)에서 첫 `pong`을 받으면 서버가 현재 객실 상태를 JSON 텍스트로 보낸다. 이후 공개 상태가 바뀌면 같은 형식으로 전송한다.

```json
{
  "type": "room.snapshot",
  "data": {
    "id": "example",
    "name": "별관",
    "status": "waiting",
    "is_private": false,
    "game": null,
    "members": [
      {"public_id": "졸린 토끼#A1B2C3", "display_name": "졸린 토끼", "tag": "A1B2C3", "is_host": true, "ready": false}
    ]
  }
}
```

`data`는 객실 상세 조회와 같다. 클라이언트는 수신한 값으로 객실 상태 전체를 교체한다. 빠르게 이어진 변경은 한 번에 반영될 수 있다. 재연결하면 최신 상태부터 받는다. 퇴장이 확정되면 해당 사용자의 모든 탭에서 연결을 종료한다.

## 변경 전달과 스냅샷 공유

[조정자](../../domains/rooms/application/coordinator.py)는 저장에 성공하거나 [응답 유실 후 변경을 확인](0019-room-recovery.md)하면 해당 객실의 연결에 알린다. 기한 만료에 따른 퇴장도 같은 경로를 따른다.

[객실 잠금](0017-top-down-locking.md)을 먼저 얻은 [조회 작업](../../domains/rooms/application/query.py)이 객실과 전체 참가자의 공개 프로필을 읽는다. 연결 간에 DB 조회 결과를 공유하고 [참가자별 공개 정보](0039-player-game-view.md)를 따로 캐시한다. 내부 사용자 ID는 참가 자격 확인과 게임 공개 범위 판정에만 쓴다. [RoomPresence](../../domains/rooms/application/presence.py)는 변경 알림, 새 연결 등록, 마지막 연결 해제 시 해당 객실의 스냅샷을 버린다.

[연결별 전송 작업](../../domains/rooms/presentation/socket.py)은 잠금과 DB 커넥션을 반환한 뒤 연결이 여전히 유효한지 확인하고 이전과 다른 상태만 전송한다. 조회 중 들어온 변경은 다음 조회에 반영한다. 첫 `pong`을 기다리는 중에도 퇴장이나 격리로 연결이 무효화되면 전송 없이 닫는다. 조회 오류로 동기화를 계속할 수 없으면 1011로 연결을 닫는다.
