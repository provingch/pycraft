"""Rules for placing blocks: where they go, which way they face, what holds them."""

from . import blocks, rails, shapes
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


def plan(world, block_id, target, previous, turn, pitch=0.0, yaw=0.0):
    """Return the [(position, block ID, meta)] to place, or None if it can't be.

    ``target`` is the block aimed at, ``previous`` the cell in front of it and
    ``turn`` the direction the player looks at, ``pitch`` how far up and ``yaw``
    exactly where, in degrees.
    """
    if (target is not None and block_id in blocks.DOUBLE_SLABS and world.get(target) == block_id
            and previous == _step(target, (0, 1, 0))):
        # A second slab on top of the first one makes a full block.
        return [(target, blocks.DOUBLE_SLABS[block_id], 0)]
    if target is not None and world.get(target) in blocks.REPLACEABLE:
        position, side = target, (0, 1, 0)
    elif previous is not None:
        position = previous
        side = _step(previous, target, -1) if target is not None else (0, 1, 0)
    else:
        return None
    if not _is_free(world, position):
        return None
    if blocks.shape(block_id) == 'door':
        return _door(world, block_id, position, turn)
    if blocks.shape(block_id) == 'bed':
        return _bed(world, block_id, position, turn)
    if blocks.shape(block_id) == 'chest':
        return _chest(world, block_id, position, turn)
    if block_id == blocks.SIGN:
        # On the ground it turns in 16 steps to face the player; on a wall it faces out.
        if side == (0, 1, 0) and _is_wall(world, _step(position, (0, -1, 0))):
            return [(position, blocks.SIGN, int(round(yaw / 22.5)) % 16)]
        if side[1] == 0 and _is_wall(world, _step(position, side, -1)):
            return [(position, blocks.WALL_SIGN, shapes.DIRECTIONS.index((side[0], side[2])))]
        return None
    if blocks.shape(block_id) == 'piston':
        # Its face looks at the player.
        facing = 0 if pitch < -50 else 1 if pitch > 50 else (5, 3, 4, 2)[(turn + 2) % 4]
        return [(position, block_id, facing)]
    if blocks.shape(block_id) == 'rail':
        return rails.place(world, block_id, position, turn) if _is_wall(world, _step(position, (0, -1, 0))) else None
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
    if block_id == blocks.SUGAR_CANE and world.get(below) != block_id:
        # On soft ground next to water.
        wet = any(world.get(_step(below, shapes.offset(t))) == blocks.WATER for t in range(4))
        return 0 if wet and world.get(below) in (blocks.GRASS, blocks.DIRT, blocks.SAND) else None
    if block_id in (blocks.OAK_SAPLING, blocks.BIRCH_SAPLING, blocks.SPRUCE_SAPLING):
        return 0 if world.get(below) in (blocks.GRASS, blocks.DIRT) else None
    if block_id == blocks.REDSTONE_WIRE:
        return 0 if blocks.is_opaque(world.get(below)) else None
    if blocks.shape(block_id) in ('plate', 'repeater'):
        return None if not _is_wall(world, below) else turn if block_id == blocks.REPEATER else 0
    if blocks.shape(block_id) == 'lever' and side == (0, 1, 0):
        return 4 + turn % 2 if _is_wall(world, below) else None
    if block_id == blocks.LILY_PAD:
        return 0 if world.get(below) == blocks.WATER else None
    if blocks.needs_ground(block_id):
        return 0 if _is_wall(world, below) or world.get(below) == block_id else None
    if blocks.shape(block_id) in ('ladder', 'vine', 'trapdoor', 'lever', 'button'):
        # They hang from the wall aimed at.
        for t in range(4):
            if shapes.offset(t) == side and _is_wall(world, _step(position, side, -1)):
                return t
        return None
    if blocks.shape(block_id) in ('stairs', 'gate', 'frame'):
        return turn
    if block_id in shapes.FRONT_BLOCKS:
        # The front looks back at the player.
        return turn
    return 0


def _door(world, block_id, position, turn):
    above = _step(position, (0, 1, 0))
    if not (_is_wall(world, _step(position, (0, -1, 0))) and _is_free(world, above)):
        return None
    left, right = shapes.offset(turn + 3), shapes.offset(turn + 1)

    def walls(side):
        return _is_wall(world, _step(position, side)) + _is_wall(world, _step(above, side))

    # Hinges go next to the wall, or away from another door to make a pair.
    beside = world.state(_step(position, left))
    paired = beside[0] == block_id and not beside[1] & shapes.RIGHT_HINGE
    if paired or (walls(right) > walls(left) and beside[0] != block_id):
        turn |= shapes.RIGHT_HINGE
    return [(position, block_id, turn), (above, block_id, turn | shapes.UPPER)]


def _bed(world, block_id, position, turn):
    # The foot goes next to the player and the head beyond it.
    head = _step(position, shapes.offset(turn))
    if not (_is_free(world, head) and _is_wall(world, _step(position, (0, -1, 0)))
            and _is_wall(world, _step(head, (0, -1, 0)))):
        return None
    return [(position, block_id, turn), (head, block_id, turn | shapes.HEAD)]


def _chest(world, block_id, position, turn):
    beside = [t for t in range(4) if world.get(_step(position, shapes.offset(t))) == block_id]
    if not beside:
        return [(position, block_id, turn)]
    partner = _step(position, shapes.offset(beside[0]))
    if len(beside) > 1 or shapes.links(world, partner, block_id):
        # Only two chests can join.
        return None
    if (turn - beside[0]) % 2 == 0:
        # A double chest faces across its long side: keep the other's front if possible.
        turn = world.state(partner)[1]
        if (turn - beside[0]) % 2 == 0:
            turn = (turn + 1) % 4
    return [(position, block_id, turn), (partner, block_id, turn)]


def chest_cells(world, position):
    """Return the cells of a chest, one or two, in the order of their slots."""
    block_id, meta = world.state(position)
    partner = shapes.chest_partner(meta, shapes.links(world, position, block_id))
    if partner is None:
        return [position]
    return sorted([position, _step(position, shapes.offset(partner))])


def other_half(position, block_id, meta):
    """Return the cell with the rest of a two-part block, or None."""
    if blocks.shape(block_id) == 'door':
        return _step(position, (0, -1 if meta & shapes.UPPER else 1, 0))
    if blocks.shape(block_id) == 'bed':
        return _step(position, shapes.offset(meta), -1 if meta & shapes.HEAD else 1)
    return None


def toggle(model, position, turn):
    """Open or close a door, trapdoor or gate. Return whether it is one."""
    block_id, meta = model.world.state(position)
    shape = blocks.shape(block_id)
    if shape not in ('door', 'trapdoor', 'gate') or block_id == blocks.IRON_DOOR:
        return False
    if shape == 'gate' and not meta & shapes.OPEN and (turn - meta) % 4 == 2:
        # Gates open away from the player.
        meta = (meta & ~3) | turn
    model.set_meta(position, meta ^ shapes.OPEN)
    half = other_half(position, block_id, meta)
    if half is not None and model.world.get(half) == block_id:
        model.set_meta(half, model.world.state(half)[1] ^ shapes.OPEN)
    return True
