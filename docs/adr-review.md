# ADR과 구현 대조 결과

2026년 12월 17일 `127b8b2`에서 [게임 규칙](adr/README.md), [API](../apps/api/docs/adr/README.md), [웹](../apps/web/docs/adr/README.md)을 대조해 발견한 여섯 건을 수정했다. 아래는 수정 전의 재현 조건과 이를 확인하는 회귀 테스트다.

## 턴 진행과 복구

### 1. 마감 전 입력과 시간 초과의 처리 순서

두 명이 참가한 첫 턴에서 마감 1ms 전에 ‘사과’를 접수해도 마감 작업이 객실 잠금을 먼저 얻으면 1점 득점 대신 10점이 감점됐다. [API 0046](../apps/api/docs/adr/0046-game-event-order.md)에 따라 같은 객실의 입력과 마감 작업을 접수 순서대로 처리한다.

[제출 테스트](../apps/api/tests/test_room_api.py)는 제출이 잠금을 얻기 전에 마감 작업을 시작한다. 마감 직전 정답은 1점, 사전에 없는 단어는 감점과 시간 초과를 합쳐 -15점, 마감 정각의 제출은 시간 초과로 -10점이 된다. 모두 다음 차례로 한 번만 넘어간다. [잠금 테스트](../apps/api/tests/test_room_locking.py)는 다른 객실의 독립 실행과 앞선 요청 실패 후의 진행을 확인한다.

정답 접수 후 판정까지 10초 넘게 걸리면 다음 참가자가 입력할 기회 없이 시간 초과로 감점됐다. [턴 진행 테스트](../apps/api/tests/test_word_chain.py)는 5초를 남기고 접수한 정답을 15초 뒤에 처리해도 제출자가 5점을 받고 다음 참가자가 10초를 온전히 쓰는지 확인한다. 제출 테스트에서는 응답의 잔여 시간과 서버의 마감 예약도 확인한다.

### 2. 저장 결과 재확인 중 손상된 판의 격리

저장 응답이 유실된 뒤 새 버전의 판에서 불완전한 JSON을 읽으면 미확인 기록이 남아 턴 마감이 중단됐다. [조정자](../apps/api/domains/rooms/application/coordinator.py)는 [API 0018](../apps/api/docs/adr/0018-room-availability.md)에 따라 복원 오류가 발생한 객실만 격리한다. [복구 테스트](../apps/api/tests/test_room_recovery.py)는 연결과 예약 정리, 다른 객실의 턴 진행, 일시적인 조회 실패 후 재시도를 확인한다.

## 단어 판정, 채팅과 웹 구조

| 관련 결정 | 수정한 동작 | 회귀 테스트 |
| --- | --- | --- |
| [도메인 0023](adr/0023-playable-chain.md), [API 0041](../apps/api/docs/adr/0041-game-state-validation.md) | [새 입력과 저장 이력](../apps/api/domains/word_chain/lexicon.py)에 같은 판정 함수를 쓴다. 복원할 때는 해당 단어보다 먼저 인정한 단어만 사용한 것으로 본다. | [끝말잇기](../apps/api/tests/test_word_chain.py)에서 ‘요셉’과 ‘숍제’를 이미 쓴 뒤의 ‘워크숍’은 거절하고 ‘워크숍 → 숍제’는 복원한다. |
| [API 0038](../apps/api/docs/adr/0038-game-state-and-events.md), [0041](../apps/api/docs/adr/0041-game-state-validation.md) | [끝말잇기 복원](../apps/api/domains/word_chain/rules.py)에서 저장 필드와 자료형을 먼저 검사한다. 검증 함수 내부의 오류를 데이터 손상으로 처리하지 않는다. | [복원 검사](../apps/api/tests/test_word_chain.py)에서 잘못된 데이터는 `GameRestoreError`, 검증 코드에서 발생한 `TypeError`는 원래 예외로 전달된다. |
| [API 0043](../apps/api/docs/adr/0043-room-chat.md) | [채팅 처리](../apps/api/domains/rooms/application/coordinator.py)에서 참가 여부와 대기 상태를 확인한 뒤 전송 한도를 계산한다. | [소켓 테스트](../apps/api/tests/test_presence.py)에서 시작 전 0건 또는 5건을 보내고 시작 후 6번 시도해도 모두 `ROOM_NOT_WAITING`을 받는다. |
| [웹 0004](../apps/web/docs/adr/0004-feature-sliced-design.md) | [채팅](../apps/web/src/features/room-chat/index.ts)과 [끝말잇기](../apps/web/src/features/word-chain/index.ts)의 공개 진입점과 컴포넌트를 분리했다. | [구조 테스트](../apps/web/scripts/test_structure.py)에서 views, features, entities의 각 슬라이스가 `index.ts`로 공개되는지 확인한다. |

단어 이력이 없는 구형 판은 기존 형식으로 복원한다. 이전 판정에서 허용한 단어가 현재 한방 단어 규칙을 위반하면 해당 판의 복원을 거부한다. 격리 사유는 [운영자 점검 절차](../apps/api/docs/adr/0018-room-availability.md#운영자-점검과-폐쇄)로 확인할 수 있다.

## 지원 범위

- [게스트 삭제 제한](adr/0013-guest-deletion.md)은 [서비스](../apps/api/domains/users/application/service.py)와 [저장소](../apps/api/domains/users/infrastructure/sql_repository.py)에 적용돼 있다. [사용자 라우터](../apps/api/domains/users/presentation/router.py)에 삭제 경로는 없다. 이 결정은 삭제 가능 조건만 정한다.
- [1인 대결과 AI 추리 투표](adr/0021-human-play.md)는 추후 지원 범위다. [등록된 게임](../apps/api/bootstrap/games.py)과 [로비 동작](../apps/web/src/features/room-access/model/use-room-access.ts)은 사람끼리 대결하는 경로를 제공한다.
