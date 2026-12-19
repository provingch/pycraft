"""Geometry of every block: what is drawn, what collides and what is aimed at.

A block's look depends on its ID, its state (``meta``, one byte) and the
neighbors it connects to (``links``, one bit per direction). Boxes are
(x0, y0, z0, x1, y1, z1) inside the block's cell, from 0 to 1.

Directions are numbered clockwise: 0 north (-z), 1 east (+x), 2 south (+z) and
3 west (-x).
"""

import math
from functools import lru_cache

import numpy as np

from . import blocks
from .assets import slot
from .config import FACES
from .geometry import cross_vertices, tex_coord, torch_vertices

DIRECTIONS = ((0, -1), (1, 0), (0, 1), (-1, 0))

FULL = (0.0, 0.0, 0.0, 1.0, 1.0, 1.0)

# Bits added to the direction in the state of doors, trapdoors and gates.
OPEN = 4
UPPER = 8
RIGHT_HINGE = 16
# An end portal frame with an eye of ender.
EYE = 4
# The layers of the dragon egg, from the top.
EGG = ((6, 15, 6, 10, 16, 10), (5, 14, 5, 11, 15, 11), (5, 13, 5, 11, 14, 11), (3, 11, 3, 13, 13, 13),
       (2, 8, 2, 14, 11, 14), (1, 3, 1, 15, 8, 15), (2, 1, 2, 14, 3, 14), (3, 0, 3, 13, 1, 13))
# Held open by redstone.
POWERED = 32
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
    if shape == 'table':
        return [_px(0, 0, 0, 16, 12, 16)]
    if shape == 'stand':
        return [_px(0, 0, 0, 16, 2, 16), _px(7, 2, 7, 9, 14, 9)]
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
    if shape == 'pad':
        return [_px(0, 0, 0, 16, 0.25, 16)]
    if shape == 'button':
        return [rotate(_px(5, 6, 15 if meta & 8 else 14, 11, 10, 16), meta)]
    if shape == 'plate':
        return [_px(1, 0, 1, 15, 0.5 if meta else 1, 15)]
    if shape == 'repeater':
        return [_px(0, 0, 0, 16, 2, 16)]
    if shape == 'cake':
        # The state is how many slices were eaten, from the west.
        return [_px(1 + 2 * meta, 0, 1, 15, 8, 15)]
    if shape == 'portal':
        return [rotate(_px(0, 0, 6, 16, 16, 10), meta)]
    if shape == 'frame':
        # With an eye of ender on top, if it has one.
        return [_px(0, 0, 0, 16, 13, 16)] + ([_px(4, 13, 4, 12, 16, 12)] if meta & EYE else [])
    if shape == 'end_portal':
        return [_px(0, 0, 0, 16, 12, 16)]
    if shape == 'egg':
        return [_px(*box) for box in EGG]
    if shape in ('piston', 'piston_head'):
        return [_turn_box(box, meta & FACING) for box in _piston_boxes(block_id, meta)]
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


def _wire_faces(meta, links):
    """Return redstone dust: a line to each side, also up the walls (bits 4 to 7)."""
    level = (meta + 4) // 5
    dot, line = slot('redstone_dot_%d' % level), slot('redstone_line_%d' % level)
    turns = _linked(links)
    if len(turns) == 1:
        turns.append((turns[0] + 2) % 4)
    result = []
    for turn in turns:
        half = (0.0, 1 / 64.0, 0.0, 1.0, 1 / 64.0, 0.5)
        result.append(Face(_corners(half, 0), line, _region(half, 0), 0).rotated(turn))
        if links >> 4 + turn & 1:
            wall = (0.0, 0.0, 1 / 64.0, 1.0, 1.0, 1 / 64.0)
            result.append(Face(_corners(wall, 4), line, _region(wall, 4), 4).rotated(turn))
    if len(turns) != 2 or (turns[0] - turns[1]) % 2:
        box = (0.0, 1.3 / 64, 0.0, 1.0, 1.3 / 64, 1.0)
        result.append(Face(_corners(box, 0), dot, _region(box, 0), 0))
    return result


def _moved(face, change):
    """Apply a change of coordinates to a face and find which side it is now."""
    corners = tuple(change(*corner) for corner in face.corners)
    a, b, c = [np.array(corner) for corner in corners[:3]]
    normal = np.cross(b - a, c - b)
    side = int(np.argmax(np.array(FACES) @ normal))
    return Face(corners, face.tile, face.region, side)


