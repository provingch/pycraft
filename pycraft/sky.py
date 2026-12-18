"""Time of day: daylight, sky colors, sun, moon and stars.

``time_of_day`` goes from 0 to 1: 0 is dawn, 0.25 noon, 0.5 dusk, 0.75 midnight.
"""

import math
import random

import pyglet
from pyglet.gl import *

DAY = (0.5, 0.69, 1.0)
NIGHT = (0.01, 0.01, 0.05)
DUSK = (0.8, 0.45, 0.25)

# Inside the far plane of the shortest render distance.
SKY_DISTANCE = 40.0


def daylight(time_of_day):
    """Return how bright the sun is, from 0 at night to 1 during the day."""
    return max(0.0, min(1.0, math.sin(time_of_day * math.pi * 2) * 2 + 0.5))


def _mix(a, b, amount):
    return tuple(x + (y - x) * amount for x, y in zip(a, b))


def sky_color(time_of_day):
    t = time_of_day % 1.0
    color = _mix(NIGHT, DAY, daylight(t))
    # Orange tint around sunrise (t = 0 or 1) and sunset.
    distance = min(t, 1.0 - t, abs(t - 0.5))
    return _mix(color, DUSK, max(0.0, 1.0 - distance * 12) * 0.6)


def _star_vertices():
    rng = random.Random(10842)
    vertices = []
    while len(vertices) < 400 * 3:
        v = [rng.uniform(-1, 1) for _ in range(3)]
        length = math.sqrt(sum(c * c for c in v))
        if 0.1 < length < 1:
            vertices += [c / length * SKY_DISTANCE for c in v]
    return vertices


_STARS = _star_vertices()


def draw(gui, time_of_day, position, clear=1.0):
    """Draw stars, sun and moon around the camera, behind everything else. Clouds hide them."""
    glPushMatrix()
    glTranslatef(*position)
    glRotatef(time_of_day * 360, 0, 0, 1)
    glDisable(GL_FOG)
    glDisable(GL_CULL_FACE)
    glDepthMask(GL_FALSE)
    glEnable(GL_BLEND)
    # Additive, so the black background of the textures disappears.
    glBlendFunc(GL_SRC_ALPHA, GL_ONE)
    night = 1.0 - daylight(time_of_day)
    if night > 0:
        glColor4f(1, 1, 1, night * 0.8 * clear)
        pyglet.graphics.draw(len(_STARS) // 3, GL_POINTS, ('v3f', _STARS))
    _draw_body(gui.texture('environment/celestial/sun') or gui.texture('environment/sun'), 1, 8.0, clear)
    _draw_body(gui.texture('environment/celestial/moon/full_moon'), -1, 6.0, clear)
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
    glDisable(GL_BLEND)
    glDepthMask(GL_TRUE)
    glEnable(GL_CULL_FACE)
    glEnable(GL_FOG)
    glPopMatrix()
    glColor4f(1, 1, 1, 1)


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
