"""Geometry and texture-coordinate helpers."""

from .config import ATLAS_GRID

# Mutable atlas grid so fallback texture.png (4x4) and jar atlas (8x8) both work.
_atlas_grid = ATLAS_GRID


def get_atlas_grid():
    return _atlas_grid


def set_atlas_grid(grid):
    global _atlas_grid
    _atlas_grid = int(grid)


def cube_vertices(x, y, z, n):
    """Return the vertices of the cube at (x, y, z) with size 2 * n."""
    return [
        x - n, y + n, z - n, x - n, y + n, z + n,
        x + n, y + n, z + n, x + n, y + n, z - n,  # top
        x - n, y - n, z - n, x + n, y - n, z - n,
        x + n, y - n, z + n, x - n, y - n, z + n,  # bottom
        x - n, y - n, z - n, x - n, y - n, z + n,
        x - n, y + n, z + n, x - n, y + n, z - n,  # left
        x + n, y - n, z + n, x + n, y - n, z - n,
        x + n, y + n, z - n, x + n, y + n, z + n,  # right
        x - n, y - n, z + n, x + n, y - n, z + n,
        x + n, y + n, z + n, x - n, y + n, z + n,  # front
        x + n, y - n, z - n, x - n, y - n, z - n,
        x - n, y + n, z - n, x + n, y + n, z - n,  # back
    ]


def tex_coord(x, y, n=None):
    """Return the bounding vertices of one textured square in the atlas."""
    if n is None:
        n = _atlas_grid
    m = 1.0 / n
    dx = x * m
    dy = y * m
    return dx, dy, dx + m, dy, dx + m, dy + m, dx, dy + m


def tex_coords(top, bottom, side, n=None):
    """Return texture coordinates for top, bottom and four side faces."""
    result = []
    result.extend(tex_coord(*top, n=n))
    result.extend(tex_coord(*bottom, n=n))
    result.extend(tex_coord(*side, n=n) * 4)
    return result
