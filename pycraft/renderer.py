"""OpenGL setup and 3D drawing helpers."""

import math

import pyglet
from pyglet.gl import *

from . import shader, sky
from .config import END, NETHER, SECTOR_SIZE
from .geometry import cube_vertices


NETHER_COLOR = (0.2, 0.03, 0.03)
END_COLOR = (0.06, 0.04, 0.08)


def setup():
    """Basic OpenGL configuration."""
    glClearColor(0.5, 0.69, 1.0, 1)
    glEnable(GL_CULL_FACE)
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
    glAlphaFunc(GL_GREATER, 0.5)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST)
    setup_fog()


def setup_fog():
    """Configure linear fog."""
    glEnable(GL_FOG)
    glFogfv(GL_FOG_COLOR, (GLfloat * 4)(0.5, 0.69, 1.0, 1))
    glHint(GL_FOG_HINT, GL_DONT_CARE)
    glFogi(GL_FOG_MODE, GL_LINEAR)
    glFogf(GL_FOG_START, 20.0)
    glFogf(GL_FOG_END, 60.0)


def fog_end(pad):
    """Distance where the fog hides everything."""
    return pad * SECTOR_SIZE + SECTOR_SIZE


def apply_fog_for_render_distance(pad):
    """Fit fog to the current render distance."""
    far = fog_end(pad)
    glFogf(GL_FOG_START, max(12.0, far * 0.55))
    glFogf(GL_FOG_END, far)


def apply_sky_for_time(time_of_day, tint=None):
    r, g, b = sky.sky_color(time_of_day)
    if tint is not None:
        r, g, b = tint((r, g, b))
    glClearColor(r, g, b, 1)
    glFogfv(GL_FOG_COLOR, (GLfloat * 4)(r, g, b, 1))


def apply_end_view(pad):
    """Fill the distance with the dark sky of the End."""
    glClearColor(*END_COLOR, 1)
    glFogfv(GL_FOG_COLOR, (GLfloat * 4)(*END_COLOR, 1))
    glFogf(GL_FOG_START, fog_end(pad) * 0.5)
    glFogf(GL_FOG_END, fog_end(pad))


def apply_nether_view(pad):
    """Fill the distance with the red haze of the Nether, which starts close."""
    glClearColor(*NETHER_COLOR, 1)
    glFogfv(GL_FOG_COLOR, (GLfloat * 4)(*NETHER_COLOR, 1))
    glFogf(GL_FOG_START, 4.0)
    glFogf(GL_FOG_END, fog_end(pad))


def apply_liquid_view(lava, daylight):
    """Hide what is far away when the eyes are inside a liquid."""
    color = (0.6, 0.1, 0.0) if lava else tuple(c * (0.25 + 0.75 * daylight) for c in (0.05, 0.12, 0.35))
    glClearColor(*color, 1)
    glClear(GL_COLOR_BUFFER_BIT)
    glFogfv(GL_FOG_COLOR, (GLfloat * 4)(*color, 1))
    glFogf(GL_FOG_START, 0.0)
    glFogf(GL_FOG_END, 2.0 if lava else 28.0)


# Height of the view in degrees.
FIELD_OF_VIEW = 70.0
# Degrees a second that the swirl of a portal turns, over 20.
WARP_SPEED = 7.0


def far_plane(pad):
    """Camera far plane for a given render distance."""
    return pad * SECTOR_SIZE + SECTOR_SIZE * 2


def get_viewport_size():
    """Return the active window's pixel viewport size."""
    for window in getattr(pyglet.app, "windows", []):
        if hasattr(window, "get_framebuffer_size"):
            return window.get_framebuffer_size()
        if hasattr(window, "get_viewport_size"):
            return window.get_viewport_size()
        return window.width, window.height
    viewport = (GLint * 4)()
    glGetIntegerv(GL_VIEWPORT, viewport)
    width, height = int(viewport[2]), int(viewport[3])
    return (width or 1, height or 1)


def set_2d(width, height):
    """Configure OpenGL for 2D drawing."""
    glDisable(GL_DEPTH_TEST)
    viewport = get_viewport_size()
    glViewport(0, 0, max(1, viewport[0]), max(1, viewport[1]))
    glMatrixMode(GL_PROJECTION)
    glLoadIdentity()
    glOrtho(0, max(1, width), 0, max(1, height), -1, 1)
    glMatrixMode(GL_MODELVIEW)
    glLoadIdentity()


def apply_view_bob(amount, phase):
    """Sway the view while walking, like Minecraft. Each step is pi of phase."""
    if amount <= 0:
        return
    side, step = math.sin(phase), abs(math.cos(phase))
    glTranslatef(side * 0.05 * amount, -step * 0.1 * amount, 0)
    glRotatef(side * 0.3 * amount, 0, 0, 1)
    glRotatef(abs(math.cos(phase - 0.2)) * 0.5 * amount, 1, 0, 0)


