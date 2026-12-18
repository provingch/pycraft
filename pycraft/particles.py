"""Small sprites that fly, float or fall for a moment: notes, flames, smoke and the like."""

import math
import random

import pyglet
from pyglet.gl import *

# Most particles at once; the oldest go first.
MOST = 600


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


KINDS = {
    'note': Kind(['particle/note'], (1.0, 1.0, 1.0), drag=0.2, grow=0.5),
}
# Kinds whose texture is gray and takes the particle's color.
TINTED = {'note'}


def note_color(note):
    """Return the color of a note, from 0 to 24, as in Minecraft."""
    turn = note / 24.0
    return tuple(max(0.0, math.sin((turn + third / 3.0) * 2 * math.pi) * 0.65 + 0.35) for third in range(3))


class Particles(object):
    """``game`` is the window."""

    def __init__(self, game):
        self.game = game
        self.all = []

    def add(self, kind, position, velocity=(0.0, 0.0, 0.0), size=0.1, seconds=1.0, color=None):
        if len(self.all) >= MOST:
            del self.all[:len(self.all) - MOST + 1]
        self.all.append({'kind': kind, 'pos': [float(c) for c in position], 'vel': [float(v) for v in velocity],
                         'size': size, 'life': seconds, 'age': 0.0,
                         'color': color or KINDS[kind].color})

    def spray(self, kind, position, count, spread=0.3, speed=0.5, **options):
        """Add some particles around a place, going every way."""
        for _ in range(count):
            self.add(kind, [c + random.uniform(-spread, spread) for c in position],
                     [random.uniform(-speed, speed) for _ in range(3)], **options)

    def tick(self, dt):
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
            if kind.solid and world.get(tuple(int(math.floor(c + 0.5)) for c in ahead)) is not None:
                vel[0] = vel[1] = vel[2] = 0.0
            else:
                pos[0], pos[1], pos[2] = ahead
            alive.append(particle)
        self.all = alive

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
            vertices, colors = batches.setdefault(frame if texture is not None else None, ([], []))
            vertices += corners
            colors += list(color) * 4
        glDisable(GL_CULL_FACE)
        glEnable(GL_ALPHA_TEST)
        for frame, (vertices, colors) in batches.items():
            count = len(vertices) // 3
            data = [('v3f', vertices), ('c3f', colors)]
            texture = gui.texture(frame) if frame is not None else None
            if texture is not None:
                glEnable(texture.target)
                glBindTexture(texture.target, texture.id)
                right_edge, top_edge = texture.tex_coords[6], texture.tex_coords[7]
                data.append(('t2f', [0.0, 0.0, right_edge, 0.0, right_edge, top_edge, 0.0, top_edge] * (count // 4)))
            pyglet.graphics.draw(count, GL_QUADS, *data)
            if texture is not None:
                glDisable(texture.target)
        glDisable(GL_ALPHA_TEST)
        glEnable(GL_CULL_FACE)
        glColor4f(1, 1, 1, 1)
