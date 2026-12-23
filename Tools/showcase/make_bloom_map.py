"""Paint the Showcase ground's flower carpet: a 4096 x 4096 RGBA texture over the 320 m x 320 m flower area (media only).

    python -I Tools/showcase/make_bloom_map.py      (needs numpy and Pillow; run before ue_build_scene.py)

The 3D flower meshes are 4 to 40 cm tall; a real Namaqualand carpet has hundreds of heads per square metre, far more than
can be instanced. So the ground material draws the carpet as colour: each texel (7.8 cm, about one flower head) is a
flower with the probability the shared field gives (bloom_field.density, the same patches the 3D flowers are placed in),
in the colour of the species that dominates there (bloom_field.species), with some variation; alpha = 1 where a flower
is. Seen from afar the texture's mips blend the speckles into a tinted carpet; close up the 3D flowers stand on top.
Output: NetCostLab/ArtSource/generated/T_BloomMap.png (git-ignored, like all art; ue_build_scene.py imports it).
"""
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)          # python -I leaves the script's folder off the path
import bloom_field as bf          # noqa: E402

OUT = os.path.normpath(os.path.join(HERE, "..", "..", "NetCostLab", "ArtSource", "generated", "T_BloomMap.png"))
SIZE = 4096
REACH = 16000.0                  # cm: the texture covers -REACH..+REACH in X and Y (ue_build_scene.py FLOWER_REACH)
ARENA = 10000.0
SEED = 21
# Flower-head colours (sRGB), sampled by eye from the Poly Haven textures: ursinia orange, gazania yellow-orange,
# heliophila white, leipoldtia magenta.
COLOURS = np.array([[236, 112, 18], [246, 170, 30], [214, 210, 200], [184, 52, 140]], dtype=np.float32)
PEAK = 0.70                      # chance that a texel is a flower where the carpet is thickest


def hash01(ix, iy, seed):
    h = (ix * 0x8DA6B343 + iy * 0xD8163841 + seed * 0xCB1AB31F) & bf.MASK
    h ^= h >> 13
    h = (h * 0x5BD1E995) & bf.MASK
    h ^= h >> 15
    return h / 4294967296.0


def value_noise(x, y, seed, cell):
    """bloom_field.value_noise on arrays (int64 arithmetic masked to 32 bits: the same values)."""
    fx, fy = x / cell, y / cell
    ix, iy = np.floor(fx).astype(np.int64), np.floor(fy).astype(np.int64)
    tx, ty = fx - ix, fy - iy
    tx, ty = tx * tx * (3 - 2 * tx), ty * ty * (3 - 2 * ty)
    a, b = hash01(ix, iy, seed), hash01(ix + 1, iy, seed)
    c, d = hash01(ix, iy + 1, seed), hash01(ix + 1, iy + 1, seed)
    return (a * (1 - tx) + b * tx) * (1 - ty) + (c * (1 - tx) + d * tx) * ty


def main():
    # Texel centres in world cm. Row 0 of the image is +Y (the ground material flips V), column 0 is -X.
    step = 2.0 * REACH / SIZE
    xs = -REACH + (np.arange(SIZE) + 0.5) * step
    ys = REACH - (np.arange(SIZE) + 0.5) * step
    x, y = np.meshgrid(xs, ys)
    noise = ((1.0 - bf.DETAIL_WEIGHT) * value_noise(x, y, bf.DENSITY_SEED, bf.DENSITY_CELL)
             + bf.DETAIL_WEIGHT * value_noise(x, y, bf.DETAIL_SEED, bf.DETAIL_CELL))
    t = np.clip((noise - 0.42) / 0.2, 0.0, 1.0)
    dens = t * t * (3 - 2 * t)
    rng = np.random.default_rng(SEED)
    hue = value_noise(x, y, bf.HUE_SEED, bf.HUE_CELL) + rng.uniform(-bf.HUE_JITTER, bf.HUE_JITTER, (SIZE, SIZE))
    kind = (hue >= bf.SPECIES_EDGES[0]).astype(np.int64) + (hue >= bf.SPECIES_EDGES[1]) + (hue >= bf.SPECIES_EDGES[2])
    edge = np.maximum(np.abs(x), np.abs(y))
    fade = np.clip(1.0 - (edge - ARENA) / (REACH - ARENA), 0.0, 1.0)

    flower = rng.random((SIZE, SIZE)) < (0.03 + PEAK * dens) * fade
    # About one flower in six is of another species than the patch's own, as in a real mixed field.
    stray = rng.random((SIZE, SIZE)) < 0.17
    kind = np.where(stray, rng.integers(0, 4, (SIZE, SIZE)), kind)
    shade = rng.uniform(0.75, 1.1, (SIZE, SIZE))[..., None]
    rgb = np.clip(COLOURS[kind] * shade, 0, 255)
    rgba = np.zeros((SIZE, SIZE, 4), dtype=np.uint8)
    rgba[..., :3] = np.where(flower[..., None], rgb, 0).astype(np.uint8)
    rgba[..., 3] = np.where(flower, 255, 0).astype(np.uint8)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    Image.fromarray(rgba).save(OUT)
    print(f"bloom map: {OUT} ({flower.mean() * 100:.1f}% of texels are flowers)")

    # Check against the scalar field the scene builder uses, at a few points.
    for wx, wy in ((123.0, -4567.0), (-8000.0, 2500.0), (15000.0, 15000.0)):
        col = int((wx + REACH) / step)
        row = int((REACH - wy) / step)
        cx, cy = xs[col], ys[row]
        assert abs(bf.density(cx, cy) - dens[row, col]) < 1e-9
    print("field check: ok")


if __name__ == "__main__":
    main()
