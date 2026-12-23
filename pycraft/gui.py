"""2D drawing with Minecraft's own GUI textures and font.

Everything is read at runtime from the user's Minecraft JAR. Without a JAR the
same layout is drawn with plain rectangles and a system font.

Coordinates are GUI units with the origin at the bottom left. One unit is
``scale`` screen pixels, like Minecraft's GUI scale.
"""

import contextlib
import math
import time
import zipfile

import pyglet
from pyglet.gl import *

from . import assets, blocks, items, meshes, potions, renderer, shapes
from .config import MENU_FONT_NAME
from .geometry import tex_coord

TEXTURES = 'assets/minecraft/textures/'
WHITE = (255, 255, 255, 255)
GRAY = (160, 160, 160, 255)
YELLOW = (255, 255, 85, 255)
RED = (255, 85, 85, 255)

# Blocks with their own item sprite.
BLOCK_SPRITES = {blocks.OAK_DOOR: 'item/oak_door', blocks.IRON_DOOR: 'item/iron_door',
                 blocks.REPEATER: 'item/repeater', blocks.BREWING_STAND: 'item/brewing_stand'}

# Items whose texture name differs from their display name.
ITEM_TEXTURE_NAMES = {
    items.EYE_OF_ENDER: 'ender_eye',
    items.CHEST_MINECART: 'chest_minecart',
    items.FURNACE_MINECART: 'furnace_minecart',
    items.SIGN: 'oak_sign',
    items.BOAT: 'oak_boat',
    items.RAW_PORKCHOP: 'porkchop',
    items.RAW_BEEF: 'beef',
    items.STEAK: 'cooked_beef',
    items.RAW_CHICKEN: 'chicken',
    items.RAW_FISH: 'cod',
    items.COOKED_FISH: 'cooked_cod',
    items.SLIMEBALL: 'slime_ball',
    items.GLISTERING_MELON: 'glistering_melon_slice',
}
ITEM_TEXTURE_NAMES.update((item_id, 'music_disc_' + name) for item_id, name in items.DISCS.items())
ITEM_TEXTURE_NAMES.update((item_id, 'splash_potion' if potion.splash else 'potion')
                          for item_id, potion in potions.POTIONS.items())


# Shine of enchanted items.
GLINT_COLOR = (120, 50, 190)


def glint(place=0.0):
    """Return how bright the shine is now, from 0 to 1, along an item."""
    return 0.3 + 0.7 * max(0.0, math.sin((time.time() * 0.35 + place * 0.5) * 2 * math.pi)) ** 2


@contextlib.contextmanager
def shining():
    """Draw again over what is there, adding colors with the shape of the texture."""
    glPushAttrib(GL_ENABLE_BIT | GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT | GL_TEXTURE_BIT)
    glEnable(GL_BLEND)
    glBlendFunc(GL_SRC_ALPHA, GL_ONE)
    glDepthFunc(GL_LEQUAL)
    glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_COMBINE)
    glTexEnvi(GL_TEXTURE_ENV, GL_COMBINE_RGB, GL_REPLACE)
    glTexEnvi(GL_TEXTURE_ENV, GL_SOURCE0_RGB, GL_PRIMARY_COLOR)
    try:
        yield
    finally:
        glPopAttrib()


