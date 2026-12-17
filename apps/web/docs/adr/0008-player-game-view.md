# 0008 객실 상태에서 참가자별 게임 정보를 검증한다

[명세 검증](0007-contract-validation.md)과 [서버의 참가자별 공개 정보](../../../api/docs/adr/0039-player-game-view.md)를 따른다. HTTP와 WebSocket은 같은 [응답 검사](../../src/entities/room/api/parse.ts)를 사용한다.

대기 중에는 game이 null이어야 한다. 진행 중이거나 종료된 경우에는 게임 종류, 판 ID와 공개 상태 객체가 필요하다. 누락되거나 형식이 잘못된 소켓 메시지는 화면에 반영하지 않고 연결을 닫는다. 게임별 상태의 세부 필드는 각 게임 화면을 구현할 때 검증한다.
