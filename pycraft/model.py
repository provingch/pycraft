"""The world: loaded chunks, player changes, light and chunk meshes."""

import time

from pyglet import image
from pyglet.graphics import TextureGroup

from . import blocks
from .chunks import BlockStore, Chunk
from .config import TEXTURE_PATH, WORLD_HEIGHT
from .generator import GENERATOR, generate
from .lighting import LightMap
from .mesher import Mesher
from .meshes import MeshCache
from .utils import nearby_sectors, xrange

# Chunks this far beyond the render distance are forgotten. Player changes
# are kept apart, so nothing is lost.
KEEP_MARGIN = 4


class Model(object):
    """Stores block IDs and keeps the chunks around the player ready to draw."""

    def __init__(self, texture_path=TEXTURE_PATH, texture_group=None, deltas=None,
                 generator=GENERATOR):
        if texture_group is not None:
            self.group = texture_group
        else:
            self.group = TextureGroup(image.load(texture_path).get_texture())
        self._set_nearest_filter()
        # Version of the terrain rules, so old worlds keep their shape.
        self.generator = generator

        # Loaded blocks, readable like a {position: block ID} dict.
        self.world = BlockStore()
        self.light = LightMap(self.world)
        self.mesher = Mesher(self.world)
        self.meshes = MeshCache()

        # Player changes over generated terrain: pos -> block_id (AIR means removed)
        self.deltas = {}
        # The same changes by chunk: (chunk x, chunk z) -> {pos: block_id}
        self._chunk_deltas = {}
        for key, value in (deltas or {}).items():
            if isinstance(key, (list, tuple)) and len(key) == 3:
                self._track(tuple(int(v) for v in key), int(value))

        # Simple block-entity storage for furnaces.
        self.furnaces = {}

        # What load_around() is working on.
        self._target = None
        self._pending = []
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
            if budget is not None and time.perf_counter() - start >= budget:
                return False
            # Each step is short: one chunk of terrain or one chunk of meshes.
            if self._load_step(self._pending[-1]):
                self._pending.pop()
        return True

    def _set_target(self, sector, radius):
        self._target = (sector, radius)
        cx, _, cz = sector

        def distance(key):
            return (key[0] - cx) ** 2 + (key[1] - cz) ** 2

        wanted = {(x, z) for x, _, z in nearby_sectors(sector, radius)}
        for key in self.meshes.chunks() - wanted:
            self.meshes.remove_chunk(key)
        keep = radius + KEEP_MARGIN
        for key in [k for k in self.world.chunks
                    if max(abs(k[0] - cx), abs(k[1] - cz)) > keep]:
            self.world.discard(key)
        self._pending = sorted(wanted - self.meshes.chunks(), key=distance, reverse=True)

    def _load_step(self, key):
        """Do one piece of work towards a chunk. Return True when it is meshed."""
        x, z = key
        # Faces, corner shadows and light at the border depend on the neighbors.
        for dx, dz in ((0, 0), (-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
            if (x + dx, z + dz) not in self.world.chunks:
                self.load_chunk((x + dx, z + dz))
                return False
        chunk = self.world.chunks[key]
        self.meshes.add_chunk(key)
        for section in xrange(WORLD_HEIGHT // 16):
            self.meshes.store(key + (section,), *self.mesher.build(chunk, section))
        return True

    def load_chunk(self, key):
        """Generate and light a chunk if it is not loaded."""
        if key in self.world.chunks:
            return
        array = generate(key[0], key[1], self.generator)
        for (x, y, z), block_id in self._chunk_deltas.get(key, {}).items():
            if 0 <= y < WORLD_HEIGHT:
                array[y, z & 15, x & 15] = block_id
        chunk = Chunk(key[0], key[1], array, self.light.column_heights(array))
        self.world.add(chunk)
        self.light.light_chunk(chunk)

    def is_loaded(self, position):
        """Return whether the chunk containing a block position is loaded."""
        return (position[0] >> 4, position[2] >> 4) in self.world.chunks

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def hit_test(self, position, vector, max_distance=8):
        """Return the first block under the crosshair and the previous block.

        Liquids are ignored, so the previous cell can be water or lava.
        """
        m = 8
        x, y, z = position
        dx, dy, dz = vector
        previous = None
        for _ in xrange(max_distance * m):
            key = (int(round(x)), int(round(y)), int(round(z)))
            if key != previous:
                block_id = self.world.get(key)
                if block_id is not None and not blocks.is_liquid(block_id):
                    return key, previous
            previous = key
            x, y, z = x + dx / m, y + dy / m, z + dz / m
        return None, None

    def is_solid_at(self, position):
        """Return whether the block at ``position`` is solid."""
        block_id = self.world.get(position)
        return block_id is not None and blocks.is_solid(block_id)

    def open_sky(self, position):
        """Return whether nothing above ``position`` blocks the sun."""
        chunk, i = self.world.locate(position)
        return chunk is None or position[1] > chunk.heights[i & 255]

    # ------------------------------------------------------------------
    # Block mutations
    # ------------------------------------------------------------------

    def _track(self, position, block_id):
        self.deltas[position] = block_id
        key = (position[0] >> 4, position[2] >> 4)
        self._chunk_deltas.setdefault(key, {})[position] = block_id

    def add_block(self, position, block_id):
        """Place a block, replacing what was there."""
        self._set_block(position, block_id)

    def remove_block(self, position):
        """Remove the block at ``position`` from the world."""
        if position in self.world:
            self._set_block(position, blocks.AIR)

    def _set_block(self, position, block_id):
        x, y, z = position
        if not 0 <= y < WORLD_HEIGHT:
            return
        self.load_chunk((x >> 4, z >> 4))
        self._track(position, block_id)
        self.furnaces.pop(position, None)
        chunk, index = self.world.locate(position)
        chunk.blocks[index] = block_id

        column = index & 255
        old_height = new_height = chunk.heights[column]
        if blocks.opacity(block_id) > 0:
            new_height = max(old_height, y)
        elif y == old_height:
            while new_height > 0 and not blocks.opacity(chunk.blocks[new_height << 8 | column]):
                new_height -= 1
        chunk.heights[column] = new_height
        changed = self.light.update(chunk, index, old_height, new_height)

        self._mark((chunk, index), self._urgent)
        for cell in changed:
            self._mark(cell, self._dirty)

    @staticmethod
    def _mark(cell, sections):
        """Add the sections whose mesh depends on a cell."""
        chunk, i = cell
        y, z, x = i >> 8, i >> 4 & 15, i & 15
        # Most cells are not at a section's border and touch only their own.
        for cy in {y - 1 >> 4, y + 1 >> 4}:
            for cz in {z - 1 >> 4, z + 1 >> 4}:
                for cx in {x - 1 >> 4, x + 1 >> 4}:
                    sections.add((chunk.x + cx, chunk.z + cz, cy))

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
            self.meshes.store(key, *self.mesher.build(chunk, key[2]))

    def close(self):
        """Free the meshes on the graphics card."""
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
