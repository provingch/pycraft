"""Flowing water and lava.

The state of a liquid is 0 for a source, 1 to 7 for how far it has flowed, and
``FALLING`` when it comes from above. Only the cells next to a change are
looked at, so still lakes cost nothing.
"""

import math
import time

from . import blocks
from .config import NETHER

FALLING = 8
# Seconds between steps, and how much weaker each step is.
DELAY = {blocks.WATER: 0.25, blocks.LAVA: 1.5}
WEAKENS = {blocks.WATER: 1, blocks.LAVA: 2}
# How far a liquid looks for a way down.
SEARCH = 4
# Seconds per tick that can be spent. The rest waits for the next one.
BUDGET = 0.004

# Lava runs faster and further in the Nether.
HOT_DELAY, HOT_WEAKENS = 0.5, 1

SIDES = ((1, 0), (-1, 0), (0, 1), (0, -1))


def strength(meta):
    """Return the level a liquid spreads from: falling is as strong as a source."""
    return 0 if meta >= FALLING else meta


def is_open(block_id):
    """Return whether a liquid can take a cell, washing away what is there."""
    return not block_id or not (
        blocks.is_solid(block_id) or blocks.is_liquid(block_id) or block_id in (
            blocks.SUGAR_CANE, blocks.NETHER_PORTAL, blocks.END_PORTAL))


