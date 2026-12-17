# 0039 HTTP와 WebSocket에 참가자별 게임 상태를 전달한다

[실시간 객실 상태](0020-room-snapshots.md)와 [게임 계약](0035-game-contracts.md)의 후속 결정이다. 객실 전체에 같은 응답을 재사용하면 게임별 비공개 정보가 다른 참가자에게 노출될 수 있다.

[RoomDetail](../../domains/rooms/application/query.py)의 game은 대기 중에는 null이다. 진행 중과 종료 후에는 game_type, match_id, state를 담는다. state는 인증된 참가자의 `view(user_id)` 결과다. 게임 구현은 해당 참가자에게 허용한 필드만 선택한다. DB 저장용 `dump()`와 [처리 이력](0038-game-state-and-events.md)은 응답으로 전달하지 않는다.

HTTP는 참가 자격을 확인한 뒤 요청자 정보만 만든다. WebSocket은 같은 객실 변경에 대한 DB 조회를 공유하고 참가자별로 응답을 만든다. [스냅샷 캐시](../../domains/rooms/application/presence.py)는 객실 ID와 참가자 ID로 응답을 구분한다. 같은 사람의 여러 탭은 같은 정보를 받고 반환한 응답의 변경은 다음 조회에 영향을 주지 않는다. 연결 등록과 마지막 연결 해제, 객실 변경과 격리 시 캐시를 비운다.

OpenAPI와 AsyncAPI는 같은 필드를 사용한다. [웹 검증](../../../../apps/web/docs/adr/0008-player-game-view.md)과 [두 사용자 및 여러 탭 테스트](../../tests/test_presence.py)에서 확인한다.

[후속 결정 0042](0042-lazy-player-views.md)에 따라 요청자 정보만 생성하고 생성 실패는 해당 연결에 한정한다.
