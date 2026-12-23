"""Real-time capture of the networked Showcase for the gameplay video (media only; run it through the queue).

    python -I -u Tools/showcase/capture_gameplay.py --config C1 [--wait 12] [--seconds 27]
    python -I -u Tools/showcase/capture_gameplay.py --config C5 --probe

One take of one replication configuration, with the bench's own setup on the Showcase map:
  1. The dedicated server (the editor binary with -server, as in every bench run: the launcher engine cannot build a
     Server target) opens the Showcase map with the configuration's switches, read from Tools/run_bench.py (CONFIGS), and
     the bench's 1 MB/s per client. Its director waits for 8 clients, warms up, then publishes the run's clock anchor.
  2. Seven headless clients (the packaged Showcase build, -nullrhi, 30 fps cap) join, as on the bench.
  3. The eighth client is the same packaged build, rendering in a borderless 1920x1080 window at the top-left of the
     display with a 60 fps cap (-NCLClientFPS=60, the bench client's own switch). ANCLShowcaseView dresses the replicated
     actors it holds; with -NCLShowcaseHud it draws a line from every shown drone to its true position and prints the
     live position error. "stat unitgraph" adds the frame-time lines and graph.
  4. Once that client has the truth and --wait more seconds have passed (shaders, Lumen and the window settle), --seconds
     of the window are recorded with ffmpeg's gfxcapture source (Windows Graphics Capture: it follows the window, not the
     desktop). Every frame the game presents is written once, with the time it reached the desktop (-fps_mode passthrough;
     max_framerate = the display's refresh rate). make_videos.py "retime" turns the frames into a 60 fps file. NVENC, CQ 14.
  5. Every process this script started is stopped by its id; <out>.json records the settings.
Probe (--probe): no recording. The rendering client runs the CSV profiler (-csvCaptureFrames=, CsvProfiler.cpp:5177) and
  exits when it is complete (-ExitAfterCsvProfiling, :4309); the frame, game, render-thread and GPU times after the first
  --probe-skip frames are printed.
Cores: server and rendering client on the performance cores, headless clients on the efficiency cores (netlab_env.py).
Render cost: --cvars is set for the rendering client's process only, with device-profile priority (-dpcvars=,
  DeviceProfileManager.cpp:737-768); --keep thins the scattered plants (-NCLScatterKeep). No config file is written.
The results of this project come from the benchmark batches (Benchmarks/), never from this capture: here one PC also renders.
Copied from UE5-GCBudget's Showcase pipeline; the server and client set-up is this project's.
"""
import argparse
import csv
import ctypes
import datetime as dt
import glob
import json
import os
import statistics
import subprocess
import sys
import time

# Per-monitor-v2 DPI awareness for this script, so window rectangles are physical pixels.
ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "Tools"))          # python -I leaves it off the path
import netlab_env as env  # noqa: E402
import run_bench  # noqa: E402

GAME_DIR = os.path.join(ROOT, "Build_Showcase", "Windows", "NetCostLab")
EXE = os.path.join(GAME_DIR, "Binaries", "Win64", "NetCostLab.exe")
CSV_DIR = os.path.join(GAME_DIR, "Saved", "Profiling", "CSV")
CAPTURES = os.path.join(ROOT, "Portfolio", "Video", "_capture")
RUN_DIR = os.path.join(CAPTURES, "run")
MAP = "/Game/Showcase/Maps/Showcase"
CLIENTS = 8
W, H = 1920, 1080
TIMES = ("FrameTime", "GameThreadTime", "RenderThreadTime", "GPUTime")
DISTANCE_FIELDS = "-ini:Engine:[/Script/Engine.RendererSettings]:r.GenerateMeshDistanceFields=True"


def find_window(timeout_s):
    """The rendering client's top-level window (class UnrealWindow; the other processes have none) once its client area
    is W x H at the top-left of the screen and has kept the same size for three polls; (hwnd, client rect in pixels)."""
    user32 = ctypes.windll.user32
    end = time.time() + timeout_s
    hwnd, client, same = None, None, 0
    while time.time() < end:
        hwnd = user32.FindWindowW("UnrealWindow", None)
        if hwnd:
            rect = (ctypes.c_long * 4)()
            user32.GetClientRect(hwnd, rect)
            pt = (ctypes.c_long * 2)(0, 0)
            user32.ClientToScreen(hwnd, pt)
            now = (pt[0], pt[1], rect[2], rect[3])
            same = same + 1 if now == client else 0
            client = now
            if same >= 2 and client == (0, 0, W, H):
                break
        time.sleep(0.5)
    return hwnd, client


def display_refresh_hz():
    """The primary display's refresh rate (GetDeviceCaps VREFRESH = 116)."""
    hdc = ctypes.windll.user32.GetDC(0)
    hz = ctypes.windll.gdi32.GetDeviceCaps(hdc, 116)
    ctypes.windll.user32.ReleaseDC(0, hdc)
    return hz if hz > 1 else 60


