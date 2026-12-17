"""Deterministic procedural terrain generation (Minecraft 1.0-inspired)."""

import math

import numpy as np

from . import blocks
from .config import SEA_LEVEL, SEED, WORLD_HEIGHT
from .utils import xrange


_seed = SEED


def set_seed(seed):
    """Set the world seed. Call before generating any terrain."""
    global _seed
    _seed = int(seed)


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
    h = int(round(height - 14))
    # Keep within world bounds, leaving room for bedrock and sky.
    return max(5, min(WORLD_HEIGHT - 16, h))


# The functions below work on arrays of whole chunks.

PLAINS, BIRCH_FOREST, DESERT, SNOWY = range(4)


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


def heights(x, z):
    """Same as ``terrain_height`` for arrays."""
    height = SEA_LEVEL + 2 + noise(x * 0.03, z * 0.03) * 14
    height = height + noise(x * 0.08, z * 0.08) * 5
    height = height + noise(x * 0.015, z * 0.015) * 10
    return np.clip(np.rint(height - 14).astype(np.int64), 5, WORLD_HEIGHT - 16)


def biomes(x, z):
    """Return the biome of each column, from slow temperature and forest noise."""
    temperature = noise(x * 0.008 + 900, z * 0.008 + 900) * 0.85 + noise(x * 0.05, z * 0.05 + 40) * 0.15
    forest = noise(x * 0.012 - 500, z * 0.012 + 500) > 0.6
    return np.select([temperature > 0.66, temperature < 0.3, forest],
                     [DESERT, SNOWY, BIRCH_FOREST], PLAINS)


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
