"""Deterministic procedural terrain generation (Minecraft 1.0-inspired)."""

import math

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


def hash2(x, z):
    """Deterministic 32-bit hash for a pair of integers (compat)."""
    return _hash(x, z)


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


PLAINS, BIRCH_FOREST, DESERT, SNOWY = range(4)


def biome_at(x, z):
    """Return the biome of a column, from slow temperature and forest noise."""
    temperature = noise2(x * 0.008 + 900, z * 0.008 + 900) * 0.85 + noise2(x * 0.05, z * 0.05 + 40) * 0.15
    if temperature > 0.66:
        return DESERT
    if temperature < 0.3:
        return SNOWY
    return BIRCH_FOREST if noise2(x * 0.012 - 500, z * 0.012 + 500) > 0.6 else PLAINS


def is_bedrock(x, y, z):
    """Minecraft-like bedrock: solid at 0, scattered at 1-4."""
    if y <= 0:
        return True
    if y <= 4:
        # Higher chance closer to bottom.
        threshold = (5 - y) * 0.25
        return ((_hash(x, y, z) & 0xFF) / 255.0) < threshold
    return False


def ore_for(x, y, z, stone_y):
    """Return an ore block ID or None based on 1.0-like ranges."""
    n = _hash(x, y, z, 99)
    chance = n % 1000
    # Diamond/redstone: 0-15
    if y <= 15:
        if chance < 6:
            return blocks.DIAMOND_ORE
        if chance < 18:
            return blocks.REDSTONE_ORE
    # Lapis: 0-31 (simplified)
    if y <= 31:
        if chance < 10:
            return blocks.LAPIS_ORE
        if 20 <= chance < 28:
            return blocks.GOLD_ORE
    # Iron: 0-63
    if y <= 63:
        if 40 <= chance < 58:
            return blocks.IRON_ORE
    # Coal: 0-127
    if 70 <= chance < 95:
        return blocks.COAL_ORE
    # Gravel pockets
    if 120 <= chance < 150:
        return blocks.GRAVEL
    # Dirt pockets underground
    if 150 <= chance < 170 and y < stone_y - 5:
        return blocks.DIRT
    return None
