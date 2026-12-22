"""The connection of this game to a server where others play, and the server it starts to open its own world.

Nothing here knows of windows.
"""

import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import protocol
from .protocol import Closed

CONNECT_SECONDS = 10.0
# Without a word from the server for this long, it is gone.
SILENCE_SECONDS = 30.0
# How long a server may take to save and end.
SAVING_SECONDS = 60.0


def parse_address(text):
    """Return the host and port of an address such as 192.168.1.5:25600. Raise ValueError if it is not one."""
    text = text.strip()
    host, port = text, protocol.PORT
    if text.startswith('['):
        # An IPv6 address, with or without a port.
        host, _, rest = text[1:].partition(']')
        port = int(rest[1:]) if rest.startswith(':') else port
    elif text.count(':') == 1:
        host, _, port = text.partition(':')
        port = int(port)
    if not host or not 0 < port < 65536:
        raise ValueError('bad address')
    return host, port


def own_address():
    """Return the address of this computer for the others in its network, or None without one."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            # Nothing is sent: it only chooses the way out.
            sock.connect(('10.255.255.255', 1))
            return sock.getsockname()[0]
        except OSError:
            return None


class HostedServer(object):
    """A server in a process of its own, for a world of this game. It saves and ends when this game does."""

    def __init__(self, world_id, owner, port, most, password):
        # The port once it is ready, or why it did not start.
        self.port = self.error = None
        self.trouble = None
        command = [sys.executable, str(Path(__file__).resolve().parent.parent / 'main.py'), '--server', '--hosted',
                   '--world=%s' % world_id, '--owner=%s' % owner, '--port=%d' % port, '--max-players=%d' % most]
        try:
            self.process = subprocess.Popen(
                # The password is not in the command, which others in this computer can see.
                command, env=dict(os.environ, PYCRAFT_PASSWORD=password), stdin=subprocess.PIPE,
                stdout=subprocess.PIPE, encoding='utf-8', errors='replace',
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except OSError as exc:
            self.process, self.error = None, 'Could not start the server: %s' % (exc.strerror or exc)
            return
        threading.Thread(target=self._listen, daemon=True).start()

    def _listen(self):
        for line in self.process.stdout:
            kind, _, rest = line.strip().partition(' ')
            if kind == 'READY':
                self.port = int(rest)
            elif kind == 'ERROR':
                self.error = rest
            elif rest.startswith('Could not save'):
                self.trouble = rest
        if self.port is None and self.error is None:
            self.error = 'The server did not start'

    def close(self):
        """Have it save and end. Return what went wrong, or None."""
        if self.process is None:
            return None
        try:
            self.process.stdin.close()
        except OSError:
            pass
        try:
            code = self.process.wait(SAVING_SECONDS)
        except subprocess.TimeoutExpired:
            return 'The server is still saving the world'
        return None if code == 0 else self.trouble or 'The server ended badly'


class Client(object):
    """Joins a server from a thread of its own, and then talks to it without waiting."""

    def __init__(self, host, port, name, password=''):
        self.host, self.port, self.name, self.password = host, port, name, password
        self.conn = None
        # What the server said when it let us in, or why it did not.
        self.welcome = self.error = None
        self.closed = False
        self.heard = time.monotonic()
        # Messages that came right behind the welcome.
        self.early = []
        threading.Thread(target=self._join, daemon=True).start()

    def _join(self):
        try:
            sock = socket.create_connection((self.host, self.port), CONNECT_SECONDS)
            self.conn = conn = protocol.Connection(sock, protocol.FROM_SERVER)
            limit = time.monotonic() + CONNECT_SECONDS
            size = 0
            while not self.closed:
                messages = conn.receive()
                for i, message in enumerate(messages):
                    kind = message['t']
                    if kind == 'challenge':
                        if message.get('protocol') != protocol.PROTOCOL:
                            raise Closed('The server has another version of PyCraft')
                        conn.send('hello', protocol=protocol.PROTOCOL, name=self.name,
                                  proof=protocol.proof(self.password, message['nonce']))
                    elif kind == 'refuse':
                        raise Closed(protocol.printable(message.get('reason'), 100))
                    elif kind == 'welcome':
                        self.early = messages[i + 1:]
                        self.heard = time.monotonic()
                        self.welcome = message
                        return
                conn.flush()
                if conn.received != size:
                    # A big world takes a while: only silence counts.
                    size, limit = conn.received, time.monotonic() + CONNECT_SECONDS
                if time.monotonic() > limit:
                    raise Closed('The server did not answer')
                time.sleep(0.01)
        except socket.gaierror:
            self.fail('There is no server with that name')
        except Closed as exc:
            self.fail(str(exc))
        except OSError as exc:
            self.fail('Could not connect: %s' % (exc.strerror or exc))
        except (KeyError, TypeError, AttributeError, UnicodeError):
            self.fail('That is not a PyCraft server')
        finally:
            if self.closed and self.conn is not None:
                self.conn.close()

    def fail(self, reason):
        """End the connection because of something."""
        if self.conn is not None:
            self.conn.close()
        self.error = reason

    def send(self, kind, **message):
        if not self.closed and self.error is None:
            self.conn.send(kind, **message)

    def poll(self):
        """Send what waits and return what arrived. ``error`` tells whether the server is gone."""
        messages, self.early = self.early, []
        if self.closed or self.error is not None:
            return messages
        try:
            self.conn.flush()
            fresh = self.conn.receive()
        except Closed as exc:
            self.fail(str(exc))
            return messages
        now = time.monotonic()
        if fresh:
            self.heard = now
        elif now - self.heard > SILENCE_SECONDS:
            self.fail('The server stopped answering')
        for message in fresh:
            if message['t'] == 'refuse':
                self.fail(protocol.printable(message.get('reason'), 100))
                break
            messages.append(message)
        return messages

    def close(self):
        """Leave, after a last try to send what waits."""
        if self.conn is not None and not self.closed and self.error is None and self.welcome is not None:
            limit = time.monotonic() + 1.0
            try:
                while self.conn.outgoing and time.monotonic() < limit:
                    self.conn.flush()
                    time.sleep(0.005)
            except Closed:
                pass
        self.closed = True
        if self.conn is not None and (self.welcome is not None or self.error is not None):
            self.conn.close()
