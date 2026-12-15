from typing import get_args

import pytest
from fastapi.testclient import TestClient

from bootstrap.responses import PublicErrorCode
from bootstrap.users import get_user_service
from domains.errors import DomainError, ErrorKind
from domains.users.domain.errors import UserErrorCode
from main import app


@pytest.fixture(autouse=True)
def skip_room_recovery(monkeypatch):
    """응답 단위 테스트에서는 개발 DB의 객실을 읽지 않는다."""
    monkeypatch.setattr("bootstrap.presence.recover", lambda presence: None)


def test_invalid_request_omits_input(caplog):
    app.dependency_overrides[get_user_service] = lambda: object()
    try:
        with TestClient(app) as client:
            response = client.post("/api/v1/users", json={"display_name": ["private"]})
        assert "INVALID_REQUEST" in caplog.text
        assert "RequestValidationError" in caplog.text
        assert "private" not in caplog.text
        assert response.status_code == 422
        assert response.json() == {
            "error": {
                "code": "INVALID_REQUEST",
                "detail": "요청 형식을 확인해 주세요.",
                "fields": ["body.display_name"],
            }
        }
    finally:
        del app.dependency_overrides[get_user_service]


def test_routing_errors():
    with TestClient(app) as client:
        missing = client.get("/api/v1/missing")
        assert missing.status_code == 404
        assert missing.json()["error"]["code"] == "ROUTE_NOT_FOUND"
        method = client.delete("/api/v1/users")
        assert method.status_code == 405
        assert method.json()["error"]["code"] == "METHOD_NOT_ALLOWED"
        assert "POST" in method.headers["allow"]


def test_unexpected_error_hides_details(caplog):
    def unavailable():
        try:
            raise ConnectionError("private database details")
        except ConnectionError as cause:
            raise RuntimeError("storage unavailable") from cause

    app.dependency_overrides[get_user_service] = unavailable
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            response = client.get("/api/v1/users/test")
        errors = [r for r in caplog.records if r.name == "bootstrap.responses"]
        assert len(errors) == 1
        assert errors[0].levelname == "ERROR"
        assert "INTERNAL_ERROR" in caplog.text
        assert "RuntimeError" in caplog.text
        assert "ConnectionError" in caplog.text
        assert "unavailable" in caplog.text
        assert "/users/{public_id}" in caplog.text
        assert "/users/test" not in caplog.text
        assert "private database details" not in caplog.text
        assert response.status_code == 500
        assert response.json() == {
            "error": {"code": "INTERNAL_ERROR", "detail": "서버에서 오류가 발생했습니다."}
        }
    finally:
        del app.dependency_overrides[get_user_service]


def test_openapi_response_models():
    schema = app.openapi()
    responses = schema["paths"]["/api/v1/users"]["post"]["responses"]
    for status in ("409", "422", "500"):
        model = responses[status]["content"]["application/json"]["schema"]
        assert model["$ref"] == "#/components/schemas/ErrorResponse"
    models = schema["components"]["schemas"]
    refs = models["ErrorDetail"]["properties"]["code"]["anyOf"]
    assert {item["$ref"] for item in refs} == {
        "#/components/schemas/CommonErrorCode",
        "#/components/schemas/UserErrorCode",
        "#/components/schemas/RoomErrorCode",
    }
    assert "USER_DELETED" in models["UserErrorCode"]["enum"]


@pytest.mark.parametrize("content", [b"{", b"\xff"])
def test_invalid_body_without_field_location(content):
    app.dependency_overrides[get_user_service] = lambda: object()
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/users", content=content, headers={"Content-Type": "application/json"}
            )
        assert response.status_code == 422
        assert response.json() == {
            "error": {"code": "INVALID_REQUEST", "detail": "요청 형식을 확인해 주세요."}
        }
    finally:
        del app.dependency_overrides[get_user_service]


def test_error_codes_are_unique():
    codes = [
        code.value
        for group in get_args(PublicErrorCode)
        for code in group.__members__.values()
    ]
    assert len(codes) == len(set(codes))


@pytest.mark.parametrize("missing", ["code", "kind", "detail"])
def test_incomplete_error_definition_fails_immediately(missing):
    attrs = dict(code=UserErrorCode.USER_DELETED, kind=ErrorKind.CONFLICT, detail="삭제됨")
    del attrs[missing]
    with pytest.raises(TypeError, match=missing):
        type("IncompleteError", (DomainError,), attrs)
