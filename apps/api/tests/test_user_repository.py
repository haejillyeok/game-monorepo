import json
import sqlite3
import subprocess
import sys
from functools import partial
from pathlib import Path

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from bootstrap.users import get_user_repository
from domains.users.domain.errors import InvalidDisplayNameError, UserDeletedError
from domains.users.domain.user import User
from main import app
from storage.database import get_engine


JWT_SECRET = "a" * 32
ME_URL = "/api/v1/users/me"


def send_d1(path, http_request, **kwargs):
    assert http_request.url.path.endswith("/accounts/account/d1/database/database/raw")
    assert http_request.headers["Authorization"] == "Bearer token"

    payload = json.loads(http_request.content)

    with sqlite3.connect(path) as db:
        try:
            cursor = db.execute(payload["sql"], payload.get("params", ()))
        except sqlite3.Error as error:
            return httpx.Response(400, json={"errors": [{"message": str(error)}]},
                                  request=http_request)
        results = {"columns": [c[0] for c in cursor.description or ()],
                   "rows": cursor.fetchall()}
    return httpx.Response(200, request=http_request, json={
        "success": True, "result": [{"success": True, "results": results}],
    })


@pytest.fixture(params=["sqlite", "d1"])
def engine(request, tmp_path, monkeypatch):
    path = tmp_path / "game.sqlite3"
    runner = Path(__file__).resolve().parents[3] / "infra/db/migrate.py"

    subprocess.run([sys.executable, runner, "sqlite", path], check=True)
    monkeypatch.setenv("JWT_SECRET", JWT_SECRET)
    monkeypatch.setenv("DB_BACKEND", request.param)

    if request.param == "sqlite":
        monkeypatch.setenv("GAME_SQLITE_PATH", str(path))
    else:
        monkeypatch.delenv("GAME_SQLITE_PATH", raising=False)
        monkeypatch.setenv("D1_ACCOUNT_ID", "account")
        monkeypatch.setenv("DATABASE_ID", "database")
        monkeypatch.setenv("D1_API_TOKEN", "token")

        monkeypatch.setattr(httpx.Client, "send", staticmethod(partial(send_d1, path)))

    engine = get_engine()
    try:
        yield engine
    finally:
        engine.dispose()
        get_engine.cache_clear()


def test_repository(engine):
    user = User("user-1", "민지")
    updated = User(user.id, "수민")
    with Session(engine) as session:
        repo = get_user_repository(session)
        assert repo.find_by_id(user.id) is None
        repo.save(user)
        repo.save(updated)
    with Session(engine) as session:
        assert get_user_repository(session).find_by_id(user.id) == updated
        assert session.scalar(text("SELECT COUNT(*) FROM users")) == 1


def test_failed_statement_and_rollback(engine):
    with Session(engine) as session:
        session.execute(text("INSERT INTO users (id, display_name) VALUES ('first', '민지')"))
        with pytest.raises(DBAPIError):
            session.execute(text("INSERT INTO users (id, display_name) VALUES ('first', '민지')"))
        session.rollback()
        expected = 1 if engine.dialect.name == "cloudflare_d1" else 0
        assert session.scalar(text("SELECT COUNT(*) FROM users")) == expected


def test_get_user_route(engine):
    user = User("user-1", "민지")
    with Session(engine) as session:
        get_user_repository(session).save(user)

    with TestClient(app) as client:
        response = client.get("/api/v1/users/user-1")
        assert response.status_code == 200
        assert response.json() == {"data": {"id": "user-1", "display_name": "민지"}}
        missing = client.get("/api/v1/users/missing")
        assert missing.status_code == 404
        assert missing.json() == {
            "error": {"code": "USER_NOT_FOUND", "detail": "사용자를 찾을 수 없습니다."}
        }


def test_create_and_get_user(engine):
    with TestClient(app) as client:
        response = client.post("/api/v1/users", json={"display_name": "  민지  "})
        assert response.status_code == 201
        user = response.json()["data"]
        assert set(user) == {"id", "display_name"}
        assert user["display_name"] == "민지"
        assert client.get(f"/api/v1/users/{user['id']}").json() == {"data": user}

        other = client.post("/api/v1/users", json={"display_name": "민지"})
        assert other.status_code == 201
        assert other.json()["data"]["id"] != user["id"]


def test_invalid_user_is_not_saved(engine):
    with TestClient(app) as client:
        for body in ({}, {"display_name": " \t　"}, {"id": "given", "display_name": "민지"}):
            assert client.post("/api/v1/users", json=body).status_code == 422
    with Session(engine) as session:
        assert session.scalar(text("SELECT COUNT(*) FROM users")) == 0


def test_whitespace_only_names_are_rejected(engine):
    whitespace = "".join(chr(i) for i in range(0x110000) if chr(i).isspace())
    with Session(engine) as session, TestClient(app) as client:
        for name in (" ", "\t", "\u3000", whitespace):
            with pytest.raises(InvalidDisplayNameError):
                User.create(name)
            response = client.post("/api/v1/users", json={"display_name": name})
            assert response.status_code == 422
            assert response.json()["error"]["code"] == "USER_INVALID_DISPLAY_NAME"
            with pytest.raises(DBAPIError):
                session.execute(
                    text("INSERT INTO users (id, display_name) VALUES ('empty', :name)"),
                    {"name": name},
                )
            session.rollback()


