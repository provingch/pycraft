"""Which sections hide others: python -m unittest tests/test_sight.py"""

import unittest

import numpy as np

from pycraft.sight import CLOSED, OPEN, Sight, passages

REACH = 2


def look(clear, x, y, z):
    """Return what is seen from a section of a world given by its clear cells, as [x, y, z] from its corner."""
    sight = Sight()
    for cx in range(clear.shape[0] // 16):
        for cy in range(8):
            for cz in range(clear.shape[2] // 16):
                part = clear[cx * 16:cx * 16 + 16, cy * 16:cy * 16 + 16, cz * 16:cz * 16 + 16]
                sight.set((cx, cz, cy), passages(part.transpose(1, 2, 0)))
    return sight.seen_from(x, y, z, REACH)


class SightTest(unittest.TestCase):
    def test_passages(self):
        cells = np.zeros((16, 16, 16), bool)
        self.assertEqual(passages(cells), CLOSED)
        self.assertEqual(passages(~cells), OPEN)
        # A tunnel along x, and a hole in the top that doesn't meet it.
        cells[5, 5, :] = cells[12:, 9, 9] = True
        self.assertEqual(passages(cells), (1, 0, 12, 12, 0, 0))

    def test_a_cave_is_hidden_until_it_is_opened(self):
        clear = np.zeros((80, 128, 80), bool)
        clear[:, 64:] = True
        clear[34:46, 20:28, 34:46] = True
        self.assertFalse(look(clear, 2, 4, 2)[REACH + 1, 2, REACH + 1])
        clear[40, 28:64, 40] = True
        self.assertTrue(look(clear, 2, 4, 2)[REACH + 1, 2, REACH + 1])

    def test_nothing_in_sight_is_hidden(self):
        """Whatever a straight line gets to, through a world of random lumps, has to be drawn."""
        rng = np.random.default_rng(3)
        hidden = reached = 0
        for size, amount in ((4, 0.4), (8, 0.5), (8, 0.7), (16, 0.6)):
            lumps = rng.random((80 // size, 128 // size, 80 // size)) < amount
            clear = ~lumps.repeat(size, 0).repeat(size, 1).repeat(size, 2)
            eye = np.array((40.3, 70.2, 39.1))
            clear[38:43, 68:73, 37:42] = True
            seen = look(clear, 2, 4, 2)
            hidden += (~seen).sum()
            for ray in rng.normal(size=(300, 3)):
                spots = np.floor(eye + ray / np.linalg.norm(ray) * np.arange(0, 60, 0.02)[:, None]).astype(int)
                spots = spots[((spots >= 0) & (spots < clear.shape)).all(1)]
                walls = np.flatnonzero(~clear[tuple(spots.T)])
                # Up to the wall itself, which is what is drawn.
                spots = np.unique(spots[:walls[0] + 1 if walls.size else None] // 16, axis=0)
                self.assertTrue(seen[spots[:, 0] - 2 + REACH + 1, spots[:, 1] + 1, spots[:, 2] - 2 + REACH + 1].all())
                reached += len(spots)
        self.assertGreater(hidden, 0)
        self.assertGreater(reached, 1200)


if __name__ == '__main__':
    unittest.main()
