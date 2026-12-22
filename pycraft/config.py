"""Global configuration constants."""

import math
import os

TICKS_PER_SEC = 60

# World sectors are SECTOR_SIZE x SECTOR_SIZE blocks.
SECTOR_SIZE = 16

# Movement.
# Blocks per second, as in Minecraft.
WALKING_SPEED = 4.317
FLYING_SPEED = 10.92
CLIMB_SPEED = 7.5
SPRINT_MULTIPLIER = 1.3
SNEAK_MULTIPLIER = 0.3
# Speed left after a twentieth of a second without pushing: on the ground, in
# the air and in liquids.
GROUND_GLIDE, AIR_GLIDE, LIQUID_GLIDE = 0.546, 0.91, 0.8
# Extra speed of a jump while sprinting.
SPRINT_JUMP = 1.9

# Physics.
GRAVITY = 28.0
MAX_JUMP_HEIGHT = 1.25
JUMP_SPEED = math.sqrt(2 * GRAVITY * MAX_JUMP_HEIGHT)
TERMINAL_VELOCITY = 50
# In water: rising with the jump key, sinking, climbing out and being carried.
SWIM_SPEED = 3.0
SINK_SPEED = 2.0
LEAP_SPEED = 6.5
CURRENT_SPEED = 1.4
# Seconds without breathing before getting hurt.
MAX_AIR = 15.0
# The player's position is a point of the body: its distance to the feet, to the
# top of the head and to the sides.
# Exhaustion: every 4 points take one of saturation, or of hunger when there is none (as in 1.0).
EXHAUSTION_STEP = 4.0
EXHAUSTION = {
    'walk': 0.01, 'sprint': 0.1, 'swim': 0.015,  # each block
    'jump': 0.2, 'sprint_jump': 0.8, 'mine': 0.025, 'attack': 0.3, 'hurt': 0.3, 'heal': 3.0,
    'hunger_effect': 0.5,  # each second
}
START_SATURATION = 5.0
PLAYER_FEET = 1.25
PLAYER_HEAD = 0.55
PLAYER_HALF_WIDTH = 0.25
# The eyes are 1.62 above the feet, as in Minecraft.
EYE_OFFSET = 0.37

# World.
WORLD_HEIGHT = 128
SEA_LEVEL = 63
OVERWORLD, NETHER, END = 'overworld', 'nether', 'end'
SEED = int(os.environ.get('PYCRAFT_SEED', '1'))
SAVE_DIR = 'saves'

# Time (Minecraft-like: 20 min day)
DAY_LENGTH_SECONDS = 20 * 60

# Game modes.
MODE_SURVIVAL = 'survival'
MODE_CREATIVE = 'creative'

# The version of PyCraft: everything of Minecraft 1.0.
VERSION = '1.0.0'

# Rendering / UI.
ATLAS_GRID = 32  # 32x32 tiles in the atlas built from the Minecraft jar
MENU_FONT_NAME = 'DejaVu Sans Mono'
RENDER_DISTANCES = [2, 3, 4, 6, 8, 12, 16, 20, 24]

# Neighbor offsets used for exposure, collisions and updates.
FACES = [
    (0, 1, 0),
    (0, -1, 0),
    (-1, 0, 0),
    (1, 0, 0),
    (0, 0, 1),
    (0, 0, -1),
]

# Slots of the player's inventory, hotbar included, of a chest and of a dispenser.
INVENTORY_SLOTS = 36
CHEST_SLOTS = 27
DISPENSER_SLOTS = 9
