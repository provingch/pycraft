"""Block registry.

The world stores block IDs (integers) instead of raw texture coordinates.
Add new blocks by calling ``register_block`` or by extending ``BLOCKS``.

Texture specs are (top, bottom, side[, front]) atlas coordinates and are resolved lazily
so the atlas grid can be switched (fallback 4x4 vs jar 8x8).
"""

from .geometry import tex_coords

AIR = 0
GRASS = 1
SAND = 2
BRICK = 3
STONE = 4
LEAVES = 5
DIRT = 6
COBBLESTONE = 7
OAK_LOG = 8
OAK_PLANKS = 9
BEDROCK = 10
GRAVEL = 11
COAL_ORE = 12
IRON_ORE = 13
GOLD_ORE = 14
DIAMOND_ORE = 15
REDSTONE_ORE = 16
GLASS = 17
OBSIDIAN = 18
SNOW_BLOCK = 19
CACTUS = 20
CLAY = 21
ICE = 22
SANDSTONE = 23
NETHERRACK = 24
SOUL_SAND = 25
GLOWSTONE = 26
WHITE_WOOL = 27
CRAFTING_TABLE = 28
FURNACE = 29
BOOKSHELF = 30
MOSSY_COBBLESTONE = 31
IRON_BLOCK = 32
GOLD_BLOCK = 33
DIAMOND_BLOCK = 34
LAPIS_BLOCK = 35
LAPIS_ORE = 36
TNT = 37
PUMPKIN = 38
MELON = 39
END_STONE = 40
NETHER_BRICKS = 41
MYCELIUM = 42
BROWN_MUSHROOM = 43
RED_MUSHROOM = 44
POPPY = 45
DANDELION = 46
OAK_SAPLING = 47
WATER = 48
LAVA = 49
SPONGE = 50
TORCH = 51

# Texture specs use atlas (col,row) coordinates.
# None means non-rendered (air).
BLOCKS = {}


def _def(block_id, name, tex_spec, solid=True, breakable=True, transparent=False,
         hardness=1.0, drop=None, gravity=False, luminous=0, item=False,
         preferred_tool=None, min_tool_level=0, min_tool_kind=None, shape="cube"):
    BLOCKS[block_id] = {
        "name": name,
        "tex_spec": tex_spec,
        "texture": None,
        "solid": solid,
        "breakable": breakable,
        "transparent": transparent,
        "hardness": hardness,
        "drop": block_id if drop is None else drop,
        "gravity": gravity,
        "luminous": luminous,
        "item": item,
        "preferred_tool": preferred_tool,
        "min_tool_level": min_tool_level,
        "min_tool_kind": min_tool_kind,
        "shape": shape,
    }


