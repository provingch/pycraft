"""Inventory, crafting table, furnace and creative screens.

The layouts match Minecraft's container textures, so slots line up with them.
Positions are measured from the top left of the window, in GUI units.
"""

from pyglet.window import mouse

from . import blocks, items

SLOT = 18
COLUMNS = 9
PALETTE_ROWS = 5

# screen -> (texture, width, height)
SCREENS = {
    'inventory': ('gui/container/inventory', 176, 166),
    'crafting': ('gui/container/crafting_table', 176, 166),
    'furnace': ('gui/container/furnace', 176, 166),
    'creative': ('gui/container/creative_inventory/tab_items', 195, 136),
}
TITLES = {'crafting': ('Crafting', 29), 'furnace': ('Furnace', 60), 'creative': ('Item Selection', 8)}
TITLE_COLOR = (64, 64, 64, 255)


def creative_palette():
    """Return every block and item, one of each."""
    ids = list(blocks.all_placeable())
    ids += sorted(items.ITEMS, key=lambda i: (items.ITEMS[i]['kind'] != items.KIND_TOOL, i))
    return [items.make_stack(item_id, 1) for item_id in ids]


class InventoryUI(object):
    def __init__(self, gui, get_state, on_pick, on_craft, on_take_craft):
        self.gui = gui
        self.open = False
        self.get_state = get_state
        self.on_pick = on_pick
        self.on_craft = on_craft
        self.on_take_craft = on_take_craft
        self.palette = creative_palette()
        self.scroll_row = 0
        self.screen = 'inventory'
        self.x = self.y = 0
        self._slots = []  # (x, y, payload), with y measured upwards

    def build(self):
        """Lay out the slots of the current screen."""
        state = self.get_state()
        if state['furnace'] is not None:
            self.screen = 'furnace'
        elif state['craft_size'] == 3:
            self.screen = 'crafting'
        elif state['mode'] == 'creative':
            self.screen = 'creative'
        else:
            self.screen = 'inventory'
        _, w, h = SCREENS[self.screen]
        self.x = int((self.gui.width - w) // 2)
        self.y = int((self.gui.height - h) // 2)
        self._slots = []

        if self.screen == 'creative':
            self.scroll_row = max(0, min(self.scroll_row, self._max_scroll()))
            first = self.scroll_row * COLUMNS
            for i, stack in enumerate(self.palette[first:first + PALETTE_ROWS * COLUMNS]):
                self._add(9 + i % COLUMNS * SLOT, 18 + i // COLUMNS * SLOT, ('pick', stack))
            for i in range(COLUMNS):
                self._add(9 + i * SLOT, 112, ('inv', i))
            return

        for i in range(COLUMNS):
            self._add(8 + i * SLOT, 142, ('inv', i))
        for i in range(27):
            self._add(8 + i % COLUMNS * SLOT, 84 + i // COLUMNS * SLOT, ('inv', 9 + i))
        if self.screen == 'furnace':
            self._add(56, 17, ('furnace', 'input'))
            self._add(56, 53, ('furnace', 'fuel'))
            self._add(116, 35, ('furnace', 'output'))
        else:
            size = state['craft_size']
            cx, cy, result = (30, 17, (124, 35)) if size == 3 else (98, 18, (154, 28))
            for i in range(size * size):
                self._add(cx + i % size * SLOT, cy + i // size * SLOT, ('craft', i))
            self._add(result[0], result[1], ('result', 0))

    def _add(self, left, top, payload):
        height = SCREENS[self.screen][2]
        self._slots.append((self.x + left, self.y + height - top - 16, payload))

    def _max_scroll(self):
        return max(0, -(-len(self.palette) // COLUMNS) - PALETTE_ROWS)

    def scroll(self, amount):
        if self.screen == 'creative':
            self.scroll_row -= int(amount)
            self.build()

    def _slot_at(self, x, y):
        for sx, sy, payload in self._slots:
            if sx - 1 <= x < sx + 17 and sy - 1 <= y < sy + 17:
                return sx, sy, payload
        return None

    def handle_click(self, x, y, button):
        """Handle a click in GUI units. Return True if it hit a slot."""
        hit = self._slot_at(x, y)
        if hit is None or button not in (mouse.LEFT, mouse.RIGHT):
            return False
        kind, value = hit[2]
        if kind == 'craft':
            self.on_craft(value, button)
        elif kind == 'result':
            self.on_take_craft(button)
        elif kind == 'furnace':
            self.on_pick(('furnace', value), button)
        else:
            self.on_pick(value, button)
        return True

    @staticmethod
    def _stack_in(payload, state):
        kind, value = payload
        if kind == 'pick':
            return value
        if kind == 'result':
            return state['craft_result']
        if kind == 'furnace':
            return (state['furnace'] or {}).get(value)
        slots = state['inventory'] if kind == 'inv' else state['craft_grid']
        return slots[value] if value < len(slots) else None

    def draw(self, mouse_x, mouse_y):
        gui = self.gui
        state = self.get_state()
        texture, w, h = SCREENS[self.screen]
        gui.rect(0, 0, gui.width, gui.height, (16, 16, 16, 208), (16, 16, 16, 192))
        textured = gui.sprite(texture, self.x, self.y, w, h, (0, 0, w, h))
        if not textured:
            gui.panel(self.x, self.y, w, h)
            for x, y, _ in self._slots:
                gui.slot(x, y)
        if self.screen in TITLES:
            title, left = TITLES[self.screen]
            gui.text(title, self.x + left, self.y + h - 14, TITLE_COLOR, shadow=False)
        if self.screen == 'inventory':
            gui.text('Crafting', self.x + 97, self.y + h - 14, TITLE_COLOR, shadow=False)
            if textured:
                self._draw_player(self.x + 35, self.y + h - 74)
        elif self.screen == 'furnace':
            self._draw_furnace(state['furnace'] or {}, h)
        elif self.screen == 'creative':
            self._draw_scrollbar(h)

        for x, y, payload in self._slots:
            gui.stack(self._stack_in(payload, state), x, y)

        cursor = state['cursor_stack']
        hover = self._slot_at(mouse_x, mouse_y)
        if hover:
            gui.rect(hover[0], hover[1], 16, 16, (255, 255, 255, 128))
        if cursor:
            gui.stack(cursor, mouse_x - 8, mouse_y - 8)
        elif hover:
            stack = self._stack_in(hover[2], state)
            if stack:
                gui.tooltip(items.stack_name(stack), mouse_x, mouse_y)

    def _draw_player(self, x, y):
        """Draw the front of the default player skin, 32x64."""
        skin = 'entity/player/wide/steve'
        for left, bottom, w, h, region in (
            (4, 12, 4, 12, (44, 20, 4, 12)), (12, 12, 4, 12, (44, 20, 4, 12)),
            (4, 0, 4, 12, (4, 20, 4, 12)), (8, 0, 4, 12, (4, 20, 4, 12)),
            (4, 12, 8, 12, (20, 20, 8, 12)), (4, 24, 8, 8, (8, 8, 8, 8)),
        ):
            if region[0] == 44:
                left = 0 if left == 4 else 12
            self.gui.sprite(skin, x - 3 + left * 2, y + bottom * 2, w * 2, h * 2, region)

    def _draw_furnace(self, furnace, height):
        folder = 'gui/sprites/container/furnace/'
        burn = furnace.get('burn', 0) / (furnace.get('burn_max') or 1)
        cook = min(1.0, furnace.get('cook', 0) / 10.0)
        flame = round(14 * max(0.0, min(1.0, burn)))
        arrow = round(24 * cook)
        x, y = self.x, self.y + height
        if flame and not self.gui.sprite(folder + 'lit_progress', x + 56, y - 50, 14, flame,
                                         (0, 14 - flame, 14, flame)):
            self.gui.rect(x + 56, y - 50, 14, flame, (240, 140, 30, 255))
        if arrow and not self.gui.sprite(folder + 'burn_progress', x + 79, y - 51, arrow, 16,
                                         (0, 0, arrow, 16)):
            self.gui.rect(x + 79, y - 46, arrow, 6, (255, 255, 255, 255))

    def _draw_scrollbar(self, height):
        travel = 112 - 17
        offset = travel * self.scroll_row / float(self._max_scroll() or 1)
        x, y = self.x + 175, self.y + height - 18 - 15 - offset
        if not self.gui.sprite('gui/sprites/container/creative_inventory/scroller', x, y, 12, 15):
            self.gui.rect(x, y, 12, 15, (90, 90, 90, 255))
