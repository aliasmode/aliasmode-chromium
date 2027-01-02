"""A claimed card lists its own WebGL extensions, and the compressed textures among them work, on every computer (0052, 0104, 0262).

So do the numbers that the graphics library of a system sets for every card (0310).

An Apple chip and an Intel card on Linux read the textures of phones: ASTC, ETC1 and ETC2. The cards of most PCs do
not, and there the browser decodes them. The pictures and the errors are those of stock Chrome 160 on an Apple chip.
A texture that the page never fills, or fills with zeros, has blocks of zeros there, which most formats do not draw black.
Google Chrome runs the tests too when CHROME_BIN names one, or google-chrome is on the PATH.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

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
# Drawing in software lacks these, and Chrome 160 lists one more than the captured Chrome 152.
SOFTWARE_LACKS = {"EXT_disjoint_timer_query", "EXT_disjoint_timer_query_webgl2", "WEBGL_provoking_vertex"}
NEWER = {"WEBGL_shader_pixel_local_storage"}
# Chrome 161 takes it from every card that Mesa 25 or newer draws for.
NEW_MESA_LACKS = {"OES_shader_multisample_interpolation"}

ASTC, ETC, PUNCH = "4220755ffb97853a0747cb68fd39dc00", "4a4a2ef000000013", "4b286ef200000013"
ALPHA, EAC = "c051000000000000", "8042000000000fff"
# Extension, number and block of a format, then the 16 pixels, the colours that they name, and the colour of a block of zeros. A signed value v
# is drawn as v / 2 + 0.5.
FORMATS = {
    "astc 4x4": ("astc", 0x93B0, ASTC, "0000323003123332", "ddfea1ff e5f5a6ff edecaaff f4e3afff", "ff00ffff"),
    "astc 4x4 srgb": ("astc", 0x93D0, ASTC, "0000323003123332", "b8fd5bff c8e961ff d6d666ff e7c46dff", "ff00ffff"),
    "etc1": ("etc1", 0x8D64, ETC, "2211201100110011", "737351ff bcbcffff fbfbd9ff", "020202ff"),
    "rgb8": ("etc", 0x9274, ETC, "2211201100110011", "737351ff bcbcffff fbfbd9ff", "020202ff"),
    "srgb8": ("etc", 0x9275, ETC, "2211201100110011", "2c2c15ff 8080ffff f6f6b1ff", "000000ff"),
    "rgb8 a1": ("etc", 0x9276, PUNCH, "2200210011001100", "753b6cff 79589aff ffe0ffff", "000000ff"),
    "rgba8": ("etc", 0x9278, ALPHA + ETC, "2211201100110011", "737351b1 bcbcffb1 fbfbd9b1", "02020200"),
    "srgb8 alpha8": ("etc", 0x9279, ALPHA + ETC, "2211201100110011", "2c2c15b1 8080ffb1 f6f6b1b1", "00000000"),
    "r11": ("etc", 0x9270, EAC, "0001000100010001", "780000ff b00000ff", "000000ff"),
    "signed r11": ("etc", 0x9271, EAC, "0001000100010001", "008080ff 318080ff", "7f8080ff"),
    "rg11": ("etc", 0x9272, EAC * 2, "0001000100010001", "787800ff b0b000ff", "000000ff"),
    "signed rg11": ("etc", 0x9273, EAC * 2, "0001000100010001", "000080ff 313180ff", "7f7f80ff"),
}
# What the library of a system sets for every card: the offsets of interpolation, the clip and cull distances and both together, the draw buffers
# and planes of pixel local storage together, and the uniform blocks of a vertex shader, of a fragment shader and of both.
LIBRARY = {
    "macos": {"offsets": [-0.5, 0.5], "distances": [8, 0, 0], "planes": [8], "blocks": [16, 16, 32]},
    "linux": {"offsets": [-0.5, 0.5], "distances": [8, 8, 8], "planes": [16], "blocks": [15, 15, 45]},
    "windows": {"offsets": [-0.5, 0.4375], "distances": [8, 8, 8], "planes": [16], "blocks": [12, 12, 24]},
}
INVALID_VALUE, INVALID_OPERATION, INCOMPLETE_ATTACHMENT, RGB, RGBA = 0x0501, 0x0502, 0x8CD6, 0x1907, 0x1908
REFUSED = {"plain part": INVALID_OPERATION, "mipmap": INVALID_OPERATION, "unaligned": INVALID_OPERATION, "short": INVALID_VALUE}

PROBE = """(formats) => Object.fromEntries(['webgl', 'webgl2'].map((kind) => {
    const canvas = document.createElement('canvas'); canvas.width = 8; canvas.height = 4;
    const gl = canvas.getContext(kind, {premultipliedAlpha: false, preserveDrawingBuffer: true});
    if (!gl) return [kind, null];
    const row = {listed: gl.getSupportedExtensions(), formats: {}};
    const programs = [
        ['attribute vec2 p; varying vec2 u; void main() { u = p * .5 + .5; gl_Position = vec4(p, 0., 1.); }',
         'precision highp float; varying vec2 u; uniform sampler2D s; uniform bool negative; void main() { vec4 c = texture2D(s, u); gl_FragColor = negative ? c * .5 + .5 : c; }'],
        ...(kind === 'webgl' ? [] : [['2DArray', '1.'], ['3D', '.75']]).map(([sampler, z]) => [`#version 300 es
            in vec2 p; out vec2 u; void main() { u = p * .5 + .5; gl_Position = vec4(p, 0., 1.); }`, `#version 300 es
            precision highp float; precision highp sampler${sampler}; in vec2 u; uniform sampler${sampler} s; uniform bool negative; out vec4 o;
            void main() { vec4 c = texture(s, vec3(u, ${z})); o = negative ? c * .5 + .5 : c; }`]),
    ].map((sources) => {
        const program = gl.createProgram();
        for (const [index, type] of [gl.VERTEX_SHADER, gl.FRAGMENT_SHADER].entries()) {
            const shader = gl.createShader(type);
            gl.shaderSource(shader, sources[index]); gl.compileShader(shader); gl.attachShader(program, shader);
        }
        gl.bindAttribLocation(program, 0, 'p'); gl.linkProgram(program);
        return program;
    });
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    const after = (call) => { while (gl.getError()) {} call(); return gl.getError(); };
    // A vertex beyond the buffer, an index of such a vertex, and more indices than there are.
    gl.useProgram(programs[0]); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array([0, 1, 9]), gl.STATIC_DRAW);
    row.beyond = [() => gl.drawArrays(gl.TRIANGLES, 0, 9), ...[3, 6].map((count) => () => gl.drawElements(gl.TRIANGLES, count, gl.UNSIGNED_SHORT, 0))].map(after);
    const texture = (target = gl.TEXTURE_2D) => {
        gl.bindTexture(target, gl.createTexture());
        for (const name of ['MIN_FILTER', 'MAG_FILTER']) gl.texParameteri(target, gl[`TEXTURE_${name}`], gl.NEAREST);
        for (const name of ['WRAP_S', 'WRAP_T']) gl.texParameteri(target, gl[`TEXTURE_${name}`], gl.CLAMP_TO_EDGE);
    };
    for (const [name, [extension, format, block]] of Object.entries(formats)) {
        const object = gl.getExtension(`WEBGL_compressed_texture_${extension}`);
        if (!object) continue;
        const one = Uint8Array.from(block.match(/../g), (byte) => parseInt(byte, 16)), none = new Uint8Array(one.length), seen = row.formats[name] = {};
        const row1 = (...blocks) => Uint8Array.from(blocks.flatMap((bytes) => [...bytes]));
        const drawn = (width, height, program = programs[0]) => {
            const pixels = new Uint8Array(width * height * 4);
            gl.viewport(0, 0, width, height); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
            gl.useProgram(program); gl.uniform1i(gl.getUniformLocation(program, 'negative'), name.startsWith('signed')); gl.drawArrays(gl.TRIANGLES, 0, 3);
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
        // The page's own row layout is for plain pixels only.
        texture(); gl.pixelStorei(gl.UNPACK_ALIGNMENT, 8); seen.edge = [upload(3, 2, one), drawn(3, 2)]; gl.pixelStorei(gl.UNPACK_ALIGNMENT, 4);
        if (kind === 'webgl') continue;
        texture(); seen.empty = [after(() => gl.texStorage2D(gl.TEXTURE_2D, 1, format, 8, 4)), drawn(8, 4)];
        texture(gl.TEXTURE_2D_ARRAY); seen['empty layer'] = [after(() => gl.texStorage3D(gl.TEXTURE_2D_ARRAY, 1, format, 8, 4, 2)), drawn(8, 4, programs[1])];
        texture(); gl.texStorage2D(gl.TEXTURE_2D, 1, format, 8, 4); seen.stored = [part(0, 4), drawn(8, 4)];
        texture(); gl.bindBuffer(gl.PIXEL_UNPACK_BUFFER, gl.createBuffer()); gl.bufferData(gl.PIXEL_UNPACK_BUFFER, row1(none, one, none), gl.STATIC_DRAW);
        seen.buffer = [after(() => gl.compressedTexImage2D(gl.TEXTURE_2D, 0, format, 8, 4, 0, one.length * 2, one.length)), drawn(8, 4)];
        texture(); gl.texStorage2D(gl.TEXTURE_2D, 1, format, 8, 4);
        seen['buffer part'] = [after(() => gl.compressedTexSubImage2D(gl.TEXTURE_2D, 0, 0, 0, 4, 4, format, one.length, one.length)), drawn(8, 4)];
        gl.bindBuffer(gl.PIXEL_UNPACK_BUFFER, null);
        for (const [name, value] of [['ROW_LENGTH', 64], ['SKIP_ROWS', 2], ['SKIP_PIXELS', 5]]) gl.pixelStorei(gl[`UNPACK_${name}`], value);
        texture(); seen['own rows'] = [upload(8, 4, row1(one, none)), drawn(8, 4)];
        for (const name of ['ROW_LENGTH', 'SKIP_ROWS', 'SKIP_PIXELS']) gl.pixelStorei(gl[`UNPACK_${name}`], 0);
        // Two images, of which the second has the picture.
        seen.volumes = [gl.TEXTURE_2D_ARRAY, gl.TEXTURE_3D].map((target, index) => {
            texture(target);
            return [after(() => gl.compressedTexImage3D(target, 0, format, 8, 4, 2, 0, row1(none, none, one, none))), drawn(8, 4, programs[index + 1])];
        });
    }
    if (kind === 'webgl2') {
        const most = gl.getParameter(gl.MAX_UNIFORM_BUFFER_BINDINGS), block = gl.createBuffer();
        row.bindings = [most, ...[most - 1, most].map((index) => after(() => gl.bindBufferBase(gl.UNIFORM_BUFFER, index, block)))];
        const read = (object, ...names) => object && names.map((name) => gl.getParameter(object[name]));
        row.library = {
            offsets: read(gl.getExtension('OES_shader_multisample_interpolation'), 'MIN_FRAGMENT_INTERPOLATION_OFFSET_OES', 'MAX_FRAGMENT_INTERPOLATION_OFFSET_OES'),
            distances: read(gl.getExtension('WEBGL_clip_cull_distance'), 'MAX_CLIP_DISTANCES_WEBGL', 'MAX_CULL_DISTANCES_WEBGL', 'MAX_COMBINED_CLIP_AND_CULL_DISTANCES_WEBGL'),
            planes: read(gl.getExtension('WEBGL_shader_pixel_local_storage'), 'MAX_COMBINED_DRAW_BUFFERS_AND_PIXEL_LOCAL_STORAGE_PLANES_WEBGL'),
            blocks: read(gl, 'MAX_VERTEX_UNIFORM_BLOCKS', 'MAX_FRAGMENT_UNIFORM_BLOCKS', 'MAX_COMBINED_UNIFORM_BLOCKS'),
        };
        const linked = (...sources) => {
            const program = gl.createProgram();
            sources.forEach((source, index) => {
                const shader = gl.createShader(index ? gl.FRAGMENT_SHADER : gl.VERTEX_SHADER);
                gl.shaderSource(shader, '#version 300 es\\n' + source); gl.compileShader(shader); gl.attachShader(program, shader);
            });
            gl.bindAttribLocation(program, 0, 'p'); gl.linkProgram(program);
            return gl.getProgramParameter(program, gl.LINK_STATUS) && program;
        };
        row.culls = !!linked('#extension GL_ANGLE_clip_cull_distance : require\\nin vec2 p; out highp float gl_CullDistance[1]; void main() { gl_CullDistance[0] = 1.; gl_Position = vec4(p, 0., 1.); }',
                             'precision highp float; out vec4 o; void main() { o = vec4(1.); }');
        const said = linked('in vec2 p; void main() { gl_Position = vec4(p, 0., 1.); }',
            'precision highp float; out vec4 o; void main() { float z = 0.; o = vec4(1. / z, gl_FragCoord.x / z, 0., 1.); }');
        row.said = gl.getProgramInfoLog(said);
        const target = gl.createRenderbuffer();
        gl.bindRenderbuffer(gl.RENDERBUFFER, target); gl.renderbufferStorage(gl.RENDERBUFFER, gl.RGB8, 1, 1);
        gl.bindFramebuffer(gl.FRAMEBUFFER, gl.createFramebuffer()); gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.RENDERBUFFER, target);
        gl.clearColor(.2, .4, .6, 1.); gl.clear(gl.COLOR_BUFFER_BIT);
        const pixel = new Uint8Array(4), opaque = document.createElement('canvas').getContext('webgl2', {alpha: false});
        row.three = [gl.getParameter(gl.IMPLEMENTATION_COLOR_READ_FORMAT), after(() => gl.readPixels(0, 0, 1, 1, gl.RGB, gl.UNSIGNED_BYTE, pixel)), ...pixel];
        row.opaque = opaque.getParameter(opaque.IMPLEMENTATION_COLOR_READ_FORMAT);
        // Direct3D and Mesa do not draw into the format with a shared exponent.
        row.shared = gl.getExtension('WEBGL_render_shared_exponent') &&
            !after(() => gl.renderbufferStorage(gl.RENDERBUFFER, gl.RGB9_E5, 1, 1)) && gl.getParameter(gl.IMPLEMENTATION_COLOR_READ_FORMAT);
        const views = gl.getExtension('OVR_multiview2');
        row.views = views && [gl.getParameter(views.MAX_VIEWS_OVR), gl.getError()];
        // Parts of one uniform buffer at each place that the alignment allows, drawn, changed and drawn again.
        const step = gl.getParameter(gl.UNIFORM_BUFFER_OFFSET_ALIGNMENT), parts = Array.from({length: 20}, (_, index) => index);
        const shade = linked('in vec2 p; void main() { gl_Position = vec4(p, 0., 1.); }', 'precision highp float; uniform B { vec4 shade; }; out vec4 o; void main() { o = shade; }');
        const numbers = (first) => parts.map((index) => (first + index) / 255);
        gl.useProgram(shade); gl.uniformBlockBinding(shade, 0, 0); gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, 1, 1);
        gl.bindBuffer(gl.UNIFORM_BUFFER, block); gl.bufferData(gl.UNIFORM_BUFFER, step * parts.length + 16, gl.DYNAMIC_DRAW);
        row.parts = [step, after(() => gl.bindBufferRange(gl.UNIFORM_BUFFER, 0, block, step / 2, 16))];
        for (const first of [1, 101]) {
            numbers(first).forEach((number, index) => gl.bufferSubData(gl.UNIFORM_BUFFER, index * step, new Float32Array([number])));
            row.parts.push(parts.map((index) => {
                const pixel = new Uint8Array(4);
                gl.bindBufferRange(gl.UNIFORM_BUFFER, 0, block, index * step, 16); gl.drawArrays(gl.TRIANGLES, 0, 3);
                gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel);
                return pixel[0];
            }));
        }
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
        # Vulkan in software has these formats itself. Direct3D has none, and on Linux OpenGL, which needs a window (--headed), lacks ASTC in most
        # drivers.
        args += ["--use-angle=d3d11"] if sys.platform == "win32" else []
    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(tmp_path_factory.mktemp("textures")), executable_path=path, headless=not pytestconfig.getoption("--headed"), args=args)
        page = context.pages[0]
        page.goto(f"{server.origin}/frame.html")
        answers = page.evaluate(PROBE, {name: row[:3] for name, row in FORMATS.items()})
        context.close()
    if not answers["webgl2"]:
        pytest.skip("no WebGL on this host")
    return request.param if ours else None, answers


