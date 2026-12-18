"""Dispensers: what they throw out of their front when power reaches them."""

import math
import random

from . import blocks, items, potions, shapes

# The state of a dispenser is where its front faces, as for furnaces, and
# whether it is powered, so that it acts once per pulse.
FACING, POWERED = 3, 4
ARROW_SPEED, THROW_SPEED, DROP_SPEED = 22.0, 22.0, 6.0
# A dispensed arrow, egg or snowball is a bit off where the front points.
SPREAD = 0.03
# Who shoots what comes out of a dispenser.
SHOOTER = {'kind': 'dispenser'}


def front(meta):
    """Return the step from a dispenser to the cell in front of it."""
    return shapes.offset((meta & FACING) + 2)


def power(game, cell, powered):
    """Dispense once when power reaches a dispenser."""
    meta = game.model.world.state(cell)[1]
    if powered != bool(meta & POWERED):
        game.model.set_meta(cell, meta ^ POWERED)
        if powered:
            dispense(game, cell)


def dispense(game, cell):
    """Throw out one thing from a random slot of a dispenser. Return whether there was one."""
    meta = game.model.world.state(cell)[1]
    slots = game.model.get_chest(cell)
    full = [i for i, stack in enumerate(slots) if stack]
    if not full:
        game.sounds.play('click', cell, pitch=1.2)
        return False
    index = random.choice(full)
    stack = slots[index]
    dx, _, dz = front(meta)
    x, y, z = cell
    mouth = x + dx * 0.6, y, z + dz * 0.6
    ahead = (x + dx, y, z + dz)
    item_id = stack['id']
    used = True
    if item_id == items.ARROW:
        game.arrows.shoot(mouth, (dx, 0.1, dz), ARROW_SPEED, SHOOTER, spread=SPREAD, kept=True)
    elif item_id in (items.SNOWBALL, items.EGG):
        game.throwables.throw(mouth, [(c + random.gauss(0, SPREAD)) * THROW_SPEED for c in (dx, 0.1, dz)], item_id,
                              SHOOTER)
        game.sounds.play('throw', cell)
    elif potions.of(stack) is not None and potions.of(stack).splash:
        game.splashes.throw(mouth, (math.degrees(math.atan2(dz, dx)) + 90.0, 0.0), item_id)
        game.sounds.play('throw', cell)
    elif item_id in items.BUCKETS and game.model.world.get(ahead) is None:
        game.model.add_block(ahead, items.BUCKETS[item_id])
        slots[index] = items.make_stack(items.BUCKET)
        used = False
    elif item_id == items.BUCKET and game.model.world.state(ahead) in ((blocks.WATER, 0), (blocks.LAVA, 0)):
        full_bucket = items.WATER_BUCKET if game.model.world.get(ahead) == blocks.WATER else items.LAVA_BUCKET
        game.model.remove_block(ahead)
        if stack['count'] == 1:
            slots[index] = items.make_stack(full_bucket)
            used = False
        else:
            # The full bucket goes out, as the others could not hold it.
            game.drop_stack(mouth, items.make_stack(full_bucket))
    else:
        one = dict(stack, count=1)
        game.drop_stack(mouth, one)
        game.dropped_items[-1]['velocity'] = [dx * DROP_SPEED + random.gauss(0, 0.5), 1.0,
                                              dz * DROP_SPEED + random.gauss(0, 0.5)]
        game.sounds.play('click', cell)
    if used:
        stack['count'] -= 1
        if stack['count'] <= 0:
            slots[index] = None
    for _ in range(4):
        game.particles.add('smoke', [m + random.uniform(-0.15, 0.15) for m in mouth],
                           (dx * random.uniform(0.2, 1.0), 0.1, dz * random.uniform(0.2, 1.0)), size=0.07,
                           seconds=random.uniform(0.5, 1.0))
    return True
