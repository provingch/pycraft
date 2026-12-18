"""Sounds, all made here from noise and tones: no recordings are needed."""

import math
import random
import sys

import numpy as np
import pyglet

from . import blocks

RATE = 22050
# Sounds further than this are not heard, and only so many play at once.
HEARING_DISTANCE = 16.0
MAX_PLAYING = 24
# The same sound many times at once would only be noise.
MAX_EQUAL = 4
# Different versions made of each sound, so that they don't feel repeated.
VERSIONS = 3


# ----------------------------------------------------------------------
# Pieces to make sounds with
# ----------------------------------------------------------------------

def _times(seconds):
    return np.arange(int(RATE * seconds)) / float(RATE)


def _band(signal, *peaks):
    """Keep the frequencies around some (center, width, gain) peaks."""
    spectrum = np.fft.rfft(signal)
    hertz = np.fft.rfftfreq(len(signal), 1.0 / RATE)
    gains = sum(gain * np.exp(-((hertz - center) / width) ** 2) for center, width, gain in peaks)
    return _level(np.fft.irfft(spectrum * gains, len(signal)))


def _level(signal):
    return signal / (np.abs(signal).max() + 1e-9)


def _noise(rng, seconds, *peaks):
    return _band(rng.standard_normal(int(RATE * seconds)), *peaks)


def _fade(seconds, fall, attack=0.004):
    """Return a quick start and a decay that loses most of it every ``fall`` seconds."""
    t = _times(seconds)
    return np.minimum(1.0, t / attack) * np.exp(-t / fall) * np.minimum(1.0, (seconds - t) / 0.01)


def _tone(seconds, pitches, power=1.0):
    """Return a wave that goes through some pitches. A high ``power`` sounds buzzy."""
    t = _times(seconds)
    pitch = np.interp(t, np.linspace(0, seconds, len(pitches)), pitches)
    phase = np.cumsum(pitch) / RATE
    if power == 1.0:
        return np.sin(2 * math.pi * phase)
    return sum(np.sin(2 * math.pi * phase * n) / n ** (1 / power) * (pitch * n < RATE * 0.45) for n in range(1, 24))


def _voice(rng, seconds, pitches, formants, breath=0.1, shake=(0, 0), rough=0.0):
    """Return an animal's voice: a buzz shaped by a throat.

    ``shake`` is how fast and how much the voice trembles.
    """
    t = _times(seconds)
    tremble = 1 + shake[1] * np.sin(2 * math.pi * shake[0] * t)
    pitches = np.interp(t, np.linspace(0, seconds, len(pitches)), pitches) * (1 + shake[1] * 0.15 * (tremble - 1))
    wobble = np.interp(t, np.linspace(0, seconds, max(2, int(seconds * 60))),
                       rng.uniform(1 - rough, 1 + rough, max(2, int(seconds * 60))))
    buzz = _level(_tone(seconds, pitches * wobble, power=2.0)) * tremble
    sound = _band(buzz + breath * rng.standard_normal(len(t)) * 3, *formants)
    return sound * np.minimum(1.0, np.minimum(t / 0.04, (seconds - t) / (seconds * 0.35)))


def _mix(seconds, *parts):
    """Add (start, sound) parts together."""
    whole = np.zeros(int(RATE * seconds))
    for start, sound in parts:
        first = int(start * RATE)
        sound = sound[:max(0, len(whole) - first)]
        whole[first:first + len(sound)] += sound
    return whole


# ----------------------------------------------------------------------
# Materials
# ----------------------------------------------------------------------

# Material -> (noise peaks, seconds it takes to fade, pitch of its knock and how loud it is).
MATERIALS = {
    'stone': ([(900, 500, 1), (2600, 900, 0.5)], 0.035, 190, 0.5),
    'wood': ([(420, 220, 1), (1300, 500, 0.35)], 0.045, 150, 1.0),
    'gravel': ([(1500, 900, 1), (3800, 1500, 0.6)], 0.07, 90, 0.2),
    'dirt': ([(500, 350, 1), (1600, 700, 0.35)], 0.06, 80, 0.4),
    'grass': ([(1800, 1200, 0.8), (4200, 1800, 0.6)], 0.07, 0, 0),
    'sand': ([(3000, 1600, 1)], 0.08, 0, 0),
    'snow': ([(1200, 500, 1), (2400, 600, 0.6)], 0.09, 0, 0),
    'cloth': ([(350, 250, 1)], 0.06, 70, 0.5),
    'metal': ([(2200, 500, 0.5), (5200, 900, 0.3)], 0.05, 720, 0.9),
    'glass': ([(3500, 1200, 0.7), (6500, 1500, 0.5)], 0.03, 1500, 0.4),
}
# Materials where only a few loose grains sound, instead of a solid knock.
GRAINY = ('gravel', 'grass', 'sand', 'snow')

