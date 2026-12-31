"""compare.py의 회차별 CSV로 응답 시간, CPU와 편차 그래프를 만든다."""
import csv
import math
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median

BLUE, GREEN, INK = "#325fbb", "#007965", "#172e44"


def graph(title, subtitle, height):
    return [f'''<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="{height}" role="img">
<title>{title}</title><rect width="100%" height="100%" fill="#f6f8fc"/>
<g font-family="Apple SD Gothic Neo, sans-serif" fill="{INK}" font-size="17">
<text x="32" y="41" font-weight="bold" font-size="24">{title}</text>
<text x="32" y="73">{subtitle}</text>''']


def text(x, y, value, color=INK, anchor="middle"):
    return f'<text x="{x}" y="{y}" text-anchor="{anchor}" fill="{color}">{value}</text>'


def save(folder, name, parts):
    (folder / f"{name}.svg").write_text("\n".join(parts + ["</g></svg>\n"]))


def capacity(paths, folder):
    rows = []
    for path in paths:
        with path.open() as f:
            rows.extend(csv.DictReader(f))
    if len({r["variant"] for r in rows}) != 1 or len({r["rooms"] for r in rows}) != len(rows):
        raise ValueError("같은 이미지에서 객실 수마다 집계한 결과를 하나씩 지정하세요.")

    bottom = 141 + 36 * len(rows)
    top = max(600, math.ceil(max(float(r["all_p95_max"]) for r in rows) / 100) * 100)
    parts = graph("4인 객실 수에 따른 단어 제출 지연",
                  "HTTP 응답과 네 명의 상태 확인까지 걸린 시간입니다. 점은 회차별 P95의 중앙값, 선 끝은 최댓값입니다.",
                  bottom + 12)

    def x(ms):
        return round(105 + 495 * ms / top, 1)

    for pos, label in [(52, "객실"), (681, "중앙값"), (766, "최댓값"), (861, "통과"), (945, "CPU")]:
        parts.append(text(pos, 114, label))
    for ms in (0, 250, 500, top):
        color = "#ae481b" if ms == 500 else INK
        parts.append(text(x(ms), 114, f"{ms}ms", color))
        parts.append(f'<path d="M{x(ms)} 126V{bottom}" stroke="{color}" opacity="{1 if ms == 500 else .2}" stroke-dasharray="4 4"/>')
    for i, row in enumerate(sorted(rows, key=lambda r: int(r["rooms"]))):
        y = 148 + 36 * i
        mid, peak = float(row["all_p95"]), float(row["all_p95_max"])
        color = GREEN if row["all_p95_le_500ms"] == row["trials"] else "#ae481b"
        parts.append(text(52, y+6, row["rooms"]))
        parts.append(f'<path d="M{x(mid)} {y}H{x(peak)}m0 -6v12" stroke="{color}" stroke-width="3"/>')
        parts.append(f'<circle cx="{x(mid)}" cy="{y}" r="6" fill="{color}"/>')
        parts.append(text(681, y+6, f"{mid:.2f}"))
        parts.append(text(766, y+6, f"{peak:.1f}"))
        parts.append(text(861, y+6, f'{row["all_p95_le_500ms"]}/{row["trials"]}', color))
        parts.append(text(945, y+6, f'{float(row["cpu_quota_pct"]):.1f}%'))
    save(folder, "capacity", parts)


def plot(path, folder):
    rows = defaultdict(lambda: defaultdict(list))
    for r in csv.DictReader(path.open()):
        if r["warmup"] == "0":
            tag = r["image"].split(":")[-1]
            rows[tag][int(r["rooms"])].append(r)
    before, after = rows["baseline-1222"], rows["history"]
    rooms = sorted(before)
    width = 890 / len(rooms)

    def x(i):
        return round(76 + (i + 0.5) * width, 1)

    for spread in (False, True):
        peak = max(500, max(float(r["http_p95"]) for group in (before, after) for n in rooms for r in group[n]))
        top = math.ceil(peak / 100) * 100
        parts = graph("회차별 HTTP P95 분포" if spread else "단어 제출 HTTP P95 중앙값",
                      "파랑은 변경 전, 초록은 변경 후입니다. 점은 각 회차, 가로선은 중앙값, 점선은 500ms입니다." if spread else
                      "파랑은 변경 전, 초록은 변경 후입니다. 주황색 점선은 500ms입니다.", 475)

        def y(ms):
            return round(405 - ms * 290 / top, 1)

        parts.append(text(64, 99, "ms", anchor="end"))
        for tick in range(0, top + 1, 100 if top <= 900 else 200):
            parts.append(f'<path d="M76 {y(tick)}H966" stroke="#d7deea"/>')
            parts.append(text(63, y(tick) + 5, tick, anchor="end"))
        parts.append(f'<path d="M76 {y(500)}H966" stroke="#be5e18" stroke-dasharray="5 6"/>')
        for i, n in enumerate(rooms):
            parts.append(text(x(i), 442, f"{n}개"))
            for sign, group, color in [(-1, before, BLUE), (1, after, GREEN)]:
                mid = x(i) + sign * 23
                values = [float(r["http_p95"]) for r in group[n]]
                m = median(values)
                if spread:
                    for j, v in enumerate(values):
                        cx = mid + (j - (len(values) - 1) / 2) * 36 / max(1, len(values) - 1)
                        parts.append(f'<circle cx="{cx}" cy="{y(v)}" r="4" fill="{color}" opacity=".6"/>')
                    parts.append(f'<path d="M{mid-20} {y(m)}h40" stroke="{color}" stroke-width="3"/>')
                else:
                    parts.append(f'<rect x="{mid-20}" y="{y(m)}" width="40" height="{405-y(m)}" rx="3" fill="{color}"/>')
                    parts.append(text(mid, y(m)-9, round(m), color))
        save(folder, "spread" if spread else "response", parts)

    parts = graph("게임 중 프로세스별 CPU 사용률", "lite 할당량 기준입니다. 파랑은 FastAPI, 초록은 Go이며 숫자는 각각의 중앙값입니다.",
                  111 + 81 * len(rooms))
    for i, n in enumerate(rooms):
        base = 122 + i * 81
        parts.append(text(60, base+16, f"{n}개"))
        for j, group in enumerate((before, after)):
            pos = base + 31 * j
            parts.append(text(120, pos+6, ["변경 전", "변경 후"][j]))
            left = 175
            parts.append(f'<rect x="175" y="{pos-13}" width="780" height="26" fill="#e3e8f1"/>')
            for key, color in (("fastapi_pct", BLUE), ("go_pct", GREEN)):
                pct = median(float(r[key]) for r in group[n])
                size = pct * 7.8
                parts.append(f'<rect x="{left}" y="{pos-13}" width="{size}" height="26" fill="{color}"/>')
                parts.append(text(left + size / 2, pos+6, f"{pct:.1f}%", "white"))
                left += size
    save(folder, "process", parts)


if __name__ == "__main__":
    if sys.argv[1] == "--capacity":
        capacity([Path(p) for p in sys.argv[3:]], Path(sys.argv[2]))
    else:
        plot(Path(sys.argv[1]), Path(sys.argv[2]))