def test_create_reports_deleted_user_conflict(engine, monkeypatch):
    with Session(engine) as session:
        repo = get_user_repository(session)
        repo.save(User("deleted", "민지"))
        repo.delete("deleted")

    monkeypatch.setattr("domains.users.domain.user.uuid4", lambda: "deleted")
    with TestClient(app) as client:
        response = client.post("/api/v1/users", json={"display_name": "수민"})
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "USER_DELETED"
        assert client.get("/api/v1/users/deleted").status_code == 404


def test_user_timestamps_and_soft_delete(engine):
    user = User("user-1", "민지")
    with Session(engine) as session:
        repo = get_user_repository(session)
        repo.save(user)
        query = text("SELECT * FROM users WHERE id = 'user-1'")
        created = session.execute(query).one()
        assert created.created_at == created.updated_at
        assert created.deleted_at is None

        # 초 단위 시계에 의존하지 않도록 과거 시각을 지정한다.
        past = "2000-01-01 00:00:00"
        session.execute(text("UPDATE users SET created_at = :t, updated_at = :t"), {"t": past})
        repo.save(User(user.id, "수민"))
        updated = session.execute(query).one()
        assert updated.created_at == past
        assert updated.updated_at > past

        session.execute(text("UPDATE users SET updated_at = :t"), {"t": past})
        repo.delete(user.id)
        deleted = session.execute(query).one()
        assert deleted.created_at == past
        assert deleted.deleted_at == deleted.updated_at > past
        assert repo.find_by_id(user.id) is None

        session.execute(text("UPDATE users SET deleted_at = :t, updated_at = :t"), {"t": past})
        repo.delete(user.id)
        with pytest.raises(UserDeletedError):
            repo.save(user)
        retained = session.execute(query).one()
        assert retained.deleted_at == retained.updated_at == past
        assert retained.display_name == "수민"

    with TestClient(app) as client:
        assert client.get(f"/api/v1/users/{user.id}").status_code == 404


def test_invalid_stored_user_is_a_server_error(engine, monkeypatch):
    with Session(engine) as session:
        get_user_repository(session).save(User("broken", "민지"))

    # 기존 스키마에서 공백 이름이 저장된 상황을 재현한다.
    from domains.users.infrastructure import sql_repository

    def restore_invalid_user(user_id, display_name):
        return User(user_id, "\t")

    monkeypatch.setattr(sql_repository, "User", restore_invalid_user)
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/api/v1/users/broken")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"


def test_guest_cookie_and_identity(engine):
    with TestClient(app, base_url="https://game.test") as client:
        created = client.post("/api/v1/users", json={"display_name": "민지"})
        current = client.get(ME_URL)
        cookie = created.headers["set-cookie"].lower()
        token = client.cookies["guest_session"]
        claims = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])

    assert current.status_code == 200
    assert current.json() == created.json()
    assert current.headers["cache-control"] == "no-store"

    assert all(flag in cookie for flag in ("httponly", "secure", "samesite=lax", "path=/api"))
    assert "max-age=604800" in cookie
    assert set(claims) == {"sub", "iat", "exp"}
    assert claims["sub"] == created.json()["data"]["id"]
    assert claims["exp"] - claims["iat"] == 604800


def test_invalid_guest_sessions(engine):
    claims = {"sub": "guest", "iat": 1, "exp": 4102444800}
    invalid_tokens = (
        None,
        "invalid",
        jwt.encode(claims, "b" * 32, algorithm="HS256"),
        jwt.encode({**claims, "exp": 1}, JWT_SECRET, algorithm="HS256"),
        jwt.encode({"sub": claims["sub"]}, JWT_SECRET, algorithm="HS256"),
    )

    with Session(engine) as session:
        get_user_repository(session).save(User("guest", "민지"))

    with TestClient(app) as client:
        for token in invalid_tokens:
            headers = {"Cookie": f"guest_session={token}"} if token else {}
            denied = client.get(ME_URL, headers=headers)

            assert denied.status_code == 401
            assert denied.json()["error"]["code"] == "USER_SESSION_REQUIRED"


def test_new_guest_replaces_cookie_and_deleted_guest_is_denied(engine):
    with TestClient(app, base_url="https://game.test") as client:
        client.post("/api/v1/users", json={"display_name": "민지"})
        second = client.post("/api/v1/users", json={"display_name": "수민"})
        current = client.get(ME_URL)

        assert current.json() == second.json()

        with Session(engine) as session:
            get_user_repository(session).delete(second.json()["data"]["id"])

        assert client.get(ME_URL).status_code == 401


def test_local_guest_session_survives_failed_creation(engine):
    with TestClient(app, base_url="http://localhost:8000") as client:
        created = client.post("/api/v1/users", json={"display_name": "민지"})
        failed = client.post("/api/v1/users", json={"display_name": " "})
        current = client.get(ME_URL)

    assert failed.status_code == 422
    assert "set-cookie" not in failed.headers
    assert current.json() == created.json()
