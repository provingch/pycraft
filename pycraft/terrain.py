"""Deterministic procedural terrain generation (Minecraft 1.0-inspired)."""

import math
from contextlib import contextmanager

import numpy as np

from . import blocks
from .config import SEA_LEVEL, SEED, WORLD_HEIGHT
from .utils import xrange


_seed = SEED
# Changes with the seed and the rules, for the caches of what depends on them.
era = 0


def set_seed(seed):
    """Set the world seed. Call before generating any terrain."""
    global _seed, era
    _seed = int(seed)
    era += 1


def current_seed():
    return _seed


def _hash(*values):
    """Deterministic 32-bit hash for integer values."""
    n = _seed & 0xFFFFFFFF
    for i, v in enumerate(values):
        n ^= ((int(v) & 0xFFFFFFFF) * (374761393 + i * 668265263)) & 0xFFFFFFFF
        n = (n ^ (n >> 13)) * 1274126177 & 0xFFFFFFFF
        n ^= n >> 16
    return n & 0xFFFFFFFF


def hashes(*values):
    """Same as ``_hash`` for integer arrays."""
    n = np.uint64(_seed & 0xFFFFFFFF)
    for i, v in enumerate(values):
        v = np.asarray(v).astype(np.int64).astype(np.uint64) & np.uint64(0xFFFFFFFF)
        n = n ^ (v * np.uint64(374761393 + i * 668265263)) & np.uint64(0xFFFFFFFF)
        n = (n ^ (n >> np.uint64(13))) * np.uint64(1274126177) & np.uint64(0xFFFFFFFF)
        n = n ^ (n >> np.uint64(16))
    return n.astype(np.int64)


def noise2(x, z):
    """Smooth deterministic value noise in [0, 1]."""
    x0 = int(math.floor(x))
    z0 = int(math.floor(z))
    x1 = x0 + 1
    z1 = z0 + 1
    sx = x - x0
    sz = z - z0

    def value(ix, iz):
        return (_hash(ix, iz) & 0xFFFF) / 0xFFFF

    n00 = value(x0, z0)
    n10 = value(x1, z0)
    n01 = value(x0, z1)
    n11 = value(x1, z1)
    ix0 = n00 + (n10 - n00) * sx
    ix1 = n01 + (n11 - n01) * sx
    return ix0 + (ix1 - ix0) * sz


def terrain_height(x, z):
    """Return the ground height for column ``(x, z)``."""
    base = SEA_LEVEL + 2
    height = base
    height += noise2(x * 0.03, z * 0.03) * 14
    height += noise2(x * 0.08, z * 0.08) * 5
    height += noise2(x * 0.015, z * 0.015) * 10
    height -= 14
    if _modern:
        x, z = np.array([x]), np.array([z])
        height = float(_land(x, z, np.array([height]), False)[0][0])
    h = int(round(height))
    # Keep within world bounds, leaving room for bedrock and sky.
    return max(5, min(WORLD_HEIGHT - 16, h))


# The functions below work on arrays of whole chunks.

PLAINS, BIRCH_FOREST, DESERT, SNOWY, FOREST, TAIGA, HILLS, SWAMP, RIVER, MUSHROOM, OCEAN = range(11)
BIOME_NAMES = ('Plains', 'Birch Forest', 'Desert', 'Tundra', 'Forest', 'Taiga', 'Extreme Hills', 'Swampland', 'River',
               'Mushroom Island', 'Ocean')
# Biomes where it snows instead of raining.
COLD = (SNOWY, TAIGA)

# Version 7 of the rules brought more biomes, hills and swamps. Chunks of a
# world that existed before keep the old rules, and the new shapes of the land
# fade in over this many blocks away from them.
RULES_SINCE = 7
FADE = 40.0
_modern = _world_modern = True
_old = frozenset()


def set_rules(generator, old=()):
    """Choose the rules of a world: its generator version and the chunks that keep the old ones."""
    global _modern, _world_modern, _old, era
    rules = generator >= RULES_SINCE, frozenset(old)
    if rules != (_world_modern, _old):
        _modern = _world_modern = rules[0]
        _old = rules[1]
        era += 1


