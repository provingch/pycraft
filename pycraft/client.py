"""The connection of this game to a server where others play. It knows nothing of windows."""

import socket
import threading
import time

from . import protocol
from .protocol import Closed

CONNECT_SECONDS = 10.0
# Without a word from the server for this long, it is gone.
SILENCE_SECONDS = 30.0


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
            self._fail('There is no server with that name')
        except Closed as exc:
            self._fail(str(exc))
        except OSError as exc:
            self._fail('Could not connect: %s' % (exc.strerror or exc))
        except (KeyError, TypeError, AttributeError, UnicodeError):
            self._fail('That is not a PyCraft server')
        finally:
            if self.closed and self.conn is not None:
                self.conn.close()

    def _fail(self, reason):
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
            self._fail(str(exc))
            return messages
        now = time.monotonic()
        if fresh:
            self.heard = now
        elif now - self.heard > SILENCE_SECONDS:
            self._fail('The server stopped answering')
        for message in fresh:
            if message['t'] == 'refuse':
                self._fail(protocol.printable(message.get('reason'), 100))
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
