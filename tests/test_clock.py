"""--fingerprint-clock-offset: the browser has a clock of its own (0298).

A site compares its own time with Date.now() and knows the error of the computer's clock, which all profiles share. With
the switch the whole browser is that much ahead, so every other time that a page or a server gets has to agree with
Date.now(). Without it nothing differs from the computer's clock.
"""

from __future__ import annotations

import os
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time

import pytest

import harness
from test_start_of_computer import CLOCKS, SOFTWARE, TIMER

OFFSETS = (0, 5_000, -90_000)
#: Two readings agree within this many milliseconds, a time that is told in whole seconds within one second more.
CLOSE, SECOND = 300, 1_000

# By how many milliseconds each time is ahead of Date.now(). `call` is what the other side of a call is told.
TIMES = """async () => {
    const ahead = {};
    const heard = (from) => new Promise((resolve) => from.addEventListener("message", (event) => resolve(event.data), {once: true}));
    ahead.origin = performance.timeOrigin + performance.now() - Date.now();

    const worker = new Worker(URL.createObjectURL(new Blob(["onmessage = () => postMessage([Date.now(), performance.timeOrigin + performance.now()])"])));
    worker.postMessage(0);
    [ahead.worker, ahead.workerOrigin] = (await heard(worker)).map((time) => time - Date.now());

    const root = await navigator.storage.getDirectory(), handle = await root.getFileHandle("now", {create: true});
    const writer = await handle.createWritable(); await writer.write("text"); await writer.close();
    const file = await handle.getFile();
    ahead.file = file.lastModified - Date.now();
    if (await file.text() !== "text") throw new Error("the file cannot be read");
    ahead.newFile = new File([], "new").lastModified - Date.now();

    document.cookie = "clock=1; max-age=3600";
    ahead.cookie = (await cookieStore.get("clock")).expires - 3600e3 - Date.now();
    ahead.document = Date.parse(document.lastModified) - Date.now();

    const certificate = await RTCPeerConnection.generateCertificate({name: "ECDSA", namedCurve: "P-256", expires: 3600e3});
    ahead.certificate = certificate.expires - 3600e3 - Date.now();

    const canvas = document.createElement("canvas"), paint = canvas.getContext("2d");
    const timer = setInterval(() => { paint.fillStyle = `hsl(${Math.random() * 360} 80% 50%)`; paint.fillRect(0, 0, 300, 150); }, 30);
    const caller = new RTCPeerConnection(), called = new RTCPeerConnection();
    caller.onicecandidate = (event) => event.candidate && called.addIceCandidate(event.candidate);
    called.onicecandidate = (event) => event.candidate && caller.addIceCandidate(event.candidate);
    caller.addTrack(canvas.captureStream(30).getVideoTracks()[0]);
    await caller.setLocalDescription(); await called.setRemoteDescription(caller.localDescription);
    await called.setLocalDescription(); await caller.setRemoteDescription(called.localDescription);
    for (let i = 0; i < 100 && ahead.call === undefined; i++) {
        await new Promise((resolve) => setTimeout(resolve, 100));
        for (const report of (await called.getStats()).values())
            if (report.type === "remote-outbound-rtp" && report.remoteTimestamp) ahead.call = report.remoteTimestamp - report.timestamp;
    }
    clearInterval(timer); caller.close(); called.close();
    return ahead;
}"""


def _open(playwright, binary, folder, offset, *more, persona="windows", headless=True):
    switches = harness.switches(harness.Launch(persona, "42", args=[f"--fingerprint-clock-offset={offset}"] if offset else []))
    return playwright.chromium.launch_persistent_context(str(folder), executable_path=binary, headless=headless, args=[*switches, *more])


def _ahead(page_or_frame):
    """By how many milliseconds Date.now() there is ahead of the clock of this computer."""
    readings = []
    for _ in range(5):
        before = time.time()
        seen = page_or_frame.evaluate("Date.now()")
        after = time.time()
        readings.append((after - before, seen - (before + after) * 500))
    return min(readings)[1]


