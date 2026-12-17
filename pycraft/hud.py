"""2D HUD: FPS/position label, crosshair and inventory hotbar."""

import pyglet
from pyglet.gl import GL_LINES, GL_QUADS

from .config import MENU_FONT_NAME

HUD_FONT_NAME = 'Arial'


class HUD(object):
    def __init__(self, width, height):
        self.label = pyglet.text.Label(
            '',
            font_name=HUD_FONT_NAME,
            font_size=18,
            x=10,
            y=height - 10,
            anchor_x='left',
            anchor_y='top',
            color=(0, 0, 0, 255),
        )
        self.reticle = None
        self.resize(width, height)

    def resize(self, width, height):
        """Recreate the crosshair and reposition the label."""
        self.label.y = height - 10
        if self.reticle:
            self.reticle.delete()
        x = width // 2
        y = height // 2
        n = 10
        self.reticle = pyglet.graphics.vertex_list(
            4,
            ('v2i', (x - n, y, x + n, y, x, y - n, x, y + n)),
        )

    def set_text(self, text):
        self.label.text = text

    def draw(self):
        """Draw the label and crosshair."""
        self.label.draw()
        self.reticle.draw(GL_LINES)

    def draw_mining_bar(self, progress, width, height):
        """Draw a small mining progress bar under the crosshair."""
        if progress <= 0:
            return
        bar_w = 200
        bar_h = 8
        x = (width - bar_w) // 2
        y = height // 2 - 30
        # background
        pyglet.graphics.draw(
            4,
            GL_QUADS,
            ('v2i', (x, y, x + bar_w, y, x + bar_w, y + bar_h, x, y + bar_h)),
            ('c4B', (40, 40, 40, 200) * 4),
        )
        fill = int(bar_w * max(0.0, min(1.0, progress)))
        if fill > 0:
            pyglet.graphics.draw(
                4,
                GL_QUADS,
                ('v2i', (x, y, x + fill, y, x + fill, y + bar_h, x, y + bar_h)),
                ('c4B', (220, 220, 220, 230) * 4),
            )

    def draw_hotbar(self, inventory, selected_index, block_name, width, height):
        """Draw the inventory hotbar at the bottom of the screen."""
        slots = len(inventory)
        if slots == 0:
            return
        slot_w, slot_h, gap = 52, 52, 6
        total_w = slots * slot_w + (slots - 1) * gap
        x0 = (width - total_w) // 2
        y0 = 24
        for i, entry in enumerate(inventory):
            x = x0 + i * (slot_w + gap)
            selected = i == selected_index
            color = (255, 255, 255, 220) if selected else (20, 20, 20, 180)
            pyglet.graphics.draw(
                4,
                GL_QUADS,
                ('v2i', (x, y0, x + slot_w, y0,
                         x + slot_w, y0 + slot_h, x, y0 + slot_h)),
                ('c4B', color * 4),
            )
            number = pyglet.text.Label(
                str(i + 1),
                font_name=HUD_FONT_NAME,
                font_size=10,
                x=x + 4,
                y=y0 + slot_h - 4,
                anchor_x='left',
                anchor_y='top',
                color=(0, 0, 0, 255) if selected else (255, 255, 255, 255),
            )
            number.draw()
            if not entry:
                continue
            # entry can be a stack dict or an old block id int.
            if isinstance(entry, dict):
                label_text = entry.get('name') or block_name(entry)
                count = entry.get('count', 1)
            else:
                label_text = block_name(entry)
                count = 1
            # Shorten long names for the small slot.
            if len(label_text) > 7:
                label_text = label_text[:6] + '.'
            label = pyglet.text.Label(
                label_text,
                font_name=HUD_FONT_NAME,
                font_size=8,
                x=x + slot_w // 2,
                y=y0 + 6,
                anchor_x='center',
                anchor_y='bottom',
                color=(0, 0, 0, 255) if selected else (255, 255, 255, 255),
            )
            label.draw()
            if isinstance(entry, dict) and count > 1:
                count_label = pyglet.text.Label(
                    str(count),
                    font_name=HUD_FONT_NAME,
                    font_size=9,
                    x=x + slot_w - 4,
                    y=y0 + slot_h - 4,
                    anchor_x='right',
                    anchor_y='top',
                    color=(0, 0, 0, 255) if selected else (255, 255, 255, 255),
                )
                count_label.draw()
            if isinstance(entry, dict) and entry.get('kind') == 'tool' and 'durability' in entry:
                dur = entry.get('durability', 0)
                max_d = entry.get('max_durability', 0)
                # show simple durability number
                dur_label = pyglet.text.Label(
                    str(dur),
                    font_name=HUD_FONT_NAME,
                    font_size=7,
                    x=x + slot_w - 4,
                    y=y0 + 4,
                    anchor_x='right',
                    anchor_y='bottom',
                    color=(80, 40, 40, 255) if selected else (255, 180, 180, 255),
                )
                dur_label.draw()
