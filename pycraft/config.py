"""Global configuration constants."""

import math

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

# Rendering / UI.
TEXTURE_PATH = 'texture.png'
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