_def(AIR, "Air", None, solid=False, breakable=False, transparent=True, hardness=0, drop=None)
_def(GRASS, "Grass", ((1, 0), (0, 1), (0, 0)), drop=DIRT)
_def(DIRT, "Dirt", ((0, 1), (0, 1), (0, 1)))
_def(SAND, "Sand", ((1, 1), (1, 1), (1, 1)), gravity=True)
_def(BRICK, "Bricks", ((2, 0), (2, 0), (2, 0)))
_def(STONE, "Stone", ((2, 1), (2, 1), (2, 1)), hardness=1.5, drop=COBBLESTONE)
_def(COBBLESTONE, "Cobblestone", ((3, 1), (3, 1), (3, 1)), hardness=2.0)
_def(LEAVES, "Oak Leaves", ((3, 0), (3, 0), (3, 0)), transparent=True, hardness=0.2, drop=None)
_def(OAK_LOG, "Oak Log", ((4, 1), (4, 1), (4, 0)), hardness=2.0)
_def(OAK_PLANKS, "Oak Planks", ((5, 0), (5, 0), (5, 0)), hardness=2.0)
_def(BEDROCK, "Bedrock", ((5, 1), (5, 1), (5, 1)), breakable=False, hardness=-1)
_def(GRAVEL, "Gravel", ((6, 0), (6, 0), (6, 0)), gravity=True)
_def(COAL_ORE, "Coal Ore", ((6, 1), (6, 1), (6, 1)), hardness=3.0, drop={"kind": "item", "id": 101, "count": 1})
_def(IRON_ORE, "Iron Ore", ((7, 0), (7, 0), (7, 0)), hardness=3.0)
_def(GOLD_ORE, "Gold Ore", ((7, 1), (7, 1), (7, 1)), hardness=3.0)
_def(DIAMOND_ORE, "Diamond Ore", ((0, 2), (0, 2), (0, 2)), hardness=3.0, drop={"kind": "item", "id": 108, "count": 1})
_def(REDSTONE_ORE, "Redstone Ore", ((0, 3), (0, 3), (0, 3)), hardness=3.0, drop={"kind": "item", "id": 109, "count": 1})
_def(GLASS, "Glass", ((1, 2), (1, 2), (1, 2)), transparent=True, hardness=0.3, drop=None)
_def(OBSIDIAN, "Obsidian", ((3, 2), (3, 2), (3, 2)), hardness=50.0)
_def(SNOW_BLOCK, "Snow", ((3, 3), (3, 3), (3, 3)), hardness=0.2)
_def(CACTUS, "Cactus", ((4, 3), (4, 3), (4, 2)), transparent=True, hardness=0.4)
_def(CLAY, "Clay", ((5, 2), (5, 2), (5, 2)), hardness=0.6)
_def(ICE, "Ice", ((5, 3), (5, 3), (5, 3)), transparent=True, hardness=0.5, drop=None)
_def(SANDSTONE, "Sandstone", ((6, 2), (7, 2), (6, 3)), hardness=0.8)
_def(NETHERRACK, "Netherrack", ((7, 3), (7, 3), (7, 3)), hardness=0.4)
_def(SOUL_SAND, "Soul Sand", ((0, 4), (0, 4), (0, 4)), hardness=0.5)
_def(GLOWSTONE, "Glowstone", ((0, 5), (0, 5), (0, 5)), hardness=0.3, luminous=15)
_def(WHITE_WOOL, "White Wool", ((1, 4), (1, 4), (1, 4)), hardness=0.8)
_def(CRAFTING_TABLE, "Crafting Table", ((3, 5), (5, 0), (4, 4), (4, 5)), hardness=2.5)
_def(FURNACE, "Furnace", ((6, 4), (6, 4), (5, 4), (5, 5)), hardness=3.5)
_def(BOOKSHELF, "Bookshelf", ((5, 0), (5, 0), (6, 5)), hardness=1.5)
_def(MOSSY_COBBLESTONE, "Mossy Cobblestone", ((7, 4), (7, 4), (7, 4)), hardness=2.0)
_def(IRON_BLOCK, "Iron Block", ((0, 6), (0, 6), (0, 6)), hardness=5.0)
_def(GOLD_BLOCK, "Gold Block", ((0, 7), (0, 7), (0, 7)), hardness=3.0)
_def(DIAMOND_BLOCK, "Diamond Block", ((1, 6), (1, 6), (1, 6)), hardness=5.0)
_def(LAPIS_BLOCK, "Lapis Block", ((1, 7), (1, 7), (1, 7)), hardness=3.0)
_def(LAPIS_ORE, "Lapis Ore", ((2, 6), (2, 6), (2, 6)), hardness=3.0, drop={"kind": "item", "id": 110, "count": 1})
_def(TNT, "TNT", ((3, 6), (3, 7), (2, 7)), hardness=0.0)
_def(PUMPKIN, "Pumpkin", ((4, 7), (4, 7), (4, 6)), hardness=1.0)
_def(MELON, "Melon", ((5, 7), (5, 7), (5, 6)), hardness=1.0)
_def(END_STONE, "End Stone", ((6, 6), (6, 6), (6, 6)), hardness=3.0)
_def(NETHER_BRICKS, "Nether Bricks", ((6, 7), (6, 7), (6, 7)), hardness=2.0)
_def(MYCELIUM, "Mycelium", ((7, 6), (0, 1), (7, 7)), hardness=0.6, drop=DIRT)
_def(BROWN_MUSHROOM, "Brown Mushroom", ((1, 5), (1, 5), (1, 5)), solid=False, hardness=0.0, transparent=True, shape="cross")
_def(RED_MUSHROOM, "Red Mushroom", ((2, 4), (2, 4), (2, 4)), solid=False, hardness=0.0, transparent=True, shape="cross")
_def(POPPY, "Poppy", ((2, 5), (2, 5), (2, 5)), solid=False, hardness=0.0, transparent=True, shape="cross")
_def(DANDELION, "Dandelion", ((3, 4), (3, 4), (3, 4)), solid=False, hardness=0.0, transparent=True, shape="cross")
_def(OAK_SAPLING, "Oak Sapling", ((1, 3), (1, 3), (1, 3)), solid=False, hardness=0.0, transparent=True, shape="cross")
_def(WATER, "Water", ((2, 2), (2, 2), (2, 2)), solid=False, breakable=False, transparent=True, hardness=-1, drop=None)
_def(LAVA, "Lava", ((2, 3), (2, 3), (2, 3)), solid=False, breakable=False, transparent=True, hardness=-1, drop=None, luminous=15)
_def(SPONGE, "Sponge", ((1, 1), (1, 1), (1, 1)), hardness=0.6)  # placeholder texture
_def(TORCH, "Torch", ((7, 5), (7, 5), (7, 5)), solid=False, transparent=True, hardness=0.0, luminous=14,
     shape="torch")

