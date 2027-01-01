"""Answers that Chrome compiles per system, and sounds that its libraries compute per system, are those of the claimed one.

The values are those of stock Chrome 160 on Windows (x64 and ARM), macOS (Apple chip and Intel) and Linux. Google Chrome
runs the tests as the system it is on when CHROME_BIN names one, or google-chrome is on the PATH.
"""

from __future__ import annotations

import os
import shutil
import socket
import statistics
import sys

import pytest

import harness

HOST = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
WINDOWS_FONTS = os.environ.get("ALIASMODE_WINDOWS_FONTS")
ANSWERS = """async () => {
  const r = {}, address = (text) => { try { return new URL(text).href; } catch { return null; } };
  const gzip = new Blob(["x"]).stream().pipeThrough(new CompressionStream("gzip"));
  r.gzip = new Uint8Array(await new Response(gzip).arrayBuffer())[9];
  r.addresses = ["file:///c|/x/../y", "file://c:/a", "file:////server/a", "file:///C:/a/../../b", "c:\\\\a"].map(address);
  const low = (canvas, kind) => canvas.getContext(kind, { desynchronized: true })?.getContextAttributes().desynchronized ?? null;
  r.desynchronized = [low(document.createElement("canvas"), "2d"), low(new OffscreenCanvas(9, 9), "2d"),
    low(document.createElement("canvas"), "webgl"), low(document.createElement("canvas"), "webgl2"), low(new OffscreenCanvas(9, 9), "webgl")];
  const context = new AudioContext(), { stream } = context.createMediaStreamDestination();
  r.rates = ["audio/mp4", "audio/webm"].flatMap((mimeType) => [50000, 100000, 150000, 500000].map((audioBitsPerSecond) => {
    const recorder = new MediaRecorder(stream, { mimeType, audioBitsPerSecond });
    recorder.start(); const rate = recorder.audioBitsPerSecond; recorder.stop(); return rate; }));
  r.sampleRate = context.sampleRate;
  r.channels = context.destination.maxChannelCount;
  await context.close();
  const text = document.createElement("canvas").getContext("2d"), width = (letter) => text.measureText(letter).width;
  // A font of this computer whose letters all have one width.
  const font = ["monospace", '"Courier New"', "Courier", "Menlo", "Consolas"].map((name) => `100px ${name}`).find((name) => { text.font = name; return width("i") === width("W"); });
  const wide = (type) => {
    const field = document.body.appendChild(document.createElement("input")); field.type = type; field.style = `font:${font};position:absolute`;
    const box = field.getBoundingClientRect(); field.remove(); return box.width; };
  const named = document.body.appendChild(document.createElement("p"));
  r.fonts = ["menu", "small-caption", "status-bar", "caption", "icon", "message-box"].map((font) => {
    named.style.font = font; const { fontFamily, fontSize } = getComputedStyle(named); return `${fontFamily} ${fontSize}`; });
  // The characters between a date and a time: a comma and a space, or a space.
  r.between = 2 + Math.round((wide("datetime-local") - wide("date") - wide("time")) / width("0"));
  r.latency = [];
  for (const latencyHint of ["interactive", "balanced", "playback", 0, 0.013, 0.03, 0.1, 0.5]) {
    const one = new AudioContext({ latencyHint });
    r.latency.push(Math.round(one.baseLatency * one.sampleRate));
    await one.close();
  }
  return r;
}"""
PROFILER = """async () => {
  const intervals = [];
  for (const sampleInterval of [1, 25]) {
    const profiler = new Profiler({ sampleInterval, maxBufferSize: 10 });
    intervals.push(profiler.sampleInterval); await profiler.stop();
  }
  return intervals;
}"""
# Six thousand samples of a sound, or a decoded file, as the first bytes of their SHA-256.
SOUNDS = """async () => {
  const hash = async (data) => [...new Uint8Array(await crypto.subtle.digest("SHA-256", data), 0, 6)].map((b) => b.toString(16).padStart(2, "0")).join("");
  const render = async (build) => {
    const context = new OfflineAudioContext(1, 6000, 44100), wave = (type, hertz) => {
      const node = context.createOscillator(); node.type = type; node.frequency.value = hertz; node.start(); return node; };
    const node = build(context, wave); node.connect(context.destination);
    return [node, await hash((await context.startRendering()).getChannelData(0))];
  };
  const r = { filters: {}, decibels: [] };
  for (const type of ["lowpass", "highpass", "bandpass", "lowshelf", "highshelf", "peaking", "notch", "allpass"])
    [, r.filters[type]] = await render((context, wave) => {
      const filter = context.createBiquadFilter(); filter.type = type; filter.frequency.value = 900; filter.Q.value = 3; filter.gain.value = 7;
      wave("sawtooth", 440).connect(filter); return filter; });
  [, r.modulated] = await render((context, wave) => {
    const saw = wave("sawtooth", 440), gain = context.createGain(); gain.gain.value = 100;
    wave("sine", 30).connect(gain); gain.connect(saw.frequency); return saw; });
  [, r.low] = await render((context, wave) => wave("sine", 30));
  r.ramps = [];
  for (const set of [
    (offset) => { offset.setValueAtTime(0.01, 0); offset.linearRampToValueAtTime(1, 0.1); },
    (offset) => { offset.setValueAtTime(0.01, 0); offset.setTargetAtTime(1, 0.01, 0.03); },
    (offset) => offset.setValueCurveAtTime(new Float32Array(100).map((_, i) => ((i * 7919) % 100) / 100), 0.00321, 0.09)])
    r.ramps.push((await render((context) => { const node = context.createConstantSource(); set(node.offset); node.start(); return node; }))[1]);
  const noise = (i) => ((i * 48271) % 2003) / 1001.5 - 1;
  const file = new DataView(new ArrayBuffer(18044)), words = (at, value) => [...value].forEach((letter, i) => file.setUint8(at + i, letter.charCodeAt(0)));
  words(0, "RIFF"); words(8, "WAVEfmt "); words(36, "data");
  for (const [at, value] of [[4, 18036], [16, 16], [24, 48000], [28, 96000], [40, 18000]]) file.setUint32(at, value, true);
  for (const [at, value] of [[20, 1], [22, 1], [32, 2], [34, 16]]) file.setUint16(at, value, true);
  for (let i = 0; i < 9000; i++) file.setInt16(44 + 2 * i, noise(i) * 32767, true);
  r.resampled = await hash((await new OfflineAudioContext(1, 128, 44100).decodeAudioData(file.buffer)).getChannelData(0));
  const two = new OfflineAudioContext(2, 6000, 44100), six = two.createBuffer(6, 6000, 44100), player = two.createBufferSource();
  for (let j = 0; j < 6; j++) six.getChannelData(j).forEach((_, i, data) => { data[i] = noise(i + 77 * j); });
  player.buffer = six; player.connect(two.destination); player.start();
  const mixed = await two.startRendering();
  r.mixed = await hash(new Float32Array([...mixed.getChannelData(0), ...mixed.getChannelData(1)]));
  [, r.compressed] = await render((context, wave) => {
    const compressor = context.createDynamicsCompressor(); wave("sawtooth", 440).connect(compressor); return compressor; });
  r.echoes = [];
  const filled = (context, length, value) => {
    const buffer = context.createBuffer(1, length, 44100); buffer.getChannelData(0).forEach((_, i, data) => { data[i] = value(i); }); return buffer; };
  for (const disableNormalization of [false, true])
    r.echoes.push((await render((context, wave) => {
      const echo = new ConvolverNode(context, { disableNormalization, buffer: filled(context, 3001, (i) => noise(i) * (1 - i / 3001)) });
      wave("sawtooth", 440).connect(echo); return echo; }))[1]);
  r.echoes.push((await render((context) => {
    const echo = new ConvolverNode(context, { disableNormalization: true, buffer: filled(context, 100, (i) => -1 / (i + 1)) });
    const player = context.createBufferSource(); player.buffer = filled(context, 5000, (i) => i % 700 > 400 ? noise(i) : 0); player.connect(echo); player.start(); return echo; }))[1]);
  r.shaped = [];
  for (const oversample of ["2x", "4x"])
    r.shaped.push((await render((context, wave) => {
      const shaper = new WaveShaperNode(context, { curve: new Float32Array([-1, -0.3, 0, 0.8, 1]), oversample }); wave("sawtooth", 440).connect(shaper); return shaper; }))[1]);
  // Angles, detuned notes and decibels ask the C library.
  const many = async (count, build) => {
    const all = []; for (let i = 0; i < count; i++) all.push((await render((context, wave) => build(context, wave("sawtooth", 440), i)))[1]);
    return hash(new TextEncoder().encode(all.join())); };
  r.panned = await many(40, (context, saw, i) => saw.connect(new PannerNode(context, {
    positionX: 5 * noise(i), positionY: i && 5 * noise(i + 50), positionZ: i && 5 * noise(i + 99), coneInnerAngle: 60, coneOuterAngle: 300, coneOuterGain: 0.2 })));
  r.detuned = await many(8, (context, saw, i) => { saw.detune.setValueAtTime(1200 * noise(i), 0); saw.detune.linearRampToValueAtTime(1200 * noise(i + 9), 0.1); return saw; });
  r.pressed = await many(40, (context, saw, i) => saw.connect(new DynamicsCompressorNode(context, { threshold: 45 * noise(i) - 45, ratio: 10 + 9 * noise(i + 50) })));
  for (const fftSize of [256, 2048, 8192]) {
    const [analyser] = await render((context, wave) => {
      const node = context.createAnalyser(); node.fftSize = fftSize; wave("sawtooth", 997).connect(node); return node; });
    const levels = new Float32Array(analyser.frequencyBinCount); analyser.getFloatFrequencyData(levels);
    r.decibels.push(await hash(levels));
  }
  return [(await navigator.userAgentData.getHighEntropyValues(["architecture"])).architecture, r];
}"""
SYSTEMS = {
    "windows": {
        "gzip": 10, "addresses": ["file:///C:/y", "file:///C:/a", "file://server/a", "file:///C:/b", "file:///C:/a"],
        "desynchronized": [True, True, True, True, False], "rates": [96000, 128000, 160000, 192000, 50000, 100000, 150000, 500000],
        "latency": [480, 480, 960, 128, 960, 1440, 4800, 8160], "between": 1, "fonts": ['"Segoe UI" 12px'] * 3 + ["Arial 16px"] * 3,
    },
    "macos": {
        "gzip": 19, "addresses": ["file:///c%7C/y", None, "file:///server/a", "file:///b", "c:\\a"],
        "desynchronized": [True, True, False, False, False], "rates": [50000, 100000, 150000, 500000] * 2,
        "latency": [256, 480, 1024, 128, 640, 1536, 8192, 8192], "between": 2, "fonts": ["Arial 16px"] * 6,
    },
    "linux": {
        "gzip": 3, "addresses": ["file:///c%7C/y", None, "file:///server/a", "file:///b", "c:\\a"],
        "desynchronized": [True, True, True, True, False], "rates": [50000, 100000, 150000, 500000] * 2,
        "latency": [512, 480, 1024, 128, 640, 1536, 4864, 8192], "between": 2, "fonts": ["Arial 16px"] * 6,
    },
}
INTERVALS = {"windows": [16, 32], "macos": [10, 30], "linux": [10, 30]}
X64 = {
    "filters": {"lowpass": "19c34cfcab2f", "allpass": "db045d1e28ac"}, "modulated": "60b2a1775fc3", "compressed": "7b418185d32e",
    "low": "f35c0e6d4a54", "ramps": ["9c0f5da88632", "97d3d47a8d81", "cfbca5470136"], "resampled": "14569412faff", "mixed": "7ab118436b39",
}
ARM = {
    "modulated": "e05d2b19f5bc", "decibels": ["09173a95cc76", "ad87deb68541", "d24cc9d7b592"],
    "low": "1391e3590f45", "ramps": ["088b289a44be", "83252f9915d1", "6a90fa08d286"], "resampled": "8e9b01eed4db",
}
# On an Intel Mac a convolution ("echoes", "shaped") follows the place in memory, so there is no value for it.
PC = {"echoes": ["54a095cf6931", "b1e3a4907c5b", "e9e777c03ff0"], "shaped": ["212d9645be53", "90f43d98c3e3"], "detuned": "ee261d0b7e1d"}
# The decibels and the angles of a Linux profile are those of the C library of this computer: glibc 2.41 changed them.
HEARD = {
    ("windows", "x86"): {
        **X64, **PC, "decibels": ["2ad66ca575ef", "a8fb4e2b49a7", "9cf84e3cd631"], "panned": "0d7b5eb8619d", "pressed": "be269acfac22",
    },
    ("linux", "x86"): {**X64, **PC},
    ("macos", "arm"): {
        **ARM, "filters": {
            "lowpass": "50e75aa2582d", "highpass": "fb8ccc49ff07", "bandpass": "45ddd21c582f", "lowshelf": "c05a27a1f2fe",
            "highshelf": "4177031356a0", "peaking": "71c28d1efa57", "notch": "8a0c296780fc", "allpass": "6d9e7596829c"},
        "compressed": "576164fd4846", "mixed": "dae0234678b9",
        "echoes": ["1f1665387f29", "f7b1586e6068", "fe227054605e"], "shaped": ["51eb578a2e02", "9c53fd0c0460"],
        "panned": "e11cd3461c12", "detuned": "7897f3b3641e", "pressed": "a103e936c758",
    },
    ("macos", "x86"): {
        **X64, "filters": {"lowpass": "3ec6a00d8d40", "allpass": "d829aa4455b7"}, "mixed": "dae0234678b9",
        "decibels": ["2ad66ca575ef", "16ac16926816", "7907ea7472d1"],
        "panned": "4ee67f593d7f", "detuned": "8523396c3c30", "pressed": "be269acfac22",
    },
    ("windows", "arm"): {**ARM, "filters": {"lowpass": "77b1fc00088a", "allpass": "979622fc6b38"}, "mixed": "7ab118436b39"},
}


