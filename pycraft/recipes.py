"""Crafting recipes, furnace recipes and fuel, following Minecraft 1.0."""

from . import blocks as b
from . import items as i

PLANKS = (b.OAK_PLANKS, b.BIRCH_PLANKS, b.SPRUCE_PLANKS)
LOGS = (b.OAK_LOG, b.BIRCH_LOG, b.SPRUCE_LOG)
COALS = (i.COAL, i.CHARCOAL)

# What an ingredient leaves in the grid once used.
REMAINDERS = {i.MILK_BUCKET: i.BUCKET, i.WATER_BUCKET: i.BUCKET, i.LAVA_BUCKET: i.BUCKET}

# (rows, {letter: id or tuple of alternatives}, result, count)
SHAPED = [
    (('P', 'P'), {'P': PLANKS}, i.STICK, 4),
    (('PP', 'PP'), {'P': PLANKS}, b.CRAFTING_TABLE, 1),
    (('CCC', 'C C', 'CCC'), {'C': b.COBBLESTONE}, b.FURNACE, 1),
    (('C', 'S'), {'C': COALS, 'S': i.STICK}, b.TORCH, 4),
    (('SS', 'SS'), {'S': b.SAND}, b.SANDSTONE, 1),
    (('SS', 'SS'), {'S': b.STONE}, b.STONE_BRICKS, 4),
    (('BB', 'BB'), {'B': i.BRICK}, b.BRICK, 1),
    (('CC', 'CC'), {'C': i.CLAY_BALL}, b.CLAY, 1),
    (('SS', 'SS'), {'S': i.SNOWBALL}, b.SNOW_BLOCK, 1),
    (('DD', 'DD'), {'D': i.GLOWSTONE_DUST}, b.GLOWSTONE, 1),
    (('SS', 'SS'), {'S': i.STRING}, b.WHITE_WOOL, 1),
    (('GSG', 'SGS', 'GSG'), {'G': i.GUNPOWDER, 'S': b.SAND}, b.TNT, 1),
    (('PPP', 'BBB', 'PPP'), {'P': PLANKS, 'B': i.BOOK}, b.BOOKSHELF, 1),
    (('P', 'T'), {'P': b.PUMPKIN, 'T': b.TORCH}, b.JACK_O_LANTERN, 1),
    (('PPP', 'PRP', 'PPP'), {'P': PLANKS, 'R': i.REDSTONE}, b.NOTE_BLOCK, 1),
    (('PPP', 'PDP', 'PPP'), {'P': PLANKS, 'D': i.DIAMOND}, b.JUKEBOX, 1),
    (('MMM', 'MMM', 'MMM'), {'M': i.MELON_SLICE}, b.MELON, 1),
    (('NNN', 'NNN', 'NNN'), {'N': i.GOLD_NUGGET}, i.GOLD_INGOT, 1),
    (('SSS',), {'S': b.SUGAR_CANE}, i.PAPER, 3),
    (('P', 'P', 'P'), {'P': i.PAPER}, i.BOOK, 1),
    ((' B ', 'DOD', 'OOO'), {'B': i.BOOK, 'D': i.DIAMOND, 'O': b.OBSIDIAN}, b.ENCHANTING_TABLE, 1),
    (('P P', ' P '), {'P': PLANKS}, i.BOWL, 4),
    (('G G', ' G '), {'G': b.GLASS}, i.GLASS_BOTTLE, 3),
    ((' B ', 'CCC'), {'B': i.BLAZE_ROD, 'C': b.COBBLESTONE}, b.BREWING_STAND, 1),
    (('WWW',), {'W': i.WHEAT}, i.BREAD, 1),
    (('WCW',), {'W': i.WHEAT, 'C': i.COCOA_BEANS}, i.COOKIE, 8),
    (('NNN', 'NAN', 'NNN'), {'N': i.GOLD_NUGGET, 'A': i.APPLE}, i.GOLDEN_APPLE, 1),
    (('F', 'S', 'E'), {'F': i.FLINT, 'S': i.STICK, 'E': i.FEATHER}, i.ARROW, 4),
    (('I I', 'ISI', 'I I'), {'I': i.IRON_INGOT, 'S': i.STICK}, b.RAIL, 16),
    (('G G', 'GSG', 'GRG'), {'G': i.GOLD_INGOT, 'S': i.STICK, 'R': i.REDSTONE}, b.POWERED_RAIL, 6),
    (('I I', 'IPI', 'IRI'), {'I': i.IRON_INGOT, 'P': b.STONE_PLATE, 'R': i.REDSTONE}, b.DETECTOR_RAIL, 6),
    (('I I', 'III'), {'I': i.IRON_INGOT}, i.MINECART, 1),
    (('P P', 'PPP'), {'P': PLANKS}, i.BOAT, 1),
    (('PPP', 'PPP', ' S '), {'P': PLANKS, 'S': i.STICK}, i.SIGN, 3),
    ((' I ', 'IRI', ' I '), {'I': i.IRON_INGOT, 'R': i.REDSTONE}, i.COMPASS, 1),
    (('PPP', 'PCP', 'PPP'), {'P': i.PAPER, 'C': i.COMPASS}, i.MAP, 1),
    ((' G ', 'GRG', ' G '), {'G': i.GOLD_INGOT, 'R': i.REDSTONE}, i.CLOCK, 1),
    (('  T', ' TS', 'T S'), {'T': i.STICK, 'S': i.STRING}, i.FISHING_ROD, 1),
    (('T  ', 'ST ', 'S T'), {'T': i.STICK, 'S': i.STRING}, i.FISHING_ROD, 1),
    (('MMM', 'SES', 'WWW'), {'M': i.MILK_BUCKET, 'S': i.SUGAR, 'E': i.EGG, 'W': i.WHEAT}, i.CAKE, 1),
    (('PPP', 'CIC', 'CRC'), {'P': PLANKS, 'C': b.COBBLESTONE, 'I': i.IRON_INGOT, 'R': i.REDSTONE}, b.PISTON, 1),
    (('S', 'P'), {'S': i.SLIMEBALL, 'P': b.PISTON}, b.STICKY_PISTON, 1),
    (('C', 'M'), {'C': b.CHEST, 'M': i.MINECART}, i.CHEST_MINECART, 1),
    (('F', 'M'), {'F': b.FURNACE, 'M': i.MINECART}, i.FURNACE_MINECART, 1),
]