def picture(name: str, width: int = 8, height: int = 4, empty: bool = False) -> list[int]:
    """The pixels of the block and of a block of zeros at its right, as the page reads them."""
    *_, pixels, colours, zeros = FORMATS[name]
    named = [bytes.fromhex(colour) for colour in colours.split()]
    return [value for y in range(height) for x in range(width) for value in (bytes.fromhex(zeros) if empty or x > 3 else named[int(pixels[y * 4 + x])])]


def test_a_claimed_card_lists_the_extensions_that_were_measured_on_it(seen, record):
    card, answers = seen
    if not card:
        pytest.skip("a claimed card only")
    path = Path(__file__).resolve().parents[1] / "corpus" / "anchors" / f"{card}.json"
    measured = json.loads(path.read_text(encoding="utf-8"))["capability_cluster"]
    for kind, row in answers.items():
        own, listed = set(measured["webgl1" if kind == "webgl" else kind]["extensions"]), set(row["listed"])
        record[kind] = [sorted(own - listed), sorted(listed - own)]
        # Fingerprint Pro reports a Windows profile without KHR_parallel_shader_compile as tampered with.
        lacks = SOFTWARE_LACKS | (NEW_MESA_LACKS if "opengl" in card else set())
        assert own - listed <= lacks and listed - own <= NEWER, kind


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
    card, answers = seen
    # A macOS profile draws ASTC by the browser's own decoder, in the bytes of an Apple chip. So does any on Direct3D, which has none.
    decoded = card and (sys.platform == "win32" or card.startswith("macos"))
    for kind, row in answers.items():
        for name, format in row["formats"].items():
            near, etc1 = 0 if decoded and name == "astc 4x4" else 2, name == "etc1"
            for way in ("upload", "buffer", "empty", "empty layer", "stored", "edge", "buffer part", "own rows"):
                # ETC1 has no storage and no parts.
                if way not in format or etc1 and way in ("empty", "empty layer", "stored", "buffer part"):
                    continue
                error, drawn = format[way]
                record[f"{kind} {name} {way}"] = [error, drawn[:16], drawn[16:32]]
                wanted = picture(name, *((3, 2) if way == "edge" else ()), empty=way.startswith("empty"))
                assert not error and drawn == pytest.approx(wanted, abs=near), (kind, name, way)
            for error, drawn in format.get("volumes", ()):
                assert error or drawn == pytest.approx(picture(name), abs=near), (kind, name)
            # In the other formats a part takes the place of a whole block.
            error, drawn = format["part"]
            assert error == (INVALID_OPERATION if etc1 else 0), (kind, name)
            right = [value for y in range(4) for value in drawn[y * 32 + 16:y * 32 + 32]]
            assert (right == pytest.approx(picture(name, 4), abs=near)) != etc1, (kind, name)


