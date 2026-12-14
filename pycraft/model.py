"""World storage, generation, visibility and rendering queue."""

import time
from collections import deque

import pyglet
from pyglet import image
from pyglet.gl import GL_QUADS
from pyglet.graphics import TextureGroup

from . import blocks
from .config import SECTOR_SIZE, TICKS_PER_SEC, FACES, TEXTURE_PATH
from .geometry import cube_vertices
from .terrain import hash2, terrain_height
from .utils import sectorize, nearby_sectors, xrange


class Model(object):
    """Stores block IDs and manages sector-based rendering."""

    def __init__(self, texture_path=TEXTURE_PATH, texture_group=None):
        self.batch = pyglet.graphics.Batch()
        if texture_group is not None:
            self.group = texture_group
        else:
            self.group = TextureGroup(image.load(texture_path).get_texture())
        self._set_nearest_filter()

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

        # position -> block ID
        self.world = {}

        # position -> block ID (only blocks currently drawn)
        self.shown = {}

        # position -> pyglet vertex list
        self._shown = {}

        # sector -> list of positions
        self.sectors = {}

        # Deferred _show_block / _hide_block calls.
        self.queue = deque()

        self.generated_sectors = set()
        self.visible_sectors = set()

        self._initialize()

    # ------------------------------------------------------------------
    # Generation
    # ------------------------------------------------------------------

    def _initialize(self):
        for dx in xrange(-2, 3):
            for dz in xrange(-2, 3):
                self.generate_sector((dx, 0, dz))

    def generate_sector(self, sector):
        """Generate terrain for a sector if it has not been generated yet."""
        if sector in self.generated_sectors:
            return
        self.generated_sectors.add(sector)
        sx, _, sz = sector
        x0 = sx * SECTOR_SIZE
        z0 = sz * SECTOR_SIZE
        for x in xrange(x0, x0 + SECTOR_SIZE):
            for z in xrange(z0, z0 + SECTOR_SIZE):
                self._generate_column(x, z)

    def ensure_world(self, sector, pad=4):
        """Generate all sectors within ``pad`` sectors of ``sector``."""
        for candidate in nearby_sectors(sector, pad):
            self.generate_sector(candidate)

    def _generate_column(self, x, z):
        """Generate one vertical column of terrain."""
        height = terrain_height(x, z)
        self.add_block((x, height, z), blocks.GRASS, immediate=False)
        self.add_block(
            (x, height - 1, z),
            blocks.SAND if height < -6 else blocks.GRASS,
            immediate=False,
        )
        for y in xrange(height - 2, height - 5, -1):
            self.add_block((x, y, z), blocks.STONE, immediate=False)

        # Deterministic tree-like features.
        n = hash2(x, z)
        if n % 97 == 0 and height > -4:
            trunk_height = 3 + (n % 3)
            for y in xrange(height + 1, height + 1 + trunk_height):
                self.add_block((x, y, z), blocks.SAND, immediate=False)
            top = height + 1 + trunk_height
            for dx in xrange(-2, 3):
                for dz in xrange(-2, 3):
                    for dy in xrange(0, 2):
                        if abs(dx) + abs(dz) + dy > 4:
                            continue
                        position = (x + dx, top + dy, z + dz)
                        if position not in self.world:
                            self.add_block(position, blocks.LEAVES, immediate=False)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def hit_test(self, position, vector, max_distance=8):
        """Return the first block under the crosshair and the previous block."""
        m = 8
        x, y, z = position
        dx, dy, dz = vector
        previous = None
        for _ in xrange(max_distance * m):
            key = (int(round(x)), int(round(y)), int(round(z)))
            if key != previous and key in self.world:
                return key, previous
            previous = key
            x, y, z = x + dx / m, y + dy / m, z + dz / m
        return None, None

    def is_solid_at(self, position):
        """Return whether the block at ``position`` is solid."""
        block_id = self.world.get(position)
        return block_id is not None and blocks.is_solid(block_id)

    def exposed(self, position):
        """Return whether a block has at least one non-solid neighbor."""
        x, y, z = position
        for dx, dy, dz in FACES:
            if not self.is_solid_at((x + dx, y + dy, z + dz)):
                return True
        return False

    # ------------------------------------------------------------------
    # Block mutations
    # ------------------------------------------------------------------

    def add_block(self, position, block_id, immediate=True):
        """Place a block ID at ``position``."""
        if position in self.world:
            self.remove_block(position, immediate)
        self.world[position] = block_id
        self.sectors.setdefault(sectorize(position), []).append(position)
        if immediate:
            if self.exposed(position):
                self.show_block(position)
            self.check_neighbors(position)

    def remove_block(self, position, immediate=True):
        """Remove the block at ``position`` from the world."""
        del self.world[position]
        self.sectors[sectorize(position)].remove(position)
        if immediate:
            if position in self.shown:
                self.hide_block(position)
            self.check_neighbors(position)

    def check_neighbors(self, position):
        """Refresh the visual state of the six neighboring blocks."""
        x, y, z = position
        for dx, dy, dz in FACES:
            key = (x + dx, y + dy, z + dz)
            if key not in self.world:
                continue
            if self.exposed(key):
                if key not in self.shown:
                    self.show_block(key)
            elif key in self.shown:
                self.hide_block(key)

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------

    def show_block(self, position, immediate=True):
        """Add a block's vertices to the batch."""
        block_id = self.world[position]
        self.shown[position] = block_id
        if immediate:
            self._show_block(position, block_id)
        else:
            self._enqueue(self._show_block, position, block_id)

    def _show_block(self, position, block_id):
        x, y, z = position
        vertex_data = cube_vertices(x, y, z, 0.5)
        texture_data = list(blocks.texture(block_id))
        self._shown[position] = self.batch.add(
            24,
            GL_QUADS,
            self.group,
            ("v3f/static", vertex_data),
            ("t2f/static", texture_data),
        )

    def hide_block(self, position, immediate=True):
        """Remove a block's vertices from the batch (block stays in the world)."""
        self.shown.pop(position)
        if immediate:
            self._hide_block(position)
        else:
            self._enqueue(self._hide_block, position)

    def _hide_block(self, position):
        self._shown.pop(position).delete()

    def show_sector(self, sector):
        """Show all exposed blocks in a sector."""
        for position in self.sectors.get(sector, []):
            if position not in self.shown and self.exposed(position):
                self.show_block(position, False)

    def hide_sector(self, sector):
        """Hide all blocks in a sector."""
        for position in self.sectors.get(sector, []):
            if position in self.shown:
                self.hide_block(position, False)

    def change_sectors(self, before, after, pad=2):
        """Refresh which sectors are visible around ``after``."""
        before_set = self.visible_sectors.copy()
        after_set = nearby_sectors(after, pad)
        for sector in after_set - before_set:
            self.show_sector(sector)
        for sector in before_set - after_set:
            self.hide_sector(sector)
        self.visible_sectors = after_set

    # ------------------------------------------------------------------
    # Queue
    # ------------------------------------------------------------------

    def _enqueue(self, func, *args):
        self.queue.append((func, args))

    def _dequeue(self):
        func, args = self.queue.popleft()
        func(*args)

    def process_queue(self):
        """Process queued work with a small per-frame time budget."""
        start = time.perf_counter()
        while self.queue and time.perf_counter() - start < 1.0 / TICKS_PER_SEC:
            self._dequeue()

    def process_entire_queue(self):
        """Process all queued work without a time budget."""
        while self.queue:
            self._dequeue()