class Gui(object):
    def __init__(self, jar_path, atlas):
        self.atlas = atlas
        self.scale = 1
        # The scale chosen in the options, or 0 for the largest that fits.
        self.chosen = 0
        # Whether the player's fishing rod is cast, which changes its picture.
        self.casting = False
        # Which of their pictures compasses and clocks show now.
        self.dials = {items.COMPASS: 0, items.CLOCK: 0}
        self.width = self.height = 1
        self._sprites = {}
        self._labels = {}
        self._glyphs = None
        self._zip = None
        if jar_path:
            try:
                self._zip = zipfile.ZipFile(jar_path)
            except (OSError, zipfile.BadZipFile):
                pass
        self._load_font()

    # ------------------------------------------------------------------
    # Setup
    # ------------------------------------------------------------------

    def resize(self, width, height):
        """Pick the largest scale that still leaves a 320x240 GUI."""
        self.scale = max(1, min(width // 320, height // 240))
        if self.chosen:
            self.scale = min(self.scale, self.chosen)
        self.width = width / self.scale
        self.height = height / self.scale

    def to_gui(self, x, y):
        """Convert window pixels to GUI units."""
        return x / self.scale, y / self.scale

    def begin(self):
        renderer.set_2d(self.width, self.height)
        glDisable(GL_CULL_FACE)
        glDisable(GL_FOG)
        glEnable(GL_BLEND)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)

    def end(self):
        glDisable(GL_BLEND)
        glEnable(GL_FOG)
        glEnable(GL_CULL_FACE)
        glColor4f(1, 1, 1, 1)

    def read_text(self, path):
        """Return a text file from the JAR, or None."""
        try:
            return self._zip.read('assets/minecraft/' + path).decode('utf-8')
        except (AttributeError, KeyError, UnicodeDecodeError):
            return None

    # ------------------------------------------------------------------
    # Shapes and sprites
    # ------------------------------------------------------------------

    def _quads(self, vertices, colors, tex=None, texture=None):
        count = len(vertices) // 2
        data = [('v2f', vertices), ('c4B', colors)]
        if texture is not None:
            glEnable(texture.target)
            glBindTexture(texture.target, texture.id)
            data.append(('t2f', tex))
        meshes.draw(count, GL_QUADS, *data)
        if texture is not None:
            glDisable(texture.target)

    def rect(self, x, y, w, h, color, top_color=None):
        """Fill a rectangle, optionally with a vertical gradient."""
        self._quads((x, y, x + w, y, x + w, y + h, x, y + h),
                    tuple(color) * 2 + tuple(top_color or color) * 2)

    def frame(self, x, y, w, h, color):
        """Draw a one-unit border inside a rectangle."""
        self.rect(x, y, w, 1, color)
        self.rect(x, y + h - 1, w, 1, color)
        self.rect(x, y + 1, 1, h - 2, color)
        self.rect(x + w - 1, y + 1, 1, h - 2, color)

    def texture(self, path):
        """Return a texture from the JAR (path without extension), or None."""
        if path not in self._sprites:
            self._sprites[path] = self._load_texture(path)
        return self._sprites[path]

    def repeating_texture(self, path):
        """Return a JAR texture that repeats beyond its edges, or None."""
        key = path + '#repeat'
        if key not in self._sprites:
            texture = self._load_texture(path)
            if texture is not None:
                glBindTexture(texture.target, texture.id)
                for parameter in (GL_TEXTURE_WRAP_S, GL_TEXTURE_WRAP_T):
                    glTexParameteri(texture.target, parameter, GL_REPEAT)
            self._sprites[key] = texture
        return self._sprites[key]

    def _load_texture(self, path):
        if self._zip is None:
            return None
        folder, _, name = path.rpartition('/')
        try:
            w, h, pixels = assets._read_texture_rgba(
                self._zip, TEXTURES + folder + '/', name + '.png', animated=False)
            if name.startswith('leather_') and not name.endswith('_overlay') or name == 'leather':
                pixels = self._dye_leather(folder, name, pixels)
        except Exception:
            return None
        texture = pyglet.image.ImageData(w, h, 'RGBA', bytes(pixels), pitch=w * 4).get_texture()
        glBindTexture(texture.target, texture.id)
        for parameter in (GL_TEXTURE_MIN_FILTER, GL_TEXTURE_MAG_FILTER):
            glTexParameteri(texture.target, parameter, GL_NEAREST)
        return texture

    def _dye_leather(self, folder, name, pixels):
        """Color leather armor brown, except for the parts in its overlay."""
        _, _, overlay = assets._read_texture_rgba(
            self._zip, TEXTURES + folder + '/', name + '_overlay.png', animated=False)
        result = bytearray(pixels)
        for at in range(0, len(result), 4):
            if overlay[at + 3]:
                result[at:at + 4] = overlay[at:at + 4]
            else:
                for channel, dye in enumerate((160, 101, 64)):
                    result[at + channel] = result[at + channel] * dye // 255
        return result

    def sprite(self, path, x, y, w=None, h=None, region=None, color=WHITE):
        """Draw a JAR texture. ``region`` is (x, y, w, h) in texels from the top left.

        Return False if the texture is not available.
        """
        return self.sprites(path, (x,), y, w, h, region, color)

    def sprites(self, path, columns, y, w=None, h=None, region=None, color=WHITE):
        """Draw a JAR texture at each x of ``columns``, at once. See ``sprite``.

        Return False if the texture is not available.
        """
        texture = self.texture(path)
        if texture is None:
            return False
        rx, ry, rw, rh = region or (0, 0, texture.width, texture.height)
        w = rw if w is None else w
        h = rh if h is None else h
        u0, v0 = texture.tex_coords[0:2]
        u1, v1 = texture.tex_coords[6:8]
        du, dv = (u1 - u0) / texture.width, (v1 - v0) / texture.height
        left, right = u0 + rx * du, u0 + (rx + rw) * du
        top, bottom = v1 - ry * dv, v1 - (ry + rh) * dv
        if columns:
            self._quads([c for x in columns for c in (x, y, x + w, y, x + w, y + h, x, y + h)],
                        tuple(color) * 4 * len(columns),
                        (left, bottom, right, bottom, right, top, left, top) * len(columns), texture)
        return True

    def tile(self, slot, x, y, w, h, color=WHITE):
        """Draw one tile of the block atlas."""
        self._quads((x, y, x + w, y, x + w, y + h, x, y + h), tuple(color) * 4,
                    tex_coord(*slot), self.atlas)

    def tiled(self, path, x, y, w, h, tile=(32, 32), offset=0):
        """Fill a rectangle with copies of a JAR texture, moved up by ``offset``. Return False without it."""
        texture = self.repeating_texture(path)
        if texture is None:
            return False
        u, top = w / tile[0], 1 - offset / tile[1]
        bottom = top - h / tile[1]
        self._quads((x, y, x + w, y, x + w, y + h, x, y + h), WHITE * 4, (0, bottom, u, bottom, u, top, 0, top),
                    texture)
        return True

    def blur(self, again=False):
        """Blur what is drawn so far, or draw again the last thing that was blurred."""
        renderer.blur(self.width, self.height, self.scale * 0.6, again)

    @contextlib.contextmanager
    def clipped(self, y, h):
        """Draw only inside a band of the screen."""
        w, pixels = renderer.get_viewport_size()
        glEnable(GL_SCISSOR_TEST)
        glScissor(0, int(y * pixels / self.height), int(w), max(0, int(h * pixels / self.height)))
        try:
            yield
        finally:
            glDisable(GL_SCISSOR_TEST)

    def picture(self, path):
        """Load a PNG file from the disk. Return its name for ``sprite``, or None if it can't be."""
        key = str(path)
        try:
            self._sprites[key] = pyglet.image.load(key).get_texture()
        except Exception:
            # Missing or damaged, in one of the many ways of the decoders.
            return None
        return key

    # ------------------------------------------------------------------
    # Text
    # ------------------------------------------------------------------

    def _load_font(self):
        texture = self.texture('font/ascii')
        if texture is None:
            return
        _, _, pixels = assets._read_texture_rgba(self._zip, TEXTURES + 'font/', 'ascii.png')
        cell = texture.width // 16
        widths = {}
        for code in range(33, 127):
            col, row = code % 16, code // 16
            width = 0
            for px in range(cell):
                for py in range(cell):
                    line = texture.height - 1 - (row * cell + py)
                    if pixels[(line * texture.width + col * cell + px) * 4 + 3] > 0:
                        width = px + 1
                        break
            widths[chr(code)] = width * 8 / cell + 1
        widths[' '] = 4
        self._glyphs = widths

    def text_width(self, text, scale=1):
        if self._glyphs is None:
            return self._label(text, WHITE, scale).content_width / self.scale
        return sum(self._glyphs.get(c, self._glyphs['?']) for c in text) * scale

    def fit(self, text, width):
        """Shorten ``text`` with dots so it fits in ``width``."""
        if self.text_width(text) <= width:
            return text
        while text and self.text_width(text + '...') > width:
            text = text[:-1]
        return text + '...'

    def wrap(self, text, width):
        """Split ``text`` in rows that fit in ``width``, between words where it can be."""
        rows, row = [], ''
        for word in text.split(' '):
            longer = row + ' ' + word if row else word
            if self.text_width(longer) <= width:
                row = longer
                continue
            if row:
                rows.append(row)
            row = ''
            for char in word:
                if self.text_width(row + char) > width:
                    rows.append(row)
                    row = ''
                row += char
        return rows + [row]

    def _label(self, text, color, scale):
        key = (text, color, scale, self.scale)
        label = self._labels.get(key)
        if label is None:
            if len(self._labels) > 300:
                self._labels.clear()
            label = pyglet.text.Label(text, font_name=MENU_FONT_NAME, font_size=6 * scale * self.scale,
                                      color=color, anchor_y='bottom')
            self._labels[key] = label
        return label

    def text(self, text, x, y, color=WHITE, align='left', shadow=True, scale=1):
        """Draw one line of text whose 8-unit-high cell starts at ``y``."""
        if not text:
            return
        if align != 'left':
            x -= self.text_width(text, scale) / (2 if align == 'center' else 1)
        # Snap to screen pixels so glyphs stay crisp.
        x, y = round(x * self.scale) / self.scale, round(y * self.scale) / self.scale
        if shadow:
            dark = (color[0] // 4, color[1] // 4, color[2] // 4, color[3])
            self._draw_text(text, x + scale, y - scale, dark, scale)
        self._draw_text(text, x, y, color, scale)

    def runes(self, text, x, y, width, color):
        """Write something nobody can read, as on the enchanting table."""
        texture = self.texture('font/ascii_sga')
        if texture is None:
            self.text(self.fit(text, width), x, y, color, shadow=False)
            return
        vertices, tex, right = [], [], x + width
        for char in text.upper():
            if x + 8 > right:
                break
            if char != ' ':
                u, v = ord(char) % 16 / 16, 1 - ord(char) // 16 / 16
                vertices += [x, y, x + 8, y, x + 8, y + 8, x, y + 8]
                tex += [u, v - 1 / 16, u + 1 / 16, v - 1 / 16, u + 1 / 16, v, u, v]
            x += 7 if char != ' ' else 4
        self._quads(vertices, tuple(color) * (len(vertices) // 2), tex, texture)

    def _draw_text(self, text, x, y, color, scale):
        if self._glyphs is None:
            glPushMatrix()
            glTranslatef(x, y - scale, 0)
            glScalef(1 / self.scale, 1 / self.scale, 1)
            self._label(text, color, scale).draw()
            glPopMatrix()
            return
        texture = self.texture('font/ascii')
        size = 8 * scale
        vertices, tex = [], []
        for char in text:
            if char not in self._glyphs:
                char = '?'
            if char != ' ':
                col, row = ord(char) % 16, ord(char) // 16
                u, v = col / 16, 1 - row / 16
                vertices += [x, y, x + size, y, x + size, y + size, x, y + size]
                tex += [u, v - 1 / 16, u + 1 / 16, v - 1 / 16, u + 1 / 16, v, u, v]
            x += self._glyphs[char] * scale
        if vertices:
            self._quads(vertices, tuple(color) * (len(vertices) // 2), tex, texture)

    # ------------------------------------------------------------------
    # Widgets and items
    # ------------------------------------------------------------------

    def button(self, x, y, w, h, text, hovered=False, enabled=True, color=None):
        name = 'button' if enabled and not hovered else 'button_highlighted' if enabled else 'button_disabled'
        if not self.bar('gui/sprites/widget/' + name, x, y, w, h):
            shade = (70 if not enabled else 125 if hovered else 105)
            self.rect(x, y, w, h, (shade, shade, shade, 255))
            self.frame(x, y, w, h, WHITE if hovered and enabled else (0, 0, 0, 255))
        self.text(self.fit(text, w - 8), x + w / 2, y + (h - 8) / 2, color or (WHITE if enabled else GRAY), 'center')

    def bar(self, path, x, y, w, h):
        """Draw a widget of another width, joining both ends of its texture. Return False without it."""
        texture = self.texture(path)
        if texture is None:
            return False
        half = w / 2
        self.sprite(path, x, y, half, h, (0, 0, half, texture.height))
        self.sprite(path, x + half, y, half, h, (texture.width - half, 0, half, texture.height))
        return True

    def tab(self, x, y, w, h, text, selected, hovered):
        """One of the tabs over a page."""
        path = 'gui/sprites/widget/tab' + ('_selected' if selected else '') + ('_highlighted' if hovered else '')
        if not self.bar(path, x, y, w, h):
            self.rect(x, y, w, h, (0, 0, 0, 60 if selected else 160))
        self.text(text, x + w / 2, y + (h - 8) / 2 - (0 if selected else 1), align='center')
        if selected:
            half = self.text_width(text) / 2
            self.rect(x + w / 2 - half, y + 2, half * 2, 1, WHITE)

    def slider(self, x, y, w, h, text, value, hovered=False, enabled=True):
        """A bar with a handle at ``value``, from 0 to 1, and its text over them."""
        folder = 'gui/sprites/widget/'
        if not self.bar(folder + 'slider', x, y, w, h) and not self.bar(folder + 'button_disabled', x, y, w, h):
            self.rect(x, y, w, h, (60, 60, 60, 255))
            self.frame(x, y, w, h, (0, 0, 0, 255))
        handle = x + value * (w - 8)
        name = 'gui/sprites/widget/slider_handle' + ('_highlighted' if hovered and enabled else '')
        if self.texture(name) is not None:
            self.sprite(name, handle, y, 8, h, (0, 0, 8, 20))
        else:
            self.button(handle, y, 8, h, '', hovered, enabled)
        color = WHITE if enabled else GRAY
        self.text(self.fit(text, w - 8), x + w / 2, y + (h - 8) / 2, color, 'center')

    def panel(self, x, y, w, h):
        """Plain inventory window used when the JAR is not available."""
        self.rect(x, y, w, h, (198, 198, 198, 255))
        self.frame(x, y, w, h, (40, 40, 40, 255))

    def slot(self, x, y):
        self.rect(x - 1, y - 1, 18, 18, (139, 139, 139, 255))
        self.frame(x - 1, y - 1, 18, 18, (70, 70, 70, 255))

    def item_texture(self, stack):
        """Return the JAR path of an item's sprite, or None for blocks."""
        if stack.get('kind') == items.KIND_BLOCK:
            path = BLOCK_SPRITES.get(stack['id'])
            # Without it, the block itself is drawn.
            return path if path and self.texture(path) is not None else None
        item_id = stack['id']
        if item_id == items.FISHING_ROD and self.casting:
            return 'item/fishing_rod_cast'
        if item_id == items.MAP:
            return 'item/filled_map' if stack.get('map') is not None else 'item/map'
        if item_id in self.dials:
            name = 'item/%s_%02d' % ('compass' if item_id == items.COMPASS else 'clock', self.dials[item_id])
            if self.texture(name) is not None:
                return name
        name = ITEM_TEXTURE_NAMES.get(item_id) or items.stack_name(stack).lower().replace(' ', '_')
        return 'item/' + name

    def icon(self, stack, x, y):
        """Draw a 16x16 item: a sprite, or a small isometric block."""
        path = self.item_texture(stack)
        if path is not None:
            potion = potions.of(stack)
            if potion and not self.sprite('item/potion_overlay', x, y, 16, 16, color=potion.color + (255,)):
                self.rect(x + 3, y + 1, 10, 9, potion.color + (255,))
            if not self.sprite(path, x, y, 16, 16):
                self.text(items.stack_name(stack)[:2], x + 8, y + 4, align='center')
            elif stack.get('enchants'):
                self._glint(path, x, y)
            return
        spec = blocks.BLOCKS.get(stack['id'], {}).get('tex_spec')
        if spec is None:
            return
        faces = shapes.item_faces(stack['id'])
        if faces:
            self._icon_faces(faces, x, y)
            return
        if blocks.shape(stack['id']) != 'cube':
            self.tile(spec[2], x, y, 16, 16)
            return
        front = spec[3] if len(spec) > 3 else spec[2]
        l, r, m = x + 1, x + 15, x + 8
        for tile, shade, quad in (
            (spec[0], 255, (l, y + 12, m, y + 8.5, r, y + 12, m, y + 15.5)),
            (front, 200, (l, y + 4, m, y + 0.5, m, y + 8.5, l, y + 12)),
            (spec[2], 150, (m, y + 0.5, r, y + 4, r, y + 12, m, y + 8.5)),
        ):
            self._quads(quad, (shade, shade, shade, 255) * 4, tex_coord(*tile), self.atlas)

    def _glint(self, path, x, y):
        """Run a purple shine over a sprite."""
        texture = self.texture(path)
        coords = texture.tex_coords
        u0, v0, u1, v1 = coords[0], coords[1], coords[6], coords[7]
        vertices, colors, tex = [], [], []
        for strip in range(8):
            left, right = strip / 8.0, (strip + 1) / 8.0
            vertices += [x + left * 16, y, x + right * 16, y, x + right * 16, y + 16, x + left * 16, y + 16]
            # Leaning: the top goes a little ahead.
            for part, lean in ((left, 0), (right, 0), (right, 0.3), (left, 0.3)):
                colors += [int(c * glint(part + lean)) for c in GLINT_COLOR] + [255]
            tex += [u0 + (u1 - u0) * left, v0, u0 + (u1 - u0) * right, v0,
                    u0 + (u1 - u0) * right, v1, u0 + (u1 - u0) * left, v1]
        with shining():
            self._quads(vertices, colors, tex, texture)

    def _icon_faces(self, faces, x, y):
        """Draw a block made of boxes as seen from a corner, like the cubes."""
        # Only the top, front and right sides can be seen; far ones go first.
        shades = {0: 255, 4: 200, 3: 150}
        seen = sorted((f for f in faces if f.side in shades),
                      key=lambda f: sum(sum(corner) for corner in f.corners))
        vertices, colors, coordinates = [], [], []
        for face in seen:
            for (cx, cy, cz), uv in zip(face.corners, face.atlas_coordinates()):
                vertices += [x + 8 + 7 * (cx - cz), y + 0.5 + 8 * cy + 3.5 * (2 - cx - cz)]
                coordinates += uv
            colors += [shades[face.side]] * 3 + [255]
            colors += colors[-4:] * 3
        self._quads(vertices, colors, coordinates, self.atlas)

    def stack(self, stack, x, y):
        """Draw an item with its count and durability bar."""
        if not stack:
            return
        self.icon(stack, x, y)
        count = stack.get('count', 1)
        if count > 1:
            self.text(str(count), x + 17, y - 1, align='right')
        if items.is_tool(stack):
            maximum = items.max_durability(stack)
            left = max(0.0, min(1.0, stack.get('durability', maximum) / float(maximum or 1)))
            if left < 1.0:
                self.rect(x + 2, y + 1, 13, 2, (0, 0, 0, 255))
                self.rect(x + 2, y + 2, round(13 * left), 1,
                          (int(255 * (1 - left)), int(255 * left), 0, 255))

    def tooltip(self, text, x, y, details=()):
        """Write a name next to the mouse, with more lines below it."""
        w = max(self.text_width(line) for line in (text,) + tuple(details))
        more = 2 + 10 * len(details) if details else 0
        x = min(x + 8, self.width - w - 6)
        y = max(6, min(y + 8, self.height - 14) - more)
        self.rect(x - 4, y - 4, w + 8, 16 + more, (16, 0, 16, 240))
        self.frame(x - 3, y - 3, w + 6, 14 + more, (60, 10, 160, 255))
        self.text(text, x, y + more, (85, 255, 255, 255) if details else WHITE)
        for i, line in enumerate(details):
            self.text(line, x, y + more - 12 - 10 * i, (170, 170, 170, 255))
