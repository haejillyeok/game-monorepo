"""전용 D1과 컨테이너에서 변경 전후를 교대로 측정한다. 첫 판은 워밍업으로 기록한다."""
import argparse
import csv
import json
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median, stdev

RUN = Path(__file__).with_name("run.py")
IMAGES = ["game-load-local:cpu-resume", "game-load-local:baseline-1222", "game-load-local:history"]
ROOMS = [5, 10, 15, 20, 22, 25, 30]


def execute(directory, block, cpu, image, stages, extra):
    path = directory / f"{block:02}-{cpu}"
    command = [sys.executable, str(RUN), "--resources", "--ramp", "--audit", str(path.with_suffix(".json")),
               "--image", image, "--cpu", str(cpu), *extra, *map(str, stages)]
    path.with_suffix(".args").write_text(json.dumps(command))
    with path.with_suffix(".jsonl").open("x") as data, path.with_suffix(".log").open("x") as log:
        subprocess.run(command, stdout=data, stderr=log, check=True)


def run(args):
    if min(args.repeat, args.lanes, args.blocks, *args.rooms) < 1 or args.rooms != sorted(args.rooms):
        raise ValueError("실행 수는 양수, 객실 수는 오름차순으로 지정하세요.")
    args.directory.mkdir(parents=True)
    (args.directory / "expected").write_text(str(args.blocks * args.lanes))
    stages = [min(5, min(args.rooms))] + [n for n in args.rooms for _ in range(args.repeat)]
    cases = [(image, []) for image in args.images]
    if args.diagnostics:
        current = IMAGES[-1]
        cases = [(current, []), (current, ["--http", "uncached"]), (current, ["--http", "telemetry"]),
                 (current, ["--http", "parse"]), (current, ["--period", "32000"]),
                 ("game-load-local:timer-1", [])]
    if args.blocks * args.lanes < len(cases):
        raise ValueError("모든 조건을 한 번 이상 측정하도록 실행 수를 늘리세요.")
    with ThreadPoolExecutor(max_workers=args.lanes) as pool:
        for block in range(args.blocks):
            tasks = []
            for cpu in range(args.lanes):
                # 두 번째 묶음은 반대 순서로 실행해 시간대와 CPU 배치 영향을 나눈다.
                size = len(cases)
                index = cpu + (block if (cpu // size) % 2 == 0 else -block)
                image, extra = cases[index % size]
                tasks.append(pool.submit(execute, args.directory, block, cpu, image, stages, extra))
            failed = []
            for task in tasks:
                try:
                    task.result()
                except subprocess.CalledProcessError as exc:
                    failed.append(exc.cmd[exc.cmd.index("--audit") + 1])
            if failed:
                print(f"{block + 1}차 실패 {failed}", file=sys.stderr, flush=True)
            else:
                print(f"{block + 1}차 측정 완료", flush=True)


def flatten(r):
    usage = r["play_usage"]
    values = {k: r[k] for k in ("started", "finished", "overlap_s", "http_count", "ws_count", "all_count",
                               "seconds", "submissions_per_s", "client_cpu_pct", "client_lag_p95", "client_lag_p99",
                               "host_load", "peak_mib")}
    if r.get("calibration_us") is not None:
        values["calibration_us"] = r["calibration_us"]
    prefixes = ["http", "ws", "all", "last_http"]
    if "last_all_p95" in r:
        prefixes.append("last_all")
    for prefix in prefixes:
        for p in (50, 95, 99):
            key = f"{prefix}_p{p}"
            values[key] = r[key]
    values.update({k: usage[k] for k in ("cpu_quota_pct", "periods", "throttled", "throttled_period_pct",
                                         "throttled_ms", "current_mib")})
    for name, process in usage["processes"].items():
        values[name + "_pct"] = process["cpu_quota_pct"]
        values[name + "_us"] = round(1000 * process["cpu_ms"] / r["http_count"], 2) if r["http_count"] else None
    values["completion_pct"] = 100 * r["finished"] / r["rooms"]
    values["error_pct"] = 100 * sum(r["errors"].values()) / r["rooms"]
    return values


def write(path, rows):
    with path.open("w", newline="") as f:
        # 이전 이미지와 Rust 이미지의 프로세스별 지표는 서로 다르다.
        fields = dict.fromkeys(key for row in rows for key in row)
        writer = csv.DictWriter(f, fieldnames=list(fields), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def summarize(directory):
    rows = []
    groups = defaultdict(list)
    conditions = set()
    issues = []
    expected = directory / "expected"
    if expected.exists() and len(list(directory.glob("*.jsonl"))) != int(expected.read_text()):
        raise ValueError("아직 모든 측정이 시작되지 않았습니다.")
    for path in sorted(directory.glob("*.jsonl")):
        command = json.loads(path.with_suffix(".args").read_text())
        image = command[command.index("--image") + 1]
        variant = image
        if "--period" in command:
            variant += "-period-" + command[command.index("--period") + 1]
        if "--http" in command:
            variant += "-" + command[command.index("--http") + 1]
        audit = path.with_suffix(".json")
        counts = json.loads(audit.read_text()) if audit.exists() else {}
        last_option = max(i for i, value in enumerate(command) if value.startswith("--"))
        stages = list(map(int, command[last_option + 2:]))
        lines = path.read_text().splitlines()
        if counts != dict(rooms=0, members=0, matches=sum(stages), results=sum(stages)*4) or len(lines) != len(stages):
            issues.append(path.name)
        period = int(command[command.index("--period") + 1]) if "--period" in command else 100000
        cpu = int(command[command.index("--cpu") + 1])
        for index, line in enumerate(lines):
            r = json.loads(line)
            if "probe" in r:
                raise ValueError("계측 회차는 별도로 집계하세요.")
            n = r["rooms"]
            if (index >= len(stages) or stages[index] != n or r["game"] != index + 1 or r["errors"]
                    or r["overlap_s"] <= 0 or r["finished"] != n or r["started"] != n
                    or any(r[k + "_count"] != 32 * n for k in ("http", "ws", "all"))):
                issues.append(f"{path.name} {index+1}회")
            conditions.add(tuple(r[k] for k in ("delay_ms", "pause", "prepare_batch", "memory_mib", "vcpu")))
            if (r["play_usage"]["cpu_max"] != f"{int(period * r['vcpu'])} {period}"
                    or r["play_usage"]["cpus"] != [cpu]):
                raise ValueError(f"{path} CPU 설정 불일치")
            values = flatten(r)
            warm = r["game"] == 1
            if not warm:
                groups[variant, r["rooms"]].append(values)
            rows.append(dict(run=path.stem, image=image, variant=variant, warmup=int(warm), game=r["game"], rooms=r["rooms"],
                             cpu_max=r["play_usage"]["cpu_max"], cpus=r["play_usage"]["cpus"],
                             errors=json.dumps(r["errors"], ensure_ascii=False), **values,
                             **{"final_" + k: counts.get(k) for k in ("rooms", "members", "matches", "results")}))
    if len(conditions) != 1:
        raise ValueError("측정 조건을 확인하세요.")
    write(directory / "trials.csv", rows)
    if issues:
        raise ValueError(f"실행 순서, 완주, 정리 또는 결과 저장을 확인하세요. {issues}")
    summary = []
    for (variant, n), trials in sorted(groups.items()):
        result = dict(variant=variant, rooms=n, trials=len(trials))
        latencies = [trial["all_p95"] for trial in trials]
        result["all_p95_le_500ms"] = sum(ms <= 500 for ms in latencies)
        result["all_p95_max"] = max(latencies)
        for field in trials[0]:
            samples = [t[field] for t in trials]
            if None in samples:
                raise ValueError("완료되지 않은 표본이 있습니다. trials.csv를 확인하세요.")
            result[field] = round(median(samples), 3)
            result[field + "_sd"] = round(stdev(samples), 3) if len(samples) > 1 else None
        summary.append(result)
    write(directory / "summary.csv", summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--images", nargs="+", default=[IMAGES[1], IMAGES[2], IMAGES[2], IMAGES[1]])
    parser.add_argument("--rooms", type=int, nargs="+", default=ROOMS)
    parser.add_argument("--lanes", type=int, default=1, help="각 컨테이너가 서로 다른 논리 CPU를 쓴다")
    parser.add_argument("--blocks", type=int, default=4)
    parser.add_argument("--repeat", type=int, default=5)
    parser.add_argument("--diagnostics", action="store_true", help="HTTP, CPU 주기와 D1 타이머를 하나씩 바꿔 측정한다")
    parser.add_argument("--summary-only", action="store_true")
    args = parser.parse_args()
    if not args.summary_only:
        run(args)
    summarize(args.directory)
