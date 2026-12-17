"""Entry point for PyCraft."""

import pyglet

from pycraft.assets import load_texture_group_from_jar, resolve_jar
from pycraft.geometry import set_atlas_grid
from pycraft.model import Model
from pycraft.renderer import setup
from pycraft.terrain import terrain_height
from pycraft.window import Window


def main():
    jar_path = resolve_jar()

    window = Window(width=800, height=600, caption='PyCraft', resizable=True)
    window.set_exclusive_mouse(True)
    setup()

    texture_group = None
    if jar_path:
        try:
            texture_group = load_texture_group_from_jar(jar_path)
            set_atlas_grid(8)
            print('Texturas cargadas desde la instalación de Minecraft.')
        except Exception as exc:
            print(f'No se pudieron cargar texturas de Minecraft: {exc}')
            print('Usando texture.png local.')
            set_atlas_grid(4)
    else:
        set_atlas_grid(4)

    # Recreate the world with the selected texture source.
    window.model = Model(texture_group=texture_group)
    spawn_height = terrain_height(0, 0)
    window.position = (0, spawn_height + 3, 0)
    window.sector = None

    pyglet.app.run()


if __name__ == '__main__':
    main()
