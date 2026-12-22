"""Things that grow: crops, trees, cane, cactus and grass.

As in Minecraft, random cells near the player get a chance to change. Each one
is looked at about once every 70 seconds.
"""

import random

import numpy as np

from . import blocks, items
from .chunks import SIZE
from .config import NETHER, WORLD_HEIGHT
from .generator import tree

# Chunks around the player where things grow.
RADIUS = 4
# Cells of a chunk looked at each second.
SAMPLES = 480

# State of grown crops and stems, and of farmland next to water.
RIPE = 7
WET = 7

# Seeds -> what they grow into, and stems -> their fruit.
SEEDS = {items.WHEAT_SEEDS: blocks.WHEAT_CROP, items.PUMPKIN_SEEDS: blocks.PUMPKIN_STEM,
         items.MELON_SEEDS: blocks.MELON_STEM, items.NETHER_WART: blocks.NETHER_WART_PLANT}
FRUITS = {blocks.PUMPKIN_STEM: blocks.PUMPKIN, blocks.MELON_STEM: blocks.MELON}
# Those that need farmland and light. Nether wart only needs soul sand.
CROPS = frozenset(SEEDS.values()) - {blocks.NETHER_WART_PLANT}
WART_RIPE = 3
SAPLINGS = frozenset((blocks.OAK_SAPLING, blocks.BIRCH_SAPLING, blocks.SPRUCE_SAPLING))

SIDES = ((1, 0), (-1, 0), (0, 1), (0, -1))

MUSHROOMS = {blocks.BROWN_MUSHROOM: blocks.BROWN_MUSHROOM_BLOCK, blocks.RED_MUSHROOM: blocks.RED_MUSHROOM_BLOCK}
# Mushrooms spread in the dark, until there are this many of a kind close together.
MUSHROOM_CROWD = 5
MUSHROOM_DARK = 13
MUSHROOM_GROUND = (blocks.DIRT, blocks.GRASS, blocks.MYCELIUM)


def drops(block_id, meta):
    """Return the [(item, count)] of a crop."""
    if block_id == blocks.NETHER_WART_PLANT:
        return [(items.NETHER_WART, random.randint(2, 4) if meta >= WART_RIPE else 1)]
    if block_id != blocks.WHEAT_CROP:
        seeds = items.PUMPKIN_SEEDS if block_id == blocks.PUMPKIN_STEM else items.MELON_SEEDS
        return [(seeds, 1)]
    if meta < RIPE:
        return [(items.WHEAT_SEEDS, 1)]
    return [(items.WHEAT, 1), (items.WHEAT_SEEDS, sum(random.random() < 0.55 for _ in range(3)))]


