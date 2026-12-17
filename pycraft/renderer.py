"""OpenGL setup and 3D drawing helpers."""

import math

import pyglet
from pyglet.gl import *

from .config import SECTOR_SIZE
from .geometry import cube_vertices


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


def apply_fog_for_render_distance(pad):
    """Fit fog to the current render distance."""
    far = pad * SECTOR_SIZE + SECTOR_SIZE
    glFogf(GL_FOG_START, max(12.0, far * 0.55))
    glFogf(GL_FOG_END, far)


def _sky_color_for_time(time_of_day):
    # 0=dawn, 0.25=noon, 0.5=dusk, 0.75=midnight
    t = time_of_day % 1.0
    # daylight factor: 1 at noon, 0 at midnight
    daylight = max(0.0, math.cos((t - 0.25) * math.pi * 2.0))
    # smooth
    daylight = daylight * daylight
    day = (0.5, 0.69, 1.0)
    night = (0.01, 0.01, 0.05)
    dusk = (0.8, 0.45, 0.25)
    # blend dusk near sunrise/sunset
    dusk_factor = max(0.0, 1.0 - abs(daylight - 0.25) * 4.0) * (1.0 - abs(t - 0.75) * 2.0)
    dusk_factor = max(0.0, min(1.0, dusk_factor))
    r = night[0] + (day[0] - night[0]) * daylight
    g = night[1] + (day[1] - night[1]) * daylight
    b = night[2] + (day[2] - night[2]) * daylight
    # add dusk tint
    dawn_dusk = max(0.0, 1.0 - abs(t - 0.0) * 8.0) + max(0.0, 1.0 - abs(t - 0.5) * 8.0)
    dawn_dusk = max(0.0, min(1.0, dawn_dusk)) * 0.6
    r = r + (dusk[0] - r) * dawn_dusk
    g = g + (dusk[1] - g) * dawn_dusk
    b = b + (dusk[2] - b) * dawn_dusk
    return r, g, b


def apply_sky_for_time(time_of_day):
    r, g, b = _sky_color_for_time(time_of_day)
    glClearColor(r, g, b, 1)
    glFogfv(GL_FOG_COLOR, (GLfloat * 4)(r, g, b, 1))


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


def set_3d(width, height, rotation, position, pad,
           bob_amount=0.0, bob_phase=0.0, menu_open=False):
    """Configure OpenGL for 3D drawing."""
    glEnable(GL_DEPTH_TEST)
    viewport = get_viewport_size()
    glViewport(0, 0, max(1, viewport[0]), max(1, viewport[1]))
    glMatrixMode(GL_PROJECTION)
    glLoadIdentity()
    gluPerspective(65.0, width / float(height), 0.1, far_plane(pad))
    glMatrixMode(GL_MODELVIEW)
    glLoadIdentity()

    x, y = rotation
    glRotatef(x, 0, 1, 0)
    glRotatef(-y, math.cos(math.radians(x)), 0, math.sin(math.radians(x)))
    x, y, z = position
    glTranslatef(-x, -y, -z)

    if bob_amount > 0.01 and not menu_open:
        bob_y = math.sin(bob_phase) * 0.05 * bob_amount
        bob_x = math.cos(bob_phase * 0.5) * 0.025 * bob_amount
        glRotatef(bob_x * 12, 0, 0, 1)
        glTranslatef(0, bob_y, 0)


def draw_world(model):
    """Draw opaque blocks; transparent texels (leaves, plants) are cut out."""
    glColor3d(1, 1, 1)
    glEnable(GL_ALPHA_TEST)
    model.batch.draw()
    glDisable(GL_ALPHA_TEST)


def draw_translucent(model):
    """Draw water blended over the rest of the scene."""
    glColor3d(1, 1, 1)
    glEnable(GL_BLEND)
    glDepthMask(GL_FALSE)
    # The surface must also be visible from underwater.
    glDisable(GL_CULL_FACE)
    model.translucent_batch.draw()
    glEnable(GL_CULL_FACE)
    glDepthMask(GL_TRUE)
    glDisable(GL_BLEND)


def draw_breaking(position, texture):
    """Draw a crack texture over the block being mined."""
    n = 0.502
    glEnable(GL_BLEND)
    glEnable(GL_ALPHA_TEST)
    # Darken/lighten the block instead of covering it.
    glBlendFunc(GL_DST_COLOR, GL_SRC_COLOR)
    glEnable(texture.target)
    glBindTexture(texture.target, texture.id)
    glColor4f(1, 1, 1, 1)
    pyglet.graphics.draw(24, GL_QUADS, ('v3f', cube_vertices(*position, n)),
                         ('t2f', (0, 0, 1, 0, 1, 1, 0, 1) * 6))
    glDisable(texture.target)
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
    glDisable(GL_ALPHA_TEST)
    glDisable(GL_BLEND)