_BY_TOOL = {'pickaxe': 'stone', 'axe': 'wood', 'shovel': 'dirt'}
_BY_BLOCK = {
    blocks.GRASS: 'grass', blocks.MYCELIUM: 'grass', blocks.TNT: 'grass', blocks.SPONGE: 'grass',
    blocks.SAND: 'sand', blocks.SOUL_SAND: 'sand', blocks.GRAVEL: 'gravel', blocks.CLAY: 'gravel',
    blocks.SNOW_BLOCK: 'snow', blocks.SNOW_LAYER: 'snow', blocks.CACTUS: 'cloth', blocks.RED_BED: 'cloth',
    blocks.GLASS: 'glass', blocks.GLASS_PANE: 'glass', blocks.ICE: 'glass', blocks.GLOWSTONE: 'glass',
    blocks.IRON_BLOCK: 'metal', blocks.GOLD_BLOCK: 'metal', blocks.DIAMOND_BLOCK: 'metal',
    blocks.IRON_BARS: 'metal', blocks.IRON_DOOR: 'metal', blocks.BREWING_STAND: 'metal', blocks.TORCH: 'wood', blocks.REDSTONE_TORCH: 'wood',
    blocks.REDSTONE_TORCH_OFF: 'wood', blocks.LEVER: 'wood', blocks.WOODEN_PLATE: 'wood', blocks.REPEATER: 'wood',
}


def material(block_id):
    """Return the kind of sound a block makes."""
    if block_id in _BY_BLOCK:
        return _BY_BLOCK[block_id]
    if block_id in blocks.LEAF_BLOCKS or blocks.shape(block_id) in ('cross', 'crop', 'stem'):
        return 'grass'
    if blocks.name(block_id).endswith('Wool'):
        return 'cloth'
    return _BY_TOOL.get(blocks.preferred_tool(block_id), 'stone')


def _knock(rng, name, seconds, length, weight):
    """Return something hitting a material. ``weight`` makes it deeper and longer."""
    peaks, fall, pitch, loud = MATERIALS[name]
    sound = _noise(rng, seconds, *peaks) * _fade(seconds, fall * length)
    if name in GRAINY:
        # Loose grains, denser at the start.
        grains = np.zeros(len(sound))
        for _ in range(int(26 * length)):
            at = int(abs(rng.normal(0, 0.45)) * len(sound) * 0.8) % len(sound)
            size = min(len(sound) - at, int(rng.uniform(0.002, 0.008) * RATE))
            grains[at:at + size] += rng.uniform(0.3, 1.0) * np.hanning(size) if size > 2 else 0
        sound = sound * (0.35 + np.minimum(grains, 1.5))
    if pitch:
        ring = 3.0 if name in ('metal', 'glass') else 1.0
        sound = sound + loud * _tone(seconds, [pitch * weight, pitch * weight * 0.8]) * _fade(seconds, fall * length * ring)
        if ring > 1:
            sound = sound + loud * 0.5 * _tone(seconds, [pitch * 2.76]) * _fade(seconds, fall * length * 2)
    return _level(sound)


def _shatter(rng):
    """Return breaking glass: many small pieces that ring."""
    parts = [(0, _noise(rng, 0.2, (5000, 2500, 1)) * _fade(0.2, 0.03))]
    for _ in range(14):
        start = rng.exponential(0.07)
        parts.append((min(0.3, start), _tone(0.15, [rng.uniform(2200, 6500)]) * _fade(0.15, 0.03) * rng.uniform(0.1, 0.4)))
    return _mix(0.5, *parts)


# ----------------------------------------------------------------------
# Everything else
# ----------------------------------------------------------------------

def _rattle(rng, seconds, times, low, high):
    """Return bones hitting each other."""
    parts = []
    for start in np.sort(rng.uniform(0, seconds - 0.1, times)):
        pitch = rng.uniform(low, high)
        parts.append((start, (_tone(0.08, [pitch]) + 0.5 * _tone(0.08, [pitch * 2.4])) * _fade(0.08, 0.012)
                      * rng.uniform(0.4, 1)))
    return _mix(seconds, *parts)


def _hiss(rng, seconds, pulse=0.0):
    sound = _noise(rng, seconds, (5200, 2200, 1), (2500, 900, 0.3))
    t = _times(seconds)
    if pulse:
        sound = sound * (0.55 + 0.45 * np.sign(np.sin(2 * math.pi * pulse * t)))
    return sound * np.minimum(1, np.minimum(t / 0.05, (seconds - t) / 0.08))


def _explosion(rng):
    boom = _noise(rng, 1.8, (60, 70, 1), (250, 200, 0.35)) * _fade(1.8, 0.42)
    crack = _noise(rng, 1.8, (900, 900, 1)) * _fade(1.8, 0.1)
    return np.tanh(2.5 * (boom + 0.5 * crack))


