"""Shader that lights the world.

Block vertices carry light instead of a color: red is block light, green is
sunlight and blue is the fixed shade of the corner. Combining them here lets
day and night change without rebuilding any mesh.
"""

from ctypes import POINTER, byref, c_char, cast, create_string_buffer, pointer

from pyglet.gl import *

# The least light there is, in the open world and in the Nether.
AMBIENT, NETHER_AMBIENT = 0.05, 0.32
TORCH_COLOR = (1.0, 0.88, 0.68)
MOON_COLOR = (0.13, 0.17, 0.27)

VERTEX = '''
#version 120
varying vec3 light;
varying vec2 uv;
varying float visibility;
void main() {
    gl_Position = ftransform();
    light = gl_Color.rgb;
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
varying vec3 light;
varying vec2 uv;
varying float visibility;
float curve(float level) { return level / (2.5 - 1.5 * level); }
void main() {
    vec4 color = texture2D(atlas, uv);
    vec3 sun = curve(light.g) * mix(vec3(%f, %f, %f), vec3(1.0), daylight);
    vec3 torch = curve(light.r) * vec3(%f, %f, %f);
    vec3 total = 1.0 - (1.0 - sun) * (1.0 - torch);
    color.rgb *= (total * (1.0 - ambient) + ambient) * light.b;
    gl_FragColor = vec4(mix(gl_Fog.color.rgb, color.rgb, visibility), color.a);
}
''' % (MOON_COLOR + TORCH_COLOR)

_program = None
_locations = {}


def _curve(level):
    return level / (2.5 - 1.5 * level)


def brightness(block, sky, daylight, ambient=AMBIENT):
    """Same formula as the shader, as one number, for mobs and items."""
    sun = _curve(sky / 15.0) * (sum(MOON_COLOR) / 3 * (1 - daylight) + daylight)
    torch = _curve(block / 15.0) * sum(TORCH_COLOR) / 3
    return (1 - (1 - sun) * (1 - torch)) * (1 - ambient) + ambient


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
    global _program
    if _program is None:
        _program = _build()
        for name in (b'daylight', b'ambient'):
            _locations[name] = glGetUniformLocation(_program, create_string_buffer(name))
    glUseProgram(_program)
    glUniform1f(_locations[b'daylight'], daylight)
    glUniform1f(_locations[b'ambient'], ambient)


def end():
    glUseProgram(0)
