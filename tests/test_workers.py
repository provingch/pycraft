"""Land and meshes made by other processes: python -m unittest tests/test_workers.py"""

import os
import signal
import subprocess
import sys
import time
import unittest

import numpy as np

from pycraft import blocks, terrain
from pycraft.config import END, NETHER, OVERWORLD
from pycraft.model import Model

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Meshes(dict):
    """What the model needs of ``MeshCache``, without a graphics card."""

    def chunks(self):
        return {key[:2] for key in self}

    def add_chunk(self, key):
        pass

    def remove_chunk(self, key):
        for section in range(8):
            self.pop(key + (section,), None)

    def store(self, key, solid, water, joined):
        self[key] = solid + (water, joined)

    def clear(self):
        dict.clear(self)


def make(helped, **rules):
    model = Model(None, **rules)
    model.meshes = Meshes()
    model._workers = None if helped else False
    return model


class WorkersTest(unittest.TestCase):
    def setUp(self):
        terrain.set_seed(5)

    def same(self, one, other, land=True):
        if land:
            for key in one.world.chunks.keys() & other.world.chunks.keys():
                a, b = one.world.chunks[key], other.world.chunks[key]
                for name in ('blocks', 'meta', 'heights'):
                    self.assertEqual(getattr(a, name), getattr(b, name), (key, name))
                self.assertTrue((a.biomes == b.biomes).all())
        self.assertEqual(one.meshes.keys(), other.meshes.keys())
        for key, parts in one.meshes.items():
            for a, b in zip(parts, other.meshes[key]):
                self.assertTrue(a is None and b is None or np.array_equal(a, b), key)

    def test_the_same_land_and_meshes(self):
        """With light and all, in each world, with changes of the player and with the rules of older worlds."""
        old = {version: {(x, z) for x in range(-3, 0) for z in range(-3, 4)} for version in range(2, 10)}
        changes = {(3, 70, 3): blocks.GLOWSTONE, (17, 75, 2): blocks.STONE, (8, 90, 8): blocks.TORCH}
        for rules in ({}, {'kept': old, 'deltas': changes}, {'dimension': NETHER}, {'dimension': END}):
            with self.subTest(rules.get('dimension', OVERWORLD), old='kept' in rules):
                models = [make(helped, **rules) for helped in (True, False)]
                self.addCleanup(models[0].close)
                for model in models:
                    self.assertTrue(model.load_around((0, 0, 0), 1))
                self.assertTrue(models[0]._workers)
                self.same(*models)

    def test_a_change_on_the_way_is_kept(self):
        model, alone = make(True), make(False)
        self.addCleanup(model.close)
        changed = {}
        while not model.load_around((0, 0, 0), 2, 0.001):
            # One for each chunk, from a server while its land comes and from the player while its mesh does.
            for change, extra, jobs in ((model.receive, (), model._landing), (model.flow, (0,), model._building)):
                for key in jobs:
                    if key not in changed.setdefault(change.__name__, set()):
                        changed[change.__name__].add(key)
                        y = 100 if extra else 90
                        change((key[0] * 16 + 15, y, key[1] * 16 + 8), blocks.GLOWSTONE, *extra)
                        break
            time.sleep(0.002)
        self.assertGreater(min(map(len, changed.values())), 3)
        self.assertEqual(len(changed), 2)
        while model._urgent or model._dirty:
            model.update_meshes(1)
        alone.deltas = dict(model.deltas)
        for key, changes in model._chunk_deltas.items():
            alone._chunk_deltas[key] = dict(changes)
        alone.load_around((0, 0, 0), 2)
        self.same(model, alone)

    def test_it_goes_on_without_them(self):
        model, alone = make(True), make(False)
        model.load_around((0, 0, 0), 1, 0.001)
        for process in list(model._workers._pool._processes.values()):
            process.kill()
        self.assertTrue(model.load_around((0, 0, 0), 1))
        self.assertIs(model._workers, False)
        alone.load_around((0, 0, 0), 1)
        self.same(model, alone)

    @unittest.skipUnless(hasattr(signal, 'SIGKILL'), 'needs a system where a process can be killed')
    def test_they_end_if_the_game_crashes(self):
        code = ('import sys, time; sys.path.insert(0, %r)\n'
                'from pycraft.workers import Workers; from pycraft.model import Model\n'
                'w = Workers(Model(None)); w.land((0, 0), {}).result()\n'
                'print(*w._pool._processes, flush=True); time.sleep(60)' % HERE)
        game = subprocess.Popen([sys.executable, '-c', code], stdout=subprocess.PIPE, text=True)
        helpers = [int(pid) for pid in game.stdout.readline().split()]
        self.assertTrue(helpers)
        game.kill()
        game.wait()
        game.stdout.close()
        end = time.time() + 10
        while helpers and time.time() < end:
            helpers = [pid for pid in helpers if _runs(pid)]
            time.sleep(0.05)
        self.assertEqual(helpers, [])


def _runs(pid):
    try:
        with open('/proc/%d/stat' % pid) as state:
            return state.read().rpartition(')')[2].split()[0] != 'Z'
    except OSError:
        if os.path.isdir('/proc'):
            return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


if __name__ == '__main__':
    unittest.main()
