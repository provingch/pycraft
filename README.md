# PyCraft

A voxel/Minecraft-like game built with Python, pyglet 1.x and numpy.

Features:
- Infinite procedural terrain with biomes, caves, ravines, ores, water and trees
- Creative and survival modes, crafting, furnaces, chests, tools and hostile mobs
- Doors, stairs, slabs, fences, ladders and beds that keep their orientation
- Minecraft 1.0-style title screen, world list, options and inventory
- Textures, font and GUI read from your own Minecraft jar (none are shipped)
- Several saved worlds, each with its own seed

## Run

Use a virtual environment so nothing is installed system-wide:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py
```

The game opens on the title screen. `--mode survival` or `--seed 5` go straight
into a world, and `--no-jar` uses the bundled `texture.png`.

## Minecraft textures

On first run the game looks for installed Minecraft versions and asks which jar
to use. You can also set it in `.pycraft_config.json`:

```json
{"minecraft_jar": "/path/to/version.jar"}
```

## Controls

- `WASD`: move
- `Space`: jump
- `Shift`: sprint
- `Tab`: toggle fly mode (creative)
- `E`: inventory
- `1`-`9` or mouse wheel: select hotbar slot
- `F3`: debug information
- `F5`: save
- `V`: unlock/lock mouse
- `Esc`: pause menu
- Left click: break block
- Right click: place block, eat, open doors and gates, sleep in a bed, or use a
  crafting table, furnace or chest
- Walk into a ladder to climb it

## Project layout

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
  entities.py      Mobs, dropped items and the player's hand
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
texture.png        Fallback texture atlas (4x4 layout)
```

## Adding blocks

The world stores a block ID (up to 255) and a state byte per cell, not textures. Add a block in `pycraft/blocks.py`:

```python
MARBLE = 192

register_block(
    MARBLE,
    'Marble',
    tex_coords((1, 1), (1, 1), (1, 1)),  # top, bottom, side
    solid=True,
    breakable=True,
)
```

Add it to the hotbar with:

```python
INVENTORY = [BRICK, GRASS, SAND, STONE, MARBLE]
```

`texture.png` is the texture atlas. Its original layout is a 4x4 grid, so
`tex_coords((x, y), ...)` selects a tile from that grid.

## Textures

To change the atlas, edit `TEXTURE_PATH` in `pycraft/config.py`.
