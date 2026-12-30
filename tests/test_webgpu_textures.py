"""WebGPU shows the claimed card on a computer with another one, and its textures work there (0263).

An Apple chip reads ASTC and ETC2, which the cards of PCs do not. The adapter lists them for a Mac profile on every
computer, and the browser decodes what the page writes into them. The pictures are those of the WebGL test.
Google Chrome runs the tests too when CHROME_BIN names one, or google-chrome is on the PATH.
"""

from __future__ import annotations

import os
import platform
import shutil
import sys

import pytest

import harness
from test_texture_formats import FORMATS, picture

# What the cards say of the features and limits that differ between an Apple chip and a PC.
BC, PHONES = {"texture-compression-bc"}, {"texture-compression-astc", "texture-compression-astc-sliced-3d", "texture-compression-etc2"}
CARDS = {
    "macos-metal-apple-850a91233555": (BC | PHONES, {"maxBufferSize": 4294967292, "maxStorageBuffersPerShaderStage": 10}),
    "windows-d3d11-nvidia-0947761dfbe9": (BC, {"maxBufferSize": 2147483648, "maxStorageBuffersPerShaderStage": 16}),
}
# Linux here and an Intel Mac without a card draw with SwiftShader.
SWIFTSHADER = sys.platform.startswith("linux") or (sys.platform == "darwin" and platform.machine() == "x86_64")
# The name in WebGPU, the name in the WebGL test, and that of the same blocks in the other colour space.
NAMES = {
    "astc-4x4-unorm": ("astc 4x4", "astc 4x4 srgb"), "astc-4x4-unorm-srgb": ("astc 4x4 srgb", "astc 4x4"),
    "etc2-rgb8unorm": ("rgb8", "srgb8"), "etc2-rgb8unorm-srgb": ("srgb8", "rgb8"),
    "etc2-rgb8a1unorm": ("rgb8 a1", None),
    "etc2-rgba8unorm": ("rgba8", "srgb8 alpha8"), "etc2-rgba8unorm-srgb": ("srgb8 alpha8", "rgba8"),
    "eac-r11unorm": ("r11", None), "eac-r11snorm": ("signed r11", None),
    "eac-rg11unorm": ("rg11", None), "eac-rg11snorm": ("signed rg11", None),
}

