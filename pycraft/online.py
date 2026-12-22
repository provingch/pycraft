"""Playing in a world that a server keeps: what others do is shown here, and what the player does is told there.

The player's own changes are seen at once, and the server has the last word: it says again what a cell holds when
it doesn't accept a change. Nothing else in the world moves here by itself.
"""

import math
import time

from . import blocks, items, minecarts, music, potions, protocol
from .client import own_address
from .config import WORLD_HEIGHT
from .protocol import CONTAINERS
from .redstone import OPENING

# Seconds between the times the player tells where they are, a sign of life, and what they carry.
MOVE_SECONDS, PING_SECONDS, STATE_SECONDS = 0.05, 5.0, 30.0
# How long ago the others are drawn, to always have a place before and after: a bit more than two ticks of the server.
DRAW_BEHIND = 0.12
# Moving further than this between two places is a jump: it isn't drawn on the way.
JUMP = 8.0
# Lines of the chat kept.
MOST_LINES = 100

SWITCHES = (blocks.LEVER, blocks.STONE_BUTTON, blocks.REPEATER)
# What can't be used yet where several play.
UNSHARED_BLOCKS = CONTAINERS | {blocks.ENCHANTING_TABLE, blocks.RED_BED, blocks.END_PORTAL_FRAME, blocks.DRAGON_EGG}
UNSHARED_ITEMS = frozenset((items.BOAT, items.FISHING_ROD, items.SNOWBALL, items.EGG, items.ENDER_PEARL,
                            items.EYE_OF_ENDER, items.BOW)) | frozenset(minecarts.KINDS)
NOT_YET = 'That can not be used yet with other players'


class Other(object):
    """Someone else in the world."""

    def __init__(self, name, seen):
        self.name = name
        # Where they were lately, as (when, position, rotation).
        self.track = []
        self.position, self.rotation = (0.0, 0.0, 0.0), (0.0, 0.0)
        self.body_yaw, self.body_turned = None, 0.0
        self.crouch = self.swing = self.bob_phase = self.bob_amount = 0.0
        self.punches = seen['s']
        self.note(seen)

    def note(self, seen):
        """Take what the server says of them."""
        position, rotation = tuple(float(c) for c in seen['p']), tuple(float(c) for c in seen['r'])
        if len(position) != 3 or len(rotation) != 2:
            raise ValueError('bad place')
        self.track = (self.track + [(time.perf_counter(), position, rotation)])[-20:]
        self.crouching = bool(seen['c'])
        if seen['s'] != self.punches:
            self.punches, self.swing = seen['s'], 1.0
        held = seen['h']
        self.held = items.make_stack(held['id'], kind=held['kind']) if held and (
            held['id'] in blocks.BLOCKS or held['id'] in items.ITEMS) else None
        self.armor = [items.make_stack(piece) if piece in items.ITEMS else None for piece in seen['a']]

    def move(self, dt):
        """Go on to where they were a moment ago. Return whether they take a step now."""
        when = time.perf_counter() - DRAW_BEHIND
        while len(self.track) > 1 and self.track[1][0] <= when:
            self.track.pop(0)
        start, before, turned = self.track[0]
        position, rotation = before, turned
        if len(self.track) > 1 and when > start:
            end, after, turning = self.track[1]
            # They may have stood still for long: then they left just before the news.
            start = max(start, end - 2 * MOVE_SECONDS)
            along = min(1.0, max(0.0, (when - start) / max(1e-6, end - start)))
            if math.dist(before, after) > JUMP:
                along = 1.0
            position = tuple(a + (b - a) * along for a, b in zip(before, after))
            rotation = (turned[0] + ((turning[0] - turned[0] + 180) % 360 - 180) * along,
                        turned[1] + (turning[1] - turned[1]) * along)
        walked = math.hypot(position[0] - self.position[0], position[2] - self.position[2])
        self.position, self.rotation = position, rotation
        self.swing = max(0.0, self.swing - dt * 4)
        self.crouch += (self.crouching - self.crouch) * min(1.0, dt * 12)
        self.bob_amount += (min(1.0, walked / max(dt, 1e-6) / 4.0) - self.bob_amount) * min(1.0, dt * 8)
        steps = int(self.bob_phase / math.pi)
        self.bob_phase += min(walked, 5.0 * dt) * 0.6 * math.pi
        return int(self.bob_phase / math.pi) != steps and not self.crouching


