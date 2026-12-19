"""Animals and monsters: where they appear, how they move and what they drop."""

import math
import random

from . import blocks, items, options, physics, potions, shapes, sky, structures, terrain
from .arrows import ARROW_GRAVITY, SKELETON_SPEED
from .throwables import GRAVITY as THROW_GRAVITY, SPEED as THROW_SPEED
from .fire import BURNING, HEAT
from .config import (CURRENT_SPEED, END, GRAVITY, JUMP_SPEED, NETHER, OVERWORLD, PLAYER_FEET, SEA_LEVEL,
                     TERMINAL_VELOCITY)
from .utils import normalize

# Mobs further than this stand still; monsters disappear.
ACTIVE_DISTANCE = 48
MONSTER_DISTANCE = 40
# Most monsters at once, and seconds between new ones, in each dimension.
MAX_MONSTERS = {OVERWORLD: 6, NETHER: 10, END: 14}
SPAWN_SECONDS = {OVERWORLD: 12.0, NETHER: 5.0, END: 3.0}
MAX_GHASTS = 2
# Chunks around the player that get their animals, and how many do.
POPULATE_RADIUS = 4
HERD_CHANCE = 0.1
# With fewer animals around, new ones come from time to time.
FEW_ANIMALS = 6
# A creeper lights up this close, gives up beyond the second distance, and
# explodes after some seconds.
FUSE_START, FUSE_STOP = 3.0, 7.0
FUSE_SECONDS = 1.5
CREEPER_POWER = 3.0
# Degrees per second that mobs turn, and how far the head goes from the body.
TURN_SPEED, HEAD_TURN = 420.0, 70.0
# Mobs look at a player this close.
NOTICE_DISTANCE = 8.0
# Speed of a mob that gets hit, across and up, and what is left of it after a
# twentieth of a second.
PUSH_SPEED, PUSH_UP = 7.0, 5.0
GROUND_GLIDE, AIR_GLIDE = 0.546, 0.91
DEATH_SECONDS = 0.8
# Skeletons shoot from this close, so many seconds apart, aiming for the last of them.
SHOOT_DISTANCE = 11.0
SHOOT_SECONDS, AIM_SECONDS = 2.5, 1.0
# Ghasts and blazes shoot from this close. A ghast charges and shoots a second
# later; a blaze burns for a moment and shoots three times.
FIREBALL_DISTANCE = {'ghast': 48.0, 'blaze': 24.0}
GHAST_SECONDS, GHAST_CHARGE = 3.0, 1.0
BLAZE_SECONDS, BLAZE_CHARGE, BLAZE_SHOTS, BLAZE_GAP = 5.0, 1.0, 3, 0.3
# How far pigmen call each other, and how long they stay angry.
RAGE_DISTANCE, RAGE_SECONDS = 32.0, (20.0, 40.0)
# Seconds that magma cubes wait between jumps, near the player and alone.
HOP_SECONDS = (0.6, 1.5), (2.0, 5.0)
# Seconds between the sounds a mob makes, and blocks between its steps.
TALK_SECONDS = 6.0, 20.0
STRIDE = 1.2
# Squids around the player at most, how often more come, and how they swim:
# a push every few seconds that fades.
MAX_SQUIDS, SQUID_SECONDS, SQUID_LOWEST = 5, 4.0, 46
SQUID_PUSH, SQUID_GLIDE, SQUID_WAIT = 2.6, 0.35, (1.0, 4.0)
# Squids out of the water lose health each second.
DRY_DAMAGE = 1.0
# Snow golems throw at monsters this close, so many seconds apart, and melt
# where it is hot or wet, losing health each second.
GOLEM_REACH, GOLEM_SECONDS, MELT_DAMAGE = 16.0, 1.0, 1.0
# Wolves live in forests and snowy places. One bone in three tames one, which
# then has more health, bites harder, follows its owner from further than
# the first distance, and jumps next to them from further than the second.
WOLF_BIOMES = (terrain.BIRCH_FOREST, terrain.SNOWY, terrain.FOREST, terrain.TAIGA)
TAME_CHANCE, TAME_HEALTH, TAME_DAMAGE = 1 / 3.0, 20, 4
FOLLOW_DISTANCE, CATCH_UP_DISTANCE, STAY_DISTANCE = 6.0, 12.0, 2.5
# Meat that heals a tamed wolf, by as many points as it feeds.
WOLF_FOOD = (items.RAW_PORKCHOP, items.COOKED_PORKCHOP, items.RAW_BEEF, items.STEAK, items.RAW_CHICKEN,
             items.COOKED_CHICKEN, items.ROTTEN_FLESH)
# Villagers walk back home from further than this.
HOME_DISTANCE = 14.0


def _turn(angle, wanted, most):
    """Turn an angle towards another one, at most some degrees."""
    return angle + max(-most, min(most, (wanted - angle + 180) % 360 - 180))


class Kind(object):
    def __init__(self, health, speed, half_width, height, drops, hostile=False, damage=0, burns=False, climbs=False, weight=1,
                 home=OVERWORLD, fireproof=False, flies=False, hop=0.0, splits=None, voice=None, reach=MONSTER_DISTANCE,
                 points=5, swims=False):
        self.health, self.speed = health, speed
        self.half_width, self.height = half_width, height
        # (item, fewest, most)
        self.drops = drops
        self.hostile, self.damage, self.burns = hostile, damage, burns
        self.climbs = climbs
        # How common it is among the animals or the monsters.
        self.weight = weight
        self.home = home
        self.fireproof, self.flies = fireproof, flies
        # Speed of the jumps of those that move that way, and what they break into.
        self.hop, self.splits = hop, splits
        # Whose sounds it makes, if they are not its own.
        self.voice = voice
        # How far from the player it disappears.
        self.reach = reach
        # Experience of a monster.
        self.points = points
        # It lives in water and, like monsters, goes away when far.
        self.swims = swims
        self.despawns = hostile or swims


# Seconds after a hit in which a dying mob still gives its experience to the player.
CLAIM_SECONDS = 5.0

KINDS = {
    'zombie': Kind(20, 1.3, 0.3, 1.8, [(items.ROTTEN_FLESH, 0, 2)], hostile=True, damage=2, burns=True, weight=35),
    'skeleton': Kind(16, 1.1, 0.3, 1.8, [(items.BONE, 0, 2), (items.ARROW, 0, 2)],
                     hostile=True, burns=True, weight=25),
    'creeper': Kind(20, 1.2, 0.3, 1.7, [(items.GUNPOWDER, 0, 2)], hostile=True, weight=20),
    'spider': Kind(16, 1.7, 0.7, 0.9, [(items.STRING, 0, 2), (items.SPIDER_EYE, 0, 1)],
                   hostile=True, damage=2, climbs=True, weight=20),
    # Smaller, through gaps of one block, and its bite poisons. Only from the cages of mineshafts.
    'cave_spider': Kind(12, 1.9, 0.35, 0.5, [(items.STRING, 0, 2), (items.SPIDER_EYE, 0, 1)],
                        hostile=True, damage=2, climbs=True, weight=0, voice='spider'),
    'pigman': Kind(20, 1.2, 0.3, 1.9, [(items.ROTTEN_FLESH, 0, 1), (items.GOLD_NUGGET, 0, 1)], hostile=True, damage=5,
                   weight=70, home=NETHER, fireproof=True),
    'ghast': Kind(10, 3.0, 2.0, 4.0, [(items.GUNPOWDER, 0, 2), (items.GHAST_TEAR, 0, 1)], hostile=True,
                  weight=20, home=NETHER, fireproof=True, flies=True, reach=72),
    # They only appear in fortresses, also instead of pigmen.
    'blaze': Kind(20, 2.5, 0.3, 1.8, [(items.BLAZE_ROD, 0, 1)], hostile=True, damage=6, weight=0, home=NETHER,
                  fireproof=True, flies=True, points=10),
    'magma_cube': Kind(16, 4.5, 1.0, 2.04, [(items.MAGMA_CREAM, 0, 1)], hostile=True, damage=6, weight=5, home=NETHER,
                       fireproof=True, hop=15.0, splits='medium_magma_cube', points=4),
    'medium_magma_cube': Kind(4, 3.8, 0.5, 1.02, [(items.MAGMA_CREAM, 0, 1)], hostile=True, damage=4, weight=5,
                              home=NETHER, fireproof=True, hop=11.5, splits='small_magma_cube', voice='magma_cube', points=2),
    'small_magma_cube': Kind(1, 3.2, 0.25, 0.51, [], hostile=True, damage=3, weight=5, home=NETHER, fireproof=True,
                             hop=9.5, voice='magma_cube', points=1),
    # Slimes appear only deep down, in some chunks, as one of three sizes.
    'slime': Kind(16, 2.4, 1.0, 2.04, [], hostile=True, damage=4, weight=10, hop=9.0, splits='medium_slime', points=4),
    'medium_slime': Kind(4, 2.0, 0.5, 1.02, [], hostile=True, damage=2, weight=0, hop=8.0, splits='small_slime',
                         voice='slime', points=2),
    'small_slime': Kind(1, 1.7, 0.25, 0.51, [(items.SLIMEBALL, 0, 2)], hostile=True, weight=0, hop=7.0, voice='slime',
                        points=1),
    'cow': Kind(10, 1.0, 0.45, 1.4, [(items.LEATHER, 0, 2), (items.RAW_BEEF, 1, 3)], weight=8),
    # Only on mushroom islands.
    'mooshroom': Kind(10, 1.0, 0.45, 1.4, [(items.LEATHER, 0, 2), (items.RAW_BEEF, 1, 3)], weight=0, voice='cow'),
    'pig': Kind(10, 1.1, 0.45, 0.9, [(items.RAW_PORKCHOP, 1, 3)], weight=10),
    'sheep': Kind(8, 1.0, 0.45, 1.3, [], weight=12),
    'villager': Kind(20, 0.9, 0.3, 1.95, [], weight=0),
    'squid': Kind(10, 2.5, 0.4, 0.95, [(items.INK_SAC, 1, 3)], weight=0, swims=True, reach=64),
    # Wolves have more health once tamed.
    'wolf': Kind(8, 1.6, 0.3, 0.85, [], damage=2, weight=8),
    'snow_golem': Kind(4, 1.1, 0.35, 1.8, [(items.SNOWBALL, 0, 15)], weight=0),
    'chicken': Kind(4, 1.0, 0.2, 0.7, [(items.FEATHER, 0, 2), (items.RAW_CHICKEN, 1, 1)], weight=10),
    # In strongholds, from cages and from blocks that hide them.
    'silverfish': Kind(8, 1.7, 0.2, 0.3, [], hostile=True, damage=1, weight=0, points=5),
    # Calm until looked in the eyes or hit.
    'enderman': Kind(40, 1.3, 0.3, 2.9, [(items.ENDER_PEARL, 0, 1)], hostile=True, damage=7, weight=4, reach=64),
    # The End: its dragon, and the crystals on the pillars that heal it.
    'ender_dragon': Kind(200, 14.0, 3.5, 3.0, [], hostile=True, damage=10, weight=0, home=END, fireproof=True,
                         flies=True, reach=512, points=20000),
    'end_crystal': Kind(1, 0.0, 1.0, 2.0, [], weight=0, home=END, fireproof=True, reach=512),
}
# They stay where they are, however far the player goes.
KINDS['ender_dragon'].despawns = False