@pytest.fixture(params=[*SYSTEMS, "google-chrome"])
def opened(request, binary, server, tmp_path):
    from playwright.sync_api import sync_playwright

    ours = request.param in SYSTEMS
    path = binary if ours else os.environ.get("CHROME_BIN") or shutil.which("google-chrome") or shutil.which("chrome")
    if not path:
        pytest.skip("Google Chrome is not installed (set CHROME_BIN)")
    args = harness.switches(harness.Launch(request.param, "42")) if ours else []
    if request.param == "windows" and WINDOWS_FONTS and HOST != "windows":
        args.append(f"--aliasmode-windows-fonts={WINDOWS_FONTS}")
    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(str(tmp_path), executable_path=path, headless=True, args=args)
        page = context.pages[0]
        page.goto(f"{server.origin}/frame.html")
        yield request.param if ours else HOST, page, ours
        context.close()


def test_a_page_gets_the_answers_of_the_claimed_system(opened, record):
    system, page, ours = opened
    record.update(page.evaluate(ANSWERS))
    expected = dict(SYSTEMS[system])
    if ours:
        expected.update(sampleRate=48000, channels=2)  # not those of this computer's sound device
    elif record["sampleRate"] != 48000:
        del expected["latency"]  # of the sound card of this computer
    if not ours and "MS Shell Dlg" in record["fonts"][0]:
        del expected["fonts"]  # Windows without a desktop, such as a service
    without = [index for index, value in enumerate(record["desynchronized"]) if value is None]  # a computer without WebGL
    expected["desynchronized"] = [None if index in without else value for index, value in enumerate(expected["desynchronized"])]
    assert set(without) <= {2, 3, 4} and {name: record[name] for name in expected} == expected


