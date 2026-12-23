"""Builds the visible geometry of 16x16x16 sections with numpy.

Only faces that touch a non-opaque block are produced. Vertices carry light
for the world shader: red is block light, green sunlight and blue the shade.
"""

import numpy as np

from . import blocks, shapes, sight
from .config import FACES
from .fluids import FALLING
from .geometry import cube_vertices

# Same layout as OpenGL's GL_T2F_C4UB_V3F.
VERTEX = np.dtype([('uv', np.float32, 2), ('color', np.uint8, 4), ('position', np.float32, 3)])

# How many layers of leaves are seen through before the solid ones.
LEAF_LAYERS = 3

# What meshes read of the cells of a chunk, and what they take below and above the world.
# Below it counts as opaque: nobody can look from there.
AROUND = {'block_array': (blocks.BEDROCK, 0), 'meta_array': (0, 0), 'sky_array': (0, 15), 'glow_array': (0, 0)}

# Shade of each face, in the order of FACES.
FACE_SHADE = np.array(shapes.SIDE_SHADE)
# Corner shade by number of opaque blocks touching it.
CORNER_SHADE = np.array((1.0, 0.8, 0.62, 0.45))

_CUBE = np.array(cube_vertices(0, 0, 0, 0.5), np.float32).reshape(6, 4, 3)


def _offset(dx, dy, dz):
    """Index offset in an array padded to 18x18 layers."""
    return dy * 324 + dz * 18 + dx


_FRONT = np.array([_offset(*face) for face in FACES])


def _corner_offsets():
    """For each face vertex: two side cells and a corner cell around it."""
    result = np.empty((6, 4, 3), np.int64)
    for i, normal in enumerate(FACES):
        first, second = [a for a in range(3) if not normal[a]]
        for v in range(4):
            sign = np.sign(_CUBE[i, v])
            for k, used in enumerate(((first,), (second,), (first, second))):
                result[i, v, k] = _offset(*[
                    int(normal[a] + (sign[a] if a in used else 0)) for a in range(3)])
    return result


_CORNERS = _corner_offsets()


def _front_faces():
    """For each state of a block with a front, which face's texture goes where."""
    result = np.tile(np.arange(6), (4, 1))
    # Faces towards north, east, south and west, in the order of FACES.
    around = [5, 3, 4, 2]
    for meta in range(4):
        for turn in range(4):
            result[meta, around[turn]] = around[(turn - meta) % 4]
    return result


_FRONT_FACES = _front_faces()


def _around(cells):
    """Add up the four cells around each corner of some layers."""
    cells = cells.astype(np.float32)
    rows = cells[:, :-1] + cells[:, 1:]
    return rows[:, :, :-1] + rows[:, :, 1:]