def network_args():
    return run_bench.network_args(argparse.Namespace(rate=run_bench.SCENARIO_RATE["A"], loss=0))


def server_command(config, log):
    """The bench server's command line (run_bench.server_command) with the Showcase map and an hour's window."""
    spec = run_bench.CONFIGS[config]
    command = [env.PROJECT, MAP, "-server", f"-abslog={log}", f"-UseIrisReplication={spec['iris']}",
               "-dpcvars=" + ",".join(spec["cvars"])] + network_args()
    if spec["ini"]:
        command.append("-ini:Engine:" + ",".join(spec["ini"]))
    return command + [f"-NCLClients={CLIENTS}", "-NCLWarmup=5", "-NCLCaptureFrames=108000", f"-NCLRunTag=showcase_{config}",
                      f"-NCLConfig={config}", f"-NCLOutDir={RUN_DIR}"] + spec["args"] + env.COMMON_ARGS


def client_command(config, index, log):
    return ["127.0.0.1", f"-abslog={log}", f"-UseIrisReplication={run_bench.CONFIGS[config]['iris']}"] + network_args() + \
        [f"-NCLRunTag=showcase_{config}", f"-NCLOutDir={RUN_DIR}", f"-NCLClientIndex={index}"] + env.COMMON_ARGS


def headless_command(config, index, log):
    return client_command(config, index, log) + ["-nullrhi", f"-NCLClientFPS={run_bench.CLIENT_FPS}"]


def rendering_command(args, log):
    # A packaged game is not DPI aware by default ([/Script/Engine.UserInterfaceSettings] bAllowHighDPIInGameMode=False,
    # BaseEngine.ini, read by FSlateApplication::InitHighDPI), so on a scaled display Windows would stretch the back
    # buffer. Turning it on for this run makes -ResX/-ResY physical pixels. The bench's common arguments hold -unattended, and
    # an unattended run needs the second key too (WindowsPlatformApplicationMisc.cpp, SetHighDPIMode); without it the window
    # was 2880x1620 at 150 % scaling and the recording held one corner of it. -ForceRes stops the engine shrinking the window
    # to fit the work area (GameEngine.cpp:413-414). -novsync: UnrealEngine.cpp:2559. -FORCELOGFLUSH
    # (OutputDeviceFile.cpp:575) writes every log line at once, so this script sees the truth arrive when it does.
    return client_command(args.config, CLIENTS - 1, log) + \
        ["-windowed", f"-ResX={W}", f"-ResY={H}", "-ForceRes", "-WinX=0", "-WinY=0",
         "-ini:Engine:[/Script/Engine.UserInterfaceSettings]:bAllowHighDPIInGameMode=True,"
         "[/Script/Engine.UserInterfaceSettings]:bAllowHighDpiWhenUnattended=True",
         "-ini:Game:[/Script/EngineSettings.GeneralProjectSettings]:bUseBorderlessWindow=True", DISTANCE_FIELDS,
         "-novsync", "-FORCELOGFLUSH", f"-NCLClientFPS={args.max_fps}", f"-NCLConfig={args.config}", "-NCLShowcaseHud",
         f"-NCLScatterKeep={args.keep}", f"-NCLCamRadius={args.cam[0]:g}", f"-NCLCamHeight={args.cam[1]:g}",
         f"-NCLCamSpeed={args.cam[2]:g}", f"-NCLCamStart={args.cam[3]:g}", "-ExecCmds=stat unitgraph"] + \
        ([f"-dpcvars={args.cvars}"] if args.cvars else []) + \
        ([f"-csvCaptureFrames={args.probe_frames}", "-ExitAfterCsvProfiling"] if args.probe else [])


def summarize(values):
    v = sorted(values)
    return {"median": round(statistics.median(v), 2), "p99": round(v[int(0.99 * (len(v) - 1))], 2), "max": round(v[-1], 2)}


def report_probe(before, skip):
    new = sorted(set(glob.glob(os.path.join(CSV_DIR, "*.csv"))) - before, key=os.path.getmtime)
    if not new:
        print("probe: no CSV written", flush=True)
        return 3
    csv.field_size_limit(1 << 30)            # the CSV's last row holds the run's metadata in one long field
    with open(new[-1], newline="", encoding="utf-8", errors="replace") as f:
        rows = list(csv.reader(f))
    col = {name: rows[0].index(name) for name in TIMES}
    values = {name: [] for name in TIMES}
    for row in rows[1 + skip:]:
        try:
            frame = {k: float(row[i]) for k, i in col.items()}
        except (ValueError, IndexError):
            continue                          # the metadata rows at the end
        for k in TIMES:
            values[k].append(frame[k])
    frames = values["FrameTime"]
    print("PROBE", json.dumps({"frames": len(frames), "over_17_5_ms": sum(v > 17.5 for v in frames),
                               "over_25_ms": sum(v > 25.0 for v in frames), **{k: summarize(v) for k, v in values.items()}}), flush=True)
    return 0


