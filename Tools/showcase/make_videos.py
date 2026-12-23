"""Assemble the Showcase videos (media only; Pillow + numpy + ffmpeg, no engine).

    python -I make_videos.py cards
        Title card, bench card, end card and the caption overlays (Inter, drawn by Pillow) -> Portfolio/Video/_parts/
    python -I make_videos.py retime
        Portfolio/Video/_capture/take_<config>_raw.mkv (every frame the game presented, with the time it reached the
        desktop; capture_gameplay.py, one take per configuration) -> take_<config>_60.mkv: the same frames, in order, at a
        constant 60 fps, plus take_<config>_60.json with the frame-pacing numbers.
    python -I make_videos.py gameplay
        Portfolio/Video/NetCostLab_Gameplay_1080p60.mp4: the two takes (C1 before, C5 after), 1920x1080 at 60 fps, each
        with its label and a note that its values are illustrative; ambience only. Then counts the repeated frames of the
        finished file (gameplay_repeats.json); it must pass the smoothness rule.
    python -I make_videos.py cinematic
        Portfolio/Video/NetCostLab_Cinematic_4K.mp4: title, the Movie Render Queue shots (3840x2160, 30 fps), the bench
        card, one clip of each real-time take (scaled up from 1920x1080, labelled), end card; 0.8 s cross-fades; CC0
        ambience plus a quiet CC0 music bed.
Both files: H.264 High, yuv420p, +faststart, no metadata (-map_metadata -1, and the muxer's own tags are switched off).
Every number on a card or caption comes from one bench batch, 2026-11-21_110518_finalb (8 clients, two runs each; README
"Benchmark results"); none comes from the Showcase.
Copied from UE5-GCBudget's Showcase pipeline; the cards, captions and cut are this project's.
"""
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)     # python -I leaves the script's folder off the path
import measure_repeats  # noqa: E402  (same folder)
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
FONTS = os.path.join(ROOT, "Tools", "fonts")
VIDEO = os.path.join(ROOT, "Portfolio", "Video")
PARTS = os.path.join(VIDEO, "_parts")
CAPTURES = os.path.join(VIDEO, "_capture")
GAMEPLAY = os.path.join(VIDEO, "NetCostLab_Gameplay_1080p60.mp4")
TAKES = ("C1", "C5")   # before, after
TRIM = 1.2             # seconds dropped from the start of each raw take (Windows Graphics Capture starts with a stall)
TAKE_SECONDS = 25.0    # length of each take in the gameplay video (each capture is 27 s; the end is spare)
TAKE_FADE = 0.5        # cross-fade between takes in the gameplay video
# How the take's frames are placed on the 60 fps time line (retime_one): each frame goes to the 1/60 s slot of the moment
# it reached the desktop, never before the slot after the previous frame's. The arrival times jitter by a refresh or two
# of the 165 Hz desktop (gaps of 6 to 36 ms around a 16.7 ms mean were seen), so a frame is only moved later when it
# arrived more than JITTER_SLOTS of a slot after its own slot: jitter is absorbed, while a frame the game really
# delivered late leaves its earlier frame on screen longer, as it was. The output lasts as long as the take did, within JITTER_SLOTS / 60 s.
JITTER_SLOTS = 0.75
STALL_MS = 80.0        # a frame this long means the game or the capture stalled: record again
LIVE_LEFT = 1440       # the real-time captions start here (3840-wide units): right of the engine's frame-time graph
RENDERS = os.path.join(ROOT, "NetCostLab", "Saved", "MovieRenders")
AUDIO = os.path.join(ROOT, "NetCostLab", "ArtSource", "url")
# The two recordings are quiet (mean -38 and -48 dB), so the mixes below raise them.
WIND = os.path.join(AUDIO, "park_ambience_wind", "park_ambience_wind.wav")
BIRDS = os.path.join(AUDIO, "park_ambience_birds", "park_ambience_birds.wav")
MUSIC = os.path.join(AUDIO, "observing_the_star", "ObservingTheStar.ogg")
ACCENT = (255, 128, 56)
FADE = 0.8
ENCODE_TAIL = ["-map_metadata", "-1", "-fflags", "+bitexact", "-movflags", "+faststart"]
# The label of each take: (phase, design, title, bench fact). The facts are the bench's (batch finalb, two runs); the
# on-screen numbers of the take are its own and illustrative (this PC also renders and records).
TAKE_LABELS = {
    "C1": ("Before", "legacy replication", "Legacy: no gameplay priority.",
           "Bench: server net tick 3.90 / 3.99 ms, attack staleness 38.5 / 37.9 ms (medians, two runs)."),
    "C5": ("After", "Iris + gameplay-aware prioritiser", "The drones attacking you come first.",
           "Bench: 0.90 / 0.85 ms (mostly Iris), attack staleness 13.0 / 19.1 ms; other drones wait longer."),
}
ILLUSTRATIVE = "  On-screen values: illustrative."
# The cinematic, in order: ("card", file, seconds) | ("shot", name, seconds used, caption or None)
#   | ("live", config, start in take_<config>_60.mkv, seconds, caption).
# 71.5 s of parts minus 11 cross-fades of 0.8 s = 62.7 s: inside the brief's 60-68 s.
CUT = [("card", "title.png", 5.0),
       ("shot", "S01_establish", 6.0, None),
       ("shot", "S02_carpet_dolly", 6.0, "cap_workload_4k.png"),
       ("shot", "S03_runner_track", 6.0, None),
       ("card", "bench.png", 7.0),
       ("live", "C1", 2.0, 6.0, "cap_live_C1_4k.png"),
       ("live", "C5", 2.0, 6.0, "cap_live_C5_4k.png"),
       ("shot", "S05_orbit_threats", 6.0, "cap_threat_4k.png"),
       ("shot", "S06_aerial", 5.0, None),
       ("shot", "S08_chase", 6.0, "cap_honest_4k.png"),
       ("shot", "S04_crate_lamp", 5.0, "cap_props_4k.png"),
       ("card", "end.png", 7.5)]


