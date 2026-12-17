"""Experience: levels, where points come from, and the orbs that carry them."""

import math
import random

from . import blocks, items, physics
from .utils import normalize

# Points come in orbs of these sizes, as few as possible.
ORB_SIZES = (2477, 1237, 617, 307, 149, 73, 37, 17, 7, 3, 1)
ORB_SECONDS = 300.0
ORB_GRAVITY = 12.0
ORB_BODY = 0.15, 0.1, 0.2
# Distance from which orbs fly to the player, and how hard.
PULL_DISTANCE, PULL = 8.0, 40.0
# How far around the body orbs are collected, and seconds between two of them.
REACH = 0.6, 0.4, 0.6
PICK_UP_DELAY = 0.1
# Most points left behind when dying.
MOST_KEPT = 100

# Fewest and most points from mining a block.
ORE_POINTS = {
    blocks.MOB_SPAWNER: (15, 43),
    blocks.COAL_ORE: (0, 2),
    blocks.DIAMOND_ORE: (3, 7),
    blocks.LAPIS_ORE: (2, 5),
    blocks.REDSTONE_ORE: (1, 5),
}

# Points for each item taken out of a furnace.
SMELTING_POINTS = {
    items.IRON_INGOT: 0.7, items.GOLD_INGOT: 1.0, items.DIAMOND: 1.0,
    items.REDSTONE: 0.7, items.LAPIS: 0.2, items.COAL: 0.1, items.CHARCOAL: 0.15,
    items.BRICK: 0.3, items.GREEN_DYE: 0.2, blocks.STONE: 0.1, blocks.GLASS: 0.1,
    items.COOKED_PORKCHOP: 0.35, items.STEAK: 0.35, items.COOKED_CHICKEN: 0.35, items.COOKED_FISH: 0.35,
}


def points_to_next(level):
    """Return the points needed to go from ``level`` to the one after."""
    if level < 16:
        return 17
    if level < 31:
        return 17 + (level - 15) * 3
    return 62 + (level - 30) * 7


def add_points(level, points, gained):
    """Return the new level and the points already in it."""
    points += gained
    while points >= points_to_next(level):
        points -= points_to_next(level)
        level += 1
    return level, points


def whole(points):
    """Round at random, so that fractions count in the long run."""
    return int(points) + (random.random() < points % 1)


def split(points):
    """Return the sizes of the orbs that carry some points."""
    sizes = []
    for size in ORB_SIZES:
        count, points = divmod(points, size)
        sizes += [size] * count
    return sizes


class Orbs(object):
    """The orbs of the world. ``game`` is the window."""

    def __init__(self, game):
        self.game = game
        self.all = []
        self.wait = 0.0

    def drop(self, position, points):
        for value in split(int(points)):
            self._add(position, value, 0.0, [random.uniform(-2, 2), random.uniform(1, 4), random.uniform(-2, 2)])

    def _add(self, position, value, age, velocity):
        self.all.append({'pos': [float(c) for c in position], 'value': value, 'age': age, 'velocity': velocity})

    def state(self):
        return [[round(c, 3) for c in orb['pos']] + [orb['value'], round(orb['age'], 1)] for orb in self.all]

    def load(self, state):
        for x, y, z, value, age in state:
            self._add((x, y, z), int(value), float(age), [0.0, 0.0, 0.0])

    def tick(self, dt):
        self.wait = max(0.0, self.wait - dt)
        low, high = self.game.body()
        for orb in list(self.all):
            if not self.game.model.is_loaded(normalize(orb['pos'])):
                continue
            orb['age'] += dt
            if self.game.alive and self.wait <= 0 and all(
                    low[a] - REACH[a] < orb['pos'][a] < high[a] + REACH[a] for a in range(3)):
                self.wait = PICK_UP_DELAY
                self.all.remove(orb)
                self.game.gain_points(orb['value'])
            elif orb['age'] > ORB_SECONDS or orb['pos'][1] < -10:
                self.all.remove(orb)
            else:
                self._move(orb, dt)

    def _move(self, orb, dt):
        velocity = orb['velocity']
        ahead = [p - c for p, c in zip(self.game.position, orb['pos'])]
        distance = math.sqrt(sum(c * c for c in ahead))
        velocity[1] -= ORB_GRAVITY * dt
        if self.game.alive and 0 < distance < PULL_DISTANCE:
            pull = (1 - distance / PULL_DISTANCE) ** 2 * PULL * dt / distance
            for axis in range(3):
                velocity[axis] += ahead[axis] * pull
        glide = 0.98 ** (dt * 20)
        velocity[:] = [v * glide for v in velocity]
        wanted = [v * dt for v in velocity]
        moved = physics.move(self.game.model.world, *physics.body(orb['pos'], *ORB_BODY), wanted)
        orb['pos'] = [c + d for c, d in zip(orb['pos'], moved)]
        for axis in (0, 2):
            if moved[axis] != wanted[axis]:
                velocity[axis] = 0.0
        if moved[1] != wanted[1]:
            if velocity[1] < 0:
                slow = 0.6 ** (dt * 20)
                velocity[0], velocity[2] = velocity[0] * slow, velocity[2] * slow
            velocity[1] *= -0.3 if abs(velocity[1]) > 1.5 else 0.0