def _stick_faces(box, tile):
    """Return the sides and top of a torch or lever, cut from its picture."""
    height = (box[4] - box[1]) * 16
    return [Face(_corners(box, i), tile, _px(7, 6, 9, 8) if i == 0 else _px(7, 6, 9, 6 + height), i)
            for i in (0, 2, 3, 4, 5)]


def _lever_faces(meta):
    angle = math.radians(-45 if meta & 8 else 45)
    sin, cos = math.sin(angle), math.cos(angle)

    def tilt(x, y, z):
        y, z = y - 1 / 16.0, z - 0.5
        return x, y * cos - z * sin + 1 / 16.0, y * sin + z * cos + 0.5

    result = _box_faces(_px(5, 0, 4, 11, 3, 12), (blocks.BLOCKS[blocks.COBBLESTONE]['tex_spec'][0],) * 3)
    result += [_moved(face, tilt) for face in _stick_faces(_px(7, 1, 7, 9, 11, 9), slot('lever'))]
    if meta & 7 < 4:
        # From the floor to the wall.
        result = [_moved(face, lambda x, y, z: (x, z, 1 - y)) for face in result]
    return [face.rotated(meta & 3) for face in result]


def _repeater_faces(meta):
    on = bool(meta & 16)
    base = blocks.BLOCKS[blocks.SMOOTH_STONE]['tex_spec'][0]
    result = _box_faces(_px(0, 0, 0, 16, 2, 16), (slot('repeater_on' if on else 'repeater'), base, base))
    torch = slot('redstone_torch' if on else 'redstone_torch_off')
    # The second torch moves away with the delay.
    for z in (2, 6 + 2 * (meta >> 2 & 3)):
        result += _stick_faces(_px(7, 2, z, 9, 7, z + 2), torch)
    return [face.rotated(meta & 3) for face in result]


def _stand_faces(meta):
    """Return a brewing stand. Each bit of the state is a bottle in it."""
    stand, base = slot('brewing_stand'), slot('brewing_stand_base')
    result = _box_faces(_px(7, 0, 7, 9, 14, 9), (stand,) * 3)
    diagonal = math.sqrt(0.5)
    # The foot of each arm, and where the arm goes.
    for i, (foot, (dx, dz)) in enumerate(((_px(9, 0, 5, 15, 2, 11), (1.0, 0.0)),
                                          (_px(1, 0, 1, 7, 2, 7), (-diagonal, -diagonal)),
                                          (_px(1, 0, 9, 7, 2, 15), (-diagonal, diagonal)))):
        result += _box_faces(foot, (base,) * 3)
        near, far = (0.5, 0.5), (0.5 + dx / 2, 0.5 + dz / 2)
        # The left half of the picture has a bottle and the right one doesn't.
        outside = 0.0 if meta >> i & 1 else 1.0
        for a, b, left, right in ((near, far, 0.5, outside), (far, near, outside, 0.5)):
            corners = (a[0], 0.0, a[1]), (b[0], 0.0, b[1]), (b[0], 1.0, b[1]), (a[0], 1.0, a[1])
            result.append(Face(corners, stand, (left, 0.0, right, 1.0), 4))
    return result


# Turns of a slope from one that goes up to the north.
_RISE_TURNS = {4: 0, 2: 1, 5: 2, 3: 3}
_RAIL_TEXTURES = {blocks.RAIL: 'rail', blocks.POWERED_RAIL: 'powered_rail', blocks.DETECTOR_RAIL: 'detector_rail'}


def rail_shape(block_id, meta):
    """Return the shape of a rail. Those that can't turn keep a bit for being on."""
    return meta if block_id == blocks.RAIL else meta & 7


def _rail_faces(block_id, meta):
    """Return a rail: flat, turning, or going up one block."""
    form = rail_shape(block_id, meta)
    name = _RAIL_TEXTURES[block_id] + ('_on' if block_id != blocks.RAIL and meta & 8 else '')
    flat = (0.0, 1 / 16.0, 0.0, 1.0, 1 / 16.0, 1.0)
    if form >= 6:
        return [Face(_corners(flat, 0), slot('rail_corner'), _region(flat, 0), 0).rotated(form - 6)]
    if form < 2:
        return [Face(_corners(flat, 0), slot(name), _region(flat, 0), 0).rotated(form)]
    corners = tuple((x, y + 1 - z, z) for x, y, z in _corners(flat, 0))
    return [Face(corners, slot(name), _region(flat, 0), 0).rotated(_RISE_TURNS[form])]