# Mining defaults (simplified Minecraft 1.0-like rules).
_PICKAXE_BLOCKS = {
    STONE: (1, "pickaxe"), COBBLESTONE: (1, "pickaxe"), BRICK: (1, "pickaxe"),
    COAL_ORE: (1, "pickaxe"), IRON_ORE: (2, "pickaxe"), GOLD_ORE: (2, "pickaxe"),
    DIAMOND_ORE: (3, "pickaxe"), REDSTONE_ORE: (3, "pickaxe"), LAPIS_ORE: (2, "pickaxe"),
    SANDSTONE: (1, "pickaxe"), NETHERRACK: (1, "pickaxe"), NETHER_BRICKS: (1, "pickaxe"),
    END_STONE: (1, "pickaxe"), MOSSY_COBBLESTONE: (1, "pickaxe"), FURNACE: (1, "pickaxe"),
    IRON_BLOCK: (2, "pickaxe"), GOLD_BLOCK: (2, "pickaxe"), DIAMOND_BLOCK: (3, "pickaxe"),
    LAPIS_BLOCK: (2, "pickaxe"), OBSIDIAN: (4, "pickaxe"), ICE: (0, "pickaxe"),
}
_SHOVEL_BLOCKS = {
    GRASS: (0, "shovel"), DIRT: (0, "shovel"), SAND: (0, "shovel"), GRAVEL: (0, "shovel"),
    CLAY: (0, "shovel"), SNOW_BLOCK: (0, "shovel"), SOUL_SAND: (0, "shovel"), MYCELIUM: (0, "shovel"),
}
_AXE_BLOCKS = {
    OAK_LOG: (0, "axe"), OAK_PLANKS: (0, "axe"), CRAFTING_TABLE: (0, "axe"),
    BOOKSHELF: (0, "axe"), PUMPKIN: (0, "axe"), MELON: (0, "axe"),
}

for _bid, (_lvl, _kind) in _PICKAXE_BLOCKS.items():
    BLOCKS[_bid]["min_tool_level"] = _lvl
    BLOCKS[_bid]["min_tool_kind"] = _kind
    BLOCKS[_bid]["preferred_tool"] = _kind
for _bid, (_lvl, _kind) in _SHOVEL_BLOCKS.items():
    BLOCKS[_bid]["min_tool_level"] = _lvl
    BLOCKS[_bid]["min_tool_kind"] = _kind
    BLOCKS[_bid]["preferred_tool"] = _kind
