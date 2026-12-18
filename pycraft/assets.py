"""Load block textures from a local Minecraft installation.

This project does not ship Minecraft textures. It can build its texture atlas at
runtime from a Minecraft version JAR owned by the user.
"""

import io
import json
import os
import zipfile
from pathlib import Path

from .config import ATLAS_GRID

CONFIG_PATH = Path('.pycraft_config.json')

# (col, row) in the atlas grid (bottom-left origin, same as tex_coord)
# -> (candidate_names, tint). The tint is None, an RGB tuple, or the name of a
# biome colormap in the JAR ('grass' or 'foliage').
# Candidate names support both modern and legacy Minecraft texture names.
TEXTURE_SLOTS = {
    # Row 0-1: original slots (kept for compatibility)
    (0, 0): (['grass_block_side.png', 'grass_side.png'], None),
    (0, 1): (['dirt.png'], None),
    (1, 0): (['grass_block_top.png', 'grass_top.png'], 'grass'),
    (1, 1): (['sand.png'], None),
    (2, 0): (['bricks.png', 'brick.png'], None),
    (2, 1): (['stone.png'], None),
    (3, 0): (['oak_leaves.png', 'leaves_oak.png', 'leaves.png'], 'foliage'),
    (3, 1): (['cobblestone.png', 'stonebrick.png'], None),
    (4, 0): (['oak_log.png', 'log_oak.png', 'tree_side.png', 'log_oak_side.png'], None),
    (4, 1): (['oak_log_top.png', 'log_oak_top.png', 'tree_top.png'], None),
    (5, 0): (['oak_planks.png', 'planks_oak.png', 'wood.png'], None),
    (5, 1): (['bedrock.png'], None),
    (6, 0): (['gravel.png'], None),
    (6, 1): (['coal_ore.png', 'oreCoal.png'], None),
    (7, 0): (['iron_ore.png', 'oreIron.png'], None),
    (7, 1): (['gold_ore.png', 'oreGold.png'], None),
    # Row 2-3
    (0, 2): (['diamond_ore.png', 'oreDiamond.png'], None),
    (0, 3): (['redstone_ore.png', 'oreRedstone.png'], None),
    (1, 2): (['glass.png'], None),
    (1, 3): (['oak_sapling.png', 'sapling_oak.png', 'sapling.png'], None),
    (2, 2): (['water_still.png', 'water.png'], (63, 118, 228)),
    (2, 3): (['lava_still.png', 'lava.png'], None),
    (3, 2): (['obsidian.png'], None),
    (3, 3): (['snow.png'], None),
    (4, 2): (['cactus_side.png', 'cactus_side.png'], None),
    (4, 3): (['cactus_top.png', 'cactus_top.png'], None),
    (5, 2): (['clay.png'], None),
    (5, 3): (['ice.png'], None),
    (6, 2): (['sandstone_top.png', 'sandstone_top.png'], None),
    (6, 3): (['sandstone.png', 'sandstone_side.png', 'sandstone_normal.png'], None),
    (7, 2): (['sandstone_bottom.png', 'sandstone_bottom.png'], None),
    (7, 3): (['netherrack.png', 'hellrock.png'], None),
    # Row 4-5
    (0, 4): (['soul_sand.png', 'hellsand.png'], None),
    (0, 5): (['glowstone.png', 'lightgem.png'], None),
    (1, 4): (['white_wool.png', 'wool_colored_white.png', 'cloth_0.png'], None),
    (1, 5): (['brown_mushroom.png', 'mushroom_brown.png'], None),
    (2, 4): (['red_mushroom.png', 'mushroom_red.png'], None),
    (2, 5): (['poppy.png', 'flower_rose.png', 'rose.png'], None),
    (3, 4): (['dandelion.png', 'flower_dandelion.png', 'flower.png'], None),
    (3, 5): (['crafting_table_top.png', 'crafting_table_top.png', 'workbench_top.png'], None),
    (4, 4): (['crafting_table_side.png', 'workbench_side.png'], None),
    (4, 5): (['crafting_table_front.png', 'workbench_front.png'], None),
    (5, 4): (['furnace_side.png', 'furnace_side.png'], None),
    (5, 5): (['furnace_front.png', 'furnace_front.png'], None),
    (6, 4): (['furnace_top.png', 'furnace_top.png'], None),
    (6, 5): (['bookshelf.png', 'bookshelf.png'], None),
    (7, 4): (['mossy_cobblestone.png', 'cobblestone_mossy.png', 'stoneMoss.png'], None),
    (7, 5): (['torch.png', 'torch_on.png'], None),
    # Row 6-7
    (0, 6): (['iron_block.png', 'blockIron.png'], None),
    (0, 7): (['gold_block.png', 'blockGold.png'], None),
    (1, 6): (['diamond_block.png', 'blockDiamond.png'], None),
    (1, 7): (['lapis_block.png', 'blockLapis.png'], None),
    (2, 6): (['lapis_ore.png', 'oreLapis.png'], None),
    (2, 7): (['tnt_side.png', 'tnt_side.png'], None),
    (3, 6): (['tnt_top.png', 'tnt_top.png'], None),
    (3, 7): (['tnt_bottom.png', 'tnt_bottom.png'], None),
    (4, 6): (['pumpkin_side.png', 'pumpkin_side.png'], None),
    (4, 7): (['pumpkin_top.png', 'pumpkin_top.png'], None),
    (5, 6): (['melon_side.png', 'melon_side.png'], None),
    (5, 7): (['melon_top.png', 'melon_top.png'], None),
    (6, 6): (['end_stone.png', 'end_stone.png'], None),
    (6, 7): (['nether_bricks.png', 'nether_brick.png'], None),
    (7, 6): (['mycelium_top.png', 'mycelium_top.png'], None),
    (7, 7): (['mycelium_side.png', 'mycelium_side.png'], None),
}