PROBE = """async (formats) => {
    const adapter = await navigator.gpu?.requestAdapter();
    if (!adapter) return null;
    const numbers = ({limits}) => { const row = {}; for (const name in limits) if (typeof limits[name] === 'number') row[name] = limits[name]; return row; };
    const limits = numbers(adapter);
    const beyond = await (await navigator.gpu.requestAdapter()).requestDevice({requiredLimits: {maxStorageBuffersPerShaderStage: limits.maxStorageBuffersPerShaderStage + 1}})
        .then(() => 'granted', (error) => error.name);
    const device = await adapter.requestDevice({requiredFeatures: [...adapter.features], requiredLimits: limits});
    const out = {features: [...adapter.features], limits, beyond, granted: [...device.features], device: numbers(device), formats: {}};
    const {COPY_DST, COPY_SRC, TEXTURE_BINDING, RENDER_ATTACHMENT, STORAGE_BINDING} = GPUTextureUsage;
    const usage = COPY_DST | COPY_SRC | TEXTURE_BINDING;
    // The error of a call, and what it gives.
    const checked = async (call) => {
        device.pushErrorScope('validation');
        const value = await call(), error = await device.popErrorScope();
        return [error ? 1 : 0, value];
    };
    // The pixels of a view, from `top` on.
    const pixels = async (texture, signed, {top = 0, width = 8, height = 4, ...view} = {}) => {
        const kind = view.dimension || '2d';
        const [type, at] = {'2d': ['2d', 'at, 0'], '2d-array': ['2d_array', 'at, 1, 0'], '3d': ['3d', 'vec3i(at, 1), 0']}[kind];
        const module = device.createShaderModule({code: `
            @group(0) @binding(0) var t: texture_${type}<f32>;
            @vertex fn v(@builtin(vertex_index) i: u32) -> @builtin(position) vec4f {
                var p = array(vec2f(-1, -1), vec2f(3, -1), vec2f(-1, 3)); return vec4f(p[i], 0, 1); }
            @fragment fn f(@builtin(position) p: vec4f) -> @location(0) vec4f {
                let at = vec2i(p.xy) + vec2i(0, ${top}); let c = textureLoad(t, ${at}); return ${signed ? 'c * .5 + .5' : 'c'}; }`});
        const target = device.createTexture({size: [width, height], format: 'rgba8unorm', usage: RENDER_ATTACHMENT | COPY_SRC});
        const pipeline = device.createRenderPipeline({layout: 'auto', vertex: {module}, fragment: {module, targets: [{format: 'rgba8unorm'}]}});
        const encoder = device.createCommandEncoder();
        const pass = encoder.beginRenderPass({colorAttachments: [{view: target.createView(), loadOp: 'clear', storeOp: 'store'}]});
        pass.setPipeline(pipeline);
        pass.setBindGroup(0, device.createBindGroup({layout: pipeline.getBindGroupLayout(0), entries: [{binding: 0, resource: texture.createView(view)}]}));
        pass.draw(3); pass.end();
        const read = device.createBuffer({size: 256 * height, usage: GPUBufferUsage.COPY_DST | GPUBufferUsage.MAP_READ});
        encoder.copyTextureToBuffer({texture: target}, {buffer: read, bytesPerRow: 256}, [width, height]);
        device.queue.submit([encoder.finish()]);
        await read.mapAsync(GPUMapMode.READ);
        const bytes = new Uint8Array(read.getMappedRange());
        return Array.from({length: height}, (_, y) => [...bytes.subarray(y * 256, y * 256 + width * 4)]).flat();
    };
    for (const [format, [hex, signed, twin]] of Object.entries(formats)) {
        if (!device.features.has(`texture-compression-${format.startsWith('astc') ? 'astc' : 'etc2'}`)) continue;
        const block = Uint8Array.from(hex.match(/../g), (byte) => parseInt(byte, 16)), size = block.length;
        // `count` blocks of zeros, and the block at `places`.
        const blocks = (count, ...places) => { const all = new Uint8Array(count * size); for (const place of places) all.set(block, place * size); return all; };
        const make = (more) => device.createTexture({size: [8, 4], format, usage, ...more});
        const fill = (texture, data, layout, size, place) => { device.queue.writeTexture({texture, ...place}, data, layout, size); return texture; };
        const row = out.formats[format] = {
            upload: await checked(() => pixels(fill(make(), blocks(2, 0), {bytesPerRow: 2 * size}, [8, 4]), signed)),
            // The second row of blocks, from the middle of a wider picture.
            rows: await checked(() => pixels(fill(make({size: [8, 8]}), blocks(8, 5), {offset: size, bytesPerRow: 4 * size}, [8, 8]), signed, {top: 4})),
            part: await checked(() => pixels(fill(fill(make(), blocks(2, 0, 1), {bytesPerRow: 2 * size}, [8, 4]), blocks(1), {bytesPerRow: size}, [4, 4], {origin: [4, 0]}), signed)),
            level: await checked(() => pixels(fill(make({size: [8, 8], mipLevelCount: 3}), block, {bytesPerRow: size}, [4, 4], {mipLevel: 2}), signed,
                {width: 2, height: 2, baseMipLevel: 2, mipLevelCount: 1})),
            layer: await checked(() => pixels(fill(make({size: [8, 4, 2]}), blocks(4, 2), {bytesPerRow: 2 * size, rowsPerImage: 1}, [8, 4, 2]), signed, {dimension: '2d-array'})),
            // Writes without a block. They change nothing, and need the bytes only up to the last row. The last one is at
            // the end of the block of a level that has only two pixels.
            empty: await checked(() => {
                const texture = make({size: [8, 8], mipLevelCount: 3}), all = blocks(4, 0), layout = {bytesPerRow: 2 * size, rowsPerImage: 2};
                for (const [count, extent, place] of [[4, [8, 8]], [0, [8, 0]], [2, [0, 8]], [0, [8, 8, 0]], [0, [0, 0], {origin: [4, 4], mipLevel: 2}]])
                    fill(texture, all.subarray(0, count * size), layout, extent, place);
                return pixels(texture, signed);
            }),
            copied: await checked(() => {
                const from = fill(make(), blocks(2, 0), {bytesPerRow: 2 * size}, [8, 4]), to = make(), encoder = device.createCommandEncoder();
                encoder.copyTextureToTexture({texture: from}, {texture: to}, [8, 4]);
                device.queue.submit([encoder.finish()]);
                return pixels(to, signed);
            }),
        };
        if (twin) row.twin = await checked(() => pixels(fill(make({viewFormats: [twin]}), blocks(2, 0), {bytesPerRow: 2 * size}, [8, 4]), signed, {format: twin}));
        if (format.startsWith('astc') && device.features.has('texture-compression-astc-sliced-3d'))
            row.volume = await checked(() => pixels(fill(make({size: [8, 4, 2], dimension: '3d'}), blocks(4, 2), {bytesPerRow: 2 * size, rowsPerImage: 1}, [8, 4, 2]), signed, {dimension: '3d'}));
        const unaligned = device.features.has('texture-compression-unaligned');
        if (unaligned) row.end = await checked(() => pixels(fill(make({size: [6, 4]}), blocks(2, 0), {bytesPerRow: 2 * size}, [8, 4]), signed, {width: 6}));
        row.refused = {};
        for (const [name, more] of Object.entries({target: {usage: usage | RENDER_ATTACHMENT}, storage: {usage: usage | STORAGE_BINDING}, samples: {sampleCount: 4},
                                                   ...(unaligned ? {} : {size: {size: [6, 4]}})}))
            row.refused[name] = (await checked(() => { make(more); }))[0];
        // A view in a format that is not compressed.
        row.refused.list = (await checked(() => { make({viewFormats: ['rgba8unorm']}); }))[0];
        for (const view of ['rgba8unorm', 'r16float', 'rg16float']) row.refused[view] = (await checked(() => { make().createView({format: view}); }))[0];
        // Writes that break one rule of the format. The decoded pixels would allow some, and some ask for endless work.
        const wide = {bytesPerRow: 256, rowsPerImage: 4};
        for (const [name, [layout, extent, place, more]] of Object.entries({
            width: [wide, [6, 4]], origin: [wide, [4, 4], {origin: [2, 0]}], level: [wide, [4, 4], {mipLevel: 40}], layers: [wide, [4, 4, 2]],
            strides: [{}, [8, 8], {}, {size: [8, 8]}], image: [{...wide, rowsPerImage: 0}, [4, 4]], endless: [{...wide, rowsPerImage: 0}, [4, 4, 0xffffffff]],
            short: [wide, [8, 4, 8], {}, {size: [8, 4, 8]}], enormous: [wide, [4, 4], {}, {size: [1 << 20, 4]}],
            emptyWidth: [wide, [6, 0]], emptyOrigin: [wide, [0, 0], {origin: [2, 0]}], emptyLevel: [wide, [0, 0], {mipLevel: 40}],
            emptyRow: [{bytesPerRow: size}, [8, 0]], emptyShort: [wide, [0, 4, 8], {}, {size: [8, 4, 8]}],
            emptyBeyond: [wide, [0, 0], {origin: [8, 0], mipLevel: 2}, {size: [8, 8], mipLevelCount: 3}]}))
            row.refused[name] = (await checked(() => { fill(make(more), blocks(256), layout, extent, place); }))[0];
    }
    // A device for which the page asked the flat textures only.
    if (device.features.has('texture-compression-astc-sliced-3d')) {
        const flat = await (await navigator.gpu.requestAdapter()).requestDevice({requiredFeatures: ['texture-compression-astc']});
        flat.pushErrorScope('validation');
        flat.createTexture({size: [8, 4, 2], dimension: '3d', format: 'astc-4x4-unorm', usage});
        out.flat = {lists: flat.features.has('texture-compression-astc-sliced-3d'), refuses: !!await flat.popErrorScope()};
    }
    return out;
}"""