def _splash(rng, seconds=0.5):
    sound = _noise(rng, seconds, (900, 600, 1), (2800, 1500, 0.5)) * _fade(seconds, seconds / 3, 0.02)
    drops = [(rng.uniform(0.05, seconds - 0.1), _drop(rng) * 0.3) for _ in range(5)]
    return _mix(seconds, (0, sound), *drops)


def _drop(rng):
    pitch = rng.uniform(500, 900)
    return _tone(0.07, [pitch, pitch * 1.9]) * _fade(0.07, 0.02)


def _cluck(rng, high=1.0):
    parts, start = [], 0.0
    for _ in range(rng.integers(2, 4)):
        pitch = rng.uniform(520, 640) * high
        parts.append((start, _voice(rng, 0.1, [pitch * 0.8, pitch * 1.5, pitch], [(1400, 600, 1), (2900, 700, 0.5)])))
        start += rng.uniform(0.13, 0.2)
    return _mix(0.65, *parts)


def _click(rng, pitch):
    return _noise(rng, 0.06, (pitch * 3, pitch, 1)) * _fade(0.06, 0.006) + _tone(0.06, [pitch]) * _fade(0.06, 0.012)


def _hinge(rng, up, name='wood'):
    """Return a door: a creak and a knock."""
    pitches = [170, 260, 230] if up else [250, 190, 150]
    creak = _voice(rng, 0.22, pitches, [(700, 300, 1), (1700, 500, 0.4)], breath=0.02, rough=0.12) * 0.3
    return _mix(0.4, (0, creak), (0.02 if up else 0.18, _knock(rng, name, 0.2, 1.8, 0.8)))


def _cow(rng, deep=1.0, seconds=1.1):
    p = rng.uniform(105, 125) * deep
    return _voice(rng, seconds, [p * 0.8, p * 1.1, p, p * 0.75], [(280, 140, 1), (650, 200, 0.5), (2200, 400, 0.08)], 0.03)


def _pig(rng, high=1.0):
    parts = [(start, _voice(rng, 0.17, [150 * high, 230 * high, 170 * high],
                            [(500, 220, 1), (1300, 350, 0.6), (2600, 500, 0.3)], 0.35, (38, 0.6), 0.15))
             for start in (0.0, rng.uniform(0.19, 0.26))]
    return _mix(0.5, *parts)


def _sheep(rng, high=1.0):
    p = rng.uniform(290, 350) * high
    return _voice(rng, 0.8, [p, p * 1.1, p, p * 0.9], [(750, 250, 1), (1700, 350, 0.7), (2700, 400, 0.3)], 0.08, (9, 0.55))


def _zombie(rng, high=1.0, seconds=1.2):
    p = rng.uniform(72, 95) * high
    return _voice(rng, seconds, [p, p * 1.35, p * 1.1, p * 0.8], [(420, 180, 1), (900, 250, 0.5), (2300, 600, 0.15)],
                  0.25, (21, 0.3), 0.12)


def _person(rng):
    p = rng.uniform(150, 175)
    return _voice(rng, 0.22, [p * 1.3, p, p * 0.7], [(550, 200, 1), (1050, 250, 0.6), (2500, 400, 0.15)], 0.2)


def _spider(rng, high=1.0):
    return _hiss(rng, 0.5, 34 * high) * 0.7 + 0.3 * _noise(rng, 0.5, (1700 * high, 500, 1)) * _fade(0.5, 0.15, 0.05)


