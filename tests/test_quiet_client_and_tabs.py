"""A DevTools protocol client and a tab in the background look to the page as in stock Chrome.

Google Chrome runs the tab test too when CHROME_BIN names one, or google-chrome is on the PATH.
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
from test_google_build import _ours


@pytest.mark.parametrize("domains,rows", [(["Runtime"], False), (["Runtime", "Debugger"], True)], ids=["Runtime", "Debugger"])
def test_the_cells_of_a_table_are_for_devtools(binary, pytestconfig, server, record, domains, rows):
    """The page waits for up to 1000 rows of them, so it could time console.table and see the client."""
    with _ours(binary, pytestconfig) as browser:
        page = browser.new_page()
        page.goto(f"{server.origin}/frame.html")
        session, logged = page.context.new_cdp_session(page), []
        session.on("Runtime.consoleAPICalled", lambda event: logged.append(event["args"]))
        for domain in domains:
            session.send(f"{domain}.enable")
        session.send("Runtime.evaluate", {"expression": "console.table([{a: 1}, {a: 2}])"})
        page.wait_for_timeout(200)
        preview = logged[0][0]["preview"]["properties"]
    record.update(preview=preview)
    assert [cell["value"] for cell in preview] == ["Object", "Object"]
    assert all(("valuePreview" in cell) is rows for cell in preview), preview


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
