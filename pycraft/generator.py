"""Chunk generation. A chunk depends only on the seed, never on its neighbors."""

import numpy as np

from . import blocks, lakes, terrain
from .chunks import SHAPE
from .config import SEA_LEVEL, WORLD_HEIGHT
from .shapes import DIRECTIONS
from .terrain import (
    BIRCH_FOREST, COLD, DESERT, FOREST, HILLS, LAVA_LEVEL, MUSHROOM, SWAMP, bedrock_mask,
    carved, hashes, land, noise, noise3_grid, old_rules, ores, touches_old,
)

# Current terrain rules. Version 1 had no biomes or plants.
# Version 2 had no caves, version 3 no dungeons, version 4 no mineshafts or villages, version 5 no lakes
# and version 6 had only four biomes. Version 9 brought villages of a new design.
GENERATOR = 9
LAKES_SINCE = 6

# Trees this far outside a chunk are considered: 2 blocks of leaves, plus 2 for
# the leaves that can stop those trees from growing. Swamp trees reach 4.
MARGIN = 4
# One column in this many has a tree, by biome.
DENSITY = np.array([97, 97, 97, 97, 24, 21, 110, 60, 97, 45, 97])
# The state of a vine that hangs from the one above.
HANGS = 4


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


def _swamp_tree(height, roll):
    """Return the cells of a swamp oak: wide, low leaves with vines hanging from them."""
    trunk_height = 4 + roll % 3
    cells = [(0, y, 0, blocks.OAK_LOG) for y in range(height + 1, height + 1 + trunk_height)]
    top = height + trunk_height
    leaves = set()
    for dy, radius in ((-2, 3), (-1, 3), (0, 2), (1, 1)):
        for dx in range(-radius, radius + 1):
            for dz in range(-radius, radius + 1):
                if abs(dx) + abs(dz) <= radius + (1 if radius > 1 else 0):
                    leaves.add((dx, top + dy, dz))
    cells += [cell + (blocks.LEAVES,) for cell in sorted(leaves)]
    value = roll
    for dx, y, dz in sorted(leaves):
        for turn, (ox, oz) in enumerate(DIRECTIONS):
            outside = dx + ox, y, dz + oz
            if outside in leaves or (outside[0], y - 1, outside[2]) in leaves:
                continue
            value = value * 1103515245 + 12345 & 0x7FFFFFFF
            if value >> 16 & 3:
                continue
            # The leaves are behind the vine, as the wall behind a ladder.
            for step in range(1 + (value >> 18) % 4):
                cells.append((outside[0], y - step, outside[2], blocks.VINE, turn | (HANGS if step else 0)))
    return cells


# Blocks of trees that give way to what is already there.
_SOFT = blocks.LEAF_BLOCKS | {blocks.VINE, blocks.BROWN_MUSHROOM_BLOCK, blocks.RED_MUSHROOM_BLOCK}


def _huge_mushroom(height, roll):
    """Return the cells of a huge mushroom, as the ones that grow from small ones."""
    top = 4 + roll % 3
    if roll // 3 % 2:
        cap = blocks.BROWN_MUSHROOM_BLOCK
        # A flat cap at the top, seven wide without its corners.
        cells = [(dx, height + 1 + top, dz, cap) for dx in range(-3, 4) for dz in range(-3, 4) if abs(dx) + abs(dz) < 6]
    else:
        cap = blocks.RED_MUSHROOM_BLOCK
        # A dome: the top, and a ring of sides below it.
        cells = [(dx, height + 1 + top, dz, cap) for dx in (-1, 0, 1) for dz in (-1, 0, 1)]
        cells += [(dx, height + 1 + dy, dz, cap) for dy in range(top - 3, top) for dx in range(-2, 3)
                  for dz in range(-2, 3) if max(abs(dx), abs(dz)) == 2 and abs(dx) + abs(dz) < 4]
    return cells + [(0, height + 1 + dy, 0, blocks.MUSHROOM_STEM) for dy in range(top)]


def tree(kind, height, roll):
    """Return the cells of an 'oak', 'birch', 'spruce', 'swamp' tree or a 'mushroom' over a ground height."""
    if kind == 'mushroom':
        return _huge_mushroom(height, roll)
    if kind == 'swamp':
        return _swamp_tree(height, roll)
    if kind == 'spruce':
        return _spruce(height, 6 + roll % 3)
    if kind == 'birch':
        return _tree(height, 5 + roll % 2, blocks.BIRCH_LOG, blocks.BIRCH_LEAVES)
    return _tree(height, 4 + roll % 2, blocks.OAK_LOG, blocks.LEAVES)


def generate(cx, cz, generator, known=frozenset(), meta=None, biomes_out=None):
    """Return the blocks of a chunk as an array indexed by [y, z, x].

    ``known`` are the chunks that the player saw before lakes, which don't get any.
    The state of the blocks that need one goes to ``meta``, and the biomes of its
    columns, by [z, x], to ``biomes_out``, if given.
    """
    with old_rules(touches_old([(cx, cz)])):
        return _generate(cx, cz, generator, known, meta, biomes_out)