def touches_old(chunks):
    """Return whether some chunks keep the old rules."""
    return not _old.isdisjoint(chunks)


@contextmanager
def old_rules(old=True):
    """Use the old rules, or the ones of the world, for what must match the chunks that keep them."""
    global _modern
    saved = _modern
    _modern = _world_modern and not old
    try:
        yield
    finally:
        _modern = saved


def noise(x, z):
    """Same as ``noise2`` for arrays."""
    x0, z0 = np.floor(x), np.floor(z)
    sx, sz = x - x0, z - z0

    def value(ix, iz):
        return (hashes(ix, iz) & 0xFFFF) / 0xFFFF

    n00, n10 = value(x0, z0), value(x0 + 1, z0)
    n01, n11 = value(x0, z0 + 1), value(x0 + 1, z0 + 1)
    ix0 = n00 + (n10 - n00) * sx
    ix1 = n01 + (n11 - n01) * sx
    return ix0 + (ix1 - ix0) * sz


def _old_heights(x, z):
    """Return the heights of the old rules, before rounding."""
    height = SEA_LEVEL + 2 + noise(x * 0.03, z * 0.03) * 14
    height = height + noise(x * 0.08, z * 0.08) * 5
    height = height + noise(x * 0.015, z * 0.015) * 10
    return height - 14


def heights(x, z):
    """Same as ``terrain_height`` for arrays."""
    return land(x, z)[0]


def land(x, z, with_biomes=False):
    """Return the ground height of some columns, and their biomes if asked."""
    base = _old_heights(x, z)
    if _modern:
        height, biome = _land(x, z, base, with_biomes)
    else:
        height, biome = base, _old_biomes(x, z) if with_biomes else None
    return np.clip(np.rint(height).astype(np.int64), 5, WORLD_HEIGHT - 16), biome


def _smooth(value):
    value = np.clip(value, 0.0, 1.0)
    return value * value * (3 - 2 * value)


def _temperature(x, z):
    return noise(x * 0.008 + 900, z * 0.008 + 900) * 0.85 + noise(x * 0.05, z * 0.05 + 40) * 0.15


def _land(x, z, height, with_biomes=True):
    """Raise the hills, flatten the swamps and dig the rivers of the new rules.

    Return the new heights, before rounding, and the biomes if asked.
    """
    fade = _fade(x, z)
    temperature = _temperature(x, z)
    # Hills and swamps fade out towards deserts and snow, slowly so that they
    # have no cliffs: only the slow part of the temperature counts.
    slow = noise(x * 0.008 + 900, z * 0.008 + 900)
    mild = _smooth((slow - 0.3) / 0.12) * _smooth((0.72 - slow) / 0.12)
    hills = _smooth((noise(x * 0.006 - 2300, z * 0.006 + 2300) - 0.63) / 0.12) * mild
    swamp = _smooth((noise(x * 0.009 + 1700, z * 0.009 - 1700) - 0.64) / 0.08) * mild * (1 - hills)
    # The ocean lowers the land to its floor.
    ocean = _smooth((noise(x * 0.0025 + 7000, z * 0.0025 - 7000) - 0.62) / 0.12) * fade
    floor = SEA_LEVEL - 16 + 8 * noise(x * 0.02 - 7000, z * 0.02 + 7000)
    height = height + (np.minimum(height, floor) - height) * ocean
    # Mushroom islands are far out in the deep sea.
    spots = noise(x * 0.005 + 5000, z * 0.005 - 5000)
    island = _smooth((spots - 0.8) / 0.05) * _smooth((SEA_LEVEL - 5 - height) / 5) * fade
    hills, swamp = hills * (1 - ocean), swamp * (1 - ocean)
    peaks = 12 + 24 * noise(x * 0.025 + 500, z * 0.025 - 500) + 5 * noise(x * 0.09 - 80, z * 0.09 + 80)
    height = height + hills * fade * peaks
    # Swamps lie just around the sea level, with pools of water.
    flat = SEA_LEVEL - 1.3 + 2.2 * noise(x * 0.1 + 900, z * 0.1 - 900)
    shore = np.minimum(height, flat + 2)
    height = height + (shore + (flat - shore) * _smooth((height - SEA_LEVEL + 4) / 4) - height) * swamp * fade
    # Mushroom islands rise a little over the sea.
    height = height + (SEA_LEVEL + 1 + 7 * _smooth((spots - 0.82) / 0.06) - height) * island
    # Rivers follow a line where a slow noise is in the middle. They are three
    # blocks deep, and never deeper than the land around.
    river = _smooth((0.022 - np.abs(noise(x * 0.0035 - 4000, z * 0.0035 + 4000) - 0.5)) / 0.014)
    bed = np.minimum(height, SEA_LEVEL - 3)
    height = height + (bed - height) * river * fade * (1 - island) * (1 - ocean)
    if not with_biomes:
        return height, None
    forest = noise(x * 0.012 - 500, z * 0.012 + 500)
    birch = noise(x * 0.02 + 3100, z * 0.02 + 3100) > 0.6
    # Frozen rivers stay part of the snow around them.
    river = (river > 0.5) & (temperature >= 0.3)
    new = np.select([island > 0.5, ocean > 0.5, river, temperature > 0.66, (temperature < 0.3) & (forest > 0.5),
                     temperature < 0.3, hills > 0.5, swamp > 0.5, (forest > 0.55) & birch, forest > 0.55],
                    [MUSHROOM, OCEAN, RIVER, DESERT, TAIGA, SNOWY, HILLS, SWAMP, BIRCH_FOREST, FOREST], PLAINS)
    old = _old_columns(x, z)
    if old.any():
        new = np.where(old, _old_biomes(x, z, temperature), new)
    return height, new


