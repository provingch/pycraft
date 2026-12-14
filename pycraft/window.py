"""Game window: input, player movement and orchestration."""

import math

import pyglet
from pyglet.gl import glColor3d
from pyglet.window import key, mouse

from . import blocks, renderer
from .config import (
    FACES,
    FLYING_SPEED,
    GRAVITY,
    JUMP_SPEED,
    PLAYER_HEIGHT,
    RENDER_DISTANCES,
    TERMINAL_VELOCITY,
    TICKS_PER_SEC,
    WALKING_SPEED,
)
from .hud import HUD
from .menu import Menu
from .model import Model
from .terrain import terrain_height
from .utils import nearby_sectors, xrange


class Window(pyglet.window.Window):
    def __init__(self, *args, texture_group=None, **kwargs):
        super(Window, self).__init__(*args, **kwargs)

        self.exclusive = False
        self.flying = False
        self.strafe = [0, 0]
        self.position = (0, 0, 0)
        self.rotation = (0, 0)
        self.sector = None
        self.dy = 0

        # Inventory stores block IDs; names come from the registry.
        self.inventory = list(blocks.INVENTORY)
        self.block = self.inventory[0]
        self.num_keys = [
            key._1, key._2, key._3, key._4, key._5,
            key._6, key._7, key._8, key._9, key._0,
        ]

        self.bob_phase = 0.0
        self.bob_amount = 0.0
        self.sprinting = False
        self.render_distance_index = 0

        self.model = Model(texture_group=texture_group)
        spawn_height = terrain_height(0, 0)
        self.position = (0, spawn_height + 3, 0)

        self.hud = HUD(self.width, self.height)
        self.menu = Menu(
            callbacks={
                'resume': self.toggle_menu,
                'distance': self._cycle_render_distance,
                'sprint': self._toggle_sprint,
                'block': self._cycle_block,
                'quit': self._quit_game,
            },
            state_provider=self._menu_state,
        )
        self.menu.build(self.width, self.height)

        pyglet.clock.schedule_interval(self.update, 1.0 / TICKS_PER_SEC)

    @property
    def render_distance(self):
        return RENDER_DISTANCES[self.render_distance_index]

    def _menu_state(self):
        return {
            'distance': self.render_distance,
            'sprinting': self.sprinting,
            'block_name': blocks.name(self.block),
        }

    # ------------------------------------------------------------------
    # Mouse / view
    # ------------------------------------------------------------------

    def set_exclusive_mouse(self, exclusive):
        super(Window, self).set_exclusive_mouse(exclusive)
        self.exclusive = exclusive
        renderer.apply_fog_for_render_distance(self.render_distance)

    def get_sight_vector(self):
        """Return the direction the player is looking at."""
        x, y = self.rotation
        m = math.cos(math.radians(y))
        dy = math.sin(math.radians(y))
        dx = math.cos(math.radians(x - 90)) * m
        dz = math.sin(math.radians(x - 90)) * m
        return dx, dy, dz

    def get_motion_vector(self):
        """Return the player's horizontal/vertical motion vector."""
        if any(self.strafe):
            x, y = self.rotation
            strafe = math.degrees(math.atan2(*self.strafe))
            y_angle = math.radians(y)
            x_angle = math.radians(x + strafe)
            if self.flying:
                m = math.cos(y_angle)
                dy = math.sin(y_angle)
                if self.strafe[1]:
                    dy = 0.0
                    m = 1
                if self.strafe[0] > 0:
                    dy *= -1
                dx = math.cos(x_angle) * m
                dz = math.sin(x_angle) * m
            else:
                dy = 0.0
                dx = math.cos(x_angle)
                dz = math.sin(x_angle)
        else:
            dy = dx = dz = 0.0
        return dx, dy, dz

    # ------------------------------------------------------------------
    # Update / physics
    # ------------------------------------------------------------------

    def update(self, dt):
        """Game loop tick."""
        if self.menu.open:
            return
        self.model.process_queue()

        sector = self._current_sector()
        if (sector != self.sector or
                self.model.visible_sectors != nearby_sectors(sector, self.render_distance)):
            self.model.ensure_world(sector, pad=self.render_distance)
            self.model.change_sectors(self.sector, sector, pad=self.render_distance)
            renderer.apply_fog_for_render_distance(self.render_distance)
            if self.sector is None:
                self.model.process_entire_queue()
            self.sector = sector

        m = 8
        dt = min(dt, 0.2)
        moving = any(self.strafe)
        target_bob = 1.0 if moving and not self.flying else 0.0
        self.bob_amount += (target_bob - self.bob_amount) * min(1.0, dt * 8)
        self.bob_phase += dt * (13.0 if self.sprinting else 9.0) * self.bob_amount
        for _ in xrange(m):
            self._update(dt / m)

    def _current_sector(self):
        from .utils import sectorize

        return sectorize(self.position)

    def _update(self, dt):
        """Apply movement, gravity and collisions."""
        speed = FLYING_SPEED if self.flying else WALKING_SPEED
        if self.sprinting:
            speed *= 1.8
        d = dt * speed
        dx, dy, dz = self.get_motion_vector()
        dx, dy, dz = dx * d, dy * d, dz * d

        if not self.flying:
            self.dy -= dt * GRAVITY
            self.dy = max(self.dy, -TERMINAL_VELOCITY)
            dy += self.dy * dt

        x, y, z = self.position
        self.position = self.collide((x + dx, y + dy, z + dz), PLAYER_HEIGHT)

    def collide(self, position, height):
        """Resolve collisions against solid blocks."""
        pad = 0.25
        p = list(position)
        np = (int(round(position[0])), int(round(position[1])),
              int(round(position[2])))
        for face in FACES:
            for i in xrange(3):
                if not face[i]:
                    continue
                d = (p[i] - np[i]) * face[i]
                if d < pad:
                    continue
                for dy in xrange(height):
                    op = list(np)
                    op[1] -= dy
                    op[i] += face[i]
                    if not self.model.is_solid_at(tuple(op)):
                        continue
                    p[i] -= (d - pad) * face[i]
                    if face == (0, -1, 0) or face == (0, 1, 0):
                        self.dy = 0
                    break
        return tuple(p)

    # ------------------------------------------------------------------
    # Input
    # ------------------------------------------------------------------

    def on_mouse_press(self, x, y, button, modifiers):
        if self.menu.open:
            self.menu.handle_click(x, y, button)
            return

        if self.exclusive:
            vector = self.get_sight_vector()
            block, previous = self.model.hit_test(self.position, vector)
            if (button == mouse.RIGHT) or (
                    button == mouse.LEFT and modifiers & key.MOD_CTRL):
                if previous:
                    self.model.add_block(previous, self.block)
            elif button == mouse.LEFT and block:
                if blocks.is_breakable(self.model.world[block]):
                    self.model.remove_block(block)
        else:
            self.set_exclusive_mouse(True)

    def on_mouse_motion(self, x, y, dx, dy):
        if self.exclusive:
            m = 0.15
            x, y = self.rotation
            x, y = x + dx * m, y + dy * m
            self.rotation = (x, max(-90, min(90, y)))

    def on_key_press(self, symbol, modifiers):
        if symbol == key.W:
            self.strafe[0] -= 1
        elif symbol == key.S:
            self.strafe[0] += 1
        elif symbol == key.A:
            self.strafe[1] -= 1
        elif symbol == key.D:
            self.strafe[1] += 1
        elif symbol == key.SPACE:
            if self.dy == 0:
                self.dy = JUMP_SPEED
        elif symbol == key.ESCAPE:
            self.toggle_menu()
        elif symbol == key.LSHIFT or symbol == key.RSHIFT:
            self.sprinting = True
        elif symbol == key.TAB:
            self.flying = not self.flying
        elif symbol == key.V:
            self.set_exclusive_mouse(not self.exclusive)
        elif symbol in self.num_keys:
            index = (symbol - self.num_keys[0]) % len(self.inventory)
            self.block = self.inventory[index]
            self.menu.build(self.width, self.height)

    def on_key_release(self, symbol, modifiers):
        if symbol == key.W:
            self.strafe[0] += 1
        elif symbol == key.S:
            self.strafe[0] -= 1
        elif symbol == key.A:
            self.strafe[1] += 1
        elif symbol == key.D:
            self.strafe[1] -= 1
        elif symbol == key.LSHIFT or symbol == key.RSHIFT:
            self.sprinting = False

    def on_resize(self, width, height):
        self.hud.resize(width, height)
        self.menu.build(width, height)

    # ------------------------------------------------------------------
    # Menu actions
    # ------------------------------------------------------------------

    def toggle_menu(self):
        self.menu.open = not self.menu.open
        self.strafe = [0, 0]
        self.sprinting = False
        self.bob_amount = 0.0
        self.set_exclusive_mouse(not self.menu.open)
        if self.menu.open:
            self.menu.build(self.width, self.height)

    def _cycle_render_distance(self):
        self.render_distance_index = (
            self.render_distance_index + 1
        ) % len(RENDER_DISTANCES)
        renderer.apply_fog_for_render_distance(self.render_distance)
        self.model.ensure_world(self.sector, pad=self.render_distance)
        self.model.change_sectors(
            self.sector, self.sector, pad=self.render_distance
        )
        self.model.process_entire_queue()
        self.menu.build(self.width, self.height)

    def _toggle_sprint(self):
        self.sprinting = not self.sprinting
        self.menu.build(self.width, self.height)

    def _cycle_block(self):
        index = (self._selected_index() + 1) % len(self.inventory)
        self.block = self.inventory[index]
        self.menu.build(self.width, self.height)

    def _quit_game(self):
        pyglet.app.exit()

    def _selected_index(self):
        for i, block_id in enumerate(self.inventory):
            if block_id == self.block:
                return i
        return 0

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------

    def on_draw(self):
        self.clear()

        renderer.set_3d(
            self.width,
            self.height,
            self.rotation,
            self.position,
            pad=self.render_distance,
            bob_amount=self.bob_amount,
            bob_phase=self.bob_phase,
            menu_open=self.menu.open,
        )
        glColor3d(1, 1, 1)
        self.model.batch.draw()

        vector = self.get_sight_vector()
        focused, _ = self.model.hit_test(self.position, vector)
        renderer.draw_block_outline(focused)
        if not self.menu.open:
            renderer.draw_hand(self.bob_amount, self.bob_phase)

        renderer.set_2d(self.width, self.height)
        self._update_label()
        self.hud.draw()
        if not self.menu.open:
            self.hud.draw_hotbar(
                self.inventory,
                self._selected_index(),
                blocks.name,
                self.width,
                self.height,
            )
        if self.menu.open:
            self.menu.draw(self.width, self.height)

    def _update_label(self):
        x, y, z = self.position
        self.hud.set_text(
            '%02d (%.2f, %.2f, %.2f) %d / %d | Dist %d | Sprint %s' % (
                pyglet.clock.get_fps(),
                x,
                y,
                z,
                len(self.model._shown),
                len(self.model.world),
                self.render_distance,
                'ON' if self.sprinting else 'OFF',
            )
        )
