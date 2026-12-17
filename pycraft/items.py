"""Item and tool definitions.

This is a minimal system for the survival loop:
- Block items place blocks.
- Tools have kind/material and affect mining speed / requirements.
"""

from . import blocks

# Item kinds
KIND_BLOCK = "block"
KIND_TOOL = "tool"

# Tool kinds
PICKAXE = "pickaxe"
AXE = "axe"
SHOVEL = "shovel"
SWORD = "sword"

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

ITEMS = {}


def _simple(item_id, name, stackable=True, max_stack=64):
    ITEMS[item_id] = {
        "id": item_id,
        "name": name,
        "kind": "item",
        "stackable": stackable,
        "max_stack": max_stack,
    }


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

FOOD_VALUES = {
    APPLE: 4,
    BREAD: 5,
    COOKED_PORKCHOP: 8,
    RAW_PORKCHOP: 3,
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
    return MATERIALS.get(tool_material(stack), MATERIALS["hand"])["durability"]


def stack_name(stack):
    if not stack:
        return "Empty"
    kind = stack.get("kind")
    if kind == KIND_TOOL or kind == "item":
        return ITEMS.get(stack["id"], {}).get("name", "Item")
    return blocks.name(stack["id"])


def max_stack_size(stack):
    if not stack:
        return 1
    if is_tool(stack):
        return 1
    item = ITEMS.get(stack.get("id"), {})
    if stack.get("kind") == KIND_BLOCK:
        return 64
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


def damage_tool(stack, amount=1):
    """Reduce durability. Returns True if tool broke."""
    if not is_tool(stack):
        return False
    max_d = max_durability(stack)
    if max_d <= 0:
        return False
    stack["durability"] = int(stack.get("durability", max_d)) - int(amount)
    return stack["durability"] <= 0


def is_placeable_block(stack):
    return bool(stack) and stack.get("kind") == KIND_BLOCK and stack.get("id") in blocks.BLOCKS and stack["id"] != blocks.AIR
