"""World storage, generation, visibility and rendering queue."""

import time
from collections import deque

import pyglet
from pyglet import image
from pyglet.gl import GL_QUADS
from pyglet.graphics import TextureGroup

from . import blocks, lighting
from .config import FACES, SEA_LEVEL, SECTOR_SIZE, TEXTURE_PATH, TICKS_PER_SEC, WORLD_HEIGHT
from .geometry import cross_vertices, cube_vertices, tex_coord, torch_vertices
from .terrain import (
    BIRCH_FOREST, DESERT, SNOWY, biome_at, hash2, is_bedrock, noise2, ore_for, terrain_height,
)
from .utils import sectorize, nearby_sectors, xrange


# Current terrain rules. Version 1 had no biomes or plants.
GENERATOR = 2

# Corner shade by number of opaque blocks touching it.
CORNER_SHADE = (1.0, 0.8, 0.62, 0.45)


def _face_corners():
    """For each face, list the cells around each of its four vertices.

    Every vertex has two side cells and a corner cell in front of the face,
    given as offsets from the block.
    """
    cube = cube_vertices(0, 0, 0, 1)
    faces = []
    for i, normal in enumerate(FACES):
        axes = [a for a in range(3) if not normal[a]]
        corners = []
        for v in range(4):
            sign = cube[(i * 4 + v) * 3:(i * 4 + v) * 3 + 3]
            sides = []
            for used in ((axes[0],), (axes[1],), axes):
                sides.append(tuple(normal[a] + (sign[a] if a in used else 0) for a in range(3)))
            corners.append(tuple(sides))
        faces.append(tuple(corners))
    return tuple(faces)


FACE_CORNERS = _face_corners()


