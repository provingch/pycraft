"""Buildings made by the world generator: fortresses in the Nether and dungeons.

Each chunk draws its part of a building from a plan that depends only on the
seed, so chunks can appear in any order.
"""

import random
from functools import lru_cache

import numpy as np

from . import blocks, items, terrain
from .config import CHEST_SLOTS, NETHER, WORLD_HEIGHT
from .shapes import DIRECTIONS

# Monsters of a spawner, by its state.
SPAWNER_KINDS = ('zombie', 'skeleton', 'spider', 'blaze')

# Blocks from one possible fortress to the next, and how many exist.
REGION = 256
FORTRESS_CHANCE = 0.5
# Its rooms are in a grid, this far apart, up to some steps from the middle.
PITCH, REACH = 24, 3
# Distance from the center of each kind of room to its border.
HALF = {'crossing': 3, 'hall': 3, 'store': 3, 'garden': 6, 'throne': 5}

# What chests may hold: (item, fewest, most, how common).
FORTRESS_LOOT = (
    (items.DIAMOND, 1, 3, 5), (items.IRON_INGOT, 1, 5, 5), (items.GOLD_INGOT, 1, 3, 15), (items.GOLDEN_SWORD, 1, 1, 5),
    (items.FLINT_AND_STEEL, 1, 1, 5), (items.NETHER_WART, 3, 7, 5), (items.GOLD_NUGGET, 2, 8, 6),
)
DUNGEON_LOOT = (
    (items.IRON_INGOT, 1, 4, 10), (items.BREAD, 1, 2, 10), (items.WHEAT, 1, 4, 10), (items.GUNPOWDER, 1, 4, 10),
    (items.STRING, 1, 4, 10), (items.BUCKET, 1, 1, 10), (items.REDSTONE, 1, 4, 10), (items.COCOA_BEANS, 1, 2, 8),
    (items.GOLDEN_APPLE, 1, 1, 1), (items.BOOK, 1, 2, 4),
)

BRICKS, FENCE, STAIRS = blocks.NETHER_BRICKS, blocks.NETHER_BRICK_FENCE, blocks.NETHER_BRICK_STAIRS
# Instead of a block: bricks from a height down to the ground.
PILLAR = -1


def _random(*values):
    return random.Random(int(terrain.hashes(*values)))


def loot(dimension, position):
    """Return the slots of a chest that nobody has opened."""
    x, y, z = position
    rng = _random(x, y, z, 405)
    table = FORTRESS_LOOT if dimension == NETHER else DUNGEON_LOOT
    slots = [None] * CHEST_SLOTS
    for _ in range(rng.randint(2, 5) if dimension == NETHER else 8):
        item_id, fewest, most, _ = rng.choices(table, [entry[3] for entry in table])[0]
        slots[rng.randrange(CHEST_SLOTS)] = items.make_stack(item_id, rng.randint(fewest, most))
    return slots


# ----------------------------------------------------------------------
# Fortresses
# ----------------------------------------------------------------------

