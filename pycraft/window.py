"""Game window: input, player movement and orchestration."""

import math
import os
import random
import sys
import time

import numpy as np
import pyglet
from pyglet.window import key, mouse

from . import (assets, blocks, discord, enchanting, entities, explosion, items, minecarts, models, music, options,
               physics, placement, potions, protocol, recipes, renderer, shader, shapes, sky, storage, strongholds)
from .config import (
    AIR_GLIDE,
    CHEST_SLOTS,
    CLIMB_SPEED,
    CURRENT_SPEED,
    DAY_LENGTH_SECONDS,
    EYE_OFFSET,
    FLYING_SPEED,
    EXHAUSTION,
    EXHAUSTION_STEP,
    GRAVITY,
    GROUND_GLIDE,
    INVENTORY_SLOTS,
    JUMP_SPEED,
    LEAP_SPEED,
    LIQUID_GLIDE,
    MAX_AIR,
    MODE_CREATIVE,
    MODE_SURVIVAL,
    END,
    NETHER,
    START_SATURATION,
    OVERWORLD,
    PLAYER_FEET,
    PLAYER_HALF_WIDTH,
    PLAYER_HEAD,
    RENDER_DISTANCES,
    SEA_LEVEL,
    SEED,
    SINK_SPEED,
    SNEAK_MULTIPLIER,
    SPRINT_JUMP,
    SPRINT_MULTIPLIER,
    SWIM_SPEED,
    TERMINAL_VELOCITY,
    TICKS_PER_SEC,
    WALKING_SPEED,
)
from .arrows import FULL_SPEED, Arrows, draw_power
from .experience import MOST_KEPT, ORE_POINTS, SMELTING_POINTS, Orbs, add_points, points_to_next, whole
from .fire import BURNING, HEAT, Fire
from .fireballs import Fireballs
from .farming import CROPS, SEEDS, Farming, drops as crop_drops
from .fishing import Fishing
from .leaves import Leaves
from .maps import Maps
from .weather import Weather
from .fluids import Fluids
from .gui import Gui
from .hud import HOTBAR_SLOTS, HUD
from .inventory_ui import InventoryUI
from .controls import Controls
from .menu import (ChatScreen, ConfirmScreen, CreditsScreen, DeathScreen, DisconnectedScreen,
                   LoadingScreen, PauseScreen, SignScreen, TitleScreen, TravelScreen, WorldScreen)
from . import end, testworld
from .boats import Boats
from .minecarts import Minecarts
from .mobs import KINDS as MOB_KINDS, Mobs
from .model import Model
from .online import NOT_YET, Online
from .pistons import Pistons
from .portals import Portals
from .redstone import Redstone
from .simulation import Simulation
from .sounds import Sounds
from .spawners import Spawners
from .splashes import Splashes
from .throwables import Throwables
from .particles import Particles
from .terrain import set_seed, terrain_height
from .utils import normalize, sectorize, xrange

# How far behind or in front of the player the camera goes, seen from outside.
THIRD_PERSON_DISTANCE = 4.0
# How far the head turns from the body before the body follows it, in degrees.
BODY_TWIST = 50
# A hit tilts the view this many degrees, and it comes back in these seconds, as in Minecraft.
HURT_ROLL, HURT_SECONDS = 14.0, 0.5
# How much the view swirls in a portal about to take the player.
PORTAL_WARP = 0.8
# Moving further than this in one tick is a jump, such as through a portal: it isn't drawn on the way.
TELEPORT = 4.0
# How long ago the player is drawn, to always have a tick before and after: a bit more than one tick.
DRAW_BEHIND = 1.25 / TICKS_PER_SEC
# The textures of each material of armor, in the order of their items.
ARMOR_TEXTURES = ('leather', 'gold', 'chainmail', 'iron', 'diamond')

# Render distance of the world behind the title screen.
PANORAMA_RADIUS = 2
# The picture of a world in the list: its side, and the seconds of play before it is taken, with the land loaded.
ICON_SIZE, ICON_SECONDS = 64, 5

# How much of the speed is left on soul sand.
SOUL_SAND_SPEED = 0.45

# How far the player can hit.
MOB_REACH = 4.0
ATTACK_DELAY = 0.25
# Hunger that a slice of cake gives, and slices in a cake.
CAKE_SLICE, CAKE_SLICES = 2, 6
# How far blocks can be reached in survival and creative.
REACH, CREATIVE_REACH = 4.5, 5.0
# Seconds between blocks placed, or broken in creative, while holding a button.
PLACE_DELAY, BREAK_DELAY = 0.2, 0.25
# Seconds to eat something, and between the two taps that sprint or fly.
EATING_SECONDS = 1.6
DOUBLE_TAP = 0.35
# Seconds before dropped and thrown items can be picked up.
DROP_DELAY, THROW_DELAY = 0.4, 1.5
# Size of dropped items: half the width, and how far down and up from the center.
ITEM_BODY = 0.12, 0.25, 0.1
TNT_POWER = 4.0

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


