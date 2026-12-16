# FastAPI 아키텍처 결정 기록

도메인 용어와 게임 규칙은 [끝말잇기 결정 기록](../../../../docs/adr/README.md)에서 관리한다.

| 번호 | 결정 | 상태와 후속 기록 |
| --- | --- | --- |
| 0001 | [FastAPI 의존성 조립](0001-dependency-management.md) | 채택, [0012](0012-application-services.md) 참고 |
| 0002 | [HTTP 경로와 버전 관리](0002-http-routing.md) | 채택 |
| 0003 | [DB 연결과 세션 관리](0003-database-sessions.md) | 채택, [0024](0024-room-batch.md), [0010](0010-room-storage.md), [0012](0012-application-services.md) 참고 |
| 0004 | [API 환경 설정과 기본값 관리](0004-runtime-settings.md) | 채택 |
| 0005 | [스키마 변경과 적용 이력 관리](0005-schema-migrations.md) | 채택, [0022](0022-database-erd.md) 참고 |
| 0006 | [도메인 객체를 통한 상태 관리](0006-domain-state.md) | 채택, [0012](0012-application-services.md) 참고 |
| 0007 | [테이블의 시간 기록과 소프트 삭제](0007-table-timestamps.md) | 채택, 참가자 테이블 예외는 [0023](0023-room-members.md) 참고 |
| 0008 | [API 응답 구조와 오류 처리](0008-api-responses.md) | 채택, [0012](0012-application-services.md) 참고 |
| 0009 | [게스트 JWT와 본인 확인](0009-guest-session.md) | 채택, [0011](0011-user-identity.md), [0015](0015-guest-auth.md) 참고 |
| 0010 | [객실 저장과 버전 충돌](0010-room-storage.md) | 채택, [0012](0012-application-services.md)와 [0013](0013-transaction-ownership.md)의 객실 변경 규칙 통합, 참가자 저장은 [0023](0023-room-members.md)으로 변경 |
| 0011 | [사용자 ID와 게스트 생성](0011-user-identity.md) | 채택, [0012](0012-application-services.md) 참고 |
| 0012 | [저장소와 애플리케이션 서비스의 책임](0012-application-services.md) | 채택, [0013](0013-transaction-ownership.md) 참고 |
| 0013 | [트랜잭션 소유권](0013-transaction-ownership.md) | 채택, [0017](0017-top-down-locking.md) 참고 |
| 0014 | [객실 연결 관리와 만료 처리](0014-room-presence.md) | 채택, 0002, 0009, 0010 후속, [0015](0015-guest-auth.md), [0016](0016-room-coordination.md) 참고, [0025](0025-lobby-list.md) 참고 |
| 0015 | [HTTP와 WebSocket의 공통 게스트 인증](0015-guest-auth.md) | 채택, [0016](0016-room-coordination.md) 참고 |
| 0016 | [객실 변경과 접속 기한 확인](0016-room-coordination.md) | 채택, [0017](0017-top-down-locking.md), [0018](0018-room-availability.md) 참고, [0025](0025-lobby-list.md) 참고 |
| 0017 | [모든 잠금은 탑다운으로 획득한다](0017-top-down-locking.md) | 채택, [0018](0018-room-availability.md) 참고 |
| 0018 | [객실 복구와 이용 가능 여부](0018-room-availability.md) | 채택, [0019](0019-room-recovery.md) 참고 |
| 0019 | [저장 결과 확인과 격리 객실 운영](0019-room-recovery.md) | 채택 |
| 0020 | [객실 상태 실시간 동기화](0020-room-snapshots.md) | 채택, 0014와 0016 후속 |
| 0021 | [객실 변경 결과 확인과 상태 공유](0021-room-sync-recovery.md) | 채택, 0019와 0020 후속 |
| 0022 | [데이터베이스 ERD 관리](0022-database-erd.md) | 채택, 0005 후속 |
| 0023 | [객실 참가자 저장](0023-room-members.md) | 채택, 0007과 0010 후속, [0024](0024-room-batch.md) 참고 |
| 0024 | [객실과 참가자의 일괄 저장](0024-room-batch.md) | 채택, 0003과 0023 후속 |
| 0025 | [로비의 진행 중 객실 표시](0025-lobby-list.md) | 채택 |

새 결정은 다음 번호의 문서로 추가한다. 기존 결정을 대체하면 이 표에서 이전 기록과 후속 기록을 연결한다.
