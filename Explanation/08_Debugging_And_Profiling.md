# 08 · Debugging And Profiling: NetCostLab

**Status:** current to the code as built (v1.0): the run's own telemetry (S2), its correctness files (S3) and the C5/C6 counters (S5–S7, §1–§2). Networking Insights drill-downs, `stat net` and the Iris debugging commands were planned for Phases 7–8, which were not run; they are not described here because nothing in this project has used them. §6 covers the Showcase recording (media only). Every command here is for UE 5.8.4.

---

## 1. What one benchmark run leaves behind

A run is started by `Tools\run_bench.py` (through the queue) and writes into `Benchmarks\Raw\<batch>\`, which is git-ignored:

| File | Written by | What it holds |
|---|---|---|
| `<run>_server.csv` | The server's director, with `FCsvProfiler::BeginCapture`/`EndCapture` (`05` D2) | Exactly `-NCLCaptureFrames` rows (1,800 = 60 s at 30 Hz), one per server frame of the measured window. The last row is the metadata: `NCLRunTag`, `NCLConfig`, `NCLClients`, `NCLWorkloadHash`, plus the engine's own keys |
| `<run>_server.json` | The director, after the 5 s settle | Window seconds and frames, long frames and saturated connection-frames. Per connection: player slot, bytes, bytes per second, saturated frames. In C5 also `c5_assigned`, `c5_pending` and `c5_assign_failures` (drones under the prioritiser, drones still waiting for an Iris handle, refused assignments) |
| `<run>_clientNN.json` | Each client's director, on `Dump` | Its slot, the bytes it received, bytes per second, and its frames and fps over the window it saw |
| `<run>_server_truth.csv` | The director, after the window | Every drone state change of the window: drone, `Seq`, target slot, shared-clock time of the frame that applied it |
| `<run>_server_state.csv`, `<run>_clientNN_state.csv` | Server and each client, after the settle | One row per drone, prop and avatar: kind, index or slot, state CRC, position |
| `<run>_clientNN_arrivals.csv` | Each client | Every drone state arrival in the window and the settle: drone, `Seq`, target, time, `first` (a newly relevant actor) |
| `<run>_server.log`, `<run>_clientNN.log` | Every process (`-abslog=`) | The full engine logs |

The committed summary is `Benchmarks\Raw\<batch>_manifest.json`. It holds the exact command lines, the environment, the mask each process inherited, and the statistics of each run listed below.

## 2. The server CSV columns we use

| Column | Meaning | Source |
|---|---|---|
| `Exclusive/GameThread/ServerReplicateActors` | This frame's replication decision, in every system: legacy, Replication Graph and Iris all run inside it | `NetDriver.cpp:1210–1214, 1373–1378` (`01b` #10) |
| `Exclusive/GameThread/NetworkOutgoing` | The rest of the net driver's flush, which sends the packets | `NetDriver.cpp:1172` |
| `NetFlushMs` (derived) | The two columns above, added per frame by `csv_stats.py`. This is **server ms per net tick**, the headline CPU metric | `01` §6.4 |
| `Exclusive/GameThread/NetworkIncoming` | Packets in (client acks and control messages); context only | The engine's CSV timers |
| `NetCostLab/BusyMsPrevFrame` | The previous frame's busy time: its delta minus the time the server slept (`FApp::GetDeltaTime() − FApp::GetIdleTime()`) | `UnrealEngine.cpp:3156` |
| `NetCostLab/OutBytes` | Bytes sent to all clients in this frame: the sum of the `OutTotalBytes` deltas | `05` D2 |
| `NetCostLab/SatConnections` | Connections whose tick ended saturated this frame (the engine's `IsNetReady() == false` count) | `NetConnection.cpp:5110` |
| `NetCostLab/Clients` | Connections sampled; constant within a run | `05` D2 |
| `NetCostLab/LegacyFocusBoosts` | C6: how many drone priorities the focus rule raised in `ANCLDrone::GetNetPriority` this frame; 0 in every other configuration. The column is in the CSV file; `csv_stats.py` does not summarise it by default (pass `--columns`) | `05` F1 |
| `NetCostLab/GameplayFocusBoosts` | C5: how many priorities the gameplay prioritiser raised this frame, summed over all connections; 0 in every other configuration. Also not in the default summary | `05` F2, F3 |
| `FrameTime` | The engine's frame time | The engine |
| `EVENTS` | `NetCostLab/BenchStart` (first captured frame), `NetCostLab/BenchEnd` (last captured frame), and engine events such as `GC` | `06` §19 |

## 3. Reading a capture

```
python -I Tools\csv_stats.py Benchmarks\Raw\<batch>\<run>_server.csv
python -I Tools\csv_stats.py --selftest
```

For each column, the script prints the median, p95, p99, max and mean (linear-interpolation percentiles). It also prints the frame count, whether the file was finalised, and the events it found. `run_bench.py` stores the same numbers for each run in the manifest.

## 3a. Reading a run's correctness

```
python -I Tools\divergence.py Benchmarks\Raw\<batch> <run>
python -I Tools\divergence.py --selftest <scratch folder>
```

Prints the run's changes, the staleness of state changes (threat and ambient: median, p95, p99 in ms), the merged position error (cm) and age (ms) per class, and the totals of final mismatches, relevancy misses, changes not received and first states. `run_bench.py` stores the same block per run in the manifest (`correctness`).

## 4. The director's log lines

These are in `<run>_server.log`, category `LogNetCostLab`:

| Line | Meaning |
|---|---|
| `NCL workload: seed=… drones=… props=… hash=0x…` | The workload that was spawned. Equal hashes mean equal workloads |
| `NCL bench: config=… tag=… waiting for N clients, capture F frames` | The director is active |
| `NCL bench: phase K at T s` | A phase change: 1 warm-up, 2 capture, 3 settle, 4 dump |
| `NCL bench: window closed after F frames, S s, L long frames` | The measured window. A long frame is one longer than two net ticks |
| `NCL bench: done (all clients left)` or `(timeout)` | Why the server ended the run |

`-NCLCountLog=SEC` adds `NCL counts: netmode=… drones=… props=… avatars=…` to every process (`05` C7). The step checks use it; measured runs do not.

## 5. When a run is invalid

`run_bench.py` marks a run invalid, and its record says why, when any of these happens:
- the server did not listen, or did not end by itself within its time budget;
- any process exited with a code other than 0;
- a report is missing or unreadable;
- the CSV does not hold exactly `--capture-frames` frames;
- a client's frame rate was outside 27.3–33 fps: either the 30 fps cap did not hold (`07` S2-8), or the client was starved of CPU.

## 6. Showcase media: how the real-time capture was checked (Stage B, 2026-12-23; media only)

Nothing in this section is a result of the project. These are checks that the **recording** is honest and smooth. The live numbers in the gameplay video are each run's own, on one PC that also renders and records, and the picture says so; every number in a caption or on a card is from `09` (batch `2026-11-21_110518_finalb`).

**Why a real-time capture at all.** The Movie Render Queue shots run on one machine without a network, so they can't show what a *client* holds. The recording shows one real client: a dedicated server (the editor binary, as on the bench), seven headless clients and one rendering client, all with the bench's own switches for C1 or C5 (`05` H8). It is the packaged Showcase build (`Build_Showcase\`); the bench package `Build\` is not used and not changed.

**The probes.** `capture_gameplay.py --config <cfg> --probe` runs the same processes as a take, with the CSV profiler on in the rendering client; the frames after the join and the shader work are read. Goal: hold 60 fps with GPU time to spare. The steps, all at 1920×1080 with a 60 fps cap:

| Queue job | Config | Plants drawn | Resolution scale | Change since the row before | Frame median | GPU median |
|---|---|---|---|---|---|---|
| `20261223_144630_aefbcb` | C5 | 100 % | default | Virtual shadow maps; global illumination, reflections and shadows at High instead of Epic | 28.2 ms | 26.2 ms |
| `20261223_144922_21b112` | C5 | 45 % | 75 % | Fewer plants, lower resolution scale, effects at High | 20.7 ms | 19.5 ms |
| `20261223_145416_505c2a` | C5 | 45 % | 75 % | The drones' parts taken out of the global distance field | 18.7 ms | 17.6 ms |
| `20261223_145626_f8e378` | C5 | 45 % | 75 % | The thinned plants taken out of it too | **16.68 ms** (p99 19.7) | **9.91 ms** |
| `20261223_145740_1ec25e` | C5 | 70 % | 87 % | More plants and resolution, to use the time won: too much | 17.1 ms | 16.1 ms |
| `20261223_150523_615059` | C1 | 45 % | 77 % | The takes' own settings | 16.65 ms (p99 20.2) | 10.88 ms |

- **The pass breakdown found the cost.** Job `20261223_145059_8cd4c6` ran the second row's settings with `r.GPUCsvStatsEnabled=1`: updating the global distance field took 5.95 ms of GPU time a frame. 256 moving drones and about 220,000 plants kept changing it (`05` G3, G5; `07` B-12).
- **The takes use 45 % of the plants and these settings:** `r.Shadow.Virtual.Enable=1`, `sg.GlobalIlluminationQuality=2`, `sg.ReflectionQuality=2`, `sg.ShadowQuality=2`, `sg.EffectsQuality=2`, `r.ScreenPercentage=77`. They are set with `-dpcvars=` for that one process. The film and the stills use the project's own settings and every plant, so the gameplay video looks plainer than the film.
- C5 was not probed again at 77 %; its final take holds 58–61 game frames in every second (below).

**The takes** (`capture_gameplay.py --config <cfg> --keep 0.45 --cvars …`, jobs `20261223_150232_afee6c` C5 and `20261223_150400_feb6d7` C1, 75 s each, nothing else running on the machine). When the client has the truth, 15 s more pass; then 27 s of the window are recorded at the display's 165 Hz. The same seed and the same waiting time give both takes the same stretch of the same player's path. An earlier take (`20261223_145857_97083a`) was discarded: its window was scaled by Windows (`07` B-10).

**Verified on the files** (`make_videos.py retime` → `take_<cfg>_60.json`; `gameplay` → `gameplay_repeats.json`):

| Take | Captured frames | Game frames written (25 s) | Game frames per real second | Gaps between presented frames: mean / p99 / max | Output frames held |
|---|---|---|---|---|---|
| C1 | 1,584 | 1,476 | 56–60 | 16.93 / 36.0 / 37.0 ms | 24 |
| C5 | 1,593 | 1,489 | 58–61 | 16.79 / 36.0 / 37.0 ms | 11 |

- Finished file `NetCostLab_Gameplay_1080p60.mp4` (1920×1080, 60 fps, 49.5 s): **32 repeated frames of 2,849 checked (1.12 %), longest run 1.** Per take: C1 22 of 1,440 (1.53 %), C5 11 of 1,440 (0.76 %). The rule is under 2 % and no run of 3.
- C1's take holds more frames than C5's. That says nothing about C1: both are single runs of a client that draws a full scene and shares the PC with the server, seven clients and the recorder. No conclusion is drawn from their frame rates.

**How to repeat it.** Package the Showcase (`package_showcase.bat`, through the queue), then `capture_gameplay.py --config <cfg> --probe --keep … --cvars …` through the queue and read the `PROBE` line; then the same without `--probe`, on an otherwise idle machine; then `make_videos.py retime` and `gameplay`.
