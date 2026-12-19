"""Cages that bring monsters while the player is near."""

import math
import random

from . import blocks, options
from .mobs import KINDS
from .structures import SPAWNER_KINDS
from .utils import normalize

# How close the player must be, and seconds between groups.
DISTANCE = 16.0
WAIT = 10.0, 40.0
RETRY = 1.0
# Monsters of a group, how far from the cage they appear and most of them around.
GROUP, SPREAD, CROWD = 4, 4.0, 6


class Spawners(object):
    """``game`` is the window."""

    def __init__(self, game):
        self.game = game
        self.look_timer = 0.0
        # Cell of each cage nearby -> seconds until the next group.
        self.waiting = {}

    def tick(self, dt):
        self.look_timer -= dt
        if self.look_timer <= 0:
            self.look_timer = 0.5
            near = [cell for cell in self.game.model.world.find(blocks.MOB_SPAWNER, self.game.position, 1)
                    if math.dist(cell, self.game.position) < DISTANCE]
            self.waiting = {cell: self.waiting.get(cell, 1.5) for cell in near}
        if not self.game.is_survival or not self.game.alive or self.game.options['difficulty'] == options.PEACEFUL:
            return
        for cell in self.waiting:
            self.waiting[cell] -= dt
            if self.waiting[cell] <= 0:
                came = self._bring(cell, self.kind(cell))
                # Without room for anybody, try again soon.
                self.waiting[cell] = random.uniform(*WAIT) if came else RETRY

    def kind(self, cell):
        """Return the name of the monster of a cage."""
        return SPAWNER_KINDS[self.game.model.world.state(cell)[1] % len(SPAWNER_KINDS)]

    def _bring(self, cell, kind):
        """Make a group appear. Return how many came."""
        mobs, world = self.game.mobs, self.game.model.world
        around = sum(mob['kind'] == kind and math.dist(mob['pos'], cell) < 2 * SPREAD for mob in mobs.all)
        brightest = 16 if KINDS[kind].flies else 8
        came = 0
        for _ in range(GROUP):
            if around >= CROWD:
                break
            # Mostly close to the cage.
            x, z = [cell[a] + random.triangular(-SPREAD, SPREAD) for a in (0, 2)]
            pos = x, cell[1] - 0.5 + random.randint(0, 1), z
            inside = normalize((x, pos[1] + 0.5, z))
            if (mobs.light_level(inside) < brightest and not blocks.is_liquid(world.get(inside))
                    and mobs._fits(kind, pos)):
                mobs.spawn(kind, pos)
                self.game.puff(pos, 1.0, size=0.15, count=6)
                around += 1
                came += 1
        return came
