"""Draw the VaR backtest figure in README.md from the saved research results.

Usage: python docs/plot_var_backtest.py
Reads  backend/hasil/risiko_harian.csv
Writes docs/images/var-backtest-light.svg and docs/images/var-backtest-dark.svg
"""
import csv
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VARIANT = "FHS + drift"    # the variant shown on the dashboard
WIDTH, HEIGHT = 1000, 440
LEFT, RIGHT, TOP, BOTTOM = 56, 24, 92, 40
Y_MIN, Y_MAX = -12, 12

THEMES = {
    "light": dict(surface="#ffffff", text="#191919", muted="#666666", grid="#e6e6e6",
                  bar="#b4b8be", limit="#257de0", violation="#dc3c3d"),
    "dark": dict(surface="#191919", text="#efefef", muted="#9c9c9c", grid="#333333",
                 bar="#5d626a", limit="#338ced", violation="#eb6263"),
}


def load():
    with open(ROOT / "backend/hasil/risiko_harian.csv", newline="", encoding="utf-8") as f:
        return [(date.fromisoformat(r["tanggal_dinilai"]), float(r["return_sebenarnya"]) * 100,
                 -float(r[f"VaR {VARIANT}"]) * 100, r[f"langgar {VARIANT}"] == "True")
                for r in csv.DictReader(f)]


def draw(rows, c):
    step = (WIDTH - LEFT - RIGHT) / len(rows)
    x = [LEFT + (i + 0.5) * step for i in range(len(rows))]

    def y(value):
        return TOP + (Y_MAX - value) / (Y_MAX - Y_MIN) * (HEIGHT - TOP - BOTTOM)

    violations = sum(r[3] for r in rows)
    title = f"Losses exceeded the 95% VaR limit on {violations} of {len(rows)} test days"
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" '
        f'aria-label="{title}" font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif">',
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="{c["surface"]}"/>',
        f'<text x="{LEFT}" y="28" font-size="18" font-weight="600" fill="{c["text"]}">{title}</text>',
        f'<text x="{LEFT}" y="50" font-size="13" fill="{c["muted"]}">'
        f'Daily return of the equally weighted portfolio, {VARIANT} variant. '
        f'About {0.05 * len(rows):.1f} violations are expected.</text>',
    ]
    # legend
    out += [
        f'<rect x="{LEFT}" y="65" width="3" height="11" fill="{c["bar"]}"/>',
        f'<text x="{LEFT + 10}" y="75" font-size="12.5" fill="{c["muted"]}">Daily return</text>',
        f'<line x1="{LEFT + 104}" x2="{LEFT + 124}" y1="71" y2="71" stroke="{c["limit"]}" stroke-width="2"/>',
        f'<text x="{LEFT + 131}" y="75" font-size="12.5" fill="{c["muted"]}">VaR limit</text>',
        f'<circle cx="{LEFT + 212}" cy="71" r="4" fill="{c["violation"]}"/>',
        f'<text x="{LEFT + 222}" y="75" font-size="12.5" fill="{c["muted"]}">Loss beyond the limit</text>',
    ]
    # grid and value axis
    for v in range(Y_MIN + 2, Y_MAX, 5):
        out.append(f'<line x1="{LEFT}" x2="{WIDTH - RIGHT}" y1="{y(v):.1f}" y2="{y(v):.1f}" '
                   f'stroke="{c["muted"] if v == 0 else c["grid"]}" stroke-width="1"/>')
        label = f"{v:+d}%".replace("-", "−") if v else "0%"
        out.append(f'<text x="{LEFT - 8}" y="{y(v) + 4:.1f}" font-size="12" text-anchor="end" '
                   f'fill="{c["muted"]}">{label}</text>')
    # month labels
    previous = None
    for px, (day, *_) in zip(x, rows, strict=True):
        if day.month != previous and day.day <= 3 and px < WIDTH - RIGHT - 20:
            out.append(f'<text x="{px:.1f}" y="{HEIGHT - 14}" font-size="12" fill="{c["muted"]}">'
                       f'{day:%b}{" 2025" if previous is None else ""}</text>')
            previous = day.month
    # daily returns
    for px, (_, ret, _, hit) in zip(x, rows, strict=True):
        top, bottom = sorted((y(ret), y(0)))
        out.append(f'<rect x="{px - 1:.1f}" y="{top:.1f}" width="2" height="{max(bottom - top, 0.5):.1f}" '
                   f'fill="{c["violation"] if hit else c["bar"]}"/>')
    points = " ".join(f"{px:.1f},{y(r[2]):.1f}" for px, r in zip(x, rows, strict=True))
    out.append(f'<polyline points="{points}" fill="none" stroke="{c["limit"]}" stroke-width="2" '
               f'stroke-linejoin="round"/>')
    for px, (_, ret, _, hit) in zip(x, rows, strict=True):
        if hit:
            out.append(f'<circle cx="{px:.1f}" cy="{y(ret):.1f}" r="4" fill="{c["violation"]}" '
                       f'stroke="{c["surface"]}" stroke-width="1.5"/>')
    # label the largest loss only
    i = min(range(len(rows)), key=lambda n: rows[n][1])
    out.append(f'<text x="{x[i] + 10:.1f}" y="{y(rows[i][1]) + 4:.1f}" font-size="12.5" fill="{c["text"]}">'
               f'−{abs(rows[i][1]):.1f}% on {rows[i][0].day} {rows[i][0]:%B}</text>')
    return "\n".join([*out, "</svg>"]) + "\n"


if __name__ == "__main__":
    rows = load()
    for name, colors in THEMES.items():
        target = ROOT / f"docs/images/var-backtest-{name}.svg"
        target.write_text(draw(rows, colors), encoding="utf-8")
        print(target.relative_to(ROOT))
