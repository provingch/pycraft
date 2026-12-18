"""Item and tool definitions.

This is a minimal system for the survival loop:
- Block items place blocks.
- Tools have kind/material and affect mining speed / requirements.
"""

import random

from . import blocks

# Item kinds
KIND_BLOCK = "block"
KIND_TOOL = "tool"

# Tool kinds
PICKAXE = "pickaxe"
AXE = "axe"
SHOVEL = "shovel"
SWORD = "sword"
SHEAR = "shears"
HOE = "hoe"
ARMOR = "armor"
BOW_KIND = "bow"
LIGHTER = "lighter"
ROD = "rod"

# Materials (level, speed, durability)
MATERIALS = {
    "hand":    {"level": 0, "speed": 1.0, "durability": 0},
    "wood":    {"level": 1, "speed": 2.0, "durability": 59},
    "stone":   {"level": 2, "speed": 4.0, "durability": 131},
    "iron":    {"level": 3, "speed": 6.0, "durability": 250},
    "gold":    {"level": 1, "speed": 12.0, "durability": 32},
    "diamond": {"level": 4, "speed": 8.0, "durability": 1561},
}

# Tool/material item IDs (separate from block IDs)
STICK = 100
WOODEN_PICKAXE = 1001
STONE_PICKAXE = 1002
IRON_PICKAXE = 1003
DIAMOND_PICKAXE = 1004
WOODEN_AXE = 1005
STONE_AXE = 1006
WOODEN_SHOVEL = 1007
STONE_SHOVEL = 1008
IRON_SHOVEL = 1009
IRON_AXE = 1013
WOODEN_SWORD = 1010
STONE_SWORD = 1011
IRON_SWORD = 1012
GOLDEN_PICKAXE = 1014
GOLDEN_AXE = 1015
GOLDEN_SHOVEL = 1016
GOLDEN_SWORD = 1017
DIAMOND_AXE = 1018
DIAMOND_SHOVEL = 1019
DIAMOND_SWORD = 1020

ITEMS = {}


def _simple(item_id, name, stackable=True, max_stack=64):
    ITEMS[item_id] = {
        "id": item_id,
        "name": name,
        "kind": "item",
        "stackable": stackable,
        "max_stack": max_stack,
    }


def add_item(item_id, name, max_stack=64):
    """Add an item that is neither a block nor a tool."""
    _simple(item_id, name, max_stack=max_stack)


def _tool(item_id, name, tool_kind, material):
    ITEMS[item_id] = {
        "id": item_id,
        "name": name,
        "kind": KIND_TOOL,
        "tool_kind": tool_kind,
        "material": material,
        "stackable": False,
        "max_stack": 1,
    }


_simple(STICK, "Stick")
_simple(101, "Coal", stackable=True)
_simple(102, "Iron Ingot", stackable=True)
_simple(103, "Gold Ingot", stackable=True)
_simple(104, "Apple", stackable=True)
_simple(105, "Bread", stackable=True)
_simple(106, "Cooked Porkchop", stackable=True)
_simple(107, "Raw Porkchop", stackable=True)
_simple(108, "Diamond", stackable=True)
_simple(109, "Redstone", stackable=True)
_simple(110, "Lapis Lazuli", stackable=True)

