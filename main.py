"""Entry point for PyCraft."""

import argparse

import pyglet

from pycraft.assets import load_texture_group_from_jar, resolve_jar
from pycraft.config import ATLAS_GRID, MODE_CREATIVE, MODE_SURVIVAL, SEED
from pycraft.geometry import set_atlas_grid
from pycraft.renderer import setup
from pycraft.window import Window


def main():
    parser = argparse.ArgumentParser(description='PyCraft')
    parser.add_argument('--seed', type=int, default=None,
                        help='Skip the title screen and play the world with this seed')
    parser.add_argument('--mode', choices=[MODE_CREATIVE, MODE_SURVIVAL], default=None,
                        help='Skip the title screen and play in this mode')
    parser.add_argument('--no-jar', action='store_true', help='Use local texture.png instead of Minecraft jar')
    args = parser.parse_args()

    jar_path = None if args.no_jar else resolve_jar()

    texture_group = None
    if jar_path:
        try:
            texture_group = load_texture_group_from_jar(jar_path)
            set_atlas_grid(ATLAS_GRID)
            print('Texturas cargadas desde la instalación de Minecraft.')
        except Exception as exc:
            print(f'No se pudieron cargar texturas de Minecraft: {exc}')
            print('Usando texture.png local.')
            texture_group = None
            set_atlas_grid(4)
    else:
        set_atlas_grid(4)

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
        jar_path=jar_path if texture_group else None,
        world=world,
    )
    window.switch_to()
    setup()
    pyglet.app.run()


if __name__ == '__main__':
    main()
