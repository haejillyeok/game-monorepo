"""Docker 안에서만 로드하는 계측용 진입점."""
import os
import time
from pathlib import Path

import httpx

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


@app.get("/metrics")
async def metrics(probe: str = ""):
    group = Path("/sys/fs/cgroup")
    quota, period = map(int, (group / "cpu.max").read_text().split())
    limit = int((group / "memory.max").read_text())
    expected_cpu = float(os.environ["LOAD_VCPU"])
    expected_memory = int(os.environ["LOAD_MEMORY_MIB"]) * 1024**2
    if quota / period != expected_cpu or limit != expected_memory:
        raise RuntimeError("컨테이너 자원 제한을 확인하세요.")
    result = time.process_time(), int((group / "memory.peak").read_text()) / 1024**2
    if os.getenv("LOAD_PROBE") == "1":
        import cpu_probe

        if probe == "start":
            cpu_probe.start()
        elif probe == "stop":
            return *result, cpu_probe.stop()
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