def font(name, size):
    return ImageFont.truetype(os.path.join(FONTS, name), size)


def tracked(d, xy, text, f, fill, tr):
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=f, fill=fill)
        x += d.textlength(ch, font=f) + tr


def card(path, lines, w=3840, h=2160):
    """lines: (kind, text) drawn top to bottom, left-aligned at a fixed margin, vertically centred as a block."""
    s = w / 3840
    img = Image.new("RGB", (w, h), (8, 7, 9))
    d = ImageDraw.Draw(img)
    styles = {"kicker": (font("Inter-SemiBold.ttf", int(36 * s)), ACCENT, 8, 90),
              "title": (font("InterDisplay-Light.ttf", int(210 * s)), (255, 255, 255), 0, 290),
              "head": (font("InterDisplay-Light.ttf", int(120 * s)), (255, 255, 255), 0, 190),
              "sub": (font("Inter-Regular.ttf", int(58 * s)), (255, 255, 255, 215), 0, 96),
              "fact": (font("InterDisplay-Light.ttf", int(64 * s)), (235, 235, 235), 0, 92),
              "note": (font("Inter-Regular.ttf", int(36 * s)), (170, 170, 170), 0, 60),
              "gap": (None, None, 0, 60),
              "author": (font("Inter-Medium.ttf", int(32 * s)), (190, 190, 190), 7, 60)}
    total = sum(int(styles[k][3] * s) for k, _ in lines)
    x, y = int(300 * s), (h - total) // 2
    for kind, text in lines:
        f, fill, tr, step = styles[kind]
        if f is not None:
            if kind == "kicker":
                d.rectangle([x, y - int(40 * s), x + int(120 * s), y - int(36 * s)], fill=ACCENT)
            if tr:
                tracked(d, (x, y), text.upper(), f, fill, int(tr * s))
            else:
                d.text((x, y), text, font=f, fill=fill)
        y += int(step * s)
    img.save(path)