# IDs for simple items
COAL = 101
IRON_INGOT = 102
GOLD_INGOT = 103
APPLE = 104
BREAD = 105
COOKED_PORKCHOP = 106
RAW_PORKCHOP = 107
DIAMOND = 108
REDSTONE = 109
LAPIS = 110
FLINT = 111
STRING = 112
FEATHER = 113
GUNPOWDER = 114
LEATHER = 115
BONE = 116
CLAY_BALL = 117
BRICK = 118
BOOK = 119
PAPER = 120
SUGAR = 121
SNOWBALL = 122
EGG = 123
GLOWSTONE_DUST = 124
GOLD_NUGGET = 125
BOWL = 126
MUSHROOM_STEW = 127
COOKIE = 128
MELON_SLICE = 129
GOLDEN_APPLE = 130
RAW_BEEF = 131
STEAK = 132
RAW_CHICKEN = 133
COOKED_CHICKEN = 134
RAW_FISH = 135
COOKED_FISH = 136
ROTTEN_FLESH = 137
WHEAT = 138
CHARCOAL = 139
BONE_MEAL = 140
INK_SAC = 141
COCOA_BEANS = 142
RED_DYE = 143
GREEN_DYE = 144
YELLOW_DYE = 145
ORANGE_DYE = 146
MAGENTA_DYE = 147
LIGHT_BLUE_DYE = 148
LIME_DYE = 149
PINK_DYE = 150
GRAY_DYE = 151
LIGHT_GRAY_DYE = 152
CYAN_DYE = 153
PURPLE_DYE = 154
ARROW = 155
SLIMEBALL = 156
ENDER_PEARL = 157
BLAZE_ROD = 158
GHAST_TEAR = 159
SPIDER_EYE = 160
BUCKET = 161
WATER_BUCKET = 162
LAVA_BUCKET = 163
WHEAT_SEEDS = 164
PUMPKIN_SEEDS = 165
MELON_SEEDS = 166
MAGMA_CREAM = 167
BLAZE_POWDER = 168
NETHER_WART = 169
# From 170 to 255 there are blocks.
GLASS_BOTTLE = 1060
FERMENTED_SPIDER_EYE = 1061
GLISTERING_MELON = 1062
MINECART = 1063
CHEST_MINECART = 1064
CAKE = 1065
MILK_BUCKET = 1066
SIGN = 1067
FISHING_ROD = 1068
COMPASS = 1069
CLOCK = 1070
BOAT = 1071
FURNACE_MINECART = 1072
MAP = 1073
# The eleven music discs of 1.0, by name.
DISC_NAMES = ('13', 'cat', 'blocks', 'chirp', 'far', 'mall', 'mellohi', 'stal', 'strad', 'ward', '11')
DISCS = {1074 + i: name for i, name in enumerate(DISC_NAMES)}
DISC_13, DISC_CAT = 1074, 1075
ENDER_PEARL = 1085
EYE_OF_ENDER = 1086
SHEARS = 1021
WOODEN_HOE = 1022
STONE_HOE = 1023
IRON_HOE = 1024
GOLDEN_HOE = 1025
DIAMOND_HOE = 1026

for _id, _name in (
    (FLINT, "Flint"),
    (STRING, "String"),
    (FEATHER, "Feather"),
    (GUNPOWDER, "Gunpowder"),
    (LEATHER, "Leather"),
    (BONE, "Bone"),
    (CLAY_BALL, "Clay Ball"),
    (BRICK, "Brick"),
    (BOOK, "Book"),
    (PAPER, "Paper"),
    (SUGAR, "Sugar"),
    (SNOWBALL, "Snowball"),
    (EGG, "Egg"),
    (GLOWSTONE_DUST, "Glowstone Dust"),
    (GOLD_NUGGET, "Gold Nugget"),
    (BOWL, "Bowl"),
    (MUSHROOM_STEW, "Mushroom Stew"),
    (COOKIE, "Cookie"),
    (MELON_SLICE, "Melon Slice"),
    (GOLDEN_APPLE, "Golden Apple"),
    (RAW_BEEF, "Raw Beef"),
    (STEAK, "Steak"),
    (RAW_CHICKEN, "Raw Chicken"),
    (COOKED_CHICKEN, "Cooked Chicken"),
    (RAW_FISH, "Raw Fish"),
    (COOKED_FISH, "Cooked Fish"),
    (ROTTEN_FLESH, "Rotten Flesh"),
    (WHEAT, "Wheat"),
    (CHARCOAL, "Charcoal"),
    (BONE_MEAL, "Bone Meal"),
    (INK_SAC, "Ink Sac"),
    (COCOA_BEANS, "Cocoa Beans"),
    (RED_DYE, "Red Dye"),
    (GREEN_DYE, "Green Dye"),
    (YELLOW_DYE, "Yellow Dye"),
    (ORANGE_DYE, "Orange Dye"),
    (MAGENTA_DYE, "Magenta Dye"),
    (LIGHT_BLUE_DYE, "Light Blue Dye"),
    (LIME_DYE, "Lime Dye"),
    (PINK_DYE, "Pink Dye"),
    (GRAY_DYE, "Gray Dye"),
    (LIGHT_GRAY_DYE, "Light Gray Dye"),
    (CYAN_DYE, "Cyan Dye"),
    (PURPLE_DYE, "Purple Dye"),
    (ARROW, "Arrow"),
    (SLIMEBALL, "Slimeball"),
    (ENDER_PEARL, "Ender Pearl"),
    (BLAZE_ROD, "Blaze Rod"),
    (GHAST_TEAR, "Ghast Tear"),
    (SPIDER_EYE, "Spider Eye"),
    (BUCKET, "Bucket"),
    (WATER_BUCKET, "Water Bucket"),
    (LAVA_BUCKET, "Lava Bucket"),
    (WHEAT_SEEDS, "Wheat Seeds"),
    (PUMPKIN_SEEDS, "Pumpkin Seeds"),
    (MELON_SEEDS, "Melon Seeds"),
    (MAGMA_CREAM, "Magma Cream"),
    (BLAZE_POWDER, "Blaze Powder"),
    (NETHER_WART, "Nether Wart"),
    (GLASS_BOTTLE, "Glass Bottle"),
    (FERMENTED_SPIDER_EYE, "Fermented Spider Eye"),
    (GLISTERING_MELON, "Glistering Melon"),
):
    _simple(_id, _name)
