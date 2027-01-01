"""A page does not learn when the computer was started (0264, 0266).

The timers of a hidden frame wake on whole seconds of the same clock, so the time of day at which they wake tells it too.
So do the pictures of a computer without a monitor, one every 16.666 ms.

Three clocks of a page count from that moment: the time of a picture that arrives over a call, the timestamps of WebGPU
and, on Linux, the timestamp query of WebGL. The time of day minus such a clock is one exact moment for all profiles of
the computer. Without a profile the browser shows the real one, as stock Chrome does.
"""

from __future__ import annotations

import statistics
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
    const pictures = new MediaStreamTrackProcessor({track: await arrived}).readable.getReader();
    const {value} = await Promise.race([pictures.read(), new Promise((resolve) => { setTimeout(resolve, 20000, {}); })]);
    const seen = value ? {now: Date.now(), call: Date.now() - value.timestamp / 1000} : {};
    value?.close(); clearInterval(timer); caller.close(); called.close();

    const adapter = await navigator.gpu?.requestAdapter();
    if (!adapter?.features.has("timestamp-query")) return seen;
    const device = await adapter.requestDevice({requiredFeatures: ["timestamp-query"]});
    const queries = device.createQuerySet({type: "timestamp", count: 3}), size = 24;  // the third one is not written
    const from = device.createBuffer({size, usage: GPUBufferUsage.QUERY_RESOLVE | GPUBufferUsage.COPY_SRC});
    const to = device.createBuffer({size, usage: GPUBufferUsage.MAP_READ | GPUBufferUsage.COPY_DST});
    const encoder = device.createCommandEncoder(), asked = Date.now();
    encoder.beginComputePass({timestampWrites: {querySet: queries, beginningOfPassWriteIndex: 0, endOfPassWriteIndex: 1}}).end();
    encoder.resolveQuerySet(queries, 0, 3, from, 0); encoder.copyBufferToBuffer(from, 0, to, 0, size);
    device.queue.submit([encoder.finish()]); await to.mapAsync(GPUMapMode.READ);
    const [begin, end, unwritten] = new BigUint64Array(to.getMappedRange());
    return {...seen, card: Date.now() - Number(begin) / 1e6, waited: Date.now() - asked, pass: Number(end - begin) / 1e6, unwritten: Number(unwritten)};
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
        pytest.skip("no WebGPU timestamps on this computer, or no call works, as on GitHub's Mac runners")
    moments = [round(seen[clock] / 1000) for seen in starts.values()]
    assert len(set(moments)) == 4, "two browsers name one second as the start of the computer"
    if clock == "call":
        for name in ("first", "again", "other"):
            assert 3 * 60 < (starts[name]["now"] - starts[name]["call"]) / 1000 < 3 * 86400 + 600, name


def test_the_two_clocks_agree_as_without_a_profile(starts, record):
    record.update(starts)
    if not {"call", "card"} <= set(starts["real"]) or abs(starts["real"]["card"] - starts["real"]["call"]) > 5000:
        pytest.skip("this computer has one of the clocks only, or its card counts from another moment")
    for name, seen in starts.items():
        assert abs(seen["card"] - seen["call"]) < 5000, name


def test_a_pass_keeps_its_length_and_an_unwritten_query_its_zero(starts, record):
    record.update(starts)
    for name, seen in starts.items():
        if "card" in seen:
            assert seen["unwritten"] == 0 and 0 <= seen["pass"] < 10_000, name


# The timestamp query of WebGL: whether it answers within a second, and what. On Linux a browser without a window has no
# such query, so run this file with --headed there too.
TIMER = """async () => {
    const answers = {};
    for (const [kind, name] of [["webgl", "EXT_disjoint_timer_query"], ["webgl2", "EXT_disjoint_timer_query_webgl2"]]) {
        const gl = document.createElement("canvas").getContext(kind), timer = gl?.getExtension(name), two = kind === "webgl2";
        if (!timer) continue;
        const query = two ? gl.createQuery() : timer.createQueryEXT();
        const ask = (what) => two ? gl.getQueryParameter(query, what) : timer.getQueryObjectEXT(query, what);
        timer.queryCounterEXT(query, timer.TIMESTAMP_EXT); gl.flush();
        const sent = Date.now(); let ready = false;
        for (let i = 0; i < 40 && !ready; i++) {
            await new Promise((done) => setTimeout(done, 25));
            ready = ask(two ? gl.QUERY_RESULT_AVAILABLE : timer.QUERY_RESULT_AVAILABLE_EXT);
        }
        answers[kind] = {ready, time: ask(two ? gl.QUERY_RESULT : timer.QUERY_RESULT_EXT) / 1e6, sent};
    }
    return answers;
}"""


@pytest.fixture(scope="module")
def timers(server, binary, tmp_path_factory, pytestconfig):
    from playwright.sync_api import sync_playwright

    seen = {}
    with sync_playwright() as playwright:
        for name, persona, seed in (("windows", "windows", "42"), ("macos", "macos", "7"), ("linux", "linux", "42"), ("linux again", "linux", "42")):
            args = [*harness.switches(harness.Launch(persona, seed)), "--ignore-gpu-blocklist"]
            context = playwright.chromium.launch_persistent_context(str(tmp_path_factory.mktemp("timer")), executable_path=binary, headless=not pytestconfig.getoption("--headed"), args=args)
            page = context.pages[0]
            page.goto(f"{server.origin}/frame.html")
            seen[name] = page.evaluate(TIMER)
            context.close()
    return seen


