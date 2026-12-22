"""What the server and the players say to each other, and how it goes through a socket.

Messages are JSON objects with a 't' that tells their kind. Each one goes after five bytes: its length, and
whether it is compressed. Nothing here trusts the other side: sizes are bounded and pickle is never used.
"""

import hashlib
import hmac
import json
import re
import socket
import struct
import zlib

from . import blocks

# Goes up whenever older games would not understand the messages, or would make other terrain.
PROTOCOL = 1
PORT = 25600
MAX_PLAYERS = 8

HEADER = struct.Struct('>IB')
PLAIN, COMPRESSED = 0, 1
# The longest message a player may send, and a server, which sends every change of a world at once.
FROM_PLAYER, FROM_SERVER = 64 * 1024, 64 * 1024 * 1024
# Messages longer than this are compressed.
WORTH = 1024

# Where the games open to a network say that they are there: a group of addresses of that network, and a port.
LAN_GROUP, LAN_PORT = '224.0.2.60', 25601
LAN_SECONDS = 1.5
# The ways out to say it: to the network, and to other games in this computer even without one.
LAN_WAYS = tuple(socket.inet_aton(address) for address in ('0.0.0.0', '127.0.0.1'))

WRONG_PASSWORD = 'Wrong password'
NAME = re.compile(r'[A-Za-z0-9_]{1,16}')
CHAT_LENGTH = 200
SIGN_LENGTH = 15
# How far from a player blocks may change.
REACH = 8.0
# Cells in one edit.
MOST_CELLS = 256
# Blocks that keep things inside. Only the server knows what, so only it can break them.
CONTAINERS = frozenset((blocks.CHEST, blocks.FURNACE, blocks.DISPENSER, blocks.BREWING_STAND, blocks.JUKEBOX))


class Closed(Exception):
    """The connection ended, and why."""


def proof(password, nonce):
    """Return what shows that one knows the password, without saying it."""
    return hmac.new(password.encode('utf-8'), nonce.encode('ascii'), hashlib.sha256).hexdigest()


def printable(text, limit):
    """Return the part of some text that the game can show: its font only has ASCII."""
    return ''.join(c for c in str(text)[:limit * 4] if ' ' <= c <= '~')[:limit]


def unpack(data):
    """Return the message of a datagram, which holds only that. Raise ValueError if it is not one."""
    if len(data) < HEADER.size:
        raise ValueError('too short')
    try:
        return _decode(HEADER.unpack_from(data)[1], data[HEADER.size:], WORTH)
    except (RecursionError, zlib.error) as exc:
        raise ValueError(str(exc))


def _decode(kind, data, longest):
    if kind == COMPRESSED:
        inflate = zlib.decompressobj()
        data = inflate.decompress(data, longest)
        if inflate.unconsumed_tail or not inflate.eof:
            raise ValueError('too long')
    elif kind != PLAIN:
        raise ValueError('unknown kind of message')
    message = json.loads(data.decode('utf-8'))
    if not isinstance(message, dict) or not isinstance(message.get('t'), str):
        raise ValueError('not a message')
    return message


class Connection(object):
    """A socket that sends and receives whole messages without ever waiting."""

    def __init__(self, sock, longest):
        sock.setblocking(False)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.sock = sock
        self.longest = longest
        self.incoming, self.outgoing = bytearray(), bytearray()
        self.sent = self.received = 0

    def send(self, kind, **message):
        self.send_raw(pack(kind, **message))

    def send_raw(self, data):
        """Queue a message already packed; ``flush`` sends it."""
        self.outgoing += data

    def flush(self):
        """Send as much as the network takes now."""
        while self.outgoing:
            try:
                count = self.sock.send(memoryview(self.outgoing)[:65536])
            except (BlockingIOError, InterruptedError):
                return
            except OSError as exc:
                raise Closed('Connection lost: %s' % (exc.strerror or exc))
            self.sent += count
            del self.outgoing[:count]

    def receive(self, most=1 << 18):
        """Return the messages that have arrived. The rest waits when there are more than ``most`` bytes."""
        ended = False
        while len(self.incoming) < most + HEADER.size or self._missing():
            try:
                data = self.sock.recv(65536)
            except (BlockingIOError, InterruptedError):
                break
            except OSError as exc:
                raise Closed('Connection lost: %s' % (exc.strerror or exc))
            if not data:
                ended = True
                break
            self.received += len(data)
            self.incoming += data
        messages, start = [], 0
        while len(self.incoming) - start >= HEADER.size:
            length, kind = HEADER.unpack_from(self.incoming, start)
            if length > self.longest:
                raise Closed('Bad message: too long')
            end = start + HEADER.size + length
            if len(self.incoming) < end:
                break
            try:
                messages.append(_decode(kind, bytes(self.incoming[start + HEADER.size:end]), self.longest))
            except (ValueError, RecursionError, zlib.error) as exc:
                raise Closed('Bad message: %s' % exc)
            start = end
        del self.incoming[:start]
        if ended and not messages:
            raise Closed('The other side closed the connection')
        return messages

    def _missing(self):
        """Return whether the first message is allowed but not complete."""
        if len(self.incoming) < HEADER.size:
            return True
        length = HEADER.unpack_from(self.incoming)[0]
        return length <= self.longest and len(self.incoming) < HEADER.size + length

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


def pack(kind, **message):
    """Return the bytes of a message."""
    data = json.dumps(dict(message, t=kind), separators=(',', ':')).encode('utf-8')
    if len(data) > WORTH:
        data = zlib.compress(data, 6)
        return HEADER.pack(len(data), COMPRESSED) + data
    return HEADER.pack(len(data), PLAIN) + data
