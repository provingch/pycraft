"""Entry point for PyCraft."""

import argparse
import sys

import pyglet

from pycraft import chooser, installation
from pycraft.assets import load_texture_group_from_jar
from pycraft.config import MODE_CREATIVE, MODE_SURVIVAL, SEED
from pycraft.renderer import setup
from pycraft.window import Window


def find_minecraft(args):
    """Return the copy of Minecraft to read from, asking for its folder if needed, or None."""
    try:
        return installation.resolve(args.minecraft, args.version)
    except installation.Missing as exc:
        problem = str(exc)
    print(problem, file=sys.stderr)
    try:
        return chooser.choose(problem)
    except pyglet.window.NoSuchDisplayException:
        print('Start PyCraft with --minecraft /path/to/your/minecraft/folder', file=sys.stderr)
        return None


def main():
    parser = argparse.ArgumentParser(description='PyCraft')
    parser.add_argument('--seed', type=int, default=None,
                        help='Skip the title screen and play the world with this seed')
    parser.add_argument('--mode', choices=[MODE_CREATIVE, MODE_SURVIVAL], default=None,
                        help='Skip the title screen and play in this mode')
    parser.add_argument('--minecraft', default=None, metavar='FOLDER',
                        help='The Minecraft folder to read textures, sounds and music from; it is remembered')
    parser.add_argument('--version', default=None,
                        help='The version of Minecraft in that folder; the newest one if not given')
    args = parser.parse_args()

    minecraft = find_minecraft(args)
    if minecraft is None:
        sys.exit(1)
    print('Usando Minecraft %s de %s' % (minecraft.version, minecraft.root))
    texture_group = load_texture_group_from_jar(minecraft.jar)

    world = None
    if args.seed is not None or args.mode is not None:
        seed = SEED if args.seed is None else args.seed
        world = {'id': str(seed), 'name': 'World %d' % seed, 'seed': seed, 'mode': args.mode}

    window = Window(
        width=800,
        height=600,
        caption='PyCraft',
        resizable=True,
        texture_group=texture_group,
        minecraft=minecraft,
        world=world,
    )
    window.switch_to()
    setup()
    pyglet.app.run()


if __name__ == '__main__':
    main()
