"""Boats: they float on water and carry the player where they look.

A boat's position is the middle of its bottom. It is slow on land, and it
breaks into planks and sticks when it crashes fast into something.
"""

import math
import random

from . import blocks, items, physics
from .config import PLAYER_FEET, PLAYER_HALF_WIDTH, PLAYER_HEAD
from .utils import normalize

HALF_WIDTH, HEIGHT = 0.7, 0.6
# Blocks per second, on water and on land.
TOP_SPEED, LAND_SPEED = 6.0, 1.0
# Speed gained each second while the rider goes forward.
ACCEL = 6.0
# Part of the speed kept after a second: on water, and on land.
WATER_KEEP, LAND_KEEP = 0.5, 0.02
GRAVITY = 20.0
# How deep it floats, and how fast it goes back to that.
DRAFT = 0.25
FLOAT_PULL = 20.0
# Speed of a crash that breaks it.
CRASH = 4.0
# Height of the rider's feet over the bottom.
SEAT = 0.15
# Hits that break it, as damage taken; it heals with time.
SOLID_DAMAGE = 40
HIT_PUSH = 2.0
# How far away a boat can be put on water.
REACH = 5.0


def body(boat):
    return physics.body(boat['pos'], HALF_WIDTH, 0.0, HEIGHT)


