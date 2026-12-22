"""Minecraft 1.0-style screens: title, worlds, options, pause and dialogs.

Widget positions are in GUI units measured from the top left, as in Minecraft.
Each screen talks to the game only through the window's public actions.
"""

import math
import random
import time

import pyglet
from pyglet.gl import (GL_DEPTH_BUFFER_BIT, GL_DEPTH_TEST, GL_MODELVIEW, GL_PROJECTION, GL_QUADS, glBindTexture,
                       glClear, glDisable, glEnable, glFrustum, glLoadIdentity, glMatrixMode, glPopMatrix,
                       glPushMatrix, glRotatef, glScalef, glTranslatef)
from pyglet.window import key, mouse

from . import assets, controls, options, protocol, storage, testworld
from .client import Client, HostedServer, parse_address
from .config import END, MODE_CREATIVE, MODE_SURVIVAL, NETHER, OVERWORLD, RENDER_DISTANCES, VERSION
from .geometry import tex_coord
from .gui import GRAY, RED, WHITE, YELLOW

BUTTON_HEIGHT = 20

# The letters of the logo, five blocks wide and seven high.
LOGO = {
    'P': ('####.', '#...#', '#...#', '####.', '#....', '#....', '#....'),
    'Y': ('#...#', '#...#', '.#.#.', '..#..', '..#..', '..#..', '..#..'),
    'C': ('.###.', '#...#', '#....', '#....', '#....', '#...#', '.###.'),
    'R': ('####.', '#...#', '#...#', '####.', '#.#..', '#..#.', '#...#'),
    'A': ('.###.', '#...#', '#...#', '#####', '#...#', '#...#', '#...#'),
    'F': ('#####', '#....', '#....', '####.', '#....', '#....', '#....'),
    'T': ('#####', '..#..', '..#..', '..#..', '..#..', '..#..', '..#..'),
}
# Each block of the logo, and how far it stands out, in units of the screen.
LOGO_BLOCK, LOGO_DEPTH = 6, 14
DEFAULT_SPLASHES = ['Made with Python!', 'Blocks!', 'Also try Minecraft!']


class Button(object):
    def __init__(self, x, top, w, text, action, enabled=True, color=None):
        self.x, self.top, self.w = x, top, w
        self.text, self.action, self.enabled, self.color = text, action, enabled, color


class Slider(object):
    """A bar with a handle that is dragged: ``value`` goes from 0 to 1.

    ``label`` gives its text for a value, and ``change`` is called with each new value, and with
    ``done`` when the handle is let go.
    """

    def __init__(self, x, top, w, value, label, change, enabled=True):
        self.x, self.top, self.w = x, top, w
        self.value, self.label, self.change, self.enabled = value, label, change, enabled

    def move_to(self, x, done=False):
        value = min(1.0, max(0.0, (x - self.x - 4) / float(self.w - 8)))
        if value != self.value or done:
            self.value = value
            self.change(value, done)


class TextField(object):
    def __init__(self, x, top, w, text='', limit=32, hidden=False):
        self.x, self.top, self.w = x, top, w
        # A ``hidden`` one, for passwords, shows only how long it is.
        self.text, self.limit, self.hidden = text, limit, hidden
        self.focused = False

    def type(self, text):
        # The bitmap font only covers printable ASCII.
        text = ''.join(c for c in text if ' ' <= c <= '~')
        self.text = (self.text + text)[:self.limit]

    def backspace(self):
        self.text = self.text[:-1]


class Screen(object):
    """A menu page. Subclasses create their widgets in ``layout``."""

    title = None

    def __init__(self, window):
        self.window = window
        self.gui = window.gui
        self.buttons = []
        self.fields = []
        self.sliders = []
        # The slider being dragged.
        self.dragging = None

    def layout(self):
        """Create widgets for the current GUI size."""

    def center(self, w=200):
        return int(self.gui.width - w) // 2

    def contains(self, widget, x, y):
        top = self.gui.height - y
        return (widget.x <= x < widget.x + widget.w and
                widget.top <= top < widget.top + BUTTON_HEIGHT)

    def draw_background(self):
        if self.window.model is None:
            self.gui.dirt_background()
        else:
            self.gui.rect(0, 0, self.gui.width, self.gui.height, (16, 16, 16, 208), (16, 16, 16, 192))

    def draw(self, x, y):
        self.draw_background()
        self.draw_content(x, y)
        self.draw_widgets(x, y)

    def draw_content(self, x, y):
        pass

    def draw_widgets(self, x, y):
        gui = self.gui
        if self.title:
            self.label(self.title, gui.width / 2, 15, align='center')
        for field in self.fields:
            bottom = gui.height - field.top - BUTTON_HEIGHT
            gui.rect(field.x, bottom, field.w, BUTTON_HEIGHT, (0, 0, 0, 255))
            gui.frame(field.x - 1, bottom - 1, field.w + 2, BUTTON_HEIGHT + 2,
                      WHITE if field.focused else GRAY)
            text = '*' * len(field.text) if field.hidden else field.text
            while gui.text_width(text + '_') > field.w - 8:
                text = text[1:]
            if field.focused and int(time.time() * 2) % 2:
                text += '_'
            gui.text(text, field.x + 4, bottom + 6)
        for button in self.buttons:
            gui.button(button.x, gui.height - button.top - BUTTON_HEIGHT, button.w, BUTTON_HEIGHT,
                       button.text, self.contains(button, x, y), button.enabled, button.color)
        for slider in self.sliders:
            gui.slider(slider.x, gui.height - slider.top - BUTTON_HEIGHT, slider.w, BUTTON_HEIGHT,
                       slider.label(slider.value), slider.value,
                       self.dragging is slider or self.contains(slider, x, y), slider.enabled)

    def label(self, text, x, top, color=WHITE, align='left'):
        self.gui.text(text, x, self.gui.height - top - 8, color, align)

    def click(self, x, y, button):
        if button != mouse.LEFT:
            return
        for field in self.fields:
            field.focused = self.contains(field, x, y)
        for widget in self.buttons:
            if widget.enabled and self.contains(widget, x, y):
                self.window.sounds.play('click')
                widget.action()
                return
        for slider in self.sliders:
            if slider.enabled and self.contains(slider, x, y):
                self.window.sounds.play('click')
                self.dragging = slider
                slider.move_to(x)
                return

    def drag(self, x, y):
        if self.dragging is not None:
            self.dragging.move_to(x)

    def release(self, x, y):
        if self.dragging is not None:
            self.dragging.move_to(x, done=True)
            self.dragging = None

    def type(self, text):
        for field in self.fields:
            if field.focused:
                field.type(text)
                self.changed()

    def backspace(self):
        for field in self.fields:
            if field.focused:
                field.backspace()
                self.changed()

    def changed(self):
        """Called after a text field is edited."""

    def key(self, symbol):
        if symbol == key.ESCAPE:
            self.back()
        elif symbol == key.TAB and self.fields:
            index = next((i for i, f in enumerate(self.fields) if f.focused), -1)
            for i, field in enumerate(self.fields):
                field.focused = i == (index + 1) % len(self.fields)

    def scroll(self, amount):
        pass

    def back(self):
        """Leave the screen with Escape."""


