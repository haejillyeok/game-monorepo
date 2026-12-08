"""Apply db/migrations to the selected database."""
import argparse
import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile


def migrate(database: Path, directory: Path) -> None:
    database.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database, autocommit=True)) as db:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS local_migrations (name TEXT PRIMARY KEY)")
        applied = {row[0] for row in db.execute("SELECT name FROM local_migrations")}
        for script in sorted(directory.iterdir()):
            if script.suffix == ".sql" and script.name not in applied:
                db.executescript(script.read_text(encoding="utf-8"))
                db.execute("INSERT INTO local_migrations VALUES (?)", (script.name,))
        db.execute("COMMIT")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    targets = parser.add_subparsers(dest="target", required=True)
    targets.add_parser("sqlite").add_argument("database", type=Path, nargs="?")
    targets.add_parser("d1").add_argument("location", choices=("local", "remote"))
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    if args.target == "sqlite":
        database = args.database
        if database is None:
            if not __package__:
                sys.path.insert(0, str(root))
            from apps.api.config import Settings

            database = Settings().sqlite_path
        migrate(database, root / "db/migrations")
    else:
        database_id = os.getenv("DATABASE_ID")
        if not database_id:
            parser.error("DATABASE_ID가 필요합니다.")
        config = {
            "name": "game-db-migrations",
            "d1_databases": [{
                "binding": "DB",
                "database_id": database_id,
                "migrations_dir": "../../db/migrations",
            }],
        }
        # 설정 파일 위치를 기준으로 Wrangler가 SQL과 로컬 D1 상태를 찾는다.
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=Path(__file__).resolve().parent,
            prefix=".wrangler-db-", suffix=".json", delete_on_close=False,
        ) as file:
            json.dump(config, file)
            file.close()
            subprocess.run([
                "pnpm", "--dir", "apps/web", "exec", "wrangler", "d1", "migrations", "apply",
                "DB", "--" + args.location, "--config", file.name,
            ], cwd=root, check=True)