class Fortress(object):
    """The plan of a fortress, as a list of boxes to fill."""

    def __init__(self, x, y, z, rng):
        self.x, self.y, self.z = x, y, z
        self.rng = rng
        # (x0, y0, z0, x1, y1, z1, block ID, state), ends included, in order.
        self.boxes = []
        # (x0, z0, x1, z1) of each room and passage.
        self.areas = []
        self._design()
        for node, kind in self.rooms.items():
            self._room(node, kind)
        for node, turn in self.passages:
            self._passage(node, turn)
        self.chunks = {(cx, cz) for x0, z0, x1, z1 in self.areas
                       for cx in range(x0 >> 4, (x1 >> 4) + 1) for cz in range(z0 >> 4, (z1 >> 4) + 1)}

    # What goes where.

    def _design(self):
        """Choose the rooms and passages. Try until it has everything."""
        while True:
            links = self._grow()
            inner = self._castle(links)
            ends = [node for node in links if len(links[node]) == 1 and node != (0, 0)]
            halls = [node for node in ends if node in inner]
            open_ends = [node for node in ends if node not in inner]
            if len(halls) >= 2 and open_ends:
                break
        self.rng.shuffle(halls)
        self.rooms = {node: 'hall' if node in inner else 'crossing' for node in links}
        self.rooms.update((node, 'store') for node in halls)
        self.rooms[halls[0]] = 'garden'
        self.rooms.update((node, 'throne') for node in open_ends[:2])
        self.links = links
        self.passages = [(node, turn) for node in links for turn in links[node] if turn in (1, 2)]

    def _grow(self):
        """Return the rooms of the grid, as place -> directions that are connected."""
        rng, links = self.rng, {(0, 0): set()}
        wanted = rng.randint(14, 20)
        while len(links) < wanted:
            node = rng.choice(list(links))
            turn = rng.randrange(4)
            beside = node[0] + DIRECTIONS[turn][0], node[1] + DIRECTIONS[turn][1]
            # Some rooms close a circle, but most are new.
            if max(map(abs, beside)) > REACH or (beside in links and rng.random() < 0.85):
                continue
            links.setdefault(beside, set()).add((turn + 2) % 4)
            links[node].add(turn)
        return links

    def _castle(self, links):
        """Return a group of connected rooms that will have walls and a roof."""
        inner, wanted = {self.rng.choice(list(links))}, self.rng.randint(6, 9)
        for _ in range(60):
            node = self.rng.choice(sorted(inner))
            turn = self.rng.choice(sorted(links[node]))
            inner.add((node[0] + DIRECTIONS[turn][0], node[1] + DIRECTIONS[turn][1]))
            if len(inner) >= wanted:
                break
        return inner

    # Building.

    def _box(self, node, turn, a0, a1, s0, s1, y0, y1, block_id, meta=0):
        """Fill a box, ``a`` blocks from a room in a direction and ``s`` to its right."""
        dx, dz = DIRECTIONS[turn]
        x, z = self.x + node[0] * PITCH, self.z + node[1] * PITCH
        xs = sorted((x + a0 * dx - s0 * dz, x + a1 * dx - s1 * dz))
        zs = sorted((z + a0 * dz + s0 * dx, z + a1 * dz + s1 * dx))
        self.boxes.append((xs[0], self.y + y0, zs[0], xs[1], self.y + y1, zs[1], block_id, meta))
        return xs[0], zs[0], xs[1], zs[1]

    def _room(self, node, kind):
        half = HALF[kind]
        box = lambda *args: self._box(node, 0, *args)
        roofed = kind in ('hall', 'store', 'garden')
        height = {'garden': 7, 'throne': 9}.get(kind, 5)
        self.areas.append(box(-half, half, -half, half, 1, height, BRICKS if roofed else blocks.AIR))
        box(-half, half, -half, half, -1, 0, BRICKS)
        box(-1, 1, -1, 1, -2, -2, PILLAR)
        if roofed:
            box(1 - half, half - 1, 1 - half, half - 1, 1, height - 1, blocks.AIR)
        else:
            for turn in range(4):
                self._box(node, turn, half, half, -half, half, 1, 1, BRICKS)
        for turn in range(4):
            if turn in self.links[node]:
                self._box(node, turn, half, half, -1, 1, 1, 3, blocks.AIR)
            elif roofed:
                for side in range(2 - half, half - 1, 2):
                    self._box(node, turn, half, half, side, side, 2, 3, FENCE)
        if len(self.links[node]) == 1:
            # What is at the end of a passage looks back at it.
            out = (min(self.links[node]) + 2) % 4
            {'store': self._store, 'garden': self._garden, 'throne': self._throne}.get(kind, lambda *_: None)(node, out)

    def _store(self, node, out):
        self._box(node, out, 2, 2, 0, 0, 1, 1, blocks.CHEST, out)

    def _garden(self, node, out):
        """Two beds of soul sand with nether wart."""
        for side in (-1, 1):
            self._box(node, out, -4, 4, 2 * side, 4 * side, 0, 0, blocks.SOUL_SAND)
            for a in range(-4, 5):
                for s in range(2, 5):
                    if self.rng.random() < 0.55:
                        self._box(node, out, a, a, s * side, s * side, 1, 1, blocks.NETHER_WART_PLANT, self.rng.randrange(4))
        self._box(node, out, 5, 5, 0, 0, 1, 1, blocks.CHEST, out)

    def _throne(self, node, out):
        """A platform with a spawner of blazes, up some stairs."""
        self._box(node, out, -1, 4, -3, 3, 1, 3, BRICKS)
        self._box(node, out, -1, 4, -3, 3, 4, 4, FENCE)
        self._box(node, out, -1, 3, -2, 2, 4, 4, blocks.AIR)
        self._box(node, out, -1, -1, 2, 2, 4, 4, FENCE)
        self._box(node, out, -1, -1, -2, -2, 4, 4, FENCE)
        for step in range(3):
            if step:
                self._box(node, out, step - 4, step - 4, -1, 1, 1, step, BRICKS)
            self._box(node, out, step - 4, step - 4, -1, 1, step + 1, step + 1, STAIRS, out)
        self._box(node, out, 2, 2, 0, 0, 4, 4, blocks.MOB_SPAWNER, SPAWNER_KINDS.index('blaze'))

    def _passage(self, node, turn):
        """Build a bridge, or a corridor inside the castle, to the next room."""
        other = node[0] + DIRECTIONS[turn][0], node[1] + DIRECTIONS[turn][1]
        first, last = HALF[self.rooms[node]] + 1, PITCH - HALF[self.rooms[other]] - 1
        middle = (first + last) // 2
        box = lambda *args: self._box(node, turn, *args)
        inside = all(self.rooms[n] in ('hall', 'store', 'garden') for n in (node, other))
        self.areas.append(box(first, last, -2, 2, 1, 5, BRICKS if inside else blocks.AIR))
        box(first, last, -2, 2, -1, 0, BRICKS)
        box(middle - 1, middle + 1, -2, 2, -2, -2, PILLAR)
        if inside:
            box(first, last, -1, 1, 1, 4, blocks.AIR)
        for side in (-2, 2):
            if inside:
                for a in range(first + 2, last - 1, 4):
                    box(a, a, side, side, 2, 3, FENCE)
            else:
                box(first, last, side, side, 1, 1, BRICKS)

    def holds(self, position):
        """Return whether a point is in some room or passage."""
        x, y, z = position
        return self.y - 1 <= y <= self.y + 12 and any(
            x0 - 1 <= x <= x1 + 1 and z0 - 1 <= z <= z1 + 1 for x0, z0, x1, z1 in self.areas)

    def paint(self, world, meta, cx, cz):
        """Draw what falls in a chunk."""
        left, top = cx * 16, cz * 16
        for x0, y0, z0, x1, y1, z1, block_id, state in self.boxes:
            xs, zs = slice(max(0, x0 - left), x1 - left + 1), slice(max(0, z0 - top), z1 - top + 1)
            if xs.start > 15 or zs.start > 15 or xs.stop <= 0 or zs.stop <= 0:
                continue
            if block_id == PILLAR:
                for x in range(xs.start, min(16, xs.stop)):
                    for z in range(zs.start, min(16, zs.stop)):
                        y = y0
                        while y > 0 and not _FIRM[world[y, z, x]]:
                            world[y, z, x], meta[y, z, x] = BRICKS, 0
                            y -= 1
            else:
                world[y0:y1 + 1, zs, xs] = block_id
                meta[y0:y1 + 1, zs, xs] = state


