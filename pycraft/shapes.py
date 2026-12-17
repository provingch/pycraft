"""Geometry of every block: what is drawn, what collides and what is aimed at.

A block's look depends on its ID, its state (``meta``, one byte) and the
neighbors it connects to (``links``, one bit per direction). Boxes are
(x0, y0, z0, x1, y1, z1) inside the block's cell, from 0 to 1.

Directions are numbered clockwise: 0 north (-z), 1 east (+x), 2 south (+z) and
3 west (-x).
"""

from functools import lru_cache

import numpy as np

from . import blocks
from .assets import slot
from .geometry import cross_vertices, tex_coord, torch_vertices

DIRECTIONS = ((0, -1), (1, 0), (0, 1), (-1, 0))

FULL = (0.0, 0.0, 0.0, 1.0, 1.0, 1.0)

# Bits added to the direction in the state of doors, trapdoors and gates.
OPEN = 4
UPPER = 8
RIGHT_HINGE = 16
# The half of a bed with the pillow.
HEAD = 4

# Shade of each side, in the order of FACES.
SIDE_SHADE = (1.0, 0.55, 0.8, 0.8, 0.7, 0.7)

# Blocks whose state is the direction their front faces, counted from south.
FRONT_BLOCKS = frozenset((blocks.FURNACE, blocks.DISPENSER, blocks.PUMPKIN, blocks.JACK_O_LANTERN))


def offset(turn):
    """Return the (dx, 0, dz) step towards a direction."""
    dx, dz = DIRECTIONS[turn % 4]
    return dx, 0, dz


def rotate(box, turns):
    """Rotate a box clockwise around the center of its cell."""
    x0, y0, z0, x1, y1, z1 = box
    for _ in range(turns % 4):
        x0, z0, x1, z1 = 1 - z1, x0, 1 - z0, x1
    return x0, y0, z0, x1, y1, z1


# ----------------------------------------------------------------------
# Meshes
# ----------------------------------------------------------------------

def _px(*box):
    """Turn a box measured in pixels into fractions of a block."""
    return tuple(c / 16.0 for c in box)


def _corners(box, face):
    """Return a face of a box, seen from outside, from its bottom left corner."""
    x0, y0, z0, x1, y1, z1 = box
    return (
        ((x0, y1, z1), (x1, y1, z1), (x1, y1, z0), (x0, y1, z0)),
        ((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)),
        ((x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0)),
        ((x1, y0, z1), (x1, y0, z0), (x1, y1, z0), (x1, y1, z1)),
        ((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)),
        ((x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0)),
    )[face]


def _region(box, face):
    """Return the part of the tile behind a face: (left, top, right, bottom)."""
    x0, y0, z0, x1, y1, z1 = box
    return (
        (x0, z0, x1, z1), (x0, 1 - z1, x1, 1 - z0),
        (z0, 1 - y1, z1, 1 - y0), (1 - z1, 1 - y1, 1 - z0, 1 - y0),
        (x0, 1 - y1, x1, 1 - y0), (1 - x1, 1 - y1, 1 - x0, 1 - y0),
    )[face]


class Face(object):
    """One textured quad: corners, atlas tile, region of the tile and side."""
    __slots__ = ('corners', 'tile', 'region', 'side')

    def __init__(self, corners, tile, region, side):
        self.corners, self.tile, self.region, self.side = corners, tile, region, side

    def rotated(self, turns):
        """Rotate the face and its texture clockwise around the cell."""
        corners, side = self.corners, self.side
        for _ in range(turns % 4):
            corners = tuple((1 - z, y, x) for x, y, z in corners)
            # North, east, south, west in the order of FACES.
            side = {5: 3, 3: 4, 4: 2, 2: 5}.get(side, side)
        return Face(corners, self.tile, self.region, side)

    def atlas_coordinates(self):
        u0, v0, u1, _, _, v1 = tex_coord(*self.tile)[:6]
        left, top, right, bottom = self.region
        left, right = [u0 + (u1 - u0) * u for u in (left, right)]
        top, bottom = [v1 - (v1 - v0) * v for v in (top, bottom)]
        return (left, bottom), (right, bottom), (right, top), (left, top)


def _box_faces(box, spec, skip=()):
    """Return the faces of a box, with the texture fixed to the cell."""
    top, bottom, side = spec[:3]
    tiles = (top, bottom, side, side, side, side)
    return [Face(_corners(box, i), tiles[i], _region(box, i), i) for i in range(6) if i not in skip]


