"""Build the Showcase map /Game/Showcase/Maps/Showcase: "Namaqualand Dawn", a spring flower plain in the Karoo at sunrise,
quiver trees and granite boulders round its edge, and the benchmark's own replicated workload over it: 256 drones on
their seeded loops, 768 props (supply crates with a relevancy lamp) and the players (running mannequins). The bench
actors are dressed at run time by ANCLShowcaseView; this script only places the world around them. Media only: the
benchmark map (/Engine/Maps/Templates/Template_Default) is never opened or changed here.

Runs inside the editor (UE 5.8.4 Python) through the queue, after ue_import_assets.py and copy_mannequins.py:
    Tools/showcase/ue_python.bat Tools/showcase/ue_build_scene.py
The map and every material are rebuilt from scratch on each run, so the scene is reproducible from this file alone.

Units are centimetres. The workload's arena is the 200 m square X, Y in [-10000, 10000] with the floor at Z = 0
(NCLWorkloadSubsystem: drones at 2-4 m, props at 0.5 m, avatars at eye height 1.8 m). The ground is flat at Z = 0, so
every bench actor stands where the bench puts it. The seeded plan (unreal.NCLShowcaseView.make_plan_json, the same C++
function the workload uses) keeps the dressing off the paths: nothing taller than the lowest drone stands inside the
arena, and no bush or stone stands on a crate or on a player's loop.
"""
import json
import math
import os
import random
import sys

import unreal

ART = "/Game/Showcase/Art"
MAT = "/Game/Showcase/Materials"
MAP = "/Game/Showcase/Maps/Showcase"
MANNY = "/Game/Characters/Mannequins"
MEL = unreal.MaterialEditingLibrary
assets = unreal.EditorAssetLibrary
actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
PROJECT = os.path.normpath(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
REPORT = json.load(open(os.path.join(PROJECT, "Saved", "showcase_import_report.json"), encoding="utf-8"))
ARENA = 10000.0
sys.path.insert(0, os.path.join(PROJECT, "..", "Tools", "showcase"))
import bloom_field  # noqa: E402  (the flower field shared with make_bloom_map.py)
GENERATED = "/Game/Showcase/Generated"
BLOOM_PNG = os.path.join(PROJECT, "ArtSource", "generated", "T_BloomMap.png")


def log(msg):
    unreal.log("SHOWCASE_SCENE " + msg)


# --- Asset lookup (from the import report: every static mesh with its bounds) --------------------------------------------
def meshes(asset_id):
    """Every static mesh imported from one Poly Haven asset (a pack has several), sorted by name."""
    prefix = f"{ART}/{asset_id}/"
    return sorted(p for p, v in REPORT.items() if p.startswith(prefix) and "min" in v)


def mesh(path):
    return unreal.load_asset(path.split(".")[0])


def bounds(path):
    v = REPORT[path]
    return v["min"], v["max"]


def tex(path):
    return unreal.load_asset(f"{ART}/{path}")


def find_texture(asset_id, key):
    for p in assets.list_assets(f"{ART}/{asset_id}", recursive=True, include_folder=False):
        if key in p.rsplit("/", 1)[-1]:
            return unreal.load_asset(p.split(".")[0])
    raise RuntimeError(f"no texture {key} in {asset_id}")


# --- Materials ------------------------------------------------------------------------------------------------------------
def new_material(name):
    path = f"{MAT}/{name}"
    if assets.does_asset_exist(path):
        assets.delete_asset(path)
    return unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, MAT, unreal.Material, unreal.MaterialFactoryNew())


def expr(mat, cls, x, y, **props):
    e = MEL.create_material_expression(mat, cls, x, y)
    for k, v in props.items():
        e.set_editor_property(k, v)
    return e


def scalar(mat, name, value, x, y):
    return expr(mat, unreal.MaterialExpressionScalarParameter, x, y, parameter_name=name, default_value=value)


def vector(mat, name, rgb, x, y):
    return expr(mat, unreal.MaterialExpressionVectorParameter, x, y, parameter_name=name,
                default_value=unreal.LinearColor(rgb[0], rgb[1], rgb[2], 1.0))


def custom_input(name):
    ci = unreal.CustomInput()
    ci.set_editor_property("input_name", name)
    return ci


def link(a, b, b_input, a_output=""):
    if not MEL.connect_material_expressions(a, a_output, b, b_input):
        raise RuntimeError(f"connect failed: {a.get_name()}.{a_output} -> {b.get_name()}.{b_input}")


def to_prop(a, prop, a_output=""):
    if not MEL.connect_material_property(a, a_output, prop):
        raise RuntimeError(f"property connect failed: {a.get_name()} -> {prop}")


