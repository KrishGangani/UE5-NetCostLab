"""Collect the Showcase screenshots (media only; plain Python + Pillow + ffmpeg, no engine).

    python -I make_stills.py raw
        Movie Render Queue 4K stills (the SEQ_Stills_<group> sequences rendered with CFG_Still) ->
        Portfolio/Screenshots/Raw/<nn>_<name>.png (full 3840x2160, git-ignored) and
        Media/Screenshots/Raw/<nn>_<name>_web.jpg (1920 px, committed).
    python -I make_stills.py debug VIDEO SECONDS NAME [SECONDS NAME ...]        (NAME with its number: 13_debug_C1)
        Frames of a real-time take of the packaged build (1920x1080, with stat unitgraph, the error lines and the view's status lines)
        -> the same two folders. Movie Render Queue cannot show them: see Explanation/08, "Showcase media pipeline".
    python -I make_stills.py compare
        Before/after card: a frame of the C1 take and one of the C5 take side by side, each with the view's status lines
        cut from the same frame -> Annotated/09_before_after.
    python -I make_stills.py cover
        The 4:3 part of a film frame (COVER) used for the upload kit's cover -> _wip/cover_source.png (input of fiverr_kit.json).
    python -I make_stills.py annotated
        Runs Tools/annotate.py on Tools/showcase/annotations.json (full PNGs to Portfolio/Screenshots/Annotated) and copies
        the 1920 px _web.jpg files to Media/Screenshots/Annotated; then the real-time frames' captions.
Every file is written fresh by Pillow, so no metadata from the renderer is carried over.
Copied from UE5-GCBudget's Showcase pipeline.
"""
import json
import os
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
RENDERS = os.path.join(ROOT, "NetCostLab", "Saved", "MovieRenders")
FULL = os.path.join(ROOT, "Portfolio", "Screenshots")
WEB = os.path.join(ROOT, "Media", "Screenshots")
CAPTURES = os.path.join(ROOT, "Portfolio", "Video", "_capture")
COVER = ("SEQ_S05_orbit_threats", 0, 420)     # the cover's film frame (sequence, frame) and the left edge of its 4:3 part
# Where the view's second and third status lines (actors held, position error) stand in a 1920x1080 real-time frame.
HUD_CROP = (50, 182, 1180, 252)
# Annotated real-time frames: (raw still, name, kicker, title, note). No number is added from the capture: the numbers in
# the picture are the game's own on-screen values, which are illustrative; the numbers in the notes are the bench's.
DEBUG_ANNOTATED = (
    ("13_debug_C1", "07_debug_C1_annotated", "Real time  \u00b7  C1, legacy replication",
     "Legacy: no gameplay priority.",
     "Orange beams: the drones attacking this player. Live values illustrative; bench: attack staleness 38.5 / 37.9 ms."),
    ("14_debug_C5", "08_debug_C5_annotated", "Real time  \u00b7  C5, Iris + gameplay-aware prioritiser",
     "The drones attacking you come first.",
     "The same client, the same workload. Live values illustrative; bench: attack staleness 13.0 / 19.1 ms, others p95 305 ms."))


def save_pair(img, kind, stem):
    os.makedirs(os.path.join(FULL, kind), exist_ok=True)
    os.makedirs(os.path.join(WEB, kind), exist_ok=True)
    img = img.convert("RGB")
    img.save(os.path.join(FULL, kind, stem + ".png"), optimize=True)
    web = img.resize((1920, round(img.height * 1920 / img.width)), Image.LANCZOS)
    web.save(os.path.join(WEB, kind, stem + "_web.jpg"), quality=90, subsampling=0)
    print(f"{kind}/{stem}: {img.width}x{img.height}")


def raw():
    data = json.load(open(os.path.join(HERE, "shots.json"), encoding="utf-8"))
    for group in data["stills"]:
        folder = os.path.join(RENDERS, "SEQ_Stills_" + group["name"])
        for i, s in enumerate(group["cams"]):
            # Every still is a 2-frame camera cut; Movie Render Queue names the cuts "no shot(1)", "no shot(2)", ... (a
            # group with one camera: "no shot"). The second frame of each cut is kept: a follow camera takes its new
            # settings during the first frame, so that frame blends the previous still into this one. The camera's name
            # carries its number: "P05_crate_lamp" -> 05_crate_lamp.
            src = os.path.join(folder, f"no shot({i + 1}).{2 * i + 1:04d}.png")
            if not os.path.exists(src):
                src = os.path.join(folder, f"no shot.{2 * i + 1:04d}.png")
            if os.path.exists(src):
                number, name = s["name"].split("_", 1)
                save_pair(Image.open(src), "Raw", f"{number[1:]}_{name}")
            else:
                print("missing", src)


def grab(video, seconds):
    tmp = os.path.join(ROOT, "_wip", "frame.png")
    os.makedirs(os.path.dirname(tmp), exist_ok=True)
    subprocess.check_call(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{float(seconds):.3f}", "-i", video,
                           "-frames:v", "1", tmp])
    return Image.open(tmp).convert("RGB")


def debug(video, pairs):
    for k in range(0, len(pairs), 2):
        save_pair(grab(video, pairs[k]), "Raw", pairs[k + 1])


