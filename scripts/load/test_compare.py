import asyncio
import csv
import json
from pathlib import Path

import pytest

from scripts.game_load import receive_all
from scripts.load.compare import summarize


def test_last_socket_can_arrive_before_http():
    async def scenario():
        queues = [asyncio.Queue() for _ in range(4)]
        state = {"players": [{"score": 0, "rank": 1}] * 4, "words": [], "turn": 0}
        for queue, at in zip(queues, (2, 5, 1, 3)):
            queue.put_nowait((at, {"game": {"match_id": "test", "state": state}}))
        _, scores, last = await receive_all(queues, 0)
        assert scores == [0] * 4
        assert last == 5

    asyncio.run(scenario())


def test_summary_keeps_every_run_and_requires_audit(tmp_path: Path):
    prefix = tmp_path / "00-0"
    prefix.with_suffix(".args").write_text(json.dumps(["--image", "example", "--cpu", "0", "5", "5", "5"]))
    # 1회차는 워밍업이고 2회차와 3회차는 편차가 커도 모두 남긴다.
    samples = []
    for game, p95 in enumerate([2000, 10, 990], 1):
        row = dict(game=game, rooms=5, vcpu=.0625, memory_mib=256, pause=.25, prepare_batch=5, delay_ms=10,
                   started=5, finished=5, errors={}, overlap_s=8, http_count=160, ws_count=160, all_count=160,
                   seconds=10, submissions_per_s=16, client_cpu_pct=5, client_lag_p95=1, client_lag_p99=2,
                   host_load=1, peak_mib=90)
        row["play_usage"] = dict(cpu_max="6250 100000", cpus=[0], cpu_quota_pct=80, periods=100, throttled=42,
                                 throttled_period_pct=42, throttled_ms=1500, current_mib=80,
                                 processes={k: dict(cpu_quota_pct=40, cpu_ms=250) for k in ("go", "fastapi")})
        for key in ("http", "ws", "all", "last_http"):
            row.update({f"{key}_p{p}": p95 for p in (50, 95, 99)})
        samples.append(json.dumps(row))
    prefix.with_suffix(".jsonl").write_text("\n".join(samples))

    with pytest.raises(ValueError, match="결과 저장"):
        summarize(tmp_path)
    assert not (tmp_path / "summary.csv").exists()
    prefix.with_suffix(".json").write_text(json.dumps(dict(rooms=0, members=0, matches=15, results=60)))
    summarize(tmp_path)
    with (tmp_path / "trials.csv").open() as f:
        assert [r["http_p95"] for r in csv.DictReader(f)] == ["2000", "10", "990"]
    with (tmp_path / "summary.csv").open() as f:
        result, = csv.DictReader(f)
    assert float(result["http_p95"]) == 500
    assert float(result["http_p95_sd"]) == pytest.approx(692.965)
    assert float(result["go_us"]) == 1562.5