def test_what_a_compressed_texture_refuses_stays_refused(seen, record):
    _, answers = seen
    for kind, row in answers.items():
        for name, format in row["formats"].items():
            volumes = [error for error, _ in format.get("volumes", ())]
            record[f"{kind} {name}"] = [format["refused"], format["target"], volumes]
            assert format["refused"] == REFUSED and format["target"] == INCOMPLETE_ATTACHMENT, (kind, name)
            if kind == "webgl2":
                # ETC1 has no layers, and only ASTC with the HDR profile has volumes.
                hdr = "hdr" in format.get("profiles", ())
                assert volumes == [INVALID_OPERATION if name == "etc1" else 0, 0 if hdr else INVALID_OPERATION], name


def test_the_binding_points_for_uniform_blocks_are_those_of_the_claimed_card(seen, record):
    card, answers = seen
    most, last, beyond = record["bindings"] = answers["webgl2"]["bindings"]
    assert (last, beyond) == (0, INVALID_VALUE)
    if card and "apple" in card:
        assert most == 32


def test_the_numbers_of_the_graphics_library_are_those_of_the_claimed_system(seen, record):
    card, answers = seen
    row = record["numbers"] = {name: answers["webgl2"][name] for name in ("library", "culls", "views")}
    library = row["library"]
    if card:
        system = card.split("-")[0]
        # Each driver of OpenGL has offsets of its own.
        drivers = ("offsets",) if system == "linux" and sys.platform == "linux" else ()
        assert {name: value for name, value in library.items() if value and name not in drivers} \
            == {name: value for name, value in LIBRARY[system].items() if library[name] and name not in drivers}
        assert row["views"] == (None if system == "macos" else [4, 0])
    # A Mac refuses a shader that writes cull distances. So does this browser where the computer is a Mac.
    if library["distances"]:
        assert row["culls"] == (library["distances"][1] > 0 and sys.platform != "darwin")