def compare(t_before=10.8, t_after=10.8):
    """Before/after card from the real-time takes: the C1 take beside the C5 take. Each side is the whole frame at a third
    of its size and, under it, a 1:1 part of the middle of the same frame (the player and the drones round it) and two of
    the view's status lines. 1440x1080, so it also crops to 4:3 cleanly; the top-right corner stays empty for the upload kit's
    author mark. Nothing is drawn over the frames."""
    card = Image.new("RGB", (1440, 1080), (8, 7, 9))
    d = ImageDraw.Draw(card)
    fonts = os.path.join(ROOT, "Tools", "fonts")

    def tracked(x, y, text, f, fill, gap):
        for ch in text:
            d.text((x, y), ch, font=f, fill=fill)
            x += d.textlength(ch, font=f) + gap

    tracked(40, 44, "REAL-TIME CAPTURE  \u00b7  ONE OF 8 CLIENTS  \u00b7  LIVE VALUES ILLUSTRATIVE",
            ImageFont.truetype(os.path.join(fonts, "Inter-Medium.ttf"), 15), (170, 170, 170), 3)
    f = ImageFont.truetype(os.path.join(fonts, "Inter-SemiBold.ttf"), 22)
    small = ImageFont.truetype(os.path.join(fonts, "Inter-Regular.ttf"), 17)
    w = 640
    sides = (("C1", t_before, "BEFORE  \u00b7  C1", "Legacy replication. Bench attack staleness: 38.5 / 37.9 ms."),
             ("C5", t_after, "AFTER  \u00b7  C5", "Iris + prioritiser. Bench: 13.0 / 19.1 ms; others p95 305 ms."))
    for k, (config, t, label, note) in enumerate(sides):
        x = 40 + 720 * k
        frame = grab(os.path.join(CAPTURES, f"take_{config}_60.mkv"), t)
        tracked(x, 110, label, f, (255, 128, 56), 4)
        card.paste(frame.resize((w, 360), Image.LANCZOS), (x, 160))
        card.paste(frame.crop((640, 400, 1280, 760)), (x, 534))
        hud = frame.crop(HUD_CROP)
        h = round(hud.height * w / hud.width)
        card.paste(hud.resize((w, h), Image.LANCZOS), (x, 908))
        d.text((x, 908 + h + 16), note, font=small, fill=(190, 190, 190))
    save_pair(card, "Annotated", "09_before_after")


def cover():
    """The upload kit's cover uses a 4:3 part (2880x2160 of 3840x2160) of film frame COVER. The lower half is darkened towards the
    bottom edge (to 40 % brightness) so the title and the numbers read over the ground; the cover is a designed image, the
    rendered frame stays as it is."""
    out = os.path.join(ROOT, "_wip", "cover_source.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    sequence, number, left = COVER
    folder = os.path.join(RENDERS, sequence)
    name = sorted(f for f in os.listdir(folder) if f.endswith(".png"))[number]
    img = np.asarray(Image.open(os.path.join(folder, name)).convert("RGB").crop((left, 0, left + 2880, 2160)), dtype=np.float32)
    rows = np.linspace(0.0, 1.0, img.shape[0], dtype=np.float32)
    shade = 1.0 - 0.6 * np.clip((rows - 0.42) / 0.5, 0.0, 1.0) ** 1.3
    Image.fromarray(np.clip(img * shade[:, None, None], 0, 255).astype(np.uint8)).save(out)
    print("wrote", out)


def annotated():
    spec = os.path.join(HERE, "annotations.json")
    subprocess.check_call([sys.executable, "-I", os.path.join(ROOT, "Tools", "annotate.py"), spec])
    out = os.path.join(HERE, json.load(open(spec, encoding="utf-8"))["out_dir"])
    os.makedirs(os.path.join(WEB, "Annotated"), exist_ok=True)
    for f in os.listdir(out):
        if f.endswith("_web.jpg"):
            shutil.move(os.path.join(out, f), os.path.join(WEB, "Annotated", f))
            print("Annotated/" + f)
    debug_annotated()


def debug_annotated():
    """The real-time frames get the gameplay video's caption (make_videos.caption), not annotate.py's: that one sits
    bottom-left over a full-width gradient, which is where the engine draws its frame-time graph. This caption starts to
    the right of the graph and leaves it as bright as the game drew it."""
    sys.path.insert(0, HERE)
    import make_videos
    tmp = os.path.join(ROOT, "_wip", "overlay.png")
    mark_font = ImageFont.truetype(os.path.join(ROOT, "Tools", "fonts", "Inter-Medium.ttf"), 14)
    for source, name, kicker, title, note in DEBUG_ANNOTATED:
        make_videos.caption(tmp, kicker, title, note, 1920, 1080, dark=True, left=make_videos.LIVE_LEFT)
        img = Image.alpha_composite(Image.open(os.path.join(FULL, "Raw", source + ".png")).convert("RGBA"), Image.open(tmp))
        d = ImageDraw.Draw(img)
        mark = "KRISH GANGANI  \u00b7  UE5  \u00b7  NETCOSTLAB"
        x = 1920 - 95 - sum(d.textlength(ch, font=mark_font) + 3 for ch in mark)
        for ch in mark:
            d.text((x, 1050), ch, font=mark_font, fill=(255, 255, 255, 200))   # under the caption's note line
            x += d.textlength(ch, font=mark_font) + 3
        save_pair(img, "Annotated", name)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "raw":
        raw()
    elif cmd == "debug":
        debug(sys.argv[2], sys.argv[3:])
    elif cmd == "compare":
        compare(*(float(a) for a in sys.argv[2:4]))
    elif cmd == "cover":
        cover()
    elif cmd == "annotated":
        annotated()
    else:
        sys.exit(__doc__)
