"""Run both development servers until interrupted or either exits."""
import os
import signal
import subprocess
import time

from dotenv import dotenv_values

from apps.api.config import Settings


def stop(signum, frame):
    raise SystemExit(128 + signum)


def run():
    children = []
    web_port = os.getenv("PORT") or dotenv_values("apps/web/.env.local").get("PORT") or "3000"
    api_port = str(Settings().api_port)
    signal.signal(signal.SIGTERM, stop)
    try:
        for directory, command in [
            ("apps/web", ["pnpm", "dev", "--port", web_port]),
            ("apps/api", ["uv", "run", "--locked", "uvicorn", "main:app", "--reload",
                          "--port", api_port]),
        ]:
            children.append(subprocess.Popen(command, cwd=directory, start_new_session=True))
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
