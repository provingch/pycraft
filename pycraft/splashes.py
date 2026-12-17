"""Splash potions in the air, and what happens where they break."""

import math

from . import items, physics, potions
from .utils import normalize

SPEED, GRAVITY = 10.0, 20.0
# Degrees that they go above where the player looks.
LIFT = 20.0
# How far the effect reaches, less and less.
REACH = 4.0
# Seconds before it can hit who threw it.
SAFE_SECONDS = 0.3


class Splashes(object):
    """``game`` is the window."""

    def __init__(self, game):
        self.game = game
        self.all = []

    def throw(self, position, rotation, item_id):
        turn, tilt = math.radians(rotation[0] - 90), math.radians(min(90.0, rotation[1] + LIFT))
        across = math.cos(tilt) * SPEED
        self.all.append({'pos': [float(c) for c in position], 'age': 0.0, 'stack': items.make_stack(item_id),
                         'velocity': [math.cos(turn) * across, math.sin(tilt) * SPEED, math.sin(turn) * across]})

    def tick(self, dt):
        for flask in list(self.all):
            flask['age'] += dt
            if flask['pos'][1] < -10 or not self.game.model.is_loaded(normalize(flask['pos'])):
                self.all.remove(flask)
                continue
            hit, who = self._fly(flask, dt)
            if hit:
                self.all.remove(flask)
                self._break(flask, who)

    def _fly(self, flask, dt):
        """Move a flask. Return whether it hit something, and the mob or 'player' if it was one."""
        flask['velocity'][1] -= GRAVITY * dt
        start, step = flask['pos'], [v * dt for v in flask['velocity']]
        nearest, cell = physics.first_hit(self.game.model.world, start, [p + s for p, s in zip(start, step)])
        bodies = [(mob, self.game.mobs.body(mob)) for mob in self.game.mobs.all]
        if flask['age'] > SAFE_SECONDS:
            bodies.append(('player', self.game.body()))
        who = None
        for body, (low, high) in bodies:
            found = physics.ray_distance(start, step, [c - 0.12 for c in low], [c + 0.12 for c in high])
            if found is not None and found <= 1 and found < nearest:
                who, nearest = body, found
        if nearest <= 1:
            # It breaks a little before, outside of the block.
            nearest = max(0.0, nearest - 0.1 / max(0.1, math.hypot(*step)))
        flask['pos'] = [p + s * min(1.0, nearest) for p, s in zip(start, step)]
        return cell is not None or who is not None, who

    def _break(self, flask, who):
        game, center = self.game, flask['pos']
        potion = potions.of(flask['stack'])
        game.sounds.play('break_glass', center)
        game.puff((center[0], center[1] - 0.2, center[2]), 0.8, size=0.2, count=16, color=potion.color, spread=1.4)

        def strength(body, target):
            if target is who:
                return 1.0
            # To the closest part of the body.
            away = math.dist(center, [max(a, min(c, b)) for a, c, b in zip(body[0], center, body[1])])
            return max(0.0, 1 - away / REACH)

        for mob in list(game.mobs.all):
            game.mobs.affect(mob, potion, strength(game.mobs.body(mob), mob), center)
        game.affect(potion, strength(game.body(), 'player'))
