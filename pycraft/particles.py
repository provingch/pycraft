"""Small sprites that fly, float or fall for a moment: notes, flames, smoke and the like."""

import math
import random

import numpy as np
import pyglet
from pyglet.gl import *

from . import blocks, shapes
from .config import WORLD_HEIGHT
from .geometry import tex_coord

# Most particles at once; the oldest go first.
MOST = 800
# How many of them are made, by the option of particles: all, decreased and minimal.
AMOUNTS = (1.0, 0.4, 0.1)
# As in Minecraft, blocks this close to the player get looked at at random,
# this many times a second, and some of them give off particles.
AMBIENT_REACH, AMBIENT_PER_SECOND = 16, 20000


class Kind(object):
    """``textures`` are the frames of its life, from the JAR; ``color`` is used without them.

    ``drag`` is what is left of its speed after a second, and ``grow`` how much
    bigger it is at the end of its life than at the start.
    """

    def __init__(self, textures, color, gravity=0.0, drag=1.0, glows=False, grow=0.0, solid=False):
        self.textures, self.color = textures, color
        self.gravity, self.drag, self.glows, self.grow = gravity, drag, glows, grow
        # It stops on the ground instead of going through.
        self.solid = solid


def _frames(name, count, backwards=False):
    names = ['particle/%s_%d' % (name, i) for i in range(count)]
    return names[::-1] if backwards else names


KINDS = {
    'note': Kind(['particle/note'], (1.0, 1.0, 1.0), drag=0.2, grow=0.5),
    'flame': Kind(['particle/flame'], (1.0, 0.7, 0.2), drag=0.4, glows=True, grow=-0.6),
    'smoke': Kind(_frames('generic', 8, True), (0.5, 0.5, 0.5), gravity=-1.0, drag=0.3, grow=0.4),
    'big_smoke': Kind(_frames('generic', 8, True), (0.3, 0.3, 0.3), gravity=-1.5, drag=0.3, grow=1.0),
    'lava': Kind(['particle/lava'], (1.0, 0.5, 0.1), gravity=16.0, drag=0.6, glows=True, grow=-0.8, solid=True),
    'portal': Kind(_frames('generic', 8, True), (0.6, 0.25, 0.9), glows=True, grow=-0.7),
    'dust': Kind(_frames('generic', 8, True), (1.0, 0.0, 0.0), gravity=-0.3, drag=0.3),
    'crit': Kind(['particle/critical_hit'], (0.95, 0.95, 0.75), gravity=6.0, drag=0.2, glows=True, grow=-0.5),
    'magic_crit': Kind(['particle/enchanted_hit'], (0.4, 0.8, 1.0), gravity=6.0, drag=0.2, glows=True, grow=-0.5),
    'drip_water': Kind(['particle/drip_hang', 'particle/drip_fall'], (0.25, 0.4, 0.95), gravity=12.0, solid=True),
    'drip_lava': Kind(['particle/drip_hang', 'particle/drip_fall'], (1.0, 0.35, 0.05), gravity=12.0, glows=True,
                      solid=True),
    'heart': Kind(['particle/heart'], (1.0, 0.2, 0.3), gravity=-0.5, drag=0.5),
    'bubble': Kind(['particle/bubble'], (0.6, 0.8, 1.0), gravity=-6.0, drag=0.1),
    'splash': Kind(_frames('splash', 4), (0.6, 0.75, 1.0), gravity=14.0, drag=0.7, solid=True),
    # A crumb of a block that breaks: it shows a bit of the block's own texture.
    'block': Kind([], (1.0, 1.0, 1.0), gravity=18.0, drag=0.5, solid=True),
}
# Kinds whose texture is gray and takes the particle's color.
TINTED = {'note', 'smoke', 'big_smoke', 'portal', 'dust', 'crit', 'magic_crit', 'drip_water', 'drip_lava', 'splash'}
# Drops that land are gone.
VANISH = {'drip_water', 'drip_lava'}
# Blocks that give off particles by themselves.
EMITTERS = np.zeros(256, bool)
EMITTERS[[blocks.TORCH, blocks.REDSTONE_TORCH, blocks.REDSTONE_WIRE, blocks.FIRE, blocks.LAVA, blocks.WATER,
          blocks.NETHER_PORTAL, blocks.MOB_SPAWNER]] = True