def apply_warp(strength, age):
    """Make the view swirl, as in a portal: it stretches along an axis that turns around."""
    if strength <= 0:
        return
    squeeze = 5.0 / (strength * strength + 5.0) - strength * 0.04
    axis = (0.0, math.sqrt(0.5), math.sqrt(0.5))
    turn = age * 20 * WARP_SPEED
    glRotatef(turn, *axis)
    glScalef(1.0 / (squeeze * squeeze), 1.0, 1.0)
    glRotatef(-turn, *axis)


def apply_hurt(roll):
    """Tilt the view ``roll`` degrees to the right, or to the left if less than 0."""
    if roll:
        glRotatef(-roll, 0, 0, 1)


def set_3d(width, height, rotation, position, pad,
           bob_amount=0.0, bob_phase=0.0, zoom=1.0, fov=FIELD_OF_VIEW, roll=0.0, warp=0.0, age=0.0):
    """Configure OpenGL for 3D drawing."""
    glEnable(GL_DEPTH_TEST)
    viewport = get_viewport_size()
    glViewport(0, 0, max(1, viewport[0]), max(1, viewport[1]))
    glMatrixMode(GL_PROJECTION)
    glLoadIdentity()
    gluPerspective(min(170.0, fov * zoom), width / float(height), 0.1, far_plane(pad))
    glMatrixMode(GL_MODELVIEW)
    glLoadIdentity()
    # Before the camera transform, so the view sways around the player's head.
    apply_warp(warp, age)
    apply_hurt(roll)
    apply_view_bob(bob_amount, bob_phase)

    x, y = rotation
    glRotatef(x, 0, 1, 0)
    glRotatef(-y, math.cos(math.radians(x)), 0, math.sin(math.radians(x)))
    x, y, z = position
    glTranslatef(-x, -y, -z)


def ambient(model):
    """Return the least light there is in a world."""
    return {NETHER: shader.NETHER_AMBIENT, END: shader.END_AMBIENT}.get(model.dimension, shader.AMBIENT)


def draw_world(model, daylight, position, pad):
    """Draw opaque blocks; transparent texels (leaves, plants) are cut out."""
    model.meshes.look(position, fog_end(pad))
    glColor3d(1, 1, 1)
    glEnable(GL_ALPHA_TEST)
    shader.begin(daylight, ambient(model))
    model.group.set_state()
    model.meshes.draw_solid()
    model.group.unset_state()
    shader.end()
    glDisable(GL_ALPHA_TEST)


def draw_translucent(model, daylight):
    """Draw the water seen by the last draw_world, blended over the scene."""
    glColor3d(1, 1, 1)
    glEnable(GL_BLEND)
    glDepthMask(GL_FALSE)
    # The surface must also be visible from underwater.
    glDisable(GL_CULL_FACE)
    shader.begin(daylight, ambient(model))
    model.group.set_state()
    model.meshes.draw_water()
    model.group.unset_state()
    shader.end()
    glEnable(GL_CULL_FACE)
    glDepthMask(GL_TRUE)
    glDisable(GL_BLEND)


def _box_vertices(position, box, grow):
    """Return the faces of a box of the cell at ``position``, slightly enlarged."""
    low = [position[a] - 0.5 + box[a] - grow for a in range(3)]
    high = [position[a] - 0.5 + box[a + 3] + grow for a in range(3)]
    unit = cube_vertices(0, 0, 0, 1)
    return [high[i % 3] if v > 0 else low[i % 3] for i, v in enumerate(unit)]


def draw_breaking(position, box, texture):
    """Draw a crack texture over the block being mined."""
    glEnable(GL_BLEND)
    glEnable(GL_ALPHA_TEST)
    # Darken/lighten the block instead of covering it.
    glBlendFunc(GL_DST_COLOR, GL_SRC_COLOR)
    glEnable(texture.target)
    glBindTexture(texture.target, texture.id)
    glColor4f(1, 1, 1, 1)
    pyglet.graphics.draw(24, GL_QUADS, ('v3f', _box_vertices(position, box, 0.002)),
                         ('t2f', (0, 0, 1, 0, 1, 1, 0, 1) * 6))
    glDisable(texture.target)
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
    glDisable(GL_ALPHA_TEST)
    glDisable(GL_BLEND)


def draw_block_outline(position, box):
    """Draw black edges around a block in 3D."""
    vertex_data = _box_vertices(position, box, 0.01)
    glColor3d(0, 0, 0)
    glPolygonMode(GL_FRONT_AND_BACK, GL_LINE)
    pyglet.graphics.draw(24, GL_QUADS, ("v3f/static", vertex_data))
    glPolygonMode(GL_FRONT_AND_BACK, GL_FILL)