def bench_card(path, w=3840, h=2160):
    """The batch's C1 and C5 figures side by side, both runs of each. Plain figures, no bars: two runs per configuration,
    and the two configurations differ in two things (Iris and the prioritiser), which the note below the table says."""
    img = Image.new("RGB", (w, h), (8, 7, 9))
    d = ImageDraw.Draw(img)
    x0 = 300
    d.rectangle([x0, 250, x0 + 120, 254], fill=ACCENT)
    tracked(d, (x0, 290), "MEASURED ON THE BENCH  \u00b7  8 CLIENTS, 256 DRONES, 768 PROPS  \u00b7  TWO RUNS EACH",
            font("Inter-SemiBold.ttf", 36), ACCENT, 8)
    d.text((x0, 370), "Cheaper server. Attacks first.", font=font("InterDisplay-Light.ttf", 130), fill=(255, 255, 255))
    cols = (x0, x0 + 1500, x0 + 2360)
    head = font("Inter-SemiBold.ttf", 32)
    for x, label in zip(cols, ("RUN 1 / RUN 2", "C1  \u00b7  LEGACY", "C5  \u00b7  IRIS + PRIORITISER")):
        tracked(d, (x, 690), label, head, (170, 170, 170), 6)
    rows = (("Server net tick, median", "3.90 / 3.99 ms", "0.90 / 0.85 ms"),
            ("Bytes per second per client", "67,073 / 67,101", "43,060 / 43,044"),
            ("Attack update staleness, median", "38.5 / 37.9 ms", "13.0 / 19.1 ms"),
            ("Other drones' staleness, p95", "67.1 / 67.6 ms", "305.0 / 305.4 ms"))
    big = font("InterDisplay-Light.ttf", 76)
    for k, row in enumerate(rows):
        y = 790 + k * 165
        d.line([x0, y - 26, w - 300, y - 26], fill=(48, 46, 50), width=2)
        for x, text in zip(cols, row):
            better = x == cols[2] and k < 3
            d.text((x, y), text, font=big, fill=ACCENT if better else (235, 235, 235))
    note = font("Inter-Regular.ttf", 34)
    lines = ("C1 and C5 differ in two things: Iris, and the prioritiser on top of it. Most of the server-time and bytes gap comes from",
             "Iris, not from the prioritiser. The last row is a cost: drones that are not attacking the player wait longer.",
             "Batch 2026-11-21_110518_finalb, 30 s window, one PC, no bandwidth cap. 0 final-state mismatches in every run.",
             "Not measured: 16 and 32 clients, a bandwidth cap, packet loss.")
    for k, text in enumerate(lines):
        d.text((x0, 1530 + k * 58), text, font=note, fill=(170, 170, 170))
    img.save(path)


def caption(path, kicker, title, note, w=3840, h=2160, dark=False, left=190):
    """Transparent overlay: a caption at the bottom over a soft gradient, starting `left` (in 3840-wide units) from the left
    edge. dark: a stronger gradient, for the real-time clips (their own debug text is bright). With left > 190 the
    gradient also fades out towards the left, so the engine's frame-time graph in the bottom-left corner of the real-time
    picture stays as bright as the game drew it."""
    s = w / 3840
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    grad = Image.new("L", (1, h), 0)
    for y in range(int(h * 0.62), h):
        t = max(0.0, (y - h * 0.62) / (h * 0.38))
        grad.putpixel((0, y), int((235 if dark else 185) * t ** (1.1 if dark else 1.5)))
    shade = Image.new("RGBA", (w, h), (0, 0, 0, 255))
    alpha = np.asarray(grad.resize((w, h)), dtype=np.float32)
    if left > 190:
        columns = np.arange(w, dtype=np.float32)
        ramp = np.clip((columns - (left - 560) * s) / (600 * s), 0.0, 1.0)
        alpha *= (ramp * ramp * (3 - 2 * ramp))[None, :]            # smoothstep: no visible edge
    shade.putalpha(Image.fromarray(alpha.astype(np.uint8)))
    img = Image.alpha_composite(img, shade)
    d = ImageDraw.Draw(img)
    x, y = int(left * s), h - int(430 * s)
    d.rectangle([x, y, x + int(120 * s), y + int(4 * s)], fill=ACCENT + (255,))
    tracked(d, (x, y + int(48 * s)), kicker.upper(), font("Inter-SemiBold.ttf", int(34 * s)), (255, 255, 255, 220), int(7 * s))
    d.text((x, y + int(110 * s)), title, font=font("InterDisplay-Light.ttf", int(110 * s)), fill=(255, 255, 255, 255))
    d.text((x, y + int(260 * s)), note, font=font("Inter-Regular.ttf", int(36 * s)), fill=(255, 255, 255, 170))
    img.save(path)


