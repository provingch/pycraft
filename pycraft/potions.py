"""Potions: what each one does, and how the brewing stand makes one from another."""

from . import blocks, items
from .enchanting import UNDEAD

BREW_SECONDS = 20.0


class Effect(object):
    def __init__(self, name, icon, color, good=True):
        # ``icon`` is the name of its picture in the JAR.
        self.name, self.icon, self.color, self.good = name, icon, color, good


EFFECTS = {
    'speed': Effect('Speed', 'speed', (124, 175, 198)),
    'slowness': Effect('Slowness', 'slowness', (90, 108, 129), False),
    'strength': Effect('Strength', 'strength', (147, 36, 35)),
    'weakness': Effect('Weakness', 'weakness', (72, 77, 72), False),
    'healing': Effect('Instant Health', 'instant_health', (248, 36, 35)),
    'harming': Effect('Instant Damage', 'instant_damage', (67, 10, 9), False),
    'regeneration': Effect('Regeneration', 'regeneration', (205, 92, 171)),
    'poison': Effect('Poison', 'poison', (78, 147, 49), False),
    'fire_resistance': Effect('Fire Resistance', 'fire_resistance', (228, 154, 58)),
    'hunger': Effect('Hunger', 'hunger', (88, 118, 83), False),
}
# These act at once instead of lasting.
INSTANT = ('healing', 'harming')
WATER_COLOR = (56, 93, 198)

# Effect -> (end of the name, seconds of the normal, long and strong potions). None if there isn't one.
_KINDS = (
    ('speed', 'Swiftness', (180, 480, 90)), ('slowness', 'Slowness', (90, 240, None)),
    ('strength', 'Strength', (180, 480, 90)), ('weakness', 'Weakness', (90, 240, None)),
    ('healing', 'Healing', (0, None, 0)), ('harming', 'Harming', (0, None, 0)),
    ('regeneration', 'Regeneration', (45, 120, 22)), ('poison', 'Poison', (45, 120, 22)),
    ('fire_resistance', 'Fire Resistance', (180, 480, None)),
)
NORMAL, LONG, STRONG = range(3)


class Potion(object):
    """``effect`` is None for the ones that do nothing yet."""

    def __init__(self, name, effect=None, level=0, seconds=0, splash=False):
        self.name, self.effect, self.level, self.seconds, self.splash = name, effect, level, seconds, splash
        self.color = EFFECTS[effect].color if effect else WATER_COLOR


# Item ID -> potion. The IDs are in saved worlds: they can't change.
POTIONS = {}
WATER, AWKWARD, MUNDANE, THICK = range(1100, 1104)
_FIRST, _SPLASH = 1110, 100


def _add(item_id, potion):
    POTIONS[item_id] = potion
    items.add_item(item_id, potion.name, max_stack=1)


def potion_id(effect, variant=NORMAL, splash=False):
    """Return the item ID of a potion, or None if it doesn't exist."""
    place = next(i for i, kind in enumerate(_KINDS) if kind[0] == effect)
    item_id = _FIRST + place * 3 + variant + (_SPLASH if splash else 0)
    return item_id if item_id in POTIONS else None


for _id, _name in ((WATER, 'Water Bottle'), (AWKWARD, 'Awkward Potion'), (MUNDANE, 'Mundane Potion'),
                   (THICK, 'Thick Potion')):
    _add(_id, Potion(_name))
for _place, (_effect, _name, _seconds) in enumerate(_KINDS):
    for _variant, _time in enumerate(_seconds):
        if _time is not None:
            _id, _level = _FIRST + _place * 3 + _variant, 2 if _variant == STRONG else 1
            _add(_id, Potion('Potion of ' + _name, _effect, _level, _time))
            # Splashes last three quarters.
            _add(_id + _SPLASH, Potion('Splash Potion of ' + _name, _effect, _level, _time * 0.75, True))


# ----------------------------------------------------------------------
# Brewing
# ----------------------------------------------------------------------

# What an awkward potion becomes with each ingredient. In water they only make a useless one.
_FROM_AWKWARD = {
    items.SUGAR: 'speed', items.GLISTERING_MELON: 'healing', items.BLAZE_POWDER: 'strength',
    items.MAGMA_CREAM: 'fire_resistance', items.GHAST_TEAR: 'regeneration', items.SPIDER_EYE: 'poison',
}
# What a fermented spider eye turns each effect into.
_SPOILED = {'speed': 'slowness', 'fire_resistance': 'slowness', 'healing': 'harming', 'poison': 'harming',
            'strength': 'weakness', 'regeneration': 'weakness'}


