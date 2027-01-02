"""What the browser claims it also does: limits are enforced, and answers are the ones Chrome gives.

A WebGL limit a page reads is where the browser stops: one more varying, fragment uniform, texture unit, texel
of offset, uniform block or pixel is refused, and a shader has the same numbers as constants (0187). A pixel has as many samples as the claimed card lists (0252). A page
that refuses slow drawing gets a context, because the claimed card is fast (0268). WebCodecs offers no software HEVC decoder, because Chrome has
none, and decodes no HEVC that it calls unsupported (0182). A sound that a page computes gives the same
number in every profile, as in every Chrome. The request for a page names the pixel ratio that the page
reads (0219).
"""

from __future__ import annotations

import sys

import pytest

import harness

PROBE = """async () => {
    const out = {limits: {}};
    const gl = document.createElement('canvas').getContext('webgl2');
    if (gl) {
        const linked = (vertex, fragment) => {
            const program = gl.createProgram();
            for (const [type, source] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]]) {
                const shader = gl.createShader(type);
                gl.shaderSource(shader, '#version 300 es\\nprecision highp float;\\n' + source);
                gl.compileShader(shader); gl.attachShader(program, shader);
            }
            gl.linkProgram(program);
            return program;
        };
        const links = (vertex, fragment) => gl.getProgramParameter(linked(vertex, fragment), gl.LINK_STATUS);
        const varyings = (count) => {
            const names = Array.from({length: count}, (_, i) => `v${i}`);
            return links(names.map((n) => `out vec4 ${n};`).join('') + `void main() { ${names.map((n, i) => `${n} = vec4(${i}.);`).join('')} gl_Position = vec4(0.); }`,
                         names.map((n) => `in vec4 ${n};`).join('') + `out vec4 c; void main() { c = ${names.join(' + ')}; }`);
        };
        const uniforms = (count) => links('void main() { gl_Position = vec4(0.); }',
            `uniform vec4 u[${count}]; out vec4 c; void main() { vec4 t = vec4(0.); for (int i = 0; i < ${count}; i++) t += u[i]; c = t; }`);
        const textures = (count) => [Array.from({length: count}, (_, i) => `uniform sampler2D s${i};`).join(''),
            Array.from({length: count}, (_, i) => `texture(s${i}, vec2(0.))`).join(' + ')];
        const blocks = (count) => [Array.from({length: count}, (_, i) => `uniform B${i} { vec4 b${i}; };`).join(''),
            Array.from({length: count}, (_, i) => `b${i}`).join(' + ')];
        const inVertex = ([names, sum]) => links(`${names} void main() { gl_Position = ${sum}; }`, 'out vec4 c; void main() { c = vec4(1.); }');
        const inFragment = ([names, sum]) => links('void main() { gl_Position = vec4(0.); }', `${names} out vec4 c; void main() { c = ${sum}; }`);
        const holds = (size, make) => { while (gl.getError()) {} make(size); return gl.getError() === gl.NO_ERROR; };
        const texture = (width) => { gl.bindTexture(gl.TEXTURE_2D, gl.createTexture()); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, width, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, null); };
        const buffer = (width) => { gl.bindRenderbuffer(gl.RENDERBUFFER, gl.createRenderbuffer()); gl.renderbufferStorage(gl.RENDERBUFFER, gl.RGBA8, width, 1); };
        const offset = (texels) => inFragment(['uniform sampler2D s;', `textureOffset(s, vec2(0.), ivec2(${texels}, 0))`]);
        const sampler = linked('void main() { gl_Position = vec4(0.); }', 'uniform sampler2D s; out vec4 c; void main() { c = texture(s, vec2(0.)); }');
        const unit = (number) => { gl.useProgram(sampler); gl.uniform1i(gl.getUniformLocation(sampler, 's'), number); };
        for (const [name, test] of [
            ['MAX_VARYING_VECTORS', varyings],
            ['MAX_FRAGMENT_UNIFORM_VECTORS', uniforms],
            ['MAX_VERTEX_UNIFORM_VECTORS', (count) => links(`uniform vec4 u[${count}]; void main() { gl_Position = u[int(u[0].x)]; }`, 'out vec4 c; void main() { c = vec4(1.); }')],
            ['MAX_VERTEX_TEXTURE_IMAGE_UNITS', (count) => inVertex(textures(count))],
            ['MAX_TEXTURE_IMAGE_UNITS', (count) => inFragment(textures(count))],
            ['MAX_VERTEX_UNIFORM_BLOCKS', (count) => inVertex(blocks(count))],
            ['MAX_FRAGMENT_UNIFORM_BLOCKS', (count) => inFragment(blocks(count))],
            ['MAX_COMBINED_TEXTURE_IMAGE_UNITS', (count) => holds(count - 1, unit)],
            ['MIN_PROGRAM_TEXEL_OFFSET', offset],
            ['MAX_PROGRAM_TEXEL_OFFSET', offset],
            ['MAX_TEXTURE_SIZE', (size) => holds(size, texture)],
            ['MAX_RENDERBUFFER_SIZE', (size) => holds(size, buffer)],
        ]) {
            const limit = gl.getParameter(gl[name]);
            out.limits[name] = [limit, test(limit), test(limit + Math.sign(limit))];
        }
        // An array has an element when the shader's constant is the number that the page reads.
        out.constants = [
            ['VertexAttribs', 'MAX_VERTEX_ATTRIBS'], ['VertexUniformVectors', 'MAX_VERTEX_UNIFORM_VECTORS'],
            ['VertexOutputVectors', 'MAX_VERTEX_OUTPUT_COMPONENTS', 4], ['FragmentInputVectors', 'MAX_FRAGMENT_INPUT_COMPONENTS', 4],
            ['VertexTextureImageUnits', 'MAX_VERTEX_TEXTURE_IMAGE_UNITS'], ['CombinedTextureImageUnits', 'MAX_COMBINED_TEXTURE_IMAGE_UNITS'],
            ['TextureImageUnits', 'MAX_TEXTURE_IMAGE_UNITS'], ['FragmentUniformVectors', 'MAX_FRAGMENT_UNIFORM_VECTORS'],
            ['DrawBuffers', 'MAX_DRAW_BUFFERS'], ['ProgramTexelOffset', 'MAX_PROGRAM_TEXEL_OFFSET'],
        ].filter(([name, limit, components = 1]) => !links('void main() { gl_Position = vec4(0.); }',
            `out vec4 c; void main() { float a[gl_Max${name} == ${gl.getParameter(gl[limit]) / components} ? 1 : 0]; a[0] = 1.; c = vec4(a[0]); }`))
            .map(([name]) => `gl_Max${name}`);
        // How many samples a pixel of each format may have, and a square drawn with each of the counts.
        const samples = (format) => [...gl.getInternalformatParameter(gl.RENDERBUFFER, gl[format], gl.SAMPLES)];
        const framebuffer = (count) => {
            gl.bindFramebuffer(gl.FRAMEBUFFER, gl.createFramebuffer()); gl.bindRenderbuffer(gl.RENDERBUFFER, gl.createRenderbuffer());
            gl.renderbufferStorageMultisample(gl.RENDERBUFFER, count, gl.RGBA8, 8, 8);
            gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.RENDERBUFFER, gl.getParameter(gl.RENDERBUFFER_BINDING));
            return gl.getParameter(gl.FRAMEBUFFER_BINDING);
        };
        while (gl.getError()) {}
        out.samples = {card: gl.getParameter(gl.getExtension('WEBGL_debug_renderer_info').UNMASKED_RENDERER_WEBGL), most: gl.getParameter(gl.MAX_SAMPLES),
            counts: Object.fromEntries(['RGBA8', 'RGB565', 'R8', 'SRGB8_ALPHA8', 'DEPTH24_STENCIL8'].map((format) => [format, samples(format)])),
            drawn: samples('RGBA8').map((count) => {
                const from = framebuffer(count), kept = gl.getRenderbufferParameter(gl.RENDERBUFFER, gl.RENDERBUFFER_SAMPLES);
                gl.clearColor(1, 0, .2, 1); gl.clear(gl.COLOR_BUFFER_BIT);
                const inFramebuffer = gl.getParameter(gl.SAMPLES), whole = gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE;
                const to = framebuffer(0), pixel = new Uint8Array(4);
                gl.bindFramebuffer(gl.READ_FRAMEBUFFER, from); gl.blitFramebuffer(0, 0, 8, 8, 0, 0, 8, 8, gl.COLOR_BUFFER_BIT, gl.NEAREST);
                gl.bindFramebuffer(gl.FRAMEBUFFER, to); gl.readPixels(4, 4, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel);
                return [count, kept, inFramebuffer, whole, gl.getError(), [...pixel]];
            })};
        // The shades along the edges of a white triangle: one sample can give black and white only.
        const triangle = gl.createProgram();
        for (const [type, source] of [
            [gl.VERTEX_SHADER, 'void main() { vec2 at = vec2[3](vec2(-.93, -.97), vec2(.95, -.41), vec2(-.37, .98))[gl_VertexID]; gl_Position = vec4(at, 0, 1); }'],
            [gl.FRAGMENT_SHADER, 'precision highp float; out vec4 color; void main() { color = vec4(1); }'],
        ]) {
            const shader = gl.createShader(type);
            gl.shaderSource(shader, '#version 300 es\\n' + source); gl.compileShader(shader); gl.attachShader(triangle, shader);
        }
        gl.linkProgram(triangle); gl.useProgram(triangle); gl.viewport(0, 0, 8, 8); gl.clearColor(0, 0, 0, 1);
        out.samples.shades = samples('RGBA8').map((count) => {
            const from = framebuffer(count), pixels = new Uint8Array(256);
            gl.clear(gl.COLOR_BUFFER_BIT); gl.drawArrays(gl.TRIANGLES, 0, 3);
            const to = framebuffer(0);
            gl.bindFramebuffer(gl.READ_FRAMEBUFFER, from); gl.blitFramebuffer(0, 0, 8, 8, 0, 0, 8, 8, gl.COLOR_BUFFER_BIT, gl.NEAREST);
            gl.bindFramebuffer(gl.FRAMEBUFFER, to); gl.readPixels(0, 0, 8, 8, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
            return [count, gl.getError(), new Set(pixels.filter((_, i) => i % 4 === 0)).size];
        });
    }
    out.hevc = {}; out.colours = {};
    for (const hardwareAcceleration of ['prefer-software', 'no-preference', 'prefer-hardware']) {
        const config = {codec: 'hvc1.1.6.L93.B0', codedWidth: 640, codedHeight: 360, hardwareAcceleration};
        const opened = (more) => new Promise((resolve) => {
            const decoder = new VideoDecoder({output: () => {}, error: (e) => resolve(e.name)});
            decoder.configure({...config, ...more});
            decoder.flush().then(() => resolve('decodes'), (e) => resolve(e.name));
        });
        out.hevc[hardwareAcceleration] = [(await VideoDecoder.isConfigSupported(config)).supported, await opened()];
        out.colours[hardwareAcceleration] = [await opened({colorSpace: {}}), await opened({colorSpace: {primaries: 'bt709', transfer: 'bt709', matrix: 'bt709'}})];
    }
    // Hardware codecs: what WebCodecs answers, what the media capabilities answer, and whether they work.
    out.hardware = {};
    const picture = (width, height, timestamp) => new VideoFrame(new Uint8Array(width * height * 4), {format: 'RGBA', codedWidth: width, codedHeight: height, timestamp});
    const encoded = (config) => new Promise((resolve) => {
        const encoder = new VideoEncoder({output: (chunk, data) => resolve([chunk, data.decoderConfig]), error: (e) => resolve(e.name)});
        encoder.configure(config);
        if (encoder.state !== 'configured') return;
        const frame = picture(config.width, config.height, 0);
        try { encoder.encode(frame, {keyFrame: true}); } catch (e) { resolve(e.name); }
        frame.close();
        encoder.flush().catch((e) => resolve(e.name));
    });
    for (const [type, codec] of [['video/mp4', 'avc1.42001f'], ['video/webm', 'vp8'], ['video/webm', 'vp09.00.10.08'], ['video/mp4', 'av01.0.04M.08'], ['video/mp4', 'hvc1.1.6.L93.B0']]) {
        const row = out.hardware[codec] = {sizes: {}};
        for (const [width, height] of [[1280, 720], [4096, 4096], [7680, 4320], [16384, 16384], [32, 32]]) {
            const {supported, powerEfficient} = await navigator.mediaCapabilities.decodingInfo({type: 'file', video: {contentType: `${type}; codecs="${codec}"`, width, height, bitrate: 1e6, framerate: 30}});
            row.sizes[`${width}x${height}`] = [(await VideoDecoder.isConfigSupported({codec, codedWidth: width, codedHeight: height, hardwareAcceleration: 'prefer-hardware'})).supported, powerEfficient, supported];
        }
        const config = {codec, width: 640, height: 480, bitrate: 5e5, framerate: 30};
        if (codec.startsWith('avc1')) config.avc = {format: 'annexb'};
        if (codec.startsWith('hvc1')) config.hevc = {format: 'annexb'};
        row.encodes = (await VideoEncoder.isConfigSupported({...config, hardwareAcceleration: 'prefer-hardware'})).supported;
        const made = await encoded({...config, hardwareAcceleration: 'prefer-hardware'});
        row.encoded = typeof made === 'string' ? made : 'a picture';
        row.layers = {};
        for (const scalabilityMode of codec.startsWith('avc1') ? ['L1T1', 'L1T2', 'L1T3'] : []) {
            const layered = {...config, scalabilityMode, hardwareAcceleration: 'prefer-hardware'};
            row.layers[scalabilityMode] = [(await VideoEncoder.isConfigSupported(layered)).supported, typeof await encoded(layered) !== 'string'];
        }
        const software = await encoded(config);
        if (typeof software === 'string') continue;
        const decoded = (hardwareAcceleration) => new Promise((resolve) => {
            const decoder = new VideoDecoder({output: (frame) => { resolve(`${frame.codedWidth}x${frame.codedHeight} ${frame.format}`); frame.close(); }, error: (e) => resolve(e.name)});
            decoder.configure({codec, codedWidth: 640, codedHeight: 480, hardwareAcceleration});
            if (decoder.state !== 'configured') return;
            decoder.decode(software[0]);
            decoder.flush().catch((e) => resolve(e.name));
        });
        row.decoded = await decoded('prefer-hardware');
        row.plain = await decoded('no-preference');
    }
    const context = new OfflineAudioContext(1, 4096, 44100), buffer = context.createBuffer(1, 4096, 44100);
    buffer.getChannelData(0).fill(.5);
    const source = new AudioBufferSourceNode(context, {buffer});
    source.connect(new DynamicsCompressorNode(context, {threshold: 0, knee: 0, ratio: 1})).connect(context.destination);
    source.start();
    out.neutral = (await context.startRendering()).getChannelData(0)[4000];
    const sound = new OfflineAudioContext(1, 5000, 44100), tone = sound.createOscillator(), press = sound.createDynamicsCompressor();
    tone.type = 'triangle'; tone.frequency.value = 10000;
    for (const [name, value] of [['threshold', -50], ['knee', 40], ['ratio', 12], ['attack', 0], ['release', 0.25]]) press[name].value = value;
    tone.connect(press); press.connect(sound.destination); tone.start(0);
    out.sound = (await sound.startRendering()).getChannelData(0).subarray(4500).reduce((sum, sample) => sum + Math.abs(sample), 0);
    out.audio = ['audio/wav', 'audio/ogg'].map((type) => new Audio().canPlayType(type));
    return out;
}"""


