"""Sounds and music, read from the user's copy of Minecraft.

Each sound of the game is played as the event of Minecraft that matches it, such as
``entity.cow.ambient`` or ``block.grass.step``, with one of its recordings picked at random.
"""

import math
import random
import sys
import threading

import numpy as np
import pyglet
import soundfile

from . import blocks

# Sounds further than this are not heard, and only so many play at once.
HEARING_DISTANCE = 16.0
MAX_PLAYING = 24
# The same sound many times at once would only be noise.
MAX_EQUAL = 4


# ----------------------------------------------------------------------
# Materials
# ----------------------------------------------------------------------

# The kind of sound of a block -> its group of sounds in Minecraft.
MATERIALS = {'stone': 'stone', 'wood': 'wood', 'gravel': 'gravel', 'dirt': 'gravel', 'grass': 'grass',
             'sand': 'sand', 'snow': 'snow', 'cloth': 'wool', 'metal': 'metal', 'glass': 'glass'}
# Action -> sound of the group, and the volume and pitch Minecraft plays it with.
ACTIONS = {'step': ('step', 0.15, 1.0), 'dig': ('hit', 0.25, 0.5), 'break': ('break', 1.0, 0.8)}

_BY_TOOL = {'pickaxe': 'stone', 'axe': 'wood', 'shovel': 'dirt'}
_BY_BLOCK = {
    blocks.GRASS: 'grass', blocks.MYCELIUM: 'grass', blocks.TNT: 'grass', blocks.SPONGE: 'grass',
    blocks.SAND: 'sand', blocks.SOUL_SAND: 'sand', blocks.GRAVEL: 'gravel', blocks.CLAY: 'gravel',
    blocks.SNOW_BLOCK: 'snow', blocks.SNOW_LAYER: 'snow', blocks.CACTUS: 'cloth', blocks.RED_BED: 'cloth',
    blocks.GLASS: 'glass', blocks.GLASS_PANE: 'glass', blocks.ICE: 'glass', blocks.GLOWSTONE: 'glass',
    blocks.IRON_BLOCK: 'metal', blocks.GOLD_BLOCK: 'metal', blocks.DIAMOND_BLOCK: 'metal',
    blocks.IRON_BARS: 'metal', blocks.IRON_DOOR: 'metal', blocks.BREWING_STAND: 'metal', blocks.TORCH: 'wood',
    blocks.REDSTONE_TORCH: 'wood', blocks.REDSTONE_TORCH_OFF: 'wood', blocks.LEVER: 'wood',
    blocks.WOODEN_PLATE: 'wood', blocks.REPEATER: 'wood',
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


# ----------------------------------------------------------------------
# The sounds of the game, as events of Minecraft
# ----------------------------------------------------------------------

# Name -> (events to try, the first one there is used; volume; pitch).
EVENTS = {
    'explode': ('entity.generic.explode', 1.0, 1.0),
    'fuse': ('entity.tnt.primed', 1.0, 1.0),
    'fizz': ('block.fire.extinguish', 0.5, 2.6),
    'rain': ('weather.rain', 1.0, 1.0),
    'thunder': ('entity.lightning_bolt.thunder', 1.0, 0.9),
    'splash': (('entity.player.splash', 'entity.generic.splash'), 1.0, 1.0),
    'swim': (('entity.player.swim', 'entity.generic.swim'), 0.6, 1.0),
    'fill': ('item.bucket.fill', 1.0, 1.0),
    'pop': ('entity.item.pickup', 0.2, 2.0),
    'orb': ('entity.experience_orb.pickup', 0.1, 1.0),
    'level_up': ('entity.player.levelup', 0.75, 1.0),
    'enchant': ('block.enchantment_table.use', 1.0, 1.0),
    'ignite': ('item.flintandsteel.use', 1.0, 1.0),
    'portal': ('block.portal.ambient', 0.5, 1.0),
    'travel': ('block.portal.travel', 0.25, 1.0),
    'click': ('ui.button.click', 0.25, 1.0),
    'switch_on': ('block.lever.click', 0.3, 0.6),
    'switch_off': ('block.lever.click', 0.3, 0.5),
    'piston_out': ('block.piston.extend', 0.5, 1.0),
    'piston_in': ('block.piston.contract', 0.5, 1.0),
    'door_open': ('block.wooden_door.open', 1.0, 1.0),
    'door_close': ('block.wooden_door.close', 1.0, 1.0),
    'iron_open': ('block.iron_door.open', 1.0, 1.0),
    'iron_close': ('block.iron_door.close', 1.0, 1.0),
    'chest_open': ('block.chest.open', 0.5, 1.0),
    'chest_close': ('block.chest.close', 0.5, 1.0),
    'eat': ('entity.generic.eat', 0.5, 1.0),
    'burp': ('entity.player.burp', 0.5, 1.0),
    'hurt': ('entity.player.hurt', 1.0, 1.0),
    'fall': (('entity.player.big_fall', 'entity.generic.big_fall'), 1.0, 1.0),
    'hit': (('entity.player.attack.strong', 'entity.generic.hurt'), 1.0, 1.0),
    'critical': (('entity.player.attack.crit', 'entity.generic.hurt'), 1.0, 1.0),
    'break_tool': ('entity.item.break', 0.8, 1.0),
    'drink': ('entity.generic.drink', 0.5, 1.0),
    'brew': ('block.brewing_stand.brew', 1.0, 1.0),
    'shear': ('entity.sheep.shear', 1.0, 1.0),
    'throw': ('entity.snowball.throw', 0.5, 0.4),
    'bow': ('entity.arrow.shoot', 1.0, 1.0),
    'arrow_hit': ('entity.arrow.hit', 1.0, 1.0),
    'fire': ('block.fire.ambient', 1.0, 1.0),
    'water': ('block.water.ambient', 0.5, 1.0),
    'lava': ('block.lava.pop', 0.2, 1.0),
    'teleport': ('entity.enderman.teleport', 1.0, 1.0),
    'eye_place': ('block.end_portal_frame.fill', 1.0, 1.0),
    'portal_open': ('block.end_portal.spawn', 1.0, 1.0),
    'ghast_charge': ('entity.ghast.warn', 1.0, 1.0),
    'ghast_shoot': ('entity.ghast.shoot', 1.0, 1.0),
    'pigman_angry': (('entity.zombified_piglin.angry', 'entity.zombie_pigman.angry'), 1.0, 1.0),
    'wolf_angry': (('entity.wolf.growl', 'entity.wolf_classic.growl'), 1.0, 1.0),
    'enderman_stare': ('entity.enderman.stare', 1.0, 1.0),
    'slime_jump': ('entity.slime.jump', 1.0, 1.0),
    'magma_cube_jump': ('entity.magma_cube.jump', 1.0, 1.0),
    'cave': ('ambient.cave', 0.7, 1.0),
    # Note blocks, on F sharp: they are played higher or lower.
    'note_harp': ('block.note_block.harp', 3.0, 1.0),
    'note_bass': ('block.note_block.bass', 3.0, 1.0),
    'note_drum': ('block.note_block.basedrum', 3.0, 1.0),
    'note_snare': ('block.note_block.snare', 3.0, 1.0),
    'note_hat': ('block.note_block.hat', 3.0, 1.0),
}
# Voices of the mobs: <voice>, <voice>_hurt and <voice>_death.
VOICES = {'cow': 'cow', 'pig': 'pig', 'sheep': 'sheep', 'chicken': 'chicken', 'zombie': 'zombie',
          'skeleton': 'skeleton', 'spider': 'spider', 'pigman': ('zombified_piglin', 'zombie_pigman'),
          'ghast': 'ghast', 'blaze': 'blaze', 'wolf': ('wolf', 'wolf_classic'), 'silverfish': 'silverfish',
          'ender_dragon': 'ender_dragon', 'enderman': 'enderman', 'villager': 'villager', 'creeper': 'creeper',
          'squid': 'squid', 'snow_golem': 'snow_golem', 'magma_cube': 'magma_cube', 'slime': 'slime'}
# Slimes don't talk: they squish.
_TALK = {'slime': 'squish', 'magma_cube': 'squish'}
for _voice, _names in VOICES.items():
    _names = _names if isinstance(_names, tuple) else (_names,)
    for _suffix, _sound in (('', _TALK.get(_voice, 'ambient')), ('_hurt', 'hurt'), ('_death', 'death')):
        EVENTS[_voice + _suffix] = (tuple('entity.%s.%s' % (name, _sound) for name in _names), 1.0, 1.0)
for _name, _group in MATERIALS.items():
    for _action, (_sound, _volume, _pitch) in ACTIONS.items():
        EVENTS['%s_%s' % (_action, _name)] = (('block.%s.%s' % (_group, _sound), 'block.stone.%s' % _sound),
                                             _volume, _pitch)
EVENTS['break_glass'] = ('block.glass.break', 1.0, 1.0)

# Sounds heard from further away.
FAR = ('explode', 'thunder', 'ghast', 'ender_dragon', 'portal_open')

# The mobs of Minecraft whose sounds are of hostile creatures, and of friendly ones.
HOSTILE = ('zombie', 'skeleton', 'spider', 'cave_spider', 'zombified_piglin', 'zombie_pigman', 'ghast', 'blaze',
           'silverfish', 'ender_dragon', 'enderman', 'creeper', 'magma_cube', 'slime')
FRIENDLY = ('cow', 'pig', 'sheep', 'chicken', 'wolf', 'wolf_classic', 'villager', 'squid', 'snow_golem')
# Seconds a subtitle stays after its sound starts.
SUBTITLE_SECONDS = 3.0


def category(event):
    """Return the option with the volume of an event of Minecraft, or None if only the master volume counts."""
    if event.startswith(('weather.', 'entity.lightning_bolt.')):
        return 'weather'
    if event.startswith(('block.note_block.', 'music_disc.', 'record.')):
        return 'records'
    if event.startswith('music.'):
        return 'music'
    if event.startswith('ambient.'):
        return 'ambient'
    if event.startswith('ui.'):
        return None
    if event.startswith('block.') or event in ('entity.tnt.primed', 'entity.generic.explode'):
        return 'blocks'
    if event.startswith('entity.'):
        mob = event.split('.')[1]
        return 'hostile' if mob in HOSTILE else 'neutral' if mob in FRIENDLY else 'players'
    return 'players'


# ----------------------------------------------------------------------
# Playing them
# ----------------------------------------------------------------------

class Clip(pyglet.media.StaticSource):
    """A short sound in memory, as 16-bit mono samples, that can play several times at once."""

    def __init__(self, samples, rate):
        self.audio_format = pyglet.media.codecs.AudioFormat(channels=1, sample_size=16, sample_rate=rate)
        self._data = samples.tobytes()
        self._duration = len(self._data) / float(self.audio_format.bytes_per_second)


class Stream(pyglet.media.StreamingSource):
    """A long recording, such as music, read from its file while it plays."""

    def __init__(self, path):
        self.file = soundfile.SoundFile(str(path))
        self.channels = min(2, self.file.channels)
        self.audio_format = pyglet.media.codecs.AudioFormat(channels=self.channels, sample_size=16,
                                                            sample_rate=self.file.samplerate)
        self._duration = self.file.frames / float(self.file.samplerate)
        self.lock = threading.Lock()

    def get_audio_data(self, num_bytes, compensation_time=0.0):
        with self.lock:
            if self.file.closed:
                return None
            start = self.file.tell() / float(self.file.samplerate)
            samples = self.file.read(max(1, num_bytes // (2 * self.channels)), dtype='int16', always_2d=True)
        if not len(samples):
            return None
        data = np.ascontiguousarray(samples[:, :self.channels]).tobytes()
        return pyglet.media.codecs.AudioData(data, len(data), start, len(samples) / float(self.file.samplerate), [])

    def seek(self, timestamp):
        with self.lock:
            if not self.file.closed:
                self.file.seek(min(self.file.frames, int(timestamp * self.file.samplerate)))

    def delete(self):
        with self.lock:
            self.file.close()


def read(path):
    """Return the samples of a recording, as 16-bit mono, and their rate."""
    samples, rate = soundfile.read(str(path), dtype='int16', always_2d=True)
    if samples.shape[1] > 1:
        samples = samples.mean(axis=1).astype('<i2')
    else:
        samples = samples[:, 0].astype('<i2')
    return samples, rate


class Sounds(object):
    """Plays the sounds of Minecraft around the player. ``game`` is the window, ``minecraft`` the copy of it."""

    def __init__(self, game, minecraft):
        self.game = game
        self.minecraft = minecraft
        # Recording -> its Clip.
        self.sources = {}
        # The name and player of each sound being heard.
        self.playing = []
        self.preparing = None
        # What is heard, for the subtitles: text -> [seconds left, side from -1 to 1].
        self.heard = {}
        self._lang = None
        driver = pyglet.media.get_audio_driver()
        # Without a sound card there is nothing to do.
        self.works = driver is not None and 'silent' not in type(driver).__module__
        if not self.works:
            print('No sound: this user cannot open any audio device.', file=sys.stderr)

    # ------------------------------------------------------------------
    # Recordings

    def event(self, events):
        """Return the first of some events there is, or None."""
        for event in (events,) if isinstance(events, str) else events:
            if event in self.minecraft.events:
                return event
        return None

    def recordings(self, events):
        """Return the recordings of the first of some events there is: (file, volume, pitch, weight, stream)."""
        event = self.event(events)
        return [] if event is None else self._expand(event, 1.0, 1.0, 0)

    def volume(self, event):
        """Return how loud the options make an event, from 0 to 1."""
        options = self.game.options
        kind = category(event) if event is not None else None
        return options['volume'] / 100.0 * (options[kind] / 100.0 if kind else 1.0)

    def subtitle(self, event):
        """Return the subtitle of an event, as Minecraft writes it, or None."""
        key = self.minecraft.events.get(event, {}).get('subtitle')
        if key is None:
            return None
        if self._lang is None:
            try:
                self._lang = self.minecraft.language()
            except (OSError, ValueError, KeyError):
                self._lang = {}
        return self._lang.get(key)

    def hear(self, event, side):
        """Show the subtitle of a sound, if they are wanted."""
        if not self.game.options['subtitles']:
            return
        text = self.subtitle(event)
        if text:
            self.heard[text] = [SUBTITLE_SECONDS, side]

    def tick_subtitles(self, dt):
        for text in list(self.heard):
            self.heard[text][0] -= dt
            if self.heard[text][0] <= 0:
                del self.heard[text]

    def _expand(self, event, volume, pitch, depth):
        found = []
        for entry in self.minecraft.events.get(event, {}).get('sounds', ()):
            if isinstance(entry, str):
                entry = {'name': entry}
            name = entry.get('name', '').replace('minecraft:', '')
            v, p = volume * entry.get('volume', 1.0), pitch * entry.get('pitch', 1.0)
            if entry.get('type') == 'event':
                if depth < 4:
                    found += self._expand(name, v, p, depth + 1)
                continue
            path = self.minecraft.path('minecraft/sounds/%s.ogg' % name)
            if path is not None:
                found.append((path, v, p, entry.get('weight', 1), entry.get('stream', False)))
        return found

    def _pick(self, events):
        choices = self.recordings(events)
        if not choices:
            return None
        return random.choices(choices, weights=[c[3] for c in choices])[0]

    def _clip(self, path):
        if path not in self.sources:
            self.sources[path] = Clip(*read(path))
        return self.sources[path]

    def prepare(self):
        """Read every short sound in the background, so that none has to wait the first time it plays."""
        if not self.works or self.preparing is not None:
            return

        def run():
            for events, _, _ in list(EVENTS.values()):
                for path, _, _, _, stream in self.recordings(events):
                    if not stream:
                        try:
                            self._clip(path)
                        except (RuntimeError, OSError):
                            pass

        self.preparing = threading.Thread(target=run, daemon=True)
        self.preparing.start()

    # ------------------------------------------------------------------

    def play(self, name, position=None, volume=1.0, pitch=1.0, vary=0.1):
        """Play a sound at a place of the world, or next to the player's ears."""
        if name not in EVENTS:
            return
        event = self.event(EVENTS[name][0])
        if event is None:
            return
        volume *= self.volume(event)
        if volume <= 0:
            return
        side, ahead = 0.0, 1.0
        if position is not None:
            x, y, z = [a - b for a, b in zip(position, self.game.eye_position)]
            distance = math.sqrt(x * x + y * y + z * z)
            reach = HEARING_DISTANCE * (4 if name.startswith(FAR) else 1)
            if distance >= reach:
                return
            volume *= (1 - distance / reach) ** 1.5
            if distance > 0.5:
                angle = math.radians(self.game.rotation[0])
                side = (x * math.cos(angle) + z * math.sin(angle)) / distance
                ahead = (x * math.sin(angle) - z * math.cos(angle)) / distance
        # The subtitles are shown even without a device to hear the sound.
        self.hear(event, side)
        if not self.works:
            return
        self.playing = [(other, player) for other, player in self.playing if player.source is not None]
        if len(self.playing) >= MAX_PLAYING or sum(other == name for other, _ in self.playing) >= MAX_EQUAL:
            return
        events, event_volume, event_pitch = EVENTS[name]
        chosen = self._pick(events)
        if chosen is None:
            return
        path, file_volume, file_pitch, _, _ = chosen
        try:
            player = pyglet.media.Player()
            player.volume = min(1.0, volume * event_volume * file_volume)
            player.pitch = pitch * event_pitch * file_pitch * random.uniform(1 - vary, 1 + vary)
            # One block away at most: the distance is already in the volume.
            player.position = side, 0.0, -ahead
            player.queue(self._clip(path))
            player.play()
        except Exception as exc:
            # The game goes on without sound.
            print('Sound turned off: %s' % exc, file=sys.stderr)
            self.works = False
            return
        self.playing.append((name, player))

    def start_music(self, events):
        """Start one of the recordings of a piece of music, quiet, and return its player; None if there is none."""
        if not self.works:
            return None
        chosen = self._pick(events)
        if chosen is None:
            return None
        try:
            player = pyglet.media.Player()
            player.volume = 0.0
            player.queue(Stream(chosen[0]))
            player.play()
        except Exception as exc:
            print('Sound turned off: %s' % exc, file=sys.stderr)
            self.works = False
            return None
        return player

    def start_song(self, name):
        """Start the music of a disc and return its player, or None without sound."""
        return self.start_music(('music_disc.' + name, 'record.' + name))

    def loudness(self, position, reach, kind='records'):
        """Return how loud something is at a place of the world, from 0 to 1."""
        distance = math.dist(position, self.game.eye_position)
        options = self.game.options
        return max(0.0, 1 - distance / reach) ** 1.5 * options['volume'] / 100.0 * options[kind] / 100.0

    def block(self, action, block_id, position=None, volume=1.0):
        """Play the 'step', 'dig' or 'break' sound of a block."""
        self.play('%s_%s' % (action, material(block_id)), position, volume)