@pytest.fixture(scope="module", params=[*CARDS, "google-chrome"])
def seen(request, pytestconfig, binary, server, tmp_path_factory):
    from playwright.sync_api import sync_playwright

    ours = request.param in CARDS
    path = binary if ours else os.environ.get("CHROME_BIN") or shutil.which("google-chrome") or shutil.which("chrome")
    if not path:
        pytest.skip("Google Chrome is not installed (set CHROME_BIN)")
    # On a host with no card: Direct3D in software, which has no textures of phones, or SwiftShader, which has them.
    args = ["--enable-unsafe-webgpu", "--ignore-gpu-blocklist"] + (["--use-webgpu-adapter=swiftshader"] if sys.platform.startswith("linux") else [])
    if ours:
        args += [*harness.switches(harness.Launch(request.param.split("-")[0], "42")), f"--fingerprint-anchor={request.param}"]
    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(tmp_path_factory.mktemp("webgpu")), executable_path=path, headless=not pytestconfig.getoption("--headed"), args=args)
        page = context.pages[0]
        page.goto(f"{server.origin}/frame.html")  # WebGPU needs a secure context.
        answers = page.evaluate(PROBE, {
            name: [FORMATS[row][2], "snorm" in name, next((other for other, (same, _) in NAMES.items() if same == twin), None)]
            for name, (row, twin) in NAMES.items()})
        context.close()
    if not answers:
        pytest.skip("no WebGPU on this host")
    return request.param if ours else None, answers