def test_the_profiler_has_the_clock_of_the_claimed_system(opened, record):
    system, page, _ = opened
    page.route("**/profiled.html", lambda route: route.fulfill(headers={"document-policy": "js-profiling"}, content_type="text/html", body="x"))
    page.goto(page.url.replace("frame", "profiled"))
    record["intervals"] = page.evaluate(PROFILER)
    assert record["intervals"] == INTERVALS[system]


def test_a_wait_ends_at_a_tick_on_windows_only(opened, record):
    """The ticks are 15.6 ms apart."""
    system, page, _ = opened
    if system == "windows" and sys.platform == "win32":
        pytest.skip("other programs can make the ticks of a Windows computer finer, for Google Chrome too")
    record["waits"] = page.evaluate("""async () => {
        const waits = [];
        for (let i = 0; i < 20; i++) {
            const start = performance.now(); await scheduler.postTask(() => 0, { delay: 1 }); waits.push(performance.now() - start); }
        return waits; }""")
    record["blocked"] = page.evaluate("""async () => {
        const worker = new Worker(URL.createObjectURL(new Blob([`
            const cell = new Int32Array(new WebAssembly.Memory({initial: 1, maximum: 1, shared: true}).buffer), waits = [];
            for (let i = 0; i < 20; i++) { const start = performance.now(); Atomics.wait(cell, 0, 0, 1); waits.push(performance.now() - start); }
            postMessage(waits)`])));
        return new Promise((done) => worker.onmessage = (event) => done(event.data)); }""")
    for waits in (record["waits"], record["blocked"]):
        assert (statistics.median(waits) > 10) == (system == "windows"), record


