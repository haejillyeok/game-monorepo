# API 아키텍처 결정 기록

현재 배포 구조와 AI 서버의 역할은 [0061 Rust API](0061-rust-api.md)에서 확인한다. 게임 규칙은 [끝말잇기 결정 기록](../../../../docs/adr/README.md), 브라우저 동작은 [웹 결정 기록](../../../web/docs/adr/README.md)에서 관리한다. 아래 표는 채택한 결정을 주제별로 묶었다.

## 요청 처리와 게스트 인증

| 번호 | 결정 | 후속 기록 |
| --- | --- | --- |
| 0002 | [HTTP 경로와 버전 관리](0002-http-routing.md) | [0014 WebSocket](0014-room-presence.md), [0026 AsyncAPI](0026-asyncapi.md), [0050 비동기 저장](0050-async-game-writes.md), [0053 제출과 전송](0053-word-and-socket-cpu.md), [0055 Go 통합 배포](0055-go-game-server.md), [0057 FastAPI 진입점](0057-fastapi-gateway.md), [0061 Rust API](0061-rust-api.md) |
| 0004 | [API 환경 설정과 기본값 관리](0004-runtime-settings.md) | [0009 서명 키](0009-guest-session.md), [0061 Rust API](0061-rust-api.md) |
| 0008 | [API 응답 구조와 오류 처리](0008-api-responses.md) | [0012 복원 오류](0012-application-services.md) |
| 0009 | [게스트 JWT와 본인 확인](0009-guest-session.md) | [0011 사용자 ID](0011-user-identity.md), [0015 공통 인증](0015-guest-auth.md), [0053 제출과 전송](0053-word-and-socket-cpu.md) |
| 0011 | [사용자 ID와 게스트 생성](0011-user-identity.md) | [0012 서비스 책임](0012-application-services.md) |
| 0012 | [의존성 조립과 계층별 책임](0012-application-services.md) | [0013 트랜잭션](0013-transaction-ownership.md), [0034 서비스와 실행 정책](0034-room-services-and-scheduling.md), [0047 판 상태 재사용](0047-game-snapshot-reuse.md), [0048 종료 객실 정리](0048-finished-room-expiry.md), [0050 비동기 저장](0050-async-game-writes.md), [0055 Go 통합 배포](0055-go-game-server.md) |
| 0015 | [HTTP와 WebSocket의 공통 게스트 인증](0015-guest-auth.md) | [0017 커넥션 반납 시점](0017-top-down-locking.md), [0047 판 상태 재사용](0047-game-snapshot-reuse.md), [0049 단어 제출](0049-word-submission.md), [0053 제출과 전송](0053-word-and-socket-cpu.md), [0055 Go 통합 배포](0055-go-game-server.md), [0061 Rust API](0061-rust-api.md) |

## 데이터베이스와 저장

| 번호 | 결정 | 후속 기록 |
| --- | --- | --- |
| 0003 | [DB 연결과 세션 관리](0003-database-sessions.md) | [0013 트랜잭션](0013-transaction-ownership.md), [0024 D1 배치](0024-room-batch.md), [0047 연결 재사용](0047-game-snapshot-reuse.md), [0050 비동기 저장](0050-async-game-writes.md), [0052 D1 연결과 SQL 재사용](0052-d1-batch-transport.md) |
| 0005 | [스키마 변경과 적용 이력 관리](0005-schema-migrations.md) | [0022 ERD](0022-database-erd.md), [0036 판 저장](0036-game-session-storage.md), [0054 게임 결과](0054-match-history.md) |
| 0007 | [테이블의 시간 기록과 소프트 삭제](0007-table-timestamps.md) | [0023 참가자 물리 삭제](0023-room-members.md), [0054 게임 결과](0054-match-history.md) |
| 0010 | [객실 저장과 버전 충돌](0010-room-storage.md) | [0014 객실 변경](0014-room-presence.md), [0023 참가자 분리](0023-room-members.md), [0036 판 저장](0036-game-session-storage.md), [0047 판 상태 재사용](0047-game-snapshot-reuse.md) |
| 0013 | [트랜잭션 소유권](0013-transaction-ownership.md) | [0017 잠금 순서](0017-top-down-locking.md) |
| 0022 | [데이터베이스 ERD 관리](0022-database-erd.md) | [0036 판 저장](0036-game-session-storage.md), [0054 게임 결과](0054-match-history.md) |
| 0023 | [객실 참가자 저장](0023-room-members.md) | [0024 일괄 저장](0024-room-batch.md) |
| 0024 | [객실과 참가자의 일괄 저장](0024-room-batch.md) | [0036 판 저장](0036-game-session-storage.md), [0047 판 상태 재사용](0047-game-snapshot-reuse.md), [0049 단어 제출](0049-word-submission.md), [0050 비동기 저장](0050-async-game-writes.md), [0052 D1 연결과 SQL 재사용](0052-d1-batch-transport.md), [0054 게임 결과](0054-match-history.md) |
| 0036 | [객실과 게임 상태를 한 번에 저장한다](0036-game-session-storage.md) | [0038 이벤트 중복 방지](0038-game-state-and-events.md), [0041 판 상태 검증](0041-game-state-validation.md), [0054 게임 결과](0054-match-history.md) |

