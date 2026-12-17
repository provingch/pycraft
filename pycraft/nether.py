"""Terrain of the Nether: caverns of netherrack over a sea of lava."""

import random

import numpy as np

from . import blocks, terrain
from .chunks import SHAPE
from .config import WORLD_HEIGHT
from .fluids import FALLING

# Current rules of this terrain, saved with the world. Version 1 had no fortresses.
GENERATOR = 2

# The sea fills everything open up to this height.
LAVA_LEVEL = 31

_SIDES = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))


def generate(cx, cz):
    """Return the blocks of a chunk as an array indexed by [y, z, x]."""
    zs, xs = np.mgrid[cz * 16:cz * 16 + 16, cx * 16:cx * 16 + 16]
    ys = np.arange(WORLD_HEIGHT)[:, None, None]
    rock = _rock(xs, ys, zs)
    world = np.zeros(SHAPE, np.uint8)
    world[rock] = blocks.NETHERRACK
    world[:LAVA_LEVEL + 1][~rock[:LAVA_LEVEL + 1]] = blocks.LAVA
    _cover(world, rock, xs, zs)
    world[terrain.bedrock_mask(xs, ys, zs) | terrain.bedrock_mask(xs, WORLD_HEIGHT - 1 - ys, zs)] = blocks.BEDROCK
    # Everything below stays inside the chunk, so that it needs no neighbors.
    rng = random.Random(int(terrain.hashes(cx, cz, 301)))
    _hang_glowstone(world, rng)
    _pour_lava(world, rng)
    _scatter(world, rng)
    return world


def _rock(xs, ys, zs):
    """Return which cells are solid."""
    def noise(wide, tall, salt):
        return terrain.noise3_grid(xs / wide, ys / tall, zs / wide, salt)

    density = noise(30.0, 17.0, 302) * 0.62 + noise(13.0, 9.0, 303) * 0.28 + noise(5.0, 4.0, 304) * 0.1
    # Closed at the top, and with a bed under the sea.
    limit = 0.52 - np.clip((ys - 104) / 18.0, 0, 1) * 0.6 - np.clip((14 - ys) / 12.0, 0, 1) * 0.6
    return density > limit


def _cover(world, rock, xs, zs):
    """Turn the floor of some areas into soul sand or gravel."""
    above = np.zeros_like(rock)
    above[:-1] = rock[1:]
    floor = rock & ~above
    for _ in range(2):
        # A few blocks deep.
        floor[:-1] |= floor[1:] & rock[:-1]
    floor[:LAVA_LEVEL - 3] = False
    floor[72:] = False
    sand = terrain.noise(xs * 0.035 + 800, zs * 0.035 - 800) > 0.62
    gravel = terrain.noise(xs * 0.04 - 400, zs * 0.04 + 400) > 0.68
    world[floor & gravel] = blocks.GRAVEL
    world[floor & sand] = blocks.SOUL_SAND


def _hang_glowstone(world, rng):
    """Grow clusters of glowstone from the ceiling."""
    for _ in range(rng.randint(1, 4)):
        x, z = rng.randint(4, 11), rng.randint(4, 11)
        y = rng.randint(LAVA_LEVEL + 12, WORLD_HEIGHT - 10)
        # Up to the ceiling of whatever cavern is there.
        while y < WORLD_HEIGHT - 6 and not world[y + 1, z, x]:
            y += 1
        if world[y, z, x] or world[y + 1, z, x] != blocks.NETHERRACK:
            continue
        cluster = [(x, y, z)]
        world[y, z, x] = blocks.GLOWSTONE
        for _ in range(250):
            cx, cy, cz = rng.choice(cluster)
            dx, dy, dz = rng.choice(_SIDES)
            cell = cx + dx, cy + dy, cz + dz
            if not (0 <= cell[0] < 16 and 0 <= cell[2] < 16 and y - 9 < cell[1] <= y) or world[cell[1], cell[2], cell[0]]:
                continue
            # Only next to one other, which makes thin branches.
            beside = sum(1 for s in _SIDES if (cell[0] + s[0], cell[1] + s[1], cell[2] + s[2]) in cluster)
            if beside == 1:
                world[cell[1], cell[2], cell[0]] = blocks.GLOWSTONE
                cluster.append(cell)


def _pour_lava(world, rng):
    """Let some lava fall from the ceiling to the sea. ``meta`` is in ``falls``."""
    if rng.random() > 0.3:
        return
    x, z = rng.randrange(16), rng.randrange(16)
    column = world[:, z, x]
    top = LAVA_LEVEL + 1
    while top < WORLD_HEIGHT and not column[top]:
        top += 1
    if column[LAVA_LEVEL] == blocks.LAVA and top - LAVA_LEVEL > 8 and column[top] == blocks.NETHERRACK:
        column[LAVA_LEVEL + 1:top + 1] = blocks.LAVA


def falls(world):
    """Return the state of every cell: the lava above the sea that comes from above."""
    meta = np.zeros(SHAPE, np.uint8)
    lava = world == blocks.LAVA
    meta[LAVA_LEVEL + 1:-1][lava[LAVA_LEVEL + 1:-1] & lava[LAVA_LEVEL + 2:]] = FALLING
    return meta


def _scatter(world, rng):
    """Put fires and mushrooms on the ground."""
    for block_id, groups, tries in ((blocks.FIRE, rng.randint(0, 3), 14), (blocks.BROWN_MUSHROOM, rng.random() < 0.25, 5),
                                    (blocks.RED_MUSHROOM, rng.random() < 0.25, 5)):
        for _ in range(int(groups)):
            x, y, z = rng.randrange(16), rng.randint(LAVA_LEVEL + 1, WORLD_HEIGHT - 12), rng.randrange(16)
            for _ in range(tries):
                cx, cz = x + rng.randint(-4, 4), z + rng.randint(-4, 4)
                if not (0 <= cx < 16 and 0 <= cz < 16) or world[y, cz, cx]:
                    continue
                cy = y
                while cy > LAVA_LEVEL + 1 and not world[cy - 1, cz, cx]:
                    cy -= 1
                if world[cy - 1, cz, cx] == blocks.NETHERRACK:
                    world[cy, cz, cx] = block_id
