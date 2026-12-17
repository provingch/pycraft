"""Which blocks an explosion breaks and how hard it hits."""

import math

import numpy as np

from . import blocks, physics

# Distance between the samples of each ray, in blocks.
_STEP = 0.3


def _resistance(block_id):
    """Return how much a block holds back an explosion."""
    if block_id in (blocks.OBSIDIAN, blocks.ENCHANTING_TABLE) or blocks.is_liquid(block_id):
        return 1000.0
    if block_id in (blocks.FIRE, blocks.NETHER_PORTAL):
        return 0.0
    if not blocks.is_breakable(block_id):
        return 1000.0
    if blocks.preferred_tool(block_id) == 'pickaxe' and block_id not in (blocks.ICE, blocks.NETHERRACK):
        return 6.0
    return 3.0 if blocks.preferred_tool(block_id) == 'axe' else blocks.hardness(block_id)


def _rays():
    """Return directions from the center to the surface of a cube of 16 steps."""
    side = np.linspace(-1, 1, 16)
    rays = np.stack(np.meshgrid(side, side, side), -1).reshape(-1, 3)
    rays = rays[np.abs(rays).max(1) == 1]
    return rays / np.linalg.norm(rays, axis=1)[:, None]


_RAYS = _rays()


def broken_cells(world, center, power, rng):
    """Return the cells of the blocks that an explosion destroys."""
    # Nothing is reached beyond the strongest ray in the air.
    radius = int(math.ceil(power * 1.3 / 0.75)) + 1
    middle = [int(round(c)) for c in center]
    size = 2 * radius + 1
    solid = np.zeros((size, size, size), bool)
    loss = np.zeros((size, size, size))
    for cell in np.ndindex(size, size, size):
        block_id = world.get(tuple(m - radius + c for m, c in zip(middle, cell)))
        if block_id is not None:
            solid[cell] = True
            loss[cell] = (_resistance(block_id) + 0.3) * _STEP
    strength = power * (0.7 + 0.6 * np.array([rng.random() for _ in _RAYS]))
    broken = np.zeros_like(solid)
    start = np.array(center) - middle + radius
    for i in range(int(radius / _STEP)):
        cells = np.rint(start + _RAYS * _STEP * i).astype(int)
        inside = ((cells >= 0) & (cells < size)).all(1)
        cells = tuple(np.clip(cells, 0, size - 1).T)
        strength = np.where(inside, strength - loss[cells], 0.0)
        reached = strength > 0
        broken[tuple(c[reached] for c in cells)] = True
        # Air weakens it too.
        strength = strength - _STEP * 0.75
    return [tuple(int(m - radius + c) for m, c in zip(middle, cell)) for cell in np.argwhere(broken & solid)]


def impact(world, center, power, low, high):
    """Return how hard a body is hit, from 0 to 1. Walls protect it."""
    middle = [(a + b) / 2.0 for a, b in zip(low, high)]
    distance = math.dist(center, middle) / (power * 2.0)
    if distance >= 1:
        return 0.0
    points = [(middle[0], low[1] + (high[1] - low[1]) * part, middle[2]) for part in (0.1, 0.5, 0.9)]
    seen = sum(physics.is_clear(world, center, point) for point in points) / float(len(points))
    return (1 - distance) * seen


def damage(hit, power):
    """Return the health lost for an ``impact``."""
    return int((hit * hit + hit) / 2 * 8 * power * 2 + 1) if hit > 0 else 0
