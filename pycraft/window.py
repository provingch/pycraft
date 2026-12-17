"""Game window: input, player movement and orchestration."""

import math
import random
import sys

import pyglet
from pyglet.graphics import TextureGroup
from pyglet.window import key, mouse

from . import assets, blocks, entities, items, physics, placement, recipes, renderer, shader, shapes, sky, storage
from .config import (
    CHEST_SLOTS,
    DAY_LENGTH_SECONDS,
    FACES,
    FLYING_SPEED,
    GRAVITY,
    INVENTORY_SLOTS,
    JUMP_SPEED,
    MODE_CREATIVE,
    MODE_SURVIVAL,
    EYE_OFFSET,
    PLAYER_FEET,
    PLAYER_HALF_WIDTH,
    PLAYER_HEAD,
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
from .generator import GENERATOR
from .model import Model
from .terrain import has_cave_entrance, set_seed, terrain_height
from .utils import normalize, sectorize, xrange

# Mouse sensitivity choices, in percent.
SENSITIVITIES = [100, 125, 150, 200, 50, 75]

# Render distance of the world behind the title screen.
PANORAMA_RADIUS = 2

MOB_HALF_WIDTH = 0.3
MOB_HEIGHT = 1.8

# Blocks per second on a ladder.
CLIMBING_SPEED = 3.0

# Falling asleep and waking up take a moment, with the screen dark in between.
SLEEP_SECONDS = 2.0
WAKE_SECONDS = 0.5
MORNING = 0.02

# Chunks around the player loaded before the game starts.
START_DISTANCE = 3
# Seconds per tick spent loading chunks while playing and on the title screen.
CHUNK_BUDGET = 0.005
TITLE_BUDGET = 0.012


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
            on_click=self._inventory_click,
        )

        # Small world rotating behind the title screen.
        self.panorama = None
        self.panorama_ready = False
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
        self.on_ground = False
        # How far the eyes still are below their place after climbing a step.
        self.step_offset = 0.0
        self.sector = None
        # Render distance the fog is set for.
        self.fog_distance = None
        self.dy = 0

        # Survival stats.
        self.health = self.max_health
        self.hunger = self.max_hunger
        self.fall_start_y = None
        self.hurt_cooldown = 0.0
        self.attack_cooldown = 0.0
        self.regen_timer = 0.0
        self.starve_timer = 0.0
        self.hostile_mobs = []
        self.spawn_timer = 0.0
        self.dropped_items = []
        # Sand and gravel in the air: cell center, block ID and speed.
        self.falling_blocks = []
        # Head of the bed to respawn at.
        self.bed = None
        # Seconds since the player lay down, or None if awake.
        self.sleeping = None
        self.message, self.message_timer = '', 0.0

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
        # Cells of the open chest.
        self.active_chest = None
        self.cursor_stack = None

        # Mining state (survival).
        self.mining_pos = None
        self.mining_progress = 0.0
        self.mining_target_hardness = 0.0

        self.bob_phase = 0.0
        self.bob_amount = 0.0
        self.sprinting = False
        # Arm swing progress, from 1 (just started) down to 0.
        self.swing = 0.0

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
        if self.panorama is not None:
            self.panorama.close()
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
                           deltas=save_data.get('deltas') if save_data else None,
                           # Saves from before biomes do not store a version.
                           generator=save_data.get('generator', 1) if save_data else GENERATOR)
        if save_data:
            self.world_name = save_data.get('name') or self.world_name
            self.model.furnaces = save_data['furnaces']
            self.model.chests = save_data['chests']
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
                if height > SEA_LEVEL and not (self.model.generator >= 3 and has_cave_entrance(x, z)):
                    return (x, height + 3, z)
        return (0, SEA_LEVEL + 3, 0)

    def quit_to_title(self):
        self._save_then(self._leave_world)

    def _leave_world(self):
        self.model.close()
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
            self.panorama = Model(texture_group=self.texture_group)
            self.panorama_position = (0, max(SEA_LEVEL, terrain_height(0, 0)) + 14, 0)
            self.panorama_angle = random.uniform(0, 360)
        self.panorama_ready = self.panorama.load_around((0, 0, 0), PANORAMA_RADIUS, TITLE_BUDGET)
        self.panorama_angle = (self.panorama_angle + dt * 4) % 360

    def draw_panorama(self):
        """Draw the title world. Return False while it is not ready."""
        if self.panorama is None or not self.panorama_ready:
            return False
        self.gui.end()
        renderer.apply_sky_for_time(0.25)
        renderer.apply_fog_for_render_distance(PANORAMA_RADIUS)
        self.clear()
        renderer.set_3d(self.width, self.height, (self.panorama_angle, -18),
                        self.panorama_position, pad=PANORAMA_RADIUS)
        renderer.draw_world(self.panorama, 1.0, self.panorama_position, PANORAMA_RADIUS)
        renderer.draw_translucent(self.panorama, 1.0)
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
            "bed": self.bed,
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
        bed = player.get("bed")
        if isinstance(bed, list) and len(bed) == 3:
            self.bed = tuple(int(v) for v in bed)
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
        # Blocks in the air are not saved: let them land first.
        while self.falling_blocks or self.model.disturbed:
            self._tick_falling(0.1)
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
        sector = self._current_sector()
        if self.sector is None:
            # Entering a world: have the surroundings ready before playing.
            self.model.load_around(sector, min(START_DISTANCE, self.render_distance))
        # The ground under the player can never wait.
        self.model.load_chunk((sector[0], sector[2]))
        self.model.load_around(sector, self.render_distance, CHUNK_BUDGET)
        if self.sector is None or self.fog_distance != self.render_distance:
            self.fog_distance = self.render_distance
            renderer.apply_fog_for_render_distance(self.render_distance)
        self.model.update_meshes()
        self.sector = sector

        m = 8
        dt = min(dt, 0.2)
        self.time_of_day = (self.time_of_day + dt / DAY_LENGTH_SECONDS) % 1.0
        self._tick_sleep(dt)
        self.message_timer = max(0.0, self.message_timer - dt)
        renderer.apply_sky_for_time(self.time_of_day)
        moving = any(self.strafe) and self.sleeping is None
        x, _, z = self.position
        if self.sleeping is None:
            for _ in xrange(m):
                self._update(dt / m)
        self._update_bob(math.hypot(self.position[0] - x, self.position[2] - z), dt)

        self.item_name_timer = max(0.0, self.item_name_timer - dt)
        self.swing = max(0.0, self.swing - dt * 4)
        self._tick_mining(dt)
        if self.mining_pos is not None and self.swing <= 0:
            self.swing = 1.0
        self._tick_furnaces(dt)
        self._tick_falling(dt)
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
            if self.hunger > 0:
                self.starve_timer = 0.0
            if self.hunger <= 0:
                # Starve slowly and stop at half a heart, as on normal difficulty.
                self.regen_timer = 0.0
                self.starve_timer += dt
                if self.starve_timer >= 4.0:
                    self.starve_timer = 0.0
                    if self.health > 1:
                        self._apply_damage(1, ignore_cooldown=True)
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

    def _update_bob(self, distance, dt):
        """Advance view bobbing by the distance walked on the ground."""
        if dt <= 0:
            return
        walking = self.dy == 0 and not self.flying
        target = min(1.0, distance / dt / 4.0) if walking else 0.0
        self.bob_amount += (target - self.bob_amount) * min(1.0, dt * 8)
        if walking:
            # Cap the rate so sprinting does not shake the view.
            self.bob_phase += min(distance, 6.0 * dt) * 0.6 * math.pi

    @property
    def eye_position(self):
        x, y, z = self.position
        return x, y + EYE_OFFSET - self.step_offset, z

    def _current_sector(self):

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
            x, y, z = self.position
            climbing = self.model.world.get(normalize((x, y - PLAYER_FEET + 0.01, z))) == blocks.LADDER
            if climbing:
                self.dy = max(self.dy, -CLIMBING_SPEED)
                self.fall_start_y = None
            dy += self.dy * dt
        else:
            climbing = False
            self.dy = 0

        x, y, z = self.position
        before_y = y
        moved, wall, landed, climbed = physics.walk(
            self.model.world, *self._body(), (dx, dy, dz), self.on_ground)
        self.position = (x + moved[0], y + moved[1], z + moved[2])
        self.on_ground = landed
        if climbing and wall:
            # Walking into a ladder climbs it.
            self.dy = CLIMBING_SPEED
        elif landed or moved[1] < dy:
            self.dy = 0
        # The eyes climb steps smoothly.
        self.step_offset = max(0.0, (self.step_offset + climbed) * (1 - min(1.0, dt * 14)))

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
        self.sleeping = None
        if self.health <= 0:
            self._respawn()

    def _respawn(self):
        self.health = self.max_health
        self.hunger = self.max_hunger
        self.dy = 0
        self.hurt_cooldown = 0.0
        self.attack_cooldown = 0.0
        self.regen_timer = 0.0
        self.starve_timer = 0.0
        self.sleeping = None
        self.position = self._bed_spawn_point() or self._spawn_point()
        self.fall_start_y = None
        self.hostile_mobs.clear()
        self.dropped_items.clear()

    # ------------------------------------------------------------------
    # Beds
    # ------------------------------------------------------------------

    def _show_message(self, text):
        self.message, self.message_timer = text, 3.0

    def _lie_down(self, position):
        """Sleep in the bed at ``position`` if the night and the monsters allow it."""
        if not self._is_dark_enough_to_spawn():
            self._show_message('You can only sleep at night')
            return
        for mob in self.hostile_mobs:
            dx, dy, dz = [abs(a - b) for a, b in zip(mob['pos'], position)]
            if dx <= 8 and dy <= 5 and dz <= 8:
                self._show_message('You may not rest now, there are monsters nearby')
                return
        block_id, meta = self.model.world.state(position)
        self.bed = position if meta & shapes.HEAD else placement.other_half(position, block_id, meta)
        self.sleeping = 0.0
        self.mining_pos = None
        self.mining_progress = 0.0
        self.sprinting = False

    def _tick_sleep(self, dt):
        if self.sleeping is None:
            return
        before = self.sleeping
        self.sleeping += dt
        if before < SLEEP_SECONDS <= self.sleeping:
            self.time_of_day = MORNING
        elif self.sleeping >= SLEEP_SECONDS + WAKE_SECONDS:
            self.sleeping = None

    def _bed_spawn_point(self):
        """Return a place to stand next to the player's bed, or None."""
        if self.bed is None:
            return None
        world, (x, y, z) = self.model.world, self.bed
        for cx in (x - 2 >> 4, x + 2 >> 4):
            for cz in (z - 2 >> 4, z + 2 >> 4):
                self.model.load_chunk((cx, cz))
        block_id, meta = world.state(self.bed)
        if block_id == blocks.RED_BED:
            foot = placement.other_half(self.bed, block_id, meta)
            around = [(cx + dx, y, cz + dz) for cx, _, cz in (foot, self.bed)
                      for dx in (-1, 0, 1) for dz in (-1, 0, 1)]
            # Next to the bed, or else on top of it.
            beside = [cell for cell in around if cell not in (foot, self.bed)
                      and shapes.collision_at(world, (cell[0], y - 1, cell[2]))]
            for cell in beside + [foot, self.bed]:
                height = 9 / 16.0 if cell in (foot, self.bed) else 0.0
                spot = (cell[0], y - 0.5 + height + PLAYER_FEET, cell[2])
                body = physics.body(spot, PLAYER_HALF_WIDTH, PLAYER_FEET, PLAYER_HEAD)
                if physics.is_free(world, *body) and not blocks.is_liquid(world.get(cell)):
                    return spot
        self.bed = None
        self._show_message('Your home bed was missing or obstructed')
        return None

    def _body(self):
        """Return the corners of the space the player takes up."""
        return physics.body(self.position, PLAYER_HALF_WIDTH, PLAYER_FEET, PLAYER_HEAD)

    # ------------------------------------------------------------------
    # Input
    # ------------------------------------------------------------------

    def _hit_mob(self, max_distance=4.0):
        if not self.hostile_mobs:
            return None
        dx, dy, dz = self.get_sight_vector()
        ex, ey, ez = self.eye_position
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
            base = {"wood": 4, "stone": 5, "iron": 6, "diamond": 7, "gold": 4}.get(mat, 2)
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
        pushed = physics.move(
            self.model.world, *physics.body(mob['pos'], MOB_HALF_WIDTH, 0.0, MOB_HEIGHT),
            (dx / dist * 0.4, 0, dz / dist * 0.4))
        mob['pos'] = [p + d for p, d in zip(mob['pos'], pushed)]
        if mob['health'] <= 0:
            try:
                self.hostile_mobs.remove(mob)
            except ValueError:
                pass
            drop = items.make_stack(items.ROTTEN_FLESH, random.randint(1, 2))
            if mob.get('kind') == 'skeleton':
                drop = items.make_stack(random.choice((items.BONE, items.ARROW)), random.randint(1, 2))
            self._spawn_dropped_item((mob['pos'][0], mob['pos'][1] + 0.5, mob['pos'][2]), drop)

    def on_mouse_press(self, x, y, button, modifiers):
        if self.menu_screen is not None:
            self.menu_screen.click(*self.gui.to_gui(x, y), button)
            return
        if self.inventory_ui.open:
            self.inventory_ui.handle_click(*self.gui.to_gui(x, y), button)
            return

        if self.sleeping is not None:
            return

        self.mouse_buttons.add(button)

        if not self.exclusive:
            self.set_exclusive_mouse(True)
            return

        self.swing = 1.0
        vector = self.get_sight_vector()
        block, previous = self.model.hit_test(self.eye_position, vector)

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
                if target == blocks.CHEST:
                    cells = placement.chest_cells(self.model.world, block)
                    above = [self.model.world.get((cx, cy + 1, cz)) for cx, cy, cz in cells]
                    if not any(bid is not None and blocks.is_opaque(bid) for bid in above):
                        self._toggle_inventory(chest=cells)
                    return
                if target == blocks.RED_BED:
                    self._lie_down(block)
                    return
                if placement.toggle(self.model, block, self._facing()):
                    return
            # Eat food.
            if self._try_eat():
                return
            self._try_place(block, previous)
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
            if stack['id'] == items.MUSHROOM_STEW:
                self._give_item_stack(items.make_stack(items.BOWL, 1))
        else:
            # creative: just show effect
            self.hunger = min(self.max_hunger, self.hunger + food)
        return True

    def _try_place(self, target, previous):
        stack = self.held_stack
        if not items.is_placeable_block(stack):
            return
        world = self.model.world
        cells = placement.plan(world, stack['id'], target, previous, self._facing())
        if cells is None:
            return
        low, high = self._body()
        for (x, y, z), block_id, meta in cells:
            for box in shapes.collision(block_id, meta):
                corners = [c - 0.5 + b for c, b in zip((x, y, z) * 2, box)]
                if all(high[a] > corners[a] + 1e-6 and low[a] < corners[a + 3] - 1e-6 for a in range(3)):
                    # Don't place inside the player.
                    return
        for position, block_id, meta in cells:
            self.model.add_block(position, block_id, meta)
        if self.is_survival:
            stack['count'] -= 1
            if stack['count'] <= 0:
                self._use_up_held()

    def _facing(self):
        """Return the direction the player looks at, as numbered in ``shapes``."""
        return int(round(self.rotation[0] / 90.0)) % 4

    def _break_block(self, position):
        block_id = self.model.world.get(position)
        if block_id is None or not blocks.is_breakable(block_id):
            return
        self._remove_block(position, harvest=True)
        if self.is_survival:
            held = self.held_stack
            if items.is_tool(held):
                broke = items.damage_tool(held, 1)
                if broke:
                    self._use_up_held()

    def _remove_block(self, position, harvest):
        """Remove a block and whatever it was holding up, dropping their items."""
        block_id, meta = self.model.world.state(position)
        for stack in self.model.contents(position):
            self._drop_in_world(position, stack)
        self.model.remove_block(position)
        if harvest and self.is_survival:
            for drop in self._roll_drops(block_id):
                self._spawn_dropped_item(position, drop)
        half = placement.other_half(position, block_id, meta)
        if half is not None and self.model.world.get(half) == block_id:
            self._remove_block(half, harvest=False)
        for face in FACES:
            beside = tuple(p + d for p, d in zip(position, face))
            held = shapes.support(*self.model.world.state(beside))
            if held is not None and tuple(p + d for p, d in zip(beside, held)) == position:
                self._remove_block(beside, harvest=True)

    # ------------------------------------------------------------------
    # Falling blocks
    # ------------------------------------------------------------------

    def _tick_falling(self, dt):
        """Drop sand and gravel that lost their support and move the ones falling."""
        world = self.model.world
        cells, self.model.disturbed = self.model.disturbed, set()
        for x, y, z in cells:
            block_id = world.get((x, y, z))
            if blocks.is_gravity(block_id) and y > 0 and self._is_gap((x, y - 1, z)):
                self._remove_block((x, y, z), harvest=False)
                self.falling_blocks.append({'id': block_id, 'pos': (x, float(y), z), 'speed': 0.0})
        for block in list(self.falling_blocks):
            x, y, z = block['pos']
            self.model.load_chunk((x >> 4, z >> 4))
            block['speed'] = min(block['speed'] + GRAVITY * dt, TERMINAL_VELOCITY)
            target = y - block['speed'] * dt
            # Go cell by cell, so that fast blocks don't skip the ground.
            cell = int(math.ceil(y))
            while cell > target and cell > 0 and not shapes.collision_at(world, (x, cell - 1, z)):
                cell -= 1
            if cell > target:
                self.falling_blocks.remove(block)
                self._land((x, cell, z), block['id'])
            else:
                block['pos'] = (x, target, z)

    def _is_gap(self, position):
        block_id = self.model.world.get(position)
        return block_id is None or block_id in blocks.REPLACEABLE

    def _land(self, position, block_id):
        x, y, z = position
        floor = shapes.collision_at(self.model.world, (x, y - 1, z))
        # It breaks on torches, flowers and anything that is not a full block.
        if self._is_gap(position) and (y == 0 or any(box[4] == 1.0 for box in floor)):
            self.model.add_block(position, block_id)
        else:
            self._drop_in_world(position, items.make_stack(block_id))

    def _roll_drops(self, block_id):
        """Return what a block drops this time, including random amounts."""
        chance, some = random.random(), random.randint

        def item(item_id, count=1):
            return [{'kind': items.ITEMS[item_id]['kind'], 'id': item_id, 'count': count}] if count else []

        saplings = {blocks.LEAVES: blocks.OAK_SAPLING, blocks.BIRCH_LEAVES: blocks.BIRCH_SAPLING,
                    blocks.SPRUCE_LEAVES: blocks.SPRUCE_SAPLING}
        if block_id in saplings:
            if chance < 0.05:
                return [saplings[block_id]]
            return item(items.APPLE) if block_id == blocks.LEAVES and chance < 0.07 else []
        if block_id == blocks.GRAVEL and chance < 0.1:
            return item(items.FLINT)
        if block_id == blocks.TALL_GRASS:
            # There is no farming yet, so grass gives wheat directly.
            return item(items.WHEAT) if chance < 0.125 else []
        if block_id == blocks.BROWN_MUSHROOM_BLOCK:
            return [blocks.BROWN_MUSHROOM] * some(0, 2)
        if block_id == blocks.RED_MUSHROOM_BLOCK:
            return [blocks.RED_MUSHROOM] * some(0, 2)
        fixed = {
            blocks.REDSTONE_ORE: (items.REDSTONE, some(4, 5)),
            blocks.LAPIS_ORE: (items.LAPIS, some(4, 8)),
            blocks.CLAY: (items.CLAY_BALL, 4),
            blocks.GLOWSTONE: (items.GLOWSTONE_DUST, some(2, 4)),
            blocks.MELON: (items.MELON_SLICE, some(3, 7)),
            blocks.SNOW_BLOCK: (items.SNOWBALL, 4),
            blocks.SNOW_LAYER: (items.SNOWBALL, 1),
            blocks.BOOKSHELF: (items.BOOK, 3),
            blocks.COBWEB: (items.STRING, 1),
        }.get(block_id)
        if fixed:
            return item(*fixed)
        drop = blocks.block_drop(block_id)
        return [drop] if drop else []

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
        if stack:
            self._drop_in_world(position, stack)

    def _drop_in_world(self, position, stack):
        self.dropped_items.append({
            'pos': [float(v) for v in position],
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
                item['stack']['count'] = self._give_item_stack(item['stack'])
            elif item['age'] > 0.4 and dist < 3.0:
                s = 3.0 * dt / max(0.1, dist)
                item['pos'][0] += dx * s
                item['pos'][1] += dy * s
                item['pos'][2] += dz * s
            # expire after 5 minutes
            if item['age'] > 300 or item['stack']['count'] <= 0:
                self.dropped_items.remove(item)

    def _light_at(self, position):
        """Return the brightness (0-1) at a float position."""
        cell, light = normalize(position), self.model.light
        return shader.brightness(light.block_at(cell), light.sky_at(cell),
                                 sky.daylight(self.time_of_day))

    def _draw_dropped_items(self):
        for item in self.dropped_items:
            entities.draw_dropped_item(self.gui, item, self._light_at(item['pos']))

    def _give_item_stack(self, stack):
        """Put a stack in the inventory. Return how many items didn't fit."""
        remaining = stack.get('count', 1)
        max_stack = items.max_stack_size(stack)
        # Merge into existing stacks.
        for held in self.inventory:
            if remaining > 0 and self._can_stack(held, stack):
                added = max(0, min(max_stack - held.get('count', 0), remaining))
                held['count'] = held.get('count', 0) + added
                remaining -= added
        for i in range(INVENTORY_SLOTS):
            if remaining <= 0:
                break
            if i >= len(self.inventory):
                self.inventory.append(None)
            if self.inventory[i] is None:
                # A copy keeps the wear of tools.
                self.inventory[i] = dict(stack, count=min(max_stack, remaining))
                remaining -= self.inventory[i]['count']
        return remaining

    def _give_or_drop(self, stack):
        left = self._give_item_stack(stack)
        if left > 0:
            self._drop_in_world(self.position, dict(stack, count=left))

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
                block, _ = self.model.hit_test(self.eye_position, vector)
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
        focused, _ = self.model.hit_test(self.eye_position, vector)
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
                self._remove_block(self.mining_pos, harvest=False)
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
        if self.sleeping is not None and symbol not in (key.W, key.A, key.S, key.D):
            if symbol == key.ESCAPE:
                self.sleeping = None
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
            if self.on_ground:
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

    def _toggle_inventory(self, craft_size=2, furnace_pos=None, chest=None):
        if self.inventory_ui.open:
            # Close: return craft grid items and cursor to inventory.
            self._return_craft_items()
            if self.cursor_stack:
                self._give_or_drop(self.cursor_stack)
                self.cursor_stack = None
            self.inventory_ui.open = False
            self.craft_size = 2
            self.craft_grid = [None] * 4
            self.craft_result = None
            self.active_furnace_pos = None
            self.active_chest = None
        else:
            self.craft_size = craft_size
            self.craft_grid = [None] * (craft_size * craft_size)
            self.craft_result = None
            self.active_furnace_pos = tuple(furnace_pos) if furnace_pos is not None else None
            self.active_chest = chest
            self.inventory_ui.open = True
        self._release_controls()
        self.set_exclusive_mouse(not self.inventory_ui.open)
        if self.inventory_ui.open:
            self.inventory_ui.build()

    def _return_craft_items(self):
        for i, stack in enumerate(self.craft_grid):
            if stack:
                self._give_or_drop(stack)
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
            'chest': None if self.active_chest is None else [
                stack for cell in self.active_chest for stack in self.model.get_chest(cell)],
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

    def _inventory_click(self, kind, value, button):
        """Handle a click on a slot of the open window."""
        if kind == 'pick':
            self._pick_from_palette(value, button)
        elif kind == 'result':
            self._inventory_take_craft(button)
        elif kind == 'craft':
            self._click_slot(self.craft_grid, value, button)
            self._update_craft_result()
        elif kind == 'chest':
            cell, index = divmod(value, CHEST_SLOTS)
            self._click_slot(self.model.get_chest(self.active_chest[cell]), index, button)
        elif kind == 'furnace':
            furnace = self.model.get_furnace(self.active_furnace_pos)
            if value == 'output':
                self._take_output(furnace)
            else:
                self._click_slot(furnace, value, button)
        else:
            while len(self.inventory) <= value:
                self.inventory.append(None)
            self._click_slot(self.inventory, value, button)
            # Keep slot positions stable, dropping only the empty end.
            while self.inventory and self.inventory[-1] is None:
                self.inventory.pop()
        self.inventory_ui.build()

    def _pick_from_palette(self, stack, button):
        if self.cursor_stack is not None:
            # Like Minecraft, clicking the palette again discards the item.
            self.cursor_stack = None
            return
        self.cursor_stack = items.make_stack(
            stack['id'], 1 if button == mouse.RIGHT else items.max_stack_size(stack), kind=stack['kind'])

    def _take_output(self, furnace):
        output = furnace.get('output')
        if not output:
            return
        if self.cursor_stack is None:
            self.cursor_stack, furnace['output'] = output, None
        elif self._can_stack(self.cursor_stack, output) and self._stack_add(self.cursor_stack, output) <= 0:
            furnace['output'] = None

    def _click_slot(self, slots, key, button):
        """Move items between the cursor and ``slots[key]``.

        The left button moves whole stacks; the right one takes half or leaves one.
        """
        current, cursor = slots[key], self.cursor_stack
        if cursor is None:
            if current is None:
                return
            count = current.get('count', 1)
            taken = count if button == mouse.LEFT else (count + 1) // 2
            self.cursor_stack = dict(current, count=taken)
            current['count'] = count - taken
        elif current is None:
            placed = cursor.get('count', 1) if button == mouse.LEFT else 1
            current = slots[key] = dict(cursor, count=placed)
            cursor['count'] = cursor.get('count', 1) - placed
        elif self._can_stack(current, cursor):
            self._stack_add(current, cursor, None if button == mouse.LEFT else 1)
        elif button == mouse.LEFT:
            slots[key], self.cursor_stack = cursor, current
            return
        if current['count'] <= 0:
            slots[key] = None
        if self.cursor_stack['count'] <= 0:
            self.cursor_stack = None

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
        self.craft_result = recipes.craft(self.craft_grid)

    def _tick_furnaces(self, dt):
        for pos, state in list(self.model.furnaces.items()):
            inp = state.get('input')
            fuel = state.get('fuel')
            out = state.get('output')
            result = recipes.smelt(inp)
            if result is None:
                state['cook'] = 0.0
            # consume fuel if burning needed
            if state.get('burn', 0.0) <= 0 and result is not None:
                # can output?
                can_output = (out is None) or (out.get('kind') == result.get('kind') and out.get('id') == result.get('id') and out.get('count', 0) < 64)
                if can_output and recipes.fuel_time(fuel) > 0:
                    state['burn_max'] = recipes.fuel_time(fuel)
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
        return sky.daylight(self.time_of_day) < 0.3

    def _in_sunlight(self, mob):
        """Return whether daylight burns a mob: outdoors and not in water."""
        if self._is_dark_enough_to_spawn():
            return False
        x, y, z = mob['pos']
        feet = normalize((x, y + 0.5, z))
        return self.model.open_sky(feet) and self.model.world.get(feet) != blocks.WATER

    def _spawn_light(self, cell):
        """Return the light level of a cell, with less sunlight at night."""
        night = 11 * (1 - sky.daylight(self.time_of_day))
        return max(self.model.light.block_at(cell), self.model.light.sky_at(cell) - night)

    def _find_spawn_position(self):
        px, py, pz = self.position
        for _ in range(20):
            x = int(round(px)) + random.randint(-12, 12)
            z = int(round(pz)) + random.randint(-12, 12)
            # The first floor below a random height, on the surface or in a cave.
            start = int(round(py)) + random.randint(-8, 8)
            if not self.model.is_loaded((x, start, z)) or shapes.collision_at(self.model.world, (x, start, z)):
                continue
            for y in range(start, start - 9, -1):
                boxes = shapes.collision_at(self.model.world, (x, y - 1, z))
                if boxes:
                    break
            else:
                continue
            spawn = (float(x), y - 1.5 + max(box[4] for box in boxes), float(z))
            if not physics.is_free(self.model.world, *physics.body(spawn, MOB_HALF_WIDTH, 0.0, MOB_HEIGHT)):
                continue
            dist = math.sqrt((spawn[0]-px)**2 + (spawn[2]-pz)**2)
            if 4 <= dist <= 16 and self._spawn_light((x, y, z)) < 8 and not (
                    blocks.is_liquid(self.model.world.get((x, y, z)) or 0)):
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

    def _move_mob(self, mob, dx, dz, dt):
        """Walk, fall and hop over one-block steps."""
        mob['vel_y'] = max(mob.get('vel_y', 0.0) - GRAVITY * dt, -TERMINAL_VELOCITY)
        moved, wall, landed, _ = physics.walk(
            self.model.world, *physics.body(mob['pos'], MOB_HALF_WIDTH, 0.0, MOB_HEIGHT),
            (dx, mob['vel_y'] * dt, dz), mob['vel_y'] <= 0 and mob.get('grounded', False))
        mob['pos'] = [p + d for p, d in zip(mob['pos'], moved)]
        mob['grounded'] = landed
        if landed:
            mob['vel_y'] = JUMP_SPEED if wall else 0.0
        elif moved[1] < mob['vel_y'] * dt:
            mob['vel_y'] = 0.0

    def _tick_mobs(self, dt):
        if not self.is_survival or self.is_creative:
            return
        self.spawn_timer += dt
        if self.spawn_timer >= 12.0:
            self.spawn_timer = 0.0
            if len(self.hostile_mobs) < 6:
                pos = self._find_spawn_position()
                if pos:
                    self._spawn_mob(pos)
        # Move and attack.
        px, py, pz = self.position
        for mob in list(self.hostile_mobs):
            away = [abs(a - b) for a, b in zip(mob['pos'], self.position)]
            if max(away[0], away[2]) > 40 or away[1] > 24 or not self.model.is_loaded(normalize(mob['pos'])):
                self.hostile_mobs.remove(mob)
                continue
            mob['burning'] = self._in_sunlight(mob)
            if mob['burning']:
                mob['health'] -= dt * 2
                if mob['health'] <= 0:
                    self.hostile_mobs.remove(mob)
                    continue
            dx = px - mob['pos'][0]
            dz = pz - mob['pos'][2]
            dist = math.sqrt(dx*dx + dz*dz)
            step = 0.0
            if 0.1 < dist < 24:
                step = mob.get('speed', 1.3) * dt
                mob['walk'] = mob.get('walk', 0.0) + step
                mob['yaw'] = math.degrees(math.atan2(dx, dz))
            self._move_mob(mob, dx / max(dist, 0.1) * step, dz / max(dist, 0.1) * step, dt)
            mob['attack_cooldown'] = max(0.0, mob['attack_cooldown'] - dt)
            # Not through the roof of a cave.
            if dist < 1.5 and abs(py - PLAYER_FEET - mob['pos'][1]) < 1.8 and mob['attack_cooldown'] <= 0:
                mob['attack_cooldown'] = 1.0
                self._apply_damage(mob.get('damage', 2))

    def _draw_mobs(self):
        for mob in self.hostile_mobs:
            x, y, z = mob['pos']
            entities.draw_mob(self.gui, mob, self._light_at((x, y + 1, z)))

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
            self.eye_position,
            pad=self.render_distance,
            bob_amount=bob_amount,
            bob_phase=self.bob_phase,
        )
        daylight = sky.daylight(self.time_of_day)
        sky.draw(self.gui, self.time_of_day, self.eye_position)
        renderer.draw_world(self.model, daylight, self.eye_position, self.render_distance)
        if self.is_survival:
            self._draw_mobs()
        self._draw_dropped_items()
        for block in self.falling_blocks:
            entities.draw_falling_block(self.gui, block, self._light_at(block['pos']))
        renderer.draw_translucent(self.model, daylight)

        vector = self.get_sight_vector()
        focused, _ = self.model.hit_test(self.eye_position, vector)
        if self.menu_screen is None:
            if focused is not None:
                renderer.draw_block_outline(focused, shapes.selection_at(self.model.world, focused))
        if self.mining_pos is not None and self.mining_progress > 0:
            crack = self._crack_texture()
            if crack is not None:
                renderer.draw_breaking(
                    self.mining_pos, shapes.selection_at(self.model.world, self.mining_pos), crack)
        if self.menu_screen is None:
            entities.draw_hand(self.gui, self.held_stack, bob_amount, self.bob_phase,
                               self.swing, self._light_at(self.eye_position))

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
        if self.message_timer > 0:
            self.hud.draw_message(self.message)
        if self.show_debug:
            self.hud.draw_debug(self._debug_lines())
        if self.save_error:
            self.hud.draw_warning('Save failed: %s' % self.save_error)
        if self.sleeping is not None:
            # Falling asleep darkens the screen; waking up clears it.
            dark = min(self.sleeping / SLEEP_SECONDS, (SLEEP_SECONDS + WAKE_SECONDS - self.sleeping) / WAKE_SECONDS)
            color = (0, 0, 0, int(255 * max(0.0, min(1.0, dark))))
            self.gui.rect(0, 0, self.gui.width, self.gui.height, color)

    def _debug_lines(self):
        x, y, z = self.position
        total_minutes = int((self.time_of_day % 1.0) * 24 * 60)
        return [
            'PyCraft (%d fps)' % pyglet.clock.get_fps(),
            'x: %.2f  y: %.2f  z: %.2f' % (x, y, z),
            'Time: %02d:%02d' % ((6 + total_minutes // 60) % 24, total_minutes % 60),
            'Mode: %s' % self.mode.title(),
            'Seed: %s' % self.seed,
            'Sections: %d/%d  Chunks: %d' % (self.model.meshes.count() + (len(self.model.world.chunks),)),
        ]
