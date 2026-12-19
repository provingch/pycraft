"""Fire: how it burns, spreads and is lit, and what it does to those in it.

Only the cells with fire are looked at, every couple of seconds, so a world
without any costs nothing.
"""

import math
import random
import time

from . import blocks, shapes
from .utils import normalize

# Seconds between two looks at a fire, at least and at most.
DELAY = 1.5, 2.0
# Seconds per tick that can be spent. The rest waits for the next one.
BUDGET = 0.004
# Age at which a fire is about to go out.
OLDEST = 15
# Bits of the state that tell the walls it climbs, when it has no ground.
WALL = 16

# Seconds that fire and lava leave someone burning, and what they hurt twice a second.
BURNING = {blocks.FIRE: 8.0, blocks.LAVA: 15.0}
HEAT = {blocks.FIRE: 1, blocks.LAVA: 4}

# Block -> (how well it attracts fire, how easily it is burned away).
FLAMMABLE = {
    blocks.OAK_PLANKS: (5, 20), blocks.BIRCH_PLANKS: (5, 20), blocks.SPRUCE_PLANKS: (5, 20),
    blocks.OAK_LOG: (5, 5), blocks.BIRCH_LOG: (5, 5), blocks.SPRUCE_LOG: (5, 5),
    blocks.OAK_SLAB: (5, 20), blocks.OAK_STAIRS: (5, 20), blocks.OAK_FENCE: (5, 20), blocks.OAK_FENCE_GATE: (5, 20),
    blocks.BOOKSHELF: (30, 20), blocks.TNT: (15, 100),
    blocks.TALL_GRASS: (60, 100), blocks.FERN: (60, 100), blocks.DEAD_BUSH: (60, 100),
}
FLAMMABLE.update((leaves, (30, 60)) for leaves in blocks.LEAF_BLOCKS)
FLAMMABLE.update((wool, (30, 60)) for wool in (blocks.WHITE_WOOL,) + tuple(range(blocks.ORANGE_WOOL, blocks.BLACK_WOOL + 1)))

SIDES = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))


def add(cell, by):
    return cell[0] + by[0], cell[1] + by[1], cell[2] + by[2]


