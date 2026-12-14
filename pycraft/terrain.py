"""Deterministic procedural terrain generation."""

import math

from .utils import xrange


def hash2(x, z):
    """Deterministic 32-bit hash for a pair of integers."""
    n = (x * 374761393 + z * 668265263) & 0xFFFFFFFF
    n = (n ^ (n >> 13)) * 1274126177 & 0xFFFFFFFF
    n = n ^ (n >> 16)
    return n & 0xFFFFFFFF


def noise2(x, z):
    """Smooth deterministic value noise in [0, 1]."""
    x0 = int(math.floor(x))
    z0 = int(math.floor(z))
    x1 = x0 + 1
    z1 = z0 + 1
    sx = x - x0
    sz = z - z0

    def value(ix, iz):
        return (hash2(ix, iz) & 0xFFFF) / 0xFFFF

    n00 = value(x0, z0)
    n10 = value(x1, z0)
    n01 = value(x0, z1)
    n11 = value(x1, z1)
    ix0 = n00 + (n10 - n00) * sx
    ix1 = n01 + (n11 - n01) * sx
    return ix0 + (ix1 - ix0) * sz


def terrain_height(x, z):
    """Return the ground height for column ``(x, z)``."""
    height = 0
    height += noise2(x * 0.03, z * 0.03) * 10
    height += noise2(x * 0.08, z * 0.08) * 4
    height += noise2(x * 0.015, z * 0.015) * 6
    return int(round(height - 8))