@pytest.fixture(scope="module", params=["windows", "macos", "linux"])
def answers(request, pytestconfig, binary):
    import apostate

    seen = {}
    opengl = ["--fingerprint-gpu-catalogue=2"] if request.param == "linux" else []
    for name, seed, extra in (("first", "42", ["--fingerprint-noise=2"]), ("second", "1337", ["--fingerprint-noise=2"]),
                              ("without", "42", opengl)):
        browser = apostate.launch(fingerprint=seed, fingerprint_platform=request.param, geoip=False, locale=harness.LOCALE,
                                  timezone=harness.TIMEZONE, headless=not pytestconfig.getoption("--headed"),
                                  binary_path=binary, args=["--ignore-gpu-blocklist", *extra])
        try:
            page = browser.new_page()
            requests = []

            def answer(route):
                requests.append(route.request.headers)
                route.fulfill(headers={"content-type": "text/html", "accept-ch": "Sec-CH-DPR, RTT, Downlink, ECT"}, body="<!doctype html>")

            page.route("https://probe.test/", answer)
            page.goto("https://probe.test/")
            seen[name] = page.evaluate(PROBE)
            page.goto("https://probe.test/")
            seen[name]["ratio"] = [requests[-1].get("sec-ch-dpr"), page.evaluate("String(devicePixelRatio)")]
            seen[name]["line"] = [[requests[-1].get(hint) for hint in ("ect", "rtt", "downlink")],
                                  page.evaluate("['effectiveType', 'rtt', 'downlink'].map((key) => String(navigator.connection[key]))")]
        finally:
            browser.close()
    return seen


