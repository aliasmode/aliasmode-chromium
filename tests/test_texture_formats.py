"""The compressed textures that a claimed card lists work on every computer (0262).

An Apple chip and an Intel card on Linux read the textures of phones: ASTC, ETC1 and ETC2. The cards of most PCs do
not, and there the browser decodes them. The pictures and the errors are those of stock Chrome 160 on an Apple chip.
Google Chrome runs the tests too when CHROME_BIN names one, or google-chrome is on the PATH.
"""

from __future__ import annotations

import os
import shutil

import pytest

import harness

# The card, and whether it reads the textures of phones.
CARDS = {
    "macos-metal-apple-850a91233555": True,
    "linux-opengl-intel-a682033a6d72": True,
    "linux-opengl-amd-3476b4066098": False,
    "windows-d3d11-nvidia-0947761dfbe9": False,
}
PHONES = {"WEBGL_compressed_texture_astc", "WEBGL_compressed_texture_etc", "WEBGL_compressed_texture_etc1"}

ASTC, ETC, PUNCH = "4220755ffb97853a0747cb68fd39dc00", "4a4a2ef000000013", "4b286ef200000013"
ALPHA, EAC = "c051000000000000", "8042000000000fff"
# Extension, number and block of a format, then the 16 pixels and the colours that they name. A signed value v is drawn as v / 2 + 0.5.
FORMATS = {
    "astc 4x4": ("astc", 0x93B0, ASTC, "0000323003123332", "ddfea1ff e5f5a6ff edecaaff f4e3afff"),
    "astc 4x4 srgb": ("astc", 0x93D0, ASTC, "0000323003123332", "b8fd5bff c8e961ff d6d666ff e7c46dff"),
    "etc1": ("etc1", 0x8D64, ETC, "2211201100110011", "737351ff bcbcffff fbfbd9ff"),
    "rgb8": ("etc", 0x9274, ETC, "2211201100110011", "737351ff bcbcffff fbfbd9ff"),
    "srgb8": ("etc", 0x9275, ETC, "2211201100110011", "2c2c15ff 8080ffff f6f6b1ff"),
    "rgb8 a1": ("etc", 0x9276, PUNCH, "2200210011001100", "753b6cff 79589aff ffe0ffff"),
    "rgba8": ("etc", 0x9278, ALPHA + ETC, "2211201100110011", "737351b1 bcbcffb1 fbfbd9b1"),
    "srgb8 alpha8": ("etc", 0x9279, ALPHA + ETC, "2211201100110011", "2c2c15b1 8080ffb1 f6f6b1b1"),
    "r11": ("etc", 0x9270, EAC, "0001000100010001", "780000ff b00000ff"),
    "signed r11": ("etc", 0x9271, EAC, "0001000100010001", "008080ff 318080ff"),
    "rg11": ("etc", 0x9272, EAC * 2, "0001000100010001", "787800ff b0b000ff"),
    "signed rg11": ("etc", 0x9273, EAC * 2, "0001000100010001", "000080ff 313180ff"),
}
INVALID_VALUE, INVALID_OPERATION, INCOMPLETE_ATTACHMENT = 0x0501, 0x0502, 0x8CD6
REFUSED = {"plain part": INVALID_OPERATION, "mipmap": INVALID_OPERATION, "unaligned": INVALID_OPERATION, "short": INVALID_VALUE}

