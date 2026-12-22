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
    return solid['color'][::4, 3]


class LeavesTest(unittest.TestCase):
    def test_only_the_outer_layer_is_seen_through(self):
        kinds = build((slice(4, 9),) * 3)
        # A cube of 5 has 27 leaves inside, solid, whose outer faces close the view: 9 on each side.
        self.assertEqual((kinds >= 128).sum(), 6 * 9)
        # The other 98 draw every face but those against the ones inside.
        self.assertEqual((kinds < 128).sum(), 98 * 6 - 6 * 9)

    def test_a_small_crown_is_as_always(self):
        self.assertEqual(build((slice(4, 6),) * 3).size, 8 * 6)

    def test_fast_leaves_only_show_their_outside(self):
        self.assertEqual(build((slice(4, 9),) * 3, fast=True).size, 6 * 25)


if __name__ == '__main__':
    unittest.main()
