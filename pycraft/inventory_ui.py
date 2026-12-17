"""Simple inventory/palette overlay.

This is a minimal UI to make the survival loop testable:
- Creative: shows all placeable blocks + basic tools as a palette.
- Survival: shows current inventory contents and a small 2x2 craft area.

The UI is intentionally simple (no drag/drop yet).
"""

import pyglet
from pyglet.gl import GL_LINE_LOOP, GL_QUADS
from pyglet.window import mouse

from . import blocks, items
from .config import MENU_FONT_NAME

CELL = 44
PAD = 6


class InventoryUI:
    def __init__(self, get_state, on_pick, on_close, on_craft, on_take_craft):
        self.open = False
        self.get_state = get_state
        self.on_pick = on_pick
        self.on_close = on_close
        self.on_craft = on_craft
        self.on_take_craft = on_take_craft
        self._cells = []  # (rect, payload)
        self._craft_cells = []
        self._craft_result_rect = None

    def toggle(self):
        self.open = not self.open

    def build(self, width, height):
        state = self.get_state()
        self._cells = []
        self._craft_cells = []
        self._craft_result_rect = None
        mode = state.get('mode', 'creative')
        if mode == 'creative':
            entries = [items.make_stack(bid, 1) for bid in blocks.all_placeable()]
            # basic tools
            for tid in [items.WOODEN_PICKAXE, items.STONE_PICKAXE, items.IRON_PICKAXE,
                        items.WOODEN_AXE, items.STONE_AXE, items.WOODEN_SHOVEL,
                        items.STONE_SHOVEL, items.WOODEN_SWORD, items.STONE_SWORD, items.IRON_SWORD,
                        items.IRON_PICKAXE, items.DIAMOND_PICKAXE, items.IRON_AXE]:
                entries.append(items.make_stack(tid, 1))
            for fid in [items.APPLE, items.BREAD, items.COOKED_PORKCHOP, items.RAW_PORKCHOP, items.COAL, items.IRON_INGOT, items.GOLD_INGOT, items.DIAMOND, items.REDSTONE, items.LAPIS]:
                entries.append(items.make_stack(fid, 1))
            cols = 10
            rows = (len(entries) + cols - 1) // cols
            grid_w = cols * CELL + (cols - 1) * PAD
            grid_h = rows * CELL + (rows - 1) * PAD
            x0 = (width - grid_w) // 2
            y0 = (height - grid_h) // 2
            for i, stack in enumerate(entries):
                r = rows - 1 - (i // cols)
                c = i % cols
                x = x0 + c * (CELL + PAD)
                y = y0 + r * (CELL + PAD)
                self._cells.append(((x, y, CELL, CELL), ('pick', stack)))
            return

        # Survival: show inventory + crafting (2x2 default, 3x3 at crafting table).
        inv = state.get('inventory', [])
        cols = 9
        rows = 4  # 36 slots fixed
        grid_w = cols * CELL + (cols - 1) * PAD
        grid_h = rows * CELL + (rows - 1) * PAD
        x0 = (width - grid_w) // 2
        y0 = (height // 2) - grid_h // 2 - 40

        craft_size = state.get('craft_size', 2)
        grid_count = craft_size * craft_size
        craft_x = x0
        craft_y = y0 + grid_h + 40
        craft = state.get('craft_grid', [None] * grid_count)
        for i in range(grid_count):
            r = (craft_size - 1) - (i // craft_size)
            c = i % craft_size
            x = craft_x + c * (CELL + PAD)
            y = craft_y + r * (CELL + PAD)
            self._craft_cells.append(((x, y, CELL, CELL), ('craft', i)))
        # result slot
        rx = craft_x + craft_size * (CELL + PAD) + 40
        ry = craft_y + ((craft_size - 1) * (CELL + PAD)) // 2
        self._craft_result_rect = (rx, ry, CELL, CELL)

        total_slots = cols * rows
        # Show hotbar (0-8) as bottom row, rest above.
        for i in range(total_slots):
            if i < 9:
                row_from_bottom = 0
                col = i
            else:
                row_from_bottom = 1 + ((i - 9) // cols)
                col = (i - 9) % cols
            r = row_from_bottom
            c = col
            x = x0 + c * (CELL + PAD)
            y = y0 + r * (CELL + PAD)
            self._cells.append(((x, y, CELL, CELL), ('inv', i)))

        # Furnace UI if open.
        furnace = state.get('furnace')
        if furnace is not None:
            fx = x0 + grid_w + 40
            fy = y0 + grid_h - 20
            self._cells.append(((fx, fy + 60, CELL, CELL), ('furnace', 'input')))
            self._cells.append(((fx, fy, CELL, CELL), ('furnace', 'fuel')))
            self._cells.append(((fx + 100, fy + 30, CELL, CELL), ('furnace', 'output')))

    def handle_click(self, x, y, button):
        if button != mouse.LEFT and button != mouse.RIGHT:
            return False
        for rect, payload in self._cells:
            if _hit(rect, x, y):
                kind = payload[0]
                if kind == 'pick':
                    self.on_pick(payload[1], button)
                    return True
                if kind == 'inv':
                    self.on_pick(payload[1], button)
                    return True
                if kind == 'furnace':
                    self.on_pick(('furnace', payload[1]), button)
                    return True
        for rect, payload in self._craft_cells:
            if _hit(rect, x, y):
                self.on_craft(payload[1], button)
                return True
        if self._craft_result_rect and _hit(self._craft_result_rect, x, y):
            self.on_take_craft(button)
            return True
        return False

    def draw(self, width, height):
        state = self.get_state()
        mode = state.get('mode', 'creative')
        craft_size = state.get('craft_size', 2)
        title = 'INVENTORY / PALETTE' if mode == 'creative' else f'INVENTORY ({craft_size}x{craft_size} craft)'
        label = pyglet.text.Label(
            title,
            font_name=MENU_FONT_NAME,
            font_size=24,
            x=width // 2,
            y=height - 60,
            anchor_x='center',
            anchor_y='center',
            color=(255, 255, 255, 255),
        )
        label.draw()

        # cells
        for rect, payload in self._cells:
            self._draw_cell(rect, payload, state)
        for rect, payload in self._craft_cells:
            self._draw_cell(rect, payload, state)
        if self._craft_result_rect:
            self._draw_result(self._craft_result_rect, state)

        furnace = state.get('furnace')
        if furnace is not None:
            burn = furnace.get('burn', 0)
            burn_max = furnace.get('burn_max', 1) or 1
            cook = furnace.get('cook', 0)
            info = f'Furnace: burn {burn:.1f}s cook {cook:.1f}/10'
            pyglet.text.Label(info, font_name=MENU_FONT_NAME, font_size=10,
                              x=width // 2, y=55, anchor_x='center', anchor_y='center',
                              color=(255, 220, 180, 255)).draw()

        hint = pyglet.text.Label(
            'LClick: pick/place | RClick: split/place 1 | E: close | Craft: click result to take',
            font_name=MENU_FONT_NAME,
            font_size=9,
            x=width // 2,
            y=30,
            anchor_x='center',
            anchor_y='center',
            color=(230, 230, 230, 255),
        )
        hint.draw()

        # Cursor stack
        cursor = state.get('cursor_stack')
        mx, my = state.get('mouse_pos', (0, 0))
        if cursor:
            name = items.stack_name(cursor)
            if len(name) > 8:
                name = name[:7] + '.'
            pyglet.text.Label(name, font_name=MENU_FONT_NAME, font_size=8,
                              x=mx + 12, y=my - 10, anchor_x='left', anchor_y='center',
                              color=(255, 255, 120, 255)).draw()
            cnt = cursor.get('count', 1)
            if cnt > 1:
                pyglet.text.Label(str(cnt), font_name=MENU_FONT_NAME, font_size=8,
                                  x=mx + 28, y=my - 22, anchor_x='left', anchor_y='center',
                                  color=(255, 255, 200, 255)).draw()

    def _draw_cell(self, rect, payload, state):
        x, y, w, h = rect
        pyglet.graphics.draw(4, GL_QUADS,
            ('v2i', (x, y, x + w, y, x + w, y + h, x, y + h)),
            ('c4B', (90, 90, 90, 220) * 4))
        pyglet.graphics.draw(4, GL_LINE_LOOP,
            ('v2i', (x, y, x + w, y, x + w, y + h, x, y + h)),
            ('c4B', (255, 255, 255, 255) * 4))
        stack = None
        if payload[0] == 'pick':
            stack = payload[1]
        elif payload[0] == 'inv':
            inv = state.get('inventory', [])
            idx = payload[1]
            if 0 <= idx < len(inv):
                stack = inv[idx]
        elif payload[0] == 'craft':
            grid = state.get('craft_grid', [None] * 9)
            idx = payload[1]
            if 0 <= idx < len(grid):
                stack = grid[idx]
        elif payload[0] == 'furnace':
            furnace = state.get('furnace') or {}
            stack = furnace.get(payload[1])
        if stack:
            name = items.stack_name(stack)
            if len(name) > 6:
                name = name[:5] + '.'
            pyglet.text.Label(name, font_name=MENU_FONT_NAME, font_size=7,
                              x=x + w // 2, y=y + h // 2, anchor_x='center', anchor_y='center',
                              color=(255, 255, 255, 255)).draw()
            count = stack.get('count', 1)
            if count > 1:
                pyglet.text.Label(str(count), font_name=MENU_FONT_NAME, font_size=7,
                                  x=x + w - 3, y=y + h - 3, anchor_x='right', anchor_y='top',
                                  color=(255, 255, 200, 255)).draw()

    def _draw_result(self, rect, state):
        x, y, w, h = rect
        pyglet.graphics.draw(4, GL_QUADS,
            ('v2i', (x, y, x + w, y, x + w, y + h, x, y + h)),
            ('c4B', (70, 110, 70, 230) * 4))
        pyglet.graphics.draw(4, GL_LINE_LOOP,
            ('v2i', (x, y, x + w, y, x + w, y + h, x, y + h)),
            ('c4B', (255, 255, 255, 255) * 4))
        result = state.get('craft_result')
        if result:
            name = items.stack_name(result)
            if len(name) > 6:
                name = name[:5] + '.'
            pyglet.text.Label(name, font_name=MENU_FONT_NAME, font_size=7,
                              x=x + w // 2, y=y + h // 2, anchor_x='center', anchor_y='center',
                              color=(255, 255, 255, 255)).draw()


def _hit(rect, x, y):
    bx, by, bw, bh = rect
    return bx <= x <= bx + bw and by <= y <= by + bh
