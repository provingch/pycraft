<p align="center">
  <img src="docs/logo.png" alt="PyCraft logo: the Python logo built out of blocks" width="220">
</p>

<h1 align="center">PyCraft</h1>

<p align="center">
  A Minecraft 1.0-style voxel game written in Python with pyglet and numpy.
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#controls">Controls</a> ·
  <a href="#minecraft-textures">Textures</a> ·
  <a href="#development">Development</a> ·
  <a href="CHANGELOG.md">Changelog</a>
</p>

## Features

- **World:** endless terrain from a seed, with caves, ravines, ores, lakes,
  trees and plants. Its biomes are plains, forests, birch forests, deserts,
  tundra, taiga, extreme hills, swamps, rivers, oceans and mushroom islands,
  each with its own grass color.
- **Building:** over 100 blocks, including doors, stairs, slabs, fences, glass
  panes and ladders that keep their orientation. Sand and gravel fall.
- **Water and lava:** they flow, carry you along and make rock where they meet.
  Move them with buckets.
- **Survival:** health, hunger, mining with the right tool, crafting, smelting,
  chests, and beds that skip the night.
- **Creative:** flight, instant mining and every block and item at hand.
- **Farming:** till the ground near water and grow wheat, pumpkins and melons.
  Saplings turn into trees.
- **Redstone:** wires, torches, repeaters, levers, buttons and pressure plates
  open doors, light TNT and move pistons, which push up to 12 blocks. Sticky ones pull one back.
- **Dispensers:** load them with arrows, snowballs, eggs, splash potions, buckets or
  anything else, and a redstone pulse throws one out.
- **Note blocks:** tune them with the right button and play them with a punch or
  redstone. The block below them picks the instrument.
- **Jukeboxes:** put in a music disc from a dungeon, or from a creeper that a
  skeleton shot. The tunes are made up by the game.
- **Bow:** hold the right button to draw it. Skeletons shoot back.
- **Experience:** levels from fighting, mining and smelting. If you die, go back for your things: they last five minutes.
- **Nether:** build a 4x5 obsidian frame (the corners are optional), light it with flint and steel and stand inside.
  Leave the zombie pigmen alone, and hit the fireballs of ghasts to send them back.
- **Fire:** flint and steel lights it, and TNT. Keep it away from wood; hit it or use water to put it out.
- **Enchanting:** put bookshelves around the table, two blocks away, to spend up to 30 levels.
- **Potions:** fill glass bottles with water and put them in a brewing stand with nether wart, and then another
  ingredient. Redstone makes them last, glowstone makes them stronger and gunpowder lets you throw them.
- **Rails:** they join into curves and slopes by themselves. Right click a minecart to get in,
  `W` pushes it and `Shift` gets you out. Powered rails need redstone to push it, and stop it without it.
- **Boats:** put one on water and right click it to get in; `W` takes it where you look. Crash it fast and it breaks.
- **Fishing:** cast the rod on water and right click again when the bobber dips.
- **Little things:** signs you can write on, cake to share, milk that takes away effects, a compass, a clock and a map that draws what you explore.
- **Buildings:** villages with villagers, abandoned mineshafts and dungeons,
  fortresses in the Nether and strongholds deep underground, all with chests to
  find. Eyes of ender show the way to the strongholds, and light the portal to
  the End that waits in each one.
- **The End:** an island floating in the void, its crystals on pillars of
  obsidian and the ender dragon. Beat it to go home and see the credits.
- **Armor:** four pieces of leather, gold, chainmail, iron or diamond. Right click
  puts them on.
- **Sound:** steps, digging, mobs, doors, explosions, water and more, and some
  quiet music now and then, all made by the game itself.
- **Animals:** cows, pigs, sheep and chickens give food, leather, feathers and
  wool, squids swim in deep water and mooshrooms live on mushroom islands.
  Snow golems, made of snow and a pumpkin, throw snowballs at monsters.
- **Wolves:** tame one with bones and it follows you, sits when told and fights
  for you. Hit a wild one and its pack comes for you.
- **Monsters:** zombies, skeletons, spiders and creepers appear wherever it is
  dark, and slimes hop around deep underground. Endermen move blocks around and
  leave you alone, unless you look them in the eyes. Their ender pearls teleport
  you where you throw them. Cave spiders guard the mineshafts, and their bite
  poisons.
- **Light:** sunlight and torches spread block by block, with a 20-minute day.
- **Weather:** rain, snow in cold places, and thunderstorms with lightning.
- **Saved worlds:** as many as you want, each with its own seed and mode.
- **A world to try everything:** type `pruebas` (or `test`) as the seed. You
  start on a flat square with chests holding every item, one of each block,
  redstone, a farm, animals, a dark room for monsters, rails, and lit portals
  to the Nether and the End.

Not there yet: trading with villagers and multiplayer.

## Quick start

You need Python 3 and a graphics driver with OpenGL 2.1 or later.

```bash
git clone https://github.com/provingch/pycraft.git
cd pycraft
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py
```

| Option | Effect |
|---|---|
| `--seed 5` | Skip the title screen and play the world with that seed |
| `--mode survival` | Skip the title screen and play in `survival` or `creative` |
| `--no-jar` | Use the bundled `texture.png` instead of Minecraft's textures |

## Minecraft textures

PyCraft doesn't include any Minecraft files. If you own the game, it reads the
textures, font and interface from your installed copy while it runs.

The first time you start it from a terminal, it lists the versions it finds and
asks which one to use. To choose another one later, edit `.pycraft_config.json`:

```json
{"minecraft_jar": "/path/to/version.jar"}
```

Without a jar, the game still works with simple textures, and many blocks look
alike.

## Controls