def test_a_refused_connection_takes_as_long_as_on_the_claimed_system(opened, record):
    """Windows asks a server that refuses a connection four more times, half a second apart."""
    system, page, _ = opened
    if HOST == "windows" != system:
        pytest.skip("Windows asks again for every profile")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route, socket.socket() as closed:
        route.connect(("192.0.2.1", 9))  # sends nothing: it only names this computer's own address
        closed.bind((route.getsockname()[0], 0))
        address = "http://%s:%d/" % closed.getsockname()
    with page.expect_event("requestfailed") as failed:
        record["time"] = page.evaluate("""async (address) => {
            const start = performance.now(); await fetch(address).catch(() => 0); return performance.now() - start; }""", address)
    if failed.value.failure != "net::ERR_CONNECTION_REFUSED":
        pytest.skip(f"this computer's own address does not refuse: {failed.value.failure}")
    assert (record["time"] >= 2000) == (system == "windows")


def test_the_depth_of_calls_does_not_tell_the_length_of_the_arguments(binary, server, tmp_path, record):
    """macOS keeps the arguments of a page's process on the stack that the page's calls use."""
    from playwright.sync_api import sync_playwright

    depths = record["depths"] = []
    with sync_playwright() as playwright:
        for count in (1, 4000):
            closed = ",".join(map(str, range(20000, 20000 + count)))
            context = playwright.chromium.launch_persistent_context(
                str(tmp_path / str(count)), executable_path=binary, headless=True,
                # The compiler makes the frames of a hot function smaller, at a moment that depends on the load.
                args=[*harness.switches(harness.Launch(HOST, "42")), f"--aliasmode-closed-loopback-ports={closed}",
                      "--js-flags=--jitless"])
            page = context.pages[0]
            page.goto(f"{server.origin}/frame.html")
            depths.append(page.evaluate("""() => {
                let depth = 0; const call = () => { depth++; call(); };
                try { call(); } catch {}
                return depth; }"""))
            context.close()
    assert depths[0] == pytest.approx(depths[1], abs=50)


