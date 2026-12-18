"""Strongholds: three in each world, deep underground and far from the middle.

Rooms of worn stone bricks are joined by corridors, and the one at the end of
it all holds the portal to the End, with some of its eyes missing. Eyes of
ender fly to the nearest one.
"""

import math
from functools import lru_cache

from . import blocks as B, items, terrain
from .blueprint import WORN, Building, Frame, seeded
from .shapes import DIRECTIONS, EYE, UPPER

# The version of the world generator that made them.
SINCE = 8
COUNT = 3
# How far from the middle of the world, in blocks.
NEAREST, FARTHEST = 640, 1152
# Rooms are in a grid, this far apart, up to some steps from the first.
PITCH, REACH = 16, 2
# Distance from the middle of each kind of room to its walls, and how high it is inside.
HALF = {'crossing': 4, 'prison': 4, 'library': 6, 'store': 3, 'portal': 7}
HEIGHT = {'library': 7, 'portal': 8}
# How likely an eye is in each frame of the portal.
EYE_CHANCE = 0.1

LOOT = (
    (items.ENDER_PEARL, 1, 1, 10), (items.DIAMOND, 1, 3, 3), (items.IRON_INGOT, 1, 5, 10),
    (items.GOLD_INGOT, 1, 3, 5), (items.REDSTONE, 4, 9, 5), (items.BREAD, 1, 3, 15), (items.APPLE, 1, 3, 15),
    (items.IRON_PICKAXE, 1, 1, 5), (items.IRON_SWORD, 1, 1, 5), (items.IRON_ARMOR, 1, 1, 5),
    (items.IRON_ARMOR + 1, 1, 1, 5), (items.IRON_ARMOR + 2, 1, 1, 5), (items.IRON_ARMOR + 3, 1, 1, 5),
    (items.GOLDEN_APPLE, 1, 1, 1),
)
LIBRARY_LOOT = ((items.BOOK, 1, 3, 20), (items.PAPER, 2, 7, 20), (items.MAP, 1, 1, 1), (items.COMPASS, 1, 1, 1))


