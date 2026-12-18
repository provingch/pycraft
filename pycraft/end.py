"""The End: an island of end stone floating in the void, with pillars of
obsidian around its middle, where the dragon lives.

The island and its pillars depend only on the seed. The portal that leads out
only appears once the dragon is dead.
"""

import math
import random

import numpy as np

from . import blocks, terrain
from .chunks import SHAPE
from .config import WORLD_HEIGHT

# Current rules of this terrain, saved with the world.
GENERATOR = 1

# The island: how far its edge is from the middle, give or take, and the height of its top.
RADIUS, RADIUS_CHANGE = 90.0, 14.0
TOP = 62
# Most of its depth, in the middle.
DEPTH = 40
# Pillars of obsidian: how many, how far from the middle and how tall.
PILLARS, PILLAR_RING = 10, 43
PILLAR_LOWEST, PILLAR_STEP = 76, 3
# Where the player arrives: a small platform of obsidian, carved into the island if there.
ARRIVAL = (80, 48, 0)


def _edge(xs, zs):
    """Return how far the edge of the island is, in the direction of each column."""
    angle = np.arctan2(zs, xs)
    return RADIUS + RADIUS_CHANGE * (terrain.noise(np.cos(angle) * 1.7 + 610, np.sin(angle) * 1.7 - 610) * 2 - 1)


def island(xs, zs):
    """Return the top and bottom of the island over some columns; where top < bottom there is none."""
    xs, zs = np.asarray(xs, float), np.asarray(zs, float)
    inside = 1 - np.hypot(xs, zs) / _edge(xs, zs)
    bumps = terrain.noise(xs * 0.06 + 620, zs * 0.06 - 620)
    top = np.round(TOP + 3 * np.clip(inside, 0, 1) + 2 * bumps - 2 * np.clip(0.12 - inside, 0, 1) / 0.12)
    depth = np.clip(inside, 0, 1) ** 0.7 * DEPTH * (0.7 + 0.6 * terrain.noise(xs * 0.08 - 630, zs * 0.08 + 630))
    bottom = np.where(inside > 0, top - np.maximum(1, np.round(depth)), WORLD_HEIGHT)
    return top.astype(int), bottom.astype(int)


def top_at(x, z):
    """Return the height of the highest block of end stone in a column, or None."""
    top, bottom = island([x], [z])
    return int(top[0]) if top[0] >= bottom[0] else None


def pillars():
    """Return (x, z, radius, top) of each pillar of obsidian."""
    rng = random.Random(int(terrain.hashes(0, 0, 701)))
    start = rng.uniform(0, 2 * math.pi)
    heights = [PILLAR_LOWEST + PILLAR_STEP * i for i in range(PILLARS)]
    rng.shuffle(heights)
    return [(int(round(math.cos(start + 2 * math.pi * i / PILLARS) * PILLAR_RING)),
             int(round(math.sin(start + 2 * math.pi * i / PILLARS) * PILLAR_RING)),
             rng.randint(2, 4), heights[i]) for i in range(PILLARS)]


def crystal_places():
    """Return where the crystals stand, on top of the pillars."""
    return [(float(x), top + 1.5, float(z)) for x, z, _, top in pillars()]


def generate(cx, cz):
    """Return the blocks of a chunk as an array indexed by [y, z, x]."""
    zs, xs = np.mgrid[cz * 16:cz * 16 + 16, cx * 16:cx * 16 + 16]
    top, bottom = island(xs, zs)
    ys = np.arange(WORLD_HEIGHT)[:, None, None]
    world = np.zeros(SHAPE, np.uint8)
    world[(ys >= bottom) & (ys <= top)] = blocks.END_STONE
    for x, z, radius, height in pillars():
        if not (cx * 16 - 5 <= x < cx * 16 + 21 and cz * 16 - 5 <= z < cz * 16 + 21):
            continue
        disc = (xs - x) ** 2 + (zs - z) ** 2 <= (radius + 0.5) ** 2
        base = int(top[disc].min()) - 8 if disc.any() else 0
        world[(ys >= base) & (ys <= height) & disc] = blocks.OBSIDIAN
        if cx * 16 <= x < cx * 16 + 16 and cz * 16 <= z < cz * 16 + 16:
            world[height + 1, z - cz * 16, x - cx * 16] = blocks.BEDROCK
    return world


def arrival_cells():
    """Return the platform of obsidian where the player arrives, and the cells above it to empty."""
    x, y, z = ARRIVAL
    floor = [(x + dx, y - 1, z + dz) for dx in range(-2, 3) for dz in range(-2, 3)]
    air = [(x + dx, y + dy, z + dz) for dx in range(-2, 3) for dz in range(-2, 3) for dy in range(3)]
    return floor, air


def exit_portal():
    """Return (cell, block, state) of the portal that appears when the dragon dies, with its egg."""
    top = top_at(0, 0) or TOP
    cells = []
    for dx in range(-3, 4):
        for dz in range(-3, 4):
            far = math.hypot(dx, dz)
            if far > 3.5:
                continue
            cells.append(((dx, top, dz), blocks.BEDROCK, 0))
            if far > 2.5:
                cells.append(((dx, top + 1, dz), blocks.BEDROCK, 0))
            elif (dx, dz) != (0, 0):
                cells.append(((dx, top + 1, dz), blocks.END_PORTAL, 0))
            for dy in range(2, 5):
                if (dx, dz) != (0, 0):
                    cells.append(((dx, top + dy, dz), blocks.AIR, 0))
    for dy in range(1, 5):
        cells.append(((0, top + dy, 0), blocks.BEDROCK, 0))
    # Torches on the column, and the egg on top.
    for turn, (dx, dz) in enumerate(((0, -1), (1, 0), (0, 1), (-1, 0))):
        cells.append(((dx, top + 3, dz), blocks.TORCH, turn + 1))
    cells.append(((0, top + 5, 0), blocks.DRAGON_EGG, 0))
    return cells
