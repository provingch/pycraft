"""The sky: its colors along the day, sun, moon, stars and clouds, with the values of Minecraft.

``time_of_day`` goes from 0 to 1: 0 is dawn, 0.25 noon, 0.5 dusk, 0.75 midnight.
"""

import functools
import math
import random
import time

import numpy as np
import pyglet
from pyglet.gl import *

from .meshes import compile_quads
from .utils import daylight  # noqa: F401, the rules of the game read it from here

TICKS = 24000
# Over the head and at the horizon, by day; and what is left of them at night.
SKY, FOG = (0x78 / 255.0, 0xa7 / 255.0, 1.0), (0xc0 / 255.0, 0xd8 / 255.0, 1.0)
NIGHT_FOG, NIGHT_CLOUDS = (0.059, 0.059, 0.086), (0.098, 0.098, 0.149)
# When the light of the sun and the colors change: (tick, how much of the day there is).
LIGHT = ((730, 1.0), (11270, 1.0), (13140, 0.0), (22860, 0.0))
COLORS = ((133, 1.0), (11867, 1.0), (13670, 0.0), (22330, 0.0))
STARS = ((92, 0.037), (627, 0.0), (11373, 0.0), (11732, 0.016), (11959, 0.044), (12399, 0.143), (12729, 0.258),
         (13228, 0.5), (22772, 0.5), (23032, 0.364), (23356, 0.225), (23758, 0.101))
# The glow where the sun rises and sets: (tick, alpha, red, green, blue).
GLOW = tuple((tick,) + tuple(value >> shift & 255 for shift in (24, 16, 8, 0)) for tick, value in (
    (71, 0x5fefa333), (310, 0x29f5ba33), (565, 0x06fbd433), (730, 0x00ffe533), (11270, 0x00ffe533),
    (11397, 0x04fcd833), (11522, 0x0ff9cb33), (11690, 0x29f5ba33), (11929, 0x5fefa333), (12243, 0xb1e78733),
    (12358, 0xcce47e33), (12512, 0xe9e07233), (12613, 0xf6dd6b33), (12732, 0xfeda6333), (12841, 0xfed75c33),
    (13035, 0xecd25133), (13252, 0xc1cc4733), (13775, 0x36be3733), (13888, 0x1fbb3533), (14039, 0x09b73333),
    (14192, 0x00b33333), (21807, 0x00b23333), (21961, 0x09b73333), (22112, 0x1fbb3533), (22225, 0x36be3733),
    (22748, 0xc1cc4733), (22965, 0xecd25133), (23159, 0xfed75c33), (23272, 0xfeda6333), (23488, 0xe9e07233),
    (23642, 0xcce47e33), (23757, 0xb1e78733)))

# Inside the far plane of the shortest render distance.
SKY_DISTANCE = 40.0

# Clouds: how high they are, the size of a cell of their picture and how far they move each second.
CLOUD_HEIGHT, CLOUD_CELL, CLOUD_SPEED = 192.33, (12.0, 4.0, 12.0), 0.6
CLOUD_ALPHA = 0.8
# Cells along a piece of cloud drawn at once, and how far clouds are seen.
CLOUD_PIECE, CLOUD_RANGE = 64, 1536.0


def _mix(a, b, amount):
    return tuple(x + (y - x) * amount for x, y in zip(a, b))


@functools.lru_cache(16)
def _along(track, time_of_day):
    """Return the values of a track at some time, between its points, which go round with the day."""
    tick = time_of_day % 1.0 * TICKS
    points = [(track[-1][0] - TICKS,) + track[-1][1:]] + list(track) + [(track[0][0] + TICKS,) + track[0][1:]]
    for before, after in zip(points, points[1:]):
        if before[0] <= tick <= after[0]:
            return _mix(before[1:], after[1:], (tick - before[0]) / max(1.0, after[0] - before[0]))


def light(time_of_day):
    """Return how much the sun lights what is seen: 1 by day, 0 at night. The rules of the game use ``daylight``."""
    return _along(LIGHT, time_of_day)[0]


def sky_color(time_of_day):
    """Return the color over the head."""
    return _mix((0.0, 0.0, 0.0), SKY, _along(COLORS, time_of_day)[0])