class Fire(object):
    """The fires of the world. ``game`` is the window."""

    def __init__(self, game):
        self.game = game
        self.clock = 0.0
        # Cell -> when to look at it.
        self.waiting = {}

    def load(self, deltas):
        """Find the fires of a saved world."""
        self.wake([cell for cell, value in deltas.items() if value & 255 == blocks.FIRE])

    def wake(self, cells):
        """Notice new fires, and put out the ones that lost what held them."""
        world = self.game.model.world
        for cell in cells:
            if cell not in self.waiting and (world.get(cell) == blocks.FIRE or not self.game.model.is_loaded(cell)):
                self.waiting[cell] = self.clock + random.uniform(*DELAY)
            elif world.get(cell) == blocks.FIRE and not self.can_stay(cell):
                self.game.model.remove_block(cell)

    def tick(self, dt):
        self.clock += dt
        due = [cell for cell, when in self.waiting.items() if when <= self.clock]
        start = time.perf_counter()
        for cell in due:
            if time.perf_counter() - start > BUDGET:
                break
            x, y, z = cell
            if not all(self.game.model.is_loaded((x + dx, y, z + dz)) for dx in (-1, 1) for dz in (-1, 1)):
                self.waiting[cell] = self.clock + 2.0
                continue
            del self.waiting[cell]
            if self.game.model.world.get(cell) == blocks.FIRE:
                self._burn(cell)

    # ------------------------------------------------------------------
    # Burning
    # ------------------------------------------------------------------

    def _has_ground(self, cell):
        return bool(shapes.collision_at(self.game.model.world, add(cell, (0, -1, 0))))

    def _feeds(self, cell):
        """Return whether there is something next to a cell that burns."""
        world = self.game.model.world
        return any(world.get(add(cell, side)) in FLAMMABLE for side in SIDES)

    def can_stay(self, cell):
        return self._has_ground(cell) or self._feeds(cell)

    def _look(self, cell, age):
        """Return the state of a fire: its age, and the walls it climbs."""
        if self._has_ground(cell):
            return age
        world = self.game.model.world
        walls = sum(WALL << turn for turn in range(4)
                    if world.get(add(cell, shapes.offset(turn))) in FLAMMABLE)
        # Below a ceiling, it burns on every side.
        return age | (walls or WALL * 15)

    def light(self, cell, age=0):
        """Set a cell on fire. Return whether it could be done."""
        if self.game.portals.light(cell):
            return True
        world = self.game.model.world
        block_id = world.get(cell)
        if (block_id and block_id != blocks.SNOW_LAYER) or not self.can_stay(cell):
            return False
        self.game.model.flow(cell, blocks.FIRE, self._look(cell, min(OLDEST, age)))
        self.wake([cell])
        return True

    def put_out(self, cell):
        """Put out the fire in a cell. Return whether there was any."""
        if self.game.model.world.get(cell) != blocks.FIRE:
            return False
        self.game.model.remove_block(cell)
        self.game.sounds.play('fizz', cell)
        return True

    def _burn(self, cell):
        """Grow old, burn what is around and jump to other places."""
        model, world = self.game.model, self.game.model.world
        below = world.get(add(cell, (0, -1, 0)))
        endless = below == blocks.NETHERRACK
        old = world.state(cell)[1]
        age = old & OLDEST
        if not endless and self.game.weather.rains_at(cell):
            # Rain puts out fires under the open sky.
            model.remove_block(cell)
            return
        feeds = self._feeds(cell)
        if not endless and ((not feeds and (age > 3 or not self._has_ground(cell)))
                            or (age == OLDEST and below not in FLAMMABLE and random.random() < 0.25)):
            model.remove_block(cell)
            return
        age = min(OLDEST, age + random.randint(0, 2) // 2)
        meta = self._look(cell, age)
        if meta != old:
            model.set_meta(cell, meta)
        self.waiting[cell] = self.clock + random.uniform(*DELAY)
        if not feeds:
            return
        for side in SIDES:
            self._consume(add(cell, side), 250 if side[1] else 300, age)
        self._spread(cell, age)

    def _consume(self, cell, chance, age):
        """Maybe burn a block away."""
        world = self.game.model.world
        block_id = world.get(cell)
        if random.randrange(chance) >= FLAMMABLE.get(block_id, (0, 0))[1]:
            return
        if block_id == blocks.TNT:
            self.game.ignite(cell)
            return
        self.game.remove_block(cell, harvest=False)
        if random.randrange(age + 10) < 5:
            self.light(cell, age + random.randint(0, 4) // 4)

    def _spread(self, cell, age):
        """Maybe light the air around, if it is next to something that burns."""
        x, y, z = cell
        world = self.game.model.world
        for cy in range(y - 1, y + 5):
            # Fire climbs easily, but not far.
            odds = 100 + max(0, cy - y - 1) * 100
            for cx in range(x - 1, x + 2):
                for cz in range(z - 1, z + 2):
                    if world.get((cx, cy, cz)):
                        continue
                    pull = max(FLAMMABLE.get(world.get(add((cx, cy, cz), side)), (0, 0))[0] for side in SIDES)
                    if pull and random.randrange(odds) <= (pull + 40) // (age + 30):
                        self.light((cx, cy, cz), age + random.randint(0, 4) // 4)

    def lava(self, cell, block_id=None, meta=0):
        """Let lava light something above it, now and then."""
        world = self.game.model.world
        for _ in range(random.randint(0, 2)):
            cell = add(cell, (random.randint(-1, 1), 1, random.randint(-1, 1)))
            block_id = world.get(cell)
            if block_id is None and self._feeds(cell):
                self.light(cell)
                return
            if blocks.is_solid(block_id):
                return

    # ------------------------------------------------------------------
    # Those in it
    # ------------------------------------------------------------------

    def touching(self, low, high):
        """Return which of fire, lava, water and portals a body is in."""
        world = self.game.model.world
        ranges = [range(int(math.floor(a + 0.501)), int(math.floor(b + 0.499)) + 1) for a, b in zip(low, high)]
        return {world.get((x, y, z)) for x in ranges[0] for y in ranges[1] for z in ranges[2]} & _FELT

    def cactus(self, low, high):
        """Return a cactus a body is in, or against, or None."""
        world = self.game.model.world
        ranges = [range(int(math.floor(a + 0.501)), int(math.floor(b + 0.499)) + 1) for a, b in zip(low, high)]
        for cell in ((x, y, z) for x in ranges[0] for y in ranges[1] for z in ranges[2]):
            if world.get(cell) == blocks.CACTUS:
                return cell
        return None

    def burns(self, position):
        """Return whether things at a point burn."""
        return self.game.model.world.get(normalize(position)) in HEAT


_FELT = frozenset((blocks.FIRE, blocks.LAVA, blocks.WATER, blocks.NETHER_PORTAL, blocks.END_PORTAL))
