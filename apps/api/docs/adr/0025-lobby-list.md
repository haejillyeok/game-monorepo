# 0025 로비의 진행 중 객실 표시

[0014](0014-room-presence.md)와 [0016](0016-room-coordination.md)의 후속 결정이다. 로비에서 놀이 중인 객실을 구별할 수 있도록 객실 목록에 `status`를 반환한다.

기본 조회는 대기 중인 객실만 반환한다. `GET /api/v1/rooms?include_playing=true`는 진행 중인 객실도 검색과 페이지 분할에 포함한다. [격리 조건](0018-room-availability.md)과 정렬 순서는 유지한다. 빠른 입장과 일반 입장은 대기 중인 객실에만 허용한다.
