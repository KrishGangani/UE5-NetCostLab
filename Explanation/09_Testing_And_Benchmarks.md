# 09 · Testing And Benchmarks: NetCostLab

**Rule:** every check is recorded with its date, its exact command and its result, **including failures**. The full functional and benchmark sections are filled in during Phases 5–8. Results from earlier phases are recorded as they happen.

**How these checks ran:** one queue job (`tools\ue_queue.py`, job `20261121_014448_2ec3e9`, 442 s, exit 0), started by `Tools\foundation_job.py`, ran the Phase 2 probe and every Phase 4 check in dependency order (`05` B3). The probe ran after the editor build because the `.uproject` already listed the C++ module. Manifests in `Benchmarks\Raw\`: `2026-11-21_022445_foundation_manifest.json` (all steps), `2026-11-21_022542_probe_manifest.json` (P2-1), `2026-11-21_023102_f4_manifest.json` (F4). The probe manifest was passed through `sanitize()` again after the extended version (computer and user names) was written, before any commit.

| Step | Command (from `P05_NetCostLab\`) |
|---|---|
| F1/F2 | `Tools\build.bat NetCostLabEditor Development` |
| P2-1 | `python -I -u Tools\probe_net.py` |
| F1 | `Tools\build.bat NetCostLab Development` |
| F3a | `Tools\package.bat Development` |
| F3b | `Tools\smoke_game.bat packaged` |
| F4 | `python -I -u Tools\probe_net.py --client packaged --setups legacy_push,iris --skip-server-target --label f4` |

Affinity in every networked step, read back from Windows per process: server `0xFFFF` (P-cores), clients `0xFF0000` (E-cores).

---

## Phase 2 · Probe P2-1: what the launcher engine can run (2026-11-21)

| # | Check | Result |
|---|---|---|
| P2-1a | **Build a Server target** (`Build.bat NetCostLabServer Win64 Development`) | ❌ **Refused by design of the engine distribution**, in 1.1 s, exit 6: "Server targets are not currently supported from this engine distribution." This is the line predicted by `UEBuildTarget.cs:1404` (`01b` #1). Nothing was compiled |
| P2-1b | **Editor binary as a dedicated server, legacy + push model** (`-server -UseIrisReplication=0 -dpcvars=Net.IsPushModelEnabled=1`), 2 headless editor-binary clients | ✅ Listening after 40.2 s (cold start); both clients joined and were welcomed by 63.5 s. Server log: "InitBase GameNetDriver … using replication model **Generic**"; "ReplicationDriverClass is null! Not using ReplicationDriver."; "Bringing World … up for play (**max tick rate 30**)" (the dedicated-server cap, `01b` #4); `Net.IsPushModelEnabled = "true" LastSetBy: DeviceProfile` (so `-dpcvars` works, and push model exists in the editor binary, `01b` #2); `net.Iris.PushModelMode = "2"`. Clients: "max tick rate 0" (uncapped). **0 errors** in all three logs |
| P2-1c | **Replication Graph** (`-ini:Engine:[/Script/OnlineSubsystemUtils.IpNetDriver]:ReplicationDriverClassName=/Script/ReplicationGraph.BasicReplicationGraph`) | ✅ Listening after 9.6 s, joined by 20.3 s. "…using replication model **BasicReplicationGraph**"; `Net.RepGraph.PrintGraph` printed `ReplicationGraphNode_GridSpatialization2D_0`. 0 errors |
| P2-1d | **Iris** (`-UseIrisReplication=1 -dpcvars=Net.IsPushModelEnabled=1` on server and clients) | ✅ **Works**, with a finding. Listening after 10.8 s, joined by 23.4 s. "…using replication model **Iris**"; "Iris ReplicationSystem[0] … is created" on server and both clients. `net.Iris.UseIrisReplication` still reads `"0"`: the command line forces the system without changing the cvar (`01b` #5). **❌ Finding:** a handled ensure on server and clients, "Ensure condition failed: GDefaultUseSubObjectReplicationList … Iris requires replicated actors to use registered subobjectslists. Add [SystemSettings] net.SubObjects.DefaultUseSubObjectReplicationList=1 to your DefaultEngine.ini" (`EngineReplicationBridge.cpp:234`), plus per-actor warnings "…does not replicate subobjects using the registered SubObjectsLists, SubObjects will not replicate properly" (58 error lines on the server: one ensure with its call stack). Fixed in `DefaultEngine.ini` after this job (check F-5) |
| P2-1e | **Memory per process** (working set, 15 s after both clients joined) | Editor-binary server ≈ 1.80 GB, editor-binary client ≈ 1.66–1.80 GB in all three setups. **32 editor-binary clients would need ≈ 57 GB on a 32 GB machine**: the editor binary cannot be the client (decided by F4) |
| P2-1f | **Warnings** | 21 per editor-binary process in every setup, **all** `LogEditorDataStorageUI: Unable to register widget factory …` from the editor binary itself (engine-side, none from this project). Iris adds `LogIris: Warning: FInternalNetSerializerDelegates::BroadcastLoadedModulesUpdated() called while there are 1 active ReplicationSystems. If polymorphic types are registered we may have corrupt data` (`IrisCoreModule.cpp:141–160`): modules loaded after the replication system started. This project registers no polymorphic net serializers; **S1 checks which modules load late** |

**What P2-1 taught us:** the source reading was right on every point it tested (no Server target; the editor binary is a dedicated server at 30 Hz; push model exists there; command-line switches select Generic / BasicReplicationGraph / Iris), and the run added one fact the reading missed: **Iris on 5.8.4 needs `net.SubObjects.DefaultUseSubObjectReplicationList=1`**.

## Phase 4 · Foundation checks (2026-11-21)

| # | Check | Command | Result |
|---|---|---|---|
| F-1 | Editor target builds (game module + plugin, which uses `SetupIrisSupport`) | `Tools\build.bat` | ✅ Succeeded in 56.3 s; 12 actions; **0 errors, 0 warnings**. Toolchain: MSVC 14.44.35229 (toolset folder 14.44.35207), Windows SDK 10.0.22621.0 |
| F-2 | Game target builds | `Tools\build.bat NetCostLab Development` | ✅ Succeeded in 51.6 s; links `NetCostLab.exe`; **0 errors, 0 warnings** |
| F-3a | Package a **Development** build | `Tools\package.bat` | ✅ BUILD SUCCESSFUL in 98.9 s; cook "Success - **0 error(s), 0 warning(s)**"; 521 packages; ≈ 985 MB staged in `Build\Windows` (git-ignored) |
| F-3b | Packaged build runs headless | `Tools\smoke_game.bat packaged` (the real exe, `-nullrhi`) | ✅ Exit 0 in 3.2 s; mounts `Iris`, `ReplicationGraph` and the project plugin `NetCostLabCore`; does **not** mount `AndroidFileServer`; `Template_Default` loads in 0.034 s; exits through `quit`. **0 errors, 0 warnings** |
| F-3c | No engine-written settings in `Config\` | `diff` of `Config\*.ini` against the files as written | ✅ All three `.ini` files unchanged after every editor, cook and server run; no `AndroidFileServerRuntimeSettings` block (`07` F13) |
| F-4a | **Packaged headless clients join the editor-binary server**, legacy + push | `probe_net.py --client packaged …` | ✅ Server listening after 9.7 s, both packaged clients joined and welcomed by 11.9 s. **Client logs: 0 errors, 0 warnings.** Working set: packaged client ≈ **348 MB**, editor-binary server ≈ 1.53 GB |
| F-4b | The same with **Iris** | `probe_net.py --client packaged …` | ✅ Joined by 14.8 s; Iris replication systems created on both sides. Working set: packaged client ≈ **537 MB**, server ≈ 1.57 GB. The sub-object-list ensure of P2-1d appears again (expected: the setting was not yet in the config) |
| F-5 | **Re-check after the fix:** `net.SubObjects.DefaultUseSubObjectReplicationList=1` added to `DefaultEngine.ini`, the probe's `NetCostLabServer.Target.cs` deleted; both builds, re-package, packaged smoke, F4 again | `foundation_job.py --only F1-F2_build_editor,F1_build_game,F3a_package,F3b_smoke_packaged,F4_packaged_clients --label foundation_fix1` (queue job `20261121_023350_c5d5ec`, 127.4 s, exit 0; batches `2026-11-21_025233_foundation_fix1`, `2026-11-21_025341_f4`) | ✅ Editor and game targets up to date with the final tree (3.9 s, 1.8 s; **0 errors, 0 warnings**; no source changed since F-1/F-2); re-package 59.0 s, 0 errors, 0 warnings; packaged smoke exit 0 in 2.7 s. **Iris: the ensure is gone.** Server **0 error lines** (was 58), each packaged client **0** (was 30); both sides log `Set CVar [[net.SubObjects.DefaultUseSubObjectReplicationList:1]]`. Joined by 10.9 s. Remaining warnings: the 21 engine-side `LogEditorDataStorageUI` lines on the editor-binary server, and the Iris late-module warning (1 on the server, 3 per client; `07` F16, checked in S1). Legacy: 0 errors on all three processes, packaged clients 0 warnings. Working set: packaged client ≈ 348 MB (legacy) and ≈ 360 MB (Iris), server ≈ 1.54–1.55 GB |

**Decision from F4 (recorded in `02` §7 and `01` §7.1):** the benchmark **clients are the packaged Development game** (`Build\Windows\NetCostLab\Binaries\Win64\NetCostLab.exe -nullrhi`). Measured per-process memory makes 32 of them feasible: at most ≈ 32 × 0.54 GB ≈ 17 GB (the largest value seen, Iris before the fix), versus ≈ 57 GB for editor-binary clients. The server stays the editor binary for all five configurations. These are idle start-up numbers with an empty map; S4 measures memory and client frame rate with the real workload at N = 32.

**What Phase 4 taught us:** run the engine before trusting a reading of it. The source predicted every limit correctly, but only a run showed the Iris sub-object-list requirement; finding it here, before any workload code, kept it out of the baselines.

---

## Phase 5 · Step S1: the workload (2026-11-21)

**How it ran:** one queue job (`20261121_031018_539526`, 210.5 s, exit 0) started by `Tools\check_job.py`, which runs the requested steps in order and stops at the first failure:

```
python -I -u Tools\check_job.py --label s1 --build --tests NetCostLab.Workload --package
    --probe "--client packaged --setups legacy,iris --skip-server-target --label s1a --extra=-NCLCountLog=5 --hold 20"
    --probe "--client packaged --setups legacy --skip-server-target --label s1b --extra=-NCLCountLog=5 --hold 20"
