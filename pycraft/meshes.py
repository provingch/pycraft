"""Section meshes on the graphics card, drawn only when the camera sees them."""

import numpy as np
from pyglet.gl import *

# From the center of a section to its corner.
_RADIUS = 14


def compile_quads(vertices):
    """Upload vertices as a display list."""
    name = glGenLists(1)
    glBindBuffer(GL_ARRAY_BUFFER, 0)
    glPushClientAttrib(GL_CLIENT_VERTEX_ARRAY_BIT)
    glInterleavedArrays(GL_T2F_C4UB_V3F, 0, vertices.ctypes.data)
    glNewList(name, GL_COMPILE)
    glDrawArrays(GL_QUADS, 0, len(vertices))
    glEndList()
    glPopClientAttrib()
    return name


def _matrix(name):
    values = (GLfloat * 16)()
    glGetFloatv(name, values)
    return np.array(values, np.float64).reshape(4, 4)


class MeshCache(object):
    def __init__(self):
        # (chunk x, chunk z) -> {section: (solid list, water list)}; 0 is empty.
        self._chunks = {}
        # Arrays of centers and lists, rebuilt after changes.
        self._table = None
        self._visible = None

    def chunks(self):
        return self._chunks.keys()

    def add_chunk(self, key):
        self._chunks.setdefault(key, {})

    def remove_chunk(self, key):
        for lists in self._chunks.pop(key).values():
            self._delete(lists)
        self._table = None

    def clear(self):
        for key in list(self._chunks):
            self.remove_chunk(key)

    def store(self, key, solid, water):
        """Replace the mesh of a (chunk x, chunk z, section)."""
        sections = self._chunks[key[:2]]
        old = sections.pop(key[2], None)
        if old is not None:
            self._delete(old)
        if solid is not None or water is not None:
            sections[key[2]] = tuple(0 if mesh is None else compile_quads(mesh) for mesh in (solid, water))
        elif old is None:
            return
        self._table = None

    @staticmethod
    def _delete(lists):
        for name in lists:
            if name:
                glDeleteLists(name, 1)

    def count(self):
        """Return the number of (visible, total) sections."""
        total = sum(len(sections) for sections in self._chunks.values())
        return (0 if self._visible is None else len(self._visible)), total

    def look(self, position, distance):
        """Pick the sections in view, nearest first, from the current matrices."""
        if self._table is None:
            rows = [(x * 16 + 7.5, y * 16 + 7.5, z * 16 + 7.5) + lists
                    for (x, z), sections in self._chunks.items()
                    for y, lists in sections.items()]
            table = np.array(rows, np.float64).reshape(-1, 5)
            self._table = table[:, :3], table[:, 3:].astype(np.uint32)
        centers, lists = self._table
        # Rows combine clip coordinates: each plane is w plus or minus x, y or z.
        clip = _matrix(GL_MODELVIEW_MATRIX) @ _matrix(GL_PROJECTION_MATRIX)
        planes = np.stack([clip[:, 3] + sign * clip[:, axis]
                           for axis in range(3) for sign in (1, -1)])
        # How far a 16-block cube reaches towards each plane.
        reach = np.abs(planes[:, :3]).sum(1) * 8.5
        seen = (centers @ planes[:, :3].T + planes[:, 3] + reach > 0).all(1)
        away = np.sqrt(((centers - np.array(position)) ** 2).sum(1))
        # Beyond the fog everything has the color of the sky.
        seen &= away < distance + _RADIUS
        order = np.flatnonzero(seen)
        order = order[np.argsort(away[order])]
        self._visible = lists[order]

    def draw_solid(self):
        # Nearest first, so hidden pixels are skipped early.
        self._draw(self._visible[:, 0])

    def draw_water(self):
        # Farthest first, to blend in the right order.
        self._draw(self._visible[::-1, 1])

    @staticmethod
    def _draw(names):
        names = np.ascontiguousarray(names[names > 0])
        if names.size:
            glCallLists(names.size, GL_UNSIGNED_INT, names.ctypes.data)
