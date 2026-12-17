"""Rules for placing blocks: where they go, which way they face, what holds them."""

from . import blocks, shapes
from .config import WORLD_HEIGHT


def _is_wall(world, position):
    """Return whether something can hang from a block or stand on it."""
    block_id = world.get(position)
    return blocks.is_solid(block_id) and blocks.shape(block_id) == 'cube'


def _is_free(world, position):
    block_id = world.get(position)
    return 0 <= position[1] < WORLD_HEIGHT and (block_id is None or block_id in blocks.REPLACEABLE)


def _step(position, by, times=1):
    return tuple(p + d * times for p, d in zip(position, by))


def plan(world, block_id, target, previous, turn):
    """Return the [(position, block ID, meta)] to place, or None if it can't be.

    ``target`` is the block aimed at, ``previous`` the cell in front of it and
    ``turn`` the direction the player looks at.
    """
    if target is not None and world.get(target) in blocks.REPLACEABLE:
        position, side = target, (0, 1, 0)
    elif previous is not None:
        position = previous
        side = _step(previous, target, -1) if target is not None else (0, 1, 0)
    else:
        return None
    if not _is_free(world, position):
        return None
    meta = _meta(world, block_id, position, side, turn)
    return None if meta is None else [(position, block_id, meta)]


def _meta(world, block_id, position, side, turn):
    """Return the state for a block at ``position``, or None if it can't go there."""
    below = _step(position, (0, -1, 0))
    if blocks.shape(block_id) == 'torch':
        # The wall aimed at comes first, then the floor, then any other wall.
        walls = [t for t in range(4) if _is_wall(world, _step(position, shapes.offset(t), -1))]
        for t in walls:
            if shapes.offset(t) == side:
                return t + 1
        if _is_wall(world, below):
            return 0
        return walls[0] + 1 if walls else None
    if blocks.needs_ground(block_id):
        return 0 if _is_wall(world, below) or world.get(below) == block_id else None
    if block_id in shapes.FRONT_BLOCKS:
        # The front looks back at the player.
        return turn
    return 0
