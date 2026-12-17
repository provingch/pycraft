"""Abandoned mineshafts: corridors held up by wood, deep under the ground."""

from . import blocks
from .blueprint import PATCH, Building, Frame, seeded
from .shapes import DIRECTIONS

# Blocks from one possible mineshaft to the next, and how many exist.
REGION = 192
CHANCE = 0.5
# Most pieces, and most pieces between the first room and the end of a branch.
MOST_PIECES, DEPTH = 70, 10
LOWEST = 12
SPIDERS = 2
# How many corridors have rails.
RAILS = 0.7


class Mineshaft(Building):
    def __init__(self, x, y, z, rng, bounds):
        Building.__init__(self)
        self.rng = rng
        # (x0, z0, x1, z1) of the region, which it can't leave.
        self.bounds = bounds
        # (x0, y0, z0, x1, y1, z1) of each piece.
        self.pieces = []
        self.chests = set()
        wide, deep = rng.randint(3, 6), rng.randint(3, 6)
        room = (x - wide, y, z - deep, x + wide, y + 4, z + deep)
        self.pieces.append(room)
        self.fill(room[:3], room[3:], blocks.AIR)
        self.fill((x - wide, y - 1, z - deep), (x + wide, y - 1, z + deep), PATCH, blocks.DIRT)
        waiting = []
        for turn in range(4):
            dx, dz = DIRECTIONS[turn]
            reach = wide if dx else deep
            side = deep if dx else wide
            for _ in range(rng.randint(1, 2)):
                along = rng.randint(-side + 2, side - 2)
                waiting.append(((x + dx * (reach + 1) - dz * along, y, z + dz * (reach + 1) + dx * along), turn, 0, room))
        while waiting and len(self.pieces) < MOST_PIECES:
            start, turn, depth, parent = waiting.pop(rng.randrange(len(waiting)))
            if depth < DEPTH:
                waiting += self._piece(start, turn, depth, parent)
        self.finish()

    def _fits(self, box, parent):
        x0, y0, z0, x1, y1, z1 = box
        left, top, right, bottom = self.bounds
        if not (left <= x0 and x1 <= right and top <= z0 and z1 <= bottom and y0 >= LOWEST):
            return False
        return not any(other is not parent and x0 <= other[3] and other[0] <= x1 and y0 <= other[4]
                       and other[1] <= y1 and z0 <= other[5] and other[2] <= z1 for other in self.pieces)

    def _claim(self, frame, u0, y0, v0, u1, y1, v1, parent):
        """Reserve a piece, if it fits. Return its box or None."""
        a, b = frame.at(u0, y0, v0), frame.at(u1, y1, v1)
        box = tuple(min(p, q) for p, q in zip(a, b)) + tuple(max(p, q) for p, q in zip(a, b))
        if not self._fits(box, parent):
            return None
        self.pieces.append(box)
        return box

    def _piece(self, start, turn, depth, parent):
        """Add the piece that starts at a cell, going one way. Return where the next ones start."""
        roll = self.rng.random()
        if roll < 0.25:
            return self._crossing(start, turn, depth, parent)
        if roll < 0.33 and start[1] - 5 >= LOWEST:
            return self._stairs(start, turn, depth, parent)
        return self._corridor(start, turn, depth, parent)

    def _corridor(self, start, turn, depth, parent):
        rng, frame = self.rng, Frame(self, *start, turn)
        for parts in range(rng.randint(2, 5), 0, -1):
            length = parts * 5
            box = self._claim(frame, -1, 0, 0, 1, 2, length - 1, parent)
            if box:
                break
        else:
            return []
        frame.fill(-1, 0, 0, 1, 2, length - 1, blocks.AIR)
        frame.fill(-1, -1, 0, 1, -1, length - 1, PATCH, blocks.OAK_PLANKS)
        spiders = rng.random() < 0.08
        # Rails have their own luck, so that the plan is the one of worlds made before them.
        luck = seeded(*start, 406)
        if luck.random() < RAILS:
            for v in range(length):
                if luck.random() < 0.9:
                    frame.fill(0, 0, v, 0, 0, v, blocks.RAIL, frame.turn % 2)
        for v in range(length):
            for u in (-1, 0, 1):
                for y in range(3):
                    if rng.random() < (0.25 if spiders else 0.03):
                        frame.fill(u, y, v, u, y, v, blocks.COBWEB)
        for v in range(2, length, 5):
            frame.fill(-1, 0, v, -1, 1, v, blocks.OAK_FENCE)
            frame.fill(1, 0, v, 1, 1, v, blocks.OAK_FENCE)
            frame.fill(-1, 2, v, 1, 2, v, blocks.OAK_PLANKS)
            if rng.random() < 0.15:
                # On the wall to the left, beside the post.
                frame.fill(-1, 1, v + 1, -1, 1, v + 1, blocks.TORCH, 1 + (frame.facing(3) + 2) % 4)
        if spiders:
            frame.fill(0, 0, length // 2, 0, 0, length // 2, blocks.MOB_SPAWNER, SPIDERS)
        if rng.random() < 0.15:
            v, u = rng.choice([v for v in range(length) if v % 5 != 2]), rng.choice((-1, 1))
            # Its back against the wall.
            frame.fill(u, 0, v, u, 0, v, blocks.CHEST, frame.facing(1 if u > 0 else 3))
            self.chests.add(frame.at(u, 0, v))
        return [(frame.at(0, 0, length), turn, depth + 1, box)] if rng.random() < 0.9 else []

    def _crossing(self, start, turn, depth, parent):
        frame = Frame(self, *start, turn)
        tall = self.rng.random() < 0.3
        box = self._claim(frame, -1, 0, 0, 1, 6 if tall else 2, 2, parent)
        if not box:
            return []
        frame.fill(-1, 0, 0, 1, 6 if tall else 2, 2, blocks.AIR)
        frame.fill(-1, -1, 0, 1, -1, 2, PATCH, blocks.OAK_PLANKS)
        exits = [(frame.at(0, 0, 3), turn), (frame.at(-2, 0, 1), frame.facing(3)), (frame.at(2, 0, 1), frame.facing(1))]
        if tall:
            exits += [((x, y + 4, z), way) for (x, y, z), way in exits]
        return [(cell, way, depth + 1, box) for cell, way in exits if self.rng.random() < 0.7]

    def _stairs(self, start, turn, depth, parent):
        """Five steps down."""
        frame = Frame(self, *start, turn)
        box = self._claim(frame, -1, -5, 0, 1, 2, 4, parent)
        if not box:
            return []
        for v in range(5):
            frame.fill(-1, -v - 1, v, 1, 2 - v, v, blocks.AIR)
            frame.fill(-1, -v - 2, v, 1, -v - 2, v, PATCH, blocks.OAK_PLANKS)
        return [(frame.at(0, -5, 5), turn, depth + 1, box)]

    def holds(self, position):
        x, y, z = position
        return any(b[0] <= x <= b[3] and b[1] - 1 <= y <= b[4] and b[2] <= z <= b[5] for b in self.pieces)
