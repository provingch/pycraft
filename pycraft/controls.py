"""The controls: which key or mouse button does each action.

A binding is a key symbol of pyglet, or a mouse button as a negative number.
The game is written for the default bindings: a key or button that is pressed
is turned into the default one of its action, before the game sees it.
"""

from pyglet.window import key, mouse

# (name, label, default binding), in the order of the screen of controls.
ACTIONS = (
    ('attack', 'Attack/Destroy', -mouse.LEFT),
    ('use', 'Use Item/Place Block', -mouse.RIGHT),
    ('pick', 'Pick Block', -mouse.MIDDLE),
    ('forward', 'Walk Forwards', key.W),
    ('left', 'Strafe Left', key.A),
    ('back', 'Walk Backwards', key.S),
    ('right', 'Strafe Right', key.D),
    ('jump', 'Jump', key.SPACE),
    ('sneak', 'Sneak', key.LSHIFT),
    ('sprint', 'Sprint', key.LCTRL),
    ('inventory', 'Inventory', key.E),
    ('drop', 'Drop Selected Item', key.Q),
    ('chat', 'Chat', key.T),
    ('perspective', 'Toggle Perspective', key.F5),
    ('screenshot', 'Take Screenshot', key.F2),
    ('debug', 'Debug Screen', key.F3),
    ('hud', 'Hide the HUD', key.F1),
    ('fullscreen', 'Toggle Fullscreen', key.F11),
) + tuple(('hotbar_%d' % n, 'Hotbar Slot %d' % n, getattr(key, '_%d' % n)) for n in range(1, 10))

DEFAULTS = {name: default for name, _, default in ACTIONS}
LABELS = {name: label for name, label, _ in ACTIONS}

_MOUSE_NAMES = {mouse.LEFT: 'Left Click', mouse.RIGHT: 'Right Click', mouse.MIDDLE: 'Middle Click'}
_KEY_NAMES = {'LSHIFT': 'Left Shift', 'RSHIFT': 'Right Shift', 'LCTRL': 'Left Control', 'RCTRL': 'Right Control',
              'LALT': 'Left Alt', 'RALT': 'Right Alt', 'SPACE': 'Space', 'RETURN': 'Enter', 'BACKSPACE': 'Backspace',
              'TAB': 'Tab', 'CAPSLOCK': 'Caps Lock', 'UP': 'Up', 'DOWN': 'Down', 'LEFT': 'Left', 'RIGHT': 'Right'}


def name_of(binding):
    """Return how a binding is shown."""
    if binding is None:
        return 'NONE'
    if binding < 0:
        return _MOUSE_NAMES.get(-binding, 'Button %d' % (-binding).bit_length())
    symbol = key.symbol_string(binding)
    if symbol.startswith('_') and symbol[1:].isdigit():
        return symbol[1:]
    if symbol.startswith('NUM_'):
        return 'Keypad ' + symbol[4:].title()
    return _KEY_NAMES.get(symbol, symbol if len(symbol) <= 3 else symbol.replace('_', ' ').title())


class Controls(object):
    def __init__(self, saved=None):
        self.bindings = dict(DEFAULTS)
        for name, binding in (saved or {}).items():
            if name in DEFAULTS and (binding is None or isinstance(binding, int)):
                self.bindings[name] = binding
        self._update()

    def _update(self):
        # Pressed binding -> the default binding of its action.
        self.meaning = {binding: DEFAULTS[name] for name, binding in self.bindings.items() if binding is not None}
        self.taken = frozenset(DEFAULTS.values())

    def bind(self, name, binding):
        self.bindings[name] = binding
        self._update()

    def reset(self):
        self.bindings = dict(DEFAULTS)
        self._update()

    def saved(self):
        """Return the bindings that differ from the default ones, to keep."""
        return {name: binding for name, binding in self.bindings.items() if binding != DEFAULTS[name]}

    def translate(self, binding):
        """Return the default binding of the action of what was pressed, or what was pressed if it does nothing
        else, or None if it is the default binding of an action that now has another one."""
        if binding in self.meaning:
            return self.meaning[binding]
        return None if binding in self.taken else binding

    def clashes(self, name):
        """Return whether another action has the same binding."""
        binding = self.bindings[name]
        return binding is not None and any(
            other != name and bound == binding for other, bound in self.bindings.items())
