"""What a page reads of its window while its tab is not the one that the window shows, as in stock Chrome.

A tab that opened behind another one reads 0 for all numbers until it is shown, and still at the event that tells it so,
on every system (0173). A tab that was shown and is hidden again keeps the numbers of the window on Windows and macOS.
On Linux it has those of the page itself (0254); a Linux profile on a Mac still keeps those of the window. Google Chrome
runs the test too when CHROME_BIN names one, or google-chrome is on the PATH.
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import sys
import urllib.request

import pytest

import harness

HOST = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")


@pytest.mark.parametrize("chrome", ["windows", "macos", "linux", "google-chrome"])
def test_a_tab_behind_another_reads_its_window_as_on_the_claimed_system(binary, server, record, tmp_path, chrome):
    path, claim = binary, chrome
    if chrome == "google-chrome":
        path, claim = os.environ.get("CHROME_BIN") or shutil.which("google-chrome") or shutil.which("chrome"), HOST
        if not path:
            pytest.skip("Google Chrome is not installed (set CHROME_BIN)")
    # Playwright makes every tab count as visible, so nothing is attached here. The second address opens behind the first,
    # which Chrome does with a real window only.
    first, second = secrets.token_hex(8), secrets.token_hex(8)
    process = subprocess.Popen(
        [path, *(harness.switches(harness.Launch(chrome, "42")) if path == binary else []), f"--user-data-dir={tmp_path}", "--no-first-run",
         "--no-default-browser-check", "--password-store=basic", "--use-mock-keychain", "--remote-debugging-port=0", "--window-size=700,500",
         *(["--no-sandbox"] if harness._sandbox_unavailable() else []),
         f"{server.origin}/tab-behind.html?token={first}", f"{server.origin}/tab-behind.html?token={second}"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        shown = server.wait(f"{first}-start-visible", 40)
        record.update(shown=shown, behind=server.wait(f"{second}-start-hidden", 20))
        address = f"http://127.0.0.1:{(tmp_path / 'DevToolsActivePort').read_text().split()[0]}/json"
        with urllib.request.urlopen(f"{address}/list", timeout=20) as answer:
            tab = next(tab["id"] for tab in json.load(answer) if second in tab["url"])
        urllib.request.urlopen(f"{address}/activate/{tab}", timeout=20).close()
        record.update(event=server.wait(f"{second}-visible-event", 20), then_shown=server.wait(f"{second}-visible", 20),
                      hidden=server.wait(f"{first}-hidden", 20))
    finally:
        process.terminate()
        process.wait(timeout=20)
    x, y, width, height, inner_width, inner_height = shown
    assert width + 8 * harness.NO_DESKTOP >= inner_width > 0 and height > inner_height > 0
    assert record["behind"][:4] == record["event"][:4] == [0, 0, 0, 0]
    assert record["then_shown"][:4] == shown[:4]
    if claim == "linux" and HOST != "macos":
        assert record["hidden"][2:4] == record["hidden"][4:] and record["hidden"][1] > y
    else:
        assert record["hidden"][:4] == shown[:4]
