# P05 · Media

Charts and the Showcase screenshots. Every number in a chart or a caption comes from the bench batch `2026-11-21_110518_finalb` ([README](../README.md) "Benchmark results", [09](../Explanation/09_Testing_And_Benchmarks.md)); the Showcase scene measures nothing.

## Charts

Drawn by [`Tools/showcase/make_charts.py`](../Tools/showcase/make_charts.py) from the batch's committed manifest ([05 H9](../Explanation/05_Line_By_Line_Code_Explanation.md)). To redraw them: `python -I Tools\showcase\make_charts.py`.

| File | What it shows |
|---|---|
| `cost_c1_c5.png` | Server net tick (median, ms) and bytes per second per client (median): both runs of C1 and of C5 |
| `staleness_c1_c5.png` | Time from a drone's state change on the server to its arrival on a client: attacking drones' median, all other drones' median and p95, both runs of C1 and of C5 |
| `architecture.png` | The parts and the data flow; the prioritiser plugin in orange |

## Showcase screenshots

Git holds 1920 px JPGs. The full-size PNGs (twelve stills at 3840×2160; two real-time frames at 1920×1080) are in the git-ignored `Portfolio/Screenshots/` and in the portfolio's shared drive folder. Made by [Tools/showcase/make_stills.py](../Tools/showcase/make_stills.py) ([05 H9](../Explanation/05_Line_By_Line_Code_Explanation.md)). The scene is a flower plain at dawn between rocky hills: the bench's seeded workload (256 drones, 768 crates, 8 running players) with a CC0 landscape around it.

**What the lights mean.** Cyan ring: a drone on patrol. Orange ring and beam: a drone attacking a player. Green lamp on a crate: this machine holds that replicated prop; it flashes when a new state arrives.

**Raw** (no text added). Stills 01–12 are rendered with Movie Render Queue at 3840×2160, 16 temporal samples (2026-12-23; render times in 09, "Stage B"), on one machine without a network, so they show the workload as the server sees it. 13 and 14 are frames of the real-time takes and are not counted as 4K stills:

| File | Shot |
|---|---|
| [01_plain_wide_web.jpg](Screenshots/Raw/01_plain_wide_web.jpg) | The plain and the drones, 24 mm f/8 |
| [02_carpet_low_web.jpg](Screenshots/Raw/02_carpet_low_web.jpg) | Low over the flowers, 28 mm f/4 |
| [03_runner_chase_web.jpg](Screenshots/Raw/03_runner_chase_web.jpg) | Behind and beside a running player |
| [04_runner_side_beam_web.jpg](Screenshots/Raw/04_runner_side_beam_web.jpg) | A player close up, with the beam of an attacking drone |
| [05_crate_lamp_web.jpg](Screenshots/Raw/05_crate_lamp_web.jpg) | One replicated crate and its lamp in the flowers, 45 mm f/2.8 |
| [06_aerial_oblique_web.jpg](Screenshots/Raw/06_aerial_oblique_web.jpg) | From above, looking across the arena, 30 mm f/8 |
| [07_quiver_backlit_web.jpg](Screenshots/Raw/07_quiver_backlit_web.jpg) | Quiver trees at the edge of the plain against the light, 32 mm f/5.6 |
| [08_gazania_drones_web.jpg](Screenshots/Raw/08_gazania_drones_web.jpg) | Drones over a gazania field, 35 mm f/4 |
| [09_orbit_threats_web.jpg](Screenshots/Raw/09_orbit_threats_web.jpg) | A player with the drones that attack it |
| [10_gazania_ring_web.jpg](Screenshots/Raw/10_gazania_ring_web.jpg) | The gazania ring, low, 35 mm f/4 |
| [11_quiver_west_web.jpg](Screenshots/Raw/11_quiver_west_web.jpg) | Quiver trees on the west side, 28 mm f/5.6 |
| [12_runner_above_web.jpg](Screenshots/Raw/12_runner_above_web.jpg) | A player from above |
| [13_debug_C1_web.jpg](Screenshots/Raw/13_debug_C1_web.jpg) | Real-time frame of the C1 take (at 10.8 s): what one of the 8 clients shows, with its live position errors. 1920×1080 |
| [14_debug_C5_web.jpg](Screenshots/Raw/14_debug_C5_web.jpg) | Real-time frame of the C5 take, also at 10.8 s. 1920×1080 |

