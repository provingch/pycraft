"""Discord Rich Presence: shows on the player's Discord profile what they are playing.

It talks to the Discord app on this computer through its local socket, as Discord's own
libraries do, from a thread of its own. It is PyCraft's own Discord application unless the
config names another one (``discord_client_id``). Without Discord open, nothing happens.
"""

import json
import os
import socket
import struct
import sys
import threading
import time
import uuid

from .config import END, NETHER, OVERWORLD, VERSION

# Discord takes at most five changes every twenty seconds.
EVERY = 15.0
# Seconds between tries while Discord is closed.
RETRY = 30.0
# PyCraft's application on Discord, the same for every player: it gives the name Discord shows.
APPLICATION = '1584703704878288959'
HANDSHAKE, FRAME, CLOSE = 0, 1, 2


def _places():
    """Return where the socket of Discord may be."""
    if sys.platform == 'win32':
        return [r'\\?\pipe\discord-ipc-%d' % i for i in range(10)]
    folders = [os.environ.get(name) for name in ('XDG_RUNTIME_DIR', 'TMPDIR', 'TMP', 'TEMP')] + ['/tmp']
    found = []
    for folder in filter(None, folders):
        # Also the Discord of Flatpak and of Snap.
        for sub in ('', 'app/com.discordapp.Discord', 'snap.discord', '.flatpak/dev.vencord.Vesktop/xdg-run'):
            found += [os.path.join(folder, sub, 'discord-ipc-%d' % i) for i in range(10)]
    return found


class _Pipe(object):
    """The connection to Discord, by a Unix socket or a Windows pipe."""

    def __init__(self, place):
        if sys.platform == 'win32':
            self.file = open(place, 'r+b', buffering=0)
            self.sock = None
        else:
            self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self.sock.settimeout(5.0)
            self.sock.connect(place)

    def send(self, op, payload):
        data = json.dumps(payload).encode('utf-8')
        frame = struct.pack('<II', op, len(data)) + data
        if self.sock is not None:
            self.sock.sendall(frame)
        else:
            self.file.write(frame)

    def _read(self, size):
        data = b''
        while len(data) < size:
            part = self.sock.recv(size - len(data)) if self.sock is not None else self.file.read(size - len(data))
            if not part:
                raise OSError('Discord closed the connection')
            data += part
        return data

    def receive(self):
        op, size = struct.unpack('<II', self._read(8))
        return op, json.loads(self._read(size).decode('utf-8'))

    def close(self):
        try:
            if self.sock is not None:
                self.sock.close()
            else:
                self.file.close()
        except OSError:
            pass


def _connect(client_id):
    for place in _places():
        if sys.platform != 'win32' and not os.path.exists(place):
            continue
        try:
            pipe = _Pipe(place)
            pipe.send(HANDSHAKE, {'v': 1, 'client_id': str(client_id)})
            op, answer = pipe.receive()
            if op == FRAME and answer.get('evt') == 'READY':
                return pipe
            pipe.close()
        except (OSError, ValueError, struct.error):
            continue
    return None


class Presence(object):
    """Keeps the activity on Discord up to date. ``game`` is the window."""

    def __init__(self, game, client_id):
        self.game = game
        self.client_id = client_id
        self.wanted = None
        self.started = int(time.time())
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.stopped = threading.Event()
        self.thread = None
        if client_id:
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()

    def activity(self):
        """Return what the player is doing, as Discord shows it, or None to show nothing."""
        game = self.game
        if not game.options['discord']:
            return None
        if game.model is None:
            return {'details': 'In the menus', 'timestamps': {'start': self.started},
                    'assets': {'large_image': 'logo', 'large_text': 'PyCraft %s' % VERSION}}
        state = {OVERWORLD: 'In the Overworld', NETHER: 'In the Nether', END: 'In the End'}.get(
            game.model.dimension)
        if not game.alive:
            state = 'Dead'
        elif game.menu_screen is not None:
            state = 'Paused'
        activity = {'details': '%s in %s' % (str(game.mode).title(), game.world_name or 'a world'),
                    'timestamps': {'start': game.joined},
                    'assets': {'large_image': 'logo', 'large_text': 'PyCraft %s' % VERSION}}
        if state:
            activity['state'] = state
        return activity

    def tick(self):
        """Note what to show; the thread sends it when it may."""
        if self.thread is None:
            return
        try:
            wanted = self.activity()
        except (AttributeError, KeyError):
            return
        with self.lock:
            if wanted != self.wanted:
                self.wanted = wanted
                self.wake.set()

    def stop(self):
        self.stopped.set()
        self.wake.set()

    def _run(self):
        pipe, shown, last = None, None, 0.0
        while not self.stopped.is_set():
            if pipe is None:
                pipe = _connect(self.client_id)
                if pipe is None:
                    self.stopped.wait(RETRY)
                    continue
                # Show it again on a new connection.
                shown, last = object(), 0.0
            with self.lock:
                wanted = self.wanted
            if wanted == shown:
                self.wake.wait(EVERY)
                self.wake.clear()
                continue
            delay = last + EVERY - time.time()
            if delay > 0:
                # Discord takes few changes: the newest one is sent after a while.
                self.stopped.wait(delay)
                continue
            try:
                pipe.send(FRAME, {'cmd': 'SET_ACTIVITY', 'nonce': str(uuid.uuid4()),
                                  'args': {'pid': os.getpid(), 'activity': wanted}})
                pipe.receive()
                shown, last = wanted, time.time()
            except (OSError, ValueError, struct.error):
                pipe.close()
                pipe = None
        if pipe is not None:
            try:
                pipe.send(CLOSE, {})
            except OSError:
                pass
            pipe.close()