def note_color(note):
    """Return the color of a note, from 0 to 24, as in Minecraft."""
    turn = note / 24.0
    return tuple(max(0.0, math.sin((turn + third / 3.0) * 2 * math.pi) * 0.65 + 0.35) for third in range(3))


class Particles(object):
    """``game`` is the window."""

    def __init__(self, game):
        self.game = game
        self.all = []

        self.ambient_left = 0.0

    def add(self, kind, position, velocity=(0.0, 0.0, 0.0), size=0.1, seconds=1.0, color=None, uv=None):
        # Fewer of them, if so chosen.
        if random.random() > AMOUNTS[self.game.options['particles']]:
            return
        if len(self.all) >= MOST:
            del self.all[:len(self.all) - MOST + 1]
        particle = {'kind': kind, 'pos': [float(c) for c in position], 'vel': [float(v) for v in velocity],
                    'size': size, 'life': seconds, 'age': 0.0, 'color': color or KINDS[kind].color}
        if uv is not None:
            particle['uv'] = uv
        self.all.append(particle)

    def crumble(self, cell, block_id, count=24, light=1.0):
        """Throw crumbs of a block that breaks, with bits of its texture."""
        spec = blocks.BLOCKS.get(block_id, {}).get('tex_spec')
        if not spec:
            return
        left, bottom, right, _, _, top = tex_coord(*spec[min(2, len(spec) - 1)])[:6]
        quarter_u, quarter_v = (right - left) / 4, (top - bottom) / 4
        for _ in range(count):
            u, v = left + random.randrange(3) * quarter_u, bottom + random.randrange(3) * quarter_v
            place = [c + random.uniform(-0.4, 0.4) for c in cell]
            away = [(p - c) * 4 for p, c in zip(place, cell)]
            self.add('block', place, (away[0], away[1] + random.uniform(1, 3), away[2]), size=random.uniform(0.04, 0.08),
                     seconds=random.uniform(0.4, 1.2), uv=(u, v, u + quarter_u, v + quarter_v))

    def chip(self, cell, face, block_id):
        """Throw a crumb from the face of a block that is being mined."""
        spec = blocks.BLOCKS.get(block_id, {}).get('tex_spec')
        if not spec:
            return
        left, bottom, right, _, _, top = tex_coord(*spec[min(2, len(spec) - 1)])[:6]
        quarter_u, quarter_v = (right - left) / 4, (top - bottom) / 4
        u, v = left + random.randrange(3) * quarter_u, bottom + random.randrange(3) * quarter_v
        place = [c + (f * 0.52 if f else random.uniform(-0.45, 0.45)) for c, f in zip(cell, face)]
        self.add('block', place, [f * 1.5 + random.uniform(-0.5, 0.5) for f in face], size=0.05,
                 seconds=random.uniform(0.3, 0.8), uv=(u, v, u + quarter_u, v + quarter_v))

    def spray(self, kind, position, count, spread=0.3, speed=0.5, **options):
        """Add some particles around a place, going every way."""
        for _ in range(count):
            self.add(kind, [c + random.uniform(-spread, spread) for c in position],
                     [random.uniform(-speed, speed) for _ in range(3)], **options)

    def tick(self, dt):
        self._ambient(dt)
        world = self.game.model.world
        alive = []
        for particle in self.all:
            particle['age'] += dt
            if particle['age'] >= particle['life']:
                continue
            kind = KINDS[particle['kind']]
            vel = particle['vel']
            vel[1] -= kind.gravity * dt
            if kind.drag != 1.0:
                keep = kind.drag ** dt
                vel[0], vel[1], vel[2] = vel[0] * keep, vel[1] * keep, vel[2] * keep
            pos = particle['pos']
            ahead = pos[0] + vel[0] * dt, pos[1] + vel[1] * dt, pos[2] + vel[2] * dt
            if kind.solid and world.get(tuple(int(math.floor(c + 0.5)) for c in ahead)) not in (
                    None, blocks.WATER, blocks.LAVA):
                if particle['kind'] in VANISH:
                    continue
                vel[0] = vel[1] = vel[2] = 0.0
            else:
                pos[0], pos[1], pos[2] = ahead
            alive.append(particle)
        self.all = alive

    # ------------------------------------------------------------------
    # Blocks that give off particles
    # ------------------------------------------------------------------

    def _ambient(self, dt):
        """Look at random blocks around the player, and let the ones that do it give off particles."""
        # In batches, ten times a second, which costs less than a few each frame.
        self.ambient_left += AMBIENT_PER_SECOND * dt
        if self.ambient_left < AMBIENT_PER_SECOND / 10:
            return
        count = int(min(self.ambient_left, AMBIENT_PER_SECOND / 5))
        self.ambient_left = 0.0
        world = self.game.model.world
        reach = AMBIENT_REACH
        center = np.floor(np.array(self.game.position) + 0.5).astype(int)
        cells = center + np.random.randint(-reach, reach + 1, (count, 3))
        cells = cells[(cells[:, 1] >= 0) & (cells[:, 1] < WORLD_HEIGHT)]
        keys = cells[:, [0, 2]] >> 4
        for key in np.unique(keys, axis=0):
            chunk = world.chunks.get((int(key[0]), int(key[1])))
            if chunk is None:
                continue
            mine = cells[(keys[:, 0] == key[0]) & (keys[:, 1] == key[1])]
            found = chunk.block_array[mine[:, 1], mine[:, 2] & 15, mine[:, 0] & 15]
            for cell, block_id in zip(mine[EMITTERS[found]].tolist(), found[EMITTERS[found]].tolist()):
                self._emit(tuple(cell), block_id)

    def _emit(self, cell, block_id):
        world = self.game.model.world
        x, y, z = cell
        meta = world.state(cell)[1] if block_id in (blocks.TORCH, blocks.REDSTONE_TORCH, blocks.REDSTONE_WIRE) else 0
        if block_id in (blocks.TORCH, blocks.REDSTONE_TORCH):
            down = shapes.support(block_id, meta) or (0, -1, 0)
            if down[1]:
                spot = x, y + 0.2, z
            else:
                spot = x - down[0] * 0.27, y + 0.42, z - down[2] * 0.27
            if block_id == blocks.TORCH:
                self.add('smoke', spot, (0, 0.2, 0), size=0.06, seconds=random.uniform(0.6, 1.4))
                self.add('flame', spot, size=0.06, seconds=random.uniform(0.5, 1.5))
            else:
                self.add('dust', [c + random.uniform(-0.1, 0.1) for c in spot], size=0.05, seconds=random.uniform(0.4, 1.0))
        elif block_id == blocks.REDSTONE_WIRE:
            if meta:
                power = meta / 15.0
                self.add('dust', (x + random.uniform(-0.3, 0.3), y - 0.4, z + random.uniform(-0.3, 0.3)), size=0.05,
                         seconds=random.uniform(0.4, 1.0), color=(power * 0.6 + 0.4, 0.0, 0.0))
        elif block_id == blocks.FIRE:
            for _ in range(3):
                self.add('big_smoke', (x + random.uniform(-0.5, 0.5), y + random.uniform(0, 0.5),
                                       z + random.uniform(-0.5, 0.5)), (0, 0.3, 0), size=0.15,
                         seconds=random.uniform(1.0, 2.0))
        elif block_id == blocks.MOB_SPAWNER:
            spot = [c + random.uniform(-0.5, 0.5) for c in cell]
            self.add('smoke', spot, size=0.06, seconds=random.uniform(0.5, 1.2))
            self.add('flame', spot, size=0.06, seconds=random.uniform(0.5, 1.2))
        elif block_id == blocks.NETHER_PORTAL:
            for _ in range(4):
                spot = [c + random.uniform(-0.5, 0.5) for c in cell]
                self.add('portal', spot, [(a - b) * 2 for a, b in zip(spot, cell)], size=0.07,
                         seconds=random.uniform(0.6, 1.2), color=(random.uniform(0.5, 0.8), 0.25, 0.9))
        elif block_id == blocks.LAVA:
            if world.get((x, y + 1, z)) is None and random.random() < 0.01:
                self.add('lava', (x + random.uniform(-0.5, 0.5), y + 0.4, z + random.uniform(-0.5, 0.5)),
                         (random.uniform(-0.6, 0.6), random.uniform(3, 5), random.uniform(-0.6, 0.6)), size=0.08,
                         seconds=random.uniform(1.0, 2.0))
        if block_id in (blocks.WATER, blocks.LAVA) and random.random() < 0.1:
            # A drop under the block below a liquid, if it can fall from there.
            below, under = world.get((x, y - 1, z)), world.get((x, y - 2, z))
            if below is not None and blocks.is_opaque(below) and blocks.is_solid(below) and (
                    under is None or not blocks.is_solid(under)):
                self.add('drip_water' if block_id == blocks.WATER else 'drip_lava',
                         (x + random.uniform(-0.4, 0.4), y - 1.55, z + random.uniform(-0.4, 0.4)), size=0.04,
                         seconds=random.uniform(1.5, 3.0))

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------

    def draw(self, gui, rotation, light_at):
        """Draw them facing the camera, in batches by texture."""
        if not self.all:
            return
        yaw, pitch = math.radians(rotation[0]), math.radians(rotation[1])
        right = math.cos(yaw), 0.0, math.sin(yaw)
        up = -math.sin(yaw) * math.sin(pitch), math.cos(pitch), math.cos(yaw) * math.sin(pitch)
        batches = {}
        for particle in self.all:
            kind = KINDS[particle['kind']]
            done = particle['age'] / particle['life']
            if 'uv' in particle:
                frame, texture = 'atlas', gui.atlas
            else:
                frame = kind.textures[min(len(kind.textures) - 1, int(done * len(kind.textures)))]
                texture = gui.texture(frame)
            size = particle['size'] * (1 + kind.grow * done)
            if texture is not None and particle['kind'] not in TINTED:
                color = (1.0, 1.0, 1.0)
            else:
                color = particle['color']
            if not kind.glows:
                light = light_at(particle['pos'])
                color = [c * light for c in color]
            center, corners = particle['pos'], []
            for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                corners += [center[i] + (right[i] * a + up[i] * b) * size for i in range(3)]
            vertices, colors, uvs = batches.setdefault(frame if texture is not None else None, ([], [], []))
            vertices += corners
            colors += list(color) * 4
            if texture is not None:
                u0, v0, u1, v1 = particle.get('uv') or (0.0, 0.0, texture.tex_coords[6], texture.tex_coords[7])
                uvs += (u0, v0, u1, v0, u1, v1, u0, v1)
        glDisable(GL_CULL_FACE)
        glEnable(GL_ALPHA_TEST)
        for frame, (vertices, colors, uvs) in batches.items():
            count = len(vertices) // 3
            data = [('v3f', vertices), ('c3f', colors)]
            texture = None if frame is None else gui.atlas if frame == 'atlas' else gui.texture(frame)
            if texture is not None:
                glEnable(texture.target)
                glBindTexture(texture.target, texture.id)
                data.append(('t2f', uvs))
            pyglet.graphics.draw(count, GL_QUADS, *data)
            if texture is not None:
                glDisable(texture.target)
        glDisable(GL_ALPHA_TEST)
        glEnable(GL_CULL_FACE)
        glColor4f(1, 1, 1, 1)