def _old_columns(x, z):
    """Return which columns belong to chunks that keep the old rules."""
    if not _old:
        return np.zeros(np.shape(x), bool)
    cx, cz = np.asarray(x).astype(np.int64) >> 4, np.asarray(z).astype(np.int64) >> 4
    # Shifted to be positive, so both fit in one number.
    keys = (cx + (1 << 30)) << 32 | (cz + (1 << 30))
    unique, inverse = np.unique(keys, return_inverse=True)
    found = np.array([((k >> 32) - (1 << 30), (k & 0xFFFFFFFF) - (1 << 30)) in _old for k in unique.tolist()])
    return found[inverse].reshape(np.shape(x))


def _fade(x, z):
    """Return how much of the new shapes of the land each column gets."""
    if not _old:
        return 1.0
    x, z = np.asarray(x), np.asarray(z)
    reach = int(FADE) + 16
    near = [(cx, cz) for cx in range((int(x.min()) - reach) >> 4, ((int(x.max()) + reach) >> 4) + 1)
            for cz in range((int(z.min()) - reach) >> 4, ((int(z.max()) + reach) >> 4) + 1) if (cx, cz) in _old]
    if not near:
        return 1.0
    distance = np.full(x.shape, np.inf)
    for cx, cz in near:
        dx = np.maximum(np.maximum(cx * 16 - x, x - cx * 16 - 15), 0)
        dz = np.maximum(np.maximum(cz * 16 - z, z - cz * 16 - 15), 0)
        distance = np.minimum(distance, np.hypot(dx, dz))
    return _smooth((distance - 1) / FADE)


def _old_biomes(x, z, temperature=None):
    if temperature is None:
        temperature = _temperature(x, z)
    forest = noise(x * 0.012 - 500, z * 0.012 + 500) > 0.6
    return np.select([temperature > 0.66, temperature < 0.3, forest],
                     [DESERT, SNOWY, BIRCH_FOREST], PLAINS)


def biomes(x, z):
    """Return the biome of each column, from slow temperature and forest noise."""
    return land(x, z, True)[1]