def world_uv(mat, tile_cm, x, y):
    wp = expr(mat, unreal.MaterialExpressionWorldPosition, x, y)
    xy = expr(mat, unreal.MaterialExpressionComponentMask, x + 150, y, r=True, g=True, b=False, a=False)
    link(wp, xy, "")
    div = expr(mat, unreal.MaterialExpressionDivide, x + 300, y, const_b=tile_cm)
    link(xy, div, "A")
    return div


def texture_sample(mat, texture, uv, x, y, normal=False):
    t = expr(mat, unreal.MaterialExpressionTextureSample, x, y, texture=texture)
    if normal:
        t.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    elif not texture.get_editor_property("srgb"):
        t.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    link(uv, t, "UVs")
    return t


def finish(mat):
    MEL.layout_material_expressions(mat)
    MEL.recompile_material(mat)
    assets.save_loaded_asset(mat)
    return mat


def make_sky():
    """Unlit sky dome: the HDRI cube map seen along the view direction, rotated by Yaw (copied from UE5-SpawnPacer)."""
    m = new_material("M_SC_Sky")
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("two_sided", True)
    m.set_editor_property("is_sky", True)
    cam = expr(m, unreal.MaterialExpressionCameraVectorWS, -900, 0)
    yaw = scalar(m, "YawDegrees", SKY_YAW, -900, 150)
    rot = expr(m, unreal.MaterialExpressionCustom, -600, 0, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3,
               code="float s = sin(radians(Yaw)); float c = cos(radians(Yaw)); float3 d = -Dir;\n"
                    "return float3(c * d.x - s * d.y, s * d.x + c * d.y, d.z);",
               inputs=[custom_input("Dir"), custom_input("Yaw")])
    link(cam, rot, "Dir")
    link(yaw, rot, "Yaw")
    cube = expr(m, unreal.MaterialExpressionTextureSampleParameterCube, -300, 0, parameter_name="Sky", texture=tex(HDRI))
    link(rot, cube, "UVs")
    gain = scalar(m, "Intensity", SKY_INTENSITY, -300, 250)
    mul = expr(m, unreal.MaterialExpressionMultiply, 0, 0)
    link(cube, mul, "A", "RGB")
    link(gain, mul, "B")
    to_prop(mul, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    return finish(m)


def make_ground():
    """The plain: Poly Haven's gravelly sand and sandy gravel scans on world UVs, blended by a large-scale mask taken from
    the sand texture itself (sampled 25 times larger), so neither repeat shows; slightly warmer far away."""
    m = new_material("M_SC_Ground")
    a_col = find_texture("gravelly_sand", "_diff_")
    a_nor = find_texture("gravelly_sand", "_nor_gl_")
    a_rgh = find_texture("gravelly_sand", "_arm_")      # AO, roughness, metal packed in R, G, B
    b_col = find_texture("sandy_gravel_02", "_diff_")
    b_nor = find_texture("sandy_gravel_02", "_nor_gl_")
    uv_a = world_uv(m, GROUND_TILE_A, -2000, -600)
    uv_b = world_uv(m, GROUND_TILE_B, -2000, 0)
    uv_m = world_uv(m, GROUND_TILE_MASK, -2000, 600)
    ca = texture_sample(m, a_col, uv_a, -1300, -700)
    na = texture_sample(m, a_nor, uv_a, -1300, -450, normal=True)
    ra = texture_sample(m, a_rgh, uv_a, -1300, -200)
    cb = texture_sample(m, b_col, uv_b, -1300, 50)
    nb = texture_sample(m, b_nor, uv_b, -1300, 300, normal=True)
    mask = texture_sample(m, a_col, uv_m, -1300, 600)
    blend = expr(m, unreal.MaterialExpressionCustom, -700, -300, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3,
                 code="float k = saturate((M.r - 0.32) * 5.0);\nreturn lerp(A, B, k) * Tint;",
                 inputs=[custom_input("A"), custom_input("B"), custom_input("M"), custom_input("Tint")])
    link(ca, blend, "A", "RGB")
    link(cb, blend, "B", "RGB")
    link(mask, blend, "M", "RGB")
    link(vector(m, "Tint", GROUND_TINT, -1300, 850), blend, "Tint")
    # The painted flower carpet (make_bloom_map.py): one texture over the 320 m flower area, mapped by world position.
    wp = expr(m, unreal.MaterialExpressionWorldPosition, -1300, 1100)
    bloom_uv = expr(m, unreal.MaterialExpressionCustom, -1100, 1100, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT2,
                    code="return float2((P.x + R) / (2.0 * R), (R - P.y) / (2.0 * R));",
                    inputs=[custom_input("P"), custom_input("R")])
    link(wp, bloom_uv, "P")
    link(scalar(m, "BloomReach", FLOWER_REACH, -1300, 1250), bloom_uv, "R")
    bloom = texture_sample(m, import_bloom_map(), bloom_uv, -900, 1100)
    carpet = expr(m, unreal.MaterialExpressionCustom, -400, -300, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3,
                  code="float far = saturate((length(P.xy) - 14000.0) / 30000.0);\n"
                       "return lerp(G, F.rgb, saturate(F.a * S)) * lerp(float3(1, 1, 1), T, far);",
                  inputs=[custom_input("G"), custom_input("F"), custom_input("S"), custom_input("P"), custom_input("T")])
    # Beyond the flower area the plain darkens towards the olive-brown scrub of the HDRI's own ground (T), so the
    # ground plane meets the photographed mountains without a pale band.
    link(wp, carpet, "P")
    link(vector(m, "ScrubTint", SCRUB_TINT, -700, 1400), carpet, "T")
    link(blend, carpet, "G")
    link(bloom, carpet, "F", "RGBA")
    link(scalar(m, "BloomStrength", BLOOM_STRENGTH, -700, 1250), carpet, "S")
    to_prop(carpet, unreal.MaterialProperty.MP_BASE_COLOR)
    nblend = expr(m, unreal.MaterialExpressionCustom, -700, 200, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3,
                  code="float k = saturate((M.r - 0.32) * 5.0);\nreturn normalize(lerp(A, B, k));",
                  inputs=[custom_input("A"), custom_input("B"), custom_input("M")])
    link(na, nblend, "A", "RGB")
    link(nb, nblend, "B", "RGB")
    link(mask, nblend, "M", "RGB")
    to_prop(nblend, unreal.MaterialProperty.MP_NORMAL)
    rough = expr(m, unreal.MaterialExpressionCustom, -700, 500, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT1,
                 code="return max(R, 0.9);", inputs=[custom_input("R")])
    link(ra, rough, "R", "G")
    to_prop(rough, unreal.MaterialProperty.MP_ROUGHNESS)
    # Dry sand has almost no sheen; the default 0.5 made it glare against the low sun.
    to_prop(scalar(m, "Specular", 0.1, -700, 700), unreal.MaterialProperty.MP_SPECULAR)
    return finish(m)


def import_bloom_map():
    """make_bloom_map.py's PNG as /Game/Showcase/Generated/T_BloomMap (sRGB colour, alpha = flower coverage)."""
    if not os.path.exists(BLOOM_PNG):
        raise RuntimeError(f"{BLOOM_PNG} missing: run Tools/showcase/make_bloom_map.py first")
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", BLOOM_PNG)
    task.set_editor_property("destination_path", GENERATED)
    task.set_editor_property("destination_name", "T_BloomMap")
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_existing", True)
    task.set_editor_property("save", True)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    t = unreal.load_asset(f"{GENERATED}/T_BloomMap")
    if not t:
        raise RuntimeError("bloom map import failed")
    return t


def make_metal(name, rgb, metallic, roughness):
    m = new_material(name)
    to_prop(vector(m, "Base", rgb, -500, -200), unreal.MaterialProperty.MP_BASE_COLOR)
    to_prop(scalar(m, "Metallic", metallic, -500, -50), unreal.MaterialProperty.MP_METALLIC)
    to_prop(scalar(m, "Roughness", roughness, -500, 100), unreal.MaterialProperty.MP_ROUGHNESS)
    return finish(m)


def make_ring():
    """The drone's ring: emissive in the colour ANCLShowcaseView writes into the component's custom primitive data 0..2."""
    m = new_material("M_SC_DroneRing")
    col = vector(m, "RingColor", (0.1, 0.75, 1.0), -700, 0)
    col.set_editor_property("use_custom_primitive_data", True)
    col.set_editor_property("primitive_data_index", 0)
    gain = scalar(m, "Glow", RING_GLOW, -700, 200)
    mul = expr(m, unreal.MaterialExpressionMultiply, -400, 100)
    link(col, mul, "A")
    link(gain, mul, "B")
    to_prop(mul, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    to_prop(vector(m, "Base", (0.02, 0.02, 0.02), -400, -150), unreal.MaterialProperty.MP_BASE_COLOR)
    to_prop(scalar(m, "Roughness", 0.3, -400, 300), unreal.MaterialProperty.MP_ROUGHNESS)
    return finish(m)


def make_beam():
    """A threat drone's beam: unlit, additive, so it reads as light and never darkens what is behind it."""
    m = new_material("M_SC_Beam")
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_ADDITIVE)
    col = vector(m, "BeamColor", THREAT_COLOR, -600, 0)
    gain = scalar(m, "Glow", BEAM_GLOW, -600, 200)
    mul = expr(m, unreal.MaterialExpressionMultiply, -300, 100)
    link(col, mul, "A")
    link(gain, mul, "B")
    to_prop(mul, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    return finish(m)


def make_lamp():
    """A prop's relevancy lamp: emissive strength = the instance's custom data 0 (ANCLShowcaseView sets it per prop)."""
    m = new_material("M_SC_Lamp")
    level = expr(m, unreal.MaterialExpressionPerInstanceCustomData, -800, 100, data_index=0, const_default_value=0.0)
    col = vector(m, "LampColor", LAMP_COLOR, -800, -100)
    gain = scalar(m, "Glow", LAMP_GLOW, -800, 300)
    mul = expr(m, unreal.MaterialExpressionMultiply, -500, 0)
    link(col, mul, "A")
    link(level, mul, "B")
    mul2 = expr(m, unreal.MaterialExpressionMultiply, -300, 100)
    link(mul, mul2, "A")
    link(gain, mul2, "B")
    to_prop(mul2, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    to_prop(vector(m, "Base", (0.05, 0.06, 0.05), -300, -200), unreal.MaterialProperty.MP_BASE_COLOR)
    to_prop(scalar(m, "Roughness", 0.2, -300, 300), unreal.MaterialProperty.MP_ROUGHNESS)
    MEL.set_base_material_usage(m, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES, True)
    return finish(m)


# --- Actors -------------------------------------------------------------------------------------------------------------------
def spawn(cls, loc, rot=(0.0, 0.0, 0.0), label=None, folder=None):
    a = actors.spawn_actor_from_class(cls, unreal.Vector(*loc), unreal.Rotator(roll=rot[0], pitch=rot[1], yaw=rot[2]))
    if label:
        a.set_actor_label(label)
    if folder:
        a.set_folder_path(folder)
    return a


def place(static_mesh, loc, yaw=0.0, scale=1.0, label=None, folder="Dressing", materials=None, shadows=True, pitch=0.0, roll=0.0):
    a = spawn(unreal.StaticMeshActor, loc, (roll, pitch, yaw), label, folder)
    c = a.static_mesh_component
    c.set_mobility(unreal.ComponentMobility.STATIC)
    c.set_static_mesh(static_mesh)
    c.set_world_scale3d(unreal.Vector(scale, scale, scale) if not isinstance(scale, tuple) else unreal.Vector(*scale))
    c.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    c.set_editor_property("cast_shadow", shadows)
    for i, mat in (materials or {}).items():
        c.set_material(i, mat)
    return a


def grounded(path, x, y, yaw, scale, sink=0.0):
    """Transform that stands a mesh with its bounds centre (XY) at x, y and its lowest point at Z = -sink."""
    lo, hi = bounds(path)
    cx, cy = 0.5 * (lo[0] + hi[0]) * scale, 0.5 * (lo[1] + hi[1]) * scale
    r = math.radians(yaw)
    loc = (x - (cx * math.cos(r) - cy * math.sin(r)), y - (cx * math.sin(r) + cy * math.cos(r)), -sink - lo[2] * scale)
    return loc


DRESSING = []     # every placed tree, bush and boulder: written to Saved/showcase_dressing.json for planning cameras


def place_grounded(path, x, y, yaw, scale, folder, sink=0.0):
    lo, hi = bounds(path)
    DRESSING.append({"folder": folder, "mesh": path.rsplit("/", 1)[-1].split(".")[0], "x": round(x), "y": round(y),
                     "height": round((hi[2] - lo[2]) * scale)})
    return place(mesh(path), grounded(path, x, y, yaw, scale, sink), yaw, scale, folder=folder)


def to_transform(path, x, y, yaw, scale, sink=0.0):
    loc = grounded(path, x, y, yaw, scale, sink)
    return unreal.Transform(location=unreal.Vector(*loc), rotation=unreal.Rotator(roll=0.0, pitch=0.0, yaw=yaw),
                            scale=unreal.Vector(scale, scale, scale))


# --- Placement rules from the seeded plan ---------------------------------------------------------------------------------
class Plan:
    def __init__(self):
        text = unreal.NCLShowcaseView.make_plan_json(1, 256, 768, 8)
        with open(os.path.join(PROJECT, "Saved", "showcase_plan.json"), "w", encoding="utf-8") as f:
            f.write(text)                  # for planning camera positions outside the editor
        d = json.loads(text)
        self.drones = d["drones"]          # [cx, cy, cz, radius, angular speed, phase]
        self.avatars = d["avatars"]
        self.props = d["props"]
        log(f"plan hash {d['hash']:#010x}: {len(self.drones)} drones, {len(self.avatars)} avatar loops, {len(self.props)} props")
        cell = 400.0
        self.cell = cell
        self.prop_grid = {}
        for px, py in self.props:
            self.prop_grid.setdefault((int(px // cell), int(py // cell)), []).append((px, py))

    def near_prop(self, x, y, clearance):
        gx, gy = int(x // self.cell), int(y // self.cell)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for px, py in self.prop_grid.get((gx + dx, gy + dy), ()):
                    if (px - x) ** 2 + (py - y) ** 2 < clearance ** 2:
                        return True
        return False

    def near_avatar_path(self, x, y, clearance):
        return any(abs(math.hypot(x - a[0], y - a[1]) - a[3]) < clearance for a in self.avatars)


def inside_arena(x, y, margin=0.0):
    return abs(x) < ARENA + margin and abs(y) < ARENA + margin


def scatter_sets(plan):
    """Every instanced placement: flowers (four colour species in patches), low succulents and bushes, stones."""
    rng = random.Random(SCATTER_SEED)
    sets = {}

    def add(path, x, y, yaw, scale, sink=0.0):
        sets.setdefault(path, []).append(to_transform(path, x, y, yaw, scale, sink))

    species = {k: meshes(k) for k in ("flower_ursinia", "flower_gazania", "flower_heliophila", "leipoldtia_schultzei",
                                     "cheiridopsis_succulent", "didelta_spinosa",
                                     "namaqualand_stones_01", "namaqualand_rocks_01", "searsia_lucida")}
    for k, v in species.items():
        if not v:
            raise RuntimeError(f"no meshes imported for {k}")
    kinds = ("flower_ursinia", "flower_gazania", "flower_heliophila", "leipoldtia_schultzei")   # bloom_field.species order

    # Flowers: patches of carpet (FLOWER_DENSITY per square metre where the patch noise is high) over the arena and its
    # surroundings out to FLOWER_REACH, thinning beyond the arena; a sparse scatter between the patches.
    candidates = int(FLOWER_DENSITY * (2.0 * FLOWER_REACH / 100.0) ** 2)
    for _ in range(candidates):
        x, y = rng.uniform(-FLOWER_REACH, FLOWER_REACH), rng.uniform(-FLOWER_REACH, FLOWER_REACH)
        edge = max(abs(x), abs(y))
        fade = 1.0 if edge < ARENA else max(0.0, 1.0 - (edge - ARENA) / (FLOWER_REACH - ARENA))
        if rng.random() > (0.06 + 0.94 * bloom_field.density(x, y)) * fade:
            continue
        if plan.near_prop(x, y, 95.0):      # keep each crate (about 110 x 60 cm) and its lamp in the clear
            continue
        # The patch's own species, or (one in six) another one, as in the painted carpet.
        h = bloom_field.hue(x, y) + rng.uniform(-bloom_field.HUE_JITTER, bloom_field.HUE_JITTER)
        kind = kinds[bloom_field.species_of(h) if rng.random() > 0.17 else rng.randrange(4)]
        add(rng.choice(species[kind]), x, y, rng.uniform(0, 360), rng.uniform(1.0, 1.6), sink=1.0)

    # Low succulents and bushes (all lower than the lowest drone), stones; never on a crate or a player's path.
    for kind, count, smin, smax in BUSHES:
        placed = 0
        while placed < count:
            x, y = rng.uniform(-BUSH_REACH, BUSH_REACH), rng.uniform(-BUSH_REACH, BUSH_REACH)
            if plan.near_prop(x, y, 160.0) or plan.near_avatar_path(x, y, 170.0):
                continue
            path = rng.choice(species[kind])
            scale = rng.uniform(smin, smax)
            lo, hi = bounds(path)
            if inside_arena(x, y, 300.0) and (hi[2] - lo[2]) * scale > MAX_ARENA_HEIGHT:
                continue
            add(path, x, y, rng.uniform(0, 360), scale, sink=3.0)
            placed += 1
    # The far plain, out to FAR_REACH: bushes and boulders only (instanced, so tens of thousands are cheap with Nanite),
    # so the flat ground between the arena and the HDRI's own mountains reads as scrubland, not as a salt pan.
    for kind, count in FAR_SCATTER:
        meshes_kind = species.get(kind) or meshes(kind)
        for _ in range(count):
            r = BUSH_REACH + (FAR_REACH - BUSH_REACH) * math.sqrt(rng.random())
            a = rng.uniform(0.0, 2.0 * math.pi)
            x, y = r * math.cos(a), r * math.sin(a)
            add(rng.choice(meshes_kind), x, y, rng.uniform(0, 360), rng.uniform(0.9, 1.8), sink=8.0)
    log("scatter: " + ", ".join(f"{p.rsplit('/', 1)[-1].split('.')[0]}={len(t)}" for p, t in sorted(sets.items())))
    return sets


def edge_dressing(plan):
    """Quiver trees, tall bushes and granite boulders outside the arena (no drone flies there), plus a few low boulders in
    it, never on a player's path or a crate."""
    rng = random.Random(EDGE_SEED)
    trees = meshes("quiver_tree_01") + meshes("quiver_tree_02")
    dead = meshes("dead_quiver_trunk")
    boulders = (meshes("namaqualand_boulder_02") + meshes("namaqualand_boulder_03") + meshes("namaqualand_boulder_04")
                + meshes("namaqualand_boulder_05"))
    pack = meshes("namaqualand_boulders_01")
    tall_bush = meshes("searsia_lucida")

    def ring_point(rmin, rmax):
        while True:
            x, y = rng.uniform(-rmax, rmax), rng.uniform(-rmax, rmax)
            edge = max(abs(x), abs(y))
            if rmin <= edge <= rmax:
                return x, y

    for _ in range(TREE_COUNT):
        x, y = ring_point(ARENA + 400, ARENA + 9000)
        place_grounded(rng.choice(trees), x, y, rng.uniform(0, 360), rng.uniform(1.3, 2.1), "Trees", sink=10.0)
    for _ in range(DEAD_COUNT):
        x, y = ring_point(ARENA + 600, ARENA + 9000)
        place_grounded(rng.choice(dead), x, y, rng.uniform(0, 360), rng.uniform(1.0, 1.5), "Trees", sink=10.0)
    for _ in range(TALL_BUSH_COUNT):
        x, y = ring_point(ARENA + 300, ARENA + 12000)
        place_grounded(rng.choice(tall_bush), x, y, rng.uniform(0, 360), rng.uniform(0.9, 1.4), "Bushes", sink=5.0)
    for _ in range(BOULDER_COUNT):
        x, y = ring_point(ARENA + 500, ARENA + 20000)
        place_grounded(rng.choice(boulders + pack), x, y, rng.uniform(0, 360), rng.uniform(1.0, 2.6), "Boulders",
                       sink=rng.uniform(20.0, 80.0))
    placed = 0
    while placed < ARENA_BOULDERS:
        x, y = rng.uniform(-ARENA + 300, ARENA - 300), rng.uniform(-ARENA + 300, ARENA - 300)
        if plan.near_prop(x, y, 300.0) or plan.near_avatar_path(x, y, 350.0):
            continue
        path = rng.choice(boulders)
        lo, hi = bounds(path)
        scale = min(1.0, MAX_ARENA_HEIGHT / max(1.0, hi[2] - lo[2]))
        place_grounded(path, x, y, rng.uniform(0, 360), scale, "Boulders", sink=25.0)
        placed += 1


def runner_speed(anim):
    """The ground speed the jog animation is authored at, in cm/s: the clip carries root motion, so it is the root bone's
    travel over one loop divided by the loop length (read with the editor's AnimPose library). ANCLShowcaseView plays
    the clip with root motion ignored and scales the play rate by AvatarSpeed / this, so the feet do not slide.
    Falls back to 600 (the value measured on UE 5.8.4) if the pose API fails."""
    try:
        length = anim.get_play_length()
        opts = unreal.AnimPoseEvaluationOptions()
        ends = []
        for t in (0.0, length):
            pose = unreal.AnimPoseExtensions.get_anim_pose_at_time(anim, t, opts)
            ends.append(unreal.AnimPoseExtensions.get_bone_pose(pose, "root", unreal.AnimPoseSpaces.WORLD).translation)
        speed = math.hypot(ends[1].x - ends[0].x, ends[1].y - ends[0].y) / length
        log(f"runner: jog length {length:.3f} s, root travel {speed * length:.1f} cm, speed {speed:.1f} cm/s")
        return float(speed) if speed > 50.0 else 600.0
    except Exception as e:  # the pose library is editor-only and changes between versions; the default is safe
        log(f"runner: speed not measured ({e}); using 600")
        return 600.0


def build_map(mats):
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if assets.does_asset_exist(MAP):
        assets.delete_asset(MAP)
    if not les.new_level(MAP):
        raise RuntimeError("new_level failed")
    plan = Plan()

    # Sky, light and atmosphere ---------------------------------------------------------------------------------------------
    sphere = unreal.load_asset("/Engine/BasicShapes/Sphere")
    sky = place(sphere, (0, 0, 0), scale=200000.0, label="SkyDome", folder="Lighting", materials={0: mats["sky"]}, shadows=False)
    sky.static_mesh_component.set_mobility(unreal.ComponentMobility.MOVABLE)

    skylight = spawn(unreal.SkyLight, (0, 0, 2000), label="SkyLight", folder="Lighting")
    slc = skylight.light_component
    slc.set_mobility(unreal.ComponentMobility.MOVABLE)
    slc.set_editor_property("source_type", unreal.SkyLightSourceType.SLS_CAPTURED_SCENE)
    slc.set_editor_property("real_time_capture", True)
    slc.set_editor_property("intensity", SKYLIGHT_INTENSITY)

    sun = spawn(unreal.DirectionalLight, (0, 0, 3000), (0.0, -SUN_ELEVATION, SUN_AZIMUTH + 180.0), label="SunLight", folder="Lighting")
    sc = sun.light_component
    sc.set_mobility(unreal.ComponentMobility.MOVABLE)
    sc.set_editor_property("intensity", SUN_LUX)
    sc.set_editor_property("light_color", unreal.Color(r=SUN_COLOR[0], g=SUN_COLOR[1], b=SUN_COLOR[2], a=255))
    sc.set_editor_property("light_source_angle", 1.0)
    sc.set_editor_property("volumetric_scattering_intensity", 1.2)

    fog = spawn(unreal.ExponentialHeightFog, (0, 0, 0), label="HeightFog", folder="Lighting")
    fc = fog.component
    fc.set_editor_property("fog_density", FOG_DENSITY)
    fc.set_editor_property("fog_height_falloff", 0.02)
    fc.set_editor_property("start_distance", 3000.0)
    fc.set_editor_property("fog_cutoff_distance", 3000000.0)
    fc.set_editor_property("inscattering_color_cubemap", tex(HDRI))
    fc.set_editor_property("inscattering_color_cubemap_angle", SKY_YAW)
    fc.set_editor_property("inscattering_texture_tint", unreal.LinearColor(FOG_TINT, FOG_TINT, FOG_TINT, 1.0))
    fc.set_editor_property("enable_volumetric_fog", True)
    fc.set_editor_property("volumetric_fog_scattering_distribution", 0.75)
    fc.set_editor_property("volumetric_fog_extinction_scale", 0.5)

    ppv = spawn(unreal.PostProcessVolume, (0, 0, 0), label="PostProcess", folder="Lighting")
    ppv.set_editor_property("unbound", True)
    s = ppv.settings
    for prop, value in POST.items():
        s.set_editor_property("override_" + prop, True)
        s.set_editor_property(prop, value)
    ppv.set_editor_property("settings", s)

    # Ground ------------------------------------------------------------------------------------------------------------------
    plane = unreal.load_asset("/Engine/BasicShapes/Plane")
    place(plane, (0, 0, 0), scale=(GROUND_SIZE, GROUND_SIZE, 1.0), label="Ground", folder="Terrain",
          materials={0: mats["ground"]}, shadows=False)

    # Dressing ----------------------------------------------------------------------------------------------------------------
    edge_dressing(plan)
    scatter = spawn(unreal.NCLShowcaseScatter, (0, 0, 0), label="Scatter", folder="Dressing")
    sets = []
    for path, transforms in sorted(scatter_sets(plan).items()):
        st = unreal.NCLScatterSet()
        st.set_editor_property("mesh", mesh(path))
        st.set_editor_property("instances", transforms)
        lo, hi = bounds(path)
        st.set_editor_property("cast_shadow", (hi[2] - lo[2]) > 25.0)   # tiny flowers cast no shadow (cheaper, no noise)
        sets.append(st)
    scatter.set_editor_property("sets", sets)

    # The view: dresses the bench actors at run time --------------------------------------------------------------------------
    view = spawn(unreal.NCLShowcaseView, (0, 0, 0), label="ShowcaseView", folder="Gameplay")
    cube = unreal.load_asset("/Engine/BasicShapes/Cylinder")
    crate_path = meshes("old_military_crate")[0]
    anim = unreal.load_asset(f"{MANNY}/Anims/Unarmed/Jog/MF_Unarmed_Jog_Fwd")
    props = {
        "drone_body_mesh": sphere, "drone_body_material": mats["drone_body"],
        "drone_ring_mesh": cube, "drone_ring_material": mats["ring"],
        "beam_mesh": cube, "beam_material": mats["beam"],
        "runner_mesh": unreal.load_asset(f"{MANNY}/Meshes/SKM_Manny_Simple"), "run_anim": anim,
        "run_anim_speed": runner_speed(anim),
        "crate_mesh": mesh(crate_path), "lamp_mesh": sphere, "lamp_material": mats["lamp"],
        "threat_color": unreal.LinearColor(*THREAT_COLOR, 1.0),
    }
    for k, v in props.items():
        if v is None:
            raise RuntimeError(f"view property {k}: asset missing")
        view.set_editor_property(k, v)

    # The default pawn class is none (ANCLGameMode); a player start still decides where the controller begins.
    spawn(unreal.PlayerStart, (0, -ARENA - 2000, 300), label="PlayerStart", folder="Gameplay")

    if not les.save_current_level():
        raise RuntimeError("save_current_level failed")
    with open(os.path.join(PROJECT, "Saved", "showcase_dressing.json"), "w", encoding="utf-8") as f:
        json.dump(DRESSING, f, indent=0)
    log(f"map saved: {MAP}")


# --- Scene data (tuned by looking at preview renders) -----------------------------------------------------------------------
HDRI = "klippad_dawn_1/klippad_dawn_1_8k"
SKY_YAW = 0.0
SKY_INTENSITY = 1.6
SKYLIGHT_INTENSITY = 1.0
SUN_AZIMUTH = 200.0          # degrees from +X towards +Y: where the light comes from
SUN_ELEVATION = 22.0
SUN_LUX = 26.0
SUN_COLOR = (255, 206, 158)
FOG_DENSITY = 0.012
FOG_TINT = 1.7
GROUND_SIZE = 30000.0        # the plane is 1 m: 30 km across
GROUND_TILE_A = 380.0
GROUND_TILE_B = 610.0
GROUND_TILE_MASK = 9500.0
GROUND_TINT = (0.72, 0.66, 0.62)
BLOOM_STRENGTH = 1.0
SCRUB_TINT = (0.55, 0.56, 0.47)
RING_GLOW = 14.0
THREAT_COLOR = (1.0, 0.06, 0.01)    # deep red-orange: brighter mixes turn yellow in the tone mapper
BEAM_GLOW = 6.0
LAMP_COLOR = (0.15, 1.0, 0.30)
LAMP_GLOW = 6.0
SCATTER_SEED = 5
EDGE_SEED = 7
FLOWER_DENSITY = 10.0       # candidates per square metre (about half are kept in the arena)
FLOWER_REACH = 16000.0
BUSH_REACH = 15000.0
FAR_REACH = 300000.0         # 3 km
FAR_SCATTER = [("searsia_lucida", 60000), ("didelta_spinosa", 80000),
               ("namaqualand_boulder_03", 2500), ("namaqualand_boulder_04", 2500), ("namaqualand_boulders_01", 4000)]
MAX_ARENA_HEIGHT = 130.0     # the lowest drone's body is at about 185 cm
BUSHES = [("cheiridopsis_succulent", 1500, 0.9, 1.3), ("didelta_spinosa", 1600, 0.8, 1.2),
          ("namaqualand_stones_01", 2200, 0.8, 1.6),
          ("namaqualand_rocks_01", 900, 0.6, 1.2)]
TREE_COUNT = 70
DEAD_COUNT = 8
TALL_BUSH_COUNT = 160
BOULDER_COUNT = 120
ARENA_BOULDERS = 40
POST = {
    "dynamic_global_illumination_method": unreal.DynamicGlobalIlluminationMethod.LUMEN,
    "reflection_method": unreal.ReflectionMethod.LUMEN,
    "auto_exposure_method": unreal.AutoExposureMethod.AEM_MANUAL,
    "auto_exposure_apply_physical_camera_exposure": False,
    "auto_exposure_bias": -1.1,
    "white_temp": 6900.0,         # a little warmer than neutral (6500): morning
    "color_saturation": unreal.Vector4(1.08, 1.08, 1.08, 1.0),
    "color_contrast": unreal.Vector4(1.06, 1.06, 1.06, 1.0),
    "bloom_intensity": 0.6,
    "vignette_intensity": 0.3,
    "film_grain_intensity": 0.05,
    "scene_fringe_intensity": 0.12,
    "lumen_final_gather_quality": 2.0,
    "lumen_reflection_quality": 1.0,
}


def fix_imported_materials():
    """Interchange's glTF material instances carry neither the Nanite nor the instanced-mesh usage flag; without them a
    cooked or -game run draws the default material on a Nanite mesh or an instanced one. Instance-level usage overrides fix
    that (copied from UE5-SpawnPacer and extended to instancing)."""
    for path in assets.list_assets(ART, recursive=True, include_folder=False):
        mi = unreal.load_asset(path)
        if not isinstance(mi, unreal.MaterialInstanceConstant):
            continue
        changed = False
        for usage in (unreal.MaterialUsage.MATUSAGE_NANITE, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES):
            if not MEL.has_material_usage(mi, usage):
                MEL.set_material_usage_override(mi, usage, True, True)
                changed = True
        if changed:
            assets.save_loaded_asset(mi)


def main():
    unreal.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous(["/Game"], True)
    fix_imported_materials()
    mats = {
        "sky": make_sky(),
        "ground": make_ground(),
        "drone_body": make_metal("M_SC_DroneBody", (0.05, 0.055, 0.06), 0.85, 0.32),
        "ring": make_ring(),
        "beam": make_beam(),
        "lamp": make_lamp(),
    }
    build_map(mats)


main()
