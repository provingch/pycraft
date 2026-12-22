"""Pistons: they push up to twelve blocks and, if sticky, pull one back."""

from . import blocks, physics, shapes
from .config import FACES, WORLD_HEIGHT
from .shapes import FACING, PUSHED

PISTONS = (blocks.PISTON, blocks.STICKY_PISTON)
MOST = 12
# Blocks that never move.
FIXED = frozenset((blocks.OBSIDIAN, blocks.BEDROCK, blocks.CHEST, blocks.FURNACE, blocks.DISPENSER, blocks.MOB_SPAWNER,
                   blocks.ENCHANTING_TABLE, blocks.BREWING_STAND, blocks.NETHER_PORTAL, blocks.PISTON_HEAD,
                   blocks.END_PORTAL_FRAME, blocks.END_PORTAL))


def _step(cell, by, times=1):
    return tuple(c + d * times for c, d in zip(cell, by))


def front(meta):
    return FACES[meta & FACING]


def _breaks(block_id):
    """Return whether a block is broken, instead of pushed, when something moves into it."""
    return not blocks.is_solid(block_id) or blocks.shape(block_id) in ('door', 'bed') or block_id == blocks.CACTUS


class Pistons(object):
    """Moves blocks for the pistons of a dimension. ``game`` is the window."""

    def __init__(self, game):
        self.game = game

    @property
    def world(self):
        return self.game.model.world

    def _is_free(self, cell):
        block_id = self.world.get(cell)
        return block_id is None or block_id in blocks.REPLACEABLE

    def _can_move(self, cell):
        block_id, meta = self.world.state(cell)
        if not 0 <= cell[1] < WORLD_HEIGHT or block_id in FIXED or not blocks.is_breakable(block_id):
            return False
        # A piston that is out stays.
        return not (block_id in PISTONS and meta & PUSHED)

    def _line(self, start, way):
        """Return the cells to push, and the cell beyond them; or None if they can't move."""
        line, cell = [], start
        while True:
            if not 0 <= cell[1] < WORLD_HEIGHT:
                return None
            if self._is_free(cell) or _breaks(self.world.get(cell)):
                return line, cell
            if len(line) == MOST or not self._can_move(cell):
                return None
            line.append(cell)
            cell = _step(cell, way)

    def push(self, cell):
        """Push out the piston in a cell. Return whether it moved."""
        block_id, meta = self.world.state(cell)
        way = front(meta)
        found = self._line(_step(cell, way), way)
        if found is None:
            return False
        line, end = found
        game, model = self.game, self.game.model
        if not self._is_free(end):
            game.remove_block(end, harvest=True)
        self._move(line, way)
        head = _step(cell, way)
        model.add_block(cell, block_id, meta | PUSHED)
        model.add_block(head, blocks.PISTON_HEAD, (meta & FACING) | (PUSHED if block_id == blocks.STICKY_PISTON else 0))
        self._shove([_step(c, way) for c in line] + [head], way)
        game.sounds.play('piston_out', cell)
        return True

    def pull(self, cell):
        """Take back the head of a piston, and with a sticky one the block in front of it."""
        block_id, meta = self.world.state(cell)
        way = front(meta)
        head = _step(cell, way)
        model = self.game.model
        if self.world.get(head) == blocks.PISTON_HEAD:
            model.remove_block(head)
        model.add_block(cell, block_id, meta & ~PUSHED)
        if block_id == blocks.STICKY_PISTON:
            beyond = _step(head, way)
            kind = self.world.get(beyond)
            if kind is not None and not _breaks(kind) and self._can_move(beyond) and self._is_free(head):
                self._move([beyond], tuple(-d for d in way))
        self.game.sounds.play('piston_in', cell)

    def _move(self, line, way):
        """Move some cells one step, dropping what hung from them."""
        game, model = self.game, self.game.model
        moving = set(line)
        for cell in line:
            for face in FACES:
                beside = _step(cell, face)
                if beside in moving:
                    continue
                held = shapes.support(*self.world.state(beside))
                if held is not None and _step(beside, held) == cell:
                    game.remove_block(beside, harvest=True)
        states = [(cell, self.world.state(cell)) for cell in line]
        for cell in line:
            model.remove_block(cell)
        for cell, (block_id, meta) in states:
            model.add_block(_step(cell, way), block_id, meta)

    def _shove(self, cells, way):
        """Push whatever stands where blocks moved to."""
        game = self.game
        boxes = [(_step(cell, (-0.5, -0.5, -0.5)), _step(cell, (0.5, 0.5, 0.5))) for cell in cells]

        def hit(low, high):
            return any(all(high[a] > b[0][a] and low[a] < b[1][a] for a in range(3)) for b in boxes)

        if game.riding is None and hit(*game.body()):
            game.position = _step(game.position, way)
        for mob in game.mobs.all:
            if hit(*game.mobs.body(mob)):
                mob['pos'] = list(_step(mob['pos'], way))
        for item in game.dropped_items:
            if hit(*physics.body(item['pos'], 0.12, 0.0, 0.25)):
                item['pos'] = list(_step(item['pos'], way))
        for cart in game.minecarts.all:
            if hit(*physics.body(cart['pos'], 0.49, 0.0, 0.7)):
                cart['pos'] = list(_step(cart['pos'], way))