def record(args, out):
    """The eighth client is up and has the truth: find its window and record it."""
    hwnd, client = find_window(60)
    if not hwnd:
        print("no game window", flush=True)
        return 2, None
    print(f"window {hwnd:#x}, client area (x, y, w, h) = {client}", flush=True)
    if client != (0, 0, W, H):
        print(f"client area is not {W}x{H} at 0,0; refusing to record a scaled or clipped capture", flush=True)
        return 4, None
    hz = display_refresh_hz()
    ff = ["ffmpeg", "-hide_banner", "-y", "-f", "lavfi",
          "-i", f"gfxcapture=hwnd={hwnd}:capture_cursor=0:max_framerate={hz},hwdownload,format=bgra",
          "-t", str(args.seconds), "-fps_mode", "passthrough", "-c:v", "h264_nvenc", "-preset", "p5", "-tune", "hq",
          "-rc", "vbr", "-cq", "14", "-b:v", "0", "-pix_fmt", "yuv420p", "-map_metadata", "-1", out]
    print("FFMPEG", " ".join(ff), flush=True)
    start = dt.datetime.now(dt.timezone.utc)
    code = subprocess.call(ff)
    return code, {"config": args.config, "clients": CLIENTS, "capture_start_utc": start.isoformat(), "seconds": args.seconds,
                  "wait_seconds": args.wait, "max_fps": args.max_fps, "cvars": args.cvars, "scatter_keep": args.keep,
                  "camera_radius_height_speed_start": args.cam, "capture_hz": hz, "ffmpeg_exit": code}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True, choices=["C1", "C4", "C5"], help="replication configuration (run_bench.CONFIGS)")
    ap.add_argument("--seconds", type=float, default=27.0)
    ap.add_argument("--wait", type=float, default=15.0, help="seconds between the truth arriving and the recording")
    ap.add_argument("--max-fps", type=int, default=60)
    ap.add_argument("--cvars", default="", help="-dpcvars= of the rendering client only")
    ap.add_argument("--keep", type=float, default=1.0, help="-NCLScatterKeep: share of the scattered plants drawn")
    ap.add_argument("--cam", type=float, nargs=4, default=[1100.0, 520.0, 5.0, 200.0], metavar=("RADIUS", "HEIGHT", "SPEED", "START"))
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--probe-frames", type=int, default=4200)
    ap.add_argument("--probe-skip", type=int, default=2400, help="first frames of the probe left out (join and warm-up)")
    ap.add_argument("--out")
    args = ap.parse_args()
    out = args.out or os.path.join(CAPTURES, f"take_{args.config}_raw.mkv")
    os.makedirs(RUN_DIR, exist_ok=True)
    logs = [os.path.join(RUN_DIR, f"{args.config}_{name}.log") for name in ["server"] + [f"client{i}" for i in range(CLIENTS)]]
    for path in logs:
        if os.path.exists(path):
            os.remove(path)
    csv_before = set(glob.glob(os.path.join(CSV_DIR, "*.csv")))
    server_mask, client_mask = env.server_and_client_masks()
    processes, meta, code = [], None, 1
    try:
        command = server_command(args.config, logs[0])
        print("SERVER", " ".join(command), flush=True)
        processes.append(env.launch_pinned(server_mask, env.EDITOR_CMD, command)[0])
        if not env.wait_for_text(logs[0], "IpNetDriver listening on port", 240.0):
            print("the server did not listen", flush=True)
            return 5
        for index in range(CLIENTS - 1):
            processes.append(env.launch_pinned(client_mask, EXE, headless_command(args.config, index, logs[1 + index]))[0])
        command = rendering_command(args, logs[CLIENTS])
        print("CLIENT", " ".join(command), flush=True)
        viewer = env.launch_pinned(server_mask, EXE, command)[0]
        processes.append(viewer)
        env.restore_full_affinity()
        if not env.wait_for_text(logs[CLIENTS], "NCL showcase: truth ready", 180.0):
            print("the rendering client never received the clock anchor", flush=True)
            return 5
        if args.probe:
            viewer.wait(timeout=300)
            code = report_probe(csv_before, args.probe_skip)
        else:
            time.sleep(args.wait)
            code, meta = record(args, out)
        dead = [i for i, p in enumerate(processes[:-1]) if p.poll() is not None]
        if dead:
            print(f"processes ended early (0 = server): {dead}", flush=True)
            code = code or 6
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                env.kill_tree(process)
        env.restore_full_affinity()
    if meta:
        with open(os.path.splitext(out)[0] + ".json", "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=1)
        print("META", json.dumps(meta), flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main())