class Farming(object):
    """Makes the plants of the world grow. ``game`` is the window."""

    def __init__(self, game):
        self.game = game
        self.random = np.random.default_rng()
        self.chunks = []
        # How many chunks each round visits.
        self.around = 1
        self.due = 0.0
        self.actions = {blocks.GRASS: self._grass, blocks.FARMLAND: self._farmland,
                        blocks.SUGAR_CANE: self._tall_plant, blocks.CACTUS: self._tall_plant}
        self.actions[blocks.LAVA] = game.fire.lava
        self.actions[blocks.NETHER_WART_PLANT] = self._wart
        self.actions.update((mushroom, self._mushroom) for mushroom in MUSHROOMS)
        self.actions.update((crop, self._crop) for crop in CROPS)
        self.actions.update((sapling, self._sapling) for sapling in SAPLINGS)
        self.grows = np.zeros(256, bool)
        self.grows[list(self.actions)] = True

    def tick(self, dt):
        # Visit every chunk once per second, a few in each tick.
        self.due += dt * self.around
        while self.due >= 1:
            self.due -= 1
            if not self.chunks:
                centers = {(int(round(x)) >> 4, int(round(z)) >> 4) for x, _, z in self.game.places()}
                self.chunks = list({(cx + dx, cz + dz) for cx, cz in centers for dx in range(-RADIUS, RADIUS + 1)
                                    for dz in range(-RADIUS, RADIUS + 1)})
                self.around = max(1, len(self.chunks))
                if not self.chunks:
                    return
            chunk = self.game.model.world.chunks.get(self.chunks.pop())
            if chunk is not None and None not in (chunk.west, chunk.east, chunk.north, chunk.south):
                self._visit(chunk)

    def _visit(self, chunk):
        cells = self.random.integers(0, SIZE, SAMPLES)
        cells = cells[self.grows[chunk.block_array.ravel()[cells]]]
        for i in cells.tolist():
            # Another plant may have replaced it meanwhile.
            action = self.actions.get(chunk.blocks[i])
            if action is not None:
                action((chunk.x * 16 + (i & 15), i >> 8, chunk.z * 16 + (i >> 4 & 15)), chunk.blocks[i], chunk.meta[i])

    # ------------------------------------------------------------------
    # What each one does
    # ------------------------------------------------------------------

    def _is_bright(self, cell):
        return self.game.mobs.light_level(cell) >= 9

    def _grass(self, cell, block_id, meta):
        """Spread to the dirt around, or die under a block."""
        x, y, z = cell
        model = self.game.model
        if blocks.is_opaque(model.world.get((x, y + 1, z))):
            model.flow(cell, blocks.DIRT, 0)
            return
        x, y, z = x + random.randint(-1, 1), y + random.randint(-3, 1), z + random.randint(-1, 1)
        above = model.world.get((x, y + 1, z))
        if (model.world.get((x, y, z)) == blocks.DIRT and not blocks.is_opaque(above) and not blocks.is_liquid(above)
                and self._is_bright((x, y + 1, z))):
            model.flow((x, y, z), blocks.GRASS, 0)

    def _farmland(self, cell, block_id, meta):
        x, y, z = cell
        world = self.game.model.world
        above = world.get((x, y + 1, z))
        if blocks.is_solid(above):
            self.ruin(cell)
        elif any(world.get((x + dx, y + dy, z + dz)) == blocks.WATER
                 for dy in (0, 1) for dx in range(-4, 5) for dz in range(-4, 5)):
            if meta != WET:
                self.game.model.set_meta(cell, WET)
        elif meta:
            self.game.model.set_meta(cell, meta - 1)
        elif above not in CROPS:
            self.ruin(cell)

    def _crop(self, cell, block_id, meta):
        x, y, z = cell
        if not self._is_bright((x, y + 1, z)) or random.random() >= self.growth_chance(cell, block_id):
            return
        if meta < RIPE:
            self.game.model.set_meta(cell, meta + 1)
        elif block_id in FRUITS:
            self._bear_fruit(cell, FRUITS[block_id])

    def _wart(self, cell, block_id, meta):
        """Nether wart grows without light, but only in the Nether."""
        if meta < WART_RIPE and self.game.model.dimension == NETHER and random.random() < 0.1:
            self.game.model.set_meta(cell, meta + 1)

    def _mushroom(self, cell, block_id, meta):
        """Sometimes spread to a dark place nearby, if there are not many already."""
        if random.random() >= 1 / 25.0:
            return
        world = self.game.model.world
        x, y, z = cell
        crowd = sum(world.get((x + dx, y + dy, z + dz)) == block_id
                    for dx in range(-4, 5) for dy in (-1, 0, 1) for dz in range(-4, 5))
        if crowd >= MUSHROOM_CROWD:
            return
        # A few steps, each to a free place where a mushroom could stay.
        for _ in range(4):
            spot = x + random.randint(-1, 1), y + random.randint(0, 1) - random.randint(0, 1), z + random.randint(-1, 1)
            if spot not in world and self.mushroom_can_stay(spot):
                x, y, z = spot
        if (x, y, z) != cell:
            self.game.model.add_block((x, y, z), block_id)

    def mushroom_can_stay(self, cell):
        x, y, z = cell
        return (blocks.is_opaque(self.game.model.world.get((x, y - 1, z)))
                and self.game.mobs.light_level(cell) < MUSHROOM_DARK)

    def grow_huge_mushroom(self, cell, mushroom):
        """Turn a mushroom into a huge one, if there is room. Return whether it grew."""
        world, model = self.game.model.world, self.game.model
        x, y, z = cell
        if world.get((x, y - 1, z)) not in MUSHROOM_GROUND:
            return False
        height = random.randint(4, 6)
        cap = MUSHROOMS[mushroom]
        if mushroom == blocks.BROWN_MUSHROOM:
            # A flat cap at the top, seven wide without its corners.
            parts = [((dx, height, dz), cap) for dx in range(-3, 4) for dz in range(-3, 4)
                     if abs(dx) + abs(dz) < 6]
        else:
            # A dome: the top, and a ring of sides below it.
            parts = [((dx, height, dz), cap) for dx in (-1, 0, 1) for dz in (-1, 0, 1)]
            parts += [((dx, dy, dz), cap) for dy in range(height - 3, height) for dx in range(-2, 3)
                      for dz in range(-2, 3) if max(abs(dx), abs(dz)) == 2 and abs(dx) + abs(dz) < 4]
        parts += [((0, dy, 0), blocks.MUSHROOM_STEM) for dy in range(height)]
        cells = [((x + dx, y + dy, z + dz), block_id) for (dx, dy, dz), block_id in parts]
        if y + height + 1 >= WORLD_HEIGHT or any(
                spot != cell and world.get(spot) not in (None, blocks.TALL_GRASS, blocks.LEAVES) for spot, _ in cells):
            return False
        for spot, block_id in cells:
            model.add_block(spot, block_id)
        return True

    def growth_chance(self, cell, block_id):
        """Return the chance to grow. Wet ground and separate rows help."""
        x, y, z = cell
        world = self.game.model.world
        points = 1.0
        for dx in (-1, 0, 1):
            for dz in (-1, 0, 1):
                ground, wet = world.state((x + dx, y - 1, z + dz))
                if ground == blocks.FARMLAND:
                    points += (3.0 if wet else 1.0) / (4 if dx or dz else 1)

        def same(dx, dz):
            return world.get((x + dx, y, z + dz)) == block_id

        if any(same(dx, dz) for dx in (-1, 1) for dz in (-1, 1)) or (
                (same(1, 0) or same(-1, 0)) and (same(0, 1) or same(0, -1))):
            points /= 2
        return 1.0 / (int(25 / points) + 1)

    def _bear_fruit(self, cell, fruit):
        x, y, z = cell
        world = self.game.model.world
        around = [(x + dx, y, z + dz) for dx, dz in SIDES]
        if any(world.get(beside) == fruit for beside in around):
            return
        x, y, z = beside = random.choice(around)
        if beside not in world and world.get((x, y - 1, z)) in (blocks.FARMLAND, blocks.DIRT, blocks.GRASS):
            self.game.model.add_block(beside, fruit, random.randrange(4) if fruit == blocks.PUMPKIN else 0)

    def _tall_plant(self, cell, block_id, meta):
        """Cane and cactus grow up to three blocks."""
        x, y, z = cell
        world = self.game.model.world
        if (x, y + 1, z) in world or y + 1 >= WORLD_HEIGHT or random.random() >= 1 / 16.0:
            return
        bottom = y
        while world.get((x, bottom - 1, z)) == block_id:
            bottom -= 1
        if y - bottom >= 2:
            return
        if block_id == blocks.CACTUS and (world.get((x, bottom - 1, z)) != blocks.SAND or any(
                blocks.is_solid(world.get((x + dx, y + 1, z + dz))) for dx, dz in SIDES)):
            return
        self.game.model.flow((x, y + 1, z), block_id, 0)

    def _sapling(self, cell, block_id, meta):
        if random.random() < 1 / 14.0 and self._is_bright(cell):
            self.grow_tree(cell, block_id)

    def grow_tree(self, cell, sapling):
        """Turn a sapling into a tree. Return whether there was room."""
        x, y, z = cell
        model = self.game.model
        if model.world.get((x, y - 1, z)) not in (blocks.GRASS, blocks.DIRT):
            return False
        kind = {blocks.OAK_SAPLING: 'oak', blocks.BIRCH_SAPLING: 'birch', blocks.SPRUCE_SAPLING: 'spruce'}[sapling]
        cells = [((x + dx, cy, z + dz), block_id) for dx, cy, dz, block_id in tree(kind, y - 1, random.randrange(12))]
        if max(position[1] for position, _ in cells) >= WORLD_HEIGHT:
            return False

        def is_room(position):
            found = model.world.get(position)
            return found is None or found == sapling or found in blocks.LEAF_BLOCKS or (
                found in blocks.REPLACEABLE and not blocks.is_liquid(found))

        trunk = {position: block_id for position, block_id in cells if block_id not in blocks.LEAF_BLOCKS}
        if not all(map(is_room, trunk)) or self.game.is_player_in(trunk):
            return False
        model.add_block((x, y - 1, z), blocks.DIRT)
        for position, block_id in trunk.items():
            model.flow(position, block_id, 0)
        for position, block_id in cells:
            if position not in trunk and is_room(position):
                model.flow(position, block_id, 0)
        return True

    # ------------------------------------------------------------------
    # The player
    # ------------------------------------------------------------------

    def till(self, cell):
        """Turn grass or dirt into farmland. Return whether it was possible."""
        x, y, z = cell
        world = self.game.model.world
        if world.get(cell) not in (blocks.GRASS, blocks.DIRT) or (x, y + 1, z) in world:
            return False
        self.game.model.add_block(cell, blocks.FARMLAND)
        return True

    def sow(self, cell, seeds):
        """Plant seeds on farmland, or nether wart on soul sand. Return whether it was possible."""
        x, y, z = cell
        world = self.game.model.world
        ground = blocks.SOUL_SAND if seeds == items.NETHER_WART else blocks.FARMLAND
        if world.get(cell) != ground or (x, y + 1, z) in world:
            return False
        self.game.model.add_block((x, y + 1, z), SEEDS[seeds])
        return True

    def fertilize(self, cell):
        """Use bone meal on a block. Return whether it did something."""
        block_id, meta = self.game.model.world.state(cell)
        if block_id in CROPS and meta < RIPE:
            self.game.model.set_meta(cell, RIPE)
            return True
        if block_id in SAPLINGS:
            return self.grow_tree(cell, block_id)
        if block_id == blocks.GRASS:
            return self._flourish(cell)
        if block_id in MUSHROOMS:
            # The bone meal is used even if it doesn't grow.
            self.grow_huge_mushroom(cell, block_id)
            return True
        return False

    def _flourish(self, cell):
        """Cover the grass around with plants."""
        x, y, z = cell
        world, grown = self.game.model.world, False
        for _ in range(24):
            cx, cz = x + random.randint(-3, 3), z + random.randint(-3, 3)
            for cy in (y + 1, y, y - 1):
                if world.get((cx, cy, cz)) == blocks.GRASS:
                    if (cx, cy + 1, cz) not in world and cy + 1 < WORLD_HEIGHT:
                        plant = random.choices((blocks.TALL_GRASS, blocks.DANDELION, blocks.POPPY), (10, 1, 1))[0]
                        self.game.model.add_block((cx, cy + 1, cz), plant)
                        grown = True
                    break
        return grown

    def trample(self, cell, height):
        """Something fell from ``height`` on a cell, which can ruin farmland."""
        if random.random() < height - 0.5 and self.game.model.world.get(cell) == blocks.FARMLAND:
            self.ruin(cell)

    def ruin(self, cell):
        """Turn farmland back into dirt. Its crop falls off."""
        x, y, z = cell
        if self.game.model.world.get((x, y + 1, z)) in CROPS:
            self.game.remove_block((x, y + 1, z), harvest=True)
        self.game.model.add_block(cell, blocks.DIRT)