@pytest.mark.parametrize("offset", OFFSETS)
def test_every_time_that_a_page_reads_is_ahead_by_the_offset(server, binary, record, tmp_path, offset):
    from playwright.sync_api import sync_playwright

    chosen, unpacked = tmp_path / "chosen.txt", tmp_path / "unpacked.txt"
    with sync_playwright() as playwright:
        context = _open(playwright, binary, tmp_path / "profile", offset, "--site-per-process")
        page = context.pages[0]
        page.goto(f"{server.origin}/frame.html")
        record["window"] = _ahead(page)
        page.evaluate("""(address) => new Promise((resolve) => {
            const frame = document.createElement("iframe"); frame.onload = resolve; frame.src = address; document.body.append(frame);
        })""", f"{server.origin.replace('127.0.0.1', 'localhost')}/frame.html")
        record["frame"] = _ahead(page.frames[-1])
        record["times"] = page.evaluate(TIMES)

        chosen.write_text("chosen")
        unpacked.write_text("unpacked")
        os.utime(unpacked, (1_700_000_000, 1_700_000_000))
        page.set_content('<input type="file" multiple>')
        page.set_input_files("input", [chosen, unpacked])
        record["files"] = page.evaluate("async () => Promise.all([...document.querySelector('input').files].map(async (file) => [file.lastModified, await file.text()]))")
        context.close()
    assert abs(record["window"] - offset) < CLOSE and abs(record["frame"] - offset) < CLOSE
    for name, ahead in record["times"].items():
        assert abs(ahead) < CLOSE + SECOND * (name in ("document", "certificate", "cookie")), f"{name} does not agree with Date.now()"
    assert "call" in record["times"], "no report of the other side of the call"
    (chosen_time, chosen_text), (unpacked_time, unpacked_text) = record["files"]
    assert (chosen_text, unpacked_text) == ("chosen", "unpacked")
    assert abs(chosen_time - chosen.stat().st_mtime * 1000 - offset) < 2
    assert unpacked_time == 1_700_000_000_000


@pytest.mark.parametrize("offset", OFFSETS)
def test_a_card_that_counts_the_time_of_day_agrees(server, binary, record, tmp_path, pytestconfig, offset):
    """A card has its clock from the computer. 0264 moves it by up to 1,074 ms."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        # Only a Linux profile gets a time from WebGL, and on Linux only with --headed.
        context = _open(playwright, binary, tmp_path / "profile", offset, "--ignore-gpu-blocklist", *SOFTWARE.get(sys.platform, ()),
                        persona="linux", headless=not pytestconfig.getoption("--headed"))
        page = context.pages[0]
        page.goto(f"{server.origin}/frame.html")
        webgpu = page.evaluate(CLOCKS)
        # How late each time is, and by how much of that the page read Date.now() later.
        late = {kind: (seen["sent"] - seen["time"], 0) for kind, seen in page.evaluate(TIMER).items()}
        context.close()
    if "card" in webgpu:
        late["webgpu"] = webgpu["card"], webgpu["waited"]
    record.update(late)
    late = {name: seen for name, seen in late.items() if abs(seen[0]) < 86400e3}
    if not late:
        pytest.skip("no card here counts the time of day")
    for name, (value, waited) in late.items():
        assert -CLOSE - SECOND < value < CLOSE + waited, f"{name} does not agree with Date.now()"


@pytest.mark.parametrize("offset", OFFSETS)
def test_a_server_gets_its_sessions_back(binary, record, tmp_path, offset):
    """The time that is written into a TLS session and the time it is compared with are of one clock."""
    from playwright.sync_api import sync_playwright

    if not shutil.which("openssl"):
        pytest.skip("needs openssl for a certificate")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-days", "2", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=DNS:localhost", "-keyout", tmp_path / "key", "-out", tmp_path / "certificate"], check=True, capture_output=True)
    settings = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    settings.load_cert_chain(tmp_path / "certificate", tmp_path / "key")
    listener = socket.create_server(("127.0.0.1", 0))
    resumed = record["resumed"] = []

    def serve():
        while True:
            try:
                plain, _ = listener.accept()
            except OSError:
                return
            try:
                with settings.wrap_socket(plain, server_side=True) as connection:
                    connection.settimeout(5)
                    if connection.recv(65536):
                        resumed.append(connection.session_reused)
                        connection.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok")
            except OSError:
                pass  # a connection that the browser opened ahead and did not use

    threading.Thread(target=serve, daemon=True).start()
    try:
        with sync_playwright() as playwright:
            context = _open(playwright, binary, tmp_path / "profile", offset, "--ignore-certificate-errors")
            for turn in range(3):
                context.pages[0].goto(f"https://localhost:{listener.getsockname()[1]}/{turn}")
            context.close()
    finally:
        listener.close()
    assert resumed[-1], "the browser threw a new session away"