def cards():
    os.makedirs(PARTS, exist_ok=True)
    card(os.path.join(PARTS, "title.png"), [
        ("kicker", "Project 05  \u00b7  Unreal Engine 5.8  \u00b7  C++"), ("title", "NetCostLab"),
        ("sub", "What replication costs the server, and whose updates arrive first"), ("gap", ""), ("author", "Krish Gangani")])
    bench_card(os.path.join(PARTS, "bench.png"))
    card(os.path.join(PARTS, "end.png"), [
        ("kicker", "Measured on the bench  \u00b7  8 clients, two runs each"), ("title", "NetCostLab"),
        ("fact", "Server net tick: 3.90 / 3.99 ms legacy, 0.90 / 0.85 ms with Iris + prioritiser (mostly Iris)"),
        ("fact", "Updates of a drone attacking you: 13.0 / 19.1 ms old on arrival (legacy: 38.5 / 37.9 ms)"),
        ("fact", "The cost: updates of the other drones, p95 305 ms (legacy: 67 ms)"),
        ("note", "Medians unless marked. One PC, no bandwidth cap. Not measured: 16 and 32 clients, a bandwidth cap, packet loss."),
        ("note", "The flower plain is for show, not a benchmark. Art: Poly Haven (CC0)  \u00b7  Music: yd (CC0)  \u00b7  Wind, birds: Thimras (CC0)  \u00b7  Mannequin: Epic Games"),
        ("gap", ""), ("author", "Krish Gangani")])
    caption(os.path.join(PARTS, "cap_workload_4k.png"), "The workload  \u00b7  256 drones, 768 props, 8 players",
            "Every drone, crate and runner is replicated.",
            "Movie render. The bench's own seeded workload moves everything here; the bench map itself has no art.")
    caption(os.path.join(PARTS, "cap_threat_4k.png"), "The gameplay signal",
            "An orange beam: that drone attacks this player.",
            "Movie render, the server's view. The prioritiser raises a drone's priority only for the player it is attacking.")
    caption(os.path.join(PARTS, "cap_props_4k.png"), "Relevancy  \u00b7  768 crates",
            "A lit lamp: this machine holds the crate.",
            "Movie render, the server's view, so every lamp is lit. A client holds only the crates within 150 m of its player.")
    for config, (phase, design, title, fact) in TAKE_LABELS.items():
        caption(os.path.join(PARTS, f"cap_live_{config}_4k.png"), f"Real time, 1080p capture  \u00b7  {phase}  \u00b7  {config}, {design}",
                title, fact + ILLUSTRATIVE, dark=True, left=LIVE_LEFT)
        caption(os.path.join(PARTS, f"cap_take_{config}_1080.png"), f"{phase}  \u00b7  {config}  \u00b7  {design}", title,
                fact + ILLUSTRATIVE, 1920, 1080, dark=True, left=LIVE_LEFT)
    caption(os.path.join(PARTS, "cap_honest_4k.png"), "Honest result",
            "Attacks arrive sooner. The rest waits longer.",
            "Movie render. 8 clients only: scaling to 16 and 32, a bandwidth cap and packet loss were not measured (SC3\u2013SC8).")
    print("cards written to", PARTS)


def raw_path(config):
    return os.path.join(CAPTURES, f"take_{config}_raw.mkv")


def take_path(config):
    return os.path.join(CAPTURES, f"take_{config}_60.mkv")