class Window(Simulation, pyglet.window.Window):
    def __init__(self, *args, texture_group, minecraft, world=None, **kwargs):
        """Open the title screen, or go straight into ``world`` if given.

        ``minecraft`` is the copy of Minecraft the textures, font, interface, sounds and music come from,
        and ``texture_group`` the atlas of blocks made from it.
        """
        super(Window, self).__init__(*args, **kwargs)

        jar_path = minecraft.jar
        self.texture_group = texture_group
        self.moving_tiles = assets.MovingTiles(jar_path, texture_group.texture)
        self.options = self._load_options()
        self.controls = Controls(self.options.get('controls'))
        self.presence = discord.Presence(self, assets.load_config().get('discord_client_id') or discord.APPLICATION)
        # When the world being played was opened, for Discord; and when Discord was last told.
        self.joined = int(time.time())
        self.presence_timer = 0.0
        self.sounds = Sounds(self, minecraft)
        self.gui = Gui(jar_path, texture_group.texture)
        shader.set_tints(assets.biome_tints(jar_path))
        self.clouds = sky.Clouds(self.gui.texture('environment/clouds'))
        self.gui.chosen = self.options['gui_scale']
        self.gui.resize(self.width, self.height)
        self.hud = HUD(self.gui)
        self.show_debug = False
        # 0 from the eyes, 1 from behind, 2 from the front.
        self.view = 0
        # Where the body faces, seen from outside, which follows the head; and when it last turned.
        self.body_yaw, self.body_turned = None, 0.0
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
        # The server that keeps the open world, when it is not this game.
        self.online = None
        self.world_id = self.world_name = None
        # Whether the open world still needs its picture for the list.
        self.wants_icon = False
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
        # When the last frame was drawn, and whether this one is skipped to keep to the most frames a second.
        self._last_frame, self._skipped = 0.0, False
        self.apply_options()

    def _reset_player(self, mode):
        """Reset everything that belongs to the player or the current session."""
        self.mode = mode
        self.maps = Maps(self)
        self.weather = Weather(self)
        self.flying = False
        self.strafe = [0, 0]
        # Whether the jump key is held, to swim up.
        self.jumping = False
        self.position = (0, 0, 0)
        self.rotation = (0, 0)
        self.on_ground = False
        # How far the eyes still are below their place after climbing a step.
        self.step_offset = 0.0
        # How long the view still tilts from a hit, to which side, and for how long the player has been dead.
        self.hurt_time, self.hurt_side, self.dead_for = 0.0, 1.0, 0.0
        # Where the player was after the last few ticks, and when: to draw between them. And the mobs
        # before the last tick, by their id.
        self.track = []
        self.mobs_were = {}
        self.sector = None
        # Render distance the fog is set for.
        self.dy = 0

        # Survival stats.
        self.health = self.max_health
        self.hunger = self.max_hunger
        self.saturation, self.exhaustion = START_SATURATION, 0.0
        self.fall_start_y = None
        self.hurt_cooldown = 0.0
        self.attack_cooldown = 0.0
        self.regen_timer = 0.0
        self.starve_timer = 0.0
        self.peace_timer = 0.0
        self._reset_dimension()
        # The state of the dimensions where the player is not.
        self.elsewhere = {}
        self.portals = Portals(self)
        # Experience: level, points towards the next one, and all the points of this life.
        self.level = self.points = self.score = 0
        # Seconds the player keeps burning, and until it hurts again.
        self.burning = self.burn_timer = 0.0
        self.air = MAX_AIR
        # Potions at work: name -> [level, seconds left].
        self.effects = {}
        # Head of the bed to respawn at.
        self.bed = None
        # Seconds since the player lay down, or None if awake.
        self.sleeping = None
        self.message, self.message_timer = '', 0.0

        # World time (0.0 = dawn, 0.25 = noon, 0.5 = dusk, 0.75 = midnight)
        self.time_of_day = 0.25

        # Inventory stores stacks.
        self.inventory = []
        # Worn from head to feet, and the damage it has not let through yet.
        self.armor = [None] * 4
        self.armor_left = 0
        self.selected_slot = 0
        self.item_name_timer = 0.0
        self.craft_size = 2
        self.craft_grid = [None] * 4
        self.craft_result = None
        self.active_furnace_pos = None
        # Cells of the open chest.
        self.active_chest = None
        # Cell of the open enchanting table, what is on it, and its three choices as (levels, words).
        self.active_table = None
        # Cell of the open brewing stand.
        self.active_stand = None
        self.table_slot = [None]
        self.offers, self.offered = [], None
        self.cursor_stack = None

        self.bob_phase = 0.0
        self.bob_amount = 0.0
        self.sprinting = False
        # Sneaking and sprinting turned on and off by their keys, when so chosen; and the wheel turned so far.
        self.sneak_toggled = self.sprint_toggled = False
        self.scrolled = 0.0
        # Speed the player carries along each axis. Up and down only when flying.
        self.velocity = [0.0, 0.0, 0.0]
        # How far down the eyes are from sneaking, and how wide the view is from sprinting (0-1).
        self.crouch = self.rush = 0.0
        # Seconds left for the second tap of a key.
        self.taps = {}
        # Seconds until the held button places or breaks another block.
        self.repeat_timer = 0.0
        # Seconds spent eating the held food, or None.
        self.eating = None
        # Seconds drawing the held bow, or None.
        self.drawing = None
        # Seconds until the next bite is heard, and the next look for sounds around.
        self.bite_timer = self.ambient_timer = 0.0
        # Liquid the player is in, and distance moved in it since the last stroke.
        self.swimming_in, self.stroke = None, 0.0
        self.hide_hud = False

    def _reset_dimension(self):
        """Forget everything that belongs to the dimension the player was in."""
        self.mobs = Mobs(self)
        self.minecarts = Minecarts(self)
        self.boats = Boats(self)
        # The minecart the player sits in.
        self.riding = None
        self.arrows = Arrows(self)
        self.fireballs = Fireballs(self)
        self.spawners = Spawners(self)
        self.splashes = Splashes(self)
        self.throwables = Throwables(self)
        self.particles = Particles(self)
        self.jukeboxes = music.Jukeboxes(self)
        self.background = music.Background(self)
        self.caves = music.Caves(self)
        self.fishing = Fishing(self)
        self.leaves = Leaves(self)
        self.orbs = Orbs(self)
        self.fluids = Fluids(self)
        self.fire = Fire(self)
        self.farming = Farming(self)
        self.redstone = Redstone(self)
        self.pistons = Pistons(self)
        # Lit TNT: position, vertical speed and seconds left.
        self.lit_tnt = []
        self.dropped_items = []
        # Sand and gravel in the air: cell center, block ID and speed.
        self.falling_blocks = []
        # Smoke of recent explosions.
        self.explosions = []
        # Enchanting tables around, as cell -> how open the book is, and seconds until the next look.
        self.books, self.books_timer = {}, 0.0
        # Mining state (survival).
        self.mining_pos = None
        self.mining_progress = 0.0
        self.mining_target_hardness = 0.0
        self.wants_screenshot = False
        # Arm swing progress, from 1 (just started) down to 0.
        self.swing = 0.0
        # What the hand shows, and how far it is lowered to change it, from 0 to 1.
        self.shown_stack, self.lowered = None, 0.0
        # Where the hand points: it follows the view a little late.
        self.hand_rotation = (0, 0)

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
        self.jumping = False
        self.eating = None
        self.drawing = None
        self.taps.clear()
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
        self.sounds.prepare()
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
        self.wants_icon = True
        self.joined = int(time.time())
        self.seed = int((save_data or world).get('seed', world['seed']))
        set_seed(self.seed)
        self.save_error = None
        self._reset_player(world.get('mode') or MODE_CREATIVE)
        # The players who came to this world, to keep them when saving.
        self.visitors = (save_data or {}).get('players')
        if save_data:
            self.world_name = save_data.get('name') or self.world_name
            self.elsewhere = {OVERWORLD: save_data}
            for other in (NETHER, END):
                if other in save_data:
                    self.elsewhere[other] = save_data[other]
        inside = ((save_data or {}).get('player') or {}).get('dimension')
        self._open_dimension(inside if inside in (NETHER, END) else OVERWORLD)
        self.position = self._spawn_point()
        self._load_player_state(save_data)
        if world.get('mode') and world['mode'] != self.mode:
            self.toggle_mode()
        if not self.alive:
            # The game was closed without respawning.
            self._respawn()
        if not save_data:
            if world.get('testworld'):
                testworld.build(self)
            self.save_game()
        self.open_screen(None)

    # ------------------------------------------------------------------
    # Other players
    # ------------------------------------------------------------------

    def join(self, client, server=None):
        """Go into the world of a server that let us in. ``server`` is its process, if this game started it."""
        if self.model is not None:
            self._close_world()
        elif self.panorama is not None:
            self.panorama.close()
        self.panorama = None
        self.sounds.prepare()
        try:
            welcome = client.welcome
            self.world_name = protocol.printable(welcome['name'], 40)
            self.joined = int(time.time())
            self.seed = int(welcome['seed'])
            set_seed(self.seed)
            self._reset_player(MODE_CREATIVE)
            self.elsewhere = {OVERWORLD: {
                'generator': int(welcome['generator']), 'kept': welcome['kept'],
                'deltas': {(x, y, z): int(value) for x, y, z, value in welcome['deltas']},
                'signs': {(x, y, z): [protocol.printable(line, protocol.SIGN_LENGTH) for line in lines]
                          for (x, y, z), lines in welcome['signs']},
                'furnaces': {}, 'chests': {}}}
            self._open_dimension(OVERWORLD)
            self._load_player_state({'player': dict(welcome['you'], mode=MODE_CREATIVE, time_of_day=welcome['time'])})
            self.online = Online(self, client, server)
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError) as exc:
            client.fail('The server sent a bad message: %s' % exc)
            if server is not None:
                server.close()
            self._leave_world()
            self._tell_gone(client.error)
            return
        self.open_screen(None)

    def _tell_gone(self, reason):
        """Say why the world of a server is no longer open."""
        self.open_screen(DisconnectedScreen(self, 'Disconnected', reason))

    def _leave_server(self):
        """Say goodbye to the server. Return what went wrong, or None."""
        online, self.online = self.online, None
        problem = online.close() if online is not None else None
        if problem:
            print(problem, file=sys.stderr)
        return problem

    # ------------------------------------------------------------------
    # Dimensions
    # ------------------------------------------------------------------

    def _dimension_state(self):
        """Return everything to keep of the dimension the player is in."""
        model = self.model
        return {
            'generator': model.generator,
            'kept': {str(version): sorted(chunks) for version, chunks in model.kept.items()},
            'deltas': model.deltas,
            'furnaces': model.furnaces,
            'stands': model.stands,
            'signs': model.signs,
            'chests': model.chests,
            'mobs': self.mobs.state(),
            'carts': self.minecarts.state(),
            'boats': self.boats.state(),
            'fluids': self.fluids.state(),
            'redstone': self.redstone.state(),
            'tnt': self.lit_tnt,
            'items': [{'pos': [round(c, 3) for c in item['pos']], 'age': round(item['age'], 1),
                       'stack': item['stack']} for item in self.dropped_items],
            'orbs': self.orbs.state(),
            'dragon': self.model.dragon,
        }

    def _open_dimension(self, dimension):
        """Start a dimension as it was left, or new."""
        self.jukeboxes.stop_all()
        saved = self.elsewhere.pop(dimension, None)
        version, kept = self._terrain_version(dimension, saved)
        self.model = Model(texture_group=self.texture_group, dimension=dimension,
                           deltas=saved['deltas'] if saved else None,
                           generator=version, kept=kept)
        self.model.mesher.set_fast(shader.solid_leaves)
        # Load the surroundings before playing.
        self.sector = None
        if not saved:
            if dimension == END:
                self._wake_dragon()
            return
        self.model.dragon = saved.get('dragon')
        self.model.furnaces = saved['furnaces']
        self.model.stands = saved.get('stands', {})
        self.model.signs = saved.get('signs', {})
        self.model.chests = saved['chests']
        self.mobs.load(saved.get('mobs', {}))
        self.minecarts.load(saved.get('carts', []))
        self.boats.load(saved.get('boats', []))
        self.fire.load(saved['deltas'])
        self.fluids.load(saved.get('fluids', []))
        self.redstone.load(saved.get('redstone', []))
        self.lit_tnt = saved.get('tnt', [])
        self.orbs.load(saved.get('orbs', []))
        for item in saved.get('items', []):
            stack = self._load_stack(item['stack'])
            if stack:
                self.drop_stack(item['pos'], stack)
                self.dropped_items[-1].update(age=float(item['age']), velocity=[0.0, 0.0, 0.0])

    def _change_dimension(self, dimension):
        self._settle()
        self.elsewhere[self.model.dimension] = self._dimension_state()
        self.model.close()
        self._reset_dimension()
        self._open_dimension(dimension)

    def travel(self, dimension):
        """Go through a portal, once the player has seen a notice."""
        if self.inventory_ui.open:
            self._toggle_inventory()
        self.sounds.play('travel')
        self.open_screen(TravelScreen(self, dimension, self.model.dimension))

    def _cross(self, dimension):
        source = self.model.dimension
        self._change_dimension(dimension)
        if dimension == END:
            self.position = self._arrive_in_end()
            self.rotation = (270.0, 0.0)
        elif source == END:
            self.position = self._bed_spawn_point() or self._spawn_point()
        else:
            self.position = self.portals.arrive(self.position)
        self.velocity = [0.0, 0.0, 0.0]
        self.dy, self.fall_start_y = 0, None
        self.eating = self.drawing = None
        self.portals.spent = True
        self.open_screen(None)

    # ------------------------------------------------------------------
    # The End
    # ------------------------------------------------------------------

    def _wake_dragon(self):
        """Put the dragon and its crystals in a new End."""
        self.model.dragon = 'alive'
        self.mobs.spawn('ender_dragon', (0.0, 85.0, 0.0))
        for place in end.crystal_places():
            self.mobs.spawn('end_crystal', place)

    def _arrive_in_end(self):
        """Make the platform of obsidian where the player appears, and return where to stand."""
        floor, air = end.arrival_cells()
        for key in {(x >> 4, z >> 4) for x, _, z in floor}:
            self.model.load_chunk(key)
        for cell in air:
            self.model.remove_block(cell)
        for cell in floor:
            self.model.add_block(cell, blocks.OBSIDIAN)
        x, y, z = end.ARRIVAL
        return float(x), y - 0.5 + PLAYER_FEET, float(z)

    def dragon_killed(self, mob):
        """Open the way out of the End where the dragon was, with its egg on top."""
        self.model.dragon = 'dead'
        cells = end.exit_portal()
        for key in {(x >> 4, z >> 4) for (x, _, z), _, _ in cells}:
            self.model.load_chunk(key)
        for cell, block_id, state in cells:
            if block_id == blocks.AIR:
                self.model.remove_block(cell)
            else:
                self.model.add_block(cell, block_id, state)
        self.sounds.play('portal_open', (0, cells[0][0][1], 0))

    def leave_end(self):
        """Go home through the portal of the End, after the credits."""
        if self.inventory_ui.open:
            self._toggle_inventory()
        self._release_controls()
        self.open_screen(CreditsScreen(self, None, then=lambda: self.travel(OVERWORLD)))

    def _teleport_egg(self, cell):
        """Move a dragon egg that someone touches to a place nearby."""
        if self.online is not None:
            return False
        world = self.model.world
        for _ in range(64):
            spot = tuple(c + random.randint(-15, 15) for c in cell[:1]) + (cell[1] + random.randint(-7, 7),) + (
                cell[2] + random.randint(-15, 15),)
            below = spot[0], spot[1] - 1, spot[2]
            if world.get(spot) in (None, blocks.AIR) and blocks.is_opaque(world.get(below)) and self.model.is_loaded(spot):
                self.model.remove_block(cell)
                self.model.add_block(spot, blocks.DRAGON_EGG)
                for a, b in ((cell, spot), (spot, cell)):
                    self.mobs.portal((a[0], a[1] - 0.5, a[2]))
                return True
        return False

    def quit_to_title(self):
        self._save_then(self._leave_world)

    def _close_world(self):
        self.jukeboxes.stop_all()
        self.background.stop()
        self.model.close()
        self.model = None

    def _leave_world(self):
        problem = self._leave_server()
        if self.model is not None:
            self._close_world()
        self.world_id = self.world_name = None
        self.wants_icon = False
        self.save_error = None
        self._reset_player(MODE_CREATIVE)
        self.open_screen(TitleScreen(self))
        if problem:
            self._tell_gone(problem)

    def quit_app(self):
        self._save_then(self._exit)

    def _exit(self):
        self._leave_server()
        pyglet.app.exit()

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
            self.panorama.mesher.set_fast(shader.solid_leaves)
            self.panorama_position = (0, max(SEA_LEVEL, terrain_height(0, 0)) + 14, 0)
            self.panorama_angle = random.uniform(0, 360)
        self.panorama_ready = self.panorama.load_around((0, 0, 0), PANORAMA_RADIUS, TITLE_BUDGET)
        self.panorama_angle = (self.panorama_angle + dt * 4 * self.options['panorama_speed'] / 100.0) % 360

    def draw_panorama(self):
        """Draw the title world, or only its sky while it is not ready."""
        if self.panorama is None:
            return
        self.gui.end()
        fog = sky.fog_color(0.25, PANORAMA_RADIUS)
        renderer.apply_sky_for_time(fog)
        renderer.apply_fog_for_render_distance(PANORAMA_RADIUS)
        self.clear()
        renderer.set_3d(self.width, self.height, (self.panorama_angle, -18), self.panorama_position)
        sky.draw(self.gui, 0.25, self.panorama_position, PANORAMA_RADIUS, tuple, fog)
        if self.panorama_ready:
            renderer.draw_world(self.panorama, 1.0, self.panorama_position, PANORAMA_RADIUS)
            renderer.draw_translucent(self.panorama, 1.0)
        self.clouds.draw(self.panorama_position, 0.25, tuple, fog)
        self.gui.begin()

    # ------------------------------------------------------------------
    # Options
    # ------------------------------------------------------------------

    @staticmethod
    def _load_options():
        return options.load(assets.load_config().get('options'))

    def bind(self, name, binding):
        """Give an action a key or mouse button, or its default one with ``name`` None for all."""
        if name is None:
            self.controls.reset()
        else:
            self.controls.bind(name, binding)
        self.keys_down.clear()
        self.mouse_buttons.clear()
        self.set_option('controls', self.controls.saved())

    def set_option(self, name, value, save=True):
        """Change an option at once; keep it in the config only with ``save``, as when a slider is let go."""
        self.options[name] = value
        self.apply_options()
        if not save:
            return
        try:
            assets.save_config(dict(assets.load_config(), options=self.options))
        except OSError as exc:
            print('Could not save the options: %s' % exc, file=sys.stderr)

    def apply_options(self):
        """Make the options of the screen and of the drawing take effect."""
        o = self.options
        shader.gamma = o['brightness'] / 100.0
        fast = o['graphics'] == 0
        if fast != shader.solid_leaves:
            shader.solid_leaves = fast
            for model in (self.model, self.panorama):
                if model is not None:
                    model.mesher.set_fast(fast)
                    model.remesh()
        if o['vsync'] != self.vsync:
            self.set_vsync(o['vsync'])
        if o['fullscreen'] != self.fullscreen:
            self.set_fullscreen(o['fullscreen'])
        # The game draws a frame after each tick; more often, for more frames a second.
        pyglet.clock.unschedule(self._frame)
        if o['max_fps'] >= options.FPS_RANGE[1]:
            pyglet.clock.schedule(self._frame)
        elif o['max_fps'] > TICKS_PER_SEC:
            pyglet.clock.schedule_interval(self._frame, 1.0 / o['max_fps'])
        if hasattr(self, 'gui') and self.gui.chosen != o['gui_scale']:
            self.gui.chosen = o['gui_scale']
            self.on_resize(self.width, self.height)

    def _frame(self, dt):
        """Nothing: being called makes pyglet draw a frame."""

    def flip(self):
        if not self._skipped:
            super(Window, self).flip()

    def set_volume(self, name, value, save=True):
        """Change the volume of the sounds or the music, heard at once, even behind a menu."""
        self.set_option(name, value, save)
        if self.model is not None:
            self.background.tick(0.0)
            self.jukeboxes.tick()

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

    def _tick_hand(self, dt):
        """Have the hand follow the view, and lower it to change what it holds."""
        late = 0.5 ** (dt * 20)
        self.hand_rotation = tuple(r + (h - r) * late for h, r in zip(self.hand_rotation, self.rotation))
        held, shown = self.held_stack, self.shown_stack
        if (held and (held['id'], held.get('kind'))) == (shown and (shown['id'], shown.get('kind'))):
            self.shown_stack = held
            self.lowered = max(0.0, self.lowered - dt * 8)
        else:
            self.lowered = min(1.0, self.lowered + dt * 8)
            if self.lowered >= 1:
                self.shown_stack = held

    def _wear_held(self):
        """Use the held tool once, until it breaks."""
        if self.is_survival and items.damage_tool(self.held_stack, 1):
            self._use_up_held()
            self.sounds.play('break_tool')

    def _use_up_held(self):
        """Empty the selected slot without shifting the others."""
        self.inventory[self.selected_slot] = None

    def _use_one_held(self):
        """Take one item from the selected slot."""
        self.held_stack['count'] -= 1
        if self.held_stack['count'] <= 0:
            self._use_up_held()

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
            "maps": self.maps.state(),
            "weather": self.weather.state(),
            "hunger": self.hunger,
            "saturation": round(self.saturation, 2),
            "exhaustion": round(self.exhaustion, 3),
            "level": self.level,
            "points": self.points,
            "score": self.score,
            "effects": self.effects,
            "inventory": self.inventory,
            "armor": self.armor,
            "selected_slot": self.selected_slot,
            "time_of_day": self.time_of_day,
            "bed": self.bed,
            "dimension": self.model.dimension,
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
        self.maps.load(player.get("maps"))
        self.weather.load(player.get("weather"))
        self.saturation = float(player.get("saturation", min(self.hunger, START_SATURATION)))
        self.exhaustion = float(player.get("exhaustion", 0.0))
        for name in ("level", "points", "score"):
            setattr(self, name, max(0, int(player.get(name, 0))))
        self.effects = {name: [int(level), float(seconds)] for name, (level, seconds) in player.get("effects", {}).items()
                        if name in potions.EFFECTS}
        tod = player.get("time_of_day")
        if isinstance(tod, (int, float)):
            self.time_of_day = float(tod) % 1.0
        bed = player.get("bed")
        if isinstance(bed, list) and len(bed) == 3:
            self.bed = tuple(int(v) for v in bed)
        inv = player.get("inventory")
        if isinstance(inv, list) and inv:
            self.inventory = [self._load_stack(entry) for entry in inv]
        armor = player.get("armor")
        if isinstance(armor, list) and len(armor) == 4:
            self.armor = [self._load_stack(entry) for entry in armor]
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
        if self.online is not None:
            # The world is the server's.
            self.online.save()
            return
        self._settle()
        try:
            storage.save_world(self.world_id, self.world_name, self.seed, self._player_state(),
                               dict(self.elsewhere, **{self.model.dimension: self._dimension_state()}),
                               self.visitors)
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
        """Return the direction the player pushes to: across, and up or down when flying."""
        dx = dy = dz = 0.0
        if any(self.strafe):
            angle = math.radians(self.rotation[0] + math.degrees(math.atan2(*self.strafe)))
            dx, dz = math.cos(angle), math.sin(angle)
        if self.flying:
            dy = float(self.jumping) - float(self.sneaking)
        return dx, dy, dz

    @property
    def sneaking(self):
        if self.options['toggle_sneak']:
            return self.sleeping is None and self.sneak_toggled
        return self.sleeping is None and not self.keys_down.isdisjoint((key.LSHIFT, key.RSHIFT))

    def aim(self):
        """Return the block in reach the player looks at and the cell before it."""
        reach = CREATIVE_REACH if self.is_creative else REACH
        return self.model.hit_test(self.eye_position, self.get_sight_vector(), reach)

    # ------------------------------------------------------------------
    # Update / physics
    # ------------------------------------------------------------------

    def update(self, dt):
        """Game loop tick, keeping where the player ends up and when, to draw them."""
        now = time.perf_counter()
        self.presence_timer -= dt
        if self.presence_timer <= 0:
            self.presence_timer = 1.0
            self.presence.tick()
        if self.online is not None:
            self.online.tick(dt)
            if self.online.client.error is not None:
                reason = self.online.client.error
                self._leave_world()
                self._tell_gone(reason)
        playing = self.model is not None and not self._paused
        if playing:
            self.mobs_were = {id(mob): tuple(mob['pos']) for mob in self.mobs.all + self.mobs.dying}
        self._tick(dt)
        if playing:
            self.track = (self.track + [(now, tuple(self.position))])[-4:]

    @property
    def _paused(self):
        """Whether the world stands still: behind any menu but the ones of death and the chat, where it goes on."""
        return self.menu_screen is not None and not isinstance(self.menu_screen, (DeathScreen, ChatScreen))

    def _tick(self, dt):
        if self._paused:
            if isinstance(self.menu_screen, LoadingScreen):
                if self.menu_screen.drawn:
                    self.menu_screen.load()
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
        self.model.update_meshes()
        self.sector = sector

        m = 8
        dt = min(dt, 0.2)
        self.hurt_time = max(0.0, self.hurt_time - dt)
        self.dead_for = 0.0 if self.alive else self.dead_for + dt
        self.time_of_day = (self.time_of_day + dt / DAY_LENGTH_SECONDS) % 1.0
        self._tick_sleep(dt)
        self.message_timer = max(0.0, self.message_timer - dt)
        self.taps = {symbol: left - dt for symbol, left in self.taps.items() if left > dt}
        self._update_sprint()
        moving = any(self.strafe) and self.sleeping is None
        x, _, z = self.position
        if self.sleeping is None and self.riding is None and self.alive:
            for _ in xrange(m):
                self._update(dt / m)
        walked = math.hypot(self.position[0] - x, self.position[2] - z)
        self._update_bob(walked, dt)
        if walked and not self.flying and self.riding is None:
            if self.fluids.depth(self.position)[0]:
                self.exhaust('swim', walked)
            elif self.on_ground:
                self.exhaust('sprint' if self.sprinting else 'walk', walked)

        self.item_name_timer = max(0.0, self.item_name_timer - dt)
        self.swing = max(0.0, self.swing - dt * 4)
        self._tick_hand(dt)
        self._tick_buttons(dt)
        self._tick_mining(dt)
        if self.mining_pos is not None and self.swing <= 0:
            self.swing = 1.0
            self.sounds.block('dig', self.model.world.get(self.mining_pos), self.mining_pos)
        self._tick_ambient(dt)
        self._tick_books(dt)
        self._tick_effects(dt)
        if self.online is None:
            # A server moves its world by itself.
            self._tick_furnaces(dt)
            self._tick_stands(dt)
            self._tick_falling(dt)
            self.fluids.tick(dt)
            self.redstone.tick(dt)
            self.fire.tick(dt)
            self._tick_tnt(dt)
            self.farming.tick(dt)
            self.mobs.tick(dt)
            self.spawners.tick(dt)
            self.leaves.tick(dt)
            self.weather.tick(dt)
        self.minecarts.tick(dt)
        self.boats.tick(dt)
        if self.riding is not None:
            self.dy, self.fall_start_y, self.on_ground = 0, None, True
            self.velocity = [0.0, 0.0, 0.0]
        self.arrows.tick(dt)
        self.fireballs.tick(dt)
        self.splashes.tick(dt)
        self.throwables.tick(dt)
        self.particles.tick(dt)
        self.jukeboxes.tick()
        self.background.tick(dt)
        self.caves.tick(dt)
        self.sounds.tick_subtitles(dt)
        self.fishing.tick(dt)
        self.maps.tick(dt, self.held_stack)
        self.gui.casting = self.fishing.bobber is not None
        self._turn_dials(dt)
        self._tick_dropped_items(dt)
        self.orbs.tick(dt)
        for smoke in self.explosions:
            smoke['age'] += dt
        self.explosions = [s for s in self.explosions if s['age'] < entities.EXPLOSION_SECONDS]

        # Survival basics.
        if self.is_survival and self.alive:
            self.hurt_cooldown = max(0.0, self.hurt_cooldown - dt)
            self.attack_cooldown = max(0.0, self.attack_cooldown - dt)
            if self.position[1] < -10:
                self._die()
                return
            self._tick_breath(dt)
            self._tick_suffocation()
            if 'hunger' in self.effects:
                self.exhaust('hunger_effect', dt * self.effects['hunger'][0])
            if self.hunger > 0:
                self.starve_timer = 0.0
            difficulty = self.options['difficulty']
            if difficulty == options.PEACEFUL:
                # Health and hunger come back by themselves.
                self.peace_timer += dt
                if self.peace_timer >= 1.0:
                    self.peace_timer = 0.0
                    self.health = min(self.max_health, self.health + 1)
                    self.hunger = min(self.max_hunger, self.hunger + 1)
            if self.hunger <= 0:
                # Starve slowly, down to five hearts when easy, half a heart when normal, or to death when hard.
                self.regen_timer = 0.0
                self.starve_timer += dt
                if self.starve_timer >= 4.0:
                    self.starve_timer = 0.0
                    if self.health > {options.EASY: 10, options.NORMAL: 1}.get(difficulty, 0):
                        self.damage_player(1, ignore_cooldown=True, armor=False, cause='hunger')
            elif self.hunger >= 18 and 0 < self.health < self.max_health:
                self.regen_timer += dt
                if self.regen_timer >= 4.0:
                    self.regen_timer = 0.0
                    self.health = min(self.max_health, self.health + 1)
                    self.exhaust('heal')
            else:
                self.regen_timer = 0.0
            self._tick_burning(dt)
            cactus = self.fire.cactus(*self.body())
            if cactus is not None:
                self.damage_player(1, source=cactus, cause='cactus', push=False)
        if self.online is None:
            self.portals.tick(dt)

    def _update_sprint(self):
        if self.options['toggle_sprint'] and self.sprint_toggled and self.strafe[0] < 0:
            self.sprinting = True
        if not self.keys_down.isdisjoint((key.LCTRL, key.RCTRL)):
            self.sprinting = True
        hungry = self.is_survival and self.hunger <= 6
        if self.strafe[0] >= 0 or hungry or self.eating is not None or self.drawing is not None or (self.sneaking and not self.flying):
            self.sprinting = False

    def _tick_buttons(self, dt):
        """Keep eating, placing or breaking while a button is held."""
        ease = min(1.0, dt * 12)
        self.crouch += ((self.sneaking and not self.flying) - self.crouch) * ease
        self.rush += (self.sprinting - self.rush) * ease
        self.repeat_timer = max(0.0, self.repeat_timer - dt)
        using = mouse.RIGHT in self.mouse_buttons and self.exclusive
        if self.drawing is not None:
            if not self._can_shoot():
                self.drawing = None
            elif using:
                self.drawing += dt
            else:
                self._shoot()
        elif self.eating is not None:
            if not using or not self._can_eat():
                self.eating = None
                return
            self.eating += dt
            self.bite_timer -= dt
            if self.bite_timer <= 0:
                self.bite_timer = 0.2
                self.sounds.play('drink' if self._can_drink() else 'eat')
            if self.eating >= EATING_SECONDS:
                if not self._can_drink():
                    self.sounds.play('burp')
                self._eat()
                self.eating = 0.0 if self._can_eat() else None
                self.repeat_timer = PLACE_DELAY
        elif self.repeat_timer <= 0 and self.exclusive:
            if using:
                self.repeat_timer = PLACE_DELAY
                block, previous = self.aim()
                if block and (self._try_farm(block, previous) or self._try_place(block, previous)):
                    self.swing = 1.0
            elif self.is_creative and mouse.LEFT in self.mouse_buttons:
                block, _ = self.aim()
                if block:
                    self.repeat_timer = BREAK_DELAY
                    self.swing = 1.0
                    self._break_block(block)

    def _update_bob(self, distance, dt):
        """Advance view bobbing by the distance walked on the ground."""
        if dt <= 0:
            return
        walking = self.dy == 0 and not self.flying
        target = min(1.0, distance / dt / 4.0) if walking else 0.0
        self.bob_amount += (target - self.bob_amount) * min(1.0, dt * 8)
        if walking:
            # Cap the rate so sprinting does not shake the view.
            steps = int(self.bob_phase / math.pi)
            self.bob_phase += min(distance, 5.0 * dt) * 0.6 * math.pi
            if int(self.bob_phase / math.pi) != steps and self.on_ground and not self.sneaking:
                self._sound_step()

    def show_change(self, cell, old, new):
        """Show and sound that someone else broke or placed a block."""
        if new:
            self.sounds.block('break', new, cell, 0.7)
        elif old:
            self.sounds.block('break', old, cell)
            self.particles.crumble(cell, old)

    def _sound_step(self, volume=1.0, other=None):
        """Play the sound of the ground below the feet, of the player or of some ``other``."""
        x, y, z = (other or self).position
        for down in (-0.05, 0.2, 0.7):
            cell = normalize((x, y - PLAYER_FEET - down, z))
            block_id = self.model.world.get(cell)
            if block_id and not blocks.is_liquid(block_id) and (
                    blocks.is_solid(block_id) or blocks.shape(block_id) == 'layer'):
                self.sounds.block('step', block_id, cell if other else None, volume)
                return

    def _tick_ambient(self, dt):
        """Play now and then what can be heard nearby: water, lava and fires."""
        self.ambient_timer -= dt
        if self.ambient_timer > 0:
            return
        self.ambient_timer = 0.8
        center = normalize(self.position)
        heard = set()
        for _ in range(120):
            cell = tuple(c + random.randint(-7, 7) for c in center)
            block_id, meta = self.model.world.state(cell)
            if block_id in heard:
                continue
            if block_id == blocks.WATER and meta:
                heard.add(block_id)
                self.sounds.play('water', cell)
            elif block_id == blocks.NETHER_PORTAL and random.random() < 0.15:
                heard.add(block_id)
                self.sounds.play('portal', cell, volume=0.4)
            elif block_id == blocks.FIRE:
                heard.add(block_id)
                self.sounds.play('fire', cell)
            elif block_id == blocks.LAVA and random.random() < 0.1:
                heard.add(block_id)
                self.sounds.play('lava', cell)
        for cell, furnace in self.model.furnaces.items():
            if furnace.get('burn', 0.0) > 0:
                self.sounds.play('fire', cell)

    @property
    def eye_position(self):
        x, y, z = self.position
        return x, y + EYE_OFFSET - self.step_offset - self.crouch * 0.15, z

    @property
    def drawn_position(self):
        """Where the player is drawn: where they were a tick ago, between the two ticks around then.

        The world moves in ticks that don't come at even times, and the screen is drawn whenever it
        can, so drawing where the player is now would stand still some frames and jump others.
        """
        track = self.track
        if not track or track[-1][1] != self.position:
            return self.position
        when = time.perf_counter() - DRAW_BEHIND
        for (start, before), (end, after) in zip(reversed(track[:-1]), reversed(track)):
            if sum((a - b) ** 2 for a, b in zip(before, after)) > TELEPORT ** 2:
                # A jump since then, such as through a portal: seen at once.
                return self.position
            if start <= when:
                along = min(1.0, (when - start) / max(1e-6, end - start))
                return tuple(a + (b - a) * along for a, b in zip(before, after))
        return track[0][1]

    @property
    def drawn_eye(self):
        x, y, z = self.drawn_position
        return x, y + EYE_OFFSET - self.step_offset - self.crouch * 0.15, z

    def _current_sector(self):

        return sectorize(self.position)

    def _update(self, dt):
        """Apply movement, gravity and collisions."""
        speed = FLYING_SPEED if self.flying else WALKING_SPEED
        if self.sprinting:
            speed *= 2.0 if self.flying else SPRINT_MULTIPLIER
        elif self.eating is not None or self.drawing is not None:
            speed *= SNEAK_MULTIPLIER
        elif self.sneaking and not self.flying:
            speed *= SNEAK_MULTIPLIER
        if not self.flying:
            speed *= potions.pace(self.effects)
        x, y, z = self.position
        waist = (x, y - PLAYER_FEET + 0.4, z)
        liquid = None if self.flying else self.fluids.depth(waist)[0]
        if liquid:
            speed *= 0.5 if liquid == blocks.WATER else 0.3
        elif self.on_ground and not self.flying and self.model.world.get(
                normalize((x, y - PLAYER_FEET - 0.1, z))) == blocks.SOUL_SAND:
            speed *= SOUL_SAND_SPEED
        if liquid != self.swimming_in:
            if liquid == blocks.WATER and self.dy < -3:
                self.sounds.play('splash', volume=min(1.0, -self.dy / 15))
                self.splash((x, y - PLAYER_FEET, z), min(1.0, -self.dy / 15))
            self.swimming_in, self.stroke = liquid, 0.0
        if self.jumping and self.on_ground and not self.flying and not liquid:
            self._jump()
        # Speed builds up and fades quickly on the ground and slowly in the air.
        glide = LIQUID_GLIDE if liquid else GROUND_GLIDE if self.on_ground and not self.flying else AIR_GLIDE
        grip = 1 - glide ** (dt * 20)
        push = self.get_motion_vector()
        for axis, wanted in enumerate((push[0] * speed, push[1] * CLIMB_SPEED * speed / FLYING_SPEED, push[2] * speed)):
            # Rising and sinking in flight respond faster.
            self.velocity[axis] += (wanted - self.velocity[axis]) * (1 - 0.6 ** (dt * 20) if axis == 1 else grip)
        if not self.flying:
            self.velocity[1] = 0.0
        dx, dy, dz = [v * dt for v in self.velocity]
        if self.sneaking and self.on_ground and not self.flying and self.dy <= 0:
            dx, dz = self._keep_on_edge(dx, dz)

        if not self.flying:
            if liquid:
                # Liquids slow down the fall and any other movement.
                wanted = SWIM_SPEED if self.jumping else -SINK_SPEED
                self.dy += (wanted - self.dy) * min(1.0, dt * 6)
                pull = self.fluids.current(waist)
                dx, dz = dx + pull[0] * CURRENT_SPEED * dt, dz + pull[1] * CURRENT_SPEED * dt
                self.fall_start_y = None
            else:
                self.dy -= dt * GRAVITY
                self.dy = max(self.dy, -TERMINAL_VELOCITY)
            climbing = self.model.world.get(normalize((x, y - PLAYER_FEET + 0.01, z))) in blocks.CLIMBABLE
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
            self.model.world, *self.body(), (dx, dy, dz), self.on_ground)
        self.position = (x + moved[0], y + moved[1], z + moved[2])
        if liquid == blocks.WATER:
            self.stroke += math.sqrt(sum(m * m for m in moved))
            if self.stroke > 2.2:
                self.stroke = 0.0
                self.sounds.play('swim')
        if landed and not self.on_ground and self.dy < -5:
            self._sound_step(1.6)
        self.on_ground = landed
        if wall:
            # Nothing is left of the speed towards a wall.
            for axis, wanted in ((0, dx), (2, dz)):
                if abs(moved[axis]) < abs(wanted) - 1e-9:
                    self.velocity[axis] = 0.0
            if not climbed:
                self.sprinting = False
        if landed and self.flying and self.velocity[1] < 0:
            self.flying = False
        if landed and self.dy < -1:
            self.farming.trample(normalize((self.position[0], self.position[1] - PLAYER_FEET - 0.3, self.position[2])),
                                 self.dy ** 2 / (2 * GRAVITY))
        if (wall and landed and not climbed and not climbing and not liquid and self.options['auto_jump']
                and any(self.strafe) and not self.sneaking and self._can_leave(dx, dz)):
            # Up a step of a whole block, by itself.
            self._jump()
        elif climbing and wall:
            # Walking into a ladder climbs it.
            self.dy = CLIMBING_SPEED
        elif liquid and wall and self.jumping and self._can_leave(dx, dz):
            # Out of the water, onto the shore.
            self.dy = LEAP_SPEED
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
                    self.damage_player(damage, armor=False, cause='fall')
                    self.sounds.play('fall')
                self.fall_start_y = None
            elif self.dy == 0 and on_ground:
                self.fall_start_y = None
        else:
            self.fall_start_y = None

    def _jump(self):
        self.dy = JUMP_SPEED
        self.on_ground = False
        self.exhaust('sprint_jump' if self.sprinting else 'jump')
        if self.sprinting:
            angle = math.radians(self.rotation[0] - 90)
            self.velocity[0] += math.cos(angle) * SPRINT_JUMP
            self.velocity[2] += math.sin(angle) * SPRINT_JUMP

    def _keep_on_edge(self, dx, dz):
        """Stop a sneaking player from walking off a block."""
        low, high = self.body()

        def floor(dx, dz):
            return not physics.is_free(self.model.world, (low[0] + dx, low[1] - physics.STEP, low[2] + dz),
                                       (high[0] + dx, low[1], high[2] + dz))

        if floor(0, 0):
            if not floor(dx, 0):
                dx = self.velocity[0] = 0.0
            if not floor(dx, dz):
                dz = self.velocity[2] = 0.0
        return dx, dz

    def _can_leave(self, dx, dz):
        """Return whether there is room and air above the shore ahead."""
        low, high = self.body()
        ahead = math.hypot(dx, dz) or 1.0
        by = dx / ahead * 0.2, 1.0, dz / ahead * 0.2
        low, high = [[c + b for c, b in zip(corner, by)] for corner in (low, high)]
        return physics.is_free(self.model.world, low, high) and self.fluids.depth(
            (self.position[0], low[1] + 0.2, self.position[2]))[0] is None

    def burn(self, seconds):
        """Set the player on fire. Fire Protection makes it shorter."""
        if self.is_survival:
            level = max(items.enchantment(piece, 'fire_protection') for piece in self.armor)
            self.burning = max(self.burning, seconds * (1 - 0.15 * level))

    def _tick_burning(self, dt):
        inside = self.fire.touching(*self.body())
        if blocks.WATER in inside:
            if self.burning > 0:
                self.sounds.play('fizz')
            self.burning = 0.0
        else:
            for block_id in sorted(HEAT.keys() & inside, key=HEAT.get, reverse=True):
                self.burn(BURNING[block_id])
                self.damage_player(HEAT[block_id], cause='fire')
        if self.burning <= 0:
            self.burn_timer = 1.0
            return
        self.burning = max(0.0, self.burning - dt)
        self.burn_timer -= dt
        if self.burn_timer <= 0:
            self.burn_timer = 1.0
            self.damage_player(1, armor=False, cause='fire')

    def _tick_breath(self, dt):
        if self.fluids.depth(self.eye_position)[0] != blocks.WATER:
            self.air = MAX_AIR
            return
        # Respiration makes each breath last longer.
        self.air -= dt / (1 + items.enchantment(self.armor[0], 'respiration'))
        if self.air <= -1.0:
            self.air = 0.0
            self.damage_player(2, ignore_cooldown=True, armor=False)

    def _tick_suffocation(self):
        """Hurt the player whose head is inside a full block, twice a second."""
        x, y, z = self.eye_position
        for dx, dz in ((-0.1, -0.1), (0.1, -0.1), (-0.1, 0.1), (0.1, 0.1)):
            block_id = self.model.world.get(normalize((x + dx, y, z + dz)))
            if blocks.is_opaque(block_id) and blocks.is_solid(block_id):
                self.damage_player(1, armor=False, cause='suffocation')
                return

    @property
    def defense(self):
        """Armor points of what the player wears, up to 20."""
        return sum(items.defense(piece) for piece in self.armor if piece)

    def _wear_armor(self, amount):
        for slot, piece in enumerate(self.armor):
            if piece and items.damage_tool(piece, max(1, int(amount) // 4)):
                self.armor[slot] = None
                self.sounds.play('break_tool')

    def damage_player(self, amount, ignore_cooldown=False, source=None, armor=True, cause=None, push=True,
                      attacker=False):
        """Hurt the player, pushing them away from ``source`` if given, unless not to ``push``.

        Armor doesn't help with falls, hunger or drowning, but its enchantments
        do, except with hunger. ``cause`` is the kind of damage, for the ones
        that only stop some. The difficulty changes the damage of an ``attacker``.
        """
        if attacker and amount > 0:
            difficulty = self.options['difficulty']
            amount = (0 if difficulty == options.PEACEFUL else min(amount, amount / 2.0 + 1) if difficulty == options.EASY
                      else amount * 1.5 if difficulty == options.HARD else amount)
        if self.is_creative or amount <= 0 or not self.alive:
            return
        if cause == 'fire' and potions.level(self.effects, 'fire_resistance'):
            return
        if not ignore_cooldown and self.hurt_cooldown > 0:
            return
        damage = int(math.ceil(amount))
        defense = self.defense if armor else 0
        magic = enchanting.protection(self.armor, cause) if cause != 'hunger' else 0
        if armor and any(self.armor):
            self._wear_armor(damage)
        if defense or magic:
            # Each point stops 4 %. What is left of a heart counts for the next hit.
            damage, self.armor_left = divmod(damage * (25 - defense) * (25 - magic) + self.armor_left, 625)
        self.health = max(0, self.health - damage)
        self.hurt_cooldown = 0.5
        # The view tilts away from the hit: to the right, unless it came from the right.
        self.hurt_time, self.hurt_side = HURT_SECONDS, 1.0
        if source is not None:
            angle = math.radians(self.rotation[0])
            dx, dz = source[0] - self.position[0], source[2] - self.position[2]
            if dx * math.cos(angle) + dz * math.sin(angle) > 0.1:
                self.hurt_side = -1.0
        if armor:
            # What armor can't stop doesn't tire either.
            self.exhaust('hurt')
        self.sounds.play('hurt')
        if source is not None and push and not self.flying:
            dx, dz = self.position[0] - source[0], self.position[2] - source[2]
            away = max(0.1, math.hypot(dx, dz))
            self.velocity[0] += dx / away * 5.0
            self.velocity[2] += dz / away * 5.0
            if self.on_ground:
                self.dy, self.on_ground = 4.0, False
        self.sleeping = None
        if self.health <= 0:
            self._die()

    @property
    def alive(self):
        return self.health > 0

    def _die(self):
        """Leave everything behind and ask whether to go on."""
        self.health = 0
        self.effects = {}
        self.riding = None
        if self.inventory_ui.open:
            # What was being moved goes back to the inventory, to fall with the rest.
            self._toggle_inventory()
        for stack in self.inventory + self.armor:
            if stack and stack.get('count', 1) > 0:
                self.drop_stack(self.position, stack)
                angle, speed = random.uniform(0, 2 * math.pi), random.uniform(0, 5)
                self.dropped_items[-1].update(
                    velocity=[math.cos(angle) * speed, 4.0, math.sin(angle) * speed], delay=THROW_DELAY)
        self.inventory, self.armor = [], [None] * 4
        self.orbs.drop(self.position, min(MOST_KEPT, self.level * 7))
        self.open_screen(DeathScreen(self, self.score))
        self.level = self.points = self.score = 0

    def gain_points(self, points):
        """Add experience points."""
        before = self.level
        self.level, self.points = add_points(self.level, self.points, points)
        self.score += points
        self.sounds.play('orb', vary=0.3)
        if self.level // 5 > before // 5:
            self.sounds.play('level_up')

    def respawn(self):
        self.open_screen(None)
        self._respawn()

    def _respawn(self):
        self.hurt_time = self.dead_for = 0.0
        self.health = self.max_health
        self.hunger = self.max_hunger
        self.saturation, self.exhaustion = START_SATURATION, 0.0
        self.effects = {}
        self.burning = 0.0
        self.air = MAX_AIR
        self.dy = 0
        self.hurt_cooldown = 0.0
        self.attack_cooldown = 0.0
        self.regen_timer = 0.0
        self.starve_timer = 0.0
        self.sleeping = None
        if self.model.dimension != OVERWORLD:
            self._change_dimension(OVERWORLD)
        self.portals = Portals(self)
        self.position = self._bed_spawn_point() or self._spawn_point()
        self.velocity = [0.0, 0.0, 0.0]
        self.fall_start_y = None
        self.mobs.remove_monsters()

    # ------------------------------------------------------------------
    # Beds
    # ------------------------------------------------------------------

    def _show_message(self, text):
        self.message, self.message_timer = text, 3.0

    def _lie_down(self, position):
        """Sleep in the bed at ``position`` if the night and the monsters allow it."""
        if self.model.dimension != OVERWORLD:
            # Nobody can sleep there.
            self.remove_block(position, harvest=False)
            self.explode(tuple(float(c) for c in position), 5.0, fire=True)
            return
        if not self.is_night():
            self._show_message('You can only sleep at night')
            return
        for mob in self.mobs.monsters():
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

    def ride_minecart(self, cart):
        self.riding = cart
        self.sprinting = False
        self.velocity = [0.0, 0.0, 0.0]
        self.sounds.play('step_wood' if cart['kind'] == 'boat' else 'step_metal', cart['pos'])

    def leave_minecart(self):
        cart, self.riding = self.riding, None
        if cart is None:
            return
        x, y, z = (self.boats if cart['kind'] == 'boat' else self.minecarts).exit_place(cart)
        self.position = (x, y + PLAYER_FEET, z)
        self.velocity = [0.0, 0.0, 0.0]
        self.dy, self.fall_start_y = 0, None

    def body(self):
        """Return the corners of the space the player takes up."""
        return physics.body(self.position, PLAYER_HALF_WIDTH, PLAYER_FEET, PLAYER_HEAD)

    # ------------------------------------------------------------------
    # Input
    # ------------------------------------------------------------------

    def _attack_mob(self, mob):
        if self.is_survival and self.attack_cooldown > 0:
            return
        held = self.held_stack
        # Fists hit twice as hard as in Minecraft.
        damage = 2
        if items.is_worn_by_use(held):
            kind = items.tool_kind(held)
            mat = items.tool_material(held)
            base = {"wood": 4, "stone": 5, "iron": 6, "diamond": 7, "gold": 4}.get(mat, 2)
            if kind == items.SWORD:
                damage = base
            elif kind == items.AXE:
                damage = max(2, base - 1)
            else:
                damage = max(2, base - 2)
            self._wear_held()
        damage = potions.hit(self.effects, damage)
        sharp = enchanting.extra_damage(held, mob['kind'])
        damage += sharp
        self.attack_cooldown = ATTACK_DELAY
        self.exhaust('attack')
        critical = self.dy < 0 and not self.on_ground and not self.flying and not self.fluids.depth(self.position)[0]
        if critical:
            # Hitting while falling hurts more.
            damage += (damage + 1) // 2
            self._sparkle('crit', mob)
        self.sounds.play('critical' if critical else 'hit', mob['pos'])
        if sharp:
            self._sparkle('magic_crit', mob)
        push = (1.5 if self.sprinting else 1.0) + items.enchantment(held, 'knockback') * 0.5
        self.mobs.hurt(mob, damage, self.position, push=push, by_player=True,
                       looting=items.enchantment(held, 'looting'))
        if items.enchantment(held, 'fire_aspect'):
            self.mobs.burn(mob, 4.0 * items.enchantment(held, 'fire_aspect'))
        self.sprinting = False

    def splash(self, position, strength=1.0):
        """Throw drops up and bubbles down where something falls in water."""
        x, y, z = position
        for _ in range(int(8 + 24 * strength)):
            self.particles.add('splash', (x + random.uniform(-0.6, 0.6), y + 0.1, z + random.uniform(-0.6, 0.6)),
                               (random.uniform(-1, 1), random.uniform(2, 5) * strength, random.uniform(-1, 1)),
                               size=0.05, seconds=random.uniform(0.4, 0.8))
            self.particles.add('bubble', (x + random.uniform(-0.6, 0.6), y - random.uniform(0.2, 1.0),
                                          z + random.uniform(-0.6, 0.6)), size=0.04, seconds=random.uniform(0.3, 0.8))

    def _sparkle(self, kind, mob):
        """Throw stars out of a mob hit hard."""
        x, y, z = mob['pos']
        height = self.mobs.body(mob)[1][1] - y
        for _ in range(12):
            self.particles.add(kind, (x, y + random.uniform(0.2, height), z),
                               [random.uniform(-3, 3), random.uniform(0, 4), random.uniform(-3, 3)],
                               size=0.07, seconds=random.uniform(0.3, 0.7))

    def puff(self, position, height, size=0.25, count=5, color=(255, 255, 255), spread=0.4):
        """Show a bit of smoke, as where a mob dies."""
        x, y, z = position
        self.explosions.append({'age': 0.0, 'color': color, 'puffs': [
            (x + random.uniform(-spread, spread), y + random.uniform(0.1, height), z + random.uniform(-spread, spread),
             random.uniform(0.6, 1.2) * size, random.uniform(0.8, 1.0)) for _ in range(count)]})

    def on_mouse_press(self, x, y, button, modifiers):
        if self.menu_screen is not None:
            self.menu_screen.click(*self.gui.to_gui(x, y), button)
            return
        if self.inventory_ui.open:
            self.mouse_pos = (x, y)
            action = self.controls.translate(-button)
            if action is not None and action > 0 and button not in (mouse.LEFT, mouse.RIGHT):
                # A button given to a key, such as the inventory, throwing or a hotbar slot.
                self._key_down(action, modifiers)
            else:
                # The left and right buttons always click, even when given to something else.
                self._click_inventory_at(x, y, -action if action is not None and action < 0 else button, modifiers)
            return

        if self.sleeping is not None:
            return

        if not self.exclusive:
            self.set_exclusive_mouse(True)
            return
        action = self.controls.translate(-button)
        if action is None:
            return
        if action > 0:
            self._key_down(action, modifiers)
            return
        self._mouse_down(-action, modifiers)

    def _click_inventory_at(self, x, y, button, modifiers):
        """Click a slot of the open inventory at a place of the window, or throw what is held outside it."""
        point = self.gui.to_gui(x, y)
        if not self.inventory_ui.handle_click(*point, button, bool(modifiers & key.MOD_SHIFT)):
            if self.cursor_stack and not self.inventory_ui.contains(*point):
                self._throw_cursor(button)

    def _mouse_down(self, button, modifiers):
        """Act on a mouse button, as the default bindings name it."""
        self.mouse_buttons.add(button)
        if button == mouse.MIDDLE:
            self._pick_block()
            return
        self.swing = 1.0
        self.repeat_timer = PLACE_DELAY if button == mouse.RIGHT else BREAK_DELAY
        vector = self.get_sight_vector()
        block, previous = self.aim()
        if button == mouse.RIGHT and self.online is not None and self.online.use(block):
            return

        mob = self.mobs.aimed(self.eye_position, vector, MOB_REACH)
        cart = None if mob else (self.minecarts.aimed(self.eye_position, vector, MOB_REACH) or
                                 self.boats.aimed(self.eye_position, vector, MOB_REACH))

        if button == mouse.RIGHT and mob and mob['kind'] == 'wolf':
            used = self.mobs.use_on_wolf(mob, self.held_stack)
            if used is not None:
                if used and self.is_survival:
                    self._use_one_held()
                return
        if button == mouse.RIGHT and mob and mob['kind'] == 'mooshroom' and self.held_stack and (
                self.held_stack['id'] == items.BOWL):
            # Mushroom stew, in a bowl.
            stew = items.make_stack(items.MUSHROOM_STEW)
            if self.is_survival:
                if self.held_stack['count'] == 1:
                    self.inventory[self.selected_slot] = stew
                else:
                    self._use_one_held()
                    self._give_or_drop(stew)
            self.sounds.play('fill', mob['pos'])
            return
        if button == mouse.RIGHT and mob and mob['kind'] in ('cow', 'mooshroom') and self.held_stack and (
                self.held_stack['id'] == items.BUCKET):
            if self.is_survival:
                self.inventory[self.selected_slot] = items.make_stack(items.MILK_BUCKET)
            self.sounds.play('fill', mob['pos'])
            return
        if button == mouse.RIGHT and mob and items.tool_kind(self.held_stack) == items.SHEAR:
            if self.mobs.shear(mob):
                self.sounds.play('shear', mob['pos'])
                self._wear_held()
            return
        if button == mouse.RIGHT and cart:
            if cart['kind'] == 'chest':
                self._toggle_inventory(chest=[cart])
            elif cart['kind'] == 'furnace':
                if self.minecarts.refuel(cart, self.held_stack, self.position) and self.is_survival:
                    self._use_one_held()
            elif self.riding is None and not self.sneaking:
                self.ride_minecart(cart)
            return
        if button == mouse.RIGHT and self.held_stack and self.held_stack['id'] == items.BOAT:
            if self.boats.place(self.eye_position, vector, 90.0 - self.rotation[0]) is not None and self.is_survival:
                self._use_one_held()
            return
        if button == mouse.RIGHT and block and self.held_stack and self.held_stack['id'] in minecarts.KINDS:
            if self.minecarts.place(block, self.held_stack['id'], self._facing()) is not None:
                if self.is_survival:
                    self._use_one_held()
                return
        if button == mouse.RIGHT:
            # Sneaking places blocks against the ones that could be used.
            if block and not (self.sneaking and self.held_stack):
                target = self.model.world.get(block)
                if target == blocks.CRAFTING_TABLE:
                    self._toggle_inventory(craft_size=3)
                    return
                if target == blocks.FURNACE:
                    self._toggle_inventory(craft_size=2, furnace_pos=block)
                    return
                if target == blocks.BREWING_STAND:
                    self._toggle_inventory(stand=block)
                    return
                if target == blocks.DISPENSER:
                    self._toggle_inventory(chest=[block])
                    return
                if target == blocks.NOTE_BLOCK:
                    music.tune(self, block)
                    return
                if target == blocks.JUKEBOX:
                    held = self.held_stack
                    empty = music.disc_in(self.model.world.state(block)[1]) is None
                    if self.jukeboxes.use(block, held):
                        if empty and self.is_survival:
                            self._use_one_held()
                        return
                if target == blocks.ENCHANTING_TABLE:
                    self._toggle_inventory(table=block)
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
                if target == blocks.CAKE:
                    self._eat_cake(block)
                    return
                if target == blocks.END_PORTAL_FRAME and self._put_eye(block):
                    return
                if target == blocks.DRAGON_EGG:
                    self._teleport_egg(block)
                    return
                if self.redstone.use(block):
                    return
                if placement.toggle(self.model, block, self._facing()):
                    self.sound_door(block)
                    return
            if self.held_stack and self.held_stack['id'] == items.FISHING_ROD:
                self.fishing.use()
                return
            if items.tool_kind(self.held_stack) == items.LIGHTER:
                self._strike(block, previous)
                return
            if (self._use_bucket(vector, block, previous) or self._fill_bottle(vector) or self._float_pad(vector)
                    or self._throw_potion() or self._throw_ball() or self._throw_eye()):
                return
            if block and self._try_farm(block, previous):
                return
            slot = items.armor_slot(self.held_stack) if self.held_stack else None
            if slot is not None:
                # Put it on, taking off what was there.
                self.inventory[self.selected_slot], self.armor[slot] = self.armor[slot], self.held_stack
                self.sounds.play('step_metal', volume=2.0)
                return
            if self._can_shoot():
                self.drawing = 0.0
                return
            if self._can_eat():
                self.eating = 0.0
                return
            self._try_place(block, previous)
        elif button == mouse.LEFT:
            if self.fireballs.hit_back(self.eye_position, vector, MOB_REACH):
                self.sounds.play('hit')
                return
            if mob:
                self._attack_mob(mob)
                return
            if cart:
                (self.boats if cart['kind'] == 'boat' else self.minecarts).hit(cart, vector)
                return
            if block and previous and self.fire.put_out(previous):
                return
            if block:
                if self.model.world.get(block) == blocks.NOTE_BLOCK:
                    music.play(self, block)
                if self.is_creative:
                    self._break_block(block)
                else:
                    self._start_mining(block)

    def on_mouse_release(self, x, y, button, modifiers):
        if self.menu_screen is not None:
            self.menu_screen.release(*self.gui.to_gui(x, y))
        action = self.controls.translate(-button)
        if action is None:
            return
        if action > 0:
            self._key_up(action)
            return
        self._mouse_up(-action)

    def _mouse_up(self, button):
        self.mouse_buttons.discard(button)
        if button == mouse.LEFT:
            self.mining_pos = None
            self.mining_progress = 0.0
            self.mining_target_hardness = 0.0

    def sound_door(self, position):
        """Play the sound of something that has just opened or closed."""
        block_id, meta = self.model.world.state(position)
        self.sounds.play(('iron_' if block_id == blocks.IRON_DOOR else 'door_')
                         + ('open' if meta & shapes.OPEN else 'close'), position)

    def _strike(self, block, previous):
        """Use flint and steel on a block."""
        if block is None:
            return
        self.sounds.play('ignite', block)
        if self.model.world.get(block) == blocks.TNT:
            self.ignite(block)
        elif previous is None or not self.fire.light(previous):
            return
        self._wear_held()

    def _use_bucket(self, vector, target, previous):
        """Fill or empty the held bucket. Return whether it is one."""
        held = self.held_stack
        item_id = held['id'] if held else None
        world = self.model.world
        if item_id == items.BUCKET:
            source, _ = self.model.hit_test(
                self.eye_position, vector, CREATIVE_REACH if self.is_creative else REACH, sources=True)
            liquid = world.get(source) if source else None
            full = [bucket for bucket, inside in items.BUCKETS.items() if inside == liquid]
            if not full:
                return True
            self.model.remove_block(source)
            result = full[0]
        elif item_id in items.BUCKETS:
            cells = placement.plan(world, items.BUCKETS[item_id], target, previous, self._facing())
            if cells is None:
                return True
            result = items.BUCKET
            if item_id == items.WATER_BUCKET and self.model.dimension == NETHER:
                # It boils away.
                x, y, z = cells[0][0]
                self.puff((x, y - 0.5, z), 1.0)
                self.sounds.play('fizz')
                if self.is_survival:
                    self.inventory[self.selected_slot] = items.make_stack(result)
                return True
            self.model.add_block(*cells[0])
        else:
            return False
        self.sounds.play('fill')
        if self.is_survival:
            self.inventory[self.selected_slot] = items.make_stack(result)
        return True

    def _fill_bottle(self, vector):
        """Fill one of the held bottles with water. Return whether it was possible."""
        held = self.held_stack
        if not held or held['id'] != items.GLASS_BOTTLE:
            return False
        reach = CREATIVE_REACH if self.is_creative else REACH
        source, _ = self.model.hit_test(self.eye_position, vector, reach, sources=True)
        if source is None or self.model.world.get(source) != blocks.WATER:
            return False
        self.sounds.play('fill')
        if self.is_survival:
            self._use_one_held()
        bottle = items.make_stack(potions.WATER)
        if self.held_stack is None:
            self.inventory[self.selected_slot] = bottle
        else:
            self._give_or_drop(bottle)
        return True

    def _float_pad(self, vector):
        """Put the held lily pad on still water. Return whether it is one."""
        held = self.held_stack
        if not held or held['id'] != blocks.LILY_PAD or held.get('kind', 'block') != 'block':
            return False
        reach = CREATIVE_REACH if self.is_creative else REACH
        source, _ = self.model.hit_test(self.eye_position, vector, reach, sources=True)
        if source is None or self.model.world.state(source) != (blocks.WATER, 0):
            return True
        above = (source[0], source[1] + 1, source[2])
        if self.model.world.get(above) not in (None, blocks.AIR):
            return True
        self.model.add_block(above, blocks.LILY_PAD)
        self.sounds.block('break', blocks.LILY_PAD, above, 0.7)
        if self.is_survival:
            self._use_one_held()
        return True

    def _throw_potion(self):
        """Throw the held splash potion. Return whether it is one."""
        potion = potions.of(self.held_stack)
        if potion is None or not potion.splash:
            return False
        x, y, z = self.eye_position
        self.splashes.throw((x, y - 0.1, z), self.rotation, self.held_stack['id'])
        self.sounds.play('throw')
        if self.is_survival:
            self._use_one_held()
        return True

    def _throw_eye(self):
        """Let the held eye of ender go to the nearest stronghold. Return whether it went."""
        if (self.held_stack is None or self.held_stack['id'] != items.EYE_OF_ENDER
                or self.model.dimension != OVERWORLD or not self.throwables.send_eye(self.eye_position)):
            return False
        self.sounds.play('throw')
        if self.is_survival:
            self._use_one_held()
        return True

    def _put_eye(self, cell):
        """Put the held eye of ender in a frame, which may light the portal. Return whether it did."""
        meta = self.model.world.state(cell)[1]
        if self.held_stack is None or self.held_stack['id'] != items.EYE_OF_ENDER or meta & shapes.EYE:
            return False
        self.model.add_block(cell, blocks.END_PORTAL_FRAME, meta | shapes.EYE)
        self.sounds.play('eye_place', cell)
        if self.is_survival:
            self._use_one_held()
        inside = strongholds.portal_inside(self.model.world, cell)
        for spot in inside:
            if self.model.world.get(spot) in (None, blocks.AIR) or self.model.world.get(spot) in blocks.REPLACEABLE:
                self.model.add_block(spot, blocks.END_PORTAL)
        if inside:
            self.sounds.play('portal_open', inside[4])
        return True

    def _throw_ball(self):
        """Throw the held snowball, egg or ender pearl. Return whether it is one."""
        if self.held_stack is None or self.held_stack['id'] not in (items.SNOWBALL, items.EGG, items.ENDER_PEARL):
            return False
        x, y, z = self.eye_position
        self.throwables.throw_from((x, y - 0.1, z), self.rotation, self.held_stack['id'])
        self.sounds.play('throw')
        if self.is_survival:
            self._use_one_held()
        return True

    def affect(self, potion, strength=1.0):
        """Have the player feel a potion. Splashes get weaker with the distance."""
        if potion.effect is None or strength <= 0 or not self.alive:
            return
        if potion.effect not in potions.INSTANT:
            if potion.seconds * strength > 1:
                potions.give(self.effects, potion.effect, potion.level, potion.seconds * strength)
            return
        health = potions.instant(potion.effect, potion.level, strength)
        if health > 0:
            self.health = min(self.max_health, self.health + health)
        else:
            self.damage_player(-health, ignore_cooldown=True, armor=False, cause='magic')

    def _tick_effects(self, dt):
        if not self.effects or not self.alive:
            return
        change = potions.wear_off(self.effects, dt)
        if change > 0:
            self.health = min(self.max_health, self.health + change)
        elif change < 0 and self.health > 1:
            # Poison never kills.
            self.damage_player(min(-change, self.health - 1), ignore_cooldown=True, armor=False, cause='magic')

    def _try_farm(self, block, previous):
        """Use a hoe, seeds or bone meal on a block. Return whether it worked."""
        held = self.held_stack
        if not held:
            return False
        if items.tool_kind(held) == items.HOE:
            if previous and previous[1] < block[1] or not self.farming.till(block):
                return False
            self.sounds.play('dig_gravel', block)
            self._wear_held()
            return True
        if held['id'] in SEEDS:
            used = self.farming.sow(block, held['id'])
        elif held['id'] == items.BONE_MEAL:
            used = self.farming.fertilize(block)
        else:
            return False
        if used:
            self.sounds.play('dig_grass', block)
        if used and self.is_survival:
            held['count'] -= 1
            if held['count'] <= 0:
                self._use_up_held()
        return used

    def is_player_in(self, cells):
        """Return whether the player takes up part of some cells."""
        low, high = self.body()
        return any(all(low[a] < cell[a] + 0.5 and high[a] > cell[a] - 0.5 for a in range(3)) for cell in cells)

    def _arrow_slot(self):
        return next((i for i, stack in enumerate(self.inventory) if stack and stack['id'] == items.ARROW), None)

    def _can_shoot(self):
        return items.tool_kind(self.held_stack) == items.BOW_KIND and (
            self.is_creative or self._arrow_slot() is not None)

    def _shoot(self):
        """Let go of the bow."""
        power, self.drawing = draw_power(self.drawing), None
        if power < 0.1:
            return
        x, y, z = self.eye_position
        bow = self.held_stack
        endless = items.enchantment(bow, 'infinity') > 0
        self.arrows.shoot((x, y - 0.1, z), self.get_sight_vector(), power * FULL_SPEED, spread=0.004,
                          critical=power >= 1, kept=self.is_survival and not endless,
                          power=items.enchantment(bow, 'power'), punch=items.enchantment(bow, 'punch'),
                          fire=items.enchantment(bow, 'flame') > 0)
        if self.is_survival and endless:
            self._wear_held()
        elif self.is_survival:
            slot = self._arrow_slot()
            self.inventory[slot]['count'] -= 1
            if self.inventory[slot]['count'] <= 0:
                self.inventory[slot] = None
            self._wear_held()

    def pick_up(self, stack):
        """Take one item from the world. Return whether it fits."""
        if self._room_for(stack) < stack['count']:
            return False
        self._give_item_stack(stack)
        self.sounds.play('pop', vary=0.25)
        return True

    def _can_drink(self):
        if self.held_stack and self.held_stack['id'] == items.MILK_BUCKET:
            return True
        potion = potions.of(self.held_stack)
        return potion is not None and not potion.splash

    def _can_eat(self):
        """Return whether the held item can be eaten or drunk now."""
        if self._can_drink():
            return True
        stack = self.held_stack
        return bool(stack and stack.get('kind') == 'item' and items.FOOD_VALUES.get(stack['id'])
                    and self.is_survival and (self.hunger < self.max_hunger or stack['id'] == items.GOLDEN_APPLE))

    def _eat(self):
        stack = self.held_stack
        if stack['id'] == items.MILK_BUCKET:
            # Milk takes away every effect.
            self.effects = {}
            if self.is_survival:
                self.inventory[self.selected_slot] = items.make_stack(items.BUCKET)
            return
        if self._can_drink():
            self.affect(potions.of(stack))
            # Harming may have left nothing in the hand.
            if self.is_survival and self.alive:
                self.inventory[self.selected_slot] = items.make_stack(items.GLASS_BOTTLE)
            return
        self.feed(*items.FOODS[stack['id']])
        chance, effect, level, seconds = items.FOOD_EFFECTS.get(stack['id'], (0, None, 0, 0))
        if random.random() < chance:
            potions.give(self.effects, effect, level, seconds)
        stack['count'] -= 1
        if stack['count'] <= 0:
            self._use_up_held()
        if stack['id'] == items.MUSHROOM_STEW:
            self._give_item_stack(items.make_stack(items.BOWL, 1))

    def feed(self, points, saturation):
        """Fill the hunger bar, and the saturation hidden behind it."""
        self.hunger = min(self.max_hunger, self.hunger + points)
        self.saturation = min(float(self.hunger), self.saturation + points * saturation * 2)

    def exhaust(self, action, amount=1.0):
        """Tire the player: it takes saturation first, then hunger."""
        if not self.is_survival:
            return
        self.exhaustion += EXHAUSTION[action] * amount
        while self.exhaustion >= EXHAUSTION_STEP:
            self.exhaustion -= EXHAUSTION_STEP
            if self.saturation > 0:
                self.saturation = max(0.0, self.saturation - 1)
            else:
                self.hunger = max(0, self.hunger - 1)

    def _turn_dials(self, dt):
        """Point compasses at the world spawn and turn clocks with the sun. Elsewhere they spin."""
        dials = self.gui.dials
        if self.model.dimension != OVERWORLD:
            self.dial_spin = getattr(self, 'dial_spin', 0.0) + dt * random.uniform(-3, 9)
            dials[items.COMPASS] = int(self.dial_spin * 5) % 32
            dials[items.CLOCK] = int(self.dial_spin * 7) % 64
            return
        if getattr(self.model, 'spawn', None) is None:
            self.model.spawn = self._spawn_point()
        dx, dz = self.model.spawn[0] - self.position[0], self.model.spawn[2] - self.position[2]
        # Straight ahead is picture 16, and they go round clockwise.
        target = math.degrees(math.atan2(dx, -dz)) if dx or dz else self.rotation[0]
        dials[items.COMPASS] = int(round((target - self.rotation[0]) / 360.0 * 32 + 16)) % 32
        # The first picture shows the sun at noon.
        dials[items.CLOCK] = int((self.time_of_day - 0.25) % 1.0 * 64)

    def _rod_tip(self):
        """Return where the fishing line leaves the rod in the player's hand."""
        x, y, z = self.eye_position
        look = self.get_sight_vector()
        angle = math.radians(self.rotation[0])
        right = math.cos(angle), math.sin(angle)
        return x + look[0] * 0.8 + right[0] * 0.6, y + look[1] * 0.8 - 0.03, z + look[2] * 0.8 + right[1] * 0.6

    def _eat_cake(self, cell):
        """Eat a slice of cake, if hungry. The sixth slice is the last."""
        if not self.is_survival or self.hunger >= self.max_hunger:
            return
        self.feed(CAKE_SLICE, 0.1)
        self.sounds.play('eat', cell)
        bites = self.model.world.state(cell)[1] + 1
        if bites >= CAKE_SLICES:
            self.model.remove_block(cell)
        else:
            self.model.set_meta(cell, bites)

    def _pick_block(self):
        """Hold the block the player looks at: a new stack in creative, or one already carried."""
        block, _ = self.aim()
        if block is None:
            return
        block_id = self.model.world.get(block)
        item_id = items.PICKS.get(block_id, block_id)
        if item_id in blocks.NOT_ITEMS:
            return
        for index, stack in enumerate(self.inventory[:HOTBAR_SLOTS]):
            if stack and stack['id'] == item_id:
                self._select_slot(index)
                return
        while len(self.inventory) < HOTBAR_SLOTS:
            self.inventory.append(None)
        if self.is_creative:
            free = [self.selected_slot] + list(range(HOTBAR_SLOTS))
            slot = next((i for i in free if self.inventory[i] is None), self.selected_slot)
            self.inventory[slot] = items.make_stack(item_id, 1)
            self._select_slot(slot)
            return
        for index, stack in enumerate(self.inventory):
            if stack and stack['id'] == item_id:
                held = self.inventory[self.selected_slot]
                self.inventory[self.selected_slot], self.inventory[index] = stack, held
                self._select_slot(self.selected_slot)
                return

    def throw(self, stack):
        """Drop a stack in front of the player."""
        x, y, z = self.eye_position
        ahead = self.get_sight_vector()
        self.drop_stack((x, y - 0.3, z), stack)
        self.dropped_items[-1].update(velocity=[c * 6.0 for c in ahead], delay=THROW_DELAY)
        self.dropped_items[-1]['velocity'][1] += 2.0
        self.sounds.play('throw')

    def _throw_from(self, slots, index, whole):
        """Throw one item, or all of them, from a slot."""
        stack = slots[index]
        if not stack:
            return
        if self.online is not None:
            self._show_message(NOT_YET)
            return
        count = stack['count'] if whole else 1
        self.throw(dict(stack, count=count))
        stack['count'] -= count
        if stack['count'] <= 0:
            slots[index] = None

    def _try_place(self, target, previous):
        """Place the held block. Return whether it could be done."""
        stack = self.held_stack
        block_id = items.PLACES.get(stack['id']) if stack else None
        if block_id is None:
            if not items.is_placeable_block(stack):
                return False
            block_id = stack['id']
        world = self.model.world
        cells = placement.plan(world, block_id, target, previous, self._facing(), self.rotation[1], self.rotation[0])
        if cells is None:
            return False
        if self._hits(self.bodies(), cells):
            # Don't place inside the player.
            return False
        for position, block_id, meta in cells:
            self.model.add_block(position, block_id, meta)
        self.sounds.block('break', cells[0][1], cells[0][0], 0.7)
        if self.is_survival:
            stack['count'] -= 1
            if stack['count'] <= 0:
                self._use_up_held()
        if cells[0][1] in (blocks.SIGN, blocks.WALL_SIGN):
            self.open_screen(SignScreen(self, cells[0][0]))
        elif cells[0][1] == blocks.PUMPKIN and self.online is None:
            self.mobs.build_golem(cells[0][0])
        return True

    def _facing(self):
        """Return the direction the player looks at, as numbered in ``shapes``."""
        return int(round(self.rotation[0] / 90.0)) % 4

    def _break_block(self, position):
        block_id = self.model.world.get(position)
        if block_id is None or not blocks.is_breakable(block_id):
            return
        self.sounds.block('break', block_id, position)
        self.particles.crumble(position, block_id)
        if self.online is not None and self.online.breaks(position):
            return
        tool = self.held_stack
        self.remove_block(position, harvest=True, tool=tool)
        self.exhaust('mine')
        if self.is_survival and block_id in ORE_POINTS and not items.enchantment(tool, 'silk_touch'):
            self.orbs.drop(position, random.randint(*ORE_POINTS[block_id]))
        if items.is_worn_by_use(self.held_stack):
            self._wear_held()

    def explode(self, center, power, fire=False):
        """Break blocks and hurt everyone around a point. Maybe leave it burning."""
        self.sounds.play('explode', center)
        world = self.model.world
        cells = explosion.broken_cells(world, center, power, random)
        hits = [(mob, explosion.impact(world, center, power, *self.mobs.body(mob))) for mob in self.mobs.all]
        hit = explosion.impact(world, center, power, *self.body())
        self.explosions.append({'age': 0.0, 'puffs': [
            tuple(c + random.uniform(-power, power) * 0.6 for c in center) + (
                random.uniform(0.6, 1.4), random.uniform(0.5, 1.0))
            for _ in range(14)]})
        dropped = len(self.dropped_items)
        for cell in cells:
            if world.get(cell) == blocks.TNT:
                self.ignite(cell, random.uniform(0.5, 1.5))
            elif cell in world:
                # Most of the blocks are lost, but never what chests hold.
                self.remove_block(cell, harvest=random.random() < 0.3)
        self._merge_drops(dropped)
        if fire:
            for cell in cells:
                if random.random() < 0.33 and shapes.collision_at(world, (cell[0], cell[1] - 1, cell[2])):
                    self.fire.light(cell)
        cells = [cell for cell in self.active_chest or [] if not isinstance(cell, dict)]
        for cell in cells + [self.active_furnace_pos, self.active_table, self.active_stand]:
            if cell is not None and cell not in world and self.inventory_ui.open:
                self._toggle_inventory()
        for mob, strength in hits:
            if strength > 0:
                self.mobs.hurt(mob, explosion.damage(strength, power), center)
        if hit > 0:
            self.dy = max(self.dy, hit * 8)
            self.damage_player(explosion.damage(hit, power), ignore_cooldown=True, cause='blast')

    def ignite(self, cell, fuse=4.0):
        """Light a block of TNT."""
        self.sounds.play('fuse', cell)
        self.remove_block(cell, harvest=False)
        self.lit_tnt.append({'pos': [float(c) for c in cell], 'speed': 3.0, 'fuse': fuse})

    def _tick_tnt(self, dt):
        for tnt in list(self.lit_tnt):
            if not self.model.is_loaded(normalize(tnt['pos'])):
                continue
            tnt['fuse'] -= dt
            if tnt['fuse'] <= 0:
                self.lit_tnt.remove(tnt)
                self.explode(tuple(tnt['pos']), TNT_POWER)
                continue
            tnt['speed'] = max(tnt['speed'] - GRAVITY * dt, -TERMINAL_VELOCITY)
            fall = tnt['speed'] * dt
            moved = physics.move(self.model.world, *physics.body(tnt['pos'], 0.49, 0.5, 0.48), (0, fall, 0))
            tnt['pos'][1] += moved[1]
            if moved[1] != fall:
                tnt['speed'] = 0.0

    def _merge_drops(self, first):
        """Join equal items dropped since ``first``, to have fewer of them."""
        merged = []
        for item in self.dropped_items[first:]:
            for other in merged:
                if self._can_stack(other['stack'], item['stack']):
                    self._stack_add(other['stack'], item['stack'])
            if item['stack']['count'] > 0:
                merged.append(item)
        self.dropped_items[first:] = merged

    # ------------------------------------------------------------------
    # Falling blocks
    # ------------------------------------------------------------------

    def _roll_drops(self, block_id, meta=0, tool=None):
        """Return what a block drops this time, including random amounts."""
        chance, some = random.random(), random.randint
        fortune = items.enchantment(tool, 'fortune')
        if items.enchantment(tool, 'silk_touch') and block_id in enchanting.WHOLE:
            return [block_id]

        def item(item_id, count=1):
            return [{'kind': items.ITEMS[item_id]['kind'], 'id': item_id, 'count': count}] if count else []

        saplings = {blocks.LEAVES: blocks.OAK_SAPLING, blocks.BIRCH_LEAVES: blocks.BIRCH_SAPLING,
                    blocks.SPRUCE_LEAVES: blocks.SPRUCE_SAPLING}
        if items.tool_kind(tool) == items.SHEAR and (
                block_id in blocks.LEAF_BLOCKS
                or block_id in (blocks.TALL_GRASS, blocks.FERN, blocks.DEAD_BUSH, blocks.COBWEB, blocks.VINE)):
            return [block_id]
        if block_id in saplings:
            if chance < 0.05:
                return [saplings[block_id]]
            return item(items.APPLE) if block_id == blocks.LEAVES and chance < 0.07 else []
        if block_id == blocks.GRAVEL and chance < 1.0 / (10 - 3 * fortune):
            return item(items.FLINT)
        if block_id == blocks.TALL_GRASS:
            return item(items.WHEAT_SEEDS) if chance < 0.125 else []
        if block_id in CROPS or block_id == blocks.NETHER_WART_PLANT:
            return [drop for found in crop_drops(block_id, meta) for drop in item(*found)]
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
            return item(fixed[0], enchanting.more_drops(block_id, fixed[1], fortune))
        drop = blocks.block_drop(block_id)
        return [drop] * enchanting.more_drops(block_id, 1, fortune) if drop else []

    def _make_drop(self, drop):
        if isinstance(drop, dict):
            kind = drop.get('kind', items.KIND_BLOCK)
            item_id = drop.get('id')
            count = drop.get('count', 1)
            if item_id is None:
                return None
            return items.make_stack(item_id, count, kind=kind)
        return items.make_stack(drop, 1, kind=items.KIND_BLOCK)

    def _spawn_dropped_item(self, position, drop):
        stack = self._make_drop(drop)
        if stack:
            self.drop_stack(position, stack)

    def drop_stack(self, position, stack):
        if self.online is not None:
            # shortcut: things on the ground are lost, until the server keeps them.
            return
        self.dropped_items.append({
            'pos': [float(v) for v in position],
            'stack': stack,
            'age': 0.0,
            'bob': random.random() * math.pi * 2,
            'velocity': [random.uniform(-1, 1), 2.0, random.uniform(-1, 1)],
            'delay': DROP_DELAY,
            'rest': 0.0,
        })

    def _tick_dropped_items(self, dt):
        px, py, pz = self.position
        for item in list(self.dropped_items):
            if not self.model.is_loaded(normalize(item['pos'])):
                continue
            if self.fire.burns(item['pos']):
                self.dropped_items.remove(item)
                self.sounds.play('fizz', item['pos'], 0.5)
                continue
            item['age'] += dt
            item['bob'] += dt * 3
            x, y, z = item['pos']
            dx, dy, dz = px - x, py - y, pz - z
            dist = math.sqrt(dx*dx + dy*dy + dz*dz)
            near = self.alive and dist < 3.0 and item['age'] > item['delay'] and self._room_for(item['stack']) > 0
            if near and dist < 1.6:
                item['stack']['count'] = self._give_item_stack(item['stack'])
                self.sounds.play('pop', vary=0.25)
            elif near:
                s = 3.0 * dt / max(0.1, dist)
                item['pos'] = [x + dx * s, y + dy * s, z + dz * s]
                item['rest'] = 0.0
            else:
                self._move_item(item, dt)
            # expire after 5 minutes
            if item['age'] > 300 or item['pos'][1] < -10 or item['stack']['count'] <= 0:
                self.dropped_items.remove(item)

    def _move_item(self, item, dt):
        """Let an item fly, fall and be carried by water."""
        item['rest'] -= dt
        if item['rest'] > 0:
            return
        velocity = item['velocity']
        liquid = blocks.is_liquid(self.model.world.get(normalize(item['pos'])))
        glide = (LIQUID_GLIDE if liquid else 0.98) ** (dt * 20)
        pull = self.fluids.current(item['pos']) if liquid else (0.0, 0.0)
        velocity[0] = velocity[0] * glide
        velocity[2] = velocity[2] * glide
        velocity[1] = max(velocity[1] - GRAVITY * dt, -SINK_SPEED if liquid else -TERMINAL_VELOCITY)
        wanted = ((velocity[0] + pull[0] * CURRENT_SPEED) * dt, velocity[1] * dt,
                  (velocity[2] + pull[1] * CURRENT_SPEED) * dt)
        moved = physics.move(self.model.world, *physics.body(item['pos'], *ITEM_BODY), wanted)
        item['pos'] = [c + d for c, d in zip(item['pos'], moved)]
        if moved[1] != wanted[1]:
            if velocity[1] < 0:
                slow = GROUND_GLIDE ** (dt * 20)
                velocity[0], velocity[2] = velocity[0] * slow, velocity[2] * slow
                if not liquid and abs(velocity[0]) + abs(velocity[2]) < 0.05:
                    # Lying still: only look again from time to time.
                    item['rest'] = 0.25
            velocity[1] = 0.0

    def _light_at(self, position):
        """Return the brightness (0-1) at a float position."""
        cell, light = normalize(position), self.model.light
        return shader.brightness(light.block_at(cell), light.sky_at(cell),
                                 self.daylight, renderer.ambient(self.model))

    def _draw_dropped_items(self):
        for item in self.dropped_items:
            entities.draw_dropped_item(self.gui, item, self._light_at(item['pos']))

    def _give_item_stack(self, stack):
        """Put a stack in the inventory. Return how many items didn't fit."""
        moving = dict(stack, count=stack.get('count', 1))
        self._pour(moving, self._slots_of('inv', 0)[0], range(INVENTORY_SLOTS))
        return moving['count']

    def _give_or_drop(self, stack):
        left = self._give_item_stack(stack)
        if left > 0:
            self.drop_stack(self.position, dict(stack, count=left))

    def _give_item(self, item_id, count=1):
        self._give_item_stack(items.make_stack(item_id, count, kind=items.KIND_BLOCK))

    def _start_mining(self, position):
        block_id = self.model.world.get(position)
        if block_id is None or not blocks.is_breakable(block_id):
            return
        if position != self.mining_pos:
            self.sounds.block('dig', block_id, position)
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
        efficiency = items.enchantment(held, 'efficiency')
        if efficiency and speed > 1:
            speed += efficiency ** 2 + 1
        if not items.enchantment(self.armor[0], 'aqua_affinity') and (
                self.fluids.depth(self.eye_position)[0] == blocks.WATER):
            speed *= 0.2
        return max(0.05, speed)

    def _tick_mining(self, dt):
        if not self.is_survival:
            return
        if self.mining_pos is None:
            if mouse.LEFT in self.mouse_buttons and self.exclusive:
                block, _ = self.aim()
                if block:
                    self._start_mining(block)
            return
        block_id = self.model.world.get(self.mining_pos)
        if block_id is None:
            self.mining_pos = None
            self.mining_progress = 0.0
            return
        # Must still be looking at the same block.
        focused, before = self.aim()
        if focused != self.mining_pos:
            self.mining_pos = None
            self.mining_progress = 0.0
            return
        if before is not None and random.random() < dt * 8:
            self.particles.chip(focused, [b - f for b, f in zip(before, focused)], block_id)
        hardness = max(0.05, blocks.hardness(block_id))
        speed = self._mining_speed(block_id)
        # Minecraft-ish: damage = speed / hardness / 30 per tick-frame scaled.
        self.mining_progress += (speed / hardness) * dt * 0.6
        if self.mining_progress >= 1.0:
            if self._mining_can_harvest(block_id):
                self._break_block(self.mining_pos)
            else:
                # Break without drop if wrong tool.
                self.sounds.block('break', block_id, self.mining_pos)
                self.particles.crumble(self.mining_pos, block_id)
                self.remove_block(self.mining_pos, harvest=False)
            self.mining_pos = None
            self.mining_progress = 0.0

    def on_mouse_motion(self, x, y, dx, dy):
        self.mouse_pos = (x, y)
        if self.exclusive:
            m = 0.15 * self.options['sensitivity'] / 100.0
            x, y = self.rotation
            x, y = x + dx * m, y + dy * m * (-1 if self.options['invert_mouse'] else 1)
            self.rotation = (x, max(-90, min(90, y)))

    def on_key_press(self, symbol, modifiers):
        action = self.controls.translate(symbol)
        if action == key.F11:
            self.set_option('fullscreen', not self.fullscreen)
            return
        if self.menu_screen is not None:
            self.menu_screen.key(symbol)
            return
        if self.inventory_ui.typing and symbol != key.ESCAPE:
            # Keys write in the search: see ``on_text``.
            return
        if action is None:
            return
        if action < 0:
            if self.inventory_ui.open:
                # A key given to a mouse button clicks where the pointer is.
                self._click_inventory_at(*self.mouse_pos, -action, modifiers)
            elif self.exclusive:
                self._mouse_down(-action, modifiers)
            return
        self._key_down(action, modifiers)

    def _key_down(self, symbol, modifiers):
        """Act on a key, as the default bindings name it."""
        if self.sleeping is not None and symbol not in (key.W, key.A, key.S, key.D):
            if symbol == key.ESCAPE:
                self.sleeping = None
            return
        if symbol in (key.LSHIFT, key.RSHIFT):
            self.sneak_toggled = not self.sneak_toggled
        elif symbol in (key.LCTRL, key.RCTRL):
            self.sprint_toggled = not self.sprint_toggled
        if symbol == key.ESCAPE:
            if self.inventory_ui.open:
                self._toggle_inventory()
            else:
                self.save_game()
                self.open_screen(PauseScreen(self))
        elif symbol == key.F1:
            self.hide_hud = not self.hide_hud
        elif symbol == key.F2:
            # Taken when the next frame is ready.
            self.wants_screenshot = True
        elif symbol == key.F3:
            self.show_debug = not self.show_debug
        elif symbol == key.F5:
            self.view = (self.view + 1) % 3
        elif symbol == key.E:
            self._toggle_inventory()
        elif symbol == key.T and self.online is not None and not self.inventory_ui.open:
            self.open_screen(ChatScreen(self))
        elif self.inventory_ui.open:
            self._inventory_key(symbol, modifiers)
        elif symbol in self.num_keys:
            self._select_slot(self.num_keys.index(symbol))
        elif symbol == key.Q:
            self._throw_from(*self._slots_of('inv', self.selected_slot), bool(modifiers & key.MOD_CTRL))
        else:
            self.keys_down.add(symbol)
            if symbol in (key.LSHIFT, key.RSHIFT) and self.riding is not None:
                self.leave_minecart()
            tapped = self.taps.pop(symbol, None) is not None
            if not tapped:
                self.taps[symbol] = DOUBLE_TAP
            self._update_strafe()
            if symbol == key.W and tapped:
                self.sprinting = True
            elif symbol == key.SPACE:
                self.jumping = True
                if tapped and self.is_creative:
                    self.flying = not self.flying
                    self.velocity[1] = 0.0
                elif self.on_ground and not self.flying:
                    self._jump()

    def _take_icon(self):
        """Keep what is seen, small and square, as the picture of the world in the list."""
        self.wants_icon = False
        image = pyglet.image.get_buffer_manager().get_color_buffer().get_image_data()
        pixels = np.frombuffer(image.get_data('RGBA', image.width * 4), np.uint8).reshape(image.height, image.width, 4)
        step = min(image.width, image.height) // ICON_SIZE
        if not step:
            return
        top, left = [(length - step * ICON_SIZE) // 2 for length in pixels.shape[:2]]
        square = pixels[top:top + step * ICON_SIZE, left:left + step * ICON_SIZE]
        small = square.reshape(ICON_SIZE, step, ICON_SIZE, step, 4).mean((1, 3)).astype(np.uint8)
        small[..., 3] = 255
        try:
            pyglet.image.ImageData(ICON_SIZE, ICON_SIZE, 'RGBA', small.tobytes()).save(
                str(storage.icon_path(self.world_id)))
        except OSError as exc:
            print('Could not save the picture of the world: %s' % exc, file=sys.stderr)

    def _take_screenshot(self):
        folder = 'screenshots'
        path = os.path.join(folder, time.strftime('%Y-%m-%d_%H.%M.%S.png'))
        try:
            os.makedirs(folder, exist_ok=True)
            pyglet.image.get_buffer_manager().get_color_buffer().save(path)
            self._show_message('Saved screenshot as %s' % path)
        except OSError as exc:
            self._show_message('Could not save the screenshot: %s' % exc)

    def _update_strafe(self):
        down = self.keys_down
        self.strafe = [(key.S in down) - (key.W in down), (key.D in down) - (key.A in down)]

    def on_text(self, text):
        if self.menu_screen is not None:
            self.menu_screen.type(text)
        elif self.inventory_ui.typing:
            self.inventory_ui.type(text)

    def on_text_motion(self, motion):
        if self.menu_screen is not None and motion == key.MOTION_BACKSPACE:
            self.menu_screen.backspace()
        elif self.inventory_ui.typing and motion == key.MOTION_BACKSPACE:
            self.inventory_ui.backspace()

    def _select_slot(self, index):
        self.selected_slot = index % HOTBAR_SLOTS
        self.item_name_timer = 2.0

    def on_mouse_scroll(self, x, y, scroll_x, scroll_y):
        if self.menu_screen is not None:
            self.menu_screen.scroll(scroll_y)
        elif self.inventory_ui.open:
            self.inventory_ui.scroll(scroll_y)
        elif scroll_y:
            # Slots go by whole steps of the wheel, made bigger or smaller.
            self.scrolled += scroll_y * self.options['scroll_sensitivity'] / 100.0
            steps = int(self.scrolled)
            if steps:
                self.scrolled -= steps
                self._select_slot((self.selected_slot - steps) % 9)

    def on_mouse_drag(self, x, y, dx, dy, buttons, modifiers):
        if self.menu_screen is not None:
            self.menu_screen.drag(*self.gui.to_gui(x, y))
            return
        if self.inventory_ui.open:
            self.inventory_ui.drag(self.gui.to_gui(x, y)[1])
        # Keep looking around while a button is held (mining).
        self.on_mouse_motion(x, y, dx, dy)

    def on_key_release(self, symbol, modifiers):
        action = self.controls.translate(symbol)
        if action is None:
            return
        if action < 0:
            self._mouse_up(-action)
            return
        self._key_up(action)

    def _key_up(self, symbol):
        self.keys_down.discard(symbol)
        self._update_strafe()
        if symbol == key.SPACE:
            self.jumping = False

    def on_resize(self, width, height):
        if not hasattr(self, 'gui'):
            # Shown while it is still being made, after the window to choose the Minecraft folder.
            return
        self.gui.resize(width, height)
        if self.menu_screen is not None:
            self.menu_screen.layout()
        if self.inventory_ui.open:
            self.inventory_ui.build()

    # ------------------------------------------------------------------
    # Inventory and crafting
    # ------------------------------------------------------------------

    def _toggle_inventory(self, craft_size=2, furnace_pos=None, chest=None, table=None, stand=None):
        if self.inventory_ui.open:
            # Close: return craft grid items and cursor to inventory.
            self._return_craft_items()
            if self.table_slot[0]:
                self._give_or_drop(self.table_slot[0])
                self.table_slot[0] = None
            self.active_table = self.active_stand = None
            if self.cursor_stack:
                self._give_or_drop(self.cursor_stack)
                self.cursor_stack = None
            if self.active_chest is not None and self._is_chest(self.active_chest[0]):
                self.sounds.play('chest_close', self._chest_place(self.active_chest[0]))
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
            self.active_table = table
            self.active_stand = stand
            self._update_offers()
            if chest is not None and self._is_chest(chest[0]):
                self.sounds.play('chest_open', self._chest_place(chest[0]))
            self.inventory_ui.open, self.inventory_ui.drawn = True, False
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
            'armor': self.armor,
            'furnace': furnace,
            'table': None if self.active_table is None else self.table_slot,
            'stand': None if self.active_stand is None else self.model.get_stand(self.active_stand),
            'offers': self.offers,
            'level': self.level,
            'chest': None if self.active_chest is None else [
                stack for cell in self.active_chest for stack in self._chest_slots(cell)],
            'cursor_stack': self.cursor_stack,
            'mouse_pos': self.mouse_pos,
        }

    def _chest_slots(self, chest):
        """Return the slots of a chest: a cell, or a minecart that carries it."""
        return chest['items'] if isinstance(chest, dict) else self.model.get_chest(chest)

    def _is_chest(self, chest):
        """Return whether something with slots is a chest, and not a dispenser."""
        return isinstance(chest, dict) or self.model.world.get(chest) == blocks.CHEST

    @staticmethod
    def _chest_place(chest):
        return chest['pos'] if isinstance(chest, dict) else chest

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

    def _throw_cursor(self, button):
        """Drop what the cursor holds outside of the window: all of it, or one."""
        slots = [self.cursor_stack]
        self._throw_from(slots, 0, button == mouse.LEFT)
        self.cursor_stack = slots[0]

    def _slots_of(self, kind, value):
        """Return the list or furnace that holds a slot, and its key there."""
        if kind == 'chest':
            cell, index = divmod(value, CHEST_SLOTS)
            return self._chest_slots(self.active_chest[cell]), index
        if kind == 'furnace':
            return self.model.get_furnace(self.active_furnace_pos), value
        if kind == 'craft':
            return self.craft_grid, value
        if kind == 'armor':
            return self.armor, value
        if kind == 'table':
            return self.table_slot, value
        if kind == 'stand':
            return self.model.get_stand(self.active_stand)['slots'], value
        while len(self.inventory) < INVENTORY_SLOTS:
            self.inventory.append(None)
        return self.inventory, value

    def _inventory_key(self, symbol, modifiers):
        """Throw what is under the mouse, or swap it with a hotbar slot."""
        hovered = self.inventory_ui.payload_at(*self.gui.to_gui(*self.mouse_pos))
        if hovered is None or self.cursor_stack is not None:
            return
        kind, value = hovered
        if kind == 'destroy':
            return
        if symbol in self.num_keys:
            bar, index = self._slots_of('inv', self.num_keys.index(symbol))
            if kind == 'pick':
                bar[index] = items.make_stack(value['id'], items.max_stack_size(value), kind=value['kind'])
            elif kind != 'result' and value != 'output':
                slots, place = self._slots_of(kind, value)
                if self._accepts(kind, value, bar[index]):
                    slots[place], bar[index] = bar[index], slots[place]
        elif symbol == key.Q and kind not in ('pick', 'result'):
            slots, place = self._slots_of(kind, value)
            self._throw_from(slots, place, bool(modifiers & key.MOD_CTRL))
        if kind == 'craft':
            self._update_craft_result()
        self._update_offers()
        self.inventory_ui.build()

    def _send_away(self, kind, value):
        """Move a stack to the other part of the window, as with a shift click."""
        bag = self._slots_of('inv', 0)[0]
        if kind == 'pick':
            self._give_item_stack(items.make_stack(value['id'], items.max_stack_size(value), kind=value['kind']))
            return
        if kind == 'result':
            # Craft as many as possible.
            made = self.craft_result
            while made and self.craft_result and self.craft_result['id'] == made['id'] and (
                    self._room_for(made) >= made['count']):
                self._give_item_stack(self.craft_result)
                self._use_up_craft()
            return
        slots, index = self._slots_of(kind, value)
        stack = slots[index]
        if not stack:
            return
        if kind != 'inv':
            before = stack['count']
            self._pour(stack, bag, range(INVENTORY_SLOTS))
            if kind == 'furnace' and index == 'output':
                self._reward_smelting(stack['id'], before - stack['count'])
        elif self.active_chest is not None:
            for cell in self.active_chest:
                chest = self._chest_slots(cell)
                self._pour(stack, chest, range(len(chest)))
        else:
            if self.active_furnace_pos is not None:
                furnace = self._slots_of('furnace', None)[0]
                if recipes.smelt(stack) is not None:
                    self._pour(stack, furnace, ('input',))
                elif recipes.fuel_time(stack) > 0:
                    self._pour(stack, furnace, ('fuel',))
            if self.active_stand is not None:
                stand = self.model.get_stand(self.active_stand)['slots']
                self._pour(stack, stand, [i for i in range(4) if self._accepts('stand', i, stack)])
            if self.active_table is not None and enchanting.can_enchant(stack):
                self._pour(stack, self.table_slot, (0,))
            elif items.armor_slot(stack) is not None:
                self._pour(stack, self.armor, (items.armor_slot(stack),))
            if stack['count'] > 0:
                self._pour(stack, bag, range(HOTBAR_SLOTS, INVENTORY_SLOTS) if index < HOTBAR_SLOTS
                           else range(HOTBAR_SLOTS))
        if stack['count'] <= 0:
            slots[index] = None
        if kind == 'craft':
            self._update_craft_result()

    def _room_for(self, stack):
        """Return how many items like these still fit in the inventory."""
        size = items.max_stack_size(stack)
        held = self._slots_of('inv', 0)[0]
        return sum(size if slot is None else size - slot['count'] if self._can_stack(slot, stack) else 0
                   for slot in held[:INVENTORY_SLOTS])

    def _pour(self, stack, slots, keys):
        """Move as much of a stack as fits: first onto equal ones, then into empty slots."""
        size = items.max_stack_size(stack)
        for key_ in keys:
            if stack['count'] > 0 and self._can_stack(slots[key_], stack):
                self._stack_add(slots[key_], stack)
        for key_ in keys:
            if stack['count'] > 0 and slots[key_] is None:
                # A copy keeps the wear of tools.
                slots[key_] = dict(stack, count=min(size, stack['count']))
                stack['count'] -= slots[key_]['count']

    def _inventory_click(self, kind, value, button, shift=False):
        """Handle a click on a slot of the open window."""
        if kind == 'offer':
            self._enchant(value)
        elif kind == 'destroy':
            if shift:
                # Everything, as in Minecraft.
                self.inventory.clear()
                self.armor[:] = [None] * 4
            self.cursor_stack = None
        elif shift and self.cursor_stack is None:
            self._send_away(kind, value)
        elif kind == 'pick':
            self._pick_from_palette(value, button)
        elif kind == 'result':
            self._inventory_take_craft(button)
        elif (kind, value) == ('furnace', 'output'):
            self._take_output(self._slots_of(kind, value)[0])
        elif not self._accepts(kind, value, self.cursor_stack):
            pass
        else:
            self._click_slot(*self._slots_of(kind, value), button)
            if kind == 'craft':
                self._update_craft_result()
        # Keep slot positions stable, dropping only the empty end.
        while self.inventory and self.inventory[-1] is None:
            self.inventory.pop()
        self._update_offers()
        self.inventory_ui.build()

    @staticmethod
    def _accepts(kind, value, stack):
        """Return whether a slot can hold a stack. Only a few are picky."""
        if not stack:
            return True
        if kind == 'armor':
            return items.armor_slot(stack) == value
        if kind == 'stand':
            return stack['id'] in potions.INGREDIENTS if value == 3 else potions.of(stack) is not None
        return kind != 'table' or enchanting.can_enchant(stack)

    def _update_offers(self):
        """Have the table choose again when there is something else on it."""
        stack = self.table_slot[0]
        if stack is self.offered:
            return
        self.offers, self.offered = [], stack
        if enchanting.can_enchant(stack):
            shelves = enchanting.count_shelves(self.model.world, self.active_table)
            self.offers = [(cost, enchanting.words()) for cost in enchanting.offers(shelves)]

    def _enchant(self, choice):
        """Pay for one of the choices of the table."""
        stack = self.table_slot[0]
        if choice >= len(self.offers) or not stack:
            return
        cost = self.offers[choice][0]
        if self.is_survival:
            if self.level < cost:
                return
            # Keep the same part of the bar.
            part = float(self.points) / points_to_next(self.level)
            self.level -= cost
            self.points = int(part * points_to_next(self.level))
        stack['enchants'] = enchanting.roll(stack, cost)
        self.offers = []
        self.sounds.play('enchant')

    def _tick_books(self, dt):
        """Open the books of the enchanting tables close to the player."""
        self.books_timer -= dt
        if self.books_timer <= 0:
            self.books_timer = 0.5
            cells = self.model.world.find(blocks.ENCHANTING_TABLE, self.position, 1)
            self.books = {cell: self.books.get(cell, 0.0) for cell in cells}
        for cell, opened in self.books.items():
            near = math.dist((cell[0], cell[1] + 1, cell[2]), self.position) < 3.5
            self.books[cell] = max(0.0, min(1.0, opened + (dt if near else -dt) * 2.5))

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
        before, item_id = output['count'], output['id']
        if self.cursor_stack is None:
            self.cursor_stack, furnace['output'] = output, None
        elif self._can_stack(self.cursor_stack, output) and self._stack_add(self.cursor_stack, output) <= 0:
            furnace['output'] = None
        self._reward_smelting(item_id, before - (furnace['output'] or {'count': 0})['count'])

    def _reward_smelting(self, item_id, count):
        """Give the experience for taking things out of a furnace."""
        if self.is_survival:
            self.orbs.drop(self.position, whole(SMELTING_POINTS.get(item_id, 0) * count))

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
        if self.cursor_stack is None:
            self.cursor_stack = dict(result)
        else:
            self.cursor_stack['count'] = self.cursor_stack.get('count', 0) + result.get('count', 1)
        self._use_up_craft()
        self.inventory_ui.build()

    def _use_up_craft(self):
        """Take one item from each cell of the crafting grid."""
        for i, cell in enumerate(self.craft_grid):
            if cell is not None:
                cell['count'] = cell.get('count', 1) - 1
                if cell['count'] <= 0:
                    left = recipes.REMAINDERS.get(cell['id'])
                    self.craft_grid[i] = items.make_stack(left) if left else None
        self._update_craft_result()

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
                        state['fuel'] = items.make_stack(items.BUCKET) if fuel['id'] == items.LAVA_BUCKET else None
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

    def _tick_stands(self, dt):
        for cell, stand in self.model.stands.items():
            if potions.tick_stand(stand, dt):
                self.sounds.play('brew', cell)
            # The bottles can be seen in it.
            seen = sum(1 << i for i, bottle in enumerate(stand['slots'][:3]) if bottle)
            block_id, meta = self.model.world.state(cell)
            if block_id == blocks.BREWING_STAND and meta != seen:
                self.model.set_meta(cell, seen)

    # ------------------------------------------------------------------
    # Mobs
    # ------------------------------------------------------------------

    def is_night(self):
        return sky.daylight(self.time_of_day) < 0.3

    def _drawn_mob(self, mob, along):
        """Return a mob as drawn: between where it was before the last tick and where it is, as the player."""
        was = self.mobs_were.get(id(mob))
        if was is None or sum((a - b) ** 2 for a, b in zip(was, mob['pos'])) > TELEPORT ** 2:
            return mob
        return dict(mob, pos=tuple(a + (b - a) * along for a, b in zip(was, mob['pos'])))

    def _draw_mobs(self):
        ahead = self.get_sight_vector()
        along = 1.0
        if len(self.track) >= 2:
            (start, _), (end, _) = self.track[-2:]
            # One tick behind, which is as far as what is kept of them reaches.
            along = min(1.0, max(0.0, (time.perf_counter() - end) / max(1e-6, end - start)))
        for mob in self.mobs.all + self.mobs.dying:
            mob = self._drawn_mob(mob, along)
            x, y, z = mob['pos']
            offset = [a - b for a, b in zip(mob['pos'], self.eye_position)]
            # Skip the ones behind the camera or lost in the fog. The giants of the End are seen from afar.
            giant = mob['kind'] in ('ender_dragon', 'end_crystal')
            if (sum(a * b for a, b in zip(offset, ahead)) > (-16 if giant else -2)
                    and math.hypot(offset[0], offset[2]) < min(512 if giant else 64, self.render_distance * 16)):
                entities.draw_mob(self.gui, mob, self._light_at((x, y + 0.5, z)))

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------

    def on_draw(self):
        most = self.options['max_fps']
        if most < options.FPS_RANGE[1]:
            now = time.perf_counter()
            self._skipped = now - self._last_frame < 0.9 / most
            if self._skipped:
                return
            self._last_frame = now
        if self.model is not None:
            # Before clearing, which fills the screen with the color of the distance.
            self._apply_sky()
        self.clear()
        if self.model is not None:
            self._draw_game()
            if self.wants_icon and self.menu_screen is None and time.time() - self.joined > ICON_SECONDS:
                self._take_icon()
        self.gui.begin()
        if self.model is not None and self.menu_screen is None:
            if not self.hide_hud:
                self._draw_hud()
            if self.inventory_ui.open:
                self.inventory_ui.draw(*self.gui.to_gui(*self.mouse_pos))
        if self.menu_screen is not None:
            self.menu_screen.draw(*self.gui.to_gui(*self.mouse_pos))
        self.gui.end()
        if self.wants_screenshot:
            self.wants_screenshot = False
            self._take_screenshot()

    @property
    def daylight(self):
        if self.model.dimension != OVERWORLD:
            return 0.0
        return sky.light(self.time_of_day) * (1 - self.weather.darkness())

    def _apply_sky(self):
        """Set the color of the distance and how far one can see."""
        if self.model.dimension == NETHER:
            renderer.apply_nether_view(self.render_distance)
        elif self.model.dimension == END:
            renderer.apply_end_view(self.render_distance)
        else:
            renderer.apply_fog_for_render_distance(self.render_distance)
            renderer.apply_sky_for_time(self._fog_color())

    def _fog_color(self):
        return self.weather.sky_color(sky.fog_color(self.time_of_day, self.render_distance, self.get_sight_vector()))

    def _camera(self):
        """Return where the camera looks and where it is: the eyes, or behind or in front of the player."""
        if not self.view or not self.alive:
            return self.rotation, self.drawn_eye
        sight = self.get_sight_vector()
        away = -1 if self.view == 1 else 1
        eye = self.drawn_eye
        reach = THIRD_PERSON_DISTANCE
        # Closer when a wall is in the way, so as not to see through it.
        for step in range(1, int(THIRD_PERSON_DISTANCE * 10) + 1):
            spot = [e + away * step * 0.1 * s for e, s in zip(eye, sight)]
            if any(blocks.is_solid(self.model.world.get(normalize([c + d for c, d in zip(spot, around)])) or 0)
                   for around in ((0, 0, 0), (0.2, 0, 0), (-0.2, 0, 0), (0, 0.2, 0), (0, -0.2, 0), (0, 0, 0.2),
                                  (0, 0, -0.2))):
                reach = max(0.0, step * 0.1 - 0.2)
                break
        position = tuple(e + away * reach * s for e, s in zip(eye, sight))
        x, y = self.rotation
        return (self.rotation if self.view == 1 else (x + 180, -y)), position

    def _draw_person(self, who, position, held):
        """Draw a player as seen from outside: the one of this game, which is the window, or an ``Other``."""
        x, y, z = position
        head = 180 - who.rotation[0]
        now = time.perf_counter()
        dt, who.body_turned = min(0.1, now - who.body_turned), now
        if who.body_yaw is None:
            who.body_yaw = head
        apart = (head - who.body_yaw + 180) % 360 - 180
        # Walking, the body turns to where the head looks; standing, only when the head goes too far.
        if who.bob_amount > 0.1:
            who.body_yaw += apart * min(1.0, dt * 10)
        elif abs(apart) > BODY_TWIST:
            who.body_yaw = head - math.copysign(BODY_TWIST, apart)
        armor = []
        for stack in who.armor:
            if stack is not None and items.LEATHER_ARMOR <= stack['id'] < items.DIAMOND_ARMOR + 4:
                material, piece = divmod(stack['id'] - items.LEATHER_ARMOR, 4)
                armor.append(models.armor_model(ARMOR_TEXTURES[material], piece))
        body = {'kind': 'player', 'pos': (x, y - PLAYER_FEET - who.crouch * 0.1, z), 'yaw': who.body_yaw,
                'head': (head - who.body_yaw + 180) % 360 - 180, 'tilt': -who.rotation[1],
                'walk': who.bob_phase / 3, 'stride': min(1.0, who.bob_amount * 1.5),
                'punch': math.sin(who.swing * math.pi), 'crouch': who.crouch, 'age': now % 1000, 'armor': armor}
        light = self._light_at((x, y + EYE_OFFSET, z))
        hand = None if held is None else lambda: entities.draw_held(self.gui, held, light)
        models.draw(self.gui, body, light, hand)

    def _draw_others(self, rotation):
        """Draw the other players, and their names over them, facing a camera with some ``rotation``."""
        near = [other for other in self.online.others.values()
                if math.dist(other.position, self.position) < min(64, self.render_distance * 16)]
        for other in near:
            self._draw_person(other, other.position, other.held)
        for other in near:
            x, y, z = other.position
            entities.draw_name(self.gui, other.name, (x, y + PLAYER_HEAD + 0.35 - other.crouch * 0.2, z), rotation)

    def _view_roll(self):
        """Return how far the view tilts, in degrees: for a moment after a hit, and a little once dead."""
        if not self.alive:
            # As Minecraft, over the 20 ticks a body takes to fall.
            return -(40 - 8000 / (min(20.0, self.dead_for * 20) + 200))
        if self.hurt_time <= 0:
            return 0.0
        return (math.sin((self.hurt_time / HURT_SECONDS) ** 4 * math.pi) * HURT_ROLL * self.hurt_side
                * self.options['damage_tilt'] / 100.0)

    def _draw_game(self):
        if self.moving_tiles is not None:
            self.moving_tiles.update(time.time())
        bob_amount = self.bob_amount if self.options['view_bobbing'] and not self.view else 0.0
        rotation, camera = self._camera()
        renderer.set_3d(
            self.width,
            self.height,
            rotation,
            camera,
            bob_amount=bob_amount,
            bob_phase=self.bob_phase,
            zoom=1 + (self.rush * 0.1 - (0.15 * draw_power(self.drawing) ** 2 if self.drawing is not None else 0))
            * self.options['fov_effects'] / 100.0,
            fov=self.options['fov'],
            roll=self._view_roll(),
            warp=self.portals.charge * PORTAL_WARP * self.options['distortion'] / 100.0,
            age=time.perf_counter(),
        )
        daylight = self.daylight
        liquid = self.fluids.depth(self.eye_position)[0]
        if liquid:
            renderer.apply_liquid_view(liquid == blocks.LAVA, daylight)
        elif self.model.dimension == OVERWORLD:
            sky.draw(self.gui, self.time_of_day, camera, self.render_distance, self.weather.sky_color,
                     self._fog_color(), 1 - self.weather.rain)
        renderer.draw_world(self.model, daylight, camera, self.render_distance)
        self._draw_mobs()
        if self.view and self.alive:
            self._draw_person(self, self.drawn_position, self.held_stack)
        for cart in self.minecarts.all:
            x, y, z = cart['pos']
            entities.draw_minecart(self.gui, cart, self._light_at((x, y + 0.5, z)))
        for boat in self.boats.all:
            x, y, z = boat['pos']
            models.draw(self.gui, boat, self._light_at((x, y + 0.5, z)))
        self._draw_dropped_items()
        for cell, lines in self.model.signs.items():
            if math.dist(cell, self.position) < 24:
                entities.draw_sign_text(self.gui, cell, *self.model.world.state(cell), lines)
        for cell, opened in self.books.items():
            x, y, z = cell
            entities.draw_book(self.gui, cell, opened, self.position, self._light_at((x, y + 1, z)))
        for orb in self.orbs.all:
            entities.draw_orb(self.gui, orb, self.rotation)
        if self.fishing.bobber is not None:
            entities.draw_bobber(self.gui, self.fishing.bobber['pos'], self._rod_tip(), self.rotation,
                                 self._light_at(self.fishing.bobber['pos']))
        for arrow in self.arrows.all:
            entities.draw_arrow(self.gui, arrow, self._light_at(arrow['pos']))
        for cell in self.spawners.waiting:
            if self.model.world.get(cell) == blocks.MOB_SPAWNER:
                entities.draw_spawner(self.gui, cell, self.spawners.kind(cell), self._light_at(cell))
        for ball in self.fireballs.all:
            entities.draw_fireball(self.gui, ball, self.rotation)
        for flask in self.splashes.all + self.throwables.all:
            entities.draw_flask(self.gui, flask, self.rotation, self._light_at(flask['pos']))
        for block in self.falling_blocks:
            entities.draw_falling_block(self.gui, block, self._light_at(block['pos']))
        for tnt in self.lit_tnt:
            entities.draw_tnt(self.gui, tnt, self._light_at(tnt['pos']))
        for smoke in self.explosions:
            entities.draw_explosion(self.gui, smoke, self.rotation)
        self.particles.draw(self.gui, self.rotation, self._light_at)
        renderer.draw_translucent(self.model, daylight)
        if self.model.dimension == OVERWORLD and not liquid:
            self.clouds.draw(camera, self.time_of_day, self.weather.sky_color, self._fog_color())
        if self.online is not None:
            self._draw_others(rotation)
        self.weather.draw(self.gui, self.eye_position, time.time() % 1000, max(0.2, daylight))
        if liquid:
            self._apply_sky()

        focused, _ = self.aim()
        if self.menu_screen is None and not self.hide_hud and focused is not None:
            renderer.draw_block_outline(focused, shapes.selection_at(self.model.world, focused))
        if self.mining_pos is not None and self.mining_progress > 0:
            crack = self._crack_texture()
            if crack is not None:
                renderer.draw_breaking(
                    self.mining_pos, shapes.selection_at(self.model.world, self.mining_pos), crack)
        if self.menu_screen is None and not self.hide_hud and not self.view:
            entities.draw_hand(self.gui, self.shown_stack, bob_amount, self.bob_phase,
                               1 - self.swing if self.swing else 0.0, self._light_at(self.eye_position),
                               None if self.eating is None else min(1.0, self.eating / EATING_SECONDS),
                               draw_power(self.drawing) if self.drawing is not None else 0.0, self.lowered,
                               [r - h for r, h in zip(self.rotation, self.hand_rotation)])

    def _crack_texture(self):
        """Return the crack texture for the current mining progress, or None."""
        stage = min(9, int(self.mining_progress * 10))
        return self.gui.texture('block/destroy_stage_%d' % stage)

    def _draw_hud(self):
        held = self.held_stack
        if self.portals.charge > 0:
            self.hud.draw_portal(self.portals.charge)
        if self.burning > 0:
            self.hud.draw_flames()
        self.hud.draw(
            self.inventory,
            self.selected_slot,
            health=self.health if self.is_survival else None,
            hunger=self.hunger if self.is_survival else None,
            air=self.air / MAX_AIR * 20 if self.is_survival and self.air < MAX_AIR else None,
            armor=self.defense,
            level=self.level,
            progress=float(self.points) / points_to_next(self.level),
            effects=self.effects,
            item_name=items.stack_name(held) if held and self.item_name_timer > 0 else None,
        )
        if self.mining_pos is not None and self._crack_texture() is None:
            self.hud.draw_mining_bar(self.mining_progress)
        if held and held['id'] == items.MAP and held.get('map') in self.maps.all:
            self.hud.draw_map(self.maps, held['map'], self.position, self.rotation[0],
                              self.maps.all[held['map']]['dimension'] == self.model.dimension)
        if self.online is not None:
            self.hud.draw_chat(self.online.lines)
            if key.TAB in self.keys_down:
                self.hud.draw_players(self.online.names())
        if self.message_timer > 0:
            self.hud.draw_message(self.message)
        if self.options['subtitles']:
            self.hud.draw_subtitles(self.sounds.heard)
        dragon = next((m for m in self.mobs.all + self.mobs.dying if m['kind'] == 'ender_dragon'), None)
        if dragon is not None and math.dist(dragon['pos'], self.position) < 256:
            self.hud.draw_boss('Ender Dragon', max(0.0, dragon['health']) / MOB_KINDS['ender_dragon'].health)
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
            'Dimension: %s' % self.model.dimension.title(),
            'Seed: %s' % self.seed,
            'Sections: %d/%d  Chunks: %d' % (self.model.meshes.count() + (len(self.model.world.chunks),)),
        ]
