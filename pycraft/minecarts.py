"""Minecarts: they roll along rails, carry the player or a chest, and fall off at the end.

A minecart's position is the middle of its bottom. On a rail it follows the
line between the rail's two ends, a diagonal on curves, and keeps its speed
when the rail turns.
"""

import math
import random

from . import blocks, items, physics, rails
from .config import CHEST_SLOTS, PLAYER_FEET, PLAYER_HALF_WIDTH, PLAYER_HEAD

HALF_WIDTH, HEIGHT = 0.49, 0.7
# Blocks per second.
TOP_SPEED = 8.0
# Lost each second: carrying someone, empty, and off the rails on the ground.
RIDDEN_DRAG, EMPTY_DRAG, GROUND_DRAG = 0.06, 0.55, 0.99
# Speed gained each second going down a slope, and on a powered rail.
SLOPE_PULL, BOOST = 5.0, 12.0
# A powered rail without power stops minecarts quickly: the part of the speed kept after a second.
BRAKE = 1e-6
# Speed of a minecart that a powered rail sends away from a wall.
START = 2.0
# Pushes from someone walking into it, from its rider and from a hit.
WALK_PUSH, RIDER_PUSH, HIT_PUSH = 2.0, 2.0, 2.0
GRAVITY = 20.0
# Height of the rider's feet over the bottom.
SEAT = 0.3
# Hits that break it, as damage taken; it heals with time.
SOLID_DAMAGE = 40

KINDS = {items.MINECART: 'minecart', items.CHEST_MINECART: 'chest', items.FURNACE_MINECART: 'furnace'}
# What else a minecart is made of, dropped when it breaks.
CARRIES = {'chest': blocks.CHEST, 'furnace': blocks.FURNACE}
# Seconds that a piece of coal keeps a furnace minecart going, the speed it keeps and how fast it gets there.
FUEL_SECONDS = 180.0
FURNACE_SPEED, FURNACE_PULL = 4.0, 8.0
FUELS = (items.COAL, items.CHARCOAL)
ITEM_OF = {kind: item_id for item_id, kind in KINDS.items()}


def body(cart):
    return physics.body(cart['pos'], HALF_WIDTH, 0.0, HEIGHT)


