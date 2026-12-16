"""Apply db/migrations to the selected database."""
import argparse
import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory


CHECK_SQL = Path(__file__).with_name("check.sql").read_text(encoding="utf-8")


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
        try:
            db.execute(CHECK_SQL)
        except sqlite3.OperationalError as exc:
            raise SystemExit(
                f"로컬 DB가 현재 스키마와 다릅니다 ({exc}). "
                "개발 서버를 종료하고 make reset-local-db로 백업 후 초기화하세요."
            ) from exc
        db.execute("COMMIT")


def reset_local(database: Path, directory: Path) -> None:
    if not database.exists():
        migrate(database, directory)
        return
    with TemporaryDirectory() as work, closing(sqlite3.connect(database)) as current:
        if not current.execute(
            "SELECT 1 FROM sqlite_schema WHERE type='table' AND name='local_migrations'"
        ).fetchone():
            raise SystemExit("로컬 마이그레이션 이력이 없어 초기화를 중단했습니다.")
        fresh = Path(work) / "fresh.sqlite3"
        migrate(fresh, directory)
        with NamedTemporaryFile(dir=database.parent, prefix=database.name + ".",
                                suffix=".bak", delete=False) as backup:
            backup_path = Path(backup.name)
        with closing(sqlite3.connect(backup_path)) as saved:
            current.backup(saved)
        print(f"기존 DB 백업 위치 {backup_path}")
        with closing(sqlite3.connect(fresh)) as replacement:
            replacement.backup(current)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    targets = parser.add_subparsers(dest="target", required=True)
    local = targets.add_parser("sqlite")
    local.add_argument("database", type=Path, nargs="?")
    local.add_argument("--reset", action="store_true")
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
        action = reset_local if args.reset else migrate
        action(database, root / "db/migrations")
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
            wrangler = ["pnpm", "--dir", "apps/web", "exec", "wrangler", "d1"]
            options = ["DB", "--" + args.location, "--config", file.name]
            subprocess.run([*wrangler, "migrations", "apply", *options], cwd=root, check=True)
            subprocess.run([*wrangler, "execute", *options, "--command", CHECK_SQL],
                           cwd=root, check=True)
