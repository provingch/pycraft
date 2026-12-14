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

    def draw_hotbar(self, inventory, selected_index, block_name, width, height):
        """Draw the inventory hotbar at the bottom of the screen."""
        slots = len(inventory)
        slot_w, slot_h, gap = 52, 52, 6
        total_w = slots * slot_w + (slots - 1) * gap
        x0 = (width - total_w) // 2
        y0 = 24
        for i, block_id in enumerate(inventory):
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
                font_size=12,
                x=x + 6,
                y=y0 + slot_h - 6,
                anchor_x='left',
                anchor_y='top',
                color=(0, 0, 0, 255) if selected else (255, 255, 255, 255),
            )
            number.draw()
            label = pyglet.text.Label(
                block_name(block_id),
                font_name=HUD_FONT_NAME,
                font_size=11,
                x=x + slot_w // 2,
                y=y0 + 6,
                anchor_x='center',
                anchor_y='bottom',
                color=(0, 0, 0, 255) if selected else (255, 255, 255, 255),
            )
            label.draw()
