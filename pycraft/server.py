"""The world shared by several players, without a window.

It runs on its own: for a dedicated server, or started by the game of the player who opens their world to
others. Players send what they change; the server checks it, moves the world, and tells everyone.
"""

import hmac
import math
import os
import secrets
import selectors
import signal
import socket
import sys
import threading
import time

from . import blocks, items, physics, protocol, storage
from .config import (DAY_LENGTH_SECONDS, END, INVENTORY_SLOTS, MODE_CREATIVE, NETHER, OVERWORLD, PLAYER_FEET,
                     PLAYER_HALF_WIDTH, PLAYER_HEAD, WORLD_HEIGHT)
from .farming import Farming
from .fire import Fire
from .fluids import Fluids
from .leaves import Leaves
from .model import Model
from .music import NOTE_POWERED, disc_in
from .pistons import Pistons
from .protocol import CONTAINERS, Closed
from .redstone import Redstone
from .simulation import Simulation
from .terrain import set_seed
from .utils import daylight

TICKS = 20
SAVE_SECONDS = 60.0
# Seconds to say hello, and without a word before a player is gone.
HELLO_SECONDS, SILENCE_SECONDS = 10.0, 30.0
PING_SECONDS = 5.0
# Connections that have not said who they are yet.
MOST_WAITING = 16
# Bytes that may wait for a player with a slow network.
MOST_QUEUED = 8 * 1024 * 1024
# Chunks around each player where the world moves, and seconds per tick to load them.
RADIUS = 5
CHUNK_BUDGET = 0.02
# Messages of the chat at once, and per second.
CHAT_BURST, CHAT_RATE = 5.0, 1.0
# Only the game itself makes these.
FORBIDDEN = frozenset((blocks.NETHER_PORTAL, blocks.END_PORTAL))
# Blocks whose shape is only known for some states, as (what to look at, how many there are).
STATES = {blocks.REDSTONE_WIRE: (255, 16)}
STATES.update((kind, (255, 5)) for kind in (blocks.TORCH, blocks.REDSTONE_TORCH, blocks.REDSTONE_TORCH_OFF))
STATES.update((kind, (7, 6)) for kind in (blocks.PISTON, blocks.STICKY_PISTON, blocks.PISTON_HEAD))
# What is kept of a player.
OWN = ('position', 'rotation', 'inventory', 'armor', 'selected_slot', 'flying')
# As far as anyone can go.
FAR = 3e7


class Quiet(object):
    """Stands for the sounds, which nobody hears here."""

    def play(self, *args, **kwargs):
        pass

    block = play


class Nobody(object):
    """Stands for what this server doesn't have yet: mobs and minecarts."""

    def __init__(self, game):
        self.game, self.all = game, []

    def light_level(self, cell):
        light = self.game.model.light
        return max(light.block_at(cell), light.sky_at(cell) - 11 * (1 - daylight(self.game.time_of_day)))


class ClearSky(object):
    @staticmethod
    def rains_at(cell):
        return False


class NoPortals(object):
    @staticmethod
    def light(cell):
        return False

    @staticmethod
    def wake(cells):
        pass


class CarefulRedstone(Redstone):
    """Redstone that leaves alone what would throw things or explode."""

    def _update(self, cell, seen):
        kind, meta = self.world.state(cell)
        if kind in (blocks.TNT, blocks.DISPENSER):
            return
        if kind == blocks.NOTE_BLOCK:
            # The players hear it when they see it change.
            if self.is_powered(cell) != bool(meta & NOTE_POWERED):
                self.game.model.set_meta(cell, meta ^ NOTE_POWERED)
            return
        super(CarefulRedstone, self)._update(cell, seen)


class Player(object):
    def __init__(self, conn, address):
        self.conn, self.address = conn, address
        self.nonce = secrets.token_hex(16)
        self.name = self.number = None
        self.since = self.heard = time.monotonic()
        self.position, self.rotation = (0.0, 0.0, 0.0), (0.0, 0.0)
        # What the others see: crouching, punches so far, what is held and the armor.
        self.look = {'c': False, 's': 0, 'h': None, 'a': [None] * 4}
        self.moved = False
        # What is kept for the next time they come.
        self.kept = {}
        # Cells to tell only this player about, because what they did was not accepted.
        self.wrong = set()
        self.chats, self.chatted = CHAT_BURST, self.since
        # What may wait to be sent: more just after joining, for the whole world.
        self.allowance = MOST_QUEUED

    def seen(self):
        return dict(self.look, n=self.number, p=[round(c, 3) for c in self.position],
                    r=[round(c, 2) for c in self.rotation])

    def body(self):
        return physics.body(self.position, PLAYER_HALF_WIDTH, PLAYER_FEET, PLAYER_HEAD)


