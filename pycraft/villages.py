"""Villages: streets that branch from a square with a well, lined with houses,
workshops, farms and gardens, on plains, forests and deserts.

Old worlds keep the villages they already have, from ``villages_old``.
"""

import numpy as np

from . import blocks, terrain
from .blueprint import PILLAR, Building, Frame
from .config import SEA_LEVEL
from .farming import RIPE, WET
from .shapes import DIRECTIONS, HEAD, UPPER

REGION = 256
CHANCE = 0.6
# How far from its middle a village can reach.
SIZE = 72
B = blocks

# Where villages grow, and the land their streets and houses may stand on.
GROUNDS = (terrain.PLAINS, terrain.DESERT)
LANDS = (terrain.PLAINS, terrain.DESERT, terrain.FOREST, terrain.BIRCH_FOREST)
# Half the width of the square around the well.
SQUARE = 4


class Materials(object):
    def __init__(self, floor, base, wall, corner, roof, stairs, slab, road, stone, stone_stairs, stone_slab, yard):
        self.floor, self.base, self.wall, self.corner = floor, base, wall, corner
        # Without stairs the roofs are flat, with a low wall around them.
        self.roof, self.stairs, self.slab, self.road = roof, stairs, slab, road
        self.stone, self.stone_stairs, self.stone_slab, self.yard = stone, stone_stairs, stone_slab, yard


PLAINS = Materials(B.OAK_PLANKS, B.COBBLESTONE, B.OAK_PLANKS, B.OAK_LOG, B.OAK_PLANKS, B.OAK_STAIRS, B.OAK_SLAB,
                   B.GRAVEL, B.COBBLESTONE, B.COBBLESTONE_STAIRS, B.COBBLESTONE_SLAB, B.GRASS)
DESERT = Materials(B.SANDSTONE, B.SANDSTONE, B.SANDSTONE, B.SANDSTONE, B.SANDSTONE, None, B.SANDSTONE_SLAB,
                   B.SANDSTONE, B.SANDSTONE, None, B.SANDSTONE_SLAB, B.SAND)

# Kind of building -> (width along the street, depth, how common, most of them).
KINDS = {'cottage': (5, 6, 6, 10), 'house': (9, 7, 3, 5), 'farm': (7, 9, 3, 4), 'big_farm': (13, 9, 2, 2),
         'library': (9, 7, 1, 1), 'smithy': (9, 8, 1, 1), 'church': (7, 11, 1, 1), 'butcher': (9, 9, 1, 1),
         'stall': (3, 3, 2, 3), 'garden': (5, 5, 2, 3)}
# Tried first, so that most villages have them.
WANTED = ('church', 'farm', 'smithy', 'big_farm', 'library', 'butcher', 'farm')
# Colors of the awnings of stalls.
AWNINGS = (B.RED_WOOL, B.YELLOW_WOOL, B.LIGHT_BLUE_WOOL, B.LIME_WOOL, B.ORANGE_WOOL, B.WHITE_WOOL)


def wall_torch(wall):
    """Return the state of a torch that hangs from the wall in a direction."""
    return (wall + 2) % 4 + 1