def _lattice(coordinates, salt):
    """Return the random lattice around some points, and where they fall in it."""
    cells, parts = [], []
    for c in coordinates:
        floor = np.floor(c)
        part = c - floor
        # Smoothed, so tunnels don't bend sharply at the lattice.
        parts.append(part * part * (3 - 2 * part))
        cells.append(floor.astype(np.int64))
    starts = [int(c.min()) for c in cells]
    axes = [np.arange(s, int(c.max()) + 2) for c, s in zip(cells, starts)]
    values = (hashes(axes[0][:, None, None], axes[1][:, None], axes[2], salt) & 0xFFFF) / 0xFFFF
    return values, [c - s for c, s in zip(cells, starts)], parts


def noise3(x, y, z, salt):
    """Smooth 3D value noise in [0, 1] for lists of points."""
    values, (x, y, z), (px, py, pz) = _lattice((x, y, z), salt)

    def along_z(i, j):
        near = values[i, j, z]
        return near + (values[i, j, z + 1] - near) * pz

    def along_y(i):
        near = along_z(i, y)
        return near + (along_z(i, y + 1) - near) * py

    near = along_y(x)
    return near + (along_y(x + 1) - near) * px


def noise3_grid(x, y, z, salt):
    """Same as ``noise3`` for a block of cells indexed by [y, z, x]."""
    # One axis at a time, so that only the last step handles every cell.
    values, (x, y, z), (px, py, pz) = _lattice((x[0], y[:, 0, 0], z[:, 0]), salt)
    near = values[:, :, z]
    values = near + (values[:, :, z + 1] - near) * pz
    near = values[:, y]
    values = (near + (values[:, y + 1] - near) * py[:, None]).transpose(1, 2, 0)
    near = values[:, :, x]
    return near + (values[:, :, x + 1] - near) * px


# Caves at or below this height are full of lava.
LAVA_LEVEL = 10


def carved(x, y, z, height, noise3=noise3):
    """Return which cells are caves or ravines, given the ground height there."""
    # Tunnels follow the lines where two noises cross their middle value.
    first = np.abs(noise3(x / 22.0, y / 14.0, z / 22.0, 201) - 0.5)
    second = np.abs(noise3(x / 22.0, y / 14.0, z / 22.0, 202) - 0.5)
    caves = first * first + second * second < 0.0042
    # Ravines are long, deep and narrower at the bottom.
    depth = np.clip((y - 18) / 40.0, 0.0, 1.0)
    path = np.abs(noise(x * 0.012 + 70, z * 0.012 - 70) - 0.5)
    ravines = (path < 0.004 + 0.016 * depth) & (y > 18) & (noise(x * 0.006 - 33, z * 0.006 + 33) > 0.7)
    # Near water they stay below ground, so that nothing floods.
    roof = np.where(height >= SEA_LEVEL + 3, height, height - 5)
    return (caves | ravines) & (y > 4) & (y <= roof)


def bedrock_mask(x, y, z):
    """Minecraft-like bedrock: solid at 0, scattered at 1-4."""
    # Higher chance closer to the bottom.
    return (y <= 0) | (((hashes(x, y, z) & 0xFF) / 255.0 < (5 - y) * 0.25) & (y <= 4))


def ores(x, y, z, stone_y):
    """Return the ore of each stone cell, or AIR, based on 1.0-like ranges."""
    chance = hashes(x, y, z, 99) % 1000
    deep, low = y <= 15, y <= 31
    return np.select([
        deep & (chance < 6),
        deep & (chance < 18),
        low & (chance < 10),
        low & (chance >= 20) & (chance < 28),
        (y <= 63) & (chance >= 40) & (chance < 58),
        (chance >= 70) & (chance < 95),
        (chance >= 120) & (chance < 150),
        # Dirt pockets only deep underground.
        (chance >= 150) & (chance < 170) & (y < stone_y - 5),
    ], [
        blocks.DIAMOND_ORE, blocks.REDSTONE_ORE, blocks.LAPIS_ORE, blocks.GOLD_ORE,
        blocks.IRON_ORE, blocks.COAL_ORE, blocks.GRAVEL, blocks.DIRT,
    ], blocks.AIR)


def has_cave_entrance(x, z):
    """Return whether the ground of a column is missing because of a cave."""
    height = np.array([terrain_height(x, z)])
    return bool(carved(np.array([x]), height, np.array([z]), height)[0])