class Stronghold(Building):
    """The plan of a stronghold, as a list of boxes to fill."""

    def __init__(self, x, y, z, rng):
        Building.__init__(self)
        self.x, self.y, self.z, self.rng = x, y, z, rng
        # Position -> the loot it has.
        self.chests = {}
        self._design()
        for node, kind in self.rooms.items():
            self._room(node, kind)
        for node, turn in self.corridors:
            self._corridor(node, turn)
        self.finish()

    def _design(self):
        rng = self.rng
        while True:
            links = self._grow()
            # The portal is at the farthest end, with room behind it.
            ends = sorted((node for node in links if len(links[node]) == 1 and node != (0, 0)),
                          key=lambda n: -abs(n[0]) - abs(n[1]))
            ends = [n for n in ends if _ahead(n, (min(links[n]) + 2) % 4) not in links]
            if ends:
                break
        self.links = links
        self.rooms = {}
        libraries = 0
        for node in sorted(links):
            if len(links[node]) == 1 and node != ends[0]:
                kind = rng.choice(('store', 'store', 'library', 'prison'))
            else:
                kind = rng.choice(('crossing', 'crossing', 'crossing', 'prison', 'library'))
            if kind == 'library':
                libraries += 1
                kind = kind if libraries <= 2 else 'crossing'
            self.rooms[node] = kind
        self.rooms[ends[0]] = 'portal'
        self.corridors = [(node, turn) for node in links for turn in links[node] if turn in (1, 2)]

    def _grow(self):
        """Return the rooms of the grid, as place -> directions that are connected."""
        rng, links = self.rng, {(0, 0): set()}
        wanted = rng.randint(9, 14)
        while len(links) < wanted:
            node = rng.choice(sorted(links))
            turn = rng.randrange(4)
            beside = _ahead(node, turn)
            if max(map(abs, beside)) > REACH or (beside in links and rng.random() < 0.9):
                continue
            links.setdefault(beside, set()).add((turn + 2) % 4)
            links[node].add(turn)
        return links

    def _frame(self, node, turn=0):
        return Frame(self, self.x + node[0] * PITCH, self.y, self.z + node[1] * PITCH, turn)

    def _put(self, frame, u, y, v, block_id, state=0):
        frame.fill(u, y, v, u, y, v, block_id, state)

    def _chest(self, frame, u, y, v, back, loot):
        """A chest against a wall in the direction ``back``, measured like the frame."""
        self._put(frame, u, y, v, B.CHEST, frame.facing(back))
        self.chests[frame.at(u, y, v)] = loot

    # The rooms.

    def _room(self, node, kind):
        if kind == 'portal':
            self._portal(node)
            return
        half, height = HALF[kind], HEIGHT.get(kind, 5)
        f = self._frame(node)
        f.fill(-half, 0, -half, half, height + 1, half, WORN)
        f.fill(1 - half, 1, 1 - half, half - 1, height, half - 1, B.AIR)
        for turn in self.links[node]:
            self._doorway(node, turn, half)
        getattr(self, '_' + kind)(node, f, half, height)

    def _doorway(self, node, turn, half):
        """Open the wall towards a corridor: wide, or a door in the middle."""
        f = self._frame(node, turn)
        if self.rng.random() < 0.6:
            f.fill(-1, 1, half, 1, 3, half, B.AIR)
        else:
            # Opened from the corridor, into the room.
            self._put(f, 0, 1, half, B.OAK_DOOR, f.facing(2))
            self._put(f, 0, 2, half, B.OAK_DOOR, f.facing(2) | UPPER)

    def _walls(self, node):
        """Return the directions of the walls with no corridor."""
        return [turn for turn in range(4) if turn not in self.links[node]]

    def _crossing(self, node, f, half, height):
        f.fill(0, 1, 0, 0, height, 0, WORN)
        for turn in range(4):
            side = self._frame(node, turn)
            self._put(side, 0, 3, 1, B.TORCH, _wall_torch(side.facing(2)))
        if self.rng.random() < 0.5:
            # A little fountain around the pillar.
            for turn in range(4):
                side = self._frame(node, turn)
                self._put(side, -1, 0, 1, B.WATER)
                self._put(side, 0, 0, 1, B.WATER)

    def _prison(self, node, f, half, height):
        """Two cells behind iron bars along each wall with no corridor, with doors that only redstone opens."""
        for turn in self._walls(node):
            side = self._frame(node, turn)
            side.fill(1 - half, 1, half - 2, half - 1, 3, half - 2, B.IRON_BARS)
            side.fill(0, 1, half - 1, 0, 3, half - 1, WORN)
            for u in (-2, 2):
                self._put(side, u, 1, half - 2, B.IRON_DOOR, side.facing(0))
                self._put(side, u, 2, half - 2, B.IRON_DOOR, side.facing(0) | UPPER)
        for turn in self.links[node]:
            side = self._frame(node, turn)
            self._put(side, 2, 3, half - 1, B.TORCH, _wall_torch(side.facing(0)))

    def _library(self, node, f, half, height):
        rng = self.rng
        for turn in range(4):
            side = self._frame(node, turn)
            side.fill(1 - half, 1, half - 1, half - 1, 4, half - 1, B.BOOKSHELF)
            if turn in self.links[node]:
                side.fill(-1, 1, half - 1, 1, 3, half - 1, B.AIR)
        for v in (-2, 2):
            f.fill(-3, 1, v, 3, 3, v, B.BOOKSHELF)
            self._put(f, 0, 4, v, B.TORCH)
        for _ in range(12):
            u, v = rng.randint(1 - half, half - 1), rng.randint(1 - half, half - 1)
            self._put(f, u, rng.randint(height - 1, height), v, B.COBWEB)
        walls = self._walls(node)
        if walls:
            side = self._frame(node, rng.choice(walls))
            self._chest(side, half - 2, 1, half - 2, 0, LIBRARY_LOOT)

    def _store(self, node, f, half, height):
        out = (min(self.links[node]) + 2) % 4
        side = self._frame(node, out)
        self._chest(side, 0, 1, half - 1, 0, LOOT)
        self._put(side, -1, 3, half - 1, B.TORCH, _wall_torch(side.facing(0)))

    def _portal(self, node):
        """The room of the portal: up some stairs, twelve frames around a pool of lava."""
        rng = self.rng
        out = (min(self.links[node]) + 2) % 4
        f = self._frame(node, out)
        half, height = HALF['portal'], HEIGHT['portal']
        f.fill(-6, 0, -half, 6, height + 1, 11, WORN)
        f.fill(-5, 1, 1 - half, 5, height, 10, B.AIR)
        f.fill(-1, 1, -half, 1, 3, -half, B.AIR)
        # Stairs up to the frames, which stand on a small base with lava inside.
        for step in range(3):
            if step:
                f.fill(-1, 1, step + 1, 1, step, step + 1, WORN)
            f.fill(-1, step + 1, step + 1, 1, step + 1, step + 1, B.STONE_BRICK_STAIRS, f.facing(0))
        f.fill(-2, 1, 4, 2, 2, 8, WORN)
        f.fill(-1, 2, 5, 1, 2, 7, B.LAVA)
        for u in range(-2, 3):
            for v in range(4, 9):
                edge_u, edge_v = abs(u) == 2, v in (4, 8)
                if edge_u == edge_v:
                    continue
                facing = (f.facing(0) if v == 4 else f.facing(2)) if edge_v else (f.facing(1) if u < 0 else f.facing(3))
                eye = EYE if rng.random() < EYE_CHANCE else 0
                self._put(f, u, 3, v, B.END_PORTAL_FRAME, facing | eye)
        # The cage of silverfish, on the top step.
        self._put(f, 0, 3, 3, B.MOB_SPAWNER, 4)
        # Windows of iron bars, and torches.
        for u in (-6, 6):
            for v in (-3, 1, 5, 9):
                f.fill(u, 4, v, u, 5, v, B.IRON_BARS)
            for v in (-1, 3, 7):
                self._put(f, u - 1 if u > 0 else u + 1, 5, v, B.TORCH, _wall_torch(f.facing(1 if u > 0 else 3)))
        self.portal = f.at(0, 3, 6)

    # Corridors.

    def _corridor(self, node, turn):
        other = _ahead(node, turn)
        first, last = HALF[self.rooms[node]] + 1, PITCH - HALF[self.rooms[other]] - 1
        f = self._frame(node, turn)
        f.fill(-2, 0, first, 2, 4, last, WORN)
        f.fill(-1, 1, first, 1, 3, last, B.AIR)
        rng = self.rng
        for v in range(first, last + 1):
            luck = rng.random()
            if luck < 0.08:
                side = rng.choice((-1, 1))
                self._put(f, side, 2, v, B.TORCH, _wall_torch(f.facing(1 if side > 0 else 3)))
            elif luck < 0.12:
                self._put(f, rng.choice((-1, 1)), rng.randint(2, 3), v, B.COBWEB)
            elif luck < 0.14:
                side = rng.choice((-1, 1))
                self._chest(f, side, 1, v, 1 if side > 0 else 3, LOOT)

    def holds(self, position):
        x, y, z = position
        return any(b[0] <= x <= b[3] and b[1] <= y <= b[4] and b[2] <= z <= b[5] for b in self.boxes)