## 로비와 객실 운영

| 번호 | 결정 | 후속 기록 |
| --- | --- | --- |
| 0014 | [객실 연결과 접속 기한 관리](0014-room-presence.md) | [0015 인증](0015-guest-auth.md), [0017 잠금](0017-top-down-locking.md), [0020 동기화](0020-room-snapshots.md), [0025 로비](0025-lobby-list.md), [0027 백그라운드 작업](0027-background-jobs.md), [0028 객실별 태스크](0028-room-tasks.md), [0032 공통 만료 기준](0032-shared-expiry-policy.md), [0040 소켓 승인](0040-socket-approval.md), [0043 채팅](0043-room-chat.md), [0048 종료 객실 정리](0048-finished-room-expiry.md) |
| 0017 | [모든 잠금은 탑다운으로 획득한다](0017-top-down-locking.md) | [0018 복구](0018-room-availability.md), [0019 저장 결과 확인](0019-room-recovery.md), [0033 빠른 입장 복구](0033-quick-join-recovery.md), [0046 입력과 마감 순서](0046-game-event-order.md), [0050 비동기 저장](0050-async-game-writes.md), [0051 판 복원과 전송](0051-snapshot-delivery.md) |
| 0018 | [객실 복구와 격리, 운영자 폐쇄](0018-room-availability.md) | [0025 후보 제외](0025-lobby-list.md), [0027 백그라운드 작업](0027-background-jobs.md), [0028 객실별 태스크](0028-room-tasks.md), [0034 서비스와 실행 정책](0034-room-services-and-scheduling.md), [0041 판 상태 검증](0041-game-state-validation.md), [0044 턴 마감](0044-word-chain.md) |
| 0019 | [D1 응답 유실 후 객실 저장 결과 확인](0019-room-recovery.md) | [0020 변경 알림](0020-room-snapshots.md), [0024 일괄 저장](0024-room-batch.md), [0028 객실별 태스크](0028-room-tasks.md), [0031 작업별 재시도](0031-room-work-retries.md), [0032 공통 만료 기준](0032-shared-expiry-policy.md), [0033 빠른 입장 복구](0033-quick-join-recovery.md), [0044 턴 마감](0044-word-chain.md), [0050 비동기 저장](0050-async-game-writes.md), [0052 D1 연결과 SQL 재사용](0052-d1-batch-transport.md) |
| 0020 | [객실 상태 실시간 동기화](0020-room-snapshots.md) | [0026 AsyncAPI](0026-asyncapi.md), [0039 참가자별 상태](0039-player-game-view.md) |
| 0025 | [로비 목록과 빠른 입장](0025-lobby-list.md) | [0032 공통 만료 기준](0032-shared-expiry-policy.md), [0033 빠른 입장 복구](0033-quick-join-recovery.md), [0034 서비스와 실행 정책](0034-room-services-and-scheduling.md) |
| 0026 | [객실 WebSocket의 AsyncAPI 명세](0026-asyncapi.md) | [0039 참가자별 상태](0039-player-game-view.md), [0043 채팅](0043-room-chat.md) |
| 0032 | [HTTP와 객실 태스크의 만료 처리 기준을 통일한다](0032-shared-expiry-policy.md) | [0033 빠른 입장 복구](0033-quick-join-recovery.md), [0048 종료 객실 정리](0048-finished-room-expiry.md) |
| 0033 | [빠른 입장 재요청과 객실 복구 상태 관리](0033-quick-join-recovery.md) | [0034 서비스와 실행 정책](0034-room-services-and-scheduling.md), [0040 소켓 승인](0040-socket-approval.md) |
| 0040 | [WebSocket 승인 후에만 연결을 확정한다](0040-socket-approval.md) | |
| 0043 | [대기 객실 채팅 전송](0043-room-chat.md) | |

## 작업 실행과 재시도