# Bits of the state of pistons: the side they face, in the order of FACES, and
# whether they are out. Heads keep the second bit for being sticky.
FACING = 7
PUSHED = 8


def _from_up(facing):
    """Return the change that turns something facing up to face another side."""
    return (
        lambda x, y, z: (x, y, z),
        lambda x, y, z: (x, 1 - y, 1 - z),
        lambda x, y, z: (1 - y, x, z),
        lambda x, y, z: (y, 1 - x, z),
        lambda x, y, z: (x, 1 - z, y),
        lambda x, y, z: (x, z, 1 - y),
    )[facing]


def _turn_box(box, facing):
    change = _from_up(facing)
    a, b = change(*box[:3]), change(*box[3:])
    return tuple(min(p, q) for p, q in zip(a, b)) + tuple(max(p, q) for p, q in zip(a, b))


def _piston_boxes(block_id, meta):
    """Return the boxes of a piston that is out, or of its head, facing up."""
    if blocks.shape(block_id) == 'piston':
        return [_px(0, 0, 0, 16, 12, 16)] if meta & PUSHED else [FULL]
    return [_px(0, 12, 0, 16, 16, 16), _px(6, 0, 6, 10, 12, 10)]


def _piston_faces(block_id, meta):
    """Return a piston, in or out, or its head."""
    side, bottom, face = slot('piston_side'), slot('piston_bottom'), slot('piston_top')
    sticky = slot('piston_top_sticky')
    if blocks.shape(block_id) == 'piston':
        top = face if block_id == blocks.PISTON else sticky
        result = _box_faces(_piston_boxes(block_id, meta)[0], (slot('piston_inner') if meta & PUSHED else top,
                                                                bottom, side))
    else:
        result = _box_faces(_px(0, 12, 0, 16, 16, 16), (sticky if meta & PUSHED else face, face, side))
        rod = _px(6, -4, 6, 10, 12, 10)
        for i in (2, 3, 4, 5):
            corners = _corners(rod, i)
            # The wood of the side, turned to run along the rod.
            result.append(Face(corners[1:] + corners[:1], side, (0.0, 0.0, 1.0, 0.25), i))
    change = _from_up(meta & FACING)
    return [_moved(face, change) for face in result]


# Measures of a sign, facing south: its board and the post of one that stands.
SIGN_BOARD = _px(0, 8, 7.33, 16, 16, 8.67)
SIGN_POST = _px(7.33, 0, 7.33, 8.67, 8, 8.67)
WALL_SIGN_BOARD = _px(0, 4, 0, 16, 12, 1.33)


def sign_turn(block_id, meta):
    """Return how far a sign is turned from facing south, in degrees clockwise seen from above."""
    return meta * 22.5 if block_id == blocks.SIGN else (meta - 2) * 90.0


