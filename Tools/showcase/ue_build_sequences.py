"""Cameras, Level Sequences and Movie Render Queue presets for the Showcase map (media only).

Runs inside the editor (UE 5.8.4 Python) through the queue, after ue_build_scene.py:
    Tools/showcase/ue_python.bat Tools/showcase/ue_build_sequences.py
Reads Tools/showcase/shots.json. A camera is one of two kinds:
  fixed / keyed: a CineCameraActor with a location and a look-at point (keys over time for a move);
  "follow":      a cut to the map's ShowcaseView actor, whose own camera orbits one player's avatar (ANCLShowcaseView's
                 Interp properties CamSlot, CamRadius, CamHeight, CamStart, CamSpeed, CamFOV, CamFocusHeight and
                 bCamRelative, keyed here). The bench's avatars move on seeded loops in world time, so only the view itself
                 knows where a player is at the frame being rendered: a keyed camera could not follow one.
  "stills": groups of cameras -> one SEQ_Stills_<group> each (2 frames per camera; Movie Render Queue treats every camera
            cut as a shot and runs its warm-up frames before each one, so Lumen and TSR settle before the frame is kept).
            A group is one run of the game with its own options (its "args": run_mrq.py).
  "shots":  camera moves -> one SEQ_<name> each, so every shot can be rendered with its own options (its "args").
Writes the presets CFG_Preview (1920x1080, 1 sample), CFG_ShotPreview (1920x1080, 4 samples), CFG_FinalFast (3840x2160,
2 temporal samples), CFG_Final (4), CFG_Final8 (8), CFG_Still (3840x2160, 16 temporal samples) and CFG_StillPreview
(1920x1080, 16) to /Game/Showcase/Cinematics. The 4K shot presets warm up for 24 frames, the previews and stills for 64
and 96 (every warm-up frame is rendered at full size).
Output goes to <project>/Saved/MovieRenders/<sequence>/.
Copied from UE5-GCBudget's Showcase pipeline. New here: the follow cameras. Not needed here: that project's live map (the
real-time capture is a network client, whose ShowcaseView drives the camera itself).
"""
import json
import math
import os

import unreal

