# 0035 게임 정책과 판 상태를 게임별 구현에 맡긴다

[0030 객실 실행과 게임별 규칙 분리](0030-game-specific-rules.md)를 객실 생성, 입장, 시작, 이탈과 복구 경로에 적용한다. 지금 등록한 게임은 객실에서 진행하는 끝말잇기 멀티플레이다. HTTP와 WebSocket의 추가 공개 필드는 [0039](0039-player-game-view.md)를 따른다.

## 공통 계약

[객실](../../domains/rooms/domain/room.py)은 입장 순서, 방장 권한, 비밀번호, 준비 표시와 마지막 참가자가 떠날 때의 폐쇄를 관리한다. [공통 게임 계약](../../domains/games/domain.py)은 다음과 같이 나눈다.

| 객체 | 책임 |
| --- | --- |
| GamePolicy | 시작에 필요한 최소 인원, 정원과 준비 조건을 정한다. |
| GameRules | 게임 종류와 정책을 제공하고 새 판의 상태를 생성하거나 저장된 상태를 복원한다. |
| GameSession | 판 식별자와 게임 상태를 보관한다. 이전 판의 이벤트나 종료 후 이벤트를 무시한다. |
| GameState | 이벤트를 적용한 새 상태, 종료 여부, 다음 기한, 저장 데이터와 참가자별 공개 정보를 정의한다. |

[끝말잇기 구현](../../domains/word_chain/rules.py)은 [사람 2~4명](../../../../docs/adr/0001-play-modes.md), [손님 전원 준비](../../../../docs/adr/0002-room-lifecycle.md), [한 명만 남으면 조기 종료](../../../../docs/adr/0007-player-departure.md)를 담당한다. 인원은 AI를 제외하고 센다.

## 등록과 실행

[bootstrap](../../bootstrap/games.py)에서 기본 구현과 추가 구현을 [GameRegistry](../../domains/games/registry.py)에 등록한다. 등록 이름이 비어 있거나 중복되면 구성을 거부한다. 게임 종류를 생략한 새 객실만 기본 구현을 사용한다. 객실 생성 시 게임 종류를 확정해야 대기 중에도 정원과 준비 조건을 적용할 수 있다. 로비 조회와 빠른 입장 후보 조회는 같은 게임 종류와 정원을 사용한다.

방장이 시작하면 정책을 확인한 뒤 새 판 ID를 발급한다. [조정자](../../domains/rooms/application/coordinator.py)가 객실 잠금 안에서 사용자 행동을 전달한다. PlayerAction에는 판 ID, 사용자 ID, 서버 접수 시각과 [요청 ID](0038-game-state-and-events.md)를 담는다. 참가자가 떠나면 남은 참가자 목록과 함께 PlayerLeft를 전달한다. 마지막 참가자가 떠나면 객실을 닫는다.

미등록 게임과 손상된 판은 다른 게임으로 대체하지 않는다. 복구 시 [기존 격리 절차](0018-room-availability.md)를 적용한다. [저장과 이전](0036-game-session-storage.md)은 객실과 같은 트랜잭션 경계를 사용한다.

## 구현 범위

사용자 행동은 서버 내부 호출까지 지원한다. [계약 테스트](../../tests/test_game_contracts.py)에서 다른 정책을 가진 테스트 게임으로 시작과 복구, 행동 처리, 공개 정보와 저장 상태 분리를 확인한다. 실제 끝말잇기의 단어 판정, 턴 마감, AI와 투표는 후속 구현이다. 현재 끝말잇기는 다음 기한을 반환하지 않는다. [RoomTask의 게임 기한 처리](0029-room-game-progression.md)와 게임별 공개 API도 이후 연결한다.