_FIRM = [blocks.is_opaque(i) for i in range(256)]


@lru_cache(maxsize=64)
def _fortress(seed, rx, rz):
    """Return the fortress of a region, or None. The seed only tells worlds apart."""
    rng = _random(rx, rz, 401)
    if rng.random() >= FORTRESS_CHANCE:
        return None
    x, z = [r * REGION + REGION // 2 + rng.randint(-20, 20) for r in (rx, rz)]
    return Fortress(x, rng.randint(48, 64), z, rng)


def fortress_at(x, z, kept=frozenset()):
    """Return the fortress of the region of a column, if there is one.

    Those that would change a chunk in ``kept`` don't exist.
    """
    found = _fortress(terrain._seed, int(x) // REGION, int(z) // REGION)
    return found if found is not None and (not kept or kept.isdisjoint(found.chunks)) else None


def build(world, meta, cx, cz, dimension, kept):
    """Add to a new chunk its part of the buildings."""
    if dimension != NETHER:
        if (cx, cz) not in kept:
            _dungeons(world, meta, cx, cz)
        return
    fortress = fortress_at(cx * 16, cz * 16, kept)
    if fortress is not None and (cx, cz) in fortress.chunks:
        fortress.paint(world, meta, cx, cz)


# ----------------------------------------------------------------------
# Dungeons
# ----------------------------------------------------------------------

_SOLID = np.array([blocks.is_opaque(i) for i in range(256)])


def _dungeons(world, meta, cx, cz):
    """Maybe build a dungeon next to a cave. It never leaves its chunk."""
    rng = _random(cx, cz, 402)
    for _ in range(6):
        # Half the size, walls included.
        wide, deep = rng.randint(3, 4), rng.randint(3, 4)
        x, z = rng.randint(wide, 15 - wide), rng.randint(deep, 15 - deep)
        y = rng.randint(8, 50)
        area = (slice(z - deep, z + deep + 1), slice(x - wide, x + wide + 1))
        if not (_SOLID[world[(y - 1,) + area]].all() and _SOLID[world[(y + 4,) + area]].all()):
            continue
        border = np.ones((2 * deep + 1, 2 * wide + 1), bool)
        border[1:-1, 1:-1] = False
        # A cave must reach it, but only here and there.
        doors = border & (world[(y,) + area] == 0) & (world[(y + 1,) + area] == 0)
        if not 1 <= doors.sum() <= 5:
            continue
        _dungeon(world, meta, rng, area, y, border, doors)
        return


def _dungeon(world, meta, rng, area, y, border, doors):
    room = world[(slice(y - 1, y + 5),) + area]
    state = meta[(slice(y - 1, y + 5),) + area]
    mossy = np.array([rng.random() < 0.75 for _ in range(border.size)]).reshape(border.shape)
    room[0] = np.where(mossy, blocks.MOSSY_COBBLESTONE, blocks.COBBLESTONE)
    for level in range(1, 5):
        wall = border & (_SOLID[room[level]] if level > 2 else ~doors)
        room[level][wall] = blocks.COBBLESTONE
        room[level][~border] = blocks.AIR
    state[:] = 0
    deep, wide = [n // 2 for n in border.shape]
    room[1, deep, wide] = blocks.MOB_SPAWNER
    state[1, deep, wide] = rng.choice((0, 0, 1, 2))
    for _ in range(2):
        for _ in range(3):
            # Against a wall, with the front to the room.
            turn = rng.randrange(4)
            dx, dz = DIRECTIONS[turn]
            x = wide + dx * (wide - 1) if dx else rng.randint(1, 2 * wide - 1)
            z = deep + dz * (deep - 1) if dz else rng.randint(1, 2 * deep - 1)
            beside = [room[1, z + b, x + a] for a, b in DIRECTIONS]
            if room[1, z, x] == blocks.AIR and blocks.CHEST not in beside and room[1, z + dz, x + dx] == blocks.COBBLESTONE:
                room[1, z, x], state[1, z, x] = blocks.CHEST, turn
                break
