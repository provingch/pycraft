"""Block registry.

The world stores block IDs (integers) instead of raw texture coordinates.
Add new blocks by calling ``register_block`` or by extending ``BLOCKS``.
"""

from .geometry import tex_coords

AIR = 0
GRASS = 1
SAND = 2
BRICK = 3
STONE = 4
LEAVES = 5

BLOCKS = {
    AIR: {
        "name": "Air",
        "texture": None,
        "solid": False,
        "breakable": False,
    },
    GRASS: {
        "name": "Grass",
        "texture": tex_coords((1, 0), (0, 1), (0, 0)),
        "solid": True,
        "breakable": True,
    },
    SAND: {
        "name": "Sand",
        "texture": tex_coords((1, 1), (1, 1), (1, 1)),
        "solid": True,
        "breakable": True,
    },
    BRICK: {
        "name": "Brick",
        "texture": tex_coords((2, 0), (2, 0), (2, 0)),
        "solid": True,
        "breakable": True,
    },
    STONE: {
        "name": "Stone",
        "texture": tex_coords((2, 1), (2, 1), (2, 1)),
        "solid": True,
        "breakable": False,
    },
    LEAVES: {
        "name": "Leaves",
        "texture": tex_coords((3, 0), (3, 0), (3, 0)),
        "solid": True,
        "breakable": True,
    },
}

# Default hotbar contents.
INVENTORY = [BRICK, GRASS, SAND, STONE, LEAVES]


def register_block(block_id, name, texture, solid=True, breakable=True):
    """Register (or replace) a block definition in the registry."""
    BLOCKS[block_id] = {
        "name": name,
        "texture": texture,
        "solid": solid,
        "breakable": breakable,
    }


def texture(block_id):
    """Return the texture coordinates for a block ID."""
    return BLOCKS[block_id]["texture"]


def name(block_id):
    """Return the display name for a block ID."""
    return BLOCKS[block_id]["name"]


def is_solid(block_id):
    """Return whether a block collides with the player."""
    return BLOCKS[block_id]["solid"]


def is_breakable(block_id):
    """Return whether the player can break this block."""
    return BLOCKS[block_id]["breakable"]
