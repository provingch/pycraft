"""2D HUD: crosshair, hotbar, health, hunger and debug text."""

import time

import pyglet
from pyglet.gl import *

from . import maps as map_data
from . import potions
from .gui import GRAY, RED, WHITE, YELLOW

HOTBAR_SLOTS = 9
# Seconds that a line of the chat is seen, rows of text shown, and their width.
CHAT_SECONDS, CHAT_ROWS, CHAT_WIDTH = 10.0, 10, 320


class HUD(object):
    def __init__(self, gui):
        self.gui = gui

    def draw(self, inventory, selected, health=None, hunger=None, item_name=None, air=None, armor=0,
             level=0, progress=0.0, effects=None):
        """Draw the crosshair and the bars. Creative passes no health/hunger."""
        self._draw_crosshair()
        self._draw_hotbar(inventory, selected)
        if health is not None:
            heart, color = ('heart/poisoned_', (130, 140, 30, 255)) if 'poison' in (effects or {}) else (
                'heart/', (220, 30, 30, 255))
            self._draw_bar('heart/container', heart + 'full', heart + 'half', health, color, False)
            food = 'food_%s_hunger' if 'hunger' in (effects or {}) else 'food_%s'
            self._draw_bar(food % 'empty', food % 'full', food % 'half', hunger,
                           (110, 140, 60, 255) if 'hunger' in (effects or {}) else (190, 120, 50, 255), True)
        if health is not None:
            self._draw_experience(level, progress)
        if health is not None and armor:
            self._draw_bar('armor_empty', 'armor_full', 'armor_half', armor, (200, 200, 210, 255), False, 40)
        if air is not None:
            self._draw_bar('air_empty', 'air', 'air', air, (110, 170, 240, 255), True, 40)
        self._draw_effects(effects or {})
        if item_name:
            self.gui.text(item_name, self.gui.width / 2, 34 if health is None else 56 if armor else 46, align='center')

    def draw_map(self, maps, number, position, yaw, here):
        """Draw the map in the player's hand above the hotbar, with an arrow where they are."""
        gui, m = self.gui, maps.all[number]
        key = (number, m['version'])
        if getattr(self, '_map_key', None) != key:
            image = pyglet.image.ImageData(map_data.SIZE, map_data.SIZE, 'RGBA', maps.image(m),
                                           pitch=-map_data.SIZE * 4)
            self._map_texture, self._map_key = image.get_texture(), key
            glBindTexture(self._map_texture.target, self._map_texture.id)
            glTexParameteri(self._map_texture.target, GL_TEXTURE_MAG_FILTER, GL_NEAREST)
            glTexParameteri(self._map_texture.target, GL_TEXTURE_MIN_FILTER, GL_NEAREST)
        size = map_data.SIZE
        x, y = int(gui.width / 2 - size / 2), 56
        if not gui.sprite('map/map_background', x - 8, y - 8, size + 16, size + 16):
            gui.rect(x - 6, y - 6, size + 12, size + 12, (205, 180, 130, 255))
        texture = self._map_texture
        glEnable(texture.target)
        glBindTexture(texture.target, texture.id)
        # Land not seen yet stays the color of the paper.
        texture.blit(x, y, width=size, height=size)
        glDisable(texture.target)
        glColor4f(1, 1, 1, 1)
        if not here:
            return
        px, pz = maps.pixel(m, position)
        inside = 0 <= px < size and 0 <= pz < size
        px, pz = min(size - 1, max(0, px)), min(size - 1, max(0, pz))
        glPushMatrix()
        glTranslatef(x + px + 0.5, y + size - pz - 0.5, 0)
        if inside:
            glRotatef(-yaw, 0, 0, 1)
        if not gui.sprite('map/decorations/player' if inside else 'map/decorations/player_off_map', -4, -4, 8, 8):
            gui.rect(-2, -2, 4, 4, (255, 255, 255, 255))
        glPopMatrix()

    def _draw_effects(self, effects):
        """List the effects of potions in the top right corner, with the time they have left."""
        gui, y = self.gui, self.gui.height - 22
        for name, (level, seconds) in effects.items():
            effect, x = potions.EFFECTS[name], gui.width - 22
            if not gui.sprite('mob_effect/' + effect.icon, x, y):
                gui.rect(x, y, 18, 18, effect.color + (255,))
            gui.text(effect.name + potions.ROMAN[level], x - 4, y + 10, align='right')
            # Blink when it is about to end.
            if seconds > 10 or seconds % 1 > 0.4:
                gui.text(potions.clock(seconds), x - 4, y, GRAY, 'right')
            y -= 22

    def _draw_crosshair(self):
        gui = self.gui
        x, y = gui.width / 2, gui.height / 2
        # Invert the colors behind the crosshair so it is always visible.
        glBlendFunc(GL_ONE_MINUS_DST_COLOR, GL_ONE_MINUS_SRC_COLOR)
        if not gui.sprite('gui/sprites/hud/crosshair', x - 7.5, y - 7.5):
            gui.rect(x - 5, y - 0.5, 10, 1, WHITE)
            gui.rect(x - 0.5, y - 5, 1, 10, WHITE)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)

    def _draw_hotbar(self, inventory, selected):
        gui = self.gui
        x0 = gui.width / 2 - 91
        if not gui.sprite('gui/sprites/hud/hotbar', x0, 0):
            gui.rect(x0, 0, 182, 22, (20, 20, 20, 180))
            gui.frame(x0, 0, 182, 22, (90, 90, 90, 255))
        if not gui.sprite('gui/sprites/hud/hotbar_selection', x0 - 1 + selected * 20, 0):
            gui.frame(x0 + selected * 20, 0, 22, 22, WHITE)
        for i, stack in enumerate(inventory[:HOTBAR_SLOTS]):
            gui.stack(stack, x0 + 3 + i * 20, 3)

    def _draw_bar(self, empty, full, half, value, color, from_right, y=30):
        """Draw ten icons worth two points each."""
        gui = self.gui
        value = int(-(-value // 1))
        folder = 'gui/sprites/hud/'
        columns = [gui.width / 2 + 82 - i * 8 if from_right else gui.width / 2 - 91 + i * 8 for i in range(10)]
        whole = value // 2
        if gui.sprites(folder + empty, columns, y):
            gui.sprites(folder + full, columns[:whole], y)
            gui.sprites(folder + half, columns[whole:whole + value % 2], y)
            return
        for i, x in enumerate(columns):
            gui.rect(x, y, 7, 7, (40, 40, 40, 255))
            if value - i * 2 >= 1:
                gui.rect(x, y, 7 if value - i * 2 >= 2 else 3.5, 7, color)

    def _draw_experience(self, level, progress):
        gui = self.gui
        x, width = gui.width / 2 - 91, int(progress * 183)
        bar = 'gui/sprites/hud/experience_bar_'
        if gui.sprite(bar + 'background', x, 24):
            if width > 0:
                gui.sprite(bar + 'progress', x, 24, min(width, 182), 5, (0, 0, min(width, 182), 5))
        else:
            gui.rect(x, 24, 182, 5, (20, 20, 20, 255))
            gui.rect(x, 24, min(width, 182), 5, (128, 255, 32, 255))
        if level:
            text, x = str(level), gui.width / 2 - gui.text_width(str(level)) / 2
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                gui.text(text, x + dx, 27 + dy, (0, 0, 0, 255), shadow=False)
            gui.text(text, x, 27, (128, 255, 32, 255), shadow=False)

    def draw_flames(self):
        """Cover the bottom of the view with fire."""
        gui = self.gui
        path = 'block/fire_1' if gui.texture('block/fire_1') is not None else 'block/fire_0'
        texture = gui.texture(path)
        size = max(gui.width / 2, gui.height * 0.6)
        if texture is None:
            gui.rect(0, 0, gui.width, gui.height * 0.35, (255, 120, 20, 170), (255, 120, 20, 0))
            return
        frame = int(time.time() * 20) % max(1, texture.height // texture.width)
        for side in (-1, 1):
            gui.sprite(path, gui.width / 2 - size * 0.5 + side * size * 0.45, -size * 0.45, size, size,
                       (0, frame * texture.width, texture.width, texture.width), (255, 255, 255, 220))

    def draw_portal(self, amount):
        """Cover the view as the player is about to leave through a portal."""
        gui, path = self.gui, 'block/nether_portal'
        alpha = int(min(1.0, amount) * 210)
        texture = gui.texture(path)
        if texture is None:
            gui.rect(0, 0, gui.width, gui.height, (110, 30, 180, alpha))
            return
        frame = int(time.time() * 20) % max(1, texture.height // texture.width)
        gui.sprite(path, 0, 0, gui.width, gui.height,
                   (0, frame * texture.width, texture.width, texture.width), (255, 255, 255, alpha))

    def draw_mining_bar(self, progress):
        """Progress bar used when the JAR's crack textures are missing."""
        if progress > 0:
            x, y = self.gui.width / 2 - 50, self.gui.height / 2 - 20
            self.gui.rect(x, y, 100, 4, (40, 40, 40, 200))
            self.gui.rect(x, y, 100 * min(1.0, progress), 4, (220, 220, 220, 230))

    def draw_boss(self, name, health):
        """Show the name of a boss and how much health it has left, at the top."""
        gui = self.gui
        x, y = gui.width / 2 - 91, gui.height - 24
        if not gui.sprite('gui/sprites/boss_bar/purple_background', x, y, 182, 5):
            gui.rect(x, y, 182, 5, (60, 20, 70, 230))
        if health > 0 and not gui.sprite('gui/sprites/boss_bar/purple_progress', x, y, 182 * health, 5,
                                         (0, 0, 182 * health, 5)):
            gui.rect(x, y, 182 * health, 5, (200, 60, 220, 255))
        gui.text(name, gui.width / 2, y + 8, WHITE, 'center')

    def draw_debug(self, lines):
        for i, line in enumerate(lines):
            self.gui.text(line, 2, self.gui.height - 10 - i * 10)

    def draw_message(self, text):
        """Show a short notice above the hotbar."""
        self.gui.text(self.gui.fit(text, self.gui.width - 8), self.gui.width / 2, 72, WHITE, 'center')

    def draw_subtitles(self, heard):
        """Write what is heard at the bottom right, newest at the bottom, with where it comes from."""
        gui = self.gui
        lines = sorted(heard.items(), key=lambda item: -item[1][0])[-8:]
        if not lines:
            return
        width = max(gui.text_width(text) for text in heard) + 24
        x, y = gui.width - width - 2, 34
        for i, (text, (left, side)) in enumerate(reversed(lines)):
            fade = int(255 * min(1.0, left))
            top = y + i * 10
            gui.rect(x, top - 1, width, 10, (0, 0, 0, int(fade * 0.6)))
            color = (fade, fade, fade, 255)
            gui.text(text, x + width / 2, top, color, 'center', shadow=False)
            if side < -0.3:
                gui.text('<', x + 2, top, color, shadow=False)
            elif side > 0.3:
                gui.text('>', x + width - 8, top, color, shadow=False)

    def draw_chat(self, lines, whole=False):
        """Show the last lines of the chat, as (when, who, text), or as many as fit with ``whole``."""
        gui, now = self.gui, time.monotonic()
        width = min(CHAT_WIDTH, gui.width - 8)
        rows = []
        for when, name, text in lines[-20:]:
            left = 1.0 if whole else min(1.0, CHAT_SECONDS - (now - when))
            if left > 0:
                rows += [(row, left, WHITE if name else YELLOW)
                         for row in gui.wrap('<%s> %s' % (name, text) if name else text, width)]
        for i, (row, left, color) in enumerate(reversed(rows[-CHAT_ROWS * (2 if whole else 1):])):
            y = 41 + i * 9
            gui.rect(0, y - 1, width + 8, 9, (0, 0, 0, int(128 * left)))
            gui.text(row, 4, y, color[:3] + (int(255 * left),))

    def draw_players(self, names):
        """Show who plays, in columns of up to 20 names, while Tab is held."""
        gui = self.gui
        columns = [names[i:i + 20] for i in range(0, len(names), 20)]
        width = max(gui.text_width(name) for name in names) + 4
        left, top = (gui.width - (width + 5) * len(columns) + 5) // 2, gui.height - 10
        gui.rect(left - 1, top - len(columns[0]) * 9, (width + 5) * len(columns) - 3, len(columns[0]) * 9 + 1,
                 (0, 0, 0, 128))
        for i, column in enumerate(columns):
            for row, name in enumerate(column):
                x, y = left + i * (width + 5), top - (row + 1) * 9
                gui.rect(x, y + 1, width, 8, (255, 255, 255, 32))
                gui.text(name, x + 1, y + 1)

    def draw_warning(self, text):
        self.gui.text(self.gui.fit(text, self.gui.width - 8), self.gui.width / 2,
                      self.gui.height - 22, RED, 'center')