**Annotated** (Inter captions; values copied from the README table). 01–06 are drawn by `Tools/annotate.py` from [Tools/showcase/annotations.json](../Tools/showcase/annotations.json); 07, 08 and 09 by `make_stills.py`:

| File | Caption | Numbers |
|---|---|---|
| [01_overview_annotated_web.jpg](Screenshots/Annotated/01_overview_annotated_web.jpg) | What does replication cost? | Server net tick, median: 3.90 / 3.99 ms (C1), 0.90 / 0.85 ms (C5) |
| [02_prioritiser_annotated_web.jpg](Screenshots/Annotated/02_prioritiser_annotated_web.jpg) | The drones attacking you come first. | Attack staleness, median: 13.0 / 19.1 ms (C5), 38.5 / 37.9 ms (C1) |
| [03_cost_annotated_web.jpg](Screenshots/Annotated/03_cost_annotated_web.jpg) | The other drones wait longer. | Staleness p95: 305.0 / 305.4 ms (C5), 67.1 / 67.6 ms (C1) |
| [04_correctness_annotated_web.jpg](Screenshots/Annotated/04_correctness_annotated_web.jpg) | Fast is worthless if it is wrong. | 0 final-state mismatches, 0 relevancy misses, 256 / 256 drones assigned |
| [05_workload_annotated_web.jpg](Screenshots/Annotated/05_workload_annotated_web.jpg) | The same 256 drones in every run. | 256 drones |
| [06_honest_annotated_web.jpg](Screenshots/Annotated/06_honest_annotated_web.jpg) | 8 clients. Not 16, not 32. | Not measured: SC3–SC8 |
| [07_debug_C1_annotated_web.jpg](Screenshots/Annotated/07_debug_C1_annotated_web.jpg) | Legacy: no gameplay priority. (Frame 13) | Bench values under the picture; the values in the picture are the run's own: illustrative |
| [08_debug_C5_annotated_web.jpg](Screenshots/Annotated/08_debug_C5_annotated_web.jpg) | The drones attacking you come first. (Frame 14) | As above |
| [09_before_after_web.jpg](Screenshots/Annotated/09_before_after_web.jpg) | Before/after card: frame 13 beside frame 14 with their live lines enlarged | Bench medians under each side; the live values are illustrative |

## Videos (not in git)

In the git-ignored `Portfolio/Video/` and the portfolio's shared drive folder. Made by [Tools/showcase/make_videos.py](../Tools/showcase/make_videos.py) ([05 H9](../Explanation/05_Line_By_Line_Code_Explanation.md)); how the real-time part was recorded and checked is in [08 §6](../Explanation/08_Debugging_And_Profiling.md). All files: H.264 High, yuv420p, `+faststart`, no metadata.

| File | Format | Contents |
|---|---|---|
| `NetCostLab_Cinematic_4K.mp4` | 3840×2160, 30 fps, 62.7 s (1,881 frames), AAC 48 kHz, 492.6 MB | Title card (Krish Gangani) → the plain → low over the flowers (caption: the workload) → beside a running player → the bench card → two real-time clips, C1 and C5 (scaled from 1920×1080 and captioned as such) → round a player under attack (caption: the beams) → over the arena → behind a player (caption: the honest result) → one crate and its lamp (caption: relevancy) → end card with the bench numbers, the CC0 credits and Krish Gangani. 0.8 s cross-fades; CC0 wind and birdsong and a quiet CC0 music bed |
| `NetCostLab_Gameplay_1080p60.mp4` | 1920×1080, 60 fps, 49.5 s (2,970 frames), AAC 48 kHz, 197.0 MB | Two real-time takes, 25 s each with a 0.5 s cross-fade: C1 (before), C5 (after). One rendering client of a dedicated server with 8 clients, with `stat unitgraph` and the view's status lines (actors held, live position error). Each take's label gives the design and its bench numbers; "On-screen values: illustrative" under both. Recorded with 45 % of the plants and lower render settings (08 §6). Wind and birdsong only |

