"""The copy of Minecraft that PyCraft reads its textures, sounds and music from.

It is the whole folder of a Minecraft launcher, which the user chooses, and one of its versions: the
textures are in the version's jar, and the sounds in the ``assets`` folder that the launcher downloads.
"""

import json
import zipfile
from pathlib import Path

from .assets import load_config, save_config

SOUNDS_INDEX = 'minecraft/sounds.json'


class Missing(Exception):
    """A folder or version that can't be used, and why."""


def _has_textures(jar):
    try:
        with zipfile.ZipFile(jar) as zf:
            names = set(zf.namelist())
    except (OSError, zipfile.BadZipFile):
        return False
    return ('assets/minecraft/textures/block/dirt.png' in names
            or 'assets/minecraft/textures/blocks/dirt.png' in names)


def versions(root):
    """Return the names of the versions in a Minecraft folder that have a jar, newest first."""
    folder = Path(root) / 'versions'
    if not folder.is_dir():
        return []
    found = [p for p in folder.iterdir() if (p / (p.name + '.jar')).is_file()]
    return [p.name for p in sorted(found, key=lambda p: (p / (p.name + '.jar')).stat().st_mtime, reverse=True)]


class Installation(object):
    """A version of Minecraft inside its folder, ready to read from."""

    def __init__(self, root, version):
        self.root = Path(root).expanduser()
        self.version = version
        if not (self.root / 'versions').is_dir():
            raise Missing('%s is not a Minecraft folder: it has no "versions" folder.' % self.root)
        if version not in versions(self.root):
            raise Missing('There is no version %s in %s.' % (version, self.root))
        self.jar = self.root / 'versions' / version / (version + '.jar')
        if not _has_textures(self.jar):
            raise Missing('The jar of %s has no textures.' % version)
        self.objects = self._index()
        try:
            self.events = json.loads(self.read(SOUNDS_INDEX))
        except (OSError, ValueError):
            raise Missing('The sounds of %s are missing: open the Minecraft launcher and play that version '
                          'once, so that it downloads them.' % version)

    def _index(self):
        """Return the assets of this version: their name -> path of the file."""
        indexes = self.root / 'assets' / 'indexes'
        names = []
        try:
            names.append(json.loads((self.root / 'versions' / self.version / (self.version + '.json'))
                                    .read_text())['assetIndex']['id'])
        except (OSError, ValueError, KeyError, TypeError):
            pass
        if indexes.is_dir():
            # Without the description of the version, the newest index there is.
            names += [p.stem for p in sorted(indexes.glob('*.json'), key=lambda p: p.stat().st_mtime, reverse=True)]
        for name in names:
            try:
                objects = json.loads((indexes / (name + '.json')).read_text())['objects']
            except (OSError, ValueError, KeyError):
                continue
            if SOUNDS_INDEX in objects:
                folder = self.root / 'assets' / 'objects'
                return {key: folder / value['hash'][:2] / value['hash'] for key, value in objects.items()}
        raise Missing('The sounds of %s are missing: open the Minecraft launcher and play that version once, '
                      'so that it downloads them.' % self.version)

    def path(self, name):
        """Return the file of an asset, such as 'minecraft/sounds/mob/cow/say1.ogg', or None if it isn't there."""
        path = self.objects.get(name)
        return path if path is not None and path.is_file() else None

    def language(self):
        """Return the texts of Minecraft in English: key -> text."""
        with zipfile.ZipFile(self.jar) as zf:
            return json.loads(zf.read('assets/minecraft/lang/en_us.json'))

    def read(self, name):
        path = self.path(name)
        if path is None:
            raise OSError('Missing asset: %s' % name)
        return path.read_bytes()

    def remember(self):
        config = dict(load_config(), minecraft_dir=str(self.root), minecraft_version=self.version)
        # Kept before instead of the folder.
        config.pop('minecraft_jar', None)
        save_config(config)


def _from_config():
    data = load_config()
    root, version = data.get('minecraft_dir'), data.get('minecraft_version')
    jar = data.get('minecraft_jar')
    if not root and jar:
        # Before, only the jar was kept: it is in <folder>/versions/<version>/<version>.jar.
        jar = Path(jar).expanduser()
        root, version = jar.parent.parent.parent, jar.stem
    return root, version


def usable(root):
    """Return the versions in a folder that PyCraft can read, newest first, and why the others can't."""
    good, problems = [], []
    for name in versions(root):
        try:
            Installation(root, name)
            good.append(name)
        except Missing as exc:
            problems.append(str(exc))
    return good, problems


def resolve(root=None, version=None):
    """Return the Installation to use: the folder given, or the one remembered.

    Raise Missing when there is none, saying why.
    """
    remembered = root is None
    if remembered:
        root, saved_version = _from_config()
        version = version or saved_version
        if not root:
            raise Missing('No Minecraft folder chosen yet.')
    if not version:
        good, problems = usable(root)
        if not good:
            raise Missing(problems[0] if problems else '%s has no versions of Minecraft.' % root)
        version = good[0]
    installation = Installation(root, version)
    if not remembered:
        installation.remember()
    return installation
