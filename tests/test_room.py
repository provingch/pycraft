"""Where meshes go in the graphics card: python -m unittest tests/test_room.py"""

import random
import unittest

from pycraft.room import Room


class RoomTest(unittest.TestCase):
    def test_nothing_shares_its_place(self):
        rng, room, taken = random.Random(1), Room(1000), {}
        full = 0
        for _ in range(3000):
            if taken and rng.random() < 0.45:
                first = rng.choice(list(taken))
                room.give(first, taken.pop(first))
            else:
                count = rng.randint(1, 80)
                first = room.take(count)
                if first is None:
                    full += 1
                    continue
                taken[first] = count
            # What is taken and what is free cover everything once, and free parts are never split.
            parts = sorted(list(taken.items()) + room.free)
            self.assertEqual([first for first, _ in parts], [0] + [sum(part) for part in parts][:-1])
            self.assertEqual(sum(parts[-1]), 1000)
            ends = {sum(part) for part in room.free}
            self.assertFalse(ends & {first for first, _ in room.free})
        self.assertGreater(full, 0)
        for first, count in taken.items():
            room.give(first, count)
        self.assertTrue(room.is_empty())


if __name__ == '__main__':
    unittest.main()