| Key | Action |
|---|---|
| `W` `A` `S` `D` | Move; walk into a ladder to climb it |
| `W` twice, or `Ctrl` | Sprint |
| `Space` | Jump, or swim up; hold it to keep jumping |
| `Shift` | Sneak: slower, but you never fall off a block |
| `Space` twice | Fly (creative only); then `Space` goes up and `Shift` down |
| Mouse | Look around |
| Left click | Break a block or attack; hold it to keep breaking |
| Right click | Place a block, till, sow, shear, use a bucket, get in a minecart or a boat, cast a fishing rod, eat cake, or use a door, lever, bed, chest, furnace or crafting table. Hold it to keep placing, to eat or to draw a bow |
| `Shift` + right click | Place a block against one that could be used |
| Middle click | Pick the block you look at |
| `1`-`9`, mouse wheel | Choose a hotbar slot |
| `Q`, `Ctrl` + `Q` | Throw one item, or the whole stack |
| `E` | Inventory |
| `Esc` | Pause menu; also saves the world |
| `F1` | Hide the interface |
| `F2` | Take a screenshot, saved in `screenshots/` |
| `F3` | Debug information |
| `F5` | View from behind, from the front, or from the eyes |
| `F11` | Full screen |

In the inventory, `Shift` + click sends a stack to the other side, `1`-`9` swap
it with a hotbar slot, `Q` throws it, and so does clicking outside.

## Development

### Project layout

```text
main.py            Entry point
pycraft/
  config.py        Constants (speeds, physics, render distances)
  blocks.py        Block registry (IDs, names, textures, properties)
  geometry.py      Cube vertices and texture coordinates
  utils.py         Normalize, sectorize, nearby sectors
  terrain.py       Deterministic height/noise generation
  generator.py     Chunk contents: terrain, ores, caves, trees and plants
  chunks.py        Compact block and light storage
  shapes.py        Geometry of each block: faces, collisions, aiming
  physics.py       Movement and collisions of the player and mobs
  placement.py     Where blocks can go and which way they face
  model.py         Loads chunks around the player and applies edits
  mesher.py        Turns chunk sections into visible faces
  meshes.py        Section meshes on the GPU and camera culling
  renderer.py      OpenGL setup and 3D drawing
  assets.py        Block atlas built from the Minecraft jar
  gui.py           2D drawing: font, sprites, buttons and item icons
  fluids.py        Flowing water and lava
  farming.py       Crops, trees and grass that grow
  redstone.py      Wires, switches, torches and repeaters
  music.py         Note blocks, jukeboxes and the music of the game
  dispensers.py    What dispensers throw out
  particles.py     Notes, flames, smoke, drops, crumbs and other small sprites
  mobs.py          Animals and monsters: spawning, movement, drops
  arrows.py        Arrows in the air and stuck in blocks
  experience.py    Levels and experience orbs
  enchanting.py    Enchantments and what the table offers
  potions.py       Potions, how they are brewed and their effects
  splashes.py      Splash potions in the air
  throwables.py    Snowballs and eggs in the air
  structures.py    Where buildings go, dungeons and Nether fortresses, and their loot
  strongholds.py   Strongholds and the portal to the End
  end.py           The End: its island and pillars, and the portal home
  testworld.py     The world to try everything
  blueprint.py     Buildings as boxes of blocks, drawn chunk by chunk
  mineshafts.py    Abandoned mineshafts
  villages.py      Villages
  spawners.py      Cages that bring monsters
  rails.py         Rail shapes and how they join
  pistons.py       Pistons and the blocks they move
  minecarts.py     Minecarts and how they roll
  boats.py         Boats on water
  fishing.py       The fishing rod and its bobber
  leaves.py        Leaves that decay without their tree
  maps.py          Maps and what they draw
  weather.py       Rain, snow and lightning
  lakes.py         Ponds of water and pools of lava
  fire.py          How fire spreads and burns
  fireballs.py     Fireballs of ghasts and blazes
  nether.py        Terrain of the Nether
  portals.py       Nether portals and the trips through them
  sounds.py        Makes every sound from noise and tones, and plays them
  explosion.py     Blocks broken and damage done by explosions
  models.py        Shape and textures of each mob
  entities.py      Dropped items, falling blocks and the player's hand
  hud.py           Crosshair, hotbar, health and hunger
  inventory_ui.py  Inventory, crafting, furnace, chest and creative screens
  menu.py          Title, world, options and pause screens
  items.py         Items and tools
  recipes.py       Crafting, smelting and fuel tables
  lighting.py      Sunlight and block light propagation
  shader.py        World shader (light, day/night, fog)
  sky.py           Daylight, sky colors, sun, moon and stars
  storage.py       Saved worlds
  window.py        Input, movement and game loop
docs/logo.png      Project logo
docs/pruebas-manuales.md  Checklist to try the game by hand
texture.png        Fallback texture atlas (4x4 layout)
```

### Adding a block

Each cell of the world stores a block ID (up to 255) and one byte of state. To
add a block:

1. Name its texture at the end of `EXTRA_TEXTURES` in `pycraft/assets.py`. The
   name is the one of the file inside the jar:

   ```python
   EXTRA_TEXTURES['calcite'] = ([], None)  # older file names, tint
   ```

2. Define it in `pycraft/blocks.py`, next to the other blocks:

   ```python
   MARBLE = 192
   _def(MARBLE, "Marble", (slot("calcite"),) * 3, hardness=1.5)  # top, bottom, side
   ```

It then shows up in the creative inventory. Recipes go in `pycraft/recipes.py`.

## Credits

PyCraft is a fan project, not affiliated with Mojang, Microsoft or the Python
Software Foundation. Minecraft is a trademark of Mojang, and the Python logo is
a trademark of the Python Software Foundation.