| 번호 | 결정 | 후속 기록 |
| --- | --- | --- |
| 0027 | [서버 백그라운드 작업 관리](0027-background-jobs.md) | [0028 객실별 태스크](0028-room-tasks.md) |
| 0028 | [객실별 태스크와 접속 기한 관리](0028-room-tasks.md) | [0029 게임 진행](0029-room-game-progression.md), [0031 작업별 재시도](0031-room-work-retries.md), [0048 종료 객실 정리](0048-finished-room-expiry.md), [0055 Go 통합 배포](0055-go-game-server.md), [0061 Rust API](0061-rust-api.md) |
| 0029 | [객실별 RoomTask가 게임 진행을 관리한다](0029-room-game-progression.md) | [0030 게임별 규칙 분리](0030-game-specific-rules.md), [0044 끝말잇기 진행](0044-word-chain.md), [0046 입력과 마감 순서](0046-game-event-order.md) |
| 0031 | [객실 작업별 기한과 미확인 퇴장 처리](0031-room-work-retries.md) | [0032 공통 만료 기준](0032-shared-expiry-policy.md), [0034 서비스와 실행 정책](0034-room-services-and-scheduling.md) |
| 0034 | [객실 복구와 매칭을 분리하고 작업별 실행 정책을 적용한다](0034-room-services-and-scheduling.md) | [0035 게임 계약](0035-game-contracts.md) |

## 게임 계약과 끝말잇기

| 번호 | 결정 | 후속 기록 |
| --- | --- | --- |
| 0030 | [객실 실행과 게임별 규칙을 분리한다](0030-game-specific-rules.md) | [0035 게임 계약](0035-game-contracts.md) |
| 0035 | [게임 정책과 판 상태를 게임별 구현에 맡긴다](0035-game-contracts.md) | [0036 판 저장](0036-game-session-storage.md), [0038 이벤트 중복 방지](0038-game-state-and-events.md), [0039 참가자별 상태](0039-player-game-view.md), [0044 끝말잇기 진행](0044-word-chain.md), [0054 게임 결과](0054-match-history.md), [0055 Go 통합 배포](0055-go-game-server.md), [0061 Rust API](0061-rust-api.md) |
| 0038 | [게임 상태의 불변성과 판별 이벤트 중복 방지](0038-game-state-and-events.md) | [0039 참가자별 상태](0039-player-game-view.md), [0041 판 상태 검증](0041-game-state-validation.md), [0044 끝말잇기 진행](0044-word-chain.md) |
| 0039 | [HTTP와 WebSocket에 참가자별 게임 상태를 전달한다](0039-player-game-view.md) | [0044 끝말잇기 진행](0044-word-chain.md), [0047 판 상태 재사용](0047-game-snapshot-reuse.md), [0049 단어 제출](0049-word-submission.md), [0050 비동기 저장](0050-async-game-writes.md), [0051 판 복원과 전송](0051-snapshot-delivery.md) |
| 0041 | [판의 처리 이력과 상태를 복구와 저장 양쪽에서 검증한다](0041-game-state-validation.md) | [0049 단어 제출](0049-word-submission.md), [0051 판 복원과 전송](0051-snapshot-delivery.md), [0056 판 저장 비용](0056-go-submission-cost.md), [0062 판마다 사전 버전 유지](0062-dictionary-version.md) |
| 0044 | [사람끼리 하는 끝말잇기의 요청과 턴 마감](0044-word-chain.md) | [0046 입력과 마감 순서](0046-game-event-order.md), [0049 단어 제출](0049-word-submission.md) |
| 0046 | [객실별로 게임 입력과 마감의 접수 순서를 보장한다](0046-game-event-order.md) | [0050 비동기 저장](0050-async-game-writes.md), [0055 Go 통합 배포](0055-go-game-server.md) |
| 0047 | [저장한 판 상태로 소켓 스냅샷을 갱신한다](0047-game-snapshot-reuse.md) | [0048 종료 객실 정리](0048-finished-room-expiry.md), [0049 단어 제출](0049-word-submission.md) |
| 0048 | [종료된 객실에서 기한이 지난 참가자를 함께 정리한다](0048-finished-room-expiry.md) | |
| 0049 | [단어 제출 시 참가 자격과 판 상태를 한 문장으로 확인한다](0049-word-submission.md) | [0050 비동기 저장](0050-async-game-writes.md), [0053 제출과 전송](0053-word-and-socket-cpu.md), [0054 게임 결과](0054-match-history.md) |
| 0050 | [단어 제출의 D1 응답을 비동기로 기다린다](0050-async-game-writes.md) | [0051 판 복원과 전송](0051-snapshot-delivery.md), [0052 D1 연결과 SQL 재사용](0052-d1-batch-transport.md), [0053 제출과 전송](0053-word-and-socket-cpu.md), [0054 게임 결과](0054-match-history.md), [0055 Go 통합 배포](0055-go-game-server.md) |
| 0051 | [판 복원과 공개 화면 전송](0051-snapshot-delivery.md) | [0053 제출과 전송](0053-word-and-socket-cpu.md) |
| 0052 | [단어 제출의 D1 연결과 SQL 재사용](0052-d1-batch-transport.md) | [0054 게임 결과](0054-match-history.md), [0055 Go 통합 배포](0055-go-game-server.md), [0056 판 저장 비용](0056-go-submission-cost.md) |
| 0053 | [단어 제출과 실시간 상태 전송의 반복 작업](0053-word-and-socket-cpu.md) | [0055 Go 통합 배포](0055-go-game-server.md), [0056 판 저장 비용](0056-go-submission-cost.md), [0058 lite 전송](0058-lite-socket-delivery.md) |
| 0054 | [게임이 끝나면 객실 상태와 결과를 함께 저장한다](0054-match-history.md) | [0055 Go 통합 배포](0055-go-game-server.md) |