class Online(object):
    """The world of a server, seen from ``game``, the window. ``server`` is its process, if this game started it."""

    def __init__(self, game, client, server=None):
        self.game, self.client, self.server = game, client, server
        welcome = client.welcome
        # Where the others can find the server.
        self.address = own_address() or 'this computer' if server is not None else None
        self.others = {seen['n']: Other(protocol.printable(seen['name'], 16), seen) for seen in welcome['players']}
        # The chat: (when, who or '' for the game, text).
        self.lines = []
        # Cells changed here that the server doesn't know of, in order.
        self.changed = {}
        self.punches, self.swing = 0, 0.0
        self.told = self.carried = None
        self.move_timer = self.ping_timer = self.state_timer = 0.0
        game.model.on_change = self._change
        if server is not None:
            self.say('', 'Local game hosted on %s:%d' % (self.address, client.port))
        # Portals are not shared yet: fire in their frames is only fire.
        game.portals.light = lambda cell: False

    def _change(self, cell, value):
        # Last in the order, even if it was changed before.
        self.changed.pop(cell, None)
        self.changed[cell] = value

    # ------------------------------------------------------------------
    # From the server
    # ------------------------------------------------------------------

    def tick(self, dt):
        """Hear and tell. The server may be gone afterwards: see ``client.error``."""
        game = self.game
        for message in self.client.poll():
            try:
                action = self.ACTIONS.get(message['t'])
                if action is not None:
                    action(self, message)
            except (KeyError, TypeError, ValueError, AttributeError, IndexError, OverflowError) as exc:
                self.client.fail('The server sent a bad message: %s' % exc)
                return
        # What a change sets in motion, the server moves.
        game.model.disturbed.clear()
        for other in self.others.values():
            if other.move(dt):
                game._sound_step(other=other)
        if game._paused:
            # The world goes on behind the menus.
            game.model.update_meshes()
        self._tell(dt)

    def _blocks(self, message):
        world = self.game.model.world
        made = {tuple(cell) for cell in message.get('made', ())}
        for x, y, z, value in message['cells']:
            if not all(type(c) is int for c in (x, y, z, value)) or (value & 255) not in blocks.BLOCKS:
                raise ValueError('unknown block')
            if not 0 <= y < WORLD_HEIGHT:
                continue
            cell = x, y, z
            before = world.state(cell)
            self.game.model.receive(cell, value)
            if cell in made and value & 255 != before[0]:
                # Not by this player, who sees their own changes at once.
                self.game.show_change(cell, before[0], value & 255)
            if value & 255 == blocks.NOTE_BLOCK == before[0] and value >> 8 != before[1] and (
                    not before[1] & music.NOTE_POWERED):
                # Tuned by someone, or reached by power.
                music.play(self.game, cell)

    def _players(self, message):
        for seen in message['players']:
            if seen['n'] in self.others:
                self.others[seen['n']].note(seen)

    def _join(self, message):
        other = self.others[message['n']] = Other(protocol.printable(message['name'], 16), message)
        self.say('', '%s joined the game' % other.name)

    def _leave(self, message):
        other = self.others.pop(message['n'], None)
        if other is not None:
            self.say('', '%s left the game' % other.name)

    def _sign(self, message):
        x, y, z = message['cell']
        self.game.model.signs[(x, y, z)] = [
            protocol.printable(line, protocol.SIGN_LENGTH) for line in message['lines'][:4]]

    def _time(self, message):
        self.game.time_of_day = float(message['time']) % 1.0

    def _chat(self, message):
        self.say(protocol.printable(message['name'], 16), protocol.printable(message['text'], protocol.CHAT_LENGTH))

    ACTIONS = {'blocks': _blocks, 'players': _players, 'join': _join, 'leave': _leave, 'sign': _sign, 'time': _time,
               'chat': _chat}

    def names(self):
        """Return who plays here, in order."""
        return sorted([self.client.name] + [other.name for other in self.others.values()], key=str.lower)

    def say(self, name, text):
        """Add a line to the chat. The game doesn't say the same twice in a row."""
        if not name and self.lines and self.lines[-1][1:] == (name, text):
            self.lines.pop()
        self.lines = (self.lines + [(time.monotonic(), name, text)])[-MOST_LINES:]

    # ------------------------------------------------------------------
    # To the server
    # ------------------------------------------------------------------

    def _tell(self, dt):
        game = self.game
        if game.swing > self.swing:
            self.punches += 1
        self.swing = game.swing
        self.move_timer += dt
        self.ping_timer += dt
        self.state_timer += dt
        if self.changed or self.move_timer >= MOVE_SECONDS:
            self.move_timer = 0.0
            self._tell_move()
        self._tell_changes()
        if self.ping_timer >= PING_SECONDS:
            self.ping_timer = 0.0
            self.client.send('ping')
        if self.state_timer >= STATE_SECONDS:
            self.save()

    def _tell_move(self):
        game, held = self.game, self.game.held_stack
        x, y, z = game.position
        now = dict(p=[round(x, 3), round(min(4000.0, max(-60.0, y)), 3), round(z, 3)],
                   r=[round(game.rotation[0] % 360, 2), round(game.rotation[1], 2)],
                   c=bool(game.sneaking and not game.flying), s=self.punches & 0xffff,
                   h={'id': held['id'], 'kind': held['kind']} if held else None,
                   a=[piece and piece['id'] for piece in game.armor])
        if now != self.told:
            self.told = now
            self.client.send('move', **now)

    def _tell_changes(self):
        cells, self.changed = [list(cell) + [value] for cell, value in self.changed.items()], {}
        for first in range(0, len(cells), protocol.MOST_CELLS):
            self.client.send('edit', cells=cells[first:first + protocol.MOST_CELLS])

    def save(self):
        """Tell what the player carries, which the server keeps for the next time."""
        self.state_timer = 0.0
        game = self.game
        now = dict(inventory=[stack and dict(stack) for stack in game.inventory],
                   armor=[stack and dict(stack) for stack in game.armor],
                   selected_slot=game.selected_slot, flying=game.flying)
        if now != self.carried:
            self.carried = now
            self.client.send('state', **now)

    def sign(self, cell):
        """Tell what was written on a sign."""
        # The sign has to be there first.
        self._tell_changes()
        self.client.send('sign', cell=cell, lines=self.game.model.signs[cell])

    def chat(self, text):
        self.client.send('chat', text=text)

    def close(self):
        """Leave, and end the server if this game started it. Return what went wrong saving, or None."""
        if self.client.error is None:
            self._tell_move()
            self._tell_changes()
            self.save()
        self.client.close()
        return self.server.close() if self.server is not None else None

    # ------------------------------------------------------------------
    # What the player may do
    # ------------------------------------------------------------------

    def use(self, cell):
        """Use a block, or what is held, in the ways that differ from playing alone. Return whether it was one."""
        game, held = self.game, self.game.held_stack
        if cell is not None and not (game.sneaking and held):
            kind = game.model.world.get(cell)
            if kind in SWITCHES:
                self.client.send('use', cell=cell)
                game.sounds.play('switch_on', cell)
                return True
            if kind in UNSHARED_BLOCKS:
                game._show_message(NOT_YET)
                return True
            if kind in (blocks.CRAFTING_TABLE, blocks.NOTE_BLOCK) or blocks.shape(kind) in OPENING:
                return False
            if kind == blocks.TNT and items.tool_kind(held) == items.LIGHTER:
                game._show_message(NOT_YET)
                return True
        potion = potions.of(held)
        if held and held['id'] in UNSHARED_ITEMS or potion is not None and potion.splash:
            game._show_message(NOT_YET)
            return True
        return False

    def breaks(self, cell):
        """Ask the server to break a block that may hold things, which only it knows. Return whether it is one."""
        if self.game.model.world.get(cell) not in CONTAINERS:
            return False
        self.changed[cell] = blocks.AIR
        return True
