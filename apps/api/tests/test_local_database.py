import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path


RUNNER = Path(__file__).resolve().parents[3] / "infra/db/migrate.py"


def test_old_schema_requires_explicit_reset_and_preserves_backup(tmp_path):
    path = tmp_path / "game.sqlite3"
    command = [sys.executable, RUNNER, "sqlite", path]
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
            CREATE TABLE local_migrations (name TEXT PRIMARY KEY);
            INSERT INTO local_migrations VALUES ('0001_initial.sql');
            CREATE TABLE rooms (id TEXT PRIMARY KEY, members TEXT);
            INSERT INTO rooms VALUES ('r', '[10000000]');
        """)

    result = subprocess.run(command, capture_output=True, text=True)
    assert result.returncode != 0
    assert "make reset-local-db" in result.stderr
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT members FROM rooms").fetchone() == ("[10000000]",)

    subprocess.run([*command, "--reset"], check=True)
    subprocess.run(command, check=True)
    backup, = tmp_path.glob("*.bak")
    with closing(sqlite3.connect(backup)) as db:
        assert db.execute("SELECT members FROM rooms").fetchone() == ("[10000000]",)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT count(*) FROM room_members").fetchone() == (0,)


def test_reset_refuses_unknown_database(tmp_path):
    path = tmp_path / "other.sqlite3"
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE other (id INTEGER)")
    result = subprocess.run([sys.executable, RUNNER, "sqlite", path, "--reset"])
    assert result.returncode != 0
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT count(*) FROM other").fetchone() == (0,)