for _material, _slab, _stairs in (
    (b.STONE, b.STONE_SLAB, None), (b.SANDSTONE, b.SANDSTONE_SLAB, None), (PLANKS, b.OAK_SLAB, b.OAK_STAIRS),
    (b.COBBLESTONE, b.COBBLESTONE_SLAB, b.COBBLESTONE_STAIRS), (b.BRICK, b.BRICK_SLAB, b.BRICK_STAIRS),
    (b.STONE_BRICKS, b.STONE_BRICK_SLAB, b.STONE_BRICK_STAIRS),
    (b.NETHER_BRICKS, None, b.NETHER_BRICK_STAIRS),
):
    if _slab:
        SHAPED.append((('MMM',), {'M': _material}, _slab, 6))
    if _stairs:
        SHAPED.append((('M  ', 'MM ', 'MMM'), {'M': _material}, _stairs, 4))
SHAPED += [
    (('SSS', 'SSS'), {'S': i.STICK}, b.OAK_FENCE, 2),
    (('NNN', 'NNN'), {'N': b.NETHER_BRICKS}, b.NETHER_BRICK_FENCE, 6),
    (('SPS', 'SPS'), {'S': i.STICK, 'P': PLANKS}, b.OAK_FENCE_GATE, 1),
    (('III', 'III'), {'I': i.IRON_INGOT}, b.IRON_BARS, 16),
    (('GGG', 'GGG'), {'G': b.GLASS}, b.GLASS_PANE, 16),
    (('PP', 'PP', 'PP'), {'P': PLANKS}, b.OAK_DOOR, 1),
    (('PPP', 'PPP'), {'P': PLANKS}, b.OAK_TRAPDOOR, 2),
    (('S S', 'SSS', 'S S'), {'S': i.STICK}, b.LADDER, 3),
    (('PPP', 'P P', 'PPP'), {'P': PLANKS}, b.CHEST, 1),
    (('WWW', 'PPP'), {'W': (b.WHITE_WOOL,) + tuple(range(b.ORANGE_WOOL, b.BLACK_WOOL + 1)), 'P': PLANKS},
     b.RED_BED, 1),
]
SHAPED += [
    ((' I', 'I '), {'I': i.IRON_INGOT}, i.SHEARS, 1),
    (('I I', ' I '), {'I': i.IRON_INGOT}, i.BUCKET, 1),
    (('R', 'S'), {'R': i.REDSTONE, 'S': i.STICK}, b.REDSTONE_TORCH, 1),
    (('S', 'C'), {'S': i.STICK, 'C': b.COBBLESTONE}, b.LEVER, 1),
    (('S', 'S'), {'S': b.STONE}, b.STONE_BUTTON, 1),
    (('SS',), {'S': b.STONE}, b.STONE_PLATE, 1),
    (('PP',), {'P': PLANKS}, b.WOODEN_PLATE, 1),
    (('TRT', 'SSS'), {'T': b.REDSTONE_TORCH, 'R': i.REDSTONE, 'S': b.STONE}, b.REPEATER, 1),
    (('II', 'II', 'II'), {'I': i.IRON_INGOT}, b.IRON_DOOR, 1),
]

