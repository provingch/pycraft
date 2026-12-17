"""Game window: input, player movement and orchestration."""

import math
import random
import sys

import pyglet
from pyglet.graphics import TextureGroup
from pyglet.window import key, mouse

from . import assets, blocks, items, renderer, storage
from .config import (
    DAY_LENGTH_SECONDS,
    FACES,
    FLYING_SPEED,
    GRAVITY,
    JUMP_SPEED,
    MODE_CREATIVE,
    MODE_SURVIVAL,
    PLAYER_HEIGHT,
    RENDER_DISTANCES,
    SEA_LEVEL,
    SEED,
    TERMINAL_VELOCITY,
    TEXTURE_PATH,
    TICKS_PER_SEC,
    WALKING_SPEED,
)
from .gui import Gui
from .hud import HOTBAR_SLOTS, HUD
from .inventory_ui import InventoryUI
from .menu import ConfirmScreen, LoadingScreen, PauseScreen, TitleScreen, WorldScreen
from .model import Model
from .terrain import set_seed, terrain_height
from .utils import nearby_sectors, xrange

# Mouse sensitivity choices, in percent.
SENSITIVITIES = [100, 125, 150, 200, 50, 75]

# Render distance of the world behind the title screen.
PANORAMA_RADIUS = 2


class Window(pyglet.window.Window):
    def __init__(self, *args, texture_group=None, jar_path=None, world=None, **kwargs):
        """Open the title screen, or go straight into ``world`` if given."""
        super(Window, self).__init__(*args, **kwargs)

        if texture_group is None:
            texture_group = TextureGroup(pyglet.image.load(TEXTURE_PATH).get_texture())
        self.texture_group = texture_group
        self.options = self._load_options()
        self.gui = Gui(jar_path, texture_group.texture)
        self.gui.resize(self.width, self.height)
        self.hud = HUD(self.gui)
        self.show_debug = False
        self.num_keys = [
            key._1, key._2, key._3, key._4, key._5,
            key._6, key._7, key._8, key._9,
        ]
        self.exclusive = False
        self.mouse_pos = (0, 0)
        self.mouse_buttons = set()
        self.keys_down = set()
        self.max_health = 20
        self.max_hunger = 20

        # The open world. There is no model while in the title screens.
        self.model = None
        self.world_id = self.world_name = None
        self.seed = SEED
        self.save_error = None
        self._reset_player(MODE_CREATIVE)

        self.inventory_ui = InventoryUI(
            self.gui,
            get_state=self._inventory_state,
            on_pick=self._inventory_pick,
            on_craft=self._inventory_craft_click,
            on_take_craft=self._inventory_take_craft,
        )

        # Small world rotating behind the title screen.
        self.panorama = None
        self.panorama_tasks = []
        self.panorama_position = (0, 0, 0)
        self.panorama_angle = 0.0

        # The current menu screen, or None while playing.
        self.menu_screen = None
        if world is not None:
            self.start_world(world)
        else:
            self.open_screen(TitleScreen(self))

        pyglet.clock.schedule_interval(self.update, 1.0 / TICKS_PER_SEC)

    def _reset_player(self, mode):
        """Reset everything that belongs to the player or the current session."""
        self.mode = mode
        self.flying = False
        self.strafe = [0, 0]
        self.position = (0, 0, 0)
        self.rotation = (0, 0)
        self.sector = None
        self.dy = 0

        # Survival stats.
        self.health = self.max_health
        self.hunger = self.max_hunger
        self.fall_start_y = None
        self.hurt_cooldown = 0.0
        self.attack_cooldown = 0.0
        self.regen_timer = 0.0
        self.hostile_mobs = []
        self.spawn_timer = 0.0
        self.dropped_items = []

        # World time (0.0 = dawn, 0.25 = noon, 0.5 = dusk, 0.75 = midnight)
        self.time_of_day = 0.25

        # Inventory stores stacks.
        self.inventory = [items.make_stack(bid, 64) for bid in blocks.INVENTORY]
        # Add starter tools in creative-style hotbar for now.
        self.inventory.extend([
            items.make_stack(items.WOODEN_PICKAXE, 1),
            items.make_stack(items.WOODEN_AXE, 1),
            items.make_stack(items.WOODEN_SHOVEL, 1),
        ])
        self.selected_slot = 0
        self.item_name_timer = 0.0
        self.craft_size = 2
        self.craft_grid = [None] * 4
        self.craft_result = None
        self.active_furnace_pos = None
        self.cursor_stack = None

        # Mining state (survival).
        self.mining_pos = None
        self.mining_progress = 0.0
        self.mining_target_hardness = 0.0

        self.bob_phase = 0.0
        self.bob_amount = 0.0
        self.sprinting = False

    # ------------------------------------------------------------------
    # Screens and worlds
    # ------------------------------------------------------------------

    def open_screen(self, screen):
        """Show a menu screen, or return to the game with None."""
        self.menu_screen = screen
        self._release_controls()
        if screen is not None:
            screen.layout()
        self.set_exclusive_mouse(screen is None and not self.inventory_ui.open)

    def _release_controls(self):
        """Forget held keys: their release events may go to a menu instead."""
        self.keys_down.clear()
        self.mouse_buttons.clear()
        self.strafe = [0, 0]
        self.sprinting = False
        self.bob_amount = 0.0
        self.mining_pos = None
        self.mining_progress = 0.0

    def start_world(self, world):
        """Load or create a world (id, name, seed, mode) behind a loading screen."""
        self.panorama = None
        self.open_screen(LoadingScreen(self, world))

    def _load_world(self, world):
        try:
            save_data = storage.load_world(world['id'])
        except (OSError, ValueError) as exc:
            print('Could not load the world: %s' % exc, file=sys.stderr)
            back = lambda: self.open_screen(TitleScreen(self))
            self.open_screen(ConfirmScreen(self, 'Could not load the world', str(exc),
                                           'Title Screen', back, 'Select World',
                                           lambda: self.open_screen(WorldScreen(self))))
            return
        self.world_id, self.world_name = world['id'], world['name']
        self.seed = int((save_data or world).get('seed', world['seed']))
        set_seed(self.seed)
        self.save_error = None
        self._reset_player(world.get('mode') or MODE_CREATIVE)
        self.model = Model(texture_group=self.texture_group,
                           deltas=save_data.get('deltas') if save_data else None)
        if save_data:
            self.world_name = save_data.get('name') or self.world_name
            self.model.furnaces = save_data['furnaces']
        self.position = self._spawn_point()
        self._load_player_state(save_data)
        if world.get('mode') and world['mode'] != self.mode:
            self.toggle_mode()
        if not save_data:
            self.save_game()
        self.open_screen(None)

    def _spawn_point(self):
        """Return a dry place close to the origin."""
        for radius in xrange(0, 400, 8):
            for x, z in ((radius, 0), (0, radius), (-radius, 0), (0, -radius)):
                height = terrain_height(x, z)
                if height > SEA_LEVEL:
                    return (x, height + 3, z)
        return (0, SEA_LEVEL + 3, 0)

    def quit_to_title(self):
        self._save_then(self._leave_world)

    def _leave_world(self):
        self.model = None
        self.world_id = self.world_name = None
        self.save_error = None
        self._reset_player(MODE_CREATIVE)
        self.open_screen(TitleScreen(self))

    def quit_app(self):
        self._save_then(pyglet.app.exit)

    def on_close(self):
        self.quit_app()

    def _save_then(self, action):
        """Save the open world and run ``action``, asking first if saving fails."""
        if self.model is not None:
            if self.inventory_ui.open:
                # Put crafting and cursor items back before saving.
                self._toggle_inventory()
            self.save_game()
            if self.save_error:
                self.open_screen(ConfirmScreen(
                    self, 'Could not save the world', str(self.save_error),
                    'Quit without saving', action,
                    'Cancel', lambda: self.open_screen(PauseScreen(self))))
                return
        action()

    # ------------------------------------------------------------------
    # Title panorama
    # ------------------------------------------------------------------

    def _update_panorama(self, dt):
        """Build the title world a little per frame so the menu stays responsive."""
        if self.panorama is None:
            set_seed(random.randrange(1, 2 ** 31))
            self.panorama = Model(texture_group=self.texture_group, generate=False)
            # Generate every sector, then show the ones inside the radius.
            self.panorama_tasks = (
                [(self.panorama.show_sector, s) for s in nearby_sectors((0, 0, 0), PANORAMA_RADIUS)] +
                [(self.panorama.generate_sector, s)
                 for s in nearby_sectors((0, 0, 0), PANORAMA_RADIUS + 1)])
            self.panorama_position = (0, max(SEA_LEVEL, terrain_height(0, 0)) + 14, 0)
            self.panorama_angle = random.uniform(0, 360)
        if self.panorama_tasks:
            task, sector = self.panorama_tasks.pop()
            task(sector)
        else:
            self.panorama.process_queue()
        self.panorama_angle = (self.panorama_angle + dt * 4) % 360

    def draw_panorama(self):
        """Draw the title world. Return False while it is not ready."""
        if self.panorama is None or self.panorama_tasks or self.panorama.queue:
            return False
        self.gui.end()
        renderer.apply_sky_for_time(0.25)
        renderer.apply_fog_for_render_distance(PANORAMA_RADIUS)
        self.clear()
        renderer.set_3d(self.width, self.height, (self.panorama_angle, -18),
                        self.panorama_position, pad=PANORAMA_RADIUS)
        renderer.draw_world(self.panorama)
        renderer.draw_translucent(self.panorama)
        self.gui.begin()
        return True

    # ------------------------------------------------------------------
    # Options
    # ------------------------------------------------------------------

    @staticmethod
    def _load_options():
        options = {'render_distance': RENDER_DISTANCES[0], 'sensitivity': 100, 'view_bobbing': True}
        saved = assets.load_config().get('options')
        if isinstance(saved, dict):
            if saved.get('render_distance') in RENDER_DISTANCES:
                options['render_distance'] = saved['render_distance']
            if saved.get('sensitivity') in SENSITIVITIES:
                options['sensitivity'] = saved['sensitivity']
            options['view_bobbing'] = bool(saved.get('view_bobbing', True))
        return options

    def _set_option(self, name, value):
        self.options[name] = value
        try:
            assets.save_config(dict(assets.load_config(), options=self.options))
        except OSError as exc:
            print('Could not save the options: %s' % exc, file=sys.stderr)

    @staticmethod
    def _next(values, current):
        return values[(values.index(current) + 1) % len(values)]

    def cycle_render_distance(self):
        # The world is updated on the next game tick.
        self._set_option('render_distance', self._next(RENDER_DISTANCES, self.render_distance))

    def cycle_sensitivity(self):
        self._set_option('sensitivity', self._next(SENSITIVITIES, self.options['sensitivity']))

    def toggle_view_bobbing(self):
        self._set_option('view_bobbing', not self.options['view_bobbing'])

    def toggle_mode(self):
        self.mode = MODE_SURVIVAL if self.is_creative else MODE_CREATIVE
        if self.is_creative:
            self.health = self.max_health
            self.hunger = self.max_hunger
        else:
            self.flying = False

    @property
    def render_distance(self):
        return self.options['render_distance']

    @property
    def held_stack(self):
        """The stack in the selected hotbar slot, or None for an empty hand."""
        if self.selected_slot < len(self.inventory):
            return self.inventory[self.selected_slot]
        return None

    def _use_up_held(self):
        """Empty the selected slot without shifting the others."""
        self.inventory[self.selected_slot] = None

    @property
    def block(self):
        stack = self.held_stack
        if stack and items.is_placeable_block(stack):
            return stack['id']
        return None

    @property
    def is_creative(self):
        return self.mode == MODE_CREATIVE

    @property
    def is_survival(self):
        return self.mode == MODE_SURVIVAL

    def _player_state(self):
        return {
            "position": list(self.position),
            "rotation": list(self.rotation),
            "mode": self.mode,
            "flying": self.flying,
            "health": self.health,
            "hunger": self.hunger,
            "inventory": self.inventory,
            "selected_slot": self.selected_slot,
            "time_of_day": self.time_of_day,
        }

    def _load_player_state(self, save_data):
        if not save_data:
            return
        player = save_data.get("player") or {}
        pos = player.get("position")
        if isinstance(pos, list) and len(pos) == 3:
            self.position = tuple(float(v) for v in pos)
        rot = player.get("rotation")
        if isinstance(rot, list) and len(rot) == 2:
            self.rotation = tuple(float(v) for v in rot)
        mode = player.get("mode")
        if mode in (MODE_CREATIVE, MODE_SURVIVAL):
            self.mode = mode
        self.flying = bool(player.get("flying", False)) and self.is_creative
        self.health = int(player.get("health", self.max_health))
        self.hunger = int(player.get("hunger", self.max_hunger))
        tod = player.get("time_of_day")
        if isinstance(tod, (int, float)):
            self.time_of_day = float(tod) % 1.0
        inv = player.get("inventory")
        if isinstance(inv, list) and inv:
            loaded = []
            for entry in inv:
                if isinstance(entry, dict) and "id" in entry:
                    stack = items.make_stack(int(entry["id"]), int(entry.get("count", 1)),
                                             kind=entry.get("kind", items.KIND_BLOCK))
                    if items.is_tool(stack) and "durability" in entry:
                        stack["durability"] = int(entry["durability"])
                    loaded.append(stack)
                elif isinstance(entry, int) and entry in blocks.BLOCKS:
                    loaded.append(items.make_stack(entry, 64))
                else:
                    loaded.append(None)
            if loaded:
                self.inventory = loaded
        slot = player.get("selected_slot")
        if isinstance(slot, int) and 0 <= slot < HOTBAR_SLOTS:
            self.selected_slot = slot
        # Backward compat: old "block" field.
        block = player.get("block")
        if isinstance(block, int):
            for i, stack in enumerate(self.inventory):
                if stack and stack.get("kind") == items.KIND_BLOCK and stack.get("id") == block:
                    self.selected_slot = i
                    break

    def save_game(self):
        try:
            storage.save_world(self.world_id, self.world_name, self.seed, self.model, self._player_state())
            self.save_error = None
        except Exception as exc:
            # Keep the game running, but never hide a failed save.
            self.save_error = exc
            print(f'Could not save the world: {exc}', file=sys.stderr)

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
        if self.menu_screen is not None:
            if isinstance(self.menu_screen, LoadingScreen):
                if self.menu_screen.drawn:
                    self._load_world(self.menu_screen.world)
            elif self.model is None:
                self._update_panorama(dt)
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
        self.time_of_day = (self.time_of_day + dt / DAY_LENGTH_SECONDS) % 1.0
        renderer.apply_sky_for_time(self.time_of_day)
        moving = any(self.strafe)
        target_bob = 1.0 if moving and not self.flying else 0.0
        self.bob_amount += (target_bob - self.bob_amount) * min(1.0, dt * 8)
        self.bob_phase += dt * (13.0 if self.sprinting else 9.0) * self.bob_amount
        for _ in xrange(m):
            self._update(dt / m)

        self.item_name_timer = max(0.0, self.item_name_timer - dt)
        self._tick_mining(dt)
        self._tick_furnaces(dt)
        self._tick_mobs(dt)
        self._tick_dropped_items(dt)

        # Survival basics.
        if self.is_survival:
            self.hurt_cooldown = max(0.0, self.hurt_cooldown - dt)
            self.attack_cooldown = max(0.0, self.attack_cooldown - dt)
            if self.position[1] < -10:
                self._respawn()
            # Hunger drain
            if moving:
                self.hunger = max(0.0, self.hunger - dt * 0.01)
            if self.sprinting and moving:
                self.hunger = max(0.0, self.hunger - dt * 0.04)
            if self.hunger <= 6:
                self.sprinting = False
            if self.hunger <= 0:
                self._apply_damage(1, ignore_cooldown=True)
                self.hurt_cooldown = 1.0
            elif self.hunger >= 18 and self.health < self.max_health:
                self.regen_timer += dt
                if self.regen_timer >= 4.0:
                    self.regen_timer = 0.0
                    self.health = min(self.max_health, self.health + 1)
                    self.hunger = max(0.0, self.hunger - 1)
            else:
                self.regen_timer = 0.0
            # Environmental damage (lava)
            head = tuple(int(round(v)) for v in self.position)
            feet = (head[0], head[1] - 1, head[2])
            for pos in (head, feet):
                bid = self.model.world.get(pos)
                if bid == blocks.LAVA:
                    self._apply_damage(2)
                    break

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
        else:
            self.dy = 0

        x, y, z = self.position
        before_y = y
        self.position = self.collide((x + dx, y + dy, z + dz), PLAYER_HEIGHT)

        # Basic survival fall damage.
        if self.is_survival and not self.flying:
            new_y = self.position[1]
            if self.dy < 0 and new_y < before_y:
                if self.fall_start_y is None:
                    self.fall_start_y = before_y
            on_ground = self.dy == 0 and new_y <= before_y
            if on_ground and self.fall_start_y is not None:
                fall_distance = self.fall_start_y - new_y
                if fall_distance > 3:
                    damage = int(math.floor(fall_distance - 3))
                    self._apply_damage(damage)
                self.fall_start_y = None
            elif self.dy == 0 and on_ground:
                self.fall_start_y = None
        else:
            self.fall_start_y = None

    def _apply_damage(self, amount, ignore_cooldown=False):
        if self.is_creative or amount <= 0:
            return
        if not ignore_cooldown and self.hurt_cooldown > 0:
            return
        # Simple armor reduction placeholder: worn armor not implemented yet, keep hook.
        defense = 0
        damage = max(1, int(math.ceil(amount * (1.0 - min(0.8, defense * 0.04)))))
        self.health = max(0, self.health - damage)
        self.hurt_cooldown = 0.4
        if self.health <= 0:
            self._respawn()

    def _respawn(self):
        self.health = self.max_health
        self.hunger = self.max_hunger
        self.dy = 0
        self.hurt_cooldown = 0.0
        self.attack_cooldown = 0.0
        self.regen_timer = 0.0
        self.position = self._spawn_point()
        self.fall_start_y = None
        self.hostile_mobs.clear()
        self.dropped_items.clear()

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

    def _hit_mob(self, max_distance=4.0):
        if not self.hostile_mobs:
            return None
        dx, dy, dz = self.get_sight_vector()
        px, py, pz = self.position
        # eye position
        ex, ey, ez = px, py, pz
        best = None
        best_t = max_distance
        for mob in self.hostile_mobs:
            mx, my, mz = mob['pos']
            # mob AABB
            w = 0.4
            h = 1.8
            tmin, tmax = 0.0, best_t
            hit = True
            for origin, direction, minv, maxv in (
                (ex, dx, mx - w, mx + w),
                (ey, dy, my, my + h),
                (ez, dz, mz - w, mz + w),
            ):
                if abs(direction) < 1e-6:
                    if origin < minv or origin > maxv:
                        hit = False
                        break
                else:
                    t1 = (minv - origin) / direction
                    t2 = (maxv - origin) / direction
                    if t1 > t2:
                        t1, t2 = t2, t1
                    tmin = max(tmin, t1)
                    tmax = min(tmax, t2)
                    if tmin > tmax:
                        hit = False
                        break
            if hit and tmin >= 0 and tmin < best_t:
                best_t = tmin
                best = mob
        return best

    def _attack_mob(self, mob):
        if self.attack_cooldown > 0:
            return
        held = self.held_stack
        damage = 1
        if items.is_tool(held):
            kind = items.tool_kind(held)
            mat = items.tool_material(held)
            base = {"wood": 4, "stone": 5, "iron": 6, "diamond": 7}.get(mat, 2)
            if kind == items.SWORD:
                damage = base
            elif kind == items.AXE:
                damage = max(2, base - 1)
            else:
                damage = max(1, base - 2)
            broke = items.damage_tool(held, 1)
            if broke:
                self._use_up_held()
        mob['health'] -= damage
        self.attack_cooldown = 0.35
        # knockback
        dx = mob['pos'][0] - self.position[0]
        dz = mob['pos'][2] - self.position[2]
        dist = max(0.1, math.sqrt(dx*dx + dz*dz))
        mob['pos'][0] += dx / dist * 0.4
        mob['pos'][2] += dz / dist * 0.4
        if mob['health'] <= 0:
            try:
                self.hostile_mobs.remove(mob)
            except ValueError:
                pass
            drop = items.make_stack(items.RAW_PORKCHOP, 1, kind='item')
            if mob.get('kind') == 'skeleton':
                drop = items.make_stack(items.COAL, 1, kind='item')
            self._spawn_dropped_item((int(mob['pos'][0]), int(mob['pos'][1]), int(mob['pos'][2])), drop)

    def on_mouse_press(self, x, y, button, modifiers):
        if self.menu_screen is not None:
            self.menu_screen.click(*self.gui.to_gui(x, y), button)
            return
        if self.inventory_ui.open:
            self.inventory_ui.handle_click(*self.gui.to_gui(x, y), button)
            return

        self.mouse_buttons.add(button)

        if not self.exclusive:
            self.set_exclusive_mouse(True)
            return

        vector = self.get_sight_vector()
        block, previous = self.model.hit_test(self.position, vector)

        if (button == mouse.RIGHT) or (button == mouse.LEFT and modifiers & key.MOD_CTRL):
            # Interact with crafting table / furnace.
            if block and not (modifiers & key.MOD_CTRL):
                target = self.model.world.get(block)
                if target == blocks.CRAFTING_TABLE:
                    self._toggle_inventory(craft_size=3)
                    return
                if target == blocks.FURNACE:
                    self._toggle_inventory(craft_size=2, furnace_pos=block)
                    return
            # Eat food.
            if self._try_eat():
                return
            self._try_place(previous)
        elif button == mouse.LEFT:
            mob = self._hit_mob()
            if mob:
                self._attack_mob(mob)
                return
            if block:
                if self.is_creative:
                    self._break_block(block)
                else:
                    self._start_mining(block)

    def on_mouse_release(self, x, y, button, modifiers):
        self.mouse_buttons.discard(button)
        if button == mouse.LEFT:
            self.mining_pos = None
            self.mining_progress = 0.0
            self.mining_target_hardness = 0.0

    def _try_eat(self):
        stack = self.held_stack
        if not stack or stack.get('kind') != 'item':
            return False
        food = items.FOOD_VALUES.get(stack.get('id'))
        if not food:
            return False
        if self.is_survival and self.hunger >= self.max_hunger:
            return False
        if self.is_survival:
            self.hunger = min(self.max_hunger, self.hunger + food)
            stack['count'] -= 1
            if stack['count'] <= 0:
                self._use_up_held()
        else:
            # creative: just show effect
            self.hunger = min(self.max_hunger, self.hunger + food)
        return True

    def _try_place(self, previous):
        if not previous:
            return
        stack = self.held_stack
        if not items.is_placeable_block(stack):
            return
        # Don't place inside player.
        px, py, pz = int(round(self.position[0])), int(round(self.position[1])), int(round(self.position[2]))
        player_blocks = {(px, py, pz), (px, py - 1, pz)}
        if previous in player_blocks:
            return
        self.model.add_block(previous, stack['id'])
        if self.is_survival:
            stack['count'] -= 1
            if stack['count'] <= 0:
                self._use_up_held()

    def _break_block(self, position):
        block_id = self.model.world.get(position)
        if block_id is None or not blocks.is_breakable(block_id):
            return
        drop = blocks.block_drop(block_id)
        self.model.remove_block(position)
        if self.is_survival and drop:
            if self.is_creative:
                self._give_drop(drop)
            else:
                self._spawn_dropped_item(position, drop)
        if self.is_survival:
            held = self.held_stack
            if items.is_tool(held):
                broke = items.damage_tool(held, 1)
                if broke:
                    self._use_up_held()

    def _drop_stack(self, drop):
        if isinstance(drop, dict):
            kind = drop.get('kind', items.KIND_BLOCK)
            item_id = drop.get('id')
            count = drop.get('count', 1)
            if item_id is None:
                return None
            return items.make_stack(item_id, count, kind=kind)
        return items.make_stack(drop, 1, kind=items.KIND_BLOCK)

    def _spawn_dropped_item(self, position, drop):
        stack = self._drop_stack(drop)
        if not stack:
            return
        self.dropped_items.append({
            'pos': [position[0] + 0.5, position[1] + 0.5, position[2] + 0.5],
            'stack': stack,
            'age': 0.0,
            'bob': random.random() * math.pi * 2,
        })

    def _tick_dropped_items(self, dt):
        px, py, pz = self.position
        for item in list(self.dropped_items):
            item['age'] += dt
            item['bob'] += dt * 3
            x, y, z = item['pos']
            dx, dy, dz = px - x, py - y, pz - z
            dist = math.sqrt(dx*dx + dy*dy + dz*dz)
            # Magnet/pickup after a short delay.
            if item['age'] > 0.4 and dist < 1.6:
                self._give_item_stack(item['stack'])
                self.dropped_items.remove(item)
            elif item['age'] > 0.4 and dist < 3.0:
                s = 3.0 * dt / max(0.1, dist)
                item['pos'][0] += dx * s
                item['pos'][1] += dy * s
                item['pos'][2] += dz * s
            # expire after 5 minutes
            if item['age'] > 300:
                self.dropped_items.remove(item)

    def _draw_dropped_items(self):
        if not self.dropped_items:
            return
        from pyglet.gl import (
            GL_QUADS, glBegin, glEnd, glColor3f, glVertex3f,
        )
        for item in self.dropped_items:
            x, y, z = item['pos']
            y += math.sin(item['bob']) * 0.1
            s = 0.18
            glColor3f(0.9, 0.8, 0.3)
            glBegin(GL_QUADS)
            glVertex3f(x - s, y - s, z); glVertex3f(x + s, y - s, z)
            glVertex3f(x + s, y + s, z); glVertex3f(x - s, y + s, z)
            glVertex3f(x - s, y, z - s); glVertex3f(x + s, y, z - s)
            glVertex3f(x + s, y, z + s); glVertex3f(x - s, y, z + s)
            glEnd()

    def _give_drop(self, drop):
        # drop can be block id, item id int (legacy), or dict stack spec.
        if isinstance(drop, dict):
            kind = drop.get('kind', items.KIND_BLOCK)
            item_id = drop.get('id')
            count = drop.get('count', 1)
            if item_id is None:
                return
            self._give_item_stack(items.make_stack(item_id, count, kind=kind))
            return
        # int: assume block
        self._give_item_stack(items.make_stack(drop, 1, kind=items.KIND_BLOCK))

    def _give_item_stack(self, stack):
        if not stack:
            return
        remaining = stack.get('count', 1)
        kind = stack.get('kind', items.KIND_BLOCK)
        item_id = stack.get('id')
        max_stack = items.max_stack_size(stack)
        # Merge into existing stacks.
        for inv in self.inventory:
            if not inv:
                continue
            if inv.get('kind') == kind and inv.get('id') == item_id and inv.get('count', 0) < max_stack:
                # don't merge damaged tools
                if items.is_tool(inv) or items.is_tool(stack):
                    continue
                space = max_stack - inv.get('count', 0)
                add = min(space, remaining)
                inv['count'] = inv.get('count', 0) + add
                remaining -= add
                if remaining <= 0:
                    return
        # fill None slots
        for i, inv in enumerate(self.inventory):
            if remaining <= 0:
                break
            if inv is None:
                add = min(max_stack, remaining)
                self.inventory[i] = items.make_stack(item_id, add, kind=kind)
                remaining -= add
        while remaining > 0:
            add = min(max_stack, remaining)
            self.inventory.append(items.make_stack(item_id, add, kind=kind))
            remaining -= add

    def _give_item(self, item_id, count=1):
        self._give_item_stack(items.make_stack(item_id, count, kind=items.KIND_BLOCK))

    def _start_mining(self, position):
        block_id = self.model.world.get(position)
        if block_id is None or not blocks.is_breakable(block_id):
            return
        self.mining_pos = position
        self.mining_progress = 0.0
        self.mining_target_hardness = max(0.05, blocks.hardness(block_id))

    def _mining_can_harvest(self, block_id):
        req_level = blocks.min_tool_level(block_id)
        req_kind = blocks.min_tool_kind(block_id)
        held = self.held_stack
        if req_level <= 0:
            return True
        if req_kind is None:
            return True
        if items.tool_kind(held) != req_kind:
            return False
        return items.tool_level(held) >= req_level

    def _mining_speed(self, block_id):
        held = self.held_stack
        speed = items.tool_speed(held) if held else 1.0
        preferred = blocks.preferred_tool(block_id)
        if preferred and items.tool_kind(held) == preferred:
            pass
        else:
            # Wrong tool or hand: still mine but slower.
            if items.is_tool(held):
                speed = 1.0
        # Simple modifier.
        if self.is_survival and self.hunger <= 0:
            speed *= 0.25
        return max(0.1, speed)

    def _tick_mining(self, dt):
        if not self.is_survival:
            return
        if self.mining_pos is None:
            if mouse.LEFT in self.mouse_buttons and self.exclusive:
                vector = self.get_sight_vector()
                block, _ = self.model.hit_test(self.position, vector)
                if block:
                    self._start_mining(block)
            return
        block_id = self.model.world.get(self.mining_pos)
        if block_id is None:
            self.mining_pos = None
            self.mining_progress = 0.0
            return
        # Must still be looking at the same block.
        vector = self.get_sight_vector()
        focused, _ = self.model.hit_test(self.position, vector)
        if focused != self.mining_pos:
            self.mining_pos = None
            self.mining_progress = 0.0
            return
        hardness = max(0.05, blocks.hardness(block_id))
        speed = self._mining_speed(block_id)
        # Minecraft-ish: damage = speed / hardness / 30 per tick-frame scaled.
        self.mining_progress += (speed / hardness) * dt * 0.6
        if self.mining_progress >= 1.0:
            if self._mining_can_harvest(block_id):
                self._break_block(self.mining_pos)
            else:
                # Break without drop if wrong tool.
                self.model.remove_block(self.mining_pos)
            self.mining_pos = None
            self.mining_progress = 0.0

    def on_mouse_motion(self, x, y, dx, dy):
        self.mouse_pos = (x, y)
        if self.exclusive:
            m = 0.15 * self.options['sensitivity'] / 100.0
            x, y = self.rotation
            x, y = x + dx * m, y + dy * m
            self.rotation = (x, max(-90, min(90, y)))

    def on_key_press(self, symbol, modifiers):
        if self.menu_screen is not None:
            self.menu_screen.key(symbol)
            return
        if symbol == key.ESCAPE:
            if self.inventory_ui.open:
                self._toggle_inventory()
            else:
                self.save_game()
                self.open_screen(PauseScreen(self))
        elif symbol == key.E:
            self._toggle_inventory()
        elif self.inventory_ui.open:
            return
        elif symbol in (key.W, key.A, key.S, key.D):
            self.keys_down.add(symbol)
            self._update_strafe()
        elif symbol == key.SPACE:
            if self.dy == 0:
                self.dy = JUMP_SPEED
        elif symbol == key.LSHIFT or symbol == key.RSHIFT:
            self.sprinting = True
        elif symbol == key.TAB:
            if self.is_creative:
                self.flying = not self.flying
        elif symbol == key.V:
            self.set_exclusive_mouse(not self.exclusive)
        elif symbol == key.F5:
            self.save_game()
        elif symbol in self.num_keys:
            self._select_slot(self.num_keys.index(symbol))
        elif symbol == key.F3:
            self.show_debug = not self.show_debug

    def _update_strafe(self):
        down = self.keys_down
        self.strafe = [(key.S in down) - (key.W in down), (key.D in down) - (key.A in down)]

    def on_text(self, text):
        if self.menu_screen is not None:
            self.menu_screen.type(text)

    def on_text_motion(self, motion):
        if self.menu_screen is not None and motion == key.MOTION_BACKSPACE:
            self.menu_screen.backspace()

    def _select_slot(self, index):
        self.selected_slot = index % HOTBAR_SLOTS
        self.item_name_timer = 2.0

    def on_mouse_scroll(self, x, y, scroll_x, scroll_y):
        if self.menu_screen is not None:
            self.menu_screen.scroll(scroll_y)
        elif self.inventory_ui.open:
            self.inventory_ui.scroll(scroll_y)
        elif scroll_y:
            self._select_slot(self.selected_slot + (1 if scroll_y < 0 else -1))

    def on_mouse_drag(self, x, y, dx, dy, buttons, modifiers):
        # Keep looking around while a button is held (mining).
        self.on_mouse_motion(x, y, dx, dy)

    def on_key_release(self, symbol, modifiers):
        if symbol in self.keys_down:
            self.keys_down.discard(symbol)
            self._update_strafe()
        elif symbol == key.LSHIFT or symbol == key.RSHIFT:
            self.sprinting = False

    def on_resize(self, width, height):
        self.gui.resize(width, height)
        if self.menu_screen is not None:
            self.menu_screen.layout()
        if self.inventory_ui.open:
            self.inventory_ui.build()

    # ------------------------------------------------------------------
    # Inventory and crafting
    # ------------------------------------------------------------------

    def _toggle_inventory(self, craft_size=2, furnace_pos=None):
        if self.inventory_ui.open:
            # Close: return craft grid items and cursor to inventory.
            self._return_craft_items()
            if self.cursor_stack:
                self._give_item_stack(self.cursor_stack)
                self.cursor_stack = None
            self.inventory_ui.open = False
            self.craft_size = 2
            self.craft_grid = [None] * 4
            self.craft_result = None
            self.active_furnace_pos = None
        else:
            self.craft_size = craft_size
            self.craft_grid = [None] * (craft_size * craft_size)
            self.craft_result = None
            self.active_furnace_pos = tuple(furnace_pos) if furnace_pos is not None else None
            self.inventory_ui.open = True
        self._release_controls()
        self.set_exclusive_mouse(not self.inventory_ui.open)
        if self.inventory_ui.open:
            self.inventory_ui.build()

    def _return_craft_items(self):
        for i, stack in enumerate(self.craft_grid):
            if stack:
                self._give_item_stack(stack)
                self.craft_grid[i] = None

    def _inventory_state(self):
        furnace = None
        if self.active_furnace_pos is not None:
            furnace = self.model.get_furnace(self.active_furnace_pos)
        return {
            'mode': self.mode,
            'inventory': self.inventory,
            'craft_grid': self.craft_grid,
            'craft_result': self.craft_result,
            'craft_size': self.craft_size,
            'furnace': furnace,
            'cursor_stack': self.cursor_stack,
            'mouse_pos': self.mouse_pos,
        }

    def _can_stack(self, a, b):
        if not a or not b:
            return False
        if a.get('kind') != b.get('kind') or a.get('id') != b.get('id'):
            return False
        if items.is_tool(a) or items.is_tool(b):
            return False
        return True

    def _stack_add(self, dest, src, amount=None):
        if amount is None:
            amount = src.get('count', 1)
        space = items.max_stack_size(dest) - dest.get('count', 0)
        move = max(0, min(space, amount, src.get('count', 0)))
        dest['count'] = dest.get('count', 0) + move
        src['count'] = src.get('count', 0) - move
        return src.get('count', 0)

    def _inventory_pick(self, payload, button):
        # Furnace slot interaction.
        if isinstance(payload, tuple) and payload and payload[0] == 'furnace':
            slot = payload[1]
            if self.active_furnace_pos is None:
                return
            furnace = self.model.get_furnace(self.active_furnace_pos)
            if slot == 'output':
                out = furnace.get('output')
                if not out:
                    return
                if self.cursor_stack is None:
                    self.cursor_stack = dict(out)
                    furnace['output'] = None
                elif self._can_stack(self.cursor_stack, out):
                    left = self._stack_add(self.cursor_stack, out, out.get('count', 1))
                    if left <= 0:
                        furnace['output'] = None
                self.inventory_ui.build()
                return
            current = furnace.get(slot)
            if button == mouse.LEFT:
                if self.cursor_stack is None:
                    if current:
                        self.cursor_stack = dict(current)
                        furnace[slot] = None
                elif current is None:
                    furnace[slot] = dict(self.cursor_stack)
                    self.cursor_stack = None
                elif self._can_stack(current, self.cursor_stack):
                    self._stack_add(current, self.cursor_stack, self.cursor_stack.get('count', 1))
                    if self.cursor_stack.get('count', 0) <= 0:
                        self.cursor_stack = None
                else:
                    furnace[slot], self.cursor_stack = self.cursor_stack, current
            else:
                if self.cursor_stack is None and current:
                    take = (current.get('count', 1) + 1) // 2
                    self.cursor_stack = items.make_stack(current['id'], take, kind=current.get('kind'))
                    if items.is_tool(current):
                        self.cursor_stack = dict(current)
                        furnace[slot] = None
                    else:
                        current['count'] = current.get('count', 1) - take
                        if current['count'] <= 0:
                            furnace[slot] = None
                elif self.cursor_stack is not None:
                    if current is None:
                        furnace[slot] = items.make_stack(self.cursor_stack['id'], 1, kind=self.cursor_stack.get('kind'))
                        self.cursor_stack['count'] -= 1
                    elif self._can_stack(current, self.cursor_stack) and current.get('count', 0) < items.max_stack_size(current):
                        current['count'] += 1
                        self.cursor_stack['count'] -= 1
                    if self.cursor_stack and self.cursor_stack.get('count', 0) <= 0:
                        self.cursor_stack = None
            self.inventory_ui.build()
            return

        # Creative palette
        if self.is_creative and isinstance(payload, dict):
            if self.cursor_stack is not None:
                # Like Minecraft, clicking the palette again discards the item.
                self.cursor_stack = None
                return
            stack = dict(payload)
            if button == mouse.RIGHT and not items.is_tool(stack):
                stack['count'] = 1
            elif not items.is_tool(stack):
                stack['count'] = 64
            else:
                stack['count'] = 1
                stack['durability'] = items.max_durability(stack)
            self.cursor_stack = stack
            self.inventory_ui.build()
            return

        # Inventory slot
        if isinstance(payload, int):
            idx = payload
            inv = self.inventory
            if idx < 0:
                return
            # Ensure list is big enough for fixed-slot UI.
            while len(inv) <= idx:
                inv.append(None)
            current = inv[idx]
            if button == mouse.LEFT:
                if self.cursor_stack is None:
                    if current:
                        self.cursor_stack = dict(current)
                        inv[idx] = None
                elif current is None:
                    inv[idx] = dict(self.cursor_stack)
                    self.cursor_stack = None
                elif self._can_stack(current, self.cursor_stack):
                    self._stack_add(current, self.cursor_stack, self.cursor_stack.get('count', 1))
                    if self.cursor_stack.get('count', 0) <= 0:
                        self.cursor_stack = None
                else:
                    inv[idx], self.cursor_stack = self.cursor_stack, current
            else:
                if self.cursor_stack is None and current:
                    take = (current.get('count', 1) + 1) // 2
                    self.cursor_stack = items.make_stack(current['id'], take, kind=current.get('kind'))
                    if items.is_tool(current):
                        self.cursor_stack = dict(current)
                        inv[idx] = None
                    else:
                        current['count'] = current.get('count', 1) - take
                        if current['count'] <= 0:
                            inv[idx] = None
                elif self.cursor_stack is not None:
                    if current is None:
                        inv[idx] = items.make_stack(self.cursor_stack['id'], 1, kind=self.cursor_stack.get('kind'))
                        self.cursor_stack['count'] -= 1
                    elif self._can_stack(current, self.cursor_stack) and current.get('count', 0) < items.max_stack_size(current):
                        current['count'] += 1
                        self.cursor_stack['count'] -= 1
                    if self.cursor_stack and self.cursor_stack.get('count', 0) <= 0:
                        self.cursor_stack = None
            # Compact None gaps at end only (keep slot positions stable).
            while inv and inv[-1] is None:
                inv.pop()

    def _inventory_craft_click(self, index, button):
        if index < 0 or index >= len(self.craft_grid):
            return
        current = self.craft_grid[index]
        if button == mouse.LEFT:
            if self.cursor_stack is None:
                if current:
                    self.cursor_stack = dict(current)
                    self.craft_grid[index] = None
            elif current is None:
                self.craft_grid[index] = dict(self.cursor_stack)
                self.cursor_stack = None
            elif self._can_stack(current, self.cursor_stack):
                self._stack_add(current, self.cursor_stack, self.cursor_stack.get('count', 1))
                if self.cursor_stack.get('count', 0) <= 0:
                    self.cursor_stack = None
            else:
                self.craft_grid[index], self.cursor_stack = self.cursor_stack, current
        else:
            if self.cursor_stack is None and current:
                take = (current.get('count', 1) + 1) // 2
                self.cursor_stack = items.make_stack(current['id'], take, kind=current.get('kind'))
                if items.is_tool(current):
                    self.cursor_stack = dict(current)
                    self.craft_grid[index] = None
                else:
                    current['count'] = current.get('count', 1) - take
                    if current['count'] <= 0:
                        self.craft_grid[index] = None
            elif self.cursor_stack is not None:
                if current is None:
                    self.craft_grid[index] = items.make_stack(self.cursor_stack['id'], 1, kind=self.cursor_stack.get('kind'))
                    self.cursor_stack['count'] -= 1
                elif self._can_stack(current, self.cursor_stack) and current.get('count', 0) < items.max_stack_size(current):
                    current['count'] += 1
                    self.cursor_stack['count'] -= 1
                if self.cursor_stack and self.cursor_stack.get('count', 0) <= 0:
                    self.cursor_stack = None
        self._update_craft_result()
        self.inventory_ui.build()

    def _inventory_take_craft(self, button):
        result = self.craft_result
        if result is None:
            return
        if self.cursor_stack is None:
            pass
        elif not self._can_stack(self.cursor_stack, result):
            return
        elif self.cursor_stack.get('count', 0) + result.get('count', 1) > items.max_stack_size(self.cursor_stack):
            return
        # Consume one from each craft cell.
        for i in range(len(self.craft_grid)):
            cell = self.craft_grid[i]
            if cell is None:
                continue
            cell['count'] = cell.get('count', 1) - 1
            if cell['count'] <= 0:
                self.craft_grid[i] = None
        if self.cursor_stack is None:
            self.cursor_stack = dict(result)
        else:
            self.cursor_stack['count'] = self.cursor_stack.get('count', 0) + result.get('count', 1)
        self._update_craft_result()
        self.inventory_ui.build()

    def _update_craft_result(self):
        self.craft_result = self._craft_recipe(self.craft_grid)

    def _furnace_fuel_time(self, stack):
        if not stack:
            return 0.0
        if stack.get('kind') == items.KIND_BLOCK:
            bid = stack['id']
            if bid == blocks.OAK_LOG:
                return 15.0
            if bid == blocks.OAK_PLANKS:
                return 15.0
            if bid == blocks.COAL_ORE:
                return 80.0
            if bid == blocks.CRAFTING_TABLE:
                return 15.0
        if stack.get('kind') == 'item' and stack.get('id') == items.COAL:
            return 80.0
        return 0.0

    def _furnace_smelt_result(self, stack):
        if not stack:
            return None
        if stack.get('kind') == items.KIND_BLOCK:
            bid = stack['id']
            if bid == blocks.COBBLESTONE:
                return items.make_stack(blocks.STONE, 1)
            if bid == blocks.SAND:
                return items.make_stack(blocks.GLASS, 1)
            if bid == blocks.IRON_ORE:
                return items.make_stack(items.IRON_INGOT, 1, kind='item')
            if bid == blocks.GOLD_ORE:
                return items.make_stack(items.GOLD_INGOT, 1, kind='item')
            if bid == blocks.CLAY:
                return items.make_stack(blocks.BRICK, 1)
            if bid == items.RAW_PORKCHOP:
                return items.make_stack(items.COOKED_PORKCHOP, 1, kind='item')
        if stack.get('kind') == 'item':
            iid = stack['id']
            if iid == items.RAW_PORKCHOP:
                return items.make_stack(items.COOKED_PORKCHOP, 1, kind='item')
        return None

    def _tick_furnaces(self, dt):
        for pos, state in list(self.model.furnaces.items()):
            inp = state.get('input')
            fuel = state.get('fuel')
            out = state.get('output')
            result = self._furnace_smelt_result(inp)
            if result is None:
                state['cook'] = 0.0
            # consume fuel if burning needed
            if state.get('burn', 0.0) <= 0 and result is not None:
                # can output?
                can_output = (out is None) or (out.get('kind') == result.get('kind') and out.get('id') == result.get('id') and out.get('count', 0) < 64)
                if can_output and self._furnace_fuel_time(fuel) > 0:
                    state['burn_max'] = self._furnace_fuel_time(fuel)
                    state['burn'] = state['burn_max']
                    fuel['count'] = fuel.get('count', 1) - 1
                    if fuel['count'] <= 0:
                        state['fuel'] = None
            if state.get('burn', 0.0) > 0:
                state['burn'] = max(0.0, state.get('burn', 0.0) - dt)
                if result is not None:
                    can_output = (out is None) or (out.get('kind') == result.get('kind') and out.get('id') == result.get('id') and out.get('count', 0) < 64)
                    if can_output:
                        state['cook'] = state.get('cook', 0.0) + dt
                        if state['cook'] >= 10.0:
                            # smelt one
                            inp['count'] = inp.get('count', 1) - 1
                            if inp['count'] <= 0:
                                state['input'] = None
                            if out is None:
                                state['output'] = dict(result)
                            else:
                                out['count'] = out.get('count', 0) + result.get('count', 1)
                            state['cook'] = 0.0
                    else:
                        state['cook'] = 0.0
            else:
                # no burn, cool down slowly
                state['cook'] = max(0.0, state.get('cook', 0.0) - dt * 0.5)

    # ------------------------------------------------------------------
    # Minimal hostile mobs (F7)
    # ------------------------------------------------------------------

    def _is_dark_enough_to_spawn(self):
        # Spawn when night-ish. Torches raise local light.
        daylight = max(0.0, math.cos((self.time_of_day - 0.25) * math.pi * 2.0))
        return daylight < 0.2

    def _local_light_at(self, pos):
        x, y, z = (int(round(v)) for v in pos)
        light = 0
        for dx in range(-7, 8):
            for dy in range(-4, 5):
                for dz in range(-7, 8):
                    bid = self.model.world.get((x + dx, y + dy, z + dz))
                    if bid is None:
                        continue
                    lum = blocks.luminous(bid)
                    if lum > 0:
                        # rough distance attenuation
                        dist = abs(dx) + abs(dy) + abs(dz)
                        light = max(light, max(0, lum - dist // 2))
        return light

    def _find_spawn_position(self):
        px, py, pz = self.position
        for _ in range(20):
            x = int(round(px)) + random.randint(-12, 12)
            z = int(round(pz)) + random.randint(-12, 12)
            # find surface
            y = None
            for yy in range(120, 0, -1):
                bid = self.model.world.get((x, yy, z))
                if bid is not None and blocks.is_solid(bid):
                    y = yy + 1
                    break
            if y is None:
                continue
            if abs(y - py) > 8:
                continue
            spawn = (float(x) + 0.5, float(y), float(z) + 0.5)
            dist = math.sqrt((spawn[0]-px)**2 + (spawn[2]-pz)**2)
            if 4 <= dist <= 16 and self._local_light_at(spawn) < 7:
                return spawn
        return None

    def _spawn_mob(self, pos):
        kind = random.choice(['zombie', 'skeleton'])
        hp = 20 if kind == 'zombie' else 16
        speed = 1.3 if kind == 'zombie' else 1.1
        damage = 2 if kind == 'zombie' else 3
        self.hostile_mobs.append({
            'kind': kind,
            'pos': list(pos),
            'vel_y': 0.0,
            'yaw': 0.0,
            'health': hp,
            'speed': speed,
            'damage': damage,
            'attack_cooldown': 0.0,
        })

    def _mob_collide(self, pos, vel_y, dt):
        x, y, z = pos
        # gravity
        vel_y -= 20.0 * dt
        vel_y = max(vel_y, -50)
        y += vel_y * dt
        # ground collision
        bx, bz = int(math.floor(x)), int(math.floor(z))
        by = int(math.floor(y - 0.01))
        ground = None
        for yy in range(by, by - 3, -1):
            bid = self.model.world.get((bx, yy, bz))
            if bid is not None and blocks.is_solid(bid):
                ground = yy + 1
                break
        if ground is not None and y < ground:
            y = ground
            vel_y = 0.0
        # simple wall collision
        for ox, oz in ((0.3,0),( -0.3,0),(0,0.3),(0,-0.3)):
            ix = int(math.floor(x + ox))
            iz = int(math.floor(z + oz))
            iy = int(math.floor(y))
            bid = self.model.world.get((ix, iy, iz))
            bid2 = self.model.world.get((ix, iy + 1, iz))
            if (bid is not None and blocks.is_solid(bid)) or (bid2 is not None and blocks.is_solid(bid2)):
                if abs(ox) > abs(oz):
                    x = math.floor(x + ox) - ox + (0.01 if ox > 0 else -0.01)
                else:
                    z = math.floor(z + oz) - oz + (0.01 if oz > 0 else -0.01)
        return [x, y, z], vel_y

    def _tick_mobs(self, dt):
        if not self.is_survival or self.is_creative:
            return
        self.spawn_timer += dt
        if self.spawn_timer >= 12.0:
            self.spawn_timer = 0.0
            if self._is_dark_enough_to_spawn() and len(self.hostile_mobs) < 6:
                pos = self._find_spawn_position()
                if pos:
                    self._spawn_mob(pos)
        # Move and attack.
        px, py, pz = self.position
        for mob in list(self.hostile_mobs):
            # burn in bright light
            if self._local_light_at(mob['pos']) >= 12 and self._is_dark_enough_to_spawn() is False:
                mob['health'] -= dt * 2
                if mob['health'] <= 0:
                    self.hostile_mobs.remove(mob)
                    continue
            dx = px - mob['pos'][0]
            dz = pz - mob['pos'][2]
            dist = math.sqrt(dx*dx + dz*dz)
            if 0.1 < dist < 24:
                step = mob.get('speed', 1.3) * dt
                mob['pos'][0] += (dx / dist) * step
                mob['pos'][2] += (dz / dist) * step
                mob['yaw'] = math.degrees(math.atan2(dx, dz))
            # physics
            mob['pos'], mob['vel_y'] = self._mob_collide(mob['pos'], mob.get('vel_y', 0.0), dt)
            mob['attack_cooldown'] = max(0.0, mob['attack_cooldown'] - dt)
            if dist < 1.5 and mob['attack_cooldown'] <= 0:
                mob['attack_cooldown'] = 1.0
                self._apply_damage(mob.get('damage', 2))

    def _draw_mobs(self):
        if not self.hostile_mobs:
            return
        from pyglet.gl import GL_QUADS, glBegin, glEnd, glColor3f, glVertex3f
        for mob in self.hostile_mobs:
            x, y, z = mob['pos']
            kind = mob.get('kind', 'zombie')
            w = 0.35
            h = 1.8 if kind == 'zombie' else 1.7
            if kind == 'skeleton':
                body = (0.75, 0.75, 0.75)
                head = (0.9, 0.9, 0.9)
            else:
                body = (0.2, 0.45, 0.2)
                head = (0.35, 0.2, 0.2)
            # body
            glColor3f(*body)
            glBegin(GL_QUADS)
            # front/back
            glVertex3f(x - w, y, z - w); glVertex3f(x + w, y, z - w)
            glVertex3f(x + w, y + h*0.7, z - w); glVertex3f(x - w, y + h*0.7, z - w)
            glVertex3f(x - w, y, z + w); glVertex3f(x + w, y, z + w)
            glVertex3f(x + w, y + h*0.7, z + w); glVertex3f(x - w, y + h*0.7, z + w)
            # sides
            glVertex3f(x - w, y, z - w); glVertex3f(x - w, y, z + w)
            glVertex3f(x - w, y + h*0.7, z + w); glVertex3f(x - w, y + h*0.7, z - w)
            glVertex3f(x + w, y, z - w); glVertex3f(x + w, y, z + w)
            glVertex3f(x + w, y + h*0.7, z + w); glVertex3f(x + w, y + h*0.7, z - w)
            glEnd()
            # head
            hs = 0.25
            hy0 = y + h*0.7
            hy1 = y + h
            glColor3f(*head)
            glBegin(GL_QUADS)
            glVertex3f(x - hs, hy0, z - hs); glVertex3f(x + hs, hy0, z - hs)
            glVertex3f(x + hs, hy1, z - hs); glVertex3f(x - hs, hy1, z - hs)
            glVertex3f(x - hs, hy0, z + hs); glVertex3f(x + hs, hy0, z + hs)
            glVertex3f(x + hs, hy1, z + hs); glVertex3f(x - hs, hy1, z + hs)
            glVertex3f(x - hs, hy0, z - hs); glVertex3f(x - hs, hy0, z + hs)
            glVertex3f(x - hs, hy1, z + hs); glVertex3f(x - hs, hy1, z - hs)
            glVertex3f(x + hs, hy0, z - hs); glVertex3f(x + hs, hy0, z + hs)
            glVertex3f(x + hs, hy1, z + hs); glVertex3f(x + hs, hy1, z - hs)
            glEnd()

    def _craft_recipe(self, grid):
        # Normalize 2x2 to 3x3 for matching.
        if len(grid) == 4:
            g = [None] * 9
            g[0], g[1], g[3], g[4] = grid[0], grid[1], grid[2], grid[3]
            grid = g

        def is_empty(indices):
            return all(grid[i] is None for i in indices)

        def at(i, kind, item_id):
            s = grid[i]
            return bool(s) and s.get('kind') == kind and s.get('id') == item_id

        B = items.KIND_BLOCK
        I = 'item'  # simple item kind

        # Log -> 4 planks (any single log)
        log_ids = {blocks.OAK_LOG}
        for i in range(9):
            if grid[i] and grid[i].get('kind') == B and grid[i].get('id') in log_ids:
                if sum(1 for s in grid if s) == 1:
                    return items.make_stack(blocks.OAK_PLANKS, 4)

        # 1 plank -> nothing, but 2 planks vertical -> 4 sticks
        for col in range(3):
            top = col
            mid = col + 3
            rest = [i for i in range(9) if i not in (top, mid)]
            if at(top, B, blocks.OAK_PLANKS) and at(mid, B, blocks.OAK_PLANKS) and is_empty(rest):
                return items.make_stack(items.STICK, 4)

        # 2x2 planks -> crafting table
        for r in (0, 1):
            for c in (0, 1):
                idxs = [r*3+c, r*3+c+1, (r+1)*3+c, (r+1)*3+c+1]
                rest = [i for i in range(9) if i not in idxs]
                if all(at(i, B, blocks.OAK_PLANKS) for i in idxs) and is_empty(rest):
                    return items.make_stack(blocks.CRAFTING_TABLE, 1)

        # Tool recipes (3x3)
        def match_tool(material_block, material_item_kind, result_id):
            # pickaxe
            pick = [0,1,2,4,7]
            if all((at(i, B, material_block) if i in (0,1,2) else at(i, material_item_kind, items.STICK)) for i in pick) and is_empty([i for i in range(9) if i not in pick]):
                return result_id == 'pickaxe'
            return False

        # Define material mappings.
        mats = [
            (B, blocks.OAK_PLANKS, 'wood'),
            (B, blocks.COBBLESTONE, 'stone'),
            (B, blocks.IRON_BLOCK, None), # not used
        ]
        # Simpler explicit patterns.
        patterns = [
            # Pickaxes
            ((0,1,2,4,7), (B, blocks.OAK_PLANKS, B, blocks.OAK_PLANKS, B, blocks.OAK_PLANKS, I, items.STICK, I, items.STICK), items.make_stack(items.WOODEN_PICKAXE, 1)),
            ((0,1,2,4,7), (B, blocks.COBBLESTONE, B, blocks.COBBLESTONE, B, blocks.COBBLESTONE, I, items.STICK, I, items.STICK), items.make_stack(items.STONE_PICKAXE, 1)),
            ((0,1,2,4,7), (I, items.IRON_INGOT, I, items.IRON_INGOT, I, items.IRON_INGOT, I, items.STICK, I, items.STICK), items.make_stack(items.IRON_PICKAXE, 1)),
            ((0,1,2,4,7), (I, items.DIAMOND, I, items.DIAMOND, I, items.DIAMOND, I, items.STICK, I, items.STICK), items.make_stack(items.DIAMOND_PICKAXE, 1)),
            # Axes
            ((0,1,3,4,7), (B, blocks.OAK_PLANKS, B, blocks.OAK_PLANKS, B, blocks.OAK_PLANKS, B, blocks.OAK_PLANKS, I, items.STICK, I, items.STICK), items.make_stack(items.WOODEN_AXE, 1)),
            ((0,1,3,4,7), (B, blocks.COBBLESTONE, B, blocks.COBBLESTONE, B, blocks.COBBLESTONE, B, blocks.COBBLESTONE, I, items.STICK, I, items.STICK), items.make_stack(items.STONE_AXE, 1)),
            ((0,1,3,4,7), (I, items.IRON_INGOT, I, items.IRON_INGOT, I, items.IRON_INGOT, I, items.IRON_INGOT, I, items.STICK, I, items.STICK), items.make_stack(items.IRON_AXE, 1)),
            # Shovels
            ((1,4,7), (B, blocks.OAK_PLANKS, I, items.STICK, I, items.STICK), items.make_stack(items.WOODEN_SHOVEL, 1)),
            ((1,4,7), (B, blocks.COBBLESTONE, I, items.STICK, I, items.STICK), items.make_stack(items.STONE_SHOVEL, 1)),
            # Swords
            ((1,4,7), (B, blocks.OAK_PLANKS, B, blocks.OAK_PLANKS, I, items.STICK), items.make_stack(items.WOODEN_SWORD, 1)),
            ((1,4,7), (B, blocks.COBBLESTONE, B, blocks.COBBLESTONE, I, items.STICK), items.make_stack(items.STONE_SWORD, 1)),
            ((1,4,7), (I, items.IRON_INGOT, I, items.IRON_INGOT, I, items.STICK), items.make_stack(items.IRON_SWORD, 1)),
            # Ingots -> blocks (3x3 row)
            ((0,1,2), (I, items.IRON_INGOT, I, items.IRON_INGOT, I, items.IRON_INGOT), items.make_stack(blocks.IRON_BLOCK, 1)),
            ((0,1,2), (I, items.GOLD_INGOT, I, items.GOLD_INGOT, I, items.GOLD_INGOT), items.make_stack(blocks.GOLD_BLOCK, 1)),
            ((0,1,2), (I, items.DIAMOND, I, items.DIAMOND, I, items.DIAMOND), items.make_stack(blocks.DIAMOND_BLOCK, 1)),
            # Furnace
            ((0,1,2,3,5,6,7,8), tuple([B, blocks.COBBLESTONE] * 8), items.make_stack(blocks.FURNACE, 1)),
        ]

        for idxs, spec, result in patterns:
            rest = [i for i in range(9) if i not in idxs]
            if not is_empty(rest):
                continue
            ok = True
            # spec is flat pairs (kind,id, kind,id, ...)
            pairs = list(zip(spec[0::2], spec[1::2]))
            if len(pairs) != len(idxs):
                continue
            for idx, (kind, item_id) in zip(idxs, pairs):
                if not at(idx, kind, item_id):
                    ok = False
                    break
            if ok:
                return result

        # 2x2 sand -> sandstone
        for r in (0, 1):
            for c in (0, 1):
                idxs = [r*3+c, r*3+c+1, (r+1)*3+c, (r+1)*3+c+1]
                rest = [i for i in range(9) if i not in idxs]
                if all(at(i, B, blocks.SAND) for i in idxs) and is_empty(rest):
                    return items.make_stack(blocks.SANDSTONE, 1)

        # 2x2 cobble -> stone bricks placeholder (brick block)
        for r in (0, 1):
            for c in (0, 1):
                idxs = [r*3+c, r*3+c+1, (r+1)*3+c, (r+1)*3+c+1]
                rest = [i for i in range(9) if i not in idxs]
                if all(at(i, B, blocks.BRICK) for i in idxs) and is_empty(rest):
                    return items.make_stack(blocks.BRICK, 4)

        # Torch: coal above stick
        if at(4, I, items.COAL) and at(7, I, items.STICK) and is_empty([i for i in range(9) if i not in (4, 7)]):
            return items.make_stack(blocks.TORCH, 4)

        return None

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------

    def on_draw(self):
        self.clear()
        if self.model is not None:
            self._draw_game()
        self.gui.begin()
        if self.model is not None and self.menu_screen is None:
            self._draw_hud()
            if self.inventory_ui.open:
                self.inventory_ui.draw(*self.gui.to_gui(*self.mouse_pos))
        if self.menu_screen is not None:
            self.menu_screen.draw(*self.gui.to_gui(*self.mouse_pos))
        self.gui.end()

    def _draw_game(self):
        bob_amount = self.bob_amount if self.options['view_bobbing'] else 0.0
        renderer.set_3d(
            self.width,
            self.height,
            self.rotation,
            self.position,
            pad=self.render_distance,
            bob_amount=bob_amount,
            bob_phase=self.bob_phase,
            menu_open=self.menu_screen is not None,
        )
        renderer.draw_world(self.model)
        if self.is_survival:
            self._draw_mobs()
            self._draw_dropped_items()
        renderer.draw_translucent(self.model)

        vector = self.get_sight_vector()
        focused, _ = self.model.hit_test(self.position, vector)
        if self.menu_screen is None:
            renderer.draw_block_outline(focused)
        if self.mining_pos is not None and self.mining_progress > 0:
            crack = self._crack_texture()
            if crack is not None:
                renderer.draw_breaking(self.mining_pos, crack)
        if self.menu_screen is None:
            held = self.held_stack
            held_kind = None
            if items.is_placeable_block(held):
                held_kind = 'block'
            elif items.is_tool(held):
                held_kind = 'tool'
            renderer.draw_hand(bob_amount, self.bob_phase, held_kind=held_kind)

    def _crack_texture(self):
        """Return the crack texture for the current mining progress, or None."""
        stage = min(9, int(self.mining_progress * 10))
        return self.gui.texture('block/destroy_stage_%d' % stage)

    def _draw_hud(self):
        held = self.held_stack
        self.hud.draw(
            self.inventory,
            self.selected_slot,
            health=self.health if self.is_survival else None,
            hunger=self.hunger if self.is_survival else None,
            item_name=items.stack_name(held) if held and self.item_name_timer > 0 else None,
        )
        if self.mining_pos is not None and self._crack_texture() is None:
            self.hud.draw_mining_bar(self.mining_progress)
        if self.show_debug:
            self.hud.draw_debug(self._debug_lines())
        if self.save_error:
            self.hud.draw_warning('Save failed: %s' % self.save_error)

    def _debug_lines(self):
        x, y, z = self.position
        total_minutes = int((self.time_of_day % 1.0) * 24 * 60)
        return [
            'PyCraft (%d fps)' % pyglet.clock.get_fps(),
            'x: %.2f  y: %.2f  z: %.2f' % (x, y, z),
            'Time: %02d:%02d' % ((6 + total_minutes // 60) % 24, total_minutes % 60),
            'Mode: %s' % self.mode.title(),
            'Seed: %s' % self.seed,
            'Blocks: %d/%d' % (len(self.model._shown), len(self.model.world)),
        ]
