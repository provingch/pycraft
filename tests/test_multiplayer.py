"""Several players in one world, with a real server on this computer and no window.

Run with: python -m unittest discover tests
"""

import gzip
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pycraft import blocks, items, protocol, storage  # noqa: E402
from pycraft.client import Client, LanGames, Ping, parse_address  # noqa: E402
from pycraft.server import WorldServer  # noqa: E402

SECRET = 'sesamo'


class Bot(object):
    """A player who notes what the server says."""

    def __init__(self, server, name, password=SECRET):
        self.client = Client('127.0.0.1', server.port, name, password)
        self.cells, self.said, self.heard = {}, [], []

    def update(self):
        for message in self.client.poll():
            self.heard.append(message)
            if message['t'] == 'blocks':
                self.cells.update((tuple(cell[:3]), cell[3]) for cell in message['cells'])
            elif message['t'] == 'chat':
                self.said.append((message['name'], message['text']))

    def go(self, position):
        self.client.send('move', p=list(position), r=[0, 0], c=False, s=0, h=None, a=[None] * 4)

    def put(self, cell, block_id, meta=0):
        self.client.send('edit', cells=[list(cell) + [block_id | meta << 8]])


class MultiplayerTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.saves = storage.SAVE_DIR
        storage.SAVE_DIR = folder.name
        self.addCleanup(setattr, storage, 'SAVE_DIR', self.saves)
        self.server = None
        self.bots = []
        self.addCleanup(self.stop)
        self.start()

    def start(self, **options):
        options = dict({'seed': 5, 'port': 0, 'password': SECRET, 'host': '127.0.0.1', 'log': lambda text: None},
                       **options)
        self.server = WorldServer('test', **options)
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()

    def stop(self):
        for bot in self.bots:
            bot.client.close()
        self.bots = []
        if self.server is not None:
            self.server.stopping.set()
            self.thread.join(20)
            self.assertFalse(self.thread.is_alive())
            self.server = None

    def until(self, condition, seconds=10):
        limit = time.monotonic() + seconds
        while time.monotonic() < limit:
            for bot in self.bots:
                bot.update()
            if condition():
                return
            time.sleep(0.01)
        self.fail('it never happened')

    def join(self, name, **options):
        bot = Bot(self.server, name, **options)
        self.until(lambda: bot.client.welcome or bot.client.error)
        if bot.client.welcome:
            self.bots.append(bot)
        return bot

    def pair(self):
        """Return two players high in the air, over a floor, and the cell in its middle."""
        first, second = self.join('Ana'), self.join('Beto')
        x, _, z = [int(c) for c in self.server.spawn]
        for bot in (first, second):
            bot.go((x + 0.0, 113.0, z + 3.0))
        floor = [[x + dx, 110, z + dz, blocks.STONE] for dx in range(-3, 4) for dz in range(-3, 4)]
        first.client.send('edit', cells=floor)
        self.until(lambda: all(second.cells.get(tuple(c[:3])) == blocks.STONE for c in floor))
        return first, second, (x, 111, z)

    def test_what_one_places_the_other_sees(self):
        first, second, cell = self.pair()
        first.put(cell, blocks.OAK_PLANKS)
        self.until(lambda: second.cells.get(cell) == blocks.OAK_PLANKS)
        second.put(cell, blocks.AIR)
        self.until(lambda: first.cells.get(cell) == blocks.AIR)
        # Both are told that a player did it.
        self.assertEqual(sum(list(cell) in m['made'] for m in first.heard if m['t'] == 'blocks'), 2)
        first.client.send('chat', text='hola')
        self.until(lambda: ('Ana', 'hola') in second.said)
        # Someone who comes later gets it all, and is told who is there.
        third = self.join('Caro')
        self.assertIn([cell[0], 110, cell[2], blocks.STONE], third.client.welcome['deltas'])
        self.assertEqual({p['name'] for p in third.client.welcome['players']}, {'Ana', 'Beto'})
        third.client.close()
        self.until(lambda: any(m['t'] == 'leave' and m['name'] == 'Caro' for m in first.heard))

    def test_the_server_moves_the_world(self):
        first, second, (x, y, z) = self.pair()
        first.put((x - 2, y + 4, z), blocks.SAND)
        self.until(lambda: second.cells.get((x - 2, y, z)) == blocks.SAND)
        self.assertEqual(second.cells[(x - 2, y + 4, z)], blocks.AIR)
        # Nobody placed it where it fell.
        self.assertFalse(any([x - 2, y, z] in m['made'] for m in second.heard if m['t'] == 'blocks'))
        first.put((x, y, z - 2), blocks.LEVER)
        first.put((x + 1, y, z - 2), blocks.REDSTONE_WIRE)
        first.client.send('use', cell=[x, y, z - 2])
        self.until(lambda: second.cells.get((x + 1, y, z - 2), 0) >> 8 > 0)
        # Water runs to the nearest edge of the floor.
        first.put((x + 2, y, z + 2), blocks.WATER)
        self.until(lambda: second.cells.get((x + 3, y, z + 2), 0) & 255 == blocks.WATER)
        # Both end the same, and as the server.
        time.sleep(0.5)
        self.until(lambda: first.cells == second.cells)

    def test_a_sign(self):
        first, second, cell = self.pair()
        first.put(cell, blocks.SIGN)
        first.client.send('sign', cell=list(cell), lines=['hola', '\x00mundo', 'x' * 50, ''])
        self.until(lambda: any(m['t'] == 'sign' and m['lines'] == ['hola', 'mundo', 'x' * 15, ''] for m in second.heard))
        # A new block starts without text, so the sign itself has to come first.
        kinds = [m['t'] for m in second.heard if m['t'] == 'sign' or [*cell, blocks.SIGN] in m.get('cells', ())]
        self.assertEqual(kinds, ['blocks', 'sign'])

    def test_what_is_not_allowed(self):
        first, second, (x, y, z) = self.pair()
        model = self.server.model
        far, bedrock = (x + 40, y, z), (x, 0, z)
        for cell, value in ((far, blocks.STONE), ((x, y, z), blocks.NETHER_PORTAL), ((x, y, z), 250),
                            ((x, y, z), blocks.TORCH | 9 << 8)):
            first.cells.pop(cell, None)
            first.client.send('edit', cells=[list(cell) + [value]])
            self.until(lambda: cell in first.cells)
            self.assertEqual(first.cells[cell], blocks.AIR)
        self.server.model.load_chunk((x >> 4, z >> 4))
        first.go((x + 0.0, 3.0, z + 0.0))
        first.put(bedrock, blocks.AIR)
        self.until(lambda: first.cells.get(bedrock) == blocks.BEDROCK)
        first.go((x + 0.0, 113.0, z + 3.0))
        # Nobody can be walled in.
        first.put((x, 113, z + 3), blocks.STONE)
        self.until(lambda: first.cells.get((x, 113, z + 3)) == blocks.AIR)
        # A chest breaks only when it is empty.
        chest = (x, y, z)
        first.put(chest, blocks.CHEST)
        self.until(lambda: second.cells.get(chest, 0) & 255 == blocks.CHEST)
        model.chests[chest] = [items.make_stack(items.DIAMOND_SWORD)] + [None] * 26
        first.cells.clear()
        first.put(chest, blocks.AIR)
        self.until(lambda: first.cells.get(chest, 0) & 255 == blocks.CHEST)
        self.assertEqual(model.chests[chest][0]['id'], items.DIAMOND_SWORD)
        model.chests[chest] = [None] * 27
        first.put(chest, blocks.AIR)
        self.until(lambda: second.cells.get(chest) == blocks.AIR)

    def test_who_may_come_in(self):
        self.join('Ana')
        self.assertEqual(self.join('Beto', password='otra').client.error, 'Wrong password')
        self.assertIn('already playing', self.join('ANA').client.error)
        self.assertIn('up to 16', self.join('no vale').client.error)
        self.server.max_players = 1
        self.assertEqual(self.join('Beto').client.error, 'The server is full')

    def test_a_ping(self):
        self.join('Ana')
        ping, nobody, wrong = [Ping(address) for address in ('127.0.0.1:%d' % self.server.port, '127.0.0.1:1', '')]
        self.until(lambda: ping.done and nobody.done and wrong.done)
        self.assertEqual((ping.error, ping.name, ping.players, ping.most), (None, 'test', 1, protocol.MAX_PLAYERS))
        self.assertTrue(nobody.error and wrong.error)
        # Asking doesn't count as coming in.
        self.until(lambda: len(self.server.players) == 1)

    def test_a_game_in_the_network(self):
        self.stop()
        games = LanGames()
        self.addCleanup(games.sock.close)
        # Whatever else is said there is ignored.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as other:
            for data in (b'', b'nonsense', protocol.pack('lan', name='x', port='25600', id='x'), protocol.pack('lan')):
                other.sendto(data, ('127.0.0.1', protocol.LAN_PORT))
        self.start(owner_name='Ana', lan=True)

        def found():
            games.listen()
            return [game for game in games.games() if game['address'].endswith(':%d' % self.server.port)]

        self.until(found)
        self.assertEqual([game['name'] for game in found()], ['Ana - test'])
        self.assertFalse([game for game in games.games() if game['name'] == 'x'])

    def test_the_owner_of_a_survival_world(self):
        """They build in creative with others, and find their own things when they play alone again."""
        self.stop()
        mine = {'mode': 'survival', 'position': [1, 70, 3], 'inventory': [items.make_stack(items.DIAMOND_SWORD)]}
        here = dict.fromkeys(('deltas', 'furnaces', 'stands', 'signs', 'chests'), {})
        storage.save_world('test', 'Mundo', 5, mine, {'overworld': dict(here, generator=9)})
        self.start(owner_name='Ana')
        owner = self.join('Ana')
        self.assertEqual(owner.client.welcome['you']['position'], [1, 70, 3])
        owner.go((5.0, 120.0, 5.0))
        owner.client.send('state', inventory=[items.make_stack(blocks.GLASS)], armor=[None] * 4)
        self.until(lambda: self.server.joined[0].position[1] == 120 and
                   self.server.joined[0].kept['inventory'][0]['id'] == blocks.GLASS)
        self.stop()
        saved = storage.load_world('test')
        self.assertEqual({key: saved['player'][key] for key in mine}, mine)
        self.assertEqual(saved['players']['Ana']['position'], [5, 120, 5])

    def test_bad_messages(self):
        good = self.join('Ana')

        def answer(data, hello=False):
            sock = socket.create_connection(('127.0.0.1', self.server.port), 5)
            sock.settimeout(5)
            if hello:
                conn = protocol.Connection(sock, protocol.FROM_SERVER)
                challenge = []
                while not challenge:
                    challenge = conn.receive()
                    time.sleep(0.01)
                sock.settimeout(5)
                data = protocol.pack('hello', protocol=protocol.PROTOCOL, name='Malo',
                                     proof=protocol.proof(SECRET, challenge[0]['nonce'])) + data
            try:
                sock.sendall(data)
                while sock.recv(65536):
                    pass
            except ConnectionError:
                pass
            sock.close()

        answer(b'GET / HTTP/1.1\r\n\r\n')
        answer(protocol.HEADER.pack(1 << 31, 0))
        answer(protocol.HEADER.pack(4, 0) + b'nope')
        answer(protocol.HEADER.pack(5, 7) + b'hello')
        bomb = zlib.compress(b' ' * (50 << 20))
        answer(protocol.HEADER.pack(len(bomb), 1) + bomb)
        deep = b'[' * 60000
        answer(protocol.HEADER.pack(len(deep), 0) + deep)
        for bad in (dict(kind='move', p=[float('nan'), 0, 0], r=[0, 0], a=[None] * 4), dict(kind='what'),
                    dict(kind='move', p=[0, 80, 0], r=[0, 0], a=[None] * 4, h={'id': 99999}),
                    dict(kind='move', p=[0, 80, 0], r=[0, 0], a=[[], {}, 1, 2]), dict(kind='edit', cells=[[1, 2]]),
                    dict(kind='edit', cells=[[1, 2, 3, 'x']]), dict(kind='edit', cells=5), dict(kind='use'),
                    dict(kind='state', inventory=[{'id': 1}] * 99, armor=[None] * 4), dict(kind='hello')):
            answer(protocol.pack(**bad), hello=True)
        # Those who behave notice nothing.
        good.client.send('chat', text='sigo')
        self.until(lambda: ('Ana', 'sigo') in good.said)

    def test_everything_is_kept(self):
        self.stop()
        # A world played alone, with things that the server doesn't touch.
        sword = items.make_stack(items.DIAMOND_SWORD)
        here = {'generator': 9, 'kept': {}, 'deltas': {(1, 100, 1): blocks.CHEST}, 'furnaces': {}, 'stands': {},
                'signs': {}, 'chests': {(1, 100, 1): [sword] + [None] * 26},
                'mobs': {'all': [{'kind': 'cow'}], 'populated': [[0, 0]]}, 'carts': [{'kind': 'chest'}]}
        nether = {'generator': 3, 'kept': {}, 'deltas': {(2, 50, 2): blocks.OBSIDIAN}, 'furnaces': {}, 'stands': {},
                  'signs': {}, 'chests': {}, 'mobs': {'x': 1}}
        player = {'mode': 'survival', 'position': [1, 2, 3], 'inventory': [sword], 'time_of_day': 0.4}
        storage.save_world('test', 'Mundo', 5, player, {'overworld': here, 'nether': nether})
        before = storage.load_world('test')
        copy = Path(storage.SAVE_DIR) / 'test' / (storage.SAVE_FILE + '.bak')
        self.start()
        self.assertTrue(copy.exists())
        first, second, cell = self.pair()
        first.put(cell, blocks.OAK_PLANKS)
        first.client.send('state', inventory=[sword], armor=[None] * 4, selected_slot=3, flying=True)
        self.until(lambda: second.cells.get(cell) == blocks.OAK_PLANKS and self.server.joined[0].kept)
        self.stop()
        after = storage.load_world('test')
        for name in ('mobs', 'carts', 'chests', 'nether', 'name', 'seed', 'generator'):
            self.assertEqual(after.get(name), before.get(name), name)
        self.assertEqual(dict(after['player'], time_of_day=0), dict(before['player'], time_of_day=0))
        self.assertEqual(after['deltas'][cell], blocks.OAK_PLANKS)
        self.assertEqual(after['deltas'][(1, 100, 1)], blocks.CHEST)
        # And whoever comes back finds their things.
        self.start()
        you = self.join('ana').client.welcome['you']
        self.assertEqual((you['inventory'], you['selected_slot'], you['position'][1]), ([sword], 3, 113.0))