```

Manifests in `Benchmarks\Raw\`: `2026-11-21_032353_s1_manifest.json` (steps), `2026-11-21_032536_s1a_manifest.json` (C1 and C4), `2026-11-21_032648_s1b_manifest.json` (C1 again). `legacy` in the probe is C1 (push off), `iris` is C4. Every networked process was pinned before launch and its mask read back: server `0xFFFF`, both clients `0xFF0000`, in all three setups.

| # | Check | Result |
|---|---|---|
| S1-a | Editor target builds | ✅ 11.8 s, 16 actions (the game module's sources and generated code; the plugin module was recompiled with it); **0 errors, 0 warnings** |
| S1-b | Game target builds | ✅ 14.3 s; **0 errors, 0 warnings** |
| S1-c | Automation tests `NetCostLab.Workload` (headless editor, `Tools\run_tests.bat`) | ✅ **3 of 3 passed**: `LoopMotionMatchesSpeed`, `PlanIsDeterministic`, `PlanStaysInArena` (`Saved\Logs\Tests.log`: "Test Completed. Result={Success}" for each; "TEST COMPLETE. EXIT CODE: 0") |
| S1-d | Package (Development) | ✅ 59.8 s; cook "Success - 0 error(s), 0 warning(s)"; BUILD SUCCESSFUL |
| S1-e | **Workload on server and clients**, C1 and C4, `-NCLCountLog=5`, 20 s with both clients connected | ✅ Server, every sample: `netmode=1 drones=256 props=768 avatars=2`. Clients (`netmode=3`), 6–7 samples each: the first (0 actors) is taken while the map loads; then the counts **ramp up for about 10–15 s** (e.g. props 707 → 741 → 758 → 764) while the initial state of 1,026 actors arrives at the engine's default 100 kB/s per client (`MaxClientRate=100000`, `BaseEngine.ini:1860`); then they **plateau at drones 256, avatars 2, and props 764 for one client and 768 for the other, in all three setups**. The plateau is relevancy, not loss: the cull distance is 150 m and the arena is 200 m square (diagonal 283 m), so props far from one avatar's loop are correctly not replicated (`07` S1-11; the 03 criterion was corrected). One C4 client's last sample is 762: Iris drops an actor as soon as it leaves the cull radius, while legacy keeps its channel for `RelevantTimeout` = 5 s (`BaseEngine.ini:1864`, `NetDriver.cpp:5773`). In the C1 repeat, one client's last sample shows `avatars=1`: the other client had already disconnected. **Consequence for S2/S4:** the 20 s warm-up must cover this ramp at every N; S4 checks it |
| S1-f | **Workload hash** | ✅ `seed=1 drones=256 props=768 hash=0x680F4C7A` on the server in all three setups (two C1 runs and the C4 run) |
| S1-g | **Errors and warnings** | ✅ **0 error lines** in all nine logs; **0 `LogNetCostLab` warnings or errors**. Server warnings: the 21 engine-side `LogEditorDataStorageUI` lines (P2-1f), plus 1 Iris late-module warning in C4. Clients: 0 warnings in C1; 3 Iris late-module warnings per client in C4. Which modules load late (P2-1f asked): on the server, the six engine tool modules `AutomationWorker`, `AutomationController`, `SequenceRecorder`, `SequenceRecorderSections`, `CollisionAnalyzer` and `PerfCounters` (count 108 → 114, matching six `InternalLoadLibrary` lines), all loaded at the end of engine start-up after the map's net driver exists. `NetCostLab` and `NetCostLabCore` load earlier (before the replication system is created). The packaged client is monolithic and does not log module loads; its count goes 93 → 97 in three steps. None of these modules registers a net serializer of this project |
| S1-h | Join time and memory | Server listening after 8.5–9.6 s; both clients joined by 10.8–12.2 s. Working set: packaged client 353–369 MB, editor-binary server 1.55 GB, now with the 1,026 replicated actors |

**S1-i · Re-check after the review and simplify fixes** (same command, labels `s1r` and `s1r2`):

| Attempt | Result |
|---|---|
| Queue job `20261121_035311_fabc5c` (batch `2026-11-21_041253_s1r`) | Editor target ✅ 14.3 s, 10 actions (every changed `.cpp`, the tests and the generated code); game target ✅ 15.9 s; **0 errors, 0 warnings** on both, with the final S1 source. ❌ **Tests step failed in 0.0 s:** `'D:\UNREAL' is not recognized as an internal or external command`. The new log-path argument made the command line hold two quoted paths with spaces, and `cmd /c` then strips the first and last quote (`07` S1-15). The step failed, as it should, and everything after it was skipped. Fix: the log path is passed relative to `Tools\` |
| Queue job `20261121_041433_e65442` (batches `2026-11-21_050006_s1r2`, `…_050124_s1r2a`, `…_050237_s1r2b`), 186.4 s, exit 0 | Both targets up to date (1.1 s each: no source changed since the attempt above). ✅ **5 of 5 tests passed**, recorded per test in the manifest: `ChangeStreamsArePure`, `LoopMotionMatchesSpeed`, `PlanIsDeterministic`, `PlanStaysInArena`, `ScheduleKeepsPhase`. Package ✅ 58.8 s, 0 errors, 0 warnings. C1, C4 and C1 again: hash `0x680F4C7A` in all three (the plan is unchanged; only the change streams and avatar loops are now drawn per event). Clients, after the map loads (the first one or two samples are 0): drones 253–256, props 733–761, both avatars. The numbers moved because the avatars now follow different loops (their stream changed), and relevancy follows the avatars; C1 and C4 show the same ranges. 0 error lines in all nine logs, 0 `LogNetCostLab` warnings; warnings as before (21 engine-side on the editor-binary server, the Iris late-module warning in C4). Masks: server `0xFFFF`, clients `0xFF0000`, in every setup |

**Audit trail for S1** (after the first job; the fixes were re-checked by S1-i):
- `code-review` (medium) raised 6 findings: 2 important, 4 nits. All fixed:
  - **important:** the settings were read at begin play, but in a standalone or listen-server world the host logs in first (`UnrealEngine.cpp:16646` vs `:16660`), so its avatar ignored `-NCLSeed`. They are now read in `Initialize` (`07` S1-12).
  - **important:** the draw order depended on tick timing. A drone's state and loadout changes shared one stateful stream, and all props shared another. Two changes that fell due in one tick in one run and in two ticks in another drew in a different order, and every later value differed. Every event now has its own stream, `MakeStream(seed, kind, object, event number)`, tested by `ChangeStreamsArePure` (`07` S1-4).
  - **nit:** the comment claimed a hitch never causes a burst. It does: about 30 ticks' worth of objects become due at once. The comment and `07` S1-7 were corrected, and the schedule is tested by `ScheduleKeepsPhase`.
  - **nit:** `Seed * 104729` overflowed `int32`, which is undefined behaviour. It disappeared with the CRC-mixed stream seed.
  - **nit:** avatars never turned, so every view looked along +X, and legacy priority depends on the view direction. Avatars now face their direction of travel (`LoopFacing`, tested; `07` S1-13).
  - **nit:** `check_job.py` split `--probe` strings with `shlex`, which drops backslashes. It now uses `split_args` (`07` S1-14).
- `simplify` (4 parallel read-only reviews: reuse, simplification, efficiency, altitude). Applied:
  - the cull distance is one constant, `NCLNet::CullDistance` (`NCLNet.h`), instead of three literals;
  - removed the unused `HasWorkload`, `GetDrones` and `GetAvatars`, and the `bSpawned` flag (the loops over empty arrays already do nothing);
  - the arena size is a `static constexpr` member instead of a getter plus a namespace copy;
  - `FLoop` has a defaulted `operator==`, so the test compares whole arrays;
  - an avatar loop is computed once per slot;
  - `Algo::CountIf` in `OccupiedSlotAt`, which now runs only for an attack (the fraction is still drawn, so the draws do not change);
  - each actor pointer is read once per tick;
  - a prop's schedule is checked before the prop itself;
  - shared `ENGINE`, `new_batch` and `write_manifest` in `netlab_env.py`, used by `foundation_job.py`, `probe_net.py` and `check_job.py` instead of three copies;
  - `check_job.py` reuses `foundation_job.TOOLS`/`PY` and passes `run_tests.bat` a log path inside the fresh batch folder. This removes the stale-log delete and copy, and the exit-code override, because the editor already exits non-zero when no test matches or one fails (`AutomationCommandline.cpp:346–355, 493–504`);
  - `probe_net.py` builds the shared switches once, and the count pattern is one constant.
- Skipped, with reasons:
  - `COMPARE_ASSIGN_AND_MARK_PROPERTY_DIRTY` (`PushModel.h:466`): it skips the dirty mark when a draw repeats the old value. That changes what is marked dirty, which H1 measures; the setters stay explicit.
  - The engine's `index.json` report instead of the log lines: the log is per run in the batch folder now, and the report folder is shared.
  - A common base class for the three actor types: one shared constant removes the drift risk; the rest is four lines per constructor.
  - `IndexOfByKey` in `RemovePlayer`: the lambda is `04` §10's example; same cost.
  - Building both targets in one UBT call, or dropping `build_game` when packaging: the separate build steps are the 0-warning gate for each target; the packaging rebuild is an up-to-date check.
  - Engine arguments after `--` in `probe_net.py`: the `--extra=` form works and is documented; changing the interface buys nothing in S1.
  - Computing the angle once for position and facing: at most 32 avatars.

**What S1 taught us:** the first expectation that failed was ours. "Every client sees every prop" ignored the cull distance that 01 §6.1 itself sets; the plateau counts are the relevancy rule giving the same result per client in C1 and C4.

---

## Phase 5 · Step S2: the director, the telemetry and the run script (2026-11-21)

**How it ran:** two queue jobs, each `Tools\check_job.py` with a `--bench` step running `Tools\run_bench.py`:

```
python -I -u Tools\check_job.py --label s2 --build --tests NetCostLab --package
    --bench "--configs C1,C4 --clients 8 --runs 1 --no-prime --label s2b"
