"""Minecraft-style light: sunlight and block light spreading cell by cell.

Levels go from 0 to 15 and drop by at least one per block. Cells above the
highest light-blocking block of their column are always at full sunlight.
"""

from collections import deque
from itertools import repeat

import numpy as np

from . import blocks
from .chunks import SHAPE, SIZE
from .config import WORLD_HEIGHT

FULL = 15
# Cells that shine in a chunk from which it is faster to light them all at once.
MANY = 150

# Index offsets of the six neighbors in an array padded to 18x18 layers.
_OFFSETS = (1, -1, 18, -18, 324, -324)

# The index of each cell of a chunk, by [y, z, x].
_INDEX = np.arange(SIZE).reshape(SHAPE)


def _neighbors(chunk, i):
    """Return the (chunk, index) pairs around a cell."""
    found = []
    if i >= 256:
        found.append((chunk, i - 256))
    if i < SIZE - 256:
        found.append((chunk, i + 256))
    if i & 15:
        found.append((chunk, i - 1))
    elif chunk.west is not None:
        found.append((chunk.west, i + 15))
    if i & 15 != 15:
        found.append((chunk, i + 1))
    elif chunk.east is not None:
        found.append((chunk.east, i - 15))
    if i & 240:
        found.append((chunk, i - 16))
    elif chunk.north is not None:
        found.append((chunk.north, i + 240))
    if i & 240 != 240:
        found.append((chunk, i + 16))
    elif chunk.south is not None:
        found.append((chunk.south, i - 240))
    return found