PROBE = """(formats) => Object.fromEntries(['webgl', 'webgl2'].map((kind) => {
    const canvas = document.createElement('canvas'); canvas.width = 8; canvas.height = 4;
    const gl = canvas.getContext(kind, {premultipliedAlpha: false, preserveDrawingBuffer: true});
    if (!gl) return [kind, null];
    const row = {listed: gl.getSupportedExtensions(), formats: {}}, program = gl.createProgram();
    for (const [type, source] of [
        [gl.VERTEX_SHADER, 'attribute vec2 p; varying vec2 u; void main() { u = p * .5 + .5; gl_Position = vec4(p, 0., 1.); }'],
        [gl.FRAGMENT_SHADER, 'precision highp float; varying vec2 u; uniform sampler2D s; uniform bool negative; void main() { vec4 c = texture2D(s, u); gl_FragColor = negative ? c * .5 + .5 : c; }'],
    ]) {
        const shader = gl.createShader(type);
        gl.shaderSource(shader, source); gl.compileShader(shader); gl.attachShader(program, shader);
    }
    gl.bindAttribLocation(program, 0, 'p'); gl.linkProgram(program); gl.useProgram(program);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    const after = (call) => { while (gl.getError()) {} call(); return gl.getError(); };
    const texture = () => {
        gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
        for (const name of ['MIN_FILTER', 'MAG_FILTER']) gl.texParameteri(gl.TEXTURE_2D, gl[`TEXTURE_${name}`], gl.NEAREST);
        for (const name of ['WRAP_S', 'WRAP_T']) gl.texParameteri(gl.TEXTURE_2D, gl[`TEXTURE_${name}`], gl.CLAMP_TO_EDGE);
    };
    for (const [name, [extension, format, block]] of Object.entries(formats)) {
        const object = gl.getExtension(`WEBGL_compressed_texture_${extension}`);
        if (!object) continue;
        const one = Uint8Array.from(block.match(/../g), (byte) => parseInt(byte, 16)), none = new Uint8Array(one.length), seen = row.formats[name] = {};
        const row1 = (...blocks) => Uint8Array.from(blocks.flatMap((bytes) => [...bytes]));
        const drawn = (width, height) => {
            const pixels = new Uint8Array(width * height * 4);
            gl.viewport(0, 0, width, height); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
            gl.uniform1i(gl.getUniformLocation(program, 'negative'), name.startsWith('signed')); gl.drawArrays(gl.TRIANGLES, 0, 3);
            gl.readPixels(0, 0, width, height, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
            return [...pixels];
        };
        const upload = (width, height, data) => after(() => gl.compressedTexImage2D(gl.TEXTURE_2D, 0, format, width, height, 0, data));
        const part = (x, width) => after(() => gl.compressedTexSubImage2D(gl.TEXTURE_2D, 0, x, 0, width, 4, format, one));
        if (object.getSupportedProfiles) seen.profiles = object.getSupportedProfiles();
        texture(); seen.upload = [upload(8, 4, row1(one, none)), drawn(8, 4)];
        seen.refused = {
            'plain part': after(() => gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(4))),
            mipmap: after(() => gl.generateMipmap(gl.TEXTURE_2D)), unaligned: part(1, 4), short: upload(8, 4, one)};
        gl.bindFramebuffer(gl.FRAMEBUFFER, gl.createFramebuffer());
        gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, gl.getParameter(gl.TEXTURE_BINDING_2D), 0);
        seen.target = gl.checkFramebufferStatus(gl.FRAMEBUFFER); gl.bindFramebuffer(gl.FRAMEBUFFER, null);
        seen.part = [part(4, 4), drawn(8, 4)];
        texture(); seen.edge = [upload(3, 2, one), drawn(3, 2)];
        if (kind === 'webgl') continue;
        texture(); gl.texStorage2D(gl.TEXTURE_2D, 1, format, 8, 4); seen.stored = [part(0, 4), drawn(8, 4)];
        texture(); gl.bindBuffer(gl.PIXEL_UNPACK_BUFFER, gl.createBuffer()); gl.bufferData(gl.PIXEL_UNPACK_BUFFER, row1(none, one, none), gl.STATIC_DRAW);
        seen.buffer = [after(() => gl.compressedTexImage2D(gl.TEXTURE_2D, 0, format, 8, 4, 0, one.length * 2, one.length)), drawn(8, 4)];
        gl.bindBuffer(gl.PIXEL_UNPACK_BUFFER, null);
        seen.volumes = [gl.TEXTURE_2D_ARRAY, gl.TEXTURE_3D].map((target) => {
            gl.bindTexture(target, gl.createTexture());
            return after(() => gl.compressedTexImage3D(target, 0, format, 4, 4, 2, 0, row1(one, one)));
        });
    }
    if (kind === 'webgl2') {
        const most = gl.getParameter(gl.MAX_UNIFORM_BUFFER_BINDINGS), block = gl.createBuffer();
        row.bindings = [most, ...[most - 1, most].map((index) => after(() => gl.bindBufferBase(gl.UNIFORM_BUFFER, index, block)))];
    }
    return [kind, row];
}))"""


