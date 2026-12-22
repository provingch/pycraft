"""Rain, snow and thunderstorms, as in 1.0.

Rain comes every 10 to 150 minutes and lasts 10 to 20. It snows instead in
snowy biomes, where snow covers the ground and water freezes, and nothing
falls in deserts. Thunderstorms darken the sky more and bring lightning.
"""

import math
import random

import numpy as np
import pyglet
from pyglet.gl import *

from . import blocks, terrain
from .config import OVERWORLD, WORLD_HEIGHT

# Seconds of clear sky and of rain, and of calm and of thunder.
CLEAR = 600.0, 9000.0
RAIN = 600.0, 1200.0
# How fast rain and thunder come and go, each second.
FADE = 0.2
# Blocks around the eyes where drops are drawn.
RADIUS = 9
# Columns looked at each second for snow, ice and fires to put out.
COLUMNS = 40
REACH = 48
# Seconds between strikes in a thunderstorm, and how far from the player.
STRIKE_EVERY = 4.0, 20.0
STRIKE_REACH = 40
STRIKE_DAMAGE = 5
BOLT_SECONDS = 0.4
# Sky light lost to rain and to thunder, out of 1.
RAIN_DARK, THUNDER_DARK = 5 / 16.0, 5 / 16.0

# Blocks that drops don't go through: solid ones, liquids and leaves.
STOPS = np.zeros(256, bool)
for _block_id in blocks.BLOCKS:
    if 0 <= _block_id < 256 and (blocks.is_solid(_block_id) or blocks.is_liquid(_block_id)
                                 or _block_id in blocks.LEAF_BLOCKS):
        STOPS[_block_id] = True