def retime_one(config):
    """take_<config>_raw.mkv holds every frame the game presented, once, stamped with the time it reached the desktop. The
    desktop is composed at the display's refresh rate, so a frame of the 60 fps game stays up for a whole number of
    refreshes, 16.7 ms on average. Sampling that at a fixed 60 Hz clock (ffmpeg's fps filter) repeats one frame and drops
    another every time two of them land in the same 16.7 ms slot, although the game made 60 frames every second. So the
    frames are kept in order and each one goes to the 1/60 s slot of its arrival, never before the slot after the
    previous frame's, with JITTER_SLOTS of tolerance for the desktop's arrival jitter. Nothing is interpolated or
    dropped; a frame the game delivered late leaves the frame before it on screen for longer, as it was (the json lists
    every frame shown for 2 or more slots). A gap of STALL_MS or more stops the script (record again).
    The json also keeps the pacing numbers."""
    raw = raw_path(config)
    raw_meta = json.load(open(os.path.splitext(raw)[0] + ".json", encoding="utf-8"))
    pts = sorted(float(x) for x in subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time", "-of", "csv=p=0", raw],
        capture_output=True, text=True, check=True).stdout.split())
    diffs, _ = measure_repeats.frame_differences(raw)
    if len(diffs) + 1 != len(pts):
        sys.exit(f"{config}: {len(pts)} packets but {len(diffs) + 1} decoded frames")
    pts = np.array(pts) - pts[0]
    new = np.concatenate([[True], diffs >= 0.1])
    keep = np.flatnonzero(new & (pts >= TRIM))
    gaps = np.diff(pts[keep]) * 1000.0                          # how long each kept frame stayed up
    slots = (pts[keep] - pts[keep[0]]) * 60.0                   # each kept frame's arrival, in 1/60 s slots
    pos = np.zeros(len(keep), dtype=int)
    for i in range(1, len(keep)):
        pos[i] = max(pos[i - 1] + 1, int(np.floor(slots[i] - JITTER_SLOTS)))
    hold = np.concatenate([np.diff(pos), [1]])                  # output frames each kept frame stays on screen
    first_out = np.concatenate([[0], np.cumsum(hold)])          # the output frame each kept frame starts at
    wanted = int(round(TAKE_SECONDS * 60))
    if first_out[-1] < wanted:
        sys.exit(f"{config}: only {first_out[-1]} output frames after the first {TRIM} s; {wanted} needed")
    used = int(np.searchsorted(first_out, wanted, side="left"))  # kept frames that are written
    keep, gaps, hold = keep[:used], gaps[:used], hold[:used]
    hold[-1] = wanted - first_out[used - 1]
    t0 = pts[keep[0]]

    held = [{"seconds": round(float(first_out[i]) / 60.0, 3), "ms": round(float(gaps[i]), 1), "frames_held": int(hold[i])}
            for i in np.flatnonzero(hold[:-1] >= 2)]
    stalls = [round(float(g), 1) for g in gaps if g >= STALL_MS]
    refresh_ms = 1000.0 / raw_meta["capture_hz"]
    refreshes = np.rint(gaps / refresh_ms).astype(int)
    real = float(pts[keep[-1]] - t0)
    per_second = [int(((pts[keep] >= t0 + k) & (pts[keep] < t0 + k + 1)).sum()) for k in range(int(real))]
    meta = {"config": config, "source": os.path.basename(raw), "frames": wanted, "seconds": wanted / 60.0,
            "capture_hz": raw_meta["capture_hz"], "captured_frames": int(len(pts)),
            "repeated_frames_skipped": int((~new[keep[0]:keep[-1] + 1]).sum()), "trim_seconds": TRIM,
            "game_frames_written": used, "real_seconds": round(real + 1 / 60.0, 3),
            "game_frames_per_real_second_min_max": [min(per_second), max(per_second)],
            "refreshes_on_screen": {str(int(k)): int((refreshes == k).sum()) for k in np.unique(refreshes)},
            "gap_ms_mean_p99_max": [round(float(gaps.mean()), 2), round(float(np.percentile(gaps, 99)), 2),
                                           round(float(gaps.max()), 2)],
            "jitter_slots": JITTER_SLOTS, "output_repeats": int((hold - 1).sum()), "held_frames": held}
    print(json.dumps(meta, indent=1), flush=True)
    if stalls:
        sys.exit(f"{config}: stalled frames: {stalls}: record again")

    out = take_path(config)
    size = 1920 * 1080 * 3 // 2              # one yuv420p frame
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", raw, "-an", "-fps_mode", "passthrough", "-pix_fmt", "yuv420p",
                            "-f", "rawvideo", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", "1920x1080",
                            "-framerate", "60", "-i", "-", "-c:v", "libx264", "-preset", "fast", "-crf", "10",
                            "-pix_fmt", "yuv420p", "-map_metadata", "-1", out], stdin=subprocess.PIPE)
    times = {int(k): int(n) for k, n in zip(keep, hold)}
    index = 0
    while True:
        frame = dec.stdout.read(size)
        if len(frame) < size:
            break
        for _ in range(times.get(index, 0)):
            enc.stdin.write(frame)
        index += 1
    enc.stdin.close()
    if dec.wait() != 0 or enc.wait() != 0:
        sys.exit("ffmpeg failed")
    json.dump(meta, open(os.path.splitext(out)[0] + ".json", "w", encoding="utf-8"), indent=1)
    print("wrote", out, flush=True)


