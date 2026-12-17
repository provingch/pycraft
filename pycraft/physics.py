"""Movement of boxes (the player and mobs) through the world."""

import math

from .shapes import collision_at

# Height climbed without jumping.
STEP = 0.6

_TINY = 1e-6


def body(position, half_width, below, above):
    """Return the (low, high) corners of a body around a point."""
    x, y, z = position
    return (x - half_width, y - below, z - half_width), (x + half_width, y + above, z + half_width)


def _boxes(world, low, high):
    """Return the solid boxes that touch a region."""
    found = []
    # Cells are centered on whole numbers. Fences reach into the cell above.
    ranges = [range(int(math.floor(low[a] + 0.5 - _TINY)) - (a == 1), int(math.floor(high[a] + 0.5 + _TINY)) + 1)
              for a in range(3)]
    for y in ranges[1]:
        for x in ranges[0]:
            for z in ranges[2]:
                for box in collision_at(world, (x, y, z)):
                    found.append((x - 0.5 + box[0], y - 0.5 + box[1], z - 0.5 + box[2],
                                  x - 0.5 + box[3], y - 0.5 + box[4], z - 0.5 + box[5]))
    return found


def _touches(box, low, high):
    return all(high[a] > box[a] + _TINY and low[a] < box[a + 3] - _TINY for a in range(3))


def is_free(world, low, high):
    """Return whether nothing solid is inside a region."""
    return not any(_touches(box, low, high) for box in _boxes(world, low, high))


def ray_distance(origin, vector, low, high):
    """Return how far along a ray a box is, or None if it misses."""
    near, far = 0.0, math.inf
    for a in range(3):
        if abs(vector[a]) < 1e-9:
            if not low[a] <= origin[a] <= high[a]:
                return None
            continue
        first, last = sorted(((low[a] - origin[a]) / vector[a], (high[a] - origin[a]) / vector[a]))
        near, far = max(near, first), min(far, last)
    return near if near <= far else None


def first_hit(world, start, end):
    """Return what solid block is first between two points.

    The result is (part of the way, cell), or (infinity, None).
    """
    vector = [b - a for a, b in zip(start, end)]
    steps = int(math.dist(start, end) / 0.1) + 1
    cells = {tuple(int(math.floor(a + v * i / steps + 0.5)) for a, v in zip(start, vector))
             for i in range(steps + 1)}
    nearest, found = math.inf, None
    for cell in cells:
        for box in collision_at(world, cell):
            distance = ray_distance(start, vector, [c - 0.5 + b for c, b in zip(cell, box)],
                                    [c - 0.5 + b for c, b in zip(cell, box[3:])])
            if distance is not None and distance <= 1 and distance < nearest:
                nearest, found = distance, cell
    return nearest, found


def is_clear(world, start, end):
    """Return whether no solid block stands between two points."""
    return first_hit(world, start, end)[1] is None


def move(world, low, high, delta):
    """Return how far a body can really move, one axis at a time."""
    region_low = [low[a] + min(0, delta[a]) for a in range(3)]
    region_high = [high[a] + max(0, delta[a]) for a in range(3)]
    boxes = _boxes(world, region_low, region_high)
    low, high, moved = list(low), list(high), [0.0, 0.0, 0.0]
    for axis in (1, 0, 2):
        step = delta[axis]
        if not step:
            continue
        others = [a for a in range(3) if a != axis]
        for box in boxes:
            if any(high[a] <= box[a] + _TINY or low[a] >= box[a + 3] - _TINY for a in others):
                continue
            # A body already inside a box can leave it in any direction.
            if step > 0 and high[axis] <= box[axis] + _TINY:
                step = max(0.0, min(step, box[axis] - high[axis]))
            elif step < 0 and low[axis] >= box[axis + 3] - _TINY:
                step = min(0.0, max(step, box[axis + 3] - low[axis]))
        low[axis] += step
        high[axis] += step
        moved[axis] = step
    return tuple(moved)


def walk(world, low, high, delta, grounded):
    """Move like ``move``, climbing small steps when ``grounded``.

    Return (movement, hit a wall, landed, height climbed).
    """
    moved = move(world, low, high, delta)
    wall = moved[0] != delta[0] or moved[2] != delta[2]
    landed = delta[1] < 0 and moved[1] > delta[1]
    if not (wall and (grounded or landed)):
        return moved, wall, landed, 0.0

    def shifted(corner, by):
        return tuple(c + d for c, d in zip(corner, by))

    up = move(world, low, high, (0, STEP, 0))
    low, high = shifted(low, up), shifted(high, up)
    across = move(world, low, high, (delta[0], 0, delta[2]))
    if abs(across[0]) + abs(across[2]) <= abs(moved[0]) + abs(moved[2]) + _TINY:
        return moved, wall, landed, 0.0
    down = move(world, shifted(low, across), shifted(high, across), (0, -STEP, 0))
    climbed = up[1] + down[1]
    blocked = across[0] != delta[0] or across[2] != delta[2]
    return (across[0], climbed, across[2]), blocked, True, max(0.0, climbed)
