import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from bootstrap.users import get_user_repository
from domains.users.domain.user import User
from main import app
from storage.database import get_engine


@pytest.fixture(params=["sqlite", "d1"])
def engine(request, tmp_path, monkeypatch):
    path = tmp_path / "game.sqlite3"
    runner = Path(__file__).resolve().parents[3] / "infra/storage/migrate.py"
    subprocess.run([sys.executable, runner, "sqlite", path], check=True)
    monkeypatch.setenv("DB_BACKEND", request.param)
    if request.param == "sqlite":
        monkeypatch.setenv("GAME_SQLITE_PATH", str(path))
    else:
        monkeypatch.delenv("GAME_SQLITE_PATH", raising=False)
        monkeypatch.setenv("D1_ACCOUNT_ID", "account")
        monkeypatch.setenv("DATABASE_ID", "database")
        monkeypatch.setenv("D1_API_TOKEN", "token")

        def send(client, http_request, **kwargs):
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

        monkeypatch.setattr(httpx.Client, "send", send)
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
        session.execute(text("INSERT INTO users VALUES ('first', '민지')"))
        with pytest.raises(DBAPIError):
            session.execute(text("INSERT INTO users VALUES ('first', '민지')"))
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
        assert response.json() == {"id": "user-1", "display_name": "민지"}
        assert client.get("/api/v1/users/missing").status_code == 404
