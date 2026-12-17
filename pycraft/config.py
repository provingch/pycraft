"""Global configuration constants."""

import math
import os

TICKS_PER_SEC = 60

# World sectors are SECTOR_SIZE x SECTOR_SIZE blocks.
SECTOR_SIZE = 16

# Movement.
WALKING_SPEED = 5
FLYING_SPEED = 15
SPRINT_MULTIPLIER = 1.8

# Physics.
GRAVITY = 20.0
MAX_JUMP_HEIGHT = 1.0
JUMP_SPEED = math.sqrt(2 * GRAVITY * MAX_JUMP_HEIGHT)
TERMINAL_VELOCITY = 50
PLAYER_HEIGHT = 2
# Standing, the player's position is 1.25 blocks above the ground. This puts
# the eyes at 1.62, as in Minecraft.
EYE_OFFSET = 0.37
# Room kept between the player's position and a ceiling, for the raised eyes.
CEILING_PAD = -0.05

# World.
WORLD_HEIGHT = 128
SEA_LEVEL = 63
SEED = int(os.environ.get('PYCRAFT_SEED', '1'))
SAVE_DIR = 'saves'

# Time (Minecraft-like: 20 min day)
DAY_LENGTH_SECONDS = 20 * 60

# Game modes.
MODE_SURVIVAL = 'survival'
MODE_CREATIVE = 'creative'

# Rendering / UI.
TEXTURE_PATH = 'texture.png'
ATLAS_GRID = 16  # 16x16 tiles in the atlas built from the Minecraft jar
MENU_FONT_NAME = 'DejaVu Sans Mono'
RENDER_DISTANCES = [2, 3, 4, 6, 8, 12]

# Neighbor offsets used for exposure, collisions and updates.
FACES = [
    (0, 1, 0),
    (0, -1, 0),
    (-1, 0, 0),
    (1, 0, 0),
    (0, 0, 1),
    (0, 0, -1),
]
