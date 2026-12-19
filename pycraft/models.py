"""Mob models: their boxes, textures and how they are drawn.

Boxes use Minecraft's own measures, to match its textures: pixels, with y
growing downwards from 24 pixels above the ground and the face towards -z.
"""

import math

import numpy as np
from pyglet.gl import *

from .mesher import VERTEX
from .meshes import compile_quads

PIXEL = 1.0 / 16

WOOL_TINTS = {
    'white': (1.0, 1.0, 1.0), 'black': (0.12, 0.12, 0.13), 'gray': (0.3, 0.32, 0.33),
    'light_gray': (0.6, 0.6, 0.58), 'brown': (0.5, 0.33, 0.2), 'pink': (0.95, 0.62, 0.7),
}


class Part(object):
    """Boxes that move together around a pivot.

    Each box is (u, v, x, y, z, width, height, depth) and, optionally, how much
    it grows without changing its texture. ``swing`` is how the part follows
    the steps, from -1 to 1, around ``axis``.
    """

    def __init__(self, pivot, *boxes, turn=(0, 0, 0), swing=0.0, axis=(1, 0, 0)):
        self.pivot, self.boxes = pivot, boxes
        self.turn, self.swing, self.axis = turn, swing, axis


class Layer(object):
    """Parts that share a texture. The first texture found is used."""

    def __init__(self, textures, color, parts, wool=False, glows=False, size=None, shooting=None, clear=False,
                 tint=None):
        self.textures, self.color, self.parts = textures, color, parts
        # Measures of the texture that the boxes use, if it may come with others.
        self.size = size
        # Texture while it shoots.
        self.shooting = shooting
        # Wool is dyed and can be sheared; what glows ignores the light.
        self.wool, self.glows = wool, glows
        # It lets through what is inside it.
        self.clear = clear
        # A color that the texture takes, as a collar does.
        self.tint = tint
        # The parts drawn, when not all of them are: armor covers some.
        self.only = None


def _legs(u, v, size, length, x, back, front, top, left=0):
    """Return four legs; the ones across from each other move together."""
    box = (u, v, -size / 2.0, left, -size / 2.0, size, length, size)
    return [Part((px, top, pz), box, swing=swing) for px, pz, swing in (
        (-x, back, 1), (x, back, -1), (-x, front, -1), (x, front, 1))]


def _person(size, arms_up):
    """Return a zombie or skeleton, with limbs ``size`` pixels wide."""
    half = size / 2.0
    arm = -90 if arms_up else 0
    move = 0 if arms_up else 1
    return [
        Part((0, 0, 0), (0, 0, -4, -8, -4, 8, 8, 8)),
        Part((0, 0, 0), (16, 16, -4, 0, -2, 8, 12, 4)),
        Part((-4 - half, 2, 0), (40, 16, -half, -2, -half, size, 12, size), turn=(arm, 0, 0), swing=move),
        Part((4 + half, 2, 0), (40, 16, -half, -2, -half, size, 12, size), turn=(arm, 0, 0), swing=-move),
        Part((-2, 12, 0), (0, 16, -half, 0, -half, size, 12, size), swing=-1),
        Part((2, 12, 0), (0, 16, -half, 0, -half, size, 12, size), swing=1),
    ]


def _spider_legs():
    """Return eight legs spread like a fan."""
    parts = []
    for i, (tilt, spread) in enumerate(((45, 45), (33.3, 22.5), (33.3, -22.5), (45, -45))):
        swing = 0.6 if i % 2 else -0.6
        parts.append(Part((-4, 15, 2 - i), (18, 0, -15, -1, -1, 16, 2, 2),
                          turn=(0, spread, -tilt), swing=swing, axis=(0, 1, 0)))
        parts.append(Part((4, 15, 2 - i), (18, 0, -1, -1, -1, 16, 2, 2),
                          turn=(0, -spread, tilt), swing=swing, axis=(0, 1, 0)))
    return parts


_LYING = (90, 0, 0)


def _pigman():
    """Return a zombie pigman: a person with a wide head, a snout, tusks and only one ear."""
    parts = [
        Part((0, 0, 0), (0, 0, -5, -8, -4, 10, 8, 8), (31, 1, -2, -4, -5, 4, 4, 1),
             (2, 4, 2, -2, -5, 1, 2, 1), (2, 0, -3, -2, -5, 1, 2, 1), (51, 6, 4.5, -6, -2, 1, 5, 4)),
        Part((0, 0, 0), (16, 16, -4, 0, -2, 8, 12, 4)),
    ]
    for side, (u, v) in ((-1, (40, 16)), (1, (32, 48))):
        parts.append(Part((6 * side, 2, 0), (u, v, -2, -2, -2, 4, 12, 4), turn=(-90, 0, 0)))
    for side, (u, v), (cu, cv) in ((-1, (0, 16), (0, 32)), (1, (16, 48), (0, 48))):
        parts.append(Part((2 * side, 12, 0), (u, v, -2, 0, -2, 4, 12, 4), (cu, cv, -2, 0, -2, 4, 12, 4, 0.25),
                          swing=side))
    return parts


# Tentacles of a ghast: their length, in rows of three.
_TENTACLES = (9, 13, 10, 12, 8, 14, 11, 9, 13)


