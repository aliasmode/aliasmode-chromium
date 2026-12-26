"""A page does not learn when the computer was started (0264).

Two clocks of a page count from that moment: the time of a picture that arrives over a call, and the timestamps of
WebGPU. The time of day minus such a clock is one exact moment for all profiles of the computer. Without a profile the
browser shows the real one, as stock Chrome does.
"""

from __future__ import annotations

import sys

import pytest

import harness

SOFTWARE = {"linux": ("--enable-unsafe-webgpu", "--use-webgpu-adapter=swiftshader"), "win32": ("--enable-unsafe-webgpu", "--ignore-gpu-blocklist")}

# For each clock the moment it counts from, as a time of day in milliseconds.
CLOCKS = """async () => {
    const canvas = document.createElement("canvas"), paint = canvas.getContext("2d");
    const timer = setInterval(() => { paint.fillStyle = `hsl(${Math.random() * 360} 80% 50%)`; paint.fillRect(0, 0, 300, 150); }, 30);
    const caller = new RTCPeerConnection(), called = new RTCPeerConnection();
    caller.onicecandidate = (event) => event.candidate && called.addIceCandidate(event.candidate);
    called.onicecandidate = (event) => event.candidate && caller.addIceCandidate(event.candidate);
    const arrived = new Promise((resolve) => { called.ontrack = (event) => resolve(event.track); });
    caller.addTrack(canvas.captureStream(30).getVideoTracks()[0]);
    await caller.setLocalDescription(); await called.setRemoteDescription(caller.localDescription);
    await called.setLocalDescription(); await caller.setRemoteDescription(called.localDescription);
    const pictures = new MediaStreamTrackProcessor({track: await arrived}).readable.getReader(), {value} = await pictures.read();
    const seen = {now: Date.now(), call: Date.now() - value.timestamp / 1000};
    value.close(); clearInterval(timer); caller.close(); called.close();

    const adapter = await navigator.gpu?.requestAdapter();
    if (!adapter?.features.has("timestamp-query")) return seen;
    const device = await adapter.requestDevice({requiredFeatures: ["timestamp-query"]});
    const queries = device.createQuerySet({type: "timestamp", count: 3}), size = 24;  // the third one is not written
    const from = device.createBuffer({size, usage: GPUBufferUsage.QUERY_RESOLVE | GPUBufferUsage.COPY_SRC});
    const to = device.createBuffer({size, usage: GPUBufferUsage.MAP_READ | GPUBufferUsage.COPY_DST});
    const encoder = device.createCommandEncoder();
    encoder.beginComputePass({timestampWrites: {querySet: queries, beginningOfPassWriteIndex: 0, endOfPassWriteIndex: 1}}).end();
    encoder.resolveQuerySet(queries, 0, 3, from, 0); encoder.copyBufferToBuffer(from, 0, to, 0, size);
    device.queue.submit([encoder.finish()]); await to.mapAsync(GPUMapMode.READ);
    const [begin, end, unwritten] = new BigUint64Array(to.getMappedRange());
    return {...seen, card: Date.now() - Number(begin) / 1e6, pass: Number(end - begin) / 1e6, unwritten: Number(unwritten)};
}"""


@pytest.fixture(scope="module")
def starts(server, binary, tmp_path_factory):
    from playwright.sync_api import sync_playwright

    seen = {}
    with sync_playwright() as playwright:
        for name, persona, seed in (("real", None, "host"), ("first", "windows", "42"), ("again", "windows", "42"), ("other", "macos", "7")):
            args = [*harness.switches(harness.Launch(persona, seed)), *SOFTWARE.get(sys.platform, ())]
            context = playwright.chromium.launch_persistent_context(str(tmp_path_factory.mktemp(name)), executable_path=binary, headless=True, args=args)
            page = context.pages[0]
            page.goto(f"{server.origin}/frame.html")
            seen[name] = page.evaluate(CLOCKS)
            context.close()
    return seen


@pytest.mark.parametrize("clock", ["call", "card"])
def test_each_start_of_a_browser_has_its_own_moment(starts, record, clock):
    record.update(starts)
    if clock not in starts["real"]:
        pytest.skip("no WebGPU timestamps on this computer")
    moments = [round(seen[clock] / 1000) for seen in starts.values()]
    assert len(set(moments)) == 4, "two browsers name one second as the start of the computer"
    if clock == "call":
        for name in ("first", "again", "other"):
            assert 3 * 60 < (starts[name]["now"] - starts[name]["call"]) / 1000 < 3 * 86400 + 600, name


def test_the_two_clocks_agree_as_without_a_profile(starts, record):
    record.update(starts)
    if "card" not in starts["real"] or abs(starts["real"]["card"] - starts["real"]["call"]) > 5000:
        pytest.skip("the card of this computer has another clock")
    for name, seen in starts.items():
        assert abs(seen["card"] - seen["call"]) < 5000, name


def test_a_pass_keeps_its_length_and_an_unwritten_query_its_zero(starts, record):
    record.update(starts)
    for name, seen in starts.items():
        if "card" in seen:
            assert seen["unwritten"] == 0 and 0 <= seen["pass"] < 10_000, name