## 실행 환경과 배포

| 번호 | 결정 | 후속 기록 |
| --- | --- | --- |
| 0055 | [객실과 게임은 Go가 맡고 FastAPI와 한 컨테이너에 배포한다](0055-go-game-server.md) | [0056 판 저장 비용](0056-go-submission-cost.md), [0057 FastAPI 진입점](0057-fastapi-gateway.md), [0061 Rust API](0061-rust-api.md) |
| 0056 | [판 저장과 복원에 같은 상태 검사를 사용한다](0056-go-submission-cost.md) | [0059 전송과 저장 비용](0059-game-cpu.md), [0061 Rust API](0061-rust-api.md) |
| 0057 | [FastAPI가 외부 HTTP와 WebSocket을 받는다](0057-fastapi-gateway.md) | [0058 lite 전송](0058-lite-socket-delivery.md), [0061 Rust API](0061-rust-api.md) |
| 0058 | [lite에서 CPU 배치와 실시간 전송 비용을 줄인다](0058-lite-socket-delivery.md) | [0059 전송과 저장 비용](0059-game-cpu.md), [0061 Rust API](0061-rust-api.md) |
| 0059 | [실시간 상태 전송과 D1 요청 생성 비용을 줄인다](0059-game-cpu.md) | [0060 HTTP 처리](0060-room-http.md), [0061 Rust API](0061-rust-api.md) |
| 0060 | [단어 제출의 HTTP 처리 비용을 줄인다](0060-room-http.md) | [0061 Rust API](0061-rust-api.md) |
| 0061 | [Rust가 공개 API와 게임을 처리하고 Python은 AI 추론만 맡는다](0061-rust-api.md) | [0062 판마다 사전 버전 유지](0062-dictionary-version.md) |
| 0062 | [판마다 시작할 때 선택한 사전으로 검증한다](0062-dictionary-version.md) | |

## 통합 이력

- 0001 의존성 조립과 0006 도메인 상태 관리는 [0012](0012-application-services.md)에 통합했다.
- 0016의 변경 전 만료 처리는 [0014](0014-room-presence.md), 인증 세션은 [0015](0015-guest-auth.md), 복구는 [0018](0018-room-availability.md), 목록과 빠른 입장은 [0025](0025-lobby-list.md)에 통합했다.
- 0019의 재시작과 격리 객실 운영은 [0018](0018-room-availability.md)에 모았다.
- 0021의 저장 결과 확인은 [0019](0019-room-recovery.md), 스냅샷 공유는 [0020](0020-room-snapshots.md)에 통합했다.
- 0037의 첫 연결 전 성공 결과 재사용은 [0033](0033-quick-join-recovery.md)에 통합했다.
- 0042의 요청자별 공개 정보 생성과 오류 격리는 [0039](0039-player-game-view.md)에 통합했다.
- 0045의 재시작 시 조회 순서는 [0018](0018-room-availability.md), 잔여 시간 계산은 [0039](0039-player-game-view.md), 제출 응답은 [0044](0044-word-chain.md)에 통합했다.

새 결정은 통합 이력을 포함한 마지막 번호에 1을 더해 기록한다. 기존 결정을 바꾸면 이전 기록의 후속 기록 칸에 새 문서를 연결한다.
