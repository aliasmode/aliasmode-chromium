"""What an extension loaded with --load-extension hears when the browser starts, over three launches of one profile.

Patches 0178 and 0197: the first launch is an install, the next one a browser start, and a launch with another
version an update and a browser start, as for an extension from the store. Patch 0280: a package of the store is told
that it is installed, not in development.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

import harness

BACKGROUND = """
const say = async (text) => {
  const { installType } = await chrome.management.getSelf();
  fetch(`http://127.0.0.1:PORT/event?text=${encodeURIComponent(`${installType} ${text}`)}`);
};
chrome.runtime.onInstalled.addListener((details) => say(`installed ${details.reason}`));
chrome.runtime.onStartup.addListener(() => say("startup"));
"""


def _launch(binary, profile, extension, heard, headed):
    """One launch: the events until none came for three seconds, or ten seconds without any."""
    del heard[:]
    command = [binary, *harness.switches(harness.Launch(None, "42")), f"--user-data-dir={profile}",
               f"--load-extension={extension}", "--no-first-run", "--no-default-browser-check"]
    if not headed:
        command.append("--headless=new")
    if harness._sandbox_unavailable():
        command.append("--no-sandbox")
    process = subprocess.Popen([*command, "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        start = time.monotonic()
        while time.monotonic() - start < 10 and not (heard and time.monotonic() - heard[-1][1] > 3):
            time.sleep(0.1)
        return sorted(text for text, _ in heard)
    finally:
        process.terminate()
        process.wait(timeout=20)


@pytest.mark.skipif(sys.platform == "win32", reason="Windows ends a process before it saves its extensions")
def test_a_restart_is_a_browser_start_for_the_extension(binary, pytestconfig, record):
    headed = pytestconfig.getoption("--headed")
    heard: list[tuple[str, float]] = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            heard.append((parse_qs(urlsplit(self.path).query)["text"][0], time.monotonic()))
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory(prefix="apostate-extension-", ignore_cleanup_errors=True) as folder:
        extension, profile = Path(folder) / "extension", Path(folder) / "profile"
        extension.mkdir()
        (extension / "background.js").write_text(BACKGROUND.replace("PORT", str(server.server_port)))

        def version(number):
            (extension / "manifest.json").write_text(json.dumps({
                "manifest_version": 3, "name": "start", "version": number,
                "update_url": "https://clients2.google.com/service/update2/crx",
                "background": {"service_worker": "background.js"}, "host_permissions": ["http://127.0.0.1/*"]}))

        version("1.0")
        launches = [_launch(binary, profile, extension, heard, headed) for _ in range(3)]
        version("1.1")
        launches.append(_launch(binary, profile, extension, heard, headed))
    server.shutdown()
    record["launches"] = launches
    assert launches == [["normal installed install"], ["normal startup"], ["normal startup"],
                        ["normal installed update", "normal startup"]]
