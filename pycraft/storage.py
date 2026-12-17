"""Simple world/player save-load for PyCraft."""

import gzip
import json
import os
from pathlib import Path

from .config import SAVE_DIR


SAVE_VERSION = 1


def _world_dir(seed):
    return Path(SAVE_DIR) / str(seed)


def save_world(seed, model, player_state):
    """Save world deltas and player state to disk."""
    path = _world_dir(seed)
    path.mkdir(parents=True, exist_ok=True)
    furnaces = []
    for pos, state in getattr(model, 'furnaces', {}).items():
        furnaces.append({
            "pos": [pos[0], pos[1], pos[2]],
            "state": state,
        })
    data = {
        "version": SAVE_VERSION,
        "seed": int(seed),
        "player": player_state,
        "deltas": [
            [pos[0], pos[1], pos[2], block_id]
            for pos, block_id in model.deltas.items()
        ],
        "furnaces": furnaces,
    }
    tmp = path / "world.json.gz.tmp"
    target = path / "world.json.gz"
    with gzip.open(tmp, "wt", encoding="utf-8") as fh:
        json.dump(data, fh)
    os.replace(tmp, target)
    return target


def load_world(seed):
    """Load saved world data. Returns dict or None."""
    target = _world_dir(seed) / "world.json.gz"
    if not target.exists():
        return None
    try:
        with gzip.open(target, "rt", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    deltas = {}
    for item in data.get("deltas", []):
        if isinstance(item, list) and len(item) == 4:
            x, y, z, block_id = item
            deltas[(int(x), int(y), int(z))] = int(block_id)
    data["deltas"] = deltas
    furnaces = {}
    for item in data.get("furnaces", []):
        pos = item.get("pos")
        state = item.get("state")
        if isinstance(pos, list) and len(pos) == 3 and isinstance(state, dict):
            furnaces[(int(pos[0]), int(pos[1]), int(pos[2]))] = state
    data["furnaces"] = furnaces
    return data
