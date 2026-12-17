"""Escape menu with Minecraft-style gray buttons."""

import pyglet
from pyglet.gl import GL_LINE_LOOP, GL_QUADS
from pyglet.window import mouse

from .config import MENU_FONT_NAME

MENU_WIDTH = 400
MENU_HEIGHT = 400
BUTTON_WIDTH = 285
BUTTON_HEIGHT = 51


class Menu(object):
    """Clickable menu driven by callbacks and a state provider."""

    def __init__(self, callbacks, state_provider):
        self.callbacks = callbacks
        self.state_provider = state_provider
        self.open = False
        self.buttons = []

    def build(self, width, height):
        """Build button rectangles using current game state."""
        state = self.state_provider()
        x0 = (width - MENU_WIDTH) // 2
        y0 = (height - MENU_HEIGHT) // 2
        cx = x0 + (MENU_WIDTH - BUTTON_WIDTH) // 2
        ys = [
            y0 + MENU_HEIGHT - 90,
            y0 + MENU_HEIGHT - 145,
            y0 + MENU_HEIGHT - 200,
            y0 + MENU_HEIGHT - 255,
            y0 + MENU_HEIGHT - 310,
            y0 + MENU_HEIGHT - 365,
        ]
        labels = [
            'Resume',
            'Mode: %s' % state.get('mode', 'creative').title(),
            'Distance: %d' % state['distance'],
            'Sprint: %s' % ('ON' if state['sprinting'] else 'OFF'),
            'Block: %s' % state['block_name'],
            'Save & Quit',
        ]
        actions = [
            self.callbacks['resume'],
            self.callbacks.get('mode', self.callbacks['resume']),
            self.callbacks['distance'],
            self.callbacks['sprint'],
            self.callbacks['block'],
            self.callbacks['quit'],
        ]
        self.buttons = []
        for y, text, action in zip(ys, labels, actions):
            label = pyglet.text.Label(
                text,
                font_name=MENU_FONT_NAME,
                font_size=18,
                x=cx + BUTTON_WIDTH // 2,
                y=y + BUTTON_HEIGHT // 2,
                anchor_x='center',
                anchor_y='center',
                color=(255, 255, 255, 255),
            )
            self.buttons.append(
                ((cx, y, BUTTON_WIDTH, BUTTON_HEIGHT), label, action)
            )

    def handle_click(self, x, y, button):
        """Run the action under the cursor. Return True if a button was hit."""
        if button != mouse.LEFT:
            return False
        for (bx, by, bw, bh), _, action in self.buttons:
            if bx <= x <= bx + bw and by <= y <= by + bh:
                action()
                return True
        return False

    def draw(self, width, height):
        """Draw the menu title and buttons."""
        title = pyglet.text.Label(
            'MENU',
            font_name=MENU_FONT_NAME,
            font_size=28,
            x=width // 2,
            y=height // 2 + 200,
            anchor_x='center',
            anchor_y='center',
            color=(255, 255, 255, 255),
        )
        title.draw()
        for (bx, by, bw, bh), label, _ in self.buttons:
            pyglet.graphics.draw(
                4,
                GL_QUADS,
                ('v2i', (bx, by, bx + bw, by, bx + bw, by + bh, bx, by + bh)),
                ('c4B', (110, 110, 110, 235) * 4),
            )
            pyglet.graphics.draw(
                4,
                GL_LINE_LOOP,
                ('v2i', (bx, by, bx + bw, by, bx + bw, by + bh, bx, by + bh)),
                ('c4B', (255, 255, 255, 255) * 4),
            )
            label.draw()
