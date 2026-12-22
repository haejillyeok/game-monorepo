"""개발용 웹과 통합 API를 실행하고 한쪽이 종료되면 함께 정리한다."""
import os
import signal
import subprocess
import tempfile
import time
from pathlib import Path

from dotenv import dotenv_values

from apps.api.config import Settings


def stop(signum, frame):
    raise SystemExit(128 + signum)


def build_game(directory: Path):
    settings = Settings()
    env = os.environ.copy()
    env.pop("GOROOT", None)
    binary = directory / "game"
    subprocess.run(["go", "build", "-o", binary, "."], cwd="apps/api/game", env=env, check=True)
    index = directory / "nouns.sqlite3"
    subprocess.run([
        ".venv/bin/python", "-c",
        "from pathlib import Path; from domains.word_chain.noun_index import build_index; "
        "import sys; build_index(Path(sys.argv[1]))", index,
    ], cwd="apps/api", check=True)
    env.update(
        GAME_DEV_RELOAD="1", API_HOST="127.0.0.1", API_PORT=str(settings.api_port), NOUN_INDEX=str(index),
        DB_BACKEND=settings.db_backend, GAME_SQLITE_PATH=str(settings.sqlite_path),
        JWT_SECRET=settings.jwt_secret.get_secret_value(),
    )
    if settings.db_backend == "d1":
        env.update(D1_ACCOUNT_ID=settings.d1_account_id, DATABASE_ID=settings.database_id,
                   D1_API_TOKEN=settings.d1_api_token.get_secret_value())
    return binary, env


def run():
    children = []
    web_port = os.getenv("PORT") or dotenv_values("apps/web/.env.local").get("PORT") or "3000"
    signal.signal(signal.SIGTERM, stop)
    with tempfile.TemporaryDirectory() as tmp:
        binary, env = build_game(Path(tmp))
        try:
            children.append(subprocess.Popen([binary], cwd="apps/api", env=env, start_new_session=True))
            children.append(subprocess.Popen(
                ["pnpm", "dev", "--port", web_port], cwd="apps/web", start_new_session=True,
            ))
            while True:
                for child in children:
                    if child.poll() is not None:
                        return child.returncode
                time.sleep(0.2)
        except KeyboardInterrupt:
            return 130
        finally:
            for child in children:
                try:
                    os.killpg(child.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
            for child in children:
                child.wait()


if __name__ == "__main__":
    raise SystemExit(run())
