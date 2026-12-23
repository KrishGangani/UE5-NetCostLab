"""Draw the result charts and the architecture picture for the README and the portfolio folder.

    python -I Tools\\showcase\\make_charts.py

Reads the batch manifest Benchmarks\\Raw\\2026-11-21_110518_finalb_manifest.json (no number is typed here) and writes
  Media\\cost_c1_c5.png        server net tick and bytes per client, C1 against C5, every measured run
  Media\\staleness_c1_c5.png   how old a drone's state change is when it reaches a client
  Media\\architecture.png      what runs where, and what the prioritiser adds
plus the same pictures as Portfolio\\02_result_cost.png, 03_result_staleness.png and 04_architecture.png.
"""
import json
import os
import shutil

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
FONTS = os.path.join(HERE, "..", "fonts")
MANIFEST = os.path.join(ROOT, "Benchmarks", "Raw", "2026-11-21_110518_finalb_manifest.json")

W, H, M = 2400, 1350, 120
SURFACE, INK, SOFT, FAINT, GRID = "#0E1116", "#F2F4F7", "#B4BBC6", "#8A93A1", "#262C36"
C1, C5 = "#3987E5", "#D95926"      # checked as a pair on this surface: lightness, chroma, colour-blind separation, contrast


def font(name, size):
    return ImageFont.truetype(os.path.join(FONTS, name + ".ttf"), size)


TITLE, SUB = font("InterDisplay-Light", 72), font("Inter-Regular", 34)
HEAD, LABEL, VALUE, NOTE = font("Inter-SemiBold", 36), font("Inter-Regular", 32), font("Inter-SemiBold", 34), font("Inter-Regular", 28)


def wrap(draw, text, f, width):
    lines, line = [], ""
    for word in text.split():
        trial = (line + " " + word).strip()
        if draw.textlength(trial, font=f) <= width:
            line = trial
        else:
            lines.append(line)
            line = word
    return lines + [line]


def paragraph(draw, x, y, text, f, fill, width, step):
    for line in wrap(draw, text, f, width):
        draw.text((x, y), line, font=f, fill=fill)
        y += step
    return y


def canvas(title, sub):
    img = Image.new("RGB", (W, H), SURFACE)
    d = ImageDraw.Draw(img)
    d.text((M, 84), title, font=TITLE, fill=INK)
    paragraph(d, M, 186, sub, SUB, SOFT, W - 2 * M, 46)
    d.text((W - M - d.textlength("Krish Gangani", font=NOTE), H - 76), "Krish Gangani", font=NOTE, fill=FAINT)
    return img, d


def legend(d, y):
    x = M
    for colour, text in ((C1, "C1: legacy replication"), (C5, "C5: Iris + gameplay-aware prioritiser")):
        d.rounded_rectangle((x, y + 6, x + 28, y + 34), 6, fill=colour)
        d.text((x + 44, y), text, font=LABEL, fill=SOFT)
        x += 44 + d.textlength(text, font=LABEL) + 64


def bars(d, x, y, width, heading, rows, top, fmt):
    """One panel of horizontal bars from a common zero line. rows = [(label, value, colour)]."""
    d.text((x, y), heading, font=HEAD, fill=INK)
    x0, y0, row, thick = x + 150, y + 84, 104, 48
    scale = (width - 150 - 170) / top
    d.line((x0, y0 - 14, x0, y0 + row * len(rows) - 42), fill=GRID, width=3)
    for i, (label, value, colour) in enumerate(rows):
        yy = y0 + i * row
        d.text((x, yy + 4), label, font=LABEL, fill=SOFT)
        end = x0 + 2 + value * scale
        d.rounded_rectangle((x0 + 2, yy, end, yy + thick), 8, fill=colour)
        d.rectangle((x0 + 2, yy, min(x0 + 12, end), yy + thick), fill=colour)      # square at the zero line
        d.text((end + 18, yy + 3), fmt(value), font=VALUE, fill=INK)


def runs():
    with open(MANIFEST, encoding="utf-8") as f:
        records = [r for r in json.load(f)["records"] if not r["priming"] and r["valid"]]
    out = [(c, i + 1, r) for c in ("C1", "C5") for i, r in enumerate(x for x in records if x["config"] == c)]
    assert [(c, n) for c, n, _ in out] == [("C1", 1), ("C1", 2), ("C5", 1), ("C5", 2)], "expected two valid runs of C1 and C5"
    return out


def rows_of(data, get):
    return [(f"{c}  run {n}", get(r), C1 if c == "C1" else C5) for c, n, r in data]


def cost(data):
    img, d = canvas("What the server pays, and what it sends",
                    "One dedicated server, 8 headless clients, 256 drones and 768 props, no bandwidth cap reached. "
                    "Net tick: a run's median over 900 server frames. Bytes: a run's median over its 8 clients.")
    legend(d, 330)
    half = (W - 2 * M - 120) // 2
    bars(d, M, 440, half, "Server net tick, median (ms)", rows_of(data, lambda r: r["csv"]["columns"]["NetFlushMs"]["median"]),
         4.0, lambda v: f"{v:.2f}")
    bars(d, M + half + 120, 440, half, "Bytes per second per client, median",
         rows_of(data, lambda r: r["bytes_per_second_per_client"]["median"]), 67200, lambda v: f"{v:,.0f}")
    paragraph(d, M, 1030, "C1 and C5 differ in two things: the replication system (legacy or Iris) and the prioritiser. Most of this gap "
              "comes from Iris. The server is the editor binary in -server mode, so read the comparison, not the absolute "
              "milliseconds. Scaling past 8 clients, a bandwidth cap and packet loss were not measured.", NOTE, SOFT, W - 2 * M, 42)
    d.text((M, H - 76), "Batch 2026-11-21_110518_finalb, UE 5.8.4", font=NOTE, fill=FAINT)
    return img


