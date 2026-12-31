"""같은 사양에서 객실 수별로 측정한 모든 회차의 P95를 그린다."""
import argparse
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import median


def read_trials(files):
    groups = defaultdict(list)
    settings = set()
    for path in files:
        for line in path.read_text().splitlines():
            row = json.loads(line)
            n = row["rooms"]
            if (row["errors"] or row["overlap_s"] <= 0 or row["started"] != n or row["finished"] != n
                    or any(row[key + "_count"] != n * 32 for key in ("http", "all"))):
                raise ValueError(f"{path}의 {n}개 객실에서 미완주 또는 누락된 제출이 있습니다.")
            settings.add(tuple(row[k] for k in ("vcpu", "memory_mib", "delay_ms", "pause", "prepare_batch")))
            groups[n].append(row)
    if len(settings) != 1:
        raise ValueError("같은 CPU, 메모리, DB 지연, 제출 간격, 준비 단위로 측정한 결과를 지정하세요.")
    return dict(sorted(groups.items()))


def chart(groups):
    peak = max(500, max(row["all_p95"] for rows in groups.values() for row in rows))
    step = 100 * math.ceil(peak / 800)
    ceiling = step * math.ceil((peak + 40) / step)
    scale = 900 / max(groups)

    def y(ms):
        return round(440 - 320 * ms / ceiling, 1)

    parts = ['''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1060 530" role="img" aria-labelledby="title desc">
<title id="title">동시 객실 수에 따른 단어 제출과 전원 수신 지연</title>
<desc id="desc">점은 개별 회차의 P95, 선은 객실 수별 P95 중앙값이다. 주황색 점선은 500ms 기준이다.</desc>
<rect width="1060" height="530" rx="16" fill="#f8fafc"/>
<g font-family="system-ui,sans-serif" fill="#334155" font-size="15">
<text x="40" y="45" font-size="23" font-weight="700">동시 객실 수와 응답 시간</text>
<text x="40" y="76">점은 각 회차의 P95, 선은 회차별 P95의 중앙값</text>
<text x="40" y="106" font-weight="600">ms</text>''']
    for value in range(0, ceiling + 1, step):
        parts.append(f'<path d="M80 {y(value)}h900" stroke="#d9e2ed"/>')
        parts.append(f'<text x="68" y="{y(value)+5}" text-anchor="end">{value}</text>')
    parts.append(f'<path d="M80 {y(500)}h900" stroke="#c2410c" stroke-dasharray="6 5" stroke-width="2"/>')
    parts.append(f'<text x="992" y="{y(500)+5}" fill="#c2410c">500</text>')
    for n in groups:
        parts.append(f'<text x="{80+n*scale}" y="470" text-anchor="middle">{n}</text>')
    parts.append('<text x="530" y="508" text-anchor="middle">동시 진행 객실 수</text>')
    for col, (key, label, color) in enumerate([
        ("http_p95", "제출 응답", "#1862c6"), ("all_p95", "네 명 전원 수신", "#087660"),
    ]):
        left = 640 + col * 168
        parts.append(f'<path d="M{left} 56h30" stroke="{color}" stroke-width="4"/>')
        parts.append(f'<text x="{left+40}" y="61" fill="{color}" font-weight="700">{label}</text>')
        points = []
        for n, rows in groups.items():
            x = round(80 + n * scale, 1)
            values = [row[key] for row in rows]
            points.append(f"{x},{y(median(values))}")
            for ms in values:
                parts.append(f'<circle cx="{x}" cy="{y(ms)}" r="5" stroke="{color}" fill="white" stroke-width="2">'
                             f'<title>{n}개 객실 {label} P95 {ms}ms</title></circle>')
        parts.append(f'<polyline points="{" ".join(points)}" stroke="{color}" stroke-width="2.5" fill="none"/>')
    return "\n".join(parts + ["</g></svg>\n"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--svg", type=Path)
    args = parser.parse_args()
    groups = read_trials(args.files)
    resources = all("play_usage" in row for rows in groups.values() for row in rows)
    columns = ["객실", "동시 접속", "회차", "제출 P95 중앙값 (ms)", "전원 수신 P95 중앙값 (ms)", "전원 수신 P95 범위 (ms)"]
    if resources:
        columns.extend(["CPU 사용률 (%)", "메모리 사용률 (%)"])
    print("| " + " | ".join(columns) + " |")
    print("|" + " ---: |" * len(columns))
    for n, rows in groups.items():
        http = [r["http_p95"] for r in rows]
        received = [r["all_p95"] for r in rows]
        spread = f"{min(received)}~{max(received)}" if len(rows) > 1 else "단일 측정"
        cells = [str(n), str(4 * n), str(len(rows)), f"{median(http):.1f}", f"{median(received):.1f}", spread]
        if resources:
            for key in ("cpu_quota_pct", "memory_pct"):
                values = [r["play_usage"][key] for r in rows]
                low, high = f"{min(values):.1f}", f"{max(values):.1f}"
                cells.append(low if low == high else f"{low}~{high}")
        print("| " + " | ".join(cells) + " |")
    if args.svg:
        args.svg.write_text(chart(groups))
