import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from bootstrap.database import request_engine
from bootstrap.users import CurrentUserId, get_guest_tokens
from config import Settings


def unexpected_database():
    pytest.fail("사용자 ID 검증 중 DB에 접근했습니다.")


def identity(user_id: CurrentUserId):
    return user_id


def test_identity_without_database(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "a" * 32)
    app = FastAPI()
    token = get_guest_tokens().issue(10000000)

    app.add_api_route("/identity", identity, methods=["GET"])
    app.dependency_overrides[request_engine] = unexpected_database

    with TestClient(app) as client:
        response = client.get("/identity", headers={"Cookie": f"guest_session={token}"})

    assert response.json() == 10000000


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


def test_verified_token_rechecks_time_and_signature_identity(monkeypatch):
    from domains.users.infrastructure import guest_tokens as auth
    from domains.users.domain.errors import GuestSessionRequiredError

    tokens = auth.GuestTokens("a" * 32)
    other = auth.GuestTokens("b" * 32)
    cookie = tokens.issue(10000000)
    decode = auth.jwt.decode
    calls = []

    def track(*args, **kwargs):
        calls.append(1)
        return decode(*args, **kwargs)

    monkeypatch.setattr(auth.jwt, "decode", track)
    session = tokens.verify(cookie)
    assert tokens.verify(cookie) == session
    assert len(calls) == 1

    for verifier, value in ((other, cookie), (tokens, other.issue(10000000))):
        with pytest.raises(GuestSessionRequiredError):
            verifier.verify(value)

    for now in (session.expires_at, session.expires_at - auth.SESSION_SECONDS - 1):
        monkeypatch.setattr(auth, "time", lambda: now)
        with pytest.raises(GuestSessionRequiredError):
            tokens.verify(cookie)


def test_extra_claims_always_go_through_jwt_validation(monkeypatch):
    from unittest.mock import Mock

    from domains.users.infrastructure import guest_tokens as auth

    tokens = auth.GuestTokens("a" * 32)
    now = int(auth.time())
    cookie = auth.jwt.encode(
        {"sub": "10000000", "iat": now, "exp": now + 60, "nbf": now}, "a" * 32, algorithm="HS256",
    )
    decode = Mock(wraps=auth.jwt.decode)
    monkeypatch.setattr(auth.jwt, "decode", decode)
    assert tokens.verify(cookie).user_id == tokens.verify(cookie).user_id == 10000000
    assert decode.call_count == 2


def test_verified_sessions_are_bounded_and_do_not_retain_cookie(monkeypatch):
    from domains.users.infrastructure import guest_tokens as auth

    tokens = auth.GuestTokens("a" * 32)
    monkeypatch.setattr(auth, "MAX_VERIFIED", 2)
    cookies = [tokens.issue(user_id) for user_id in range(10000000, 10000003)]
    for cookie in cookies:
        tokens.verify(cookie)
    assert len(tokens._verified) == 2
    assert all(cookie not in repr(tokens._verified) for cookie in cookies)

    calls = []
    decode = auth.jwt.decode

    def track(token, *args, **kwargs):
        calls.append(token)
        return decode(token, *args, **kwargs)

    monkeypatch.setattr(auth.jwt, "decode", track)
    for cookie in reversed(cookies):
        tokens.verify(cookie)
    assert calls == [cookies[0]]