# What animals that die on fire drop.
ROASTED = {items.RAW_BEEF: items.STEAK, items.RAW_PORKCHOP: items.COOKED_PORKCHOP,
           items.RAW_CHICKEN: items.COOKED_CHICKEN}

WOOL = {
    'white': blocks.WHITE_WOOL, 'black': blocks.BLACK_WOOL, 'gray': blocks.GRAY_WOOL,
    'light_gray': blocks.LIGHT_GRAY_WOOL, 'brown': blocks.BROWN_WOOL, 'pink': blocks.PINK_WOOL,
}
# How common each color of sheep is, in thousandths.
SHEEP_COLORS = {'white': 818, 'black': 50, 'gray': 50, 'light_gray': 50, 'brown': 30, 'pink': 2}


# Endermen: what they pick up, how often they take and leave a block and how
# far they go when they teleport. Water hurts them, a point each second.
CARRIED = frozenset((blocks.GRASS, blocks.DIRT, blocks.SAND, blocks.GRAVEL, blocks.DANDELION, blocks.POPPY,
                     blocks.BROWN_MUSHROOM, blocks.RED_MUSHROOM, blocks.TNT, blocks.CACTUS, blocks.CLAY,
                     blocks.PUMPKIN, blocks.MELON, blocks.MYCELIUM))
TAKE_EVERY, LEAVE_EVERY = 20.0, 30.0
TELEPORT_REACH = 32
# How far a hurt silverfish calls the others.
WAKE_REACH = 5
# How far it notices being looked at, and for how long it stays angry.
STARE_DISTANCE, STARE_RAGE = 64.0, 30.0


# Both spiders: calm in the light, and poison does them nothing.
SPIDERS = ('spider', 'cave_spider')
# How long the bite of a cave spider poisons.
POISON_BITE = 7.0

# The dragon flies around the middle of the island, and now and then at the player.
CIRCLE_RADIUS, CIRCLE_HEIGHT = 60.0, 74.0
CIRCLE_SECONDS, CHARGE_SECONDS, LEAVE_SECONDS = (6.0, 14.0), 8.0, 4.0
# Crystals this close heal it, a point every so often. Losing the one that heals it hurts.
HEAL_REACH, HEAL_SECONDS, CRYSTAL_LOSS = 32.0, 0.5, 10
# What it doesn't break as it flies.
DRAGON_PROOF = frozenset((blocks.END_STONE, blocks.OBSIDIAN, blocks.BEDROCK, blocks.END_PORTAL, blocks.DRAGON_EGG,
                          blocks.END_PORTAL_FRAME))
# How long it takes to die, rising and bursting.
DRAGON_DEATH = 8.0


# Slimes appear below this height, in about one chunk in ten.
SLIME_HEIGHT, SLIME_CHUNKS = 40, 0.1
SLIME_SIZES = ('slime', 'medium_slime', 'small_slime')


def is_slime_chunk(seed, cx, cz):
    """Return whether slimes can appear in a chunk of a world."""
    return random.Random('slime %d %d %d' % (seed, cx, cz)).random() < SLIME_CHUNKS


def _pick(rng, weights):
    return rng.choices(list(weights), list(weights.values()))[0]


