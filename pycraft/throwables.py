"""Snowballs, eggs and ender pearls in the air, thrown by the player or by snow
golems, and eyes of ender that fly to the nearest stronghold."""

import math
import random

from . import items, physics, strongholds
from .config import PLAYER_FEET, PLAYER_HALF_WIDTH, PLAYER_HEAD
from .utils import normalize

SPEED, GRAVITY = 25.0, 12.0
# Seconds before it can hit who threw it.
SAFE_SECONDS = 0.25
# Snowballs only hurt blazes.
BLAZE_DAMAGE = 3
# Chance that an egg hatches a chicken, and that it hatches four.
HATCH, HATCH_FOUR = 1 / 8.0, 1 / 32.0
COLORS = {items.SNOWBALL: (240, 245, 255), items.EGG: (235, 215, 170), items.ENDER_PEARL: (30, 90, 80)}
# What landing after an ender pearl does to the player.
PEARL_DAMAGE = 5
# An eye of ender goes up and this far towards the stronghold, waits, and
# then falls to be picked up again, or breaks.
EYE_REACH, EYE_RISE, EYE_SECONDS, EYE_BREAKS = 12.0, 8.0, 2.2, 0.2


class Throwables(object):
    """``game`` is the window."""

    def __init__(self, game):
        self.game = game
        self.all = []

    def throw(self, position, velocity, item_id, thrower='player'):
        """Send a snowball or an egg. ``thrower`` is 'player' or a mob, which it doesn't hit at first."""
        self.all.append({'pos': [float(c) for c in position], 'velocity': [float(v) for v in velocity], 'age': 0.0,
                         'stack': items.make_stack(item_id), 'thrower': thrower})

    def throw_from(self, position, rotation, item_id):
        """Throw from the eyes of the player, where they look."""
        turn, tilt = math.radians(rotation[0] - 90), math.radians(rotation[1])
        across = math.cos(tilt) * SPEED
        self.throw(position, (math.cos(turn) * across, math.sin(tilt) * SPEED, math.sin(turn) * across), item_id)

    def send_eye(self, position):
        """Let an eye of ender go towards the nearest stronghold. Return whether there is one."""
        model = self.game.model
        target = strongholds.nearest(position[0], position[2], model.kept.get(strongholds.SINCE, frozenset()))
        if target is None:
            return False
        x, y, z = position
        dx, dz = target[0] - x, target[2] - z
        away = max(0.1, math.hypot(dx, dz))
        ahead = min(EYE_REACH, away)
        # Above it, it goes down.
        rise = EYE_RISE if away > EYE_REACH else -1.0
        goal = (x + dx / away * ahead, y + rise, z + dz / away * ahead)
        self.all.append({'pos': [float(c) for c in position], 'velocity': [0.0, 0.0, 0.0], 'age': 0.0,
                         'stack': items.make_stack(items.EYE_OF_ENDER), 'thrower': 'player', 'goal': goal})
        return True

    def _guide(self, eye, dt):
        """Move an eye of ender. Return whether it is done."""
        game = self.game
        before = list(eye['pos'])
        ease = min(1.0, dt * 1.6)
        eye['pos'] = [p + (g - p) * ease for p, g in zip(eye['pos'], eye['goal'])]
        eye['velocity'] = [(a - b) / max(dt, 1e-6) for a, b in zip(eye['pos'], before)]
        if random.random() < dt * 30:
            game.particles.add('portal', list(eye['pos']), [random.uniform(-0.3, 0.3) for _ in range(3)], size=0.07)
        if eye['age'] < EYE_SECONDS:
            return False
        if random.random() < EYE_BREAKS:
            game.puff(eye['pos'], 0.2, size=0.06, count=10, color=(60, 140, 110), spread=0.3)
            game.sounds.play('break_glass', eye['pos'])
        else:
            game.drop_stack(eye['pos'], items.make_stack(items.EYE_OF_ENDER))
        return True

    def tick(self, dt):
        for ball in list(self.all):
            ball['age'] += dt
            if 'goal' in ball:
                if self._guide(ball, dt):
                    self.all.remove(ball)
                continue
            if ball['pos'][1] < -10 or not self.game.model.is_loaded(normalize(ball['pos'])):
                self.all.remove(ball)
                continue
            hit, who = self._fly(ball, dt)
            if hit:
                self.all.remove(ball)
                self._land(ball, who)

    def _fly(self, ball, dt):
        """Move a ball. Return whether it hit something, and the mob or 'player' if it was one."""
        ball['velocity'][1] -= GRAVITY * dt
        start, step = ball['pos'], [v * dt for v in ball['velocity']]
        nearest, cell = physics.first_hit(self.game.model.world, start, [p + s for p, s in zip(start, step)])
        bodies = [(mob, self.game.mobs.body(mob)) for mob in self.game.mobs.all]
        if self.game.alive:
            bodies.append(('player', self.game.body()))
        who = None
        for body, (low, high) in bodies:
            if body is ball['thrower'] and ball['age'] < SAFE_SECONDS * 4 or body == 'player' and (
                    ball['thrower'] == 'player' and ball['age'] < SAFE_SECONDS or ball['thrower'] != 'player'):
                continue
            found = physics.ray_distance(start, step, [c - 0.1 for c in low], [c + 0.1 for c in high])
            if found is not None and found <= 1 and body != 'player' and self.game.mobs.dodge(body):
                continue
            if found is not None and found <= 1 and found < nearest:
                who, nearest = body, found
        if nearest <= 1:
            nearest = max(0.0, nearest - 0.1 / max(0.1, math.hypot(*step)))
        ball['pos'] = [p + s * min(1.0, nearest) for p, s in zip(start, step)]
        return cell is not None or who is not None, who

    def _land(self, ball, who):
        game, item_id, (x, y, z) = self.game, ball['stack']['id'], ball['pos']
        game.puff((x, y - 0.15, z), 0.3, size=0.06, count=8, color=COLORS[item_id], spread=0.25)
        if who == 'player':
            game.damage_player(0, source=[p - v * 0.1 for p, v in zip(ball['pos'], ball['velocity'])])
        elif who is not None:
            damage = BLAZE_DAMAGE if item_id == items.SNOWBALL and who['kind'] == 'blaze' else 0
            source = [p - v for p, v in zip(ball['pos'], ball['velocity'])]
            game.mobs.hurt(who, damage, source, push=0.4, by_player=ball['thrower'] == 'player')
        if item_id == items.ENDER_PEARL and ball['thrower'] == 'player':
            self._arrive(ball)
        if item_id == items.EGG and random.random() < HATCH:
            for _ in range(4 if random.random() < HATCH_FOUR / HATCH else 1):
                game.mobs.spawn('chicken', (x, y - 0.4, z))

    def _arrive(self, ball):
        """Take the player to where an ender pearl landed, hurting them a little."""
        game = self.game
        if not game.alive:
            return
        # A little back from where it hit, on the ground below.
        speed = max(0.1, math.sqrt(sum(v * v for v in ball['velocity'])))
        x, y, z = [p - v / speed * 0.3 for p, v in zip(ball['pos'], ball['velocity'])]
        world = game.model.world
        # Where it fits: there, or standing on what it hit.
        for feet in (y - 0.2, math.floor(y + 0.5) - 0.5, math.floor(y + 0.5) + 0.5, math.floor(y + 0.5) + 1.5):
            low, high = physics.body((x, feet + PLAYER_FEET, z), PLAYER_HALF_WIDTH, PLAYER_FEET, PLAYER_HEAD)
            if physics.is_free(world, low, high):
                break
        else:
            return
        px, py, pz = game.position
        game.mobs.portal((px, py - PLAYER_FEET, pz))
        game.position = (x, feet + PLAYER_FEET, z)
        game.dy = 0.0
        game.fall_start_y = None
        game.mobs.portal((x, feet, z))
        game.sounds.play('teleport', (x, feet, z))
        if game.is_survival:
            game.damage_player(PEARL_DAMAGE, cause='fall')
