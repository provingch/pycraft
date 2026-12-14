"""Geometry and texture-coordinate helpers."""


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


def tex_coord(x, y, n=4):
    """Return the bounding vertices of one textured square in the atlas."""
    m = 1.0 / n
    dx = x * m
    dy = y * m
    return dx, dy, dx + m, dy, dx + m, dy + m, dx, dy + m


def tex_coords(top, bottom, side):
    """Return texture coordinates for top, bottom and four side faces."""
    result = []
    result.extend(tex_coord(*top))
    result.extend(tex_coord(*bottom))
    result.extend(tex_coord(*side) * 4)
    return result