WOOL_COLORS = ('orange', 'magenta', 'light_blue', 'yellow', 'lime', 'pink', 'gray', 'light_gray',
               'cyan', 'purple', 'blue', 'brown', 'green', 'red', 'black')

# Textures placed automatically after the slots above: name -> (older names, tint)
EXTRA_TEXTURES = {
    'sponge': ([], None),
    'birch_log': (['log_birch'], None),
    'birch_log_top': (['log_birch_top'], None),
    'birch_leaves': (['leaves_birch'], (128, 167, 85)),
    'birch_planks': (['planks_birch'], None),
    'birch_sapling': (['sapling_birch'], None),
    'spruce_log': (['log_spruce'], None),
    'spruce_log_top': (['log_spruce_top'], None),
    'spruce_leaves': (['leaves_spruce'], (97, 153, 97)),
    'spruce_planks': (['planks_spruce'], None),
    'spruce_sapling': (['sapling_spruce'], None),
    'short_grass': (['grass', 'tallgrass'], 'grass'),
    'fern': ([], 'grass'),
    'dead_bush': (['deadbush'], None),
    'cobweb': (['web'], None),
    'sugar_cane': (['reeds'], None),
    'carved_pumpkin': (['pumpkin_face_off'], None),
    'jack_o_lantern': (['pumpkin_face_on'], None),
    'note_block': (['noteblock'], None),
    'jukebox_side': ([], None),
    'jukebox_top': ([], None),
    'dispenser_front': (['dispenser_front_horizontal'], None),
    'stone_bricks': (['stonebrick'], None),
    'mossy_stone_bricks': (['stonebrick_mossy'], None),
    'cracked_stone_bricks': (['stonebrick_cracked'], None),
    'brown_mushroom_block': (['mushroom_block_skin_brown'], None),
    'red_mushroom_block': (['mushroom_block_skin_red'], None),
}
EXTRA_TEXTURES.update(
    (color + '_wool', (['wool_colored_' + ('silver' if color == 'light_gray' else color)], None))
    for color in WOOL_COLORS)
