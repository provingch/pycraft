"""Sharing out a long row of places among things of different sizes."""

import bisect


class Room(object):
    def __init__(self, size):
        self.size = size
        # The parts without use, in order: (first place, how many).
        self.free = [(0, size)]

    def is_empty(self):
        return self.free == [(0, self.size)]

    def take(self, count):
        """Return the first of some places together, or None if there aren't as many."""
        for i, (first, size) in enumerate(self.free):
            if size >= count:
                self.free[i:i + 1] = [(first + count, size - count)] if size > count else []
                return first
        return None

    def give(self, first, count):
        """Get back some places."""
        i = bisect.bisect(self.free, (first, count))
        if i < len(self.free) and self.free[i][0] == first + count:
            count += self.free.pop(i)[1]
        if i and sum(self.free[i - 1]) == first:
            before, size = self.free.pop(i - 1)
            first, count, i = before, count + size, i - 1
        self.free.insert(i, (first, count))