for _id in (MUSHROOM_STEW, BUCKET, WATER_BUCKET, LAVA_BUCKET):
    ITEMS[_id]["max_stack"] = 1
add_item(MINECART, "Minecart", max_stack=1)
add_item(CHEST_MINECART, "Minecart with Chest", max_stack=1)
add_item(FURNACE_MINECART, "Minecart with Furnace", max_stack=1)
add_item(MAP, "Map", max_stack=1)
add_item(CAKE, "Cake", max_stack=1)
add_item(MILK_BUCKET, "Milk Bucket", max_stack=1)
add_item(SIGN, "Sign", max_stack=16)
# Snowballs and eggs are thrown one at a time.
for _id in (SNOWBALL, EGG):
    ITEMS[_id]['max_stack'] = 16
add_item(ENDER_PEARL, "Ender Pearl", max_stack=16)
add_item(EYE_OF_ENDER, "Eye of Ender")
add_item(COMPASS, "Compass", max_stack=1)
add_item(CLOCK, "Clock", max_stack=1)
add_item(BOAT, "Boat", max_stack=1)
for _id, _name in DISCS.items():
    add_item(_id, "Music Disc %s" % _name, max_stack=1)

# Items that become a block with another ID.
PLACES = {REDSTONE: blocks.REDSTONE_WIRE, CAKE: blocks.CAKE, SIGN: blocks.SIGN}
# Block -> item that the middle button gives, if it is not the block itself.
PICKS = {blocks.REDSTONE_WIRE: REDSTONE, blocks.REDSTONE_TORCH_OFF: blocks.REDSTONE_TORCH,
         blocks.FARMLAND: blocks.DIRT, blocks.WHEAT_CROP: WHEAT_SEEDS, blocks.PUMPKIN_STEM: PUMPKIN_SEEDS,
         blocks.MELON_STEM: MELON_SEEDS, blocks.NETHER_WART_PLANT: NETHER_WART}
# Full bucket -> the liquid in it.
BUCKETS = {WATER_BUCKET: blocks.WATER, LAVA_BUCKET: blocks.LAVA}

