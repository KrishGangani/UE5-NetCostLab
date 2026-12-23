"""Where the Showcase's spring flowers grow: one deterministic field shared by the scene builder and the bloom map.

ue_build_scene.py (the editor's Python) places the 3D flowers with it; make_bloom_map.py (ordinary Python with numpy)
paints the ground texture's flower speckles with it, so the painted carpet seen from afar and the 3D flowers seen close
up are the same patches. Pure integer hashing (no Python hash(), no random module), so both give identical values.

density(x, y) -> 0..1   how thick the carpet is here (patches about 13 m across with ragged edges)
species(x, y) -> 0..3   which flower dominates here (0 ursinia orange, 1 gazania yellow, 2 heliophila, 3 leipoldtia)
Coordinates are world centimetres.
"""
import math

DENSITY_SEED, DENSITY_CELL = 12, 1300.0
DETAIL_SEED, DETAIL_CELL, DETAIL_WEIGHT = 13, 420.0, 0.32    # a second, finer octave: ragged patch edges
HUE_SEED, HUE_CELL = 11, 2600.0
SPECIES_EDGES = (0.38, 0.60, 0.80)     # hue thresholds between the four species
MASK = 0xFFFFFFFF


def hash01(ix, iy, seed):
    """An integer hash of a grid corner -> 0..1 (the same arithmetic as make_bloom_map's numpy version)."""
    h = (ix * 0x8DA6B343 + iy * 0xD8163841 + seed * 0xCB1AB31F) & MASK
    h ^= h >> 13
    h = (h * 0x5BD1E995) & MASK
    h ^= h >> 15
    return h / 4294967296.0


def value_noise(x, y, seed, cell):
    fx, fy = x / cell, y / cell
    ix, iy = math.floor(fx), math.floor(fy)
    tx, ty = fx - ix, fy - iy
    tx, ty = tx * tx * (3 - 2 * tx), ty * ty * (3 - 2 * ty)
    a, b = hash01(ix, iy, seed), hash01(ix + 1, iy, seed)
    c, d = hash01(ix, iy + 1, seed), hash01(ix + 1, iy + 1, seed)
    return (a * (1 - tx) + b * tx) * (1 - ty) + (c * (1 - tx) + d * tx) * ty


def patch(d):
    """Noise value -> carpet thickness: none below 0.42, full above 0.62, smooth in between."""
    t = min(1.0, max(0.0, (d - 0.42) / 0.2))
    return t * t * (3 - 2 * t)


def density_noise(x, y):
    return ((1.0 - DETAIL_WEIGHT) * value_noise(x, y, DENSITY_SEED, DENSITY_CELL)
            + DETAIL_WEIGHT * value_noise(x, y, DETAIL_SEED, DETAIL_CELL))


def density(x, y):
    return patch(density_noise(x, y))


HUE_JITTER = 0.09     # callers add a random +-HUE_JITTER to the hue, so neighbouring species mix at a border


def hue(x, y):
    return value_noise(x, y, HUE_SEED, HUE_CELL)


def species_of(h):
    return sum(1 for e in SPECIES_EDGES if h >= e)


def species(x, y):
    return species_of(hue(x, y))
