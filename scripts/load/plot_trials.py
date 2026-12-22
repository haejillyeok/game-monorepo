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
    plot(Path(sys.argv[1]), Path(sys.argv[2]))