for _bid, (_lvl, _kind) in _AXE_BLOCKS.items():
    BLOCKS[_bid]["min_tool_level"] = _lvl
    BLOCKS[_bid]["min_tool_kind"] = _kind
    BLOCKS[_bid]["preferred_tool"] = _kind

# Blocks that completely hide what is behind them, for quick lookups.
OPAQUE = {bid for bid, b in BLOCKS.items() if b["solid"] and not b["transparent"]}

# Default hotbar contents.
INVENTORY = [BRICK, GRASS, SAND, STONE, OAK_LOG, OAK_PLANKS, GLASS, COBBLESTONE, DIRT]


def register_block(block_id, name, texture, solid=True, breakable=True):
    """Register (or replace) a block definition in the registry."""
    # Backward-compatible: accept precomputed texture coords.
    BLOCKS[block_id] = {
        "name": name,
        "tex_spec": None,
        "texture": texture,
        "solid": solid,
        "breakable": breakable,
        "transparent": False,
        "hardness": 1.0,
        "drop": block_id,
        "gravity": False,
        "luminous": 0,
        "item": False,
    }
    if solid:
        OPAQUE.add(block_id)
    else:
        OPAQUE.discard(block_id)


def texture(block_id):
    """Return the texture coordinates for a block ID."""
    block = BLOCKS[block_id]
    if block.get("texture") is not None:
        return block["texture"]
    spec = block.get("tex_spec")
    if spec is None:
        return None
    return tex_coords(*spec)


def name(block_id):
    """Return the display name for a block ID."""
    return BLOCKS.get(block_id, {}).get("name", "Unknown")


def is_solid(block_id):
    """Return whether a block collides with the player."""
    block = BLOCKS.get(block_id)
    return bool(block) and block.get("solid", False)


def is_breakable(block_id):
    """Return whether the player can break this block."""
    block = BLOCKS.get(block_id)
    return bool(block) and block.get("breakable", False)


def is_transparent(block_id):
    block = BLOCKS.get(block_id)
    return (not block) or block.get("transparent", False)


def shape(block_id):
    """Return 'cube', 'cross' (plants) or 'torch'."""
    block = BLOCKS.get(block_id)
    return "cube" if not block else block.get("shape", "cube")


def opacity(block_id):
    """Return how many light levels a block absorbs (15 stops all light)."""
    if block_id is None:
        return 0
    if is_opaque(block_id):
        return 15
    if block_id == LEAVES:
        return 1
    return 3 if block_id in (WATER, ICE) else 0


def is_liquid(block_id):
    """Return whether a block is water or lava."""
    return block_id in (WATER, LAVA)


def is_opaque(block_id):
    """Return whether a block completely hides the faces behind it."""
    return block_id in OPAQUE


def hides_own_faces(block_id):
    """Return whether faces between two blocks of this type are skipped."""
    return block_id in (WATER, LAVA, GLASS, ICE)


def hardness(block_id):
    block = BLOCKS.get(block_id)
    return -1 if not block else block.get("hardness", 1.0)


def block_drop(block_id):
    block = BLOCKS.get(block_id)
    if not block:
        return None
    return block.get("drop", block_id)


def is_gravity(block_id):
    block = BLOCKS.get(block_id)
    return bool(block) and block.get("gravity", False)


def luminous(block_id):
    block = BLOCKS.get(block_id)
    return 0 if not block else block.get("luminous", 0)


def all_placeable():
    """Blocks that can appear in creative/hotbar lists."""
    return [bid for bid, b in BLOCKS.items() if bid != AIR and b.get("tex_spec") is not None]


def preferred_tool(block_id):
    block = BLOCKS.get(block_id)
    return None if not block else block.get("preferred_tool")


def min_tool_level(block_id):
    block = BLOCKS.get(block_id)
    return 0 if not block else block.get("min_tool_level", 0)


def min_tool_kind(block_id):
    block = BLOCKS.get(block_id)
    return None if not block else block.get("min_tool_kind")