def _sign_faces(block_id, meta):
    planks, log = blocks.BLOCKS[blocks.OAK_PLANKS]['tex_spec'], blocks.BLOCKS[blocks.OAK_LOG]['tex_spec']
    if block_id == blocks.SIGN:
        result = _box_faces(SIGN_BOARD, planks) + _box_faces(SIGN_POST, (log[2],) * 3, (0,))
    else:
        result = _box_faces(WALL_SIGN_BOARD, planks)
    angle = math.radians(sign_turn(block_id, meta))
    cos, sin = math.cos(angle), math.sin(angle)

    def turn(x, y, z):
        x, z = x - 0.5, z - 0.5
        return x * cos - z * sin + 0.5, y, x * sin + z * cos + 0.5

    return [_moved(face, turn) for face in result]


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
    if shape == 'wire':
        return _wire_faces(meta, links)
    if shape == 'lever':
        return _lever_faces(meta)
    if shape == 'stand':
        return _stand_faces(meta)
    if shape == 'repeater':
        return _repeater_faces(meta)
    if shape == 'rail':
        return _rail_faces(block_id, meta)
    if shape in ('piston', 'piston_head'):
        return _piston_faces(block_id, meta)
    if shape in ('sign', 'wall_sign'):
        return _sign_faces(block_id, meta)
    if shape in ('ladder', 'vine'):
        # A flat picture close to the wall, visible from both sides.
        box = _px(0, 0, 15.2, 16, 16, 15.2)
        return [face.rotated(meta & 3) for face in _box_faces(box, spec, (0, 1, 2, 3))]
    if shape == 'pad':
        return _box_faces(_px(0, 0.25, 0, 16, 0.25, 16), spec, (2, 3, 4, 5))
    if shape == 'end_portal':
        return _box_faces(_px(0, 12, 0, 16, 12, 16), spec, (1, 2, 3, 4, 5))
    if shape == 'egg':
        return [face for box in EGG for face in _box_faces(_px(*box), spec)]
    if shape == 'frame':
        result = _box_faces(_px(0, 0, 0, 16, 13, 16), spec)
        if meta & EYE:
            eye = slot('end_portal_frame_eye')
            result += _box_faces(_px(4, 13, 4, 12, 16, 12), (eye, eye, eye), (1,))
        return [face.rotated(meta & 3) for face in result]
    if shape == 'cactus':
        # The sides stand a pixel in, on the full top and bottom, as in Minecraft.
        return (_box_faces(FULL, spec, (2, 3, 4, 5)) + _box_faces(_px(1, 0, 0, 15, 16, 16), spec, (0, 1, 4, 5))
                + _box_faces(_px(0, 0, 1, 16, 16, 15), spec, (0, 1, 2, 3)))
    if shape == 'cake':
        result = _box_faces(parts(block_id, meta, links)[0], spec)
        if meta:
            result[2].tile = slot('cake_inner')
        return result
    if shape == 'farmland' and meta:
        spec = (spec[3],) + spec[1:]
    boxes = parts(block_id, meta, links)
    if not boxes:
        return None
    result = []
    for i, box in enumerate(boxes):
        # Only the two big sides of a portal are seen.
        skip = () if shape != 'portal' else (0, 1, 4, 5) if meta & 1 else (0, 1, 2, 3)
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
        vertices, uv = _crop(block_id, meta)
    elif shape == 'stem':
        vertices, uv = _stem(meta, texture)
    elif shape == 'fire':
        vertices, uv = _fire(meta)
    else:
        vertices, uv = cross_vertices(0, 0, 0), list(texture[:8]) * 4
    vertices = np.array(vertices, np.float32).reshape(-1, 3)
    return vertices, np.array(uv, np.float32).reshape(-1, 2), np.ones(len(vertices), np.float32)


# Plants on farmland, whose top is a pixel below the top of its cell.
_LOWERED = 1 / 16.0


def _crop(block_id, meta):
    """Return four rows of wheat or nether wart, crossed like a # sign."""
    name = 'wheat_stage%d' % min(meta, 7)
    if block_id == blocks.NETHER_WART_PLANT:
        name = 'nether_wart_stage%d' % (0, 1, 1, 2)[min(meta, 3)]
    texture = tex_coord(*slot(name))
    vertices, uv = [], []
    for at in (-0.25, 0.25):
        for corners in (((at, -0.5), (at, 0.5)), ((-0.5, at), (0.5, at))):
            # Seen from both sides.
            for (ax, az), (bx, bz) in (corners, corners[::-1]):
                vertices += [(ax, -0.5, az), (bx, -0.5, bz), (bx, 0.5, bz), (ax, 0.5, az)]
                uv += texture
    return np.array(vertices) - (0, _LOWERED, 0), uv


