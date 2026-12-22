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


class Ping(object):
    """Asks a server for its name and who plays there, from a thread of its own."""

    def __init__(self, address):
        self.address = address
        # Once ``done``: what went wrong, or how long it took to answer and what it said.
        self.done = False
        self.error = None
        self.seconds, self.name, self.players, self.most = 0.0, '', 0, 0
        threading.Thread(target=self._ask, daemon=True).start()

    def _ask(self):
        try:
            start = time.monotonic()
            with socket.create_connection(parse_address(self.address), CONNECT_SECONDS / 2) as sock:
                self.seconds = time.monotonic() - start
                conn = protocol.Connection(sock, protocol.FROM_PLAYER)
                messages = []
                while not messages:
                    if time.monotonic() - start > CONNECT_SECONDS:
                        raise Closed('Timed out')
                    time.sleep(0.01)
                    messages = conn.receive()
            said = messages[0]
            if said.get('protocol') != protocol.PROTOCOL:
                self.error = 'The server has another version of PyCraft'
            self.name = protocol.printable(said.get('name', 'A PyCraft Server'), 60)
            # Servers from before they told who plays only have a name.
            self.players, self.most = int(said.get('players', 0)), int(said.get('most', 0))
        except socket.gaierror:
            self.error = "Can't resolve hostname"
        except (OSError, Closed, ValueError, TypeError, OverflowError):
            self.error = "Can't connect to server"
        self.done = True


class LanGames(object):
    """Hears of the games that are open in this network. It ends when nothing holds it."""

    MOST = 50

    def __init__(self):
        # What each server calls itself -> its address, its name and when it was last heard.
        self.heard = {}
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self.sock.setblocking(False)
            # So that several games in one computer can listen.
            self.sock.setsockopt(socket.SOL_SOCKET, getattr(socket, 'SO_REUSEPORT', socket.SO_REUSEADDR), 1)
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.sock.bind(('', protocol.LAN_PORT))
        except OSError:
            # Servers can still be written by hand.
            self.sock.close()
            self.sock = None
            return
        for way in protocol.LAN_WAYS:
            try:
                self.sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,
                                     socket.inet_aton(protocol.LAN_GROUP) + way)
            except OSError:
                # There is no network.
                pass

    def listen(self):
        """Take what has been said since the last time."""
        now = time.monotonic()
        for _ in range(self.MOST if self.sock is not None else 0):
            try:
                data, (host, _) = self.sock.recvfrom(2048)
            except OSError:
                break
            try:
                message = protocol.unpack(data)
                name, port, key = protocol.printable(message['name'], 60), message['port'], str(message['id'])[:32]
                if message['t'] != 'lan' or type(port) is not int or not 0 < port < 65536:
                    continue
            except (ValueError, KeyError):
                continue
            if key in self.heard or len(self.heard) < self.MOST:
                self.heard[key] = '%s:%d' % (host, port), name, now
        self.heard = {key: game for key, game in self.heard.items() if now - game[2] < 4 * protocol.LAN_SECONDS}

    def games(self):
        return [{'address': address, 'name': name, 'players': None} for address, name, _ in self.heard.values()]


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
