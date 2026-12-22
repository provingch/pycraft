"""Note blocks, jukeboxes and the music of the game."""

import math
import random

from . import blocks, items
from .config import END, MODE_CREATIVE, NETHER, OVERWORLD

# A note block plays one of 25 notes, two octaves from F sharp. Its state
# keeps the note, and whether it is powered so that it plays once per pulse.
NOTES = 25
NOTE_MASK, NOTE_POWERED = 31, 32

# Sound of the block below -> instrument.
INSTRUMENTS = {'wood': 'bass', 'stone': 'drum', 'sand': 'snare', 'gravel': 'snare', 'glass': 'hat'}


def note_color(note):
    """Return the color of a note, from 0 to 24, as in Minecraft."""
    turn = note / 24.0
    return tuple(max(0.0, math.sin((turn + third / 3.0) * 2 * math.pi) * 0.65 + 0.35) for third in range(3))


def instrument(world, cell):
    """Return the instrument of a note block, from the block below it."""
    # Here because sounds need pyglet, which a server does without.
    from . import sounds
    below = world.get((cell[0], cell[1] - 1, cell[2]))
    return 'harp' if below is None else INSTRUMENTS.get(sounds.material(below), 'harp')


def note_of(meta):
    return (meta & NOTE_MASK) % NOTES


def play(game, cell):
    """Play a note block, unless something is on top of it. Return whether it sounded."""
    world = game.model.world
    if world.get(cell) != blocks.NOTE_BLOCK or world.get((cell[0], cell[1] + 1, cell[2])) is not None:
        return False
    note = note_of(world.state(cell)[1])
    game.sounds.play('note_' + instrument(world, cell), cell, pitch=2 ** ((note - 12) / 12.0), vary=0.0)
    game.particles.add('note', (cell[0], cell[1] + 0.7, cell[2]), (0.0, 0.6, 0.0), size=0.18, seconds=0.6,
                       color=note_color(note))
    return True


def tune(game, cell):
    """Raise a note block by a semitone, going back to the lowest after the highest, and play it."""
    meta = game.model.world.state(cell)[1]
    game.model.set_meta(cell, meta & ~NOTE_MASK | (note_of(meta) + 1) % NOTES)
    play(game, cell)


def power(game, cell, powered):
    """Play a note block when power reaches it, once per pulse."""
    meta = game.model.world.state(cell)[1]
    if powered != bool(meta & NOTE_POWERED):
        game.model.set_meta(cell, meta ^ NOTE_POWERED)
        if powered:
            play(game, cell)


# ----------------------------------------------------------------------
# Jukeboxes
# ----------------------------------------------------------------------

# A jukebox keeps the disc in its state: its place among the discs, plus one.
# It is heard this far.
JUKEBOX_REACH = 48.0
DISC_IDS = sorted(items.DISCS)


def disc_in(meta):
    """Return the music disc in a jukebox with some state, or None."""
    return DISC_IDS[meta - 1] if 0 < meta <= len(DISC_IDS) else None


class Jukeboxes(object):
    """The tunes that jukeboxes play. ``game`` is the window."""

    def __init__(self, game):
        self.game = game
        # Cell -> player of its tune.
        self.playing = {}

    def use(self, cell, held):
        """Put the held disc in a jukebox, or take out the one in it. Return whether something happened."""
        game = self.game
        meta = game.model.world.state(cell)[1]
        if disc_in(meta) is not None:
            self.eject(cell)
            return True
        if held is None or held['id'] not in items.DISCS:
            return False
        game.model.set_meta(cell, DISC_IDS.index(held['id']) + 1)
        self.start(cell)
        return True

    def start(self, cell):
        self.stop(cell)
        disc = disc_in(self.game.model.world.state(cell)[1])
        if disc is None:
            return
        name = items.DISCS[disc]
        self.game._show_message('Now playing: %s' % name)
        player = self.game.sounds.start_song(name)
        if player is not None:
            player.volume = self.game.sounds.loudness(cell, JUKEBOX_REACH)
            self.playing[cell] = player

    def eject(self, cell):
        """Throw the disc of a jukebox out of its top, and stop its tune."""
        game = self.game
        disc = disc_in(game.model.world.state(cell)[1])
        self.stop(cell)
        if disc is None:
            return
        if game.model.world.get(cell) == blocks.JUKEBOX:
            game.model.set_meta(cell, 0)
        game.drop_stack((cell[0], cell[1] + 0.7, cell[2]), items.make_stack(disc))

    def stop(self, cell):
        player = self.playing.pop(cell, None)
        if player is not None:
            player.pause()
            player.delete()

    def stop_all(self):
        for cell in list(self.playing):
            self.stop(cell)

    def tick(self):
        """Follow the player with the volume, and forget tunes that ended or lost their jukebox."""
        world = self.game.model.world
        for cell, player in list(self.playing.items()):
            if player.source is None or world.get(cell) != blocks.JUKEBOX:
                self.stop(cell)
            else:
                player.volume = self.game.sounds.loudness(cell, JUKEBOX_REACH)


