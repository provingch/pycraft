"""The world: loaded chunks, player changes, light and chunk meshes."""

import math
import time
from concurrent.futures import FIRST_COMPLETED, wait

import numpy as np

from . import blocks, end, nether, shapes, structures, terrain
from .chunks import SHAPE, BlockStore, Chunk
from .config import CHEST_SLOTS, DISPENSER_SLOTS, END, FACES, NETHER, OVERWORLD, WORLD_HEIGHT
from .generator import GENERATOR, LAKES_SINCE, generate
from .lighting import LightMap
from .mesher import Mesher
from .utils import nearby_sectors, xrange

# Chunks this far beyond the render distance are forgotten. Player changes
# are kept apart, so nothing is lost.
KEEP_MARGIN = 4
# What must be loaded to mesh a chunk: faces, corner shadows and light at the border depend on the neighbors.
AROUND = ((0, 0), (-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1))


class Model(object):
    """Stores block IDs and keeps the chunks around the player ready to draw."""

    def __init__(self, texture_group, deltas=None, generator=GENERATOR, dimension=OVERWORLD, kept=None):
        # Without textures, as in a server, nothing is ever drawn.
        self.group = texture_group
        # Called with each cell that changes and its new value, if set.
        self.on_change = None
        # Version of the terrain rules, so old worlds keep their shape.
        self.generator = generator
        self.dimension = dimension
        # In the End: 'alive' or 'dead', for the dragon.
        self.dragon = None
        # Generator version -> chunks that existed before it, which can't get its buildings.
        self.kept = {int(version): frozenset(tuple(key) for key in chunks) for version, chunks in (kept or {}).items()}
        if dimension == OVERWORLD:
            terrain.set_rules(generator, self.kept.get(terrain.RULES_SINCE, ()))
            structures.set_known(self.kept.get(structures.VILLAGES_SINCE, ()))

        # Loaded blocks, readable like a {position: block ID} dict.
        self.world = BlockStore()
        self.light = LightMap(self.world, sky=dimension == OVERWORLD)
        self.mesher = Mesher(self.world)
        self.meshes = None
        if texture_group is not None:
            from .meshes import MeshCache
            self._set_nearest_filter()
            self.meshes = MeshCache()

        # Player changes over generated terrain: pos -> block_id | meta << 8 (AIR means removed)
        self.deltas = {}
        # The same changes by chunk: (chunk x, chunk z) -> {pos: same value}
        self._chunk_deltas = {}
        for key, value in (deltas or {}).items():
            if isinstance(key, (list, tuple)) and len(key) == 3:
                self._track(tuple(int(v) for v in key), int(value))

        # Simple block-entity storage for furnaces.
        self.furnaces = {}
        # Brewing stands: three bottles and the ingredient, and seconds brewing.
        self.stands = {}
        # Signs: their four lines of text.
        self.signs = {}
        # pos -> 27 stacks or None
        self.chests = {}

        # Cells next to a change, where sand may fall or water flow.
        self.disturbed = set()

        # What load_around() is working on.
        self._target = None
        # The chunks left to draw, nearest first, as keys.
        self._pending = {}
        # The processes that help, once needed, or False without them; and what they are making: the land of chunks,
        # as key -> future, and meshes, as key -> (future, chunk, fast leaves, sections changed meanwhile).
        self._workers = None if texture_group is not None else False
        self._landing, self._building = {}, {}
        # A chunk with terrain but no light yet, and the next section to mesh of another.
        self._unlit = None
        self._meshing = (None, 0)
        # (chunk x, chunk z, section) whose mesh is out of date.
        self._urgent = set()
        self._dirty = set()

    def _set_nearest_filter(self):
        """Use nearest-neighbor filtering to keep block textures pixelated."""
        from pyglet.gl import (
            GL_NEAREST, GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER,
            GL_TEXTURE_MIN_FILTER, glBindTexture, glTexParameteri,
        )

        tex = self.group.texture
        target = getattr(tex, 'target', GL_TEXTURE_2D)
        glBindTexture(target, tex.id)
        glTexParameteri(target, GL_TEXTURE_MIN_FILTER, GL_NEAREST)
        glTexParameteri(target, GL_TEXTURE_MAG_FILTER, GL_NEAREST)

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------

    def load_around(self, sector, radius, budget=None):
        """Get the chunks around ``sector`` ready to draw, nearest first.

        Work stops after ``budget`` seconds. Return whether all are ready.
        """
        start = time.perf_counter()
        if self._target != (sector, radius):
            self._set_target(sector, radius)
        while self._pending:
            if self._workers is not False:
                try:
                    waiting = self._share_out(start, budget)
                except (OSError, RuntimeError):
                    # They can't start or died: do without them, from now on.
                    self._stop_workers()
                    continue
                if waiting and budget is not None:
                    return False
                if waiting:
                    wait(waiting, return_when=FIRST_COMPLETED)
                continue
            if budget is not None and time.perf_counter() - start >= budget:
                return False
            # Each step is short: the terrain or light of a chunk, or one mesh.
            key = next(iter(self._pending))
            if self._load_step(key):
                del self._pending[key]
        return True

    def _share_out(self, start, budget):
        """Take what other processes finished, ask them for more and return what they are making."""
        for key, future in list(self._landing.items()):
            if future.done():
                self._land(key, *self._landing.pop(key).result())
                if budget is not None and time.perf_counter() - start >= budget:
                    break
        for key, (future, *asked) in list(self._building.items()):
            if future.done():
                del self._building[key]
                self._take_mesh(key, future.result(), *asked)
                if budget is not None and time.perf_counter() - start >= budget:
                    break
        if self._workers is None:
            # Only now, as most of the game does without other processes.
            from . import workers
            self._workers = workers.Workers(self)
        for key in self._pending:
            if len(self._landing) + len(self._building) >= self._workers.at_once:
                break
            if key in self._building:
                continue
            missing = [beside for beside in ((key[0] + dx, key[1] + dz) for dx, dz in AROUND)
                       if beside not in self.world.chunks]
            for beside in missing:
                if beside not in self._landing:
                    self._landing[beside] = self._workers.land(beside, dict(self._chunk_deltas.get(beside, {})))
            if not missing:
                chunk = self.world.chunks[key]
                self._building[key] = (self._workers.mesh(self.world, chunk, self.mesher.fast), chunk,
                                       self.mesher.fast, set())
        return [future for future in self._landing.values()] + [job[0] for job in self._building.values()]

    def _land(self, key, array, heights, meta, biomes, sky, glow, homes, deltas):
        """Add a chunk made by another process, unless it isn't needed or changed meanwhile."""
        (cx, _, cz), radius = self._target
        if (key in self.world.chunks or deltas != self._chunk_deltas.get(key, {})
                or max(abs(key[0] - cx), abs(key[1] - cz)) > radius + KEEP_MARGIN):
            return
        chunk = Chunk(key[0], key[1], array, heights, meta, biomes)
        chunk.sky_array[:], chunk.glow_array[:], chunk.homes = sky, glow, homes
        self.world.add(chunk)
        self.light.join(chunk)

    def _take_mesh(self, key, sections, chunk, fast, changed):
        """Upload the meshes made by another process, unless they are of no use anymore."""
        if key not in self._pending or self.world.chunks.get(key) is not chunk or fast != self.mesher.fast:
            return
        del self._pending[key]
        self.meshes.add_chunk(key)
        for section, mesh in enumerate(sections):
            self.meshes.store(key + (section,), *mesh)
        # What changed while they were made is still old.
        self._urgent.update(key + (section,) for section in changed)

    def _stop_workers(self):
        if self._workers:
            self._workers.close()
        self._workers = False
        self._landing, self._building = {}, {}

    def set_changes(self, key, deltas):
        """Forget the changes of the player but those of a chunk: for a model that only makes land."""
        self._chunk_deltas = {key: deltas}

    def _set_target(self, sector, radius):
        self._target = (sector, radius)
        cx, _, cz = sector

        def distance(key):
            return (key[0] - cx) ** 2 + (key[1] - cz) ** 2

        wanted = {(x, z) for x, _, z in nearby_sectors(sector, radius)}
        if self._meshing[0] is not None:
            # Start over, as it may not be needed anymore.
            self.meshes.remove_chunk(self._meshing[0])
            self._meshing = (None, 0)
        for key in self.meshes.chunks() - wanted:
            self.meshes.remove_chunk(key)
        keep = radius + KEEP_MARGIN
        for key in [k for k in self.world.chunks
                    if max(abs(k[0] - cx), abs(k[1] - cz)) > keep]:
            self.world.discard(key)
        self._pending = dict.fromkeys(sorted(wanted - self.meshes.chunks(), key=distance))

    def _load_step(self, key):
        """Do one piece of work towards a chunk. Return True when it is meshed."""
        x, z = key
        for dx, dz in AROUND:
            beside = (x + dx, z + dz)
            if beside not in self.world.chunks:
                if self._unlit is None or (self._unlit.x, self._unlit.z) != beside:
                    self._unlit = self._new_chunk(beside)
                else:
                    self.load_chunk(beside)
                return False
        if self._meshing[0] != key:
            self.meshes.add_chunk(key)
            self._meshing = (key, 0)
        section = self._meshing[1]
        self._mesh(self.world.chunks[key], key + (section,))
        done = section + 1 == WORLD_HEIGHT // 16
        self._meshing = (None, 0) if done else (key, section + 1)
        return done

    def load_chunk(self, key):
        """Generate and light a chunk if it is not loaded."""
        if key in self.world.chunks:
            return
        chunk = self._unlit
        if chunk is None or (chunk.x, chunk.z) != key:
            chunk = self._new_chunk(key)
        self._unlit = None
        self.world.add(chunk)
        self.light.light_chunk(chunk)

    def _new_chunk(self, key):
        """Return the generated blocks of a chunk with the player's changes."""
        if self.dimension == NETHER:
            array = nether.generate(*key)
            meta = nether.falls(array)
            biome = None
        elif self.dimension == END:
            array = end.generate(*key)
            meta = np.zeros(SHAPE, np.uint8)
            biome = None
        else:
            # Chunks known before lakes came keep the land they had.
            meta = np.zeros(SHAPE, np.uint8)
            biome = np.zeros((16, 16), np.uint8)
            array = generate(key[0], key[1], self.generator, self.kept.get(LAKES_SINCE, frozenset()), meta, biome)
        structures.build(array, meta, key[0], key[1], self.dimension, self.generator, self.kept)
        meta = bytearray(meta.tobytes())
        for (x, y, z), value in self._chunk_deltas.get(key, {}).items():
            if 0 <= y < WORLD_HEIGHT:
                array[y, z & 15, x & 15] = value & 255
                meta[y << 8 | (z & 15) << 4 | x & 15] = value >> 8
        return Chunk(key[0], key[1], array, self.light.column_heights(array), meta, biome)

    def is_loaded(self, position):
        """Return whether the chunk containing a block position is loaded."""
        return (position[0] >> 4, position[2] >> 4) in self.world.chunks

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def hit_test(self, position, vector, max_distance=8, sources=False):
        """Return the first block under the crosshair and the cell in front of it.

        Liquids are ignored, so that cell can be water or lava, unless
        ``sources`` asks for the still ones.
        """
        # Walk the cells the ray crosses, in order. Cells start at -0.5.
        origin = [c + 0.5 for c in position]
        cell = [int(math.floor(c)) for c in origin]
        steps, spans, limits = [], [], []
        for c, start, d in zip(cell, origin, vector):
            steps.append(1 if d > 0 else -1)
            spans.append(abs(1.0 / d) if d else math.inf)
            limits.append(((c + 1 - start) if d > 0 else (start - c)) * spans[-1] if d else math.inf)
        distance, previous = 0.0, None
        while distance <= max_distance:
            key = tuple(cell)
            block_id, meta = self.world.state(key)
            if block_id in (blocks.FIRE, blocks.NETHER_PORTAL):
                # Aim at what is behind.
                pass
            elif blocks.is_liquid(block_id):
                if sources and not meta:
                    return key, previous
            elif block_id:
                hit = self._hit_box(key, origin, vector)
                if hit is not None and hit[0] <= max_distance:
                    axis = hit[1]
                    if axis is not None:
                        previous = tuple(c - steps[a] * (a == axis) for a, c in enumerate(key))
                    return key, previous
            previous = key
            axis = limits.index(min(limits))
            distance = limits[axis]
            limits[axis] += spans[axis]
            cell[axis] += steps[axis]
        return None, None

    def _hit_box(self, key, origin, vector):
        """Return (distance, axis of the side) where a ray hits a block, or None."""
        box = shapes.selection_at(self.world, key)
        near, far, side = 0.0, math.inf, None
        for a in range(3):
            low, high = key[a] + box[a] - origin[a], key[a] + box[a + 3] - origin[a]
            if abs(vector[a]) < 1e-9:
                if low > 0 or high < 0:
                    return None
                continue
            first, last = sorted((low / vector[a], high / vector[a]))
            if first > near:
                near, side = first, a
            far = min(far, last)
        return (near, side) if near <= far else None

    def open_sky(self, position):
        """Return whether nothing above ``position`` blocks the sun."""
        chunk, i = self.world.locate(position)
        return chunk is None or position[1] > chunk.heights[i & 255]

    # ------------------------------------------------------------------
    # Block mutations
    # ------------------------------------------------------------------

    def _track(self, position, value):
        self.deltas[position] = value
        key = (position[0] >> 4, position[2] >> 4)
        self._chunk_deltas.setdefault(key, {})[position] = value
        if self.on_change is not None:
            self.on_change(position, value)

    def add_block(self, position, block_id, meta=0):
        """Place a block, replacing what was there."""
        self._set_block(position, block_id, meta, self._urgent)

    def flow(self, position, block_id, meta):
        """Like ``add_block``, but it can take some frames to show."""
        self._set_block(position, block_id, meta, self._dirty)

    def receive(self, position, value):
        """Take a change from a server, as ``deltas`` keep it, without telling ``on_change``."""
        tell, self.on_change = self.on_change, None
        if not self.is_loaded(position):
            self._track(position, value)
            if self._unlit is not None and (self._unlit.x, self._unlit.z) == (position[0] >> 4, position[2] >> 4):
                # It was made without this change.
                self._unlit = None
        elif self.world.state(position) != (value & 255, value >> 8):
            self.flow(position, value & 255, value >> 8)
        self.on_change = tell

    def remove_block(self, position):
        """Remove the block at ``position`` from the world."""
        if position in self.world:
            self._set_block(position, blocks.AIR, 0, self._urgent)

    def set_meta(self, position, meta):
        """Change the state of a block, such as opening a door."""
        chunk, index = self.world.locate(position)
        if chunk is None or not chunk.blocks[index]:
            return
        chunk.meta[index] = meta
        self._track(position, chunk.blocks[index] | meta << 8)
        self._mark((chunk, index), self._urgent)

    def _set_block(self, position, block_id, meta, sections):
        x, y, z = position
        if not 0 <= y < WORLD_HEIGHT:
            return
        self.load_chunk((x >> 4, z >> 4))
        self._track(position, block_id | meta << 8)
        chunk, index = self.world.locate(position)
        old = chunk.blocks[index]
        same = old == block_id
        if not same:
            self.furnaces.pop(position, None)
            self.stands.pop(position, None)
            self.chests.pop(position, None)
            self.signs.pop(position, None)
        chunk.blocks[index] = block_id
        chunk.meta[index] = meta

        self.disturbed.add(position)
        self.disturbed.update((x + dx, y + dy, z + dz) for dx, dy, dz in FACES)
        if not blocks.POWER_BLOCKS.isdisjoint((old, block_id)):
            self.disturbed.update((x + dx, y + dy, z + dz) for dx, dy, dz in blocks.POWER_REACH)
        self._mark((chunk, index), sections)
        if same:
            # Light does not depend on the state.
            return

        column = index & 255
        old_height = new_height = chunk.heights[column]
        if blocks.opacity(block_id) > 0:
            new_height = max(old_height, y)
        elif y == old_height:
            while new_height > 0 and not blocks.opacity(chunk.blocks[new_height << 8 | column]):
                new_height -= 1
        chunk.heights[column] = new_height
        for cell in self.light.update(chunk, index, old_height, new_height):
            self._mark(cell, self._dirty)

    def _mark(self, cell, sections):
        """Add the sections whose mesh depends on a cell."""
        if self.meshes is None:
            return
        chunk, i = cell
        y, z, x = i >> 8, i >> 4 & 15, i & 15
        # Corner shadows look one cell away, and slabs take light from one more.
        for cy in {y - 2 >> 4, y + 2 >> 4}:
            for cz in {z - 2 >> 4, z + 2 >> 4}:
                for cx in {x - 2 >> 4, x + 2 >> 4}:
                    key = chunk.x + cx, chunk.z + cz
                    sections.add(key + (cy,))
                    if key in self._building:
                        self._building[key][-1].add(cy)

    def remesh(self):
        """Build again, little by little, every mesh drawn."""
        for x, z in self.meshes.chunks():
            self._dirty.update((x, z, section) for section in range(WORLD_HEIGHT // 16))

    def update_meshes(self, budget=0.004):
        """Rebuild edited sections; those that only changed light may wait."""
        start = time.perf_counter()
        while self._urgent:
            self._rebuild(self._urgent.pop())
        while self._dirty and time.perf_counter() - start < budget:
            self._rebuild(self._dirty.pop())

    def _rebuild(self, key):
        self._dirty.discard(key)
        chunk = self.world.chunks.get(key[:2])
        # Chunks that are not drawn yet get their meshes when they load.
        if chunk is not None and key[:2] in self.meshes.chunks() and 0 <= key[2] < WORLD_HEIGHT // 16:
            self._mesh(chunk, key)

    def _mesh(self, chunk, key):
        self.meshes.store(key, *self.mesher.build(chunk, key[2]), self.mesher.passages(chunk, key[2]))

    def close(self):
        """Free the meshes on the graphics card and end the processes that help."""
        self._stop_workers()
        if self.meshes is not None:
            self.meshes.clear()

    # ------------------------------------------------------------------
    # Furnaces (simple block entities)
    # ------------------------------------------------------------------

    def get_furnace(self, position):
        pos = tuple(position)
        state = self.furnaces.get(pos)
        if state is None:
            state = {"input": None, "fuel": None, "output": None, "burn": 0.0, "burn_max": 0.0, "cook": 0.0}
            self.furnaces[pos] = state
        return state

    def get_stand(self, position):
        return self.stands.setdefault(tuple(position), {'slots': [None] * 4, 'time': 0.0})

    def get_chest(self, position):
        """Return the list of slots of the chest or dispenser at ``position``."""
        self._fill_chest(tuple(position))
        size = DISPENSER_SLOTS if self.world.get(tuple(position)) == blocks.DISPENSER else CHEST_SLOTS
        return self.chests.setdefault(tuple(position), [None] * size)

    def _fill_chest(self, position):
        """Put in a chest of the world what it holds the first time someone looks."""
        block_id, meta = self.world.state(position)
        if block_id == blocks.CHEST and position not in self.deltas and position not in self.chests:
            self.chests[position] = structures.loot(self.dimension, position)
            # From now on it is the player's, also when it is empty.
            self._track(position, block_id | meta << 8)

    def contents(self, position):
        """Return the stacks kept inside a block."""
        self._fill_chest(position)
        furnace = self.furnaces.get(position, {})
        stacks = [furnace.get(name) for name in ('input', 'fuel', 'output')]
        stacks += self.stands.get(position, {}).get('slots', [])
        return [stack for stack in stacks + self.chests.get(position, []) if stack]
