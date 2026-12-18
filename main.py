"""Entry point for PyCraft."""

import argparse
import sys

import pyglet

from pycraft.assets import load_texture_group_from_jar, resolve_jar
from pycraft.config import MODE_CREATIVE, MODE_SURVIVAL, SEED
from pycraft.renderer import setup
from pycraft.window import Window

NEEDS_MINECRAFT = (
    'PyCraft needs Minecraft',
    'It reads the textures, font and interface from a version of Minecraft you own.',
    'Run it from a terminal to choose one, or give it with:',
    'python main.py --jar /path/to/version.jar',
)


def need_minecraft(reason=None):
    """Say that a version of Minecraft is needed, in the terminal and in a window, and stop."""
    lines = NEEDS_MINECRAFT + ((reason,) if reason else ())
    print('\n'.join(lines), file=sys.stderr)
    try:
        window = pyglet.window.Window(640, 200, caption='PyCraft')
    except Exception:
        sys.exit(1)
    labels = [pyglet.text.Label(line, font_size=16 if i == 0 else 11, bold=i == 0, x=320, y=160 - i * 32,
                                anchor_x='center', anchor_y='center')
              for i, line in enumerate(lines)]

    @window.event
    def on_draw():
        window.clear()
        for label in labels:
            label.draw()

    @window.event
    def on_key_press(symbol, modifiers):
        window.close()

    pyglet.app.run()
    sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description='PyCraft')
    parser.add_argument('--seed', type=int, default=None,
                        help='Skip the title screen and play the world with this seed')
    parser.add_argument('--mode', choices=[MODE_CREATIVE, MODE_SURVIVAL], default=None,
                        help='Skip the title screen and play in this mode')
    parser.add_argument('--jar', default=None,
                        help='The Minecraft version (.jar) to read textures from; it is remembered')
    args = parser.parse_args()

    jar_path = resolve_jar(args.jar)
    if jar_path is None:
        need_minecraft('That is not a version of Minecraft: %s' % args.jar if args.jar else None)
    try:
        texture_group = load_texture_group_from_jar(jar_path)
    except Exception as exc:
        need_minecraft('Could not read %s: %s' % (jar_path, exc))
    print('Texturas cargadas desde la instalación de Minecraft.')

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
        jar_path=jar_path,
        world=world,
    )
    window.switch_to()
    setup()
    pyglet.app.run()


if __name__ == '__main__':
    main()