def parts(block_id, meta, links):
    """Return the boxes that make up a slab, stairs, fence, pane or gate."""
    shape = blocks.shape(block_id)
    if shape == 'slab':
        return [_px(0, 0, 0, 16, 8, 16)]
    if shape == 'farmland':
        return [_px(0, 0, 0, 16, 15, 16)]
    if shape == 'stairs':
        # The state is the direction in which they go up.
        return [_px(0, 0, 0, 16, 8, 16), rotate(_px(0, 8, 0, 16, 16, 8), meta)]
    if shape == 'fence':
        boxes = [_px(6, 0, 6, 10, 16, 10)]
        for turn in _linked(links):
            boxes += [rotate(_px(7, 12, 0, 9, 15, 6), turn), rotate(_px(7, 6, 0, 9, 9, 6), turn)]
        return boxes
    if shape == 'pane':
        # Alone, it is a cross.
        return [_px(7, 0, 7, 9, 16, 9)] + [
            rotate(_px(7, 0, 0, 9, 16, 7), turn) for turn in _linked(links or 15)]
    if shape == 'gate':
        boxes = [_px(0, 5, 7, 2, 16, 9), _px(14, 5, 7, 16, 16, 9)]
        if meta & OPEN:
            for x in (0, 14):
                boxes += [_px(x, 6, 1, x + 2, 15, 3), _px(x, 6, 3, x + 2, 9, 7), _px(x, 12, 3, x + 2, 15, 7)]
        else:
            boxes += [_px(6, 6, 7, 10, 15, 9), _px(2, 6, 7, 6, 9, 9), _px(2, 12, 7, 6, 15, 9),
                      _px(10, 6, 7, 14, 9, 9), _px(10, 12, 7, 14, 15, 9)]
        return [rotate(box, meta) for box in boxes]
    if shape == 'door':
        # Closed, it stands on the side the player placed it from.
        turns = meta + 2
        if meta & OPEN:
            turns += 3 if meta & RIGHT_HINGE else 1
        return [rotate(_px(0, 0, 0, 16, 16, 3), turns)]
    if shape == 'trapdoor':
        return [rotate(_px(0, 0, 13, 16, 16, 16), meta) if meta & OPEN else _px(0, 0, 0, 16, 3, 16)]
    if shape == 'bed':
        return [_px(0, 0, 0, 16, 9, 16)]
    if shape == 'chest':
        partner = chest_partner(meta, links)
        box = _px(1, 0, 1, 15, 14, 15)
        # Double chests have no gap between their halves.
        return [box if partner is None else rotate(_px(1, 0, 0, 15, 14, 15), partner)]
    if shape == 'ladder':
        return [rotate(_px(0, 0, 14, 16, 16, 16), meta)]
    return []


def chest_partner(meta, links):
    """Return the direction of the other half of a double chest, or None."""
    for turn in _linked(links):
        if (turn - meta) % 2:
            return turn
    return None


def _chest_faces(meta, links):
    """Return a chest with its front towards the player who placed it."""
    partner = chest_partner(meta, links)
    # Built facing south and turned afterwards.
    if partner is None:
        half, left, right, knob, skip = '', 1, 15, (7, 9), ()
    elif (partner - meta) % 4 == 1:
        half, left, right, knob, skip = '_left', 1, 16, (15, 16), (3,)
    else:
        half, left, right, knob, skip = '_right', 0, 15, (0, 1), (2,)
    front, top, side = slot('chest_front' + half), slot('chest_top' + half), slot('chest_side')
    tiles = (top, top, side, side, front, slot('chest_back' + half) if half else side)
    body = _px(left, 0, 1, right, 14, 15)
    result = [Face(_corners(body, i), tiles[i], _region(body, i), i) for i in range(6) if i not in skip]
    lock = _px(knob[0], 7, 15, knob[1], 11, 16)
    result += [Face(_corners(lock, i), front, _px(knob[0], 5, knob[1], 9), i)
               for i in range(5) if i not in skip]
    return [face.rotated(meta) for face in result]