def fog_color(time_of_day, chunks, ahead=None):
    """Return the color of the distance, seeing some ``chunks`` away, when looking ``ahead``."""
    day = _along(COLORS, time_of_day)[0]
    color = tuple(c * n for c, n in zip(FOG, _mix(NIGHT_FOG, (1.0, 1.0, 1.0), day)))
    if ahead is not None:
        # Towards the sun, the distance takes its glow.
        alpha, *glow = [c / 255.0 for c in _along(GLOW, time_of_day)]
        color = _mix(color, glow, max(0.0, ahead[0] * _side(time_of_day)) * alpha)
    # The further one sees, the more it looks like the sky.
    return _mix(color, sky_color(time_of_day), 1 - (0.25 + 0.75 * min(chunks, 32) / 32.0) ** 0.25)


def _side(time_of_day):
    """Return which way the sun is: 1 towards +x in the morning, and -1."""
    return 1 if (time_of_day + 0.25) % 1.0 < 0.5 else -1


def _turn(time_of_day):
    """Return how far the sun has turned, in degrees: slower near noon and midnight."""
    day = (time_of_day - 0.25) % 1.0
    return (day + (0.5 - math.cos(day * math.pi) / 2 - day) / 3 + 0.25) * 360


def _star_vertices():
    """Return small squares all around, each turned its own way."""
    rng = random.Random(10842)
    vertices = []
    for _ in range(1500):
        v = np.array([rng.uniform(-1, 1) for _ in range(3)])
        size, turn = (0.15 + rng.random() * 0.1) * SKY_DISTANCE / 100, rng.random() * 2 * math.pi
        length = math.sqrt(v.dot(v))
        if not 0.1 < length < 1:
            continue
        v /= length
        side = np.cross(v, (0.0, 1.0, 0.0) if abs(v[1]) < 0.9 else (1.0, 0.0, 0.0))
        side /= math.sqrt(side.dot(side))
        up = np.cross(v, side)
        for corner in range(4):
            angle = turn + corner * math.pi / 2
            vertices.append(v * SKY_DISTANCE + (side * math.cos(angle) + up * math.sin(angle)) * size * math.sqrt(2))
    return (GLfloat * (len(vertices) * 3))(*np.concatenate(vertices))


_STARS = _star_vertices()
# The dome over the head: its rings, as parts of how far one sees, and the points of its faces with their rings.
_RINGS = [i / 12.0 for i in range(13)]
_ANGLES = [i * math.pi / 12 for i in range(25)]
_DOME, _DOME_RINGS = [], []
for _ring in range(12):
    for _first, _second in zip(_ANGLES, _ANGLES[1:]):
        for _part, _angle in ((0, _first), (1, _first), (1, _second), (0, _second)):
            _DOME += [math.cos(_angle) * _RINGS[_ring + _part], 16.0, math.sin(_angle) * _RINGS[_ring + _part]]
            _DOME_RINGS.append(_ring + _part)
_DOME = (GLfloat * len(_DOME))(*_DOME)


