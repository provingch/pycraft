"""A world to try everything: a flat square with every block and item, and a corner for each part of the game.

It is made instead of a usual world when the seed typed is one of ``WORDS``.
"""

import random

from . import blocks as b
from . import items as i
from . import placement, shapes, strongholds

# The words that ask for it, and the seed of the land around it.
WORDS = ('pruebas', 'test')
SEED = 2026
# The middle of the square, the height of its ground, and how far it reaches.
CENTER = (-24, -84)
GROUND = 72
INNER, OUTER = 31, 47
# Where the player starts, from the middle.
START = (0, 24)


def wanted(text):
    """Return whether the text of the seed field asks for this world."""
    return text.strip().lower() in WORDS


class _Builder(object):
    def __init__(self, game):
        self.game, self.model = game, game.model
        self.rng = random.Random(1)

    def cell(self, x, z, y=0):
        return CENTER[0] + x, GROUND + 1 + y, CENTER[1] + z

    def block(self, x, z, block_id, meta=0, y=0):
        self.model.add_block(self.cell(x, z, y), block_id, meta)

    def clear(self, x, z, y=0):
        if self.cell(x, z, y) in self.model.world:
            self.model.remove_block(self.cell(x, z, y))

    def put(self, x, z, block_id, turn=0, y=0):
        """Place a block as the player would, standing on the ground and looking at ``turn``."""
        at = self.cell(x, z, y)
        cells = placement.plan(self.model.world, block_id, (at[0], at[1] - 1, at[2]), at, turn)
        for spot in cells or ():
            self.model.add_block(*spot)
        return bool(cells)

    def wall(self, x, z, block_id, turn, y=0):
        """Hang a block on the side of the one the player looks at."""
        dx, dz = shapes.DIRECTIONS[turn]
        at = self.cell(x, z, y)
        cells = placement.plan(self.model.world, block_id, (at[0] + dx, at[1], at[2] + dz), at, turn)
        for spot in cells or ():
            self.model.add_block(*spot)

    def box(self, x0, x1, z0, z1, block_id, height, roof=None):
        for x in range(x0, x1 + 1):
            for z in range(z0, z1 + 1):
                if x in (x0, x1) or z in (z0, z1):
                    for y in range(height):
                        self.block(x, z, block_id, y=y)
                if roof:
                    self.block(x, z, roof, y=height)

    def fill_chest(self, cells, stacks):
        for k, stack in enumerate(stacks[:27 * len(cells)]):
            self.model.get_chest(cells[k // 27])[k % 27] = stack


def full(item_id):
    stack = i.make_stack(item_id)
    return i.make_stack(item_id, i.max_stack_size(stack))


def build(game):
    """Make the square around the middle of a new world, and put the player there."""
    w = _Builder(game)
    model = game.model
    for cx in range((CENTER[0] - OUTER - 2) >> 4, ((CENTER[0] + OUTER + 2) >> 4) + 1):
        for cz in range((CENTER[1] - OUTER - 2) >> 4, ((CENTER[1] + OUTER + 2) >> 4) + 1):
            model.load_chunk((cx, cz))
    _ground(w)
    _chests(w)
    _museum(w)
    _redstone(w)
    _farm(w)
    _arena(w)
    _pens(w)
    _archery(w)
    _water_and_lava(w)
    _tnt(w)
    _floors_and_stairs(w)
    _portals(w)
    _magic(w)
    _music_and_machines(w)
    _rails(w)
    _pond_and_friends(w)
    _player(w)


def _ground(w):
    """A flat square of grass, with paths and a fence with torches around."""
    world = w.model.world
    for x in range(-OUTER, OUTER + 1):
        for z in range(-OUTER, OUTER + 1):
            for y in range(GROUND + 16, GROUND, -1):
                if (CENTER[0] + x, y, CENTER[1] + z) in world:
                    w.model.remove_block((CENTER[0] + x, y, CENTER[1] + z))
            for y in range(GROUND, 55, -1):
                at = (CENTER[0] + x, y, CENTER[1] + z)
                block_id = world.get(at)
                if y == GROUND:
                    w.model.add_block(at, b.GRASS)
                elif block_id is None or not b.is_solid(block_id):
                    w.model.add_block(at, b.DIRT)
                else:
                    break
    paths = ([(x, z) for x in range(-OUTER, OUTER + 1) for z in range(16, 19)]
             + [(x, z) for x in (1, 2) for z in range(-9, 16)]
             + [(x, z) for x in range(-OUTER, OUTER + 1) for z in (-10, -9)])
    for x, z in paths:
        w.block(x, z, b.STONE_BRICKS, y=-1)
    for edge in range(-OUTER, OUTER + 1, 6):
        for x, z in ((edge, -OUTER), (edge, OUTER), (-OUTER, edge), (OUTER, edge)):
            w.put(x, z, b.OAK_FENCE)
            w.block(x, z, b.TORCH, y=1)


def _chests(w):
    """Double chests with every item and block, a crafting table, a furnace and a bed."""
    tools = [k for k in sorted(i.ITEMS) if i.is_tool(i.make_stack(k))]
    weapons = [k for k in tools if i.tool_kind(i.make_stack(k)) in (i.SWORD, i.ARMOR, i.BOW_KIND)]
    redstone = [i.REDSTONE, b.REDSTONE_TORCH, b.LEVER, b.STONE_BUTTON, b.STONE_PLATE, b.WOODEN_PLATE, b.REPEATER,
                b.IRON_DOOR, b.OAK_DOOR, b.OAK_TRAPDOOR, b.OAK_FENCE_GATE, b.TNT, b.PISTON, b.STICKY_PISTON,
                b.DISPENSER, b.NOTE_BLOCK, b.RAIL, b.POWERED_RAIL, b.DETECTOR_RAIL, b.STONE, b.OAK_PLANKS, b.GLASS]
    food = sorted(i.FOOD_VALUES)
    farm = [i.WHEAT_SEEDS, i.PUMPKIN_SEEDS, i.MELON_SEEDS, i.BONE_MEAL, i.DIAMOND_HOE, i.SHEARS, i.WATER_BUCKET,
            i.LAVA_BUCKET, i.BUCKET, i.BUCKET, b.OAK_SAPLING, b.BIRCH_SAPLING, b.SPRUCE_SAPLING, b.SUGAR_CANE, b.CACTUS,
            b.SAND, b.DIRT]
    used = set(weapons + redstone + food + farm)
    rest = [k for k in sorted(i.ITEMS) if k not in used and k not in tools]
    placeable = [k for k in b.all_placeable() if k not in used]
    groups = [weapons + [i.ARROW] * 4, [k for k in tools if k not in weapons], redstone, food + farm]
    for many in (rest, placeable):
        groups += [many[start:start + 54] for start in range(0, len(many), 54)]
    for n, group in enumerate(groups):
        x = -29 + n * 4
        w.put(x, 21, b.CHEST, 2)
        w.put(x + 1, 21, b.CHEST, 2)
        w.fill_chest(placement.chest_cells(w.model.world, w.cell(x, 21)), [full(k) for k in group])
    w.put(17, 21, b.CRAFTING_TABLE)
    w.put(18, 21, b.FURNACE, 2)
    furnace = w.model.get_furnace(w.cell(18, 21))
    furnace.update(input=i.make_stack(b.SAND, 16), fuel=i.make_stack(i.COAL, 16), output=None)
    w.put(20, 21, b.RED_BED, 0)


def _museum(w):
    """One of every block, in rows."""
    plants = (b.OAK_SAPLING, b.BIRCH_SAPLING, b.SPRUCE_SAPLING)
    shown = [k for k in b.all_placeable() if k not in (b.WATER, b.LAVA, b.BEDROCK, b.MOB_SPAWNER)]
    for n, block_id in enumerate(shown):
        x, z = -29 + (n % 15) * 2, 13 - (n // 15) * 2
        if block_id == b.RED_BED:
            w.put(x, z, block_id, 1)
            continue
        if block_id == b.CACTUS:
            w.block(x, z, b.SAND, y=-1)
        if block_id == b.LILY_PAD:
            w.block(x, z, b.WATER, y=-1)
        if b.shape(block_id) in ('ladder', 'button', 'vine'):
            w.block(x, z, b.STONE)
            w.wall(x, z + 1, block_id, 0)
            continue
        w.put(x, z, block_id, 2)
        if block_id in plants:
            w.block(x, z, b.GLASS, y=1)


def _redstone(w):
    """A line with a repeater, doors with buttons and plates, a clock, a gate and a trapdoor."""
    def door(x, z):
        for y in range(3):
            w.block(x - 1, z, b.STONE_BRICKS, y=y)
            w.block(x + 1, z, b.STONE_BRICKS, y=y)
        w.block(x, z, b.STONE_BRICKS, y=2)
        w.put(x, z, b.IRON_DOOR, 0)

    door(16, 9)
    w.put(6, 9, b.LEVER, 0)
    for x in (7, 8, 9, 11, 12, 13, 14):
        w.block(x, 9, b.REDSTONE_WIRE)
    w.put(10, 9, b.REPEATER, 1)
    door(22, 9)
    w.wall(23, 10, b.STONE_BUTTON, 0, 1)
    w.wall(23, 8, b.STONE_BUTTON, 2, 1)
    door(28, 9)
    w.put(28, 10, b.STONE_PLATE)
    w.put(28, 8, b.WOODEN_PLATE)
    for x, z in ((6, 13), (7, 13), (8, 13), (10, 13), (11, 13), (12, 13), (12, 14), (12, 15), (11, 15), (10, 15),
                 (8, 15), (7, 15), (6, 15), (6, 14)):
        w.block(x, z, b.REDSTONE_WIRE)
    w.block(9, 13, b.REPEATER, 1 | 12)
    w.block(9, 15, b.REPEATER, 3 | 12)
    w.block(13, 14, b.STONE)
    w.block(13, 13, b.REDSTONE_WIRE)
    w.put(5, 14, b.LEVER, 0)
    w.put(14, 13, b.OAK_TRAPDOOR, 0)
    w.block(18, 13, b.STONE)
    w.wall(19, 13, b.REDSTONE_TORCH, 3)
    w.wall(17, 13, b.LEVER, 1)
    w.block(20, 13, b.REDSTONE_WIRE)
    w.block(21, 13, b.REDSTONE_WIRE)
    w.put(22, 13, b.OAK_FENCE_GATE, 1)
    for z in (12, 14):
        w.put(22, z, b.OAK_FENCE)


def _farm(w):
    """Wheat at every stage, stems, sugar cane, cactus and saplings."""
    for x in range(5, 16):
        for z in range(-7, 3):
            if z in (-5, 0):
                w.block(x, z, b.WATER, y=-1)
                continue
            w.block(x, z, b.FARMLAND, 7, y=-1)
            if z > 0:
                w.block(x, z, b.WHEAT_CROP, (x - 5) % 8)
            elif z in (-1, -2):
                w.block(x, z, b.WHEAT_CROP, 7)
            elif z == -3 and x % 3 == 0:
                w.block(x, z, b.PUMPKIN_STEM, 7)
            elif z == -7 and x % 3 == 0:
                w.block(x, z, b.MELON_STEM, 7)
    for block_id, x in ((b.OAK_SAPLING, 20), (b.BIRCH_SAPLING, 25), (b.SPRUCE_SAPLING, 29)):
        w.put(x, -2, block_id)
    for x in range(19, 28):
        w.block(x, 1, b.WATER, y=-1)
        w.block(x, 2, b.SAND, y=-1)
        w.put(x, 2, b.SUGAR_CANE)
    for x in range(19, 28, 2):
        w.block(x, 5, b.SAND, y=-1)
        w.put(x, 5, b.CACTUS)


def _arena(w):
    """A dark room behind an iron door, where monsters appear."""
    w.box(-29, -16, -27, -13, b.STONE_BRICKS, 5, roof=b.STONE_BRICKS)
    for y in (0, 1):
        w.clear(-22, -13, y)
    w.put(-22, -13, b.IRON_DOOR, 0)
    w.wall(-21, -12, b.STONE_BUTTON, 0, 1)
    w.wall(-21, -14, b.STONE_BUTTON, 2, 1)
    for x in range(-28, -16):
        for z in range(-26, -13):
            w.block(x, z, b.COBBLESTONE, y=-1)
    for x, z in ((-25, -18), (-20, -22), (-19, -17)):
        for y in (0, 1):
            w.block(x, z, b.COBBLESTONE, y=y)


def _pens(w):
    """Cows, pigs, sheep and chickens behind fences."""
    for n, (kind, x) in enumerate((('cow', -13), ('pig', -7), ('sheep', -13), ('chicken', -7))):
        z = -20 if n < 2 else -27
        for a in range(7):
            for spot in ((x + a, z), (x + a, z + 7), (x, z + a), (x + 6, z + a)):
                w.block(*spot, b.OAK_FENCE)
        gate = (x + 3, z + 7) if n < 2 else ((x, z + 3) if x == -13 else (x + 6, z + 3))
        w.block(*gate, b.OAK_FENCE_GATE, 0 if n < 2 else 1)
        for k in range(4):
            w.game.mobs.spawn(kind, w.cell(x + 2 + k % 3, z + 2 + k, -0.5))


def _archery(w):
    """A lane between fences, with a target at the end."""
    for z in range(-28, -11):
        w.block(1, z, b.OAK_FENCE)
        w.block(8, z, b.OAK_FENCE)
    for x in range(2, 8):
        for y in range(5):
            ring = max(abs(x - 4.5), abs(y - 2))
            w.block(x, -29, b.RED_WOOL if ring < 1 else b.WHITE_WOOL if ring < 2 else b.BLUE_WOOL, y=y)


def _water_and_lava(w):
    """A fountain, a pool to swim and dive in, and a pit of lava."""
    w.box(11, 17, -20, -14, b.GLASS, 1)
    for y in range(4):
        w.block(14, -17, b.STONE, y=y)
    w.block(14, -17, b.WATER, y=4)
    for x in range(11, 18):
        for z in range(-29, -22):
            for y in range(1, 5):
                w.block(x, z, b.STONE_BRICKS if x in (11, 17) or z in (-29, -23) else b.WATER, y=-y)
            w.block(x, z, b.STONE_BRICKS, y=-5)
    w.box(20, 26, -18, -12, b.COBBLESTONE, 1)
    for x in range(20, 27):
        for z in range(-18, -11):
            w.block(x, z, b.OBSIDIAN, y=-1)
    w.block(23, -15, b.LAVA)


def _tnt(w):
    """TNT among loose blocks, inside obsidian, with a lever to set it off."""
    w.box(20, 29, -29, -21, b.OBSIDIAN, 4)
    for x in range(20, 30):
        for z in range(-29, -20):
            w.block(x, z, b.OBSIDIAN, y=-1)
    charges = ((25, -25), (26, -25), (25, -26))
    for x, z in charges:
        w.block(x, z, b.TNT)
    fuse = [(x, -25) for x in (21, 22, 23, 24)]
    for x in range(21, 29):
        for z in range(-28, -21):
            if w.rng.random() < 0.25 and (x, z) not in charges and (x, z) not in fuse:
                w.block(x, z, w.rng.choice((b.STONE, b.DIRT, b.OAK_PLANKS)))
    for x, z in fuse:
        w.block(x, z, b.REDSTONE_WIRE)
    w.block(20, -25, b.STONE)
    w.wall(19, -25, b.LEVER, 1)


def _floors_and_stairs(w):
    """Floors that sound different, stairs up to a platform, and a ladder down."""
    floors = (b.STONE, b.OAK_PLANKS, b.SAND, b.GRAVEL, b.SNOW_BLOCK, b.WHITE_WOOL, b.GLASS, b.IRON_BLOCK)
    for n, block_id in enumerate(floors):
        for x in range(-20 + n * 5, -15 + n * 5):
            for z in range(25, 29):
                w.block(x, z, block_id, y=-1)
    for k in range(6):
        w.put(24, 27 - k, b.OAK_STAIRS, 0, y=k)
        for y in range(k):
            w.block(24, 27 - k, b.OAK_PLANKS, y=y)
    for x in range(23, 27):
        for z in range(19, 22):
            w.block(x, z, b.OAK_PLANKS, y=5)
    for y in range(6):
        if not w.model.world.get(w.cell(26, 21, y)):
            w.block(26, 21, b.OAK_PLANKS, y=y)
        w.wall(26, 22, b.LADDER, 0, y)


def _portals(w):
    """A lit portal to the Nether, and a lit one to the End."""
    for z in range(-40, -36):
        for y in range(5):
            if z in (-40, -37) or y in (0, 4):
                w.block(40, z, b.OBSIDIAN, y=y)
    w.game.portals.light(w.cell(40, -39, 1))
    # Twelve frames with their eyes, looking in.
    middle = 40, -27
    for u in range(-2, 3):
        for v in range(-2, 3):
            if (abs(u) == 2) == (abs(v) == 2):
                continue
            inward = (0 if v == 2 else 2) if abs(v) == 2 else (3 if u == 2 else 1)
            w.block(middle[0] + u, middle[1] + v, b.END_PORTAL_FRAME, inward | shapes.EYE)
    for spot in strongholds.portal_inside(w.model.world, w.cell(middle[0] + 2, middle[1])):
        w.model.add_block(spot, b.END_PORTAL)


def _magic(w):
    """An enchanting table among bookshelves, and a brewing stand with water by it."""
    x0, z0 = 40, -14
    w.put(x0, z0, b.ENCHANTING_TABLE)
    for u in range(-2, 3):
        for v in range(-2, 3):
            if max(abs(u), abs(v)) == 2 and (u, v) not in ((0, 2), (-1, 2), (1, 2)):
                for y in (0, 1):
                    w.block(x0 + u, z0 + v, b.BOOKSHELF, y=y)
    w.put(40, -4, b.BREWING_STAND)
    w.block(42, -4, b.WATER, y=-1)
    w.put(38, -4, b.CHEST, 2)
    w.fill_chest([w.cell(38, -4)], [full(k) for k in (
        i.GLASS_BOTTLE, i.NETHER_WART, i.BLAZE_POWDER, i.GHAST_TEAR, i.MAGMA_CREAM, i.SPIDER_EYE,
        i.FERMENTED_SPIDER_EYE, i.SUGAR, i.GLISTERING_MELON, i.REDSTONE, i.GLOWSTONE_DUST, i.GUNPOWDER)])


def _music_and_machines(w):
    """A jukebox, note blocks with buttons, a dispenser and pistons with levers."""
    w.put(36, 6, b.JUKEBOX)
    for n, x in enumerate(range(38, 45, 2)):
        w.block(x, 6, b.NOTE_BLOCK, n * 4)
        w.wall(x, 5, b.STONE_BUTTON, 2)
    w.put(40, 14, b.DISPENSER, 0)
    w.fill_chest([w.cell(40, 14)], [full(i.ARROW), full(i.SNOWBALL), full(i.EGG)])
    w.put(40, 14, b.STONE_BUTTON, 0, y=1)
    for z, piston in ((22, b.PISTON), (26, b.STICKY_PISTON)):
        w.put(38, z, piston, 3)
        w.block(39, z, b.OAK_PLANKS)
        w.put(38, z, b.LEVER, 0, y=1)


def _rails(w):
    """A loop of rails with powered ones on a side, and minecarts on it."""
    x0, x1, z0, z1 = -44, -36, -40, -24
    for x in range(x0, x1 + 1):
        for z in range(z0, z1 + 1):
            if x in (x0, x1) or z in (z0, z1):
                w.put(x, z, b.POWERED_RAIL if x == x1 and z0 + 4 <= z <= z1 - 4 else b.RAIL, 0)
    w.put(x1 + 1, (z0 + z1) // 2, b.LEVER, 0)
    for kind, z in (('normal', -36), ('chest', -32), ('furnace', -28)):
        w.game.minecarts.add(kind, w.cell(x0, z, -0.4))


def _pond_and_friends(w):
    """A pond with a boat and squids, wild wolves, villagers and a snow golem."""
    for x in range(-44, -35):
        for z in range(-18, -7):
            for y in (1, 2, 3):
                w.block(x, z, b.WATER, y=-y)
    w.game.boats.add(w.cell(-40, -12, -0.6))
    for k in range(2):
        w.game.mobs.spawn('squid', w.cell(-42 + k * 4, -14, -2.5))
    for x in range(-44, -37):
        for z in (0, 6):
            w.block(x, z, b.OAK_FENCE)
    for z in range(0, 7):
        w.block(-44, z, b.OAK_FENCE)
        w.block(-38, z, b.OAK_FENCE)
    w.block(-41, 6, b.OAK_FENCE_GATE, 0)
    for k in range(3):
        w.game.mobs.spawn('wolf', w.cell(-42 + k * 1.5, 3, -0.5))
    for k in range(2):
        w.game.mobs.spawn('villager', w.cell(-40 + k * 2, 14, -0.5))
    w.game.mobs.spawn('snow_golem', w.cell(-36, 20, -0.5))


def _player(w):
    """Put the player by the chests, with gear, levels to enchant, and the bed as their home."""
    game = w.game
    head = [c for c in (w.cell(20, 21), w.cell(20, 20))
            if w.model.world.state(c)[0] == b.RED_BED and w.model.world.state(c)[1] & shapes.HEAD]
    game.bed = head[0] if head else None
    game.position = (CENTER[0] + START[0] + 0.0, GROUND + 0.5 + 1.25, CENTER[1] + START[1] + 0.0)
    game.rotation = (0, -8)
    game.level = 30
    game.armor = [i.make_stack(i.IRON_ARMOR + k) for k in range(4)]
    hotbar = [full(k) for k in (i.DIAMOND_SWORD, i.BOW, i.DIAMOND_PICKAXE, i.WATER_BUCKET, i.FLINT_AND_STEEL,
                                i.EYE_OF_ENDER, b.TORCH, i.STEAK, i.ARROW)]
    game.inventory[:len(hotbar)] = hotbar
    game.selected_slot = 0
    game.time_of_day = 0.05
