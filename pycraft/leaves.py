"""Leaves that lose their tree fall apart after a while, as in 1.0.

When something changes next to leaves, the leaves around are looked at again a
few seconds later. Those that can't reach a log through at most four leaves decay.
"""

import heapq
import random

from . import blocks

LOGS = frozenset((blocks.OAK_LOG, blocks.BIRCH_LOG, blocks.SPRUCE_LOG))
# Steps through leaves to the nearest log.
REACH = 4
# Seconds before a leaf that lost its log decays.
DELAY = 2.0, 20.0
SIDES = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))


class Leaves(object):
    """``game`` is the window."""

    def __init__(self, game):
        self.game = game
        self.clock = 0.0
        # (when, cell) of the leaves to look at.
        self.queue = []
        self.queued = set()

    def wake(self, cells):
        """Look again at the leaves around changes next to leaves."""
        world = self.game.model.world
        for x, y, z in cells:
            if not any(world.get((x + dx, y + dy, z + dz)) in blocks.LEAF_BLOCKS for dx, dy, dz in SIDES):
                continue
            for dx in range(-REACH, REACH + 1):
                for dy in range(-REACH, REACH + 1):
                    for dz in range(-REACH, REACH + 1):
                        cell = x + dx, y + dy, z + dz
                        if cell not in self.queued and world.get(cell) in blocks.LEAF_BLOCKS:
                            self.queued.add(cell)
                            heapq.heappush(self.queue, (self.clock + random.uniform(*DELAY), cell))

    def tick(self, dt):
        self.clock += dt
        world = self.game.model.world
        while self.queue and self.queue[0][0] <= self.clock:
            _, cell = heapq.heappop(self.queue)
            self.queued.discard(cell)
            if world.get(cell) in blocks.LEAF_BLOCKS and not self.has_log(cell):
                self.game.remove_block(cell, harvest=True)

    def has_log(self, start):
        """Return whether a log can be reached from some leaves through at most ``REACH`` leaves."""
        model = self.game.model
        world = model.world
        seen, edge = {start}, [start]
        for _ in range(REACH):
            following = []
            for x, y, z in edge:
                for dx, dy, dz in SIDES:
                    cell = x + dx, y + dy, z + dz
                    if cell in seen:
                        continue
                    seen.add(cell)
                    block_id = world.get(cell)
                    # What can't be seen might hold them.
                    if block_id in LOGS or not model.is_loaded(cell):
                        return True
                    if block_id in blocks.LEAF_BLOCKS:
                        following.append(cell)
            edge = following
        return False