def _recipes():
    """Return {(ingredient, potion): result}."""
    made = {(items.NETHER_WART, WATER): AWKWARD, (items.REDSTONE, WATER): MUNDANE,
            (items.GLOWSTONE_DUST, WATER): THICK}
    for ingredient, effect in _FROM_AWKWARD.items():
        made[ingredient, WATER] = MUNDANE
        made[ingredient, AWKWARD] = potion_id(effect)
    for base in (WATER, AWKWARD, MUNDANE, THICK):
        made[items.FERMENTED_SPIDER_EYE, base] = potion_id('weakness')
    for effect, _, _ in _KINDS:
        for splash in (False, True):
            normal = potion_id(effect, NORMAL, splash)
            for ingredient, variant in ((items.REDSTONE, LONG), (items.GLOWSTONE_DUST, STRONG)):
                better = potion_id(effect, variant, splash)
                if better is not None:
                    made[ingredient, normal] = better
            for variant in (NORMAL, LONG, STRONG):
                before = potion_id(effect, variant, splash)
                if before is None:
                    continue
                if not splash:
                    made[items.GUNPOWDER, before] = potion_id(effect, variant, True)
                if effect in _SPOILED:
                    # It stays long or strong when there is one like that.
                    spoiled = _SPOILED[effect]
                    made[items.FERMENTED_SPIDER_EYE, before] = (
                        potion_id(spoiled, variant, splash) or potion_id(spoiled, NORMAL, splash))
    return made


_RECIPES = _recipes()
INGREDIENTS = frozenset(ingredient for ingredient, _ in _RECIPES)


def brew(ingredient, stack):
    """Return the ID of what a potion becomes with an ingredient, or None."""
    return _RECIPES.get((ingredient['id'], stack['id'])) if ingredient and stack else None


def of(stack):
    """Return the potion in a stack, or None if it holds something else."""
    return POTIONS.get(stack['id']) if stack else None


ROMAN = {1: '', 2: ' II'}


def clock(seconds):
    """Write some seconds as minutes and seconds."""
    return '%d:%02d' % divmod(int(seconds), 60)


def describe(stack):
    """Return the lines that explain a potion."""
    potion = of(stack)
    if potion is None or potion.effect is None:
        return []
    line = EFFECTS[potion.effect].name + ROMAN[potion.level]
    return [line if potion.effect in INSTANT else '%s (%s)' % (line, clock(potion.seconds))]


def tick_stand(stand, dt):
    """Go on brewing. Return whether something has just been made."""
    slots = stand['slots']
    results = [brew(slots[3], bottle) for bottle in slots[:3]]
    kind = slots[3]['id'] if slots[3] else None
    if not any(results) or kind != stand.get('with'):
        # Another ingredient starts over.
        stand.update(time=0.0, **{'with': kind})
        return False
    stand['time'] += dt
    if stand['time'] < BREW_SECONDS:
        return False
    stand['time'] = 0.0
    for i, result in enumerate(results):
        if result is not None:
            slots[i] = items.make_stack(result)
    slots[3]['count'] -= 1
    if slots[3]['count'] <= 0:
        slots[3] = None
    return True


# ----------------------------------------------------------------------
# Effects on somebody, kept as {name: [level, seconds left]}
# ----------------------------------------------------------------------

# Seconds between two points of health with the first level. The second takes half.
REGENERATION_SECONDS, POISON_SECONDS = 2.5, 1.25


def give(effects, name, level, seconds):
    """Add an effect, unless there is a better one of the same kind."""
    if name not in effects or [level, seconds] > effects[name]:
        effects[name] = [level, float(seconds)]


def wear_off(effects, dt):
    """Let time pass. Return how much health is won, or lost if negative."""
    change = 0
    for name in list(effects):
        level, before = effects[name]
        after = max(0.0, before - dt)
        effects[name][1] = after
        for kind, period, by in (('regeneration', REGENERATION_SECONDS, 1), ('poison', POISON_SECONDS, -1)):
            if name == kind:
                period /= level
                change += by * (int(before / period) - int(after / period))
        if after <= 0:
            del effects[name]
    return change


def level(effects, name):
    return effects[name][0] if effects and name in effects else 0


def pace(effects):
    """Return by how much the speed is multiplied."""
    return max(0.0, 1 + 0.2 * level(effects, 'speed') - 0.15 * level(effects, 'slowness'))


def hit(effects, damage):
    """Return how hard somebody hits, when it would be ``damage`` without effects."""
    return max(0, damage + 3 * level(effects, 'strength') - 2 * level(effects, 'weakness'))


def instant(name, level, strength=1.0, undead=False):
    """Return the health that an instant potion gives, or takes if negative."""
    amount = int(6 * level * strength + 0.5)
    return amount if (name == 'healing') != undead else -amount


def is_undead(kind):
    return kind in UNDEAD