class Mesher(object):
    def __init__(self, store):
        self.store = store
        self.opaque = np.zeros(256, bool)
        self.cubes = np.zeros(256, bool)
        self.hides_own = np.zeros(256, bool)
        self.liquid = np.zeros(256, bool)
        self.solid = np.zeros(256, bool)
        self.layer = np.zeros(256, bool)
        self.uv = np.zeros((256, 6, 4, 2), np.float32)
        self.fronts = np.zeros(256, bool)
        # Blocks whose shape comes from ``shapes``.
        self.models = np.zeros(256, bool)
        # Blocks that stop light without filling their cell.
        self.dark = np.zeros(256, bool)
        # The ones that are seen through, drawn with the water.
        self.clear = np.zeros(256, bool)
        self.clear[blocks.NETHER_PORTAL] = True
        # Colored by biome: 1 like grass, 2 like leaves. Only the top of grass blocks.
        self.tinted = np.zeros(256, np.uint8)
        self.tinted[[blocks.GRASS, blocks.TALL_GRASS, blocks.FERN]] = 1
        self.tinted[[blocks.LEAVES, blocks.VINE]] = 2
        # Blocks of leaves: solid with fast graphics.
        self.leaves = np.zeros(256, bool)
        self.leaves[list(blocks.LEAF_BLOCKS)] = True
        self.fast = False
        for block_id in blocks.BLOCKS:
            texture = blocks.texture(block_id)
            if texture is None:
                continue
            self.opaque[block_id] = blocks.is_opaque(block_id)
            self.hides_own[block_id] = blocks.hides_own_faces(block_id)
            self.liquid[block_id] = blocks.is_liquid(block_id)
            self.solid[block_id] = blocks.is_solid(block_id)
            shape = blocks.shape(block_id)
            if shape in ('cube', 'layer'):
                self.cubes[block_id] = True
                self.layer[block_id] = shape == 'layer'
                self.uv[block_id] = np.array(texture, np.float32).reshape(6, 4, 2)
            else:
                self.models[block_id] = True
                self.dark[block_id] = blocks.opacity(block_id) == 15
            self.fronts[block_id] = block_id in shapes.FRONT_BLOCKS

    def set_fast(self, fast):
        """Hide the faces behind leaves, which are drawn solid, or not."""
        self.fast = fast
        self.opaque[self.leaves] = fast

    def passages(self, chunk, section):
        """Return which sides of a section can be seen from which: see ``sight``."""
        return sight.passages(~self.opaque[chunk.block_array[section * 16:section * 16 + 16]])

    def build(self, chunk, section):
        """Return the vertex arrays of a section: the solid ones and the one of water. Any of them can be None.

        The solid ones are the faces that look to each side, in the order of FACES, and then what isn't a cube.
        """
        bottom = section * 16
        own = chunk.block_array[bottom:bottom + 16]
        nothing = (None,) * (len(FACES) + 1), None
        if not own.any():
            return nothing
        store = self.store
        ids = store.padded(chunk, 'block_array', bottom, bottom + 16, *AROUND['block_array'])
        opaque = self.opaque[ids]
        if opaque.all():
            return nothing
        core = ids[1:-1, 1:-1, 1:-1]
        own_meta = chunk.meta_array[bottom:bottom + 16]
        cubes = self.cubes[core]
        hides = self.hides_own[core]
        besides = [(slice(1 + dy, 17 + dy), slice(1 + dz, 17 + dz), slice(1 + dx, 17 + dx)) for dx, dy, dz in FACES]
        # Leaves deep inside of others are drawn solid: a forest would be dozens of layers seen through each other.
        # Each turn leaves out one more layer; those of the sections beside may be deep too, but it isn't known here.
        inner = self.leaves[ids]
        for _ in range(LEAF_LAYERS if inner.any() else 0):
            covered, deeper = inner | opaque, np.zeros_like(inner)
            deeper[1:-1, 1:-1, 1:-1] = inner[1:-1, 1:-1, 1:-1] & np.logical_and.reduce([covered[b] for b in besides])
            inner = deeper
        hidden = opaque | inner
        cells, faces = [], []
        for i, beside in enumerate(besides):
            visible = cubes & ~hidden[beside] & ~(hides & (ids[beside] == core))
            if i == 0:
                # The surface of a liquid is below the top of its cell.
                visible |= self.liquid[core] & (ids[beside] != core)
            found = np.flatnonzero(visible)
            cells.append(found)
            faces.append(np.full(found.size, i))
        cells, faces = np.concatenate(cells), np.concatenate(faces)
        surface = self._surface(chunk, bottom, ids, core)
        ids, opaque = ids.ravel(), opaque.ravel()
        sky = store.padded(chunk, 'sky_array', bottom, bottom + 16, *AROUND['sky_array']).ravel()
        glow = store.padded(chunk, 'glow_array', bottom, bottom + 16, *AROUND['glow_array']).ravel()
        origin = (chunk.x * 16, bottom, chunk.z * 16)

        dark = self.dark[ids]
        if dark.any():
            sky, glow = self._brighten(sky, dark), self._brighten(glow, dark)

        solid, others, water = [None] * len(FACES), [], []
        if cells.size:
            quads, kinds = self._cube_faces(cells, faces, ids, own_meta, opaque, sky, glow, origin, surface,
                                            chunk.biomes)
            # See ``shader``: 64 more than other leaves.
            quads['color'][inner[1:-1, 1:-1, 1:-1].ravel()[cells], :, 3] += 64
            wet = kinds == blocks.WATER
            if wet.any():
                water.append(quads[wet].ravel())
                quads, faces = quads[~wet], faces[~wet]
            # They are already in the order of FACES.
            solid = np.split(quads, np.searchsorted(faces, np.arange(1, len(FACES))))
        models = np.flatnonzero(self.models[core])
        if models.size:
            clear = self.clear[core.ravel()[models]]
            for found, parts in ((models[~clear], others), (models[clear], water)):
                parts += self._shapes(found, core, own_meta, ids, sky, glow, origin, opaque,
                                      lambda: store.padded(chunk, 'meta_array', bottom, bottom + 16,
                                                           *AROUND['meta_array']).ravel(),
                                      chunk.biomes)
        others, water = [np.concatenate(parts) if parts else None for parts in (others, water)]
        return tuple(quads.ravel() if quads is not None and quads.size else None for quads in (*solid, others)), water

    def _surface(self, chunk, bottom, ids, core):
        """Return the height of each liquid at the corners of the cells.

        It is indexed by [block ID][y, z, x], or None without liquids. Corners
        average the cells around them, so that the surface slopes.
        """
        kinds = np.unique(core[self.liquid[core]]).tolist()
        if not kinds:
            return None
        meta = self.store.padded(chunk, 'meta_array', bottom, bottom + 16, *AROUND['meta_array'])[1:17]
        still = (meta == 0) | (meta >= FALLING)
        missing = np.where(still, 1, meta.astype(np.int16) + 1) / 9.0
        empty = ~self.solid[ids[1:17]]
        result = np.ones((max(kinds) + 1, 16, 17, 17), np.float32)
        for kind in kinds:
            same = ids == kind
            # Strong cells count more; walls don't count.
            weight = np.where(same[1:17], np.where(still, 11, 1), empty)
            gap = weight * np.where(same[1:17], missing, 1.0)
            result[kind] = np.where(_around(same[2:]) > 0, 1.0, 1 - _around(gap) / np.maximum(_around(weight), 1))
        return result

    @staticmethod
    def _brighten(levels, dark):
        """Give dark cells the light of their brightest neighbor."""
        wide = np.pad(levels.reshape(18, 18, 18), 1)
        best = np.maximum.reduce([
            wide[1 + dy:19 + dy, 1 + dz:19 + dz, 1 + dx:19 + dx] for dx, dy, dz in FACES])
        return np.where(dark, best.ravel(), levels)

    def _tint(self, kinds, biomes, z, x):
        """Return the alpha of some vertices: which biome color they take, or 255 for none."""
        tinted = self.tinted[kinds]
        alpha = np.where(tinted > 0, biomes[z, x] + (tinted == 2) * 16, 255)
        leaves = self.leaves[kinds]
        return np.where(leaves, np.where(tinted > 0, alpha + 48, 96), alpha).astype(np.uint8)

    def _cube_faces(self, cells, faces, ids, own_meta, opaque, sky, glow, origin, surface, biomes):
        y, z, x = cells >> 8, cells >> 4 & 15, cells & 15
        padded = _offset(x + 1, y + 1, z + 1)
        kinds = ids[padded]
        front = padded + _FRONT[faces]

        around = padded[:, None, None] + _CORNERS[faces]
        walls = opaque[around]
        # The corner cell is hidden when both sides are opaque.
        closed = walls[..., 0] & walls[..., 1]
        depth = np.where(closed, 3, walls.sum(-1))
        counted = ~walls
        counted[..., 2] &= ~closed
        # Liquids are lit evenly.
        flat = self.liquid[kinds]
        # Under a roof, the surface takes the light of its own cell.
        front = np.where(flat & (faces == 0) & opaque[front], padded, front)
        depth[flat] = 0
        counted[flat] = False
        count = 1 + counted.sum(-1)
        color = np.empty(walls.shape[:2] + (4,), np.uint8)
        for channel, levels in ((0, glow), (1, sky)):
            total = levels[front][:, None] + (levels[around] * counted).sum(-1)
            color[..., channel] = total / count * 17
        color[..., 2] = FACE_SHADE[faces][:, None] * CORNER_SHADE[depth] * 255
        tint = self._tint(kinds, biomes, z, x)
        # Only the top of a grass block, since its sides are mostly dirt.
        tint[(kinds == blocks.GRASS) & (faces != 0)] = 255
        color[..., 3] = tint[:, None]

        position = _CUBE[faces] + np.stack((x, y, z), -1)[:, None, :]
        corners = _CUBE[faces]
        layer = self.layer[kinds]
        if layer.any():
            position[..., 1] -= np.where(layer[:, None] & (corners[..., 1] > 0), 0.875, 0)
        if flat.any():
            heights = surface[np.where(flat, kinds, 0)[:, None], y[:, None], z[:, None] + (corners[..., 2] > 0),
                              x[:, None] + (corners[..., 0] > 0)]
            position[..., 1] -= np.where(flat[:, None] & (corners[..., 1] > 0), 1 - heights, 0)
        quads = np.empty(color.shape[:2], VERTEX)
        fronts = self.fronts[kinds]
        if fronts.any():
            turned = _FRONT_FACES[own_meta[y, z, x] & 3, faces]
            quads['uv'] = self.uv[kinds, np.where(fronts, turned, faces)]
        else:
            quads['uv'] = self.uv[kinds, faces]
        quads['color'] = color
        quads['position'] = position + np.array(origin)
        # Split each quad along the diagonal that keeps corner shadows even.
        turned = depth[:, 0] + depth[:, 2] > depth[:, 1] + depth[:, 3]
        quads[turned] = np.roll(quads[turned], -1, axis=1)
        return quads, kinds

    @staticmethod
    def _wire_links(cells, ids, opaque, meta):
        """Return the look bits of some wires: see ``shapes.wire_links``."""
        here = _offset((cells & 15) + 1, (cells >> 8) + 1, (cells >> 4 & 15) + 1)
        looks = np.zeros(cells.size, np.int64)
        joins = np.zeros(256, bool)
        joins[list(shapes.WIRE_JOINS)] = True
        for turn, (dx, dz) in enumerate(shapes.DIRECTIONS):
            beside = here + _offset(dx, 0, dz)
            kinds, wall = ids[beside], opaque[beside]
            climbs = wall & ~opaque[here + 324] & (ids[beside + 324] == blocks.REDSTONE_WIRE)
            joined = joins[kinds] | climbs | (~wall & (ids[beside - 324] == blocks.REDSTONE_WIRE)) | (
                (kinds == blocks.REPEATER) & ((meta[beside] - turn) % 2 == 0))
            looks |= joined.astype(np.int64) << 16 + turn | climbs.astype(np.int64) << 20 + turn
        return looks

    def _shapes(self, cells, core, own_meta, ids, sky, glow, origin, opaque, get_meta, biomes):
        """Return the vertices of blocks that are not cubes, grouped by look."""
        kinds = core.ravel()[cells]
        looks = kinds.astype(np.int64) | own_meta.ravel()[cells].astype(np.int64) << 8
        linking = np.flatnonzero(shapes.LINKING[kinds])
        if linking.size:
            here = cells[linking]
            around = _offset((here & 15) + 1, (here >> 8) + 1, (here >> 4 & 15) + 1)
            for turn, (dx, dz) in enumerate(shapes.DIRECTIONS):
                joined = shapes.JOINS[kinds[linking], ids[around + _offset(dx, 0, dz)]]
                looks[linking] |= joined.astype(np.int64) << 16 + turn
        wires = np.flatnonzero(kinds == blocks.REDSTONE_WIRE)
        if wires.size:
            looks[wires] |= self._wire_links(cells[wires], ids, opaque, get_meta())
        result = []
        for look in np.unique(looks).tolist():
            vertices, uv, shades = shapes.mesh(look & 255, look >> 8 & 255, look >> 16)
            found = cells[looks == look]
            y, z, x = found >> 8, found >> 4 & 15, found & 15
            padded = _offset(x + 1, y + 1, z + 1)
            part = np.empty((found.size, len(vertices)), VERTEX)
            part['uv'] = uv
            part['position'] = vertices + (np.stack((x, y, z), -1) + np.array(origin))[:, None, :]
            part['color'][..., 0] = (glow[padded] * 17)[:, None]
            part['color'][..., 1] = (sky[padded] * 17)[:, None]
            part['color'][..., 2] = shades * 255
            part['color'][..., 3] = self._tint(np.full(found.size, look & 255), biomes, z, x)[:, None]
            result.append(part.ravel())
        return result
