"""Builds the visible geometry of 16x16x16 sections with numpy.

Only faces that touch a non-opaque block are produced. Vertices carry light
for the world shader: red is block light, green sunlight and blue the shade.
"""

import numpy as np

from . import blocks, shapes
from .config import FACES
from .geometry import cube_vertices

# Same layout as OpenGL's GL_T2F_C4UB_V3F.
VERTEX = np.dtype([('uv', np.float32, 2), ('color', np.uint8, 4), ('position', np.float32, 3)])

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


class Mesher(object):
    def __init__(self, store):
        self.store = store
        self.opaque = np.zeros(256, bool)
        self.cubes = np.zeros(256, bool)
        self.hides_own = np.zeros(256, bool)
        self.liquid = np.zeros(256, bool)
        self.layer = np.zeros(256, bool)
        self.uv = np.zeros((256, 6, 4, 2), np.float32)
        self.fronts = np.zeros(256, bool)
        # Blocks whose shape comes from ``shapes``.
        self.models = np.zeros(256, bool)
        # Blocks that stop light without filling their cell.
        self.dark = np.zeros(256, bool)
        for block_id in blocks.BLOCKS:
            texture = blocks.texture(block_id)
            if texture is None:
                continue
            self.opaque[block_id] = blocks.is_opaque(block_id)
            self.hides_own[block_id] = blocks.hides_own_faces(block_id)
            self.liquid[block_id] = blocks.is_liquid(block_id)
            shape = blocks.shape(block_id)
            if shape in ('cube', 'layer'):
                self.cubes[block_id] = True
                self.layer[block_id] = shape == 'layer'
                self.uv[block_id] = np.array(texture, np.float32).reshape(6, 4, 2)
            else:
                self.models[block_id] = True
                self.dark[block_id] = blocks.opacity(block_id) == 15
            self.fronts[block_id] = block_id in shapes.FRONT_BLOCKS

    def build(self, chunk, section):
        """Return the (solid, water) vertex arrays of a section; either can be None."""
        bottom = section * 16
        own = chunk.block_array[bottom:bottom + 16]
        if not own.any():
            return None, None
        store = self.store
        # Below the world counts as opaque: nobody can look from there.
        ids = store.padded(chunk, 'block_array', bottom, bottom + 16, blocks.BEDROCK, 0)
        opaque = self.opaque[ids]
        if opaque.all():
            return None, None
        core = ids[1:-1, 1:-1, 1:-1]
        own_meta = chunk.meta_array[bottom:bottom + 16]
        cubes = self.cubes[core]
        hides = self.hides_own[core]
        cells, faces = [], []
        for i, (dx, dy, dz) in enumerate(FACES):
            beside = (slice(1 + dy, 17 + dy), slice(1 + dz, 17 + dz), slice(1 + dx, 17 + dx))
            visible = cubes & ~opaque[beside] & ~(hides & (ids[beside] == core))
            found = np.flatnonzero(visible)
            cells.append(found)
            faces.append(np.full(found.size, i))
        cells, faces = np.concatenate(cells), np.concatenate(faces)
        ids, opaque = ids.ravel(), opaque.ravel()
        sky = store.padded(chunk, 'sky_array', bottom, bottom + 16, 0, 15).ravel()
        glow = store.padded(chunk, 'glow_array', bottom, bottom + 16, 0, 0).ravel()
        origin = (chunk.x * 16, bottom, chunk.z * 16)

        dark = self.dark[ids]
        if dark.any():
            sky, glow = self._brighten(sky, dark), self._brighten(glow, dark)

        solid, water = [], None
        if cells.size:
            quads, kinds = self._cube_faces(cells, faces, ids, own_meta, opaque, sky, glow, origin)
            wet = kinds == blocks.WATER
            if wet.any():
                water = quads[wet].ravel()
                quads = quads[~wet]
            solid.append(quads.ravel())
        models = np.flatnonzero(self.models[core])
        if models.size:
            solid += self._shapes(models, core, own_meta, ids, sky, glow, origin)
        solid = np.concatenate(solid) if solid else None
        return solid if solid is not None and solid.size else None, water

    @staticmethod
    def _brighten(levels, dark):
        """Give dark cells the light of their brightest neighbor."""
        wide = np.pad(levels.reshape(18, 18, 18), 1)
        best = np.maximum.reduce([
            wide[1 + dy:19 + dy, 1 + dz:19 + dz, 1 + dx:19 + dx] for dx, dy, dz in FACES])
        return np.where(dark, best.ravel(), levels)

    def _cube_faces(self, cells, faces, ids, own_meta, opaque, sky, glow, origin):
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
        depth[flat] = 0
        counted[flat] = False
        count = 1 + counted.sum(-1)
        color = np.empty(walls.shape[:2] + (4,), np.uint8)
        for channel, levels in ((0, glow), (1, sky)):
            total = levels[front][:, None] + (levels[around] * counted).sum(-1)
            color[..., channel] = total / count * 17
        color[..., 2] = FACE_SHADE[faces][:, None] * CORNER_SHADE[depth] * 255
        color[..., 3] = 255

        position = _CUBE[faces] + np.stack((x, y, z), -1)[:, None, :]
        for lowered, amount in (
            # The water surface sits slightly below the block's top.
            ((kinds == blocks.WATER) & (ids[padded + 324] != blocks.WATER), 0.1),
            (self.layer[kinds], 0.875),
        ):
            if lowered.any():
                position[..., 1] -= np.where(
                    lowered[:, None] & (_CUBE[faces][..., 1] > 0), amount, 0)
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

    def _shapes(self, cells, core, own_meta, ids, sky, glow, origin):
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
            part['color'][..., 3] = 255
            result.append(part.ravel())
        return result
