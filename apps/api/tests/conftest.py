import json
import sqlite3
import subprocess
import sys
from functools import partial
from pathlib import Path

import httpx
import pytest

from storage.async_batch import AsyncBatch
from storage.batch import BatchUncertain
from storage.database import get_engine


def send_d1(path, http_request, **kwargs):
    payload = json.loads(http_request.content)
    if str(http_request.url) == "http://d1.internal/batch":
        assert payload["database"] == "database"
        statements = payload["batch"]
        if "sharedSql" in payload:
            assert payload["individual"] is True
            statements = [{"sql": payload["sharedSql"], "params": params} for params in statements]
        try:
            with sqlite3.connect(path) as db:
                db.execute("PRAGMA foreign_keys = ON")
                rows = [
                    db.execute(item["sql"], item["params"]).fetchall()
                    for item in statements
                ]
        except sqlite3.Error:
            return httpx.Response(500, request=http_request)
        if payload.get("individual") is True:
            result = {"results": [bool(row) for row in rows], "sharedSql": True}
            return httpx.Response(200, request=http_request, json=result)
        return httpx.Response(200, request=http_request, json={"written": bool(rows[0])})

    assert http_request.url.path.endswith("/accounts/account/d1/database/database/raw")
    assert http_request.headers["Authorization"] == "Bearer token"

    with sqlite3.connect(path) as db:
        db.execute("PRAGMA foreign_keys = ON")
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
    monkeypatch.setenv("JWT_SECRET", "a" * 32)
    monkeypatch.setenv("DB_BACKEND", request.param)

    if request.param == "sqlite":
        monkeypatch.setenv("GAME_SQLITE_PATH", str(path))
    else:
        monkeypatch.delenv("GAME_SQLITE_PATH", raising=False)
        monkeypatch.setenv("D1_ACCOUNT_ID", "account")
        monkeypatch.setenv("DATABASE_ID", "database")
        monkeypatch.setenv("D1_API_TOKEN", "token")

        async def post(self, payload):
            request = httpx.Request("POST", self.url, json=payload)
            response = send_d1(path, request)
            if response.status_code != 200:
                raise BatchUncertain()
            return response.json()

        monkeypatch.setattr(AsyncBatch, "post", post)
        monkeypatch.setattr(httpx.Client, "send", staticmethod(partial(send_d1, path)))

    engine = get_engine()
    try:
        yield engine
    finally:
        engine.dispose()
        get_engine.cache_clear()


@pytest.fixture
def orphan_member(tmp_path):
    # 외래 키 검사 도입 전에 손상된 DB를 재현한다.
    def insert(room_id, user_id):
        with sqlite3.connect(tmp_path / "game.sqlite3") as db:
            db.execute("PRAGMA foreign_keys = OFF")
            db.execute(
                "INSERT INTO room_members (room_id, user_id, position, is_ready) VALUES (?, ?, 1, 0)",
                (room_id, user_id),
            )

    return insert
