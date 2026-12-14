"""Entry point for PyCraft."""

import pyglet

from pycraft.renderer import setup
from pycraft.window import Window


def main():
    window = Window(width=800, height=600, caption='PyCraft', resizable=True)
    window.set_exclusive_mouse(True)
    setup()
    pyglet.app.run()


if __name__ == '__main__':
    main()
