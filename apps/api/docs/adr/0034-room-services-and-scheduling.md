# 0034 객실 복구와 매칭을 분리하고 작업별 실행 정책을 적용한다

[객실 조정자](../../domains/rooms/application/coordinator.py)가 복구 기록을 직접 수정하면 사용자별 입장 확인과 태스크 알림을 빠뜨릴 수 있다. 작업 이름에 따라 실행 시각을 계산하면 새 기한이 생길 때마다 공통 스케줄러도 수정해야 한다. [기존 계층별 책임](0012-application-services.md)을 유지하면서 다음처럼 나눈다.

## 객실 상태와 처리

| 담당 | 책임 |
| --- | --- |
| [RoomCoordinator](../../domains/rooms/application/coordinator.py) | 객실 잠금 안에서 요청의 실행 조건과 작업의 유효성을 재검증하고 객실 변경을 조율한다. |
| [RoomRecovery](../../domains/rooms/application/recovery.py) | 미확인 저장, 사용자별 진행 상태와 첫 연결 전의 입장 결과를 관리한다. 등록과 해제에 필요한 알림도 보낸다. |
| [RoomRecoveryService](../../domains/rooms/application/recovery_service.py) | 시작 시 활성 객실을 복구한다. 요청 중에는 저장 결과를 다시 조회하고 [조회 시작 시각](0032-shared-expiry-policy.md)과 저장 버전을 기준으로 처리한다. |
| [RoomMatchmakingService](../../domains/rooms/application/matchmaking.py) | 기존 결과의 재사용 여부, 후보 조회 순서와 페이지 이동, 충돌 재시도와 후보 제외를 담당한다. |

복구 기록은 조회 메서드로 읽고 전용 메서드로 변경한다. 여러 참가자의 기록은 변경할 수 없는 시점별 목록으로 반환한다. 격리 목록과 실행 중인 태스크 목록도 내부 저장소를 노출하지 않는다.

[RoomPresence](../../domains/rooms/application/presence.py)는 연결과 접속 기한을 관리한다. RoomLockRegistry는 객실별 잠금을, RoomSnapshotCache는 [공개 상태와 참가 자격](0039-player-game-view.md)을 관리한다.

## 잠금과 트랜잭션

서버 복구는 페이지 조회 트랜잭션을 끝낸 뒤 한 번에 한 객실만 잠근다. 요청 도중 호출하는 복구 서비스의 `*_locked` 메서드는 호출자가 획득한 객실 잠금을 사용한다.

빠른 입장 시 매칭 서비스는 [사용자별 요청 상태](0033-quick-join-recovery.md)를 확인하고 후보 조회 트랜잭션을 끝낸 뒤 조정자에게 후보 한 곳의 입장을 요청한다. 조정자는 객실 잠금 안에서 참가자와 만료 상태를 다시 확인한다. 매칭 서비스는 조정자가 반환한 결과나 도메인 오류에 따라 다음 후보를 결정한다. [잠금 순서](0017-top-down-locking.md)와 기존 HTTP 응답은 유지한다.

## 작업의 실행 시각

[RoomPresence](../../domains/rooms/application/presence.py)가 작업을 만들 때 기한과 실행 정책을 지정한다. [RoomSchedule](../../domains/rooms/application/scheduling.py)은 작업의 식별과 실행 시각 계산에 필요한 정보만 사용한다. [RoomTask](../../bootstrap/room_tasks.py)가 선택한 작업을 실행하고, 실제 처리 방법은 RoomCoordinator가 결정한다.

- 접속 만료는 지정된 기한에 처음 실행한다. 저장 확인은 1초 뒤와 확인 기한 중 빠른 시각에 처음 실행한다.
- 같은 작업에 대한 변경 알림이 반복돼도 최초 예약을 유지한다. 최신 목록에서 사라진 작업의 예약은 제거한다.
- 실행 후에도 남은 작업은 지정된 간격으로 재시도한다. 미래의 기한을 넘기지 않고, 이미 기한이 지난 작업은 간격을 두고 다시 시도한다.
- 재시도 간격은 유한한 양수다. 첫 실행 대기 시간은 생략하거나 0 이상의 유한한 값으로 지정한다.

[스케줄러 테스트](../../tests/test_room_schedule.py)는 작업 종류나 참가자 정보가 없는 객체로 순서와 기한을 검증한다. [서비스 테스트](../../tests/test_room_services.py)는 복구 기록과 알림, 결과 확인과 매칭 순서를 검증한다.

[후속 결정 0035](0035-game-contracts.md)에서 게임별 정책과 등록 계약을 도입했다.
