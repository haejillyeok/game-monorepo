# FastAPI 아키텍처 결정 기록

게임 규칙은 [끝말잇기 결정 기록](../../../../docs/adr/README.md), 브라우저 동작은 [웹 결정 기록](../../../web/docs/adr/README.md)에서 관리한다. 아래 표는 채택한 결정을 주제별로 묶었다.

## 요청 처리와 게스트 인증

| 번호 | 결정 | 후속 기록 |
| --- | --- | --- |
| 0002 | [HTTP 경로와 버전 관리](0002-http-routing.md) | [0014 WebSocket](0014-room-presence.md), [0026 AsyncAPI](0026-asyncapi.md) |
| 0004 | [API 환경 설정과 기본값 관리](0004-runtime-settings.md) | [0009 서명 키](0009-guest-session.md) |
| 0008 | [API 응답 구조와 오류 처리](0008-api-responses.md) | [0012 복원 오류](0012-application-services.md) |
| 0009 | [게스트 JWT와 본인 확인](0009-guest-session.md) | [0011 사용자 ID](0011-user-identity.md), [0015 공통 인증](0015-guest-auth.md) |
| 0011 | [사용자 ID와 게스트 생성](0011-user-identity.md) | [0012 서비스 책임](0012-application-services.md) |
| 0012 | [의존성 조립과 계층별 책임](0012-application-services.md) | [0013 트랜잭션](0013-transaction-ownership.md) |
| 0015 | [HTTP와 WebSocket의 공통 게스트 인증](0015-guest-auth.md) | [0017 커넥션 반납 시점](0017-top-down-locking.md) |

## 데이터베이스와 저장

| 번호 | 결정 | 후속 기록 |
| --- | --- | --- |
| 0003 | [DB 연결과 세션 관리](0003-database-sessions.md) | [0013 트랜잭션](0013-transaction-ownership.md), [0024 D1 배치](0024-room-batch.md) |
| 0005 | [스키마 변경과 적용 이력 관리](0005-schema-migrations.md) | [0022 ERD](0022-database-erd.md) |
| 0007 | [테이블의 시간 기록과 소프트 삭제](0007-table-timestamps.md) | [0023 참가자 물리 삭제](0023-room-members.md) |
| 0010 | [객실 저장과 버전 충돌](0010-room-storage.md) | [0014 객실 변경](0014-room-presence.md), [0023 참가자 분리](0023-room-members.md) |
| 0013 | [트랜잭션 소유권](0013-transaction-ownership.md) | [0017 잠금 순서](0017-top-down-locking.md) |
| 0022 | [데이터베이스 ERD 관리](0022-database-erd.md) | |
| 0023 | [객실 참가자 저장](0023-room-members.md) | [0024 일괄 저장](0024-room-batch.md) |
| 0024 | [객실과 참가자의 일괄 저장](0024-room-batch.md) | |

## 로비와 객실 운영

| 번호 | 결정 | 후속 기록 |
| --- | --- | --- |
| 0014 | [객실 연결과 접속 기한 관리](0014-room-presence.md) | [0015 인증](0015-guest-auth.md), [0017 잠금](0017-top-down-locking.md), [0020 동기화](0020-room-snapshots.md), [0025 로비](0025-lobby-list.md) |
| 0017 | [모든 잠금은 탑다운으로 획득한다](0017-top-down-locking.md) | [0018 복구](0018-room-availability.md), [0019 저장 결과 확인](0019-room-recovery.md) |
| 0018 | [객실 복구와 격리, 운영자 폐쇄](0018-room-availability.md) | [0025 후보 제외](0025-lobby-list.md) |
| 0019 | [D1 응답 유실 후 객실 저장 결과 확인](0019-room-recovery.md) | [0020 변경 알림](0020-room-snapshots.md), [0024 일괄 저장](0024-room-batch.md) |
| 0020 | [객실 상태 실시간 동기화](0020-room-snapshots.md) | [0026 AsyncAPI](0026-asyncapi.md) |
| 0025 | [로비 목록과 빠른 입장](0025-lobby-list.md) | |
| 0026 | [객실 WebSocket의 AsyncAPI 명세](0026-asyncapi.md) | |

## 통합 이력

- 0001 의존성 조립과 0006 도메인 상태 관리는 [0012](0012-application-services.md)에 통합했다.
- 0016의 변경 전 만료 처리는 [0014](0014-room-presence.md), 인증 세션은 [0015](0015-guest-auth.md), 복구는 [0018](0018-room-availability.md), 목록과 빠른 입장은 [0025](0025-lobby-list.md)에 통합했다.
- 0019의 재시작과 격리 객실 운영은 [0018](0018-room-availability.md)에 모았다.
- 0021의 저장 결과 확인은 [0019](0019-room-recovery.md), 스냅샷 공유는 [0020](0020-room-snapshots.md)에 통합했다.

새 결정은 다음 번호로 기록한다. 기존 결정을 바꾸면 이전 기록의 후속 기록 칸에 새 문서를 연결한다.
