"""Render one Showcase Level Sequence with Movie Render Queue from the command line (media only; run it through the queue).

    python -I -u Tools/showcase/run_mrq.py SEQ_Stills_Wide CFG_StillPreview [--stand-ins 7] [-- extra engine args]

The editor binary runs the map in -game mode (a standalone game: no network) and Movie Render Queue renders the sequence
with the preset, then quits (-LevelSequence= / -MoviePipelineConfig=: MovieRenderPipelineCommandLine.cpp:148,153).

The world runs the benchmark's own workload, unchanged (UNCLWorkloadSubsystem: 256 drones, 768 props, the seeded loops,
-NCLSeed default 1): a standalone game is its own server, so the drones move, change state and attack exactly as on the
bench server. The local player takes slot 0; --stand-ins adds that many more players through the workload's own join
path (ANCLShowcaseView, -NCLShowcaseStandIns), so the render shows the bench's 8 players and the attacks spread over 8
players as in the bench. The bench director stays idle (no -NCLClients), so nothing is measured or written.
Movie Render Queue ticks the world once per temporal sample at a fixed step, so motion is smooth at any sample count.
Mesh distance fields (needed by Lumen's software tracing) are switched on for this process only; the project's own
config, which the benchmark uses, keeps the engine default.
Copied from UE5-GCBudget's Showcase pipeline; the workload options are this project's.
"""
import argparse
import glob
import os
import subprocess
import sys

UE = r"C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe"
HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.normpath(os.path.join(HERE, "..", "..", "NetCostLab"))
UPROJECT = os.path.join(PROJECT_DIR, "NetCostLab.uproject")
MAP = "/Game/Showcase/Maps/Showcase"
SHOWCASE_INI = "-ini:Engine:[/Script/Engine.RendererSettings]:r.GenerateMeshDistanceFields=True"
# Video memory: at 4K the scene must stay inside the 8 GB of the GPU, or every frame waits for memory traffic. Device-profile
# priority (-dpcvars=, DeviceProfileManager.cpp:737-768), so the Cinematic scalability level cannot raise them again.
MEMORY_CVARS = ("-dpcvars=r.Streaming.PoolSize=1800,r.Shadow.Virtual.MaxPhysicalPages=4096,"
                "r.VolumetricFog.GridPixelSize=16,r.VolumetricFog.GridSizeZ=64,r.TSR.History.ScreenPercentage=100")
# Movie Render Queue (and the sequence tools) for this process only (-EnablePlugins=, PluginManager.cpp:1546): the .uproject
# doesn't list them, because an enabled Movie Render Queue plugin makes every cook try to cook its editor-only widgets.
PLUGINS = "-EnablePlugins=PythonScriptPlugin,EditorScriptingUtilities,SequencerScripting,MovieRenderPipeline"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("sequence")
    ap.add_argument("preset")
    ap.add_argument("--stand-ins", type=int, default=7, help="-NCLShowcaseStandIns: players added besides the local one")
    ap.add_argument("extra", nargs="*", help="extra engine arguments, passed through unchanged")
    args = ap.parse_args()

    out_dir = os.path.join(PROJECT_DIR, "Saved", "MovieRenders", args.sequence)
    for old in glob.glob(os.path.join(out_dir, "*.png")):
        os.remove(old)

    cmd = [UE, UPROJECT, MAP, "-game",
           f"-LevelSequence={'/Game/Showcase/Cinematics/' + args.sequence}.{args.sequence}",
           f"-MoviePipelineConfig={'/Game/Showcase/Cinematics/' + args.preset}.{args.preset}",
           "-windowed", "-resx=1280", "-resy=720", "-unattended", "-nosplash", "-nosound", "-log", "-stdout",
           SHOWCASE_INI, PLUGINS, MEMORY_CVARS, f"-NCLShowcaseStandIns={args.stand_ins}"] + args.extra
    print("RUN", " ".join(cmd), flush=True)
    code = subprocess.call(cmd)
    frames = sorted(glob.glob(os.path.join(out_dir, "*.png")))
    print(f"MRQ exit {code}; {len(frames)} frames in {out_dir}", flush=True)
    return code if code != 0 else (0 if frames else 3)


if __name__ == "__main__":
    sys.exit(main())