# Food -> (hunger points it fills, and how much saturation for each point), as in 1.0.
FOODS = {
    APPLE: (4, 0.3),
    BREAD: (5, 0.6),
    COOKED_PORKCHOP: (8, 0.8),
    RAW_PORKCHOP: (3, 0.3),
    MUSHROOM_STEW: (6, 0.6),
    COOKIE: (2, 0.1),
    MELON_SLICE: (2, 0.3),
    GOLDEN_APPLE: (4, 1.2),
    RAW_BEEF: (3, 0.3),
    STEAK: (8, 0.8),
    RAW_CHICKEN: (2, 0.3),
    COOKED_CHICKEN: (6, 0.6),
    RAW_FISH: (2, 0.3),
    COOKED_FISH: (5, 0.6),
    ROTTEN_FLESH: (4, 0.1),
    SPIDER_EYE: (2, 0.8),
}
FOOD_VALUES = {item_id: points for item_id, (points, _) in FOODS.items()}
# Food -> (chance, effect, level, seconds) of what it may also do.
FOOD_EFFECTS = {
    RAW_CHICKEN: (0.3, 'hunger', 1, 30),
    ROTTEN_FLESH: (0.8, 'hunger', 1, 30),
    SPIDER_EYE: (1.0, 'poison', 1, 5),
    GOLDEN_APPLE: (1.0, 'regeneration', 1, 30),
}


_tool(WOODEN_PICKAXE, "Wooden Pickaxe", PICKAXE, "wood")
_tool(STONE_PICKAXE, "Stone Pickaxe", PICKAXE, "stone")
_tool(IRON_PICKAXE, "Iron Pickaxe", PICKAXE, "iron")
_tool(DIAMOND_PICKAXE, "Diamond Pickaxe", PICKAXE, "diamond")
_tool(WOODEN_AXE, "Wooden Axe", AXE, "wood")
_tool(STONE_AXE, "Stone Axe", AXE, "stone")
_tool(WOODEN_SHOVEL, "Wooden Shovel", SHOVEL, "wood")
_tool(STONE_SHOVEL, "Stone Shovel", SHOVEL, "stone")
_tool(IRON_SHOVEL, "Iron Shovel", SHOVEL, "iron")
_tool(IRON_AXE, "Iron Axe", AXE, "iron")
_tool(WOODEN_SWORD, "Wooden Sword", SWORD, "wood")
_tool(STONE_SWORD, "Stone Sword", SWORD, "stone")
_tool(IRON_SWORD, "Iron Sword", SWORD, "iron")
_tool(GOLDEN_PICKAXE, "Golden Pickaxe", PICKAXE, "gold")
_tool(GOLDEN_AXE, "Golden Axe", AXE, "gold")
_tool(GOLDEN_SHOVEL, "Golden Shovel", SHOVEL, "gold")
_tool(GOLDEN_SWORD, "Golden Sword", SWORD, "gold")
_tool(DIAMOND_AXE, "Diamond Axe", AXE, "diamond")
_tool(DIAMOND_SHOVEL, "Diamond Shovel", SHOVEL, "diamond")
_tool(DIAMOND_SWORD, "Diamond Sword", SWORD, "diamond")
_tool(SHEARS, "Shears", SHEAR, "iron")
_tool(WOODEN_HOE, "Wooden Hoe", HOE, "wood")
_tool(STONE_HOE, "Stone Hoe", HOE, "stone")
_tool(IRON_HOE, "Iron Hoe", HOE, "iron")
_tool(GOLDEN_HOE, "Golden Hoe", HOE, "gold")
_tool(DIAMOND_HOE, "Diamond Hoe", HOE, "diamond")


BOW = 1027
_tool(BOW, "Bow", BOW_KIND, "bow")
ITEMS[BOW]["durability"] = 384
FLINT_AND_STEEL = 1048
_tool(FLINT_AND_STEEL, "Flint and Steel", LIGHTER, "iron")
ITEMS[FLINT_AND_STEEL]["durability"] = 64
_tool(FISHING_ROD, "Fishing Rod", ROD, "wood")
ITEMS[FISHING_ROD]["durability"] = 65
# Armor: the four pieces in the order they are worn, with the IDs of each
# material following one another.
PIECES = ("Helmet", "Chestplate", "Leggings", "Boots")
LEATHER_ARMOR, GOLDEN_ARMOR, CHAINMAIL_ARMOR, IRON_ARMOR, DIAMOND_ARMOR = range(1028, 1048, 4)
for _first, _material, _defense, _strength in (
        (LEATHER_ARMOR, "Leather", (1, 3, 2, 1), 5), (GOLDEN_ARMOR, "Golden", (2, 5, 3, 1), 7),
        (CHAINMAIL_ARMOR, "Chainmail", (2, 5, 4, 1), 15), (IRON_ARMOR, "Iron", (2, 6, 5, 2), 15),
        (DIAMOND_ARMOR, "Diamond", (3, 8, 6, 3), 33)):
    for _slot, _piece in enumerate(PIECES):
        _tool(_first + _slot, "%s %s" % (_material, _piece), ARMOR, _material.lower())
        ITEMS[_first + _slot].update(slot=_slot, defense=_defense[_slot],
                                     durability=(11, 16, 15, 13)[_slot] * _strength)


