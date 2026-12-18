"""Maps: they draw the land around the player while they are held, as in 1.0.

A map is 128 by 128 pixels, each one 8 by 8 blocks, around the place where it
was first held. Each pixel is a color and a shade, by the height of the land
compared with the pixel to its north.
"""

import base64
import math
import zlib

import numpy as np

from . import blocks, items
from .config import WORLD_HEIGHT

SIZE = 128
SCALE = 8
# Pixels around the player that a map sees.
SIGHT = 16
# Columns of pixels drawn each second.
COLUMNS_PER_SECOND = 120

# Colors of 1.0, by what blocks are made of.
COLORS = [
    (0, 0, 0), (127, 178, 56), (247, 233, 163), (167, 167, 167), (255, 0, 0), (160, 160, 255), (167, 167, 167),
    (0, 124, 0), (255, 255, 255), (164, 168, 184), (183, 106, 47), (112, 112, 112), (64, 64, 255), (104, 83, 50),
]
NONE, GRASS, SAND, CLOTH, FIRE, ICE, IRON, FOLIAGE, SNOW, CLAY, DIRT, STONE, WATER, WOOD = range(14)
SHADES = (180, 220, 255)


def _color_of(block_id):
    block = blocks.BLOCKS.get(block_id)
    if block is None:
        return NONE
    name = block['name'].lower()
    for words, color in (
            (('water',), WATER), (('lava', 'fire', 'tnt'), FIRE), (('ice',), ICE), (('snow',), SNOW),
            (('grass block', 'grass'), GRASS), (('leaves', 'cactus', 'fern', 'sapling', 'vine', 'flower', 'poppy',
                                                 'dandelion', 'reed', 'cane', 'lily', 'wheat', 'melon', 'pumpkin'),
                                                FOLIAGE),
            (('sand', 'gravel'), SAND), (('clay',), CLAY), (('dirt', 'farmland', 'mycelium', 'soul'), DIRT),
            (('wool', 'cobweb', 'bed'), CLOTH), (('iron', 'gold', 'diamond', 'lapis block'), IRON),
            (('plank', 'log', 'wood', 'bookshelf', 'chest', 'crafting', 'door', 'fence', 'sign', 'mushroom'), WOOD)):
        if any(word in name for word in words):
            return color
    return STONE


COLOR_OF = np.zeros(256, np.uint8)
for _block_id in blocks.BLOCKS:
    if 0 <= _block_id < 256:
        COLOR_OF[_block_id] = _color_of(_block_id)

# Pixel value -> RGBA. Values are color * 3 + shade + 1, and 0 is a place not seen.
PALETTE = np.zeros((len(COLORS) * 3 + 1, 4), np.uint8)
for _color, (_r, _g, _b) in enumerate(COLORS):
    for _shade, _light in enumerate(SHADES):
        PALETTE[_color * 3 + _shade + 1] = (_r * _light // 255, _g * _light // 255, _b * _light // 255, 255)


class Maps(object):
    """Every map of a world, by number. ``game`` is the window."""

    def __init__(self, game):
        self.game = game
        self.all = {}
        self.column = 0
        self.due = 0.0

    def state(self):
        return {str(number): {'x': m['x'], 'z': m['z'], 'dimension': m['dimension'],
                              'pixels': base64.b64encode(zlib.compress(bytes(m['pixels']))).decode('ascii')}
                for number, m in self.all.items()}

    def load(self, saved):
        self.all = {}
        for number, entry in (saved or {}).items():
            try:
                pixels = bytearray(zlib.decompress(base64.b64decode(entry['pixels'])))
            except (KeyError, ValueError, zlib.error):
                continue
            if len(pixels) == SIZE * SIZE:
                self.all[int(number)] = {'x': int(entry['x']), 'z': int(entry['z']),
                                         'dimension': entry.get('dimension', 0), 'pixels': pixels, 'version': 0}

    def new(self, position, dimension):
        """Start a map around a place. Return its number."""
        number = max(self.all, default=-1) + 1
        self.all[number] = {'x': int(math.floor(position[0])), 'z': int(math.floor(position[2])),
                            'dimension': dimension, 'pixels': bytearray(SIZE * SIZE), 'version': 0}
        return number

    def tick(self, dt, stack):
        """Draw a bit more of the map in the player's hand."""
        if not stack or stack['id'] != items.MAP:
            return
        game = self.game
        if stack.get('map') not in self.all:
            stack['map'] = self.new(game.position, game.model.dimension)
        m = self.all[stack['map']]
        if m['dimension'] != game.model.dimension:
            return
        self.due += dt * COLUMNS_PER_SECOND
        px, pz = self.pixel(m, game.position)
        while self.due >= 1:
            self.due -= 1
            self.column = (self.column + 1) % (SIGHT * 2 + 1)
            self._draw_column(m, px + self.column - SIGHT, (px, pz))


    @staticmethod
    def pixel(m, position):
        """Return the pixel of a map where a place is, maybe outside of it."""
        return (int(math.floor((position[0] - m['x']) / SCALE)) + SIZE // 2,
                int(math.floor((position[2] - m['z']) / SCALE)) + SIZE // 2)

    def _top(self, x, z):
        """Return the highest block of a column and its height, or None if it isn't loaded."""
        chunk = self.game.model.world.chunks.get((x >> 4, z >> 4))
        if chunk is None:
            return None
        column = chunk.block_array[:, z & 15, x & 15]
        filled = np.flatnonzero(column)
        if not len(filled):
            return 0, 0
        y = int(filled[-1])
        return int(column[y]), y

    def _draw_column(self, m, px, center):
        cx, pz = center
        if not 0 <= px < SIZE:
            return
        changed = False
        north = None
        for row in range(pz - SIGHT - 1, pz + SIGHT + 1):
            if not 0 <= row < SIZE:
                north = None
                continue
            x = m['x'] + (px - SIZE // 2) * SCALE + SCALE // 2
            z = m['z'] + (row - SIZE // 2) * SCALE + SCALE // 2
            top = self._top(x, z)
            if top is None:
                north = None
                continue
            block_id, height = top
            color = int(COLOR_OF[block_id])
            if north is not None and (px - cx) ** 2 + (row - pz) ** 2 <= SIGHT * SIGHT:
                shade = 2 if height > north else 1 if height == north else 0
                value = color * 3 + shade + 1 if color else 0
                if m['pixels'][row * SIZE + px] != value:
                    m['pixels'][row * SIZE + px] = value
                    changed = True
            north = height
        if changed:
            m['version'] += 1

    def image(self, m):
        """Return the RGBA bytes of a map, from its top row."""
        return PALETTE[np.frombuffer(bytes(m['pixels']), np.uint8)].tobytes()