class Weather(object):
    """The weather of the Overworld. ``game`` is the window."""

    def __init__(self, game):
        self.game = game
        self.raining = self.thundering = False
        self.rain_time = random.uniform(*CLEAR)
        self.thunder_time = random.uniform(*CLEAR)
        self.rain = self.thunder = 0.0
        self.biomes = {}
        self.tops = {}
        self.tops_age = 1.0
        self.strike_wait = random.uniform(*STRIKE_EVERY)
        self.sound_wait = 0.0
        self.bolts = []
        self.flash = 0.0

    def state(self):
        return {'raining': self.raining, 'rain_time': round(self.rain_time, 1),
                'thundering': self.thundering, 'thunder_time': round(self.thunder_time, 1)}

    def load(self, saved):
        if isinstance(saved, dict):
            self.raining, self.thundering = bool(saved.get('raining')), bool(saved.get('thundering'))
            self.rain_time = float(saved.get('rain_time', self.rain_time))
            self.thunder_time = float(saved.get('thunder_time', self.thunder_time))
            self.rain = 1.0 if self.raining else 0.0
            self.thunder = 1.0 if self.thundering and self.raining else 0.0

    def start(self, rain=True, thunder=False):
        """Make it rain, or stop, now."""
        self.raining, self.thundering = rain, thunder and rain
        self.rain_time = random.uniform(*(RAIN if rain else CLEAR))
        self.thunder_time = random.uniform(*(RAIN if thunder else CLEAR))

    @property
    def here(self):
        return self.game.model is not None and self.game.model.dimension == OVERWORLD

    # ------------------------------------------------------------------
    # Where it falls
    # ------------------------------------------------------------------

    def biome(self, x, z):
        key = x, z, terrain.era
        if key not in self.biomes:
            if len(self.biomes) > 50000:
                self.biomes.clear()
            self.biomes[key] = int(terrain.biomes(np.array([x]), np.array([z]))[0])
        return self.biomes[key]

    def kind_at(self, x, z):
        """Return what falls in a column: 'rain', 'snow' or None."""
        biome = self.biome(x, z)
        return None if biome == terrain.DESERT else 'snow' if biome in terrain.COLD else 'rain'

    def top(self, x, z):
        """Return the height where drops stop in a column, or None if it isn't loaded."""
        chunk = self.game.model.world.chunks.get((x >> 4, z >> 4))
        if chunk is None:
            return None
        stops = np.flatnonzero(STOPS[chunk.block_array[:, z & 15, x & 15]])
        return int(stops[-1]) + 1 if len(stops) else 0

    def rains_at(self, cell):
        """Return whether rain falls on a cell now."""
        if self.rain < 0.2 or not self.here:
            return False
        x, y, z = cell
        top = self.top(x, z)
        return top is not None and y >= top and self.kind_at(x, z) == 'rain'

    def darkness(self):
        """Return how much of the daylight the clouds take, from 0 to 1."""
        return self.rain * RAIN_DARK + self.thunder * THUNDER_DARK if self.here else 0.0

    def sky_color(self, color):
        """Turn the color of the sky a dark gray under the clouds, and white in a flash."""
        gray = sum(color) / 3 * 0.6 * (1 - self.thunder * 0.5)
        amount = self.rain * 0.75
        color = tuple(c + (gray - c) * amount for c in color)
        if self.flash > 0 and not self.game.options['hide_lightning']:
            color = tuple(c + (1 - c) * self.flash * 0.6 for c in color)
        return color

    # ------------------------------------------------------------------
    # Time
    # ------------------------------------------------------------------

    def tick(self, dt):
        self.rain_time -= dt
        if self.rain_time <= 0:
            self.raining = not self.raining
            self.rain_time = random.uniform(*(RAIN if self.raining else CLEAR))
        self.thunder_time -= dt
        if self.thunder_time <= 0:
            self.thundering = not self.thundering
            self.thunder_time = random.uniform(*(RAIN if self.thundering else CLEAR))
        self.rain = max(0.0, min(1.0, self.rain + (FADE if self.raining else -FADE) * dt))
        storm = self.raining and self.thundering
        self.thunder = max(0.0, min(1.0, self.thunder + (FADE if storm else -FADE) * dt))
        self.flash = max(0.0, self.flash - dt * 4)
        for bolt in self.bolts:
            bolt['age'] += dt
        self.bolts = [bolt for bolt in self.bolts if bolt['age'] < BOLT_SECONDS]
        if not self.here or self.rain <= 0:
            return
        self.tops_age += dt
        if random.random() < dt * COLUMNS:
            self._change_column()
        self._sound(dt)
        if self.thunder > 0.9:
            self.strike_wait -= dt
            if self.strike_wait <= 0:
                self.strike_wait = random.uniform(*STRIKE_EVERY)
                self._strike_near()

    def _change_column(self):
        """Snow, freeze or put out a fire in a random column near the player."""
        game = self.game
        model, world = game.model, game.model.world
        x = int(round(game.position[0])) + random.randint(-REACH, REACH)
        z = int(round(game.position[2])) + random.randint(-REACH, REACH)
        top = self.top(x, z)
        if top is None or top >= WORLD_HEIGHT:
            return
        kind = self.kind_at(x, z)
        if world.get((x, top, z)) == blocks.FIRE and kind == 'rain':
            model.remove_block((x, top, z))
            return
        if kind != 'snow' or self.rain < 0.5:
            return
        below, meta = world.state((x, top - 1, z))
        if below == blocks.WATER and meta == 0:
            model.add_block((x, top - 1, z), blocks.ICE)
        elif blocks.is_opaque(below) and blocks.is_solid(below) and (x, top, z) not in world:
            model.add_block((x, top, z), blocks.SNOW_LAYER)

    def _sound(self, dt):
        self.sound_wait -= dt
        if self.sound_wait > 0:
            return
        self.sound_wait = 0.9
        x, y, z = (int(round(c)) for c in self.game.position)
        near = [(x + dx, z + dz) for dx in (-4, 0, 4) for dz in (-4, 0, 4)]
        wet = [spot for spot in near if self.kind_at(*spot) == 'rain' and self.top(*spot) is not None]
        if wet:
            covered = all(self.top(*spot) > y + 1 for spot in wet)
            self.game.sounds.play('rain', volume=self.rain * (0.15 if covered else 0.4))

    # ------------------------------------------------------------------
    # Lightning
    # ------------------------------------------------------------------

    def _strike_near(self):
        x = int(round(self.game.position[0])) + random.randint(-STRIKE_REACH, STRIKE_REACH)
        z = int(round(self.game.position[2])) + random.randint(-STRIKE_REACH, STRIKE_REACH)
        top = self.top(x, z)
        if top is not None and self.kind_at(x, z) == 'rain':
            self.strike((x, top, z))

    def strike(self, cell):
        """Let lightning fall on a cell: fire, damage and thunder."""
        game = self.game
        model, world = game.model, game.model.world
        x, y, z = cell
        self.bolts.append({'pos': (x, y - 0.5, z), 'age': 0.0, 'seed': random.random()})
        self.flash = 1.0
        game.sounds.play('thunder', volume=1.0)
        below = world.get((x, y - 1, z))
        if cell not in world and blocks.is_solid(below):
            model.add_block(cell, blocks.FIRE)
            game.fire.wake([cell])
        px, py, pz = game.position
        if math.dist((px, py - 1.25, pz), (x, y, z)) < 3.5:
            game.damage_player(STRIKE_DAMAGE, cause='fire')
            game.burn(8)
        for mob in list(game.mobs.all):
            if math.dist(mob['pos'], (x, y - 0.5, z)) < 3.5:
                if mob['kind'] == 'pig':
                    # A pig struck by lightning becomes a zombie pigman.
                    game.mobs.all.remove(mob)
                    game.mobs.spawn('pigman', mob['pos'])
                    continue
                mob['health'] -= STRIKE_DAMAGE
                game.mobs.burn(mob, 8)

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------

    def draw(self, gui, eye, clock, light):
        """Draw falling rain and snow around the eyes, and lightning bolts."""
        if not self.here:
            return
        if self.rain > 0:
            self._draw_drops(gui, eye, clock, light)
        if self.bolts:
            self._draw_bolts()

    def _columns(self, eye):
        """Return the columns around the eyes with what falls there, refreshed now and then."""
        ex, ez = int(round(eye[0])), int(round(eye[2]))
        if self.tops_age < 0.25 and self.tops.get('at') == (ex, ez):
            return self.tops['columns']
        columns = []
        for dx in range(-RADIUS, RADIUS + 1):
            for dz in range(-RADIUS, RADIUS + 1):
                if dx * dx + dz * dz > RADIUS * RADIUS:
                    continue
                x, z = ex + dx, ez + dz
                kind = self.kind_at(x, z)
                top = self.top(x, z) if kind else None
                if top is not None:
                    columns.append((x, z, top, kind))
        self.tops = {'at': (ex, ez), 'columns': columns}
        self.tops_age = 0.0
        return columns

    def _draw_drops(self, gui, eye, clock, light):
        ex, ey, ez = eye
        quads = {'rain': ([], []), 'snow': ([], [])}
        for x, z, top, kind in self._columns(eye):
            low, high = max(top - 0.5, ey - 10), max(top - 0.5, ey + 10)
            if low >= high:
                continue
            dx, dz = ex - x, ez - z
            far = math.hypot(dx, dz) or 1.0
            # Across the line to the eyes, so each column faces them.
            sx, sz = -dz / far * 0.5, dx / far * 0.5
            vertices, uvs = quads[kind]
            vertices += [x - sx, low, z - sz, x + sx, low, z + sz, x + sx, high, z + sz, x - sx, high, z - sz]
            seed = (x * 3121 + z * 45238971) % 1000 / 1000.0
            speed = 2.0 if kind == 'rain' else 0.15
            v = clock * speed + seed
            u = seed * 4 % 1.0
            uvs += [u, low / 4.0 + v, u + 1, low / 4.0 + v, u + 1, high / 4.0 + v, u, high / 4.0 + v]
        glDisable(GL_CULL_FACE)
        glEnable(GL_BLEND)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        glDepthMask(GL_FALSE)
        glEnable(GL_ALPHA_TEST)
        glAlphaFunc(GL_GREATER, 0.01)
        for kind, (vertices, uvs) in quads.items():
            if not vertices:
                continue
            texture = gui.repeating_texture('environment/%s' % kind)
            count = len(vertices) // 3
            alpha = self.rain * (0.8 if kind == 'snow' else 0.6)
            if texture is not None:
                glEnable(texture.target)
                glBindTexture(texture.target, texture.id)
                glColor4f(light, light, light, alpha)
                pyglet.graphics.draw(count, GL_QUADS, ('v3f', vertices), ('t2f', uvs))
                glDisable(texture.target)
            else:
                glColor4f(0.6 * light, 0.7 * light, 0.9 * light, alpha * 0.25)
                pyglet.graphics.draw(count, GL_QUADS, ('v3f', vertices))
        glAlphaFunc(GL_GREATER, 0.5)
        glDisable(GL_ALPHA_TEST)
        glDepthMask(GL_TRUE)
        glDisable(GL_BLEND)
        glEnable(GL_CULL_FACE)
        glColor4f(1, 1, 1, 1)

    def _draw_bolts(self):
        glDisable(GL_TEXTURE_2D)
        glDisable(GL_FOG)
        glEnable(GL_BLEND)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE)
        for bolt in self.bolts:
            rng = random.Random(bolt['seed'])
            x, y, z = bolt['pos']
            points = []
            height = y + 100
            while height > y:
                points += [x, height, z]
                height -= rng.uniform(4, 9)
                x += rng.uniform(-1.5, 1.5)
                z += rng.uniform(-1.5, 1.5)
            points += bolt['pos']
            fade = 1 - bolt['age'] / BOLT_SECONDS
            for width, alpha in ((6, 0.3), (2, 0.9)):
                glLineWidth(width)
                glColor4f(0.75, 0.8, 1.0, alpha * fade)
                pyglet.graphics.draw(len(points) // 3, GL_LINE_STRIP, ('v3f', points))
        glLineWidth(1)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        glDisable(GL_BLEND)
        glEnable(GL_FOG)
        glColor4f(1, 1, 1, 1)