def test_the_adapter_is_the_claimed_card(seen, record):
    card, answers = seen
    record.update({name: answers[name] for name in ("features", "limits", "beyond", "device")})
    if card:
        features, limits = CARDS[card]
        assert {name for name in answers["features"] if name.startswith("texture-compression-") and name in BC | PHONES} == features
        assert {name: answers["limits"][name] for name in limits} == limits
    assert answers["beyond"] == "OperationError"
    # A device has every feature that the page asked for. Its limits are those of the computer's card, so what a page
    # builds by them works there.
    assert set(answers["granted"]) == set(answers["features"])


def test_a_texture_shows_what_the_page_writes_into_it(seen, record):
    _, answers = seen
    for name, row in answers["formats"].items():
        same, twin = NAMES[name]
        wanted = dict.fromkeys(row, picture(same)) | {"level": picture(same, 2, 2), "end": picture(same, 6), "twin": twin and picture(twin)}
        for way, answer in row.items():
            if way == "refused":
                continue
            error, drawn = record[f"{name} {way}"] = answer
            # SwiftShader ignores the colour space of a view of a compressed texture.
            if way != "twin" or not SWIFTSHADER:
                assert not error and drawn == pytest.approx(wanted[way], abs=2), (name, way)


def test_what_a_compressed_texture_refuses_stays_refused(seen, record):
    _, answers = seen
    for name, row in answers["formats"].items():
        record[name] = row["refused"]
        assert set(row["refused"].values()) == {1}, name


def test_a_device_has_only_the_textures_that_the_page_asked_for(seen, record):
    _, answers = seen
    if "flat" not in answers:
        pytest.skip("this card has no ASTC textures with a depth")
    record.update(answers["flat"])
    assert answers["flat"] == {"lists": False, "refuses": True}