```

Each bench step ran one C1 and one C4 run at N = 8, Scenario A (1 MB/s per client), 20 s warm-up, 1,800 captured frames, 5 s settle. There was no priming run: these are tool checks, not measurements. Masks were read back for every process: server `0xFFFF`, all 8 clients `0xFF0000`. The numbers below show that the tools work. **They are not results**, and nothing is concluded from them about the configurations.

| # | Check | Result |
|---|---|---|
| S2-a | **First job** `20261121_050455_082254` (batches `2026-11-21_053124_s2`, `…_053310_s2b`) | Both targets ✅ (16.4 s, 17.1 s), **0 errors, 0 warnings**; 6 of 6 tests passed (then including `NetCostLab.Bench.SaturationRule`, removed later). Package ✅ 55.7 s. Both runs valid by the rules then in force: exactly 1,800 frames; `BenchStart`, `BenchEnd` and one `GC` event in the CSV; metadata `NCLRunTag`, `NCLConfig`, `NCLClients=8`, `NCLWorkloadHash=0x680F4C7A`; every process exited 0 by itself. ❌ **Finding: the clients were not capped.** They ran at 2,036–2,217 fps although `-dpcvars=t.MaxFPS=30` was set and logged (`07` S2-8, fixed in the director) |
| S2-b | `code-review` (medium) and `simplify` on the S2 code | 10 review findings and the four simplify reviews (audit trail below). The largest change: saturation now comes from the engine's own per-connection count (`IsNetReady() == false`, `NetConnection.cpp:5110`), which is the metric `01` §6.4 defines, instead of a self-made 90%-of-allowance rule (`07` S2-4) |
| S2-c | **Re-check** `20261121_055446_7732f1` (batches `2026-11-21_065838_s2r`, `…_070023_s2rb`), 0 errors in the job | Both targets ✅ (12.7 s, 17.0 s), **0 errors, 0 warnings**, with the final S2 source. 5 of 5 tests passed (S2 adds none, `05` D3). Package ✅ 58.8 s, 0 errors, 0 warnings. `csv_stats.py --selftest` ✅ |
| S2-d | **Exactly 1,800 captured frames** | ✅ C1 and C4: 1,800 data rows each, finalised; `window_frames` in `_server.json` = 1,800, so the byte window and the CSV cover the same frames (`07` S2-2). Window 60.0 s; 0 long frames |
| S2-e | **The CSV has the columns we need** | ✅ `Exclusive/GameThread/ServerReplicateActors`, `…/NetworkOutgoing`, `…/NetworkIncoming`, `FrameTime` and our `NetCostLab/BusyMsPrevFrame`, `/OutBytes`, `/SatConnections`, `/Clients`, in legacy (C1) **and** Iris (C4). `NetFlushMs` derived for all 1,800 frames |
| S2-f | **Every process exits by itself** | ✅ Server exit 0 in both runs, logging `NCL bench: done (all clients left)`: every client wrote its report and disconnected before the server quit. All 16 client exits 0 |
| S2-g | **Client frame cap** | ✅ Every client 29.98–29.99 fps in both runs (was 2,000+ in S2-a) |
| S2-h | **Bytes: server and client agree** | ✅ Median bytes per second per client 67,603 (server, `OutTotalBytes`) vs 67,610 (clients, `InTotalBytes`) in C1, and 43,514 vs 43,502 in C4. 0 saturated connection-frames at 1 MB/s (SC2's condition holds at N = 8) |
| S2-i | **Environment record** | ✅ CPU, RAM, OS build, power plan, `on_ac_power: True` (from `PowerOnline`), toolchain of the last build `MSVC 14.44.35229, Windows SDK 10.0.22621.0` (from the UnrealBuildTool log), masks |

**A side effect worth knowing, measured in S2-a and S2-c with the same workload and binaries:** the uncapped clients made the server's net flush more expensive. C1's median `NetFlushMs` was 6.27 ms with clients at about 2,100 fps and 3.88 ms with clients at 30 fps; C4's was 1.13 ms and 0.88 ms. The ack traffic of a client scales with its frame rate. That is why `run_bench.py` now marks a run invalid when any client runs outside 27.3–33 fps.

**Audit trail for S2:**
- `code-review` (medium) raised 10 findings: 4 important, 6 nits. All fixed except the one about the commit (docs were staged with this commit):
  - **important:** an unreadable report crashed the whole batch and lost the manifest. Reports are now read by `read_json`, which makes the run invalid; the manifest is also rewritten after every run;
  - **important:** `on_ac_power` was derived from `Win32_Battery.BatteryStatus == 2`, which is false on a fully charged laptop on AC. It now reads `root/wmi BatteryStatus.PowerOnline`;
  - **important:** the server quit a fixed 3 s after `Dump`. It now waits until every client has left (each leaves after writing its report), with a 30 s timeout;
  - **important:** validity checked only that clients were not above the cap. It now also requires ≥ 27.3 fps and every client exit code 0;
  - **nit:** `csv_stats.py` failed on a partial capture that has an end header but no metadata row. It now drops such rows and unreadable cells;
  - **nit:** the tick length was a 1/30 constant. It is now read from `NetServerMaxTickRate` when the window opens;
  - **nit:** PIE client worlds would overwrite each other's reports. The director now runs in game worlds only;
  - **nit:** the `-NCLConfig` comment was out of date;
  - **nit:** the compiler string was hard-coded. It is now read from the last UnrealBuildTool log.
- `simplify` (4 parallel read-only reviews: reuse, simplification, efficiency, altitude). Applied:
  - saturation from `GetSaturationAnalytics()` (two reviews independently), which removed `IsSaturated`, its test and the allowance clamp;
  - the total of saturated frames derived from the per-connection counts;
  - the client keeps its last-seen phase in `Phase`, and its "report written" flag is replaced by `bDirecting = false`;
  - `ViewedAvatar`, `WorkloadHashText`, and `SaveJson` that serialises;
  - `FrameSeconds` reused for the busy time;
  - `FreezeChanges()` instead of `SetChangesFrozen(bool)`, and the props loop skipped as a whole when frozen;
  - in `csv_stats.py`, the EVENTS index looked up once per capture, and the dead one-value branch removed;
  - the run constants (`MAP`, `PACKAGED_CLIENT`, `COMMON_ARGS`, `IPNETDRIVER`, `REPGRAPH_INI`) shared through `netlab_env.py`;
  - `csv_stats.summarize` for the per-client rates;
  - the server-log path built once;
  - one loop for `--probe` and `--bench` in `check_job.py`.
- Skipped, with reasons:
  - `-ini:GameUserSettings:…FrameRateLimit=30` instead of `SetMaxFPS`: the user-settings file is loaded, version-checked and saved by every client process, 32 of them sharing one packaged build's `Saved\` folder. The in-game cap is set after all of that and is checked by every run;
  - `BeginCapture(N)` with the CSV profiler's first-frame and end delegates instead of our frame count: our count is explicit and S2-d shows it equals the CSV's;
  - deriving "joined" from the workload's avatars: the director measures connections, so it counts from the connection side;
  - dropping the `NetCostLab/Clients` column in favour of `Replication/NumConnections`: several `Replication` CSV stats are legacy-only (`BaseEngine.ini:3805–3825`);
  - a shared "run a session" helper for `probe_net.py` and `run_bench.py`: their life cycles differ (the probe holds and samples memory, the bench waits for the server to finish);
  - one PowerShell call instead of five: once per batch;
  - logging the window-closed line one frame later: one line in 1,800 frames.

**What S2 taught us:** a setting that is logged as applied is not necessarily in force. The clients' cap was overwritten during engine start-up, and only the measured frame rate in the client reports showed it. Every run now checks the clients' frame rate itself.


---

## Phase 5 · Step S3: correctness measurement (2026-11-21)

**How it ran:** `Tools\check_job.py --label s3 --build --tests NetCostLab --package`, then two bench steps: C1 and C4 at N = 8 (Scenario A, 0% loss), and C4 at N = 8 with `--extra=-PktLag=100` (100 ms added to every packet the **server** sends; `NetEmulationHelper.cpp:567`). No priming run: these runs check the tool, they are not measurements. Masks were read back for every process (server `0xFFFF`, clients `0xFF0000`).

| # | Check | Result |
|---|---|---|
| S3-a | **First job** `20261121_071713_bba628` (batches `2026-11-21_083631_s3`, `…_083817_s3a`, `…_084138_s3lag`), 406.9 s, exit 0 | Both targets ✅ (15.1 s, 16.5 s), **0 errors, 0 warnings**. **7 of 7 tests passed** (new: `NetCostLab.Workload.LoopAgeMatchesDelay`, `NetCostLab.Bench.HistogramPercentiles`). Package ✅ 58.7 s. All three runs valid by the S2 rules; anchor drift 0.000 ms in every run |
| S3-b | **Live position age vs state staleness**, 0% loss | They agree, which is the point of measuring both: C1 median age **37 ms**, state staleness **36.9 ms** (ambient); C4 **53 ms** and **53.2 ms**. Both are within two server ticks (≤ 67 ms), as the S3 criterion asks. Position error medians 18 cm (C1) and 25 cm (C4), at drone speeds of 4–6 m/s. These are N = 8 tool checks, not results |
| S3-c | **Known delay reappears** (`-PktLag=100` on the server, C4) | Median state staleness **170 ms** (+117 ms over S3-b) and median age **170 ms** (+117 ms). ❌ against the criterion as written (+100 ± 10 ms). The tool is right and the expectation was not: the engine releases a lagged packet only in the connection's tick, once per server frame (`UNetConnection::UpdateDelayedPackets`, called from the tick, `NetConnection.cpp:4796, 5156–5175`). The packet therefore waits 100 ms **plus** the time to the next 33 ms tick, about 17 ms on average: an expected rise of ≈ 117 ms, exactly what was measured. The 03 criterion is corrected (100 ms + half a tick, ± 10 ms) |
| S3-d | **Final state after the settle** | ✅ **0 mismatches** in all three runs: every drone and prop a client held had the server's CRC |
| S3-e | **Bookkeeping** | 7,679–7,710 state changes per 60 s window, the schedule's 256 drones every 2 s plus the frame quantisation. "Not received" (2,060–3,143 over 8 clients) and "first states" (1,961–2,187) are the relevancy turnover of drones moving in and out of 150 m, not losses: no relevant held actor mismatched |
| S3-f | ❌ **Finding: Iris clients did not know their own slot.** Every C4 client reported `slot = -1`, so C4 had no threat samples and its relevancy check could not run (and printed 0) | The client took its slot from its view target, which the server sets with an RPC that names the avatar. Under Iris that RPC can arrive before the avatar exists on the client, and the view target stays unset. Fixed: the slot is replicated on the client's own controller (`COND_OwnerOnly`, `05` C5); `divergence.py` reports a missing slot as an error, and `run_bench.py` makes such a run invalid (`07` S3-7, S3-8). Re-checked in the final job (S3-g) |
| S3-g | **The re-check (and the final job)** | The slot fix was checked in the final job below: every client of every run reported its slot (`clients_without_slot = 0`), **0 relevancy misses** and **0 final mismatches** in C1 and C5 |

**What S3 taught us:** a check that cannot run must not print a passing number. The relevancy check said "0" for every Iris client, because none of them knew its slot.

---

## Phase 5 · Finish: C6, the prioritiser, C5 and the final job (2026-11-21)

**Owner direction:** finish the core in its smallest working form, at most 8 clients per run, no benchmark campaign, one queue job with one short batch. Planned steps not done: S4 calibration (its N = 32 run failed on `MaxPlayers` = 16, fixed in `DefaultGame.ini`, then the job was cancelled; its partial output is discarded and not committed), the S5 baselines, Scenario B, and S8.

**The final job** `20261121_110316_2b0b7c` (batches `2026-11-21_110316_final`, `…_110518_finalb`), 401.2 s, exit 0:

```
python -I -u Tools\check_job.py --label final --build --tests NetCostLab --package
    --bench "--configs C1,C5 --clients 8 --runs 2 --warmup 10 --capture-frames 900 --settle 3 --label finalb"
