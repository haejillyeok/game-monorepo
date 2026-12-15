import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from bootstrap.users import CurrentUserId, get_guest_tokens
from config import Settings
from storage.database import get_engine


def unexpected_database():
    pytest.fail("사용자 ID 검증 중 DB에 접근했습니다.")


def identity(user_id: CurrentUserId):
    return user_id


def test_identity_without_database(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "a" * 32)
    app = FastAPI()
    token = get_guest_tokens().issue("guest-1")

    app.add_api_route("/identity", identity, methods=["GET"])
    app.dependency_overrides[get_engine] = unexpected_database

    with TestClient(app) as client:
        response = client.get("/identity", headers={"Cookie": f"guest_session={token}"})

    assert response.json() == "guest-1"


def test_d1_requires_explicit_signing_key(monkeypatch):
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        Settings(
            _env_file=None, db_backend="d1", d1_account_id="account",
            database_id="database", d1_api_token="token",
        )


def test_short_signing_key_is_rejected():
    with pytest.raises(ValidationError, match="jwt_secret"):
        Settings(_env_file=None, jwt_secret="short")
