"""What happens to the blocks of a world by themselves, with or without a window.

The game window and the server for several players are both a ``Simulation``.
They have the ``model``, the parts that move it (``fluids``, ``redstone``...),
``sounds``, ``falling_blocks`` and ``is_survival``.
"""

import math

from . import blocks, enchanting, end, items, placement, shapes
from .config import END, FACES, GRAVITY, NETHER, SEA_LEVEL, TERMINAL_VELOCITY
from .generator import GENERATOR
from .nether import GENERATOR as NETHER_GENERATOR
from .pistons import PISTONS, front as piston_front
from .terrain import has_cave_entrance, terrain_height
from .utils import xrange


class Simulation(object):
    def bodies(self):
        """Return the (low, high) corners of every player here."""
        return [self.body()]

    def places(self):
        """Return where every player is."""
        return [self.position]

    def _spawn_point(self):
        """Return a dry place close to the origin."""
        for radius in xrange(0, 400, 8):
            for x, z in ((radius, 0), (0, radius), (-radius, 0), (0, -radius)):
                height = terrain_height(x, z)
                if height > SEA_LEVEL and not (self.model.generator >= 3 and has_cave_entrance(x, z)):
                    return (x, height + 3, z)
        return (0, SEA_LEVEL + 3, 0)

    @staticmethod
    def _hits(bodies, cells):
        """Return whether some blocks to place, as (cell, block ID, state), would be inside a body."""
        for (x, y, z), block_id, meta in cells:
            for box in shapes.collision(block_id, meta):
                corners = [c - 0.5 + b for c, b in zip((x, y, z) * 2, box)]
                for low, high in bodies:
                    if all(high[a] > corners[a] + 1e-6 and low[a] < corners[a + 3] - 1e-6 for a in range(3)):
                        return True
        return False

    @staticmethod
    def _load_stack(entry):
        if isinstance(entry, dict) and "id" in entry:
            stack = items.make_stack(int(entry["id"]), int(entry.get("count", 1)),
                                     kind=entry.get("kind", items.KIND_BLOCK))
            if items.is_tool(stack) and "durability" in entry:
                stack["durability"] = int(entry["durability"])
            if isinstance(entry.get("map"), int):
                stack["map"] = entry["map"]
            enchants = enchanting.clean(entry.get("enchants"))
            if enchants:
                stack["enchants"] = enchants
            return stack
        if isinstance(entry, int) and entry in blocks.BLOCKS:
            return items.make_stack(entry, 64)
        return None

    @classmethod
    def _terrain_version(cls, dimension, saved):
        """Return the version of the terrain rules for a dimension, and the chunks that keep older ones."""
        # Saves from before biomes do not store a version.
        newest = {NETHER: NETHER_GENERATOR, END: end.GENERATOR}.get(dimension, GENERATOR)
        version = saved.get('generator', 1) if saved else newest
        # The first buildings came with these versions: the oldest worlds don't get them.
        first = 2 if dimension == NETHER else 4
        kept = saved.get('kept', []) if saved else []
        # It was only a list, for the first buildings.
        kept = {int(v): chunks for v, chunks in kept.items()} if isinstance(kept, dict) else {first: kept} if kept else {}
        if saved and first - 1 <= version < newest:
            # Buildings appear in old worlds too, but only far from what the player knows.
            known = cls._known_chunks(dimension, saved)
            for later in range(max(version + 1, first), newest + 1):
                kept[later] = known
            version = newest
        return version, kept

    @staticmethod
    def _known_chunks(dimension, saved):
        """Return the chunks of a saved world that the player has seen or changed."""
        # The open world remembers where it put animals. In the Nether, guess from what was built.
        margin = 6 if dimension == NETHER else 1
        changed = {(x >> 4, z >> 4) for x, _, z in saved['deltas']}
        return {(cx + dx, cz + dz) for cx, cz in changed for dx in range(-margin, margin + 1)
                for dz in range(-margin, margin + 1)} | {
                    tuple(key) for key in saved.get('mobs', {}).get('populated', [])}

    def _settle(self):
        """Let blocks in the air land: they are not saved."""
        while self.falling_blocks or self.model.disturbed:
            self._tick_falling(0.1)

    def remove_block(self, position, harvest, tool=None):
        """Remove a block and whatever it was holding up, dropping their items.

        ``tool`` is what it was mined with, if that changes what it drops.
        """
        block_id, meta = self.model.world.state(position)
        if block_id == blocks.DRAGON_EGG and harvest and self._teleport_egg(position):
            return
        if block_id == blocks.JUKEBOX:
            self.jukeboxes.eject(position)
        if block_id in blocks.INFESTED and harvest and self.is_survival:
            self.mobs.release_silverfish(position)
            return
        for stack in self.model.contents(position):
            self.drop_stack(position, stack)
        self.model.remove_block(position)
        if harvest and self.is_survival:
            for drop in self._roll_drops(block_id, meta, tool):
                self._spawn_dropped_item(position, drop)
        half = placement.other_half(position, block_id, meta)
        if half is not None and self.model.world.get(half) == block_id:
            self.remove_block(half, harvest=False)
        if block_id in PISTONS and meta & shapes.PUSHED:
            head = tuple(p + d for p, d in zip(position, piston_front(meta)))
            if self.model.world.get(head) == blocks.PISTON_HEAD:
                self.model.remove_block(head)
        elif block_id == blocks.PISTON_HEAD:
            # Breaking the head breaks the piston.
            base = tuple(p - d for p, d in zip(position, piston_front(meta)))
            if self.model.world.get(base) in PISTONS:
                self.remove_block(base, harvest)
        for face in FACES:
            beside = tuple(p + d for p, d in zip(position, face))
            held = shapes.support(*self.model.world.state(beside))
            if held is not None and tuple(p + d for p, d in zip(beside, held)) == position:
                self.remove_block(beside, harvest=True)

    def _tick_falling(self, dt):
        """Drop sand and gravel that lost their support and move the ones falling."""
        world = self.model.world
        cells, self.model.disturbed = self.model.disturbed, set()
        self.fluids.wake(cells)
        self.redstone.wake(cells)
        self.portals.wake(cells)
        self.leaves.wake(cells)
        self.fire.wake([cell for cell in cells if world.get(cell) == blocks.FIRE])
        for x, y, z in cells:
            block_id = world.get((x, y, z))
            if blocks.is_gravity(block_id) and y > 0 and self._is_gap((x, y - 1, z)):
                self.remove_block((x, y, z), harvest=False)
                self.falling_blocks.append({'id': block_id, 'pos': (x, float(y), z), 'speed': 0.0})
        for block in list(self.falling_blocks):
            x, y, z = block['pos']
            self.model.load_chunk((x >> 4, z >> 4))
            block['speed'] = min(block['speed'] + GRAVITY * dt, TERMINAL_VELOCITY)
            target = y - block['speed'] * dt
            # Go cell by cell, so that fast blocks don't skip the ground.
            cell = int(math.ceil(y))
            while cell > target and cell > 0 and not shapes.collision_at(world, (x, cell - 1, z)):
                cell -= 1
            if cell > target:
                self.falling_blocks.remove(block)
                self._land((x, cell, z), block['id'])
            else:
                block['pos'] = (x, target, z)

    def _is_gap(self, position):
        block_id = self.model.world.get(position)
        return block_id is None or block_id in blocks.REPLACEABLE

    def _land(self, position, block_id):
        x, y, z = position
        floor = shapes.collision_at(self.model.world, (x, y - 1, z))
        # It breaks on torches, flowers and anything that is not a full block.
        if self._is_gap(position) and (y == 0 or any(box[4] == 1.0 for box in floor)):
            self.model.add_block(position, block_id)
            self.sounds.block('dig', block_id, position)
        else:
            self.drop_stack(position, items.make_stack(block_id))