class Village(Building):
    def __init__(self, x, z, rng, desert):
        Building.__init__(self)
        self.x, self.z, self.rng = x, z, rng
        self.style = 'desert' if desert else 'plains'
        self.m = DESERT if desert else PLAINS
        # Heights and biomes of the ground around, by [z, x] from the corner; biomes every 4 blocks.
        self.left, self.top = x - SIZE, z - SIZE
        zs, xs = np.mgrid[self.top:z + SIZE, self.left:x + SIZE]
        self.heights = terrain.heights(xs, zs)
        self.biomes = terrain.biomes(xs[::4, ::4].ravel(), zs[::4, ::4].ravel()).reshape(xs[::4, ::4].shape)
        # (x0, z0, x1, z1) of what is taken.
        self.used = []
        # (job, place of the feet) of each villager, and the cells of chests.
        self.homes, self.chests = [], set()
        # (kind, the cell in front of its door, the direction it faces from there) of each building.
        self.plots = []
        self.count = dict.fromkeys(KINDS, 0)
        self.wanted = list(WANTED)
        self._square()
        # (frame, first step, length) of each street, and its heights.
        self.streets, self.street_heights = [], {}
        for turn in range(4):
            if rng.random() < 0.85 or turn < 2:
                self._street(Frame(self, x, 0, z, turn), SQUARE + 1, rng.randint(20, 40), self.y, branches=True)
        plots = [(street, side) for street in self.streets for side in (1, 3)]
        rng.shuffle(plots)
        for street, side in plots:
            self._houses(street, side)
        for street in self.streets:
            self._lamps(street)
        self.finish()

    # ------------------------------------------------------------------
    # The ground
    # ------------------------------------------------------------------

    def ground(self, x, z):
        return int(self.heights[z - self.top, x - self.left])

    def land(self, x, z):
        """Return whether a village may stand on a column."""
        return int(self.biomes[(z - self.top) // 4, (x - self.left) // 4]) in LANDS

    def _inside(self, x, z):
        return abs(x - self.x) < SIZE - 1 and abs(z - self.z) < SIZE - 1

    def _free(self, x0, z0, x1, z1):
        return (self._inside(x0, z0) and self._inside(x1, z1) and not any(
            x0 <= b[2] and b[0] <= x1 and z0 <= b[3] and b[1] <= z1 for b in self.used))

    def _take(self, a, b):
        box = min(a[0], b[0]), min(a[2], b[2]), max(a[0], b[0]), max(a[2], b[2])
        if not self._free(*box):
            return False
        self.used.append(box)
        return True

    # ------------------------------------------------------------------
    # The square and the streets
    # ------------------------------------------------------------------

    def _square(self):
        x, z, m = self.x, self.z, self.m
        y = self.y = self.ground(x, z)
        self.used.append((x - SQUARE, z - SQUARE, x + SQUARE, z + SQUARE))
        corners = [(cx, cz) for cx in (x - SQUARE, x + SQUARE) for cz in (z - SQUARE, z + SQUARE)]
        for cx in range(x - SQUARE, x + SQUARE + 1):
            for cz in range(z - SQUARE, z + SQUARE + 1):
                if max(abs(cx - x), abs(cz - z)) > 2 and (cx, cz) not in corners:
                    self._path(cx, cz, y)
        # A round well, three blocks of water wide, with a roof on four posts.
        self.fill((x - 2, y - 4, z - 2), (x + 2, y, z + 2), m.stone)
        self.fill((x - 2, y - 5, z - 2), (x + 2, y - 5, z + 2), PILLAR, m.stone)
        self.fill((x - 1, y - 3, z - 1), (x + 1, y, z + 1), B.WATER)
        self.fill((x - 2, y + 1, z - 2), (x + 2, y + 1, z + 2), m.stone_slab)
        self.fill((x - 1, y + 1, z - 1), (x + 1, y + 1, z + 1), B.AIR)
        for cx in (x - 2, x + 2):
            for cz in (z - 2, z + 2):
                self.fill((cx, y + 1, cz), (cx, y + 1, cz), m.stone)
                self.fill((cx, y + 2, cz), (cx, y + 3, cz), B.OAK_FENCE)
        self.fill((x - 2, y + 4, z - 2), (x + 2, y + 4, z + 2), m.slab)
        self.fill((x - 1, y + 4, z - 1), (x + 1, y + 4, z + 1), m.roof)
        # Lamps at the corners of the square.
        for cx, cz in corners:
            ground = self.ground(cx, cz)
            self._lamp_post(cx, y if abs(ground - y) <= 1 or ground < SEA_LEVEL else ground, cz)

    def _path(self, x, z, y=None, exact=False):
        """Put a cell of road on the ground, or a bridge over water."""
        ground = self.ground(x, z)
        if ground >= SEA_LEVEL:
            y = ground if y is None or abs(y - ground) > (2 if exact else 1) else y
            self.fill((x, y, z), (x, y, z), self.m.road)
            self.fill((x, y - 1, z), (x, y - 1, z), PILLAR, B.DIRT if self.m is PLAINS else B.SANDSTONE)
            self.fill((x, y + 1, z), (x, y + 6, z), B.AIR)
        else:
            self.fill((x, SEA_LEVEL, z), (x, SEA_LEVEL, z), B.OAK_PLANKS)
            self.fill((x, SEA_LEVEL + 1, z), (x, SEA_LEVEL + 4, z), B.AIR)

    def _trace(self, frame, start, length, height):
        """Return the heights of a street, which climbs a block at a step at most, cutting into the ground
        or raised over it a little; it stops at steep slopes, much water and out of the village's lands."""
        heights, wet = [], 0
        for v in range(start, start + length):
            x, _, z = frame.at(0, 0, v)
            if not self._inside(x, z) or not self.land(x, z):
                break
            ground = self.ground(x, z)
            if ground < SEA_LEVEL:
                wet += 1
                if wet > 4:
                    break
                heights.append(SEA_LEVEL)
                continue
            wet = 0
            step = max(-1, min(1, ground - height))
            if abs(ground - (height + step)) > 2:
                break
            height += step
            heights.append(height)
        # Not ending on a bridge.
        return heights[:len(heights) - wet]

    def _street(self, frame, start, length, height, branches=False):
        heights = self._trace(frame, start, length, height)
        # Streets don't cross what is already there.
        while len(heights) >= 6 and not self._take(frame.at(-1, 0, start), frame.at(1, 0, start + len(heights) - 1)):
            heights = heights[:-3]
        if len(heights) < 6:
            return
        length = len(heights)
        for v, y in zip(range(start, start + length), heights):
            for u in (-1, 0, 1):
                x, _, z = frame.at(u, 0, v)
                self._path(x, z, y, exact=True)
        self.street_heights[(frame.x, frame.z, frame.turn)] = heights
        self.streets.append((frame, start, length))
        if not branches:
            return
        # Side streets, from both sides now and then.
        v = start + self.rng.randint(8, 12)
        while v < start + length - 4:
            if self.rng.random() < 0.6:
                side = self.rng.choice((1, 3))
                x, _, z = frame.at(0, 0, v)
                self._street(Frame(self, x, 0, z, frame.facing(side)), 2, self.rng.randint(10, 24),
                             heights[v - start])
                v += self.rng.randint(12, 16)
            else:
                v += 4

    def _houses(self, street, side):
        """Put buildings along one side of a street, with their doors to it."""
        frame, start, length = street
        rng = self.rng
        v = start + rng.randint(0, 2)
        while v < start + length:
            room = start + length + 1 - v
            kind = self._choose(room)
            if kind is None:
                break
            if not self._place(street, v, side, kind):
                v += 2
                continue
            v += KINDS[kind][0] + rng.randint(1, 2)

    def _choose(self, room):
        """Pick a kind of building that fits, among the wanted ones first."""
        for kind in self.wanted:
            if KINDS[kind][0] <= room and self.rng.random() < 0.7:
                return kind
        kinds = [k for k, (width, _, _, most) in KINDS.items() if self.count[k] < most and width <= room]
        if not kinds:
            return None
        return self.rng.choices(kinds, [KINDS[k][2] for k in kinds])[0]

    def _height(self, street, v):
        """Return the height of a street at a step."""
        frame, start, length = street
        heights = self.street_heights[(frame.x, frame.z, frame.turn)]
        return heights[max(0, min(length - 1, v - start))]

    def _place(self, street, v, side, kind):
        width, depth = KINDS[kind][:2]
        street_height = self._height(street, v + width // 2 if side == 3 else v + width - 1 - width // 2)
        street = street[0]
        if side == 1:
            x, _, z = street.at(3, 0, v + width - 1)
        else:
            x, _, z = street.at(-3, 0, v)
        frame = Frame(self, x, 0, z, street.facing(side))
        corners = frame.at(-1, 0, -1), frame.at(width, 0, depth)
        box = tuple(min(p[a] for p in corners) for a in (0, 2)) + tuple(max(p[a] for p in corners) for a in (0, 2))
        if not self._free(*box):
            return False
        cells = [frame.at(u, 0, w) for u in range(width) for w in range(depth)]
        if not all(self.land(cx, cz) for cx, _, cz in cells[::3]):
            return False
        heights = sorted(self.ground(cx, cz) for cx, _, cz in cells)
        door = frame.at(width // 2, 0, -1)
        # Level with the street, or a step above or below it, on foundations or cut into a slope.
        floor = max(street_height, min(street_height + 2, heights[len(heights) // 2] + 1))
        if heights[0] < SEA_LEVEL or floor - 1 - heights[0] > 4 or heights[-1] - (floor - 1) > 3:
            return False
        self.used.append(box)
        self.count[kind] += 1
        if kind in self.wanted:
            self.wanted.remove(kind)
        frame.y = floor
        self.plots.append((kind, frame.at(width // 2, -1, -1), frame.turn))
        frame.fill(0, 0, 0, width - 1, 14, depth - 1, B.AIR)
        frame.fill(0, -1, 0, width - 1, -1, depth - 1, self.m.floor)
        frame.fill(0, -2, 0, width - 1, -2, depth - 1, PILLAR, self.m.base)
        self._path(door[0], door[2], floor - 1, exact=True)
        for job, (u, w) in getattr(self, '_' + kind)(frame, width, depth):
            hx, hy, hz = frame.at(u, 0, w)
            self.homes.append((job, (hx, hy - 0.5, hz)))
        return True

    def _lamps(self, street):
        """Put lamp posts beside a street, now on one side, now on the other."""
        frame, start, length = street
        for k, v in enumerate(range(start + 3, start + length, 9)):
            u = 2 if k % 2 else -2
            x, _, z = frame.at(u, 0, v)
            height = self._height(street, v)
            if self.ground(x, z) >= SEA_LEVEL and abs(self.ground(x, z) - height) <= 2 and self._take(
                    (x, 0, z), (x, 0, z)):
                self._lamp_post(x, height, z)

    def _lamp_post(self, x, y, z):
        self.fill((x, y, z), (x, y, z), self.m.stone)
        self.fill((x, y - 1, z), (x, y - 1, z), PILLAR, self.m.stone)
        self.fill((x, y + 1, z), (x, y + 2, z), B.OAK_FENCE)
        self.fill((x, y + 3, z), (x, y + 3, z), B.GLOWSTONE if self.m is DESERT else B.BLACK_WOOL)
        if self.m is PLAINS:
            for turn in range(4):
                dx, dz = DIRECTIONS[turn]
                self.fill((x + dx, y + 3, z + dz), (x + dx, y + 3, z + dz), B.TORCH, wall_torch((turn + 2) % 4))

    # ------------------------------------------------------------------
    # Parts of buildings
    # ------------------------------------------------------------------

    def _shell(self, frame, u0, v0, u1, v1, height, wall=None, base=True):
        """Walls around a room, on a row of stone, with posts at the corners."""
        m = self.m
        wall = wall or m.wall
        frame.fill(u0, 0, v0, u1, height - 1, v1, wall)
        if base:
            frame.fill(u0, 0, v0, u1, 0, v1, m.base)
        frame.fill(u0 + 1, 0, v0 + 1, u1 - 1, height - 1, v1 - 1, B.AIR)
        if wall == m.wall:
            for u in (u0, u1):
                for v in (v0, v1):
                    frame.fill(u, 0, v, u, height - 1, v, m.corner)

    @staticmethod
    def _door(frame, u, v=0):
        frame.fill(u, 0, v, u, 0, v, B.OAK_DOOR, frame.turn)
        frame.fill(u, 1, v, u, 1, v, B.OAK_DOOR, frame.turn | UPPER)

    @staticmethod
    def _windows(frame, *cells, tall=False):
        for u, v in cells:
            frame.fill(u, 1, v, u, 2 if tall else 1, v, B.GLASS_PANE)

    @staticmethod
    def _bed(frame, u, v, toward=0):
        """A bed with its foot at a cell and its head beyond, in a direction measured from ``v``."""
        turn = frame.facing(toward)
        x, y, z = frame.at(u, 0, v)
        dx, dz = DIRECTIONS[turn]
        frame.building.fill((x, y, z), (x, y, z), B.RED_BED, turn)
        frame.building.fill((x + dx, y, z + dz), (x + dx, y, z + dz), B.RED_BED, turn | HEAD)

    @staticmethod
    def _table(frame, u, v):
        frame.fill(u, 0, v, u, 0, v, B.OAK_FENCE)
        frame.fill(u, 1, v, u, 1, v, B.WOODEN_PLATE)

    @staticmethod
    def _torch(frame, u, y, v, wall):
        """A torch on the wall in a direction measured from ``v``."""
        frame.fill(u, y, v, u, y, v, B.TORCH, wall_torch(frame.facing(wall)))

    def _roof(self, frame, u0, v0, u1, v1, y, along_v=False, stairs=None, fill=None):
        """A roof from both long sides up to a ridge, with eaves on the gables; flat in the desert."""
        m = self.m
        stairs = stairs if stairs is not None else m.stairs
        fill = fill or m.wall
        if stairs is None:
            frame.fill(u0, y, v0, u1, y, v1, m.roof)
            frame.fill(u0, y + 1, v0, u1, y + 1, v1, m.slab)
            frame.fill(u0 + 1, y + 1, v0 + 1, u1 - 1, y + 1, v1 - 1, B.AIR)
            return
        if along_v:
            # Slopes to the left and right; the gables are at the front and the back.
            span, low = u1 - u0 + 1, u0
            for k in range((span + 1) // 2):
                a, b = low + k, u1 - k
                if a == b:
                    frame.fill(a, y + k, v0 - 1, a, y + k, v1 + 1, m.slab)
                    break
                frame.fill(a, y + k, v0 - 1, a, y + k, v1 + 1, stairs, frame.facing(1))
                frame.fill(b, y + k, v0 - 1, b, y + k, v1 + 1, stairs, frame.facing(3))
                if b - a > 1:
                    for v in (v0, v1):
                        frame.fill(a + 1, y + k, v, b - 1, y + k, v, fill)
            return
        span = v1 - v0 + 1
        for k in range((span + 1) // 2):
            a, b = v0 + k, v1 - k
            if a == b:
                frame.fill(u0 - 1, y + k, a, u1 + 1, y + k, a, m.slab)
                break
            frame.fill(u0 - 1, y + k, a, u1 + 1, y + k, a, stairs, frame.turn)
            frame.fill(u0 - 1, y + k, b, u1 + 1, y + k, b, stairs, frame.facing(2))
            if b - a > 1:
                for u in (u0, u1):
                    frame.fill(u, y + k, a + 1, u, y + k, b - 1, fill)

    def _ground_cover(self, frame, u0, v0, u1, v1):
        frame.fill(u0, -1, v0, u1, -1, v1, self.m.yard)

    # ------------------------------------------------------------------
    # The buildings, which return the (job, place) of whoever lives there
    # ------------------------------------------------------------------

    def _cottage(self, frame, width, depth):
        self._shell(frame, 0, 0, width - 1, depth - 1, 3)
        self._door(frame, 2)
        self._windows(frame, (0, 2), (width - 1, 2), (0, 3), (width - 1, 3))
        self._bed(frame, 1, 3)
        frame.fill(3, 0, 4, 3, 0, 4, B.CRAFTING_TABLE)
        self._torch(frame, 2, 2, 4, 0)
        self._roof(frame, 0, 0, width - 1, depth - 1, 3)
        return [(self.rng.choice(('farmer', 'farmer', 'butcher')), (2, 2))]

    def _house(self, frame, width, depth):
        self._shell(frame, 0, 0, width - 1, depth - 1, 4)
        self._door(frame, 4)
        self._windows(frame, (2, 0), (6, 0), (0, 2), (0, 4), (8, 2), (8, 4), (2, 6), (6, 6))
        self._bed(frame, 1, 4)
        self._bed(frame, 7, 4)
        self._table(frame, 4, 4)
        frame.fill(7, 0, 1, 7, 0, 1, B.CRAFTING_TABLE)
        frame.fill(1, 0, 1, 1, 1, 1, B.BOOKSHELF)
        self._torch(frame, 4, 2, 5, 0)
        self._torch(frame, 2, 2, 1, 2)
        self._roof(frame, 0, 0, width - 1, depth - 1, 4)
        # A chimney through the roof.
        top = 4 + (depth + 1) // 2 + 1
        frame.fill(6, 4, depth - 1, 6, top, depth - 1, self.m.stone)
        return [('farmer', (3, 2)), (self.rng.choice(('farmer', 'butcher')), (5, 2))]

    def _library(self, frame, width, depth):
        self._shell(frame, 0, 0, width - 1, depth - 1, 5)
        self._door(frame, 4)
        self._windows(frame, (2, 0), (6, 0), (0, 2), (0, 4), (8, 2), (8, 4), tall=True)
        frame.fill(1, 0, depth - 2, width - 2, 2, depth - 2, B.BOOKSHELF)
        frame.fill(4, 0, depth - 2, 4, 2, depth - 2, B.AIR)
        frame.fill(4, 0, depth - 2, 4, 0, depth - 2, B.CRAFTING_TABLE)
        self._torch(frame, 4, 3, depth - 2, 0)
        self._table(frame, 2, 2)
        self._table(frame, 6, 2)
        self._torch(frame, 1, 3, 3, 3)
        self._torch(frame, 7, 3, 3, 1)
        self._roof(frame, 0, 0, width - 1, depth - 1, 5)
        return [('librarian', (4, 3))]

    def _smithy(self, frame, width, depth):
        m = self.m
        # A closed room on the left, an open forge on the right.
        frame.fill(0, -1, 0, width - 1, -1, depth - 1, m.stone)
        self._shell(frame, 0, 0, width - 1, depth - 1, 4, wall=m.stone)
        frame.fill(5, 0, 0, 7, 3, 0, B.AIR)
        frame.fill(5, 3, 0, 7, 3, 0, B.OAK_LOG)
        frame.fill(4, 0, 0, 4, 3, depth - 1, m.stone)
        frame.fill(4, 0, 4, 4, 1, 4, B.AIR)
        self._door(frame, 2)
        self._windows(frame, (0, 3), (0, 5), (2, depth - 1), (width - 1, 3))
        frame.fill(6, -1, 5, 7, -1, 6, B.LAVA)
        frame.fill(5, 0, 5, 5, 0, 6, B.IRON_BARS)
        frame.fill(6, 0, 4, 7, 0, 4, B.IRON_BARS)
        frame.fill(7, 0, 1, 7, 0, 2, B.FURNACE, frame.facing(1))
        frame.fill(1, 0, depth - 2, 1, 0, depth - 2, B.CHEST, frame.turn)
        self.chests.add(frame.at(1, 0, depth - 2))
        frame.fill(3, 0, depth - 2, 3, 0, depth - 2, B.CRAFTING_TABLE)
        self._torch(frame, 2, 2, depth - 2, 0)
        self._torch(frame, 7, 2, 3, 1)
        frame.fill(0, 4, 0, width - 1, 4, depth - 1, m.stone_slab)
        return [('smith', (6, 2))]

    def _church(self, frame, width, depth):
        m = self.m
        nave, tower = 7, 14
        self._shell(frame, 0, 0, width - 1, nave, 6, wall=m.stone)
        self._roof(frame, 0, 0, width - 1, nave, 6, along_v=True, stairs=m.stone_stairs, fill=m.stone)
        self._shell(frame, 1, nave, width - 2, depth - 1, tower, wall=m.stone)
        frame.fill(3, 0, nave, 3, 2, nave, B.AIR)
        self._door(frame, 3)
        for v in (2, 4, 6):
            for u in (0, width - 1):
                frame.fill(u, 2, v, u, 3, v, B.GLASS_PANE)
        for u in (1, 5):
            frame.fill(u, 2, 0, u, 3, 0, B.GLASS_PANE)
        # Pews facing the altar.
        for v in (2, 4):
            frame.fill(1, 0, v, 2, 0, v, B.OAK_STAIRS, frame.facing(2))
            frame.fill(4, 0, v, 5, 0, v, B.OAK_STAIRS, frame.facing(2))
        frame.fill(2, 0, 6, 4, 0, 6, B.STONE_BRICKS if m is PLAINS else B.SANDSTONE)
        frame.fill(2, 1, 6, 2, 1, 6, B.TORCH)
        frame.fill(4, 1, 6, 4, 1, 6, B.TORCH)
        frame.fill(3, 0, 6, 3, 0, 6, B.AIR)
        # The bell tower: a ladder up to a floor with windows all around.
        frame.fill(3, 0, depth - 2, 3, tower - 2, depth - 2, B.LADDER, frame.facing(2))
        frame.fill(2, tower - 3, nave + 1, 4, tower - 3, depth - 2, m.stone)
        frame.fill(3, tower - 3, depth - 2, 3, tower - 3, depth - 2, B.LADDER, frame.facing(2))
        for u, v in ((1, nave + 2), (width - 2, nave + 2), (3, depth - 1)):
            frame.fill(u, tower - 2, v, u, tower - 1, v, B.GLASS_PANE)
        for u in (1, width - 2):
            for v in (nave, depth - 1):
                frame.fill(u, tower, v, u, tower, v, B.TORCH)
        frame.fill(2, tower - 1, nave + 1, 2, tower - 1, nave + 1, B.TORCH, wall_torch(frame.facing(3)))
        return [('cleric', (3, 3))]

    def _butcher(self, frame, width, depth):
        m = self.m
        # A shop with a counter, and a yard with a fence beside it.
        self._shell(frame, 0, 0, 4, 5, 3)
        self._door(frame, 2)
        self._windows(frame, (0, 2), (2, 5))
        frame.fill(1, 0, 3, 2, 0, 3, m.stone_slab)
        frame.fill(1, 0, 4, 1, 0, 4, B.FURNACE, frame.facing(3))
        self._torch(frame, 3, 2, 4, 1)
        self._roof(frame, 0, 0, 4, 5, 3)
        self._ground_cover(frame, 5, 0, width - 1, depth - 1)
        self._ground_cover(frame, 0, 6, 4, depth - 1)
        # The yard wraps around the back of the shop.
        frame.fill(5, 0, 0, width - 1, 0, 0, B.OAK_FENCE)
        frame.fill(width - 1, 0, 0, width - 1, 0, depth - 1, B.OAK_FENCE)
        frame.fill(0, 0, depth - 1, width - 1, 0, depth - 1, B.OAK_FENCE)
        frame.fill(0, 0, 6, 0, 0, depth - 1, B.OAK_FENCE)
        frame.fill(6, 0, 0, 6, 0, 0, B.OAK_FENCE_GATE, frame.turn)
        return [('butcher', (2, 4))]

    def _farm(self, frame, width, depth, plots=1):
        for k in range(plots):
            left = k * 6
            frame.fill(left, -1, 0, left + 6, -1, depth - 1, B.OAK_LOG)
            frame.fill(left + 1, -1, 1, left + 5, -1, depth - 2, B.FARMLAND, WET)
            frame.fill(left + 3, -1, 1, left + 3, -1, depth - 2, B.WATER)
            for u in range(left + 1, left + 6):
                if u != left + 3:
                    for v in range(1, depth - 1):
                        frame.fill(u, 0, v, u, 0, v, B.WHEAT_CROP, self.rng.randint(1, RIPE))
        return [('farmer', (0, depth // 2))]

    def _big_farm(self, frame, width, depth):
        homes = self._farm(frame, width, depth, plots=2)
        frame.fill(6, 0, 0, 6, 0, 0, B.TORCH)
        frame.fill(6, 0, depth - 1, 6, 0, depth - 1, B.TORCH)
        return homes

    def _stall(self, frame, width, depth):
        m = self.m
        frame.fill(0, -1, 0, width - 1, -1, depth - 1, m.road)
        for u in (0, width - 1):
            for v in (0, depth - 1):
                frame.fill(u, 0, v, u, 1, v, B.OAK_FENCE)
        frame.fill(0, 2, 0, width - 1, 2, depth - 1, self.rng.choice(AWNINGS))
        frame.fill(1, 0, depth - 1, 1, 0, depth - 1, B.CRAFTING_TABLE)
        frame.fill(1, 0, 1, 1, 0, 1, m.slab)
        return []

    def _garden(self, frame, width, depth):
        m = self.m
        self._ground_cover(frame, 0, 0, width - 1, depth - 1)
        frame.fill(0, 0, 0, width - 1, 0, depth - 1, B.OAK_FENCE)
        frame.fill(1, 0, 1, width - 2, 0, depth - 2, B.AIR)
        frame.fill(width // 2, 0, 0, width // 2, 0, 0, B.OAK_FENCE_GATE, frame.turn)
        for u in range(1, width - 1):
            for v in range(1, depth - 1):
                if m is DESERT:
                    if (u + v) % 2 == 0:
                        frame.fill(u, 0, v, u, 0, v, B.CACTUS if (u, v) == (2, 2) else B.DEAD_BUSH)
                elif self.rng.random() < 0.8:
                    frame.fill(u, 0, v, u, 0, v, self.rng.choice((B.POPPY, B.DANDELION, B.TALL_GRASS)))
        return []

    def holds(self, position):
        x, y, z = position
        return abs(x - self.x) < SIZE and abs(z - self.z) < SIZE and abs(y - self.y) < 20