# Name -> (how to make it, volume).
RECIPES = {
    'explode': (_explosion, 1.0),
    'fuse': (lambda r: _hiss(r, 1.5), 0.5),
    'fizz': (lambda r: _hiss(r, 0.4) * _fade(0.4, 0.15), 0.4),
    'rain': (lambda r: _noise(r, 1.2, (3000, 2000, 1), (7000, 2500, 0.5)) * np.hanning(int(RATE * 1.2)), 0.5),
    'thunder': (lambda r: _noise(r, 3.0, (70, 50, 1), (180, 120, 0.7), (900, 500, 0.15)) * _fade(3.0, 0.9, 0.03), 1.0),
    'splash': (_splash, 0.5),
    'swim': (lambda r: _splash(r, 0.35), 0.2),
    'fill': (lambda r: _mix(0.5, *[(0.06 * n, _drop(r)) for n in range(6)]), 0.4),
    'pop': (lambda r: _tone(0.09, [420, 1100]) * _fade(0.09, 0.03), 0.22),
    'orb': (lambda r: _tone(0.22, [1150, 1180]) * _fade(0.22, 0.05), 0.12),
    'level_up': (lambda r: _mix(1.1, *[(0.11 * n, _tone(0.6, [p]) * _fade(0.6, 0.16))
                                       for n, p in enumerate((523, 659, 784, 1047))]) * 0.5, 0.4),
    'enchant': (lambda r: _mix(1.4, *[(0.09 * n, _tone(0.7, [p, p * 1.02]) * _fade(0.7, 0.2, 0.04))
                                      for n, p in enumerate((1568, 1175, 1760, 1319, 2093))]) * 0.4, 0.4),
    'ignite': (lambda r: _mix(0.4, (0, _click(r, 1500)), (0.04, _hiss(r, 0.3) * _fade(0.3, 0.08) * 0.6)), 0.5),
    'portal': (lambda r: _tone(2.5, [90, 140, 110, 210, 170, 330], 1.4) * _fade(2.5, 2.0, 0.6) * 0.6
               + 0.4 * _noise(r, 2.5, (600, 300, 1)) * _fade(2.5, 2.0, 0.8), 0.4),
    'travel': (lambda r: _tone(2.0, [400, 120, 60, 45], 1.4) * _fade(2.0, 0.8, 0.05), 0.5),
    'click': (lambda r: _click(r, 900), 0.4),
    'switch_on': (lambda r: _click(r, 620), 0.4),
    'piston_out': (lambda r: _mix(0.3, (0, _noise(r, 0.25, (900, 400, 1)) * _fade(0.25, 0.1) * 0.6), (0.02, _knock(r, 'wood', 0.2, 1.2, 0.8))), 0.5),
    'piston_in': (lambda r: _mix(0.3, (0, _noise(r, 0.25, (700, 300, 1)) * _fade(0.25, 0.1) * 0.6), (0.05, _knock(r, 'wood', 0.2, 1.0, 0.8))), 0.45),
    'switch_off': (lambda r: _click(r, 480), 0.4),
    'door_open': (lambda r: _hinge(r, True), 0.6),
    'door_close': (lambda r: _hinge(r, False), 0.6),
    'iron_open': (lambda r: _hinge(r, True, 'metal'), 0.5),
    'iron_close': (lambda r: _hinge(r, False, 'metal'), 0.5),
    'chest_open': (lambda r: _hinge(r, True), 0.45),
    'chest_close': (lambda r: _hinge(r, False), 0.45),
    'eat': (lambda r: _knock(r, 'gravel', 0.16, 1.2, 1.0) * 0.6 + _knock(r, 'cloth', 0.16, 1.0, 1.4) * 0.6, 0.45),
    'burp': (lambda r: _voice(r, 0.4, [95, 130, 80], [(450, 200, 1), (950, 250, 0.5)], 0.1, (30, 0.5), 0.1), 0.45),
    'hurt': (_person, 0.6),
    'fall': (lambda r: _knock(r, 'wood', 0.25, 1.8, 0.5) * 0.6 + _knock(r, 'gravel', 0.25, 1.2, 0.8) * 0.5, 0.6),
    'hit': (lambda r: _knock(r, 'cloth', 0.14, 1.2, 1.3), 0.5),
    'critical': (lambda r: _knock(r, 'cloth', 0.2, 1.5, 1.0) + 0.5 * _knock(r, 'stone', 0.2, 1.0, 1.0), 0.7),
    'break_tool': (lambda r: _mix(0.4, (0, _knock(r, 'wood', 0.2, 1.5, 1.8)), (0.04, _shatter(r) * 0.4)), 0.6),
    'drink': (lambda r: _mix(0.2, (0, _drop(r)), (0.08, _drop(r) * 0.7)), 0.35),
    'brew': (lambda r: _mix(0.8, (0, _hiss(r, 0.5) * 0.4), *[(r.uniform(0, 0.7), _drop(r) * 0.6) for _ in range(9)]), 0.5),
    'shear': (lambda r: _mix(0.3, (0, _hiss(r, 0.09)), (0.13, _hiss(r, 0.09)), (0.2, _click(r, 1800) * 0.5)), 0.4),
    'throw': (lambda r: _noise(r, 0.16, (700, 350, 1)) * _fade(0.16, 0.06, 0.04), 0.25),
    'bow': (lambda r: _tone(0.25, [210, 130]) * _fade(0.25, 0.05) * 0.6 + _noise(r, 0.25, (1500, 900, 1)) * _fade(0.25, 0.05, 0.02), 0.45),
    'arrow_hit': (lambda r: _knock(r, 'wood', 0.15, 0.9, 1.6), 0.45),
    'fire': (lambda r: _mix(0.9, *[(r.uniform(0, 0.8), _noise(r, 0.05, (1800, 1300, 1)) * _fade(0.05, 0.006)
                                    * r.uniform(0.2, 1)) for _ in range(12)]), 0.25),
    'water': (lambda r: _noise(r, 1.6, (700, 350, 1), (1500, 500, 0.3)) * np.hanning(int(RATE * 1.6)), 0.12),
    'lava': (lambda r: _tone(0.16, [90, 190]) * _fade(0.16, 0.06), 0.35),
    'cow': (_cow, 0.5), 'cow_hurt': (lambda r: _cow(r, 1.35, 0.5), 0.6), 'cow_death': (lambda r: _cow(r, 0.85, 0.9), 0.6),
    'pig': (_pig, 0.45), 'pig_hurt': (lambda r: _pig(r, 1.6), 0.6), 'pig_death': (lambda r: _pig(r, 1.25), 0.6),
    'sheep': (_sheep, 0.45), 'sheep_hurt': (lambda r: _sheep(r, 1.2), 0.55), 'sheep_death': (lambda r: _sheep(r, 0.85), 0.55),
    'chicken': (_cluck, 0.3), 'chicken_hurt': (lambda r: _cluck(r, 1.5), 0.45), 'chicken_death': (lambda r: _cluck(r, 1.3), 0.45),
    'zombie': (_zombie, 0.55), 'zombie_hurt': (lambda r: _zombie(r, 1.5, 0.45), 0.6), 'zombie_death': (lambda r: _zombie(r, 0.9, 0.9), 0.6),
    'skeleton': (lambda r: _rattle(r, 0.6, 9, 900, 1700), 0.4), 'skeleton_hurt': (lambda r: _rattle(r, 0.3, 7, 1100, 2100), 0.5),
    'skeleton_death': (lambda r: _rattle(r, 0.8, 18, 700, 1700), 0.5),
    'spider': (_spider, 0.4), 'spider_hurt': (lambda r: _spider(r, 1.4), 0.5), 'spider_death': (lambda r: _spider(r, 0.75), 0.5),
    'pigman': (lambda r: _pig(r, 0.75) * 0.6 + _zombie(r, 1.4, 0.5) * 0.5, 0.45),
    'pigman_angry': (lambda r: _pig(r, 1.5), 0.7), 'pigman_hurt': (lambda r: _pig(r, 1.2), 0.6),
    'pigman_death': (lambda r: _pig(r, 0.6), 0.6),
    'ghast': (lambda r: _voice(r, 1.6, [620, 820, 700, 520], [(900, 300, 1), (1900, 400, 0.4)], 0.2, (6, 0.4)), 0.5),
    'ghast_hurt': (lambda r: _voice(r, 0.6, [900, 1200, 800], [(1200, 400, 1), (2400, 500, 0.5)], 0.2, (9, 0.4)), 0.7),
    'ghast_death': (lambda r: _voice(r, 1.4, [1000, 700, 350], [(1000, 400, 1), (2000, 500, 0.4)], 0.2, (7, 0.5)), 0.7),
    'ghast_charge': (lambda r: _voice(r, 0.9, [700, 1300, 1500], [(1300, 400, 1), (2600, 500, 0.5)], 0.25, (12, 0.4)), 0.8),
    'ghast_shoot': (lambda r: _noise(r, 0.7, (350, 250, 1), (1200, 500, 0.4)) * _fade(0.7, 0.2, 0.02), 0.7),
    'blaze': (lambda r: _noise(r, 1.0, (500, 200, 1), (2200, 700, 0.3)) * _fade(1.0, 0.5, 0.2), 0.4),
    'blaze_hurt': (lambda r: _knock(r, 'metal', 0.3, 1.2, 1.3), 0.5), 'blaze_death': (lambda r: _knock(r, 'metal', 0.6, 2.0, 0.7), 0.6),
    'magma_cube': (lambda r: _knock(r, 'gravel', 0.2, 1.2, 0.6) * 0.5 + _tone(0.2, [140, 90]) * _fade(0.2, 0.06) * 0.6, 0.3),
    'magma_cube_jump': (lambda r: _tone(0.2, [110, 190, 120]) * _fade(0.2, 0.07) + 0.3 * _knock(r, 'gravel', 0.2, 1.0, 0.7), 0.35),
    'magma_cube_hurt': (lambda r: _knock(r, 'gravel', 0.25, 1.5, 0.7), 0.5),
    'magma_cube_death': (lambda r: _knock(r, 'gravel', 0.4, 2.0, 0.5), 0.5),
    'slime': (lambda r: _splash(r, 0.25) * 0.4 + _tone(0.25, [160, 110]) * _fade(0.25, 0.08) * 0.6, 0.3),
    'slime_jump': (lambda r: _tone(0.2, [130, 220, 140]) * _fade(0.2, 0.07) + 0.4 * _splash(r, 0.2), 0.35),
    'slime_hurt': (lambda r: _splash(r, 0.3) * 0.5 + _tone(0.3, [240, 160]) * _fade(0.3, 0.1) * 0.5, 0.5),
    'slime_death': (lambda r: _splash(r, 0.5) * 0.5 + _tone(0.5, [220, 90]) * _fade(0.5, 0.18) * 0.5, 0.5),
    'squid_hurt': (lambda r: _splash(r, 0.3), 0.4), 'squid_death': (lambda r: _splash(r, 0.6), 0.45),
    'snow_golem_hurt': (lambda r: _knock(r, 'snow', 0.25, 1.4, 0.8), 0.5),
    'snow_golem_death': (lambda r: _knock(r, 'snow', 0.5, 2.2, 0.6), 0.55),
    # Note blocks, on F sharp: they are played higher or lower.
    'note_harp': (lambda r: _tone(1.2, [370], power=1.6) * _fade(1.2, 0.3), 0.45),
    'note_bass': (lambda r: _tone(1.0, [92.5], power=2.5) * _fade(1.0, 0.25), 0.55),
    'note_drum': (lambda r: _tone(0.35, [150, 55, 45]) * _fade(0.35, 0.08) + 0.2 * _noise(r, 0.35, (200, 150, 1)) * _fade(0.35, 0.03), 0.6),
    'note_snare': (lambda r: _noise(r, 0.25, (2200, 1500, 1), (5000, 2000, 0.5)) * _fade(0.25, 0.06), 0.45),
    'note_hat': (lambda r: _noise(r, 0.12, (7000, 2500, 1)) * _fade(0.12, 0.02), 0.35),
    'wolf': (lambda r: _noise(r, 0.6, (900, 500, 1)) * (0.5 + 0.5 * np.sin(2 * math.pi * 3 * _times(0.6))) * _fade(0.6, 0.3, 0.05), 0.3),
    'wolf_angry': (lambda r: _voice(r, 0.8, [95, 110, 90], [(500, 250, 1), (1200, 400, 0.4)], 0.3, (25, 0.5), 0.2), 0.5),
    'wolf_hurt': (lambda r: _voice(r, 0.25, [700, 900, 600], [(1100, 400, 1), (2400, 600, 0.4)], 0.1), 0.5),
    # Silverfish: a dry hiss. The eye of ender and the portal to the End. Placeholders.
    'silverfish': (lambda r: _noise(r, 0.35, (5000, 2500, 1)) * _fade(0.35, 0.2, 0.02) * 0.6, 0.3),
    'silverfish_hurt': (lambda r: _noise(r, 0.25, (4500, 2000, 1)) * _fade(0.25, 0.15, 0.01), 0.4),
    'silverfish_death': (lambda r: _noise(r, 0.5, (4000, 2000, 1)) * _fade(0.5, 0.35, 0.01), 0.4),
    'eye_place': (lambda r: _tone(0.5, np.linspace(500, 800, len(_times(0.5)))) * _fade(0.5, 0.4, 0.01), 0.4),
    'portal_open': (lambda r: _tone(2.5, np.linspace(120, 420, len(_times(2.5)))) * _fade(2.5, 1.5, 0.3)
                    + 0.4 * _noise(r, 2.5, (700, 400, 1)) * _fade(2.5, 1.5, 0.3), 0.8),
    # The dragon: a deep roar. Placeholders.
    'ender_dragon': (lambda r: _voice(r, 2.0, [110, 160, 90], [(400, 300, 1), (1100, 500, 0.5)], 0.4, (5, 0.3),
                                      0.15), 0.9),
    'ender_dragon_hurt': (lambda r: _voice(r, 0.8, [160, 220, 130], [(500, 300, 1), (1300, 500, 0.5)], 0.4,
                                           (8, 0.3), 0.15), 0.9),
    'ender_dragon_death': (lambda r: _voice(r, 4.0, [140, 220, 300, 80], [(450, 300, 1), (1200, 500, 0.5)], 0.4,
                                            (4, 0.4), 0.2), 1.0),
    # Endermen: a low warble, played backwards when angry. Placeholders.
    'enderman': (lambda r: _voice(r, 0.8, [180, 240, 150, 210], [(500, 250, 1), (1400, 400, 0.3)], 0.2, (14, 0.5)), 0.4),
    'enderman_hurt': (lambda r: _voice(r, 0.5, [300, 420, 260], [(700, 300, 1), (1800, 500, 0.4)], 0.2, (20, 0.5)), 0.55),
    'enderman_death': (lambda r: _voice(r, 1.4, [320, 200, 90], [(600, 300, 1), (1500, 500, 0.4)], 0.2, (18, 0.6)), 0.6),
    'enderman_stare': (lambda r: _voice(r, 1.2, [90, 160, 420], [(500, 300, 1), (1300, 500, 0.5)], 0.3, (25, 0.6)), 0.7),
    'teleport': (lambda r: _tone(0.45, np.linspace(900, 250, len(_times(0.45))) ) * _fade(0.45, 0.3, 0.01)
                 + 0.3 * _noise(r, 0.45, (1500, 800, 1)) * _fade(0.45, 0.3, 0.01), 0.45),
    'wolf_death': (lambda r: _voice(r, 0.9, [800, 650, 350], [(1000, 400, 1), (2200, 600, 0.4)], 0.1, (6, 0.3)), 0.55),
    'villager': (lambda r: _voice(r, 0.45, [190, 240, 170], [(600, 250, 1), (1400, 400, 0.5)], 0.05, (5, 0.3)), 0.45),
    'villager_hurt': (lambda r: _voice(r, 0.3, [260, 330, 240], [(700, 250, 1), (1600, 400, 0.5)], 0.1), 0.55),
    'villager_death': (lambda r: _voice(r, 0.7, [240, 180, 120], [(600, 250, 1), (1400, 400, 0.5)], 0.1), 0.55),
    'creeper_hurt': (lambda r: _hiss(r, 0.25), 0.5), 'creeper_death': (lambda r: _hiss(r, 0.6) * _fade(0.6, 0.3), 0.5),
}
for _name in MATERIALS:
    RECIPES['step_' + _name] = (lambda r, n=_name: _knock(r, n, 0.16, 0.8, 0.8), 0.16)
    RECIPES['dig_' + _name] = (lambda r, n=_name: _knock(r, n, 0.2, 1.0, 1.0), 0.28)
    RECIPES['break_' + _name] = (lambda r, n=_name: _knock(r, n, 0.32, 2.2, 0.85), 0.55)