# Ingots and gems <-> storage blocks.
for _item, _block in ((i.IRON_INGOT, b.IRON_BLOCK), (i.GOLD_INGOT, b.GOLD_BLOCK),
                      (i.DIAMOND, b.DIAMOND_BLOCK), (i.LAPIS, b.LAPIS_BLOCK)):
    SHAPED.append((('III', 'III', 'III'), {'I': _item}, _block, 1))
    SHAPED.append((('B',), {'B': _block}, _item, 9))

for _material, _tools in (
    (PLANKS, (i.WOODEN_PICKAXE, i.WOODEN_AXE, i.WOODEN_SHOVEL, i.WOODEN_SWORD, i.WOODEN_HOE)),
    (b.COBBLESTONE, (i.STONE_PICKAXE, i.STONE_AXE, i.STONE_SHOVEL, i.STONE_SWORD, i.STONE_HOE)),
    (i.IRON_INGOT, (i.IRON_PICKAXE, i.IRON_AXE, i.IRON_SHOVEL, i.IRON_SWORD, i.IRON_HOE)),
    (i.GOLD_INGOT, (i.GOLDEN_PICKAXE, i.GOLDEN_AXE, i.GOLDEN_SHOVEL, i.GOLDEN_SWORD, i.GOLDEN_HOE)),
    (i.DIAMOND, (i.DIAMOND_PICKAXE, i.DIAMOND_AXE, i.DIAMOND_SHOVEL, i.DIAMOND_SWORD, i.DIAMOND_HOE)),
):
    for _rows, _tool in zip((('MMM', ' S ', ' S '), ('MM', 'MS', ' S'), ('M', 'S', 'S'), ('M', 'M', 'S'),
                             ('MM', ' S', ' S')), _tools):
        SHAPED.append((_rows, {'M': _material, 'S': i.STICK}, _tool, 1))

SHAPED.append(((' IS', 'I S', ' IS'), {'I': i.STICK, 'S': i.STRING}, i.BOW, 1))