def _numbers(values, count):
    """Return some numbers sent by a player, or raise ValueError."""
    if not isinstance(values, list) or len(values) != count:
        raise ValueError('bad numbers')
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or abs(v) > FAR
           for v in values):
        raise ValueError('bad numbers')
    return tuple(float(v) for v in values)


def _cell(values):
    if not isinstance(values, list) or len(values) != 3 or any(type(v) is not int or abs(v) > FAR for v in values):
        raise ValueError('bad cell')
    return tuple(values)


def _stack(entry):
    """Return a stack sent by a player, only if the game knows what it is, or None."""
    if entry is None:
        return None
    if type(entry['id']) is not int or (entry['id'] not in blocks.BLOCKS and entry['id'] not in items.ITEMS):
        raise ValueError('unknown item')
    kind = items.make_stack(entry['id'])['kind']
    stack = Simulation._load_stack(dict(entry, kind=kind, count=max(1, min(64, int(entry.get('count', 1))))))
    if 'durability' in stack:
        stack['durability'] = max(1, min(items.max_durability(stack), stack['durability']))
    return stack


class WorldServer(Simulation):
    """A world and the players in it."""

    is_survival, is_creative = False, True

    def __init__(self, world_id, name=None, seed=None, port=protocol.PORT, password='',
                 max_players=protocol.MAX_PLAYERS, host='', log=print, owner_name='', lan=False):
        self.log = log
        # Tells the network that this world is open, if it should.
        self.crier, self.lan_timer = None, 0.0
        if lan:
            self.crier = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.crier.setblocking(False)
        # Who opened this world, if someone did.
        self.owner_name = owner_name.lower()
        self.password, self.max_players = password, max_players
        self.world_id = world_id
        saved = storage.load_world(world_id)
        storage.back_up(world_id)
        self.saved = saved or {}
        self.name = self.saved.get('name') or name or world_id
        # How the network hears of it, and what tells it from others.
        self.title, self.id = '%s - %s' % (owner_name, self.name), secrets.token_hex(8)
        self.seed = int(self.saved.get('seed', storage.parse_seed('') if seed is None else seed))
        set_seed(self.seed)
        # The player of this world when it is not shared.
        self.owner = self.saved.get('player') or {'mode': MODE_CREATIVE}
        self.visitors = self.saved.get('players') or {}
        self.time_of_day = float(self.owner.get('time_of_day', 0.25)) % 1.0
        self._open(saved)
        self.players, self.count = [], 0
        self.unsaved = saved is None
        self.save_timer, self.ping_timer = 0.0, 0.0
        self.stopping = threading.Event()
        # How long the last ticks took, in seconds.
        self.tick_times = []
        self.selector = selectors.DefaultSelector()
        self.listener = socket.create_server((host, port))
        self.listener.setblocking(False)
        self.port = self.listener.getsockname()[1]
        self.selector.register(self.listener, selectors.EVENT_READ, None)

    def _open(self, saved):
        version, kept = self._terrain_version(OVERWORLD, saved)
        self.model = model = Model(None, deltas=saved['deltas'] if saved else None, generator=version, kept=kept)
        self.sounds = Quiet()
        self.mobs, self.minecarts = Nobody(self), Nobody(self)
        self.dropped_items, self.falling_blocks = [], []
        self.weather, self.portals = ClearSky(), NoPortals()
        # Each game keeps its own player out of what pistons push.
        self.riding = True
        self.fluids, self.fire = Fluids(self), Fire(self)
        self.farming, self.leaves = Farming(self), Leaves(self)
        self.redstone, self.pistons = CarefulRedstone(self), Pistons(self)
        if saved:
            model.dragon = saved.get('dragon')
            for name in ('furnaces', 'stands', 'signs', 'chests'):
                setattr(model, name, saved.get(name, {}))
            self.fire.load(saved['deltas'])
            self.fluids.load(saved.get('fluids', []))
            self.redstone.load(saved.get('redstone', []))
        # Cells changed since the players were last told.
        self.changed = set()
        # The ones among them that a player placed or broke, which the others see and hear.
        self.made = set()
        model.on_change = lambda cell, value: self.changed.add(cell)
        self.spawn = self._spawn_point()

    # ------------------------------------------------------------------
    # What the simulation asks
    # ------------------------------------------------------------------

    @property
    def joined(self):
        return [player for player in self.players if player.name is not None]

    def bodies(self):
        return [player.body() for player in self.joined]

    def places(self):
        return [player.position for player in self.joined]

    def remove_block(self, position, harvest, tool=None):
        if self._holds(position):
            # What is inside would be lost.
            return
        super(WorldServer, self).remove_block(position, harvest, tool)

    def _holds(self, cell):
        """Return whether a block has something inside."""
        kind, meta = self.model.world.state(cell)
        return kind in CONTAINERS and bool(
            disc_in(meta) is not None if kind == blocks.JUKEBOX else self.model.contents(cell))

    def drop_stack(self, position, stack):
        """Nothing lies on the ground yet."""

    def ignite(self, cell, fuse=None):
        """Nothing explodes yet."""

    def sound_door(self, position):
        pass

    def _teleport_egg(self, cell):
        return False

    @property
    def jukeboxes(self):
        return self

    def eject(self, cell):
        """Jukeboxes with a disc are never removed."""

    # ------------------------------------------------------------------
    # Running
    # ------------------------------------------------------------------

    def run(self):
        """Serve until asked to stop, and save."""
        last = following = time.monotonic()
        try:
            while not self.stopping.is_set():
                self.wait(max(0.0, following - time.monotonic()))
                now = time.monotonic()
                if now >= following:
                    start = time.perf_counter()
                    self.tick(min(0.2, now - last))
                    self.tick_times = (self.tick_times + [time.perf_counter() - start])[-1200:]
                    last = now
                    following = max(following + 1.0 / TICKS, now)
        finally:
            self.close()

    def wait(self, seconds):
        """Attend the network for a while."""
        for key, _ in self.selector.select(seconds):
            if key.data is None:
                self._accept()
            else:
                self._read(key.data)

    def tick(self, dt):
        now = time.monotonic()
        self.time_of_day = (self.time_of_day + dt / DAY_LENGTH_SECONDS) % 1.0
        self._load_chunks()
        self._tick_falling(dt)
        self.fluids.tick(dt)
        self.redstone.tick(dt)
        self.fire.tick(dt)
        self.farming.tick(dt)
        self.leaves.tick(dt)
        self._tell()
        self.ping_timer += dt
        if self.ping_timer >= PING_SECONDS:
            self.ping_timer = 0.0
            self.broadcast('time', time=self.time_of_day)
        for player in list(self.players):
            if player.name is None and now - player.since > HELLO_SECONDS:
                self.drop(player, 'Took too long to say hello')
            elif now - player.heard > SILENCE_SECONDS:
                self.drop(player, 'Timed out')
            else:
                self._flush(player)
        self.lan_timer -= dt
        if self.crier is not None and self.lan_timer <= 0:
            self.lan_timer = protocol.LAN_SECONDS
            self._announce()
        self.save_timer += dt
        if self.save_timer >= SAVE_SECONDS:
            self.save_timer = 0.0
            if self.unsaved:
                self.save()

    def _announce(self):
        """Say to the network that this world is open."""
        data = protocol.pack('lan', name=self.title, port=self.port, id=self.id)
        for way in protocol.LAN_WAYS:
            try:
                self.crier.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, way)
                self.crier.sendto(data, (protocol.LAN_GROUP, protocol.LAN_PORT))
            except OSError:
                # Without a network, nobody would hear.
                pass

    def _load_chunks(self):
        """Keep the land around every player loaded, the nearest first, and forget the rest."""
        centers = {(int(round(x)) >> 4, int(round(z)) >> 4) for x, _, z in self.places()}
        loaded = self.model.world.chunks
        wanted = {}
        for cx, cz in centers:
            for dx in range(-RADIUS, RADIUS + 1):
                for dz in range(-RADIUS, RADIUS + 1):
                    key = cx + dx, cz + dz
                    if key not in loaded:
                        wanted[key] = min(wanted.get(key, 999), dx * dx + dz * dz)
        for key in [key for key in loaded if all(
                max(abs(key[0] - cx), abs(key[1] - cz)) > RADIUS + 2 for cx, cz in centers)]:
            self.model.world.discard(key)
        start = time.perf_counter()
        for key in sorted(wanted, key=wanted.get):
            self.model.load_chunk(key)
            if time.perf_counter() - start > CHUNK_BUDGET:
                break

    def _tell(self):
        """Send what changed in this tick."""
        changed, self.changed = self.changed, set()
        made, self.made = self.made, set()
        self.unsaved = self.unsaved or bool(changed)
        moved = [player for player in self.joined if player.moved]
        if changed:
            self.broadcast('blocks', cells=self._values(changed), made=[list(cell) for cell in made & changed])
        if moved:
            everyone = protocol.pack('players', players=[player.seen() for player in moved])
            for player in self.joined:
                if moved != [player]:
                    player.conn.send_raw(everyone)
        for player in self.joined:
            player.moved = False
            if player.wrong - changed:
                player.conn.send('blocks', cells=self._values(player.wrong - changed))
            player.wrong.clear()

    def _values(self, cells):
        found = []
        for cell in cells:
            value = self.model.deltas.get(cell)
            if value is None:
                kind, meta = self.model.world.state(cell)
                value = kind | meta << 8
            found.append(list(cell) + [value])
        return found

    def broadcast(self, kind, **message):
        data = protocol.pack(kind, **message)
        for player in self.joined:
            player.conn.send_raw(data)

    # ------------------------------------------------------------------
    # Connections
    # ------------------------------------------------------------------

    def _accept(self):
        try:
            sock, address = self.listener.accept()
        except OSError:
            return
        if len(self.players) - len(self.joined) >= MOST_WAITING:
            sock.close()
            return
        player = Player(protocol.Connection(sock, protocol.FROM_PLAYER), address[0])
        self.players.append(player)
        self.selector.register(sock, selectors.EVENT_READ, player)
        player.conn.send('challenge', protocol=protocol.PROTOCOL, nonce=player.nonce,
                         password=bool(self.password), name=self.name, players=len(self.joined), most=self.max_players)
        self._flush(player)

    def _read(self, player):
        try:
            messages = player.conn.receive()
        except Closed as exc:
            self.drop(player, str(exc))
            return
        for message in messages:
            if player not in self.players:
                return
            player.heard = time.monotonic()
            try:
                if player.name is None:
                    self._hello(player, message)
                else:
                    action = self.ACTIONS.get(message['t'])
                    if action is None:
                        raise ValueError('unknown message')
                    action(self, player, message)
            except (ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
                self.drop(player, 'Bad message: %s' % exc)

    def _flush(self, player):
        try:
            player.conn.flush()
        except Closed as exc:
            self.drop(player, str(exc))
            return
        waiting = len(player.conn.outgoing)
        if waiting > player.allowance:
            self.drop(player, 'The connection is too slow')
        else:
            player.allowance = max(MOST_QUEUED, min(player.allowance, waiting + MOST_QUEUED))

    def drop(self, player, reason):
        """Say goodbye to a player."""
        if player not in self.players:
            return
        self.players.remove(player)
        try:
            player.conn.send('refuse', reason=reason)
            player.conn.flush()
        except Closed:
            pass
        self.selector.unregister(player.conn.sock)
        player.conn.close()
        if player.name is not None:
            self._keep(player)
            self.broadcast('leave', n=player.number, name=player.name)
            self.log('%s left: %s' % (player.name, reason))

    def _hello(self, player, message):
        if message['t'] != 'hello':
            raise ValueError('expected a hello')
        if message.get('protocol') != protocol.PROTOCOL:
            return self.drop(player, 'The server has another version of PyCraft')
        name, proof = message.get('name'), message.get('proof')
        if self.password and not (isinstance(proof, str) and proof.isascii() and hmac.compare_digest(
                proof, protocol.proof(self.password, player.nonce))):
            return self.drop(player, protocol.WRONG_PASSWORD)
        if not isinstance(name, str) or not protocol.NAME.fullmatch(name):
            return self.drop(player, 'Names have up to 16 letters, numbers or _')
        others = self.joined
        if any(other.name.lower() == name.lower() for other in others):
            return self.drop(player, 'Someone called %s is already playing' % name)
        if len(others) >= self.max_players:
            return self.drop(player, 'The server is full')
        self.count += 1
        player.name, player.number = name, self.count
        player.kept = self._known(name)
        player.position = tuple(float(c) for c in player.kept.get('position') or self.spawn)
        player.rotation = tuple(float(c) for c in player.kept.get('rotation') or (0, 0))
        model = self.model
        world = protocol.pack(
            'welcome', name=self.name, seed=self.seed, generator=model.generator,
            kept={str(version): sorted(chunks) for version, chunks in model.kept.items()},
            deltas=[list(cell) + [value] for cell, value in model.deltas.items()],
            signs=[[list(cell), lines] for cell, lines in model.signs.items()],
            time=self.time_of_day, n=player.number, you=dict(player.kept, position=player.position),
            players=[dict(other.seen(), name=other.name) for other in others])
        player.allowance = MOST_QUEUED + len(world)
        player.conn.send_raw(world)
        # The others hear of them, and they of what changes from now on.
        for other in others:
            other.conn.send('join', name=name, **player.seen())
        player.moved = True
        self.log('%s joined from %s' % (name, player.address))

    # ------------------------------------------------------------------
    # What players do
    # ------------------------------------------------------------------

    def _move(self, player, message):
        position, rotation = _numbers(message['p'], 3), _numbers(message['r'], 2)
        if not -64 <= position[1] <= 4096:
            raise ValueError('out of the world')
        held, armor = message.get('h'), message['a']
        if held is not None:
            held = _stack(held)
            held = {'id': held['id'], 'kind': held['kind']}
        if not isinstance(armor, list) or len(armor) != 4 or any(
                piece is not None and piece not in items.ITEMS for piece in armor):
            raise ValueError('bad armor')
        player.position, player.rotation = position, rotation
        player.look = {'c': bool(message.get('c')), 's': int(message.get('s', 0)) & 0xffff, 'h': held, 'a': armor}
        player.moved = True

    def _within_reach(self, player, cell):
        return 0 <= cell[1] < WORLD_HEIGHT and math.dist(player.position, cell) <= protocol.REACH

    def _edit(self, player, message):
        cells = message['cells']
        if not isinstance(cells, list) or len(cells) > protocol.MOST_CELLS:
            raise ValueError('too many cells')
        for entry in cells:
            if not isinstance(entry, list) or len(entry) != 4:
                raise ValueError('bad cell')
            cell, value = _cell(entry[:3]), entry[3]
            if type(value) is not int or not 0 <= value < 1 << 16:
                raise ValueError('bad block')
            if not self._change(player, cell, value & 255, value >> 8):
                player.wrong.add(cell)

    def _change(self, player, cell, block_id, meta):
        """Do what a player asks to a cell. Return whether it ended as they wanted."""
        world = self.model.world
        if self.model.is_loaded(cell) and world.state(cell) == (block_id, meta):
            return True
        if not self._within_reach(player, cell) or block_id not in blocks.BLOCKS or block_id in FORBIDDEN:
            return False
        mask, most = STATES.get(block_id, (0, 1))
        if meta & mask >= most:
            return False
        self.model.load_chunk((cell[0] >> 4, cell[2] >> 4))
        old = world.get(cell) or blocks.AIR
        if old == block_id:
            if old == blocks.JUKEBOX:
                # Its state is the disc inside.
                return False
            self.model.set_meta(cell, meta)
            return True
        loose = not old or old in blocks.REPLACEABLE or blocks.is_liquid(old)
        if not loose and self._holds(cell):
            player.conn.send('chat', name='', text='That still has something inside')
            return False
        if not loose and not blocks.is_breakable(old):
            return False
        if not block_id:
            self.remove_block(cell, harvest=False)
            self.made.add(cell)
            return True
        if block_id == blocks.FIRE:
            return loose and self.fire.light(cell)
        others = [other.body() for other in self.joined if other is not player]
        if self._hits(others, [(cell, block_id, meta)]):
            return False
        self.model.add_block(cell, block_id, meta)
        self.made.add(cell)
        return True

    def _use(self, player, message):
        cell = _cell(message['cell'])
        if self._within_reach(player, cell) and self.model.is_loaded(cell):
            self.redstone.use(cell)

    def _sign(self, player, message):
        cell, lines = _cell(message['cell']), message['lines']
        if not isinstance(lines, list) or len(lines) != 4:
            raise ValueError('bad sign')
        if self._within_reach(player, cell) and self.model.world.get(cell) in (blocks.SIGN, blocks.WALL_SIGN):
            self.model.signs[cell] = [protocol.printable(line, protocol.SIGN_LENGTH) for line in lines]
            self.unsaved = True
            # The sign itself goes first: a new block starts without text.
            self._tell()
            self.broadcast('sign', cell=cell, lines=self.model.signs[cell])

    def _chat(self, player, message):
        now = time.monotonic()
        player.chats = min(CHAT_BURST, player.chats + (now - player.chatted) * CHAT_RATE)
        player.chatted = now
        text = protocol.printable(message['text'], protocol.CHAT_LENGTH).strip()
        if text and player.chats >= 1:
            player.chats -= 1
            self.log('<%s> %s' % (player.name, text))
            self.broadcast('chat', name=player.name, text=text)

    def _state(self, player, message):
        """Note what a player carries, for the next time they come."""
        carried, armor, slot = message['inventory'], message['armor'], message.get('selected_slot')
        if not isinstance(carried, list) or len(carried) > INVENTORY_SLOTS or not isinstance(
                armor, list) or len(armor) != 4:
            raise ValueError('bad inventory')
        player.kept = {
            'inventory': [_stack(stack) for stack in carried],
            'armor': [_stack(stack) for stack in armor],
            'selected_slot': slot if type(slot) is int and 0 <= slot < 9 else 0,
            'flying': bool(message.get('flying')),
        }
        self.unsaved = True

    def _pong(self, player, message):
        pass

    ACTIONS = {'move': _move, 'edit': _edit, 'use': _use, 'sign': _sign, 'chat': _chat, 'state': _state,
               'ping': _pong}

    # ------------------------------------------------------------------
    # Saving
    # ------------------------------------------------------------------

    def _known(self, name):
        """Return what is kept of a player, whatever the case of their name."""
        found = next((kept for known, kept in self.visitors.items() if known.lower() == name.lower()), None)
        if name.lower() == self.owner_name and (found is None or self.owner.get('mode') == MODE_CREATIVE):
            # As they were playing alone.
            found = {key: self.owner[key] for key in OWN if key in self.owner}
        return found or {}

    def _keep(self, player):
        if player.name.lower() == self.owner_name and self.owner.get('mode') == MODE_CREATIVE:
            # They go on from here alone. In survival, they would come out with things of creative.
            self.owner.update(player.kept, position=list(player.position), rotation=list(player.rotation))
            self.unsaved = True
            return
        for name in [name for name in self.visitors if name.lower() == player.name.lower()]:
            del self.visitors[name]
        self.visitors[player.name] = dict(
            player.kept, position=list(player.position), rotation=list(player.rotation))
        self.unsaved = True

    def save(self):
        """Save the world, with everything in it that this server doesn't touch as it was."""
        self._settle()
        for player in self.joined:
            self._keep(player)
        model = self.model
        here = dict(self.saved, generator=model.generator,
                    kept={str(version): sorted(chunks) for version, chunks in model.kept.items()},
                    deltas=model.deltas, furnaces=model.furnaces, stands=model.stands, signs=model.signs,
                    chests=model.chests, fluids=self.fluids.state(), redstone=self.redstone.state())
        dimensions = {OVERWORLD: here}
        dimensions.update((other, self.saved[other]) for other in (NETHER, END) if other in self.saved)
        try:
            storage.save_world(self.world_id, self.name, self.seed,
                               dict(self.owner, time_of_day=self.time_of_day), dimensions, self.visitors)
        except Exception as exc:
            # Keep playing, but never hide a failed save.
            self.log('Could not save the world: %s' % exc)
            self.broadcast('chat', name='', text=protocol.printable('Could not save the world: %s' % exc, 200))
            return False
        self.unsaved = False
        return True

    def close(self):
        for player in list(self.players):
            self.drop(player, 'The server closed')
        self.save()
        self.selector.close()
        self.listener.close()
        if self.crier is not None:
            self.crier.close()


def serve(args):
    """Run a server from the command line. Return the exit code."""

    def log(text):
        try:
            print(time.strftime('%H:%M:%S ') + text, flush=True)
        except OSError:
            # Nobody listens anymore, such as when the game that started this one crashed. Saving comes first.
            sys.stdout = open(os.devnull, 'w')

    try:
        server = WorldServer(args.world, seed=args.seed, port=args.port,
                             password=args.password or os.environ.get('PYCRAFT_PASSWORD', ''),
                             max_players=args.max_players, log=log, owner_name=args.owner, lan=args.hosted)
    except (OSError, ValueError, OverflowError) as exc:
        # The game that started this server reads these lines.
        print('ERROR %s' % exc, flush=True)
        return 1
    stop = lambda *_: server.stopping.set()
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    if args.hosted:
        def watch():
            # The game closes this pipe when it ends, however it does.
            sys.stdin.buffer.read()
            stop()
        threading.Thread(target=watch, daemon=True).start()
    print('READY %d' % server.port, flush=True)
    log('Playing %s for up to %d players' % (server.name, server.max_players))
    server.run()
    log('Saved' if not server.unsaved else 'NOT SAVED')
    return 1 if server.unsaved else 0