RECIPES['break_glass'] = (_shatter, 0.5)


def make(name, version=0):
    """Return a sound as 16-bit samples."""
    rng = np.random.default_rng(sum(ord(c) * 31 ** i for i, c in enumerate(name)) % 2 ** 32 + version)
    recipe, volume = RECIPES[name]
    sound = _level(np.asarray(recipe(rng), float)) * volume
    # End in silence, without a click.
    end = min(len(sound), 150)
    sound[-end:] *= np.linspace(1, 0, end)
    return (sound * 32000).astype('<i2')


# ----------------------------------------------------------------------
# Music discs: a tune made up from the name of each one
# ----------------------------------------------------------------------

# Steps of the scales, in semitones.
SCALES = {'major': (0, 2, 4, 5, 7, 9, 11), 'minor': (0, 2, 3, 5, 7, 8, 10), 'five': (0, 2, 4, 7, 9),
          'whole': (0, 2, 4, 6, 8, 10)}
# Disc -> scale, beats per minute, and whether it is a slow, strange one.
SONGS = {'13': ('whole', 50, True), 'cat': ('major', 120, False), 'blocks': ('five', 132, False),
         'chirp': ('major', 140, False), 'far': ('minor', 84, False), 'mall': ('major', 104, False),
         'mellohi': ('minor', 60, False), 'stal': ('minor', 112, False), 'strad': ('five', 120, False),
         'ward': ('minor', 96, False), '11': ('whole', 40, True)}