def retime():
    for config in TAKES:
        retime_one(config)


def run(cmd):
    print(" ".join(cmd), flush=True)
    subprocess.check_call(cmd)


def repeats(path):
    """Repeated frames of the finished file (the first and last second are left out: the fades). It must keep the
    smoothness rule: under 2 % and no run of 3."""
    diffs, fps = measure_repeats.frame_differences(path)
    repeat = diffs < 0.1
    part = repeat[int(fps):len(repeat) - int(fps)]
    longest = run_length = 0
    for r in part:
        run_length = run_length + 1 if r else 0
        longest = max(longest, run_length)
    out = {"video": os.path.basename(path), "threshold": 0.1, "frames": int(len(part)), "repeated_frames": int(part.sum()),
           "repeated_percent": round(100.0 * float(part.sum()) / max(1, len(part)), 3), "longest_run": longest}
    # Per take as well, so the "after" part is judged on its own (each take's slice, fades left out).
    per = {}
    step = TAKE_SECONDS - TAKE_FADE
    for k, config in enumerate(TAKES):
        a, b = int((k * step + TAKE_FADE) * fps), int(((k + 1) * step) * fps)
        sl = repeat[a:b]
        lr = r_ = 0
        for r in sl:
            r_ = r_ + 1 if r else 0
            lr = max(lr, r_)
        per[config] = {"frames": int(len(sl)), "repeated_frames": int(sl.sum()),
                       "repeated_percent": round(100.0 * float(sl.sum()) / max(1, len(sl)), 3), "longest_run": lr}
    out["per_take"] = per
    out["pass"] = out["repeated_percent"] < 2.0 and longest < 3
    return out


