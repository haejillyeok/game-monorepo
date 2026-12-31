"""같은 순서로 실행한 두 부하 시험에서 FastAPI와 Go의 CPU 사용량을 비교한다."""
import argparse
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from statistics import median

from summary import read_trials


@dataclass(frozen=True)
class Usage:
    fastapi_pct: float
    go_pct: float
    fastapi_us: float
    go_us: float
    per_second: float
    http_p95: float
    p95: float


def summarize(rows):
    # 반복 회차는 시간을 합산한다. CPU 사용률을 단순 평균하면 짧은 판의 영향이 커진다.
    seconds = sum(row["play_usage"]["seconds"] for row in rows)
    available_ms = seconds * rows[0]["vcpu"] * 1000
    submissions = sum(row["all_count"] for row in rows)

    def cpu_ms(name):
        return sum(row["play_usage"]["processes"][name]["cpu_ms"] for row in rows)

    fastapi, go = cpu_ms("fastapi"), cpu_ms("go")
    return Usage(
        fastapi * 100 / available_ms, go * 100 / available_ms,
        fastapi * 1000 / submissions, go * 1000 / submissions,
        submissions / seconds, median(row["http_p95"] for row in rows), median(row["all_p95"] for row in rows),
    )


def compare(before, after):
    if len(before) != len(after):
        raise ValueError("변경 전후 파일을 한 쌍씩 지정하세요.")
    # 모든 실험에 같은 자원 한도와 부하 조건을 적용했는지 먼저 확인한다.
    read_trials(before + after)
    left, right = defaultdict(list), defaultdict(list)
    for first, second in zip(before, after):
        a, b = read_trials([first]), read_trials([second])
        if a.keys() != b.keys():
            raise ValueError("객실 수가 같은 측정 파일이 필요합니다.")
        for n in a:
            if [r["game"] for r in a[n]] != [r["game"] for r in b[n]]:
                raise ValueError("반복 순서가 같은 측정 파일이 필요합니다.")
            for row in a[n] + b[n]:
                processes = row.get("play_usage", {}).get("processes", {})
                if "probe" in row or not {"fastapi", "go"} <= processes.keys():
                    raise ValueError("--probe 없이 --resources로 측정한 두 프로세스의 기록이 필요합니다.")
            left[n].extend(a[n])
            right[n].extend(b[n])
    return {n: (summarize(left[n]), summarize(right[n])) for n in sorted(left)}


def chart(groups):
    height = 174 + 96 * len(groups)
    fastapi, go = "#087b64", "#1762b6"
    peak = max(r.fastapi_us + r.go_us for rows in groups.values() for r in rows)
    parts = [f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 {height}" role="img" aria-labelledby="title">
<title id="title">객실 수별 FastAPI와 Go의 CPU 사용률 및 제출 한 건당 CPU 시간</title>
<style>text{{font:16px system-ui,sans-serif;fill:#21364c;font-variant-numeric:tabular-nums}}.bold{{font-weight:700}}</style>
<rect width="1080" height="{height}" fill="#f5f8fc" rx="18"/>
<text x="26" y="40" style="font-size:23px;font-weight:750">게임 진행 중 CPU 사용량과 응답 시간</text>
<text x="1050" y="40" text-anchor="end">4인 객실 / 8라운드</text>
<text x="30" y="91" class="bold">객실</text>
<text x="177" y="91" class="bold">제출 한 건당 CPU 시간</text>
<text x="548" y="91" text-anchor="end" class="bold" style="fill:{fastapi}">FastAPI</text>
<text x="629" y="91" text-anchor="end" class="bold" style="fill:{go}">Go</text>
<text x="746" y="91" text-anchor="end" class="bold">초당 제출</text>
<text x="882" y="91" text-anchor="end" class="bold">HTTP P95</text>
<text x="1050" y="91" text-anchor="end" class="bold">전원 수신 P95</text>''']
    for i, (n, pair) in enumerate(groups.items()):
        top = 108 + i * 96
        parts.append(f'<rect x="16" y="{top}" width="1048" height="88" rx="8" fill="white"/>')
        parts.append(f'<text x="32" y="{top+50}" class="bold">{n}개</text>')
        for j, row in enumerate(pair):
            y = top + 30 + j * 39
            label = ("변경 전", "변경 후")[j]
            parts.append(f'<text x="95" y="{y}">{label}</text>')
            x = 177
            for cost, color in [(row.fastapi_us, fastapi), (row.go_us, go)]:
                width = 193 * cost / peak
                parts.append(f'<rect x="{x:.1f}" y="{y-13}" width="{width:.1f}" height="14" fill="{color}"/>')
                x += width
            parts.append(f'<text x="{x+10:.1f}" y="{y}">{(row.fastapi_us+row.go_us)/1000:.2f}ms</text>')
            for pos, color, value in [(548, fastapi, row.fastapi_pct), (629, go, row.go_pct)]:
                parts.append(f'<text x="{pos}" y="{y}" text-anchor="end" style="fill:{color}" class="bold">{value:.1f}%</text>')
            parts.append(f'<text x="746" y="{y}" text-anchor="end">{row.per_second:.1f}건</text>')
            parts.append(f'<text x="882" y="{y}" text-anchor="end">{row.http_p95:.1f}ms</text>')
            parts.append(f'<text x="1050" y="{y}" text-anchor="end">{row.p95:.1f}ms</text>')
    parts.append(f'<text x="28" y="{height-23}" style="font-size:15px">사용률은 컨테이너 CPU 할당량 기준입니다. 막대는 진행 중 각 프로세스가 쓴 CPU 시간을 제출 건수로 나눈 값입니다.</text>')
    return "\n".join(parts + ["</svg>\n"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", nargs="+", type=Path, required=True)
    parser.add_argument("--after", nargs="+", type=Path, required=True)
    parser.add_argument("--svg", type=Path)
    args = parser.parse_args()
    groups = compare(args.before, args.after)
    print("| 객실 | 구분 | FastAPI 사용률 | Go 사용률 | FastAPI (μs/건) | Go (μs/건) | 초당 제출 | HTTP P95 (ms) | 전원 수신 P95 (ms) |")
    print("| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for n, pair in groups.items():
        for label, r in zip(("변경 전", "변경 후"), pair):
            print(f"| {n} | {label} | {r.fastapi_pct:.1f}% | {r.go_pct:.1f}% | {r.fastapi_us:.0f} "
                  f"| {r.go_us:.0f} | {r.per_second:.1f} | {r.http_p95:.1f} | {r.p95:.1f} |")
    if args.svg:
        args.svg.write_text(chart(groups))
