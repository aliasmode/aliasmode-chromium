"""The two extensions Google Chrome puts in every profile: Docs Offline and Web Store Payments.

They come from the Chrome Web Store, so this file needs the internet and runs with --live. The
same steps run in Google Chrome when CHROME_BIN names one, or google-chrome is on the PATH.
The browser starts without the package, because Playwright turns extensions off with a switch.

The last test is of the name the component updater gives the browser in its update check, which a
server on this computer records.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import harness

pytestmark = pytest.mark.live

DOCS = "ghbmnnjooekpmoecnnnilnnbdlolhkhi"
PAYMENTS = "nmmhkkegccagdldgiimedpiccmgmieda"
ABSENT = "a" * 32

# One of Docs Offline's files is readable from every page.
READ = """async (id) => {
    try { return (await (await fetch(`chrome-extension://${id}/page_embed_script.js`)).text()).length; }
    catch (error) { return error.name; }
}"""


@pytest.fixture
def ours(binary):
    return [binary, *harness.switches(harness.Launch(None, "42"))]


@pytest.fixture(params=["ours", "google-chrome"])
def command(request, ours):
    if request.param == "ours":
        return ours
    chrome = os.environ.get("CHROME_BIN") or shutil.which("google-chrome")
    if not chrome:
        pytest.skip("no Google Chrome: set CHROME_BIN")
    return [chrome]


@pytest.fixture(scope="module")
def site():
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            body = b"<!doctype html><title>ok</title>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://localhost:{server.server_port}/"
    server.shutdown()


@contextlib.contextmanager
def started(command, profile, headed, *args):
    """The browser with its own switches only, and a connection to it."""
    from patchright.sync_api import sync_playwright

    port_file = profile / "DevToolsActivePort"
    port_file.unlink(missing_ok=True)
    process = subprocess.Popen(
        [*command, f"--user-data-dir={profile}", "--remote-debugging-port=0", "--no-first-run",
         "--no-default-browser-check", *([] if headed else ["--headless=new"]),
         *(["--no-sandbox"] if harness._sandbox_unavailable() else []), *args, "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(300):
            if port_file.exists() and "\n" in port_file.read_text():
                break
            time.sleep(0.1)
        with sync_playwright() as playwright:
            browser = playwright.chromium.connect_over_cdp(f"http://127.0.0.1:{port_file.read_text().split()[0]}")
            yield browser.contexts[0]
            # Browser.close writes the preferences, a killed browser may not.
            with contextlib.suppress(Exception):
                browser.new_browser_cdp_session().send("Browser.close")
            process.wait(timeout=30)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def read(context, site, seconds):
    """What a page reads of Docs Offline: the size of its file, or an error when *seconds* are over."""
    page = context.new_page()
    page.goto(site)
    end = time.monotonic() + seconds
    while True:
        value = page.evaluate(READ, DOCS)
        if isinstance(value, int) or time.monotonic() > end:
            assert page.evaluate(READ, ABSENT) == "TypeError"
            page.close()
            return value
        time.sleep(0.5)


def installed(profile):
    folder = profile / "Default" / "Extensions"
    return {name for name in (DOCS, PAYMENTS) if (folder / name).is_dir() and any((folder / name).iterdir())}


def remove(context):
    page = context.new_page()
    page.goto(f"chrome-extension://{DOCS}/manifest.json")
    with contextlib.suppress(Exception):  # The page goes away with its extension.
        page.evaluate("chrome.management.uninstallSelf({showConfirmDialog: false})", isolated_context=False)
    time.sleep(2)


def test_a_new_profile_gets_both_and_a_removed_one_stays_away(command, site, tmp_path, pytestconfig, record):
    headed = pytestconfig.getoption("--headed")
    with started(command, tmp_path, headed) as context:
        record["first"] = read(context, site, 60)
        time.sleep(5)
    record["installed"] = sorted(installed(tmp_path))
    assert isinstance(record["first"], int) and installed(tmp_path) == {DOCS, PAYMENTS}, record

    with started(command, tmp_path, headed) as context:
        record["second"] = read(context, site, 10)
        remove(context)
        record["removed"] = read(context, site, 0)
    with started(command, tmp_path, headed) as context:
        record["after"] = read(context, site, 20)
    assert record["second"] == record["first"]
    assert record["removed"] == record["after"] == "TypeError", record


def test_removed_in_the_first_session_stays_away(command, site, tmp_path, pytestconfig, record):
    headed = pytestconfig.getoption("--headed")
    with started(command, tmp_path, headed) as context:
        record["first"] = read(context, site, 60)
        remove(context)
    with started(command, tmp_path, headed) as context:
        record["after"] = read(context, site, 20)
    assert isinstance(record["first"], int) and record["after"] == "TypeError", record


@pytest.mark.parametrize("state", [2, 3])
def test_a_profile_from_before_gets_it(ours, site, tmp_path, pytestconfig, record, state):
    """2 is "never" and 3 is "already installed": what earlier versions of this browser wrote."""
    (tmp_path / "Default").mkdir()
    (tmp_path / "Default" / "Preferences").write_text(json.dumps(
        {"default_apps_install_state": state, "profile": {"created_by_version": "159.0.8154.34"}}))
    with started(ours, tmp_path, pytestconfig.getoption("--headed")) as context:
        record["read"] = read(context, site, 60)
    assert isinstance(record["read"], int), record


def test_a_profile_that_was_offline_gets_it_later(ours, site, tmp_path, pytestconfig, record):
    headed = pytestconfig.getoption("--headed")
    with started(ours, tmp_path, headed, "--proxy-server=http://127.0.0.1:9") as context:
        record["offline"] = read(context, site, 10)
    with started(ours, tmp_path, headed) as context:
        record["online"] = read(context, site, 60)
    assert record["offline"] == "TypeError" and isinstance(record["online"], int), record


def test_disable_extensions_except_keeps_it(ours, site, tmp_path, pytestconfig, record):
    """A new profile gets it, and so does the next start. An extension that is not in the list stays off."""
    listed, other = (tmp_path / name for name in ("listed", "other"))
    for folder in (listed, other):
        folder.mkdir()
        (folder / "manifest.json").write_text(json.dumps({
            "manifest_version": 3, "name": folder.name, "version": "1",
            "content_scripts": [{"matches": ["http://localhost/*"], "js": ["mark.js"]}]}))
        (folder / "mark.js").write_text(f"document.documentElement.dataset.{folder.name} = 1")
    profile = tmp_path / "profile"
    profile.mkdir()
    # As the app starts a profile that has extensions.
    args = [f"--load-extension={listed},{other}", f"--disable-extensions-except={listed}"]
    for start in ("first", "second"):
        with started(ours, profile, pytestconfig.getoption("--headed"), *args) as context:
            size = read(context, site, 60)
            page = context.new_page()
            page.goto(site)
            marks = page.evaluate("Object.keys(document.documentElement.dataset)")
            time.sleep(5)
        record[start] = {"size": size, "marks": marks, "installed": sorted(installed(profile))}
        assert isinstance(size, int) and marks == ["listed"], record
        assert installed(profile) == {DOCS, PAYMENTS}, record


def test_the_component_updater_names_google_chrome(command, binary, tmp_path, pytestconfig, record):
    checks = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["request"]
            checks.append((self.headers["X-Goog-Update-Updater"], request["@updater"], request["hw"]["physmemory"]))
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    updater = f"--component-updater=fast-update,url-source=http://127.0.0.1:{server.server_port}/"
    # Another memory than the computer's: 8 GB, and 4 GB where that is what it has.
    claimed = 4 if harness.host_facts().get("memory_bytes", 0) < 12 * 1024**3 else 8
    try:
        with started(command, tmp_path, pytestconfig.getoption("--headed"), updater, f"--fingerprint-device-memory={claimed}"):
            end = time.monotonic() + 90
            while not checks and time.monotonic() < end:
                time.sleep(0.5)
    finally:
        server.shutdown()
    record["checks"] = checks[:2]
    assert checks, "no update check in 90 s"
    assert all(header.startswith("chrome-") and name == "chrome" for header, name, _ in checks), record
    if command[0] == binary:
        assert {memory for *_, memory in checks} == {claimed}, "the request names the memory of the computer"
