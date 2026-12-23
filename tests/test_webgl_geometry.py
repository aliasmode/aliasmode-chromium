"""With --fingerprint-noise a WebGL vertex lands a fraction of a pixel off, per profile (0186).

So two profiles on one computer draw the same scene a little differently. What is the same on every
computer stays exact: a picture copied over the whole viewport, a shape on whole pixels, gl_Position
as transform feedback captures it, and the shader text, uniforms and limits a page can read.
"""

from __future__ import annotations

import sys

import pytest

import harness

# On a Linux host the browser draws WebGL with OpenGL where there is a GPU. Vulkan (SwiftShader),
# the fallback with no GPU, moves the viewport instead, and so does Metal.
OPENGL = ("--use-gl=angle", "--use-angle=gl-egl")

DRAW = """() => {
    const W = 160, H = 96;
    const make = (type, options) => {
        const canvas = document.createElement('canvas');
        canvas.width = W; canvas.height = H;
        return canvas.getContext(type, {antialias: false, preserveDrawingBuffer: true, ...options});
    };
    const link = (gl, vertex, fragment, capture) => {
        const program = gl.createProgram();
        const shaders = [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]].map(([type, source]) => {
            const shader = gl.createShader(type);
            gl.shaderSource(shader, source); gl.compileShader(shader); gl.attachShader(program, shader);
            return shader;
        });
        if (capture) gl.transformFeedbackVaryings(program, [capture], gl.SEPARATE_ATTRIBS);
        gl.bindAttribLocation(program, 0, 'p'); gl.linkProgram(program); gl.useProgram(program);
        return {program, vertex: shaders[0], linked: gl.getProgramParameter(program, gl.LINK_STATUS)};
    };
    const draw = (gl, mode, points) => {
        gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(points), gl.STATIC_DRAW);
        gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
        gl.drawArrays(mode, 0, points.length / 2);
    };
    const read = (gl) => {
        const pixels = new Uint8Array(W * H * 4);
        gl.readPixels(0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
        return pixels;
    };
    const hash = (bytes) => { let h = 0x811c9dc5; for (const b of bytes) h = Math.imul(h ^ b, 0x01000193); return h >>> 0; };
    if (!make('webgl')) return null;

    const VERTEX = 'attribute vec2 p; varying vec2 u; void main() { u = p * .5 + .5; gl_Position = vec4(p, 0., 1.); }';
    const COPY = 'precision highp float; varying vec2 u; uniform sampler2D s; void main() { gl_FragColor = texture2D(s, u); }';
    const COLOURS = 'precision mediump float; varying vec2 u; void main() { gl_FragColor = vec4(u, 0., 1.); }';
    const FLAT = 'void main() { gl_FragColor = vec4(1., .4, .2, 1.); }';
    let seed = 7;
    const picture = new Uint8Array(W * H * 4).map((_, i) =>
        i % 4 === 3 ? 255 : (seed = (seed * 1103515245 + 12345) & 0x7fffffff) >> 16 & 255);
    const out = {copies: {}, shapes: {}, scenes: {}};

    const QUAD = [-1, -1, 1, -1, -1, 1, 1, 1], TRIANGLE = [-1, -1, 3, -1, -1, 3];
    for (const antialias of [false, true]) for (const filter of ['NEAREST', 'LINEAR'])
        for (const [name, points] of [['quad', QUAD], ['triangle', TRIANGLE]]) {
            const gl = make('webgl', {antialias});
            link(gl, VERTEX, COPY);
            gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
            gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, W, H, 0, gl.RGBA, gl.UNSIGNED_BYTE, picture);
            for (const [key, value] of [['MIN_FILTER', filter], ['MAG_FILTER', filter], ['WRAP_S', 'CLAMP_TO_EDGE'], ['WRAP_T', 'CLAMP_TO_EDGE']])
                gl.texParameteri(gl.TEXTURE_2D, gl[`TEXTURE_${key}`], gl[value]);
            draw(gl, points === QUAD ? gl.TRIANGLE_STRIP : gl.TRIANGLES, points);
            out.copies[`${name} ${filter}${antialias ? ' antialias' : ''}`] = read(gl).filter((v, i) => v !== picture[i]).length;
        }

    // A flat rectangle on whole pixels, 40..120 by 24..72, covers those pixels and no other.
    for (const antialias of [false, true]) {
        const gl = make('webgl', {antialias});
        link(gl, VERTEX, FLAT);
        draw(gl, gl.TRIANGLE_STRIP, [-.5, -.5, .5, -.5, -.5, .5, .5, .5]);
        const pixels = read(gl);
        let off = 0;
        for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
            const inside = x >= 40 && x < 120 && y >= 24 && y < 72, i = (y * W + x) * 4;
            if (pixels[i] !== (inside ? 255 : 0) || pixels[i + 1] !== (inside ? 102 : 0) || pixels[i + 3] !== (inside ? 255 : 0)) off++;
        }
        out.shapes[antialias ? 'antialias' : 'plain'] = off;
    }

    for (const [name, points] of [['triangle', [-.2, -.9, .4, -.26, 0, .7321]], ['wide triangle', [-1, -1, 1, -1, 0, 1]]])
        for (const antialias of [false, true]) {
            const gl = make('webgl', {antialias});
            link(gl, VERTEX, COLOURS);
            draw(gl, gl.TRIANGLES, points);
            out.scenes[name + (antialias ? ' antialias' : '')] = hash(read(gl));
        }

    {
        const gl = make('webgl'), {program, vertex} = link(gl, VERTEX, COPY), debug = gl.getExtension('WEBGL_debug_shaders');
        draw(gl, gl.TRIANGLE_STRIP, QUAD);
        out.uniforms = gl.getProgramParameter(program, gl.ACTIVE_UNIFORMS);
        out.source = gl.getShaderSource(vertex) === VERTEX;
        out.translated = debug ? debug.getTranslatedShaderSource(vertex) : '';
        const vectors = gl.getParameter(gl.MAX_VERTEX_UNIFORM_VECTORS);
        out.full = link(gl, `attribute vec2 p; varying vec2 u; uniform vec4 a[${vectors}]; void main() { u = p; vec4 t = vec4(0.);
            for (int i = 0; i < ${vectors}; i++) t += a[i]; gl_Position = vec4(p, 0., 1.) + t; }`, COLOURS).linked;
    }
    const gl = make('webgl2');
    if (gl) {
        const points = [-.2, -.9, .4, -.26, 0, .7321];
        link(gl, '#version 300 es\\nin vec2 p; void main() { gl_Position = vec4(p, 0., 1.); }',
             '#version 300 es\\nprecision mediump float; out vec4 c; void main() { c = vec4(1.); }', 'gl_Position');
        const target = gl.createBuffer();
        gl.bindTransformFeedback(gl.TRANSFORM_FEEDBACK, gl.createTransformFeedback());
        gl.bindBufferBase(gl.TRANSFORM_FEEDBACK_BUFFER, 0, target);
        gl.bufferData(gl.TRANSFORM_FEEDBACK_BUFFER, 48, gl.STREAM_READ);
        gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(points), gl.STATIC_DRAW);
        gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
        gl.beginTransformFeedback(gl.TRIANGLES); gl.drawArrays(gl.TRIANGLES, 0, 3); gl.endTransformFeedback();
        const captured = new Float32Array(12);
        gl.getBufferSubData(gl.TRANSFORM_FEEDBACK_BUFFER, 0, captured);
        out.captured = points.filter((v, i) => captured[(i >> 1) * 4 + i % 2] !== Math.fround(v)).length;
    }
    return out;
}"""


@pytest.fixture(scope="module")
def drawn(pytestconfig, binary):
    if sys.platform == "darwin":
        pytest.skip("Metal moves the viewport")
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
        pytest.skip("no WebGL on Direct3D 11 or OpenGL on this host")
    return seen


@pytest.mark.parametrize("profile", ["first", "second", "without"])
def test_what_is_the_same_everywhere_stays_exact(drawn, profile, record):
    result = drawn[profile]
    record.update({**result, "translated": len(result["translated"])})
    assert not any(result["copies"].values())
    assert not any(result["shapes"].values())
    assert result["captured"] == 0
    assert result["source"] and result["full"] and result["uniforms"] == 1


def test_a_scene_varies_per_profile(drawn, record):
    record.update({name: result["scenes"] for name, result in drawn.items()})
    assert drawn["first"]["scenes"] == drawn["again"]["scenes"]
    for scene, value in drawn["first"]["scenes"].items():
        assert len({value, drawn["second"]["scenes"][scene], drawn["without"]["scenes"][scene]}) == 3, scene


def test_the_shader_text_does_not_show_it(drawn):
    assert drawn["first"]["translated"] == drawn["without"]["translated"] != ""
