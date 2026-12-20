"""저장소 루트에서 apps/api/.venv/bin/python scripts/load/run.py 1 3 5"""
import argparse
import asyncio
import os
import secrets
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from game_load import trial


PROFILES = {"lite": (0.0625, 256), "basic": (0.25, 1024)}


def limit_api(name, address, vcpu):
    # 기동 시간은 측정에서 제외하고 첫 게스트를 만들기 전에 제한을 적용한다.
    with httpx.Client(trust_env=False) as client:
        for _ in range(120):
            try:
                client.get("http://" + address + "/api/v1/health").raise_for_status()
                break
            except httpx.TransportError:
                time.sleep(0.5)
        else:
            raise TimeoutError("API 기동 실패")

    subprocess.run(["docker", "update", f"--cpus={vcpu}", name],
                   check=True, stdout=subprocess.DEVNULL)


def check_cleanup(base: str, matches: int):
    # 마지막 소켓이 닫힌 뒤 재접속 유예가 끝나면 D1의 실제 레코드를 확인한다.
    started = time.monotonic()
    time.sleep(10)
    with httpx.Client(base_url=base, trust_env=False, timeout=12) as client:
        while True:
            counts = client.get("/metrics/rooms").raise_for_status().json()
            elapsed = time.monotonic() - started
            if counts["rooms"] == counts["members"] == 0:
                if counts["matches"] != matches or counts["results"] != matches * 4:
                    raise ValueError(f"{matches}판의 결과가 모두 저장되지 않았습니다. {counts}")
                print(f"객실 정리와 결과 저장 확인 {elapsed:.2f}s {counts}", file=sys.stderr)
                return
            if elapsed >= 60:
                raise TimeoutError(f"정리되지 않은 객실과 참가자 {counts}")
            time.sleep(1)


def run(args):
    key = secrets.token_hex(24)
    name = "game-load-" + secrets.token_hex(5)
    with tempfile.TemporaryDirectory() as tmp:
        db = subprocess.Popen(
            ["node", HERE / "d1.mjs", str(args.delay)], cwd=tmp,
            stdout=subprocess.PIPE, text=True, env={**os.environ, "LOAD_KEY": key},
        )
        try:
            port = int(db.stdout.readline())
            subprocess.run([
                "docker", "run", "--rm", "-d", "--name", name,
                *([f"--cpuset-cpus={args.cpu}"] if args.cpu is not None else []),
                f"--memory={args.memory_mib}m", f"--memory-swap={args.memory_mib}m",
                "-e", f"LOAD_VCPU={args.vcpu}", "-e", f"LOAD_MEMORY_MIB={args.memory_mib}", "-p", "127.0.0.1::8000",
                "-v", f"{HERE}/api.py:/app/load_api.py:ro",
                *(["-v", f"{HERE}/cpu_probe.py:/app/cpu_probe.py:ro", "-e", "LOAD_PROBE=1"]
                  if args.probe else []),
                "-e", "DB_BACKEND=d1", "-e", "DATABASE_ID=database", "-e", "D1_ACCOUNT_ID=account",
                "-e", "D1_API_TOKEN=token", "-e", f"JWT_SECRET={secrets.token_hex(32)}",
                "-e", f"LOAD_KEY={key}", "-e", f"CF_D1_BASE_URL=http://host.docker.internal:{port}",
                args.image, "/app/.venv/bin/uvicorn", "load_api:app",
                "--host", "0.0.0.0", "--port", "8000", "--no-access-log",
            ], check=True, stdout=subprocess.DEVNULL)
            try:
                address = subprocess.check_output(["docker", "port", name, "8000"], text=True).strip()
                limit_api(name, address, args.vcpu)
                for n in args.rooms:
                    for _ in range(args.repeat):
                        asyncio.run(trial("http://" + address, n, args))
                if args.check_cleanup:
                    check_cleanup("http://" + address, sum(args.rooms) * args.repeat)
            except Exception:
                subprocess.run(["docker", "logs", "--tail", "30", name], stdout=sys.stderr)
                raise
            finally:
                subprocess.run(["docker", "stop", name], stdout=subprocess.DEVNULL)
        finally:
            db.terminate()
            db.wait(timeout=10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rooms", type=int, nargs="+")
    parser.add_argument("--delay", type=float, default=10)
    parser.add_argument("--pause", type=float, default=0.25)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--prepare-batch", type=int, default=5)
    parser.add_argument("--probe", action="store_true", help="함수별 CPU 시간 계측")
    parser.add_argument("--check-cleanup", action="store_true")
    parser.add_argument("--cpu", type=int, help="실험용 CPU 코어 지정")
    parser.add_argument("--image", default="game-load-local:bench")
    parser.add_argument("--profile", choices=PROFILES, default="lite")
    args = parser.parse_args()
    args.vcpu, args.memory_mib = PROFILES[args.profile]
    if min(*args.rooms, args.repeat, args.prepare_batch) < 1 or min(args.delay, args.pause) < 0:
        parser.error("객실 수와 반복 횟수는 양수, 대기 시간은 0 이상이어야 합니다.")
    run(args)
