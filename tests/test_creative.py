"""The creative inventory. Run with: python -m unittest discover tests"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pycraft import blocks, creative, items  # noqa: E402


class CreativeTest(unittest.TestCase):
    def test_everything_is_in_some_tab(self):
        """A new block or item has to be put in a tab, or nobody could take it."""
        found = [stack['id'] for stack in creative.palettes()[creative.SEARCH]]
        self.assertEqual(len(found), len(set(found)))
        self.assertEqual(set(found), set(blocks.all_placeable()) | set(items.ITEMS))
        self.assertEqual([creative.TABS[tab][0] for tab in (creative.SEARCH, creative.SURVIVAL)],
                         ['Search Items', 'Survival Inventory'])
