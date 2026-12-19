"""Villages as they were before version 9 of the generator, for the ones that worlds already have."""

import numpy as np

from . import blocks, terrain
from .blueprint import PILLAR, Building, Frame
from .config import SEA_LEVEL
from .farming import RIPE, WET
from .shapes import DIRECTIONS, UPPER

REGION = 256
CHANCE = 0.6
# How far from its middle a village can reach.
SIZE = 64
B = blocks


class Materials(object):
    def __init__(self, floor, wall, corner, roof, stairs, road, slab):
        self.floor, self.wall, self.corner, self.roof = floor, wall, corner, roof
        # Without stairs the roofs are flat.
        self.stairs, self.road, self.slab = stairs, road, slab


PLAINS = Materials(B.COBBLESTONE, B.OAK_PLANKS, B.OAK_LOG, B.OAK_PLANKS, B.OAK_STAIRS, B.GRAVEL, B.STONE_SLAB)
DESERT = Materials(B.SANDSTONE, B.SANDSTONE, B.SANDSTONE, B.SANDSTONE, None, B.SANDSTONE, B.SANDSTONE_SLAB)

# Kind of building -> (width along the road, depth, how common, most of them).
KINDS = {'hut': (5, 5, 4, 9), 'house': (7, 6, 3, 6), 'farm': (7, 9, 3, 5), 'lamp': (1, 1, 2, 6),
         'library': (9, 7, 1, 1), 'smithy': (10, 7, 1, 1), 'church': (5, 5, 1, 1)}


def wall_torch(wall):
    """Return the state of a torch that hangs from the wall in a direction."""
    return (wall + 2) % 4 + 1