def test_a_name_for_vertical_text_is_a_font_on_windows_only(opened, record):
    system, page, _ = opened
    if system == "windows" and not (WINDOWS_FONTS or HOST == "windows"):
        pytest.skip("set ALIASMODE_WINDOWS_FONTS to a folder with the fonts of Windows 11")
    record["found"] = page.evaluate("""(names) => {
        const text = document.createElement("canvas").getContext("2d");
        const width = (font) => { text.font = `100px ${font}`; return text.measureText("mmmwwwlliWAVE").width; };
        return names.filter((name) => width(`"${name}", monospace`) !== width("monospace"));
    }""", ["@Arial", "@Verdana", "@@Arial", "@No such font"])
    assert record["found"] == (["@Arial", "@Verdana"] if system == "windows" else [])


def test_a_sound_is_computed_as_on_the_claimed_computer(opened, record):
    system, page, _ = opened
    architecture, sounds = page.evaluate(SOUNDS)
    record.update({"architecture": architecture, "sounds": sounds})
    if (system, architecture) not in HEARD:
        pytest.skip(f"no stock values for {system} on {architecture}")
    expected = HEARD[system, architecture]
    sounds["filters"] = {name: sounds["filters"][name] for name in expected["filters"]}
    assert {name: sounds[name] for name in expected} == expected


@pytest.mark.parametrize("system", ["windows", "linux"])
def test_a_scroll_bar_has_whole_pixels_at_125_percent(binary, server, tmp_path, record, system):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(tmp_path), executable_path=binary, headless=True, no_viewport=True, ignore_default_args=["--hide-scrollbars"],
            args=[*harness.switches(harness.Launch(system, "42")), "--force-device-scale-factor=1.25"])
        page = context.pages[0]
        page.goto(f"{server.origin}/frame.html")
        record["bars"] = page.evaluate("""() => ["auto", "thin"].map((width) => {
            const box = document.body.appendChild(document.createElement("div"));
            box.style = `width:100px;height:100px;overflow:scroll;scrollbar-width:${width}`; box.innerHTML = "<p>x</p>";
            return 100 - box.firstChild.getBoundingClientRect().width; })""")
        context.close()
    assert record["bars"] == pytest.approx([15.2, 10.4], abs=0.01)