class Mobs(object):
    """The mobs of the open world. ``game`` is the window with the player."""

    def __init__(self, game):
        self.game = game
        self.all = []
        # Dead ones that are still falling over.
        self.dying = []
        # Chunks that already got their animals.
        self.populated = set()
        self.spawn_timer = 0.0
        self.animal_timer = 0.0
        self.populate_timer = 0.0
        self.squid_timer = 0.0

    # ------------------------------------------------------------------
    # Saving
    # ------------------------------------------------------------------

    def state(self):
        """Return what is saved with the world. Monsters are not."""
        kept = ('kind', 'yaw', 'health', 'color', 'sheared', 'effects', 'job', 'style', 'home', 'tame', 'sitting', 'carry')
        return {
            'animals': [dict({k: mob[k] for k in kept if k in mob}, pos=[round(c, 3) for c in mob['pos']])
                        for mob in self.all if not KINDS[mob['kind']].despawns],
            'populated': sorted(self.populated),
        }

    def load(self, state):
        self.populated = {tuple(key) for key in state.get('populated', [])}
        for saved in state.get('animals', []):
            if saved.get('kind') in KINDS:
                self.spawn(**saved)

    # ------------------------------------------------------------------
    # Appearing
    # ------------------------------------------------------------------

    def spawn(self, kind, pos, **state):
        mob = {'kind': kind, 'pos': [float(c) for c in pos], 'yaw': random.uniform(0, 360),
               'health': KINDS[kind].health, 'vel_y': 0.0, 'attack_cooldown': 0.0}
        if kind == 'sheep':
            mob['color'] = _pick(random, SHEEP_COLORS)
        elif kind == 'chicken':
            mob['egg'] = random.uniform(300, 600)
        mob.update(state)
        self.all.append(mob)
        return mob

    def monsters(self):
        return [mob for mob in self.all if KINDS[mob['kind']].hostile]

    def remove_monsters(self):
        self.all = [mob for mob in self.all if not KINDS[mob['kind']].hostile or not KINDS[mob['kind']].despawns]

    def _fits(self, kind, pos):
        return physics.is_free(self.game.model.world, *self._body(kind, pos))

    @staticmethod
    def _body(kind, pos):
        return physics.body(pos, KINDS[kind].half_width, 0.0, KINDS[kind].height)

    def body(self, mob):
        """Return the corners of the space a mob takes up."""
        return self._body(mob['kind'], mob['pos'])

    def light_level(self, cell):
        """Return the light level of a cell, with less sunlight at night."""
        light = self.game.model.light
        night = 11 * (1 - sky.daylight(self.game.time_of_day) * (1 - self.game.weather.darkness()))
        return max(light.block_at(cell), light.sky_at(cell) - night)

    def _spawn_monster(self):
        dimension = self.game.model.dimension
        if dimension == END:
            kind = 'enderman'
        else:
            kind = _pick(random, {name: k.weight for name, k in KINDS.items() if k.hostile and k.home == dimension})
        if kind == 'ghast':
            if sum(mob['kind'] == 'ghast' for mob in self.all) >= MAX_GHASTS:
                return
            pos = self._open_place(kind)
        elif kind == 'slime':
            kind = random.choice(SLIME_SIZES)
            pos = self._dark_place(kind, 16)
            if pos is not None and (pos[1] >= SLIME_HEIGHT or not is_slime_chunk(
                    self.game.seed, int(math.floor(pos[0])) >> 4, int(math.floor(pos[2])) >> 4)):
                pos = None
        else:
            pos = self._dark_place(kind, 8 if dimension == OVERWORLD else 16)
        if pos is None or (dimension == OVERWORLD and self.game.weather.biome(
                int(math.floor(pos[0])), int(math.floor(pos[2]))) == terrain.MUSHROOM):
            # Mushroom islands have no monsters.
            return
        fortress = dimension == NETHER and structures.fortress_at(
            pos[0], pos[2], self.game.model.kept.get(structures.SINCE['fortress'], frozenset()))
        if kind == 'pigman' and fortress and fortress.holds(pos) and random.random() < 0.4:
            kind = 'blaze'
        self.spawn(kind, pos)
        if kind == 'pigman':
            # They come in groups.
            for _ in range(random.randint(1, 3)):
                beside = pos[0] + random.randint(-2, 2), pos[1], pos[2] + random.randint(-2, 2)
                if self._fits(kind, beside) and not self._fits(kind, (beside[0], beside[1] - 1, beside[2])):
                    self.spawn(kind, beside)

    def _open_place(self, kind):
        """Return a place in the air, not too close, where a big one fits, or None."""
        world = self.game.model.world
        for _ in range(12):
            angle, away = random.uniform(0, 2 * math.pi), random.uniform(18, 40)
            x, y, z = [p + d for p, d in zip(self.game.position, (
                math.cos(angle) * away, random.uniform(-12, 16), math.sin(angle) * away))]
            middle = normalize((x, y + 2, z))
            if self.game.model.is_loaded(middle) and 34 < y < 115 and not world.get(middle) and self._fits(kind, (x, y, z)):
                return x, y, z
        return None

    def _dark_place(self, kind, brightest=8):
        """Return a place near the player, with less light than some, where a monster fits, or None."""
        px, py, pz = self.game.position
        model = self.game.model
        for _ in range(20):
            x = int(round(px)) + random.randint(-12, 12)
            z = int(round(pz)) + random.randint(-12, 12)
            # The first floor below a random height, on the surface or in a cave.
            start = int(round(py)) + random.randint(-8, 8)
            if not model.is_loaded((x, start, z)) or shapes.collision_at(model.world, (x, start, z)):
                continue
            for y in range(start, start - 9, -1):
                boxes = shapes.collision_at(model.world, (x, y - 1, z))
                if boxes:
                    break
            else:
                continue
            pos = (float(x), y - 1.5 + max(box[4] for box in boxes), float(z))
            if (4 <= math.hypot(x - px, z - pz) <= 16 and self.light_level((x, y, z)) < brightest
                    and not blocks.is_liquid(model.world.get((x, y, z))) and self._fits(kind, pos)):
                return pos
        return None

    def _populate(self):
        """Give its animals to one nearby chunk that has not had them yet."""
        cx, cz = [int(round(self.game.position[a])) >> 4 for a in (0, 2)]
        for dx in range(-POPULATE_RADIUS, POPULATE_RADIUS + 1):
            for dz in range(-POPULATE_RADIUS, POPULATE_RADIUS + 1):
                key = cx + dx, cz + dz
                if key not in self.populated and key in self.game.model.world.chunks:
                    self.populated.add(key)
                    for job, place in structures.homes(self.game.model, key):
                        found = structures.village_at(place[0], place[2])
                        self.spawn('villager', place, job=job, style=found.style, home=list(place))
                    rng = random.Random('%d %d %d' % ((self.game.seed,) + key))
                    if rng.random() < HERD_CHANCE:
                        self._spawn_herd(key, rng)
                    return

    def _spawn_herd(self, key, rng):
        """Put two to four animals of a kind on the grass of a chunk."""
        chunk = self.game.model.world.chunks[key]
        middle = key[0] * 16 + 8, key[1] * 16 + 8
        biome = self.game.weather.biome(*middle)
        wild = biome in WOLF_BIOMES
        kind = _pick(rng, {name: k.weight for name, k in KINDS.items() if not k.hostile and (wild or name != 'wolf')})
        ground = blocks.GRASS
        if biome == terrain.MUSHROOM:
            kind, ground = 'mooshroom', blocks.MYCELIUM
        left = rng.randint(2, 4)
        for _ in range(20):
            x, z = rng.randrange(16), rng.randrange(16)
            y = chunk.heights[z << 4 | x]
            pos = key[0] * 16 + x, y + 0.5, key[1] * 16 + z
            if chunk.blocks[y << 8 | z << 4 | x] == ground and self._fits(kind, pos):
                self.spawn(kind, pos)
                left -= 1
                if not left:
                    return

    def _bring_animals(self):
        """Replace hunted animals, out of the player's sight."""
        px, _, pz = self.game.position
        near = sum(1 for mob in self.all if not KINDS[mob['kind']].despawns and self._away(mob) < ACTIVE_DISTANCE)
        if near < FEW_ANIMALS:
            angle = random.uniform(0, 2 * math.pi)
            key = int(px + 36 * math.cos(angle)) >> 4, int(pz + 36 * math.sin(angle)) >> 4
            if key in self.game.model.world.chunks:
                self._spawn_herd(key, random)

    def _bring_squids(self):
        """Put a few squids in deep water near the player, out of sight, while there are few."""
        room = MAX_SQUIDS - sum(mob['kind'] == 'squid' for mob in self.all)
        if room <= 0:
            return
        world, model = self.game.model.world, self.game.model
        px, _, pz = self.game.position
        angle, away = random.uniform(0, 2 * math.pi), random.uniform(20, 40)
        x, z = int(round(px + away * math.cos(angle))), int(round(pz + away * math.sin(angle)))
        y = random.randint(SQUID_LOWEST, SEA_LEVEL - 2)
        if not model.is_loaded((x, y, z)) or any(world.get((x, y + dy, z)) != blocks.WATER for dy in (-1, 0, 1)):
            return
        for _ in range(min(room, random.randint(2, 4))):
            pos = x + random.uniform(-1.5, 1.5), y - 0.4, z + random.uniform(-1.5, 1.5)
            if world.get(normalize((pos[0], pos[1] + 0.5, pos[2]))) == blocks.WATER and self._fits('squid', pos):
                self.spawn('squid', pos)

    # ------------------------------------------------------------------
    # Each tick
    # ------------------------------------------------------------------

    def _away(self, mob):
        """Return the horizontal distance to the player."""
        return math.hypot(mob['pos'][0] - self.game.position[0], mob['pos'][2] - self.game.position[2])

    def tick(self, dt):
        if not self.game.is_survival:
            self.remove_monsters()
        elif self.game.options['difficulty'] == options.PEACEFUL:
            # No monsters, but the dragon of the End.
            self.all = [mob for mob in self.all if mob['kind'] == 'ender_dragon' or not KINDS[mob['kind']].hostile
                        or not KINDS[mob['kind']].despawns]
        else:
            dimension = self.game.model.dimension
            self.spawn_timer += dt
            if self.spawn_timer >= SPAWN_SECONDS[dimension]:
                self.spawn_timer = 0.0
                if len(self.monsters()) < MAX_MONSTERS[dimension]:
                    self._spawn_monster()
        # There are no animals in the Nether.
        wild = self.game.model.dimension == OVERWORLD
        self.populate_timer += dt
        if wild and self.populate_timer >= 0.1:
            self.populate_timer = 0.0
            self._populate()
        self.animal_timer += dt
        if wild and self.animal_timer >= 60.0:
            self.animal_timer = 0.0
            self._bring_animals()
        self.squid_timer += dt
        if wild and self.squid_timer >= SQUID_SECONDS:
            self.squid_timer = 0.0
            self._bring_squids()

        for mob in list(self.dying):
            mob['dying'] += dt
            if mob['kind'] == 'ender_dragon':
                self._dragon_dies(mob, dt)
            elif mob['dying'] >= DEATH_SECONDS:
                self.dying.remove(mob)
                self.game.puff(mob['pos'], KINDS[mob['kind']].height)
            else:
                mob['hurt'] = 1.0
                self._walk(mob, None, 0.0, dt)

        for mob in list(self.all):
            mob['claimed'] = max(0.0, mob.get('claimed', 0.0) - dt)
            kind = KINDS[mob['kind']]
            if mob['kind'] == 'end_crystal':
                mob['age'] = mob.get('age', 0.0) + dt
                continue
            away = self._away(mob)
            loaded = self.game.model.is_loaded(normalize(mob['pos']))
            if kind.despawns and (away > kind.reach or not loaded
                                 or abs(mob['pos'][1] - self.game.position[1]) > max(24, kind.reach - 16)):
                self.all.remove(mob)
            elif (loaded or mob['kind'] == 'ender_dragon') and away < max(ACTIVE_DISTANCE, kind.reach):
                mob['hurt'] = max(0.0, mob.get('hurt', 0.0) - dt)
                mob['age'] = mob.get('age', random.uniform(0, 9)) + dt
                if mob.get('effects'):
                    self._tick_effects(mob, kind, dt)
                if self._burn(mob, kind, dt) or self._prick(mob):
                    continue
                self._look(mob, kind, dt)
                mob['talk'] = mob.get('talk', random.uniform(1, TALK_SECONDS[1])) - dt
                if mob['talk'] <= 0:
                    mob['talk'] = random.uniform(*TALK_SECONDS)
                    self._sound(mob)
                if kind.swims:
                    self._tick_squid(mob, kind, dt)
                elif mob['kind'] == 'snow_golem':
                    self._tick_golem(mob, kind, dt)
                elif mob['kind'] == 'wolf':
                    self._tick_wolf(mob, kind, dt)
                elif kind.hostile:
                    self._tick_monster(mob, kind, dt)
                else:
                    self._tick_animal(mob, kind, dt)

    def _sound(self, mob, what=''):
        """Play a mob's own voice, or how it complains or dies. Some are silent."""
        if what or mob['kind'] not in ('creeper', 'squid', 'snow_golem', 'end_crystal'):
            self.game.sounds.play((KINDS[mob['kind']].voice or mob['kind']) + what, mob['pos'])

    def _look(self, mob, kind, dt):
        """Turn the head to the player when near, or somewhere else now and then."""
        x, y, z = [a - b for a, b in zip(self.game.eye_position, mob['pos'])]
        away = math.hypot(x, z)
        mob['look_wait'] = mob.get('look_wait', 0.0) - dt
        if mob['look_wait'] <= 0:
            mob['look_wait'] = random.uniform(1.5, 4.0)
            mob['watching'] = random.random() < 0.5
            mob['glance'] = random.uniform(-50, 50), random.uniform(-10, 25)
        if away < NOTICE_DISTANCE and (kind.hostile or mob.get('watching')) and not mob.get('panic'):
            turn = (math.degrees(math.atan2(x, z)) - mob['yaw'] + 180) % 360 - 180
            tilt = -math.degrees(math.atan2(y - kind.height * 0.85, max(away, 0.1)))
            # It doesn't look at what is behind.
            turn = turn if abs(turn) < 120 else 0.0
        else:
            turn, tilt = (0.0, 0.0) if mob.get('heading') else mob['glance']
        ease = min(1.0, dt * 8)
        for name, wanted, most in (('head', turn, HEAD_TURN), ('tilt', tilt, 40.0)):
            wanted = max(-most, min(most, wanted))
            mob[name] = mob.get(name, 0.0) + (wanted - mob.get(name, 0.0)) * ease

    def _tick_monster(self, mob, kind, dt):
        if mob['kind'] == 'ender_dragon':
            self._tick_dragon(mob, kind, dt)
            return
        if mob['kind'] == 'enderman':
            self._tick_enderman(mob, kind, dt)
            return
        if mob['kind'] == 'ghast':
            self._tick_ghast(mob, kind, dt)
            return
        if mob['kind'] == 'blaze':
            self._tick_blaze(mob, kind, dt)
            return
        if kind.hop:
            self._tick_cube(mob, kind, dt)
            return
        if mob['kind'] == 'pigman':
            mob['rage'] = max(0.0, mob.get('rage', 0.0) - dt)
            if mob['rage'] <= 0:
                self._wander(mob, kind, dt)
                return
        if mob['kind'] == 'creeper' and self._burn_fuse(mob, dt):
            return
        if mob['kind'] in SPIDERS and not mob.get('angry') and self.light_level(normalize(mob['pos'])) >= 12:
            # Spiders are calm in the light until someone hits them.
            self._wander(mob, kind, dt)
            return
        if mob['kind'] == 'skeleton' and self._shoot(mob, dt):
            return
        self._chase(mob, kind, dt)

    # ------------------------------------------------------------------
    # Endermen
    # ------------------------------------------------------------------

    def _tick_enderman(self, mob, kind, dt):
        """Walk around moving blocks, until looked at or hit; then go after the player, teleporting."""
        game = self.game
        x, y, z = mob['pos']
        feet, head = normalize((x, y + 0.5, z)), normalize((x, y + 2.5, z))
        world = game.model.world
        if (world.get(feet) == blocks.WATER or world.get(head) == blocks.WATER or (
                game.model.dimension == OVERWORLD and game.weather.rains_at(head))):
            mob['soak'] = mob.get('soak', 0.0) - dt
            if mob['soak'] <= 0:
                mob['soak'] = 1.0
                self.hurt(mob, 1, mob['pos'], push=0.0)
                if mob['health'] <= 0 or self.teleport(mob):
                    return
        if game.is_survival and game.alive and self._stared_at(mob):
            if mob.get('rage', 0.0) <= 0:
                self.game.sounds.play('enderman_stare', mob['pos'])
            mob['rage'] = STARE_RAGE
        mob['rage'] = max(0.0, mob.get('rage', 0.0) - dt)
        # Angry, it trembles.
        mob['shake'] = random.uniform(0.05, 0.12) if mob['rage'] > 0 else 0.0
        if mob['rage'] > 0 and game.is_survival and game.alive:
            away = math.dist(mob['pos'], game.position)
            # Far away, or with the player out of reach, it comes closer at once.
            if away > 12 and random.random() < dt * 0.5:
                self.teleport(mob, toward=game.position)
                return
            self._chase(mob, kind, dt)
            return
        self._wander(mob, kind, dt)
        if self._in_sunlight(mob) and random.random() < dt / 20.0:
            self.teleport(mob)
            return
        self._move_blocks(mob, dt)

    def _stared_at(self, mob):
        """Return whether the player looks it in the eyes, with nothing in between."""
        game = self.game
        eye = mob['pos'][0], mob['pos'][1] + KINDS['enderman'].height - 0.35, mob['pos'][2]
        towards = [a - b for a, b in zip(eye, game.eye_position)]
        distance = math.sqrt(sum(c * c for c in towards))
        if not 0.5 < distance < STARE_DISTANCE:
            return False
        sight = game.get_sight_vector()
        facing = sum(a * b for a, b in zip(towards, sight)) / distance
        return facing > 1.0 - 0.025 / distance and physics.is_clear(game.model.world, game.eye_position, eye)

    def _move_blocks(self, mob, dt):
        """Now and then pick up a block nearby, or put down the one it holds."""
        game, world = self.game, self.game.model.world
        x, y, z = [int(math.floor(c + 0.5)) for c in mob['pos']]
        if mob.get('carry') is None:
            if random.random() >= dt / TAKE_EVERY:
                return
            cell = x + random.randint(-2, 2), y + random.randint(-1, 2), z + random.randint(-2, 2)
            if world.get(cell) in CARRIED:
                mob['carry'] = world.get(cell)
                game.remove_block(cell, harvest=False)
        elif random.random() < dt / LEAVE_EVERY:
            cell = x + random.randint(-1, 1), y + random.randint(0, 2), z + random.randint(-1, 1)
            below = cell[0], cell[1] - 1, cell[2]
            if world.get(cell) in (None, blocks.AIR) and blocks.is_opaque(world.get(below)) and not self._inside(cell):
                game.model.add_block(cell, mob.pop('carry'))

    def _inside(self, cell):
        """Return whether some mob or the player is in a cell."""
        low, high = (c - 0.5 for c in cell), (c + 0.5 for c in cell)
        low, high = tuple(low), tuple(high)
        for a, b in [self.body(mob) for mob in self.all] + [self.game.body()]:
            if all(a[i] < high[i] and b[i] > low[i] for i in range(3)):
                return True
        return False

    def teleport(self, mob, toward=None):
        """Jump to a random place to stand, near the player if ``toward`` it. Return whether it went."""
        center = toward or mob['pos']
        reach = 8 if toward else TELEPORT_REACH
        world = self.game.model.world
        for _ in range(16):
            x = int(math.floor(center[0])) + random.randint(-reach, reach)
            z = int(math.floor(center[2])) + random.randint(-reach, reach)
            y = int(math.floor(center[1])) + random.randint(-reach // 2, reach // 2)
            for down in range(reach):
                if not self.game.model.is_loaded((x, y, z)):
                    break
                ground = world.get((x, y - down - 1, z))
                if ground is not None and shapes.collision_at(world, (x, y - down - 1, z)):
                    pos = x, y - down - 0.5, z
                    if not blocks.is_liquid(ground) and self._fits(mob['kind'], pos) and not blocks.is_liquid(
                            world.get((x, y - down, z))):
                        self.portal(mob['pos'])
                        mob['pos'] = [float(c) for c in pos]
                        mob.update(heading=None, vel_y=0.0, push=[0.0, 0.0], pace=[0.0, 0.0])
                        self.portal(mob['pos'])
                        self.game.sounds.play('teleport', mob['pos'])
                        return True
                    break
        return False

    def portal(self, pos):
        """Show the purple sparks of a teleport around a place where someone stands."""
        x, y, z = pos
        for _ in range(24):
            self.game.particles.add('portal', [x + random.uniform(-0.4, 0.4), y + random.uniform(0, 2.8),
                                               z + random.uniform(-0.4, 0.4)],
                                    [random.uniform(-1, 1), random.uniform(-0.5, 1), random.uniform(-1, 1)])

    def wake_silverfish(self, pos, reach=WAKE_REACH):
        """Bring out some of the silverfish hidden in blocks around a place."""
        world = self.game.model.world
        x, y, z = [int(math.floor(c + 0.5)) for c in pos]
        for dx in range(-reach, reach + 1):
            for dy in range(-2, 3):
                for dz in range(-reach, reach + 1):
                    cell = x + dx, y + dy, z + dz
                    if world.get(cell) in blocks.INFESTED and random.random() < 0.5:
                        self.release_silverfish(cell)

    def release_silverfish(self, cell):
        """Break a block that hides a silverfish and let it out."""
        self.game.model.remove_block(cell)
        self.game.puff(cell, 0.3, color=(140, 140, 140))
        self.spawn('silverfish', (cell[0], cell[1] - 0.5, cell[2]))

    def dodge(self, mob):
        """An enderman that a projectile is about to hit goes elsewhere instead. Return whether it did."""
        return mob['kind'] == 'enderman' and self.teleport(mob)

    # ------------------------------------------------------------------
    # The End
    # ------------------------------------------------------------------

    def _tick_dragon(self, mob, kind, dt):
        """Fly around the island, now and then at the player, healing from the crystals."""
        game = self.game
        x, y, z = mob['pos']
        mob['flap'] = mob.get('flap', 0.0) + dt
        mob['bump'] = max(0.0, mob.get('bump', 0.0) - dt)
        self._heal_dragon(mob, dt)
        phase = mob.setdefault('phase', 'circle')
        mob['timer'] = mob.get('timer', random.uniform(*CIRCLE_SECONDS)) - dt
        px, py, pz = game.position
        hunting = game.is_survival and game.alive and math.hypot(px, pz) < CIRCLE_RADIUS * 2.5
        if phase == 'circle':
            mob['circle'] = mob.get('circle', math.atan2(z, x)) + dt * kind.speed / CIRCLE_RADIUS
            turn = mob['circle']
            target = (math.cos(turn) * CIRCLE_RADIUS, CIRCLE_HEIGHT + 6 * math.sin(turn * 2),
                      math.sin(turn) * CIRCLE_RADIUS)
            if mob['timer'] <= 0:
                mob['timer'] = CHARGE_SECONDS if hunting else random.uniform(*CIRCLE_SECONDS)
                mob['phase'] = 'charge' if hunting else 'circle'
        elif phase == 'charge':
            target = px, py - PLAYER_FEET, pz
            if mob['timer'] <= 0 or not hunting or math.dist(target, (x, y + 1.5, z)) < 3:
                self._dragon_leaves(mob)
        else:
            target = mob['away']
            if mob['timer'] <= 0:
                mob['phase'], mob['timer'] = 'circle', random.uniform(*CIRCLE_SECONDS)
                mob['circle'] = math.atan2(z, x)
        speed = kind.speed * (1.4 if phase == 'charge' else 1.0)
        dx, dy, dz = target[0] - x, target[1] - y, target[2] - z
        far = max(0.1, math.sqrt(dx * dx + dy * dy + dz * dz))
        velocity = mob.setdefault('velocity', [0.0, 0.0, 0.0])
        ease = min(1.0, dt * 1.2)
        for a, want in enumerate((dx, dy, dz)):
            velocity[a] += (want / far * speed - velocity[a]) * ease
        mob['pos'] = [x + velocity[0] * dt, max(8.0, min(118.0, y + velocity[1] * dt)), z + velocity[2] * dt]
        if math.hypot(velocity[0], velocity[2]) > 0.5:
            mob['yaw'] = math.degrees(math.atan2(velocity[0], velocity[2]))
        mob['climb'] = math.degrees(math.atan2(velocity[1], math.hypot(velocity[0], velocity[2]) + 0.1))
        mob['crush'] = mob.get('crush', 0.0) - dt
        if mob['crush'] <= 0:
            mob['crush'] = 0.2
            self._dragon_breaks(mob)
        self._dragon_hits(mob)

    def _dragon_leaves(self, mob):
        """Fly away and up for a while, then back to circling."""
        x, y, z = mob['pos']
        out = math.atan2(z, x) + random.uniform(-0.6, 0.6)
        mob.update(phase='leave', timer=LEAVE_SECONDS,
                   away=(x + math.cos(out) * 40, min(110.0, y + 20), z + math.sin(out) * 40))

    def _dragon_box(self, mob, grow=0.0):
        low, high = self.body(mob)
        return [c - grow for c in low], [c + grow for c in high]

    def _dragon_breaks(self, mob):
        """Break what is in the way of the dragon, except the stone of the End."""
        model = self.game.model
        low, high = self._dragon_box(mob)
        for x in range(int(math.floor(low[0] + 0.5)), int(math.floor(high[0] + 0.5)) + 1):
            for y in range(int(math.floor(low[1] + 0.5)), int(math.floor(high[1] + 0.5)) + 1):
                for z in range(int(math.floor(low[2] + 0.5)), int(math.floor(high[2] + 0.5)) + 1):
                    block_id = model.world.get((x, y, z))
                    if block_id and block_id not in DRAGON_PROOF:
                        model.remove_block((x, y, z))

    def _dragon_hits(self, mob):
        """Hit and throw the player when it flies into them."""
        game = self.game
        if mob['bump'] > 0 or not game.alive:
            return
        (a0, a1), (b0, b1) = self._dragon_box(mob, 0.5), game.body()
        if all(a0[i] < b1[i] and a1[i] > b0[i] for i in range(3)):
            mob['bump'] = 1.0
            game.damage_player(KINDS['ender_dragon'].damage, source=mob['pos'], attacker=True)
            game.dy = max(game.dy, 9.0)
            if mob['phase'] == 'charge':
                self._dragon_leaves(mob)

    def _heal_dragon(self, mob, dt):
        """Take health from the nearest crystal, if one is close."""
        crystals = [c for c in self.all if c['kind'] == 'end_crystal' and math.dist(c['pos'], mob['pos']) < HEAL_REACH]
        nearest = min(crystals, key=lambda c: math.dist(c['pos'], mob['pos']), default=None)
        mob['healer'] = None if nearest is None else [round(c, 2) for c in nearest['pos']]
        mob['heal'] = mob.get('heal', 0.0) + dt
        if nearest is not None and mob['heal'] >= HEAL_SECONDS:
            mob['heal'] = 0.0
            mob['health'] = min(KINDS['ender_dragon'].health, mob['health'] + 1)

    def _shatter(self, crystal):
        """Blow up a crystal. The dragon it was healing gets hurt."""
        place = [round(c, 2) for c in crystal['pos']]
        for dragon in [m for m in self.all if m['kind'] == 'ender_dragon' and m.get('healer') == place]:
            dragon['healer'] = None
            self.hurt(dragon, CRYSTAL_LOSS, crystal['pos'], push=0.0, by_player=crystal.get('claimed', 0) > 0)
        x, y, z = crystal['pos']
        self.game.explode((x, y + 1.0, z), 6.0)

    def _dragon_dies(self, mob, dt):
        """Rise, bursting with light, and then leave the way out of the End."""
        x, y, z = mob['pos']
        mob['pos'] = [x, min(120.0, y + dt * 1.5), z]
        mob['hurt'] = 1.0
        mob['flap'] = mob.get('flap', 0.0) + dt * 0.3
        if random.random() < dt * 10:
            self.game.puff([x + random.uniform(-4, 4), y + random.uniform(0, 4), z + random.uniform(-4, 4)],
                           1.0, size=0.6, count=4, color=(255, 230, 255), spread=1.5)
        if mob['dying'] >= DRAGON_DEATH:
            self.dying.remove(mob)
            self.game.sounds.play('explode', mob['pos'])
            self.game.orbs.drop(mob['pos'], KINDS['ender_dragon'].points)
            self.game.dragon_killed(mob)

    # ------------------------------------------------------------------
    # The Nether
    # ------------------------------------------------------------------

    def _sees(self, mob, eye, dt):
        """Return whether a mob that shoots fire has the player in sight, checked now and then."""
        mob['look_again'] = mob.get('look_again', 0.0) - dt
        if mob['look_again'] <= 0:
            mob['look_again'] = 0.25
            eyes = self.game.eye_position
            mob['sees'] = math.dist(eye, eyes) < min(
                FIREBALL_DISTANCE[mob['kind']], self.game.render_distance * 16) and physics.is_clear(
                    self.game.model.world, eye, eyes)
        return mob['sees']

    def _face(self, mob, dt, speed=TURN_SPEED):
        x, _, z = [a - b for a, b in zip(self.game.position, mob['pos'])]
        mob['yaw'] = _turn(mob['yaw'], math.degrees(math.atan2(x, z)), speed * dt)

    def _fly(self, mob, wanted, dt):
        """Move in the air, changing speed little by little. Return whether something is in the way."""
        ease = min(1.0, dt * 1.5)
        drift = [v + (w - v) * ease for v, w in zip(mob.get('drift', (0.0, 0.0, 0.0)), wanted)]
        push = [p * AIR_GLIDE ** (dt * 20) for p in mob.get('push', (0.0, 0.0))]
        step = (drift[0] + push[0]) * dt, drift[1] * dt, (drift[2] + push[1]) * dt
        moved = physics.move(self.game.model.world, *self.body(mob), step)
        mob['pos'] = [p + d for p, d in zip(mob['pos'], moved)]
        blocked = [abs(m - s) > 1e-9 for m, s in zip(moved, step)]
        mob['drift'] = [0.0 if b else v for v, b in zip(drift, blocked)]
        mob['push'] = push
        mob['vel_y'] = 0.0
        return any(blocked)

    def _tick_ghast(self, mob, kind, dt):
        """Drift from place to place, and shoot at the player when in sight."""
        mob['head'] = mob['tilt'] = 0.0
        x, y, z = mob['pos']
        mob['wait'] = mob.get('wait', 0.0) - dt
        goal = mob.get('goal')
        if goal is None or mob['wait'] <= 0 or math.dist(goal, mob['pos']) < 1.5:
            goal = mob['goal'] = [x + random.uniform(-16, 16), max(34, min(112, y + random.uniform(-10, 10))),
                                  z + random.uniform(-16, 16)]
            mob['wait'] = random.uniform(5, 10)
        away = max(0.1, math.dist(goal, mob['pos']))
        if self._fly(mob, [(g - p) / away * kind.speed for g, p in zip(goal, mob['pos'])], dt):
            mob['goal'] = None
        charge, eye = mob.get('charge', 0.0), (x, y + 2.0, z)
        if self._sees(mob, eye, dt):
            self._face(mob, dt, 180.0)
            mob['charge'] = charge + dt
            if charge < GHAST_SECONDS - GHAST_CHARGE <= mob['charge']:
                self.game.sounds.play('ghast_charge', mob['pos'])
            elif mob['charge'] >= GHAST_SECONDS:
                mob['charge'] = 0.0
                aim = [a - b for a, b in zip(self.game.eye_position, eye)]
                far = max(0.1, math.hypot(aim[0], aim[2]))
                self.game.sounds.play('ghast_shoot', mob['pos'])
                self.game.fireballs.shoot((x + aim[0] / far * 2.4, eye[1], z + aim[2] / far * 2.4),
                                          (aim[0], aim[1] - 0.4, aim[2]), mob, big=True)
        else:
            mob['charge'] = max(0.0, charge - dt)
            drift = mob['drift']
            if math.hypot(drift[0], drift[2]) > 0.3:
                mob['yaw'] = _turn(mob['yaw'], math.degrees(math.atan2(drift[0], drift[2])), 60.0 * dt)
        mob['shooting'] = mob['charge'] > GHAST_SECONDS - GHAST_CHARGE

    def _tick_blaze(self, mob, kind, dt):
        """Hover at the height of the player and shoot three fireballs in a row."""
        x, y, z = mob['pos']
        eyes, eye = self.game.eye_position, (x, y + 1.5, z)
        sees = self._sees(mob, eye, dt)
        dx, dz = eyes[0] - x, eyes[2] - z
        away = max(0.1, math.hypot(dx, dz))
        wanted = [0.0, -0.6 + math.sin(mob['age'] * 2) * 0.3, 0.0]
        if sees:
            self._face(mob, dt)
            # It comes close, but not too much, unless it is already next to the player.
            by = kind.speed if away > 9 or away < 3 else 0.0
            wanted = [dx / away * by, max(-2.0, min(2.5, eyes[1] + 0.6 - eye[1])) + math.sin(mob['age'] * 2) * 0.4,
                      dz / away * by]
        self._fly(mob, wanted, dt)
        mob['charge'] = charge = mob.get('charge', 0.0) + dt if sees else 0.0
        first = BLAZE_SECONDS - BLAZE_GAP * (BLAZE_SHOTS - 1)
        mob['shooting'] = charge > first - BLAZE_CHARGE
        shots = int((charge - first) / BLAZE_GAP) + 1 if charge >= first else 0
        if shots > mob.get('shots', 0):
            self.game.sounds.play('ghast_shoot', mob['pos'])
            self.game.fireballs.shoot((x + dx / away * 0.6, eye[1], z + dz / away * 0.6),
                                      (dx, eyes[1] - 0.4 - eye[1], dz), mob, big=False, spread=0.04)
        mob['shots'] = shots
        if shots >= BLAZE_SHOTS:
            mob['charge'], mob['shots'] = 0.0, 0
        self._touch(mob, kind, dt)

    def _tick_cube(self, mob, kind, dt):
        """Jump towards the player, or anywhere, resting in between."""
        x, _, z = [a - b for a, b in zip(self.game.position, mob['pos'])]
        away = max(0.1, math.hypot(x, z))
        near = away < 16 and self.game.alive
        if mob.get('grounded'):
            mob['hop'] = min(mob.get('hop', 1.0), HOP_SECONDS[0][1]) - dt if near else mob.get('hop', 1.0) - dt
            mob['heading'] = None
            if mob['hop'] <= 0:
                mob['hop'] = random.uniform(*HOP_SECONDS[0 if near else 1])
                angle = random.uniform(0, 2 * math.pi)
                mob['heading'] = (x / away, z / away) if near else (math.cos(angle), math.sin(angle))
                mob['vel_y'], mob['grounded'] = kind.hop, False
                self._sound(mob, '_jump')
        before = mob['vel_y']
        self._walk(mob, mob.get('heading'), kind.speed, dt)
        if mob['grounded'] and before < -3:
            self._sound(mob, '_jump')
            mob['squash'] = -0.35
            mob['vel_y'], mob['heading'] = 0.0, None
        # Tall in the air and flat after landing.
        wanted = 0.0 if mob['grounded'] else min(0.3, abs(mob['vel_y']) * 0.03)
        mob['squash'] = mob.get('squash', 0.0) + (wanted - mob.get('squash', 0.0)) * min(1.0, dt * 8)
        self._touch(mob, kind, dt)

    def _touch(self, mob, kind, dt):
        """Hurt the player by contact."""
        mob['attack_cooldown'] = max(0.0, mob['attack_cooldown'] - dt)
        if mob['attack_cooldown'] > 0 or not kind.damage:
            return
        (low, high), (feet, head) = self.body(mob), self.game.body()
        if all(high[a] + 0.15 > feet[a] and low[a] - 0.15 < head[a] for a in range(3)):
            mob['attack_cooldown'] = 0.8
            self.game.damage_player(potions.hit(mob.get('effects'), kind.damage), source=mob['pos'], attacker=True)
            self.defend(mob)

    def _prick(self, mob):
        """Hurt a mob against a cactus, as often as a hit can. Return whether it died."""
        if mob.get('hurt', 0.0) > 0 or self.game.fire.cactus(*self.body(mob)) is None:
            return False
        self.hurt(mob, 1, mob['pos'], push=0.0)
        return mob['health'] <= 0

    def burn(self, mob, seconds):
        """Set a mob on fire."""
        mob['fire'] = max(mob.get('fire', 0.0), seconds)

    def _burn(self, mob, kind, dt):
        """Suffer fire, lava and sunlight. Return whether it died."""
        if kind.fireproof:
            mob['fire'], mob['burning'] = 0.0, False
            if mob['kind'] == 'blaze' and self.game.model.world.get(normalize(mob['pos'])) == blocks.WATER:
                mob['health'] -= 2 * dt
                if mob['health'] <= 0:
                    self._die(mob)
                    return True
            return False
        if potions.level(mob.get('effects'), 'fire_resistance'):
            mob['fire'], mob['burning'] = 0.0, False
            return False
        inside = self.game.fire.touching(*self.body(mob))
        heat = 0.0
        if blocks.WATER in inside:
            if mob.get('fire', 0.0) > 0:
                self.game.sounds.play('fizz', mob['pos'])
            mob['fire'] = 0.0
        else:
            for block_id in HEAT.keys() & inside:
                self.burn(mob, BURNING[block_id])
                heat = max(heat, HEAT[block_id] * 2.0)
        sunlit = kind.burns and self._in_sunlight(mob)
        mob['fire'] = max(0.0, mob.get('fire', 0.0) - dt)
        mob['burning'] = sunlit or mob['fire'] > 0
        if not mob['burning']:
            return False
        if random.random() < dt:
            self.game.sounds.play('fire', mob['pos'], 2.0)
        before = mob['health']
        mob['health'] -= dt * max(heat, 2.0 if sunlit else 1.0)
        if mob['health'] <= 0:
            self._die(mob)
            return True
        if not kind.hostile:
            mob['panic'] = max(mob['panic'] if 'panic' in mob else 0.0, 1.0)
        if int(before) != int(mob['health']):
            mob['hurt'] = 0.3
            if random.random() < 0.5:
                self._sound(mob, '_hurt')
        return False

    def _burn_fuse(self, mob, dt):
        """Stop and swell next to the player. Return whether it is busy with that."""
        x, y, z = mob['pos']
        eyes = self.game.eye_position
        distance = math.dist((x, y + 1.4, z), eyes)
        swell = mob.get('swell', 0.0)
        if distance < (FUSE_STOP if swell > 0 else FUSE_START) and physics.is_clear(
                self.game.model.world, (x, y + 1.4, z), eyes):
            if not swell:
                self.game.sounds.play('fuse', mob['pos'], vary=0.0)
            mob['swell'] = swell + dt
            if mob['swell'] >= FUSE_SECONDS:
                self.all.remove(mob)
                self.game.explode((x, y + 0.5, z), CREEPER_POWER)
                return True
        else:
            mob['swell'] = max(0.0, swell - dt)
        if mob['swell'] > 0:
            self._walk(mob, None, 0.0, dt)
            return True
        return False

    def _shoot(self, mob, dt):
        """Stop and shoot at the player if in sight. Return whether it does."""
        x, y, z = mob['pos']
        hand = x, y + 1.5, z
        eyes = self.game.eye_position
        mob['look_again'] = mob.get('look_again', 0.0) - dt
        if mob['look_again'] <= 0:
            mob['look_again'] = 0.2
            mob['sees'] = math.dist(hand, eyes) < SHOOT_DISTANCE and physics.is_clear(self.game.model.world, hand, eyes)
        wait = mob.get('reload', SHOOT_SECONDS)
        if not mob['sees']:
            # It starts over when it loses the player.
            mob['reload'] = max(wait, AIM_SECONDS)
            mob['aim'] = max(0.0, mob.get('aim', 0.0) - dt * 4)
            return False
        self._walk(mob, None, 0.0, dt)
        dx, dz = eyes[0] - x, eyes[2] - z
        away = max(0.1, math.hypot(dx, dz))
        mob['yaw'] = _turn(mob['yaw'], math.degrees(math.atan2(dx, dz)), TURN_SPEED * dt)
        mob['reload'] = wait = wait - dt
        mob['aim'] = min(1.0, mob.get('aim', 0.0) + dt * 4) if wait < AIM_SECONDS else max(0.0, mob.get('aim', 0.0) - dt * 4)
        if wait <= 0:
            mob['reload'] = SHOOT_SECONDS + random.uniform(-0.3, 0.5)
            # Higher for the fall of the arrow on the way.
            fall = ARROW_GRAVITY / 2 * (away / SKELETON_SPEED) ** 2
            self.game.arrows.shoot(hand, (dx, eyes[1] - 0.3 - hand[1] + fall, dz), SKELETON_SPEED, mob, spread=0.035)
        return True

    def _chase(self, mob, kind, dt):
        """Walk to the player and hit them when close."""
        x, y, z = self.game.position
        dx, dz = x - mob['pos'][0], z - mob['pos'][2]
        distance = math.hypot(dx, dz)
        walks = kind.half_width + 0.5 < distance < 24
        self._walk(mob, (dx / distance, dz / distance) if walks else None,
                   kind.speed * (2.2 if mob.get('rage') else 1.0), dt)
        mob['attack_cooldown'] = max(0.0, mob['attack_cooldown'] - dt)
        mob['bite'] = max(0.0, mob.get('bite', 0.0) - dt)
        # Not through the roof of a cave.
        if kind.damage and mob['kind'] != 'skeleton' and distance < 1.2 + kind.half_width and abs(y - PLAYER_FEET - mob['pos'][1]) < 1.8 \
                and mob['attack_cooldown'] <= 0:
            mob['attack_cooldown'] = 1.0
            mob['bite'] = 0.3
            self.game.damage_player(potions.hit(mob.get('effects'), kind.damage), source=mob['pos'], attacker=True)
            if mob['kind'] == 'cave_spider' and self.game.is_survival and self.game.alive:
                potions.give(self.game.effects, 'poison', 1, POISON_BITE)
            self.defend(mob)

    def _in_sunlight(self, mob):
        """Return whether daylight reaches a mob: outdoors and not in water."""
        if self.game.is_night() or self.game.model.dimension != OVERWORLD:
            return False
        x, y, z = mob['pos']
        feet = normalize((x, y + 0.5, z))
        return (self.game.model.open_sky(feet) and self.game.model.world.get(feet) != blocks.WATER
                and not self.game.weather.rains_at(feet))

    def _tick_squid(self, mob, kind, dt):
        """Swim by pushes in water, opening the tentacles each time; out of it, fall and dry out."""
        world = self.game.model.world
        x, y, z = mob['pos']
        mob['head'] = mob['tilt'] = 0.0
        wet = world.get(normalize((x, y + 0.5, z))) == blocks.WATER
        mob['wait'] = mob.get('wait', 0.0) - dt
        if not wet:
            mob['dry'] = mob.get('dry', 0.0) + dt
            if mob['dry'] >= 1.0:
                mob['dry'] = 0.0
                self.hurt(mob, DRY_DAMAGE, mob['pos'], push=0.0)
                if mob['health'] <= 0:
                    return
            mob['flap'] = max(0.0, mob.get('flap', 0.0) - dt * 60)
            mob['swim'] = [0.0, 0.0, 0.0]
            self._walk(mob, None, 0.0, dt)
            return
        mob['dry'] = 0.0
        if mob['wait'] <= 0 or mob.get('panic', 0.0) > 0 and mob['wait'] > 0.8:
            mob['wait'] = 0.8 if mob.get('panic', 0.0) > 0 else random.uniform(*SQUID_WAIT)
            up, angle = random.uniform(-0.5, 0.5), random.uniform(0, 2 * math.pi)
            flat = math.sqrt(1 - up * up)
            mob['swim'] = [flat * math.cos(angle) * SQUID_PUSH, up * SQUID_PUSH, flat * math.sin(angle) * SQUID_PUSH]
            mob['flap'] = 60.0
        mob['panic'] = max(0.0, mob.get('panic', 0.0) - dt)
        # The tentacles close as it pushes, and open again slowly.
        mob['flap'] = max(0.0, mob.get('flap', 0.0) - dt * 45)
        fade = SQUID_GLIDE ** dt
        swim = [v * fade for v in mob.get('swim', (0.0, 0.0, 0.0))]
        push = [p * AIR_GLIDE ** (dt * 20) for p in mob.get('push', (0.0, 0.0))]
        step = [(swim[0] + push[0]) * dt, swim[1] * dt, (swim[2] + push[1]) * dt]
        # It stays in the water.
        ahead = normalize((x + step[0] * 8, y + 0.5 + step[1] * 8, z + step[2] * 8))
        if world.get(ahead) != blocks.WATER:
            swim, step = [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]
            mob['wait'] = min(mob['wait'], 0.3)
        moved = physics.move(world, *self.body(mob), step)
        mob['pos'] = [p + d for p, d in zip(mob['pos'], moved)]
        mob['swim'], mob['push'], mob['vel_y'], mob['grounded'] = swim, push, 0.0, False
        if math.hypot(swim[0], swim[2]) > 0.2:
            mob['yaw'] = _turn(mob['yaw'], math.degrees(math.atan2(swim[0], swim[2])), 120.0 * dt)

    def _tick_golem(self, mob, kind, dt):
        """Leave snow behind, melt where it is hot or wet, and throw snowballs at monsters."""
        game, world = self.game, self.game.model.world
        x, y, z = mob['pos']
        cell = normalize((x, y + 0.5, z))
        hot = game.model.dimension != OVERWORLD or game.weather.biome(cell[0], cell[2]) == terrain.DESERT
        wet = world.get(cell) == blocks.WATER or game.weather.rains_at(cell)
        mob['melt'] = mob.get('melt', 0.0) + dt if hot or wet else 0.0
        if mob['melt'] >= 1.0:
            mob['melt'] = 0.0
            self.hurt(mob, MELT_DAMAGE, mob['pos'], push=0.0)
            if mob['health'] <= 0:
                return
        if not hot and mob.get('grounded'):
            for dx, dz in ((-0.25, -0.25), (-0.25, 0.25), (0.25, -0.25), (0.25, 0.25)):
                spot = normalize((x + dx, y + 0.5, z + dz))
                below = world.get((spot[0], spot[1] - 1, spot[2]))
                if spot not in world and blocks.is_opaque(below) and blocks.is_solid(below):
                    game.model.add_block(spot, blocks.SNOW_LAYER)
        target = self._golem_target(mob, dt)
        mob['reload'] = max(0.0, mob.get('reload', GOLEM_SECONDS) - dt)
        if target is None:
            self._tick_animal(mob, kind, dt)
            return
        self._walk(mob, None, 0.0, dt)
        tx, ty, tz = target['pos']
        dx, dz = tx - x, tz - z
        away = max(0.1, math.hypot(dx, dz))
        mob['yaw'] = _turn(mob['yaw'], math.degrees(math.atan2(dx, dz)), TURN_SPEED * dt)
        if mob['reload'] <= 0:
            mob['reload'] = GOLEM_SECONDS
            hand = x, y + 1.5, z
            aim = ty + KINDS[target['kind']].height * 0.5 - hand[1]
            # Higher for the fall of the ball on the way.
            fall = THROW_GRAVITY / 2 * (away / THROW_SPEED) ** 2
            length = math.sqrt(dx * dx + (aim + fall) ** 2 + dz * dz)
            game.throwables.throw((x + dx / away * 0.5, hand[1], z + dz / away * 0.5),
                                  [c / length * THROW_SPEED for c in (dx, aim + fall, dz)], items.SNOWBALL, mob)
            game.sounds.play('throw', mob['pos'])

    def _golem_target(self, mob, dt):
        """Return the nearest monster in sight of a snow golem, looked for now and then."""
        mob['look_again'] = mob.get('look_again', 0.0) - dt
        target = mob.get('target')
        if mob['look_again'] > 0 and (target is None or target in self.all):
            return target
        mob['look_again'] = 0.5
        eye = mob['pos'][0], mob['pos'][1] + 1.5, mob['pos'][2]
        near = sorted((math.dist(other['pos'], mob['pos']), id(other), other) for other in self.all
                      if KINDS[other['kind']].hostile and math.dist(other['pos'], mob['pos']) < GOLEM_REACH)
        mob['target'] = next((other for _, _, other in near if physics.is_clear(
            self.game.model.world, eye, (other['pos'][0], other['pos'][1] + KINDS[other['kind']].height * 0.6,
                                         other['pos'][2]))), None)
        return mob['target']

    # ------------------------------------------------------------------
    # Wolves
    # ------------------------------------------------------------------

    def _tick_wolf(self, mob, kind, dt):
        """Wander, or go after who it is angry with; a tamed one follows its owner and fights for them."""
        mob['attack_cooldown'] = max(0.0, mob['attack_cooldown'] - dt)
        mob['bite'] = max(0.0, mob.get('bite', 0.0) - dt)
        target = mob.get('target')
        if target is not None and (target not in self.all or not self.game.alive and target == 'player'):
            target = mob['target'] = None
        mob['rage'] = max(0.0, mob.get('rage', 0.0) - dt)
        if mob['rage'] and self.game.alive and self.game.is_survival:
            self._chase(mob, kind, dt)
            return
        mob['rage'] = 0.0
        if not mob.get('tame'):
            self._tick_animal(mob, kind, dt)
            return
        if mob.get('sitting'):
            self._walk(mob, None, 0.0, dt)
            return
        if target is not None:
            self._bite(mob, target, TAME_DAMAGE, kind, dt)
            return
        x, _, z = self.game.position
        dx, dz = x - mob['pos'][0], z - mob['pos'][2]
        away = math.hypot(dx, dz)
        if away > CATCH_UP_DISTANCE and self._catch_up(mob):
            return
        if away > FOLLOW_DISTANCE or mob.get('following') and away > STAY_DISTANCE:
            mob['following'] = True
            self._walk(mob, (dx / away, dz / away), kind.speed * 1.6, dt)
        else:
            mob['following'] = False
            self._wander(mob, kind, dt)

    def _bite(self, mob, target, damage, kind, dt):
        """Run to a mob and bite it when close."""
        dx, dz = target['pos'][0] - mob['pos'][0], target['pos'][2] - mob['pos'][2]
        away = max(0.1, math.hypot(dx, dz))
        reach = kind.half_width + KINDS[target['kind']].half_width + 0.6
        self._walk(mob, (dx / away, dz / away) if away > reach - 0.3 else None, kind.speed * 1.8, dt)
        if away < reach and abs(target['pos'][1] - mob['pos'][1]) < 1.5 and mob['attack_cooldown'] <= 0:
            mob['attack_cooldown'], mob['bite'] = 1.0, 0.3
            self.hurt(target, damage, mob['pos'], push=0.6)
            if target['health'] <= 0:
                mob['target'] = None

    def _catch_up(self, mob):
        """Put a tamed wolf next to its owner, on the ground. Return whether there was room."""
        x, y, z = (int(round(c)) for c in self.game.position)
        feet = int(round(self.game.position[1] - PLAYER_FEET))
        for dx, dz in ((-2, 0), (2, 0), (0, -2), (0, 2), (-1, -1), (1, 1), (-1, 1), (1, -1)):
            for dy in (0, 1, -1):
                pos = x + dx, feet + dy - 0.5, z + dz
                below = normalize((pos[0], pos[1] - 0.5, pos[2]))
                if self._fits('wolf', pos) and shapes.collision_at(self.game.model.world, below):
                    mob['pos'], mob['vel_y'], mob['push'], mob['pace'] = list(pos), 0.0, [0.0, 0.0], [0.0, 0.0]
                    return True
        return False

    def use_on_wolf(self, mob, held):
        """Use the held stack on a wolf: tame it with a bone, heal it with meat, or make it sit or stand.

        Return how many of the held items were used, or None if nothing happened.
        """
        held_id = held['id'] if held else None
        if not mob.get('tame'):
            if held_id != items.BONE or mob.get('rage'):
                return None
            if random.random() < TAME_CHANCE:
                mob.update(tame=True, sitting=True, health=TAME_HEALTH, heading=None, panic=0.0, target=None)
                self._show(mob, 'heart', 7)
            else:
                self._show(mob, 'smoke', 7)
            return 1
        if held_id in WOLF_FOOD and mob['health'] < TAME_HEALTH:
            mob['health'] = min(TAME_HEALTH, mob['health'] + items.FOOD_VALUES[held_id])
            self._show(mob, 'heart', 2)
            return 1
        mob['sitting'] = not mob.get('sitting')
        mob.update(heading=None, target=None)
        return 0

    def _show(self, mob, kind, count):
        x, y, z = mob['pos']
        for _ in range(count):
            self.game.particles.add(kind, (x + random.uniform(-0.4, 0.4), y + random.uniform(0.5, 1.2),
                                           z + random.uniform(-0.4, 0.4)), (0.0, 0.5, 0.0), size=0.1,
                                    seconds=random.uniform(0.6, 1.2))

    def defend(self, attacker):
        """Send the tamed wolves that are standing after a mob that hurt their owner."""
        if attacker in self.all and not attacker.get('tame'):
            for mob in self.all:
                if mob['kind'] == 'wolf' and mob.get('tame') and not mob.get('sitting') and mob is not attacker:
                    mob['target'] = attacker

    def build_golem(self, cell):
        """Make a snow golem of a pumpkin just put on two blocks of snow. Return whether there was one."""
        model = self.game.model
        x, y, z = cell
        if model.world.get(cell) != blocks.PUMPKIN or any(
                model.world.get((x, y - d, z)) != blocks.SNOW_BLOCK for d in (1, 2)):
            return False
        for d in range(3):
            model.remove_block((x, y - d, z))
        self.game.puff((x, y - 2.5, z), 2.5, size=0.12, count=20, color=(240, 245, 255), spread=0.5)
        self.spawn('snow_golem', (x, y - 2.5, z), yaw=random.uniform(0, 360))
        return True

    def _tick_animal(self, mob, kind, dt):
        if mob['kind'] == 'chicken':
            mob['egg'] -= dt
            if mob['egg'] <= 0:
                mob['egg'] = random.uniform(300, 600)
                self.drop(mob, items.EGG, 1)
                self.game.sounds.play('pop', mob['pos'])
        mob['panic'] = max(0.0, mob.get('panic', 0.0) - dt)
        home = mob.get('home')
        if home and math.hypot(home[0] - mob['pos'][0], home[2] - mob['pos'][2]) > HOME_DISTANCE and not mob['panic']:
            # Villagers don't go far from home.
            away = math.hypot(home[0] - mob['pos'][0], home[2] - mob['pos'][2])
            mob['heading'] = (home[0] - mob['pos'][0]) / away, (home[2] - mob['pos'][2]) / away
            mob['wait'] = max(mob.get('wait', 0.0), 1.0)
        self._wander(mob, kind, dt)

    def _wander(self, mob, kind, dt):
        """Walk around and stop now and then, or run away when hurt."""
        panic = mob.get('panic', 0.0) > 0
        mob['wait'] = mob.get('wait', 0.0) - dt
        if mob['wait'] <= 0:
            mob['wait'] = 0.8 if panic else random.uniform(1.0, 5.0)
            mob['heading'] = None
            if panic or random.random() < 0.4:
                angle = random.uniform(0, 2 * math.pi)
                mob['heading'] = math.cos(angle), math.sin(angle)
            elif mob.get('sheared') and random.random() < 0.15:
                self._graze(mob)
        heading = mob.get('heading')
        if heading and self._is_risky(mob, kind, heading):
            mob['heading'] = heading = None
            mob['wait'] = 0.2
        if heading is None and mob.get('grounded') and math.hypot(*mob.get('pace', (0.0, 0.0))) < 0.05 and not blocks.is_liquid(
                self.game.model.world.get(normalize(mob['pos']))):
            # Standing still: only check the ground from time to time.
            mob['stride'] = max(0.0, mob.get('stride', 0.0) - dt * 5)
            mob['rest'] = mob.get('rest', 0.0) - dt
            if mob['rest'] > 0:
                return
            mob['rest'] = 0.4
        self._walk(mob, heading, kind.speed * (2.2 if panic else 1.0), dt)

    def _is_risky(self, mob, kind, heading):
        """Return whether there is water, lava or a big drop ahead."""
        world = self.game.model.world
        x, y, z = mob['pos']
        if blocks.is_liquid(world.get(normalize((x, y + 0.2, z)))):
            # Already in trouble: any way out is good.
            return False
        reach = kind.half_width + 0.5
        ahead = normalize((x + heading[0] * reach, y + 0.1, z + heading[1] * reach))
        for down in range(4):
            cell = ahead[0], ahead[1] - down, ahead[2]
            if blocks.is_liquid(world.get(cell)):
                return True
            if shapes.collision_at(world, cell):
                return False
        return True

    def _graze(self, mob):
        """Eat the grass below to grow the wool back."""
        x, y, z = mob['pos']
        below = normalize((x, y - 0.5, z))
        if self.game.model.world.get(below) == blocks.GRASS:
            self.game.model.add_block(below, blocks.DIRT)
            mob['sheared'] = False

    def _walk(self, mob, heading, speed, dt):
        """Move, fall, float and hop over one-block steps."""
        world = self.game.model.world
        speed *= potions.pace(mob.get('effects'))
        x, y, z = mob['pos']
        mob['vel_y'] = max(mob['vel_y'] - GRAVITY * dt, -TERMINAL_VELOCITY)
        if mob['kind'] == 'chicken':
            # Their wings slow the fall.
            mob['vel_y'] = max(mob['vel_y'], -2.5)
        if blocks.is_liquid(world.get(normalize((x, y + 0.4, z)))):
            mob['vel_y'] = min(mob['vel_y'] + 2 * GRAVITY * dt, 2.0)
        # Speed builds up and fades instead of changing at once.
        wanted = [c * speed for c in heading] if heading else (0.0, 0.0)
        glide = (GROUND_GLIDE if mob.get('grounded') else AIR_GLIDE) ** (dt * 20)
        pace = [w + (v - w) * GROUND_GLIDE ** (dt * 10) for v, w in zip(mob.get('pace', (0.0, 0.0)), wanted)]
        push = [p * glide for p in mob.get('push', (0.0, 0.0))]
        mob['pace'], mob['push'] = pace, push
        dx, dz = [(a + b) * dt for a, b in zip(pace, push)]
        pull = self.game.fluids.current((x, y + 0.2, z))
        dx, dz = dx + pull[0] * CURRENT_SPEED * dt, dz + pull[1] * CURRENT_SPEED * dt
        moved, wall, landed, _ = physics.walk(
            world, *self.body(mob), (dx, mob['vel_y'] * dt, dz),
            mob['vel_y'] <= 0 and mob.get('grounded', False))
        mob['pos'] = [p + d for p, d in zip(mob['pos'], moved)]
        mob['grounded'] = landed
        if landed and mob['vel_y'] < -1:
            self.game.farming.trample(
                normalize([p - (a == 1) * 0.3 for a, p in enumerate(mob['pos'])]), mob['vel_y'] ** 2 / (2 * GRAVITY))
        if wall and KINDS[mob['kind']].climbs:
            mob['vel_y'] = 3.0
        elif landed:
            mob['vel_y'] = JUMP_SPEED if wall else 0.0
        elif moved[1] < mob['vel_y'] * dt:
            mob['vel_y'] = 0.0
        if heading:
            mob['yaw'] = _turn(mob['yaw'], math.degrees(math.atan2(*heading)), TURN_SPEED * dt)
            walked = mob.get('walk', 0.0)
            mob['walk'] = walked + speed * dt
            if landed and int(mob['walk'] / STRIDE) != int(walked / STRIDE):
                under = world.get(normalize((mob['pos'][0], mob['pos'][1] - 0.2, mob['pos'][2])))
                if under:
                    self.game.sounds.block('step', under, mob['pos'], 0.7)
            mob['stride'] = min(1.0, mob.get('stride', 0.0) + dt * 5)
        else:
            mob['stride'] = max(0.0, mob.get('stride', 0.0) - dt * 5)

    # ------------------------------------------------------------------
    # The player
    # ------------------------------------------------------------------

    def aimed(self, origin, vector, reach):
        """Return the first mob in a direction, unless a block is in the way."""
        best = None
        for mob in self.all:
            distance = physics.ray_distance(origin, vector, *self.body(mob))
            if distance is not None and distance < reach:
                best, reach = mob, distance
        if best is not None and self.game.model.hit_test(origin, vector, reach)[0] is not None:
            return None
        return best

    def _die(self, mob, looting=0):
        if mob not in self.all:
            # Already gone, as a crystal in a chain of explosions.
            return
        self.all.remove(mob)
        if mob['kind'] == 'end_crystal':
            self._shatter(mob)
            return
        self.dying.append(mob)
        self._sound(mob, '_death')
        mob['dying'] = 0.0
        if mob['kind'] == 'ender_dragon':
            return
        if mob.get('claimed', 0.0) > 0:
            self.game.orbs.drop(mob['pos'], KINDS[mob['kind']].points if KINDS[mob['kind']].hostile else random.randint(1, 3))
        mob['swell'] = 0.0
        for item_id, fewest, most in KINDS[mob['kind']].drops:
            self.drop(mob, ROASTED.get(item_id, item_id) if mob.get('fire', 0.0) > 0 else item_id,
                       random.randint(fewest, most + looting))
        if mob['kind'] == 'sheep' and not mob.get('sheared'):
            self.drop(mob, WOOL[mob['color']], 1)
        if mob.get('carry'):
            self.drop(mob, mob.pop('carry'), 1)
        smaller = KINDS[mob['kind']].splits
        for _ in range(random.randint(2, 4) if smaller else 0):
            x, y, z = mob['pos']
            by = KINDS[mob['kind']].half_width / 2
            pos = x + random.uniform(-by, by), y + 0.1, z + random.uniform(-by, by)
            if self._fits(smaller, pos):
                self.spawn(smaller, pos, hop=random.uniform(0.3, 1.0), vel_y=4.0, hurt=0.3)

    def _enrage(self, position, kind='pigman'):
        """Make all the pigmen, or wild wolves, around a place go after the player."""
        for mob in self.all:
            if mob['kind'] == kind and not mob.get('tame') and math.dist(mob['pos'], position) < RAGE_DISTANCE:
                if not mob.get('rage'):
                    self._sound(mob, '_angry')
                mob.update(rage=random.uniform(*RAGE_SECONDS), heading=None, rest=0.0)

    def hurt(self, mob, damage, source, push=1.0, by_player=False, looting=0):
        """Damage a mob and throw it back, away from ``source``."""
        mob['health'] -= damage
        if by_player:
            mob['claimed'] = CLAIM_SECONDS
            if mob['kind'] == 'pigman':
                self._enrage(mob['pos'])
            elif mob['kind'] == 'wolf' and not mob.get('tame'):
                self._enrage(mob['pos'], 'wolf')
            elif mob['kind'] == 'enderman':
                mob['rage'] = STARE_RAGE
            elif mob['kind'] == 'silverfish':
                self.wake_silverfish(mob['pos'])
            elif mob['kind'] == 'ender_dragon' and damage > 0:
                self._dragon_leaves(mob)
            else:
                self.defend(mob)
        mob['hurt'] = 0.3
        mob['panic'] = 0.0 if KINDS[mob['kind']].hostile else 4.0
        mob['angry'] = True
        mob['wait'] = 0.0
        mob['rest'] = 0.0
        dx, dz = mob['pos'][0] - source[0], mob['pos'][2] - source[2]
        distance = max(0.1, math.hypot(dx, dz))
        mob['push'] = [dx / distance * PUSH_SPEED * push, dz / distance * PUSH_SPEED * push]
        mob['pace'] = [0.0, 0.0]
        if mob.get('grounded'):
            mob['vel_y'] = PUSH_UP
            mob['grounded'] = False
        # A hit also delays the next bite.
        mob['attack_cooldown'] = max(mob['attack_cooldown'], 0.5)
        if mob['health'] > 0:
            self._sound(mob, '_hurt')
            if mob['kind'] == 'enderman' and damage and random.random() < 0.5:
                self.teleport(mob)
        else:
            self._die(mob, looting)

    def affect(self, mob, potion, strength, source):
        """Splash a mob with a potion. ``strength`` goes down to 0 with the distance."""
        if potion.effect is None or strength <= 0:
            return
        undead = potions.is_undead(mob['kind'])
        if potion.effect in potions.INSTANT:
            health = potions.instant(potion.effect, potion.level, strength, undead)
            if health < 0:
                self.hurt(mob, -health, source, push=0.3, by_player=True)
            else:
                mob['health'] = max(mob['health'], min(KINDS[mob['kind']].health, mob['health'] + health))
        elif potion.seconds * strength > 1 and not (undead and potion.effect in ('poison', 'regeneration')) and not (
                mob['kind'] in SPIDERS and potion.effect == 'poison'):
            potions.give(mob.setdefault('effects', {}), potion.effect, potion.level, potion.seconds * strength)

    def _tick_effects(self, mob, kind, dt):
        if random.random() < dt * 2:
            name = random.choice(list(mob['effects']))
            self.game.puff(mob['pos'], kind.height, size=0.07, count=2, color=potions.EFFECTS[name].color)
        change = potions.wear_off(mob['effects'], dt)
        if change > 0:
            mob['health'] = max(mob['health'], min(kind.health, mob['health'] + change))
        elif change < 0 and mob['health'] > 1:
            # Poison never kills.
            mob['health'], mob['hurt'] = max(1, mob['health'] + change), 0.3
            self._sound(mob, '_hurt')

    def shear(self, mob):
        """Take the wool of a sheep or the mushrooms of a mooshroom. Return whether it had any."""
        if mob['kind'] == 'mooshroom':
            # Without its mushrooms, it is a cow.
            mob['kind'] = 'cow'
            self.drop(mob, blocks.RED_MUSHROOM, 5)
            self.game.particles.spray('big_smoke', [mob['pos'][0], mob['pos'][1] + 0.8, mob['pos'][2]], 8)
            return True
        if mob['kind'] != 'sheep' or mob.get('sheared'):
            return False
        mob['sheared'] = True
        self.drop(mob, WOOL[mob['color']], random.randint(1, 3))
        return True

    def drop(self, mob, item_id, count):
        if count:
            x, y, z = mob['pos']
            self.game.drop_stack((x, y + 0.5, z), items.make_stack(item_id, count))
