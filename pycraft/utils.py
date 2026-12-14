"""Small shared helpers."""

from .config import SECTOR_SIZE

try:
    xrange
except NameError:  # Python 3
    xrange = range


def normalize(position):
    """Round a float position to the block containing it."""
    x, y, z = position
    return int(round(x)), int(round(y)), int(round(z))


def sectorize(position):
    """Return the sector tuple containing ``position``."""
    x, y, z = normalize(position)
    return x // SECTOR_SIZE, 0, z // SECTOR_SIZE


def nearby_sectors(sector, pad):
    """Return the set of sectors within ``pad`` sectors of ``sector``."""
    if sector is None:
        return set()
    sx, sy, sz = sector
    result = set()
    for dx in xrange(-pad, pad + 1):
        for dz in xrange(-pad, pad + 1):
            if dx ** 2 + dz ** 2 > (pad + 1) ** 2:
                continue
            result.add((sx + dx, sy, sz + dz))
    return result