class Boats(object):
    """The boats of a dimension. ``game`` is the window."""

    def __init__(self, game):
        self.game = game
        self.all = []

    def state(self):
        return [{'pos': [round(c, 3) for c in boat['pos']], 'yaw': round(boat['yaw'], 1)} for boat in self.all]

    def load(self, saved):
        for entry in saved:
            self.add(entry['pos'], entry.get('yaw', 0.0))

    def add(self, pos, yaw=0.0):
        boat = {'kind': 'boat', 'pos': list(pos), 'velocity': [0.0, 0.0, 0.0], 'yaw': yaw,
                'damage': 0.0, 'shake': 0.0}
        self.all.append(boat)
        return boat

    def place(self, origin, vector, yaw):
        """Put a boat on the first water or ground in a direction. Return it, or None."""
        world = self.game.model.world
        for step in range(1, int(REACH * 10)):
            point = [o + v * step / 10.0 for o, v in zip(origin, vector)]
            cell = normalize(point)
            block_id = world.get(cell)
            if block_id == blocks.WATER:
                return self.add((point[0], self._surface(cell) - DRAFT, point[2]), yaw)
            if block_id is not None and not blocks.is_liquid(block_id) and blocks.is_solid(block_id):
                if world.get((cell[0], cell[1] + 1, cell[2])) is not None:
                    return None
                return self.add((point[0], cell[1] + 0.5, point[2]), yaw)
        return None

    def _surface(self, cell):
        """Return the height of the top of the water in a column, from a cell of water in it."""
        world = self.game.model.world
        x, y, z = cell
        while world.get((x, y + 1, z)) == blocks.WATER:
            y += 1
        return y + 0.5

    def _water_level(self, boat):
        """Return the top of the water under a boat, or None if it is not in water."""
        world = self.game.model.world
        x, y, z = boat['pos']
        best = None
        for dx in (-HALF_WIDTH * 0.8, 0.0, HALF_WIDTH * 0.8):
            for dz in (-HALF_WIDTH * 0.8, 0.0, HALF_WIDTH * 0.8):
                for dy in (0.3, -0.2):
                    cell = normalize((x + dx, y + dy, z + dz))
                    if world.get(cell) == blocks.WATER:
                        level = self._surface(cell)
                        best = level if best is None else max(best, level)
                        break
        return best

    # ------------------------------------------------------------------
    # Moving
    # ------------------------------------------------------------------

    def tick(self, dt):
        game = self.game
        for boat in list(self.all):
            boat['shake'] = max(0.0, boat['shake'] - dt)
            boat['damage'] = max(0.0, boat['damage'] - dt * 10)
            if not game.model.is_loaded(tuple(int(round(c)) for c in boat['pos'])):
                continue
            self._move(boat, dt)
            if boat in self.all and boat['pos'][1] < -10:
                self.remove(boat, drop=False)
        boat = game.riding
        if boat is not None and boat['kind'] == 'boat':
            x, y, z = boat['pos']
            game.position = (x, y + SEAT + PLAYER_FEET, z)

    def _move(self, boat, dt):
        game, world = self.game, self.game.model.world
        v = boat['velocity']
        level = self._water_level(boat)
        floating = level is not None
        if floating:
            # Bob up to the surface, without bouncing.
            v[1] += ((level - DRAFT) - boat['pos'][1]) * FLOAT_PULL * dt
            v[1] *= 0.02 ** dt
        else:
            v[1] = max(-40.0, v[1] - GRAVITY * dt)
        if game.riding is boat and game.strafe[0] < 0:
            vector = game.get_sight_vector()
            flat = math.hypot(vector[0], vector[2]) or 1.0
            v[0] += vector[0] / flat * ACCEL * dt
            v[2] += vector[2] / flat * ACCEL * dt
        keep = (WATER_KEEP if floating else LAND_KEEP) ** dt
        v[0] *= keep
        v[2] *= keep
        speed = math.hypot(v[0], v[2])
        top = TOP_SPEED if floating else LAND_SPEED
        if speed > top:
            v[0], v[2] = v[0] * top / speed, v[2] * top / speed
            speed = top
        wanted = [c * dt for c in v]
        moved = physics.move(world, *body(boat), wanted)
        boat['pos'] = [c + m for c, m in zip(boat['pos'], moved)]
        if abs(moved[1]) < abs(wanted[1]) - 1e-9:
            v[1] = 0.0
        if any(abs(moved[a]) < abs(wanted[a]) - 1e-9 for a in (0, 2)):
            if speed > CRASH:
                self.crash(boat)
                return
            for axis in (0, 2):
                if abs(moved[axis]) < abs(wanted[axis]) - 1e-9:
                    v[axis] = 0.0
        if speed > 0.3:
            # It turns to where it goes.
            heading = math.degrees(math.atan2(-v[2], v[0]))
            turn = (heading - boat['yaw'] + 180) % 360 - 180
            boat['yaw'] += turn * min(1.0, dt * 6)

    def crash(self, boat):
        """Break a boat that hit something too fast."""
        game = self.game
        x, y, z = boat['pos']
        self.remove(boat, drop=False)
        game.sounds.play('break_wood', boat['pos'])
        for item_id, count in ((blocks.OAK_PLANKS, 3), (items.STICK, 2)):
            for _ in range(count):
                game.drop_stack((x + random.uniform(-0.4, 0.4), y + 0.4, z + random.uniform(-0.4, 0.4)),
                                items.make_stack(item_id))

    # ------------------------------------------------------------------
    # The player
    # ------------------------------------------------------------------

    def aimed(self, origin, vector, reach):
        """Return the first boat in a direction, unless a block is in the way."""
        best = None
        for boat in self.all:
            distance = physics.ray_distance(origin, vector, *body(boat))
            if distance is not None and distance < reach:
                best, reach = boat, distance
        if best is not None and self.game.model.hit_test(origin, vector, reach)[0] is not None:
            return None
        return best

    def hit(self, boat, vector):
        """Hit a boat: it shakes, moves a bit and breaks after a few hits."""
        game = self.game
        boat['shake'] = 0.5
        boat['velocity'][0] += vector[0] * HIT_PUSH
        boat['velocity'][2] += vector[2] * HIT_PUSH
        boat['damage'] += 10.0
        game.sounds.play('hit', boat['pos'])
        if game.is_creative or boat['damage'] > SOLID_DAMAGE:
            self.remove(boat, drop=not game.is_creative)

    def exit_place(self, boat):
        """Return where the feet of someone getting out of a boat go: on the shore if there is one."""
        world = self.game.model.world
        x, y, z = boat['pos']
        feet = math.floor(y + 0.5) + 0.5
        spots = []
        for i in range(8):
            angle = math.radians(boat['yaw'] + 90 + i * 45)
            for dy in (0.0, 1.0):
                spot = x + math.cos(angle) * 1.3, feet + dy, z - math.sin(angle) * 1.3
                low, high = physics.body((spot[0], spot[1] + PLAYER_FEET, spot[2]), PLAYER_HALF_WIDTH,
                                         PLAYER_FEET, PLAYER_HEAD)
                if physics.is_free(world, low, high):
                    ground = world.get(normalize((spot[0], spot[1] - 0.5, spot[2])))
                    spots.append((not (ground is not None and blocks.is_solid(ground)), i, spot))
        return min(spots)[2] if spots else (x, feet + 1.0, z)

    def remove(self, boat, drop=True):
        game = self.game
        if game.riding is boat:
            game.leave_minecart()
        if boat in self.all:
            self.all.remove(boat)
        if drop:
            x, y, z = boat['pos']
            game.drop_stack((x, y + 0.3, z), items.make_stack(items.BOAT))
