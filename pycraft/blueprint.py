"""What buildings are made of: boxes of blocks, drawn chunk by chunk.

A building is planned whole from the seed, and each new chunk draws the boxes
that fall in it, so chunks can appear in any order.
"""

import random

import numpy as np

from . import blocks, terrain
from .config import WORLD_HEIGHT
from .shapes import DIRECTIONS

# Instead of a block: the block in the state, from a height down to the ground.
PILLAR = -1
# Instead of a block: the block in the state, only where there is no ground.
PATCH = -2
# Instead of a block: stone bricks, some of them mossy, cracked or with a silverfish inside.
WORN = -3

FIRM = [blocks.is_opaque(i) for i in range(256)]
_FIRM_ARRAY = np.array(FIRM)


def seeded(*values):
    """Return random numbers that only depend on the seed and some values."""
    return random.Random(int(terrain.hashes(*values)))


class Building(object):
    """A list of boxes: (x0, y0, z0, x1, y1, z1, block ID, state), ends included, in order."""

    def __init__(self):
        self.boxes = []
        # Chunk -> its boxes, once the plan is finished.
        self.parts = {}

    def fill(self, a, b, block_id, state=0):
        """Fill the box between two corners."""
        x0, x1 = sorted((a[0], b[0]))
        y0, y1 = sorted((a[1], b[1]))
        z0, z1 = sorted((a[2], b[2]))
        self.boxes.append((x0, max(0, y0), z0, x1, min(WORLD_HEIGHT - 1, y1), z1, block_id, state))

    def finish(self):
        """Sort the boxes by chunk."""
        for box in self.boxes:
            for cx in range(box[0] >> 4, (box[3] >> 4) + 1):
                for cz in range(box[2] >> 4, (box[5] >> 4) + 1):
                    self.parts.setdefault((cx, cz), []).append(box)

    @property
    def chunks(self):
        return self.parts.keys()

    def paint(self, world, meta, cx, cz):
        """Draw what falls in a chunk."""
        left, top = cx * 16, cz * 16
        for x0, y0, z0, x1, y1, z1, block_id, state in self.parts.get((cx, cz), ()):
            xs = slice(max(0, x0 - left), min(16, x1 - left + 1))
            zs = slice(max(0, z0 - top), min(16, z1 - top + 1))
            if block_id == PILLAR:
                for x in range(xs.start, xs.stop):
                    for z in range(zs.start, zs.stop):
                        y = y0
                        while y > 0 and not FIRM[world[y, z, x]]:
                            world[y, z, x], meta[y, z, x] = state, 0
                            y -= 1
            elif block_id == WORN:
                ys, zz, xx = np.mgrid[y0:y1 + 1, zs, xs]
                luck = terrain.hashes(xx + left, ys, zz + top, 409) % 100
                world[y0:y1 + 1, zs, xs] = np.select(
                    [luck < 20, luck < 35, luck < 37], [blocks.MOSSY_STONE_BRICKS, blocks.CRACKED_STONE_BRICKS,
                                                        blocks.INFESTED_STONE_BRICKS], blocks.STONE_BRICKS)
                meta[y0:y1 + 1, zs, xs] = 0
            elif block_id == PATCH:
                part = world[y0:y1 + 1, zs, xs]
                empty = ~_FIRM_ARRAY[part]
                part[empty] = state
                meta[y0:y1 + 1, zs, xs][empty] = 0
            else:
                world[y0:y1 + 1, zs, xs] = block_id
                meta[y0:y1 + 1, zs, xs] = state


class Frame(object):
    """Places measured from a corner: ``u`` to the right, ``v`` ahead and ``y`` up.

    ``turn`` is the direction of ``v``.
    """

    def __init__(self, building, x, y, z, turn):
        self.building, self.x, self.y, self.z, self.turn = building, x, y, z, turn % 4

    def at(self, u, y, v):
        (fx, fz), (rx, rz) = DIRECTIONS[self.turn], DIRECTIONS[(self.turn + 1) % 4]
        return self.x + u * rx + v * fx, self.y + y, self.z + u * rz + v * fz

    def fill(self, u0, y0, v0, u1, y1, v1, block_id, state=0):
        self.building.fill(self.at(u0, y0, v0), self.at(u1, y1, v1), block_id, state)

    def facing(self, turn):
        """Return a direction of the world, given one measured from ``v`` clockwise."""
        return (self.turn + turn) % 4