def _ghast():
    return [Part((0, 16, 0), (0, 0, -8, -8, -8, 16, 16, 16))] + [
        Part(((i % 3 - 1) * 5 + (1.2 if i // 3 % 2 else -1.2), 23, (i // 3 - 1) * 5),
             (0, 0, -1, 0, -1, 2, length, 2)) for i, length in enumerate(_TENTACLES)]


def _magma_cube():
    """Return eight slices around a core of lava."""
    return [Part((0, 18, 0), (24, 40, -2, 0, -2, 4, 4, 4))] + [
        Part((0, 16 + i, 0), (i // 4 * 32, i % 4 * 9, -4, 0, -4, 8, 1, 8)) for i in range(8)]


def _blaze_rod(index, age):
    """Return where one of the twelve rods of a blaze is, in pixels: three rings that turn."""
    ring, i = divmod(index, 4)
    speed, start, radius, height, wave = ((-6.3, 0.0, 9, -2, 5.0), (1.9, 0.8, 7, 2, 5.0), (-3.1, 0.5, 5, 11, 10.0))[ring]
    angle = age * speed + start + i * math.pi / 2
    return math.cos(angle) * radius, height + math.cos(index * 0.5 + age * wave), math.sin(angle) * radius


def _villager(grow):
    """Return a villager with its arms crossed. ``grow`` keeps each layer of clothes over the last one."""
    return [
        Part((0, 0, 0), (0, 0, -4, -10, -4, 8, 10, 8, grow), (24, 0, -1, -3, -6, 2, 4, 2, grow),
             (32, 0, -4, -10, -4, 8, 10, 8, 0.51 + grow)),
        Part((0, 0, 0), (16, 20, -4, 0, -3, 8, 12, 6, grow), (0, 38, -4, 0, -3, 8, 20, 6, 0.5 + grow)),
        Part((0, 3, -1), (44, 22, -8, -2, -2, 4, 8, 4, grow), (44, 22, 4, -2, -2, 4, 8, 4, grow),
             (40, 38, -4, 2, -2, 8, 4, 4, grow), turn=(-43, 0, 0)),
        Part((-2, 12, 0), (0, 22, -2, 0, -2, 4, 12, 4, grow), swing=-1),
        Part((2, 12, 0), (0, 22, -2, 0, -2, 4, 12, 4, grow), swing=1),
    ]


# Job of a villager -> the clothes of it in the JAR.
JOBS = {'farmer': 'farmer', 'butcher': 'butcher', 'librarian': 'librarian', 'cleric': 'cleric', 'smith': 'weaponsmith'}
ROBES = {'farmer': (0.55, 0.4, 0.25), 'butcher': (0.85, 0.85, 0.8), 'librarian': (0.9, 0.9, 0.85),
         'cleric': (0.5, 0.25, 0.5), 'smith': (0.2, 0.2, 0.2)}


def villager_kind(mob):
    """Return the name of the model of a villager."""
    return 'villager_%s_%s' % (mob.get('style', 'plains'), mob.get('job', 'farmer'))


# Mobs that are another one with a different size.
SCALES = {'ghast': ('ghast', 4.0), 'magma_cube': ('magma_cube', 4.08), 'medium_magma_cube': ('magma_cube', 2.04),
          'small_magma_cube': ('magma_cube', 1.02), 'slime': ('slime', 4.08), 'medium_slime': ('slime', 2.04),
          'small_slime': ('slime', 1.02), 'cave_spider': ('cave_spider', 0.7), 'player': ('player', 0.9375)}

def _crouch(part_index, crouch):
    """Bend a part of the player as they crouch: the body forward, the head and arms down, the legs back."""
    if part_index == 0:
        glTranslatef(0, -4.2 * crouch * PIXEL, 0)
    elif part_index == 1:
        glTranslatef(0, -3.2 * crouch * PIXEL, 0)
        glRotatef(28.6 * crouch, 1, 0, 0)
    elif part_index in (2, 3):
        glTranslatef(0, -3.2 * crouch * PIXEL, 0)
    else:
        glTranslatef(0, -0.2 * crouch * PIXEL, -4 * crouch * PIXEL)


def _player(outer):
    """Return the player: the skin, or ``outer``, its second layer of hair and clothes."""
    grow = 0.5 if outer else 0.0
    cloth = 0.25 if outer else 0.0

    def box(u, v, w, x, y, z, width, height, depth):
        u, v = (u + w[0], v + w[1]) if outer else (u, v)
        return (u, v, x, y, z, width, height, depth, w[2])

    return [
        Part((0, 0, 0), box(0, 0, (32, 0, grow), -4, -8, -4, 8, 8, 8)),
        Part((0, 0, 0), box(16, 16, (0, 16, cloth), -4, 0, -2, 8, 12, 4)),
        Part((-5, 2, 0), box(40, 16, (0, 16, cloth), -3, -2, -2, 4, 12, 4), swing=1),
        Part((5, 2, 0), box(32, 48, (16, 0, cloth), -1, -2, -2, 4, 12, 4), swing=-1),
        Part((-1.9, 12, 0), box(0, 16, (0, 16, cloth), -2, 0, -2, 4, 12, 4), swing=-1),
        Part((1.9, 12, 0), box(16, 48, (-16, 0, cloth), -2, 0, -2, 4, 12, 4), swing=1),
    ]


def _armor_parts(grow):
    """Return the boxes of armor around a person, in the order of the parts of the player."""
    return [
        Part((0, 0, 0), (0, 0, -4, -8, -4, 8, 8, 8, grow)),
        Part((0, 0, 0), (16, 16, -4, 0, -2, 8, 12, 4, grow)),
        # Arms and legs swing as the ones of the player.
        Part((-5, 2, 0), (40, 16, -3, -2, -2, 4, 12, 4, grow), swing=1),
        Part((5, 2, 0), (40, 16, -1, -2, -2, 4, 12, 4, grow), swing=-1),
        Part((-1.9, 12, 0), (0, 16, -2, 0, -2, 4, 12, 4, grow), swing=-1),
        Part((1.9, 12, 0), (0, 16, -2, 0, -2, 4, 12, 4, grow), swing=1),
    ]


# Armor: the parts each piece covers, how far out, and the color of each material without its texture.
ARMOR_COVERS = ({0}, {1, 2, 3}, {1, 4, 5}, {4, 5})
ARMOR_MATERIALS = {'leather': (0.63, 0.4, 0.25), 'gold': (0.95, 0.8, 0.25), 'chainmail': (0.55, 0.55, 0.58),
                   'iron': (0.82, 0.82, 0.82), 'diamond': (0.4, 0.88, 0.85)}


def armor_model(material, piece):
    """Return the name of the model of a piece of armor, making it the first time."""
    name = 'armor_%s_%d' % (material, piece)
    if name not in MODELS:
        folder = 'humanoid_leggings' if piece == 2 else 'humanoid'
        path = 'entity/equipment/%s/%s' % (folder, material)
        grow = 0.5 if piece == 2 else 1.0
        # Leather comes dyed brown already, from where textures are loaded.
        layers = [Layer((path,), ARMOR_MATERIALS[material], _armor_parts(grow), size=(64, 32))]
        if material == 'leather':
            layers.append(Layer((path + '_overlay',), None, _armor_parts(grow + 0.01), size=(64, 32)))
        for layer in layers:
            layer.only = ARMOR_COVERS[piece]
        MODELS[name] = layers
    return name


MODELS = {
    'player': [Layer(('entity/player/wide/steve', 'entity/steve', 'char'), (0.55, 0.4, 0.3), _player(False),
                     size=(64, 64)),
               Layer(('entity/player/wide/steve', 'entity/steve'), None, _player(True), size=(64, 64))],
    'pigman': [Layer(('entity/piglin/zombified_piglin',), (0.85, 0.5, 0.5), _pigman(), size=(64, 64))],
    'ghast': [Layer(('entity/ghast/ghast', 'entity/ghast'), (0.95, 0.95, 0.95), _ghast(), size=(64, 32),
                    shooting=('entity/ghast/ghast_shooting', 'entity/ghast_fire'))],
    'blaze': [Layer(('entity/blaze/blaze', 'entity/blaze'), (0.95, 0.7, 0.1), [
        Part((0, 0, 0), (0, 0, -4, -4, -4, 8, 8, 8))] + [
            Part((0, 0, 0), (0, 16, 0, 0, 0, 2, 8, 2)) for _ in range(12)], glows=True)],
    'magma_cube': [Layer(('entity/slime/magmacube',), (0.3, 0.1, 0.05), _magma_cube(), size=(64, 64), glows=True)],
    # A slime: a core with eyes and a mouth inside a jelly that lets it be seen.
    'slime': [
        Layer(('entity/slime/slime', 'entity/slime'), (0.3, 0.6, 0.25), [
            Part((0, 0, 0), (0, 16, -3, 17, -3, 6, 6, 6)),
            Part((0, 0, 0), (32, 0, -3.25, 18, -3.5, 2, 2, 2), (32, 4, 1.25, 18, -3.5, 2, 2, 2),
                 (32, 8, 0, 21, -3.5, 1, 1, 1)),
        ], size=(64, 32)),
        Layer(('entity/slime/slime', 'entity/slime'), (0.45, 0.8, 0.4), [
            Part((0, 0, 0), (0, 0, -4, 16, -4, 8, 8, 8)),
        ], size=(64, 32), clear=True),
    ],
    # A squid: a body and eight tentacles around the bottom of it, that open outwards.
    'squid': [Layer(('entity/squid/squid', 'entity/squid'), (0.25, 0.3, 0.45), [
        Part((0, 16, 0), (0, 0, -6, -8, -6, 12, 16, 12))] + [
        Part((math.cos(i * math.pi / 4) * 5, 23, math.sin(i * math.pi / 4) * 5), (48, 0, -1, 0, -1, 2, 18, 2),
             turn=(0, i * -45 + 90, 0), axis=(math.sin(i * math.pi / 4), 0, math.cos(i * math.pi / 4)))
        for i in range(8)], size=(64, 32))],
    # A snow golem: three balls of snow and two sticks. Its pumpkin is drawn apart.
    'snow_golem': [Layer(('entity/snow_golem/snow_golem', 'entity/snowman'), (0.95, 0.95, 0.97), [
        Part((0, 4, 0), (0, 0, -4, -8, -4, 8, 8, 8, -0.5)),
        Part((0, 13, 0), (0, 16, -5, -10, -5, 10, 10, 10, -0.5)),
        Part((0, 24, 0), (0, 36, -6, -12, -6, 12, 12, 12, -0.5)),
        Part((5, 6, 0), (32, 0, -1, 0, -1, 12, 2, 2, -0.5), turn=(0, 0, -40)),
        Part((-5, 6, 0), (32, 0, -11, 0, -1, 12, 2, 2, -0.5), turn=(0, 0, 40)),
    ], size=(64, 64))],
    'zombie': [Layer(('entity/zombie/zombie', 'entity/zombie'), (0.25, 0.5, 0.25), _person(4, True))],
    'skeleton': [Layer(('entity/skeleton/skeleton', 'entity/skeleton'), (0.8, 0.8, 0.8), _person(2, False))],
    'creeper': [Layer(('entity/creeper/creeper', 'entity/creeper'), (0.35, 0.75, 0.3), [
        Part((0, 6, 0), (0, 0, -4, -8, -4, 8, 8, 8)),
        Part((0, 6, 0), (16, 16, -4, 0, -2, 8, 12, 4)),
    ] + _legs(0, 16, 4, 6, 2, 4, -4, 18))],
    'spider': [
        Layer(('entity/spider/spider', 'entity/spider'), (0.2, 0.17, 0.15), [
            Part((0, 15, -3), (32, 4, -4, -4, -8, 8, 8, 8)),
            Part((0, 15, 0), (0, 0, -3, -3, -3, 6, 6, 6)),
            Part((0, 15, 9), (0, 12, -5, -4, -6, 10, 8, 12)),
        ] + _spider_legs()),
        Layer(('entity/spider/spider_eyes', 'entity/spider_eyes'), None, [
            Part((0, 15, -3), (32, 4, -4, -4, -8, 8, 8, 8, 0.02)),
        ], glows=True),
    ],
    'cave_spider': [
        Layer(('entity/spider/cave_spider', 'entity/cave_spider'), (0.1, 0.25, 0.28), [
            Part((0, 15, -3), (32, 4, -4, -4, -8, 8, 8, 8)),
            Part((0, 15, 0), (0, 0, -3, -3, -3, 6, 6, 6)),
            Part((0, 15, 9), (0, 12, -5, -4, -6, 10, 8, 12)),
        ] + _spider_legs()),
        Layer(('entity/spider/spider_eyes', 'entity/spider_eyes'), None, [
            Part((0, 15, -3), (32, 4, -4, -4, -8, 8, 8, 8, 0.02)),
        ], glows=True),
    ],
    'cow': [Layer(('entity/cow/cow_temperate', 'entity/cow/cow', 'entity/cow'), (0.3, 0.22, 0.15), [
        Part((0, 4, -8), (0, 0, -4, -4, -6, 8, 8, 6), (22, 0, -5, -5, -4, 1, 3, 1), (22, 0, 4, -5, -4, 1, 3, 1)),
        Part((0, 5, 2), (18, 4, -6, -10, -7, 12, 18, 10), (52, 0, -2, 2, -8, 4, 6, 1), turn=_LYING),
    ] + _legs(0, 16, 4, 12, 4, 7, -6, 12))],
    'pig': [Layer(('entity/pig/pig_temperate', 'entity/pig/pig', 'entity/pig'), (0.93, 0.6, 0.6), [
        Part((0, 12, -6), (0, 0, -4, -4, -8, 8, 8, 8), (16, 16, -2, 0, -9, 4, 3, 1)),
        Part((0, 11, 2), (28, 8, -5, -10, -7, 10, 16, 8), turn=_LYING),
    ] + _legs(0, 16, 4, 6, 3, 7, -5, 18))],
    'sheep': [
        Layer(('entity/sheep/sheep', 'entity/sheep'), (0.75, 0.6, 0.5), [
            Part((0, 6, -8), (0, 0, -3, -4, -6, 6, 6, 8)),
            Part((0, 5, 2), (28, 8, -4, -10, -7, 8, 16, 6), turn=_LYING),
        ] + _legs(0, 16, 4, 12, 3, 7, -5, 12)),
        Layer(('entity/sheep/sheep_wool', 'entity/sheep/sheep_fur', 'entity/sheep_fur'), (0.95, 0.95, 0.95), [
            Part((0, 6, -8), (0, 0, -3, -4, -4, 6, 6, 6, 0.6)),
            Part((0, 5, 2), (28, 8, -4, -10, -7, 8, 16, 6, 1.75), turn=_LYING),
        ] + [Part(leg.pivot, (0, 16, -2, 0, -2, 4, 6, 4, 0.5), swing=leg.swing)
             for leg in _legs(0, 16, 4, 6, 3, 7, -5, 12)], wool=True),
    ],
    'chicken': [Layer(('entity/chicken/chicken_temperate', 'entity/chicken', 'entity/chicken/chicken'),
                      (0.95, 0.95, 0.95), [
        Part((0, 15, -4), (0, 0, -2, -6, -2, 4, 6, 3), (14, 0, -2, -4, -4, 4, 2, 2), (14, 4, -1, -2, -3, 2, 2, 2)),
        Part((0, 16, 0), (0, 9, -3, -4, -3, 6, 8, 6), turn=_LYING),
        Part((-2, 19, 1), (26, 0, -1, 0, -3, 3, 5, 3), swing=1),
        Part((1, 19, 1), (26, 0, -1, 0, -3, 3, 5, 3), swing=-1),
        Part((-4, 13, 0), (24, 13, 0, 0, -3, 1, 4, 6)),
        Part((4, 13, 0), (24, 13, -1, 0, -3, 1, 4, 6)),
    ])],
}

# A minecart: a bottom and four sides, 20 pixels long along x.
_SIDE = (0, 0, -8, -9, -1, 16, 8, 2)
# A silverfish: seven segments, smaller to both ends, that wiggle as it goes.
_SILVERFISH_SIZES = ((3, 2, 2), (4, 3, 2), (6, 4, 3), (3, 3, 3), (2, 2, 3), (2, 1, 2), (1, 1, 2))
_SILVERFISH_UV = ((0, 0), (0, 4), (0, 9), (0, 16), (0, 22), (11, 0), (13, 4))


def _silverfish():
    parts, z = [], -3.5
    for i, ((w, h, d), (u, v)) in enumerate(zip(_SILVERFISH_SIZES, _SILVERFISH_UV)):
        parts.append(Part((0, 24 - h, z), (u, v, -w / 2.0, 0, -d / 2.0, w, h, d),
                          swing=0.5 * (1 if i % 2 else -1) * min(i, 3), axis=(0, 1, 0)))
        if i < 6:
            z += (d + _SILVERFISH_SIZES[i + 1][2]) * 0.5
    return parts


MODELS['silverfish'] = [Layer(('entity/silverfish/silverfish', 'entity/silverfish'), (0.55, 0.55, 0.58),
                              _silverfish(), size=(64, 32))]

# An enderman: tall and thin, with eyes that glow. What it holds is drawn apart.
_ENDERMAN = [
    Part((0, -18, 0), (0, 0, -4, -8, -4, 8, 8, 8)),
    Part((0, -18, 0), (32, 16, -4, 0, -2, 8, 12, 4)),
    Part((-5, -16, 0), (56, 0, -1, -2, -1, 2, 30, 2), swing=0.4),
    Part((5, -16, 0), (56, 0, -1, -2, -1, 2, 30, 2), swing=-0.4),
    Part((-2, -6, 0), (56, 0, -1, 0, -1, 2, 30, 2), swing=-0.4),
    Part((2, -6, 0), (56, 0, -1, 0, -1, 2, 30, 2), swing=0.4),
]
MODELS['enderman'] = [
    Layer(('entity/enderman/enderman', 'entity/enderman'), (0.08, 0.06, 0.1), _ENDERMAN, size=(64, 32)),
    Layer(('entity/enderman/enderman_eyes', 'entity/enderman_eyes'), None, _ENDERMAN[:1], size=(64, 32), glows=True),
]
# Arms forward, holding a block.
CARRY_ARMS = -35

# A red cow, with mushrooms on its back drawn apart.
MODELS['mooshroom'] = [Layer(('entity/cow/mooshroom_red', 'entity/cow/red_mooshroom', 'entity/redcow'), (0.6, 0.12, 0.1),
                             MODELS['cow'][0].parts)]
MODELS['minecart'] = [Layer(('entity/minecart/minecart', 'entity/minecart'), (0.45, 0.45, 0.48), [
    Part((0, 21, 0), (0, 10, -10, -8, -1, 20, 16, 2), turn=(90, 0, 0)),
    Part((-9, 21, 0), _SIDE, turn=(0, 270, 0)), Part((9, 21, 0), _SIDE, turn=(0, 90, 0)),
    Part((0, 21, -7), _SIDE, turn=(0, 180, 0)), Part((0, 21, 7), _SIDE),
], size=(64, 32))]

# A boat, 28 pixels long along x: a bottom and four low sides.
_BOAT_SIDE = (-14, -7, -1, 28, 6, 2)
MODELS['boat'] = [Layer(('entity/boat/oak', 'entity/boat'), (0.62, 0.48, 0.3), [
    Part((0, 21, 1), (0, 0, -14, -9, -3, 28, 16, 3), turn=(90, 0, 0)),
    Part((-15, 22, 4), (0, 19, -13, -7, -1, 18, 6, 2), turn=(0, 270, 0)),
    Part((15, 22, 0), (0, 27, -8, -7, -1, 16, 6, 2), turn=(0, 90, 0)),
    Part((0, 22, -9), (0, 35) + _BOAT_SIDE, turn=(0, 180, 0)),
    Part((0, 22, 9), (0, 43) + _BOAT_SIDE),
], size=(128, 64))]

for _style in ('plains', 'desert'):
    for _job, _clothes in JOBS.items():
        MODELS['villager_%s_%s' % (_style, _job)] = [
            Layer(('entity/villager/villager',), ROBES[_job], _villager(0.0), size=(64, 64)),
            Layer(('entity/villager/type/' + _style,), None, _villager(0.01), size=(64, 64)),
            Layer(('entity/villager/profession/' + _clothes,), None, _villager(0.02), size=(64, 64)),
        ]


def _wolf(sitting, tail):
    """Return a wolf, standing or sitting, with its tail raised some degrees."""
    head = Part((-1, 13.5, -7), (0, 0, -3, -3, -2, 6, 6, 4), (16, 14, -3, -5, 0, 2, 2, 1), (16, 14, 1, -5, 0, 2, 2, 1),
                (0, 10, -1.5, 0, -5, 3, 3, 4))
    leg = (0, 18, -1, 0, -1, 2, 8, 2)
    if sitting:
        return [head, Part((0, 18, 0), (18, 14, -4, -2, -3, 6, 9, 6), turn=(45, 0, 0)),
                Part((-1, 16, -3), (21, 0, -4, -3, -3, 8, 6, 7), turn=(72, 0, 0)),
                Part((-2.5, 22, 2), leg, turn=(270, 0, 0)), Part((0.5, 22, 2), leg, turn=(270, 0, 0)),
                Part((-2.49, 17, -4), leg, turn=(333, 0, 0)), Part((0.51, 17, -4), leg, turn=(333, 0, 0)),
                Part((-1, 21, 6), (9, 18, -1, 0, -1, 2, 8, 2), turn=(tail, 0, 0))]
    return [head, Part((0, 14, 2), (18, 14, -4, -2, -3, 6, 9, 6), turn=(90, 0, 0)),
            Part((-1, 14, 2), (21, 0, -4, -3, -3, 8, 6, 7), turn=(90, 0, 0)),
            Part((-2.5, 16, 7), leg, swing=1), Part((0.5, 16, 7), leg, swing=-1),
            Part((-2.5, 16, -4), leg, swing=-1), Part((0.5, 16, -4), leg, swing=1),
            Part((-1, 12, 8), (9, 18, -1, 0, -1, 2, 8, 2), turn=(tail, 0, 0))]


def wolf_kind(mob):
    """Return the name of the model of a wolf, which depends on how it is."""
    mood = 'tame' if mob.get('tame') else 'angry' if mob.get('rage') else 'wild'
    return 'wolf_%s%s' % (mood, '_sitting' if mob.get('sitting') else '')


for _mood, _tail in (('wild', 36), ('tame', 50), ('angry', 80)):
    for _sitting in (False, True):
        _texture = 'entity/wolf/wolf' + ('' if _mood == 'wild' else '_' + _mood)
        _layers = [Layer((_texture, 'entity/wolf'), (0.75, 0.72, 0.68), _wolf(_sitting, _tail), size=(64, 32))]
        if _mood == 'tame':
            _layers.append(Layer(('entity/wolf/wolf_collar',), None, tint=(0.8, 0.15, 0.1), parts=[
                Part(part.pivot, *[box[:8] + (0.05,) for box in part.boxes], turn=part.turn, swing=part.swing)
                for part in _wolf(_sitting, _tail)], size=(64, 32)))
        MODELS['wolf_%s%s' % (_mood, '_sitting' if _sitting else '')] = _layers


def _turned(turn):
    """Return the matrix of a rotation in degrees, around x first."""
    (sx, cx), (sy, cy), (sz, cz) = [(math.sin(math.radians(a)), math.cos(math.radians(a))) for a in turn]
    about_x = np.array(((1, 0, 0), (0, cx, -sx), (0, sx, cx)))
    about_y = np.array(((cy, 0, sy), (0, 1, 0), (-sy, 0, cy)))
    about_z = np.array(((cz, -sz, 0), (sz, cz, 0), (0, 0, 1)))
    return about_z @ about_y @ about_x


def _quads(part, size):
    """Return corners, texels (from the top left) and shades of a part."""
    corners, texels, normals = [], [], []
    for u, v, x, y, z, w, h, d, *grow in part.boxes:
        grow = grow[0] if grow else 0.0
        x0, y0, z0, x1, y1, z1 = x - grow, y - grow, z - grow, x + w + grow, y + h + grow, z + d + grow
        for left, top, across, down, normal, quad in (
            (u + d, v + d, w, h, (0, 0, -1), ((x0, y1, z0), (x1, y1, z0), (x1, y0, z0), (x0, y0, z0))),
            (u, v + d, d, h, (-1, 0, 0), ((x0, y1, z1), (x0, y1, z0), (x0, y0, z0), (x0, y0, z1))),
            (u + d + w, v + d, d, h, (1, 0, 0), ((x1, y1, z0), (x1, y1, z1), (x1, y0, z1), (x1, y0, z0))),
            (u + 2 * d + w, v + d, w, h, (0, 0, 1), ((x1, y1, z1), (x0, y1, z1), (x0, y0, z1), (x1, y0, z1))),
            (u + d, v, w, d, (0, -1, 0), ((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1))),
            (u + d + w, v, w, d, (0, 1, 0), ((x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1))),
        ):
            corners += quad
            texels += ((left, top + down), (left + across, top + down), (left + across, top), (left, top))
            normals += [normal] * 4
    # From Minecraft's axes to the world's: y up and the face towards +z.
    change = np.array((1, -1, -1)) * _turned(part.turn).T
    corners, normals = np.array(corners) @ change * PIXEL, np.array(normals) @ change
    up = normals[:, 1]
    shades = normals[:, 0] ** 2 * 0.8 + normals[:, 2] ** 2 * 0.88 + up ** 2 * np.where(up > 0, 1.0, 0.55)
    return corners, np.array(texels) / size, shades


_lists = {}


def _part_list(kind, layer_index, part_index, texture, color):
    """Return the display list of a part in one color, made the first time."""
    key = kind, layer_index, part_index, texture is not None, color
    if key not in _lists:
        layer = MODELS[kind][layer_index]
        size = layer.size or ((64, 32) if texture is None else (texture.width, texture.height))
        corners, texels, shades = _quads(layer.parts[part_index], np.array(size, float))
        vertices = np.empty(len(corners), VERTEX)
        right, top = (1.0, 1.0) if texture is None else texture.tex_coords[6:8]
        vertices['uv'] = np.stack((texels[:, 0] * right, (1 - texels[:, 1]) * top), -1)
        vertices['position'] = corners
        vertices['color'][:, :3] = np.clip(shades[:, None] * np.array(color) * 255, 0, 255)
        vertices['color'][:, 3] = 255
        _lists[key] = compile_quads(vertices)
    return _lists[key]


def arm_angle(mob, side):
    """Return how far an arm of a zombie or skeleton turns forward, in degrees below zero.

    ``side`` is 1 for the right arm and -1 for the left one.
    """
    aim = mob.get('aim', 0.0)
    sway = math.sin(mob.get('age', 0.0) * 1.5) * 3 * side
    bite = math.sin(min(1.0, mob.get('bite', 0.0) / 0.3) * math.pi)
    step = math.sin(mob.get('walk', 0.0) * 3) * 42 * mob.get('stride', 1.0) * side
    if mob['kind'] in ('zombie', 'pigman'):
        step = 0.0
    return (sway + step) * (1 - aim) - bite * 45 - aim * 90


def draw(gui, mob, light, hand=None):
    """Draw a mob with its feet at ``mob['pos']``. ``hand`` draws what it holds, from its right hand."""
    # Few different brightnesses, so that their lists can be reused.
    light = math.ceil(light * 24) / 24.0
    tint = (light, light * 0.45, light * 0.45) if mob.get('hurt', 0) > 0 else (light,) * 3
    # What shines only changes when it is hit, except for eyes.
    glow = (1.0, 0.45, 0.45) if mob.get('hurt', 0) > 0 and mob['kind'] not in ('spider', 'cave_spider') else (1.0, 1.0, 1.0)
    # Legs swing with the distance walked, so fast ones don't slide.
    step = math.sin(mob.get('walk', 0.0) * 3) * 42 * mob.get('stride', 1.0)
    kind, scale = SCALES.get(mob['kind'], (mob['kind'], 1.0))
    if kind == 'villager':
        kind = villager_kind(mob)
    elif kind == 'wolf':
        kind = wolf_kind(mob)
    age = mob.get('age', 0.0)
    # A creeper about to explode swells and flashes.
    swell = mob.get('swell', 0.0)
    flashes = int(swell * 8) % 2 == 1
    glDisable(GL_CULL_FACE)
    glEnable(GL_ALPHA_TEST)
    glPushMatrix()
    glTranslatef(*mob['pos'])
    glRotatef(mob['yaw'], 0, 1, 0)
    if mob.get('pitch'):
        # Minecarts go up and down slopes.
        glRotatef(mob['pitch'], 0, 0, 1)
    if mob.get('shake'):
        glRotatef(math.sin(mob['shake'] * 40) * mob['shake'] * 20, 1, 0, 0)
    if 'dying' in mob:
        # It falls on its side.
        glRotatef(90 * min(1.0, math.sqrt(mob['dying'] * 2.5)), 0, 0, 1)
    squash = mob.get('squash', 0.0)
    wide, tall = scale * (1 + swell * 0.15) / math.sqrt(1 + squash), scale * (1 + swell * 0.05) * (1 + squash)
    glScalef(wide, tall, wide)
    glTranslatef(0, 24 * PIXEL, 0)
    layers = [(kind, index, layer) for index, layer in enumerate(MODELS[kind])]
    layers += [(worn, index, layer) for worn in mob.get('armor', ()) for index, layer in enumerate(MODELS[worn])]
    crouch = mob.get('crouch', 0.0)
    for model, layer_index, layer in layers:
        if layer.wool and mob.get('sheared'):
            continue
        names = layer.shooting if layer.shooting and mob.get('shooting') else layer.textures
        texture = next((t for t in map(gui.texture, names) if t is not None and (
            layer.size is None or t.width * layer.size[1] == t.height * layer.size[0])), None)
        if flashes:
            texture = None
        elif texture is None and layer.color is None:
            continue
        color = layer.color if texture is None and not flashes else layer.tint or (1.0, 1.0, 1.0)
        if layer.wool:
            color = [a * b for a, b in zip(color, WOOL_TINTS[mob.get('color', 'white')])]
        color = tuple(round(a * b, 3) for a, b in zip(color, (1.0, 1.0, 1.0) if flashes else glow if layer.glows else tint))
        if texture is not None:
            glEnable(texture.target)
            glBindTexture(texture.target, texture.id)
        if layer.clear and texture is not None:
            glEnable(GL_BLEND)
            glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        for part_index, part in enumerate(layer.parts):
            if layer.only is not None and part_index not in layer.only:
                continue
            glPushMatrix()
            x, y, z = _blaze_rod(part_index - 1, age) if kind == 'blaze' and part_index else part.pivot
            glTranslatef(x * PIXEL, -y * PIXEL, -z * PIXEL)
            if kind == 'player' and crouch:
                _crouch(part_index, crouch)
            if part_index == 0:
                # The first part of every model is the head.
                glRotatef(mob.get('head', 0.0), 0, 1, 0)
                glRotatef(mob.get('tilt', 0.0), 1, 0, 0)
            elif kind == 'ghast':
                glRotatef(math.sin(age * 6 + part_index) * 11.5 + 23, 1, 0, 0)
            elif kind == 'squid':
                glRotatef(mob.get('flap', 0.0), *part.axis)
            elif kind == 'enderman' and part_index in (2, 3) and mob.get('carry'):
                glRotatef(CARRY_ARMS, 1, 0, 0)
            elif kind in ('zombie', 'skeleton', 'pigman') and part_index in (2, 3):
                side = 1 if part_index == 2 else -1
                # Both hands go to the bow.
                glRotatef(mob.get('aim', 0.0) * (8 if side > 0 else -35), 0, 1, 0)
                glRotatef(arm_angle(mob, side), 1, 0, 0)
            elif kind == 'player' and part_index in (2, 3):
                # The arms hang a little open and sway. The right one goes forward when it holds
                # something, and swings to hit.
                side = 1 if part_index == 2 else -1
                idle = mob.get('age', 0.0)
                glRotatef(-side * (math.cos(idle * 1.8) * 2.9 + 2.9), 0, 0, 1)
                lift = step * part.swing + side * math.sin(idle * 1.34) * 2.9 - crouch * 23
                if side > 0:
                    lift -= mob.get('punch', 0.0) * 80 + (12 if hand else 0)
                    glRotatef(mob.get('punch', 0.0) * 20, 0, 1, 0)
                glRotatef(lift, 1, 0, 0)
            elif part.swing:
                glRotatef(step * part.swing, *part.axis)
            glCallList(_part_list(model, layer_index, part_index, texture, color))
            if hand is not None and model == 'player' and part_index == 2 and layer_index == 0:
                glTranslatef(-1 * PIXEL, -10 * PIXEL, -1 * PIXEL)
                hand()
                glDisable(GL_CULL_FACE)
                glEnable(GL_ALPHA_TEST)
                if texture is not None:
                    glEnable(texture.target)
                    glBindTexture(texture.target, texture.id)
            glPopMatrix()
        if texture is not None:
            glDisable(texture.target)
        if layer.clear and texture is not None:
            glDisable(GL_BLEND)
    glPopMatrix()
    glDisable(GL_ALPHA_TEST)
    glEnable(GL_CULL_FACE)
    glColor4f(1, 1, 1, 1)


# ----------------------------------------------------------------------
# The End
# ----------------------------------------------------------------------

_DRAGON_TEXTURES = ('entity/enderdragon/dragon', 'entity/enderdragon')
_DRAGON_EYES = ('entity/enderdragon/dragon_eyes', 'entity/enderdragon_eyes')
# The parts of the dragon, each around its own joint. They are put together as it is drawn.
_DRAGON_PARTS = {
    'head': Part((0, 0, 0), (176, 44, -6, -1, -24, 12, 5, 16), (112, 30, -8, -8, -10, 16, 16, 16),
                 (0, 0, -5, -12, -4, 2, 4, 6), (0, 0, 3, -12, -4, 2, 4, 6),
                 (112, 0, -5, -3, -22, 2, 2, 4), (112, 0, 3, -3, -22, 2, 2, 4)),
    'jaw': Part((0, 0, 0), (176, 65, -6, 0, -16, 12, 4, 16)),
    'neck': Part((0, 0, 0), (192, 104, -5, -5, -5, 10, 10, 10), (48, 0, -1, -9, -3, 2, 4, 6)),
    'body': Part((0, 0, 0), (0, 0, -12, 0, -16, 24, 24, 64), (220, 53, -1, -6, -10, 2, 6, 12),
                 (220, 53, -1, -6, 10, 2, 6, 12), (220, 53, -1, -6, 30, 2, 6, 12)),
    'wing': Part((0, 0, 0), (112, 88, -56, -4, -4, 56, 8, 8), (-56, 88, -56, 0, 2, 56, 0, 56)),
    'wing_tip': Part((0, 0, 0), (112, 136, -56, -2, -2, 56, 4, 4), (-56, 144, -56, 0, 2, 56, 0, 56)),
    'front_leg': Part((0, 0, 0), (112, 104, -4, -4, -4, 8, 24, 8)),
    'front_shin': Part((0, 0, 0), (226, 138, -3, -1, -3, 6, 24, 6)),
    'front_foot': Part((0, 0, 0), (144, 104, -4, 0, -12, 8, 4, 16)),
    'rear_leg': Part((0, 0, 0), (0, 0, -8, -4, -8, 16, 32, 16)),
    'rear_shin': Part((0, 0, 0), (196, 0, -6, -2, 0, 12, 32, 12)),
    'rear_foot': Part((0, 0, 0), (112, 0, -9, 0, -20, 18, 6, 24)),
}
_DRAGON_ORDER = list(_DRAGON_PARTS)
MODELS['ender_dragon'] = [
    Layer(_DRAGON_TEXTURES, (0.09, 0.08, 0.11), [_DRAGON_PARTS[name] for name in _DRAGON_ORDER], size=(256, 256)),
    Layer(_DRAGON_EYES, None, [_DRAGON_PARTS['head']], size=(256, 256), glows=True),
]
# A crystal: a stone base, and a core inside a glass cube that turn.
MODELS['end_crystal'] = [Layer(('entity/end_crystal/end_crystal', 'entity/endercrystal/endercrystal'),
                               (0.75, 0.55, 0.8), [
    Part((0, 0, 0), (0, 0, -4, -4, -4, 8, 8, 8)),
    Part((0, 0, 0), (32, 0, -4, -4, -4, 8, 8, 8)),
    Part((0, 0, 0), (0, 16, -6, 0, -6, 12, 4, 12)),
], size=(64, 32))]


def _texture_of(gui, layer):
    return next((t for t in map(gui.texture, layer.textures) if t is not None and (
        layer.size is None or t.width * layer.size[1] == t.height * layer.size[0])), None)


def _at(pivot):
    """Move to a joint, given in Minecraft's measures."""
    x, y, z = pivot
    glTranslatef(x * PIXEL, -y * PIXEL, -z * PIXEL)


def _turn(x=0.0, y=0.0, z=0.0):
    """Turn like Minecraft does around its axes, in degrees."""
    if y:
        glRotatef(-y, 0, 1, 0)
    if x:
        glRotatef(x, 1, 0, 0)
    if z:
        glRotatef(-z, 0, 0, 1)


def draw_dragon(gui, mob):
    """Draw the dragon: neck and tail that sway, wings that beat. It ignores the light."""
    flap = mob.get('flap', 0.0)
    beat = math.sin(flap * 2.6)
    red = mob.get('hurt', 0) > 0
    glDisable(GL_CULL_FACE)
    glEnable(GL_ALPHA_TEST)
    glPushMatrix()
    x, y, z = mob['pos']
    glTranslatef(x, y + 1.5 + beat * 0.3, z)
    glRotatef(mob.get('yaw', 0.0), 0, 1, 0)
    glRotatef(-mob.get('climb', 0.0) * 0.6, 1, 0, 0)
    # The middle of the body over the middle of its box.
    glTranslatef(0, 1.0, -1.5)
    for index, layer in enumerate(MODELS['ender_dragon']):
        texture = _texture_of(gui, layer)
        if texture is None and layer.color is None:
            continue
        color = layer.color if texture is None else (1.0, 1.0, 1.0)
        color = (1.0, 0.45, 0.45) if red and index == 0 else color
        if texture is not None:
            glEnable(texture.target)
            glBindTexture(texture.target, texture.id)

        def part(name):
            glCallList(_part_list('ender_dragon', index, 0 if index else _DRAGON_ORDER.index(name), texture, color))

        if index:
            _dragon_head(beat, flap, lambda name: part(name) if name == 'head' else None)
        else:
            _dragon_body(beat, flap, part)
        if texture is not None:
            glDisable(texture.target)
    glPopMatrix()
    glColor4f(1, 1, 1, 1)
    if mob.get('healer'):
        _draw_beam(mob['healer'], (x, y + 2.0, z), flap)
    glEnable(GL_CULL_FACE)


def _dragon_head(beat, flap, part):
    """Draw the neck, the head and its jaw, from the front of the body."""
    glPushMatrix()
    _at((0, 10, -10))
    for i in range(5):
        _turn(x=-3 + beat * 2, y=math.sin(flap * 0.7 + i * 0.6) * 4)
        _at((0, 0, -10))
        part('neck')
    _at((0, 0, -6))
    _turn(x=6 - beat * 3)
    part('head')
    _at((0, 4, -8))
    _turn(x=8 + 8 * max(0.0, math.sin(flap * 1.3)))
    part('jaw')
    glPopMatrix()


def _dragon_body(beat, flap, part):
    _dragon_head(beat, flap, part)
    glPushMatrix()
    _at((0, 4, 8))
    part('body')
    glPopMatrix()
    # The tail, waving behind.
    glPushMatrix()
    _at((0, 10, 60))
    for i in range(12):
        _turn(x=-2 + beat, y=math.sin(flap * 1.1 - i * 0.5) * 5)
        part('neck')
        _at((0, 0, 10))
    glPopMatrix()
    for side in (1, -1):
        glPushMatrix()
        glScalef(side, 1, 1)
        # The wing, and its tip, that beat up and down.
        glPushMatrix()
        _at((-12, 5, 2))
        _turn(z=-(beat * 35 + 10))
        part('wing')
        _at((-56, 0, 0))
        _turn(z=beat * 30 - 5)
        part('wing_tip')
        glPopMatrix()
        # The legs, folded back.
        for leg, shin, foot, joint, bend in (('front_leg', 'front_shin', 'front_foot', (-12, 20, 2), (70, -30, 45)),
                                            ('rear_leg', 'rear_shin', 'rear_foot', (-16, 16, 42), (55, 30, 45))):
            glPushMatrix()
            _at(joint)
            _turn(x=bend[0] + beat * 4)
            part(leg)
            _at((0, 20, -1) if leg == 'front_leg' else (0, 32, -4))
            _turn(x=bend[1])
            part(shin)
            _at((0, 23, 0) if leg == 'front_leg' else (0, 31, 4))
            _turn(x=bend[2])
            part(foot)
            glPopMatrix()
        glPopMatrix()


def _draw_beam(start, end, flap):
    """A ray of light from a crystal to the dragon that it heals."""
    glDisable(GL_TEXTURE_2D)
    glLineWidth(3.0)
    glColor4f(0.85, 0.55, 1.0, 1.0)
    glBegin(GL_LINES)
    glVertex3f(start[0], start[1] + 1.0, start[2])
    glVertex3f(*end)
    glEnd()
    glLineWidth(1.0)
    glColor4f(1, 1, 1, 1)


def draw_crystal(gui, mob):
    """Draw a crystal that turns and bobs on its base. It shines by itself."""
    age = mob.get('age', 0.0)
    layer = MODELS['end_crystal'][0]
    texture = _texture_of(gui, layer)
    color = layer.color if texture is None else (1.0, 1.0, 1.0)
    glDisable(GL_CULL_FACE)
    glEnable(GL_ALPHA_TEST)
    if texture is not None:
        glEnable(texture.target)
        glBindTexture(texture.target, texture.id)
    glPushMatrix()
    glTranslatef(*mob['pos'])
    glCallList(_part_list('end_crystal', 0, 2, texture, color))
    glTranslatef(0, 1.2 + math.sin(age * 2) * 0.25, 0)
    glRotatef(age * 60, 0, 1, 0)
    for index, size in ((0, 2.0), (0, 1.75), (1, 1.5)):
        glRotatef(60, 0.7071, 0, 0.7071)
        glPushMatrix()
        glScalef(size, size, size)
        glCallList(_part_list('end_crystal', 0, index, texture, color))
        glPopMatrix()
        glRotatef(age * 30, 0, 1, 0)
    glPopMatrix()
    if texture is not None:
        glDisable(texture.target)
    glEnable(GL_CULL_FACE)
