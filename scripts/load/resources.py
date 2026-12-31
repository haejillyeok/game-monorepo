"""한 번의 --resources 실행에서 응답 시간과 같은 구간의 사용률을 함께 표시한다."""
import argparse
from pathlib import Path

from summary import read_trials


def chart(rows):
    height = 155 + 46 * len(rows)
    latency_limit = max(500, max(row["all_p95"] for row in rows))
    parts = [f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1130 {height}" role="img" aria-labelledby="title description">
<title id="title">동시 객실 수에 따른 지연과 자원 사용률</title>
<desc id="description">단어 제출 후 네 명이 모두 받기까지 걸린 시간과 컨테이너 CPU, 메모리, 처리량을 같은 구간에 측정했다.</desc>
<style>text{{font:16px system-ui,sans-serif;fill:#1e344d;font-variant-numeric:tabular-nums}} .head{{font-weight:650}} .row:hover .bg{{fill:#eef6ff}}</style>
<rect width="1130" height="{height}" fill="#f8fafc" rx="16"/>
<text x="30" y="42" style="font-size:23px;font-weight:750">게임 진행 중 응답 시간과 자원 사용률</text>
<text x="1100" y="41" text-anchor="end">4인 객실 / 8라운드 / 회차별 실측</text>''']
    for x, title in [(30, "객실"), (121, "전원 수신 P95"), (393, "CPU 할당량 사용"), (595, "CPU 제한 주기"), (793, "메모리 사용"), (995, "초당 제출")]:
        parts.append(f'<text class="head" x="{x}" y="88">{title}</text>')
    for i, row in enumerate(rows):
        usage = row["play_usage"]
        y = 123 + i * 46
        parts.append(f'<g class="row"><rect x="16" y="{y-22}" width="1098" height="44" rx="5" fill="white" class="bg"/>')
        parts.append(f'<text x="62" y="{y+5}" text-anchor="end" class="head">{row["rooms"]}</text>')
        for x, length, value, limit, color, unit in [
            (121, 152, row["all_p95"], latency_limit, "#0866b3", "ms"),
            (393, 98, usage["cpu_quota_pct"], 100, "#0b8069", "%"),
            (595, 98, usage["throttled_period_pct"], 100, "#cf681d", "%"),
            (793, 98, usage["memory_pct"], 100, "#6955bb", "%"),
        ]:
            size = round(length * min(value / limit, 1), 1)
            parts.append(f'<rect x="{x}" y="{y-6}" width="{length}" height="12" rx="4" fill="#e9eef6"/>')
            parts.append(f'<rect x="{x}" y="{y-6}" width="{size}" height="12" rx="4" fill="{color}"/>')
            parts.append(f'<text x="{x+length+10}" y="{y+5}">{value:.1f}{unit}</text>')
        threshold = round(121 + 152 * 500 / latency_limit, 1)
        parts.append(f'<path d="M{threshold} {y-10}v20" stroke="#c2410c" stroke-width="2"/>')
        parts.append(f'<text x="1068" y="{y+5}" text-anchor="end">{row["submissions_per_s"]:.1f}</text></g>')
    parts.append(f'<text x="30" y="{height-15}" style="font-size:14px">세로선은 500ms 기준입니다. CPU 제한 주기는 할당량을 소진해 실행이 제한된 주기의 비율이며 메모리는 판 종료 직후의 값입니다.</text>')
    return "\n".join(parts + ["</svg>\n"])


def response_table(rows):
    print("| 객실 | 제출 P95 (ms) | 전원 P50 (ms) | 전원 P95 (ms) | 전원 P99 (ms) | CPU 할당량 사용 | CPU 제한 주기 | 메모리 사용 | 초당 제출 |")
    print("| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for row in rows:
        play = row["play_usage"]
        print(f'| {row["rooms"]} | {row["http_p95"]:.1f} | {row["all_p50"]:.1f} | {row["all_p95"]:.1f} '
              f'| {row["all_p99"]:.1f} | {play["cpu_quota_pct"]:.1f}% | {play["throttled_period_pct"]:.1f}% '
              f'| {play["memory_pct"]:.1f}% | {row["submissions_per_s"]:.1f} |')


def process_table(rows):
    print("| 객실 | 준비 중 CPU 사용률 | 준비 CPU 시간 (Go / FastAPI, ms) | 진행 CPU 시간 (Go / FastAPI, ms) | 종료 직후 RSS (Go / FastAPI, MiB) | 컨테이너 메모리 (현재 / 누적 최대, MiB) |")
    print("| ---: | ---: | ---: | ---: | ---: | ---: |")
    for row in rows:
        prep, play = row["prepare_usage"], row["play_usage"]

        def pair(phase, key):
            return " / ".join(f'{phase["processes"][name][key]:.1f}' for name in ("go", "fastapi"))

        print(f'| {row["rooms"]} | {prep["cpu_quota_pct"]:.1f}% | {pair(prep, "cpu_ms")} | {pair(play, "cpu_ms")} '
              f'| {pair(play, "rss_mib")} | {play["current_mib"]:.1f} / {row["peak_mib"]:.1f} |')


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--svg", type=Path)
    args = parser.parse_args()
    trials = read_trials([args.file])
    rows = [row for group in trials.values() for row in group]
    if any("go" not in row.get("play_usage", {}).get("processes", {}) for row in rows):
        parser.error("Go와 FastAPI 통합 서버에서 --resources로 수집한 결과가 필요합니다.")
    response_table(rows)
    print()
    process_table(rows)
    if args.svg:
        args.svg.write_text(chart(rows))