class Model(object):
    """Stores block IDs and manages sector-based rendering."""

    def __init__(self, texture_path=TEXTURE_PATH, texture_group=None, deltas=None, generate=True,
                 generator=GENERATOR):
        self.batch = pyglet.graphics.Batch()
        # Water is drawn last, blended over everything else.
        self.translucent_batch = pyglet.graphics.Batch()
        if texture_group is not None:
            self.group = texture_group
        else:
            self.group = TextureGroup(image.load(texture_path).get_texture())
        self._set_nearest_filter()
        # Version of the terrain rules, so old worlds keep their shape.
        self.generator = generator

        # position -> block ID
        self.world = {}

        # position -> block ID (only blocks currently drawn)
        self.shown = {}

        # position -> pyglet vertex list
        self._shown = {}

        # sector -> list of positions
        self.sectors = {}

        # Positions whose mesh must be brought up to date with ``shown``.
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

        # (x, z) -> y of the highest block that dims light.
        self._column_height = {}
        # Same, for trees reaching into sectors that do not exist yet.
        self._early_height = {}
        self.light = lighting.LightMap(self.world, self._column_height)
        self._luminous_sources = set()
        self._unlit_sectors = []
        self._lit_sectors = set()
        # Blocks generated inside sectors that were already lit.
        self._spilled = []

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
        self.light_new_sectors()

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
        self._unlit_sectors.append(sector)

    def light_new_sectors(self, limit=None):
        """Light generated sectors (up to ``limit``). Return whether any are left."""
        # Later generation can add leaves to sectors that were already lit.
        for spilled in self._spilled:
            self.light.update(*spilled)
        self._spilled = []
        count = len(self._unlit_sectors) if limit is None else limit
        for sector in self._unlit_sectors[:count]:
            self._lit_sectors.add(sector)
            self.light.light_sector(
                sector, [p for p in self._luminous_sources if sectorize(p) == sector])
        del self._unlit_sectors[:count]
        return bool(self._unlit_sectors)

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
        self.light_new_sectors()

    def _generate_column(self, x, z):
        """Generate one vertical column of terrain (Minecraft 1.0-inspired)."""
        height = terrain_height(x, z)
        self._column_height[(x, z)] = max(height, self._early_height.pop((x, z), 0))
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

        if self.generator >= 2:
            self._decorate_column(x, height, z)
            return

        # Simple deterministic trees on grass above sea level.
        n = hash2(x, z)
        if height > SEA_LEVEL and (n % 97 == 0) and self.world.get((x, height, z)) == blocks.GRASS:
            self._grow_tree(x, height, z, 4 + (n % 2), blocks.OAK_LOG, blocks.LEAVES)

    def _grow_tree(self, x, height, z, trunk_height, log, leaves):
        for y in xrange(height + 1, min(height + 1 + trunk_height, WORLD_HEIGHT - 2)):
            self.add_block((x, y, z), log, immediate=False)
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
                        self.add_block(pos, leaves, immediate=False)
        self.add_block((x, top + 1, z), leaves, immediate=False)

    def _grow_spruce(self, x, height, z, trunk_height):
        """Grow a conical tree: rings of leaves that widen downwards."""
        for y in xrange(height + 1, height + 1 + trunk_height):
            self.add_block((x, y, z), blocks.SPRUCE_LOG, immediate=False)
        top = height + 1 + trunk_height
        for level in xrange(trunk_height - 1):
            radius = 0 if level == 0 else 1 + (level // 2) % 2 if level < 5 else 2 - level % 2
            for dx in xrange(-radius, radius + 1):
                for dz in xrange(-radius, radius + 1):
                    pos = (x + dx, top - level, z + dz)
                    if radius and abs(dx) == radius and abs(dz) == radius:
                        continue
                    if pos not in self.world:
                        self.add_block(pos, blocks.SPRUCE_LEAVES, immediate=False)

    def _decorate_column(self, x, height, z):
        """Add biome surface, trees and plants to a generated column."""
        n = hash2(x, z)
        biome = biome_at(x, z)

        def put(y, block_id):
            self.add_block((x, y, z), block_id, immediate=False)

        if height < SEA_LEVEL:
            # Clay patches on the bottom of lakes.
            if noise2(x * 0.15 + 300, z * 0.15 - 300) > 0.72 and height > 5:
                put(height, blocks.CLAY)
            return
        if biome == DESERT:
            for y in xrange(height - 2, height + 1):
                put(y, blocks.SAND)
            for y in xrange(height - 5, height - 2):
                put(y, blocks.SANDSTONE)
            if height > SEA_LEVEL:
                if n % 180 == 0:
                    for y in xrange(height + 1, height + 2 + n // 180 % 3):
                        put(y, blocks.CACTUS)
                elif n % 90 == 1:
                    put(height + 1, blocks.DEAD_BUSH)
                return
        if height == SEA_LEVEL:
            near_water = any(terrain_height(x + dx, z + dz) < SEA_LEVEL
                             for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            if near_water and n % 6 == 0:
                for y in xrange(height + 1, height + 2 + n // 6 % 3):
                    put(y, blocks.SUGAR_CANE)
            return

        above = height + 1
        if (x, above, z) in self.world:
            return
        roll = n // 97
        if n % 97 == 0:
            if biome == SNOWY:
                self._grow_spruce(x, height, z, 6 + roll % 3)
            elif biome == BIRCH_FOREST and roll % 4:
                self._grow_tree(x, height, z, 5 + roll % 2, blocks.BIRCH_LOG, blocks.BIRCH_LEAVES)
            else:
                self._grow_tree(x, height, z, 4 + roll % 2, blocks.OAK_LOG, blocks.LEAVES)
            return
        roll = n % 1000
        if biome == SNOWY:
            put(above, blocks.FERN if roll < 25 else blocks.SNOW_LAYER)
        elif roll < 90:
            put(above, blocks.TALL_GRASS)
        elif roll < 98:
            put(above, blocks.DANDELION)
        elif roll < 105:
            put(above, blocks.POPPY)
        elif roll < 107:
            put(above, blocks.BROWN_MUSHROOM)
        elif roll < 109:
            put(above, blocks.RED_MUSHROOM)
        elif noise2(x * 0.4 + 70, z * 0.4 + 70) > 0.93 and n % 5 == 0:
            put(above, blocks.PUMPKIN if noise2(x * 0.02, z * 0.02) > 0.5 else blocks.MELON)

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
        world, opaque = self.world, blocks.OPAQUE
        block_id = world[position]
        x, y, z = position
        # Runs for every block of a new sector, so it avoids extra calls.
        for dx, dy, dz in FACES:
            neighbor = world.get((x + dx, y + dy, z + dz))
            if neighbor not in opaque and (
                    neighbor != block_id or not blocks.hides_own_faces(block_id)):
                return True
        return False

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
        sector = sectorize(position)
        self.sectors.setdefault(sector, []).append(position)
        x, y, z = position
        heights = self._column_height if sector in self.generated_sectors else self._early_height
        old_height = new_height = heights.get((x, z), 0)
        if y > old_height and blocks.opacity(block_id) > 0:
            heights[(x, z)] = new_height = y
        if blocks.luminous(block_id) > 0:
            self._luminous_sources.add(position)
        if not immediate and sector in self._lit_sectors:
            self._spilled.append((position, old_height, new_height))
        if track:
            self.deltas[position] = block_id
        if immediate:
            if self.exposed(position):
                self.show_block(position)
            self.check_neighbors(position)
            self._relight(position, old_height, new_height)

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
        old_height = new_height = self._column_height.get((x, z), 0)
        if old_height == y:
            new_height = y - 1
            while new_height > 0 and not blocks.opacity(self.world.get((x, new_height, z))):
                new_height -= 1
            self._column_height[(x, z)] = new_height
        self._luminous_sources.discard(position)
        if not immediate and sector in self._lit_sectors:
            self._spilled.append((position, old_height, new_height))
        if track:
            self.deltas[position] = blocks.AIR
        if track:
            self.furnaces.pop(position, None)
        if immediate:
            if position in self.shown:
                self.hide_block(position)
            self.check_neighbors(position)
            self._relight(position, old_height, new_height)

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
    # Lighting
    # ------------------------------------------------------------------

    def open_sky(self, position):
        """Return whether nothing above ``position`` blocks the sun."""
        x, y, z = position
        height = self._column_height.get((x, z))
        return height is None or y > height

    def _relight(self, position, old_height, new_height):
        """Update light after an edit and rebuild the meshes it touches."""
        changed = self.light.update(position, old_height, new_height)
        shown = self.shown
        near, far = set(), set()
        x, y, z = position
        for cx, cy, cz in changed:
            # Blocks next to the edit are rebuilt now, the rest over some frames.
            group = near if abs(cx - x) + abs(cy - y) + abs(cz - z) <= 3 else far
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for dz in (-1, 0, 1):
                        cell = (cx + dx, cy + dy, cz + dz)
                        if cell in shown:
                            group.add(cell)
        for cell in near:
            self._sync_block(cell)
        self.queue.extend(far - near)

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
            self.queue.append(position)

    def _face_shade(self, normal):
        if normal == (0, 1, 0):
            return 1.0
        if normal == (0, -1, 0):
            return 0.55
        if normal in ((-1, 0, 0), (1, 0, 0)):
            return 0.8
        return 0.7

    def _sync_block(self, position):
        """Rebuild or remove a block's mesh according to ``shown``."""
        block_id = self.shown.get(position)
        if block_id is None:
            self._hide_block(position)
        else:
            self._show_block(position, block_id)

    def _show_block(self, position, block_id):
        self._hide_block(position)
        texture = blocks.texture(block_id)
        if texture is None:
            return
        x, y, z = position
        shape = blocks.shape(block_id)
        if shape in ('cube', 'layer'):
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
            else:
                vertices = cross_vertices(x, y, z)
                tex = list(texture[:8]) * 4
            colors = self._vertex_light(self.light.block_at(position), self.light.sky_at(position),
                                        1.0) * (len(vertices) // 3)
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
    def _vertex_light(block, sky, shade):
        """Pack light into a vertex color, as the world shader expects it."""
        return [int(block * 17), int(sky * 17), int(shade * 255), 255]

    def _face_colors(self, position, index, shade, smooth):
        """Return the light of a face's four corners and how open each one is."""
        x, y, z = position
        nx, ny, nz = FACES[index]
        light = self.light
        front = (x + nx, y + ny, z + nz)
        block, sky = light.block_at(front), light.sky_at(front)
        if not smooth:
            return [self._vertex_light(block, sky, shade)] * 4, (0, 0, 0, 0)
        world, opaque = self.world, blocks.OPAQUE
        samples = {}
        colors, closed = [], []
        for corner in FACE_CORNERS[index]:
            total_block, total_sky, count, walls = block, sky, 1, 0
            for offset in corner:
                if walls == 2 and offset is corner[2]:
                    # The corner cell is hidden behind both sides.
                    walls = 3
                    break
                sample = samples.get(offset)
                if sample is None:
                    cell = (x + offset[0], y + offset[1], z + offset[2])
                    if world.get(cell) in opaque:
                        sample = False
                    else:
                        sample = (light.block_at(cell), light.sky_at(cell))
                    samples[offset] = sample
                if sample is False:
                    walls += 1
                else:
                    total_block += sample[0]
                    total_sky += sample[1]
                    count += 1
            colors.append(self._vertex_light(total_block / count, total_sky / count,
                                             shade * CORNER_SHADE[walls]))
            closed.append(walls)
        return colors, closed

    def _cube_mesh(self, position, block_id, texture):
        """Return vertices, texture coordinates and colors of the visible faces."""
        x, y, z = position
        cube = cube_vertices(x, y, z, 0.5)
        if block_id == blocks.WATER and self.world.get((x, y + 1, z)) != blocks.WATER:
            # The water surface sits slightly below the block's top.
            cube[1::3] = [y + 0.4 if vy > y else vy for vy in cube[1::3]]
        elif blocks.shape(block_id) == 'layer':
            cube[1::3] = [y - 0.375 if vy > y else vy for vy in cube[1::3]]
        vertices, tex, colors = [], [], []
        for i, face in enumerate(FACES):
            if not self._face_visible(position, block_id, face):
                continue
            corners, closed = self._face_colors(
                position, i, self._face_shade(face), not blocks.is_liquid(block_id))
            # Split the quad along the diagonal that keeps corner shadows even.
            first = 1 if closed[0] + closed[2] > closed[1] + closed[3] else 0
            for v in (first, first + 1, first + 2, (first + 3) % 4):
                vertices += cube[i * 12 + v * 3:i * 12 + v * 3 + 3]
                tex += texture[i * 8 + v * 2:i * 8 + v * 2 + 2]
                colors += corners[v]
        return vertices, tex, colors

    def hide_block(self, position, immediate=True):
        """Remove a block's vertices from the batch (block stays in the world)."""
        self.shown.pop(position)
        if immediate:
            self._hide_block(position)
        else:
            self.queue.append(position)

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

    def process_queue(self):
        """Process queued work with a small per-frame time budget."""
        start = time.perf_counter()
        while self.queue and time.perf_counter() - start < 1.0 / TICKS_PER_SEC:
            self._sync_block(self.queue.popleft())

    def process_entire_queue(self):
        """Process all queued work without a time budget."""
        while self.queue:
            self._sync_block(self.queue.popleft())
