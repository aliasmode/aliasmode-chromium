"""With --fingerprint-noise a WebGL vertex lands a fraction of a pixel off, per profile (0186).

So two profiles on one computer draw the same scene a little differently. What every computer draws
alike stays exact: a picture copied over the whole viewport, tiles and parts of a texture, shapes on
whole and half pixels, one shape at two places, two triangles in one call and in two, gl_Position as
transform feedback captures it, and the shader text, uniforms and limits a page can read.
"""

from __future__ import annotations

import sys

import pytest

import harness

# On a Linux host the browser draws WebGL with OpenGL where there is a GPU. SwiftShader, the fallback
# with no GPU, is a renderer no profile shows, and moves nothing.
OPENGL = ("--use-gl=angle", "--use-angle=gl-egl")

DRAW = """() => {
    const W = 160, H = 96, out = {exact: {}, grid: {}};
    const open = (width, height, antialias) => {
        const canvas = document.createElement('canvas');
        canvas.width = width; canvas.height = height;
        return canvas.getContext('webgl2', {antialias, preserveDrawingBuffer: true});
    };
    const link = (gl, vertex, fragment, captured) => {
        const program = gl.createProgram();
        const shaders = [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]].map(([type, source]) => {
            const shader = gl.createShader(type);
            gl.shaderSource(shader, '#version 300 es\\n' + source); gl.compileShader(shader); gl.attachShader(program, shader);
            return shader;
        });
        if (captured) gl.transformFeedbackVaryings(program, [captured], gl.SEPARATE_ATTRIBS);
        gl.bindAttribLocation(program, 0, 'p'); gl.linkProgram(program); gl.useProgram(program);
        return {program, vertex: shaders[0], linked: gl.getProgramParameter(program, gl.LINK_STATUS)};
    };
    const vertices = (gl, points) => {
        gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(points), gl.STATIC_DRAW);
        gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    };
    const read = (gl) => {
        const {width, height} = gl.canvas, pixels = new Uint8Array(width * height * 4);
        gl.readPixels(0, 0, width, height, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
        return pixels;
    };
    const differs = (a, b) => a.filter((v, i) => v !== b[i]).length;
    const hash = (bytes) => { let h = 0x811c9dc5; for (const b of bytes) h = Math.imul(h ^ b, 0x01000193); return h >>> 0; };
    if (!open(1, 1, false)) return null;

    const VERTEX = 'in vec2 p; out vec2 u; void main() { u = p * .5 + .5; gl_Position = vec4(p, 0., 1.); }';
    const COPY = 'precision highp float; in vec2 u; uniform sampler2D s; out vec4 c; void main() { c = texture(s, u); }';
    const COLOURS = 'precision highp float; in vec2 u; out vec4 c; void main() { c = vec4(u, .5, 1.); }';
    const FLAT = 'precision highp float; out vec4 c; void main() { c = vec4(1., .4, .2, 1.); }';
    let seed = 7;
    const picture = new Uint8Array(W * H * 4).map((_, i) =>
        i % 4 === 3 ? 255 : (seed = (seed * 1103515245 + 12345) & 0x7fffffff) >> 16 & 255);
    const scene = (width, height, antialias, vertex, fragment, points, mode, filter) => {
        const gl = open(width, height, antialias);
        link(gl, vertex, fragment);
        if (filter) {
            gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
            gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, W, H, 0, gl.RGBA, gl.UNSIGNED_BYTE, picture);
            for (const [key, value] of [['MIN_FILTER', filter], ['MAG_FILTER', filter], ['WRAP_S', 'CLAMP_TO_EDGE'], ['WRAP_T', 'CLAMP_TO_EDGE']])
                gl.texParameteri(gl.TEXTURE_2D, gl[`TEXTURE_${key}`], gl[value]);
        }
        vertices(gl, points);
        gl.drawArrays(gl[mode], 0, points.length / 2);
        return read(gl);
    };

    // A picture over the whole viewport.
    const QUAD = [-1, -1, 1, -1, -1, 1, 1, 1], TRIANGLE = [-1, -1, 3, -1, -1, 3];
    for (const antialias of [false, true]) for (const filter of ['NEAREST', 'LINEAR'])
        for (const [name, points] of [['quad', QUAD], ['triangle', TRIANGLE]])
            out.exact[`${name} ${filter}${antialias ? ' antialias' : ''}`] =
                differs(scene(W, H, antialias, VERTEX, COPY, points, 'TRIANGLE_STRIP', filter), picture);

    // Shapes on the pixel grid, their corners in pixels.
    const box = (left, bottom, right, top) => [left, bottom, right, bottom, left, top, left, top, right, bottom, right, top];
    const tiles = [0, 1, 2, 3, 4, 5, 6, 7].flatMap((i) => box(i % 4 * 40, (i >> 2) * 48, i % 4 * 40 + 40, (i >> 2) * 48 + 48));
    for (const antialias of [false, true])
        for (const [name, width, height, fragment, points, filter] of [
            ['tiles', W, H, COPY, tiles, 'LINEAR'],
            ['part of a picture', W, H, COPY, box(37, 21, 101, 69), 'LINEAR'],
            ['whole pixels', W, H, COLOURS, box(40, 24, 104, 72)],
            ['half pixels', W, H, COLOURS, box(20.5, 10.5, 90.5, 60.5)],
            ['rows through pixel centres', 300, 150, FLAT, box(15, 7.5, 285, 142.5)],
            ['diagonals', W, H, FLAT, [16, 16, 80, 16, 16, 80, 90, 90, 150, 90, 90, 30]],
        ]) {
            const pixels = scene(width, height, antialias, VERTEX, fragment,
                                 points.map((v, i) => v / (i % 2 ? height : width) * 2 - 1), 'TRIANGLES', filter);
            out.grid[name + (antialias ? ' antialias' : '')] = hash(pixels);
            if (name === 'tiles') out.exact[name + (antialias ? ' antialias' : '')] = differs(pixels, picture);
        }

    // One shape at two places a whole number of pixels apart.
    for (const antialias of [false, true]) {
        const [one, two] = [[5, 3], [78, 41]].map(([left, bottom]) => {
            const pixels = scene(W, H, antialias,
                `in vec2 p; out vec2 u; void main() { u = p / 48.; gl_Position = vec4((p + vec2(${left}., ${bottom}.)) / vec2(80., 48.) - 1., 0., 1.); }`,
                COLOURS, [3.3, 2.71, 40.62, 9.12, 17.9, 37.45, 17.9, 37.45, 40.62, 9.12, 44.2, 44.9], 'TRIANGLES');
            return Array.from({length: 48}, (_, y) => Array.from(pixels.subarray(((bottom + y) * W + left) * 4, ((bottom + y) * W + left + 48) * 4))).flat();
        });
        // Stock Chrome also gives a pixel here and there a colour one step away, so only more than that counts.
        out.exact['one shape at two places' + (antialias ? ' antialias' : '')] = one.filter((v, i) => Math.abs(v - two[i]) > 1).length;
    }

    // Two triangles in one call, in two calls, and as one instance.
    for (const antialias of [false, true]) for (const [name, points] of [
        ['between pixels', [-.9, -.8, .7, -.6, -.2, .9, .9, .9, .8, -.5, .1, .8]],
        ['on whole pixels', [16, 16, 80, 16, 16, 80, 90, 90, 150, 90, 90, 30].map((v, i) => v / (i % 2 ? H : W) * 2 - 1)],
    ]) {
        const [one, two, instance] = [
            (gl) => gl.drawArrays(gl.TRIANGLES, 0, 6),
            (gl) => { gl.drawArrays(gl.TRIANGLES, 0, 3); gl.drawArrays(gl.TRIANGLES, 3, 3); },
            (gl) => gl.drawArraysInstanced(gl.TRIANGLES, 0, 6, 1),
        ].map((draw) => {
            const gl = open(W, H, antialias);
            link(gl, VERTEX, COLOURS); vertices(gl, points); draw(gl);
            return read(gl);
        });
        out.exact[`one call and two, ${name}${antialias ? ' antialias' : ''}`] = differs(one, two) + differs(one, instance);
    }

    // The scenes pages draw to tell computers apart, some with corners on whole pixels, and one in perspective.
    const POINTS = [-.2, -.9, .4, -.26, 0, .732134444], LINES = [-.9, -.7, .8, -.7, 0, .5];
    const FAN = [0, 0, ...Array.from({length: 60}, (_, i) => [.5 * Math.cos(i / 9), .5 * Math.sin(i / 9)]).flat()];
    const PERSPECTIVE = 'in vec2 p; out vec2 u; void main() { u = p * .5 + .5; gl_Position = vec4(p.x * 1.2, p.y * 2.4 + .1, .9, 1.9 + p.x * .7); }';
    out.scenes = Object.fromEntries([
        ['triangle', 300, 150, VERTEX, POINTS, 'TRIANGLE_STRIP'],
        ['triangle on whole pixels', 300, 300, VERTEX, [-.2, -.9, .4, -.26, 0, .8], 'TRIANGLE_STRIP'],
        ['wide triangle', W, H, VERTEX, [-1, -1, 1, -1, 0, 1], 'TRIANGLES'],
        ['strip', 300, 150, VERTEX, LINES, 'TRIANGLE_STRIP'],
        ['lines', 300, 150, VERTEX, LINES, 'LINE_LOOP'],
        ['fan', 256, 128, VERTEX, FAN, 'TRIANGLE_FAN'],
        ['perspective', 256, 256, PERSPECTIVE, QUAD.map((v) => v * .6), 'TRIANGLE_STRIP'],
    ].map(([name, width, height, vertex, points, mode]) => [name, hash(scene(width, height, true, vertex, COLOURS, points, mode))]));

    // What a program tells about itself.
    const gl = open(W, H, false), {program, vertex} = link(gl, VERTEX, FLAT, 'gl_Position');
    out.uniforms = gl.getProgramParameter(program, gl.ACTIVE_UNIFORMS);
    out.source = gl.getShaderSource(vertex) === '#version 300 es\\n' + VERTEX;
    out.translated = gl.getExtension('WEBGL_debug_shaders')?.getTranslatedShaderSource(vertex) ?? '';
    vertices(gl, POINTS);
    gl.bindTransformFeedback(gl.TRANSFORM_FEEDBACK, gl.createTransformFeedback());
    gl.bindBufferBase(gl.TRANSFORM_FEEDBACK_BUFFER, 0, gl.createBuffer());
    gl.bufferData(gl.TRANSFORM_FEEDBACK_BUFFER, 48, gl.STREAM_READ);
    gl.beginTransformFeedback(gl.TRIANGLES); gl.drawArrays(gl.TRIANGLES, 0, 3); gl.endTransformFeedback();
    const captured = new Float32Array(12);
    gl.getBufferSubData(gl.TRANSFORM_FEEDBACK_BUFFER, 0, captured);
    out.exact.captured = POINTS.filter((v, i) => captured[(i >> 1) * 4 + i % 2] !== Math.fround(v)).length;
    const vectors = gl.getParameter(gl.MAX_VERTEX_UNIFORM_VECTORS);
    out.full = link(gl, `in vec2 p; uniform vec4 a[${vectors}]; void main() { vec4 t = vec4(0.);
        for (int i = 0; i < ${vectors}; i++) t += a[i]; gl_Position = vec4(p, 0., 1.) + t; }`, FLAT).linked;
    return out;
}"""