# Newer textures go last, so the ones above keep their slots.
EXTRA_TEXTURES.update({
    'smooth_stone': (['stone_slab_top'], None),
    'smooth_stone_slab_side': (['stone_slab_side'], None),
    'ladder': ([], None),
    'oak_door_bottom': (['door_wood_lower'], None),
    'oak_door_top': (['door_wood_upper'], None),
    'oak_trapdoor': (['trapdoor'], None),
    'iron_bars': ([], None),
    'glass_pane_top': (['glass'], None),
})

# Chests have no block textures: their tiles are cut from the entity's picture.
# tile -> (file, [(x, y, source x, source y, width, height)]), from the top left.
# "left" and "right" are the halves of a double chest seen from the front.
CHEST_TILES = {
    'chest_front': ('normal', [(1, 6, 42, 33, 14, 10), (1, 2, 42, 14, 14, 5), (7, 5, 1, 1, 2, 4)]),
    'chest_side': ('normal', [(1, 6, 0, 33, 14, 10), (1, 2, 0, 14, 14, 5)]),
    'chest_top': ('normal', [(1, 1, 28, 0, 14, 14)]),
    'chest_front_left': ('normal_right', [(1, 6, 43, 33, 15, 10), (1, 2, 43, 14, 15, 5), (15, 5, 1, 1, 1, 4)]),
    'chest_front_right': ('normal_left', [(0, 6, 43, 33, 15, 10), (0, 2, 43, 14, 15, 5), (0, 5, 1, 1, 1, 4)]),
    'chest_back_left': ('normal_right', [(0, 6, 14, 33, 15, 10), (0, 2, 14, 14, 15, 5)]),
    'chest_back_right': ('normal_left', [(1, 6, 14, 33, 15, 10), (1, 2, 14, 14, 15, 5)]),
    'chest_top_left': ('normal_right', [(1, 1, 29, 0, 15, 14)]),
    'chest_top_right': ('normal_left', [(0, 1, 29, 0, 15, 14)]),
}
EXTRA_TEXTURES.update((name, (['oak_planks', 'planks_oak', 'planks', 'wood'], None)) for name in CHEST_TILES)
EXTRA_TEXTURES.update((name, (['red_wool', 'wool_colored_red'], None)) for name in (
    'red_bed_head_up', 'red_bed_head_east', 'red_bed_head_west', 'bed_head_north', 'red_bed_foot_up',
    'red_bed_foot_east', 'red_bed_foot_west', 'red_bed_foot_south', 'bed_down'))

EXTRA_TEXTURES.update({
    'farmland': (['farmland_dry'], None),
    'farmland_moist': (['farmland_wet'], None),
    'pumpkin_stem': (['pumpkin_stem_disconnected'], (110, 170, 50)),
    'melon_stem': (['melon_stem_disconnected'], (110, 170, 50)),
})
EXTRA_TEXTURES.update(('wheat_stage%d' % n, (['wheat_stage_%d' % n], None)) for n in range(8))
EXTRA_TEXTURES.update({
    'redstone_torch': (['redstone_torch_on'], None),
    'redstone_torch_off': ([], None),
    'lever': ([], None),
    'repeater': (['repeater_off'], None),
    'repeater_on': ([], None),
    'iron_door_bottom': (['door_iron_lower'], None),
    'iron_door_top': (['door_iron_upper'], None),
})
EXTRA_TEXTURES.update((name, (['obsidian'], None)) for name in (
    'enchanting_table_top', 'enchanting_table_side', 'enchanting_table_bottom'))
