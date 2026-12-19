"""Fireballs: the big ones of ghasts, which can be hit back, and the small ones of blazes."""

import math
import random

from . import blocks, physics
from .utils import normalize

# Blocks per second.
BIG_SPEED, SMALL_SPEED = 16.0, 20.0
# Strength of the explosion of a big one, and what both hurt by themselves.
POWER = 1.0
BIG_DAMAGE, SMALL_DAMAGE, RETURNED_DAMAGE = 4, 5, 20
BURN_SECONDS = 5.0
# They go out after this long.
LIFE_SECONDS = 12.0
# Half the size of a big one, to hit it and to be hit.
RADIUS = 0.5


class Fireballs(object):
    """The fireballs in the air. ``game`` is the window."""

    def __init__(self, game):
        self.game = game
        self.all = []

    def shoot(self, position, direction, shooter, big, spread=0.0):
        length = math.sqrt(sum(c * c for c in direction)) or 1.0
        speed = BIG_SPEED if big else SMALL_SPEED
        self.all.append({
            'pos': [float(c) for c in position], 'age': 0.0, 'big': big, 'shooter': shooter, 'returned': False,
            'velocity': [(c / length + random.gauss(0, spread)) * speed for c in direction]})

    def hit_back(self, origin, vector, reach):
        """Send back the big fireball in a direction. Return whether there was one."""
        for ball in self.all:
            x, y, z = ball['pos']
            distance = physics.ray_distance(origin, vector, (x - RADIUS, y - RADIUS, z - RADIUS),
                                            (x + RADIUS, y + RADIUS, z + RADIUS))
            if ball['big'] and distance is not None and distance < reach:
                ball.update(velocity=[c * BIG_SPEED * 1.5 for c in vector], shooter=None, returned=True, age=0.0)
                return True
        return False

    def tick(self, dt):
        for ball in list(self.all):
            ball['age'] += dt
            if ball['age'] > LIFE_SECONDS or not self.game.model.is_loaded(normalize(ball['pos'])):
                self.all.remove(ball)
            elif self._fly(ball, dt):
                # An explosion can't find it again.
                self.all.remove(ball)
                self._burst(ball)

    def _fly(self, ball, dt):
        """Move a fireball. Return whether it hit something, kept in ``ball['hit']``."""
        world, start = self.game.model.world, ball['pos']
        step = [v * dt for v in ball['velocity']]
        wall, cell = physics.first_hit(world, start, [p + s for p, s in zip(start, step)])
        ball['hit'], where = ('block', cell), wall
        grow = 0.3 if ball['big'] else 0.15
        bodies = [(mob, self.game.mobs.body(mob)) for mob in self.game.mobs.all if mob is not ball['shooter']]
        if self.game.is_survival and not ball['returned'] and self.game.alive:
            bodies.append((None, self.game.body()))
        for who, (low, high) in bodies:
            found = physics.ray_distance(start, step, [c - grow for c in low], [c + grow for c in high])
            if found is not None and found <= 1 and found < where:
                ball['hit'], where = ('body', who), found
        reached = min(where, 1.0)
        # Where it bursts must be out of the block.
        if where <= 1.0:
            reached = max(0.0, reached - 0.1 / max(0.1, math.sqrt(sum(s * s for s in step))))
        ball['pos'] = [p + s * reached for p, s in zip(start, step)]
        return where <= 1.0

    def _burst(self, ball):
        game, (what, target) = self.game, ball['hit']
        behind = [p - v for p, v in zip(ball['pos'], ball['velocity'])]
        if what == 'body':
            damage = RETURNED_DAMAGE if ball['returned'] else BIG_DAMAGE if ball['big'] else SMALL_DAMAGE
            if target is None:
                game.damage_player(damage, source=behind, cause='fire' if not ball['big'] else 'projectile',
                                   attacker=True)
                if not ball['big']:
                    game.burn(BURN_SECONDS)
            else:
                game.mobs.hurt(target, damage, behind, by_player=ball['returned'])
                if not ball['big']:
                    game.mobs.burn(target, BURN_SECONDS)
        if ball['big']:
            game.explode(tuple(ball['pos']), POWER, fire=True)
        elif what == 'block':
            if game.model.world.get(target) == blocks.TNT:
                game.ignite(target)
            else:
                game.fire.light(normalize(ball['pos']))
