"""Run both development servers until interrupted or either exits."""
import os
import signal
import subprocess
import time


def stop(signum, frame):
    raise SystemExit(128 + signum)


def run():
    children = []
    signal.signal(signal.SIGTERM, stop)
    try:
        for directory, command in [
            ("apps/web", ["pnpm", "dev"]),
            ("apps/api", ["uv", "run", "--locked", "uvicorn", "main:app", "--reload",
                          "--port", os.environ.get("API_PORT", "8000")]),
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
