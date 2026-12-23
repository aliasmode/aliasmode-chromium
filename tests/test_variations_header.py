"""The variations seed and X-Client-Data, as Google Chrome has them.

The first start of a profile asks for the seed and sends no header. From the
second start on the profile is in the groups of the seed's studies, and requests
to Google's sites name them.

The browser resolves every name to a TLS server on this computer (its
certificate is made with the openssl command), so nothing here reaches Google.
The seed is this file's own. With STOCK_CHROME set to a Google Chrome of the
same release, that browser takes the same test.
"""

from __future__ import annotations

import base64
import gzip
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

import harness

GOOGLE, SEED_HOST, OTHER = "www.google.com", "clientservices.googleapis.com", "example.com"
SEED_PATH = "/chrome-variations/seed"
SERIAL = "apostate-test-1"
OSNAME = {"windows": "win", "macos": "mac", "linux": "linux"}

STABLE, BETA = 3, 2  # Study.Channel
DESKTOP, PHONE = 0, 1  # Study.FormFactor
PLATFORM = {"windows": 0, "macos": 1, "linux": 2}  # Study.Platform
LIMITED = 2  # Layer.EntropyMode

EVERYONE, NOT_BETA, NOT_PHONE, COUNTRY, OTHER_COUNTRY = 3390001, 3390002, 3390003, 3390004, 3390005
SYSTEM = {name: 3390010 + number for name, number in PLATFORM.items()}
# A group comes from one of two numbers that a profile has. As in Google's own seed,
# the studies for Linux use the low entropy source, and those for Windows and macOS
# the limited one. A seed that uses both on one system is not valid.
DRAWN = 3391000  # Four studies of ten groups: 3391000 to 3391039.
LAYERED = 3392000  # A layer with 20 members, and a study of 20 groups in each: 3392000 to 3392399.


def _varint(value: int) -> bytes:
    out = b""
    while value > 0x7F:
        out, value = out + bytes([value & 0x7F | 0x80]), value >> 7
    return out + bytes([value])


def _message(*fields: tuple[int, object]) -> bytes:
    """A protocol buffer message from (field number, value) pairs."""
    out = b""
    for number, value in fields:
        if isinstance(value, int):
            out += _varint(number << 3) + _varint(value)
        else:
            data = value.encode() if isinstance(value, str) else value
            out += _varint(number << 3 | 2) + _varint(len(data)) + data
    return out


def _study(name: str, ids: list[int], systems: list[str], *, members: list[int] | None = None,
           channel: int = STABLE, form_factor: int = DESKTOP, country: str | None = None) -> bytes:
    """A study with one group of equal weight for each id, in members of the layer if given."""
    filters: list[tuple[int, object]] = [(4, channel), (7, form_factor), *((5, PLATFORM[system]) for system in systems)]
    if country:
        filters.append((10, country))
    groups = [(9, _message((1, f"Group{web_id}"), (2, 1), (3, web_id))) for web_id in ids]
    # Permanent consistency, and active from the start.
    fields = [(1, name), (7, 1), (8, f"Group{ids[0]}"), *groups, (10, _message(*filters)), (12, 1)]
    if members:
        fields.append((16, _message((1, 77), *((3, member) for member in members))))
    return _message(*fields)


def _seed() -> bytes:
    everywhere = list(range(1, 21))
    limited = ["windows", "macos"]
    studies = []
    for name, web_id, conditions in (
            ("Everyone", EVERYONE, {}), ("Beta", NOT_BETA, {"channel": BETA}), ("Phone", NOT_PHONE, {"form_factor": PHONE}),
            ("Country", COUNTRY, {"country": "de"}), ("OtherCountry", OTHER_COUNTRY, {"country": "us"})):
        studies += [_study(f"Test{name}", [web_id], ["linux"], **conditions),
                    _study(f"TestLayered{name}", [web_id], limited, members=everywhere, **conditions)]
    studies += [_study(f"TestSystem{system}", [SYSTEM[system]], [system], members=everywhere if system in limited else None)
                for system in PLATFORM]
    studies += [_study(f"TestDrawn{i}", list(range(DRAWN + 10 * i, DRAWN + 10 * i + 10)), ["linux"]) for i in range(4)]
    studies += [_study(f"TestMember{i}", list(range(LAYERED + 20 * i, LAYERED + 20 * i + 20)), limited, members=[i + 1])
                for i in range(20)]
    members = [(3, _message((1, i + 1), (2, _message((1, 5 * i), (2, 5 * i + 4))))) for i in range(20)]
    layer = _message((1, 77), (2, 100), *members, (5, LIMITED))
    return _message((1, SERIAL), *((2, study) for study in studies), (4, "1"), (6, layer))


