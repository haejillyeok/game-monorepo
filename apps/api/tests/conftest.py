import json
import sqlite3
import subprocess
import sys
from functools import partial
from pathlib import Path

import httpx
import pytest

from storage.database import get_engine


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
    monkeypatch.setenv("JWT_SECRET", "a" * 32)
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
