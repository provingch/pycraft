"""Chunk generation. A chunk depends only on the seed, never on its neighbors."""

import numpy as np

from . import blocks, lakes
from .chunks import SHAPE
from .config import SEA_LEVEL, WORLD_HEIGHT
from .terrain import (
    BIRCH_FOREST, DESERT, LAVA_LEVEL, SNOWY, bedrock_mask, biomes, carved, hashes, heights, noise,
    noise3_grid, ores,
)

# Current terrain rules. Version 1 had no biomes or plants.
# Version 2 had no caves, version 3 no dungeons, version 4 no mineshafts or villages and version 5 no lakes.
GENERATOR = 6
LAKES_SINCE = 6

# Trees this far outside a chunk are considered: 2 blocks of leaves, plus 2 for
# the leaves that can stop those trees from growing.
MARGIN = 4


def _tree(height, trunk_height, log, leaves):
    """Return the (dx, y, dz, block) cells of a round tree."""
    cells = [(0, y, 0, log)
             for y in range(height + 1, min(height + 1 + trunk_height, WORLD_HEIGHT - 2))]
    top = height + 1 + trunk_height
    for dx in range(-2, 3):
        for dz in range(-2, 3):
            for dy in range(-2, 1):
                if dy == 0 and abs(dx) + abs(dz) > 3:
                    continue
                cells.append((dx, top + dy, dz, leaves))
    cells.append((0, top + 1, 0, leaves))
    return cells