def test_a_limit_is_where_the_browser_stops(answers, record):
    limits = answers["without"]["limits"]
    record.update(limits)
    if not limits:
        pytest.skip("no WebGL on this host")
    for name, (limit, at_the_limit, above_it) in limits.items():
        # Direct3D has 12 uniform blocks for a shader. A claimed Mac or Linux card says more there (0310).
        fewer = sys.platform == "win32" and limit > 12 and name.endswith("_UNIFORM_BLOCKS")
        assert at_the_limit != fewer and not above_it, (name, limit)
    assert answers["without"]["constants"] == []


@pytest.mark.parametrize("platform", ["windows", "macos", "linux"])
def test_a_page_that_refuses_slow_drawing_gets_a_context(server, binary, record, platform):
    """Started without the switches of Playwright, which allow slow drawing."""
    seen = harness.read_page(server, binary, "software.html", ["--fingerprint=42", f"--fingerprint-platform={platform}",
                             *(["--ignore-gpu-blocklist"] if sys.platform == "win32" else [])])
    record.update(renderer=seen["renderer"], context=seen["slow"])
    if not seen["renderer"]:
        pytest.skip("no WebGL on this host")
    assert seen["slow"]


def test_a_pixel_has_the_sample_counts_of_the_claimed_card(answers, record, request):
    """Direct3D 11 lists every power of two from 1, Metal and OpenGL start at 2 (0252). With each count the page gets its picture.

    One sample draws no smooth edge, also where this computer's card has no such count."""
    record.update({name: seen.get("samples") for name, seen in answers.items()})
    platform = request.node.callspec.params["answers"]
    of_another_system = not sys.platform.startswith({"windows": "win32", "macos": "darwin", "linux": "linux"}[platform])
    for samples in (seen["samples"] for seen in answers.values() if "samples" in seen):
        for format, counts in samples["counts"].items():
            assert counts == sorted(counts, reverse=True) and counts[0] == samples["most"], format
            if "OpenGL" in samples["card"]:
                assert counts == ([16, 8, 4, 2] if "Intel" in samples["card"] else [8, 4, 2]), format
            elif of_another_system and platform != "linux":
                assert counts == ([4, 2] if platform == "macos" else [16, 8, 4, 2, 1] if "Intel" in samples["card"] else [8, 4, 2, 1]), format
        for count, *seen in samples["drawn"]:
            assert seen == [count, count, True, 0, [255, 0, 51, 255]], count
        for count, error, shades in samples["shades"]:
            assert not error and (shades == 2 if count == 1 else shades > 2), (count, error, shades)


