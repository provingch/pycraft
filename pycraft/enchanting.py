"""Enchantments: what can be added to each item, and how the table chooses."""

import random

from . import blocks, items

UNDEAD = ('zombie', 'skeleton', 'pigman')
ARTHROPODS = ('spider', 'cave_spider', 'silverfish')

MOST_SHELVES = 15
WORDS = ('ancient', 'ash', 'bind', 'bright', 'deep', 'ember', 'even', 'fathom', 'gale', 'hollow', 'iron', 'keen',
         'lunar', 'marrow', 'night', 'old', 'pale', 'quiet', 'root', 'salt', 'seven', 'star', 'thorn', 'under',
         'vein', 'warden', 'wild', 'zenith')

DIGGERS = (items.PICKAXE, items.AXE, items.SHOVEL)
HELMET, BOOTS = 0, 3


class Enchantment(object):
    """``first`` and ``step`` tell the power needed for each level, and
    ``span`` how much more power still gives it."""

    def __init__(self, name, most, weight, first, step, span, kinds, group=None, slot=None):
        self.name, self.most, self.weight = name, most, weight
        self.first, self.step, self.span = first, step, span
        self.kinds, self.slot = kinds, slot
        # Two of the same group can't go together.
        self.group = group

    def fits(self, stack):
        return items.tool_kind(stack) in self.kinds and (self.slot is None or items.armor_slot(stack) == self.slot)

    def best_level(self, power):
        """Return the highest level that some power gives, or 0."""
        for level in range(self.most, 0, -1):
            lowest = self.first + (level - 1) * self.step
            if lowest <= power <= lowest + self.span:
                return level
        return 0


_SWORD, _ARMOR, _BOW = (items.SWORD,), (items.ARMOR,), (items.BOW_KIND,)
ENCHANTMENTS = {
    'sharpness': Enchantment('Sharpness', 5, 10, 1, 11, 20, _SWORD, 'damage'),
    'smite': Enchantment('Smite', 5, 5, 5, 8, 20, _SWORD, 'damage'),
    'bane': Enchantment('Bane of Arthropods', 5, 5, 5, 8, 20, _SWORD, 'damage'),
    'knockback': Enchantment('Knockback', 2, 5, 5, 20, 50, _SWORD),
    'fire_aspect': Enchantment('Fire Aspect', 2, 2, 10, 20, 50, _SWORD),
    'looting': Enchantment('Looting', 3, 2, 15, 9, 50, _SWORD),
    'efficiency': Enchantment('Efficiency', 5, 10, 1, 10, 50, DIGGERS),
    'silk_touch': Enchantment('Silk Touch', 1, 1, 15, 0, 50, DIGGERS, 'drops'),
    'fortune': Enchantment('Fortune', 3, 2, 15, 9, 50, DIGGERS, 'drops'),
    'unbreaking': Enchantment('Unbreaking', 3, 5, 5, 8, 50, DIGGERS + _SWORD + _ARMOR + _BOW),
    'protection': Enchantment('Protection', 4, 10, 1, 11, 20, _ARMOR, 'protection'),
    'fire_protection': Enchantment('Fire Protection', 4, 5, 10, 8, 12, _ARMOR, 'protection'),
    'blast_protection': Enchantment('Blast Protection', 4, 2, 5, 8, 12, _ARMOR, 'protection'),
    'projectile_protection': Enchantment('Projectile Protection', 4, 5, 3, 6, 15, _ARMOR, 'protection'),
    'feather_falling': Enchantment('Feather Falling', 4, 5, 5, 6, 10, _ARMOR, slot=BOOTS),
    'respiration': Enchantment('Respiration', 3, 2, 10, 10, 30, _ARMOR, slot=HELMET),
    'aqua_affinity': Enchantment('Aqua Affinity', 1, 2, 1, 0, 40, _ARMOR, slot=HELMET),
    'power': Enchantment('Power', 5, 10, 1, 10, 15, _BOW),
    'punch': Enchantment('Punch', 2, 2, 12, 20, 25, _BOW),
    'flame': Enchantment('Flame', 1, 2, 20, 0, 50, _BOW),
    'infinity': Enchantment('Infinity', 1, 1, 20, 0, 50, _BOW),
}

# How easily each material takes enchantments.
TOOL_EASE = {'wood': 15, 'stone': 5, 'iron': 14, 'diamond': 10, 'gold': 22}
ARMOR_EASE = {'leather': 15, 'chainmail': 12, 'iron': 9, 'diamond': 10, 'golden': 25}

# Kind of damage -> the enchantment made for it, and how good it is.
SPECIAL_PROTECTION = {'blast': ('blast_protection', 1.5), 'projectile': ('projectile_protection', 1.5),
                      'fire': ('fire_protection', 1.25), 'fall': ('feather_falling', 2.5)}

