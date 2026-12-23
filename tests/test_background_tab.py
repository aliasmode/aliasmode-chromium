"""A tab in the background reports its window as in stock Chrome.

Google Chrome runs the test too when CHROME_BIN names one, or google-chrome is on the PATH.
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import sys
import time

import pytest

import harness


@pytest.mark.skipif(sys.platform == "win32", reason="the pipe is file descriptors 3 and 4")
@pytest.mark.parametrize("chrome", ["ours", "google-chrome"])
def test_a_tab_in_the_background_has_no_size_until_it_is_shown(binary, server, record, tmp_path, chrome):
    path = binary if chrome == "ours" else os.environ.get("CHROME_BIN") or shutil.which("google-chrome") or shutil.which("chrome")
    if not path:
        pytest.skip("Google Chrome is not installed (set CHROME_BIN)")
    # Playwright makes every tab count as visible, so this opens the tab over a pipe of its own.
    read, commands = os.pipe()
    answers, write = os.pipe()
    start = "import os, sys; os.dup2(int(sys.argv[1]), 3); os.dup2(int(sys.argv[2]), 4); os.execv(sys.argv[3], sys.argv[3:])"
    process = subprocess.Popen(
        [sys.executable, "-c", start, str(read), str(write), path, f"--user-data-dir={tmp_path}", "--no-first-run",
         "--headless=new", "--remote-debugging-pipe", *(["--no-sandbox"] if harness._sandbox_unavailable() else []), "about:blank"],
        pass_fds=(read, write), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    os.close(read)
    os.close(write)

    def call(method, **params):
        os.write(commands, json.dumps({"id": 1, "method": method, "params": params}).encode() + b"\0")
        answer = b""
        while not answer.endswith(b"\0"):
            answer += os.read(answers, 65536) or b"{}\0"
        return json.loads(answer[:-1])["result"]

    try:
        while not any(target["type"] == "page" for target in call("Target.getTargets")["targetInfos"]):
            time.sleep(0.1)
        token = secrets.token_hex(8)
        call("Target.createTarget", url=f"{server.origin}/window-size.html?token={token}", background=True)
        size = server.wait(token, 20)
    finally:
        process.terminate()
        process.wait(timeout=15)
        os.close(commands)
        os.close(answers)
    record.update(size)
    assert size == {"state": "hidden", "outer": [0, 0], "at": [0, 0]}
