"""The parts that Chrome loads after its start, such as Widevine: they come through the proxy of the profile, and
one that a profile of this computer has loaded is a copy for the next profile.

They come from Google, so this file needs the internet and runs with --live.
"""

from __future__ import annotations

import contextlib
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import pytest

import harness
from test_default_extensions import started

pytestmark = pytest.mark.live

# The folder of a part in the profile, and the id in the address of its file. The download service of macOS only got
# files of more than 10 MB, and the Linux package comes with Widevine.
PART, ID = (
    ("CertificateRevocation", "hfnkpimlhhgieaddgfemjhofmfblmnib")
    if sys.platform == "linux"
    else ("WidevineCdm", "oimompecagnajdejgnnjijobebaeigek")
)


def _pass(source, target):
    with contextlib.suppress(OSError):
        while data := source.recv(65536):
            target.sendall(data)
        target.shutdown(socket.SHUT_WR)


class Proxy(BaseHTTPRequestHandler):
    """Keeps the addresses of the requests without TLS. The files of the parts are such requests."""

    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.addresses.append(self.path)
        url = urlsplit(self.path)
        with contextlib.suppress(OSError), socket.create_connection((url.hostname, url.port or 80), 30) as site:
            self.headers["Connection"] = "close"
            site.sendall(f"GET {url._replace(scheme='', netloc='').geturl()} HTTP/1.1\r\n{self.headers}".encode())
            _pass(site, self.connection)

    def do_CONNECT(self):
        host, _, port = self.path.rpartition(":")
        with contextlib.suppress(OSError), socket.create_connection((host, int(port)), 30) as site:
            self.send_response(200)
            self.end_headers()
            threading.Thread(target=_pass, args=(self.connection, site), daemon=True).start()
            _pass(site, self.connection)


def load(binary, profile, shared, headed):
    """Starts a new profile until it has the part: the versions it got, and how often its proxy was asked for it."""
    profile.mkdir()
    proxy = ThreadingHTTPServer(("127.0.0.1", 0), Proxy)
    proxy.addresses = []
    threading.Thread(target=proxy.serve_forever, daemon=True).start()
    args = [f"--proxy-server=http://127.0.0.1:{proxy.server_port}", f"--aliasmode-shared-downloads={shared}",
            "--component-updater=fast-update"]
    try:
        with started([binary, *harness.switches(harness.Launch(None, "42"))], profile, headed, *args):
            end = time.monotonic() + 180
            while not (found := list(profile.glob(f"{PART}/*/manifest.json"))) and time.monotonic() < end:
                time.sleep(0.5)
    finally:
        proxy.shutdown()
    return {"versions": [path.parent.name for path in found], "asked": sum(ID in address for address in proxy.addresses)}


def test_a_part_comes_through_the_proxy_once_for_all_profiles(binary, tmp_path, pytestconfig, record):
    shared = tmp_path / "shared"
    shared.mkdir()
    for name in ("first", "second"):
        record[name] = load(binary, tmp_path / name, shared, pytestconfig.getoption("--headed"))
        assert record[name]["versions"], f"{name}: no {PART} in 3 minutes"
    assert record["first"]["asked"], "the part came past the proxy"
    assert record["second"] == {"versions": record["first"]["versions"], "asked": 0}, record
