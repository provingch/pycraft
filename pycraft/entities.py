"""3D drawing of mobs, dropped items and the player's hand.

Textures come from the Minecraft JAR through ``Gui``. Without it, the same
boxes are drawn in flat colors.
"""

import bisect
import math
import time

import pyglet
from pyglet.gl import *

from . import blocks, items, models, potions, renderer, shapes
from .geometry import tex_coord
from .gui import GLINT_COLOR, glint, shining

PIXEL = 1.0 / 16
# Points from which an orb uses each of the bigger pictures.
ORB_STEPS = (3, 7, 17, 37, 73, 149, 307, 617, 1237, 2477)
EXPLOSION_SECONDS = 0.6
SKIN_COLOR = (0.86, 0.65, 0.45)
FACE_SHADES = (1.0, 0.55, 0.8, 0.8, 0.9, 0.7)
# Turn that leaves the diagonal picture of a bow upright.
BOW_TILT = -45
# Degrees that the face of a pumpkin turns to look ahead.
PUMPKIN_TURN = 0

def _begin(texture):
    glDisable(GL_CULL_FACE)
    glEnable(GL_ALPHA_TEST)
    if texture is not None:
        glEnable(texture.target)
        glBindTexture(texture.target, texture.id)


def _end(texture):
    if texture is not None:
        glDisable(texture.target)
    glDisable(GL_ALPHA_TEST)
    glEnable(GL_CULL_FACE)
    glColor4f(1, 1, 1, 1)


def _box_faces(x0, y0, z0, x1, y1, z1):
    """Return quads for top, bottom, -x, +x, front (+z) and back."""
    return (
        (x0, y1, z1, x1, y1, z1, x1, y1, z0, x0, y1, z0),
        (x0, y0, z0, x1, y0, z0, x1, y0, z1, x0, y0, z1),
        (x0, y0, z0, x0, y0, z1, x0, y1, z1, x0, y1, z0),
        (x1, y0, z1, x1, y0, z0, x1, y1, z0, x1, y1, z1),
        (x0, y0, z1, x1, y0, z1, x1, y1, z1, x0, y1, z1),
        (x1, y0, z0, x0, y0, z0, x0, y1, z0, x1, y1, z0),
    )


