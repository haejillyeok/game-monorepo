# 0006 OpenAPI와 AsyncAPI 기반 웹 클라이언트 생성

[동일 출처 통신](0002-api-routing.md), [계층별 책임](0004-feature-sliced-design.md), [객실 연결](0005-room-connection.md)의 후속 결정이다. HTTP와 WebSocket에서 사용하는 객실 상태가 서로 달라지면 빌드 전에 알 수 있도록 [두 서버 명세](../../../api/docs/adr/0026-asyncapi.md)에서 웹 코드를 생성한다.

## 생성 전 검증

[생성 스크립트](../../scripts/api.py)는 두 명세를 합치기 전에 각 문서의 모델 참조를 검사한다. 한쪽에 빠진 모델을 다른 쪽 정의로 채우면 잘못된 명세가 검사를 통과하기 때문이다. 이름이 같은 모델은 정의도 일치해야 한다.

- [객실 목록](../../../api/docs/adr/0025-lobby-list.md)의 `limit`은 OpenAPI에서 최솟값, 기본값, 최댓값을 가져온다. 기본값이 범위를 벗어나면 생성을 중단한다. 웹은 기본값으로 조회 수와 다음 페이지의 시작 위치를 계산한다.
- [객실 WebSocket](../../../api/docs/adr/0026-asyncapi.md)은 GET으로 연결한다. 연산에서 `messages`를 생략하면 해당 채널의 모든 메시지를 포함해 송수신 방향을 검사한다. [회귀 테스트](../../scripts/test_api.py)

## 생성과 사용

검증이 끝나면 AsyncAPI의 메시지 스키마를 OpenAPI 입력에 합친다. OpenAPI Generator의 `typescript-fetch`로 HTTP 클라이언트와 타입을 생성하고, 객실 연결 경로와 메시지 식별자는 AsyncAPI에서 추출한다.

[공통 API](../../src/shared/api/index.ts)는 상대 경로, 쿠키, 요청 취소, 시간 제한과 오류 변환을 담당한다. 실제 응답 검증과 WebSocket 연결 관리는 각 엔티티에 둔다.

`pnpm dev`를 시작할 때 생성 파일을 갱신한다. 작업 중에는 [웹 작업 지침](../../AGENTS.md)에 따라 다시 확인한다. 생성 파일은 호출부와 함께 커밋하며 `pnpm test`는 저장된 파일이 최신 생성 결과와 다르면 실패한다.