**The cinematic, part by part** (`CUT` in `make_videos.py`; 71.5 s of parts, 11 cross-fades of 0.8 s). Every shot is a Movie Render Queue render at 3840×2160 and 30 fps with 8 temporal samples, on one machine without a network:

| Part | Seconds used | Source |
|---|---|---|
| Title card | 5.0 | Inter, drawn by `make_videos.py cards` |
| S01 the plain | 6.0 | 24 mm f/8 |
| S02 low over the flowers | 6.0 | 28 mm f/4, captioned (the workload) |
| S03 beside a player | 6.0 | Follow camera, 50° field of view |
| Bench card | 7.0 | Four measures, both runs of C1 and C5, with the batch named; the fourth row is the one that got worse |
| Real time, C1 | 6.0 | `take_C1_60.mkv` from 2.0 s, scaled to 2160, captioned |
| Real time, C5 | 6.0 | `take_C5_60.mkv` from 2.0 s, scaled to 2160, captioned |
| S05 round a player under attack | 6.0 | Follow camera, 58°, captioned (the beams) |
| S06 over the arena | 5.0 | 28 mm f/8 |
| S08 behind a player | 6.0 | Follow camera, 52°, captioned (the honest result) |
| S04 crate and lamp | 5.0 | 45 mm f/2.8, captioned (relevancy) |
| End card | 7.5 | Bench numbers, what was not measured, CC0 credits, Krish Gangani |

**Smoothness of the gameplay recording** (measured by `make_videos.py gameplay` with [Tools/showcase/measure_repeats.py](../Tools/showcase/measure_repeats.py), 2026-12-23; a frame is a repeat when it differs from the one before by less than 0.1 at 480×270 greyscale; the first and last second, the fades, are left out): **32 repeated frames of 2,849 (1.12 %), longest run 1.** Per take: C1 1.53 %, C5 0.76 %. The limit is under 2 % and no run of 3 or more.

## Upload kit (not in git)

In `Portfolio/Fiverr/` and the shared drive folder. Built and checked by [Tools/fiverr_kit.py](../Tools/fiverr_kit.py) from [Tools/showcase/fiverr_kit.json](../Tools/showcase/fiverr_kit.json) ([05 H9](../Explanation/05_Line_By_Line_Code_Explanation.md)). `fiverr_kit.py check` prints `KIT OK`.

| File | What it is |
|---|---|
| `01_cover_1024x768.png` | The cover: a 4:3 part of the first frame of S05, darkened towards the bottom for the text, with the project name, one line and two bench results (server net tick 3.90 / 3.99 → 0.90 / 0.85 ms, "two runs (mostly Iris)"; 0 final-state mismatches) |
| `02_before_after_1024x768.png` | The before/after card (annotated 09) |
| `03_threats_1024x768.png` | Still 09, captioned "An orange beam: that drone is attacking this player" |
| `04_plain_1024x768.png` | Still 02, captioned "The bench's 256 drones over a CC0 flower plain. Art: Poly Haven" |
| `NetCostLab_Fiverr.mp4` | The cinematic at 1920×1080, 30 fps, 62.7 s, H.264, 48.0 MB |
| `NetCostLab_Project_Explained.pdf` | 8 pages in plain English: problem, investigation, solution and architecture, tests, measured results with their limits, the Showcase. Built from `Project_Explained.md` in the same folder |
| `Fiverr_Portfolio.txt` | Listing title (41 characters) and description (1,067 characters) |