def test_the_graphics_library_reads_and_speaks_as_on_the_claimed_system(seen, record):
    """Direct3D and Metal keep three colours in a format of four. Only the compiler of Direct3D warns of a division by zero (0310)."""
    card, answers = seen
    system = card.split("-")[0] if card else {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
    three, opaque, said = record["reads and says"] = [answers["webgl2"][name] for name in ("three", "opaque", "said")]
    # Chrome on Linux draws with Vulkan in software, which keeps four colours too.
    if card or system != "linux":
        assert three == ([RGB, 0, 51, 102, 153, 0] if system == "linux" else [RGBA, INVALID_OPERATION, 0, 0, 0, 0])
        assert opaque == three[0]
    # SwiftShader reads it as RGBA.
    assert answers["webgl2"]["shared"] in (None, False, RGB) or sys.platform != "darwin"
    assert ("X4008" in said) == (system == "windows" and sys.platform == "win32"), said


def test_a_draw_beyond_a_buffer_answers_as_on_the_claimed_system(seen, record):
    """The library of the claimed card reads zeros there, or Chrome refuses the draw because the library cannot (0314)."""
    card, answers = seen
    system = card.split("-")[0] if card else {"win32": "windows", "darwin": "macos"}.get(sys.platform)
    if not system:
        pytest.skip("in Chrome on Linux the display decides")
    # Metal cannot, and Chrome 161 no longer trusts AMD's driver of Mesa with it.
    refused = INVALID_OPERATION if system == "macos" or "linux-opengl-amd" in (card or "") else 0
    record["beyond"] = {kind: row["beyond"] for kind, row in answers.items()}
    assert record["beyond"] == dict.fromkeys(answers, [refused, refused, INVALID_OPERATION])


def test_a_part_of_a_uniform_buffer_starts_where_the_page_may_put_it(seen, record):
    """Direct3D takes every 256 bytes only, and a claimed Mac says 16 there too (0310)."""
    card, answers = seen
    step, half, first, second = record["parts"] = answers["webgl2"]["parts"]
    assert half == INVALID_VALUE
    assert first == [*range(1, 21)] and second == [*range(101, 121)]
    if card and sys.platform == "win32":
        assert step == {"macos": 16, "linux": 32 if "intel" in card else 4, "windows": 256}[card.split("-")[0]]