def armor_slot(stack):
    """Return where a piece of armor is worn, from 0 (head) to 3 (feet), or None."""
    return ITEMS[stack["id"]]["slot"] if tool_kind(stack) == ARMOR else None


def defense(stack):
    """Return the armor points of a stack."""
    return ITEMS[stack["id"]].get("defense", 0) if is_tool(stack) else 0


def is_worn_by_use(stack):
    """Return whether digging and hitting wears out a stack."""
    return is_tool(stack) and tool_kind(stack) not in (ARMOR, BOW_KIND, LIGHTER, ROD)


def make_stack(item_id, count=1, kind=None):
    if kind is None:
        if item_id in blocks.BLOCKS:
            kind = KIND_BLOCK
        else:
            kind = ITEMS.get(item_id, {}).get("kind", "item")
    stack = {"id": int(item_id), "count": int(count), "kind": kind}
    if kind == KIND_TOOL:
        stack["durability"] = max_durability(stack)
    return stack


def max_durability(stack):
    if not is_tool(stack):
        return 0
    own = ITEMS.get(stack["id"], {}).get("durability")
    return own or MATERIALS.get(tool_material(stack), MATERIALS["hand"])["durability"]


def stack_name(stack):
    if not stack:
        return "Empty"
    kind = stack.get("kind")
    if kind == KIND_TOOL or kind == "item":
        if stack.get("map") is not None:
            return "Map #%d" % stack["map"]
        return ITEMS.get(stack["id"], {}).get("name", "Item")
    return blocks.name(stack["id"])


def max_stack_size(stack):
    if not stack:
        return 1
    if is_tool(stack):
        return 1
    item = ITEMS.get(stack.get("id"), {})
    if stack.get("kind") == KIND_BLOCK:
        return 1 if stack.get("id") == blocks.RED_BED else 64
    if not item.get("stackable", True):
        return 1
    return int(item.get("max_stack", 64))


def is_tool(stack):
    return bool(stack) and stack.get("kind") == KIND_TOOL


def tool_kind(stack):
    if not is_tool(stack):
        return None
    return ITEMS.get(stack["id"], {}).get("tool_kind")


def tool_material(stack):
    if not is_tool(stack):
        return "hand"
    return ITEMS.get(stack["id"], {}).get("material", "hand")


def tool_level(stack):
    return MATERIALS.get(tool_material(stack), MATERIALS["hand"])["level"]


def tool_speed(stack):
    return MATERIALS.get(tool_material(stack), MATERIALS["hand"])["speed"]


def enchantment(stack, name):
    """Return the level of an enchantment of an item, or 0."""
    return ((stack or {}).get("enchants") or {}).get(name, 0)


def damage_tool(stack, amount=1):
    """Reduce durability. Returns True if tool broke."""
    if not is_tool(stack):
        return False
    max_d = max_durability(stack)
    if max_d <= 0:
        return False
    unbreaking = enchantment(stack, "unbreaking")
    if unbreaking:
        # Armor still wears out more than half of the times.
        always = 0.6 if tool_kind(stack) == ARMOR else 0.0
        chance = always + (1 - always) / (unbreaking + 1)
        amount = sum(random.random() < chance for _ in range(int(amount)))
    stack["durability"] = int(stack.get("durability", max_d)) - int(amount)
    return stack["durability"] <= 0


def is_placeable_block(stack):
    return bool(stack) and stack.get("kind") == KIND_BLOCK and stack.get("id") in blocks.BLOCKS and stack["id"] != blocks.AIR