MAP = "/Game/Showcase/Maps/Showcase"
CINE = "/Game/Showcase/Cinematics"
PROJECT = os.path.normpath(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
SHOTS = os.path.join(PROJECT, "..", "Tools", "showcase", "shots.json")
assets = unreal.EditorAssetLibrary
actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
tools = unreal.AssetToolsHelpers.get_asset_tools()

# The view's Interp camera properties (NCLShowcaseView.h) and the value a key uses when a shot does not give one.
FOLLOW_DEFAULTS = {"CamSlot": 0, "CamRadius": 900.0, "CamHeight": 420.0, "CamSpeed": 0.0, "CamStart": 200.0,
                   "CamFOV": 62.0, "CamFocusHeight": -60.0, "bCamRelative": False}
TRACKS = {int: unreal.MovieSceneIntegerTrack, float: unreal.MovieSceneFloatTrack, bool: unreal.MovieSceneBoolTrack}


def log(msg):
    unreal.log("SHOWCASE_SEQ " + msg)


def look_rotation(loc, look):
    dx, dy, dz = (look[i] - loc[i] for i in range(3))
    yaw = math.degrees(math.atan2(dy, dx))
    pitch = math.degrees(math.atan2(dz, math.hypot(dx, dy)))
    return pitch, yaw


def make_camera(name, focal, fstop, focus):
    cam = actors.spawn_actor_from_class(unreal.CineCameraActor, unreal.Vector(0, 0, 0))
    cam.set_actor_label(name)
    cam.set_folder_path("Cameras")
    comp = cam.get_cine_camera_component()
    comp.set_editor_property("current_focal_length", float(focal))
    comp.set_editor_property("current_aperture", float(fstop))
    fs = comp.get_editor_property("focus_settings")
    fs.set_editor_property("focus_method", unreal.CameraFocusMethod.MANUAL)
    fs.set_editor_property("manual_focus_distance", float(focus))
    comp.set_editor_property("focus_settings", fs)
    return cam


def find_view():
    views = [a for a in actors.get_all_level_actors() if isinstance(a, unreal.NCLShowcaseView)]
    if len(views) != 1:
        raise RuntimeError(f"expected one NCLShowcaseView in {MAP}, found {len(views)}")
    return views[0]


def new_sequence(name, frames, fps):
    path = f"{CINE}/{name}"
    if assets.does_asset_exist(path):
        assets.delete_asset(path)
    seq = tools.create_asset(name, CINE, unreal.LevelSequence, unreal.LevelSequenceFactoryNew())
    seq.set_display_rate(unreal.FrameRate(fps, 1))
    seq.set_playback_start(0)
    seq.set_playback_end(frames)
    return seq


def add_camera_cut(seq, binding, start, end):
    tracks = seq.find_tracks_by_type(unreal.MovieSceneCameraCutTrack)
    track = tracks[0] if tracks else seq.add_track(unreal.MovieSceneCameraCutTrack)
    section = track.add_section()
    section.set_range(start, end)
    section.set_camera_binding_id(seq.get_binding_id(binding))


def key_transform(seq, binding, keys, fps, start=0):
    """keys: [(frame, loc, (pitch, yaw))]. Auto (smooth) tangents: two keys give an ease-in/ease-out move."""
    track = binding.add_track(unreal.MovieScene3DTransformTrack)
    section = track.add_section()
    # Through the frame after the last key: a still's 2 frames both lie inside its section (outside it the camera
    # would fall back to where it stands in the map, the origin).
    section.set_range(start, start + max(k[0] for k in keys) + 2)
    ch = section.get_all_channels()      # location X Y Z, rotation X(roll) Y(pitch) Z(yaw), scale X Y Z
    prev_yaw = None
    for frame, loc, (pitch, yaw) in keys:
        if prev_yaw is not None:          # unwrap, so a key pair never spins the long way round
            while yaw - prev_yaw > 180.0:
                yaw -= 360.0
            while yaw - prev_yaw < -180.0:
                yaw += 360.0
        prev_yaw = yaw
        t = unreal.FrameNumber(start + frame)
        for i in range(3):
            ch[i].add_key(t, float(loc[i]))
        ch[3].add_key(t, 0.0)
        ch[4].add_key(t, float(pitch))
        ch[5].add_key(t, float(yaw))
        for i in range(6, 9):
            ch[i].add_key(t, 1.0)


def key_follow(binding, keys, frames):
    """keys: [(frame, {property: value}, hold)]: the view's Interp camera properties, one property track each. A float key
    blends smoothly to the next (a move) unless hold is set (stills: each cut keeps its own values)."""
    channels = {}
    for name, default in FOLLOW_DEFAULTS.items():
        track = binding.add_track(TRACKS[type(default)])
        track.set_property_name_and_path(name, name)
        section = track.add_section()
        section.set_range(0, frames)
        channels[name] = section.get_all_channels()[0]
    for frame, values, hold in keys:
        for name, default in FOLLOW_DEFAULTS.items():
            kind = type(default)
            value = kind(values.get(name, default))
            t = unreal.FrameNumber(frame)
            if kind is float:
                interp = unreal.MovieSceneKeyInterpolation.CONSTANT if hold else unreal.MovieSceneKeyInterpolation.AUTO
                channels[name].add_key(t, value, interpolation=interp)
            else:
                channels[name].add_key(t, value)


def make_config(name, width, height, temporal, warmup):
    path = f"{CINE}/{name}"
    if assets.does_asset_exist(path):
        assets.delete_asset(path)
    cfg = tools.create_asset(name, CINE, unreal.MoviePipelinePrimaryConfig, unreal.MoviePipelinePrimaryConfigFactory())
    out = cfg.find_or_add_setting_by_class(unreal.MoviePipelineOutputSetting)
    out.set_editor_property("output_directory", unreal.DirectoryPath(os.path.join(PROJECT, "Saved", "MovieRenders").replace("\\", "/")))
    out.set_editor_property("output_resolution", unreal.IntPoint(width, height))
    out.set_editor_property("file_name_format", "{sequence_name}/{shot_name}.{frame_number}")
    out.set_editor_property("zero_pad_frame_numbers", 4)
    out.set_editor_property("override_existing_output", True)
    cfg.find_or_add_setting_by_class(unreal.MoviePipelineDeferredPassBase)
    cfg.find_or_add_setting_by_class(unreal.MoviePipelineImageSequenceOutput_PNG)
    aa = cfg.find_or_add_setting_by_class(unreal.MoviePipelineAntiAliasingSetting)
    aa.set_editor_property("spatial_sample_count", 1)
    aa.set_editor_property("temporal_sample_count", temporal)
    aa.set_editor_property("engine_warm_up_count", warmup)
    aa.set_editor_property("render_warm_up_frames", True)
    aa.set_editor_property("use_camera_cut_for_warm_up", False)
    go = cfg.find_or_add_setting_by_class(unreal.MoviePipelineGameOverrideSetting)
    go.set_editor_property("cinematic_quality_settings", True)
    # Keep texture streaming on (the setting's default switches it off and loads every texture in full): with streaming off
    # this scene overflowed the 8 GB GPU at 4K and a sample took 1.45 s. The pool size is set in run_mrq.py.
    go.set_editor_property("texture_streaming", unreal.MoviePipelineTextureStreamingMethod.NONE)
    # The bench's own game mode instead of Movie Render Queue's default one (MoviePipelineGameOverrideSetting.h:83):
    # its PostLogin gives the player a workload slot and an avatar, which the default game mode would not.
    go.set_editor_property("soft_game_mode_override", unreal.NCLGameMode.static_class())
    assets.save_loaded_asset(cfg)
    return cfg


def build_stills(name, stills, fps, view):
    """Fixed or follow cameras -> one sequence, 2 frames per camera (each camera cut gets its own warm-up frames)."""
    seq = new_sequence(name, 2 * len(stills), fps)
    follow_keys = []
    view_binding = None
    for i, s in enumerate(stills):
        if "follow" in s:
            if view_binding is None:
                view_binding = seq.add_possessable(view)
            follow_keys.append((2 * i, s["follow"], True))
            add_camera_cut(seq, view_binding, 2 * i, 2 * i + 2)
            continue
        cam = make_camera("CAM_" + s["name"], s["focal"], s["fstop"], s["focus"])
        binding = seq.add_possessable(cam)
        key_transform(seq, binding, [(0, s["loc"], look_rotation(s["loc"], s["look"]))], fps, start=2 * i)
        add_camera_cut(seq, binding, 2 * i, 2 * i + 2)
    if view_binding is not None:
        key_follow(view_binding, follow_keys, 2 * len(stills))
    assets.save_loaded_asset(seq)
    log(f"{name}: {len(stills)} stills")


def build_shot(s, fps, view):
    """One camera move -> SEQ_<name>: a keyed CineCameraActor in the map, or a cut to the view with keyed follow values."""
    frames = int(round(s["seconds"] * fps))
    seq = new_sequence("SEQ_" + s["name"], frames, fps)
    if "follow" in s:
        binding = seq.add_possessable(view)
        key_follow(binding, [(int(round(k["t"] * fps)), k, False) for k in s["follow"]], frames)
    else:
        cam = make_camera("CAM_" + s["name"], s["focal"], s["fstop"], s["focus"])
        binding = seq.add_possessable(cam)
        keys = [(int(round(k["t"] * fps)), k["loc"], look_rotation(k["loc"], k["look"])) for k in s["keys"]]
        key_transform(seq, binding, keys, fps)
    add_camera_cut(seq, binding, 0, frames)
    assets.save_loaded_asset(seq)
    log(f"SEQ_{s['name']}: {frames} frames")
    return seq


def main():
    unreal.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous(["/Game"], True)
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if not les.load_level(MAP):
        raise RuntimeError("load_level failed")
    for a in actors.get_all_level_actors():
        if str(a.get_folder_path()) == "Cameras":
            actors.destroy_actor(a)
    view = find_view()

    data = json.load(open(SHOTS, encoding="utf-8"))
    fps = data["fps"]

    for group in data["stills"]:
        build_stills("SEQ_Stills_" + group["name"], group["cams"], fps, view)

    for s in data["shots"]:
        build_shot(s, fps, view)

    make_config("CFG_Preview", 1920, 1080, 1, 64)
    make_config("CFG_ShotPreview", 1920, 1080, 4, 64)
    make_config("CFG_FinalFast", 3840, 2160, 2, 24)       # slow or distant camera moves
    make_config("CFG_Final", 3840, 2160, 4, 24)
    make_config("CFG_Final8", 3840, 2160, 8, 24)          # fast parallax close to the lens
    make_config("CFG_Still", 3840, 2160, 16, 96)
    make_config("CFG_StillPreview", 1920, 1080, 16, 96)
    if not les.save_current_level():
        raise RuntimeError("save_current_level failed")
    log("done")


main()