def test_hevc_is_decoded_where_it_is_claimed(answers, record):
    record.update({name: seen["hevc"] for name, seen in answers.items()})
    for seen in answers.values():
        assert seen["hevc"]["prefer-software"] == [False, "OperationError"]
        supported, configured = seen["hevc"]["no-preference"]
        assert supported or configured == "OperationError"
        # Only a card decodes it, so a page that asks for the card gets the same answer.
        assert seen["hevc"]["prefer-hardware"] == seen["hevc"]["no-preference"]
        # Nor do the colours change it: a page may leave some or all of them out.
        for wish, (_, configured) in seen["hevc"].items():
            assert seen["colours"][wish] == [configured] * 2, wish


def test_the_hardware_codecs_are_those_of_the_claimed_card(answers, record, request):
    record.update({name: seen["hardware"] for name, seen in answers.items()})
    platform = request.node.callspec.params["answers"]
    for seen in answers.values():
        for codec, row in seen["hardware"].items():
            for size, (asked, efficient, supported) in row["sizes"].items():
                assert asked == efficient, (codec, size)
                assert supported or not efficient, (codec, size)
            in_hardware = row["sizes"]["1280x720"][0]
            # A Qualcomm card decodes HEVC of this size.
            assert codec.startswith("hvc1") or not row["sizes"]["16384x16384"][0], codec
            if codec == "vp8" or platform == "linux":
                assert not in_hardware, codec
            elif not codec.startswith("av01"):
                assert in_hardware, codec
                assert row["sizes"]["4096x4096"][0], codec
                assert row["sizes"]["7680x4320"][0] == (codec.startswith("hvc1") or codec.startswith("vp09") and platform == "windows"), codec
                assert row["sizes"]["32x32"][0] == (codec.startswith("hvc1") and platform == "macos"), codec
            if "decoded" in row:
                # A card gives NV12. Only the software decoder of VP9 has a margin.
                picture = "640x480 NV12" if in_hardware else "704x480 I420" if codec.startswith("vp09") else "640x480 I420"
                # A virtual Mac names a decoder of AV1 that decodes nothing, in stock Chrome too.
                if not (codec.startswith("av01") and sys.platform == "darwin"):
                    assert (row["plain"], row["decoded"]) == (picture, picture if in_hardware else "OperationError"), codec
            assert (row["encoded"] == "a picture") == row["encodes"], codec
        assert seen["hardware"]["avc1.42001f"]["encodes"] == (platform != "linux")
        # The encoder of a Mac makes two time layers at most.
        most = {"windows": 3, "macos": 2, "linux": 0}[platform]
        assert list(seen["hardware"]["avc1.42001f"]["layers"].values()) == [[layer < most] * 2 for layer in range(3)]