# ----------------------------------------------------------------------
# The music of the game
# ----------------------------------------------------------------------

# Seconds of quiet before the first tune and between tunes, as in 1.0, and
# how loud the music is next to the sounds.
FIRST_WAIT, WAIT = (30.0, 90.0), (120.0, 600.0)
MUSIC_VOLUME = 1.0


class Background(object):
    """Plays a piece of the music of Minecraft now and then. ``game`` is the window."""

    def __init__(self, game):
        self.game = game
        self.player = None
        self.wait = random.uniform(*FIRST_WAIT)

    def music(self):
        """Return the music that fits where the player is: events of Minecraft to try, in order."""
        game = self.game
        dimension = game.model.dimension if game.model is not None else OVERWORLD
        if dimension == NETHER:
            return 'music.nether.nether_wastes', 'music.nether'
        if dimension == END:
            return ('music.dragon', 'music.end') if game.model.dragon == 'alive' else ('music.end',)
        return ('music.creative', 'music.game') if game.mode == MODE_CREATIVE else ('music.game',)

    def tick(self, dt):
        game = self.game
        level = game.options['volume'] / 100.0 * game.options['music'] / 100.0 * MUSIC_VOLUME
        # Shorter waits between pieces when they are wanted more often; none when always.
        often = (1.0, 0.3, 0.0)[game.options['music_frequency']]
        self.wait = min(self.wait, WAIT[1] * often)
        if game.jukeboxes.playing:
            # A disc is heard instead.
            self.stop()
            level = 0.0
        if self.player is not None:
            if self.player.source is None or not level:
                self.stop()
            else:
                self.player.volume = level
            return
        if not level or not game.sounds.works:
            return
        self.wait -= dt
        if self.wait <= 0:
            self.player = game.sounds.start_music(self.music())
            if self.player is not None:
                self.player.volume = level
            self.wait = random.uniform(*WAIT) * often

    def stop(self):
        if self.player is not None:
            self.player.pause()
            self.player.delete()
            self.player = None


# Seconds between the sounds of the caves, heard in the dark.
CAVE_WAIT = (60.0, 240.0)
# Light of the sky and of blocks under which it is dark enough for them.
CAVE_SKY, CAVE_BLOCKS = 4, 7


class Caves(object):
    """Now and then a sound of the caves, somewhere near the player in the dark. ``game`` is the window."""

    def __init__(self, game):
        self.game = game
        self.wait = random.uniform(*CAVE_WAIT)

    def tick(self, dt):
        game = self.game
        if game.model is None or game.model.dimension != OVERWORLD or not game.alive:
            return
        self.wait -= dt
        if self.wait > 0:
            return
        self.wait = random.uniform(*CAVE_WAIT)
        cell = tuple(int(math.floor(a)) for a in game.eye_position)
        light = game.model.light
        if light.sky_at(cell) <= CAVE_SKY and light.block_at(cell) <= CAVE_BLOCKS:
            place = [a + random.uniform(-8, 8) for a in game.eye_position]
            game.sounds.play('cave', place, vary=0.0)
