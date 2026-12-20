import json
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


def test_history_migration_preserves_existing_room_and_runs_once(tmp_path):
    migrations = RUNNER.parents[2] / "db/migrations"
    path = tmp_path / "game.sqlite3"
    with closing(sqlite3.connect(path)) as db:
        db.executescript((migrations / "0001_initial.sql").read_text())
        db.execute("CREATE TABLE local_migrations (name TEXT PRIMARY KEY)")
        db.execute("INSERT INTO local_migrations VALUES ('0001_initial.sql')")
        db.execute("INSERT INTO rooms(id, name, status, write_id, version) VALUES ('r', '별관', 'waiting', 'w', 1)")
        db.commit()

    for _ in range(2):
        subprocess.run([sys.executable, RUNNER, "sqlite", path], check=True)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT name FROM local_migrations ORDER BY name").fetchall() == [
            (file.name,) for file in sorted(migrations.glob("*.sql"))
        ]
        assert db.execute("SELECT game_type, match_id, game_state, match_started_at FROM rooms").fetchone() == (
            "word_chain", None, None, None,
        )
        columns = {row[1] for row in db.execute("PRAGMA table_info(game_matches)")}
        assert "results" in columns and "user_id" not in columns
        assert not db.execute("SELECT 1 FROM sqlite_schema WHERE name='game_results'").fetchone()
        assert {row[2] for row in db.execute("PRAGMA foreign_key_list(game_matches)")} == {"rooms"}


def test_erd_matches_migrated_tables_and_foreign_keys(tmp_path):
    path = tmp_path / "game.sqlite3"
    subprocess.run([sys.executable, RUNNER, "sqlite", path], check=True)
    schema = json.loads((RUNNER.parents[2] / "db/erd/schema.json").read_text())
    edges = set()
    with closing(sqlite3.connect(path)) as db:
        tables = db.execute("""
            SELECT name FROM sqlite_schema
            WHERE type = 'table' AND name NOT LIKE 'sqlite_%' AND name <> 'local_migrations'
        """)
        assert {row[0] for row in tables} == {entity["id"] for entity in schema["entities"]}

        for entity in schema["entities"]:
            name = entity["id"]
            keys = db.execute("SELECT * FROM pragma_foreign_key_list(?)", (name,))
            references = {row[3]: f"{row[2]}.{row[4]}" for row in keys}
            edges.update((name, ref.split(".")[0]) for ref in references.values())
            columns = db.execute("SELECT * FROM pragma_table_info(?)", (name,))
            for attr, (_, field, kind, required, _, pk) in zip(entity["attributes"], columns, strict=True):
                assert attr["name"] == field
                assert attr["type"] == (kind if required or pk else f"{kind} NULL")
                assert ("pk" in attr.get("key", [])) == bool(pk)
                assert ("fk" in attr.get("key", [])) == (field in references)
                assert attr.get("references") == references.get(field)

    assert edges == {(edge["from"], edge["to"]) for edge in schema["relationships"]}