def _draw_faces(faces, uvs, color):
    """Draw quads; ``uvs`` is a list of (left, bottom, right, top) or None."""
    vertices, colors, tex = [], [], []
    for i, face in enumerate(faces):
        vertices += face
        colors += [c * FACE_SHADES[i % 6] for c in color] * 4
        if uvs is not None:
            u0, v0, u1, v1 = uvs[i]
            tex += [u0, v0, u1, v0, u1, v1, u0, v1]
    data = [('v3f', vertices), ('c3f', colors)]
    if uvs is not None:
        data.append(('t2f', tex))
    pyglet.graphics.draw(len(vertices) // 3, GL_QUADS, *data)


def _skin_box(texture, u, v, w, h, d, x, y, z, color):
    """Draw a model part using Minecraft's skin layout. Sizes are in pixels."""
    uvs = None
    if texture is not None:
        tw, th = float(texture.width), float(texture.height)
        # The texture may sit inside a larger power-of-two image.
        su, sv = texture.tex_coords[6], texture.tex_coords[7]
        uvs = [(a / tw * su, (1 - (b + bh) / th) * sv, (a + bw) / tw * su, (1 - b / th) * sv)
               for a, b, bw, bh in (
                   (u + d, v, w, d), (u + d + w, v, w, d), (u, v + d, d, h),
                   (u + d + w, v + d, d, h), (u + d, v + d, w, h), (u + 2 * d + w, v + d, w, h))]
    faces = _box_faces(*[c * PIXEL for c in (x, y, z, x + w, y + h, z + d)])
    _draw_faces(faces, uvs, color)


def draw_mob(gui, mob, light):
    if mob['kind'] == 'ender_dragon':
        models.draw_dragon(gui, mob)
        return
    if mob['kind'] == 'end_crystal':
        models.draw_crystal(gui, mob)
        return
    models.draw(gui, mob, light)
    if mob['kind'] == 'skeleton' and 'dying' not in mob:
        _draw_bow(gui, mob, light)
    if mob['kind'] == 'pigman' and 'dying' not in mob:
        _draw_sword(gui, mob, light)
    if mob['kind'] == 'mooshroom':
        _draw_mushrooms(gui, mob, light)
    if mob['kind'] == 'enderman' and mob.get('carry'):
        _draw_carried(gui, mob, light)
    if mob['kind'] == 'snow_golem':
        _draw_pumpkin(gui, mob, light)
    if mob.get('burning') or (mob['kind'] == 'blaze' and mob.get('shooting')):
        _draw_fire(gui, mob['pos'], {'spider': 0.75, 'cave_spider': 0.5}.get(mob['kind'], 0.45))


def _draw_bow(gui, mob, light):
    """Draw the bow in the right hand of a skeleton."""
    aim = mob.get('aim', 0.0)
    glPushMatrix()
    glTranslatef(*mob['pos'])
    glRotatef(mob['yaw'], 0, 1, 0)
    glTranslatef(-5 * PIXEL, 22 * PIXEL, 0)
    glRotatef(aim * 8, 0, 1, 0)
    glRotatef(models.arm_angle(mob, 1), 1, 0, 0)
    glTranslatef(0, -10 * PIXEL, 0)
    # Always upright, with the string towards the body, also when the arm is raised.
    glRotatef(90 + aim * 90, 1, 0, 0)
    glRotatef(90, 0, 1, 0)
    glRotatef(BOW_TILT, 0, 0, 1)
    glScalef(0.9, 0.9, 0.9)
    draw_stack(gui, items.make_stack(items.BOW), light, pull=aim if aim > 0.3 else 0.0)
    glPopMatrix()


# Where the mushrooms of a mooshroom grow, in pixels across, up and back: two
# on its back and one on its head.
MOOSHROOM_SPOTS = ((2, 26, 4), (-3, 26, -1), (0, 28, -9))


def _draw_mushrooms(gui, mob, light):
    """Draw the red mushrooms on the back of a mooshroom."""
    for side, up, back in MOOSHROOM_SPOTS:
        glPushMatrix()
        glTranslatef(*mob['pos'])
        glRotatef(mob['yaw'], 0, 1, 0)
        if 'dying' in mob:
            glRotatef(90 * min(1.0, math.sqrt(mob['dying'] * 2.5)), 0, 0, 1)
        glTranslatef(side * PIXEL, up * PIXEL, back * PIXEL)
        for turn in (0, 90):
            glPushMatrix()
            glRotatef(45 + turn, 0, 1, 0)
            glScalef(0.6, 0.6, 0.6)
            draw_stack(gui, {'kind': 'block', 'id': blocks.RED_MUSHROOM}, light)
            glPopMatrix()
        glPopMatrix()


def _draw_carried(gui, mob, light):
    """Draw the block that an enderman holds in front of it."""
    glPushMatrix()
    glTranslatef(*mob['pos'])
    glRotatef(mob['yaw'], 0, 1, 0)
    if 'dying' in mob:
        glRotatef(90 * min(1.0, math.sqrt(mob['dying'] * 2.5)), 0, 0, 1)
    glTranslatef(0, 22 * PIXEL, 12 * PIXEL)
    glScalef(0.5, 0.5, 0.5)
    draw_stack(gui, {'kind': 'block', 'id': mob['carry']}, light)
    glPopMatrix()


def _draw_pumpkin(gui, mob, light):
    """Draw the pumpkin that a snow golem has for a head."""
    glPushMatrix()
    glTranslatef(*mob['pos'])
    glRotatef(mob['yaw'], 0, 1, 0)
    if 'dying' in mob:
        glRotatef(90 * min(1.0, math.sqrt(mob['dying'] * 2.5)), 0, 0, 1)
    glTranslatef(0, 20 * PIXEL, 0)
    glRotatef(mob.get('head', 0.0), 0, 1, 0)
    glRotatef(mob.get('tilt', 0.0), 1, 0, 0)
    glTranslatef(0, 5 * PIXEL, 0)
    glRotatef(PUMPKIN_TURN, 0, 1, 0)
    glScalef(0.625, 0.625, 0.625)
    draw_stack(gui, {'kind': 'block', 'id': blocks.PUMPKIN}, light)
    glPopMatrix()


def _draw_sword(gui, mob, light):
    """Draw the golden sword of a zombie pigman."""
    glPushMatrix()
    glTranslatef(*mob['pos'])
    glRotatef(mob['yaw'], 0, 1, 0)
    glTranslatef(-6 * PIXEL, 22 * PIXEL, 0)
    glRotatef(-90 + models.arm_angle(mob, 1), 1, 0, 0)
    glTranslatef(0, -9 * PIXEL, 0)
    # The blade goes up and forward from the hand.
    glRotatef(60, 1, 0, 0)
    glRotatef(-90, 0, 1, 0)
    glTranslatef(0.25, 0.25, 0)
    glScalef(0.85, 0.85, 0.85)
    draw_stack(gui, items.make_stack(items.GOLDEN_SWORD), light)
    glPopMatrix()


def draw_fireball(gui, ball, rotation):
    """Draw a fireball facing the camera."""
    texture = gui.texture('item/fire_charge') or gui.texture('item/fireball')
    uvs, color = None, (1.0, 0.45, 0.1)
    if texture is not None:
        uvs, color = [(0.0, 0.0, texture.tex_coords[6], texture.tex_coords[7])], (1.0, 1.0, 1.0)
    size = 0.5 if ball['big'] else 0.2
    _begin(texture)
    glPushMatrix()
    glTranslatef(*ball['pos'])
    glRotatef(-rotation[0], 0, 1, 0)
    glRotatef(rotation[1], 1, 0, 0)
    _draw_faces([(-size, -size, 0, size, -size, 0, size, size, 0, -size, size, 0)], uvs, color)
    glPopMatrix()
    _end(texture)


def draw_flask(gui, flask, rotation, light):
    """Draw a splash potion in the air, facing the camera."""
    glPushMatrix()
    glTranslatef(*flask['pos'])
    glRotatef(-rotation[0], 0, 1, 0)
    glRotatef(rotation[1], 1, 0, 0)
    glScalef(0.45, 0.45, 0.45)
    draw_stack(gui, flask['stack'], light)
    glPopMatrix()


def draw_spawner(gui, cell, kind, light):
    """Draw the small monster that turns inside a spawner."""
    size = 0.22 if kind in ('spider', 'cave_spider') else 0.4
    glPushMatrix()
    glTranslatef(cell[0], cell[1] - 0.4, cell[2])
    glScalef(size, size, size)
    draw_mob(gui, {'kind': kind, 'pos': (0.0, 0.0, 0.0), 'yaw': time.time() * 120 % 360, 'stride': 0.0,
                   'age': time.time() % 1000}, max(0.4, light))
    glPopMatrix()


def draw_arrow(gui, arrow, light):
    """Draw an arrow as two crossed pictures, with its tip at ``arrow['pos']``."""
    if arrow['fire']:
        x, y, z = arrow['pos']
        _draw_fire(gui, (x, y - 0.15, z), 0.12, 0.45)
    texture = gui.texture('entity/projectiles/arrow') or gui.texture('entity/arrow')
    dx, dy, dz = arrow['ahead']
    glPushMatrix()
    glTranslatef(*arrow['pos'])
    glRotatef(math.degrees(math.atan2(-dz, dx)), 0, 1, 0)
    glRotatef(math.degrees(math.atan2(dy, math.hypot(dx, dz))), 0, 0, 1)
    glRotatef(45, 1, 0, 0)
    # A bit of the tip goes into what it hit.
    size = 0.9 / 16
    left, right, half = -14 * size, 2 * size, 2.5 * size
    faces = [(left, -half, 0, right, -half, 0, right, half, 0, left, half, 0),
             (left, 0, -half, right, 0, -half, right, 0, half, left, 0, half)]
    tail = left + size
    faces.append((tail, -half, -half, tail, -half, half, tail, half, half, tail, half, -half))
    uvs, color = None, (0.5 * light, 0.4 * light, 0.3 * light)
    if texture is not None:
        # The shaft is 16x5 pixels of 32x32, and the feathers 5x5 below it.
        u, v = texture.tex_coords[6] / 32.0, texture.tex_coords[7] / 32.0
        uvs, color = [(0, 27 * v, 16 * u, 32 * v)] * 2 + [(0, 22 * v, 5 * u, 27 * v)], (light,) * 3
    else:
        faces = [tuple(c * 0.3 if c in (half, -half) else c for c in face) for face in faces]
    _begin(texture)
    glDisable(GL_CULL_FACE)
    _draw_faces(faces, uvs, color)
    _end(texture)
    glPopMatrix()


def _draw_fire(gui, position, n=0.45, height=1.5):
    """Draw animated flames around something."""
    texture = gui.texture('block/fire_0')
    x, y, z = position
    sides = ((-n, n, n, n), (n, -n, -n, -n), (n, n, n, -n), (-n, -n, -n, n))
    faces = [(x + ax, y, z + az, x + bx, y, z + bz, x + bx, y + height, z + bz, x + ax, y + height, z + az)
             for ax, az, bx, bz in sides]
    uvs, color = None, (1.0, 0.5, 0.1)
    if texture is not None:
        # The frames of the animation are stacked vertically.
        frames = max(1, texture.height // texture.width)
        frame = int(time.time() * 20) % frames
        right, top = texture.tex_coords[6], texture.tex_coords[7]
        uvs = [(0.0, top * frame / frames, right, top * (frame + 1) / frames)] * 4
        color = (1.0, 1.0, 1.0)
    else:
        # Without the texture, show a low ring of fire color.
        faces = [tuple(y + 0.3 if i % 3 == 1 and v > y else v for i, v in enumerate(f)) for f in faces]
    _begin(texture)
    for i, face in enumerate(faces):
        _draw_faces([face], None if uvs is None else [uvs[i]], color)
    _end(texture)


def _draw_sprite(left, bottom, right, top, light, color=(255, 255, 255)):
    """Draw a sprite one pixel thick by stacking copies of it."""
    layers = 6
    faces, uvs = [], []
    for i in range(layers):
        z = (i / (layers - 1.0) - 0.5) * PIXEL
        faces.append((-0.5, -0.5, z, 0.5, -0.5, z, 0.5, 0.5, z, -0.5, 0.5, z))
        uvs.append((left, bottom, right, top))
    for i, (face, uv) in enumerate(zip(faces, uvs)):
        shade = light if i in (0, layers - 1) else light * 0.7
        _draw_faces([face], [uv], [shade * c / 255.0 for c in color])


def is_flat(stack):
    """Return whether a stack is drawn as a sprite instead of a cube."""
    return stack.get('kind') != 'block' or (
        blocks.shape(stack['id']) != 'cube' and not shapes.item_faces(stack['id']))


def draw_stack(gui, stack, light=1.0, pull=0.0):
    """Draw an item in a 1x1x1 space around the origin.

    ``pull`` is how far a bow is drawn, from 0 to 1.
    """
    path = gui.item_texture(stack)
    if pull > 0:
        drawn = 'item/bow_pulling_%d' % (2 if pull > 0.9 else 1 if pull > 0.65 else 0)
        path = drawn if gui.texture(drawn) is not None else path
    if path is not None:
        texture = gui.texture(path)
        _begin(texture)
        if texture is None:
            potion = potions.of(stack)
            color = [c / 255.0 for c in potion.color] if potion else (0.6, 0.5, 0.3)
            _draw_faces(_box_faces(-0.1, -0.5, -0.1, 0.1, 0.5, 0.1), None, [c * light for c in color])
        else:
            coords = texture.tex_coords
            potion = potions.of(stack)
            inside = gui.texture('item/potion_overlay') if potion else None
            if inside is not None:
                _end(texture)
                _begin(inside)
                full = inside.tex_coords
                _draw_sprite(full[0], full[1], full[6], full[7], light, potion.color)
                _end(inside)
                _begin(texture)
            _draw_sprite(coords[0], coords[1], coords[6], coords[7], light)
            if stack.get('enchants'):
                # The same again, adding the shine to it.
                with shining():
                    _draw_sprite(coords[0], coords[1], coords[6], coords[7], glint(), GLINT_COLOR)
        _end(texture)
        return
    spec = blocks.BLOCKS.get(stack['id'], {}).get('tex_spec')
    if spec is None:
        return

    def tile(slot):
        u0, v0, u1, _, _, v1 = tex_coord(*slot)[:6]
        return u0, v0, u1, v1

    _begin(gui.atlas)
    faces = shapes.item_faces(stack['id'])
    if faces:
        for face in faces:
            color = [light * FACE_SHADES[face.side]] * 3 * 4
            pyglet.graphics.draw(
                4, GL_QUADS, ('v3f', [c - 0.5 for corner in face.corners for c in corner]), ('c3f', color),
                ('t2f', [c for uv in face.atlas_coordinates() for c in uv]))
    elif is_flat(stack):
        _draw_sprite(*tile(spec[2]), light)
    else:
        front = spec[3] if len(spec) > 3 else spec[2]
        uvs = [tile(s) for s in (spec[0], spec[1], spec[2], spec[2], front, spec[2])]
        _draw_faces(_box_faces(-0.5, -0.5, -0.5, 0.5, 0.5, 0.5), uvs, (light,) * 3)
    _end(gui.atlas)


def draw_dropped_item(gui, item, light):
    x, y, z = item['pos']
    size = 0.4 if is_flat(item['stack']) else 0.25
    glPushMatrix()
    glTranslatef(x, y + math.sin(item['bob']) * 0.06, z)
    glRotatef(math.degrees(item['bob']) * 0.5, 0, 1, 0)
    glScalef(size, size, size)
    draw_stack(gui, item['stack'], light)
    glPopMatrix()


def draw_explosion(gui, explosion, rotation):
    """Draw a few puffs of smoke facing the camera."""
    frame = min(15, int(explosion['age'] / EXPLOSION_SECONDS * 16))
    texture = gui.texture('particle/explosion_%d' % frame) or gui.texture('particle/explosion')
    uvs = None if texture is None else [(0.0, 0.0, texture.tex_coords[6], texture.tex_coords[7])]
    _begin(texture)
    tint = [c / 255.0 for c in explosion.get('color', (255, 255, 255))]
    for x, y, z, size, shade in explosion['puffs']:
        glPushMatrix()
        glTranslatef(x, y, z)
        glRotatef(-rotation[0], 0, 1, 0)
        glRotatef(rotation[1], 1, 0, 0)
        if texture is None:
            size *= 1 - explosion['age'] / EXPLOSION_SECONDS
        _draw_faces([(-size, -size, 0, size, -size, 0, size, size, 0, -size, size, 0)], uvs, [shade * c for c in tint])
        glPopMatrix()
    _end(texture)


def draw_book(gui, cell, opened, towards, light):
    """Draw the book that floats on an enchanting table, looking at the player."""
    texture = gui.texture('entity/enchantment/enchanting_table_book') or gui.texture(
        'entity/enchanting_table_book')
    x, y, z = cell
    now = time.time()
    glPushMatrix()
    glTranslatef(x, y + 0.42 + 0.15 * opened + math.sin(now * 2) * 0.02, z)
    if opened > 0:
        glRotatef(math.degrees(math.atan2(towards[0] - x, towards[2] - z)), 0, 1, 0)
    glRotatef(-80 + 35 * opened, 1, 0, 0)
    _begin(texture)
    cover, paper = ((light,) * 3,) * 2 if texture is not None else (
        (0.45 * light, 0.25 * light, 0.1 * light), (0.9 * light, 0.85 * light, 0.7 * light))
    for side in (-1, 1):
        glPushMatrix()
        # Closed, both halves point to the reader, side by side.
        glRotatef(-side * (84 - 66 * opened), 0, 1, 0)
        left = -6 if side < 0 else 0
        _skin_box(texture, 0 if side < 0 else 16, 0, 6, 10, 0.01, left, -5, 0, cover)
        _skin_box(texture, 0 if side < 0 else 12, 10, 5, 8, 1, left + (1 if side < 0 else 0), -4, 0.1, paper)
        glPopMatrix()
    _end(texture)
    glPopMatrix()


def draw_orb(gui, orb, rotation):
    """Draw an experience orb facing the camera. It glows between green and yellow."""
    texture = gui.texture('entity/experience/experience_orb')
    uvs = None
    if texture is not None:
        # Bigger orbs carry more.
        kind = bisect.bisect_right(ORB_STEPS, orb['value'])
        su, sv = texture.tex_coords[6] / 4, texture.tex_coords[7] / 4
        uvs = [(kind % 4 * su, (3 - kind // 4) * sv, (kind % 4 + 1) * su, (4 - kind // 4) * sv)]
    x, y, z = orb['pos']
    size = 0.16 if texture is not None else 0.06 + 0.01 * len(bin(orb['value']))
    _begin(texture)
    glPushMatrix()
    glTranslatef(x, y + 0.1, z)
    glRotatef(-rotation[0], 0, 1, 0)
    glRotatef(rotation[1], 1, 0, 0)
    # The first face of a box is the brightest.
    _draw_faces([(-size, -size, 0, size, -size, 0, size, size, 0, -size, size, 0)], uvs,
                ((math.sin(orb['age'] * 10) + 1) / 2, 1.0, 0.2))
    glPopMatrix()
    _end(texture)


def draw_bobber(gui, position, tip, rotation, light):
    """Draw a fishing bobber facing the camera, and the line to the rod."""
    texture = gui.texture('entity/fishing/fishing_hook') or gui.texture('entity/fishing_hook')
    uvs, color = None, (0.8 * light, 0.1 * light, 0.1 * light)
    if texture is not None:
        uvs, color = [(0.0, 0.0, texture.tex_coords[6], texture.tex_coords[7])], (light, light, light)
    size = 0.18
    _begin(texture)
    glPushMatrix()
    glTranslatef(*position)
    glRotatef(-rotation[0], 0, 1, 0)
    glRotatef(rotation[1], 1, 0, 0)
    _draw_faces([(-size, -size, 0, size, -size, 0, size, size, 0, -size, size, 0)], uvs, color)
    glPopMatrix()
    _end(texture)
    # The line sags a little between both ends.
    points = []
    for i in range(9):
        t = i / 8.0
        points += [tip[a] + (position[a] - tip[a]) * t - (0.3 * t * (1 - t) if a == 1 else 0) for a in range(3)]
    glDisable(GL_TEXTURE_2D)
    glColor4f(0.1, 0.1, 0.1, 1)
    pyglet.graphics.draw(9, GL_LINE_STRIP, ('v3f', points))
    glColor4f(1, 1, 1, 1)


def draw_sign_text(gui, cell, block_id, meta, lines):
    """Write the lines of a sign on its front."""
    if block_id not in (blocks.SIGN, blocks.WALL_SIGN):
        return
    glPushMatrix()
    glTranslatef(*cell)
    glRotatef(-shapes.sign_turn(block_id, meta), 0, 1, 0)
    board = shapes.SIGN_BOARD if block_id == blocks.SIGN else shapes.WALL_SIGN_BOARD
    glTranslatef(0, (board[1] + board[4]) / 2 - 0.5, board[5] - 0.5 + 0.005)
    size = 1 / 96.0
    glScalef(size, size, size)
    glEnable(GL_ALPHA_TEST)
    glEnable(GL_BLEND)
    for i, line in enumerate(lines):
        gui._draw_text(line, -gui.text_width(line) / 2, 20 - 10 * (i + 1) + 1, (0, 0, 0, 255), 1)
    glDisable(GL_BLEND)
    glDisable(GL_ALPHA_TEST)
    glPopMatrix()
    glColor4f(1, 1, 1, 1)


def draw_name(gui, name, position, rotation):
    """Write the name of a player over them, facing the camera."""
    width, size = gui.text_width(name), 0.025
    glPushMatrix()
    glTranslatef(*position)
    glRotatef(-rotation[0], 0, 1, 0)
    glRotatef(rotation[1], 1, 0, 0)
    glScalef(size, size, size)
    glDisable(GL_CULL_FACE)
    glEnable(GL_BLEND)
    # The dark behind the letters doesn't hide them.
    glDepthMask(GL_FALSE)
    gui.rect(-width / 2 - 2, -1, width + 3, 10, (0, 0, 0, 90))
    glDepthMask(GL_TRUE)
    glTranslatef(0, 0, 0.2)
    glEnable(GL_ALPHA_TEST)
    gui._draw_text(name, -width / 2, 0, (255, 255, 255, 255), 1)
    glDisable(GL_ALPHA_TEST)
    glDisable(GL_BLEND)
    glEnable(GL_CULL_FACE)
    glPopMatrix()
    glColor4f(1, 1, 1, 1)


def draw_minecart(gui, cart, light):
    """Draw a minecart, with its chest if it has one."""
    models.draw(gui, {'kind': 'minecart', 'pos': cart['pos'], 'yaw': cart['yaw'], 'pitch': cart['pitch'],
                      'shake': cart['shake']}, light)
    if cart['kind'] in ('chest', 'furnace'):
        x, y, z = cart['pos']
        glPushMatrix()
        glTranslatef(x, y, z)
        glRotatef(cart['yaw'], 0, 1, 0)
        glRotatef(cart['pitch'], 0, 0, 1)
        glTranslatef(0, 0.2 + 0.375, 0)
        glScalef(0.75, 0.75, 0.75)
        draw_stack(gui, {'kind': 'block', 'id': blocks.CHEST if cart['kind'] == 'chest' else blocks.FURNACE}, light)
        glPopMatrix()


def draw_falling_block(gui, block, light):
    x, y, z = block['pos']
    glPushMatrix()
    glTranslatef(x, y, z)
    draw_stack(gui, {'kind': 'block', 'id': block['id']}, light)
    glPopMatrix()


def draw_tnt(gui, tnt, light):
    """Draw lit TNT, which flashes and swells at the end."""
    x, y, z = tnt['pos']
    glPushMatrix()
    glTranslatef(x, y, z)
    size = 1.0 + max(0.0, 0.5 - tnt['fuse']) * 0.6
    glScalef(size, size, size)
    if int(tnt['fuse'] * 4) % 2:
        _begin(None)
        _draw_faces(_box_faces(-0.5, -0.5, -0.5, 0.5, 0.5, 0.5), None, (1.0, 1.0, 1.0))
        _end(None)
    else:
        draw_stack(gui, {'kind': 'block', 'id': blocks.TNT}, light)
    glPopMatrix()


def draw_held(gui, stack, light):
    """Draw what a player holds, from their right hand, as seen from outside."""
    pixel = 1 / 16.0
    if is_flat(stack) and not items.is_tool(stack):
        # Torches, flowers, food and the like stand up from the fist.
        glTranslatef(0, -1.5 * pixel, 3 * pixel)
        glRotatef(40, 1, 0, 0)
        glRotatef(90, 0, 1, 0)
        glScalef(0.5, 0.5, 0.5)
        glTranslatef(0, 0.4, 0)
    elif is_flat(stack):
        # Gripped by the end of its handle, pointing forward and a little up, its face to the sides.
        glTranslatef(0, -1.5 * pixel, 1 * pixel)
        glRotatef(60, 1, 0, 0)
        glRotatef(90, 0, 1, 0)
        glScalef(0.6, 0.6, 0.6)
        glTranslatef(0, 0.5, 0)
        glRotatef(45, 0, 0, 1)
    else:
        # A small block, held in front of the fist.
        glTranslatef(0, -2.5 * pixel, 3.5 * pixel)
        glScalef(0.375, 0.375, 0.375)
    draw_stack(gui, stack, light)


def _draw_arm(gui, light, swing, lowered):
    """Draw the bare right arm of the player, moved as Minecraft does."""
    texture = gui.texture('entity/player/wide/steve')
    color = (light,) * 3 if texture is not None else tuple(c * light for c in SKIN_COLOR)
    root = math.sqrt(swing)
    glTranslatef(0.64 - 0.3 * math.sin(root * math.pi), -0.6 + 0.4 * math.sin(root * 2 * math.pi) - lowered * 0.6,
                 -0.72 - 0.4 * math.sin(swing * math.pi))
    glRotatef(45 + 70 * math.sin(root * math.pi), 0, 1, 0)
    glRotatef(-20 * math.sin(swing * swing * math.pi), 0, 0, 1)
    glTranslatef(-1, 3.6, 3.5)
    glRotatef(120, 0, 0, 1)
    glRotatef(200, 1, 0, 0)
    glRotatef(-135, 0, 1, 0)
    glTranslatef(5.6 - 5 * PIXEL, 2 * PIXEL, 0)
    glRotatef(math.degrees(0.1), 0, 0, 1)
    # Models have y downwards; the boxes here, upwards.
    glRotatef(180, 1, 0, 0)
    _begin(texture)
    _skin_box(texture, 40, 16, 4, 12, 4, -3, -10, -2, color)
    _end(texture)


# The hand is seen through this field of view, whatever the one of the world.
HAND_FOV = 70.0


def draw_hand(gui, stack, bob_amount, bob_phase, swing, light, eating=None, pull=0.0, lowered=0.0,
              behind=(0, 0)):
    """Draw the held item, or the arm, in front of the camera.

    The numbers are the ones of Minecraft. ``swing`` goes from 0 to 1 during a
    punch, ``eating`` from 0 to 1 while the food is in the mouth, ``pull`` is
    how far a bow is drawn, ``lowered`` how far the hand is out of view, and
    ``behind`` the degrees it still has to turn, sideways and up, to follow it.
    """
    # The hand must never be cut by nearby blocks.
    glClear(GL_DEPTH_BUFFER_BIT)
    width, height = renderer.get_viewport_size()
    glMatrixMode(GL_PROJECTION)
    glPushMatrix()
    glLoadIdentity()
    gluPerspective(HAND_FOV, max(1, width) / float(max(1, height)), 0.05, 10.0)
    glMatrixMode(GL_MODELVIEW)
    glPushMatrix()
    glLoadIdentity()
    renderer.apply_view_bob(bob_amount, bob_phase)
    glRotatef(-behind[1] * 0.1, 1, 0, 0)
    glRotatef(behind[0] * 0.1, 0, 1, 0)
    if stack is None:
        _draw_arm(gui, light, swing, lowered)
    else:
        if eating is not None:
            left = 1 - eating
            if left < 0.8:
                glTranslatef(0, abs(math.cos(left * 8 * math.pi)) * 0.1, 0)
            near = 1 - left ** 27
            glTranslatef(0.6 * near, -0.5 * near, 0)
            glRotatef(90 * near, 0, 1, 0)
            glRotatef(10 * near, 1, 0, 0)
            glRotatef(30 * near, 0, 0, 1)
        elif pull <= 0:
            root = math.sqrt(swing)
            glTranslatef(-0.4 * math.sin(root * math.pi), 0.2 * math.sin(root * 2 * math.pi),
                         -0.2 * math.sin(swing * math.pi))
        glTranslatef(0.56, -0.52 - lowered * 0.6, -0.72)
        if pull > 0:
            # Shaking more the further it is drawn.
            glTranslatef(-0.279, 0.183 + math.sin(time.time() * 26) * max(0.0, pull - 0.1) * 0.004, 0.157)
            glRotatef(-13.935, 1, 0, 0)
            glRotatef(35.3, 0, 1, 0)
            glRotatef(-9.785, 0, 0, 1)
            glTranslatef(0, 0, pull * 0.04)
            glScalef(1, 1, 1 + pull * 0.2)
            glRotatef(-45, 0, 1, 0)
        elif eating is None:
            punch = math.sin(math.sqrt(swing) * math.pi)
            glRotatef(45 - 20 * math.sin(swing * swing * math.pi), 0, 1, 0)
            glRotatef(-20 * punch, 0, 0, 1)
            glRotatef(-80 * punch, 1, 0, 0)
            glRotatef(-45, 0, 1, 0)
        # How the models of items and blocks are held.
        if is_flat(stack):
            glTranslatef(1.13 * PIXEL, 3.2 * PIXEL, 1.13 * PIXEL)
            glRotatef(-90, 0, 1, 0)
            glRotatef(25, 0, 0, 1)
            glScalef(0.68, 0.68, 0.68)
        else:
            glRotatef(45, 0, 1, 0)
            glScalef(0.4, 0.4, 0.4)
        draw_stack(gui, stack, light, pull)
    glPopMatrix()
    glMatrixMode(GL_PROJECTION)
    glPopMatrix()
    glMatrixMode(GL_MODELVIEW)
