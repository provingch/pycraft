"""Minecraft-style light: sunlight and block light spreading cell by cell.

Levels go from 0 to 15 and drop by at least one per block. Cells above the
highest light-blocking block of their column are always at full sunlight, so
only covered cells are stored.
"""

from collections import deque

from . import blocks
from .config import FACES, SECTOR_SIZE

FULL = 15


class LightMap(object):
    def __init__(self, world, heights):
        self.world = world
        # (x, z) -> y of the highest block that dims light; missing if the
        # column has not been generated.
        self.heights = heights
        self.sky = {}
        self.block = {}

    def sky_at(self, position):
        height = self.heights.get((position[0], position[2]))
        if height is None or position[1] > height:
            return FULL
        return self.sky.get(position, 0)

    def block_at(self, position):
        return self.block.get(position, 0)

    # ------------------------------------------------------------------
    # New terrain
    # ------------------------------------------------------------------

    def light_sector(self, sector, sources):
        """Light a new sector. ``sources`` are the glowing blocks in it."""
        heights = self.heights
        x0, z0 = sector[0] * SECTOR_SIZE, sector[2] * SECTOR_SIZE
        x1, z1 = x0 + SECTOR_SIZE, z0 + SECTOR_SIZE
        sky, block = deque(), deque()
        for x in range(x0 - 1, x1 + 1):
            for z in range(z0 - 1, z1 + 1):
                height = heights.get((x, z))
                if height is None:
                    continue
                tallest = max(heights.get((x + 1, z), 0), heights.get((x - 1, z), 0),
                              heights.get((x, z + 1), 0), heights.get((x, z - 1), 0))
                # Sunlight enters from the top and from lower neighbor columns.
                if blocks.opacity(self.world.get((x, height, z))) < FULL:
                    tallest = max(tallest, height + 1)
                for y in range(height + 1, tallest + 1):
                    sky.append(((x, y, z), FULL))
                if x0 <= x < x1 and z0 <= z < z1:
                    continue
                # Light already spread in the neighboring sectors.
                for y in range(height + FULL):
                    cell = (x, y, z)
                    if y <= height and self.sky.get(cell, 0) > 1:
                        sky.append((cell, self.sky[cell]))
                    if self.block.get(cell, 0) > 1:
                        block.append((cell, self.block[cell]))
        for position in sources:
            self._add_source(position, block)
        self._spread(self.sky, sky, None)
        self._spread(self.block, block, None)

    def _add_source(self, position, queue):
        level = blocks.luminous(self.world.get(position))
        if level > self.block.get(position, 0):
            self.block[position] = level
            queue.append((position, level))

    # ------------------------------------------------------------------
    # Edits
    # ------------------------------------------------------------------

    def update(self, position, old_height, new_height):
        """Recompute light after one block changed. Return the changed cells."""
        x, y, z = position
        changed = {position}

        removed, spread = deque(), deque()
        for cy in range(old_height + 1, new_height + 1):
            # Was open to the sky, now covered.
            self.sky.pop((x, cy, z), None)
            removed.append(((x, cy, z), FULL))
            changed.add((x, cy, z))
        for cy in range(new_height + 1, old_height + 1):
            self.sky.pop((x, cy, z), None)
            spread.append(((x, cy, z), FULL))
            changed.add((x, cy, z))
        self._relight(self.sky, position, removed, spread, changed)

        removed, spread = deque(), deque()
        self._relight(self.block, position, removed, spread, changed)
        return changed

    def _relight(self, levels, position, removed, spread, changed):
        level = levels.pop(position, 0)
        if level:
            removed.append((position, level))
        is_sky = levels is self.sky
        read = self.sky_at if is_sky else self.block_at
        while removed:
            (x, y, z), level = removed.popleft()
            for dx, dy, dz in FACES:
                cell = (x + dx, y + dy, z + dz)
                other = read(cell)
                if other == 0:
                    continue
                if other < level and cell in levels:
                    del levels[cell]
                    changed.add(cell)
                    removed.append((cell, other))
                    if not is_sky:
                        self._add_source(cell, spread)
                else:
                    spread.append((cell, other))
        if not is_sky:
            self._add_source(position, spread)
        x, y, z = position
        for dx, dy, dz in FACES:
            cell = (x + dx, y + dy, z + dz)
            spread.append((cell, read(cell)))
        self._spread(levels, spread, changed)

    def _spread(self, levels, queue, changed):
        world, heights, is_sky = self.world, self.heights, levels is self.sky
        read = self.sky_at if is_sky else self.block_at
        opacity = blocks.opacity
        while queue:
            position, level = queue.popleft()
            if level <= 1 or read(position) != level:
                # Too dim, or replaced since it was queued.
                continue
            x, y, z = position
            for dx, dy, dz in FACES:
                cx, cy, cz = cell = (x + dx, y + dy, z + dz)
                height = heights.get((cx, cz))
                if height is None or cy < 0 or (is_sky and cy > height):
                    continue
                if levels.get(cell, 0) >= level - 1:
                    continue
                dimmed = level - max(1, opacity(world.get(cell)))
                if dimmed > levels.get(cell, 0):
                    levels[cell] = dimmed
                    queue.append((cell, dimmed))
                    if changed is not None:
                        changed.add(cell)