def _spruce(height, trunk_height):
    """Return the cells of a conical tree: rings that widen downwards."""
    cells = [(0, y, 0, blocks.SPRUCE_LOG) for y in range(height + 1, height + 1 + trunk_height)]
    top = height + 1 + trunk_height
    for level in range(trunk_height - 1):
        radius = 0 if level == 0 else 1 + (level // 2) % 2 if level < 5 else 2 - level % 2
        for dx in range(-radius, radius + 1):
            for dz in range(-radius, radius + 1):
                if radius and abs(dx) == radius and abs(dz) == radius:
                    continue
                cells.append((dx, top - level, dz, blocks.SPRUCE_LEAVES))
    return cells


def tree(kind, height, roll):
    """Return the cells of an 'oak', 'birch' or 'spruce' over a ground height."""
    if kind == 'spruce':
        return _spruce(height, 6 + roll % 3)
    if kind == 'birch':
        return _tree(height, 5 + roll % 2, blocks.BIRCH_LOG, blocks.BIRCH_LEAVES)
    return _tree(height, 4 + roll % 2, blocks.OAK_LOG, blocks.LEAVES)


def generate(cx, cz, generator, known=frozenset()):
    """Return the blocks of a chunk as an array indexed by [y, z, x].

    ``known`` are the chunks that the player saw before lakes, which don't get any.
    """
    x0, z0 = cx * 16 - MARGIN, cz * 16 - MARGIN
    # Columns including the margin, indexed by [z, x].
    zs, xs = np.mgrid[z0:z0 + 16 + 2 * MARGIN, x0:x0 + 16 + 2 * MARGIN]
    all_heights = heights(xs, zs)
    inner = (slice(MARGIN, -MARGIN),) * 2
    world = _terrain(xs[inner], zs[inner], all_heights[inner])
    if generator >= 2:
        lakes_on = generator >= LAKES_SINCE and (cx, cz) not in known
        ponds = lakes.footprint(x0, z0, 16 + 2 * MARGIN, known) if lakes_on else set()
        _decorate(world, xs, zs, all_heights, caves=generator >= 3, ponds=ponds)
        if generator >= 3:
            _carve(world, xs[inner], zs[inner], all_heights[inner])
        if lakes_on:
            lakes.fill(world, cx, cz, known)
    else:
        n = hashes(xs, zs)
        _grow(world, [
            (x, z, _tree(h, 4 + roll % 2, blocks.OAK_LOG, blocks.LEAVES))
            for x, z, h, roll in _tree_spots((all_heights > SEA_LEVEL) & (n % 97 == 0), all_heights, n)])
    return world


def _terrain(xs, zs, height):
    world = np.zeros(SHAPE, np.uint8)
    top = int(max(height.max(), SEA_LEVEL)) + 1
    ys = np.arange(top)[:, None, None]
    part = world[:top]
    part[ys < height - 3] = blocks.STONE
    y, z, x = np.nonzero(ys < height - 3)
    ore = ores(xs[z, x], y, zs[z, x], height[z, x] - 3)
    found = ore != blocks.AIR
    part[y[found], z[found], x[found]] = ore[found]
    soil = np.where(height < SEA_LEVEL - 1, blocks.SAND, blocks.DIRT)
    surface = np.select(
        [height < SEA_LEVEL - 4, height < SEA_LEVEL - 1, height == SEA_LEVEL - 1],
        [blocks.SAND, blocks.DIRT, blocks.SAND], blocks.GRASS)
    part[:] = np.where((ys >= height - 3) & (ys < height), soil, part)
    part[:] = np.where(ys == height, surface, part)
    part[:] = np.where((ys > height) & (ys <= SEA_LEVEL), blocks.WATER, part)
    part[:5][bedrock_mask(xs, ys[:5], zs)] = blocks.BEDROCK
    return world


def _tree_spots(mask, height, n):
    """Yield local x, z, ground height and hash of the marked columns."""
    # Transposed, so columns go by x and then z.
    for x, z in zip(*np.nonzero(mask.T)):
        yield int(x) - MARGIN, int(z) - MARGIN, int(height[z, x]), int(n[z, x])


def _grow(world, trees):
    """Place trees: terrain wins over leaves, trunks win over everything."""
    for x, z, cells in trees:
        for dx, y, dz, block_id in cells:
            lx, lz = x + dx, z + dz
            if not (0 <= lx < 16 and 0 <= lz < 16 and 0 <= y < WORLD_HEIGHT):
                continue
            if block_id in blocks.LEAF_BLOCKS and world[y, lz, lx]:
                continue
            world[y, lz, lx] = block_id


def _carve(world, xs, zs, height):
    """Dig caves and ravines, with lava at the bottom."""
    ys = np.arange(int(height.max()) + 1)[:, None, None]
    open_cells = carved(xs, ys, zs, height, noise3_grid)
    part = world[:len(ys)]
    part[open_cells] = np.where(ys <= LAVA_LEVEL, blocks.LAVA, blocks.AIR)[np.nonzero(open_cells)[0], 0, 0]
    # Plants don't float over cave entrances.
    for z, x in zip(*np.nonzero(open_cells[height, np.arange(16)[:, None], np.arange(16)])):
        y = height[z, x] + 1
        while world[y, z, x] and world[y, z, x] not in blocks.LEAF_BLOCKS:
            world[y, z, x] = blocks.AIR
            y += 1


def _decorate(world, xs, zs, all_heights, caves, ponds=frozenset()):
    """Add biome surface, trees and plants."""
    n = hashes(xs, zs)
    biome = biomes(xs, zs)
    grown = {}
    covered = {}
    spots = (all_heights > SEA_LEVEL) & (biome != DESERT) & (n % 97 == 0)
    if caves:
        # No trees where the ground is missing.
        at = np.nonzero(spots)
        if at[0].size:
            spots[at] = ~carved(xs[at], all_heights[at], zs[at], all_heights[at])
    for x, z, h, value in _tree_spots(spots, all_heights, n):
        if (x + xs[0, 0] + MARGIN, z + zs[0, 0] + MARGIN) in ponds:
            continue
        roll = value // 97
        kind = biome[z + MARGIN, x + MARGIN]
        cells = tree('spruce' if kind == SNOWY else 'birch' if kind == BIRCH_FOREST and roll % 4 else 'oak', h, roll)
        # Leaves right above the ground of a column leave no room for plants.
        if (x, h + 1, z) not in covered:
            grown[(x, z)] = cells
        for dx, y, dz, _ in cells:
            covered.setdefault((x + dx, y, z + dz), (x, z))

    inner = (slice(MARGIN, -MARGIN),) * 2
    xs, zs = xs[inner], zs[inner]
    clay = (noise(xs * 0.15 + 300, zs * 0.15 - 300) > 0.72).tolist()
    patch = (noise(xs * 0.4 + 70, zs * 0.4 + 70) > 0.93).tolist()
    pumpkins = (noise(xs * 0.02, zs * 0.02) > 0.5).tolist()
    water = all_heights < SEA_LEVEL
    m = MARGIN
    shore = (water[m:-m, m + 1:-m + 1] | water[m:-m, m - 1:-m - 1] |
             water[m + 1:-m + 1, m:-m] | water[m - 1:-m - 1, m:-m]).tolist()
    height, n, biome = all_heights[inner].tolist(), n[inner].tolist(), biome[inner].tolist()

    plants = []
    for x in range(16):
        for z in range(16):
            h, value, kind = height[z][x], n[z][x], biome[z][x]
            if h < SEA_LEVEL:
                if clay[z][x] and h > 5:
                    world[h, z, x] = blocks.CLAY
                continue
            if kind == DESERT:
                world[h - 2:h + 1, z, x] = blocks.SAND
                world[h - 5:h - 2, z, x] = blocks.SANDSTONE
                if h > SEA_LEVEL:
                    if value % 180 == 0:
                        world[h + 1:h + 2 + value // 180 % 3, z, x] = blocks.CACTUS
                    elif value % 90 == 1:
                        world[h + 1, z, x] = blocks.DEAD_BUSH
                    continue
            if h == SEA_LEVEL:
                if shore[z][x] and value % 6 == 0:
                    world[h + 1:h + 2 + value // 6 % 3, z, x] = blocks.SUGAR_CANE
                continue
            if value % 97 == 0:
                continue
            plant = _plant(value, kind, patch[z][x], pumpkins[z][x])
            if plant:
                # The column that comes first keeps the cell.
                if covered.get((x, h + 1, z), (x, z)) >= (x, z):
                    world[h + 1, z, x] = plant
    _grow(world, [(x, z, cells) for (x, z), cells in grown.items()])


def _plant(value, biome, patch, pumpkins):
    roll = value % 1000
    if biome == SNOWY:
        return blocks.FERN if roll < 25 else blocks.SNOW_LAYER
    if roll < 90:
        return blocks.TALL_GRASS
    if roll < 98:
        return blocks.DANDELION
    if roll < 105:
        return blocks.POPPY
    if roll < 107:
        return blocks.BROWN_MUSHROOM
    if roll < 109:
        return blocks.RED_MUSHROOM
    if patch and value % 5 == 0:
        return blocks.PUMPKIN if pumpkins else blocks.MELON
    return None