@pytest.fixture(scope="module", params=[*CARDS, "google-chrome"])
def seen(request, pytestconfig, binary, server, tmp_path_factory):
    from playwright.sync_api import sync_playwright

    ours = request.param in CARDS
    path = binary if ours else os.environ.get("CHROME_BIN") or shutil.which("google-chrome") or shutil.which("chrome")
    if not path:
        pytest.skip("Google Chrome is not installed (set CHROME_BIN)")
    args = ["--ignore-gpu-blocklist"]
    if ours:
        args += [*harness.switches(harness.Launch(request.param.split("-")[0], "42")), f"--fingerprint-anchor={request.param}"]
    with sync_playwright() as playwright:
        # On Linux only a window (--headed) is drawn with OpenGL. The renderer without one has these formats itself.
        context = playwright.chromium.launch_persistent_context(
            str(tmp_path_factory.mktemp("textures")), executable_path=path, headless=not pytestconfig.getoption("--headed"), args=args)
        page = context.pages[0]
        page.goto(f"{server.origin}/frame.html")
        answers = page.evaluate(PROBE, {name: row[:3] for name, row in FORMATS.items()})
        context.close()
    if not answers["webgl2"]:
        pytest.skip("no WebGL on this host")
    return request.param if ours else None, answers


def picture(name: str, width: int, height: int) -> list[int]:
    """The first pixels of the block, as the page reads them."""
    *_, pixels, colours = FORMATS[name]
    named = [bytes.fromhex(colour) for colour in colours.split()]
    return [value for y in range(height) for x in range(width) for value in named[int(pixels[y * 4 + x])]]


def left(drawn: list[int]) -> list[int]:
    return [value for y in range(4) for value in drawn[y * 32:y * 32 + 16]]


def test_the_textures_of_phones_are_listed_where_the_card_has_them(seen, record):
    card, answers = seen
    listed = {kind: sorted(PHONES & set(row["listed"])) for kind, row in answers.items()}
    record.update(listed)
    if card:
        assert listed == dict.fromkeys(listed, sorted(PHONES) if CARDS[card] else [])
    # An older Apple chip has no HDR profile, which SwiftShader and an Intel card have not either.
    profiles = {name: row["profiles"] for name, row in answers["webgl2"]["formats"].items() if "profiles" in row}
    record["profiles"] = profiles
    for found in profiles.values():
        assert found == ["ldr", "hdr"] if card and "apple" in card else found in (["ldr"], ["ldr", "hdr"])


def test_a_listed_texture_is_drawn_as_on_a_card_that_reads_it(seen, record):
    _, answers = seen
    for kind, row in answers.items():
        for name, format in row["formats"].items():
            block, etc1 = pytest.approx(picture(name, 4, 4), abs=2), name == "etc1"
            for way in ("upload", "buffer", *([] if etc1 else ["stored"])):
                if way in format:
                    error, drawn = format[way]
                    record[f"{kind} {name} {way}"] = [error, left(drawn)]
                    assert not error and left(drawn) == block, (kind, name, way)
            error, drawn = format["edge"]
            assert not error and drawn == pytest.approx(picture(name, 3, 2), abs=2), (kind, name)
            # ETC1 has no parts. In the other formats a part takes the place of a whole block.
            error, drawn = format["part"]
            assert error == (INVALID_OPERATION if etc1 else 0), (kind, name)
            assert (left(drawn[16:] + [0] * 16) == block) != etc1, (kind, name)


def test_what_a_compressed_texture_refuses_stays_refused(seen, record):
    _, answers = seen
    for kind, row in answers.items():
        for name, format in row["formats"].items():
            record[f"{kind} {name}"] = [format["refused"], format["target"], format.get("volumes")]
            assert format["refused"] == REFUSED and format["target"] == INCOMPLETE_ATTACHMENT, (kind, name)
            if kind == "webgl2":
                assert format["volumes"] == [INVALID_OPERATION if name == "etc1" else 0, INVALID_OPERATION], name


def test_the_binding_points_for_uniform_blocks_are_those_of_the_claimed_card(seen, record):
    card, answers = seen
    most, last, beyond = record["bindings"] = answers["webgl2"]["bindings"]
    assert (last, beyond) == (0, INVALID_VALUE)
    if card and "apple" in card:
        assert most == 32