# Boxes of a bed whose head points north, in pixels, with the texture and
# region (left, top, right, bottom) of each side, in the order of FACES.
_BED_FOOT = (
    ((0, 3, 0, 16, 9, 16), {
        0: ('red_bed_foot_up', 0, 0, 16, 16), 1: ('bed_down', 0, 0, 16, 16),
        2: ('red_bed_foot_west', 0, 7, 16, 13), 3: ('red_bed_foot_east', 0, 7, 16, 13),
        4: ('red_bed_foot_south', 0, 7, 16, 13)}),
    ((0, 0, 13, 3, 3, 16), {
        1: ('red_bed_foot_west', 7, 13, 10, 16), 2: ('red_bed_foot_west', 13, 13, 16, 16),
        3: ('red_bed_foot_south', 3, 13, 6, 16), 4: ('red_bed_foot_south', 0, 13, 3, 16),
        5: ('red_bed_foot_west', 10, 13, 13, 16)}),
    ((13, 0, 13, 16, 3, 16), {
        1: ('red_bed_foot_east', 6, 13, 9, 16), 2: ('red_bed_foot_south', 10, 13, 13, 16),
        3: ('red_bed_foot_east', 0, 13, 3, 16), 4: ('red_bed_foot_south', 13, 13, 16, 16),
        5: ('red_bed_foot_east', 3, 13, 6, 16)}),
)
_BED_HEAD = (
    ((0, 3, 0, 16, 9, 16), {
        0: ('red_bed_head_up', 0, 0, 16, 16), 1: ('bed_down', 0, 0, 16, 16),
        2: ('red_bed_head_west', 0, 7, 16, 13), 3: ('red_bed_head_east', 0, 7, 16, 13),
        5: ('bed_head_north', 0, 7, 16, 13)}),
    ((0, 0, 0, 3, 3, 3), {
        1: ('red_bed_head_west', 6, 13, 9, 16), 2: ('red_bed_head_west', 0, 13, 3, 16),
        3: ('bed_head_north', 10, 13, 13, 16), 4: ('red_bed_head_west', 3, 13, 6, 16),
        5: ('bed_head_north', 13, 13, 16, 16)}),
    ((13, 0, 0, 16, 3, 3), {
        1: ('red_bed_head_east', 7, 13, 10, 16), 2: ('bed_head_north', 3, 13, 6, 16),
        3: ('red_bed_head_east', 13, 13, 16, 16), 4: ('red_bed_head_east', 10, 13, 13, 16),
        5: ('bed_head_north', 0, 13, 3, 16)}),
)


def _bed_faces(meta):
    return [Face(_corners(_px(*box), side), slot(texture[0]), _px(*texture[1:]), side).rotated(meta)
            for box, sides in (_BED_HEAD if meta & HEAD else _BED_FOOT)
            for side, texture in sides.items()]


def _linked(links):
    return [turn for turn in range(4) if links >> turn & 1]


def faces(block_id, meta=0, links=0):
    """Return the faces of a block made of boxes, or None for other shapes."""
    shape = blocks.shape(block_id)
    spec = blocks.BLOCKS[block_id].get('tex_spec')
    if shape == 'door':
        return _door_faces(meta, spec)
    if shape == 'bed':
        return _bed_faces(meta)
    if shape == 'chest':
        return _chest_faces(meta, links)
    if shape == 'ladder':
        # A flat picture close to the wall, visible from both sides.
        box = _px(0, 0, 15.2, 16, 16, 15.2)
        return [face.rotated(meta) for face in _box_faces(box, spec, (0, 1, 2, 3))]
    if shape == 'farmland' and meta:
        spec = (spec[3],) + spec[1:]
    boxes = parts(block_id, meta, links)
    if not boxes:
        return None
    result = []
    for i, box in enumerate(boxes):
        skip = ()
        if shape == 'stairs' and i == 1:
            skip = (1,)
        result += _box_faces(box, spec, skip)
    return result


def _door_faces(meta, spec):
    """Return half a door. The texture has its hinges on the left."""
    box, = parts(blocks.OAK_DOOR, meta, 0)
    tile = spec[0] if meta & UPPER else spec[1]
    thin = box[3] - box[0] < 0.5
    # Seen from where it was placed, a closed door has its hinges on the left.
    turn = meta & 3
    if meta & OPEN:
        turn += 3 if meta & RIGHT_HINGE else 1
    outside = {0: 4, 1: 2, 2: 5, 3: 3}[turn % 4]
    flipped = bool(meta & RIGHT_HINGE) != bool(meta & OPEN)
    result = []
    for face in _box_faces(box, (tile,) * 3):
        if face.side in ((2, 3) if thin else (4, 5)):
            mirror = flipped != (face.side != outside)
            face.region = (1.0, 0.0, 0.0, 1.0) if mirror else (0.0, 0.0, 1.0, 1.0)
        result.append(face)
    return result


