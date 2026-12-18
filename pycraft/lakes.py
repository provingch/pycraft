"""Lakes: small ponds of water on flat land, and of lava deep underground.

Each 32 by 32 region may hold one lake, made of a few overlapping ellipses
around a point. Its level is the lowest ground around it, so its banks hold
the water. A lake depends only on the seed, so chunks agree about it.
"""

import numpy as np

from . import blocks, terrain
from .config import SEA_LEVEL

REGION = 32
# One region in this many has a lake of water, and one in this many of lava.
WATER_CHANCE = 4
LAVA_CHANCE = 6
# Blocks from the middle that a lake can reach.
REACH = 9
# Ground higher than the level by more than this is too steep for a pond.
STEEP = 3

_cache = {}


def _blobs(rx, rz, salt):
    """Return the (x, z, radius x, radius z, depth) ellipses of a region's lake, around its middle."""
    h = int(terrain.hashes(rx, rz, salt))
    count = 3 + h % 3
    result = []
    for k in range(count):
        v = int(terrain.hashes(rx, rz, salt + 1 + k))
        result.append(((v % 9) - 4, (v // 9 % 9) - 4, 2 + v // 81 % 4, 2 + v // 324 % 4, 2 + v // 1296 % 2))
    return result


def _shape(center, blobs):
    """Return {(x, z): depth} of the columns of a lake."""
    cx, cz = center
    xs, zs = np.mgrid[cx - REACH:cx + REACH + 1, cz - REACH:cz + REACH + 1]
    depth = np.zeros(xs.shape)
    for bx, bz, rx, rz, d in blobs:
        r = ((xs - cx - bx) / rx) ** 2 + ((zs - cz - bz) / rz) ** 2
        depth = np.maximum(depth, np.where(r < 1, np.ceil(d * (1 - r)), 0))
    at = np.nonzero(depth)
    return {(int(xs[i, j]), int(zs[i, j])): int(depth[i, j]) for i, j in zip(*at)}


def lake(rx, rz):
    """Return the lake of a region as (kind, level, {(x, z): depth}), or None."""
    key = terrain._seed, terrain.era, rx, rz
    if key in _cache:
        return _cache[key]
    result = None
    h = int(terrain.hashes(rx, rz, 7001))
    center = rx * REGION + REACH + h // 7 % (REGION - 2 * REACH), rz * REGION + REACH + h // 131 % (REGION - 2 * REACH)
    if h % WATER_CHANCE == 0:
        result = _water(rx, rz, center)
    elif h % (WATER_CHANCE * LAVA_CHANCE) == 1:
        result = _lava(rx, rz, center, h)
    if len(_cache) > 4096:
        _cache.clear()
    _cache[key] = result
    return result


def _ground(columns):
    xs = np.array([c[0] for c in columns])
    zs = np.array([c[1] for c in columns])
    return terrain.heights(xs, zs), xs, zs


def _water(rx, rz, center):
    shape = _shape(center, _blobs(rx, rz, 7100))
    # One that reaches chunks with the old rules of the land follows them too.
    with terrain.old_rules(terrain.touches_old(_chunks(shape))):
        return _water_in(center, shape)


def _water_in(center, shape):
    columns = list(shape)
    rim = sorted({(x + dx, z + dz) for x, z in columns for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))} - set(shape))
    height, xs, zs = _ground(columns + rim)
    level = int(height.min())
    inside = height[:len(columns)]
    if level <= SEA_LEVEL + 1 or inside.max() - level > STEEP:
        return None
    biome = terrain.biomes(np.array([center[0]]), np.array([center[1]]))[0]
    if biome == terrain.DESERT:
        return None
    for y in (level - 1, level - 4):
        if terrain.carved(xs, np.full(xs.shape, y), zs, height).any():
            # A cave below would empty it.
            return None
    return 'water', level, shape, biome in terrain.COLD


def _lava(rx, rz, center, h):
    shape = _shape(center, _blobs(rx, rz, 7200))
    with terrain.old_rules(terrain.touches_old(_chunks(shape))):
        height, _, _ = _ground(list(shape))
    level = 12 + h // 997 % 20
    if height.min() < level + 8:
        return None
    return 'lava', level, shape, False


def lakes_near(x0, z0, size, known=frozenset()):
    """Return the lakes that may reach a square of columns, except those that reach a ``known`` chunk."""
    found = []
    for rx in range((x0 - REACH) // REGION, (x0 + size + REACH) // REGION + 1):
        for rz in range((z0 - REACH) // REGION, (z0 + size + REACH) // REGION + 1):
            found_lake = lake(rx, rz)
            if found_lake is not None and not (known and _chunks(found_lake[2]) & known):
                found.append(found_lake)
    return found


def _chunks(shape):
    return {(x >> 4, z >> 4) for x, z in shape}


def fill(world, cx, cz, known=frozenset()):
    """Put the lakes in the blocks of a chunk, indexed by [y, z, x]."""
    x0, z0 = cx * 16, cz * 16
    for kind, level, shape, frozen in lakes_near(x0, z0, 16, known):
        liquid = blocks.WATER if kind == 'water' else blocks.LAVA
        for (x, z), depth in shape.items():
            lx, lz = x - x0, z - z0
            if not (0 <= lx < 16 and 0 <= lz < 16):
                continue
            column = world[:, lz, lx]
            column[level - depth:level] = liquid
            if frozen:
                column[level - 1] = blocks.ICE
            # Clear above it, but leave leaves that hang over it.
            above = column[level:level + (4 if kind == 'lava' else 12)]
            above[~np.isin(above, list(blocks.LEAF_BLOCKS))] = blocks.AIR
            below = level - depth - 1
            if kind == 'water' and column[below] in (blocks.GRASS, blocks.STONE):
                column[below] = blocks.DIRT
            elif kind == 'lava' and column[below] == blocks.AIR:
                column[below] = blocks.STONE


def footprint(x0, z0, size, known=frozenset()):
    """Return the columns of the water lakes that reach a square, where trees can't grow."""
    return {column for kind, _, shape, _ in lakes_near(x0, z0, size, known) if kind == 'water' for column in shape}
