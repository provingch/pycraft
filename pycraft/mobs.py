"""Animals and monsters: where they appear, how they move and what they drop."""

import math
import random

from . import blocks, items, physics, shapes, sky
from .arrows import ARROW_GRAVITY, SKELETON_SPEED
from .fire import BURNING, HEAT
from .config import CURRENT_SPEED, GRAVITY, JUMP_SPEED, OVERWORLD, PLAYER_FEET, TERMINAL_VELOCITY
from .utils import normalize

# Mobs further than this stand still; monsters disappear.
ACTIVE_DISTANCE = 48
MONSTER_DISTANCE = 40
MAX_MONSTERS = 6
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
# Seconds between the sounds a mob makes, and blocks between its steps.
TALK_SECONDS = 6.0, 20.0
STRIDE = 1.2


def _turn(angle, wanted, most):
    """Turn an angle towards another one, at most some degrees."""
    return angle + max(-most, min(most, (wanted - angle + 180) % 360 - 180))


class Kind(object):
    def __init__(self, health, speed, half_width, height, drops, hostile=False, damage=0, burns=False, climbs=False, weight=1):
        self.health, self.speed = health, speed
        self.half_width, self.height = half_width, height
        # (item, fewest, most)
        self.drops = drops
        self.hostile, self.damage, self.burns = hostile, damage, burns
        self.climbs = climbs
        # How common it is among the animals or the monsters.
        self.weight = weight


# Seconds after a hit in which a dying mob still gives its experience to the player.
CLAIM_SECONDS = 5.0

KINDS = {
    'zombie': Kind(20, 1.3, 0.3, 1.8, [(items.ROTTEN_FLESH, 0, 2)], hostile=True, damage=2, burns=True, weight=35),
    'skeleton': Kind(16, 1.1, 0.3, 1.8, [(items.BONE, 0, 2), (items.ARROW, 0, 2)],
                     hostile=True, burns=True, weight=25),
    'creeper': Kind(20, 1.2, 0.3, 1.7, [(items.GUNPOWDER, 0, 2)], hostile=True, weight=20),
    'spider': Kind(16, 1.7, 0.7, 0.9, [(items.STRING, 0, 2), (items.SPIDER_EYE, 0, 1)],
                   hostile=True, damage=2, climbs=True, weight=20),
    'cow': Kind(10, 1.0, 0.45, 1.4, [(items.LEATHER, 0, 2), (items.RAW_BEEF, 1, 3)], weight=8),
    'pig': Kind(10, 1.1, 0.45, 0.9, [(items.RAW_PORKCHOP, 1, 3)], weight=10),
    'sheep': Kind(8, 1.0, 0.45, 1.3, [], weight=12),
    'chicken': Kind(4, 1.0, 0.2, 0.7, [(items.FEATHER, 0, 2), (items.RAW_CHICKEN, 1, 1)], weight=10),
}

# What animals that die on fire drop.
ROASTED = {items.RAW_BEEF: items.STEAK, items.RAW_PORKCHOP: items.COOKED_PORKCHOP,
           items.RAW_CHICKEN: items.COOKED_CHICKEN}

