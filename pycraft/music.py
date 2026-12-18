"""Note blocks: which note they play, on which instrument, and when."""

from . import blocks, sounds
from .particles import note_color

# A note block plays one of 25 notes, two octaves from F sharp. Its state
# keeps the note, and whether it is powered so that it plays once per pulse.
NOTES = 25
NOTE_MASK, NOTE_POWERED = 31, 32

# Sound of the block below -> instrument.
INSTRUMENTS = {'wood': 'bass', 'stone': 'drum', 'sand': 'snare', 'gravel': 'snare', 'glass': 'hat'}


def instrument(world, cell):
    """Return the instrument of a note block, from the block below it."""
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
