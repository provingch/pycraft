"""Rails: their shapes, how they join each other and the path a minecart follows.

The state of a rail is its shape. Powered and detector rails can't turn, and
add ``ACTIVE`` while they are on.
"""

from . import blocks
from .shapes import DIRECTIONS, rail_shape as shape

RAILS = frozenset((blocks.RAIL, blocks.POWERED_RAIL, blocks.DETECTOR_RAIL))
ACTIVE = 8

# Shape -> its two ends: (dx, dy, dz), where dy is 1 if that end goes up.
ENDS = (
    ((0, 0, -1), (0, 0, 1)),
    ((-1, 0, 0), (1, 0, 0)),
    ((-1, 0, 0), (1, 1, 0)),
    ((-1, 1, 0), (1, 0, 0)),
    ((0, 1, -1), (0, 0, 1)),
    ((0, 0, -1), (0, 1, 1)),
    ((0, 0, 1), (1, 0, 0)),
    ((0, 0, 1), (-1, 0, 0)),
    ((0, 0, -1), (-1, 0, 0)),
    ((0, 0, -1), (1, 0, 0)),
)
# Direction -> the shape that goes up towards it.
RISING = {0: 4, 1: 2, 2: 5, 3: 3}
# Two directions -> the curve that joins them.
CURVES = {frozenset((2, 1)): 6, frozenset((2, 3)): 7, frozenset((0, 3)): 8, frozenset((0, 1)): 9}


def ends(block_id, meta):
    return ENDS[min(shape(block_id, meta), 9)]


def _turn(end):
    return DIRECTIONS.index((end[0], end[2]))


def find(world, cell):
    """Return the cell of the rail that a cell leads to: there, or one below. Or None."""
    for below in (0, 1):
        here = cell[0], cell[1] - below, cell[2]
        if world.get(here) in RAILS:
            return here
    return None


def points(world, cell, other):
    """Return whether the rail in a cell has an end towards another cell."""
    block_id, meta = world.state(cell)
    rise = other[1] - cell[1]
    return any((dx, dz) == (other[0] - cell[0], other[2] - cell[2]) and (rise == dy or rise == -1 and not dy)
               for dx, dy, dz in ends(block_id, meta))


def linked(world, a, b):
    return points(world, a, b) and points(world, b, a)


def _neighbor(world, cell, end):
    """Return the rail beyond an end of a cell, if there is one."""
    dx, dy, dz = end
    return find(world, (cell[0] + dx, cell[1] + dy, cell[2] + dz))


def _links(world, cell):
    """Return (direction, rise) of the ends of a rail that join another rail."""
    block_id, meta = world.state(cell)
    found = []
    for end in ends(block_id, meta):
        other = _neighbor(world, cell, end)
        if other is not None and linked(world, cell, other):
            found.append((_turn(end), other[1] - cell[1]))
    return found


def shape_for(block_id, links, turn=0):
    """Return the shape that joins some (direction, rise), or a straight one along ``turn``."""
    if not links:
        return turn % 2
    if len(links) == 2:
        (a, rise_a), (b, rise_b) = links
        if (a - b) % 2 == 0:
            for way, rise in links:
                if rise > 0 and not (rise_a > 0 and rise_b > 0):
                    return RISING[way]
            return a % 2
        if block_id == blocks.RAIL:
            return CURVES[frozenset((a, b))]
        links = links[:1]
    way, rise = links[0]
    return RISING[way] if rise > 0 else way % 2


def _joins(world, cell, toward):
    """Return whether a rail could join a cell: it points there or has a free end."""
    if points(world, cell, toward):
        return True
    return len(_links(world, cell)) < 2


def place(world, block_id, cell, turn):
    """Return the [(cell, block ID, meta)] that placing a rail changes."""
    x, y, z = cell
    found = []
    for way, (dx, dz) in enumerate(DIRECTIONS):
        for rise in (0, 1, -1):
            beside = x + dx, y + rise, z + dz
            if world.get(beside) in RAILS and _joins(world, beside, cell):
                found.append((way, rise, beside))
                break
    ways = {way for way, _, _ in found}
    chosen = found
    for pair in ({0, 2}, {1, 3}):
        if pair <= ways:
            chosen = [entry for entry in found if entry[0] in pair]
            break
    else:
        if block_id != blocks.RAIL:
            chosen = found[:1]
    chosen = chosen[:2]
    meta = shape_for(block_id, [(way, rise) for way, rise, _ in chosen], turn)
    if block_id == blocks.RAIL and len(chosen) == 2 and meta < 2 and (chosen[0][0] - chosen[1][0]) % 2:
        chosen = chosen[:1]
    result = [(cell, block_id, meta)]
    world_ends = ends(block_id, meta)
    for way, rise, beside in chosen:
        if not any(_turn(end) == way for end in world_ends) or points(world, beside, cell):
            continue
        # The other one turns to this one, keeping the rail it already joins.
        other_id, other_meta = world.state(beside)
        keep = [link for link in _links(world, beside)][:1]
        new = shape_for(other_id, keep + [((way + 2) % 4, -rise)])
        result.append((beside, other_id, new | (other_meta & ACTIVE if other_id != blocks.RAIL else 0)))
    return result


def path(cell, block_id, meta):
    """Return the two ends of the line a minecart follows on a rail, as points of the world."""
    x, y, z = cell
    return [(x + dx / 2.0, y - 0.5 + dy, z + dz / 2.0) for dx, dy, dz in ends(block_id, meta)]
