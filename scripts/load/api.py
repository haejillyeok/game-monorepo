"""Docker 안에서만 로드하는 계측용 진입점."""
import asyncio
import json
import os
import time
from pathlib import Path

import httpx

if os.getenv("GAME_OWNER") == "go":
    from accounts import app
    from bootstrap import game_gateway

    if os.getenv("LOAD_HTTP") == "uncached":
        game_gateway.cached_request_line = game_gateway.request_line
    elif os.getenv("LOAD_HTTP") == "parse":
        game_gateway.EMPTY_REPLY = None
else:
    from main import app
from storage.async_batch import AsyncBatch

if not os.environ["CF_D1_BASE_URL"].startswith("http://host.docker.internal:"):
    raise RuntimeError("로컬 D1 주소만 허용합니다.")
AsyncBatch.url = os.environ["CF_D1_BASE_URL"] + "/batch"
AsyncBatch.headers = {"x-load-key": os.environ["LOAD_KEY"]}

send = httpx.Client.send


def local_send(self, request, **kwargs):
    if str(request.url) == "http://d1.internal/batch":
        request.url = httpx.URL(os.environ["CF_D1_BASE_URL"] + "/batch")
        request.headers["host"] = request.url.netloc.decode()
    if request.url.host != "host.docker.internal":
        raise RuntimeError("로컬 D1 주소만 허용합니다.")
    request.headers["x-load-key"] = os.environ["LOAD_KEY"]
    return send(self, request, **kwargs)


httpx.Client.send = local_send


def process_usage(pid):
    # proc의 14, 15번째 필드는 이 프로세스의 사용자 모드와 커널 모드 CPU 시간이다.
    root = Path("/proc") / str(pid)
    stats = (root / "stat").read_text().rsplit(")", 1)[1].split()
    cpu = sum(map(int, stats[11:13])) / os.sysconf("SC_CLK_TCK")
    if pid == os.getpid():
        cpu = time.process_time()
    status = (root / "status").read_text().splitlines()
    rss = next(int(line.split()[1]) for line in status if line.startswith("VmRSS:"))
    return {"cpu_s": cpu, "rss_mib": rss / 1024}


def resource_snapshot(group, cpu):
    processes = {"fastapi": process_usage(os.getpid())}
    if os.getenv("GAME_OWNER") == "go":
        processes["go"] = process_usage(os.getppid())
    return {
        "time": time.monotonic(),
        "cpu_max": (group / "cpu.max").read_text().strip(),
        "cpus": sorted(os.sched_getaffinity(0)),
        "periods": int(cpu["nr_periods"]),
        "throttled": int(cpu["nr_throttled"]),
        "throttled_usec": int(cpu["throttled_usec"]),
        "memory_mib": int((group / "memory.current").read_text()) / 1024**2,
        "processes": processes,
    }


class GameProfile:
    def __init__(self):
        self.directory = Path("/tmp/game-profiles")
        self.directory.mkdir(exist_ok=True)
        self.stage = 0

    async def start(self):
        self.reader, self.writer = await asyncio.open_unix_connection("/tmp/load-cpu.sock")
        self.stage += 1

    async def stop(self):
        try:
            self.writer.write_eof()
            data = await asyncio.wait_for(self.reader.read(), timeout=3)
            if not data:
                raise RuntimeError("Go CPU 표본이 없습니다.")
            (self.directory / f"game-{self.stage}.pprof").write_bytes(data)
        finally:
            self.writer.close()


profile = GameProfile() if os.getenv("GO_PROFILES") == "1" else None


@app.get("/metrics")
async def metrics(probe: str = "", resources: bool = False, calibrate: bool = False):
    group = Path("/sys/fs/cgroup")
    quota, period = map(int, (group / "cpu.max").read_text().split())
    limit = int((group / "memory.max").read_text())
    expected_cpu = float(os.environ["LOAD_VCPU"])
    expected_memory = int(os.environ["LOAD_MEMORY_MIB"]) * 1024**2
    if quota / period != expected_cpu or limit != expected_memory:
        raise RuntimeError("컨테이너 자원 제한을 확인하세요.")
    # 같은 컨테이너에서 실행하는 모든 프로세스의 사용량을 합산한다.
    cpu = dict(line.split() for line in (group / "cpu.stat").read_text().splitlines())
    result = int(cpu["usage_usec"]) / 1e6, int((group / "memory.peak").read_text()) / 1024**2
    if resources:
        snapshot = resource_snapshot(group, cpu)
        if calibrate:
            # 측정 종료 직후 같은 연산이 쓰는 CPU 시간으로 실행 속도 편차를 확인한다.
            start = time.thread_time_ns()
            sum(range(100_000))
            snapshot["calibration_us"] = (time.thread_time_ns() - start) / 1000
        result = (*result, snapshot)
    if os.getenv("LOAD_PROBE") == "1":
        import cpu_probe

        if probe == "start":
            if profile:
                await profile.start()
            cpu_probe.start()
        elif probe == "stop":
            summary = cpu_probe.stop()
            if profile:
                await profile.stop()
                timings = Path("/tmp/load-time.json")
                if timings.exists():
                    summary["go_ns"] = json.loads(timings.read_text())
            return *result, summary
    return result


@app.get("/metrics/rooms")
def remaining_rooms():
    from sqlalchemy import text
    from storage.database import get_engine

    with get_engine().connect() as db:
        return db.execute(text("""
            SELECT (SELECT count(*) FROM rooms WHERE deleted_at IS NULL) AS rooms,
                   (SELECT count(*) FROM room_members) AS members,
                   (SELECT count(*) FROM game_matches WHERE end_reason = 'completed') AS matches,
                   (SELECT count(*) FROM game_matches m, json_each(m.results) p
                    WHERE m.end_reason = 'completed' AND json_array_length(m.results) = 4
                      AND p.value ->> 'rank' IS NOT NULL) AS results
        """)).mappings().one()
