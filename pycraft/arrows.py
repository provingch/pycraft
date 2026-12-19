"""Arrows in the air and stuck in blocks."""

import math
import random

from . import blocks, items, physics
from .fire import HEAT
from .utils import normalize

# Blocks per second of a fully drawn bow, and of a skeleton's.
FULL_SPEED = 60.0
SKELETON_SPEED = 30.0
# Arrows fall more slowly than everything else.
ARROW_GRAVITY = 20.0
# Speed left after a twentieth of a second, in the air and in water.
AIR_DRAG, WATER_DRAG = 0.99, 0.6
# Seconds that a stuck arrow lasts, and before one can hit who shot it.
FIRE_SECONDS = 5.0
STUCK_SECONDS = 60.0
SAFE_SECONDS = 0.3
# How far around the body arrows are picked up.
REACH = 1.0, 0.5, 1.0


def draw_power(seconds):
    """Return how strong a shot is, from 0 to 1, after drawing a bow for some time."""
    return min(1.0, (seconds * seconds + seconds * 2) / 3.0)


class Arrows(object):
    """The arrows of the world. ``game`` is the window."""

    def __init__(self, game):
        self.game = game
        self.all = []

    def shoot(self, position, direction, speed, shooter=None, spread=0.0, critical=False, kept=False,
              power=0, punch=0, fire=False):
        """Add an arrow. ``shooter`` is a mob, or None for the player.

        ``fire`` arrows burn what they hit, and
        ``kept`` arrows can be picked up again. ``power`` and ``punch`` are
        the enchantments of the bow.
        """
        length = math.sqrt(sum(c * c for c in direction)) or 1.0
        velocity = [(c / length + random.gauss(0, spread)) * speed for c in direction]
        self.all.append({'pos': [float(c) for c in position], 'velocity': velocity, 'age': 0.0, 'stuck': None,
                         'shooter': shooter, 'critical': critical, 'kept': kept, 'power': power, 'punch': punch, 'fire': fire,
                         'ahead': tuple(velocity)})
        self.game.sounds.play('bow', position)

    def tick(self, dt):
        for arrow in list(self.all):
            arrow['age'] += dt
            if not self.game.model.is_loaded(normalize(arrow['pos'])) or arrow['pos'][1] < -10:
                self.all.remove(arrow)
            elif arrow['stuck'] is not None:
                self._rest(arrow)
            elif self._fly(arrow, dt):
                self.all.remove(arrow)

    def _rest(self, arrow):
        """Wait in a block to be picked up, or fall if the block is gone."""
        if arrow['stuck'] != self.game.model.world.state(arrow['cell']):
            arrow.update(stuck=None, velocity=[0.0, 0.0, 0.0], age=0.0, critical=False)
            return
        low, high = self.game.body()
        near = all(low[a] - REACH[a] < arrow['pos'][a] < high[a] + REACH[a] for a in range(3))
        if near and arrow['kept'] and self.game.pick_up(items.make_stack(items.ARROW)):
            self.all.remove(arrow)
        elif arrow['age'] > STUCK_SECONDS:
            self.all.remove(arrow)

    def _fly(self, arrow, dt):
        """Move an arrow. Return whether it hit someone."""
        world = self.game.model.world
        start, velocity = arrow['pos'], arrow['velocity']
        wet = blocks.is_liquid(world.get(normalize(start)))
        if world.get(normalize(start)) in HEAT:
            arrow['fire'] = True
        elif wet:
            arrow['fire'] = False
        drag = (WATER_DRAG if wet else AIR_DRAG) ** (dt * 20)
        step = [v * dt for v in velocity]
        wall, cell = physics.first_hit(world, start, [p + s for p, s in zip(start, step)])
        target, where = None, wall
        bodies = [(mob, self.game.mobs.body(mob)) for mob in self.game.mobs.all]
        if not self.game.flying or self.game.is_survival:
            bodies.append((None, self.game.body()))
        for who, (low, high) in bodies:
            if who is arrow['shooter'] and arrow['age'] < SAFE_SECONDS:
                continue
            found = physics.ray_distance(start, step, [c - 0.1 for c in low], [c + 0.1 for c in high])
            if found is not None and found <= 1 and who is not None and self.game.mobs.dodge(who):
                continue
            if found is not None and found < where:
                target, where = (who,), found
        if target is not None:
            self._hit(arrow, target[0])
            return True
        if wall <= 1.0:
            if arrow['fire'] and world.get(cell) == blocks.TNT:
                self.game.ignite(cell)
                return True
            arrow.update(pos=[p + s * wall for p, s in zip(start, step)], cell=cell, stuck=world.state(cell), age=0.0)
            self.game.sounds.play('arrow_hit', arrow['pos'])
            return False
        arrow['pos'] = [p + s for p, s in zip(start, step)]
        velocity[:] = [v * drag for v in velocity]
        velocity[1] -= ARROW_GRAVITY * dt
        if any(velocity):
            arrow['ahead'] = tuple(velocity)
        return False

    def _hit(self, arrow, who):
        """Hurt a mob, or the player if it is None. Faster arrows hurt more."""
        speed = math.sqrt(sum(v * v for v in arrow['velocity'])) / 20.0
        damage = max(1, int(math.ceil(speed * 2)))
        if arrow['power']:
            damage = int(math.ceil(damage * (1.25 + arrow['power'] * 0.25)))
        if arrow['critical']:
            damage += random.randint(0, damage // 2 + 1)
        # Pushed the way the arrow goes.
        behind = [p - v for p, v in zip(arrow['pos'], arrow['velocity'])]
        if arrow['fire']:
            self.game.burn(FIRE_SECONDS) if who is None else self.game.mobs.burn(who, FIRE_SECONDS)
        if who is None:
            self.game.damage_player(damage, source=behind, cause='projectile', attacker=True)
            self.game.mobs.defend(arrow['shooter'])
        else:
            self.game.mobs.hurt(who, damage, behind, push=1.0 + arrow['punch'], by_player=arrow['shooter'] is None)
            shooter = arrow['shooter']
            if who['health'] <= 0 and who['kind'] == 'creeper' and shooter is not None and shooter['kind'] == 'skeleton':
                # A creeper shot by a skeleton leaves a music disc.
                self.game.mobs.drop(who, random.choice(list(items.DISCS)), 1)
        self.game.sounds.play('arrow_hit', arrow['pos'])
