"""Portals: lighting those of the Nether, going through them and finding the way
back, and going through those of the End."""

import math

import numpy as np

from . import blocks
from .config import END, NETHER, OVERWORLD, PLAYER_FEET, WORLD_HEIGHT

# Seconds inside a portal before leaving, in survival and creative.
WAIT, SHORT_WAIT = 4.0, 1.0
# A block in the Nether is as far as these in the open world.
SCALE = 8
# How far from where it should be an existing portal is used.
REACH = {OVERWORLD: 128, NETHER: 16}
# How far a place for a new one is looked for.
SEARCH = 16
# Size of the inside.
WIDTH, HEIGHT = 2, 3

# State of a portal -> the direction its frame is built along.
ALONG = ((1, 0), (0, 1))


class Portals(object):
    """``game`` is the window."""

    def __init__(self, game):
        self.game = game
        # How close the player is to leaving, from 0 to 1.
        self.charge = 0.0
        # Whether the player has to step out before using one again.
        self.spent = True

    # ------------------------------------------------------------------
    # The portal itself
    # ------------------------------------------------------------------

    def light(self, cell):
        """Open the portal whose frame surrounds a cell. Return whether there is one."""
        world = self.game.model.world

        def clear(position):
            return (world.get(position) or blocks.FIRE) == blocks.FIRE

        x, y, z = cell
        for _ in range(HEIGHT - 1):
            if clear((x, y - 1, z)):
                y -= 1
        for axis, (dx, dz) in enumerate(ALONG):
            for shift in range(WIDTH):
                def at(i, j):
                    return x + (i - shift) * dx, y + j, z + (i - shift) * dz

                inside = [at(i, j) for i in range(WIDTH) for j in range(HEIGHT)]
                frame = [at(i, j) for i in range(WIDTH) for j in (-1, HEIGHT)] + [
                    at(i, j) for i in (-1, WIDTH) for j in range(HEIGHT)]
                if all(world.get(c) == blocks.OBSIDIAN for c in frame) and all(map(clear, inside)):
                    for c in inside:
                        self.game.model.add_block(c, blocks.NETHER_PORTAL, axis)
                    return True
        return False

    def wake(self, cells):
        """Close the portals whose frame is broken."""
        world = self.game.model.world
        holds = (blocks.OBSIDIAN, blocks.NETHER_PORTAL)
        for x, y, z in cells:
            block_id, axis = world.state((x, y, z))
            if block_id != blocks.NETHER_PORTAL:
                continue
            dx, dz = ALONG[axis & 1]
            around = (x, y - 1, z), (x, y + 1, z), (x - dx, y, z - dz), (x + dx, y, z + dz)
            if any(world.get(c) not in holds and self.game.model.is_loaded(c) for c in around):
                self.game.model.remove_block((x, y, z))

    # ------------------------------------------------------------------
    # Using it
    # ------------------------------------------------------------------

    def tick(self, dt):
        game = self.game
        touching = game.fire.touching(*game.body())
        inside = blocks.NETHER_PORTAL in touching
        if not inside and blocks.END_PORTAL not in touching:
            self.spent = False
        elif blocks.END_PORTAL in touching and not self.spent and game.alive:
            # Those of the End take the player at once.
            self.spent = True
            if game.model.dimension == OVERWORLD:
                game.travel(END)
            elif game.model.dimension == END:
                game.leave_end()
            return
        if inside and not self.spent and game.alive:
            if not self.charge:
                game.sounds.play('portal')
            self.charge += dt / (WAIT if game.is_survival else SHORT_WAIT)
            if self.charge >= 1:
                self.charge, self.spent = 0.0, True
                game.travel(OVERWORLD if game.model.dimension == NETHER else NETHER)
        else:
            self.charge = max(0.0, self.charge - dt)

    def arrive(self, position):
        """Return where to appear after leaving the other dimension from a position."""
        model = self.game.model
        x, y, z = position
        scale = 1.0 / SCALE if model.dimension == NETHER else SCALE
        target = int(round(x * scale)), max(2, min(WORLD_HEIGHT - 10, int(round(y)))), int(round(z * scale))
        x, y, z = self._nearest(target) or self._build(target)
        return float(x), y - 0.5 + PLAYER_FEET, float(z)

    def _nearest(self, target):
        """Return the lowest cell of the closest portal, or None."""
        model = self.game.model
        reach = REACH[model.dimension]
        # All of them were made by the player, so there is no need to load any terrain.
        found = [cell for cell, value in model.deltas.items() if value & 255 == blocks.NETHER_PORTAL
                 and abs(cell[0] - target[0]) <= reach and abs(cell[2] - target[2]) <= reach]
        if not found:
            return None
        x, y, z = min(found, key=lambda cell: math.dist(cell, target))
        while model.deltas.get((x, y - 1, z), 0) & 255 == blocks.NETHER_PORTAL:
            y -= 1
        return x, y, z

    def _build(self, target):
        """Make a portal near a cell. Return its lowest cell."""
        model = self.game.model
        x, y, z = target
        for cx in range(x - SEARCH - 4 >> 4, (x + SEARCH + 4 >> 4) + 1):
            for cz in range(z - SEARCH - 4 >> 4, (z + SEARCH + 4 >> 4) + 1):
                model.load_chunk((cx, cz))
        place = self._find_place(target, 3) or self._find_place(target, 1)
        if place is None:
            # Nowhere to stand: open a hole, or float, over a small platform.
            place = x, max(70, min(WORLD_HEIGHT - 20, y)), z, 0
            for i in range(WIDTH):
                for side in (-1, 0, 1):
                    model.add_block((x + i, place[1] - 1, z + side), blocks.OBSIDIAN)
                    for j in range(HEIGHT):
                        model.remove_block((x + i, place[1] + j, z + side))
        x, y, z, axis = place
        dx, dz = ALONG[axis]
        for i in range(-1, WIDTH + 1):
            for j in range(-1, HEIGHT + 1):
                if i in (-1, WIDTH) or j in (-1, HEIGHT):
                    model.add_block((x + i * dx, y + j, z + i * dz), blocks.OBSIDIAN)
                else:
                    model.remove_block((x + i * dx, y + j, z + i * dz))
        self.light((x, y, z))
        return x, y, z

    def _find_place(self, target, depth):
        """Return the (x, y, z, state) of the closest flat ground with room, or None.

        The frame is 4 wide, and there must be ``depth`` blocks to walk around it.
        """
        world = self.game.model.world
        size = 2 * SEARCH + 8
        x0, z0 = target[0] - size // 2, target[2] - size // 2
        ids = np.empty((WORLD_HEIGHT, size, size), np.uint8)
        for cx in range(x0 >> 4, (x0 + size - 1 >> 4) + 1):
            for cz in range(z0 >> 4, (z0 + size - 1 >> 4) + 1):
                xs, zs = [slice(max(start, c << 4), min(start + size, c + 1 << 4)) for start, c in ((x0, cx), (z0, cz))]
                ids[:, zs.start - z0:zs.stop - z0, xs.start - x0:xs.stop - x0] = world.chunks[(cx, cz)].block_array[
                    :, zs.start - (cz << 4):zs.stop - (cz << 4), xs.start - (cx << 4):xs.stop - (cx << 4)]
        opened, floor = _OPEN[ids], _FLOOR[ids]
        # Free from each cell up to the top of the frame, over solid ground.
        free = np.zeros_like(opened)
        free[1:-HEIGHT] = floor[:-HEIGHT - 1]
        for j in range(HEIGHT + 1):
            free[1:-HEIGHT] &= opened[1 + j:WORLD_HEIGHT - HEIGHT + j]
        best = None
        for axis in (0, 1):
            wide, deep = ((2, 1), (1, 2))[axis]
            good = free
            for direction, steps in ((wide, range(-1, WIDTH + 1)), (deep, range(-(depth // 2), depth // 2 + 1))):
                good = np.logical_and.reduce([np.roll(good, -step, direction) for step in steps])
            # What came around from the other side.
            good[:, :3] = good[:, -3:] = good[:, :, :3] = good[:, :, -3:] = False
            ys, zs, xs = np.nonzero(good)
            if not ys.size:
                continue
            away = (ys - target[1]) ** 2 + (zs + z0 - target[2]) ** 2 + (xs + x0 - target[0]) ** 2
            i = int(away.argmin())
            if best is None or away[i] < best[0]:
                best = away[i], (int(xs[i]) + x0, int(ys[i]), int(zs[i]) + z0, axis)
        return best and best[1]


# Cells that can be built over, and ground to build on.
_OPEN = np.array([not blocks.is_solid(i) and not blocks.is_liquid(i) for i in range(256)])
_FLOOR = np.array([blocks.is_opaque(i) and i not in blocks.LEAF_BLOCKS for i in range(256)])
