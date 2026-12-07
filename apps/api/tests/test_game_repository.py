import json
import sqlite3
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from storage import d1
from storage.dependencies import GameRepositoryDependency, get_game_repository
from storage.games import CompletedGame


def test_game_repository(monkeypatch):
    # 실제 마이그레이션과 SQL을 실행하고 D1 HTTP 경계만 대체한다.
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    migration = Path(__file__).resolve().parents[3] / "db/migrations/0001_completed_games.sql"
    db.executescript(migration.read_text())
    monkeypatch.setenv("D1_ACCOUNT_ID", "account")
    monkeypatch.setenv("DATABASE_ID", "database")
    monkeypatch.setenv("D1_API_TOKEN", "token")

    def send(request, timeout):
        assert request.full_url.endswith("/accounts/account/d1/database/database/query")
        assert request.get_header("Authorization") == "Bearer token"
        stmt = json.loads(request.data)
        rows = db.execute(stmt["sql"], stmt["params"]).fetchall()
        result = {"success": True, "results": [dict(row) for row in rows]}
        return BytesIO(json.dumps({"success": True, "result": [result]}).encode())

    monkeypatch.setattr(d1, "urlopen", send)
    repo = get_game_repository()
    game = CompletedGame("room's game", datetime.now(UTC))
    assert repo.find_by_id(game.id) is None
    repo.save(game)
    repo.save(game)
    assert repo.find_by_id(game.id) == game
    assert db.execute("SELECT COUNT(*) FROM completed_games").fetchone()[0] == 1
    db.close()


def test_fastapi_can_replace_repository():
    class MemoryRepository:
        def find_by_id(self, game_id):
            return None

    app = FastAPI()

    @app.get("/test")
    def lookup(repo: GameRepositoryDependency):
        return repo.find_by_id("missing")

    app.dependency_overrides[get_game_repository] = MemoryRepository
    response = TestClient(app).get("/test")
    assert response.status_code == 200
    assert response.json() is None