def _ids(header: str) -> list[int]:
    """The ids in an X-Client-Data value (ClientVariations: two lists of int32)."""
    data, out = base64.b64decode(header + "=" * (-len(header) % 4)), []

    def varint(at: int) -> tuple[int, int]:
        value = shift = 0
        while True:
            value |= (data[at] & 0x7F) << shift
            at, shift = at + 1, shift + 7
            if data[at - 1] < 0x80:
                return value, at

    at = 0
    while at < len(data):
        tag, at = varint(at)
        assert tag >> 3 in (1, 3) and tag & 7 in (0, 2), header
        end = at + 1
        if tag & 7 == 2:
            size, at = varint(at)
            end = at + size
        while at < end:
            value, at = varint(at)
            out.append(value)
    return out


class _Server:
    def __init__(self, folder: Path) -> None:
        self.requests: list[tuple[str, str, str | None]] = []  # Host, path, X-Client-Data.
        requests, seed = self.requests, gzip.compress(_seed())

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def do_GET(self):
                host = (self.headers["Host"] or "").split(":")[0]
                requests.append((host, self.path, self.headers["X-Client-Data"]))
                is_seed = host == SEED_HOST and self.path.startswith(SEED_PATH)
                known = is_seed and self.headers["If-None-Match"] == SERIAL
                body = b"" if known else seed if is_seed else b"<!doctype html><title>ok</title>"
                self.send_response(304 if known else 200)
                if is_seed:
                    self.send_header("ETag", SERIAL)
                    self.send_header("X-Country", "de")
                    self.send_header("IM", "gzip")
                self.send_header("Content-Type", "application/octet-stream" if is_seed else "text/html")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        key, certificate = str(folder / "key.pem"), str(folder / "cert.pem")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "30", "-subj", "/CN=localhost",
                        "-keyout", key, "-out", certificate], check=True, capture_output=True)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(certificate, key)

        class TLSServer(ThreadingHTTPServer):
            daemon_threads = True

            def finish_request(self, request, address):
                # The handshake is on the request's own thread.
                try:
                    with context.wrap_socket(request, server_side=True) as connection:
                        super().finish_request(connection, address)
                except OSError:  # A connection that the browser opened and did not use.
                    pass

        self.http = TLSServer(("127.0.0.1", 0), Handler)
        self.port = self.http.server_port
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def wait_for_seed_request(self) -> None:
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline and not self.seed_requests():
            time.sleep(0.2)
        time.sleep(3)  # The browser checks and stores the seed.

    def seed_requests(self) -> list[str]:
        return [path for host, path, _ in self.requests if host == SEED_HOST and path.startswith(SEED_PATH)]


@pytest.fixture
def server(tmp_path):
    if not shutil.which("openssl"):
        pytest.skip("needs the openssl command for a certificate")
    tls = _Server(tmp_path)
    yield tls
    tls.http.shutdown()


