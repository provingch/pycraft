"""Redstone: wires, torches, levers, buttons, plates, repeaters and what they move.

Wires take their level at once, a whole network at a time. Torches, repeaters
and buttons act some steps later, ten steps per second.
"""

import math
from collections import deque

from . import blocks, dispensers, music, physics, placement, rails, shapes
from .config import FACES

STEP = 0.1
# Steps that each thing takes.
TORCH_DELAY = 1
RELEASE_DELAY = 10
# Steps a detector rail stays on after a minecart leaves it.
DETECTOR_DELAY = 2
# How many powered rails in a row power reaches.
RAIL_REACH = 8
# A torch that goes out this many times in so many steps burns out for a while.
BURNOUT_TIMES, BURNOUT_STEPS, BURNOUT_REST = 8, 30, 50
MAX_POWER = 15

# State of levers, buttons and plates, and of repeaters.
ON = 8
REPEATER_ON = 16

WIRE = blocks.REDSTONE_WIRE
TORCHES = (blocks.REDSTONE_TORCH, blocks.REDSTONE_TORCH_OFF)
PLATES = (blocks.STONE_PLATE, blocks.WOODEN_PLATE)
SWITCHES = (blocks.LEVER, blocks.STONE_BUTTON, blocks.DETECTOR_RAIL) + PLATES
OPENING = ('door', 'trapdoor', 'gate')
# Blocks that do something when the power around them changes.
PISTONS = (blocks.PISTON, blocks.STICKY_PISTON)
REACTS = frozenset((WIRE, blocks.REPEATER, blocks.TNT, blocks.POWERED_RAIL, blocks.NOTE_BLOCK, blocks.DISPENSER) + PISTONS + TORCHES + tuple(
    block_id for block_id in blocks.BLOCKS if blocks.shape(block_id) in OPENING))

UP, DOWN = (0, 1, 0), (0, -1, 0)


def _step(cell, by):
    return cell[0] + by[0], cell[1] + by[1], cell[2] + by[2]


def _back(by):
    return -by[0], -by[1], -by[2]


