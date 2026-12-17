# 0039 HTTP와 WebSocket에 참가자별 게임 상태를 전달한다

[실시간 객실 상태](0020-room-snapshots.md)와 [게임 계약](0035-game-contracts.md)의 후속 결정이다. 객실 전체에 같은 응답을 재사용하면 게임별 비공개 정보가 다른 참가자에게 노출될 수 있다.

[RoomDetail](../../domains/rooms/application/query.py)의 game은 대기 중에는 null이다. 진행 중과 종료 후에는 game_type, match_id, state를 담는다. state는 인증된 참가자의 `view(user_id)` 결과다. 게임 구현은 해당 참가자에게 허용한 필드만 선택한다. DB 저장용 `dump()`와 [처리 이력](0038-game-state-and-events.md)은 응답으로 전달하지 않는다.

## 요청자별 조회와 캐시

HTTP는 참가 자격을 확인한 뒤 요청자 정보만 만든다. [소켓 조회](../../domains/rooms/application/query.py)는 연결 토큰을 먼저 검사한다. 같은 객실의 연결은 [공통 조회 결과](0020-room-snapshots.md)를 공유하되, 요청이 들어온 참가자만 공개 정보를 계산한다. 한 사람의 오류가 다른 사람의 조회까지 막을 수 있기 때문이다.

[스냅샷 캐시](../../domains/rooms/application/presence.py)는 공통 객실 정보, 참가자 목록, 불변 판 상태를 함께 보관한다. 현재 참가자의 공개 정보는 생성에 성공한 경우만 참가자별로 저장하고 복사본을 반환한다. 같은 사용자의 여러 탭은 이 결과를 공유한다. 연결 등록, 객실의 마지막 연결 해제, 객실 변경과 격리 시 캐시를 비운다.

공개 정보 생성에 실패하면 해당 연결만 1011로 닫는다. 다른 참가자의 캐시와 공통 조회 결과는 유지한다. 실패한 사용자는 다음 연결에서 다시 시도할 수 있다.

## 전송 시점의 잔여 시간

HTTP와 WebSocket 모두 공개 마감이 있는 판은 응답을 만들 때 서버가 남은 시간을 밀리초로 계산해 공개 상태의 `remaining_ms`에 넣는다. 캐시에서 꺼낸 뒤 계산하므로 재접속한 탭이 이전 탭의 남은 시간을 받지 않는다. [웹의 턴 시간 표시](../../../web/docs/adr/0010-turn-clock.md)도 이 값을 사용한다.

OpenAPI와 AsyncAPI는 같은 필드를 사용한다. [웹 검증](../../../web/docs/adr/0008-player-game-view.md), [참가자별 캐시 테스트](../../tests/test_game_contracts.py), [여러 탭과 소켓 오류 격리 테스트](../../tests/test_presence.py)에서 확인한다.