class LightMap(object):
    def __init__(self, store, sky=True):
        self.store = store
        # Whether there is any sunlight in this world.
        self.sky = sky
        # By block ID, at least 1 because light always fades.
        self.loss = [max(1, blocks.opacity(i)) for i in range(256)]
        self.glow = [blocks.luminous(i) for i in range(256)]
        self._loss_table = np.array(self.loss, np.int16)
        self._dims = np.array([blocks.opacity(i) > 0 for i in range(256)])
        self._glow_table = np.array(self.glow, np.uint8)

    def sky_at(self, position):
        chunk, i = self.store.locate(position)
        return (FULL if self.sky else 0) if chunk is None else chunk.sky[i]

    def block_at(self, position):
        chunk, i = self.store.locate(position)
        return 0 if chunk is None else chunk.glow[i]

    # ------------------------------------------------------------------
    # New terrain
    # ------------------------------------------------------------------

    def column_heights(self, block_array):
        """Return the highest light-dimming y of each column, or 0."""
        dims = self._dims[block_array[::-1]]
        return np.where(dims.any(0), WORLD_HEIGHT - 1 - dims.argmax(0), 0).ravel().tolist()

    def light_chunk(self, chunk):
        """Light a new chunk, exchanging light with its lit neighbors."""
        if self.sky:
            heights = np.array(chunk.heights).reshape(16, 16)
            chunk.sky_array[:] = np.where(
                np.arange(WORLD_HEIGHT)[:, None, None] > heights, FULL, 0)
        chunk.glow_array[:] = self._glow_table[chunk.block_array]
        if np.count_nonzero(chunk.glow_array) > MANY:
            self._flood(chunk)
        chunk.lit = True
        around = [c for c in (chunk, chunk.west, chunk.east, chunk.north, chunk.south)
                  if c is not None]
        top = min(WORLD_HEIGHT, max(max(c.heights) for c in around) + 2)
        if self.sky:
            self._spread('sky', self._seeds(chunk, 'sky_array', top), None)
        if any(c.glow_array.any() for c in around):
            # Torches can be far above the terrain.
            self._spread('glow', self._seeds(chunk, 'glow_array', WORLD_HEIGHT), None)

    def join(self, chunk):
        """Exchange light between a new chunk, already lit by itself, and its neighbors."""
        chunk.lit = True
        first, last = (slice(None), slice(None), 0), (slice(None), slice(None), 15)
        north, south = (slice(None), 0), (slice(None), 15)
        for name in ('sky', 'glow'):
            queue = deque()
            for other, here, there in ((chunk.west, first, last), (chunk.east, last, first),
                                       (chunk.north, north, south), (chunk.south, south, north)):
                if other is None or not other.lit:
                    continue
                for giver, place, taker, beside in ((chunk, here, other, there), (other, there, chunk, here)):
                    levels = getattr(giver, name + '_array')[place].astype(np.int16)
                    gains = levels - self._loss_table[taker.block_array[beside]] > getattr(taker, name + '_array')[beside]
                    queue.extend(zip(repeat(giver), _INDEX[place][gains].tolist(), levels[gains].tolist()))
            self._spread(name, queue, None)

    def _flood(self, chunk):
        """Spread block light inside a chunk, all cells at once: lava seas have many."""
        lit = np.flatnonzero(chunk.glow_array.any((1, 2)))
        bottom, top = max(0, int(lit[0]) - FULL), min(WORLD_HEIGHT, int(lit[-1]) + FULL)
        levels = np.zeros((top - bottom + 2, 18, 18), np.int8)
        core = levels[1:-1, 1:-1, 1:-1]
        core[:] = chunk.glow_array[bottom:top]
        loss = self._loss_table[chunk.block_array[bottom:top]].astype(np.int8)
        for _ in range(FULL - 1):
            best = np.maximum(levels[2:, 1:-1, 1:-1], levels[:-2, 1:-1, 1:-1])
            for beside in (levels[1:-1, 2:, 1:-1], levels[1:-1, :-2, 1:-1], levels[1:-1, 1:-1, 2:], levels[1:-1, 1:-1, :-2]):
                np.maximum(best, beside, best)
            best -= loss
            if not (best > core).any():
                break
            np.maximum(core, best, core)
        chunk.glow_array[bottom:top] = core

    def _seeds(self, chunk, name, top):
        """Queue every cell that can brighten one of its neighbors."""
        levels = self.store.padded(chunk, name, 0, top, 0, 0).astype(np.int16)
        loss = self._loss_table[self.store.padded(chunk, 'block_array', 0, top, 1, 0)]
        need = (levels + loss).ravel()
        spreads = np.zeros(need.size, bool)
        flat = levels.ravel()
        for offset in _OFFSETS:
            # Cells whose neighbor at ``offset`` would gain light.
            if offset > 0:
                spreads[:-offset] |= flat[:-offset] > need[offset:]
            else:
                spreads[-offset:] |= flat[-offset:] > need[:offset]
        ys, zs, xs = np.nonzero(spreads.reshape(levels.shape))
        values = levels[ys, zs, xs]
        queue = deque()
        chunks = self.store.chunks
        for y, z, x, level in zip((ys - 1).tolist(), (zs - 1).tolist(), (xs - 1).tolist(), values.tolist()):
            if not 0 <= y < WORLD_HEIGHT:
                continue
            owner = chunk if 0 <= x < 16 and 0 <= z < 16 else chunks.get(
                (chunk.x + (x >> 4), chunk.z + (z >> 4)))
            if owner is not None and owner.lit:
                queue.append((owner, y << 8 | (z & 15) << 4 | x & 15, level))
        return queue

    # ------------------------------------------------------------------
    # Edits
    # ------------------------------------------------------------------

    def update(self, chunk, index, old_height, new_height):
        """Recompute light after one block changed. Return the changed cells."""
        changed = {(chunk, index)}
        if self.sky:
            self._update_sky(chunk, index, old_height, new_height, changed)
        removed, spread = deque(), deque()
        self._clear(chunk.glow, chunk, index, removed)
        self._relight('glow', chunk, index, removed, spread, changed)
        return changed

    def _update_sky(self, chunk, index, old_height, new_height, changed):
        column = index & 255
        removed, spread = deque(), deque()
        for y in range(old_height + 1, new_height + 1):
            # Was open to the sky, now covered.
            cell = y << 8 | column
            chunk.sky[cell] = 0
            removed.append((chunk, cell, FULL))
            changed.add((chunk, cell))
        for y in range(new_height + 1, old_height + 1):
            cell = y << 8 | column
            chunk.sky[cell] = FULL
            spread.append((chunk, cell, FULL))
            changed.add((chunk, cell))
        if index >> 8 <= new_height:
            self._clear(chunk.sky, chunk, index, removed)
        self._relight('sky', chunk, index, removed, spread, changed)

    @staticmethod
    def _clear(levels, chunk, index, removed):
        if levels[index]:
            removed.append((chunk, index, levels[index]))
            levels[index] = 0

    def _relight(self, name, chunk, index, removed, spread, changed):
        glow = self.glow if name == 'glow' else None
        while removed:
            here, i, level = removed.popleft()
            for other, j in _neighbors(here, i):
                levels = getattr(other, name)
                value = levels[j]
                if not value:
                    continue
                if value < level:
                    levels[j] = 0
                    changed.add((other, j))
                    removed.append((other, j, value))
                    if glow and glow[other.blocks[j]]:
                        levels[j] = glow[other.blocks[j]]
                        spread.append((other, j, levels[j]))
                else:
                    spread.append((other, j, value))
        if glow and glow[chunk.blocks[index]]:
            chunk.glow[index] = glow[chunk.blocks[index]]
            spread.append((chunk, index, chunk.glow[index]))
        for other, j in _neighbors(chunk, index):
            spread.append((other, j, getattr(other, name)[j]))
        self._spread(name, spread, changed)

    def _spread(self, name, queue, changed):
        loss = self.loss
        while queue:
            chunk, i, level = queue.popleft()
            if level <= 1 or getattr(chunk, name)[i] != level:
                # Too dim, or replaced since it was queued.
                continue
            for other, j in _neighbors(chunk, i):
                if not other.lit:
                    continue
                levels = getattr(other, name)
                dimmed = level - loss[other.blocks[j]]
                if dimmed > levels[j]:
                    levels[j] = dimmed
                    queue.append((other, j, dimmed))
                    if changed is not None:
                        changed.add((other, j))