for _material, _armor in ((i.LEATHER, i.LEATHER_ARMOR), (i.GOLD_INGOT, i.GOLDEN_ARMOR),
                          (i.IRON_INGOT, i.IRON_ARMOR), (i.DIAMOND, i.DIAMOND_ARMOR)):
    for _slot, _rows in enumerate((('MMM', 'M M'), ('M M', 'MMM', 'MMM'), ('MMM', 'M M', 'M M'), ('M M', 'M M'))):
        SHAPED.append((_rows, {'M': _material}, _armor + _slot, 1))

# (ingredients, result, count)
SHAPELESS = [
    ((b.OAK_LOG,), b.OAK_PLANKS, 4),
    ((b.BIRCH_LOG,), b.BIRCH_PLANKS, 4),
    ((b.SPRUCE_LOG,), b.SPRUCE_PLANKS, 4),
    ((i.GOLD_INGOT,), i.GOLD_NUGGET, 9),
    ((b.SUGAR_CANE,), i.SUGAR, 1),
    ((b.BROWN_MUSHROOM, b.RED_MUSHROOM, i.BOWL), i.MUSHROOM_STEW, 1),
    ((i.BONE,), i.BONE_MEAL, 3),
    ((i.BLAZE_ROD,), i.BLAZE_POWDER, 2),
    ((i.BLAZE_POWDER, i.SLIMEBALL), i.MAGMA_CREAM, 1),
    ((i.ENDER_PEARL, i.BLAZE_POWDER), i.EYE_OF_ENDER, 1),
    ((b.PUMPKIN,), i.PUMPKIN_SEEDS, 4),
    ((i.SPIDER_EYE, b.BROWN_MUSHROOM, i.SUGAR), i.FERMENTED_SPIDER_EYE, 1),
    ((i.MELON_SLICE, i.GOLD_NUGGET), i.GLISTERING_MELON, 1),
    ((i.MELON_SLICE,), i.MELON_SEEDS, 1),
    ((i.IRON_INGOT, i.FLINT), i.FLINT_AND_STEEL, 1),
    ((b.POPPY,), i.RED_DYE, 2),
    ((b.DANDELION,), i.YELLOW_DYE, 2),
    ((i.RED_DYE, i.YELLOW_DYE), i.ORANGE_DYE, 2),
    ((i.RED_DYE, i.BONE_MEAL), i.PINK_DYE, 2),
    ((i.GREEN_DYE, i.BONE_MEAL), i.LIME_DYE, 2),
    ((i.LAPIS, i.BONE_MEAL), i.LIGHT_BLUE_DYE, 2),
    ((i.LAPIS, i.GREEN_DYE), i.CYAN_DYE, 2),
    ((i.LAPIS, i.RED_DYE), i.PURPLE_DYE, 2),
    ((i.PURPLE_DYE, i.PINK_DYE), i.MAGENTA_DYE, 2),
    ((i.INK_SAC, i.BONE_MEAL), i.GRAY_DYE, 2),
    ((i.GRAY_DYE, i.BONE_MEAL), i.LIGHT_GRAY_DYE, 2),
]
SHAPELESS += [((b.WHITE_WOOL, _dye), _wool, 1) for _dye, _wool in (
    (i.ORANGE_DYE, b.ORANGE_WOOL), (i.MAGENTA_DYE, b.MAGENTA_WOOL), (i.LIGHT_BLUE_DYE, b.LIGHT_BLUE_WOOL),
    (i.YELLOW_DYE, b.YELLOW_WOOL), (i.LIME_DYE, b.LIME_WOOL), (i.PINK_DYE, b.PINK_WOOL),
    (i.GRAY_DYE, b.GRAY_WOOL), (i.LIGHT_GRAY_DYE, b.LIGHT_GRAY_WOOL), (i.CYAN_DYE, b.CYAN_WOOL),
    (i.PURPLE_DYE, b.PURPLE_WOOL), (i.LAPIS, b.BLUE_WOOL), (i.COCOA_BEANS, b.BROWN_WOOL),
    (i.GREEN_DYE, b.GREEN_WOOL), (i.RED_DYE, b.RED_WOOL), (i.INK_SAC, b.BLACK_WOOL),
)]