WOOL = {
    'white': blocks.WHITE_WOOL, 'black': blocks.BLACK_WOOL, 'gray': blocks.GRAY_WOOL,
    'light_gray': blocks.LIGHT_GRAY_WOOL, 'brown': blocks.BROWN_WOOL, 'pink': blocks.PINK_WOOL,
}
# How common each color of sheep is, in thousandths.
SHEEP_COLORS = {'white': 818, 'black': 50, 'gray': 50, 'light_gray': 50, 'brown': 30, 'pink': 2}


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

    # ------------------------------------------------------------------
    # Saving
    # ------------------------------------------------------------------

    def state(self):
        """Return what is saved with the world. Monsters are not."""
        kept = ('kind', 'yaw', 'health', 'color', 'sheared')
        return {
            'animals': [dict({k: mob[k] for k in kept if k in mob}, pos=[round(c, 3) for c in mob['pos']])
                        for mob in self.all if not KINDS[mob['kind']].hostile],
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
        self.all = [mob for mob in self.all if not KINDS[mob['kind']].hostile]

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
        night = 11 * (1 - sky.daylight(self.game.time_of_day))
        return max(light.block_at(cell), light.sky_at(cell) - night)

    def _spawn_monster(self):
        kind = _pick(random, {name: k.weight for name, k in KINDS.items() if k.hostile})
        pos = self._dark_place(kind)
        if pos is not None:
            self.spawn(kind, pos)

    def _dark_place(self, kind):
        """Return a dark place near the player where a monster fits, or None."""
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
            if (4 <= math.hypot(x - px, z - pz) <= 16 and self.light_level((x, y, z)) < 8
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
                    rng = random.Random('%d %d %d' % ((self.game.seed,) + key))
                    if rng.random() < HERD_CHANCE:
                        self._spawn_herd(key, rng)
                    return

    def _spawn_herd(self, key, rng):
        """Put two to four animals of a kind on the grass of a chunk."""
        chunk = self.game.model.world.chunks[key]
        kind = _pick(rng, {name: k.weight for name, k in KINDS.items() if not k.hostile})
        left = rng.randint(2, 4)
        for _ in range(20):
            x, z = rng.randrange(16), rng.randrange(16)
            y = chunk.heights[z << 4 | x]
            pos = key[0] * 16 + x, y + 0.5, key[1] * 16 + z
            if chunk.blocks[y << 8 | z << 4 | x] == blocks.GRASS and self._fits(kind, pos):
                self.spawn(kind, pos)
                left -= 1
                if not left:
                    return

    def _bring_animals(self):
        """Replace hunted animals, out of the player's sight."""
        px, _, pz = self.game.position
        near = sum(1 for mob in self.all if not KINDS[mob['kind']].hostile and self._away(mob) < ACTIVE_DISTANCE)
        if near < FEW_ANIMALS:
            angle = random.uniform(0, 2 * math.pi)
            key = int(px + 36 * math.cos(angle)) >> 4, int(pz + 36 * math.sin(angle)) >> 4
            if key in self.game.model.world.chunks:
                self._spawn_herd(key, random)

    # ------------------------------------------------------------------
    # Each tick
    # ------------------------------------------------------------------

    def _away(self, mob):
        """Return the horizontal distance to the player."""
        return math.hypot(mob['pos'][0] - self.game.position[0], mob['pos'][2] - self.game.position[2])

    def tick(self, dt):
        if not self.game.is_survival:
            self.remove_monsters()
        elif self.game.model.dimension == OVERWORLD:
            self.spawn_timer += dt
            if self.spawn_timer >= 12.0:
                self.spawn_timer = 0.0
                if len(self.monsters()) < MAX_MONSTERS:
                    self._spawn_monster()
        # What lives in the Nether is still to come.
        wild = self.game.model.dimension == OVERWORLD
        self.populate_timer += dt
        if wild and self.populate_timer >= 0.1:
            self.populate_timer = 0.0
            self._populate()
        self.animal_timer += dt
        if wild and self.animal_timer >= 60.0:
            self.animal_timer = 0.0
            self._bring_animals()

        for mob in list(self.dying):
            mob['dying'] += dt
            if mob['dying'] >= DEATH_SECONDS:
                self.dying.remove(mob)
                self.game.puff(mob['pos'], KINDS[mob['kind']].height)
            else:
                mob['hurt'] = 1.0
                self._walk(mob, None, 0.0, dt)

        for mob in list(self.all):
            mob['claimed'] = max(0.0, mob.get('claimed', 0.0) - dt)
            kind = KINDS[mob['kind']]
            away = self._away(mob)
            loaded = self.game.model.is_loaded(normalize(mob['pos']))
            if kind.hostile and (away > MONSTER_DISTANCE or not loaded
                                 or abs(mob['pos'][1] - self.game.position[1]) > 24):
                self.all.remove(mob)
            elif loaded and away < ACTIVE_DISTANCE:
                mob['hurt'] = max(0.0, mob.get('hurt', 0.0) - dt)
                mob['age'] = mob.get('age', random.uniform(0, 9)) + dt
                if self._burn(mob, kind, dt):
                    continue
                self._look(mob, kind, dt)
                mob['talk'] = mob.get('talk', random.uniform(1, TALK_SECONDS[1])) - dt
                if mob['talk'] <= 0:
                    mob['talk'] = random.uniform(*TALK_SECONDS)
                    self._sound(mob)
                if kind.hostile:
                    self._tick_monster(mob, kind, dt)
                else:
                    self._tick_animal(mob, kind, dt)

    def _sound(self, mob, what=''):
        """Play a mob's own voice, or how it complains or dies. Creepers are silent."""
        if what or mob['kind'] != 'creeper':
            self.game.sounds.play(mob['kind'] + what, mob['pos'])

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
        if mob['kind'] == 'creeper' and self._burn_fuse(mob, dt):
            return
        if mob['kind'] == 'spider' and not mob.get('angry') and self.light_level(normalize(mob['pos'])) >= 12:
            # Spiders are calm in the light until someone hits them.
            self._wander(mob, kind, dt)
            return
        if mob['kind'] == 'skeleton' and self._shoot(mob, dt):
            return
        self._chase(mob, kind, dt)

    def burn(self, mob, seconds):
        """Set a mob on fire."""
        mob['fire'] = max(mob.get('fire', 0.0), seconds)

    def _burn(self, mob, kind, dt):
        """Suffer fire, lava and sunlight. Return whether it died."""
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
        self._walk(mob, (dx / distance, dz / distance) if walks else None, kind.speed, dt)
        mob['attack_cooldown'] = max(0.0, mob['attack_cooldown'] - dt)
        mob['bite'] = max(0.0, mob.get('bite', 0.0) - dt)
        # Not through the roof of a cave.
        if kind.damage and mob['kind'] != 'skeleton' and distance < 1.2 + kind.half_width and abs(y - PLAYER_FEET - mob['pos'][1]) < 1.8 \
                and mob['attack_cooldown'] <= 0:
            mob['attack_cooldown'] = 1.0
            mob['bite'] = 0.3
            self.game.damage_player(kind.damage, source=mob['pos'])

    def _in_sunlight(self, mob):
        """Return whether daylight reaches a mob: outdoors and not in water."""
        if self.game.is_night():
            return False
        x, y, z = mob['pos']
        feet = normalize((x, y + 0.5, z))
        return self.game.model.open_sky(feet) and self.game.model.world.get(feet) != blocks.WATER

    def _tick_animal(self, mob, kind, dt):
        if mob['kind'] == 'chicken':
            mob['egg'] -= dt
            if mob['egg'] <= 0:
                mob['egg'] = random.uniform(300, 600)
                self._drop(mob, items.EGG, 1)
                self.game.sounds.play('pop', mob['pos'])
        mob['panic'] = max(0.0, mob.get('panic', 0.0) - dt)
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
        self.all.remove(mob)
        self.dying.append(mob)
        self._sound(mob, '_death')
        mob['dying'] = 0.0
        if mob.get('claimed', 0.0) > 0:
            self.game.orbs.drop(mob['pos'], 5 if KINDS[mob['kind']].hostile else random.randint(1, 3))
        mob['swell'] = 0.0
        for item_id, fewest, most in KINDS[mob['kind']].drops:
            self._drop(mob, ROASTED.get(item_id, item_id) if mob.get('fire', 0.0) > 0 else item_id,
                       random.randint(fewest, most + looting))
        if mob['kind'] == 'sheep' and not mob.get('sheared'):
            self._drop(mob, WOOL[mob['color']], 1)

    def hurt(self, mob, damage, source, push=1.0, by_player=False, looting=0):
        """Damage a mob and throw it back, away from ``source``."""
        mob['health'] -= damage
        if by_player:
            mob['claimed'] = CLAIM_SECONDS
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
        else:
            self._die(mob, looting)

    def shear(self, mob):
        """Take the wool of a sheep. Return whether it had any."""
        if mob['kind'] != 'sheep' or mob.get('sheared'):
            return False
        mob['sheared'] = True
        self._drop(mob, WOOL[mob['color']], random.randint(1, 3))
        return True

    def _drop(self, mob, item_id, count):
        if count:
            x, y, z = mob['pos']
            self.game.drop_stack((x, y + 0.5, z), items.make_stack(item_id, count))