def _generate(cx, cz, generator, known, meta, biomes_out):
    x0, z0 = cx * 16 - MARGIN, cz * 16 - MARGIN
    # Columns including the margin, indexed by [z, x].
    zs, xs = np.mgrid[z0:z0 + 16 + 2 * MARGIN, x0:x0 + 16 + 2 * MARGIN]
    all_heights, biome = land(xs, zs, True)
    if biomes_out is not None:
        biomes_out[:] = biome[MARGIN:-MARGIN, MARGIN:-MARGIN]
    inner = (slice(MARGIN, -MARGIN),) * 2
    world = _terrain(xs[inner], zs[inner], all_heights[inner])
    if generator >= 2:
        lakes_on = generator >= LAKES_SINCE and (cx, cz) not in known
        ponds = lakes.footprint(x0, z0, 16 + 2 * MARGIN, known) if lakes_on else set()
        _decorate(world, xs, zs, all_heights, biome, caves=generator >= 3, ponds=ponds, meta=meta)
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


def _grow(world, trees, meta=None):
    """Place trees: terrain wins over leaves and vines, trunks win over everything."""
    for x, z, cells in trees:
        for dx, y, dz, block_id, *state in cells:
            lx, lz = x + dx, z + dz
            if not (0 <= lx < 16 and 0 <= lz < 16 and 0 <= y < WORLD_HEIGHT):
                continue
            if block_id in _SOFT and world[y, lz, lx]:
                continue
            world[y, lz, lx] = block_id
            if state and meta is not None:
                meta[y, lz, lx] = state[0]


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


def _decorate(world, xs, zs, all_heights, biome, caves, ponds=frozenset(), meta=None):
    """Add biome surface, trees and plants."""
    n = hashes(xs, zs)
    density = DENSITY[biome]
    grown = {}
    covered = {}
    spots = (all_heights > SEA_LEVEL) & (biome != DESERT) & (n % density == 0)
    if caves:
        # No trees where the ground is missing.
        at = np.nonzero(spots)
        if at[0].size:
            spots[at] = ~carved(xs[at], all_heights[at], zs[at], all_heights[at])
    for x, z, h, value in _tree_spots(spots, all_heights, n):
        if (x + xs[0, 0] + MARGIN, z + zs[0, 0] + MARGIN) in ponds:
            continue
        kind = biome[z + MARGIN, x + MARGIN]
        roll = value // int(DENSITY[kind])
        cells = tree(_tree_kind(kind, roll), h, roll)
        # Leaves right above the ground of a column leave no room for plants.
        if (x, h + 1, z) not in covered:
            grown[(x, z)] = cells
        for dx, y, dz, *_ in cells:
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
    # Steep hillsides show their stone.
    steep = np.max([np.abs(all_heights[m:-m, m:-m] - all_heights[m + dz:16 + m + dz, m + dx:16 + m + dx])
                    for dx, dz in DIRECTIONS], axis=0) >= 3
    steep = (steep & (biome[inner] == HILLS)).tolist()
    # Sand beaches, within two blocks of the water, with the new rules.
    coast = np.zeros((16, 16), bool)
    if terrain._modern:
        for dx in range(-2, 3):
            for dz in range(-2, 3):
                coast |= water[m + dz:16 + m + dz, m + dx:16 + m + dx]
        coast &= ~np.isin(biome[inner], (SWAMP, MUSHROOM) + COLD)
    coast = coast.tolist()
    height, n, biome, density = (all_heights[inner].tolist(), n[inner].tolist(), biome[inner].tolist(),
                                 density[inner].tolist())

    plants = []
    for x in range(16):
        for z in range(16):
            h, value, kind = height[z][x], n[z][x], biome[z][x]
            if h < SEA_LEVEL:
                if clay[z][x] and h > 5:
                    world[h, z, x] = blocks.CLAY
                if kind == SWAMP and h >= SEA_LEVEL - 2 and value % 7 == 0:
                    world[SEA_LEVEL + 1, z, x] = blocks.LILY_PAD
                continue
            if steep[z][x]:
                world[h - 3:h + 1, z, x] = blocks.STONE
            elif coast[z][x] and h <= SEA_LEVEL + 1:
                world[h - 2:h + 1, z, x] = blocks.SAND
                if h == SEA_LEVEL and shore[z][x] and value % 6 == 0:
                    world[h + 1:h + 2 + value // 6 % 3, z, x] = blocks.SUGAR_CANE
                continue
            elif kind == MUSHROOM and world[h, z, x] == blocks.GRASS:
                world[h, z, x] = blocks.MYCELIUM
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
            if value % density[z][x] == 0:
                continue
            plant = _plant(value, kind, patch[z][x], pumpkins[z][x])
            if plant:
                # The column that comes first keeps the cell.
                if covered.get((x, h + 1, z), (x, z)) >= (x, z):
                    world[h + 1, z, x] = plant
    _grow(world, [(x, z, cells) for (x, z), cells in grown.items()], meta)


def _tree_kind(biome, roll):
    if biome in COLD:
        return 'spruce'
    if biome == BIRCH_FOREST:
        return 'birch' if roll % 4 else 'oak'
    if biome == FOREST:
        return 'birch' if roll % 5 == 0 else 'oak'
    if biome == HILLS:
        return 'spruce' if roll % 3 == 0 else 'oak'
    if biome == MUSHROOM:
        return 'mushroom'
    return 'swamp' if biome == SWAMP else 'oak'


def _plant(value, biome, patch, pumpkins):
    roll = value % 1000
    if biome in COLD:
        return blocks.FERN if roll < 25 else blocks.SNOW_LAYER
    if biome == MUSHROOM:
        return blocks.BROWN_MUSHROOM if roll < 20 else blocks.RED_MUSHROOM if roll < 32 else None
    if biome == SWAMP:
        return (blocks.TALL_GRASS if roll < 160 else blocks.BROWN_MUSHROOM if roll < 175 else
                blocks.RED_MUSHROOM if roll < 182 else None)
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
