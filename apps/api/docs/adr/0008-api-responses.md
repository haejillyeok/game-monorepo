# 0008 API 응답 구조와 오류 처리

클라이언트는 HTTP 상태로 요청 결과를 판단하고 문자열 코드로 오류별 동작을 결정한다. 안내 문구는 바뀔 수 있으므로 분기 조건으로 사용하지 않는다.

## 응답 구조

업무 API의 JSON 응답은 성공하면 `data`, 실패하면 `error`만 최상위에 둔다. 상태 확인용 `/api/v1/health`는 기존 응답 `{"status":"ok"}`를 유지한다. 본문이 없는 응답과 문서 경로에는 이 구조를 적용하지 않는다.

사용자 생성에 성공하면 HTTP 201과 함께 [공개 필드](../../domains/users/presentation/router.py)만 반환한다.

```json
{"data":{"display_name":"졸린 토끼","tag":"A1B2C3","public_id":"졸린 토끼#A1B2C3"}}
```

사용자를 찾지 못하면 HTTP 404를 반환한다. 삭제한 사용자도 같은 응답을 받는다.

```json
{"error":{"code":"USER_NOT_FOUND","detail":"사용자를 찾을 수 없습니다."}}
```

요청 형식이 잘못되면 HTTP 422와 `INVALID_REQUEST`를 반환한다. 오류 위치를 특정할 수 있을 때만 `fields`를 포함한다. JSON 문법 오류, 문자 인코딩 오류, 본문 누락에는 `fields`를 생략한다. 입력값과 내부 예외 메시지는 응답에 포함하지 않는다.

```json
{"error":{"code":"INVALID_REQUEST","detail":"요청 형식을 확인해 주세요.","fields":["body.display_name"]}}
```

## 오류 추가 방법

1. [공통 코드](../../domains/errors.py)는 `CommonErrorCode`에, 업무 코드는 [UserErrorCode](../../domains/users/domain/errors.py)처럼 각 도메인의 `ErrorCode` 하위 열거형에 정의한다. 업무 코드에는 도메인 이름을 접두사로 붙인다. 공개한 문자열은 유지한다.
2. 새 열거형을 [PublicErrorCode](../../bootstrap/responses.py)에 추가한다. 이 목록으로 OpenAPI를 생성하고 [테스트](../../tests/test_responses.py)에서 코드 중복을 검사한다.
3. 도메인 예외는 `DomainError`를 상속한다. 클래스 정의 시점에 `code`, `kind`, 비어 있지 않은 `detail`을 검증한다. HTTP 상태는 공통 핸들러가 유형에 따라 결정한다.
4. 라우터는 예상하는 실패 상태를 `error_responses`로 OpenAPI에 선언한다. 새 유형을 도입하면 상태 매핑과 응답 테스트를 함께 추가한다.

## 입력 검증과 데이터 복원

사용자가 보낸 표시 이름이 유효하지 않으면 422로 응답한다. [저장소](../../domains/users/infrastructure/sql_repository.py)가 기존 데이터를 복원하다 같은 검증에 실패하면 원인을 보존한 채 내부 예외로 변환한다. 이때 클라이언트에는 500과 `INTERNAL_ERROR`만으로 실패 원인을 구분할 수 있도록 공통 서버 오류 응답을 보낸다.

| 상황 | HTTP 상태 | 코드 |
| --- | --- | --- |
| 표시 이름이 비어 있음 | 422 | `USER_INVALID_DISPLAY_NAME` |
| 사용자 조회 실패 | 404 | `USER_NOT_FOUND` |
| 삭제된 사용자 저장 시도 | 409 | `USER_DELETED` |
| 요청 형식 오류 | 422 | `INVALID_REQUEST` |
| 등록되지 않은 경로 | 404 | `ROUTE_NOT_FOUND` |
| 허용되지 않은 HTTP 메서드 | 405 | `METHOD_NOT_ALLOWED` |
| 그 밖의 HTTP 예외 | 기존 상태 유지 | `HTTP_ERROR` |
| 예상하지 못한 서버 오류 | 500 | `INTERNAL_ERROR` |

## 오류 로그

공통 핸들러는 4xx를 WARNING, 5xx를 ERROR로 기록한다. HTTP 메서드, 경로 템플릿, 상태, 오류 코드와 함께 예외 종류와 발생 위치를 원인 예외까지 남긴다. 예외를 변환할 때는 `raise ... from exc`로 원인을 보존한다.

공통 로그에는 실제 경로 변수, 쿼리, 요청 본문과 예외 메시지를 넣지 않는다. 처리되지 않은 서버 예외의 전체 스택은 Uvicorn이 기록한다.