def test_the_line_is_a_first_estimate_of_chrome(answers, record):
    """Real Chrome says 1.3 to 1.6 on a cable, 1.75 to 2.15 with several adapters and 2.4 to 2.9 on Wi-Fi in nearly every short visit.
    Chrome changes the value of a request and that of the page by two random factors, so they need not be the same."""
    record.update({name: seen["line"] for name, seen in answers.items()})
    for kind, round_trip, speed in (line for seen in answers.values() for line in seen["line"]):
        assert kind == "4g" and round_trip in ("50", "100", "150")
        assert any(low <= float(speed) <= high for low, high in ((1.3, 1.6), (1.75, 2.15), (2.4, 2.9))), speed


def test_a_page_request_names_the_ratio_of_the_page(answers, record):
    record.update({name: seen["ratio"] for name, seen in answers.items()})
    for in_the_request, on_the_page in (seen["ratio"] for seen in answers.values()):
        assert in_the_request == on_the_page


def test_a_neutral_compressor_is_the_same_everywhere(answers, record):
    record.update({name: seen["neutral"] for name, seen in answers.items()})
    assert len({seen["neutral"] for seen in answers.values()}) == 1
    assert answers["without"]["audio"] == ["maybe", "maybe"]


def test_a_computed_sound_is_the_same_everywhere(answers, record):
    """The sum that pages take of an oscillator behind a compressor. Computers with one kind of processor give one sum,
    so a sum of its own marks a profile: Fingerprint Pro called it tampering (tampering_ml_score 0.42 -> 0.996)."""
    record.update({name: seen["sound"] for name, seen in answers.items()})
    assert len({seen["sound"] for seen in answers.values()}) == 1
