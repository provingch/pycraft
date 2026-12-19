"""Block registry.

The world stores block IDs (integers) instead of raw texture coordinates.
Add new blocks by calling ``register_block`` or by extending ``BLOCKS``.

Texture specs are (top, bottom, side[, front]) atlas coordinates and are resolved lazily
so the atlas grid can be switched (fallback 4x4 vs jar 8x8).
"""

from .assets import WOOL_COLORS, slot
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
ORANGE_WOOL = 52
MAGENTA_WOOL = 53
LIGHT_BLUE_WOOL = 54
YELLOW_WOOL = 55
LIME_WOOL = 56
PINK_WOOL = 57
GRAY_WOOL = 58
LIGHT_GRAY_WOOL = 59
CYAN_WOOL = 60
PURPLE_WOOL = 61
BLUE_WOOL = 62
BROWN_WOOL = 63
GREEN_WOOL = 64
RED_WOOL = 65
BLACK_WOOL = 66
BIRCH_LOG = 67
BIRCH_LEAVES = 68
BIRCH_PLANKS = 69
BIRCH_SAPLING = 70
SPRUCE_LOG = 71
SPRUCE_LEAVES = 72
SPRUCE_PLANKS = 73
SPRUCE_SAPLING = 74
TALL_GRASS = 75
FERN = 76
DEAD_BUSH = 77
COBWEB = 78
SUGAR_CANE = 79
JACK_O_LANTERN = 80
NOTE_BLOCK = 81
JUKEBOX = 82
DISPENSER = 83
STONE_BRICKS = 84
MOSSY_STONE_BRICKS = 85
CRACKED_STONE_BRICKS = 86
BROWN_MUSHROOM_BLOCK = 87
RED_MUSHROOM_BLOCK = 88
SNOW_LAYER = 89
# IDs from 100 to 169 belong to items.
SMOOTH_STONE = 170
STONE_SLAB = 171
SANDSTONE_SLAB = 172
OAK_SLAB = 173
COBBLESTONE_SLAB = 174
BRICK_SLAB = 175
STONE_BRICK_SLAB = 176
OAK_STAIRS = 177
COBBLESTONE_STAIRS = 178
BRICK_STAIRS = 179
STONE_BRICK_STAIRS = 180
NETHER_BRICK_STAIRS = 181
OAK_FENCE = 182
NETHER_BRICK_FENCE = 183
OAK_FENCE_GATE = 184
IRON_BARS = 185
GLASS_PANE = 186
OAK_DOOR = 187
OAK_TRAPDOOR = 188
LADDER = 189
CHEST = 190
RED_BED = 191
FARMLAND = 192
WHEAT_CROP = 193
PUMPKIN_STEM = 194
MELON_STEM = 195
REDSTONE_WIRE = 196
REDSTONE_TORCH = 197
REDSTONE_TORCH_OFF = 198
LEVER = 199
STONE_BUTTON = 200
STONE_PLATE = 201
WOODEN_PLATE = 202
REPEATER = 203
IRON_DOOR = 204
ENCHANTING_TABLE = 205
FIRE = 206
NETHER_PORTAL = 207
MOB_SPAWNER = 208
NETHER_WART_PLANT = 209
BREWING_STAND = 210
RAIL = 211
POWERED_RAIL = 212
DETECTOR_RAIL = 213
PISTON = 214
STICKY_PISTON = 215
PISTON_HEAD = 216
CAKE = 217
SIGN = 218
WALL_SIGN = 219
MUSHROOM_STEM = 220
VINE = 221
LILY_PAD = 222
END_PORTAL_FRAME = 223
END_PORTAL = 224
# Blocks with a silverfish inside, that look like the usual ones.
INFESTED_STONE = 225
INFESTED_COBBLESTONE = 226
INFESTED_STONE_BRICKS = 227
DRAGON_EGG = 228

# Default for ``drop``: the block drops itself. None means it drops nothing.
SELF = 'self'

# Texture specs use atlas (col,row) coordinates.
# None means non-rendered (air).
BLOCKS = {}


