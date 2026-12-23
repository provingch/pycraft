"""Section meshes on the graphics card, drawn only when the camera sees them."""

import math
import time

import numpy as np
from pyglet.gl import *

from .config import FACES
from .sight import Sight

# From the center of a section to its corner.
_RADIUS = 14
# Seconds that sections just loaded may wait to hide what is behind them.
_PATIENCE = 0.25


# What each letter of a format is, for ``draw``, and the type of its numbers.
_ARRAYS = {'v': (GL_VERTEX_ARRAY, glVertexPointer), 'c': (GL_COLOR_ARRAY, glColorPointer),
           't': (GL_TEXTURE_COORD_ARRAY, glTexCoordPointer)}
_NUMBERS = {'f': (GLfloat, GL_FLOAT), 'B': (GLubyte, GL_UNSIGNED_BYTE)}


def draw(count, mode, *data):
    """Draw some vertices at once, given as ``pyglet.graphics.draw`` takes them.

    That one makes buffers and waits for the graphics card in every call, which with a picture for each heart took
    longer than the world.
    """
    # Kept until they are drawn, as the card reads them then.
    arrays = []
    for (letter, size, number), values in data:
        state, point = _ARRAYS[letter]
        kind, name = _NUMBERS[number]
        glEnableClientState(state)
        numbers = (kind * len(values))(*values)
        point(int(size), name, 0, numbers)
        arrays.append((state, numbers))
    glDrawArrays(mode, 0, count)
    for state, _ in arrays:
        glDisableClientState(state)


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
        # (chunk x, chunk z) -> {section: lists}, in the order of ``Mesher.build``; 0 is empty.
        self._chunks = {}
        # Arrays of centers and lists, rebuilt after changes.
        self._table = None
        self._visible = None
        self._sight = Sight()
        # Which sections aren't hidden by others: (from where, the answer), and when to work it out again.
        self._seen, self._again = (None, None), math.inf

    def chunks(self):
        return self._chunks.keys()

    def add_chunk(self, key):
        self._chunks.setdefault(key, {})

    def remove_chunk(self, key):
        for lists in self._chunks.pop(key).values():
            self._delete(lists)
        self._sight.forget(*key)
        self._table = None

    def clear(self):
        for key in list(self._chunks):
            self.remove_chunk(key)

    def store(self, key, solid, water, joined):
        """Replace the mesh of a (chunk x, chunk z, section), and which of its sides are joined: see ``sight``."""
        more = self._sight.set(key, joined)
        # Until then it only draws too much, unless something opened.
        self._again = 0 if more else min(self._again, time.perf_counter() + _PATIENCE)
        sections = self._chunks[key[:2]]
        old = sections.pop(key[2], None)
        if old is not None:
            self._delete(old)
        meshes = (*solid, water)
        if any(mesh is not None for mesh in meshes):
            sections[key[2]] = tuple(0 if mesh is None else compile_quads(mesh) for mesh in meshes)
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
            rows = [(x, y, z) + lists
                    for (x, z), sections in self._chunks.items()
                    for y, lists in sections.items()]
            table = np.array(rows, np.int64).reshape(-1, 3 + len(FACES) + 2)
            self._table = table[:, :3], table[:, :3] * 16 + 7.5, table[:, 3:].astype(np.uint32)
        places, centers, lists = self._table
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
        order = order[self._unhidden(places[order], position, distance)]
        order = order[np.argsort(away[order])]
        self._visible = lists[order]
        # The faces that look away from here, in the whole section, are left out.
        towards = (np.array(position) - centers[order]) @ np.array(FACES).T > -8.5
        self._visible[:, :len(FACES)] *= towards

    def _unhidden(self, places, position, distance):
        """Return which of some sections aren't hidden behind others from ``position``."""
        x, y, z = [int(math.floor((p + 0.5) / 16)) for p in position]
        reach = int(math.ceil(distance / 16.0)) + 1
        if self._seen[0] != (x, y, z, reach) or time.perf_counter() >= self._again:
            self._seen, self._again = ((x, y, z, reach), self._sight.seen_from(x, y, z, reach)), math.inf
        near = (abs(places[:, 0] - x) <= reach) & (abs(places[:, 2] - z) <= reach)
        places = np.where(near[:, None], places, (x, 0, z))
        return near & self._seen[1][places[:, 0] - x + reach + 1, places[:, 1] + 1, places[:, 2] - z + reach + 1]

    def draw_solid(self):
        # Nearest first, so hidden pixels are skipped early.
        self._draw(self._visible[:, :-1].ravel())

    def draw_water(self):
        # Farthest first, to blend in the right order.
        self._draw(self._visible[::-1, -1])

    @staticmethod
    def _draw(names):
        names = np.ascontiguousarray(names[names > 0])
        if names.size:
            glCallLists(names.size, GL_UNSIGNED_INT, names.ctypes.data)