def test_a_webgl_timestamp_answers_as_in_the_claimed_system(timers, record):
    record.update(timers)
    if not timers["windows"]:
        pytest.skip("no timer queries on this computer")
    for kind in timers["windows"]:
        windows, linux, again = (timers[name][kind] for name in ("windows", "linux", "linux again"))
        assert windows["ready"] and windows["time"] == 0, "Direct3D answers 0"
        assert not timers["macos"][kind]["ready"], "Metal does not answer"
        assert linux["ready"] and again["ready"]
        for start in (linux, again):
            assert 3 * 60 < start["time"] / 1000 < 3 * 86400 + 600, "a claimed computer runs for 3 minutes to 3 days"
        assert abs((linux["sent"] - linux["time"]) - (again["sent"] - again["time"])) > 1000, "two starts name one moment"


# A hidden frame of another site: the part of the second at which its timers wake.
WAKES = r"""() => new Promise((done) => {
    const frame = document.createElement("iframe");
    frame.sandbox = "allow-scripts"; frame.style.display = "none";
    frame.srcdoc = `<script>const wakes = [], wake = () => {
        wakes.push(performance.timeOrigin + performance.now());
        if (wakes.length < 9) setTimeout(wake, 300); else parent.postMessage(wakes, "*");
    }; setTimeout(wake, 300)<\/script>`;
    addEventListener("message", (event) => done(event.data.slice(4)));
    document.body.append(frame);
})"""


def _apart(one, other, grid=1000):
    """How far two moments are from each other within a second, or another step of a grid, in milliseconds."""
    return abs((one - other + grid / 2) % grid - grid / 2)


def test_the_timers_of_a_hidden_frame_do_not_tell_it(server, binary, record, tmp_path):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        for name, persona, seed in (("real", None, "host"), ("first", "windows", "42"), ("again", "windows", "42"), ("other", "macos", "7")):
            context = playwright.chromium.launch_persistent_context(str(tmp_path / name), executable_path=binary, headless=True, args=harness.switches(harness.Launch(persona, seed)),
                                                                      ignore_default_args=["--disable-background-timer-throttling"])
            page = context.pages[0]
            page.goto(f"{server.origin}/frame.html")
            record[name] = page.evaluate(WAKES)
            context.close()
    for name, wakes in record.items():
        assert statistics.median(_apart(wake, wakes[0]) for wake in wakes) < 20, f"{name}: the timers still wake on a grid of whole seconds"
    middle = {name: sorted(wakes, key=lambda wake: wake % 1000)[len(wakes) // 2] for name, wakes in record.items()}
    assert max(_apart(middle["first"], middle[name]) for name in ("again", "other")) > 5, "the starts share one part of the second"


# The time of day of each picture that a page draws.
PICTURES = """() => new Promise((done) => {
    const seen = [], next = (now) => {
        seen.push(performance.timeOrigin + now);
        if (seen.length < 60) requestAnimationFrame(next); else done(seen.slice(20));
    };
    requestAnimationFrame(next);
})"""

# Two playing videos, as in a call: the browser then sets the time between two pictures again.
TWO_VIDEOS = """async () => {
    for (let count = 0; count < 2; count++) {
        const canvas = document.createElement("canvas"), video = document.createElement("video");
        const context = canvas.getContext("2d");
        setInterval(() => { context.fillStyle = `hsl(${Date.now() / 10 % 360} 90% 50%)`; context.fillRect(0, 0, 300, 150); }, 30);
        video.muted = true;
        video.srcObject = canvas.captureStream(30);
        document.body.append(video);
        await video.play();
        for (let shown = 0; shown < 20; shown++) await new Promise((done) => video.requestVideoFrameCallback(done));
    }
}"""


def test_the_pictures_of_a_computer_without_a_monitor_do_not_tell_it(server, binary, record, tmp_path):
    """Chrome draws them on a grid of 16.666 ms, and without a monitor nothing but the browser says where it starts."""
    from playwright.sync_api import sync_playwright

    grid = 16.666
    with sync_playwright() as playwright:
        for seed in ("42", "43", "44", "45"):
            context = playwright.chromium.launch_persistent_context(str(tmp_path / seed), executable_path=binary, headless=True, args=harness.switches(harness.Launch("windows", seed)))
            page = context.pages[0]
            page.goto(f"{server.origin}/frame.html")
            for kind in ("still", "videos"):
                if kind == "videos":
                    page.evaluate(TWO_VIDEOS)
                pictures = page.evaluate(PICTURES)
                record[f"{kind} {seed}"] = pictures[0] + statistics.median((picture - pictures[0] + grid / 2) % grid - grid / 2 for picture in pictures)
            context.close()
    for kind in ("still", "videos"):
        assert max(_apart(record[f"{kind} 42"], record[f"{kind} {seed}"], grid) for seed in ("43", "44", "45")) > 0.5, f"the starts share one part of a picture's time ({kind})"
