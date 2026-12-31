import asyncio
import csv
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from scripts.game_load import receive_all
from scripts.load.compare import summarize, write
from scripts.load.plot_trials import capacity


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
    # 예열을 제외하고 500ms와 정확히 같은 회차도 통과로 센다.
    samples = []
    for game, (http, all_p95) in enumerate([(2000, 2000), (10, 500), (490, 990)], 1):
        row = dict(game=game, rooms=5, vcpu=.0625, memory_mib=256, pause=.25, prepare_batch=5, delay_ms=10,
                   started=5, finished=5, errors={}, overlap_s=8, http_count=160, ws_count=160, all_count=160,
                   seconds=10, submissions_per_s=16, client_cpu_pct=5, client_lag_p95=1, client_lag_p99=2,
                   host_load=1, peak_mib=90)
        row["play_usage"] = dict(cpu_max="6250 100000", cpus=[0], cpu_quota_pct=80, periods=100, throttled=42,
                                 throttled_period_pct=42, throttled_ms=1500, current_mib=80,
                                 processes={k: dict(cpu_quota_pct=40, cpu_ms=250) for k in ("go", "fastapi")})
        for key in ("http", "ws", "all", "last_http"):
            p95 = all_p95 if key == "all" else http
            row.update({f"{key}_p{p}": p95 for p in (50, 95, 99)})
        samples.append(json.dumps(row))
    prefix.with_suffix(".jsonl").write_text("\n".join(samples))

    with pytest.raises(ValueError, match="결과 저장"):
        summarize(tmp_path)
    assert not (tmp_path / "summary.csv").exists()
    prefix.with_suffix(".json").write_text(json.dumps(dict(rooms=0, members=0, matches=15, results=60)))
    summarize(tmp_path)
    with (tmp_path / "trials.csv").open() as f:
        assert [r["all_p95"] for r in csv.DictReader(f)] == ["2000", "500", "990"]
    with (tmp_path / "summary.csv").open() as f:
        result, = csv.DictReader(f)
    assert float(result["http_p95"]) == 250
    assert float(result["http_p95_sd"]) == pytest.approx(339.411)
    assert float(result["all_p95"]) == 745
    assert float(result["all_p95_sd"]) == pytest.approx(346.482)
    assert int(result["all_p95_le_500ms"]) == 1
    assert float(result["all_p95_max"]) == 990
    assert float(result["go_us"]) == 1562.5


def test_capacity_joins_distinct_room_counts_for_one_image(tmp_path):
    low, high = tmp_path / "low.csv", tmp_path / "high.csv"
    stats = dict(trials=10, all_p95=300, cpu_quota_pct=90)
    write(low, [dict(variant="rust", rooms=5, all_p95_le_500ms=10, all_p95_max=500, **stats)])
    write(high, [dict(variant="rust", rooms=40, all_p95_le_500ms=9, all_p95_max=600, **stats)])
    capacity([high, low], tmp_path)
    labels = list(ET.parse(tmp_path / "capacity.svg").getroot().itertext())
    assert labels.index("10/10") < labels.index("9/10")

    with pytest.raises(ValueError):
        capacity([low, low], tmp_path)
    write(high, [dict(variant="previous", rooms=40)])
    with pytest.raises(ValueError):
        capacity([low, high], tmp_path)


def test_comparing_rust_with_older_images_preserves_both_metrics(tmp_path):
    path = tmp_path / "trials.csv"
    write(path, [{"rooms": 10, "go_us": 50}, {"rooms": 10, "rust_us": 60}])
    with path.open() as file:
        old, new = csv.DictReader(file)
    assert old["go_us"] == "50" and old["rust_us"] == ""
    assert new["rust_us"] == "60" and new["go_us"] == ""
