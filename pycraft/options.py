"""The options of the game: their usual values, and which ones a saved config may have."""

from .config import RENDER_DISTANCES

# The least and the most mouse sensitivity, in percent.
SENSITIVITY_RANGE = (10, 200)
# The field of view, in degrees: the least, the most and the usual one.
FOV_RANGE = (30, 110)
FOV_NORMAL = 70
# Above the highest choice of frames a second there is no limit.
FPS_RANGE = (10, 260)

DIFFICULTIES = ('Peaceful', 'Easy', 'Normal', 'Hard')
PEACEFUL, EASY, NORMAL, HARD = range(4)

# The volumes of the kinds of sounds, after the master one: (option, label).
SOUND_CATEGORIES = (
    ('music', 'Music'), ('records', 'Jukebox/Notes'), ('weather', 'Weather'), ('blocks', 'Blocks'),
    ('hostile', 'Hostile Creatures'), ('neutral', 'Friendly Creatures'), ('players', 'Players'),
    ('ambient', 'Ambient'),
)
MUSIC_FREQUENCIES = ('Default', 'Frequent', 'Constant')
GRAPHICS = ('Fast', 'Fancy')
PARTICLES = ('All', 'Decreased', 'Minimal')


class Range(object):
    """Whole numbers from ``low`` to ``high``."""

    def __init__(self, low, high):
        self.low, self.high = low, high

    def __contains__(self, value):
        return isinstance(value, int) and not isinstance(value, bool) and self.low <= value <= self.high


class Flag(object):
    def __contains__(self, value):
        return isinstance(value, bool)


def _percent(default=100, low=0, high=100):
    return default, Range(low, high)


def _choice(default, choices):
    """One of some choices, by its number."""
    return default, Range(0, len(choices) - 1)


# Option -> (usual value, what it may be).
OPTIONS = {
    'fov': (FOV_NORMAL, Range(*FOV_RANGE)),
    'difficulty': _choice(NORMAL, DIFFICULTIES),
    # The master volume, kept by its old name.
    'volume': _percent(),
    'music_frequency': _choice(0, MUSIC_FREQUENCIES),
    'subtitles': (False, Flag()),
    'render_distance': (RENDER_DISTANCES[0], tuple(RENDER_DISTANCES)),
    'graphics': _choice(1, GRAPHICS),
    'max_fps': (FPS_RANGE[1], Range(*FPS_RANGE)),
    'vsync': (True, Flag()),
    'fullscreen': (False, Flag()),
    # 0 is as big as fits.
    'gui_scale': (0, Range(0, 4)),
    'brightness': _percent(50),
    'particles': _choice(0, PARTICLES),
    'view_bobbing': (True, Flag()),
    'distortion': _percent(),
    'fov_effects': _percent(),
    'damage_tilt': _percent(),
    'sensitivity': (100, Range(*SENSITIVITY_RANGE)),
    'invert_mouse': (False, Flag()),
    'scroll_sensitivity': _percent(100, 10, 500),
    'toggle_sneak': (False, Flag()),
    'toggle_sprint': (False, Flag()),
    'auto_jump': (False, Flag()),
    'hide_lightning': (False, Flag()),
    'panorama_speed': _percent(100, 0, 200),
    # Show on Discord what is being played.
    'discord': (True, Flag()),
}
OPTIONS.update({name: _percent() for name, _ in SOUND_CATEGORIES})


def load(saved):
    """Return the options, from the ones saved where they are good, else the usual ones."""
    options = {name: default for name, (default, _) in OPTIONS.items()}
    if not isinstance(saved, dict):
        return options
    for name, (_, allowed) in OPTIONS.items():
        if name in saved and saved[name] in allowed:
            options[name] = saved[name]
    if isinstance(saved.get('controls'), dict):
        options['controls'] = saved['controls']
    return options