SMELTING = {
    b.COBBLESTONE: b.STONE,
    b.SAND: b.GLASS,
    b.IRON_ORE: i.IRON_INGOT,
    b.GOLD_ORE: i.GOLD_INGOT,
    b.DIAMOND_ORE: i.DIAMOND,
    b.COAL_ORE: i.COAL,
    b.REDSTONE_ORE: i.REDSTONE,
    b.LAPIS_ORE: i.LAPIS,
    b.CACTUS: i.GREEN_DYE,
    i.CLAY_BALL: i.BRICK,
    i.RAW_PORKCHOP: i.COOKED_PORKCHOP,
    i.RAW_BEEF: i.STEAK,
    i.RAW_CHICKEN: i.COOKED_CHICKEN,
    i.RAW_FISH: i.COOKED_FISH,
}
SMELTING.update((log, i.CHARCOAL) for log in LOGS)

# Burning time in seconds.
FUEL = {i.COAL: 80.0, i.CHARCOAL: 80.0, i.BLAZE_ROD: 120.0, i.STICK: 5.0, i.LAVA_BUCKET: 1000.0}
FUEL.update((block, 15.0) for block in LOGS + PLANKS + (
    b.CRAFTING_TABLE, b.BOOKSHELF, b.NOTE_BLOCK, b.JUKEBOX, b.OAK_STAIRS, b.OAK_FENCE,
    b.OAK_FENCE_GATE, b.OAK_TRAPDOOR, b.CHEST))
FUEL[b.OAK_SLAB] = 7.5
FUEL.update((block, 5.0) for block in (b.OAK_SAPLING, b.BIRCH_SAPLING, b.SPRUCE_SAPLING))
FUEL.update((tool, 10.0) for tool in (i.WOODEN_PICKAXE, i.WOODEN_AXE, i.WOODEN_SHOVEL, i.WOODEN_SWORD, i.WOODEN_HOE))


def _matches(item_id, wanted):
    return item_id in wanted if isinstance(wanted, tuple) else item_id == wanted


def _expand(rows, key):
    """Return {(row, column): ingredient} for a shaped recipe."""
    return {(r, c): key[letter] for r, row in enumerate(rows)
            for c, letter in enumerate(row) if letter != ' '}


_SHAPED = [(_expand(rows, key), result, count) for rows, key, result, count in SHAPED]
_SHAPED += [(_expand([row[::-1] for row in rows], key), result, count)
            for rows, key, result, count in SHAPED if any(row != row[::-1] for row in rows)]


def craft(grid):
    """Return the result of a 2x2 or 3x3 grid of stacks, or None."""
    size = 2 if len(grid) == 4 else 3
    cells = {divmod(n, size): stack['id'] for n, stack in enumerate(grid) if stack}
    if not cells:
        return None
    # Recipes can be placed anywhere in the grid.
    top, left = min(r for r, _ in cells), min(c for _, c in cells)
    cells = {(r - top, c - left): item_id for (r, c), item_id in cells.items()}
    for pattern, result, count in _SHAPED:
        if pattern.keys() == cells.keys() and all(_matches(cells[p], pattern[p]) for p in cells):
            return i.make_stack(result, count)
    used = sorted(cells.values())
    for ingredients, result, count in SHAPELESS:
        if sorted(ingredients) == used:
            return i.make_stack(result, count)
    return None


def smelt(stack):
    """Return what a furnace makes from a stack, or None."""
    result = SMELTING.get(stack['id']) if stack else None
    return None if result is None else i.make_stack(result, 1)


def fuel_time(stack):
    """Return how many seconds one item of a stack burns."""
    return FUEL.get(stack['id'], 0.0) if stack else 0.0
