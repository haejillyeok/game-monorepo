# 0025 로비 목록과 빠른 입장

## 검색과 표시

[`GET /api/v1/rooms`](../../domains/rooms/presentation/router.py)는 기본적으로 대기 객실만 반환한다. `include_playing=true`이면 진행 중인 객실도 검색과 페이지 분할에 포함한다. 로비는 객실 상태(`status`)와 참가 여부(`joined`)로 [신규 입장과 복귀](../../../web/docs/adr/0005-room-connection.md)를 구분한다. 진행 중인 객실에는 새로 입장할 수 없다.

[검색](../../domains/rooms/infrastructure/sql_repository.py)은 객실 번호(ID)나 이름에 `q`가 포함된 객실을 찾는다. 검색어 양끝의 공백을 제거하고 ASCII 영문 대소문자를 구분하지 않는다. `%`와 `_`는 문자 그대로 처리한다. `limit`은 기본 30개로 1~100까지 지정할 수 있다. `offset`은 기본 0이다.

검색과 빠른 입장 모두 [이용할 수 없는 객실](0018-room-availability.md)을 제외한 뒤 생성 시각 순으로 조회한다. 같은 초에 생성된 객실은 행 번호 순으로 정렬한다.

## 빠른 입장

`POST /api/v1/rooms/quick-join`은 [빠른 입장 규칙](../../../../docs/adr/0002-room-lifecycle.md)에 따라 입장한 객실 ID를 반환한다. [매칭 서비스](../../domains/rooms/application/matchmaking.py)는 생성 시각과 행 번호를 기준으로 한 번에 20개씩 후보를 조회한다.

기한이 지난 참가자가 있는 공개 대기 객실은 만실이어도 후보에 넣는다. 오래된 객실을 건너뛰지 않도록 [객실 잠금 안에서 만료를 처리](0014-room-presence.md)한 뒤 입장을 시도한다. 입장할 수 없으면 다음 후보로 넘어간다.

[버전 충돌](0010-room-storage.md)이 발생하면 같은 객실의 최신 상태에서 한 번 더 시도한다. 또 충돌하면 409를 반환한다. 후보를 모두 소진했을 때만 404를 반환한다.

[참가자가 확정되지 않은 후보](0032-shared-expiry-policy.md)는 버전 충돌 재시도 없이 건너뛴다. 입장 요청 자체의 저장 결과가 불확실하면 추가 입장을 시도하지 않는다.

동일 사용자의 동시 요청과 뒤늦게 확인한 입장 결과는 [빠른 입장 재요청 정책](0033-quick-join-recovery.md)을 따른다.