# Fire and portals move: these are only their first frames. See ``MovingTiles``.
EXTRA_TEXTURES.update({'fire_0': (['fire_layer_0'], None), 'fire_1': (['fire_layer_1'], None)})
EXTRA_TEXTURES['nether_portal'] = (['portal'], None)
EXTRA_TEXTURES.update({'brewing_stand': (['cobblestone'], None), 'brewing_stand_base': (['stone'], None)})
EXTRA_TEXTURES['spawner'] = (['mob_spawner'], None)
EXTRA_TEXTURES.update({
    'rail': (['rail_normal'], None), 'rail_corner': (['rail_normal_turned'], None),
    'powered_rail': (['rail_golden'], None), 'powered_rail_on': (['rail_golden_powered'], None),
    'detector_rail': (['rail_detector'], None), 'detector_rail_on': (['rail_detector_powered'], None),
})
EXTRA_TEXTURES.update({
    'piston_top': (['piston_top_normal'], None), 'piston_top_sticky': ([], None), 'piston_side': ([], None),
    'piston_bottom': ([], None), 'piston_inner': ([], None),
})
EXTRA_TEXTURES.update((name, ([], None)) for name in ('cake_top', 'cake_bottom', 'cake_side', 'cake_inner'))
EXTRA_TEXTURES.update(('nether_wart_stage%d' % n, (['nether_wart_stage_%d' % n], None)) for n in range(3))
# Redstone dust without power, weak, medium and strong.
for _level, _tint in enumerate(((95, 0, 0), (150, 0, 0), (200, 0, 0), (255, 30, 10))):
    EXTRA_TEXTURES['redstone_dot_%d' % _level] = (['redstone_dust_dot', 'redstone_dust_cross'], _tint)
    EXTRA_TEXTURES['redstone_line_%d' % _level] = (['redstone_dust_line0', 'redstone_dust_line'], _tint)
EXTRA_TEXTURES.update((name, ([], None)) for name in ('mushroom_stem', 'mushroom_block_inside'))
EXTRA_TEXTURES.update({'vine': ([], 'foliage'), 'lily_pad': (['waterlily'], (32, 128, 48))})
EXTRA_TEXTURES.update((name, ([], None)) for name in ('end_portal_frame_top', 'end_portal_frame_side',
                                                     'end_portal_frame_eye'))
# The stars of the portal to the End, from its picture of the sky. See ``_end_portal_tile``.
EXTRA_TEXTURES['end_portal'] = ([], None)
EXTRA_TEXTURES['dragon_egg'] = ([], None)

