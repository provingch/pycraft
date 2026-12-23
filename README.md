<p align="center">
  <img src="docs/logo.png" alt="PyCraft logo: the Python logo built out of blocks" width="260">
</p>

<p align="center">
  <b>Minecraft 1.0, rewritten from scratch in Python.</b><br>
  Endless worlds, the Nether, the End and its dragon, on pyglet and numpy.
</p>

<p align="center">
  <sub>Version 1.0.0 · <a href="CHANGELOG.md">What's in it</a></sub>
</p>

<p align="center">
  <a href="#play-it"><b>Play it</b></a> ·
  <a href="#multiplayer"><b>Play with others</b></a> ·
  <a href="#controls"><b>Controls</b></a> ·
  <a href="#minecraft-folder"><b>Minecraft folder</b></a> ·
  <a href="#development"><b>Development</b></a> ·
  <a href="CHANGELOG.md"><b>Changelog</b></a> ·
  <a href="docs/pruebas-manuales.md"><b>Checklist</b></a>
</p>

<p align="center">
  <img src="docs/images/landscape.jpg" alt="Hills, forests, lakes and swamps seen from above" width="100%">
</p>

<p align="center">
  <img src="docs/images/village.jpg" alt="A village with a church, farms and houses along its streets, by a river" width="49%">
  <img src="docs/images/third-person.jpg" alt="The player in diamond armor, seen from the front" width="49%">
</p>

<p align="center">
  <img src="docs/images/nether.jpg" alt="The wall of a Nether fortress, by lava, fire and glowstone" width="49%">
  <img src="docs/images/end.jpg" alt="The ender dragon over the pillars and crystals of the End" width="49%">
</p>

<p align="center">
  <sub>Type <code>pruebas</code> as the seed for a world with every block, item and machine ready to try.</sub>
</p>

<h2 align="center">What you get</h2>

<h3>The world</h3>

- **Terrain:** endless land from a seed, with caves, ravines, ores, lakes, trees and plants.
- **Biomes:** plains, forests, birch forests, deserts, tundra, taiga, extreme hills, swamps, rivers, oceans and
  mushroom islands, each with its own grass color.
- **Buildings:** villages with villagers, abandoned mineshafts, dungeons, fortresses in the Nether and strongholds
  deep underground, all with chests to find.
- **Light and weather:** sunlight and torches spread block by block, with a 20-minute day; rain, snow in cold
  places and thunderstorms with lightning.
- **Water and lava:** they flow, carry you along and make rock where they meet. Move them with buckets.

<h3>Playing</h3>

- **Survival:** health, hunger, mining with the right tool, crafting, smelting, chests, and beds that skip the
  night. If you die, go back for your things: they last five minutes.
- **Creative:** flight, instant mining and every block and item at hand.
- **Building:** over 100 blocks, including doors, stairs, slabs, fences, glass panes and ladders that keep their
  orientation. Sand and gravel fall.
- **Farming:** till the ground near water and grow wheat, pumpkins and melons. Saplings turn into trees.
- **Fighting:** swords, a bow you draw by holding the right button, and four pieces of armor in leather, gold,
  chainmail, iron or diamond.
- **Experience, enchanting and potions:** levels from fighting, mining and smelting; an enchanting table among
  bookshelves spends up to 30 of them; a brewing stand turns nether wart and other ingredients into potions,
  some to throw.
- **Third person:** `F5` shows you from behind or from the front, wearing your armor and holding what you hold.
- **Little things:** fishing, boats, signs, cake, milk, a compass, a clock and maps that draw what you explore.

<h3>Machines</h3>

- **Redstone:** wires, torches, repeaters, levers, buttons and pressure plates open doors and light TNT.
- **Pistons:** push up to 12 blocks; sticky ones pull one back.
- **Dispensers:** a redstone pulse throws out arrows, snowballs, eggs, splash potions, buckets or anything else.
- **Music:** note blocks you tune and play, and jukeboxes for the discs found in dungeons or dropped by creepers.
- **Rails:** they join into curves and slopes by themselves. Powered rails push minecarts along.

<h3>Creatures</h3>

- **Animals:** cows, pigs, sheep and chickens; squids in deep water and mooshrooms on mushroom islands.
- **Friends:** tame wolves with bones and they fight for you; build snow golems to throw snowballs at monsters.
- **Monsters:** zombies, skeletons, spiders and creepers in the dark, slimes deep underground, cave spiders in
  mineshafts and silverfish in strongholds. Endermen move blocks around, unless you look them in the eyes.
