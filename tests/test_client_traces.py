"""What a page notices of a client that takes a picture of the whole page, or that waits for new tabs (0299).

Both are sent by every client: Page.captureScreenshot with captureBeyondViewport, and Target.setAutoAttach.
"""

from __future__ import annotations

import base64
import io
import json
import os
import secrets
import socket
import subprocess
import sys
import time
import urllib.request

import pytest

import harness


@pytest.mark.parametrize("scale", ["1", "1.25", "1.5"])
def test_a_picture_of_the_whole_page_leaves_no_trace(binary, server, record, tmp_path, scale):
    image = pytest.importorskip("PIL.Image")
    sync_api = pytest.importorskip("playwright.sync_api")
    system = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
    with sync_api.sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(tmp_path), executable_path=binary, headless=True, no_viewport=True, ignore_default_args=["--hide-scrollbars"],
            args=[*harness.switches(harness.Launch(system, "42")), "--window-size=901,701", f"--force-device-scale-factor={scale}"])
        try:
            page = context.pages[0]
            page.goto(f"{server.origin}/whole-page-picture.html")
            page.wait_for_timeout(800)
            window = page.screenshot()
            before = page.evaluate("[seen.splice(0).length, numbers(), innerWidth - document.documentElement.clientWidth, devicePixelRatio]")
            pictures = []
            for _ in range(2):
                pictures.append(image.open(io.BytesIO(page.screenshot(full_page=True))).convert("RGB"))
                page.wait_for_timeout(500)
            record.update(before=before, seen=page.evaluate("seen"), after=page.evaluate("numbers()"), sizes=[p.size for p in pictures])
            same_window = page.screenshot() == window
        finally:
            context.close()
    assert before[0] > 0
    assert record["seen"] == []
    assert record["after"] == before[1]
    assert same_window, "the window looks different after the pictures"
    # The picture shows the whole page, and no scroll bar of the window, of an element or of a frame lies over it.
    for picture in pictures:
        assert [round(length / before[3]) for length in picture.size] == [1600, 3000]
        for y in range(picture.height):
            colours = picture.crop((0, y, picture.width, y + 1)).getextrema()
            assert all(high - low <= 3 for low, high in colours), f"something lies over the page at {y}"
        assert picture.getpixel((5, 5))[0] > 250 and picture.getpixel((picture.width - 5, picture.height - 5))[2] > 250


class Client:
    """A client that sends only what the test names. Playwright also makes every tab count as focused."""

    def __init__(self, address: str) -> None:
        host, path = address.removeprefix("ws://").split("/", 1)
        self.socket = socket.create_connection((host.split(":")[0], int(host.split(":")[1])), timeout=20)
        key = base64.b64encode(os.urandom(16)).decode()
        self.socket.sendall((f"GET /{path} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                             f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        self.stream = self.socket.makefile("rb")
        while self.stream.readline() not in (b"\r\n", b""):
            pass
        self.count = 0

    def send(self, method: str, params: dict | None = None, session: str | None = None) -> None:
        self.count += 1
        text = json.dumps({"id": self.count, "method": method, "params": params or {}, **({"sessionId": session} if session else {})}).encode()
        assert len(text) < 65536
        length = bytes([0x80 | len(text)]) if len(text) < 126 else bytes([0x80 | 126]) + len(text).to_bytes(2, "big")
        self.socket.sendall(b"\x81" + length + bytes(4) + text)

    def attached_page(self) -> tuple[str, str]:
        """The session and the address of the next page that the browser attaches."""
        while True:
            length = self.stream.read(2)[1]
            if length > 125:
                length = int.from_bytes(self.stream.read(2 if length == 126 else 8), "big")
            message = json.loads(self.stream.read(length))
            if message.get("method") == "Target.attachedToTarget" and message["params"]["targetInfo"]["type"] == "page":
                return message["params"]["sessionId"], message["params"]["targetInfo"]["url"]


def test_a_page_gets_its_events_when_a_client_waits_for_the_new_tab(binary, server, record, tmp_path):
    token = secrets.token_hex(8)
    process = subprocess.Popen(
        [binary, *harness.switches(harness.Launch("linux", "42")), "--headless=new", f"--user-data-dir={tmp_path}", "--no-first-run",
         "--no-default-browser-check", "--remote-debugging-port=0", *(["--no-sandbox"] if harness._sandbox_unavailable() else []),
         f"{server.origin}/opens-a-tab.html?token={token}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        server.wait(f"{token}-ready", 40)
        port = (tmp_path / "DevToolsActivePort").read_text().split()[0]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=20) as answer:
            client = Client(json.load(answer)["webSocketDebuggerUrl"])
        client.send("Target.setAutoAttach", {"autoAttach": True, "waitForDebuggerOnStart": True, "flatten": True})
        page, address = client.attached_page()
        assert token in address
        client.send("Runtime.runIfWaitingForDebugger", session=page)
        client.send("Runtime.evaluate", {"expression": "openTab()", "userGesture": True}, page)
        new_tab, _ = client.attached_page()
        # A client asks for its domains first. By then the browser has told the page that it is hidden.
        time.sleep(0.5)
        client.send("Runtime.runIfWaitingForDebugger", session=new_tab)
        record.update(steps=server.wait(token, 20))
    finally:
        process.terminate()
        process.wait(timeout=20)
    # As in a browser without a client: the page that opens the tab is still the visible one, and the events follow.
    assert record["steps"] == [["before", "visible", True], ["opened", "visible", True],
                               ["blur", "visible", False], ["visibilitychange", "hidden", False]]
