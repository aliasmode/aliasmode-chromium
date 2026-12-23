"""What the browser claims it also does: limits are enforced, and answers are the ones Chrome gives.

A WebGL limit a page reads is where the browser stops: one more varying, fragment uniform or pixel is
refused (0187). WebCodecs offers no software HEVC decoder, because Chrome has none (0182). A compressor
that is set to change nothing gives the same number in every profile, as in every Chrome (0167).
"""

from __future__ import annotations

import pytest

import harness

PROBE = """async () => {
    const out = {limits: {}};
    const gl = document.createElement('canvas').getContext('webgl2');
    if (gl) {
        const links = (vertex, fragment) => {
            const program = gl.createProgram();
            for (const [type, source] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]]) {
                const shader = gl.createShader(type);
                gl.shaderSource(shader, '#version 300 es\\nprecision highp float;\\n' + source);
                gl.compileShader(shader); gl.attachShader(program, shader);
            }
            gl.linkProgram(program);
            return gl.getProgramParameter(program, gl.LINK_STATUS);
        };
        const varyings = (count) => {
            const names = Array.from({length: count}, (_, i) => `v${i}`);
            return links(names.map((n) => `out vec4 ${n};`).join('') + `void main() { ${names.map((n, i) => `${n} = vec4(${i}.);`).join('')} gl_Position = vec4(0.); }`,
                         names.map((n) => `in vec4 ${n};`).join('') + `out vec4 c; void main() { c = ${names.join(' + ')}; }`);
        };
        const uniforms = (count) => links('void main() { gl_Position = vec4(0.); }',
            `uniform vec4 u[${count}]; out vec4 c; void main() { vec4 t = vec4(0.); for (int i = 0; i < ${count}; i++) t += u[i]; c = t; }`);
        const holds = (size, make) => { while (gl.getError()) {} make(size); return gl.getError() === gl.NO_ERROR; };
        const texture = (width) => { gl.bindTexture(gl.TEXTURE_2D, gl.createTexture()); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, width, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, null); };
        const buffer = (width) => { gl.bindRenderbuffer(gl.RENDERBUFFER, gl.createRenderbuffer()); gl.renderbufferStorage(gl.RENDERBUFFER, gl.RGBA8, width, 1); };
        for (const [name, test] of [
            ['MAX_VARYING_VECTORS', varyings],
            ['MAX_FRAGMENT_UNIFORM_VECTORS', uniforms],
            ['MAX_TEXTURE_SIZE', (size) => holds(size, texture)],
            ['MAX_RENDERBUFFER_SIZE', (size) => holds(size, buffer)],
        ]) {
            const limit = gl.getParameter(gl[name]);
            out.limits[name] = [limit, test(limit), test(limit + 1)];
        }
    }
    const config = {codec: 'hvc1.1.6.L93.B0', codedWidth: 640, codedHeight: 360, hardwareAcceleration: 'prefer-software'};
    out.hevc = (await VideoDecoder.isConfigSupported(config)).supported;
    out.configured = await new Promise((resolve) => {
        const decoder = new VideoDecoder({output: () => {}, error: (e) => resolve(e.name)});
        decoder.configure(config);
        decoder.flush().then(() => resolve('decodes'), (e) => resolve(e.name));
    });
    const context = new OfflineAudioContext(1, 4096, 44100), buffer = context.createBuffer(1, 4096, 44100);
    buffer.getChannelData(0).fill(.5);
    const source = new AudioBufferSourceNode(context, {buffer});
    source.connect(new DynamicsCompressorNode(context, {threshold: 0, knee: 0, ratio: 1})).connect(context.destination);
    source.start();
    out.neutral = (await context.startRendering()).getChannelData(0)[4000];
    out.audio = ['audio/wav', 'audio/ogg'].map((type) => new Audio().canPlayType(type));
    return out;
}"""


@pytest.fixture(scope="module", params=["windows", "macos", "linux"])
def answers(request, pytestconfig, binary):
    import apostate

    seen = {}
    for name, seed, extra in (("first", "42", ["--fingerprint-noise=2"]), ("second", "1337", ["--fingerprint-noise=2"]),
                              ("without", "42", [])):
        browser = apostate.launch(fingerprint=seed, fingerprint_platform=request.param, geoip=False, locale=harness.LOCALE,
                                  timezone=harness.TIMEZONE, headless=not pytestconfig.getoption("--headed"),
                                  binary_path=binary, args=["--ignore-gpu-blocklist", *extra])
        try:
            page = browser.new_page()
            page.route("https://probe.test/", lambda route: route.fulfill(content_type="text/html", body="<!doctype html>"))
            page.goto("https://probe.test/")
            seen[name] = page.evaluate(PROBE)
        finally:
            browser.close()
    return seen


def test_a_limit_is_where_the_browser_stops(answers, record):
    limits = answers["without"]["limits"]
    record.update(limits)
    if not limits:
        pytest.skip("no WebGL on this host")
    for name, (limit, at_the_limit, above_it) in limits.items():
        assert at_the_limit and not above_it, (name, limit)


def test_no_software_hevc_decoder(answers, record):
    record.update({name: [seen["hevc"], seen["configured"]] for name, seen in answers.items()})
    for seen in answers.values():
        assert seen["hevc"] is False
        assert seen["configured"] == "OperationError"


def test_a_neutral_compressor_is_the_same_everywhere(answers, record):
    record.update({name: seen["neutral"] for name, seen in answers.items()})
    assert len({seen["neutral"] for seen in answers.values()}) == 1
    assert answers["without"]["audio"] == ["maybe", "maybe"]