class Fluids(object):
    """Moves the liquids of the world. ``game`` is the window."""

    def __init__(self, game):
        self.game = game
        self.clock = 0.0
        # Cell -> when to look at it.
        self.waiting = {}

    def state(self):
        """Return the cells still flowing, to save them."""
        return [list(cell) for cell in self.waiting]

    def load(self, cells):
        for cell in cells:
            self.waiting[tuple(int(c) for c in cell)] = self.clock + 1.0

    def _weakens(self, kind):
        """Return how much weaker a liquid is with each step."""
        hot = kind == blocks.LAVA and self.game.model.dimension == NETHER
        return HOT_WEAKENS if hot else WEAKENS[kind]

    def wake(self, cells):
        """Look soon at the liquids among some cells."""
        world = self.game.model.world
        for cell in cells:
            kind = world.get(cell)
            if kind in DELAY:
                delay = HOT_DELAY if kind == blocks.LAVA and self.game.model.dimension == NETHER else DELAY[kind]
                self.waiting.setdefault(cell, self.clock + delay)

    def tick(self, dt):
        self.clock += dt
        due = [cell for cell, when in self.waiting.items() if when <= self.clock]
        start = time.perf_counter()
        for cell in due:
            if time.perf_counter() - start > BUDGET:
                break
            if self._surrounded(cell):
                del self.waiting[cell]
                self._update(cell)
            else:
                # At the edge of the loaded world.
                self.waiting[cell] = self.clock + 2.0

    def _surrounded(self, cell):
        x, y, z = cell
        loaded = self.game.model.is_loaded
        return loaded(cell) and all(loaded((x + dx, y, z + dz)) for dx, dz in SIDES)

    def _look(self, cell):
        """Return the (block ID, state) of a cell. Out of the world is a wall."""
        chunk, i = self.game.model.world.locate(cell)
        return (blocks.BEDROCK, 0) if chunk is None else (chunk.blocks[i], chunk.meta[i])

    def _update(self, cell):
        kind, meta = self._look(cell)
        if kind not in DELAY or (kind == blocks.LAVA and self._harden(cell, meta)):
            return
        if meta:
            level = self._level(cell, kind)
            if level is None:
                self._put(cell, blocks.AIR, 0)
                return
            if level != meta:
                self._put(cell, kind, level)
                meta = level
        x, y, z = cell
        below = x, y - 1, z
        under, _ = self._look(below)
        if is_open(under):
            self._put(below, kind, FALLING)
        elif kind == blocks.LAVA and under == blocks.WATER:
            self._put(below, blocks.STONE, 0)
        elif under != kind or not meta:
            level = strength(meta) + self._weakens(kind)
            if level < FALLING:
                for dx, dz in self._ways(cell, kind):
                    self._put((x + dx, y, z + dz), kind, level)

    def _harden(self, cell, meta):
        """Turn lava that touches water into rock. Return whether it did."""
        x, y, z = cell
        around = [(x + dx, y, z + dz) for dx, dz in SIDES] + [(x, y + 1, z)]
        if not any(self._look(c)[0] == blocks.WATER for c in around):
            return False
        self._put(cell, blocks.COBBLESTONE if meta else blocks.OBSIDIAN, 0)
        self.game.sounds.play('fizz', cell)
        return True

    def _level(self, cell, kind):
        """Return the state that the neighbors give to a cell, or None to dry up."""
        x, y, z = cell
        if self._look((x, y + 1, z))[0] == kind:
            return FALLING
        found = [meta for beside, meta in (self._look((x + dx, y, z + dz)) for dx, dz in SIDES) if beside == kind]
        if kind == blocks.WATER and found.count(0) >= 2:
            # Between two sources, still water becomes another one.
            under, meta = self._look((x, y - 1, z))
            if blocks.is_solid(under) or (under == kind and not meta):
                return 0
        level = min(map(strength, found), default=FALLING) + self._weakens(kind)
        return level if level < FALLING else None

    def _ways(self, cell, kind):
        """Return the open sides, only the closest to a drop if there is one."""
        x, y, z = cell
        # The sides it already flows to count too, or it would leave its way.
        found = {side: self._look((x + side[0], y, z + side[1])) for side in SIDES}
        sides = [side for side, (beside, meta) in found.items() if is_open(beside) or (beside == kind and meta)]
        if not any(is_open(found[side][0]) for side in sides):
            return []
        distances = {side: self._distance_to_drop(cell, side, kind) for side in sides}
        closest = min(distances.values())
        return [side for side in sides if distances[side] == closest and is_open(found[side][0])]

    def _distance_to_drop(self, cell, side, kind):
        x, y, z = cell
        edge, seen = [(x + side[0], z + side[1])], {(x, z)}
        for distance in range(SEARCH):
            further = []
            for cx, cz in edge:
                if (cx, cz) in seen:
                    continue
                seen.add((cx, cz))
                block_id, meta = self._look((cx, y, cz))
                if not (is_open(block_id) or (block_id == kind and meta)):
                    continue
                under, _ = self._look((cx, y - 1, cz))
                if is_open(under) or under == kind:
                    return distance
                further += [(cx + dx, cz + dz) for dx, dz in SIDES]
            edge = further
        return SEARCH

    def _put(self, cell, block_id, meta):
        old, _ = self._look(cell)
        if old and not blocks.is_liquid(old):
            # Water leaves what it washes away; lava burns it.
            if not self.game.fire.put_out(cell):
                self.game.remove_block(cell, harvest=block_id == blocks.WATER)
        self.game.model.flow(cell, block_id, meta)

    def depth(self, position):
        """Return the liquid at a point and how far below its surface it is."""
        x, y, z = [int(math.floor(c + 0.5)) for c in position]
        kind, meta = self.game.model.world.state((x, y, z))
        if kind not in DELAY:
            return None, 0.0
        top = y + 0.5
        if self.game.model.world.get((x, y + 1, z)) != kind:
            top -= (strength(meta) + 1) / 9.0
        return (kind, top - position[1]) if top > position[1] else (None, 0.0)

    def current(self, position):
        """Return the (x, z) direction in which the water at a point pulls."""
        x, y, z = [int(math.floor(c + 0.5)) for c in position]
        world = self.game.model.world
        kind, meta = world.state((x, y, z))
        if kind != blocks.WATER:
            return 0.0, 0.0
        pull, own = [0, 0], strength(meta)
        for dx, dz in SIDES:
            beside, level = world.state((x + dx, y, z + dz))
            if beside == kind:
                by = strength(level) - own
            elif is_open(beside) and world.get((x + dx, y - 1, z + dz)) == kind:
                # Over the edge of a waterfall.
                by = FALLING - own
            else:
                continue
            pull[0] += dx * by
            pull[1] += dz * by
        length = math.hypot(*pull)
        return (pull[0] / length, pull[1] / length) if length else (0.0, 0.0)