@pytest.fixture
def start(server, pytestconfig):
    """Starts a browser on a profile folder, opens pages, closes it and returns what the server saw."""
    from playwright.sync_api import sync_playwright

    display = None
    env = dict(os.environ, CHROME_VERSION_EXTRA="stable")  # As the google-chrome command sets it on Linux.
    headed = pytestconfig.getoption("--headed")
    if headed and sys.platform.startswith("linux") and not env.get("DISPLAY"):
        from apostate import xvfb
        display = xvfb.start(1920, 1080)
        env["DISPLAY"] = display.name

    def run(executable: str, folder: Path, *args: str) -> dict:
        server.requests.clear()
        port_file = folder / "DevToolsActivePort"
        port_file.unlink(missing_ok=True)
        command = [executable, f"--user-data-dir={folder}", "--no-first-run", "--no-default-browser-check",
                   "--remote-debugging-port=0", "--ignore-certificate-errors", "--accept-empty-variations-seed-signature",
                   f"--host-resolver-rules=MAP * 127.0.0.1:{server.port}", *args]
        command += [] if headed else ["--headless=new"]
        command += ["--no-sandbox"] if harness._sandbox_unavailable() else []
        process = subprocess.Popen([*command, "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
        try:
            deadline = time.monotonic() + 40
            while not (port_file.exists() and "\n" in port_file.read_text()):
                assert process.poll() is None and time.monotonic() < deadline, "the browser did not start"
                time.sleep(0.2)
            port = port_file.read_text().split()[0]
            with sync_playwright() as playwright:
                browser = playwright.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
                page = browser.contexts[0].new_page()
                page.goto(f"https://{GOOGLE}/page")
                page.goto(f"https://{OTHER}/page")
                # A context of its own is an off-the-record profile, as an Incognito window is.
                browser.new_context(ignore_https_errors=True).new_page().goto(f"https://{GOOGLE}/incognito")
                server.wait_for_seed_request()
                browser.new_browser_cdp_session().send("Browser.close")
            process.wait(timeout=20)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
        header = {host + path: value for host, path, value in server.requests if path in ("/page", "/incognito")}
        return {"seed": server.seed_requests(), "page": header[f"{GOOGLE}/page"],
                "incognito": header[f"{GOOGLE}/incognito"], "other": header[f"{OTHER}/page"]}

    yield run
    if display is not None:
        display.stop()


@pytest.fixture
def folder():
    folders = []

    def new() -> Path:
        folders.append(tempfile.mkdtemp(prefix="apostate-variations-"))
        return Path(folders[-1])

    yield new
    for path in folders:
        shutil.rmtree(path, ignore_errors=True)


def _two_starts(start, record, name: str, system: str, executable: str, profile: Path, *args: str) -> set[int]:
    """What every Chrome does in the first two starts of a profile. Returns the ids of the header."""
    first, second = start(executable, profile, *args), start(executable, profile, *args)
    record[name] = {"first": first, "second": second}
    assert len(first["seed"]) == 1 and f"osname={OSNAME[system]}&channel=stable&milestone=" in first["seed"][0], first
    assert first["page"] is None, first
    assert second["page"], second
    for run in (first, second):
        assert run["incognito"] is None and run["other"] is None, run

    ids = _ids(second["page"])
    record[name]["ids"] = ids
    assert len(ids) == len(set(ids))
    fixed = {web_id for web_id in ids if web_id < DRAWN}
    assert fixed == {EVERYONE, COUNTRY, SYSTEM[system]}, ids
    drawn = sorted(set(ids) - fixed)
    if system == "linux":
        assert [(web_id - DRAWN) // 10 for web_id in drawn] == [0, 1, 2, 3], ids
    else:
        assert len(drawn) == 1 and LAYERED <= drawn[0] < LAYERED + 400, ids
    return set(ids)


def _persona(persona: str, seed: str) -> list[str]:
    return harness.switches(harness.Launch(persona, seed))


def test_a_persona_has_its_own_groups(binary, persona, start, folder, record):
    profile = folder()
    ids = _two_starts(start, record, "42", persona, binary, profile, *_persona(persona, "42"))
    third = start(binary, profile, *_persona(persona, "42"))
    assert set(_ids(third["page"])) == ids, "the groups do not change from start to start"

    # The same persona in a new folder is in the same groups. Another one is not,
    # also when it starts from a copy of the first folder.
    assert _two_starts(start, record, "42 again", persona, binary, folder(), *_persona(persona, "42")) == ids
    copy = folder()
    shutil.copytree(profile, copy, dirs_exist_ok=True, symlinks=True, ignore=shutil.ignore_patterns("Singleton*"))
    other = _ids(start(binary, copy, *_persona(persona, "1337"))["page"])
    record["copy as 1337"] = other
    assert set(other) != ids


def test_no_seed_without_a_persona(binary, start, folder, record):
    run = start(binary, folder(), "--fingerprint=host")
    record.update(run)
    assert run["seed"] == [] and run["page"] is None


@pytest.mark.skipif(not os.environ.get("STOCK_CHROME"), reason="set STOCK_CHROME to a Google Chrome")
def test_stock_chrome_does_the_same(start, folder, record):
    system = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
    chrome = os.environ["STOCK_CHROME"]
    first = _two_starts(start, record, "first profile", system, chrome, folder())
    second = _two_starts(start, record, "second profile", system, chrome, folder())
    assert first != second, "each profile has groups of its own"