def gameplay():
    inputs, chain = [], []
    for k, config in enumerate(TAKES):
        inputs.extend(["-i", take_path(config)])
    for k, config in enumerate(TAKES):
        inputs.extend(["-loop", "1", "-framerate", "60", "-t", str(TAKE_SECONDS), "-i",
                       os.path.join(PARTS, f"cap_take_{config}_1080.png")])
    n = len(TAKES)
    for k in range(n):
        chain.append(f"[{k}:v]setsar=1,settb=AVTB[t{k}];[{n + k}:v]format=rgba,fade=t=in:st=0.4:d=0.5:alpha=1[o{k}];"
                     f"[t{k}][o{k}]overlay=0:0:format=auto,format=yuv420p,settb=AVTB[v{k}]")
    prev, offset = "v0", 0.0
    for k in range(1, n):
        offset += TAKE_SECONDS - TAKE_FADE
        chain.append(f"[{prev}][v{k}]xfade=transition=fade:duration={TAKE_FADE}:offset={offset:.3f}[x{k}]")
        prev = f"x{k}"
    total = n * TAKE_SECONDS - (n - 1) * TAKE_FADE
    chain.append(f"[{prev}]fade=t=in:d=0.5,fade=t=out:st={total - 1:.3f}:d=1,format=yuv420p[vout]")
    chain.append(f"[{2 * n}:a]volume=3.0[w];[{2 * n + 1}:a]volume=6.0[b];[w][b]amix=inputs=2:normalize=0,"
                 f"atrim=0:{total:.3f},alimiter=limit=0.9,afade=t=in:d=2,afade=t=out:st={total - 3:.3f}:d=3[aout]")
    run(["ffmpeg", "-hide_banner", "-y", *inputs, "-ss", "20", "-i", WIND, "-ss", "30", "-i", BIRDS,
         "-filter_complex", ";".join(chain),
         "-map", "[vout]", "-map", "[aout]",
         "-c:v", "libx264", "-profile:v", "high", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p", "-r", "60",
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-t", f"{total:.3f}", *ENCODE_TAIL, GAMEPLAY])
    result = repeats(GAMEPLAY)
    print(json.dumps(result, indent=1), flush=True)
    json.dump(result, open(os.path.join(CAPTURES, "gameplay_repeats.json"), "w", encoding="utf-8"), indent=1)
    if not result["pass"]:
        sys.exit("the gameplay video fails the smoothness rule")


def cinematic():
    norm = "fps=30,scale=3840:2160:flags=lanczos,format=yuv420p,setsar=1,settb=AVTB"
    inputs, chains, durations, labels = [], [], [], []
    idx = 0
    for k, item in enumerate(CUT):
        kind, seconds = item[0], item[2] if item[0] != "live" else item[3]
        if kind == "card":
            inputs.extend(["-loop", "1", "-framerate", "30", "-t", str(seconds), "-i", os.path.join(PARTS, item[1])])
            cap = None
        elif kind == "shot":
            d = os.path.join(RENDERS, "SEQ_" + item[1])
            pngs = sorted(f for f in os.listdir(d) if f.endswith(".png"))
            # Movie Render Queue names the frames of a sequence with one camera cut "no shot.NNNN.png".
            stem = pngs[0].rsplit(".", 2)[0]
            if len(pngs) < seconds * 30:
                sys.exit(f"SEQ_{item[1]}: {len(pngs)} frames, {seconds * 30:.0f} needed")
            inputs.extend(["-framerate", "30", "-start_number", "0", "-t", str(seconds), "-i", os.path.join(d, stem + ".%04d.png")])
            cap = item[3]
        else:
            inputs.extend(["-ss", f"{item[2]:.3f}", "-t", str(seconds), "-i", take_path(item[1])])
            cap = item[4]
        if cap:
            inputs.extend(["-loop", "1", "-framerate", "30", "-t", str(seconds), "-i", os.path.join(PARTS, cap)])
            chains.append(f"[{idx}:v]{norm}[c{k}];[{idx + 1}:v]format=rgba,scale=3840:2160,fade=t=in:st=0.6:d=0.6:alpha=1,"
                          f"fade=t=out:st={seconds - 1.2:.2f}:d=0.6:alpha=1[o{k}];"
                          f"[c{k}][o{k}]overlay=0:0:format=auto,format=yuv420p,settb=AVTB[v{k}]")
            idx += 2
        else:
            chains.append(f"[{idx}:v]{norm}[v{k}]")
            idx += 1
        durations.append(seconds)
        labels.append(f"v{k}")
    prev, offset = labels[0], 0.0
    for k in range(1, len(labels)):
        offset += durations[k - 1] - FADE
        chains.append(f"[{prev}][{labels[k]}]xfade=transition=fade:duration={FADE}:offset={offset:.3f}[x{k}]")
        prev = f"x{k}"
    total = sum(durations) - FADE * (len(durations) - 1)
    chains.append(f"[{prev}]fade=t=in:d=1.0,fade=t=out:st={total - 1.5:.3f}:d=1.5[vout]")
    a, b, m = idx, idx + 1, idx + 2
    inputs.extend(["-ss", "5", "-i", WIND, "-ss", "10", "-i", BIRDS, "-i", MUSIC])
    chains.append(f"[{a}:a]atrim=0:{total:.3f},volume=2.0,afade=t=in:d=2,afade=t=out:st={total - 3:.3f}:d=3[amb];"
                  f"[{b}:a]atrim=0:{total:.3f},volume=5.0,afade=t=in:d=2,afade=t=out:st={total - 3:.3f}:d=3[bir];"
                  f"[{m}:a]atrim=0:{total:.3f},volume=0.45,afade=t=in:d=3,afade=t=out:st={total - 4:.3f}:d=4[mus];"
                  f"[amb][bir][mus]amix=inputs=3:normalize=0,alimiter=limit=0.9[aout]")
    out = os.path.join(VIDEO, "NetCostLab_Cinematic_4K.mp4")
    print(f"cinematic: {total:.2f} s", flush=True)
    if not 60.0 <= total <= 68.0:
        sys.exit(f"cinematic: {total:.2f} s is outside the brief's 60-68 s; change CUT")
    run(["ffmpeg", "-hide_banner", "-y", *inputs, "-filter_complex", ";".join(chains), "-map", "[vout]", "-map", "[aout]",
         "-c:v", "libx264", "-profile:v", "high", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p", "-r", "30",
         "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-t", f"{total:.3f}", *ENCODE_TAIL, out])


if __name__ == "__main__":
    {"cards": cards, "retime": retime, "gameplay": gameplay, "cinematic": cinematic}.get(sys.argv[1] if len(sys.argv) > 1 else "",
                                                                             lambda: sys.exit(__doc__))()