def _fire(meta):
    """Return flames: a bonfire on the ground, or sheets against the walls it climbs."""
    first, second = tex_coord(*slot('fire_0')), tex_coord(*slot('fire_1'))
    top = 1.4 - 0.5
    walls = meta >> 4
    vertices, uv = [], []
    for turn in range(4):
        dx, dz = DIRECTIONS[turn]
        # (how far from the center at the bottom and at the top, picture)
        sheets = [(0.49, 0.49, first)] if walls >> turn & 1 else [] if walls else [
            (0.49, 0.3, first), (0.1, -0.4, second)]
        for low, high, texture in sheets:
            a, b = (-dz * 0.5, dx * 0.5), (dz * 0.5, -dx * 0.5)
            for (ax, az), (bx, bz) in ((a, b), (b, a)):
                vertices += [(dx * low + ax, -0.5, dz * low + az), (dx * low + bx, -0.5, dz * low + bz),
                             (dx * high + bx, top, dz * high + bz), (dx * high + ax, top, dz * high + az)]
                uv += texture
    return np.array(vertices), uv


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
    if block_id != blocks.TORCH:
        # The picture has a glow around the stick, which is left out.
        sticks = _stick_faces(_px(7, 0, 7, 9, 10, 9), blocks.BLOCKS[block_id]['tex_spec'][0])
        vertices = [c - 0.5 for face in sticks for corner in face.corners for c in corner]
        uv = [c for face in sticks for pair in face.atlas_coordinates() for c in pair]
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
    if shape == 'cactus':
        # A little smaller than its cell, so that whoever stands against it is pricked.
        return (_px(1, 0, 1, 15, 15, 15),)
    if block_id == blocks.SOUL_SAND:
        # Feet sink a little.
        return (_px(0, 0, 0, 16, 14, 16),)
    boxes = parts(block_id, meta, links)
    if boxes and blocks.is_solid(block_id):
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
    if shape == 'cactus':
        return _px(1, 0, 1, 15, 16, 15)
    if shape == 'wire':
        return _px(0, 0, 0, 16, 1, 16)
    if shape == 'vine':
        return rotate(_px(0, 0, 15, 16, 16, 16), meta & 3)
    if shape == 'pad':
        return _px(0, 0, 0, 16, 1.5, 16)
    if shape == 'sign':
        return _px(4, 0, 4, 12, 16, 12)
    if shape == 'wall_sign':
        return rotate(WALL_SIGN_BOARD, meta - 2)
    if shape == 'rail':
        return (0.0, 0.0, 0.0, 1.0, 0.5, 1.0) if 2 <= rail_shape(block_id, meta) <= 5 else _px(0, 0, 0, 16, 2, 16)
    if shape == 'lever':
        return _px(4, 0, 4, 12, 10, 12) if meta & 7 >= 4 else rotate(_px(5, 3, 8, 11, 13, 16), meta)
    if shape in ('crop', 'stem'):
        side = 0.0 if shape == 'crop' else 0.375
        # Easy to aim at from the start.
        ripe = 3 if block_id == blocks.NETHER_WART_PLANT else 7
        height = max(0.25, (min(meta, ripe) + 1) / (ripe + 1.0) - _LOWERED)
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
    if shape == 'lever' and meta & 7 >= 4:
        return 0, -1, 0
    if shape in ('ladder', 'trapdoor', 'lever', 'button', 'wall_sign'):
        return offset(meta + 2)
    if shape == 'vine':
        # Held by the wall behind, or hanging from the vine above.
        return (0, 1, 0) if meta & 4 else offset((meta & 3) + 2)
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


# Blocks that redstone dust reaches out to. Repeaters only at their ends.
WIRE_JOINS = blocks.POWER_BLOCKS - {blocks.REPEATER}


def wired(world, position):
    """Return the other wires connected to a wire, also one block up or down."""
    x, y, z = position
    found = []
    covered = blocks.is_opaque(world.get((x, y + 1, z)))
    for dx, dz in DIRECTIONS:
        beside = world.get((x + dx, y, z + dz))
        if beside == blocks.REDSTONE_WIRE:
            found.append((x + dx, y, z + dz))
        elif not blocks.is_opaque(beside):
            if world.get((x + dx, y - 1, z + dz)) == blocks.REDSTONE_WIRE:
                found.append((x + dx, y - 1, z + dz))
        elif not covered and world.get((x + dx, y + 1, z + dz)) == blocks.REDSTONE_WIRE:
            found.append((x + dx, y + 1, z + dz))
    return found


def wire_links(world, position):
    """Return the directions a wire goes to, one bit each."""
    x, y, z = position
    result = 0
    for cx, _, cz in wired(world, position):
        result |= 1 << DIRECTIONS.index((cx - x, cz - z))
    for turn, (dx, dz) in enumerate(DIRECTIONS):
        beside, meta = world.state((x + dx, y, z + dz))
        if beside in WIRE_JOINS or (beside == blocks.REPEATER and (meta - turn) % 2 == 0):
            result |= 1 << turn
    return result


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
    if shape == 'button':
        return tuple(_box_faces(_px(5, 6, 6, 11, 10, 10), blocks.BLOCKS[block_id]['tex_spec']))
    if shape in ('slab', 'stairs', 'gate', 'trapdoor', 'chest', 'plate', 'repeater', 'table', 'piston', 'cactus'):
        return tuple(faces(block_id))
    return None
