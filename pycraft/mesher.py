"""Builds the visible geometry of 16x16x16 sections with numpy.

Only faces that touch a non-opaque block are produced. Vertices carry light
for the world shader: red is block light, green sunlight and blue the shade.
"""

import numpy as np

from . import blocks
from .config import FACES
from .geometry import cross_vertices, cube_vertices, tex_coord, torch_vertices

# Same layout as OpenGL's GL_T2F_C4UB_V3F.
VERTEX = np.dtype([('uv', np.float32, 2), ('color', np.uint8, 4), ('position', np.float32, 3)])

# Shade of each face, in the order of FACES.
FACE_SHADE = np.array((1.0, 0.55, 0.8, 0.8, 0.7, 0.7))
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


def _plant_template(block_id, shape, texture):
    """Return positions and texture coordinates of a block that is not a cube."""
    if shape == 'torch':
        u0, v0, u1, _, _, v1 = tex_coord(*blocks.BLOCKS[block_id]['tex_spec'][0])[:6]
        du, dv = (u1 - u0) / 16.0, (v1 - v0) / 16.0
        # The stick's top is the 2x2 pixel square below its tip.
        a, b, c, d = u0 + 7 * du, v0 + 8 * dv, u0 + 9 * du, v0 + 10 * dv
        vertices, uv = torch_vertices(0, 0, 0), list(texture[:8]) * 4 + [a, b, c, b, c, d, a, d]
    else:
        vertices, uv = cross_vertices(0, 0, 0), list(texture[:8]) * 4
    return (np.array(vertices, np.float32).reshape(-1, 3), np.array(uv, np.float32).reshape(-1, 2))


class Mesher(object):
    def __init__(self, store):
        self.store = store
        self.opaque = np.zeros(256, bool)
        self.cubes = np.zeros(256, bool)
        self.hides_own = np.zeros(256, bool)
        self.liquid = np.zeros(256, bool)
        self.layer = np.zeros(256, bool)
        self.uv = np.zeros((256, 6, 4, 2), np.float32)
        self.templates = {}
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
                self.templates[block_id] = _plant_template(block_id, shape, texture)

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

        solid, water = [], None
        if cells.size:
            quads, kinds = self._cube_faces(cells, faces, ids, opaque, sky, glow, origin)
            wet = kinds == blocks.WATER
            if wet.any():
                water = quads[wet].ravel()
                quads = quads[~wet]
            solid.append(quads.ravel())
        for block_id in np.unique(core[~cubes]).tolist():
            if block_id in self.templates:
                solid.append(self._plants(block_id, core, sky, glow, origin))
        solid = np.concatenate(solid) if solid else None
        return solid if solid is not None and solid.size else None, water

    def _cube_faces(self, cells, faces, ids, opaque, sky, glow, origin):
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
        quads['uv'] = self.uv[kinds, faces]
        quads['color'] = color
        quads['position'] = position + np.array(origin)
        # Split each quad along the diagonal that keeps corner shadows even.
        turned = depth[:, 0] + depth[:, 2] > depth[:, 1] + depth[:, 3]
        quads[turned] = np.roll(quads[turned], -1, axis=1)
        return quads, kinds

    def _plants(self, block_id, core, sky, glow, origin):
        vertices, uv = self.templates[block_id]
        y, z, x = np.nonzero(core == block_id)
        padded = _offset(x + 1, y + 1, z + 1)
        result = np.empty((x.size, len(vertices)), VERTEX)
        result['uv'] = uv
        result['position'] = vertices + (np.stack((x, y, z), -1) + np.array(origin))[:, None, :]
        result['color'][..., 0] = (glow[padded] * 17)[:, None]
        result['color'][..., 1] = (sky[padded] * 17)[:, None]
        result['color'][..., 2:] = 255
        return result.ravel()
