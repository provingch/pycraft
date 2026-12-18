"""Fishing: a cast bobber floats on water until a fish bites, then it can be reeled in."""

import math
import random

from . import blocks, items, physics
from .config import GRAVITY as FALL, PLAYER_FEET
from .utils import normalize

THROW_SPEED = 12.0
GRAVITY = 16.0
# Speed left after a second in the air.
AIR_DRAG = 0.4
# Seconds before a fish bites, and how long it pulls the bobber down.
WAIT = 5.0, 30.0
BITE = 1.0
# Farther than this, the line breaks.
LINE = 32.0


class Fishing(object):
    """The player's bobber, if one is cast. ``game`` is the window."""

    def __init__(self, game):
        self.game = game
        self.bobber = None

    def use(self):
        """Cast, or reel in. Return True."""
        if self.bobber is None:
            self._cast()
        else:
            self.reel()
        return True

    def _cast(self):
        game = self.game
        vector = game.get_sight_vector()
        x, y, z = game.eye_position
        self.bobber = {'pos': [x + vector[0] * 0.3, y + vector[1] * 0.3 - 0.1, z + vector[2] * 0.3],
                       'velocity': [vector[0] * THROW_SPEED, vector[1] * THROW_SPEED + 2.0, vector[2] * THROW_SPEED],
                       'state': 'flying', 'wait': 0.0, 'bite': 0.0, 'age': 0.0}
        game.sounds.play('throw', volume=0.5)

    def reel(self):
        """Take the bobber back, with a fish if one bites. Wear the rod."""
        game, bobber, self.bobber = self.game, self.bobber, None
        if bobber is None:
            return
        wear = 0
        if bobber['bite'] > 0:
            x, y, z = bobber['pos']
            # Thrown out of the water so that it lands at the player's feet in about a second.
            y += 0.6
            game.drop_stack((x, y, z), items.make_stack(items.RAW_FISH))
            px, py, pz = game.position
            flight = 0.9
            game.dropped_items[-1]['velocity'] = [(px - x) / flight * 1.3,
                                                  (py - PLAYER_FEET - y) / flight + FALL * flight / 2,
                                                  (pz - z) / flight * 1.3]
            game.gain_points(random.randint(1, 3)) if game.is_survival else None
            game.sounds.play('splash', bobber['pos'], volume=0.6)
            wear = 1
        elif bobber['state'] == 'ground':
            wear = 2
        if wear and game.is_survival:
            held = game.held_stack
            if held and held['id'] == items.FISHING_ROD:
                for _ in range(wear):
                    game._wear_held()

    def tick(self, dt):
        bobber, game = self.bobber, self.game
        if bobber is None:
            return
        held = game.held_stack
        if (not held or held['id'] != items.FISHING_ROD or not game.alive
                or math.dist(bobber['pos'], game.position) > LINE):
            self.bobber = None
            return
        bobber['age'] += dt
        world = game.model.world
        if bobber['state'] == 'flying':
            v = bobber['velocity']
            v[1] -= GRAVITY * dt
            keep = AIR_DRAG ** dt
            v[0], v[1], v[2] = v[0] * keep, v[1] * keep, v[2] * keep
            low, high = physics.body(bobber['pos'], 0.12, 0.0, 0.24)
            moved = physics.move(world, low, high, [c * dt for c in v])
            bobber['pos'] = [c + m for c, m in zip(bobber['pos'], moved)]
            cell = normalize(bobber['pos'])
            if world.get(cell) == blocks.WATER:
                bobber['state'] = 'floating'
                bobber['wait'] = random.uniform(*WAIT)
                game.sounds.play('splash', bobber['pos'], volume=0.3)
                game.splash(bobber['pos'], 0.2)
            elif any(abs(m) < abs(c * dt) - 1e-9 for m, c in zip(moved, v)):
                bobber['state'] = 'ground'
        elif bobber['state'] == 'floating':
            x, y, z = bobber['pos']
            cell = normalize((x, y, z))
            # Float near the top of the water.
            while world.get((cell[0], cell[1] + 1, cell[2])) == blocks.WATER:
                cell = cell[0], cell[1] + 1, cell[2]
            if world.get(cell) != blocks.WATER:
                bobber['state'] = 'flying'
                bobber['velocity'] = [0.0, 0.0, 0.0]
                return
            surface = cell[1] + 0.35
            dip = -0.25 if bobber['bite'] > 0 else 0.03 * math.sin(bobber['age'] * 3)
            bobber['pos'][1] += (surface + dip - y) * min(1.0, dt * 8)
            if bobber['bite'] > 0:
                bobber['bite'] -= dt
                if bobber['bite'] <= 0:
                    bobber['wait'] = random.uniform(*WAIT)
            else:
                bobber['wait'] -= dt
                if bobber['wait'] <= 0:
                    bobber['bite'] = BITE
                    game.sounds.play('splash', bobber['pos'], volume=0.5)
                    game.splash((x, cell[1] + 0.4, z), 0.4)
