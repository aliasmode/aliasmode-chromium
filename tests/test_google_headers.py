"""The four headers Google Chrome sends to Google's sites, and to no other site.

The browser resolves every name to a server on this computer, so nothing here
reaches Google.
"""

from __future__ import annotations

import base64
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import harness

GOOGLE, OTHER = "ad.doubleclick.net", "example.com"
NAMES = ["X-Browser-Channel", "X-Browser-Year", "X-Browser-Validation", "X-Browser-Copyright"]

LOAD = """async ([google, other]) => {
    const get = (url) => fetch(url, {mode: 'no-cors'}).then(() => 0, () => 0);
    await get(`${google}/fetch`);
    await get(`${other}/fetch`);
    await get(`${google}/to-other`);
    await get(`${other}/to-google`);
    const url = URL.createObjectURL(new Blob([`fetch('${google}/worker', {mode: 'no-cors'}).then(() => postMessage(0), () => postMessage(1))`]));
    await new Promise((done) => { new Worker(url).onmessage = done; });
}"""


@pytest.fixture
def sites():
    seen: dict[str, list] = {}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def do_GET(self):
            host = self.headers["Host"].split(":")[0]
            seen[host + self.path] = [(k, v) for k, v in self.headers.items() if k.lower().startswith("x-browser")]
            target = {"/to-other": OTHER, "/to-google": GOOGLE}.get(self.path)
            body = b"" if target else b"<!doctype html><title>ok</title>"
            self.send_response(302 if target else 200)
            if target:
                self.send_header("Location", f"http://{target}:{self.server.server_port}/after{self.path}")
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_port, seen
    server.shutdown()


def _visit(binary, headed, port, persona, *args):
    import apostate

    browser = apostate.launch(
        fingerprint="42", fingerprint_platform=persona, geoip=False, locale=harness.LOCALE, timezone=harness.TIMEZONE,
        headless=not headed, binary_path=binary,
        args=["--host-resolver-rules=MAP * 127.0.0.1", "--disable-features=LocalNetworkAccessChecks", *args],
    )
    try:
        page = browser.new_page()
        page.goto(f"http://{GOOGLE}:{port}/")
        page.evaluate(LOAD, [f"http://{GOOGLE}:{port}", f"http://{OTHER}:{port}"])
    finally:
        browser.close()


def test_headers_go_to_google_sites_only(binary, pytestconfig, record, sites, persona):
    port, seen = sites
    _visit(binary, pytestconfig.getoption("--headed"), port, persona)
    record.update(seen=seen)
    first = seen[f"{GOOGLE}/"]
    assert [name for name, _ in first] == NAMES, seen
    channel, year, validation, notice = (value for _, value in first)
    assert channel == "stable" and year in notice
    assert len(base64.b64decode(validation)) == 20
    for path in ("/fetch", "/to-other", "/worker", "/after/to-google"):
        assert seen[GOOGLE + path] == first, (path, seen)
    for path in ("/fetch", "/to-google", "/after/to-other"):
        assert seen[OTHER + path] == [], (path, seen)


def test_no_headers_for_another_user_agent(binary, pytestconfig, record, sites):
    port, seen = sites
    _visit(binary, pytestconfig.getoption("--headed"), port, "windows", "--user-agent=Mozilla/5.0 (X11; Linux x86_64)")
    record.update(seen=seen)
    assert seen and not any(seen.values()), seen


def test_full_version_is_a_release_of_the_persona_system(case, record):
    version = case.values["window"]["uaHigh"]["uaFullVersion"]
    record.update(version=version)
    import apostate

    # Google released 159.0.8154.113 for Windows and macOS only.
    released = {"linux": "159.0.8154.112"}.get(case.launch.persona, apostate.CHROMIUM_VERSION)
    assert version == released
    assert all(brand["version"] in (released, "8.0.0.0", "24.0.0.0", "99.0.0.0")
               for brand in case.values["window"]["uaHigh"]["fullVersionList"])
