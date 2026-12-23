"""Which faces of the blocks are drawn: python -m unittest tests/test_mesher.py"""

import types
import unittest

import numpy as np

from pycraft import blocks
from pycraft.mesher import Mesher


def build(cells, fast=False):
    """Return the kinds of the faces of a section alone in the air, by the alpha the shader reads."""
    chunk = types.SimpleNamespace(x=0, z=0, block_array=np.zeros((16, 16, 16), np.uint8),
                                  meta_array=np.zeros((16, 16, 16), np.uint8), biomes=np.zeros((16, 16), np.uint8))
    chunk.block_array[cells] = blocks.LEAVES
    store = types.SimpleNamespace(padded=lambda chunk, name, bottom, top, below, above: np.pad(
        getattr(chunk, name, np.zeros((16, 16, 16), np.uint8)), 1))
    mesher = Mesher(store)
    mesher.set_fast(fast)
    solid, _ = mesher.build(chunk, 0)
    return np.concatenate([quads['color'][::4, 3] for quads in solid if quads is not None])


class LeavesTest(unittest.TestCase):
    def test_only_the_outer_layers_are_seen_through(self):
        kinds = build((slice(3, 12),) * 3)
        # Under three layers, a cube of 9 has another of 3, solid, whose outer faces close the view: 9 on each side.
        self.assertEqual((kinds >= 128).sum(), 6 * 9)
        # The others draw every face but those against the solid ones.
        self.assertEqual((kinds < 128).sum(), (9 ** 3 - 3 ** 3) * 6 - 6 * 9)

    def test_a_crown_is_all_seen_through(self):
        self.assertEqual(build((slice(4, 9),) * 3).size, 125 * 6)

    def test_fast_leaves_only_show_their_outside(self):
        self.assertEqual(build((slice(4, 9),) * 3, fast=True).size, 6 * 25)


if __name__ == '__main__':
    unittest.main()
