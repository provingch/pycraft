"""Shader that lights the world.

Block vertices carry light instead of a color: red is block light, green is
sunlight and blue is the fixed shade of the corner. Combining them here lets
day and night change without rebuilding any mesh. Alpha, below 32, chooses the
color of the grass (0-15) or leaves (16-31) of a biome; 64-95 is the color of
leaves too, for blocks of leaves, and 96 blocks of leaves of their own color:
with fast graphics those are drawn solid.
"""

from ctypes import POINTER, byref, c_char, cast, create_string_buffer, pointer

from pyglet.gl import *

# The least light there is, in the open world and in the Nether.
AMBIENT, NETHER_AMBIENT = 0.05, 0.32
# The End has no sun, but is evenly lit, dimly.
END_AMBIENT = 0.45
TORCH_COLOR = (1.0, 0.88, 0.68)
MOON_COLOR = (0.13, 0.17, 0.27)

VERTEX = '''
#version 120
uniform vec3 tints[32];
varying vec3 light;
varying vec3 tint;
varying vec2 uv;
varying float visibility;
varying float leaves;
void main() {
    gl_Position = ftransform();
    light = gl_Color.rgb;
    int kind = int(gl_Color.a * 255.0 + 0.5);
    leaves = kind >= 64 && kind <= 96 ? 1.0 : 0.0;
    tint = kind < 32 ? tints[kind] : kind < 96 && kind >= 64 ? tints[kind - 48] : vec3(1.0);
    uv = gl_MultiTexCoord0.xy;
    float distance = length((gl_ModelViewMatrix * gl_Vertex).xyz);
    visibility = clamp((gl_Fog.end - distance) * gl_Fog.scale, 0.0, 1.0);
}
'''

FRAGMENT = '''
#version 120
uniform sampler2D atlas;
uniform float daylight;
uniform float ambient;
uniform float gamma;
uniform float solid_leaves;
varying vec3 light;
varying vec3 tint;
varying vec2 uv;
varying float visibility;
varying float leaves;
float curve(float level) { return level / (2.5 - 1.5 * level); }
void main() {
    vec4 color = texture2D(atlas, uv);
    if (leaves * solid_leaves > 0.5) {
        // The holes of the leaves are dark.
        color = color.a < 0.5 ? vec4(0.25, 0.25, 0.25, 1.0) : vec4(color.rgb, 1.0);
    }
    color.rgb *= tint;
    vec3 sun = curve(light.g) * mix(vec3(%f, %f, %f), vec3(1.0), daylight);
    vec3 torch = curve(light.r) * vec3(%f, %f, %f);
    vec3 total = 1.0 - (1.0 - sun) * (1.0 - torch);
    // Brighter or darker, the way Minecraft does it.
    vec3 bright = 1.0 - (1.0 - total) * (1.0 - total) * (1.0 - total) * (1.0 - total);
    total = gamma > 0.0 ? mix(total, bright, gamma) : mix(total, total * total, -gamma * 0.5);
    color.rgb *= (total * (1.0 - ambient) + ambient) * light.b;
    gl_FragColor = vec4(mix(gl_Fog.color.rgb, color.rgb, visibility), color.a);
}
''' % (MOON_COLOR + TORCH_COLOR)

_program = None
_locations = {}
# The colors of biomes: see ``assets.biome_tints``.
_tints = [(1.0, 1.0, 1.0)] * 32
_tints_sent = False


def set_tints(tints):
    global _tints, _tints_sent
    _tints, _tints_sent = list(tints), False


# How much brighter (up to 1) or darker (down to -1) the light is made; and whether leaves are solid.
gamma = 0.0
solid_leaves = False


def _curve(level):
    return level / (2.5 - 1.5 * level)


def brightness(block, sky, daylight, ambient=AMBIENT):
    """Same formula as the shader, as one number, for mobs and items."""
    sun = _curve(sky / 15.0) * (sum(MOON_COLOR) / 3 * (1 - daylight) + daylight)
    torch = _curve(block / 15.0) * sum(TORCH_COLOR) / 3
    total = 1 - (1 - sun) * (1 - torch)
    if gamma > 0:
        total += (1 - (1 - total) ** 4 - total) * gamma
    else:
        total += (total * total - total) * -gamma * 0.5
    return total * (1 - ambient) + ambient


def _check(get_status, get_log, handle, status):
    ok = GLint()
    get_status(handle, status, byref(ok))
    if not ok.value:
        log = create_string_buffer(2048)
        get_log(handle, 2048, None, log)
        raise RuntimeError('Shader error: ' + log.value.decode('utf-8', 'replace'))


def _build():
    program = glCreateProgram()
    for kind, source in ((GL_VERTEX_SHADER, VERTEX), (GL_FRAGMENT_SHADER, FRAGMENT)):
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
        _program = _build()
        for name in (b'daylight', b'ambient', b'tints', b'gamma', b'solid_leaves'):
            _locations[name] = glGetUniformLocation(_program, create_string_buffer(name))
    glUseProgram(_program)
    if not _tints_sent:
        values = (GLfloat * 96)(*[c for tint in _tints for c in tint])
        glUniform3fv(_locations[b'tints'], 32, values)
        _tints_sent = True
    glUniform1f(_locations[b'daylight'], daylight)
    glUniform1f(_locations[b'ambient'], ambient)
    glUniform1f(_locations[b'gamma'], gamma)
    glUniform1f(_locations[b'solid_leaves'], 1.0 if solid_leaves else 0.0)


def end():
    glUseProgram(0)