class TitleScreen(Screen):
    def __init__(self, window):
        super(TitleScreen, self).__init__(window)
        text = self.gui.read_text('texts/splashes.txt')
        splashes = [s for s in (text or '').splitlines() if s and all(' ' <= c <= '~' for c in s)]
        self.splash = random.choice(splashes or DEFAULT_SPLASHES)

    def layout(self):
        w = self.window
        x, top = self.center(), int(self.gui.height) // 4 + 48
        self.buttons = [
            Button(x, top, 200, 'Singleplayer', lambda: w.open_screen(WorldScreen(w))),
            Button(x, top + 24, 200, 'Multiplayer', lambda: w.open_screen(MultiplayerScreen(w))),
            Button(x, top + 60, 98, 'Options...', lambda: w.open_screen(OptionsScreen(w, self))),
            Button(x + 102, top + 60, 98, 'Quit Game', w.quit_app),
        ]

    def draw_background(self):
        gui = self.gui
        if not self.window.draw_panorama():
            gui.dirt_background()
            return
        gui.rect(0, 0, gui.width, gui.height, (0, 0, 0, 130), (255, 255, 255, 40))

    def draw_content(self, x, y):
        gui = self.gui
        self._draw_logo()
        glPushMatrix()
        glTranslatef(gui.width / 2 + 96, gui.height - 80, 0)
        glRotatef(20, 0, 0, 1)
        pulse = 1.8 - abs(math.sin(time.time() * math.pi)) * 0.1
        size = min(1.6, pulse * 100 / (gui.text_width(self.splash) + 32))
        glScalef(size, size, 1)
        gui.text(self.splash, 0, 0, YELLOW, 'center')
        glPopMatrix()
        gui.text('PyCraft %s' % VERSION.rsplit('.0', 1)[0], 2, 2)
        gui.text('Not affiliated with Mojang', gui.width - 2, 2, align='right')

    def _draw_logo(self):
        draw_logo(self.gui, self.gui.height - 28)


