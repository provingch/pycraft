"""World storage, generation, visibility and rendering queue."""

import time
from collections import deque

import pyglet
from pyglet import image
from pyglet.gl import GL_QUADS
from pyglet.graphics import TextureGroup

from . import blocks
from .config import SECTOR_SIZE, TICKS_PER_SEC, FACES, TEXTURE_PATH
from .geometry import cross_vertices, cube_vertices, tex_coord, torch_vertices
from .terrain import hash2, terrain_height
from .utils import sectorize, nearby_sectors, xrange


class Model(object):
    """Stores block IDs and manages sector-based rendering."""

    def __init__(self, texture_path=TEXTURE_PATH, texture_group=None, deltas=None, generate=True):
        self.batch = pyglet.graphics.Batch()
        # Water is drawn last, blended over everything else.
        self.translucent_batch = pyglet.graphics.Batch()
        if texture_group is not None:
            self.group = texture_group
        else:
            self.group = TextureGroup(image.load(texture_path).get_texture())
        self._set_nearest_filter()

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
        # Player changes over generated terrain: pos -> block_id (AIR means removed)
        self.deltas = {}
        for key, value in (deltas or {}).items():
            if isinstance(key, (list, tuple)) and len(key) == 3:
                self.deltas[tuple(int(v) for v in key)] = int(value)

        # Simple block-entity storage for furnaces.
        self.furnaces = {}

        # Lighting caches.
        self._column_height = {}
        self._light_cache = {}
        self._luminous_sources = set()

        if generate:
            self._initialize()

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
        self._apply_deltas_for_sector(sector)
        # Bulk generation skips per-block invalidation; reset the cache once.
        self._light_cache.clear()

    def _apply_deltas_for_sector(self, sector):
        """Apply saved player deltas that fall inside a sector."""
        for position, block_id in list(self.deltas.items()):
            if sectorize(position) != sector:
                continue
            if block_id == blocks.AIR:
                if position in self.world:
                    self.remove_block(position, immediate=False, track=False)
            else:
                if self.world.get(position) != block_id:
                    # Place without tracking (it's already a delta).
                    self.add_block(position, block_id, immediate=False, track=False)

    def ensure_world(self, sector, pad=4):
        """Generate all sectors within ``pad`` sectors of ``sector``.

        One extra ring is generated so every visible sector knows its neighbors:
        border faces stay hidden and trees can spill across sectors.
        """
        for candidate in nearby_sectors(sector, pad + 1):
            self.generate_sector(candidate)

    def _generate_column(self, x, z):
        """Generate one vertical column of terrain (Minecraft 1.0-inspired)."""
        from .config import SEA_LEVEL, WORLD_HEIGHT
        from .terrain import is_bedrock, ore_for

        height = terrain_height(x, z)
        self._column_height[(x, z)] = height
        min_y = 0
        max_y = WORLD_HEIGHT - 1

        for y in xrange(min_y, max_y + 1):
            if y > max(height, SEA_LEVEL):
                break
            if is_bedrock(x, y, z):
                block_id = blocks.BEDROCK
            elif y > height:
                block_id = blocks.WATER
            elif y == height:
                if height < SEA_LEVEL - 1:
                    block_id = blocks.SAND if height < SEA_LEVEL - 4 else blocks.DIRT
                elif height == SEA_LEVEL - 1:
                    block_id = blocks.SAND
                else:
                    block_id = blocks.GRASS
            elif y >= height - 3:
                block_id = blocks.SAND if height < SEA_LEVEL - 1 else blocks.DIRT
            else:
                ore = ore_for(x, y, z, height - 3)
                block_id = ore if ore is not None else blocks.STONE
            self.add_block((x, y, z), block_id, immediate=False)

        # Simple deterministic trees on grass above sea level.
        n = hash2(x, z)
        if height > SEA_LEVEL and (n % 97 == 0) and self.world.get((x, height, z)) == blocks.GRASS:
            trunk_height = 4 + (n % 2)
            for y in xrange(height + 1, min(height + 1 + trunk_height, WORLD_HEIGHT - 2)):
                self.add_block((x, y, z), blocks.OAK_LOG, immediate=False)
            top = height + 1 + trunk_height
            for dx in xrange(-2, 3):
                for dz in xrange(-2, 3):
                    for dy in xrange(-2, 1):
                        if abs(dx) == 2 and abs(dz) == 2 and dy == 0:
                            continue
                        if abs(dx) + abs(dz) > 3 and dy == 0:
                            continue
                        pos = (x + dx, top + dy, z + dz)
                        if 0 <= pos[1] < WORLD_HEIGHT and pos not in self.world:
                            self.add_block(pos, blocks.LEAVES, immediate=False)
            self.add_block((x, top + 1, z), blocks.LEAVES, immediate=False)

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
            block_id = self.world.get(key)
            if key != previous and block_id is not None and not blocks.is_liquid(block_id):
                return key, previous
            previous = key
            x, y, z = x + dx / m, y + dy / m, z + dz / m
        return None, None

    def is_solid_at(self, position):
        """Return whether the block at ``position`` is solid."""
        block_id = self.world.get(position)
        return block_id is not None and blocks.is_solid(block_id)

    def exposed(self, position):
        """Return whether at least one face of a block can be seen."""
        block_id = self.world[position]
        return any(self._face_visible(position, block_id, face) for face in FACES)

    def _face_visible(self, position, block_id, face):
        neighbor = self.world.get(
            (position[0] + face[0], position[1] + face[1], position[2] + face[2]))
        if neighbor is None:
            return True
        if blocks.is_opaque(neighbor):
            return False
        return neighbor != block_id or not blocks.hides_own_faces(block_id)

    # ------------------------------------------------------------------
    # Block mutations
    # ------------------------------------------------------------------

    def add_block(self, position, block_id, immediate=True, track=None):
        """Place a block ID at ``position``."""
        if track is None:
            track = immediate
        if position in self.world:
            self.remove_block(position, immediate, track=track)
        self.world[position] = block_id
        self.sectors.setdefault(sectorize(position), []).append(position)
        x, y, z = position
        ch = self._column_height.get((x, z))
        if ch is None or (y > ch and blocks.is_solid(block_id)):
            self._column_height[(x, z)] = y
        if blocks.luminous(block_id) > 0:
            self._luminous_sources.add(position)
        if immediate:
            self._invalidate_light_around(position)
        if track:
            self.deltas[position] = block_id
        if immediate:
            if self.exposed(position):
                self.show_block(position)
            self.check_neighbors(position)
            self._refresh_light_neighbors(position)

    def remove_block(self, position, immediate=True, track=None):
        """Remove the block at ``position`` from the world."""
        if track is None:
            track = immediate
        if position not in self.world:
            return
        del self.world[position]
        sector = sectorize(position)
        sector_blocks = self.sectors.get(sector)
        if sector_blocks is not None and position in sector_blocks:
            sector_blocks.remove(position)
        x, y, z = position
        if self._column_height.get((x, z)) == y:
            # recompute column height
            new_h = 0
            for yy in xrange(y - 1, -1, -1):
                bid = self.world.get((x, yy, z))
                if bid is not None and blocks.is_solid(bid):
                    new_h = yy
                    break
            self._column_height[(x, z)] = new_h
        self._luminous_sources.discard(position)
        if immediate:
            self._invalidate_light_around(position)
        if track:
            self.deltas[position] = blocks.AIR
        if track:
            self.furnaces.pop(position, None)
        if immediate:
            if position in self.shown:
                self.hide_block(position)
            self.check_neighbors(position)
            self._refresh_light_neighbors(position)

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
    # Furnaces (simple block entities)
    # ------------------------------------------------------------------

    def get_furnace(self, position):
        pos = tuple(position)
        state = self.furnaces.get(pos)
        if state is None:
            state = {"input": None, "fuel": None, "output": None, "burn": 0.0, "burn_max": 0.0, "cook": 0.0}
            self.furnaces[pos] = state
        return state

    # ------------------------------------------------------------------
    # Lighting (simple)
    # ------------------------------------------------------------------

    def _invalidate_light_around(self, position, radius=8):
        x, y, z = position
        # cheap invalidation: clear cache in radius cube
        cache = self._light_cache
        for dx in xrange(-radius, radius + 1):
            for dy in xrange(-radius, radius + 1):
                for dz in xrange(-radius, radius + 1):
                    cache.pop((x + dx, y + dy, z + dz), None)

    def _sky_light(self, position):
        x, y, z = position
        h = self._column_height.get((x, z))
        if h is None:
            return 15
        if y > h:
            return 15
        # Soften shadows near open sky instead of going straight to black.
        for d in xrange(1, 5):
            for dx, dz in ((d, 0), (-d, 0), (0, d), (0, -d), (d, d), (d, -d), (-d, d), (-d, -d)):
                near = self._column_height.get((x + dx, z + dz))
                if near is not None and y > near:
                    return 14 - 2 * d
        return 2

    def open_sky(self, position):
        """Return whether nothing solid is above ``position``."""
        x, y, z = position
        height = self._column_height.get((x, z))
        return height is None or y > height

    def _block_light(self, position):
        # local sampling around luminous sources; cheap bounded check
        x, y, z = position
        best = 0
        # Check nearby source positions only (fast when few sources)
        for sx, sy, sz in self._luminous_sources:
            dx = abs(sx - x)
            dy = abs(sy - y)
            dz = abs(sz - z)
            dist = dx + dy + dz
            if dist > 14:
                continue
            lum = blocks.luminous(self.world.get((sx, sy, sz), blocks.AIR))
            val = lum - dist
            if val > best:
                best = val
                if best >= 15:
                    return 15
        return max(0, min(15, best))

    def get_light(self, position):
        pos = tuple(position)
        cached = self._light_cache.get(pos)
        if cached is not None:
            return cached
        val = max(self._sky_light(pos), self._block_light(pos))
        self._light_cache[pos] = val
        return val

    def light_for_face(self, position, normal):
        # sample the air/block cell the face points into
        x, y, z = position
        nx, ny, nz = normal
        return self.get_light((x + nx, y + ny, z + nz))

    def _refresh_light_neighbors(self, position, radius=4):
        # Refresh rendered blocks so lighting updates.
        x, y, z = position
        for dx in xrange(-radius, radius + 1):
            for dy in xrange(-radius, radius + 1):
                for dz in xrange(-radius, radius + 1):
                    pos = (x + dx, y + dy, z + dz)
                    if pos in self.shown:
                        block_id = self.world.get(pos)
                        if block_id is None:
                            continue
                        self._hide_block(pos)
                        if self.exposed(pos):
                            self.shown[pos] = block_id
                            self._show_block(pos, block_id)
                        else:
                            self.shown.pop(pos, None)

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

    def _face_shade(self, normal):
        if normal == (0, 1, 0):
            return 1.0
        if normal == (0, -1, 0):
            return 0.55
        if normal in ((-1, 0, 0), (1, 0, 0)):
            return 0.8
        return 0.7

    def _show_block(self, position, block_id):
        texture = blocks.texture(block_id)
        if texture is None:
            return
        x, y, z = position
        shape = blocks.shape(block_id)
        if shape == 'cube':
            vertices, tex, colors = self._cube_mesh(position, block_id, texture)
            if not vertices:
                return
        else:
            if shape == 'torch':
                vertices = torch_vertices(x, y, z)
                u0, v0, u1, _, _, v1 = tex_coord(*blocks.BLOCKS[block_id]['tex_spec'][0])[:6]
                du, dv = (u1 - u0) / 16.0, (v1 - v0) / 16.0
                # The stick's top is the 2x2 pixel square below its tip.
                a, b, c, d = u0 + 7 * du, v0 + 8 * dv, u0 + 9 * du, v0 + 10 * dv
                tex = list(texture[:8]) * 4 + [a, b, c, b, c, d, a, d]
                c = 255
            else:
                vertices = cross_vertices(x, y, z)
                tex = list(texture[:8]) * 4
                c = int(255 * self._brightness(self.get_light(position)))
            colors = [c, c, c, 255] * (len(vertices) // 3)
        batch = self.translucent_batch if block_id == blocks.WATER else self.batch
        self._shown[position] = batch.add(
            len(vertices) // 3,
            GL_QUADS,
            self.group,
            ("v3f/static", vertices),
            ("t2f/static", tex),
            ("c4B/static", colors),
        )

    @staticmethod
    def _brightness(light):
        return 0.25 + 0.75 * (light / 15.0)

    def _cube_mesh(self, position, block_id, texture):
        """Return vertices, texture coordinates and colors of the visible faces."""
        x, y, z = position
        cube = cube_vertices(x, y, z, 0.5)
        if block_id == blocks.WATER and self.world.get((x, y + 1, z)) != blocks.WATER:
            # The water surface sits slightly below the block's top.
            cube[1::3] = [y + 0.4 if vy > y else vy for vy in cube[1::3]]
        vertices, tex, colors = [], [], []
        for i, face in enumerate(FACES):
            if not self._face_visible(position, block_id, face):
                continue
            vertices += cube[i * 12:i * 12 + 12]
            tex += texture[i * 8:i * 8 + 8]
            shade = self._face_shade(face) * self._brightness(self.light_for_face(position, face))
            c = int(max(0, min(255, shade * 255)))
            colors += [c, c, c, 255] * 4
        return vertices, tex, colors

    def hide_block(self, position, immediate=True):
        """Remove a block's vertices from the batch (block stays in the world)."""
        self.shown.pop(position)
        if immediate:
            self._hide_block(position)
        else:
            self._enqueue(self._hide_block, position)

    def _hide_block(self, position):
        shown = self._shown.pop(position, None)
        if shown is not None:
            shown.delete()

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
