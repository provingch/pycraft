"""Geometry and texture-coordinate helpers."""

from .config import ATLAS_GRID

# Mutable atlas grid so fallback texture.png (4x4) and jar atlas (16x16) both work.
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
    if x >= n or y >= n:
        # The 4x4 fallback atlas lacks most blocks: show stone, not a random tile.
        x, y = 2, 1
    m = 1.0 / n
    # A hair inside the tile, so that rounding never shows the next one.
    gap = m / 512
    left, bottom = x * m + gap, y * m + gap
    right, top = (x + 1) * m - gap, (y + 1) * m - gap
    return left, bottom, right, bottom, right, top, left, top


def cross_vertices(x, y, z):
    """Two crossed vertical planes (both sides), used for plants."""
    n = 0.45
    quads = []
    for ax, az, bx, bz in ((-n, -n, n, n), (n, n, -n, -n), (-n, n, n, -n), (n, -n, -n, n)):
        quads += [
            x + ax, y - 0.5, z + az, x + bx, y - 0.5, z + bz,
            x + bx, y + 0.5, z + bz, x + ax, y + 0.5, z + az,
        ]
    return quads


def torch_vertices(x, y, z):
    """Four full-height planes around a 2-pixel-wide stick, plus its top."""
    n, t = 0.5, 1.0 / 16
    top = y - 0.5 + 10.0 / 16
    return [
        x - t, y - n, z - n, x - t, y - n, z + n, x - t, y + n, z + n, x - t, y + n, z - n,
        x + t, y - n, z + n, x + t, y - n, z - n, x + t, y + n, z - n, x + t, y + n, z + n,
        x - n, y - n, z + t, x + n, y - n, z + t, x + n, y + n, z + t, x - n, y + n, z + t,
        x + n, y - n, z - t, x - n, y - n, z - t, x - n, y + n, z - t, x + n, y + n, z - t,
        x - t, top, z - t, x - t, top, z + t, x + t, top, z + t, x + t, top, z - t,
    ]


def tex_coords(top, bottom, side, front=None, n=None):
    """Return texture coordinates for top, bottom, left, right, front and back."""
    result = []
    for tile in (top, bottom, side, side, front or side, side):
        result.extend(tex_coord(*tile, n=n))
    return result
