"""Inventory, crafting table, furnace and creative screens.

The layouts match Minecraft's container textures, so slots line up with them.
Positions are measured from the top left of the window, in GUI units.
"""

import time

from pyglet.window import mouse

from . import creative, enchanting, items, potions
from .config import CHEST_SLOTS, DISPENSER_SLOTS

SLOT = 18
COLUMNS = 9
PALETTE_ROWS = 5

# screen -> (texture, width, height)
SCREENS = {
    'inventory': ('gui/container/inventory', 176, 166),
    'crafting': ('gui/container/crafting_table', 176, 166),
    'furnace': ('gui/container/furnace', 176, 166),
    'table': ('gui/container/enchanting_table', 176, 166),
    'stand': ('gui/container/brewing_stand', 176, 166),
    'chest': ('gui/container/generic_54', 176, 168),
    'large_chest': ('gui/container/generic_54', 176, 222),
    'dispenser': ('gui/container/dispenser', 176, 166),
    'creative': ('gui/container/creative_inventory/tab_items', 195, 136),
    'search': ('gui/container/creative_inventory/tab_item_search', 195, 136),
    'survival': ('gui/container/creative_inventory/tab_inventory', 195, 136),
}
TITLES = {'crafting': ('Crafting', 29), 'furnace': ('Furnace', 60), 'search': ('Search Items', 8),
          'table': ('Enchant', 12), 'stand': ('Brewing Stand', 8), 'chest': ('Chest', 8), 'large_chest': ('Large Chest', 8),
          'dispenser': ('Dispenser', 61)}
TITLE_COLOR = (64, 64, 64, 255)
# The screens with things to take.
PALETTES = ('creative', 'search')
# The tabs around the window in creative mode, and how much of them comes out of it.
TAB_WIDTH, TAB_HEIGHT = 26, 28
SEARCH_LENGTH = 30


