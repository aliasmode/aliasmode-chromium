"""With --fingerprint-noise a WebGPU vertex lands a fraction of a pixel off, per profile (0234).

The rule is the one of WebGL (0186, test_webgl_geometry.py), so two profiles on one computer draw the
same scene a little differently. What every computer draws alike stays exact: a picture copied over
the whole viewport, tiles and parts of a texture, shapes on whole and half pixels, one shape at two
places, and one scene in the different ways a page can draw it.
"""

from __future__ import annotations

import sys

import pytest

import harness

# WebGPU on a host with no GPU: SwiftShader on Linux, in headless mode too, and Direct3D 12 in software on Windows.
SOFTWARE = {"linux": ("--enable-unsafe-webgpu", "--use-webgpu-adapter=swiftshader"), "win32": ("--enable-unsafe-webgpu", "--ignore-gpu-blocklist")}

DRAW = """async () => {
    const adapter = await navigator.gpu?.requestAdapter();
    if (!adapter) return null;
    const device = await adapter.requestDevice(), errors = [];
    device.onuncapturederror = (event) => errors.push(event.error.message);
    const W = 160, H = 96, format = 'rgba8unorm', out = {exact: {}, grid: {}, scenes: {}};
    const differs = (a, b) => a.filter((v, i) => v !== b[i]).length;
    const hash = (bytes) => { let h = 0x811c9dc5; for (const b of bytes) h = Math.imul(h ^ b, 0x01000193); return h >>> 0; };

    const VERTEX = `struct V { @builtin(position) p: vec4f, @location(0) u: vec2f }
        @vertex fn v(@location(0) p: vec2f) -> V { return V(vec4f(p, 0, 1), p * vec2f(.5, -.5) + .5); }`;
    const COPY = `@group(0) @binding(0) var t: texture_2d<f32>; @group(0) @binding(1) var s: sampler;
        @fragment fn f(i: V) -> @location(0) vec4f { return textureSample(t, s, i.u); }`;
    const COLOURS = '@fragment fn f(i: V) -> @location(0) vec4f { return vec4f(i.u, .5, 1); }';
    const FLAT = '@fragment fn f() -> @location(0) vec4f { return vec4f(1, .4, .2, 1); }';

    let seed = 7;
    const picture = new Uint8Array(W * H * 4).map((_, i) =>
        i % 4 === 3 ? 255 : (seed = (seed * 1103515245 + 12345) & 0x7fffffff) >> 16 & 255);
    const texture = device.createTexture({size: [W, H], format, usage: GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.COPY_DST});
    device.queue.writeTexture({texture}, picture, {bytesPerRow: W * 4}, [W, H]);

    const buffer = (data, usage) => {
        const made = device.createBuffer({size: data.byteLength, usage: usage | GPUBufferUsage.COPY_DST});
        device.queue.writeBuffer(made, 0, data);
        return made;
    };
    // One picture of `shapes`, each {code, points, topology, filter, way, depth}, in one render pass.
    const scene = async (width, height, samples, shapes, viewport) => {
        const attachment = GPUTextureUsage.RENDER_ATTACHMENT, size = [width, height];
        const target = device.createTexture({size, format, usage: attachment | GPUTextureUsage.COPY_SRC});
        const many = samples > 1 && device.createTexture({size, format, usage: attachment, sampleCount: samples});
        const depth = device.createTexture({size, format: 'depth24plus', usage: attachment, sampleCount: samples});
        const encoder = device.createCommandEncoder();
        const pass = encoder.beginRenderPass({
            colorAttachments: [{view: (many || target).createView(), resolveTarget: many ? target.createView() : undefined,
                                loadOp: 'clear', storeOp: 'store', clearValue: [0, 0, 0, 1]}],
            depthStencilAttachment: {view: depth.createView(), depthLoadOp: 'clear', depthStoreOp: 'store', depthClearValue: 1}});
        if (viewport) pass.setViewport(...viewport, 0, 1);
        for (const {code, points, topology = 'triangle-list', filter, way = 'direct', depth: compare = 'always', mask = 15} of shapes) {
            const module = device.createShaderModule({code}), count = points.length / 2;
            const pipeline = device.createRenderPipeline({
                layout: 'auto', primitive: {topology}, multisample: {count: samples},
                vertex: {module, buffers: [{arrayStride: 8, attributes: [{shaderLocation: 0, offset: 0, format: 'float32x2'}]}]},
                fragment: {module, targets: [{format, writeMask: mask}]},
                depthStencil: {format: 'depth24plus', depthWriteEnabled: true, depthCompare: compare}});
            const to = way === 'bundle' ? device.createRenderBundleEncoder({colorFormats: [format], depthStencilFormat: 'depth24plus', sampleCount: samples}) : pass;
            to.setPipeline(pipeline);
            to.setVertexBuffer(0, buffer(new Float32Array(points), GPUBufferUsage.VERTEX));
            if (filter) to.setBindGroup(0, device.createBindGroup({layout: pipeline.getBindGroupLayout(0), entries: [
                {binding: 0, resource: texture.createView()},
                {binding: 1, resource: device.createSampler({minFilter: filter, magFilter: filter})}]}));
            if (way.startsWith('indexed')) to.setIndexBuffer(buffer(Uint32Array.from({length: count}, (_, i) => i), GPUBufferUsage.INDEX), 'uint32');
            if (way === 'indirect') to.drawIndirect(buffer(new Uint32Array([count, 1, 0, 0]), GPUBufferUsage.INDIRECT), 0);
            else if (way === 'indexed indirect') to.drawIndexedIndirect(buffer(new Uint32Array([count, 1, 0, 0, 0]), GPUBufferUsage.INDIRECT), 0);
            else if (way === 'indexed') to.drawIndexed(count);
            else if (way === 'in two calls') for (const first of [0, 3]) to.draw(3, 1, first);
            else to.draw(count);
            if (way === 'bundle') pass.executeBundles([to.finish()]);
        }
        pass.end();
        const row = Math.ceil(width / 64) * 256;
        const read = device.createBuffer({size: row * height, usage: GPUBufferUsage.COPY_DST | GPUBufferUsage.MAP_READ});
        encoder.copyTextureToBuffer({texture: target}, {buffer: read, bytesPerRow: row}, size);
        device.queue.submit([encoder.finish()]);
        await read.mapAsync(GPUMapMode.READ);
        const bytes = new Uint8Array(read.getMappedRange()), pixels = new Uint8Array(width * height * 4);
        for (let y = 0; y < height; y++) pixels.set(bytes.subarray(y * row, y * row + width * 4), y * width * 4);
        return pixels;
    };

    // A picture over the whole viewport.
    const QUAD = [-1, -1, 1, -1, -1, 1, 1, 1], TRIANGLE = [-1, -1, 3, -1, -1, 3];
    for (const samples of [1, 4]) for (const filter of ['nearest', 'linear'])
        for (const [name, points] of [['quad', QUAD], ['triangle', TRIANGLE]])
            out.exact[`${name} ${filter} ${samples}`] = differs(
                await scene(W, H, samples, [{code: VERTEX + COPY, points, topology: 'triangle-strip', filter}]), picture);

    // Shapes on the pixel grid, their corners in pixels from the top left.
    const box = (left, top, right, bottom) => [left, top, right, top, left, bottom, left, bottom, right, top, right, bottom];
    const clip = (points, width, height) => points.map((v, i) => i % 2 ? 1 - v / height * 2 : v / width * 2 - 1);
    const tiles = [0, 1, 2, 3, 4, 5, 6, 7].flatMap((i) => box(i % 4 * 40, (i >> 2) * 48, i % 4 * 40 + 40, (i >> 2) * 48 + 48));
    for (const samples of [1, 4]) {
        for (const [name, width, height, fragment, points, filter, viewport] of [
            ['tiles', W, H, COPY, tiles, 'linear'],
            ['part of a picture', W, H, COPY, box(37, 21, 101, 69), 'linear'],
            ['picture in a viewport', W, H, COPY, box(0, 0, W, H), 'linear', [37, 21, 64, 48]],
            ['whole pixels', W, H, COLOURS, box(40, 24, 104, 72)],
            ['half pixels', W, H, COLOURS, box(20.5, 10.5, 90.5, 60.5)],
            ['rows through pixel centres', 300, 150, FLAT, box(15, 7.5, 285, 142.5)],
            ['diagonals', W, H, FLAT, [16, 16, 80, 16, 16, 80, 90, 90, 150, 90, 90, 30]],
        ]) {
            const pixels = await scene(width, height, samples, [{code: VERTEX + fragment, points: clip(points, width, height), filter}], viewport);
            out.grid[`${name} ${samples}`] = hash(pixels);
            if (name === 'tiles') out.exact[`${name} ${samples}`] = differs(pixels, picture);
        }
    }

    // One shape at two places a whole number of pixels apart.
    const SHAPE = [3.3, 2.71, 40.62, 9.12, 17.9, 37.45, 17.9, 37.45, 40.62, 9.12, 44.2, 44.9];
    for (const samples of [1, 4]) {
        const seen = [];
        for (const [left, top] of [[5, 3], [78, 41]]) {
            const code = `struct V { @builtin(position) p: vec4f, @location(0) u: vec2f }
                @vertex fn v(@location(0) p: vec2f) -> V {
                    return V(vec4f((p + vec2f(${left}, ${top})) / vec2f(${W / 2}, -${H / 2}) + vec2f(-1, 1), 0, 1), p / 48); }` + COLOURS;
            const pixels = await scene(W, H, samples, [{code, points: SHAPE}]);
            seen.push(Array.from({length: 48}, (_, y) => Array.from(pixels.subarray(((top + y) * W + left) * 4, ((top + y) * W + left + 48) * 4))).flat());
        }
        // Stock Chrome also gives a pixel here and there a colour one step away, so only more than that counts.
        out.exact[`one shape at two places ${samples}`] = seen[0].filter((v, i) => Math.abs(v - seen[1][i]) > 1).length;
    }

    // One scene drawn in different ways, and with a pass for the depth before it.
    const LEFT = clip(SHAPE.map((v, i) => v + (i % 2 ? 21 : 4)), W, H), RIGHT = clip(SHAPE.map((v, i) => v + (i % 2 ? 33 : 91)), W, H);
    const left = {code: VERTEX + COLOURS, points: LEFT}, right = {code: VERTEX + FLAT, points: RIGHT, topology: 'triangle-strip'};
    const one = await scene(W, H, 1, [left]), two = await scene(W, H, 1, [right]);
    for (const way of ['indexed', 'bundle', 'indirect', 'indexed indirect', 'in two calls'])
        out.exact[`the scene ${way}`] = differs(await scene(W, H, 1, [{...left, way}]), one);
    out.exact['two pipelines in one pass'] = differs(await scene(W, H, 1, [left, right]), one.map((v, i) => Math.max(v, two[i])));
    out.exact['depth first'] = differs(await scene(W, H, 1, [{...left, mask: 0, depth: 'less'}, {...left, depth: 'equal'}]), one);

    // The scenes pages draw to tell computers apart, some with corners on whole pixels, and one in perspective.
    const POINTS = [-.2, -.9, .4, -.26, 0, .732134444];
    const FAN = Array.from({length: 60}, (_, i) => [0, 0, .5 * Math.cos(i / 9), .5 * Math.sin(i / 9), .5 * Math.cos((i + 1) / 9), .5 * Math.sin((i + 1) / 9)]).flat();
    const PERSPECTIVE = `struct V { @builtin(position) p: vec4f, @location(0) u: vec2f }
        @vertex fn v(@location(0) p: vec2f) -> V { return V(vec4f(p.x * 1.2, p.y * 2.4 + .1, .9, 1.9 + p.x * .7), p * .5 + .5); }`;
    for (const [name, width, height, vertex, points, topology] of [
        ['triangle', 300, 150, VERTEX, POINTS],
        ['triangle on whole pixels', 300, 300, VERTEX, [-.2, -.9, .4, -.26, 0, .8]],
        ['wide triangle', W, H, VERTEX, [-1, -1, 1, -1, 0, 1]],
        ['strip', 300, 150, VERTEX, [-.9, -.7, .8, -.7, 0, .5, .77, .61], 'triangle-strip'],
        ['lines', 300, 150, VERTEX, [-.9, -.7, .8, -.7, 0, .5, -.9, -.7], 'line-strip'],
        ['fan', 256, 128, VERTEX, FAN],
        ['perspective', 256, 256, PERSPECTIVE, QUAD.map((v) => v * .6), 'triangle-strip'],
    ]) out.scenes[name] = hash(await scene(width, height, 4, [{code: vertex + COLOURS, points, topology}]));
    return {...out, errors};
}"""