_FIRST_EXTRA_ROW = 8
_EXTRA_SLOTS = {name: (i % ATLAS_GRID, _FIRST_EXTRA_ROW + i // ATLAS_GRID)
                for i, name in enumerate(EXTRA_TEXTURES)}
TEXTURE_SLOTS.update(
    (_EXTRA_SLOTS[name], ([n + '.png' for n in [name] + older], tint))
    for name, (older, tint) in EXTRA_TEXTURES.items())


def slot(name):
    """Return the atlas position of an extra texture."""
    return _EXTRA_SLOTS[name]


def _default_search_roots():
    home = Path.home()
    return [
        home / '.minecraft' / 'versions',
        home / '.sklauncher' / 'instances',
        home / '.local' / 'share' / 'PrismLauncher' / 'instances',
        home / '.local' / 'share' / 'multimc' / 'instances',
        home / '.var' / 'app' / 'org.prismlauncher.PrismLauncher' / 'data'
        / 'PrismLauncher' / 'instances',
    ]


def discover_minecraft_jars():
    """Return candidate Minecraft version JARs that contain block textures."""
    jars = []
    seen = set()
    for root in _default_search_roots():
        if not root.exists():
            continue
        for jar in sorted(root.rglob('*.jar')):
            name = jar.name.lower()
            if 'fabric' in name or 'forge' in name or name.endswith('-sources.jar'):
                continue
            try:
                resolved = jar.resolve()
            except OSError:
                continue
            if resolved in seen:
                continue
            if _jar_has_block_textures(jar):
                seen.add(resolved)
                jars.append(jar)
    return jars


def _jar_has_block_textures(jar_path):
    try:
        with zipfile.ZipFile(jar_path) as zf:
            names = set(zf.namelist())
    except Exception:
        return False
    return (
        'assets/minecraft/textures/block/dirt.png' in names
        or 'assets/minecraft/textures/blocks/dirt.png' in names
    )


def _texture_prefix(zf):
    names = set(zf.namelist())
    if 'assets/minecraft/textures/block/dirt.png' in names:
        return 'assets/minecraft/textures/block/'
    return 'assets/minecraft/textures/blocks/'


def load_config():
    if CONFIG_PATH.exists():
        try:
            raw = CONFIG_PATH.read_text().strip()
        except Exception:
            return {}
        if not raw:
            return {}
        try:
            data = json.loads(raw)
            return data if isinstance(data, dict) else {}
        except Exception:
            # Backward compat: allow a plain path in the config file.
            if raw.lower().endswith('.jar'):
                return {'minecraft_jar': raw}
            return {}
    return {}


def save_config(data):
    CONFIG_PATH.write_text(json.dumps(data, indent=2) + '\n')


def configured_jar():
    data = load_config()
    jar = data.get('minecraft_jar')
    if not jar:
        return None
    path = Path(str(jar)).expanduser()
    return path if path.exists() else None


def use_jar(path):
    """Remember a Minecraft JAR to read textures from. Return its path, or None if it has none."""
    path = Path(str(path)).expanduser()
    if not path.is_file() or not _jar_has_block_textures(path):
        return None
    save_config(dict(load_config(), minecraft_jar=str(path)))
    return path


def select_jar_interactive():
    """Ask in the terminal which Minecraft JAR to read textures from. Return None if there is no answer."""
    jars = discover_minecraft_jars()
    if jars:
        print('\nInstalaciones de Minecraft detectadas (se usan SOLO para leer texturas locales):')
        for i, jar in enumerate(jars, 1):
            print(f'  {i}. {jar}')
    else:
        print('\nNo se encontraron instalaciones de Minecraft.')
    print('PyCraft necesita una versión de Minecraft. Elige un número o escribe la ruta a un .jar.')
    while True:
        try:
            choice = input('Versión: ').strip().strip('"\'')
        except EOFError:
            return None
        if not choice:
            continue
        if choice.isdigit() and 1 <= int(choice) <= len(jars):
            selected = use_jar(jars[int(choice) - 1])
        else:
            selected = use_jar(choice)
        if selected is not None:
            print(f'Usando texturas de: {selected}')
            return selected
        print('Eso no es una versión de Minecraft con texturas de bloques.')


def resolve_jar(explicit=None):
    """Return the Minecraft JAR to use: the one given, the one remembered, or one the user chooses.

    Return None when there is none, or one given that isn't a Minecraft version.
    """
    if explicit is not None:
        return use_jar(explicit)
    jar = configured_jar()
    if jar and _jar_has_block_textures(jar):
        print(f'Usando texturas de Minecraft: {jar}')
        return jar
    if os.isatty(0):
        return select_jar_interactive()
    return None


def _read_texture_rgba(zf, prefix, name, animated=True):
    """Read a PNG texture from a JAR and return (width, height, rgba_bytes)."""
    import pyglet

    path = prefix + name
    data = zf.read(path)
    img = pyglet.image.load(name, file=io.BytesIO(data))
    img_data = img.get_image_data()
    width = img_data.width
    height = img_data.height
    pitch = width * 4
    has_alpha = 'A' in img_data.format
    raw = bytearray(img_data.get_data('RGBA', pitch))
    if not has_alpha:
        # pyglet fills the missing channel with color data instead of 255.
        raw[3::4] = b'\xff' * (width * height)
    depth, color_type = data[24], data[25]
    if color_type == 0 and depth < 8 and max(raw, default=0) < 2 ** depth:
        # pyglet doesn't stretch the levels of grays with few bits.
        scale = 255 // (2 ** depth - 1)
        for channel in range(3):
            raw[channel::4] = bytes(c * scale for c in raw[channel::4])
        raw[3::4] = bytes(255 if c else 0 for c in raw[3::4])
    # If animated (taller than wide), keep only the first frame.
    if animated and height > width:
        frame = width
        # pyglet returns rows bottom-to-top; the "top" frame in the file is
        # the last rows in this buffer. Take the top frame.
        row_size = pitch
        raw = raw[(height - frame) * row_size: height * row_size]
        height = frame
    return width, height, bytearray(raw)


# Plains biome colors, used if the JAR has no colormap.
DEFAULT_BIOME_COLORS = {'grass': (145, 189, 89), 'foliage': (119, 171, 47)}

# Plains climate, used to look up the colormaps.
_TEMPERATURE = 0.8
_RAINFALL = 0.4


def _biome_color(zf, name, temperature=_TEMPERATURE, rainfall=_RAINFALL):
    """Return the color of a climate in the JAR's grass/foliage colormap; plains by default."""
    try:
        width, height, pixels = _read_texture_rgba(
            zf, 'assets/minecraft/textures/colormap/', name + '.png')
    except Exception:
        return DEFAULT_BIOME_COLORS[name]
    temperature = min(max(temperature, 0.0), 1.0)
    rainfall = min(max(rainfall, 0.0), 1.0)
    x = int((1.0 - temperature) * (width - 1))
    y = int((1.0 - temperature * rainfall) * (height - 1))
    # Rows are stored bottom-to-top; the colormap is addressed from the top.
    i = ((height - 1 - y) * width + x) * 4
    return tuple(pixels[i:i + 3])


# Climate of each biome of ``terrain``, as (temperature, rainfall), to look up
# the colormaps, and the colors that they give, for when there is no JAR.
BIOME_CLIMATES = ((0.8, 0.4), (0.6, 0.6), (2.0, 0.0), (0.0, 0.5), (0.7, 0.8), (0.05, 0.8), (0.2, 0.3), (0.8, 0.9),
                  (0.5, 0.5), (0.9, 1.0), (0.5, 0.5))
DEFAULT_CLIMATE_COLORS = (
    ((145, 189, 89), (119, 171, 47)), ((136, 187, 103), (107, 169, 65)), ((191, 183, 85), (174, 164, 42)),
    ((128, 180, 151), (96, 161, 123)), ((121, 192, 90), (89, 174, 48)), ((130, 181, 147), (99, 162, 119)),
    ((138, 182, 137), (109, 163, 107)), ((106, 196, 78), (69, 180, 33)), ((142, 185, 113), (113, 167, 77)),
    ((85, 201, 63), (43, 187, 15)), ((142, 185, 113), (113, 167, 77)),
)
# Swamps have their own murky color.
SWAMP_COLOR = (106, 112, 57)
SWAMP = 7


def biome_tints(jar_path=None):
    """Return what turns the plains grass and leaves of the atlas into those of each biome.

    The first 16 are for grass and the next 16 for leaves, as RGB factors.
    """
    colors = list(DEFAULT_CLIMATE_COLORS)
    if jar_path:
        try:
            with zipfile.ZipFile(jar_path) as zf:
                colors = [tuple(_biome_color(zf, name, *climate) for name in ('grass', 'foliage'))
                          for climate in BIOME_CLIMATES]
        except Exception:
            pass
    colors[SWAMP] = (SWAMP_COLOR, SWAMP_COLOR)
    plains = colors[0]
    tints = []
    for kind in range(2):
        tints += [tuple(c / float(p) for c, p in zip(color[kind], plains[kind])) for color in colors]
        tints += [(1.0, 1.0, 1.0)] * (16 - len(colors))
    return tints


def _apply_tint(rgba, tint):
    """Multiply the RGB channels by ``tint``, keeping alpha."""
    out = bytearray(rgba)
    if tint is None:
        return out
    for i in range(0, len(out), 4):
        for c in range(3):
            out[i + c] = out[i + c] * tint[c] // 255
    return out


def _composite(base, overlay):
    """Draw ``overlay`` over ``base`` where the overlay is opaque."""
    out = bytearray(base)
    for i in range(0, len(out), 4):
        if overlay[i + 3] > 127:
            out[i:i + 4] = overlay[i:i + 4]
    return out


def _read_texture_any(zf, prefix, names):
    """Try multiple candidate texture names, return first found."""
    last_error = None
    for name in names:
        try:
            return _read_texture_rgba(zf, prefix, name)
        except KeyError as exc:
            last_error = exc
    raise last_error


def _chest_tile(zf, prefix, name, tile):
    """Compose one side of a chest as RGBA rows from bottom to top."""
    file_name, pieces = CHEST_TILES[name]
    folder = prefix.rsplit('/', 2)[0] + '/entity/chest/'
    width, height, source = _read_texture_rgba(zf, folder, file_name + '.png', animated=False)
    pixels = bytearray(tile * tile * 4)
    for left, top, sx, sy, w, h in pieces:
        for y in range(top * tile // 16, (top + h) * tile // 16):
            for x in range(left * tile // 16, (left + w) * tile // 16):
                # The picture is stored upside down, and its sides also mirrored.
                u = (x + 0.5) * 16 / tile - left
                u = sx + (u if name.startswith('chest_top') else w - u)
                v = sy + h - ((y + 0.5) * 16 / tile - top)
                i = ((height - 1 - int(v * height / 64)) * width + int(u * width / 64)) * 4
                o = ((tile - 1 - y) * tile + x) * 4
                pixels[o:o + 4] = source[i:i + 4]
    return pixels


def build_atlas_image_data(jar_path, grid=None):
    """Build a texture atlas as pyglet ImageData from a Minecraft JAR."""
    import pyglet

    if grid is None:
        grid = ATLAS_GRID

    with zipfile.ZipFile(jar_path) as zf:
        prefix = _texture_prefix(zf)
        tile, _, _ = _read_texture_rgba(zf, prefix, 'dirt.png')
        biome = {name: _biome_color(zf, name) for name in DEFAULT_BIOME_COLORS}
        has_chests = all(
            prefix.rsplit('/', 2)[0] + '/entity/chest/%s.png' % name in zf.NameToInfo
            for name in ('normal', 'normal_left', 'normal_right'))
        atlas_w = grid * tile
        atlas_h = grid * tile
        atlas = bytearray(atlas_w * atlas_h * 4)

        for (col, row), (names, tint) in TEXTURE_SLOTS.items():
            if col >= grid or row >= grid:
                continue
            try:
                name = names[0][:-len('.png')]
                if name in CHEST_TILES and has_chests:
                    tw, th, pixels = tile, tile, _chest_tile(zf, prefix, name, tile)
                elif name == 'end_portal':
                    tw, th, pixels = tile, tile, _end_portal_tile(zf, prefix, tile)
                else:
                    tw, th, pixels = _read_texture_any(zf, prefix, names)
            except Exception:
                # Missing texture: use a visible placeholder (magenta/black).
                pixels = bytearray(tile * tile * 4)
                for i in range(0, len(pixels), 4):
                    checker = ((i // 4) % tile + (i // 4 // tile)) % 2
                    pixels[i:i + 4] = (255, 0, 255, 255) if checker else (0, 0, 0, 255)
                tw = th = tile
            if tw != tile or th != tile:
                pixels = _resize_nearest(pixels, tw, th, tile, tile)
            pixels = _apply_tint(pixels, biome.get(tint, tint))
            if names[0] == 'grass_block_side.png':
                pixels = _tint_grass_side(zf, prefix, pixels, tile, biome['grass'])
            for y in range(tile):
                src_start = y * tile * 4
                src_end = src_start + tile * 4
                dst_x = col * tile
                dst_y = row * tile + y
                dst_start = (dst_y * atlas_w + dst_x) * 4
                atlas[dst_start:dst_start + tile * 4] = pixels[src_start:src_end]

    return pyglet.image.ImageData(atlas_w, atlas_h, 'RGBA', bytes(atlas), pitch=atlas_w * 4)


def _end_portal_tile(zf, prefix, tile):
    """Return a dark tile with the stars of the End portal."""
    path = prefix.rsplit('/', 2)[0] + '/entity/end_portal/end_portal.png'
    try:
        import pyglet
        image = pyglet.image.load(path, file=zf.open(path)).get_image_data()
        width, height = image.width, image.height
        source = image.get_data('RGBA', width * 4)
    except Exception:
        width = height = 1
        source = bytes((40, 60, 60, 255))
    sums = []
    for y in range(tile):
        for x in range(tile):
            # How many stars fall in each pixel.
            total = count = 0
            for sy in range(y * height // tile, max(y * height // tile + 1, (y + 1) * height // tile)):
                for sx in range(x * width // tile, max(x * width // tile + 1, (x + 1) * width // tile)):
                    total += source[(sy * width + sx) * 4]
                    count += 1
            sums.append(total / count)
    # Only the brightest tenth shows, on a sky that is almost black.
    bright = sorted(sums)[len(sums) * 9 // 10]
    out = bytearray(tile * tile * 4)
    for i, value in enumerate(sums):
        star = value >= bright and value > 0
        out[i * 4:i * 4 + 4] = (60, 110, 105, 255) if star else (6, 12, 14, 255)
    return out


def _tint_grass_side(zf, prefix, pixels, tile, color):
    """Match the grass fringe on the side texture to the biome color."""
    try:
        w, h, overlay = _read_texture_any(
            zf, prefix, ['grass_block_side_overlay.png', 'grass_side_overlay.png'])
    except Exception:
        return pixels
    if (w, h) != (tile, tile):
        overlay = _resize_nearest(overlay, w, h, tile, tile)
    return _composite(pixels, _apply_tint(overlay, color))


def _resize_nearest(pixels, sw, sh, tw, th):
    out = bytearray(tw * th * 4)
    for y in range(th):
        sy = min(sh - 1, y * sh // th)
        for x in range(tw):
            sx = min(sw - 1, x * sw // tw)
            si = (sy * sw + sx) * 4
            di = (y * tw + x) * 4
            out[di:di + 4] = pixels[si:si + 4]
    return out


class MovingTiles(object):
    """Moves the fire and portals of the atlas, whose pictures have many frames."""

    FRAMES_PER_SECOND = 20

    def __init__(self, jar_path, texture):
        self.texture, self.shown = texture, None
        # (x, y, size, frames), in pixels.
        self.tiles = []
        size = texture.width // ATLAS_GRID
        try:
            with zipfile.ZipFile(jar_path) as zf:
                for name in ('fire_0', 'fire_1', 'nether_portal'):
                    width, height, pixels = _read_texture_rgba(zf, _texture_prefix(zf), name + '.png', animated=False)
                    frames = []
                    for start in range(height - width, -1, -width):
                        frame = pixels[start * width * 4:(start + width) * width * 4]
                        frames.append(bytes(frame if width == size else _resize_nearest(frame, width, width, size, size)))
                    col, row = slot(name)
                    self.tiles.append((col * size, row * size, size, frames))
        except Exception:
            # Old versions have other pictures: theirs stay still.
            self.tiles = []

    def update(self, now):
        from pyglet.gl import GL_RGBA, GL_TEXTURE_2D, GL_UNSIGNED_BYTE, glBindTexture, glTexSubImage2D

        frame = int(now * self.FRAMES_PER_SECOND)
        if frame == self.shown or not self.tiles:
            return
        self.shown = frame
        glBindTexture(GL_TEXTURE_2D, self.texture.id)
        for x, y, size, frames in self.tiles:
            glTexSubImage2D(GL_TEXTURE_2D, 0, x, y, size, size, GL_RGBA, GL_UNSIGNED_BYTE, frames[frame % len(frames)])


def load_texture_group_from_jar(jar_path):
    """Return a pyglet TextureGroup built from Minecraft textures."""
    from pyglet.gl import (
        GL_NEAREST, GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER,
        GL_TEXTURE_MIN_FILTER, glBindTexture, glTexParameteri,
    )
    from pyglet.graphics import TextureGroup

    image = build_atlas_image_data(jar_path)
    texture = image.get_texture()
    glBindTexture(GL_TEXTURE_2D, texture.id)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST)
    return TextureGroup(texture)
