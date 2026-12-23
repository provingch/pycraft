"""Compact block storage: one byte per cell in 16x16 columns.

Each chunk keeps its cells in bytearrays, which are quick to read one by one,
and shares that memory with numpy views for work on whole chunks. A cell's
index is ``y << 8 | z << 4 | x`` with x and z local to the chunk.
"""

import numpy as np

from .config import SECTOR_SIZE, WORLD_HEIGHT

assert SECTOR_SIZE == 16

SHAPE = (WORLD_HEIGHT, 16, 16)
SIZE = WORLD_HEIGHT * 256


class Chunk(object):
    __slots__ = ('x', 'z', 'blocks', 'meta', 'sky', 'glow', 'heights',
                 'block_array', 'meta_array', 'sky_array', 'glow_array', 'lit', 'biomes', 'homes',
                 'west', 'east', 'north', 'south')

    def __init__(self, x, z, block_array, heights, meta=b'', biomes=None):
        self.x, self.z = x, z
        self.blocks = bytearray(block_array.tobytes())
        # State of each block: orientation, open or closed...
        self.meta = bytearray(meta or SIZE)
        # Sunlight and block light levels.
        self.sky, self.glow = bytearray(SIZE), bytearray(SIZE)
        self.block_array = np.frombuffer(self.blocks, np.uint8).reshape(SHAPE)
        self.meta_array = np.frombuffer(self.meta, np.uint8).reshape(SHAPE)
        self.sky_array = np.frombuffer(self.sky, np.uint8).reshape(SHAPE)
        self.glow_array = np.frombuffer(self.glow, np.uint8).reshape(SHAPE)
        # y of the highest block that dims light, by ``z << 4 | x``.
        self.heights = heights
        # The biome of each column, indexed by [z, x].
        self.biomes = biomes if biomes is not None else np.zeros((16, 16), np.uint8)
        # Who lives here, if another process found out: see ``structures.homes``.
        self.homes = None
        self.lit = False
        # Neighbors at -x, +x, -z and +z.
        self.west = self.east = self.north = self.south = None


_LINKS = (('west', 'east', -1, 0), ('east', 'west', 1, 0),
          ('north', 'south', 0, -1), ('south', 'north', 0, 1))


class BlockStore(object):
    """Loaded chunks, readable like a ``{position: block_id}`` dict."""

    def __init__(self):
        # (chunk x, chunk z) -> Chunk
        self.chunks = {}

    def add(self, chunk):
        self.chunks[(chunk.x, chunk.z)] = chunk
        for side, opposite, dx, dz in _LINKS:
            other = self.chunks.get((chunk.x + dx, chunk.z + dz))
            setattr(chunk, side, other)
            if other is not None:
                setattr(other, opposite, chunk)

    def discard(self, key):
        chunk = self.chunks.pop(key)
        for side, opposite, _, _ in _LINKS:
            other = getattr(chunk, side)
            if other is not None:
                setattr(other, opposite, None)
                setattr(chunk, side, None)

    def locate(self, position):
        """Return (chunk, index) of a cell, or (None, 0) if it is not loaded."""
        x, y, z = position
        if not 0 <= y < WORLD_HEIGHT:
            return None, 0
        return self.chunks.get((x >> 4, z >> 4)), y << 8 | (z & 15) << 4 | x & 15

    def get(self, position, default=None):
        x, y, z = position
        if 0 <= y < WORLD_HEIGHT:
            chunk = self.chunks.get((x >> 4, z >> 4))
            if chunk is not None:
                return chunk.blocks[y << 8 | (z & 15) << 4 | x & 15] or default
        return default

    def state(self, position):
        """Return the (block ID, meta) of a cell; the ID is 0 if it is empty."""
        x, y, z = position
        if 0 <= y < WORLD_HEIGHT:
            chunk = self.chunks.get((x >> 4, z >> 4))
            if chunk is not None:
                i = y << 8 | (z & 15) << 4 | x & 15
                return chunk.blocks[i], chunk.meta[i]
        return 0, 0

    def __contains__(self, position):
        return self.get(position) is not None

    def __getitem__(self, position):
        block_id = self.get(position)
        if block_id is None:
            raise KeyError(position)
        return block_id

    def find(self, block_id, position, reach):
        """Return the cells with some block in the chunks around a position."""
        cx, cz = int(round(position[0])) >> 4, int(round(position[2])) >> 4
        found = []
        for key in [(cx + dx, cz + dz) for dx in range(-reach, reach + 1) for dz in range(-reach, reach + 1)]:
            chunk = self.chunks.get(key)
            if chunk is not None and block_id in chunk.blocks:
                found += [((key[0] << 4) + int(x), int(y), (key[1] << 4) + int(z))
                          for y, z, x in np.argwhere(chunk.block_array == block_id)]
        return found

    def padded(self, chunk, name, bottom, top, below, above):
        """Return layers ``bottom - 1`` to ``top`` with a one-cell border.

        ``below`` and ``above`` fill the layers outside the world. Chunks that
        are not loaded count as ``above``.
        """
        result = np.empty((top - bottom + 2, 18, 18), np.uint8)
        low, high = max(0, bottom - 1), min(WORLD_HEIGHT, top + 1)
        rows = slice(low - bottom + 1, high - bottom + 1)
        for dx, here_x, there_x in _SPANS:
            for dz, here_z, there_z in _SPANS:
                other = self.chunks.get((chunk.x + dx, chunk.z + dz)) if dx or dz else chunk
                result[rows, here_z, here_x] = (
                    above if other is None else getattr(other, name)[low:high, there_z, there_x])
        if bottom == 0:
            result[0] = below
        if top == WORLD_HEIGHT:
            result[-1] = above
        return result


# (neighbor offset, cells in the padded array, cells in the neighbor)
_SPANS = ((-1, slice(0, 1), slice(15, 16)), (0, slice(1, 17), slice(0, 16)), (1, slice(17, 18), slice(0, 1)))