@lru_cache(maxsize=None)
def mesh(block_id, meta=0, links=0):
    """Return (vertices, atlas coordinates, shades) of a block that is not a cube.

    Vertices go four by four and are measured from the center of the cell.
    """
    quads = faces(block_id, meta, links)
    if quads is not None:
        vertices = np.array([f.corners for f in quads], np.float32).reshape(-1, 3) - 0.5
        uv = np.array([f.atlas_coordinates() for f in quads], np.float32).reshape(-1, 2)
        return vertices, uv, np.repeat(np.array([SIDE_SHADE[f.side] for f in quads], np.float32), 4)
    shape = blocks.shape(block_id)
    texture = blocks.texture(block_id)
    if shape == 'torch':
        vertices, uv = _torch(block_id, meta, texture)
    elif shape == 'crop':
        vertices, uv = _crop(meta)
    elif shape == 'stem':
        vertices, uv = _stem(meta, texture)
    else:
        vertices, uv = cross_vertices(0, 0, 0), list(texture[:8]) * 4
    vertices = np.array(vertices, np.float32).reshape(-1, 3)
    return vertices, np.array(uv, np.float32).reshape(-1, 2), np.ones(len(vertices), np.float32)


# Plants on farmland, whose top is a pixel below the top of its cell.
_LOWERED = 1 / 16.0


def _crop(meta):
    """Return four rows of wheat, crossed like a # sign."""
    texture = tex_coord(*slot('wheat_stage%d' % min(meta, 7)))
    vertices, uv = [], []
    for at in (-0.25, 0.25):
        for corners in (((at, -0.5), (at, 0.5)), ((-0.5, at), (0.5, at))):
            # Seen from both sides.
            for (ax, az), (bx, bz) in (corners, corners[::-1]):
                vertices += [(ax, -0.5, az), (bx, -0.5, bz), (bx, 0.5, bz), (ax, 0.5, az)]
                uv += texture
    return np.array(vertices) - (0, _LOWERED, 0), uv


def _stem(meta, texture):
    """Return a stem that rises as it grows, showing the top of its texture."""
    height = (min(meta, 7) + 1) / 8.0
    vertices = np.array(cross_vertices(0, 0, 0)).reshape(-1, 3)
    vertices[:, 1] = (vertices[:, 1] + 0.5) * height - 0.5 - _LOWERED
    uv = np.array(texture[:8]).reshape(-1, 2)
    uv[:2, 1] = uv[2, 1] - (uv[2, 1] - uv[0, 1]) * height
    return vertices, np.tile(uv, (4, 1))


def _torch(block_id, meta, texture):
    u0, v0, u1, _, _, v1 = tex_coord(*blocks.BLOCKS[block_id]['tex_spec'][0])[:6]
    du, dv = (u1 - u0) / 16.0, (v1 - v0) / 16.0
    # The stick's top is the 2x2 pixel square below its tip.
    a, b, c, d = u0 + 7 * du, v0 + 8 * dv, u0 + 9 * du, v0 + 10 * dv
    vertices, uv = torch_vertices(0, 0, 0), list(texture[:8]) * 4 + [a, b, c, b, c, d, a, d]
    if meta:
        # On a wall: raised, with the bottom against the wall and leaning out.
        dx, dz = DIRECTIONS[meta - 1]
        for i in range(0, len(vertices), 3):
            away = -0.5 + 0.4 * (vertices[i + 1] + 0.5)
            vertices[i] += dx * away
            vertices[i + 1] += 0.2
            vertices[i + 2] += dz * away
    return vertices, uv


# ----------------------------------------------------------------------
# Boxes
# ----------------------------------------------------------------------

@lru_cache(maxsize=None)
def collision(block_id, meta=0, links=0):
    """Return the boxes that stop the player. They can be taller than the cell."""
    shape = blocks.shape(block_id)
    if shape == 'fence':
        # Too tall to jump over.
        return tuple([_px(6, 0, 6, 10, 24, 10)] + [
            rotate(_px(6, 0, 0, 10, 24, 6), turn) for turn in _linked(links)])
    if shape == 'gate':
        return () if meta & OPEN else (rotate(_px(0, 0, 6, 16, 24, 10), meta),)
    boxes = parts(block_id, meta, links)
    if boxes:
        return tuple(boxes)
    return (FULL,) if blocks.is_solid(block_id) else ()