def draw_hand(bob_amount, bob_phase, held_kind=None):
    """Draw a simple first-person hand/held item with a swing animation."""
    bob = math.sin(bob_phase) * 0.02 * bob_amount
    swing = math.sin(bob_phase * 1.5) * 0.04 * bob_amount
    glPushMatrix()
    glLoadIdentity()
    glTranslatef(0.55, -0.55 + bob, -0.85)
    glRotatef(-25 + swing * 40, 1, 0, 0)

    if held_kind == 'block':
        # Simple held block cube.
        glColor3d(0.75, 0.75, 0.75)
        s = 0.18
        pyglet.graphics.draw(24, GL_QUADS, ('v3f/static', (
            -s, s, 0, s, s, 0, s, -s, 0, -s, -s, 0,
            -s, s, -s*2, -s, -s, -s*2, s, -s, -s*2, s, s, -s*2,
            -s, s, 0, -s, s, -s*2, -s, -s, -s*2, -s, -s, 0,
            s, -s, 0, s, -s, -s*2, s, s, -s*2, s, s, 0,
            -s, s, 0, s, s, 0, s, s, -s*2, -s, s, -s*2,
            -s, -s, -s*2, s, -s, -s*2, s, -s, 0, -s, -s, 0,
        )))
    elif held_kind == 'tool':
        # Simple tool handle + head.
        glColor3d(0.45, 0.28, 0.12)
        pyglet.graphics.draw(24, GL_QUADS, ('v3f/static', (
            -0.05, 0.35, 0, 0.05, 0.35, 0, 0.05, -0.25, 0, -0.05, -0.25, 0,
            -0.05, 0.35, -0.06, -0.05, -0.25, -0.06, 0.05, -0.25, -0.06, 0.05, 0.35, -0.06,
            -0.05, 0.35, 0, -0.05, 0.35, -0.06, -0.05, -0.25, -0.06, -0.05, -0.25, 0,
            0.05, -0.25, 0, 0.05, -0.25, -0.06, 0.05, 0.35, -0.06, 0.05, 0.35, 0,
            -0.05, 0.35, 0, 0.05, 0.35, 0, 0.05, 0.35, -0.06, -0.05, 0.35, -0.06,
            -0.05, -0.25, -0.06, 0.05, -0.25, -0.06, 0.05, -0.25, 0, -0.05, -0.25, 0,
        )))
        glColor3d(0.7, 0.7, 0.75)
        pyglet.graphics.draw(24, GL_QUADS, ('v3f/static', (
            -0.16, 0.45, 0, 0.16, 0.45, 0, 0.16, 0.25, 0, -0.16, 0.25, 0,
            -0.16, 0.45, -0.06, -0.16, 0.25, -0.06, 0.16, 0.25, -0.06, 0.16, 0.45, -0.06,
            -0.16, 0.45, 0, -0.16, 0.45, -0.06, -0.16, 0.25, -0.06, -0.16, 0.25, 0,
            0.16, 0.25, 0, 0.16, 0.25, -0.06, 0.16, 0.45, -0.06, 0.16, 0.45, 0,
            -0.16, 0.45, 0, 0.16, 0.45, 0, 0.16, 0.45, -0.06, -0.16, 0.45, -0.06,
            -0.16, 0.25, -0.06, 0.16, 0.25, -0.06, 0.16, 0.25, 0, -0.16, 0.25, 0,
        )))
    else:
        # Empty hand.
        glColor3d(0.86, 0.65, 0.45)
        pyglet.graphics.draw(
            24,
            GL_QUADS,
            (
                "v3f/static",
                (
                    -0.12, 0.30, 0, 0.12, 0.30, 0, 0.12, -0.30, 0, -0.12, -0.30, 0,
                    -0.12, 0.30, -0.12, -0.12, -0.30, -0.12,
                    0.12, -0.30, -0.12, 0.12, 0.30, -0.12,
                    -0.12, 0.30, 0, -0.12, 0.30, -0.12,
                    -0.12, -0.30, -0.12, -0.12, -0.30, 0,
                    0.12, -0.30, 0, 0.12, -0.30, -0.12,
                    0.12, 0.30, -0.12, 0.12, 0.30, 0,
                    -0.12, 0.30, 0, 0.12, 0.30, 0,
                    0.12, 0.30, -0.12, -0.12, 0.30, -0.12,
                    -0.12, -0.30, -0.12, 0.12, -0.30, -0.12,
                    0.12, -0.30, 0, -0.12, -0.30, 0,
                ),
            ),
        )
    glPopMatrix()
    glColor3d(1, 1, 1)


def draw_block_outline(position):
    """Draw black edges around a block in 3D."""
    if position is None:
        return
    x, y, z = position
    vertex_data = cube_vertices(x, y, z, 0.51)
    glColor3d(0, 0, 0)
    glPolygonMode(GL_FRONT_AND_BACK, GL_LINE)
    pyglet.graphics.draw(24, GL_QUADS, ("v3f/static", vertex_data))
    glPolygonMode(GL_FRONT_AND_BACK, GL_FILL)
