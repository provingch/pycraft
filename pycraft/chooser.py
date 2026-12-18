"""The window that asks for the Minecraft folder, when there is none to use yet."""

import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pyglet

from . import installation

WIDTH, HEIGHT = 640, 420
TITLE = 'Choose your Minecraft folder'
BACKGROUND = (40, 34, 30)
BUTTON, BUTTON_HOVER, BUTTON_OFF = (110, 110, 110), (130, 140, 190), (70, 70, 70)


def _pickers():
    """Return the folder dialogs that may work here, as commands that print the folder chosen."""
    home = str(Path.home())
    commands = []
    if sys.platform.startswith('linux'):
        if shutil.which('zenity'):
            commands.append(['zenity', '--file-selection', '--directory', '--title=' + TITLE, '--filename=' + home + '/'])
        if shutil.which('kdialog'):
            commands.append(['kdialog', '--getexistingdirectory', home, '--title', TITLE])
    commands.append([sys.executable, '-c',
                     'import tkinter, tkinter.filedialog\n'
                     'root = tkinter.Tk(); root.withdraw(); root.attributes("-topmost", True)\n'
                     'print(tkinter.filedialog.askdirectory(title=%r, initialdir=%r) or "")' % (TITLE, home)])
    return commands


def pick_folder():
    """Show a dialog to choose a folder. Return its path, '' if cancelled, or None if no dialog works."""
    for command in _pickers():
        try:
            done = subprocess.run(command, capture_output=True, text=True)
        except OSError:
            continue
        if command[0] == sys.executable and done.returncode != 0:
            # This Python has no tkinter.
            continue
        # Empty when cancelled.
        return done.stdout.strip()
    return None


class Button(object):
    def __init__(self, text, x, y, width, height=36, action=None):
        self.text, self.x, self.y, self.width, self.height, self.action = text, x, y, width, height, action
        self.enabled = True

    def contains(self, x, y):
        return self.x <= x < self.x + self.width and self.y <= y < self.y + self.height


class ChooserWindow(pyglet.window.Window):
    """Says why Minecraft is needed and lets the user choose its folder, then a version in it."""

    def __init__(self, problem):
        super(ChooserWindow, self).__init__(WIDTH, HEIGHT, caption='PyCraft')
        self.installation = None
        self.problem = problem
        self.folder = None
        self.picking = False
        self.mouse = (-1, -1)
        self._show_start()

    # ------------------------------------------------------------------

    def _show_start(self):
        self.versions = []
        self.buttons = [Button('Choose the Minecraft folder...', WIDTH // 2 - 170, 70, 340, action=self._pick),
                        Button('Quit', WIDTH // 2 - 80, 22, 160, action=self.close)]

    def _show_versions(self, names):
        self.versions = names
        self.buttons = []
        columns = 2 if len(names) > 6 else 1
        width = 260 if columns == 2 else 340
        for n, name in enumerate(names[:12]):
            column, row = n % columns, n // columns
            x = WIDTH // 2 - (width if columns == 2 else width // 2) + column * (width + 10) - (5 if columns == 2 else 0)
            self.buttons.append(Button(name, x, 250 - row * 42, width, action=lambda name=name: self._use(name)))
        self.buttons.append(Button('Another folder...', WIDTH // 2 - 175, 22, 170, action=self._pick))
        self.buttons.append(Button('Quit', WIDTH // 2 + 5, 22, 170, action=self.close))

    def _pick(self):
        if self.picking:
            return
        self.picking = True

        def run():
            folder = pick_folder()
            pyglet.clock.schedule_once(lambda dt: self._picked(folder), 0)

        threading.Thread(target=run, daemon=True).start()

    def _picked(self, folder):
        self.picking = False
        self.activate()
        if folder is None:
            self.problem = ('No folder dialog works on this computer. Start PyCraft with '
                            '--minecraft /path/to/your/minecraft/folder')
            return
        if not folder:
            return
        self.folder = Path(folder)
        good, problems = installation.usable(self.folder)
        if not good:
            self.problem = problems[0] if problems else '%s has no versions of Minecraft.' % self.folder
            self._show_start()
        elif len(good) == 1:
            self._use(good[0])
        else:
            self.problem = 'Which version of Minecraft?'
            self._show_versions(good)

    def _use(self, version):
        try:
            chosen = installation.Installation(self.folder, version)
        except installation.Missing as exc:
            self.problem = str(exc)
            return
        chosen.remember()
        self.installation = chosen
        self.close()

    # ------------------------------------------------------------------

    def on_draw(self):
        self.clear()
        # Shapes first, then the text over them.
        batch, text = pyglet.graphics.Batch(), pyglet.graphics.Batch()
        keep = [pyglet.shapes.Rectangle(0, 0, WIDTH, HEIGHT, color=BACKGROUND, batch=batch)]
        if not self.versions:
            keep.append(pyglet.text.Label('PyCraft needs Minecraft', font_size=20, bold=True, x=WIDTH // 2, y=HEIGHT - 50,
                                          anchor_x='center', anchor_y='center', batch=text))
            keep.append(pyglet.text.Label(
                'It reads the textures, sounds and music from your own copy of Minecraft. Choose the folder of '
                'your launcher, the one with the "versions" and "assets" folders.',
                font_size=12, x=WIDTH // 2, y=HEIGHT - 95, width=WIDTH - 80, multiline=True, align='center',
                anchor_x='center', anchor_y='top', color=(220, 220, 220, 255), batch=text))
        keep.append(pyglet.text.Label(self.problem, font_size=12, x=WIDTH // 2,
                                      y=HEIGHT - 50 if self.versions else HEIGHT - 190, width=WIDTH - 80,
                                      multiline=True, align='center', anchor_x='center', anchor_y='top',
                                      color=(255, 255, 160, 255), batch=text))
        for button in self.buttons:
            busy = self.picking and button.action == self._pick
            hover = button.contains(*self.mouse) and not busy
            color = BUTTON_OFF if busy else BUTTON_HOVER if hover else BUTTON
            keep.append(pyglet.shapes.Rectangle(button.x, button.y, button.width, button.height, color=(0, 0, 0),
                                                batch=batch))
            keep.append(pyglet.shapes.Rectangle(button.x + 2, button.y + 2, button.width - 4, button.height - 4,
                                                color=color, batch=batch))
            keep.append(pyglet.text.Label('Choosing...' if busy else button.text, font_size=12,
                                          x=button.x + button.width // 2, y=button.y + button.height // 2,
                                          anchor_x='center', anchor_y='center', batch=text))
        batch.draw()
        text.draw()

    def on_mouse_motion(self, x, y, dx, dy):
        self.mouse = (x, y)

    def on_mouse_press(self, x, y, button, modifiers):
        for b in self.buttons:
            if b.contains(x, y) and not (self.picking and b.action == self._pick):
                b.action()
                return


def choose(problem):
    """Open the window and return the Installation chosen, or None if the user quit."""
    window = ChooserWindow(problem)
    pyglet.app.run()
    return window.installation