def draw_logo(gui, top):
    """Draw the name in blocks of cobblestone that stand out of the screen, seen from below."""
    size, word = LOGO_BLOCK, 'PYCRAFT'
    cells = set()
    for i, letter in enumerate(word):
        for row, line in enumerate(LOGO[letter]):
            for col, mark in enumerate(line):
                if mark == '#':
                    cells.add((i * 6 + col, row))
    left = (gui.width - (len(word) * 6 - 1) * size) / 2.0
    u0, v0, u1 = tex_coord(3, 1)[:3]
    step = (u1 - u0) / 4
    vertices, colors, tex = [], [], []

    def face(corners, shade, col, row):
        for x, y, z in corners:
            vertices.extend((x, y, z))
        colors.extend((shade, shade, shade, 255) * 4)
        u, v = u0 + col % 4 * step, v0 + (3 - row % 4) * step
        tex.extend((u, v, u + step, v, u + step, v + step, u, v + step))

    back = -LOGO_DEPTH
    for col, row in cells:
        x0 = left + col * size
        y1 = top - row * size
        x1, y0 = x0 + size, y1 - size
        face(((x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0)), 255, col, row)
        if (col, row + 1) not in cells:
            face(((x0, y0, back), (x1, y0, back), (x1, y0, 0), (x0, y0, 0)), 70, col, row)
        if (col, row - 1) not in cells:
            face(((x0, y1, 0), (x1, y1, 0), (x1, y1, back), (x0, y1, back)), 200, col, row)
        if (col - 1, row) not in cells:
            face(((x0, y0, back), (x0, y0, 0), (x0, y1, 0), (x0, y1, back)), 120, col, row)
        if (col + 1, row) not in cells:
            face(((x1, y0, 0), (x1, y0, back), (x1, y1, back), (x1, y1, 0)), 120, col, row)
    # A view from the middle of the screen, where the screen is at its own size.
    distance = gui.height * 0.7
    near, far = 1.0, distance + 100
    w, h = gui.width, gui.height
    glMatrixMode(GL_PROJECTION)
    glPushMatrix()
    glLoadIdentity()
    glFrustum(-w / 2.0 * near / distance, w / 2.0 * near / distance,
              -h / 2.0 * near / distance, h / 2.0 * near / distance, near, far)
    glMatrixMode(GL_MODELVIEW)
    glPushMatrix()
    glLoadIdentity()
    glTranslatef(-w / 2.0, -h / 2.0, -distance)
    glClear(GL_DEPTH_BUFFER_BIT)
    glEnable(GL_DEPTH_TEST)
    glEnable(gui.atlas.target)
    glBindTexture(gui.atlas.target, gui.atlas.id)
    pyglet.graphics.draw(len(vertices) // 3, GL_QUADS, ('v3f', vertices), ('c4B', colors), ('t2f', tex))
    glDisable(gui.atlas.target)
    # A dark edge around each letter, behind it.
    edge = []
    for col, row in cells:
        x0, y1 = left + col * size - 1, top - row * size + 1
        edge.extend((x0, y1 - size - 2, back, x0 + size + 2, y1 - size - 2, back, x0 + size + 2, y1, back, x0, y1, back))
    pyglet.graphics.draw(len(edge) // 3, GL_QUADS, ('v3f', edge), ('c4B', (0, 0, 0, 255) * (len(edge) // 3)))
    glDisable(GL_DEPTH_TEST)
    glPopMatrix()
    glMatrixMode(GL_PROJECTION)
    glPopMatrix()
    glMatrixMode(GL_MODELVIEW)


class WorldScreen(Screen):
    title = 'Select World'
    ROW = 36
    WIDTH = 220

    def __init__(self, window):
        super(WorldScreen, self).__init__(window)
        self.worlds = storage.list_worlds()
        self.selected = None
        self.offset = 0
        self.last_click = (None, 0.0)

    def layout(self):
        w = self.window
        left, bottom = self.center(308), int(self.gui.height)
        chosen = self.selected is not None
        self.buttons = [
            Button(left, bottom - 52, 150, 'Play Selected World', self.play, chosen),
            Button(left + 158, bottom - 52, 150, 'Create New World',
                   lambda: w.open_screen(CreateWorldScreen(w))),
            Button(left, bottom - 28, 150, 'Delete', self.ask_delete, chosen),
            Button(left + 158, bottom - 28, 150, 'Cancel', self.back),
        ]
        self.scroll(0)

    def _list_height(self):
        return self.gui.height - 32 - 64

    def scroll(self, amount):
        limit = max(0, len(self.worlds) * self.ROW + 8 - self._list_height())
        self.offset = max(0, min(limit, self.offset - amount * self.ROW / 2))

    def draw_content(self, x, y):
        gui = self.gui
        bottom, top = 64, gui.height - 32
        gui.dirt_background(self.offset, bottom, top, shade=32)
        left = self.center(self.WIDTH)
        for i, world in enumerate(self.worlds):
            y1 = top - 4 - i * self.ROW + self.offset
            y0 = y1 - self.ROW
            if y1 < bottom or y0 > top:
                continue
            if i == self.selected:
                gui.rect(left - 2, y0 + 2, self.WIDTH + 4, self.ROW, GRAY)
                gui.rect(left - 1, y0 + 3, self.WIDTH + 2, self.ROW - 2, (0, 0, 0, 255))
            gui.text(gui.fit(world['name'], self.WIDTH - 4), left + 2, y1 - 8)
            when = time.strftime('%Y-%m-%d %H:%M', time.localtime(world['modified']))
            gui.text(gui.fit('%s (%s)' % (world['id'], when), self.WIDTH - 4), left + 2, y1 - 19, GRAY)
            gui.text(gui.fit('%s Mode, Seed: %s' % (world['mode'].title(), world['seed']), self.WIDTH - 4),
                     left + 2, y1 - 30, GRAY)
        if not self.worlds:
            gui.text('No worlds yet', gui.width / 2, (top + bottom) / 2, GRAY, 'center')
        # Cover rows that scrolled past the edges of the list.
        gui.dirt_background(0, top, gui.height)
        gui.dirt_background(0, 0, bottom)
        gui.rect(0, top - 4, gui.width, 4, (0, 0, 0, 0), (0, 0, 0, 255))
        gui.rect(0, bottom, gui.width, 4, (0, 0, 0, 255), (0, 0, 0, 0))

    def click(self, x, y, button):
        top = self.gui.height - 32
        if button == mouse.LEFT and 64 < y < top and abs(x - self.gui.width / 2) < self.WIDTH / 2:
            index = int((top - 4 + self.offset - y) // self.ROW)
            if 0 <= index < len(self.worlds):
                previous, when = self.last_click
                now = time.time()
                self.selected, self.last_click = index, (index, now)
                self.layout()
                if previous == index and now - when < 0.4:
                    self.play()
            return
        super(WorldScreen, self).click(x, y, button)

    def key(self, symbol):
        if symbol in (key.RETURN, key.ENTER) and self.selected is not None:
            self.play()
        else:
            super(WorldScreen, self).key(symbol)

    def play(self):
        self.window.start_world(self.worlds[self.selected])

    def ask_delete(self):
        w, world = self.window, self.worlds[self.selected]

        def delete():
            storage.delete_world(world['id'])
            w.open_screen(WorldScreen(w))

        w.open_screen(ConfirmScreen(
            w, 'Are you sure you want to delete this world?',
            "'%s' will be lost forever! (A long time!)" % world['name'],
            'Delete', delete, 'Cancel', lambda: w.open_screen(WorldScreen(w))))

    def back(self):
        self.window.open_screen(TitleScreen(self.window))


class CreateWorldScreen(Screen):
    title = 'Create New World'

    def __init__(self, window):
        super(CreateWorldScreen, self).__init__(window)
        self.mode = MODE_SURVIVAL
        x = self.center()
        self.name = TextField(x, 60, 200, 'New World')
        self.seed = TextField(x, 140, 200)
        self.name.focused = True
        self.fields = [self.name, self.seed]

    def layout(self):
        x, bottom = self.center(), int(self.gui.height)
        left = self.center(308)
        for field in self.fields:
            field.x = x
        self.buttons = [
            Button(x, 92, 200, 'Game Mode: %s' % self.mode.title(), self.toggle_mode),
            Button(left, bottom - 28, 150, 'Create New World', self.create, bool(self.name.text.strip())),
            Button(left + 158, bottom - 28, 150, 'Cancel', self.back),
        ]

    changed = layout

    def draw_content(self, x, y):
        left = self.name.x
        self.label('World Name', left, 47, GRAY)
        self.label('Seed for the World Generator', left, 127, GRAY)
        self.label('Leave blank for a random seed, or "pruebas"', left, 165, GRAY)
        self.label('for a world to try everything', left, 175, GRAY)

    def toggle_mode(self):
        self.mode = MODE_CREATIVE if self.mode == MODE_SURVIVAL else MODE_SURVIVAL
        self.layout()

    def create(self):
        name = self.name.text.strip()
        if name:
            trying = testworld.wanted(self.seed.text)
            self.window.start_world({
                'id': storage.new_world_id(name),
                'name': name,
                'seed': testworld.SEED if trying else storage.parse_seed(self.seed.text),
                'mode': self.mode,
                'testworld': trying,
            })

    def key(self, symbol):
        if symbol in (key.RETURN, key.ENTER):
            self.create()
        else:
            super(CreateWorldScreen, self).key(symbol)

    def back(self):
        self.window.open_screen(WorldScreen(self.window))


def fov_name(degrees):
    """Return how the field of view is shown, as Minecraft does at both ends."""
    return 'Normal' if degrees == options.FOV_NORMAL else 'Quake Pro' if degrees == options.FOV_RANGE[1] else str(
        degrees)


class OptionListScreen(Screen):
    """A page of options in two columns, with Done under them. ``items`` gives them, made by the helpers below."""

    def __init__(self, window, parent):
        super(OptionListScreen, self).__init__(window)
        self.parent = parent

    def items(self):
        return []

    def layout(self):
        # Place them: (make, column, row), a wide one alone in its row.
        places, row, column = [], 0, 0
        for make in self.items():
            if getattr(make, 'wide', False):
                if column:
                    row, column = row + 1, 0
                places.append((make, None, row))
                row += 1
            else:
                places.append((make, column, row))
                row, column = (row + 1, 0) if column else (row, 1)
        rows = row + (1 if column else 0)
        step = 24
        top = max(28, min(int(self.gui.height) // 6, int(self.gui.height) - 40 - rows * step - 30))
        left = self.center(308)
        self.buttons, self.sliders = [], []
        for make, column, row in places:
            if column is None:
                widget = make(left, top + row * step, 308)
            else:
                widget = make(left + column * 158, top + row * step, 150)
            (self.sliders if isinstance(widget, Slider) else self.buttons).append(widget)
        self.buttons.append(Button(self.center(), top + rows * step + 12, 200, 'Done', self.back))

    def back(self):
        self.window.open_screen(self.parent)

    # Helpers that return how to make a widget at (x, top, width).

    def toggle(self, label, name, enabled=True):
        w = self.window

        def flip():
            w.set_option(name, not w.options[name])
            self.layout()
        return lambda x, top, width: Button(x, top, width, '%s: %s' % (label, 'ON' if w.options[name] else 'OFF'),
                                            flip, enabled)

    def choice(self, label, name, names, enabled=True):
        """A button that goes through some choices, kept by their number."""
        w = self.window

        def next_one():
            value = w.options[name]
            # A choice of two may be kept as false or true.
            w.set_option(name, not value if isinstance(value, bool) else (value + 1) % len(names))
            self.layout()
        return lambda x, top, width: Button(x, top, width, '%s: %s' % (label, names[int(w.options[name])]),
                                            next_one, enabled)

    def slider(self, name, low, high, text, change=None, enabled=True, values=None):
        """A slider over whole numbers from ``low`` to ``high``, or over some ``values``; ``text`` shows one."""
        w = self.window
        change = change or (lambda value, done: w.set_option(name, value, save=done))
        if values is None:
            values = list(range(low, high + 1))
        current = w.options[name]
        start = values.index(min(values, key=lambda v: abs(v - current))) / float(max(1, len(values) - 1))

        def pick(fraction):
            return values[int(round(fraction * (len(values) - 1)))]
        return lambda x, top, width: Slider(x, top, width, start, lambda f: text(pick(f)),
                                            lambda f, done: change(pick(f), done), enabled)

    def screen(self, label, kind):
        return lambda x, top, width: Button(x, top, width, label, lambda: self.window.open_screen(
            kind(self.window, self)))

    @staticmethod
    def wide(make):
        """Make a widget take both columns."""
        make.wide = True
        return make


class OptionsScreen(OptionListScreen):
    title = 'Options'

    def items(self):
        low, high = options.FOV_RANGE
        return [
            self.slider('fov', low, high, lambda v: 'FOV: %s' % fov_name(v)),
            self.choice('Difficulty', 'difficulty', options.DIFFICULTIES),
            self.screen('Music & Sounds...', SoundsScreen),
            self.screen('Video Settings...', VideoScreen),
            self.screen('Controls...', ControlsScreen),
            self.screen('Accessibility...', AccessibilityScreen),
            self.toggle('Discord Status', 'discord'),
            self.screen('Credits', CreditsScreen),
        ]


def _percent_text(label, off='OFF'):
    return lambda value: '%s: %s' % (label, '%d%%' % value if value else off)


class SoundsScreen(OptionListScreen):
    title = 'Music & Sound Options'

    def items(self):
        w = self.window
        works = w.sounds.works

        def volume(name, label):
            text = _percent_text(label) if works else (lambda value: '%s: No device' % label)
            return self.slider(name, 0, 100, text, lambda value, done: w.set_volume(name, value, save=done), works)
        return ([self.wide(volume('volume', 'Master Volume'))]
                + [volume(name, label) for name, label in options.SOUND_CATEGORIES]
                + [self.choice('Music Frequency', 'music_frequency', options.MUSIC_FREQUENCIES),
                   self.toggle('Show Subtitles', 'subtitles')])


class VideoScreen(OptionListScreen):
    title = 'Video Settings'

    def items(self):
        w = self.window
        low, high = options.FPS_RANGE
        gui_scales = ['Auto', '1', '2', '3', '4']

        def brightness(value):
            return 'Brightness: %s' % ('Moody' if value == 0 else 'Bright' if value == 100 else
                                       'Default' if value == 50 else '+%d%%' % (value - 50) if value > 50
                                       else '-%d%%' % (50 - value))
        return [
            self.choice('Graphics', 'graphics', options.GRAPHICS),
            self.slider('render_distance', 0, 0, lambda v: 'Render Distance: %d chunks' % v,
                        values=list(RENDER_DISTANCES)),
            self.slider('max_fps', low, high, lambda v: 'Max Framerate: %s' % ('Unlimited' if v == high else
                                                                            '%d fps' % v),
                        values=list(range(low, high + 1, 10))),
            self.toggle('VSync', 'vsync'),
            self.choice('GUI Scale', 'gui_scale', gui_scales),
            self.slider('brightness', 0, 100, brightness),
            self.choice('Particles', 'particles', options.PARTICLES),
            self.toggle('Fullscreen', 'fullscreen'),
            self.toggle('View Bobbing', 'view_bobbing'),
            self.slider('distortion', 0, 100, _percent_text('Distortion Effects')),
            self.slider('fov_effects', 0, 100, _percent_text('FOV Effects')),
            self.slider('damage_tilt', 0, 100, _percent_text('Damage Tilt')),
        ]


class ControlsScreen(OptionListScreen):
    title = 'Controls'

    def items(self):
        low, high = options.SENSITIVITY_RANGE
        return [
            self.slider('sensitivity', low, high, lambda v: 'Sensitivity: %d%%' % v),
            self.toggle('Invert Mouse', 'invert_mouse'),
            self.slider('scroll_sensitivity', 10, 500, lambda v: 'Scroll Sensitivity: %.1f' % (v / 100.0),
                        values=list(range(10, 501, 10))),
            self.toggle('Auto-Jump', 'auto_jump'),
            self.choice('Sneak', 'toggle_sneak', HOLD_TOGGLE),
            self.choice('Sprint', 'toggle_sprint', HOLD_TOGGLE),
            self.wide(self.screen('Key Binds...', KeyBindsScreen)),
        ]


# How a key that is held works: false is Hold, true is Toggle.
HOLD_TOGGLE = ('Hold', 'Toggle')


class AccessibilityScreen(OptionListScreen):
    title = 'Accessibility Settings'

    def items(self):
        return [
            self.toggle('Show Subtitles', 'subtitles'),
            self.toggle('Hide Lightning Flashes', 'hide_lightning'),
            self.slider('distortion', 0, 100, _percent_text('Distortion Effects')),
            self.slider('fov_effects', 0, 100, _percent_text('FOV Effects')),
            self.slider('damage_tilt', 0, 100, _percent_text('Damage Tilt')),
            self.toggle('View Bobbing', 'view_bobbing'),
            self.choice('Sneak', 'toggle_sneak', HOLD_TOGGLE),
            self.choice('Sprint', 'toggle_sprint', HOLD_TOGGLE),
            self.toggle('Auto-Jump', 'auto_jump'),
            self.slider('panorama_speed', 0, 200, _percent_text('Panorama Speed')),
        ]


class KeyBindsScreen(Screen):
    """Choose the key or mouse button of each action: click one, then press the new one."""
    title = 'Key Binds'

    def __init__(self, window, parent):
        super(KeyBindsScreen, self).__init__(window)
        self.parent = parent
        # The action waiting for its new key.
        self.waiting = None
        self.labels = []

    def layout(self):
        w, gui = self.window, self.gui
        actions = [action for action in controls.ACTIONS if not action[0].startswith('hotbar')]
        slots = [action for action in controls.ACTIONS if action[0].startswith('hotbar')]
        rows = (len(actions) + 1) // 2
        step = max(21, min(24, (int(gui.height) - 100) // rows))
        left, top = self.center(370), 30
        self.labels, self.buttons = [], []

        def button(name, x, y, width):
            binding = w.controls.bindings[name]
            if name == self.waiting:
                text, color = '> %s <' % controls.name_of(binding), YELLOW
            else:
                text, color = controls.name_of(binding), RED if w.controls.clashes(name) else None
            self.buttons.append(Button(x, y, width, text, lambda: self._wait(name), color=color))

        for i, (name, label, _) in enumerate(actions):
            x, y = left + (i // rows) * 190, top + (i % rows) * step
            self.labels.append((label, x, y + 6, 106))
            button(name, x + 108, y, 72)
        # The slots of the hotbar, in a row.
        y = top + rows * step + 2
        self.labels.append(('Hotbar', left, y + 6, 60))
        for i, (name, _, _) in enumerate(slots):
            button(name, left + 64 + i * 34, y, 32)
        bottom = y + step + 4
        self.buttons += [
            Button(int(gui.width) // 2 - 154, bottom, 150, 'Reset Keys', lambda: self._bind(None, None)),
            Button(int(gui.width) // 2 + 4, bottom, 150, 'Done', self.back),
        ]

    def draw_content(self, x, y):
        for label, lx, top, width in self.labels:
            self.label(self.gui.fit(label, width), lx, top)

    def _wait(self, name):
        self.waiting = name
        self.layout()

    def _bind(self, name, binding):
        self.window.bind(name, binding)
        self.waiting = None
        self.layout()

    def click(self, x, y, button):
        if self.waiting is not None:
            self.window.sounds.play('click')
            self._bind(self.waiting, -button)
            return
        super(KeyBindsScreen, self).click(x, y, button)

    def key(self, symbol):
        if self.waiting is None:
            super(KeyBindsScreen, self).key(symbol)
        elif symbol == key.ESCAPE:
            self.waiting = None
            self.layout()
        else:
            self._bind(self.waiting, symbol)

    def back(self):
        self.window.open_screen(self.parent)


class SignScreen(Screen):
    """Write the four lines of a sign that was just placed."""
    title = 'Edit sign message:'
    LIMIT = 15

    def __init__(self, window, cell):
        super(SignScreen, self).__init__(window)
        self.cell = cell
        self.lines = window.model.signs.setdefault(cell, ['', '', '', ''])
        self.line = 0

    def layout(self):
        self.buttons = [Button(self.center(), int(self.gui.height) // 4 + 120, 200, 'Done', self.back)]

    def draw_background(self):
        self.gui.rect(0, 0, self.gui.width, self.gui.height, (16, 16, 16, 120), (16, 16, 16, 100))

    def draw_content(self, x, y):
        gui = self.gui
        middle, top = gui.width / 2, int(gui.height) // 4 + 20
        gui.rect(middle - 50, gui.height - top - 54, 100, 54, (160, 120, 70, 255))
        gui.frame(middle - 51, gui.height - top - 55, 102, 56, (90, 60, 30, 255))
        for i, line in enumerate(self.lines):
            if i == self.line and int(time.time() * 2) % 2:
                line = '> %s <' % line
            gui.text(line, middle, gui.height - top - 12 - 12 * i, (0, 0, 0, 255), 'center', shadow=False)

    def type(self, text):
        text = ''.join(c for c in text if ' ' <= c <= '~')
        self.lines[self.line] = (self.lines[self.line] + text)[:self.LIMIT]

    def backspace(self):
        self.lines[self.line] = self.lines[self.line][:-1]

    def key(self, symbol):
        if symbol in (key.ESCAPE,):
            self.back()
        elif symbol in (key.UP,):
            self.line = (self.line - 1) % 4
        elif symbol in (key.DOWN, key.RETURN, key.ENTER, key.TAB):
            self.line = (self.line + 1) % 4

    def back(self):
        if self.window.online is not None:
            # Someone may have broken it meanwhile.
            self.window.model.signs[self.cell] = self.lines
            self.window.online.sign(self.cell)
        elif not any(self.lines):
            self.window.model.signs.pop(self.cell, None)
        self.window.open_screen(None)


class PauseScreen(Screen):
    title = 'Game menu'

    def layout(self):
        w = self.window
        x, top = self.center(), int(self.gui.height) // 4 + 8
        alone = w.online is None
        # Only the open world can be shared for now.
        shared = alone and w.model.dimension == OVERWORLD
        self.buttons = [
            Button(x, top, 200, 'Back to Game', self.back),
            Button(x, top + 24, 200, 'Game Mode: %s' % w.mode.title(), self.toggle_mode, alone),
            Button(x, top + 48, 200, 'Open to Others...', lambda: w.open_screen(HostScreen(w, self)), shared),
            Button(x, top + 72, 200, 'Options...', lambda: w.open_screen(OptionsScreen(w, self))),
            Button(x, top + 108, 200, 'Save and Quit to Title' if alone or w.online.server else 'Disconnect',
                   w.quit_to_title),
        ]

    def draw_content(self, x, y):
        online = self.window.online
        if online is None:
            return
        names = ', '.join([online.client.name] + sorted(other.name for other in online.others.values()))
        rows = ['Playing: ' + names]
        if online.server is not None:
            rows.insert(0, 'Others can join at %s:%d' % (online.address, online.client.port))
        for i, row in enumerate(rows):
            self.label(self.gui.fit(row, self.gui.width - 10), self.gui.width / 2, 30 + i * 11, YELLOW, 'center')

    def toggle_mode(self):
        self.window.toggle_mode()
        self.layout()

    def back(self):
        self.window.open_screen(None)


class FormScreen(Screen):
    """Some fields to fill in, given by ``ask`` as (label, field), and a button to go on."""

    go_text = 'Done'

    def __init__(self, window, parent=None):
        super(FormScreen, self).__init__(window)
        self.parent = parent
        # What was wrong the last time.
        self.problem = None
        self.asked = self.ask()
        self.fields = [field for _, field in self.asked]
        self.fields[0].focused = True

    def ask(self):
        return []

    @staticmethod
    def field(text='', limit=16, hidden=False):
        return TextField(0, 0, 200, text, limit, hidden)

    def layout(self):
        for i, field in enumerate(self.fields):
            field.x, field.top = self.center(), 40 + i * 35
        left, bottom = self.center(308), int(self.gui.height)
        self.buttons = [Button(left, bottom - 26, 150, self.go_text, self.go),
                        Button(left + 158, bottom - 26, 150, 'Cancel', self.back)]

    def draw_content(self, x, y):
        for label, field in self.asked:
            self.label(label, field.x, field.top - 11, GRAY)
        if self.problem:
            self.label(self.gui.fit(self.problem, self.gui.width - 10), self.gui.width / 2, int(self.gui.height) - 40,
                       RED, 'center')

    def key(self, symbol):
        if symbol in (key.RETURN, key.ENTER):
            self.go()
        else:
            super(FormScreen, self).key(symbol)

    def go(self):
        """Check the fields and go on."""

    def check_name(self):
        """Return the name in the first field, or None after saying what is wrong with it."""
        name = self.fields[0].text.strip()
        if protocol.NAME.fullmatch(name):
            return name
        self.problem = 'Names have up to 16 letters, numbers or _'
        return None

    @staticmethod
    def remembered():
        saved = assets.load_config().get('multiplayer')
        saved = saved if isinstance(saved, dict) else {}
        return {'name': str(saved.get('name') or 'Player%d' % random.randint(100, 999)),
                'address': str(saved.get('address') or '')}

    def remember(self, **what):
        try:
            assets.save_config(dict(assets.load_config(), multiplayer=dict(self.remembered(), **what)))
        except OSError as exc:
            self.problem = 'Could not save the options: %s' % exc

    def back(self):
        self.window.open_screen(self.parent or TitleScreen(self.window))


class MultiplayerScreen(FormScreen):
    title, go_text = 'Play Multiplayer', 'Join Server'

    def ask(self):
        saved = self.remembered()
        self.address, self.password = self.field(saved['address'], 64), self.field(limit=64, hidden=True)
        return [('Your name', self.field(saved['name'])), ('Server address, such as 192.168.1.5', self.address),
                ('Password, if it has one', self.password)]

    def go(self):
        name = self.check_name()
        if name is None:
            return
        try:
            host, port = parse_address(self.address.text)
        except ValueError:
            self.problem = 'That is not an address'
            return
        self.remember(name=name, address=self.address.text.strip())
        self.window.open_screen(ConnectScreen(self.window, self, Client(host, port, name, self.password.text)))


class HostScreen(FormScreen):
    title, go_text = 'Open to Others', 'Open World'

    def ask(self):
        self.port, self.most = self.field(str(protocol.PORT), 5), self.field(str(protocol.MAX_PLAYERS), 4)
        self.password = self.field(limit=64, hidden=True)
        return [('Your name', self.field(self.remembered()['name'])), ('Port', self.port),
                ('Most players at once', self.most), ('Password, if you want one', self.password)]

    def go(self):
        name = self.check_name()
        if name is None:
            return
        port, most = [int(field.text) if field.text.isdigit() else 0 for field in (self.port, self.most)]
        if not 1024 <= port <= 65535:
            self.problem = 'The port goes from 1024 to 65535'
        elif not most:
            self.problem = 'There must be room for someone'
        else:
            self.remember(name=name)
            w = self.window
            w.save_game()
            if w.save_error:
                self.problem = 'Could not save the world: %s' % w.save_error
                return
            w.open_screen(ConnectScreen(w, self, None, HostedServer(w.world_id, name, port, most, self.password.text)))


class ChatScreen(Screen):
    """Write to the other players, with what was said above."""

    def __init__(self, window):
        super(ChatScreen, self).__init__(window)
        self.fields = [TextField(4, 0, 0, limit=protocol.CHAT_LENGTH)]
        self.fields[0].focused = True
        # The key that opens the chat also writes its letter, before the first drawing.
        self.drawn = False

    def layout(self):
        self.fields[0].top, self.fields[0].w = int(self.gui.height) - 24, self.gui.width - 8

    def draw_background(self):
        pass

    def draw_content(self, x, y):
        self.drawn = True
        if self.window.online is not None:
            self.window.hud.draw_chat(self.window.online.lines, whole=True)

    def click(self, x, y, button):
        """There is nothing else to write in."""

    def type(self, text):
        if self.drawn:
            super(ChatScreen, self).type(text)

    def key(self, symbol):
        if symbol in (key.RETURN, key.ENTER):
            text = self.fields[0].text.strip()
            if text and self.window.online is not None:
                self.window.online.chat(text)
            self.back()
        else:
            super(ChatScreen, self).key(symbol)

    def back(self):
        self.window.open_screen(None)


class DeathScreen(Screen):
    def __init__(self, window, score):
        super(DeathScreen, self).__init__(window)
        self.score, self.opened = score, time.time()

    def layout(self):
        x, top = self.center(), int(self.gui.height) // 4 + 72
        self.buttons = [
            Button(x, top, 200, 'Respawn', self.window.respawn, False),
            Button(x, top + 24, 200, 'Title Screen', self.window.quit_to_title, False),
        ]

    def draw_background(self):
        self.gui.rect(0, 0, self.gui.width, self.gui.height, (128, 48, 48, 160), (80, 0, 0, 96))

    def draw_content(self, x, y):
        gui = self.gui
        for button in self.buttons:
            # Wait a little, so that a click meant for the fight does nothing.
            button.enabled = time.time() - self.opened > 1.0
        gui.text('You died!', gui.width / 2, gui.height - 76, align='center', scale=2)
        text = 'Score: '
        left = gui.width / 2 - gui.text_width(text + str(self.score)) / 2
        self.label(text, left, 100)
        self.label(str(self.score), left + gui.text_width(text), 100, (255, 255, 85, 255))


# The lines of the credits; the ones that start with '#' are headings.
CREDITS = (
    'A game of blocks in the spirit of Minecraft 1.0,', 'written in Python with pyglet.', '',
    '#The world', 'Hills, caves, ravines, lakes, villages, mineshafts,', 'dungeons and fortresses, made from a seed.', '',
    '#The End', 'An island in the void, and its dragon.', '',
    '#Its life', 'Animals, monsters, wolves and golems,', 'farms, redstone, potions and enchantments.', '',
    '#Textures, sounds and music', 'Taken from your own copy of Minecraft.', '',
    '#Not affiliated with Mojang', '', '', '', 'Thanks for playing!',
)
CREDITS_SPEED = 14.0
LINE_HEIGHT = 12


class CreditsScreen(Screen):
    """The credits, going up the screen. Space makes them go faster; Escape or a click leaves."""

    def __init__(self, window, parent, then=None):
        super(CreditsScreen, self).__init__(window)
        self.parent = parent
        # What happens after them, instead of going back.
        self.then = then
        self.scrolled = 0.0
        self.last = time.time()
        self.fast = False

    def draw_background(self):
        self.gui.rect(0, 0, self.gui.width, self.gui.height, (0, 0, 0, 255))

    def draw_content(self, x, y):
        gui = self.gui
        now = time.time()
        self.scrolled += (now - self.last) * CREDITS_SPEED * (4 if self.fast else 1)
        self.last = now
        top = self.scrolled - 10
        draw_logo(gui, top)
        for i, line in enumerate(CREDITS):
            height = top - 60 - i * LINE_HEIGHT
            if 0 < height < gui.height + LINE_HEIGHT:
                heading = line.startswith('#')
                gui.text(line.lstrip('#'), gui.width / 2, height - 8, YELLOW if heading else WHITE, 'center')
        if top - 60 - len(CREDITS) * LINE_HEIGHT > gui.height + 20:
            self.back()

    def key(self, symbol):
        if symbol == key.SPACE:
            self.fast = not self.fast
        else:
            super(CreditsScreen, self).key(symbol)

    def click(self, x, y, button):
        self.back()

    def back(self):
        if self.then is not None:
            then, self.then = self.then, None
            then()
        else:
            self.window.open_screen(self.parent)


class ConfirmScreen(Screen):
    def __init__(self, window, message, detail, yes_text, yes, no_text, no):
        super(ConfirmScreen, self).__init__(window)
        self.message, self.detail = message, detail
        self.yes_text, self.yes, self.no_text, self.no = yes_text, yes, no_text, no

    def layout(self):
        left, top = self.center(308), int(self.gui.height) // 6 + 96
        self.buttons = [
            Button(left, top, 150, self.yes_text, self.yes),
            Button(left + 158, top, 150, self.no_text, self.no),
        ]

    def draw_content(self, x, y):
        gui = self.gui
        for text, top in ((self.message, 70), (self.detail, 90)):
            self.label(gui.fit(text, gui.width - 10), gui.width / 2, top, align='center')

    def back(self):
        self.no()


class LoadingScreen(Screen):
    """Shown while a world loads; the window starts loading after drawing it."""

    title_text, detail = 'Loading level', 'Building terrain'

    def __init__(self, window, world):
        super(LoadingScreen, self).__init__(window)
        self.world = world
        self.drawn = False

    def load(self):
        self.window._load_world(self.world)

    def draw_background(self):
        self.gui.dirt_background()

    def draw_content(self, x, y):
        gui = self.gui
        gui.text(self.title_text, gui.width / 2, gui.height / 2 + 8, align='center')
        gui.text(self.detail, gui.width / 2, gui.height / 2 - 12, GRAY, 'center')
        self.drawn = True


class ConnectScreen(LoadingScreen):
    """Shown while the game goes into a server, or starts one for the open world first."""

    title_text = 'Connecting to the server'

    def __init__(self, window, form, client, server=None):
        super(ConnectScreen, self).__init__(window, None)
        # The screen to go back to, saying what went wrong.
        self.form, self.client, self.server = form, client, server
        self.detail = 'Getting the world' if server is None else 'Opening the world'

    def layout(self):
        self.buttons = [Button(self.center(), int(self.gui.height) // 2 + 40, 200, 'Cancel', self.back)]

    def load(self):
        """Look, in each tick, whether it is done."""
        if self.client is None:
            if self.server.error:
                self.fail(self.server.error)
            elif self.server.port:
                self.client = Client('127.0.0.1', self.server.port, self.form.fields[0].text.strip(),
                                     self.form.password.text)
        elif self.client.error:
            self.fail(self.client.error)
        elif self.client.welcome is not None:
            self.window.join(self.client, self.server)

    def fail(self, problem):
        if self.client is not None:
            self.client.close()
        if self.server is not None:
            self.server.close()
        self.form.problem = problem
        self.window.open_screen(self.form)

    def back(self):
        self.fail(None)


class TravelScreen(LoadingScreen):
    """Shown while the player goes to another dimension."""

    title_text = ''

    def __init__(self, window, dimension, coming_from=None):
        super(TravelScreen, self).__init__(window, None)
        self.dimension = dimension
        if dimension in (NETHER, END):
            self.detail = 'Entering the ' + ('Nether' if dimension == NETHER else 'End')
        else:
            self.detail = 'Leaving the ' + ('End' if coming_from == END else 'Nether')

    def load(self):
        self.window._cross(self.dimension)
