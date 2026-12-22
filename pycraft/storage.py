"""Simple world/player save-load for PyCraft."""

import gzip
import json
import os
import random
import re
import shutil
import zlib
from pathlib import Path

from .config import CHEST_SLOTS, DISPENSER_SLOTS, END, MODE_CREATIVE, NETHER, OVERWORLD, SAVE_DIR


SAVE_VERSION = 1
SAVE_FILE = 'world.json.gz'
ICON_FILE = 'icon.png'


def _world_dir(world_id):
    return Path(SAVE_DIR) / str(world_id)


def parse_seed(text):
    """Turn the seed field into an integer: a number, hashed text, or random."""
    text = text.strip()
    if not text:
        return random.randrange(1, 2 ** 31)
    try:
        return int(text)
    except ValueError:
        return zlib.crc32(text.encode('utf-8'))


def new_world_id(name):
    """Return an unused folder name for a new world."""
    base = re.sub(r'[^A-Za-z0-9_-]+', '_', name).strip('_') or 'World'
    world_id, n = base, 1
    while _world_dir(world_id).exists():
        n += 1
        world_id = '%s-%d' % (base, n)
    return world_id


def list_worlds():
    """Return id, name, seed, mode and date of every save, newest first."""
    worlds = []
    for path in Path(SAVE_DIR).glob('*/' + SAVE_FILE):
        data = _read(path)
        if data is None:
            continue
        world_id = path.parent.name
        worlds.append({
            'id': world_id,
            'name': str(data.get('name') or 'World %s' % world_id),
            'seed': data.get('seed', 0),
            'mode': (data.get('player') or {}).get('mode') or MODE_CREATIVE,
            'modified': path.stat().st_mtime,
            'icon': path.with_name(ICON_FILE),
        })
    return sorted(worlds, key=lambda world: world['modified'], reverse=True)


def icon_path(world_id):
    """Return where the picture of a world goes."""
    return _world_dir(world_id) / ICON_FILE


def back_up(world_id):
    """Keep a copy of a save, if there is one."""
    path = _world_dir(world_id) / SAVE_FILE
    if path.exists():
        shutil.copy2(path, path.with_name(SAVE_FILE + '.bak'))


def delete_world(world_id):
    """Delete a save file and its folder if nothing else is in it."""
    path = _world_dir(world_id)
    for name in (SAVE_FILE, SAVE_FILE + '.bak', ICON_FILE):
        (path / name).unlink(missing_ok=True)
    try:
        path.rmdir()
    except OSError:
        pass


def _read(path):
    try:
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return None
    return data if isinstance(data, dict) else None


# What is kept of each dimension just as it is.
_PLAIN = ('generator', 'kept', 'mobs', 'carts', 'boats', 'fluids', 'redstone', 'tnt', 'items', 'orbs', 'dragon')


def _pack(world):
    """Turn the state of a dimension into something that JSON can hold."""
    return dict(
        {key: world[key] for key in _PLAIN if key in world},
        deltas=[
            # The state is only written when it matters.
            [pos[0], pos[1], pos[2], value & 255] + ([value >> 8] if value >> 8 else [])
            for pos, value in world['deltas'].items()
        ],
        furnaces=[{"pos": list(pos), "state": state} for pos, state in world['furnaces'].items()],
        stands=[{"pos": list(pos), "state": state} for pos, state in world['stands'].items()],
        signs=[{"pos": list(pos), "lines": lines} for pos, lines in world.get('signs', {}).items() if any(lines)],
        chests=[{"pos": list(pos), "slots": slots} for pos, slots in world['chests'].items() if any(slots)])


def save_world(world_id, name, seed, player_state, dimensions, players=None):
    """Save the player and the state of each dimension to disk.

    ``players`` are the ones who came to play in this world: name -> state.
    """
    path = _world_dir(world_id)
    path.mkdir(parents=True, exist_ok=True)
    data = {
        "version": SAVE_VERSION,
        "name": name,
        "seed": int(seed),
        "player": player_state,
    }
    if players:
        data["players"] = players
    # The open world goes at the top level, as when there was nothing else.
    data.update(_pack(dimensions[OVERWORLD]))
    data.update((key, _pack(world)) for key, world in dimensions.items() if key != OVERWORLD)
    tmp = path / (SAVE_FILE + '.tmp')
    target = path / SAVE_FILE
    with gzip.open(tmp, "wt", encoding="utf-8") as fh:
        json.dump(data, fh)
    os.replace(tmp, target)
    return target


def load_world(world_id):
    """Load saved world data. Returns dict or None if there is no save."""
    target = _world_dir(world_id) / SAVE_FILE
    if not target.exists():
        return None
    data = _read(target)
    if data is None:
        # Never start a fresh world over a damaged save.
        raise ValueError('%s is damaged' % target)
    for other in (NETHER, END):
        if isinstance(data.get(other), dict):
            _unpack(data[other])
    return _unpack(data)


def _unpack(data):
    """Undo ``_pack``, also for old saves where some things are missing."""
    deltas = {}
    for item in data.get("deltas", []):
        if isinstance(item, list) and len(item) in (4, 5):
            x, y, z, block_id = [int(v) for v in item[:4]]
            deltas[(x, y, z)] = block_id | (int(item[4]) << 8 if len(item) == 5 else 0)
    data["deltas"] = deltas
    furnaces = {}
    for item in data.get("furnaces", []):
        pos = item.get("pos")
        state = item.get("state")
        if isinstance(pos, list) and len(pos) == 3 and isinstance(state, dict):
            furnaces[(int(pos[0]), int(pos[1]), int(pos[2]))] = state
    data["furnaces"] = furnaces
    data["stands"] = {tuple(int(v) for v in item["pos"]): item["state"] for item in data.get("stands", [])}
    data["signs"] = {tuple(int(v) for v in item["pos"]): [str(line) for line in item["lines"]][:4]
                     for item in data.get("signs", [])}
    chests = {}
    for item in data.get("chests", []):
        slots = [stack if isinstance(stack, dict) and "id" in stack else None for stack in item["slots"]]
        # Dispensers have fewer slots than chests.
        size = DISPENSER_SLOTS if len(slots) == DISPENSER_SLOTS else CHEST_SLOTS
        chests[tuple(int(v) for v in item["pos"])] = (slots + [None] * size)[:size]
    data["chests"] = chests
    return data
