# 0041 판의 처리 이력과 상태를 복구와 저장 양쪽에서 검증한다

[이벤트 중복 방지](0038-game-state-and-events.md)에서 이탈 키가 잘못 저장되면 실제 퇴장을 중복으로 판단한다. 참가자만 사라지고 게임은 종료되지 않는 상태를 막기 위해 판의 이력과 참가자 목록을 함께 확인한다.

## 복구

[GameSession](../../domains/games/domain.py)은 저장 형식과 키의 자료형, 중복, 이벤트 종류를 검사한다. 버전 1에서 허용하는 종류는 action과 departure다. 이탈 요청 ID는 leave이며 [이탈 후 같은 판에 복귀할 수 없으므로](../../../../docs/adr/0007-player-departure.md) 이탈 키의 사용자가 현재 참가자라면 복원을 거부한다. 이탈 이전의 정상 행동 기록은 유지한다.

게임 구현은 저장 필드의 의미와 자료형을 검증한다. 공통 검사는 중첩 상태의 불변성, 종료 여부와 다음 실행 시각을 확인한다. 전용 GameStateValidationError가 복원 중 발생하면 GameRestoreError로 변환한다. [매퍼](../../domains/rooms/application/mapper.py)가 이를 RoomRestoreError로 전달해 손상된 객실만 격리한다. 구현 내부에서 발생한 일반 TypeError는 숨기지 않는다.

## 저장

[객실 서비스](../../domains/rooms/application/service.py)는 변경된 진행 또는 종료 객실을 저장하기 전에 새 레코드를 같은 게임 구현으로 복원해 본다. 검증에 실패하면 쓰기를 거부하고 변경 알림을 보내지 않는다. 정상적인 이전 레코드는 그대로 두며 해당 객실을 격리하지 않는다. 마지막 참가자가 나간 폐쇄 객실은 활성 객실로 복원하지 않는다.

[손상된 이력, 자료형 오류와 저장 거부 테스트](../../tests/test_game_contracts.py)