class Village(Building):
    def __init__(self, x, z, rng, desert):
        Building.__init__(self)
        self.x, self.z, self.rng = x, z, rng
        self.style = 'desert' if desert else 'plains'
        self.m = DESERT if desert else PLAINS
        # Heights of the ground around, by [z, x] from the corner.
        self.left, self.top = x - SIZE, z - SIZE
        zs, xs = np.mgrid[self.top:z + SIZE, self.left:x + SIZE]
        self.heights = terrain.heights(xs, zs)
        # (x0, z0, x1, z1) of what is taken.
        self.used = []
        # (job, place of the feet) of each villager, and the cells of chests.
        self.homes, self.chests = [], set()
        self.count = dict.fromkeys(KINDS, 0)
        self._well()
        roads = [(turn, rng.randint(12, 28)) for turn in range(4)]
        for turn, length in roads:
            self._road(turn, length)
        for turn, length in roads:
            for side in (1, 3):
                self._houses(turn, length, side)
        self.finish()

    def ground(self, x, z):
        return int(self.heights[z - self.top, x - self.left])

    def _free(self, x0, z0, x1, z1):
        return (abs(x0 - self.x) < SIZE - 1 and abs(x1 - self.x) < SIZE - 1 and abs(z0 - self.z) < SIZE - 1
                and abs(z1 - self.z) < SIZE - 1 and not any(
                    x0 <= b[2] and b[0] <= x1 and z0 <= b[3] and b[1] <= z1 for b in self.used))

    def _well(self):
        x, z, m = self.x, self.z, self.m
        y = self.ground(x, z)
        self.y = y
        self.used.append((x - 3, z - 3, x + 2, z + 2))
        self.fill((x - 3, y + 1, z - 3), (x + 2, y + 6, z + 2), B.AIR)
        self.fill((x - 3, y, z - 3), (x + 2, y, z + 2), m.road)
        self.fill((x - 3, y - 1, z - 3), (x + 2, y - 1, z + 2), PILLAR, B.COBBLESTONE)
        self.fill((x - 2, y - 4, z - 2), (x + 1, y + 1, z + 1), B.COBBLESTONE)
        self.fill((x - 1, y - 3, z - 1), (x, y, z), B.WATER)
        self.fill((x - 1, y + 1, z - 1), (x, y + 1, z), B.AIR)
        for cx in (x - 2, x + 1):
            for cz in (z - 2, z + 1):
                self.fill((cx, y + 2, cz), (cx, y + 3, cz), B.OAK_FENCE)
        self.fill((x - 2, y + 4, z - 2), (x + 1, y + 4, z + 1), B.COBBLESTONE)

    def _road(self, turn, length):
        frame = Frame(self, self.x, 0, self.z, turn)
        a, b = frame.at(-1, 0, 3), frame.at(1, 0, 3 + length)
        self.used.append((min(a[0], b[0]), min(a[2], b[2]), max(a[0], b[0]), max(a[2], b[2])))
        for v in range(3, 3 + length):
            for u in (-1, 0, 1):
                x, _, z = frame.at(u, 0, v)
                # The well is two blocks wide, so it isn't in the middle.
                if not (self.x - 3 <= x <= self.x + 2 and self.z - 3 <= z <= self.z + 2):
                    self._path(x, 0, z)

    def _path(self, x, _, z):
        """Put a cell of road on the ground, or a bridge over water."""
        y = self.ground(x, z)
        if y >= SEA_LEVEL:
            self.fill((x, y, z), (x, y, z), self.m.road)
            self.fill((x, y + 1, z), (x, y + 6, z), B.AIR)
        else:
            self.fill((x, SEA_LEVEL, z), (x, SEA_LEVEL, z), B.OAK_PLANKS)
            self.fill((x, SEA_LEVEL + 1, z), (x, SEA_LEVEL + 4, z), B.AIR)

    def _houses(self, turn, length, side):
        """Put buildings along one side of a road, with their doors to it."""
        rng, road = self.rng, Frame(self, self.x, 0, self.z, turn)
        v = rng.randint(4, 6)
        while v < length:
            kinds = [k for k, (_, _, weight, most) in KINDS.items() if self.count[k] < most]
            kind = rng.choices(kinds, [KINDS[k][2] for k in kinds])[0]
            width = KINDS[kind][0]
            if v + width > length + 2 or not self._place(road, v, side, kind):
                v += 2
                continue
            v += width + rng.randint(1, 3)

    def _place(self, road, v, side, kind):
        width, depth = KINDS[kind][:2]
        if side == 1:
            x, _, z = road.at(3, 0, v + width - 1)
        else:
            x, _, z = road.at(-3, 0, v)
        frame = Frame(self, x, 0, z, road.facing(side))
        corners = frame.at(-1, 0, -1), frame.at(width, 0, depth)
        box = tuple(min(p[a] for p in corners) for a in (0, 2)) + tuple(max(p[a] for p in corners) for a in (0, 2))
        if not self._free(*box):
            return False
        cells = [frame.at(u, 0, w) for u in range(width) for w in range(depth)]
        heights = sorted(self.ground(cx, cz) for cx, _, cz in cells)
        door = frame.at(width // 2, 0, -1)
        floor = heights[len(heights) // 2] + 1
        path = self.ground(door[0], door[2])
        if heights[0] < SEA_LEVEL or heights[-1] - heights[0] > 3 or abs(floor - 1 - path) > 1:
            return False
        self.used.append(box)
        self.count[kind] += 1
        frame.y = floor
        frame.fill(0, 0, 0, width - 1, 12, depth - 1, B.AIR)
        frame.fill(0, -1, 0, width - 1, -1, depth - 1, self.m.floor)
        frame.fill(0, -2, 0, width - 1, -2, depth - 1, PILLAR, B.COBBLESTONE)
        if kind != 'lamp':
            self._path(*door)
        home = getattr(self, '_cottage' if kind == 'house' else '_' + kind)(frame, width, depth)
        if home:
            job, (u, w) = home
            hx, hy, hz = frame.at(u, 0, w)
            self.homes.append((job, (hx, hy - 0.5, hz)))
        return True

    # The buildings, which return (job, place) of whoever lives there.

    def _walls(self, frame, width, depth, height):
        m = self.m
        frame.fill(0, 0, 0, width - 1, height - 1, depth - 1, m.wall)
        frame.fill(1, 0, 1, width - 2, height - 1, depth - 2, B.AIR)
        for u in (0, width - 1):
            for v in (0, depth - 1):
                frame.fill(u, 0, v, u, height - 1, v, m.corner)
        door = width // 2
        frame.fill(door, 0, 0, door, 0, 0, B.OAK_DOOR, frame.turn)
        frame.fill(door, 1, 0, door, 1, 0, B.OAK_DOOR, frame.turn | UPPER)
        for u, v in ((0, depth // 2), (width - 1, depth // 2), (door, depth - 1)):
            frame.fill(u, 1, v, u, 1, v, B.GLASS_PANE)
        frame.fill(door, 2, depth - 2, door, 2, depth - 2, B.TORCH, wall_torch(frame.turn))

    def _roof(self, frame, width, depth, height):
        """A roof that slopes down to the front and the back, or a flat one in the desert."""
        m = self.m
        if m.stairs is None:
            frame.fill(0, height, 0, width - 1, height, depth - 1, m.roof)
            return
        for k in range((depth + 1) // 2):
            front, back = k, depth - 1 - k
            if front == back:
                frame.fill(0, height + k, front, width - 1, height + k, front, m.roof)
                break
            frame.fill(0, height + k, front, width - 1, height + k, front, m.stairs, frame.turn)
            frame.fill(0, height + k, back, width - 1, height + k, back, m.stairs, frame.facing(2))
            for u in (0, width - 1):
                frame.fill(u, height + k, front + 1, u, height + k, back - 1, m.wall)

    def _hut(self, frame, width, depth):
        self._walls(frame, width, depth, 3)
        frame.fill(0, 3, 0, width - 1, 3, depth - 1, self.m.roof)
        return 'farmer', (2, 2)

    def _cottage(self, frame, width, depth):
        self._walls(frame, width, depth, 3)
        self._roof(frame, width, depth, 3)
        frame.fill(1, 0, depth - 2, 1, 0, depth - 2, B.OAK_FENCE)
        frame.fill(1, 1, depth - 2, 1, 1, depth - 2, B.WOODEN_PLATE)
        return self.rng.choice(('farmer', 'butcher')), (width // 2, 2)

    def _library(self, frame, width, depth):
        self._walls(frame, width, depth, 4)
        self._roof(frame, width, depth, 4)
        frame.fill(1, 0, depth - 2, width - 2, 1, depth - 2, B.BOOKSHELF)
        frame.fill(width // 2, 1, depth - 2, width // 2, 1, depth - 2, B.AIR)
        frame.fill(1, 0, 1, 1, 0, 1, B.CRAFTING_TABLE)
        return 'librarian', (width // 2, 2)

    def _smithy(self, frame, width, depth):
        m = self.m
        frame.fill(0, 0, 0, width - 1, 2, depth - 1, B.COBBLESTONE)
        frame.fill(1, 0, 0, width - 2, 2, depth - 2, B.AIR)
        frame.fill(0, 3, 0, width - 1, 3, depth - 1, m.slab)
        frame.fill(width - 3, -1, depth - 3, width - 2, -1, depth - 2, B.LAVA)
        frame.fill(width - 3, 0, depth - 4, width - 2, 0, depth - 4, B.IRON_BARS)
        frame.fill(width - 4, 0, depth - 3, width - 4, 0, depth - 2, B.IRON_BARS)
        frame.fill(1, 0, depth - 2, 2, 0, depth - 2, B.FURNACE, frame.turn)
        frame.fill(4, 0, depth - 2, 4, 0, depth - 2, B.CHEST, frame.turn)
        self.chests.add(frame.at(4, 0, depth - 2))
        return 'smith', (width // 2, 1)

    def _church(self, frame, width, depth):
        m, height = self.m, 12
        frame.fill(0, 0, 0, width - 1, height - 1, depth - 1, m.floor)
        frame.fill(1, 0, 1, width - 2, height - 2, depth - 2, B.AIR)
        door = width // 2
        frame.fill(door, 0, 0, door, 0, 0, B.OAK_DOOR, frame.turn)
        frame.fill(door, 1, 0, door, 1, 0, B.OAK_DOOR, frame.turn | UPPER)
        for y in (2, 8):
            for u, v in ((0, depth // 2), (width - 1, depth // 2), (door, depth - 1), (door, 0)):
                if (y, v) != (2, 0):
                    frame.fill(u, y, v, u, y, v, B.GLASS_PANE)
        frame.fill(door, 0, depth - 2, door, height - 1, depth - 2, B.LADDER, frame.facing(2))
        for u in (0, width - 1):
            for v in (0, depth - 1):
                frame.fill(u, height, v, u, height, v, B.TORCH)
        frame.fill(door, 3, 1, door, 3, 1, B.TORCH, wall_torch(frame.facing(2)))
        return 'cleric', (door, 1)

    def _farm(self, frame, width, depth):
        frame.fill(0, -1, 0, width - 1, -1, depth - 1, B.OAK_LOG)
        frame.fill(1, -1, 1, width - 2, -1, depth - 2, B.FARMLAND, WET)
        frame.fill(width // 2, -1, 1, width // 2, -1, depth - 2, B.WATER)
        for u in range(1, width - 1):
            for v in range(1, depth - 1):
                if u != width // 2:
                    frame.fill(u, 0, v, u, 0, v, B.WHEAT_CROP, self.rng.randint(2, RIPE))
        return 'farmer', (1, depth // 2)

    def _lamp(self, frame, width, depth):
        frame.fill(0, -1, 0, 0, -1, 0, self.m.road)
        frame.fill(0, 0, 0, 0, 2, 0, B.OAK_FENCE)
        frame.fill(0, 3, 0, 0, 3, 0, B.BLACK_WOOL)
        for turn in range(4):
            x, y, z = frame.at(0, 3, 0)
            dx, dz = DIRECTIONS[turn]
            self.fill((x + dx, y, z + dz), (x + dx, y, z + dz), B.TORCH, wall_torch((turn + 2) % 4))
        return None

    def holds(self, position):
        x, y, z = position
        return abs(x - self.x) < SIZE and abs(z - self.z) < SIZE and abs(y - self.y) < 20