- **The Nether:** light a frame of obsidian to reach it. Ghasts, zombie pigmen, magma cubes and blazes live there.
- **The End:** eyes of ender lead to the portal in a stronghold. Beyond it, an island floats in the void, with
  crystals on pillars of obsidian and the ender dragon. Beat it to go home and see the credits.

<p align="center">
  <img src="docs/images/test-world.jpg" alt="The test world: chests with every item, a museum of blocks, farms, pens, redstone and portals" width="100%">
  <br><sub>The world of the seed <code>pruebas</code>.</sub>
</p>

<h3>Sound and saves</h3>

- **Sound:** the sounds and music of Minecraft, from your copy of it: steps, digging, mobs, doors, explosions,
  note blocks, music discs, and quiet music now and then that fits where you are.
- **Saved worlds:** as many as you want, each with its own seed and mode.

<h3>With others</h3>

- **Build together:** open your world to others, or run a server without a window, and see each other move, build
  and chat. It is a first version, in creative and without mobs: see [Play with others](#multiplayer).

<h2 align="center">What you need</h2>

- **Python 3** and a graphics driver with **OpenGL 2.1** or later.
- **Minecraft**, installed: PyCraft reads its textures, sounds and music from your copy. See
  [Your Minecraft folder](#minecraft-folder).

<a name="play-it"></a>
<h2 align="center">Play it</h2>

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
| `--minecraft /path/to/folder` | The Minecraft folder to read from; it is remembered |
| `--version 26.3` | The version of Minecraft in that folder; the newest one if not given |

<a name="minecraft-folder"></a>
<h2 align="center">Your Minecraft folder</h2>

PyCraft doesn't include any Minecraft files, and it doesn't run without them: it reads the textures, font,
interface, sounds and music from a version of the game that you own, while it runs.

The first time, it asks for your Minecraft folder: the one of your launcher, with the `versions` and `assets`
folders inside (often `.minecraft`). Choose it in the window that opens, and then the version, if there are
several. The launcher downloads the sounds of a version the first time you play it, so play it once before.

The choice is saved in `.pycraft_config.json`, where you can change it later:

```json
{"minecraft_dir": "/path/to/folder", "minecraft_version": "26.3"}
```

<h3>Discord</h3>

With the Discord app open on the same computer, PyCraft shows on your profile what you are playing: the
mode, the world, where you are and for how long. There is nothing to set up. **Options → Discord Status**
turns it off.

To show your own Discord application instead, put its **Application ID** in `.pycraft_config.json`:

```json
{"discord_client_id": "123456789012345678"}
```

<a name="multiplayer"></a>
<h2 align="center">Play with others</h2>

**From your world:** `Esc` → **Open to LAN**. Choose your name, how many can play and maybe a password. Others in your
network see it in their list; the pause menu shows the address for the rest. Leaving closes the world for everyone, and
saves it.

**On a server of its own**, which goes on without anyone playing. It doesn't need Minecraft or a screen, only numpy:

```bash
.venv/bin/python main.py --server --world My_World
```

| Option | Effect |
|---|---|
| `--world My_World` | The folder of the world in `saves/`; a new one if there is none |
| `--seed 5` | The seed of a new world |
| `--port 25600` | The port to listen on |
| `--max-players 8` | The most players at once, as many as you want |
| `--password secret` | What players must know; `PYCRAFT_PASSWORD` can hold it too, out of sight of other users |

`Ctrl` + `C` saves and stops it. It also saves every minute.

**To join:** **Multiplayer** in the title screen. It finds the worlds open in your network, and **Add Server** keeps
others by their address, such as `192.168.1.5`, with who is playing and how far they are. Everyone needs the same
version of PyCraft. If you can't get in, let the TCP port 25600 through the firewall of the computer with the world;
if the world isn't listed, let the UDP port 25601 through the firewall of yours.

**Over the Internet**, a private network such as Tailscale is the safe way: what is sent is not encrypted, and
without a password anyone who reaches the port can build. The password itself is never sent.

What to expect of this first version:

- Everyone plays in creative, in the overworld, without mobs or fights. A survival world stays in survival for its
  owner, who finds their own things and place as they left them when they play alone again.
- Chests, furnaces, brewing stands, enchanting tables, dispensers, jukeboxes, beds, portals, TNT, bows, fishing
  rods, boats, minecarts and throwing things don't work with others yet. What is in the world is kept, and blocks
  with something inside can't be broken.
- The world is copied to `world.json.gz.bak`, next to it, each time it is opened to others.
- Don't play a world alone while a server has it open: the last one to save wins.

With 2, 4 and 8 players flying apart over new land, which is the hardest for a server, each step took 24, 35 and
38 ms on average on a desktop computer (there are 50), and each player received 7, 12 and 24 KB/s.

<a name="controls"></a>
<h2 align="center">Controls</h2>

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
| `T` | Write to the other players |
| `Tab` | See who is playing, while it is held |
| `Esc` | Pause menu; also saves the world |
| `F1` | Hide the interface |
| `F2` | Take a screenshot, saved in `screenshots/` |
| `F3` | Debug information |
| `F5` | View from behind, from the front, or from the eyes |
| `F11` | Full screen |

In the inventory, `Shift` + click sends a stack to the other side, `1`-`9` swap
it with a hotbar slot, `Q` throws it, and so does clicking outside. In creative
mode, the tabs around the window hold the blocks and items by kind, a search by
name, and the player's inventory, where the red slot destroys what is dropped in
it; with `Shift`, everything.

These are the usual keys: **Options → Controls → Key Binds** gives any action
another key or mouse button.

<a name="development"></a>
<h2 align="center">Development</h2>

<h3>Project layout</h3>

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
  room.py          Sharing out the room of the buffers on the GPU
  sight.py         Which sections are hidden behind others
  renderer.py      OpenGL setup and 3D drawing
  assets.py        Block atlas built from the Minecraft jar
  installation.py  The Minecraft folder and version that everything is read from
  chooser.py       The window that asks for that folder
  gui.py           2D drawing: font, sprites, buttons and item icons
  fluids.py        Flowing water and lava
  farming.py       Crops, trees and grass that grow
  redstone.py      Wires, switches, torches and repeaters
  music.py         Note blocks, jukeboxes and the music of the game
  dispensers.py    What dispensers throw out
  simulation.py    What blocks do by themselves, in the game and in the server
  protocol.py      What the server and the players say to each other
  server.py        The world shared by several players, without a window
  client.py        The connection to a server, and the server this game starts
  online.py        Playing in the world of a server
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
  villages.py      Villages: streets, houses, workshops and farms
  villages_old.py  Villages as they were, for the worlds that have them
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
  sounds.py        Plays the sounds and music of Minecraft, by their events
  explosion.py     Blocks broken and damage done by explosions
  models.py        Shape and textures of each mob
  entities.py      Dropped items, falling blocks and the player's hand
  hud.py           Crosshair, hotbar, health and hunger
  inventory_ui.py  Inventory, crafting, furnace, chest and creative screens
  creative.py      What each tab of the creative inventory holds
  menu.py          Title, world, server, options, controls and pause screens
  options.py       The options, their usual values and which ones are good
  discord.py       What Discord shows of the game
  controls.py      Which key or mouse button does each action
  items.py         Items and tools
  recipes.py       Crafting, smelting and fuel tables
  lighting.py      Sunlight and block light propagation
  shader.py        World shader (light, day/night, fog)
  sky.py           Sky colors, sun, moon, stars and clouds
  storage.py       Saved worlds
  window.py        Input, movement and game loop
  workers.py       Other processes that make land and meshes
tests/             Several players on a real server, and more: python -m unittest discover tests
docs/logo.png      Project logo
docs/pruebas-manuales.md  Checklist to try the game by hand
```

<h3>Adding a block</h3>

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

3. Put it in a tab of the creative inventory, in `pycraft/creative.py`.

Recipes go in `pycraft/recipes.py`.

<h2 align="center">Made by</h2>

<table align="center">
  <tr>
    <td align="center" width="140">
      <a href="https://github.com/provingch"><img src="https://github.com/provingch.png?size=160" width="80" alt="provingch"><br><b>provingch</b></a>
    </td>
  </tr>
</table>

<p align="center">
  <a href="#play-it"><b>Play it</b></a> ·
  <a href="CHANGELOG.md"><b>Changelog</b></a> ·
  <a href="docs/pruebas-manuales.md"><b>Checklist</b></a> ·
  <a href="https://github.com/provingch/pycraft/issues"><b>Issues</b></a>
</p>

<p align="center">
  <sub>PYCRAFT IS A FAN PROJECT, NOT AFFILIATED WITH MOJANG, MICROSOFT OR THE PYTHON SOFTWARE FOUNDATION.
  MINECRAFT IS A TRADEMARK OF MOJANG, AND THE PYTHON LOGO IS A TRADEMARK OF THE PYTHON SOFTWARE FOUNDATION.</sub>
</p>
