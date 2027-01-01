# 끝말잇기 결정 기록

게임 규칙은 [Notion 끝말잇기 룰북 v0.5](https://app.notion.com/p/_-375210802b3b80dbb86dedf8b4466d28)를 따른다. 객실 이용 방식은 [Figma Mobile 0.1](https://www.figma.com/design/vxKDygPS0oXuXGpIxt9Rum/hae-jil-nyeok?node-id=1900-44)의 동작 설명을 따른다. 시안의 예시 값은 규칙에 포함하지 않는다. 룰북 작성 이후 확정한 내용은 후속 기록을 따른다. 화면과 서버의 구현 여부는 [사용자 분기 흐름도](../flows/README.md)에서 확인한다.

현재 적용할 모드는 [0021](0021-human-play.md)에서 확인한다. 사람끼리 대결할 때는 [턴 진행](0022-human-turns.md), [한방 단어 판정](0023-playable-chain.md), [두음법칙](0025-initial-sound.md), [게임 사전](0027-game-dictionary.md)을 따른다. AI 관련 규칙은 해당 모드를 추가할 때 적용한다.

## 채택한 결정

| 번호 | 결정 | 근거 | 후속 기록 |
| --- | --- | --- | --- |
| 0001 | [플레이 모드와 참가자 구성](0001-play-modes.md) | 룰북 1장 | [0021 사람끼리 대결](0021-human-play.md) |
| 0002 | [객실 입장과 게임 시작](0002-room-lifecycle.md) | Mobile 0.1 로비와 객실, 룰북 6장 | [0012 접속 기한](0012-room-presence.md), [0016 입장 재요청](0016-room-entry-retries.md), [0018 대기 객실 채팅](0018-waiting-chat.md), [0021 사람끼리 대결](0021-human-play.md) |
| 0003 | [턴 진행과 단어 판정](0003-word-validation.md) | 룰북 2장, 3장 | [0022 턴과 판정](0022-human-turns.md), [0023 한방 단어](0023-playable-chain.md), [0027 게임 사전](0027-game-dictionary.md) |
| 0004 | [단어 점수와 감점 누적](0004-word-scoring.md) | 룰북 3장, 6장 | [0022 턴과 판정](0022-human-turns.md) |
| 0005 | [AI 추리 투표와 점수](0005-ai-voting.md) | 룰북 4장, 5장 | [0021 사람끼리 대결](0021-human-play.md) |
| 0006 | [최종 순위와 동점 처리](0006-ranking.md) | 룰북 1장, 5장 | [0021 사람끼리 대결](0021-human-play.md), [0022 공동 순위](0022-human-turns.md), [0026 게임 결과](0026-match-history.md) |
| 0007 | [게임 중 이탈과 조기 종료](0007-player-departure.md) | 룰북 5장, 6장 | [0012 이탈 확정](0012-room-presence.md), [0021 사람끼리 대결](0021-human-play.md), [0026 게임 결과](0026-match-history.md) |
| 0011 | [게스트 닉네임과 태그 자동 생성](0011-guest-profile.md) | 사용자 식별 | |
| 0012 | [객실 접속과 이탈 확정](0012-room-presence.md) | [0002 입장](0002-room-lifecycle.md), [0007 이탈](0007-player-departure.md) | [0013 계정 삭제](0013-guest-deletion.md), [0014 재시작](0014-room-recovery.md), [0016 입장 재요청](0016-room-entry-retries.md) |
| 0013 | [객실 참가 중 게스트 계정 삭제 제한](0013-guest-deletion.md) | [0012 이탈 확정](0012-room-presence.md) | [0014 격리 객실 폐쇄](0014-room-recovery.md) |
| 0014 | [재시작 후 접속 기한과 격리 객실 폐쇄](0014-room-recovery.md) | [0012 접속](0012-room-presence.md), [0013 계정 삭제](0013-guest-deletion.md) | |
| 0015 | [사용자 분기 흐름도 관리](0015-user-flows.md) | [0002 입장](0002-room-lifecycle.md), [0003 턴 진행](0003-word-validation.md), [0012 접속](0012-room-presence.md), [API 0022 ERD](../../apps/api/docs/adr/0022-database-erd.md) | |
| 0016 | [빠른 입장 재요청과 전원 만료 객실](0016-room-entry-retries.md) | [0002 객실 입장](0002-room-lifecycle.md), [0012 접속 기한](0012-room-presence.md) | |
| 0018 | [대기 객실 채팅](0018-waiting-chat.md) | [0002 객실 입장](0002-room-lifecycle.md) | |
| 0021 | [사람끼리 하는 끝말잇기 우선 지원](0021-human-play.md) | 플레이 모드 확장 | [0022 턴과 판정](0022-human-turns.md) |
| 0022 | [사람끼리 대결하는 판의 진행과 판정](0022-human-turns.md) | [0021 사람끼리 대결](0021-human-play.md) | [0023 한방 단어](0023-playable-chain.md), [0024 재대결](0024-rematch.md), [0025 두음법칙](0025-initial-sound.md), [0026 게임 결과](0026-match-history.md), [0027 게임 사전](0027-game-dictionary.md) |
| 0023 | [실제로 이어갈 수 있는 단어만 인정한다](0023-playable-chain.md) | [0022 판정](0022-human-turns.md) | [0025 두음법칙](0025-initial-sound.md), [0027 게임 사전](0027-game-dictionary.md) |
| 0024 | [같은 객실에서 다시 대결한다](0024-rematch.md) | [0022 판 종료](0022-human-turns.md) | [0026 게임 결과](0026-match-history.md) |
| 0025 | [단어 연결과 한방 단어 판정에 두음법칙을 적용한다](0025-initial-sound.md) | [0022 판정](0022-human-turns.md), [0023 한방 단어](0023-playable-chain.md) | [0027 게임 사전](0027-game-dictionary.md) |
| 0026 | [재대결과 객실 폐쇄 뒤에도 게임 결과를 보관한다](0026-match-history.md) | [0024 재대결](0024-rematch.md) | |
| 0027 | [새 판에서는 표준국어대사전과 우리말샘의 일반어 명사를 쓴다](0027-game-dictionary.md) | [0022 판정](0022-human-turns.md), [0025 두음법칙](0025-initial-sound.md) | |

## 통합 이력

- 0008 조기 종료는 [0007](0007-player-departure.md)에, 0009 투표 확정은 [0005](0005-ai-voting.md)에 통합했다.
- 0010의 대기 중 규칙은 [0002](0002-room-lifecycle.md)에, 조기 종료 시 객실 처리는 [0007](0007-player-departure.md)에 통합했다.
- 0012의 빠른 입장 조건은 [0002](0002-room-lifecycle.md)에 모았다.
- 0017의 성공 응답 유실과 첫 연결 전 재사용은 [0016](0016-room-entry-retries.md)에 통합했다.
- 0019의 입력 제한 변경(200자에서 300자)과 비속어 표시, 0020의 전송 제한은 [0018](0018-waiting-chat.md)에 통합했다.

새 결정은 다음 번호로 기록한다. 기존 결정을 바꾸면 이전 기록의 후속 기록 칸에 새 문서를 연결한다.
