"""Entry point for PyCraft."""

import argparse
import os
import re
import sys

from pycraft import protocol
from pycraft.config import MODE_CREATIVE, MODE_SURVIVAL, SEED


def find_minecraft(args):
    """Return the copy of Minecraft to read from, asking for its folder if needed, or None."""
    import pyglet

    from pycraft import chooser, installation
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
    shared = parser.add_argument_group('server', 'Share a world with other players, without a window')
    shared.add_argument('--server', action='store_true', help='Run a server instead of the game')
    shared.add_argument('--world', metavar='ID', help='The folder of the world in saves/; a new one if there is none')
    shared.add_argument('--port', type=int, default=protocol.PORT, help='The port to listen on; %(default)s if not given')
    shared.add_argument('--max-players', type=int, default=protocol.MAX_PLAYERS,
                        help='The most players at once; %(default)s if not given')
    shared.add_argument('--password', help='What players must know; PYCRAFT_PASSWORD can also hold it, out of sight')
    shared.add_argument('--owner', default='', help=argparse.SUPPRESS)
    shared.add_argument('--hosted', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.server:
        if not args.world or not re.fullmatch(r'[A-Za-z0-9_-]+', args.world):
            parser.error('--server needs --world, the name of a folder in saves/')
        if args.max_players < 1 or not 0 <= args.port <= 65535:
            parser.error('--max-players must be 1 or more, and --port up to 65535')
        from pycraft.server import serve
        sys.exit(serve(args))

    # Only here: a server does without a window.
    import pyglet

    # Otherwise pyglet asks for errors after each call to OpenGL, which takes longer than the calls.
    pyglet.options['debug_gl'] = 'PYGLET_DEBUG_GL' in os.environ
    from pycraft.assets import load_texture_group_from_jar
    from pycraft.renderer import setup
    from pycraft.window import Window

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
