"""Shader that lights the world.

Block vertices carry light instead of a color: red is block light, green is
sunlight and blue is the fixed shade of the corner. Combining them here lets
day and night change without rebuilding any mesh. Alpha, below 32, chooses the
color of the grass (0-15) or leaves (16-31) of a biome; 64-95 is the color of
leaves too, for blocks of leaves, and 96 blocks of leaves of their own color:
with fast graphics those are drawn solid. 128-160 are the same, but always solid.
"""

from ctypes import POINTER, byref, c_char, cast, create_string_buffer, pointer

from pyglet.gl import *

# The least light there is, in the open world, the Nether and the End.
AMBIENT, NETHER_AMBIENT, END_AMBIENT = (0.039,) * 3, (0.188, 0.157, 0.129), (0.247, 0.278, 0.247)
# The color of the light of torches, which gets whiter near them, and how strong it is.
TORCH_COLOR, TORCH_POWER = (1.0, 0.85, 0.55), 1.4
# What is left of the light of the sky at night.
MOON_COLOR = (0.115, 0.115, 0.24)

# The light is worked out at the corners of each face, not at each pixel: through leaves, glass and water many
# layers are drawn over each other, and there each pixel counts many times.
VERTEX = '''
#version 120
uniform vec3 tints[32];
uniform float daylight;
uniform vec3 ambient;
uniform float gamma;
uniform float solid_leaves;
varying vec3 shade;
varying vec2 uv;
varying float visibility;
varying float filled;
float curve(float level) { return level / (4.0 - 3.0 * level); }
void main() {
    gl_Position = ftransform();
    vec3 light = gl_Color.rgb;
    int kind = int(gl_Color.a * 255.0 + 0.5);
    // Leaves are 64 to 96, or 64 more when they are inside of others and always solid.
    bool inside = kind >= 128 && kind <= 160;
    if (inside) kind -= 64;
    filled = inside ? 1.0 : kind >= 64 && kind <= 96 ? solid_leaves : 0.0;
    vec3 tint = kind < 32 ? tints[kind] : kind < 96 && kind >= 64 ? tints[kind - 48] : vec3(1.0);
    uv = gl_MultiTexCoord0.xy;
    float distance = length((gl_ModelViewMatrix * gl_Vertex).xyz);
    visibility = clamp((gl_Fog.end - distance) * gl_Fog.scale, 0.0, 1.0);

    vec3 total = ambient + curve(light.g) * mix(vec3(%f, %f, %f), vec3(1.0), daylight);
    float near = 2.0 * light.r - 1.0;
    total += curve(light.r) * %f * mix(vec3(%f, %f, %f), vec3(1.0), 0.9 * near * near);
    total = clamp(total, 0.0, 1.0);
    // The brightness of the options, the way Minecraft does it.
    float most = max(max(total.r, total.g), total.b);
    float dark = 1.0 - most;
    total = mix(total, total * (1.0 - dark * dark * dark * dark) / most, gamma);
    shade = total * light.b * tint;
}
''' % (MOON_COLOR + (TORCH_POWER,) + TORCH_COLOR)

FRAGMENT = '''
#version 120
uniform sampler2D atlas;
varying vec3 shade;
varying vec2 uv;
varying float visibility;
varying float filled;
void main() {
    vec4 color = texture2D(atlas, uv);
    if (filled > 0.5) {
        // The holes of the leaves are dark, and green since tints only correct the green of the texture.
        color = color.a < 0.5 ? vec4(0.13, 0.2, 0.06, 1.0) : vec4(color.rgb, 1.0);
    }
    gl_FragColor = vec4(mix(gl_Fog.color.rgb, color.rgb * shade, visibility), color.a);
}
'''

_program = None
_locations = {}
# The colors of biomes: see ``assets.biome_tints``.
_tints = [(1.0, 1.0, 1.0)] * 32
_tints_sent = False


def set_tints(tints):
    global _tints, _tints_sent
    _tints, _tints_sent = list(tints), False


# The brightness of the options, from 0 to 1; and whether leaves are solid.
gamma = 0.5
solid_leaves = False


def _curve(level):
    return level / (4.0 - 3.0 * level)


def brightness(block, sky, daylight, ambient=AMBIENT):
    """Same formula as the shader, as one number, for mobs and items."""
    block, sky = block / 15.0, sky / 15.0
    near = 0.9 * (2 * block - 1) ** 2
    total = [min(1.0, a + _curve(sky) * (moon + (1 - moon) * daylight)
                 + _curve(block) * TORCH_POWER * (torch + (1 - torch) * near))
             for a, moon, torch in zip(ambient, MOON_COLOR, TORCH_COLOR)]
    most = max(total)
    return sum(total) / 3 * (1 + ((1 - (1 - most) ** 4) / most - 1) * gamma)


def _check(get_status, get_log, handle, status):
    ok = GLint()
    get_status(handle, status, byref(ok))
    if not ok.value:
        log = create_string_buffer(2048)
        get_log(handle, 2048, None, log)
        raise RuntimeError('Shader error: ' + log.value.decode('utf-8', 'replace'))


def build(vertex, fragment):
    program = glCreateProgram()
    for kind, source in ((GL_VERTEX_SHADER, vertex), (GL_FRAGMENT_SHADER, fragment)):
        shader = glCreateShader(kind)
        text = create_string_buffer(source.strip().encode('ascii'))
        glShaderSource(shader, 1, byref(cast(pointer(text), POINTER(c_char))), None)
        glCompileShader(shader)
        _check(glGetShaderiv, glGetShaderInfoLog, shader, GL_COMPILE_STATUS)
        glAttachShader(program, shader)
    glLinkProgram(program)
    _check(glGetProgramiv, glGetProgramInfoLog, program, GL_LINK_STATUS)
    return program


def begin(daylight, ambient=AMBIENT):
    """Use the world shader. The atlas is read from texture unit 0."""
    global _program, _tints_sent
    if _program is None:
        _program = build(VERTEX, FRAGMENT)
        for name in (b'daylight', b'ambient', b'tints', b'gamma', b'solid_leaves'):
            _locations[name] = glGetUniformLocation(_program, create_string_buffer(name))
    glUseProgram(_program)
    if not _tints_sent:
        values = (GLfloat * 96)(*[c for tint in _tints for c in tint])
        glUniform3fv(_locations[b'tints'], 32, values)
        _tints_sent = True
    glUniform1f(_locations[b'daylight'], daylight)
    glUniform3f(_locations[b'ambient'], *ambient)
    glUniform1f(_locations[b'gamma'], gamma)
    glUniform1f(_locations[b'solid_leaves'], 1.0 if solid_leaves else 0.0)


def end():
    glUseProgram(0)