SONG_SECONDS = 40.0
# The music of the game, slower and longer.
TRACKS = {'calm 1': ('major', 70), 'calm 2': ('five', 64), 'calm 3': ('major', 76), 'piano 1': ('minor', 72),
          'piano 2': ('five', 80), 'nuance': ('minor', 60)}
TRACK_SECONDS = 90.0


def _pluck(seconds, pitch, bright=1.6, fall=0.25):
    return _tone(seconds, [pitch], power=bright) * _fade(seconds, fall)


def song(name):
    """Return the tune of a music disc, or of the music of the game, as 16-bit samples."""
    seconds = TRACK_SECONDS if name in TRACKS else SONG_SECONDS
    rng = np.random.default_rng(sum(ord(c) * 31 ** i for i, c in enumerate(name)) % 2 ** 32)
    scale, tempo, strange = SONGS[name] if name in SONGS else TRACKS[name] + (False,)
    steps = SCALES[scale]
    root = 196.0 * 2 ** (rng.integers(0, 7) / 12.0)
    beat = 60.0 / tempo
    whole = np.zeros(int(RATE * seconds))
    plucks = {}

    def pluck(*key):
        if key not in plucks:
            plucks[key] = _pluck(*key)
        return plucks[key]

    def put(start, sound):
        first = int(start * RATE)
        sound = sound[:max(0, len(whole) - first)]
        whole[first:first + len(sound)] += sound

    def pitch(degree, octave=0):
        return root * 2 ** ((steps[degree % len(steps)] + 12 * (octave + degree // len(steps))) / 12.0)

    if strange:
        # Drones that come and go, and far away knocks.
        t = _times(seconds)
        for degree in (0, 2, 4):
            swell = 0.5 + 0.5 * np.sin(2 * math.pi * t / rng.uniform(9, 17) + rng.uniform(0, 6))
            low = pitch(degree, -1) * rng.uniform(0.995, 1.005)
            whole += (_tone(seconds, [low]) + 0.3 * _tone(seconds, [low * 2])) * swell * 0.3
        whole += _noise(rng, seconds, (300, 200, 1)) * 0.15
        for _ in range(12):
            put(rng.uniform(0, seconds - 1), _knock(rng, rng.choice(['stone', 'wood', 'gravel']), 0.4, 2.0, 0.8))
    else:
        # Four chords over and over, with a bass and a tune that wanders over them.
        chords = [0] + list(rng.choice([1, 2, 3, 4, 5], 3))
        tune = rng.integers(0, len(steps))
        bar, start = 0, 0.0
        while start < seconds - 1:
            chord = chords[bar % 4]
            for b in range(4):
                put(start + b * beat, pluck(beat * 1.5, pitch(chord, -2), 2.5, beat * 0.6) * 0.5)
                for degree in (chord, chord + 2, chord + 4):
                    if b % 2 == 0:
                        put(start + b * beat, pluck(beat * 2, pitch(degree, -1), 1.6, beat * 0.8) * 0.18)
            notes = rng.choice([4, 8, 6], p=[0.3, 0.4, 0.3])
            for n in range(notes):
                if rng.random() < 0.85:
                    tune = int(np.clip(tune + rng.integers(-2, 3), 0, 2 * len(steps)))
                    put(start + n * 4 * beat / notes, pluck(beat * 1.2, pitch(tune), 1.6, beat * 0.5) * 0.4)
            bar, start = bar + 1, start + 4 * beat
    whole = _level(whole) * 0.6
    whole[-RATE:] *= np.linspace(1, 0, RATE)
    return (whole * 32000).astype('<i2')


class Clip(pyglet.media.StaticSource):
    """A sound in memory that can play several times at once."""

    def __init__(self, data):
        self.audio_format = pyglet.media.codecs.AudioFormat(channels=1, sample_size=16, sample_rate=RATE)
        self._data = data
        self._duration = len(data) / float(self.audio_format.bytes_per_second)


class Sounds(object):
    """Plays sounds around the player. ``game`` is the window."""

    def __init__(self, game):
        self.game = game
        self.sources = {}
        # The name and player of each sound being heard.
        self.playing = []
        driver = pyglet.media.get_audio_driver()
        # Without a sound card there is nothing to do.
        self.works = driver is not None and 'silent' not in type(driver).__module__
        if not self.works:
            print('No sound: this user cannot open any audio device.', file=sys.stderr)

    def prepare(self):
        """Make every sound now, so that none has to wait while playing."""
        if self.works:
            for name in RECIPES:
                for version in range(VERSIONS):
                    self._source(name, version)

    def _source(self, name, version):
        key = name, version
        if key not in self.sources:
            self.sources[key] = Clip(make(*key).tobytes())
        return self.sources[key]

    def play(self, name, position=None, volume=1.0, pitch=1.0, vary=0.1):
        """Play a sound at a place of the world, or next to the player's ears."""
        volume *= self.game.options['volume'] / 100.0
        if not self.works or volume <= 0:
            return
        side, ahead = 0.0, 1.0
        if position is not None:
            x, y, z = [a - b for a, b in zip(position, self.game.eye_position)]
            distance = math.sqrt(x * x + y * y + z * z)
            reach = HEARING_DISTANCE * (4 if name == 'explode' or name.startswith(('ghast', 'ender_dragon')) else 1)
            if distance >= reach:
                return
            volume *= (1 - distance / reach) ** 1.5
            if distance > 0.5:
                angle = math.radians(self.game.rotation[0])
                side = (x * math.cos(angle) + z * math.sin(angle)) / distance
                ahead = (x * math.sin(angle) - z * math.cos(angle)) / distance
        self.playing = [(other, player) for other, player in self.playing if player.source is not None]
        if len(self.playing) >= MAX_PLAYING or sum(other == name for other, _ in self.playing) >= MAX_EQUAL:
            return
        try:
            player = pyglet.media.Player()
            player.volume = min(1.0, volume)
            player.pitch = pitch * random.uniform(1 - vary, 1 + vary)
            # One block away at most: the distance is already in the volume.
            player.position = side, 0.0, -ahead
            player.queue(self._source(name, random.randrange(VERSIONS)))
            player.play()
        except Exception as exc:
            # The game goes on without sound.
            print('Sound turned off: %s' % exc, file=sys.stderr)
            self.works = False
            return
        self.playing.append((name, player))

    def start_song(self, name):
        """Start the tune of a music disc and return its player, or None without sound."""
        if not self.works:
            return None
        return self.start_clip(('song', name), None if ('song', name) in self.sources else song(name))

    def start_clip(self, key, samples):
        """Start a long sound, kept under some key, and return its player, or None without sound."""
        if not self.works:
            return None
        if key not in self.sources:
            self.sources[key] = Clip(samples.tobytes())
        try:
            player = pyglet.media.Player()
            player.volume = 0.0
            player.queue(self.sources[key])
            player.play()
        except Exception as exc:
            print('Sound turned off: %s' % exc, file=sys.stderr)
            self.works = False
            return None
        return player

    def loudness(self, position, reach):
        """Return how loud something is at a place of the world, from 0 to 1."""
        distance = math.dist(position, self.game.eye_position)
        return max(0.0, 1 - distance / reach) ** 1.5 * self.game.options['volume'] / 100.0

    def block(self, action, block_id, position=None, volume=1.0):
        """Play the 'step', 'dig' or 'break' sound of a block."""
        self.play('%s_%s' % (action, material(block_id)), position, volume)