class Redstone(object):
    """Carries power through the world. ``game`` is a ``Simulation``."""

    def __init__(self, game):
        self.game = game
        self.time = 0.0
        self.now = 0
        # Cells to look at, and cell -> step when a delayed one acts.
        self.pending = set()
        self.waiting = {}
        # Torch -> steps when it went out lately.
        self.blinks = {}

    @property
    def world(self):
        return self.game.model.world

    def state(self):
        """Return what is under way, to save it: cells and steps left."""
        left = {cell: max(0, when - self.now) for cell, when in self.waiting.items()}
        left.update((cell, 0) for cell in self.pending if cell not in left)
        return [list(cell) + [steps] for cell, steps in left.items()]

    def load(self, saved):
        for x, y, z, steps in saved:
            self.waiting[(x, y, z)] = self.now + steps + 1

    def wake(self, cells):
        get = self.world.get
        self.pending.update(cell for cell in cells if get(cell) in REACTS)

    def tick(self, dt):
        self._settle()
        self.time += dt
        while self.time >= STEP:
            self.time -= STEP
            self.now += 1
            self._press_plates()
            self._press_rails()
            self._act()
            self._settle()

    # ------------------------------------------------------------------
    # Power
    # ------------------------------------------------------------------

    def _output(self, cell, to, strong):
        """Return the power a part gives towards a side. Wires don't count.

        Only ``strong`` power goes through the block it reaches.
        """
        kind, meta = self.world.state(cell)
        if kind == blocks.REDSTONE_TORCH:
            on = to == UP if strong else to != shapes.support(kind, meta)
        elif kind in SWITCHES:
            on = meta & ON and (not strong or to == shapes.support(kind, meta))
        elif kind == blocks.REPEATER:
            on = meta & REPEATER_ON and to == shapes.offset(meta)
        else:
            on = False
        return MAX_POWER if on else 0

    def _wire_output(self, cell, to):
        """Return the power of a wire towards the block below or the ones it points to."""
        kind, meta = self.world.state(cell)
        if kind != WIRE or not meta or to == UP:
            return 0
        if to != DOWN:
            linked = shapes.wire_links(self.world, cell) & 15
            turn = shapes.DIRECTIONS.index((to[0], to[2]))
            if linked >> (turn + 1) % 4 & 1 or linked >> (turn + 3) % 4 & 1:
                return 0
        return meta

    def _through(self, cell, wires=True):
        """Return the power that an opaque block passes on."""
        if not blocks.is_opaque(self.world.get(cell)):
            return 0
        best = 0
        for face in FACES:
            beside = _step(cell, face)
            best = max(best, self._output(beside, _back(face), True))
            if wires:
                best = max(best, self._wire_output(beside, _back(face)))
        return best

    def _from(self, cell, face):
        """Return the power a cell receives from one side."""
        beside, to = _step(cell, face), _back(face)
        return max(self._output(beside, to, False), self._wire_output(beside, to), self._through(beside))

    def is_powered(self, cell):
        return any(self._from(cell, face) for face in FACES)

    def _repeater_input(self, cell, meta):
        behind = shapes.offset(meta + 2)
        beside = _step(cell, behind)
        kind, level = self.world.state(beside)
        # A wire behind it counts even if it points elsewhere.
        return bool(level if kind == WIRE else self._from(cell, behind))

    # ------------------------------------------------------------------
    # Changes
    # ------------------------------------------------------------------

    def _put(self, cell, block_id, meta):
        self.game.model.flow(cell, block_id, meta)
        self.wake(_step(cell, by) for by in blocks.POWER_REACH)

    def _settle(self):
        """Update everything whose power may have changed."""
        while self.pending:
            cells, self.pending = self.pending, set()
            seen = set()
            for cell in cells:
                if cell not in seen:
                    self._update(cell, seen)

    def _update(self, cell, seen):
        kind, meta = self.world.state(cell)
        if kind == WIRE:
            self._update_wires(cell, seen)
        elif kind in TORCHES:
            if self._wants_light(cell, kind, meta) != (kind == blocks.REDSTONE_TORCH):
                self.waiting.setdefault(cell, self.now + TORCH_DELAY)
        elif kind == blocks.REPEATER:
            if self._repeater_input(cell, meta) != bool(meta & REPEATER_ON):
                self.waiting.setdefault(cell, self.now + 1 + (meta >> 2 & 3))
        elif kind == blocks.TNT:
            if self.is_powered(cell):
                self.game.ignite(cell)
        elif blocks.shape(kind) in OPENING:
            self._update_door(cell, kind, meta)
        elif kind in PISTONS:
            if self._piston_powered(cell, meta) != bool(meta & shapes.PUSHED):
                self.waiting.setdefault(cell, self.now + 1)
        elif kind == blocks.NOTE_BLOCK:
            music.power(self.game, cell, self.is_powered(cell))
        elif kind == blocks.DISPENSER:
            dispensers.power(self.game, cell, self.is_powered(cell))
        elif kind == blocks.POWERED_RAIL:
            if self._rail_powered(cell) != bool(meta & rails.ACTIVE):
                self._put(cell, kind, meta ^ rails.ACTIVE)

    def _piston_powered(self, cell, meta):
        """Return whether power reaches a piston from any side but its face."""
        ahead = FACES[meta & shapes.FACING]
        return any(self._from(cell, face) for face in FACES if face != ahead)

    def _rail_powered(self, cell):
        """Return whether power reaches a powered rail, maybe through others in a row."""
        if self.is_powered(cell):
            return True
        world = self.world
        for end in rails.ends(*world.state(cell)):
            here, way = cell, end
            for _ in range(RAIL_REACH):
                beside = rails.find(world, (here[0] + way[0], here[1] + way[1], here[2] + way[2]))
                if beside is None or world.get(beside) != blocks.POWERED_RAIL or not rails.linked(world, here, beside):
                    break
                if self.is_powered(beside):
                    return True
                # Go on through its other end.
                back = (here[0] - beside[0], here[2] - beside[2])
                ahead = [e for e in rails.ends(*world.state(beside)) if (e[0], e[2]) != back]
                if not ahead:
                    break
                here, way = beside, ahead[0]
        return False

    def _wants_light(self, cell, kind, meta):
        return not self._through(_step(cell, shapes.support(kind, meta)))

    def _update_door(self, cell, kind, meta):
        """Open or close something when its power changes, not while it lasts."""
        half = placement.other_half(cell, kind, meta)
        powered = self.is_powered(cell) or (half is not None and self.is_powered(half))
        if powered == bool(meta & shapes.POWERED):
            return
        for part in (cell, half):
            if part is not None and self.world.get(part) == kind:
                state = self.world.state(part)[1] & ~(shapes.POWERED | shapes.OPEN)
                self.game.model.set_meta(part, state | (shapes.POWERED | shapes.OPEN if powered else 0))
        if powered != bool(meta & shapes.OPEN):
            self.game.sound_door(cell)

    def _update_wires(self, cell, seen):
        """Compute the level of every wire connected to one."""
        found, queue, links = {}, deque([cell]), {}
        while queue:
            here = queue.popleft()
            if here in found:
                continue
            if not self._is_inside(here):
                # Part of it is not loaded: leave it as it is.
                seen.update(found)
                return
            found[here] = self._wire_source(here)
            links[here] = shapes.wired(self.world, here)
            queue.extend(links[here])
        seen.update(found)
        levels, by_level = dict(found), [[] for _ in range(MAX_POWER + 1)]
        for here, level in found.items():
            by_level[level].append(here)
        for level in range(MAX_POWER, 1, -1):
            for here in by_level[level]:
                if levels[here] != level:
                    continue
                for beside in links[here]:
                    if levels[beside] < level - 1:
                        levels[beside] = level - 1
                        by_level[level - 1].append(beside)
        for here, level in levels.items():
            if self.world.state(here)[1] != level:
                self._put(here, WIRE, level)

    def _is_inside(self, cell):
        x, y, z = cell
        is_loaded = self.game.model.is_loaded
        return all(is_loaded(beside) for beside in ((x - 2, y, z), (x + 2, y, z), (x, y, z - 2), (x, y, z + 2)))

    def _wire_source(self, cell):
        """Return the power a wire gets from anything but other wires."""
        best = 0
        for face in FACES:
            beside = _step(cell, face)
            best = max(best, self._output(beside, _back(face), False), self._through(beside, wires=False))
        return best

    def _act(self):
        """Do what was delayed until now. All decide before any changes."""
        due = [cell for cell, when in self.waiting.items() if when <= self.now]
        changes, moves = [], []
        for cell in due:
            if not self._is_inside(cell):
                self.waiting[cell] = self.now + RELEASE_DELAY
                continue
            del self.waiting[cell]
            kind, meta = self.world.state(cell)
            if kind in TORCHES:
                light = self._wants_light(cell, kind, meta)
                if light != (kind == blocks.REDSTONE_TORCH) and not (light and self._is_burnt(cell)):
                    if not light:
                        self.blinks.setdefault(cell, []).append(self.now)
                    changes.append((cell, TORCHES[0 if light else 1], meta))
            elif kind == blocks.REPEATER:
                if not meta & REPEATER_ON:
                    # Even if the pulse is over, it is passed on.
                    changes.append((cell, kind, meta | REPEATER_ON))
                elif not self._repeater_input(cell, meta):
                    changes.append((cell, kind, meta & ~REPEATER_ON))
            elif kind == blocks.STONE_BUTTON and meta & ON:
                changes.append((cell, kind, meta & ~ON))
                self.game.sounds.play('switch_off', cell)
            elif kind in PLATES and meta & ON:
                changes.append((cell, kind, 0))
                self.game.sounds.play('switch_off', cell)
            elif kind == blocks.DETECTOR_RAIL and meta & ON:
                changes.append((cell, kind, meta & ~ON))
            elif kind in PISTONS:
                powered = self._piston_powered(cell, meta)
                if powered != bool(meta & shapes.PUSHED):
                    moves.append((cell, powered))
            elif kind in REACTS:
                self.pending.add(cell)
        for change in changes:
            self._put(*change)
        for cell, out in moves:
            kind, meta = self.world.state(cell)
            if kind in PISTONS and bool(meta & shapes.PUSHED) != out:
                if out:
                    self.game.pistons.push(cell)
                else:
                    self.game.pistons.pull(cell)

    def _is_burnt(self, cell):
        recent = [when for when in self.blinks.pop(cell, []) if self.now - when < BURNOUT_STEPS]
        if len(recent) >= BURNOUT_TIMES:
            self.waiting[cell] = self.now + BURNOUT_REST
            self.game.sounds.play('fizz', cell)
            return True
        if recent:
            self.blinks[cell] = recent
        return False

    def _press_plates(self):
        """Press the plates with something on them."""
        game = self.game
        bodies = [(body, PLATES) for body in game.bodies() + [game.mobs.body(mob) for mob in game.mobs.all]]
        bodies += [(physics.body(item['pos'], 0.12, 0.5, 0.1), PLATES[1:]) for item in game.dropped_items]
        for (low, high), plates in bodies:
            y = int(math.floor(low[1] + 0.51))
            for x in {int(math.floor(c + 0.5)) for c in (low[0], high[0])}:
                for z in {int(math.floor(c + 0.5)) for c in (low[2], high[2])}:
                    kind, meta = self.world.state((x, y, z))
                    if kind in plates:
                        self.waiting[(x, y, z)] = self.now + RELEASE_DELAY
                        if not meta & ON:
                            self._put((x, y, z), kind, ON)
                            game.sounds.play('switch_on', (x, y, z))

    def _press_rails(self):
        """Turn on the detector rails with a minecart on them."""
        for cart in self.game.minecarts.all:
            cell = cart.get('rail')
            if cell is None:
                continue
            kind, meta = self.world.state(cell)
            if kind == blocks.DETECTOR_RAIL:
                self.waiting[cell] = self.now + DETECTOR_DELAY
                if not meta & ON:
                    self._put(cell, kind, meta | ON)

    def use(self, cell):
        """Use a lever, button or repeater. Return whether it is one."""
        kind, meta = self.world.state(cell)
        if kind == blocks.LEVER:
            self._put(cell, kind, meta ^ ON)
        elif kind == blocks.STONE_BUTTON:
            if not meta & ON:
                self.waiting[cell] = self.now + RELEASE_DELAY
                self._put(cell, kind, meta | ON)
        elif kind == blocks.REPEATER:
            # One more step of delay, from 1 to 4.
            self._put(cell, kind, meta & ~12 | (meta + 4) & 12)
        else:
            return False
        self.game.sounds.play('switch_off' if kind == blocks.LEVER and meta & ON else 'switch_on', cell)
        return True