class Minecarts(object):
    """The minecarts of a dimension. ``game`` is the window."""

    def __init__(self, game):
        self.game = game
        self.all = []

    def state(self):
        keep = ('kind', 'yaw', 'items', 'fuel', 'push')
        return [dict({k: cart[k] for k in keep if k in cart}, pos=[round(c, 3) for c in cart['pos']],
                     velocity=[round(c, 3) for c in cart['velocity']]) for cart in self.all]

    def load(self, saved):
        for entry in saved:
            cart = self.add(entry['kind'], entry['pos'], entry.get('yaw', 0.0))
            cart['velocity'] = list(entry.get('velocity', (0.0, 0.0, 0.0)))
            for name in ('fuel', 'push'):
                if name in entry:
                    cart[name] = entry[name]
            if 'items' in entry:
                cart['items'] = [self.game._load_stack(stack) if stack else None for stack in entry['items']]

    def add(self, kind, pos, yaw=0.0):
        cart = {'kind': kind, 'pos': list(pos), 'velocity': [0.0, 0.0, 0.0], 'yaw': yaw, 'pitch': 0.0,
                'damage': 0.0, 'shake': 0.0, 'rail': None}
        if kind == 'chest':
            cart['items'] = [None] * CHEST_SLOTS
        if kind == 'furnace':
            cart['fuel'], cart['push'] = 0.0, [0.0, 0.0]
        self.all.append(cart)
        return cart

    def place(self, cell, item_id, turn):
        """Put a minecart on the rail in a cell. Return it, or None if there is no rail."""
        world = self.game.model.world
        block_id, meta = world.state(cell)
        if block_id not in rails.RAILS:
            return None
        (ax, ay, az), (bx, by, bz) = rails.path(cell, block_id, meta)
        pos = [(ax + bx) / 2, (ay + by) / 2, (az + bz) / 2]
        cart = self.add(KINDS[item_id], pos, 90.0 * (turn % 2))
        cart['rail'] = cell
        return cart

    # ------------------------------------------------------------------
    # Moving
    # ------------------------------------------------------------------

    def tick(self, dt):
        game = self.game
        for cart in list(self.all):
            cart['shake'] = max(0.0, cart['shake'] - dt)
            cart['damage'] = max(0.0, cart['damage'] - dt * 10)
            if not game.model.is_loaded(tuple(int(round(c)) for c in cart['pos'])):
                continue
            self._push_apart(cart, dt)
            speed = math.hypot(cart['velocity'][0], cart['velocity'][2])
            steps = max(1, int(math.ceil(speed * dt / 0.3)))
            for _ in range(steps):
                self._move(cart, dt / steps)
            if cart['pos'][1] < -10:
                self._drop_off(cart)
                self.all.remove(cart)
        if game.riding is not None and game.riding['kind'] != 'boat':
            x, y, z = game.riding['pos']
            game.position = (x, y + SEAT + PLAYER_FEET, z)

    def _push_apart(self, cart, dt):
        """Let whoever walks into a minecart push it along, and minecarts push each other."""
        game = self.game
        others = [(other['pos'], other['velocity'], HALF_WIDTH) for other in self.all if other is not cart]
        if game.riding is not cart:
            x, y, z = game.position
            others.append(((x, y - PLAYER_FEET, z), game.velocity, PLAYER_HALF_WIDTH))
        x, y, z = cart['pos']
        v = cart['velocity']
        for (ox, oy, oz), (ovx, _, ovz), half in others:
            dx, dz = x - ox, z - oz
            near = math.hypot(dx, dz)
            if near < HALF_WIDTH + half + 0.1 and abs(oy - y) < 1.0 and near > 1e-6:
                ax, az = dx / near, dz / near
                # It goes at least as fast as what pushes it, and a little away.
                closing = (ovx - v[0]) * ax + (ovz - v[2]) * az
                push = max(0.0, closing) + WALK_PUSH * dt
                v[0] += ax * push
                v[2] += az * push

    def _rail_under(self, cart):
        x, y, z = cart['pos']
        cell = int(round(x)), int(math.floor(y + 0.51)), int(round(z))
        return rails.find(self.game.model.world, cell)

    def _move(self, cart, dt):
        world = self.game.model.world
        cell = self._rail_under(cart)
        cart['rail'] = cell
        if cell is None:
            self._fly(cart, dt)
            return
        block_id, meta = world.state(cell)
        a, b = rails.path(cell, block_id, meta)
        length = math.hypot(b[0] - a[0], b[2] - a[2])
        way = (b[0] - a[0]) / length, (b[2] - a[2]) / length
        x, y, z = cart['pos']
        along = (x - a[0]) * way[0] + (z - a[2]) * way[1]
        vx, _, vz = cart['velocity']
        speed = vx * way[0] + vz * way[1]
        whole = math.hypot(vx, vz)
        if whole > 1e-6 and abs(speed) > 1e-6:
            # Turning keeps the speed.
            speed = math.copysign(whole, speed)
        speed = self._speed(cart, cell, block_id, meta, a, b, way, speed, dt)
        along += speed * dt
        if along < 0 or along > length:
            end, beyond = (b, along - length) if along > length else (a, -along)
            out = 1.0 if along > length else -1.0
            ahead = (int(round(end[0] + way[0] * out * 0.5)), int(round(end[1])), int(round(end[2] + way[1] * out * 0.5)))
            following = rails.find(world, (ahead[0], int(math.floor(end[1] + 0.51)), ahead[2]))
            if following is None and not physics.is_free(world, *physics.body(
                    (end[0] + way[0] * out * 0.05, end[1] + 0.05, end[2] + way[1] * out * 0.05), HALF_WIDTH * 0.5,
                    0.0, HEIGHT - 0.1)):
                # The rail ends at a wall.
                cart['pos'] = [end[0] - way[0] * out * 1e-3, end[1], end[2] - way[1] * out * 1e-3]
                cart['velocity'] = [0.0, 0.0, 0.0]
                return
            cart['pos'] = [end[0] + way[0] * out * beyond, end[1], end[2] + way[1] * out * beyond]
        else:
            rise = (b[1] - a[1]) * along / length
            cart['pos'] = [a[0] + way[0] * along, a[1] + rise, a[2] + way[1] * along]
        cart['velocity'] = [way[0] * speed, 0.0, way[1] * speed]
        if abs(speed) > 1e-3:
            cart['yaw'] = math.degrees(math.atan2(-way[1] * speed, way[0] * speed))
        else:
            # Its length stays along the rail.
            cart['yaw'] = math.degrees(math.atan2(-way[1], way[0]))
        climb = math.degrees(math.atan2(b[1] - a[1], length))
        cart['pitch'] = climb if speed >= 0 else -climb

    def _speed(self, cart, cell, block_id, meta, a, b, way, speed, dt):
        """Return the speed along a rail after a moment."""
        game = self.game
        if a[1] != b[1]:
            # Downhill is towards the lower end.
            speed += SLOPE_PULL * dt * (1 if b[1] < a[1] else -1)
        if game.riding is cart:
            vector = game.get_sight_vector()
            if any(game.strafe) and game.strafe[0] < 0:
                speed += (vector[0] * way[0] + vector[2] * way[1]) * RIDER_PUSH * dt
        if block_id == blocks.POWERED_RAIL:
            if meta & rails.ACTIVE:
                if abs(speed) > 0.05:
                    speed += math.copysign(BOOST * dt, speed)
                else:
                    # Sent away from a wall at one end.
                    world = game.model.world
                    for end, sign in ((a, 1.0), (b, -1.0)):
                        wall = (int(round(end[0] - way[0] * sign * 0.5)), cell[1],
                                int(round(end[2] - way[1] * sign * 0.5)))
                        if blocks.is_opaque(world.get(wall)):
                            speed = START * sign
            else:
                speed *= BRAKE ** dt
                if abs(speed) < 0.3:
                    speed = 0.0
        if cart.get('fuel', 0) > 0:
            speed = self._burn(cart, way, speed, dt)
        drag = RIDDEN_DRAG if game.riding is cart else EMPTY_DRAG
        speed *= (1 - drag) ** dt
        if abs(speed) < 0.02:
            speed = 0.0
        return max(-TOP_SPEED, min(TOP_SPEED, speed))

    def _burn(self, cart, way, speed, dt):
        """Let a furnace minecart push itself on, the way it was sent or the way it goes."""
        cart['fuel'] = max(0.0, cart['fuel'] - dt)
        push = cart['push'][0] * way[0] + cart['push'][1] * way[1]
        sign = math.copysign(1.0, speed) if abs(speed) > 0.1 else math.copysign(1.0, push) if abs(push) > 0.1 else 0.0
        if sign:
            # It follows the rail round the curves.
            cart['push'] = [way[0] * sign, way[1] * sign]
            if speed * sign < FURNACE_SPEED:
                speed = sign * min(FURNACE_SPEED, speed * sign + FURNACE_PULL * dt) / (1 - EMPTY_DRAG) ** dt
        if random.random() < dt * 4:
            x, y, z = cart['pos']
            self.game.puff((x, y + 1.0, z), 0.3, size=0.12, count=1, color=(90, 90, 90))
        return speed

    def refuel(self, cart, stack, position):
        """Give coal to a furnace minecart and send it away from ``position``. Return whether it took it."""
        if not stack or stack['id'] not in FUELS:
            return False
        dx, dz = cart['pos'][0] - position[0], cart['pos'][2] - position[2]
        far = math.hypot(dx, dz) or 1.0
        cart['push'] = [dx / far, dz / far]
        cart['fuel'] += FUEL_SECONDS
        return True

    def _fly(self, cart, dt):
        """Move off the rails: it falls and slides on the ground."""
        world = self.game.model.world
        v = cart['velocity']
        v[1] = max(-40.0, v[1] - GRAVITY * dt)
        moved = physics.move(world, *body(cart), [c * dt for c in v])
        if abs(moved[1]) < abs(v[1] * dt) - 1e-9:
            landed = v[1] < 0
            v[1] = 0.0
            if landed:
                keep = (1 - GROUND_DRAG) ** dt
                v[0] *= keep
                v[2] *= keep
        for axis in (0, 2):
            if abs(moved[axis]) < abs(v[axis] * dt) - 1e-9:
                v[axis] = 0.0
        cart['pos'] = [c + m for c, m in zip(cart['pos'], moved)]
        cart['pitch'] = 0.0

    # ------------------------------------------------------------------
    # The player
    # ------------------------------------------------------------------

    def aimed(self, origin, vector, reach):
        """Return the first minecart in a direction, and how far, unless a block is in the way."""
        best = None
        for cart in self.all:
            distance = physics.ray_distance(origin, vector, *body(cart))
            if distance is not None and distance < reach:
                best, reach = cart, distance
        if best is not None and self.game.model.hit_test(origin, vector, reach)[0] is not None:
            return None
        return best

    def hit(self, cart, vector):
        """Hit a minecart: it shakes, rolls a bit and breaks after a few hits."""
        game = self.game
        cart['shake'] = 0.5
        cart['velocity'][0] += vector[0] * HIT_PUSH
        cart['velocity'][2] += vector[2] * HIT_PUSH
        cart['damage'] += 10.0
        game.sounds.play('hit', cart['pos'])
        if game.is_creative or cart['damage'] > SOLID_DAMAGE:
            self.remove(cart, drop=not game.is_creative)

    def remove(self, cart, drop=True):
        game = self.game
        if game.riding is cart:
            game.leave_minecart()
        if cart in self.all:
            self.all.remove(cart)
        x, y, z = cart['pos']
        if drop:
            game.drop_stack((x, y + 0.3, z), items.make_stack(items.MINECART))
            if cart['kind'] in CARRIES:
                game.drop_stack((x, y + 0.3, z), items.make_stack(CARRIES[cart['kind']]))
        if cart['kind'] == 'chest':
            for stack in cart['items']:
                if stack:
                    game.drop_stack((x + random.uniform(-0.3, 0.3), y + 0.3, z + random.uniform(-0.3, 0.3)), stack)
        if game.active_chest and cart in game.active_chest and game.inventory_ui.open:
            game._toggle_inventory()

    def _drop_off(self, cart):
        if self.game.riding is cart:
            self.game.leave_minecart()

    def exit_place(self, cart):
        """Return a free place for the feet of someone getting out of a minecart."""
        game = self.game
        world = game.model.world
        x, y, z = cart['pos']
        yaw = math.radians(cart['yaw'])
        across = -math.sin(yaw), -math.cos(yaw)
        for dx, dz in (across, (-across[0], -across[1]), (math.cos(yaw), -math.sin(yaw)),
                       (-math.cos(yaw), math.sin(yaw)), (0.0, 0.0)):
            for dy in (0.0, 1.0):
                feet = x + dx * 1.1, math.floor(y + 0.5 + 1e-3) - 0.5 + dy, z + dz * 1.1
                low, high = physics.body((feet[0], feet[1] + PLAYER_FEET, feet[2]), PLAYER_HALF_WIDTH, PLAYER_FEET, PLAYER_HEAD)
                if physics.is_free(world, low, high):
                    return feet
        return x, y + SEAT, z