```

| # | Check | Result |
|---|---|---|
| F-a | Build | ✅ Editor target 23.5 s, game target 16.6 s, **0 errors, 0 warnings**: the plugin prioritiser, the C5 binding, C6 and the S3 fixes |
| F-b | Automation tests | ✅ **8 of 8 passed**: `NetCostLab.Prioritizer.FocusBoost`, `Bench.HistogramPercentiles`, `Workload.ChangeStreamsArePure`, `LoopAgeMatchesDelay`, `LoopMotionMatchesSpeed`, `PlanIsDeterministic`, `PlanStaysInArena`, `ScheduleKeepsPhase` |
| F-c | Package | ✅ 62.1 s, 0 errors, 0 warnings |
| F-d | **The prioritiser is in the game** | ✅ Both C5 runs: **256 of 256 drones assigned, 0 pending, 0 assign failures** (`c5_*` in `_server.json`) |
| F-e | Batch: 1 discarded priming run, then C1, C5, C5, C1 (rotated), N = 8, Scenario A (1 MB/s), 900 captured frames (30 s) per run | ✅ 4 of 4 measured runs valid: every process exited 0 by itself, clients at 30.0 fps, 0 saturated frames, anchor drift 0 ms, every client knew its slot. The priming run was invalid (one client at 22.5 fps during its 10 s warm-up), which is why it is discarded |

**Results of the batch** (median of each run; the two runs per configuration shown as [run 1, run 2]). N = 8, uncapped: **these are not the planned headline conditions** (`01` §6.3).

| Metric | C1 (legacy) | C5 (Iris + gameplay prioritiser) |
|---|---|---|
| Server net-tick time, median (ms) | 3.90, 3.99 | **0.90, 0.85** |
| Server net-tick time, p95 (ms) | 4.97, 5.72 | 1.48, 1.20 |
| Bytes per second per client, median | 67,073; 67,101 | 43,060; 43,044 |
| State staleness, **threat** drones (ms, median / p95) | 38.5 / 67.0; 37.9 / 67.6 | **13.0 / 34.5; 19.1 / 33.5** |
| State staleness, **ambient** drones (ms, median / p95) | 36.8 / 67.1; 37.6 / 67.6 | 48.3 / 305.0; 54.0 / 305.4 |
| Position error, threat (cm, p50 / p95) | 18 / 34; 18 / 35 | **7 / 31; 10 / 33** |
| Position error, ambient (cm, p50 / p95) | 18 / 34; 18 / 35 | 24 / 136; 26 / 137 |
| Final-state mismatches; relevancy misses | 0; 0 | 0; 0 |

What this shows, and what it does not:
- **The boost works as designed.** Inside C5, the drones attacking a client's player reach that client's screen about three times sooner than the other drones (median staleness 13–19 ms vs 48–54 ms). The engine's sphere model alone spreads ambient drones over time by distance: their p95 is about 305 ms, and C4 showed the same pattern in S3 (p95 277 ms).
- **It is not yet the planned comparison.** C5's own baseline is C4, and C4's threat drones were not measured: C4 ran only in S3, before the slot fix (S3-f). The planned C5-vs-C4 test is under a bandwidth cap, where priority decides what is sent at all (SC4–SC5), and it was not run.
- C1 vs C5 differ in two things at once (Iris, and the prioritiser), so the server-time and bytes gaps are mostly Iris, not our term. S3 measured C4 at 0.86 ms and 43.6 kB/s per client under the same conditions (60 s windows, S2/S3).

## Success criteria (01 §6.5), from the data that exists

| # | Criterion | Status | Evidence |
|---|---|---|---|
| SC1 | Same workload everywhere; no disconnects | ✅ **met for every run made** | Hash `0x680F4C7A` in every run (S1–S3, final); every client stayed connected and exited 0 in every valid run |
| SC2 | Scenario A really uncapped (≤ 1% saturated frames) | ✅ **met at N = 8**, not measured at 16 and 32 | 0 saturated connection-frames in every Scenario A run (S2, S3, final) |
| SC3 | 18 cells × ≥ 6 runs | ❌ **not measured** | Only N = 8; C1, C4 and C5 have 1–2 runs each; C2, C3 and C6 have none |
| SC4 | Threat p95 error C5 ≤ 0.5 × C4 (Scenario B) | **not measured** | Scenario B not run; C4 threat class not measured (S3-f). At N = 8 uncapped, C5 threat p95 error 31–33 cm vs ambient 136–137 cm |
| SC5 | Ambient p95 error C5 ≤ 1.5 × C4 (Scenario B) | **not measured** | Scenario B not run. At N = 8 uncapped, C5 ambient p95 136–137 cm; C4 (S3) 134 cm |
| SC6 | C5 net tick ≤ C4 + 5% at N = 32 | **not measured** at N = 32 | At N = 8: C5 0.85–0.90 ms (30 s windows) vs C4 0.86–0.88 ms (S2c/S3, 60 s windows): not a controlled comparison |
| SC7 | 0 final mismatches under 1/3/5% loss | **not measured** under loss | 0 mismatches in every run at 0% loss, and with 100 ms lag (S3-d) |
| SC8 | C6 vs C2 reported next to C5 vs C4 | **not measured** | C6 is implemented (`05` F1) and builds; never run |

H1–H4 (`01` §4) are not answered: the S5 baselines were not captured.

---

## Re-check of 2026-12-21: build, tests, code reading

**Owner direction for this pass:** the project must work: it builds clean, its logic is correct, and its tests are correct and pass. Real bugs are fixed. No new features, no new systems, no benchmark campaign, and no optional cut item is built. Everything that stays open is listed below as *deliberately not done*, so nobody has to guess.

### What was checked, and how

One queue job (`20261221_130136_3ada42`, 121.1 s, exit 0; batch `2026-12-21_132047_polish`, manifest in `Benchmarks\Raw\`), run with the fixed source:

```
python -I -u Tools\check_job.py --label polish --build --tests NetCostLab --package --smoke
```

| # | Check | Result |
|---|---|---|
| R-a | Editor target builds (`NetCostLabEditor`, Development) | ✅ A full rebuild (no makefile existed): 23 actions, 36.9 s, **0 errors, 0 warnings**. MSVC 14.44.35229, Windows SDK 10.0.22621.0 |
| R-b | Game target builds (`NetCostLab`, Development) | ✅ A full rebuild: 36 actions, 34.2 s, **0 errors, 0 warnings**; links `NetCostLab.exe` |
| R-c | Automation tests `NetCostLab` (headless editor) | ✅ **8 of 8 passed**, 0 failed: `Bench.HistogramPercentiles`, `Prioritizer.FocusBoost`, `Workload.ChangeStreamsArePure`, `LoopAgeMatchesDelay`, `LoopMotionMatchesSpeed`, `PlanIsDeterministic`, `PlanStaysInArena`, `ScheduleKeepsPhase`. "TEST COMPLETE. EXIT CODE: 0". The editor's log is `Benchmarks\Raw\2026-12-21_132047_polish\tests_editor.log` (local, git-ignored); each test's result is in the manifest |
| R-d | Package (Development) | ✅ 30.4 s; cook "Success - 0 error(s), 0 warning(s)"; BUILD SUCCESSFUL |
| R-e | Packaged build runs headless (`smoke_game.bat packaged`) | ✅ Exit 0 in 2.8 s; mounts the project plugin `NetCostLabCore`; loads `Template_Default`. 0 warning lines; the only lines with the word "error" are the engine's four "Failed to load … (GetLastError=126)" notes about optional profiler DLLs |

**The tests themselves were read as well as run.** Each of the 8 tests checks a pure function against values worked out by hand or against a second call with the same input (plan determinism and bounds, loop motion and age, per-event random streams, the schedule after a hitch, the histogram's percentiles, the focus rule on plain arrays). No test was found wrong, and none was changed. What they do not cover: anything that needs a running network (the director's phases, the client's measurements, the focus binding); those were covered only by the networked runs of 2026-11-21, which were **not repeated** in this pass.

### Code reading (every `.h` and `.cpp` of the game module and the plugin, and every script in `Tools\`)

| Finding | Kind | What was done |
|---|---|---|
| With `-NCLDrones=0` in C5, `UNCLFocusSubsystem::AssignPendingDrones` runs every frame (`Tick` calls it while `DronesSeen == 0`) and wrote "NCL focus: 0 drones assigned" to the log every frame | **Bug** (found by reading; no measured run was affected, every one had 256 drones) | **Fixed:** the line is written once per completed count (`LoggedAssigned`). `05` F3, `07` S7-2. **Not run-tested with `-NCLDrones=0`:** no networked run was made in this pass; the build and the 8 tests cover that the code compiles and that nothing else changed |
| `02` §8 said the game fetches the prioritiser "each time it needs it" and that `Deinit` clears a `SelfHandle`; the code keeps it in a `UPROPERTY` for the world's lifetime and has no such member | Doc did not match code | `02` §8 corrected |
| `02` §8 named a switch `-NCLLog=0` that turns client recording off in Scenario A; no such switch exists | Doc did not match code | `02` §8 corrected |
| `02` §3 said public headers use the `UE_API` pattern; the plugin uses `NETCOSTLABCORE_API` | Doc did not match code | `02` §3 corrected |
| `12` named a `run_bench.py --first-round` option; the script has none | Doc did not match code | `12` corrected |
| `00`, `04`, `06`, `07`, `08`, `11` and the README's document table still carried status lines from Phase 4 or step S3 ("no gameplay code yet", "not written yet") | Stale status | Corrected; `11` now holds the decisions that have evidence, and says plainly that no optimisation is claimed |
| The README's phase table had 9 cells under 10 phase headings | Broken table | Fixed (the Foundation cell was missing) |
| `08` did not list the two focus-boost CSV columns or the `c5_*` report fields that the code writes | Doc gap | Added to `08` §1–§2 |
| `Benchmarks\README.md`: the run log stopped at Phase 4, and its example named `.bin` files (the code writes `.csv`) | Doc gap | Run log completed for every batch this file cites; example corrected |

**Weaknesses that stay, on purpose** (none of them stops the project from working; each would be a change of behaviour or a new feature):
- **N = 32 does not hold its client frame rate with the current core split.** The only N = 32 runs ever made (the cancelled S4 attempt, batches `2026-11-21_093752_s4a32` and `2026-11-21_100000_s4a32b`, manifests now committed) show it. In the first, clients 17–32 were refused ("Server full": 16 joins in the server log), which the `MaxPlayers=64` setting fixed. In the second all 32 joined and both runs completed (1,800 frames, 32 client reports, 0 saturated connection-frames), but the clients, four per efficiency core, ran at **23.5 fps (C1) and 22.2–22.3 fps (C4)** instead of 30. `run_bench.py` rightly marks both runs invalid (its limit is 27.3 fps), so **their server numbers are not results and are not quoted**. The planned campaign at N = 32 needs another core split first (for example, part of the performance cores for the clients); that was not tried.
- **C2, C3 and C6 have never been run through `run_bench.py`.** The Phase 2 probe showed that the editor-binary server accepts the push-model switch and the Replication Graph driver (P2-1b, P2-1c), with an empty map and two clients; C2's second cvar (`net.PushModelSkipUndirtiedReplication`) and the workload under C2 or C3 were never run. **C6's boost path has never executed**: `ncl.LegacyFocusPriority` was off in every run made, so `ANCLDrone::GetNetPriority` always fell through to the engine's rule. `run_bench.py` gives C3 two `-ini:Engine:` arguments; the engine applies every such token (`ConfigCacheIni.cpp:2343–2347`, read, not run). The script does not check which replication model the server reports.
- **`UNCLFocusSubsystem::UpdateFocus` finds the target avatar with an actor iterator** on every drone state change (about 128 per second, N avatars each). Never profiled (`11`).
- **`UNCLFocusSubsystem::Assigned` never forgets a destroyed drone.** The workload never destroys one; a game that does would need to remove the entry.
- **The boost counters are plain integers without a lock** (`UNCLGameplayPrioritizer::BoostCount`, the C6 counter in `NCLDrone.cpp`). That is right only while prioritisation runs on the game thread. `ReplicationPrioritization.cpp` in 5.8.4 has no parallel loop and starts no task (searched 2026-12-21), so it holds for this engine version.
- **One static event, `ANCLDrone::OnStateChanged`, serves every world**; each listener filters by world. Fine for one world per process, which is all a run uses.
- **A client reserves room for 32,768 state arrivals**; a much longer window than 60 s would reallocate inside the window.

### Deliberately not done in this pass

| Item (where it was planned) | Why it is left |
|---|---|
| S4 calibration; the S5 baselines; Scenario B; the Phase 8 matrix; the boost sweep 1 / 2 / 4 (`03`) | A benchmark campaign of several hours of machine time; not needed for the project to build, be correct and pass its tests. SC3–SC8 and H1–H4 therefore stay **not measured**; the success-criteria table above is unchanged |
| S7's first Scenario B look at C4 against C5 (`03`) | Part of the same campaign |
| S8, the demonstration client `-NCLView` (`03`) | A new feature for a video; nothing else depends on it |
| Phase 7 edge cases (a client joining or leaving mid-capture, zero drones, every drone attacking one player, all players in one corner, an Iris/legacy mismatch) and the 30-minute soak at N = 32 (`03`) | Each needs new switches or script features and networked runs. The zero-drones case was read through in the code instead, which is how the bug above was found |
| Networking Insights drill-downs (`03`, Phase 8) | Part of the campaign |
| Charts, the demo video, the portfolio page (`03`, Phase 10) | Not engineering work; no new data exists to chart |
| A fix for the N = 32 client frame rate | It changes the measurement protocol (the core split) and must be proven by N = 32 runs, which belong to the campaign |

---

## Stage B · Showcase media (2026-12-23; media only, no result changed)

The Showcase scene, its renders and its real-time recordings (`05` Parts G and H, `08` §6), made on 2026-12-21 and 2026-12-23. **Nothing in this section is a result of the project:** no bench map, bench config, bench run or bench package was changed, and every number in the media is copied from batch `2026-11-21_110518_finalb` above. This section lists the Unreal jobs that made the media, what was checked, and what did not go as planned.

**Code changed for the media.** `ANCLShowcaseView` and `ANCLShowcaseScatter` (new, game module, `05` Part G), `Tools\package.bat` (the bench package now names its map, `05` H7), `.gitignore` (the art, the generated Showcase content and `Build_Showcase\`), and the scripts in `Tools\showcase\` with the shared `fetch_assets.py`, `annotate.py`, `fiverr_kit.py` and the fonts. `NetCostLab.uproject` and `NetCostLab\Config\` are unchanged (`git diff` empty).

### The Unreal jobs (machine-wide queue, `tools\ue_queue.py`)

| Job | Label | Result |
|---|---|---|
| `20261221_221021_5b3e5b` … `20261221_225501_c2ca6a` (39 jobs) | Editor builds, art import, scene and sequence builds, 1080p previews while the scene was made | 36 ok; 3 failed at once on script errors (one import, one scene build, one sequence build) and were fixed and run again |
| `20261223_124824_750b54` … `20261223_130251_b08b0b` | Scene and sequence rebuilds and previews: sky, sun, grade, camera positions | all ok, 20–238 s |
| `20261223_130313_f5fff6`, `130824_5bed04`, `131150_d90b63`, `131840_9a899b`, `131629_0eda91` | 4K timing tests of S03 and the first tries of the film | four **stopped by hand**: 0.8–1.8 s per temporal sample, because the render did not fit the 8 GB of video memory (`07` B-5); `131629` **failed** at once on a typing error in `run_mrq.py` |
| `20261223_132128_a516b5` | The film, 7 shots | ok, 1,992.6 s; **discarded**: one bush was drawn as black cards (`07` B-9) |
| `20261223_135650_f1b279`, `135727_63d5c6`, `135753_327000` | Scene without that bush, sequences, preview | ok, 25–69 s |
| `20261223_135921_2da4e5` | **The film, 7 shots, final** | ok, 2,110.9 s (below) |
| `20261223_143432_cd985a` | **The 12 stills, final** | ok, 377.1 s (below) |
| `20261223_134843_836a6e`, `144049_4cf919`, `145301_bb2028`, `145544_e1a40a` | Package `Build_Showcase` (the last one is the one recorded) | ok, 42–98 s |
| `20261223_145248_45eede`, `145537_267f3a` | Editor builds: small parts and thinned plants out of the distance field (`05` G3, G5) | ok, 12.7 s and 7 s |
| `20261223_144630_aefbcb` … `145740_1ec25e`, `150523_615059` (7 jobs) | Real-time probes | ok, 66–156 s (`08` §6) |
| `20261223_145857_97083a` | First take, C5 | ok; **discarded**: the window was scaled by Windows (`07` B-10) |
| `20261223_150232_afee6c`, `150400_feb6d7` | **Final takes**, C5 and C1 | ok, 75 s each (`08` §6) |
| `20261223_152030_6a2daa` | Automation tests | ok, 45.6 s: 8 of 8 (below) |
| `20261223_152115_b66e8e` | Packaged smoke of the unchanged bench `Build\` | ok, 2.6 s (below) |

### Render time (the film's budget: 75 minutes)

3840×2160, 30 fps, 8 temporal samples per frame (`CFG_Final8`), all in one job. A shot's time runs from the end of the shot before it (or the job's start) to its last frame; the first includes the editor's start-up.

| Shot | Frames | Time | Per frame |
|---|---|---|---|
| S01 the plain | 180 | 287.5 s | 1.6 s |
| S02 low over the flowers | 180 | 276.3 s | 1.5 s |
| S03 beside a player | 180 | 288.2 s | 1.6 s |
| S04 crate and lamp | 150 | 384.1 s | 2.6 s |
| S05 round a player under attack | 180 | 297.7 s | 1.7 s |
| S06 over the arena | 150 | 234.8 s | 1.6 s |
| S08 behind a player | 180 | 342.0 s | 1.9 s |
| **Total** | **1,200** | **2,110.6 s = 35.2 min** | |

- **Inside the budget.** The discarded first render took another 33.2 minutes; the two together would still be under 75.
- The video-memory settings that made this possible belong to the render only (`05` H6): a sample went from up to 1.8 s to about 0.16 s.
- The film and the stills were rendered **before** the distance-field flags were added in C++ (`05` G3, G5). They were not rendered again: the flags exist for the real-time recording. How much they change the light was not compared.

### The 4K stills (`CFG_Still`: 3840×2160, 16 temporal samples)

Each still is a 2-frame camera cut and the second frame is kept (`07` B-11). The job took 377.1 s including the start-up. From one kept still to the next (file times, 1 s resolution):

| Still | Time | Still | Time |
|---|---|---|---|
| 01 plain wide | about 40 s with the start-up | 07 quiver backlit | 25 s |
| 02 carpet low | 23 s | 08 gazania drones | 26 s |
| 03 runner chase | 39 s | 09 orbit threats | 35 s |
| 04 runner side beam | 32 s | 10 gazania ring | 29 s |
| 05 crate lamp | 38 s | 11 quiver west | 27 s |
| 06 aerial oblique | 30 s | 12 runner above | 28 s |

12 rendered stills plus two 1920×1080 frames of the real-time takes (13, 14; not counted as 4K stills). **Looked at:** every still, every annotated still, the before/after card and the four upload-kit images. Fixed after that look: captions on bright flowers got a stronger shade; annotated 01's numbers overlapped; stills from follow cameras showed a blend with the still before (second frame kept); still 13's caption explained the wrong lines (`07` B-13); the before/after card's status strip pointed at empty pixels.

### The videos (ffprobe; checked by eye)

| File | Video | Length | Size | Audio |
|---|---|---|---|---|
| `NetCostLab_Cinematic_4K.mp4` | H.264 High, 3840×2160, 30 fps, yuv420p | 62.70 s (1,881 frames) | 492.6 MB | AAC 48 kHz: CC0 wind and birdsong (Thimras), CC0 music (yd) |
| `NetCostLab_Gameplay_1080p60.mp4` | H.264 High, 1920×1080, 60 fps, yuv420p | 49.50 s (2,970 frames) | 197.0 MB | AAC 48 kHz: wind and birdsong only |
| `Fiverr\NetCostLab_Fiverr.mp4` (from the cinematic) | H.264 High, 1920×1080, 30 fps | 62.7 s | 48.0 MB | as the cinematic |

- The files are large because a field of moving flowers is hard to compress at constant quality (CRF 17).
- **No metadata:** ffprobe shows only the container brand and the codec names; no title, date, comment or machine name.
- **blackdetect and freezedetect:** the cinematic is "black" or "frozen" only on its three cards (0–4.3 s, 20.6–26.0 s, 56.0–61.3 s: still images, as designed) and in the fade-out. The gameplay video is black only in its first 0.07 s and last 0.1 s (the fades) and never frozen.
- **Smoothness of the gameplay video:** 32 repeated frames of 2,849 (1.12 %), longest run 1 (`08` §6). Cross-check with ffmpeg's `mpdecimate` (default thresholds): 2,931 of 2,970 frames kept, 39 dropped as near-duplicates, never two in a row.
- **Frames looked at:** the first, middle and last 4K frame of every shot, 100 % crops of S01, S02, S03 and S05, 25 frames spread over the finished cinematic, ten over the gameplay video, and the eight pages of the PDF. Fixed after that look: the caption's shade had a visible left edge on the real-time clips.

### Bench tests and the bench package after the media work

- **Automation tests** (job `20261223_152030_6a2daa`, after the Showcase classes were compiled into the editor): "Found 8 automation tests based on 'NetCostLab'", 8 `Result={Success}`, 0 failures, `TEST COMPLETE. EXIT CODE: 0`.
- **Packaged smoke of the unchanged bench package** (job `20261223_152115_b66e8e`, `Tools\smoke_game.bat packaged`): it loaded `/Engine/Maps/Templates/Template_Default` and quit cleanly ("Log file closed"); 0 `Error:` and 0 `Warning:` lines, and no mention of the Showcase.
- **The bench package is untouched.** `Build\Windows` was fingerprinted (every file's path, size and modification time in one tree hash, plus the SHA-256 of its 7 `.exe`, `.pak`, `.utoc` and `.ucas` files) before the media work and again after the last take and after the smoke run: 60 files, the same tree hash and the same 7 key hashes each time.

### What this stage does not show

- No benchmark was run. SC3–SC8 stay *not measured* and H1–H4 stay open, as above.
- The real-time takes show one client in one run per configuration. The live position errors in them agree with the bench in direction only, and are labelled illustrative.