@pytest.fixture(scope="module")
def drawn(pytestconfig, server, binary):
    import apostate

    args = [*SOFTWARE.get(sys.platform, ())]
    seen = {}
    for name, seed, extra in (("first", "42", ["--fingerprint-noise"]), ("again", "42", ["--fingerprint-noise"]),
                              ("second", "1337", ["--fingerprint-noise"]), ("without", "42", [])):
        browser = apostate.launch(fingerprint=seed, fingerprint_platform="windows", geoip=False, locale=harness.LOCALE,
                                  timezone=harness.TIMEZONE, headless=not pytestconfig.getoption("--headed"),
                                  binary_path=binary, args=[*args, *extra])
        try:
            page = browser.new_page()
            page.goto(f"{server.origin}/nothing")  # WebGPU needs a secure context.
            seen[name] = page.evaluate(DRAW)
        finally:
            browser.close()
    if not seen["without"]:
        pytest.skip("no WebGPU on this host")
    return seen


@pytest.mark.parametrize("profile", ["first", "second", "without"])
def test_what_every_computer_draws_alike_stays_exact(drawn, profile, record):
    result = drawn[profile]
    record.update(result)
    assert not result["errors"]
    assert not {name: count for name, count in result["exact"].items() if count}
    assert result["grid"] == drawn["without"]["grid"]


def test_a_scene_varies_per_profile(drawn, record):
    record.update({name: result["scenes"] for name, result in drawn.items()})
    assert drawn["first"]["scenes"] == drawn["again"]["scenes"]
    pictures = {scene: len({drawn[name]["scenes"][scene] for name in ("first", "second", "without")})
                for scene in drawn["first"]["scenes"]}
    # SwiftShader rounds a vertex to 1/16 of a pixel, graphics cards and WARP to 1/256: a small
    # shape can be the same twice there.
    same = [scene for scene, count in pictures.items() if count < 3]
    assert len(same) <= (2 if sys.platform.startswith("linux") else 0), pictures