def draw(gui, time_of_day, position, chunks, tint, fog, clear=1.0):
    """Draw the sky around the camera, behind everything else.

    ``tint`` changes its colors with the weather, ``fog`` is the color of the distance, and clouds hide what
    shines when it isn't ``clear``.
    """
    glPushMatrix()
    glTranslatef(*position)
    glDisable(GL_FOG)
    glDisable(GL_CULL_FACE)
    glDepthMask(GL_FALSE)
    _draw_dome(tint(sky_color(time_of_day)), fog, chunks * 16.0)
    glEnable(GL_BLEND)
    _draw_glow(time_of_day, clear)
    glRotatef(_turn(time_of_day), 0, 0, 1)
    # Additive, so the black background of the textures disappears.
    glBlendFunc(GL_SRC_ALPHA, GL_ONE)
    stars = _along(STARS, time_of_day)[0] * clear
    if stars > 0:
        glColor4f(1, 1, 1, stars)
        glEnableClientState(GL_VERTEX_ARRAY)
        glVertexPointer(3, GL_FLOAT, 0, _STARS)
        glDrawArrays(GL_QUADS, 0, len(_STARS) // 3)
        glDisableClientState(GL_VERTEX_ARRAY)
    _draw_body(gui.texture('environment/celestial/sun') or gui.texture('environment/sun'), 1, 12.0, clear)
    _draw_body(gui.texture('environment/celestial/moon/full_moon'), -1, 8.0, clear)
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
    glDisable(GL_BLEND)
    glDepthMask(GL_TRUE)
    glEnable(GL_CULL_FACE)
    glEnable(GL_FOG)
    glPopMatrix()
    glColor4f(1, 1, 1, 1)


def _draw_dome(sky, fog, far):
    """Draw a flat ceiling a bit over the head, which turns into the color of the distance towards the horizon."""
    rings = np.array([_mix(sky, fog, min(1.0, math.hypot(part * far, 16.0) / far)) for part in _RINGS], np.float32)
    colors = rings[_DOME_RINGS].tobytes()
    glPushMatrix()
    glScalef(far, 1, far)
    glEnableClientState(GL_VERTEX_ARRAY)
    glEnableClientState(GL_COLOR_ARRAY)
    glVertexPointer(3, GL_FLOAT, 0, _DOME)
    glColorPointer(3, GL_FLOAT, 0, colors)
    glDrawArrays(GL_QUADS, 0, len(_DOME_RINGS))
    glDisableClientState(GL_COLOR_ARRAY)
    glDisableClientState(GL_VERTEX_ARRAY)
    glPopMatrix()


def _draw_glow(time_of_day, clear):
    """Draw the glow of the horizon where the sun rises or sets."""
    alpha, red, green, blue = [c / 255.0 for c in _along(GLOW, time_of_day)]
    if alpha * clear <= 0:
        return
    side, size = _side(time_of_day), SKY_DISTANCE / 130
    vertices, colors = [side * 100 * size, 0.0, 0.0], [red, green, blue, alpha * clear]
    for i in range(17):
        angle = i * math.pi / 8
        vertices += [side * math.cos(angle) * 120 * size, math.cos(angle) * 40 * alpha * size,
                     math.sin(angle) * 120 * size]
        colors += [red, green, blue, 0.0]
    pyglet.graphics.draw(18, GL_TRIANGLE_FAN, ('v3f', vertices), ('c4f', colors))


def _draw_body(texture, side, size, clear=1.0):
    """Draw the sun (side 1, towards +x before rotating) or the moon (-1)."""
    x = SKY_DISTANCE * side
    data = [('v3f', (x, -size, -size, x, size, -size, x, size, size, x, -size, size))]
    glColor4f(1, 1, 1, clear)
    if texture is not None:
        u, v = texture.tex_coords[6], texture.tex_coords[7]
        data.append(('t2f', (0, 0, u, 0, u, v, 0, v)))
        glEnable(texture.target)
        glBindTexture(texture.target, texture.id)
    pyglet.graphics.draw(4, GL_QUADS, *data)
    if texture is not None:
        glDisable(texture.target)


# ----------------------------------------------------------------------
# Clouds
# ----------------------------------------------------------------------

_CLOUD_FACES = tuple((side, shade, np.array(corners, np.float32)) for side, shade, corners in (
    # Which way it looks, as (x, z) when it is a wall, its shade and its corners.
    (None, 1.0, ((0, 1, 1), (1, 1, 1), (1, 1, 0), (0, 1, 0))),
    (None, 0.7, ((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1))),
    ((-1, 0), 0.9, ((0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0))),
    ((1, 0), 0.9, ((1, 0, 1), (1, 0, 0), (1, 1, 0), (1, 1, 1))),
    ((0, 1), 0.8, ((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1))),
    ((0, -1), 0.8, ((1, 0, 0), (0, 0, 0), (0, 1, 0), (1, 1, 0)))))
_VERTEX = np.dtype([('uv', np.float32, 2), ('color', np.uint8, 4), ('position', np.float32, 3)])


class Clouds(object):
    """The clouds of a picture where each point is a cell of cloud, repeated in every direction."""

    def __init__(self, image):
        """``image`` is the picture, as a pyglet image, or None to have no clouds."""
        self.pieces, self.cells = {}, None
        # Everything seen from a piece, in a list: (the piece, the list).
        self.seen = None, None
        if image is None:
            return
        data = image.get_image_data()
        alpha = np.frombuffer(bytes(data.get_data('RGBA', -data.width * 4)), np.uint8).reshape(
            data.height, data.width, 4)[..., 3]
        # By [z, x].
        self.cells = alpha > 10
        self.size = data.width, data.height

    def _piece(self, px, pz):
        """Return the display list of a piece of the picture."""
        key = px % (self.size[0] // CLOUD_PIECE), pz % (self.size[1] // CLOUD_PIECE)
        if key not in self.pieces:
            here = (slice(key[1] * CLOUD_PIECE, (key[1] + 1) * CLOUD_PIECE),
                    slice(key[0] * CLOUD_PIECE, (key[0] + 1) * CLOUD_PIECE))
            parts = []
            for side, shade, corners in _CLOUD_FACES:
                seen = self.cells
                if side is not None:
                    seen = seen & ~np.roll(self.cells, (-side[1], -side[0]), (0, 1))
                z, x = np.nonzero(seen[here])
                part = np.zeros((x.size, 4), _VERTEX)
                part['color'] = (int(shade * 255),) * 3 + (255,)
                part['position'] = (corners + np.stack((x, np.zeros_like(x), z), -1)[:, None]) * CLOUD_CELL
                parts.append(part.ravel())
            quads = np.concatenate(parts)
            self.pieces[key] = compile_quads(quads) if quads.size else 0
        return self.pieces[key]

    def _around(self, px, pz):
        """Return the display list of all the clouds seen from a piece, moved only when passing to another."""
        if self.seen[0] == (px, pz):
            return self.seen[1]
        width = CLOUD_PIECE * CLOUD_CELL[0]
        reach = int(CLOUD_RANGE // width) + 1
        around = [(x, z, self._piece(px + x, pz + z)) for x in range(-reach, reach + 1) for z in range(-reach, reach + 1)
                  if math.hypot(x, z) * width < CLOUD_RANGE + width]
        if self.seen[1] is None:
            self.seen = None, glGenLists(1)
        glNewList(self.seen[1], GL_COMPILE)
        # First only how far they are, so that nothing is seen through them but the sky.
        for solid in (GL_FALSE, GL_TRUE):
            glColorMask(solid, solid, solid, solid)
            for x, z, piece in around:
                if piece:
                    glPushMatrix()
                    glTranslatef(x * width, 0, z * width)
                    glCallList(piece)
                    glPopMatrix()
        glEndList()
        self.seen = (px, pz), self.seen[1]
        return self.seen[1]

    def draw(self, position, time_of_day, tint, fog):
        """Draw the clouds seen from ``position``, once everything solid is drawn."""
        if self.cells is None:
            return
        shift = time.time() * CLOUD_SPEED % (self.size[0] * CLOUD_CELL[0])
        width = CLOUD_PIECE * CLOUD_CELL[0]
        px, pz = int((position[0] + shift) // width), int(position[2] // width)
        clouds = self._around(px, pz)
        color = tint(_mix(NIGHT_CLOUDS, (1.0, 1.0, 1.0), _along(COLORS, time_of_day)[0]))
        # The lists hold the shade of each face; the light of the day multiplies it, as a white texture would.
        glPushAttrib(GL_ENABLE_BIT | GL_FOG_BIT | GL_LIGHTING_BIT)
        glEnable(GL_BLEND)
        glEnable(GL_CULL_FACE)
        glFogfv(GL_FOG_COLOR, (GLfloat * 4)(*fog, 1))
        glFogf(GL_FOG_START, 0.0)
        glFogf(GL_FOG_END, CLOUD_RANGE)
        glEnable(GL_LIGHTING)
        glDisable(GL_LIGHT0)
        # Only this light, on the color of each point.
        glLightModelfv(GL_LIGHT_MODEL_AMBIENT, (GLfloat * 4)(*color, 1))
        glColorMaterial(GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE)
        glEnable(GL_COLOR_MATERIAL)
        glBlendColor(0, 0, 0, CLOUD_ALPHA)
        glBlendFunc(GL_CONSTANT_ALPHA, GL_ONE_MINUS_CONSTANT_ALPHA)
        glDepthFunc(GL_LEQUAL)
        glPushMatrix()
        glTranslatef(px * width - shift, CLOUD_HEIGHT, pz * width)
        glCallList(clouds)
        glPopMatrix()
        glDepthFunc(GL_LESS)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        glPopAttrib()
        glColor4f(1, 1, 1, 1)