class InventoryUI(object):
    def __init__(self, gui, get_state, on_click):
        self.gui = gui
        self.open = False
        self.get_state = get_state
        self.on_click = on_click  # called with (kind of slot, which one, button, whether shift is held)
        self.palettes = creative.palettes()
        self.palette = []
        self.scroll_row = 0
        self.screen = 'inventory'
        self.creative_tab = 0  # which of ``creative.TABS``
        self.searched = ''
        self.drawn = False  # since it was opened, as the key that opens it also writes its letter
        self.tabbed = False  # whether the window has the tabs of creative mode
        self.dragging = False  # whether the scrollbar is held
        self.x = self.y = 0
        self._slots = []  # (x, y, payload), with y measured upwards

    def build(self):
        """Lay out the slots of the current screen."""
        state = self.get_state()
        self.tabbed = False
        if state['chest'] is not None:
            self.screen = {DISPENSER_SLOTS: 'dispenser', CHEST_SLOTS: 'chest'}.get(len(state['chest']), 'large_chest')
        elif state['furnace'] is not None:
            self.screen = 'furnace'
        elif state['table'] is not None:
            self.screen = 'table'
        elif state['stand'] is not None:
            self.screen = 'stand'
        elif state['craft_size'] == 3:
            self.screen = 'crafting'
        elif state['mode'] == 'creative':
            self.screen = {creative.SEARCH: 'search', creative.SURVIVAL: 'survival'}.get(self.creative_tab, 'creative')
            self.tabbed = True
        else:
            self.screen = 'inventory'
        _, w, h = SCREENS[self.screen]
        self.x = int((self.gui.width - w) // 2)
        self.y = int((self.gui.height - h) // 2)
        self._slots = []

        if self.screen in PALETTES:
            self.palette = self.palettes[self.creative_tab]
            if self.screen == 'search':
                self.palette = [s for s in self.palette if self.searched.lower() in items.stack_name(s).lower()]
            self.scroll_row = max(0, min(self.scroll_row, self._max_scroll()))
            first = self.scroll_row * COLUMNS
            for i, stack in enumerate(self.palette[first:first + PALETTE_ROWS * COLUMNS]):
                self._add(9 + i % COLUMNS * SLOT, 18 + i // COLUMNS * SLOT, ('pick', stack))
            for i in range(COLUMNS):
                self._add(9 + i * SLOT, 112, ('inv', i))
            return

        # The player's slots are at the bottom of every window.
        top = h - 83 if self.screen in ('chest', 'large_chest') else 54 if self.screen == 'survival' else 84
        left = 9 if self.screen == 'survival' else 8
        for i in range(COLUMNS):
            self._add(left + i * SLOT, top + 58, ('inv', i))
        for i in range(27):
            self._add(left + i % COLUMNS * SLOT, top + i // COLUMNS * SLOT, ('inv', 9 + i))
        if self.screen == 'survival':
            for i in range(4):
                self._add(54 + i // 2 * 54, 6 + i % 2 * 27, ('armor', i))
            self._add(173, 112, ('destroy', 0))
        elif self.screen == 'dispenser':
            for i in range(DISPENSER_SLOTS):
                self._add(62 + i % 3 * SLOT, 17 + i // 3 * SLOT, ('chest', i))
        elif state['chest'] is not None:
            for i in range(len(state['chest'])):
                self._add(8 + i % COLUMNS * SLOT, 18 + i // COLUMNS * SLOT, ('chest', i))
        elif self.screen == 'furnace':
            self._add(56, 17, ('furnace', 'input'))
            self._add(56, 53, ('furnace', 'fuel'))
            self._add(116, 35, ('furnace', 'output'))
        elif self.screen == 'table':
            self._add(25, 47, ('table', 0))
        elif self.screen == 'stand':
            for i, (left, down) in enumerate(((56, 51), (79, 58), (102, 51), (79, 17))):
                self._add(left, down, ('stand', i))
        else:
            size = state['craft_size']
            cx, cy, result = (30, 17, (124, 35)) if size == 3 else (98, 18, (154, 28))
            for i in range(size * size):
                self._add(cx + i % size * SLOT, cy + i // size * SLOT, ('craft', i))
            self._add(result[0], result[1], ('result', 0))
            if size == 2:
                for i in range(4):
                    self._add(8, 8 + i * SLOT, ('armor', i))

    def _add(self, left, top, payload):
        height = SCREENS[self.screen][2]
        self._slots.append((self.x + left, self.y + height - top - 16, payload))

    def _max_scroll(self):
        return max(0, -(-len(self.palette) // COLUMNS) - PALETTE_ROWS)

    def scroll(self, amount):
        if self.screen in PALETTES:
            self.scroll_row -= int(amount)
            self.build()

    def drag(self, y):
        """Move the scrollbar, if it is held, to a height of the window."""
        if self.dragging and self.screen in PALETTES:
            top = self.y + SCREENS['creative'][2] - 18
            self.scroll_row = round((top - 7.5 - y) / (112 - 17) * self._max_scroll())
            self.build()

    def _tab_at(self, x, y):
        """Return which tab of creative mode is at a point, or None."""
        for i in range(len(creative.TABS) if self.tabbed else 0):
            left, bottom, over = self._tab_place(i)
            if left <= x < left + TAB_WIDTH and (4 if over else 0) <= y - bottom < TAB_HEIGHT + (4 if over else 0):
                return i
        return None

    def _tab_place(self, tab):
        """Return the left and bottom of a tab, and whether it is over the window."""
        _, _, _, column, over = creative.TABS[tab]
        # The last ones go to the right.
        left = column * 27 if column < 5 else SCREENS['creative'][1] - 27 * (7 - column) + 1
        return self.x + left, self.y + (SCREENS['creative'][2] - 4 if over else -TAB_HEIGHT), over

    @property
    def typing(self):
        """Whether keys write what to search for."""
        return self.open and self.tabbed and self.screen == 'search'

    def type(self, text):
        if self.drawn:
            self._search((self.searched + ''.join(c for c in text if ' ' <= c <= '~'))[:SEARCH_LENGTH])

    def backspace(self):
        self._search(self.searched[:-1])

    def _search(self, text):
        self.searched, self.scroll_row = text, 0
        self.build()

    def _slot_at(self, x, y):
        for sx, sy, payload in self._slots:
            if sx - 1 <= x < sx + 17 and sy - 1 <= y < sy + 17:
                return sx, sy, payload
        return None

    def payload_at(self, x, y):
        """Return the (kind, which one) of the slot at a point, or None."""
        hit = self._slot_at(x, y)
        return hit and hit[2]

    def contains(self, x, y):
        """Return whether a point is inside the window."""
        _, w, h = SCREENS[self.screen]
        return self.x <= x < self.x + w and self.y <= y < self.y + h

    def handle_click(self, x, y, button, shift=False):
        """Handle a click in GUI units. Return True if it hit something."""
        self.dragging = (self.screen in PALETTES and button == mouse.LEFT
                         and 174 <= x - self.x < 188 and 6 <= y - self.y < 118)
        if self.dragging:
            self.drag(y)
            return True
        tab = self._tab_at(x, y)
        if tab is not None:
            self.creative_tab, self.searched, self.scroll_row = tab, '', 0
            self.build()
            return True
        if self.screen == 'table' and self._offer_at(x, y) is not None:
            self.on_click('offer', self._offer_at(x, y), button, shift)
            return True
        hit = self._slot_at(x, y)
        if hit is None or button not in (mouse.LEFT, mouse.RIGHT):
            return False
        self.on_click(*hit[2], button, shift)
        return True

    def _offer_at(self, x, y):
        """Return which choice of the enchanting table is at a point, or None."""
        row = (self.y + SCREENS['table'][2] - 14 - y) // 19
        return int(row) if 0 <= row < 3 and self.x + 60 <= x < self.x + 168 else None

    def _draw_offers(self, state, mouse_x, mouse_y):
        gui, top = self.gui, self.y + SCREENS['table'][2]
        # This window only needs one slot: the picture has two.
        gui.rect(self.x + 13, top - 64, 40, 20, (198, 198, 198, 255))
        gui.slot(self.x + 25, top - 63)
        folder = 'gui/sprites/container/enchanting_table/enchantment_slot'
        for i in range(3):
            x, y = self.x + 60, top - 33 - 19 * i
            cost, words = state['offers'][i] if i < len(state['offers']) else (0, '')
            payable = cost > 0 and (state['mode'] == 'creative' or state['level'] >= cost)
            hovered = payable and self._offer_at(mouse_x, mouse_y) == i
            name = folder + ('_highlighted' if hovered else '' if payable else '_disabled')
            if not gui.sprite(name, x, y):
                gui.rect(x, y, 108, 19, (150, 140, 170, 255) if hovered else (160, 145, 115, 255) if payable
                         else (80, 75, 60, 255))
                gui.frame(x, y, 108, 19, (60, 50, 40, 255))
            if cost:
                gui.runes(words, x + 4, y + 8, 100, (255, 255, 128, 255) if hovered else (104, 94, 74, 255) if payable
                          else (52, 47, 37, 255))
                gui.text(str(cost), x + 106, y + 2, (128, 255, 32, 255) if payable else (64, 127, 16, 255), 'right')

    @staticmethod
    def _stack_in(payload, state):
        kind, value = payload
        if kind == 'pick':
            return value
        if kind == 'destroy':
            return None
        if kind == 'result':
            return state['craft_result']
        if kind == 'furnace':
            return (state['furnace'] or {}).get(value)
        if kind == 'stand':
            return state['stand']['slots'][value]
        slots = state[{'inv': 'inventory', 'craft': 'craft_grid', 'chest': 'chest', 'armor': 'armor',
                       'table': 'table'}[kind]]
        return slots[value] if value < len(slots) else None

    def draw(self, mouse_x, mouse_y):
        gui = self.gui
        self.drawn = True
        state = self.get_state()
        texture, w, h = SCREENS[self.screen]
        gui.rect(0, 0, gui.width, gui.height, (16, 16, 16, 208), (16, 16, 16, 192))
        if self.tabbed:
            self._draw_tabs(False)
        if self.screen in ('chest', 'large_chest'):
            # The texture has six rows: draw the ones needed and then the player's slots.
            top = h - 97
            textured = (gui.sprite(texture, self.x, self.y + h - top, w, top, (0, 0, w, top))
                        and gui.sprite(texture, self.x, self.y + 1, w, 96, (0, 126, w, 96)))
        else:
            textured = gui.sprite(texture, self.x, self.y, w, h, (0, 0, w, h))
        if not textured:
            gui.panel(self.x, self.y, w, h)
            for x, y, _ in self._slots:
                gui.slot(x, y)
        if self.tabbed:
            self._draw_tabs(True)
        if self.screen in TITLES:
            title, left = TITLES[self.screen]
            gui.text(title, self.x + left, self.y + h - 14, TITLE_COLOR, shadow=False)
        if self.screen == 'creative':
            gui.text(creative.TABS[self.creative_tab][0], self.x + 8, self.y + h - 14, TITLE_COLOR, shadow=False)
        elif self.screen == 'survival':
            # There is no second hand here.
            gui.rect(self.x + 34, self.y + h - 37, 18, 18, (198, 198, 198, 255))
            if textured:
                self._draw_player(self.x + 82, self.y + h - 48, state['armor'], 1.25)
        elif self.screen == 'inventory':
            gui.text('Crafting', self.x + 97, self.y + h - 14, TITLE_COLOR, shadow=False)
            if textured:
                self._draw_player(self.x + 35, self.y + h - 74, state['armor'])
        elif self.screen == 'furnace':
            self._draw_furnace(state['furnace'] or {}, h)
        elif self.screen == 'stand':
            self._draw_stand(state['stand'], h)
        elif self.screen == 'table':
            self._draw_offers(state, mouse_x, mouse_y)
        if self.screen in PALETTES:
            self._draw_scrollbar(h)
        if self.screen == 'search':
            text = self.searched + ('_' if int(time.time() * 3) % 2 else '')
            while gui.text_width(text) > 86:
                text = text[1:]
            gui.text(text, self.x + 82, self.y + h - 14)

        for x, y, payload in self._slots:
            if payload[0] == 'armor' and not state['armor'][payload[1]]:
                # The outline of the piece that goes here.
                name = items.PIECES[payload[1]].lower()
                gui.sprite('gui/sprites/container/slot/' + name, x, y) or gui.sprite(
                    'item/empty_armor_slot_' + name, x, y)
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
                gui.tooltip(items.stack_name(stack), mouse_x, mouse_y,
                            enchanting.describe(stack) or potions.describe(stack))
        elif self._tab_at(mouse_x, mouse_y) is not None:
            gui.tooltip(creative.TABS[self._tab_at(mouse_x, mouse_y)][0], mouse_x, mouse_y)

    def _draw_tabs(self, selected):
        """Draw the selected tab, which goes over the window, or the other ones, which go behind."""
        for i, (_, _, icon, column, _) in enumerate(creative.TABS):
            if (i == self.creative_tab) != selected:
                continue
            x, y, over = self._tab_place(i)
            name = 'tab_%s_%s_%d' % ('top' if over else 'bottom', 'selected' if selected else 'unselected', column + 1)
            if not self.gui.sprite('gui/sprites/container/creative_inventory/' + name, x, y, 26, 32):
                self.gui.panel(x, y, 26, 32)
            self.gui.stack(items.make_stack(icon, 1), x + 5, y + (7 if over else 9))

    def _draw_player(self, x, y, armor, size=2):
        """Draw the front of the default player skin, 16x32 times some size, with its armor."""
        # (left, bottom, region of the texture)
        head = ((4, 24, (8, 8, 8, 8)),)
        arms = ((0, 12, (44, 20, 4, 12)), (12, 12, (44, 20, 4, 12)))
        legs = ((4, 0, (4, 20, 4, 12)), (8, 0, (4, 20, 4, 12)))
        body = ((4, 12, (20, 20, 8, 12)),)

        def draw(textures, parts):
            for left, bottom, region in parts:
                for texture in textures:
                    if self.gui.sprite(texture, x - 3 + left * size, y + bottom * size, region[2] * size,
                                       region[3] * size, region):
                        break

        draw(('entity/player/wide/steve',), arms + legs + body + head)
        # Leggings go below the rest.
        for slot, parts in ((2, body + legs), (3, legs), (1, body + arms), (0, head)):
            if armor[slot]:
                material = items.tool_material(armor[slot])
                material = 'gold' if material == 'golden' else material
                draw(('entity/equipment/humanoid%s/%s' % ('_leggings' if slot == 2 else '', material),
                      'models/armor/%s_layer_%d' % (material, 2 if slot == 2 else 1)), parts)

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

    def _draw_stand(self, stand, height):
        gui, x, y = self.gui, self.x, self.y + height
        folder = 'gui/sprites/container/brewing_stand/'
        # Hide the fuel of newer versions: nothing burns here.
        gui.rect(x + 14, y - 49, 41, 36, (198, 198, 198, 255))
        gui.rect(x + 55, y - 50, 24, 8, (198, 198, 198, 255))
        done = stand['time'] / potions.BREW_SECONDS
        if done <= 0:
            return
        arrow, bubbles = round(28 * min(1.0, done)), int(stand['time'] * 14) % 30
        if arrow and not gui.sprite(folder + 'brew_progress', x + 97, y - 16 - arrow, 9, arrow, (0, 0, 9, arrow)):
            gui.rect(x + 100, y - 16 - arrow, 3, arrow, (255, 255, 255, 255))
        if bubbles:
            gui.sprite(folder + 'bubbles', x + 63, y - 43, 12, bubbles, (0, 29 - bubbles, 12, bubbles))

    def _draw_scrollbar(self, height):
        travel = 112 - 17
        offset = travel * self.scroll_row / float(self._max_scroll() or 1)
        x, y = self.x + 175, self.y + height - 18 - 15 - offset
        if not self.gui.sprite('gui/sprites/container/creative_inventory/scroller', x, y, 12, 15):
            self.gui.rect(x, y, 12, 15, (90, 90, 90, 255))
