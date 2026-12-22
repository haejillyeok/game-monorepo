"""저장소 루트에서 apps/api/.venv/bin/python scripts/load/run.py 1 3 5"""
import argparse
import asyncio
import json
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
from game_load import series


PROFILES = {"lite": (0.0625, 256), "basic": (0.25, 1024)}


def limit_api(name, address, vcpu, period):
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

    limits = [f"--cpu-period={period}", f"--cpu-quota={int(period * vcpu)}"] if period else [f"--cpus={vcpu}"]
    subprocess.run(["docker", "update", *limits, name],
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
                return counts
            if elapsed >= 60:
                raise TimeoutError(f"정리되지 않은 객실과 참가자 {counts}")
            time.sleep(1)


def run(args):
    key = secrets.token_hex(24)
    name = "game-load-" + secrets.token_hex(5)
    with tempfile.TemporaryDirectory() as tmp:
        db = subprocess.Popen(
            ["node", HERE / "d1.mjs", str(args.delay)], cwd=tmp,
            stdout=subprocess.PIPE, text=True, env={**os.environ, "LOAD_KEY": key, "LOAD_TIMING": "1" if args.probe else ""},
        )
        try:
            port = int(db.stdout.readline())
            if args.probe:
                args.timing_url = f"http://127.0.0.1:{port}/timings"
                args.timing_key = key
            subprocess.run([
                "docker", "run", "--rm", "-d", "--name", name,
                *([f"--cpuset-cpus={args.cpu}"] if args.cpu is not None else []),
                *(["-e", "GAME_SINGLE_CPU=0"] if args.unpin else []),
                *(["-e", "OTEL_SERVICE_NAME=load"] if args.http == "telemetry" else []),
                *(["-e", f"LOAD_HTTP={args.http}"] if args.http else []),
                f"--memory={args.memory_mib}m", f"--memory-swap={args.memory_mib}m",
                "-e", f"LOAD_VCPU={args.vcpu}", "-e", f"LOAD_MEMORY_MIB={args.memory_mib}", "-p", "127.0.0.1::8000",
                "-v", f"{HERE}/api.py:/app/load_api.py:ro",
                *(["-v", f"{HERE}/cpu_probe.py:/app/cpu_probe.py:ro", "-e", "LOAD_PROBE=1"]
                  if args.probe else []),
                *(["-e", "GO_PROFILES=1"] if args.go_profiles else []),
                "-e", "DB_BACKEND=d1", "-e", "DATABASE_ID=database", "-e", "D1_ACCOUNT_ID=account",
                "-e", "D1_API_TOKEN=token", "-e", f"JWT_SECRET={secrets.token_hex(32)}",
                "-e", f"LOAD_KEY={key}", "-e", f"CF_D1_BASE_URL=http://host.docker.internal:{port}",
                args.image,
                *(["/app/.venv/bin/uvicorn", "load_api:app", "--host", "0.0.0.0",
                   "--port", "8000", "--no-access-log"] if args.legacy else []),
            ], check=True, stdout=subprocess.DEVNULL)
            try:
                address = subprocess.check_output(["docker", "port", name, "8000"], text=True).strip()
                limit_api(name, address, args.vcpu, args.period)
                stages = [n for n in args.rooms for _ in range(args.repeat)]
                for counts in ([stages] if args.ramp else [[n] for n in stages]):
                    asyncio.run(series("http://" + address, counts, args))
                if args.go_profiles:
                    args.go_profiles.mkdir(parents=True)
                    subprocess.run(["docker", "cp", f"{name}:/tmp/game-profiles/.", args.go_profiles], check=True)
                if args.check_cleanup:
                    counts = check_cleanup("http://" + address, sum(stages))
                    if args.audit:
                        args.audit.write_text(json.dumps(counts))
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
    parser.add_argument("--resources", action="store_true", help="준비와 진행의 CPU 제한, 메모리와 프로세스별 사용량 측정")
    parser.add_argument("--ramp", action="store_true", help="연결과 객실을 유지하고 재대결하며 객실 수를 늘린다")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--prepare-batch", type=int, default=5)
    parser.add_argument("--legacy", action="store_true", help="기존 FastAPI 전용 이미지로 측정")
    parser.add_argument("--probe", action="store_true", help="함수별 CPU 시간 계측")
    parser.add_argument("--go-profiles", type=Path, help="Go CPU 표본을 저장할 새 디렉터리")
    parser.add_argument("--check-cleanup", action="store_true")
    parser.add_argument("--audit", type=Path, help="정리 확인 결과를 JSON으로 저장")
    parser.add_argument("--unpin", action="store_true", help="두 프로세스의 단일 CPU 고정을 해제한다")
    parser.add_argument("--http", choices=["telemetry", "uncached", "parse"], help="HTTP 변경 한 가지를 해제한다")
    parser.add_argument("--period", type=int, help="CPU 할당량을 유지하고 주기만 변경한다 (μs)")
    parser.add_argument("--cpu", type=int, help="실험용 CPU 코어 지정")
    parser.add_argument("--image", default="game-load-local:bench")
    parser.add_argument("--profile", choices=PROFILES, default="lite")
    args = parser.parse_args()
    if args.audit:
        args.check_cleanup = True
    if args.ramp and args.rooms != sorted(args.rooms):
        parser.error("--ramp는 객실 수를 줄일 수 없습니다.")
    if args.go_profiles and (not args.probe or args.legacy):
        parser.error("--go-profiles는 계측용 Go 이미지와 --probe가 필요합니다.")
    args.vcpu, args.memory_mib = PROFILES[args.profile]
    if min(*args.rooms, args.repeat, args.prepare_batch) < 1 or min(args.delay, args.pause) < 0:
        parser.error("객실 수와 반복 횟수는 양수, 대기 시간은 0 이상이어야 합니다.")
    run(args)