def _ahead(node, turn):
    return node[0] + DIRECTIONS[turn][0], node[1] + DIRECTIONS[turn][1]


def _wall_torch(wall):
    """Return the state of a torch that hangs from the wall in a direction."""
    return (wall + 2) % 4 + 1


@lru_cache(maxsize=8)
def _strongholds(seed, era, kept):
    rng = seeded(0, 0, 408)
    angle, found = rng.uniform(0, 2 * math.pi), []
    for index in range(COUNT):
        turn = angle + index * 2 * math.pi / COUNT
        distance = rng.uniform(NEAREST, FARTHEST)
        # Away from the chunks that existed before them.
        for attempt in range(60):
            x, z = int(math.cos(turn) * distance), int(math.sin(turn) * distance)
            plan = seeded(index, attempt, 409)
            stronghold = Stronghold(x, plan.randint(14, 30), z, plan)
            if not kept or kept.isdisjoint(stronghold.chunks):
                found.append(stronghold)
                break
            turn += 0.1
    return tuple(found)


_latest = ()


def strongholds(kept=frozenset()):
    """Return the strongholds of the world. Those near ``kept`` chunks move a little."""
    global _latest
    _latest = _strongholds(terrain._seed, terrain.era, frozenset(kept))
    return _latest


def nearest(x, z, kept=frozenset()):
    """Return the center of the nearest portal to the End."""
    return min((s.portal for s in strongholds(kept)), key=lambda p: math.hypot(p[0] - x, p[2] - z), default=None)


def loot_of(position):
    """Return what a chest of a stronghold may hold, or None if it isn't one."""
    for stronghold in _latest:
        if position in stronghold.chests:
            return stronghold.chests[position]
    return None


def portal_inside(world, cell):
    """Return the 3x3 cells inside a ring of twelve frames with eyes that has ``cell`` in it, or []."""
    x, y, z = cell
    for cx in range(x - 2, x + 3):
        for cz in range(z - 2, z + 3):
            ring = [(cx + u, y, cz + v) for u in range(-2, 3) for v in range(-2, 3) if (abs(u) == 2) != (abs(v) == 2)]
            if cell in ring and all(world.state(c)[0] == B.END_PORTAL_FRAME and world.state(c)[1] & EYE for c in ring):
                return [(cx + u, y, cz + v) for u in (-1, 0, 1) for v in (-1, 0, 1)]
    return []
