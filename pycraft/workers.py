"""Other processes that make land and meshes, so that the one that draws doesn't stop for them.

Python does one thing at a time in each process, and a new chunk takes longer than a frame.
"""

import multiprocessing
import os
import signal
import threading
from concurrent.futures import ProcessPoolExecutor
from types import SimpleNamespace

from . import structures, terrain
from .mesher import AROUND, Mesher

# As many as leave room for the game and the rest of the computer.
PROCESSES = max(1, min(4, (os.cpu_count() or 1) // 2))

# The world of this process, once prepared.
_model = None


def _prepare(seed, generator, dimension, kept):
    global _model
    from .model import Model

    # Ctrl+C is for the game, which ends these. If it crashes, they must not stay.
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    threading.Thread(target=_end_with, args=(multiprocessing.parent_process(),), daemon=True).start()
    if hasattr(os, 'nice'):
        os.nice(5)
    terrain.set_seed(seed)
    _model = Model(None, generator=generator, dimension=dimension, kept=kept)


def _end_with(parent):
    parent.join()
    os._exit(0)


def _land(key, deltas):
    """Return the arrays of a chunk, as lit without its neighbors, who lives there and the changes it has."""
    _model.set_changes(key, deltas)
    _model.load_chunk(key)
    chunk = _model.world.chunks[key]
    _model.world.discard(key)
    return (chunk.block_array, chunk.heights, bytes(chunk.meta), chunk.biomes, chunk.sky_array, chunk.glow_array,
            structures.homes(_model, key), deltas)


class _Cells(object):
    """What ``Mesher`` reads of a ``BlockStore``, for only one chunk."""

    def __init__(self, arrays):
        self.arrays = arrays

    def padded(self, chunk, name, bottom, top, below, above):
        return self.arrays[name][bottom:top + 2]


def _mesh(x, z, arrays, biomes, fast):
    """Return the mesh of each section of a chunk and its passages, as ``MeshCache.store`` takes them."""
    inside = (slice(1, -1),) * 3
    chunk = SimpleNamespace(x=x, z=z, block_array=arrays['block_array'][inside],
                            meta_array=arrays['meta_array'][inside], biomes=biomes)
    mesher = Mesher(_Cells(arrays))
    mesher.set_fast(fast)
    return [mesher.build(chunk, section) + (mesher.passages(chunk, section),)
            for section in range(len(chunk.block_array) // 16)]


class Workers(object):
    # Chunks to ask for at once: enough to keep them busy between two steps of the game.
    at_once = PROCESSES * 4

    def __init__(self, model):
        # Not a copy of this process, which has the graphics card open.
        self._pool = ProcessPoolExecutor(PROCESSES, multiprocessing.get_context('spawn'), _prepare,
                                         (terrain.current_seed(), model.generator, model.dimension, model.kept))

    def land(self, key, deltas):
        return self._pool.submit(_land, key, deltas)

    def mesh(self, store, chunk, fast):
        top = len(chunk.block_array)
        arrays = {name: store.padded(chunk, name, 0, top, *around) for name, around in AROUND.items()}
        return self._pool.submit(_mesh, chunk.x, chunk.z, arrays, chunk.biomes, fast)

    def close(self):
        self._pool.shutdown(wait=False, cancel_futures=True)