@lru_cache(maxsize=None)
def selection(block_id, meta=0, links=0):
    """Return the box used to aim at a block and to outline it."""
    shape = blocks.shape(block_id)
    if shape == 'layer':
        return 0.0, 0.0, 0.0, 1.0, 0.125, 1.0
    if shape == 'torch':
        if meta:
            return rotate((0.35, 0.2, 0.7, 0.65, 0.8, 1.0), meta - 1)
        return 0.4, 0.0, 0.4, 0.6, 0.6, 0.6
    if shape == 'cross' and block_id not in (blocks.COBWEB, blocks.SUGAR_CANE):
        return 0.15, 0.0, 0.15, 0.85, 0.8, 0.85
    if shape == 'gate':
        return rotate(_px(0, 0, 6, 16, 16, 10), meta)
    if shape in ('crop', 'stem'):
        side = 0.0 if shape == 'crop' else 0.375
        # Easy to aim at from the start.
        height = max(0.25, (min(meta, 7) + 1) / 8.0 - _LOWERED)
        return side, 0.0, side, 1 - side, height, 1 - side
    boxes = parts(block_id, meta, links)
    if boxes:
        return tuple(min(b[a] for b in boxes) for a in range(3)) + tuple(
            max(b[a] for b in boxes) for a in range(3, 6))
    return FULL


def support(block_id, meta=0):
    """Return the offset of the cell that holds a block up, or None."""
    shape = blocks.shape(block_id)
    if shape == 'torch':
        return offset(meta + 1) if meta else (0, -1, 0)
    if shape in ('ladder', 'trapdoor'):
        return offset(meta + 2)
    if shape == 'door':
        return None if meta & UPPER else (0, -1, 0)
    return (0, -1, 0) if blocks.needs_ground(block_id) else None


def _joins():
    """Return which blocks connect to which, as a [block, neighbor] table."""
    table = np.zeros((256, 256), bool)
    for block_id in blocks.BLOCKS:
        shape = blocks.shape(block_id)
        for other in blocks.BLOCKS:
            kind = blocks.shape(other)
            if shape == 'fence':
                table[block_id, other] = other == block_id or kind == 'gate' or blocks.is_opaque(other)
            elif shape == 'pane':
                table[block_id, other] = kind == 'pane' or other == blocks.GLASS or blocks.is_opaque(other)
            elif shape == 'chest':
                table[block_id, other] = other == block_id
    return table


JOINS = _joins()
# Blocks that connect to something.
LINKING = JOINS.any(1)
_LINKS = {int(b): frozenset(np.flatnonzero(JOINS[b]).tolist()) for b in np.flatnonzero(LINKING)}


def links(world, position, block_id):
    """Return which neighbors a block connects to, one bit per direction."""
    joined = _LINKS.get(block_id)
    if joined is None:
        return 0
    x, y, z = position
    return sum(1 << turn for turn, (dx, dz) in enumerate(DIRECTIONS)
               if world.get((x + dx, y, z + dz)) in joined)


def collision_at(world, position):
    """Return the collision boxes of a cell of the world."""
    block_id, meta = world.state(position)
    if not block_id:
        return ()
    return collision(block_id, meta, links(world, position, block_id))


def selection_at(world, position):
    """Return the box to aim at in a cell of the world."""
    block_id, meta = world.state(position)
    return selection(block_id, meta, links(world, position, block_id))


@lru_cache(maxsize=None)
def item_faces(block_id):
    """Return the faces of a block as an item, or None if it is a cube or flat."""
    shape = blocks.shape(block_id)
    if shape == 'fence':
        # Two posts joined together.
        spec = blocks.BLOCKS[block_id]['tex_spec']
        boxes = (6, 0, 0, 10, 16, 4), (7, 13, 4, 9, 15, 12), (7, 5, 4, 9, 7, 12), (6, 0, 12, 10, 16, 16)
        return tuple(face for box in boxes for face in _box_faces(_px(*box), spec))
    if shape == 'bed':
        # Both halves, made smaller to fit.
        result = []
        for half, shift in ((HEAD, 0), (0, 1)):
            for face in _bed_faces(half):
                corners = tuple((0.2 + 0.6 * x, 0.15 + 0.6 * y, 0.6 * (z + shift) - 0.1) for x, y, z in face.corners)
                result.append(Face(corners, face.tile, face.region, face.side))
        return tuple(result)
    if shape in ('slab', 'stairs', 'gate', 'trapdoor', 'chest'):
        return tuple(faces(block_id))
    return None
