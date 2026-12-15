# 0011 사용자 ID와 게스트 생성

SQLite와 D1에서 64비트 정수 키를 자동 발급하기 위해 [초기 스키마](../../../../db/migrations/0001_initial.sql)에 INTEGER PRIMARY KEY AUTOINCREMENT를 사용한다. 첫 ID는 10000000이다. 객실 참가자는 이 정수로 식별한다. [게스트 JWT](0009-guest-session.md)의 sub에는 10진수 문자열을 넣고 검증 후 정수로 바꾼다.

`POST /api/v1/users`는 본문 없이 호출하거나 빈 객체를 보낸다. 닉네임이나 태그를 직접 지정하면 422를 반환한다. [사용자 서비스](../../domains/users/application/service.py)는 [닉네임](../../../../docs/adr/0011-guest-profile.md)을 한 번만 만들고 태그가 겹칠 때마다 태그만 다시 뽑는다. 저장에 성공하면 DB가 발급한 ID로 사용자를 만든다. 10회 연속 충돌하면 409와 `USER_TAG_UNAVAILABLE`을 반환한다.

사용자 응답에는 display_name, tag, public_id만 담는다. 사용자 조회는 `GET /api/v1/users/졸린%20토끼%23A1B2C3`처럼 공개 ID의 #을 %23으로 인코딩한다.
