"""Load block textures from a local Minecraft installation.

This project does not ship Minecraft textures. It can build its texture atlas at
runtime from a Minecraft version JAR owned by the user.
"""

import io
import json
import os
import zipfile
from pathlib import Path

CONFIG_PATH = Path('.pycraft_config.json')

# (col, row) in the 4x4 atlas grid (bottom-left origin, same as tex_coord)
# -> (jar_texture_name, tint_rgb_or_None)
TEXTURE_SLOTS = {
    (0, 0): ('grass_block_side.png', None),
    (0, 1): ('dirt.png', None),
    (1, 0): ('grass_block_top.png', (119, 171, 47)),
    (1, 1): ('sand.png', None),
    (2, 0): ('bricks.png', None),
    (2, 1): ('stone.png', None),
    (3, 0): ('oak_leaves.png', (102, 176, 50)),
}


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
            return json.loads(CONFIG_PATH.read_text())
        except Exception:
            return {}
    return {}


def save_config(data):
    CONFIG_PATH.write_text(json.dumps(data, indent=2) + '\n')


def configured_jar():
    data = load_config()
    jar = data.get('minecraft_jar')
    if not jar:
        return None
    path = Path(jar).expanduser()
    return path if path.exists() else None


def select_jar_interactive():
    """Ask the user to pick a Minecraft JAR for textures."""
    jars = discover_minecraft_jars()
    if not jars:
        print('No se encontraron instalaciones de Minecraft con texturas de bloques.')
        print('Puedes configurar la ruta manualmente en .pycraft_config.json:')
        print('  {"minecraft_jar": "/ruta/a/version.jar"}')
        return None

    print('\nInstalaciones de Minecraft detectadas (se usarán SOLO para leer texturas locales):')
    for i, jar in enumerate(jars, 1):
        print(f'  {i}. {jar}')
    print('  0. Usar texture.png local (fallback)')

    while True:
        try:
            choice = input('Elige una opción: ').strip()
        except EOFError:
            return None
        if choice == '0':
            return None
        if choice.isdigit():
            idx = int(choice) - 1
            if 0 <= idx < len(jars):
                selected = jars[idx]
                save_config({'minecraft_jar': str(selected)})
                print(f'Usando texturas de: {selected}')
                return selected
        print('Opción inválida.')


def resolve_jar():
    """Return configured jar, or ask the user to select one."""
    jar = configured_jar()
    if jar:
        print(f'Usando texturas de Minecraft: {jar}')
        return jar
    if os.isatty(0):
        return select_jar_interactive()
    return None


def _read_texture_rgba(zf, prefix, name):
    """Read a PNG texture from a JAR and return (width, height, rgba_bytes)."""
    import pyglet

    path = prefix + name
    data = zf.read(path)
    img = pyglet.image.load(name, file=io.BytesIO(data))
    img_data = img.get_image_data()
    width = img_data.width
    height = img_data.height
    pitch = width * 4
    raw = img_data.get_data('RGBA', pitch)
    # If animated (taller than wide), keep only the first frame.
    if height > width:
        frame = width
        # pyglet returns rows bottom-to-top; the "top" frame in the file is
        # the last rows in this buffer. Take the top frame.
        row_size = pitch
        raw = raw[(height - frame) * row_size: height * row_size]
        height = frame
    return width, height, bytearray(raw)


def _apply_tint(rgba, tint):
    out = bytearray(rgba)
    if tint is None:
        # Ensure opaque for this engine (no alpha blending).
        for i in range(3, len(out), 4):
            out[i] = 255
        return out
    tr, tg, tb = tint
    for i in range(0, len(out), 4):
        a = out[i + 3]
        if a == 0:
            # Transparent pixel in a tinted texture: fill with solid tint color.
            out[i] = tr
            out[i + 1] = tg
            out[i + 2] = tb
            out[i + 3] = 255
        else:
            out[i] = out[i] * tr // 255
            out[i + 1] = out[i + 1] * tg // 255
            out[i + 2] = out[i + 2] * tb // 255
            out[i + 3] = 255
    return out


def build_atlas_image_data(jar_path, grid=4):
    """Build a 4x4 texture atlas as pyglet ImageData from a Minecraft JAR."""
    import pyglet

    with zipfile.ZipFile(jar_path) as zf:
        prefix = _texture_prefix(zf)
        sample_w, sample_h, _ = _read_texture_rgba(zf, prefix, 'dirt.png')
        tile = sample_w
        atlas_w = grid * tile
        atlas_h = grid * tile
        atlas = bytearray(atlas_w * atlas_h * 4)

        for (col, row), (name, tint) in TEXTURE_SLOTS.items():
            try:
                tw, th, pixels = _read_texture_rgba(zf, prefix, name)
            except KeyError:
                fallback = name.replace('grass_block_', 'grass_').replace('bricks.png', 'brick.png')
                tw, th, pixels = _read_texture_rgba(zf, prefix, fallback)
            if tw != tile or th != tile:
                # Simple nearest-neighbor resize/crop to tile x tile.
                pixels = _resize_nearest(pixels, tw, th, tile, tile)
            pixels = _apply_tint(pixels, tint)
            # Copy into atlas (both atlas and pixels are bottom-to-top row order).
            for y in range(tile):
                src_start = y * tile * 4
                src_end = src_start + tile * 4
                dst_x = col * tile
                dst_y = row * tile + y
                dst_start = (dst_y * atlas_w + dst_x) * 4
                atlas[dst_start:dst_start + tile * 4] = pixels[src_start:src_end]

    return pyglet.image.ImageData(atlas_w, atlas_h, 'RGBA', bytes(atlas), pitch=atlas_w * 4)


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