# Blocks that Silk Touch gets whole, although they usually give something else.
WHOLE = frozenset((
    blocks.STONE, blocks.GRASS, blocks.MYCELIUM, blocks.COAL_ORE, blocks.DIAMOND_ORE, blocks.REDSTONE_ORE,
    blocks.LAPIS_ORE, blocks.GLASS, blocks.ICE, blocks.CLAY, blocks.GLOWSTONE, blocks.MELON, blocks.SNOW_BLOCK,
    blocks.BOOKSHELF, blocks.BROWN_MUSHROOM_BLOCK, blocks.RED_MUSHROOM_BLOCK)) | blocks.LEAF_BLOCKS


def can_enchant(stack):
    """Return whether the table works on an item: only once, and not on every tool."""
    return bool(stack) and not stack.get('enchants') and any(e.fits(stack) for e in ENCHANTMENTS.values())


def clean(enchants):
    """Return the valid part of saved enchantments."""
    if not isinstance(enchants, dict):
        return {}
    return {key: min(ENCHANTMENTS[key].most, int(level)) for key, level in enchants.items()
            if key in ENCHANTMENTS and int(level) > 0}


def describe(stack):
    """Return a line for each enchantment of an item."""
    return ['%s %s' % (ENCHANTMENTS[key].name, ('I', 'II', 'III', 'IV', 'V')[level - 1])
            if ENCHANTMENTS[key].most > 1 else ENCHANTMENTS[key].name
            for key, level in (stack.get('enchants') or {}).items()]


def count_shelves(world, table):
    """Return how many bookshelves help a table: two blocks away, with air between."""
    x, y, z = table
    found = 0
    for dx in (-1, 0, 1):
        for dz in (-1, 0, 1):
            if (dx, dz) == (0, 0) or any((x + dx, y + up, z + dz) in world for up in (0, 1)):
                continue
            behind = {(2 * dx, 2 * dz)} | ({(2 * dx, dz), (dx, 2 * dz)} if dx and dz else set())
            found += sum(world.get((x + bx, y + up, z + bz)) == blocks.BOOKSHELF
                         for bx, bz in behind for up in (0, 1))
    return min(MOST_SHELVES, found)


def offers(shelves):
    """Return the cost in levels of the three choices."""
    base = random.randint(1, 8) + shelves // 2 + random.randint(0, shelves)
    return [max(base // 3, 1), base * 2 // 3 + 1, max(base, shelves * 2)]


def words():
    """Return what the table says about a choice. It means nothing."""
    return ' '.join(random.sample(WORDS, 3))


def _choose(options):
    """Pick one of some (key, level) pairs by its weight."""
    pick = random.randrange(sum(ENCHANTMENTS[key].weight for key, _ in options))
    for key, level in options:
        pick -= ENCHANTMENTS[key].weight
        if pick < 0:
            return key, level


def roll(stack, cost):
    """Return the enchantments that an item gets for some levels."""
    ease = (ARMOR_EASE if items.tool_kind(stack) == items.ARMOR else TOOL_EASE).get(items.tool_material(stack), 1)
    power = cost + 1 + random.randint(0, ease // 4) + random.randint(0, ease // 4)
    power = max(1, int(round(power * (1 + (random.random() + random.random() - 1) * 0.15))))
    options = [(key, e.best_level(power)) for key, e in ENCHANTMENTS.items() if e.fits(stack)]
    options = [(key, level) for key, level in options if level]
    if not options:
        # Too much power for everything: the weakest one that fits still works.
        key = next(key for key, e in ENCHANTMENTS.items() if e.fits(stack))
        return {key: ENCHANTMENTS[key].most}
    chosen = {}
    while options:
        key, level = _choose(options)
        chosen[key] = level
        group = ENCHANTMENTS[key].group
        options = [(k, n) for k, n in options if k != key and (group is None or ENCHANTMENTS[k].group != group)]
        power //= 2
        if random.randrange(50) > power:
            break
    return chosen


def extra_damage(stack, kind):
    """Return how much more a weapon hurts a kind of mob."""
    damage = 1.25 * items.enchantment(stack, 'sharpness')
    if kind in UNDEAD:
        damage += 2.5 * items.enchantment(stack, 'smite')
    if kind in ARTHROPODS:
        damage += 2.5 * items.enchantment(stack, 'bane')
    return int(round(damage))


def protection(armor, cause):
    """Return how many twenty-fifths of some damage the enchantments of the armor stop."""
    total = 0
    for piece in armor:
        for key, strength in (('protection', 0.75), SPECIAL_PROTECTION.get(cause, (None, 0))):
            level = items.enchantment(piece, key)
            if level:
                total += int((6 + level * level) / 3.0 * strength)
    total = min(25, total)
    return min(20, (total + 1) // 2 + random.randint(0, total // 2))


def more_drops(block_id, count, fortune):
    """Return how many items an ore gives with Fortune."""
    if not fortune:
        return count
    if block_id == blocks.REDSTONE_ORE:
        return count + random.randint(0, fortune)
    if block_id in (blocks.COAL_ORE, blocks.DIAMOND_ORE, blocks.LAPIS_ORE):
        return count * max(1, random.randint(0, fortune + 1))
    if block_id == blocks.GLOWSTONE:
        return min(4, count + random.randint(0, fortune))
    if block_id == blocks.MELON:
        return min(9, count + random.randint(0, fortune))
    return count