@pytest.fixture(scope="module")
def drawn(pytestconfig, binary):
    import apostate

    args = ["--ignore-gpu-blocklist", *(OPENGL if sys.platform.startswith("linux") else ())]
    seen = {}
    for name, seed, extra in (("first", "42", ["--fingerprint-noise"]), ("again", "42", ["--fingerprint-noise"]),
                              ("second", "1337", ["--fingerprint-noise"]), ("without", "42", [])):
        browser = apostate.launch(fingerprint=seed, fingerprint_platform="windows", geoip=False, locale=harness.LOCALE,
                                  timezone=harness.TIMEZONE, headless=not pytestconfig.getoption("--headed"),
                                  binary_path=binary, args=[*args, *extra])
        try:
            seen[name] = browser.new_page().evaluate(DRAW)
        finally:
            browser.close()
    if not seen["without"]:
        pytest.skip("no WebGL on this host")
    return seen


@pytest.mark.parametrize("profile", ["first", "second", "without"])
def test_what_every_computer_draws_alike_stays_exact(drawn, profile, record):
    result = drawn[profile]
    record.update({**result, "translated": len(result["translated"])})
    assert not {name: count for name, count in result["exact"].items() if count}
    assert result["grid"] == drawn["without"]["grid"]
    assert result["source"] and result["full"] and result["uniforms"] == 0


def test_a_scene_varies_per_profile(drawn, record):
    record.update({name: result["scenes"] for name, result in drawn.items()})
    assert drawn["first"]["scenes"] == drawn["again"]["scenes"]
    for scene, value in drawn["first"]["scenes"].items():
        assert len({value, drawn["second"]["scenes"][scene], drawn["without"]["scenes"][scene]}) == 3, scene


def test_the_shader_text_does_not_show_it(drawn):
    assert drawn["first"]["translated"] == drawn["without"]["translated"] != ""
