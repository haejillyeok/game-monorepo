# 웹 아키텍처 결정 기록

화면 구성과 브라우저 동작은 여기서 관리한다. 게임 규칙은 [끝말잇기 결정 기록](../../../../docs/adr/README.md), 서버 계약은 [API 결정 기록](../../../api/docs/adr/README.md)을 따른다.

## 채택한 결정

| 번호 | 결정 | 후속 기록 |
| --- | --- | --- |
| 0001 | [디자인 토큰과 스타일의 관리 범위](0001-styles.md) | [0004 계층별 책임](0004-feature-sliced-design.md), [0011 화면별 글꼴](0011-web-state.md) |
| 0002 | [브라우저와 API의 동일 출처 통신](0002-api-routing.md) | [0006 API 클라이언트 생성](0006-api-contracts.md) |
| 0003 | [게스트 입장과 세션 재사용](0003-guest-entry.md) | [0004 계층별 책임](0004-feature-sliced-design.md), [0005 객실 복귀](0005-room-connection.md), [0011 로비 세션](0011-web-state.md) |
| 0004 | [위젯 계층을 제외한 Feature-Sliced Design](0004-feature-sliced-design.md) | [0005 객실 복귀](0005-room-connection.md), [0006 API 클라이언트 생성](0006-api-contracts.md), [0011 화면별 상태](0011-web-state.md) |
| 0005 | [객실 URL과 여러 탭의 퇴장 동기화](0005-room-connection.md) | [0006 API 클라이언트 생성](0006-api-contracts.md), [0009 객실 채팅](0009-room-chat.md), [0011 목록 갱신과 퇴장](0011-web-state.md) |
| 0006 | [OpenAPI와 AsyncAPI 기반 웹 클라이언트 생성](0006-api-contracts.md) | [0008 참가자별 게임 정보](0008-player-game-view.md), [0009 객실 채팅](0009-room-chat.md) |
| 0008 | [객실 상태에서 참가자별 게임 정보를 검증한다](0008-player-game-view.md) | [0010 턴 시간](0010-turn-clock.md) |
| 0009 | [객실 연결에서 채팅 전송 결과를 확인한다](0009-room-chat.md) | [0011 채팅 초안](0011-web-state.md) |
| 0010 | [서버가 보낸 잔여 시간으로 턴을 표시한다](0010-turn-clock.md) | [0011 턴 시계](0011-web-state.md) |
| 0011 | [로비 조회와 객실 입력 상태를 분리한다](0011-web-state.md) | [0012 모바일 객실 입력](0012-room-keyboard.md) |
| 0012 | [키보드가 입력칸을 가릴 때 객실 배치를 조정한다](0012-room-keyboard.md) | |

## 통합 이력

- 0007의 모델 참조, 목록 조회 범위와 메시지 방향 검증은 [0006](0006-api-contracts.md#생성-전-검증)에 통합했다.

여러 화면에 영향을 주는 설계 결정을 추가할 때는 다음 번호를 쓴다. 결정이 바뀌면 후속 기록에 변경 이유와 이전 문서 링크를 남기고 이 표에서 두 결정을 연결한다. 사용자 흐름이나 구현 상태가 달라지면 [흐름도 관리 기준](../../../../docs/adr/0015-user-flows.md)도 따른다.
