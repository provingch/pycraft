"""Section meshes on the graphics card, drawn only when the camera sees them."""

import math
import time
from ctypes import POINTER, byref

import numpy as np
from pyglet.gl import *

from .config import FACES
from .room import Room
from .sight import Sight

# From the center of a section to its corner.
_RADIUS = 14
# Seconds that sections just loaded may wait to hide what is behind them.
_PATIENCE = 0.25
# Vertices in each buffer of the graphics card, about 12 MB.
_ROOM = 1 << 19


# Bytes of a vertex: see ``mesher.VERTEX``.
VERTEX_SIZE = 24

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


class Buffer(Room):
    """A buffer in the graphics card where many meshes share the room, counted in vertices."""

    def __init__(self, room):
        super().__init__(room)
        self.name = GLuint()
        glGenBuffers(1, byref(self.name))
        glBindBuffer(GL_ARRAY_BUFFER, self.name)
        glBufferData(GL_ARRAY_BUFFER, room * VERTEX_SIZE, None, GL_STATIC_DRAW)


class Buffers(object):
    """As many buffers as some kind of mesh needs."""

    def __init__(self):
        # By number, so that those of others don't change when one goes away.
        self._all = {}

    def add(self, vertices):
        """Upload a mesh. Return (number of the buffer, first vertex)."""
        count = len(vertices)
        for number, buffer in self._all.items():
            first = buffer.take(count)
            if first is not None:
                break
        else:
            number = max(self._all, default=-1) + 1
            buffer = self._all[number] = Buffer(max(_ROOM, count))
            first = buffer.take(count)
        glBindBuffer(GL_ARRAY_BUFFER, buffer.name)
        glBufferSubData(GL_ARRAY_BUFFER, first * VERTEX_SIZE, count * VERTEX_SIZE, vertices.ctypes.data)
        glBindBuffer(GL_ARRAY_BUFFER, 0)
        return number, first

    def remove(self, number, first, count):
        buffer = self._all[number]
        buffer.give(first, count)
        if buffer.is_empty():
            glDeleteBuffers(1, byref(buffer.name))
            del self._all[number]

    def draw(self, number, firsts, counts):
        """Draw parts of a buffer, as arrays with their first vertices and how many they are, in order."""
        # Those that follow each other are drawn as one.
        heads = np.flatnonzero(np.append(True, firsts[1:] != firsts[:-1] + counts[:-1]))
        firsts = firsts[heads].astype(np.int32)
        counts = np.add.reduceat(counts, heads).astype(np.int32)
        glBindBuffer(GL_ARRAY_BUFFER, self._all[number].name)
        glInterleavedArrays(GL_T2F_C4UB_V3F, 0, None)
        glMultiDrawArrays(GL_QUADS, firsts.ctypes.data_as(POINTER(GLint)), counts.ctypes.data_as(POINTER(GLsizei)),
                          len(heads))


def _matrix(name):
    values = (GLfloat * 16)()
    glGetFloatv(name, values)
    return np.array(values, np.float64).reshape(4, 4)


class MeshCache(object):
    def __init__(self):
        # (chunk x, chunk z) -> {section: row}. A row has the buffer, the first vertex and how many there are of each
        # part, in the order of ``Mesher.build``, and then the same for the water.
        self._chunks = {}
        self._solid, self._water = Buffers(), Buffers()
        # Arrays of places, centers and rows, rebuilt after changes.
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
        for row in self._chunks.pop(key).values():
            self._delete(row)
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
        if water is not None or any(mesh is not None for mesh in solid):
            row = [0, 0] + [0 if mesh is None else len(mesh) for mesh in solid] + [0, 0, 0]
            if any(row):
                row[:2] = self._solid.add(np.concatenate([mesh for mesh in solid if mesh is not None]))
            if water is not None:
                row[-3:] = *self._water.add(water), len(water)
            sections[key[2]] = tuple(row)
        elif old is None:
            return
        self._table = None

    def _delete(self, row):
        if any(row[2:-3]):
            self._solid.remove(row[0], row[1], sum(row[2:-3]))
        if row[-1]:
            self._water.remove(*row[-3:])

    def count(self):
        """Return the number of (visible, total) sections."""
        total = sum(len(sections) for sections in self._chunks.values())
        return (0 if self._visible is None else len(self._visible)), total

    def look(self, position, distance):
        """Pick the sections in view, nearest first, from the current matrices."""
        if self._table is None:
            rows = [(x, y, z) + row for (x, z), sections in self._chunks.items() for y, row in sections.items()]
            table = np.array(rows, np.int64).reshape(-1, 3 + len(FACES) + 6)
            self._table = table[:, :3], table[:, :3] * 16 + 7.5, table[:, 3:]
        places, centers, rows = self._table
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
        self._visible = rows[order]
        # The faces that look away from here, in the whole section, are left out.
        self._towards = np.ones((order.size, len(FACES) + 1), bool)
        self._towards[:, :-1] = (np.array(position) - centers[order]) @ np.array(FACES).T > -8.5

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
        numbers, counts = self._visible[:, 0], self._visible[:, 2:-3]
        firsts = self._visible[:, 1:2] + np.cumsum(counts, 1) - counts
        drawn = self._towards & (counts > 0)
        glPushClientAttrib(GL_CLIENT_VERTEX_ARRAY_BIT)
        for number in dict.fromkeys(numbers[drawn.any(1)].tolist()):
            here = drawn & (numbers == number)[:, None]
            self._solid.draw(number, firsts[here], counts[here])
        glPopClientAttrib()
        glBindBuffer(GL_ARRAY_BUFFER, 0)

    def draw_water(self):
        # Farthest first, to blend in the right order, whatever the buffer.
        numbers, firsts, counts = self._visible[::-1, -3:][self._visible[::-1, -1] > 0].T
        glPushClientAttrib(GL_CLIENT_VERTEX_ARRAY_BIT)
        for part in np.split(np.arange(numbers.size), np.flatnonzero(np.diff(numbers)) + 1):
            if part.size:
                self._water.draw(int(numbers[part[0]]), firsts[part], counts[part])
        glPopClientAttrib()
        glBindBuffer(GL_ARRAY_BUFFER, 0)