class ProgramTest(unittest.TestCase):
    def test_the_program(self):
        """The server runs without pyglet, and saves when the game that started it is gone."""
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'pyglet.py').write_text('raise ImportError("no window here")')
            env = dict(os.environ, PYTHONPATH=os.pathsep.join([folder, os.environ.get('PYTHONPATH', '')]))
            server = subprocess.Popen(
                [sys.executable, str(ROOT / 'main.py'), '--server', '--world', 'w', '--seed', '3', '--port', '0',
                 '--hosted'], cwd=folder, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            try:
                self.assertRegex(server.stdout.readline(), r'^READY \d+$')
                output, _ = server.communicate(timeout=20)
            finally:
                server.kill()
            self.assertEqual(server.returncode, 0, output)
            with gzip.open(Path(folder) / 'saves/w/world.json.gz', 'rt') as fh:
                self.assertEqual(json.load(fh)['seed'], 3)

    def test_the_game_that_started_it_crashes(self):
        """The world is saved even when nobody reads what the server says, with someone inside."""
        with tempfile.TemporaryDirectory() as folder:
            server = subprocess.Popen(
                [sys.executable, str(ROOT / 'main.py'), '--server', '--world', 'w', '--seed', '3', '--port', '0',
                 '--hosted', '--owner', 'Ana'], cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            try:
                port = int(server.stdout.readline().split()[1])
                client = Client('127.0.0.1', port, 'Ana')
                limit = time.monotonic() + 10
                while client.welcome is None and time.monotonic() < limit:
                    time.sleep(0.01)
                x, y, z = [int(c) for c in client.welcome['you']['position']]
                client.send('edit', cells=[[x + 2, y, z, blocks.GLASS]])
                while not any(m['t'] == 'blocks' for m in client.poll()) and time.monotonic() < limit:
                    time.sleep(0.01)
                server.stdout.close()
                server.stdin.close()
                server.wait(20)
                client.close()
            finally:
                server.kill()
            with gzip.open(Path(folder) / 'saves/w/world.json.gz', 'rt') as fh:
                saved = json.load(fh)
            self.assertIn([x + 2, y, z, blocks.GLASS], saved['deltas'])
            # Whoever opened the world goes on alone from where they were.
            self.assertEqual(saved['player']['position'], [x, y, z])

    def test_addresses(self):
        self.assertEqual(parse_address(' 10.0.0.2 '), ('10.0.0.2', protocol.PORT))
        self.assertEqual(parse_address('casa.local:99'), ('casa.local', 99))
        self.assertEqual(parse_address('[::1]:99'), ('::1', 99))
        self.assertEqual(parse_address('::1'), ('::1', protocol.PORT))
        for bad in ('', ':5', 'a:b', 'a:0', 'a:70000'):
            with self.assertRaises(ValueError):
                parse_address(bad)


if __name__ == '__main__':
    unittest.main()