def staleness(data):
    img, d = canvas("Whose updates arrive first",
                    "Time from a drone's state change on the server to its arrival on a client, in milliseconds. "
                    "The same four runs; lower is better.")
    legend(d, 330)
    third = (W - 2 * M - 2 * 70) // 3
    panels = (("Drones attacking this player, median", "threat", "median"), ("All other drones, median", "ambient", "median"),
              ("All other drones, p95", "ambient", "p95"))
    for i, (heading, group, stat) in enumerate(panels):
        bars(d, M + i * (third + 70), 440, third, heading,
             rows_of(data, lambda r: r["correctness"]["staleness_ms"][group][stat]), 310, lambda v: f"{v:.1f}")
    paragraph(d, M, 1030, "In C5 the drones attacking a player reach that player first. The price is on the right: the other drones wait "
              "longer than under legacy replication, up to about 305 ms at the 95th percentile. C1 and C5 also differ in the "
              "replication system itself, so this compares the two set-ups, not the prioritiser alone.", NOTE, SOFT, W - 2 * M, 42)
    d.text((M, H - 76), "Batch 2026-11-21_110518_finalb, UE 5.8.4", font=NOTE, fill=FAINT)
    return img


def box(d, rect, head, lines, edge=GRID):
    d.rounded_rectangle(rect, 18, fill="#151A21", outline=edge, width=3)
    x, y = rect[0] + 32, rect[1] + 26
    d.text((x, y), head, font=HEAD, fill=INK)
    y += 60
    for line in lines:
        y = paragraph(d, x, y, line, NOTE, SOFT, rect[2] - rect[0] - 64, 38) + 6
    assert y <= rect[3], f"text runs out of the box '{head}'"


def arrow(d, a, b, colour=FAINT):
    d.line((*a, *b), fill=colour, width=4)
    if a[1] == b[1]:
        s = 1 if b[0] > a[0] else -1
        d.polygon([(b[0] + 4 * s, b[1]), (b[0] - 18 * s, b[1] - 12), (b[0] - 18 * s, b[1] + 12)], fill=colour)
    else:
        s = 1 if b[1] > a[1] else -1
        d.polygon([(b[0], b[1] + 4 * s), (b[0] - 12, b[1] - 18 * s), (b[0] + 12, b[1] - 18 * s)], fill=colour)


def architecture():
    img, d = canvas("One workload, one server, two ways to replicate it",
                    "Everything a client needs to judge its own errors is known in advance: the seeded plan is the ground truth.")
    top, mid, bot = 360, 690, 1110
    box(d, (M, top, 800, mid), "Seeded workload",
        ["UNCLWorkloadSubsystem spawns 256 drones and 768 props from one plan.", "The server moves each drone as a pure function of server time."])
    box(d, (880, top, 1600, mid), "Dedicated server",
        ["Legacy replication (C1) or Iris (C5), chosen on the command line.",
         "Records net tick, bytes per connection and state changes per frame (CSV and reports)."])
    box(d, (1680, top, W - M, mid), "8 clients",
        ["Headless on the bench. Each rebuilds the plan and records when every update arrives."])
    box(d, (M, mid + 80, 800, bot), "Focus subsystem",
        ["UNCLFocusSubsystem knows which player each drone is attacking, and keeps that target up to date."])
    box(d, (880, mid + 80, 1600, bot), "UNCLGameplayPrioritizer (Iris)",
        ["Epic's sphere prioritiser: priority by distance, unchanged.",
         "Plus one boost, for one connection only: the drones attacking that connection's player."], C5)
    box(d, (1680, mid + 80, W - M, bot), "Python tools",
        ["run_bench.py runs and pins every process; divergence.py compares clients with the server: staleness, position error, final state."])
    arrow(d, (800, 525), (876, 525))
    arrow(d, (1600, 525), (1676, 525))
    arrow(d, (460, mid), (460, mid + 76))
    arrow(d, (800, 940), (876, 940), C5)
    arrow(d, (1240, mid + 80), (1240, mid + 4), C5)
    arrow(d, (1980, mid), (1980, mid + 76))
    d.text((M, H - 76), "Orange: the reusable plugin NetCostLabCore's part, used in C5", font=NOTE, fill=FAINT)
    return img


def main():
    data = runs()
    portfolio = os.path.join(ROOT, "Portfolio")
    os.makedirs(portfolio, exist_ok=True)
    for img, name, copy in ((cost(data), "cost_c1_c5.png", "02_result_cost.png"),
                            (staleness(data), "staleness_c1_c5.png", "03_result_staleness.png"),
                            (architecture(), "architecture.png", "04_architecture.png")):
        path = os.path.join(ROOT, "Media", name)
        img.save(path, optimize=True)
        shutil.copyfile(path, os.path.join(portfolio, copy))
        print("wrote", path)


if __name__ == "__main__":
    main()