def _def(block_id, name, tex_spec, solid=True, breakable=True, transparent=False,
         hardness=1.0, drop=SELF, gravity=False, luminous=0, item=False,
         preferred_tool=None, min_tool_level=0, min_tool_kind=None, shape="cube"):
    BLOCKS[block_id] = {
        "name": name,
        "tex_spec": tex_spec,
        "texture": None,
        "solid": solid,
        "breakable": breakable,
        "transparent": transparent,
        "hardness": hardness,
        "drop": block_id if drop == SELF else drop,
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
_def(CACTUS, "Cactus", ((4, 3), (4, 3), (4, 2)), transparent=True, hardness=0.4,
     shape="cactus")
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
_def(PUMPKIN, "Pumpkin", ((4, 7), (4, 7), (4, 6), slot("carved_pumpkin")), hardness=1.0)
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
_def(SPONGE, "Sponge", (slot("sponge"),) * 3, hardness=0.6)
_def(TORCH, "Torch", ((7, 5), (7, 5), (7, 5)), solid=False, transparent=True, hardness=0.0, luminous=14,
     shape="torch")

for _i, _color in enumerate(WOOL_COLORS):
    _def(ORANGE_WOOL + _i, _color.replace("_", " ").title() + " Wool", (slot(_color + "_wool"),) * 3, hardness=0.8)
for _wood, _log, _leaves, _planks, _sapling in (
    ("birch", BIRCH_LOG, BIRCH_LEAVES, BIRCH_PLANKS, BIRCH_SAPLING),
    ("spruce", SPRUCE_LOG, SPRUCE_LEAVES, SPRUCE_PLANKS, SPRUCE_SAPLING),
):
    _title = _wood.title()
    _def(_log, _title + " Log", (slot(_wood + "_log_top"), slot(_wood + "_log_top"), slot(_wood + "_log")),
         hardness=2.0)
    _def(_leaves, _title + " Leaves", (slot(_wood + "_leaves"),) * 3, transparent=True, hardness=0.2, drop=None)
    _def(_planks, _title + " Planks", (slot(_wood + "_planks"),) * 3, hardness=2.0)
    _def(_sapling, _title + " Sapling", (slot(_wood + "_sapling"),) * 3, solid=False, hardness=0.0,
         transparent=True, shape="cross")
for _bid, _name, _texture, _hardness, _drop in (
    (TALL_GRASS, "Tall Grass", "short_grass", 0.0, None),
    (FERN, "Fern", "fern", 0.0, None),
    (DEAD_BUSH, "Dead Bush", "dead_bush", 0.0, None),
    (COBWEB, "Cobweb", "cobweb", 4.0, None),
    (SUGAR_CANE, "Sugar Cane", "sugar_cane", 0.0, SELF),
):
    _def(_bid, _name, (slot(_texture),) * 3, solid=False, hardness=_hardness, transparent=True,
         drop=_drop, shape="cross")
_def(JACK_O_LANTERN, "Jack o'Lantern", ((4, 7), (4, 7), (4, 6), slot("jack_o_lantern")), luminous=15)
_def(NOTE_BLOCK, "Note Block", (slot("note_block"),) * 3, hardness=0.8)
_def(JUKEBOX, "Jukebox", (slot("jukebox_top"), slot("jukebox_side"), slot("jukebox_side")), hardness=2.0)
_def(DISPENSER, "Dispenser", ((6, 4), (6, 4), (5, 4), slot("dispenser_front")), hardness=3.5)
_def(STONE_BRICKS, "Stone Bricks", (slot("stone_bricks"),) * 3, hardness=1.5)
_def(MOSSY_STONE_BRICKS, "Mossy Stone Bricks", (slot("mossy_stone_bricks"),) * 3, hardness=1.5)
_def(CRACKED_STONE_BRICKS, "Cracked Stone Bricks", (slot("cracked_stone_bricks"),) * 3, hardness=1.5)
_def(BROWN_MUSHROOM_BLOCK, "Brown Mushroom Block", (slot("brown_mushroom_block"),) * 3, hardness=0.2, drop=None)
_def(RED_MUSHROOM_BLOCK, "Red Mushroom Block", (slot("red_mushroom_block"),) * 3, hardness=0.2, drop=None)
_def(MUSHROOM_STEM, "Mushroom Stem", (slot("mushroom_block_inside"), slot("mushroom_block_inside"), slot("mushroom_stem")),
     hardness=0.2, drop=None)
_def(SNOW_LAYER, "Snow Layer", ((3, 3), (3, 3), (3, 3)), solid=False, hardness=0.1, transparent=True,
     drop=None, shape="layer")

_stone_side = slot("smooth_stone_slab_side")
_def(SMOOTH_STONE, "Double Stone Slab", (slot("smooth_stone"), slot("smooth_stone"), _stone_side), hardness=2.0,
     drop={"kind": "block", "id": STONE_SLAB, "count": 2})
# Slab -> the full block that two of them make.
DOUBLE_SLABS = {
    STONE_SLAB: SMOOTH_STONE, SANDSTONE_SLAB: SANDSTONE, OAK_SLAB: OAK_PLANKS,
    COBBLESTONE_SLAB: COBBLESTONE, BRICK_SLAB: BRICK, STONE_BRICK_SLAB: STONE_BRICKS,
}
# Stairs, fences... -> the block that gives them their texture.
_MADE_OF = {
    OAK_STAIRS: OAK_PLANKS, COBBLESTONE_STAIRS: COBBLESTONE, BRICK_STAIRS: BRICK,
    STONE_BRICK_STAIRS: STONE_BRICKS, NETHER_BRICK_STAIRS: NETHER_BRICKS,
    OAK_FENCE: OAK_PLANKS, NETHER_BRICK_FENCE: NETHER_BRICKS, OAK_FENCE_GATE: OAK_PLANKS,
}
for _bid, _name, _shape in (
    (STONE_SLAB, "Stone Slab", "slab"), (SANDSTONE_SLAB, "Sandstone Slab", "slab"),
    (OAK_SLAB, "Oak Slab", "slab"), (COBBLESTONE_SLAB, "Cobblestone Slab", "slab"),
    (BRICK_SLAB, "Brick Slab", "slab"), (STONE_BRICK_SLAB, "Stone Brick Slab", "slab"),
    (OAK_STAIRS, "Oak Stairs", "stairs"), (COBBLESTONE_STAIRS, "Cobblestone Stairs", "stairs"),
    (BRICK_STAIRS, "Brick Stairs", "stairs"), (STONE_BRICK_STAIRS, "Stone Brick Stairs", "stairs"),
    (NETHER_BRICK_STAIRS, "Nether Brick Stairs", "stairs"), (OAK_FENCE, "Oak Fence", "fence"),
    (NETHER_BRICK_FENCE, "Nether Brick Fence", "fence"), (OAK_FENCE_GATE, "Oak Fence Gate", "gate"),
):
    _base = BLOCKS[DOUBLE_SLABS.get(_bid) or _MADE_OF[_bid]]
    _def(_bid, _name, _base["tex_spec"], transparent=True, hardness=_base["hardness"], shape=_shape)
_def(IRON_BARS, "Iron Bars", (slot("iron_bars"),) * 3, transparent=True, hardness=5.0, shape="pane")
_def(GLASS_PANE, "Glass Pane", (slot("glass_pane_top"), slot("glass_pane_top"), BLOCKS[GLASS]["tex_spec"][2]),
     transparent=True, hardness=0.3, drop=None, shape="pane")
_def(OAK_DOOR, "Oak Door", (slot("oak_door_top"), slot("oak_door_bottom"), slot("oak_door_bottom")),
     transparent=True, hardness=3.0, shape="door")
_def(OAK_TRAPDOOR, "Oak Trapdoor", (slot("oak_trapdoor"),) * 3, transparent=True, hardness=3.0, shape="trapdoor")
_def(LADDER, "Ladder", (slot("ladder"),) * 3, transparent=True, hardness=0.4, shape="ladder")
_def(VINE, "Vines", (slot("vine"),) * 3, solid=False, transparent=True, hardness=0.2, drop=None, shape="vine")
_def(LILY_PAD, "Lily Pad", (slot("lily_pad"),) * 3, transparent=True, hardness=0.0, shape="pad")
_def(END_PORTAL_FRAME, "End Portal Frame",
     (slot("end_portal_frame_top"), (6, 6), slot("end_portal_frame_side")), transparent=True, breakable=False,
     hardness=-1, luminous=1, drop=None, shape="frame")
_def(END_PORTAL, "End Portal", (slot("end_portal"),) * 3, solid=False, breakable=False, transparent=True,
     hardness=-1, luminous=15, drop=None, shape="end_portal")
_def(DRAGON_EGG, "Dragon Egg", (slot("dragon_egg"),) * 3, transparent=True, hardness=3.0, luminous=1, shape="egg")
for _infested, _plain in ((INFESTED_STONE, STONE), (INFESTED_COBBLESTONE, COBBLESTONE),
                          (INFESTED_STONE_BRICKS, STONE_BRICKS)):
    _def(_infested, BLOCKS[_plain]["name"], BLOCKS[_plain]["tex_spec"], hardness=0.75, drop=None)
_def(CHEST, "Chest", (slot("chest_top"), slot("chest_top"), slot("chest_side"), slot("chest_front")),
     transparent=True, hardness=2.5, shape="chest")
_def(RED_BED, "Red Bed", (slot("red_bed_foot_up"), slot("bed_down"), slot("red_bed_foot_east")),
     transparent=True, hardness=0.2, shape="bed")

_def(FARMLAND, "Farmland", (slot("farmland"), (0, 1), (0, 1), slot("farmland_moist")), transparent=True, hardness=0.6,
     drop=DIRT, shape="farmland")
_def(WHEAT_CROP, "Wheat Crops", (slot("wheat_stage7"),) * 3, solid=False, transparent=True, hardness=0.0, shape="crop")
_def(PUMPKIN_STEM, "Pumpkin Stem", (slot("pumpkin_stem"),) * 3, solid=False, transparent=True, hardness=0.0,
     shape="stem")
_def(MELON_STEM, "Melon Stem", (slot("melon_stem"),) * 3, solid=False, transparent=True, hardness=0.0, shape="stem")
_def(REDSTONE_WIRE, "Redstone Wire", (slot("redstone_dot_0"),) * 3, solid=False, transparent=True, hardness=0.0,
     drop={"kind": "item", "id": 109, "count": 1}, shape="wire")
_def(REDSTONE_TORCH, "Redstone Torch", (slot("redstone_torch"),) * 3, solid=False, transparent=True, hardness=0.0,
     luminous=7, shape="torch")
_def(REDSTONE_TORCH_OFF, "Redstone Torch", (slot("redstone_torch_off"),) * 3, solid=False, transparent=True,
     hardness=0.0, drop=REDSTONE_TORCH, shape="torch")
_def(LEVER, "Lever", (slot("lever"),) * 3, solid=False, transparent=True, hardness=0.5, shape="lever")
_def(STONE_BUTTON, "Stone Button", BLOCKS[STONE]["tex_spec"], solid=False, transparent=True, hardness=0.5,
     shape="button")
_def(STONE_PLATE, "Stone Pressure Plate", BLOCKS[STONE]["tex_spec"], solid=False, transparent=True, hardness=0.5,
     shape="plate")
_def(WOODEN_PLATE, "Wooden Pressure Plate", BLOCKS[OAK_PLANKS]["tex_spec"], solid=False, transparent=True,
     hardness=0.5, shape="plate")
_def(REPEATER, "Redstone Repeater", (slot("repeater"),) * 3, solid=False, transparent=True, hardness=0.0,
     shape="repeater")
_def(IRON_DOOR, "Iron Door", (slot("iron_door_top"), slot("iron_door_bottom"), slot("iron_door_bottom")),
     transparent=True, hardness=5.0, shape="door")
_def(ENCHANTING_TABLE, "Enchanting Table",
     (slot("enchanting_table_top"), slot("enchanting_table_bottom"), slot("enchanting_table_side")),
     transparent=True, hardness=5.0, shape="table")
_def(FIRE, "Fire", (slot("fire_0"),) * 3, solid=False, breakable=False, transparent=True, hardness=0.0, luminous=15,
     drop=None, shape="fire")
_def(NETHER_PORTAL, "Nether Portal", (slot("nether_portal"),) * 3, solid=False, breakable=False, transparent=True,
     hardness=-1, luminous=11, drop=None, shape="portal")
_def(MOB_SPAWNER, "Monster Spawner", (slot("spawner"),) * 3, transparent=True, hardness=5.0, drop=None)
_def(NETHER_WART_PLANT, "Nether Wart", (slot("nether_wart_stage2"),) * 3, solid=False, transparent=True, hardness=0.0,
     shape="crop")
_def(BREWING_STAND, "Brewing Stand", (slot("brewing_stand"),) * 3, transparent=True, hardness=0.5, luminous=1,
     shape="stand")
_def(RAIL, "Rail", (slot("rail"),) * 3, solid=False, transparent=True, hardness=0.7, shape="rail")
_def(POWERED_RAIL, "Powered Rail", (slot("powered_rail"),) * 3, solid=False, transparent=True, hardness=0.7,
     shape="rail")
_def(DETECTOR_RAIL, "Detector Rail", (slot("detector_rail"),) * 3, solid=False, transparent=True, hardness=0.7,
     shape="rail")
_def(PISTON, "Piston", (slot("piston_top"), slot("piston_bottom"), slot("piston_side")), transparent=True,
     hardness=0.5, shape="piston")
_def(STICKY_PISTON, "Sticky Piston", (slot("piston_top_sticky"), slot("piston_bottom"), slot("piston_side")),
     transparent=True, hardness=0.5, shape="piston")
_def(PISTON_HEAD, "Piston Head", (slot("piston_top"), slot("piston_top"), slot("piston_side")), transparent=True,
     hardness=0.5, drop=None, shape="piston_head")
_def(CAKE, "Cake", (slot("cake_top"), slot("cake_bottom"), slot("cake_side")), transparent=True, hardness=0.5,
     drop=None, shape="cake")
for _bid, _shape in ((SIGN, "sign"), (WALL_SIGN, "wall_sign")):
    _def(_bid, "Sign", BLOCKS[OAK_PLANKS]["tex_spec"], solid=False, transparent=True, hardness=1.0,
         drop={"kind": "item", "id": 1067, "count": 1}, shape=_shape)
# Placed by tools, seeds and other items, or only seen in the world.
NOT_ITEMS = frozenset((FARMLAND, WHEAT_CROP, PUMPKIN_STEM, MELON_STEM, REDSTONE_WIRE, REDSTONE_TORCH_OFF, FIRE,
                       NETHER_PORTAL, NETHER_WART_PLANT, PISTON_HEAD, CAKE, SIGN, WALL_SIGN, END_PORTAL,
                       INFESTED_STONE, INFESTED_COBBLESTONE, INFESTED_STONE_BRICKS))
# Blocks that give redstone power, and the cells that can notice: up to two
# away, as power goes through blocks.
POWER_BLOCKS = frozenset((REDSTONE_WIRE, REDSTONE_TORCH, REDSTONE_TORCH_OFF, LEVER, STONE_BUTTON, STONE_PLATE,
                          WOODEN_PLATE, REPEATER, DETECTOR_RAIL))
POWER_REACH = tuple((dx, dy, dz) for dx in range(-2, 3) for dy in range(-2, 3) for dz in range(-2, 3)
                    if abs(dx) + abs(dy) + abs(dz) <= 2)

# Mining defaults (simplified Minecraft 1.0-like rules).
_PICKAXE_BLOCKS = {
    STONE: (1, "pickaxe"), COBBLESTONE: (1, "pickaxe"), BRICK: (1, "pickaxe"),
    COAL_ORE: (1, "pickaxe"), IRON_ORE: (2, "pickaxe"), GOLD_ORE: (3, "pickaxe"),
    DIAMOND_ORE: (3, "pickaxe"), REDSTONE_ORE: (3, "pickaxe"), LAPIS_ORE: (2, "pickaxe"),
    SANDSTONE: (1, "pickaxe"), NETHERRACK: (1, "pickaxe"), NETHER_BRICKS: (1, "pickaxe"),
    END_STONE: (1, "pickaxe"), MOSSY_COBBLESTONE: (1, "pickaxe"), FURNACE: (1, "pickaxe"),
    IRON_BLOCK: (2, "pickaxe"), GOLD_BLOCK: (3, "pickaxe"), DIAMOND_BLOCK: (3, "pickaxe"),
    LAPIS_BLOCK: (2, "pickaxe"), OBSIDIAN: (4, "pickaxe"), ICE: (0, "pickaxe"),
    STONE_BRICKS: (1, "pickaxe"), MOSSY_STONE_BRICKS: (1, "pickaxe"),
    CRACKED_STONE_BRICKS: (1, "pickaxe"), DISPENSER: (1, "pickaxe"),
    SMOOTH_STONE: (1, "pickaxe"), STONE_SLAB: (1, "pickaxe"), SANDSTONE_SLAB: (1, "pickaxe"),
    COBBLESTONE_SLAB: (1, "pickaxe"), BRICK_SLAB: (1, "pickaxe"), STONE_BRICK_SLAB: (1, "pickaxe"),
    COBBLESTONE_STAIRS: (1, "pickaxe"), BRICK_STAIRS: (1, "pickaxe"), STONE_BRICK_STAIRS: (1, "pickaxe"),
    NETHER_BRICK_STAIRS: (1, "pickaxe"), NETHER_BRICK_FENCE: (1, "pickaxe"), IRON_BARS: (1, "pickaxe"),
    STONE_PLATE: (1, "pickaxe"), IRON_DOOR: (1, "pickaxe"), ENCHANTING_TABLE: (1, "pickaxe"),
    MOB_SPAWNER: (1, "pickaxe"), BREWING_STAND: (1, "pickaxe"),
    PISTON: (0, "pickaxe"), STICKY_PISTON: (0, "pickaxe"), PISTON_HEAD: (0, "pickaxe"),
    RAIL: (0, "pickaxe"), POWERED_RAIL: (0, "pickaxe"), DETECTOR_RAIL: (0, "pickaxe"),
}
_SHOVEL_BLOCKS = {
    GRASS: (0, "shovel"), DIRT: (0, "shovel"), SAND: (0, "shovel"), GRAVEL: (0, "shovel"),
    CLAY: (0, "shovel"), SNOW_BLOCK: (0, "shovel"), SOUL_SAND: (0, "shovel"), MYCELIUM: (0, "shovel"),
    SNOW_LAYER: (0, "shovel"), FARMLAND: (0, "shovel"),
}
_AXE_BLOCKS = {
    OAK_LOG: (0, "axe"), OAK_PLANKS: (0, "axe"), CRAFTING_TABLE: (0, "axe"),
    BOOKSHELF: (0, "axe"), PUMPKIN: (0, "axe"), MELON: (0, "axe"),
    BIRCH_LOG: (0, "axe"), BIRCH_PLANKS: (0, "axe"), SPRUCE_LOG: (0, "axe"), SPRUCE_PLANKS: (0, "axe"),
    JACK_O_LANTERN: (0, "axe"), NOTE_BLOCK: (0, "axe"), JUKEBOX: (0, "axe"),
    BROWN_MUSHROOM_BLOCK: (0, "axe"), RED_MUSHROOM_BLOCK: (0, "axe"), MUSHROOM_STEM: (0, "axe"),
    OAK_SLAB: (0, "axe"), OAK_STAIRS: (0, "axe"), OAK_FENCE: (0, "axe"), OAK_FENCE_GATE: (0, "axe"),
    OAK_DOOR: (0, "axe"), OAK_TRAPDOOR: (0, "axe"), LADDER: (0, "axe"), CHEST: (0, "axe"),
    SIGN: (0, "axe"), WALL_SIGN: (0, "axe"),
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

LEAF_BLOCKS = frozenset((LEAVES, BIRCH_LEAVES, SPRUCE_LEAVES))
# Building over these replaces them.
REPLACEABLE = frozenset((TALL_GRASS, FERN, DEAD_BUSH, SNOW_LAYER, WATER, LAVA, FIRE, VINE))
# Blocks that the player climbs.
CLIMBABLE = frozenset((LADDER, VINE))
# What a silverfish hides in, and what it looks like.
INFESTED = {INFESTED_STONE: STONE, INFESTED_COBBLESTONE: COBBLESTONE, INFESTED_STONE_BRICKS: STONE_BRICKS}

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
    """Return 'cube', 'cross' (plants), 'layer' (snow) or another one of ``shapes``."""
    block = BLOCKS.get(block_id)
    return "cube" if not block else block.get("shape", "cube")


def opacity(block_id):
    """Return how many light levels a block absorbs (15 stops all light)."""
    if block_id is None:
        return 0
    if is_opaque(block_id) or shape(block_id) in ("slab", "stairs", "farmland"):
        return 15
    if block_id in LEAF_BLOCKS:
        return 1
    return 3 if block_id in (WATER, ICE) else 0


def is_liquid(block_id):
    """Return whether a block is water or lava."""
    return block_id in (WATER, LAVA)


def needs_ground(block_id):
    """Return whether a block falls off when the one below is removed."""
    return shape(block_id) in ("cross", "layer", "crop", "stem", "wire", "plate", "repeater", "rail", "cake", "sign",
                               "pad") and block_id != COBWEB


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
    return [bid for bid, b in BLOCKS.items() if bid != AIR and bid not in NOT_ITEMS and b.get("tex_spec") is not None]


def preferred_tool(block_id):
    block = BLOCKS.get(block_id)
    return None if not block else block.get("preferred_tool")


def min_tool_level(block_id):
    block = BLOCKS.get(block_id)
    return 0 if not block else block.get("min_tool_level", 0)


def min_tool_kind(block_id):
    block = BLOCKS.get(block_id)
    return None if not block else block.get("min_tool_kind")
