"""Which sections of the world can be seen from another, as Minecraft finds out: caves under the ground can't.

For each section it is known which of its six sides are joined by cells that let see through. From the section of
the camera, the view spreads through them, always away from the camera, as straight lines do.
"""

import functools

import numpy as np

from .config import FACES, WORLD_HEIGHT

# The sides joined to each side of a section, as bits in the order of FACES, where opposite sides are in pairs.
EVERY_SIDE = (1 << len(FACES)) - 1
OPEN, CLOSED = (EVERY_SIDE,) * len(FACES), (0,) * len(FACES)

# The sides, and the opposite of each, to index with them.
_SIDE = np.arange(len(FACES), dtype=np.uint8)[:, None]
_OPPOSITE = _SIDE ^ 1

# Chunks along the grid, which goes round: more than those across the longest render distance, and two more.
SPAN = 64
# With an empty layer under the world and another over it, for when the camera is there.
LAYERS = WORLD_HEIGHT // 16 + 2


def _bits(cells):
    """Pack the cells of a section, by [y, z, x], in a number."""
    return int.from_bytes(np.packbits(cells, bitorder='little').tobytes(), 'little')


def _side_cells():
    y, z, x = np.indices((16, 16, 16))
    return tuple(_bits(sum(d * (axis * 2 - 15) for d, axis in zip(face, (x, y, z))) == 15) for face in FACES)


_SIDES = _side_cells()
_BORDER = functools.reduce(int.__or__, _SIDES)
# How much each step moves the bits, and the cells it can't come from without going round.
_STEPS = tuple((dy * 256 + dz * 16 + dx, ~side) for (dx, dy, dz), side in zip(FACES, _SIDES))


def passages(clear):
    """Return the sides joined to each side of a section, by whether its cells are ``clear``, by [y, z, x]."""
    if clear.all():
        return OPEN
    left = clear = _bits(clear)
    joined = list(CLOSED)
    while left & _BORDER:
        # Fill from one cell of the border all those joined to it.
        start = left & _BORDER
        room = new = start & -start
        while new:
            grown = 0
            for step, able in _STEPS:
                moved = new & able
                grown |= moved << step if step > 0 else moved >> -step
            new = grown & clear & ~room
            room |= new
        left &= ~room
        touched = sum(1 << i for i, side in enumerate(_SIDES) if room & side)
        joined = [sides | touched if touched >> i & 1 else sides for i, sides in enumerate(joined)]
    return tuple(joined)


@functools.lru_cache(16)
def _shells(layer, reach):
    """Return the sections around one in some layer, by how many steps away they are.

    Each shell is (places in a flat grid with one more chunk around, the sides that go away from the center as bits,
    the places beside each of those sides).
    """
    side = 2 * reach + 3
    x, y, z = [axis.ravel() for axis in np.indices((side, LAYERS, side))]
    around = x - reach - 1, y - layer, z - reach - 1
    away = np.zeros(x.size, np.uint8)
    for i, face in enumerate(FACES):
        inside = (y + face[1] >= 0) & (y + face[1] < LAYERS)
        away |= ((sum(d * axis for d, axis in zip(face, around)) >= 0) & inside).astype(np.uint8) << i
    steps = sum(abs(axis) for axis in around)
    # What enters the chunks around the grid goes no further.
    steps[np.maximum(abs(around[0]), abs(around[2])) > reach] = -1
    order = np.argsort(steps, kind='stable')[np.count_nonzero(steps < 0):]
    ends = np.cumsum(np.bincount(steps[order]))[:-1]
    beside = np.array([[(dx * LAYERS + dy) * side + dz] for dx, dy, dz in FACES])
    # Places outside of the grid are never used: nothing goes there.
    return [(here, away[here], (here + beside) % x.size) for here in np.split(order, ends)]


class Sight(object):
    def __init__(self):
        # By [side, chunk x, layer, chunk z]. What isn't known lets see through.
        self._joined = np.full((len(FACES), SPAN, LAYERS, SPAN), EVERY_SIDE, np.uint8)

    def set(self, key, joined):
        """Tell the ``passages`` of a (chunk x, chunk z, section). Return whether more can be seen than before."""
        cell = slice(None), key[0] % SPAN, key[2] + 1, key[1] % SPAN
        joined = np.array(joined, np.uint8)
        more = bool((joined & ~self._joined[cell]).any())
        self._joined[cell] = joined
        return more

    def forget(self, x, z):
        self._joined[:, x % SPAN, :, z % SPAN] = EVERY_SIDE

    def seen_from(self, x, section, z, reach):
        """Return whether each section can be seen from another.

        It is indexed by [chunk x, section + 1, chunk z], from ``reach + 1`` chunks before those of the camera.
        """
        around = np.arange(-reach - 1, reach + 2)
        joined = self._joined[:, (x + around)[:, None] % SPAN, :, (z + around) % SPAN]
        # The indices leave [chunk x, chunk z, side, layer].
        joined = joined.transpose(2, 0, 3, 1).reshape(len(FACES), -1)
        # By which sides the view comes into each section, as [side, section].
        entered = np.zeros(joined.shape, np.uint8)
        for steps, (here, away, ahead) in enumerate(_shells(min(max(section + 1, 0), LAYERS - 1), reach)):
            if steps:
                away = away & np.bitwise_or.reduce(joined[:, here] * entered[:, here], axis=0)
            else:
                entered[:, here] = 1
            entered[_OPPOSITE, ahead] |= away >> _SIDE & 1
        return entered.any(0).reshape(around.size, LAYERS, around.size)
