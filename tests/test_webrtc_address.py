"""--fingerprint-webrtc-ip: every place a page finds a local WebRTC address gives that address, and
what the page itself put in stays as it was."""

from __future__ import annotations

import secrets
import shutil
import subprocess
import tempfile

import pytest

import harness

GIVEN = "198.51.100.77"
ANY = ("0.0.0.0", "::")
#: The launcher always gives a profile with a proxy an HTTP one, which carries no UDP. Nothing listens here, and
#: the test pages are on loopback, which skips it. mDNS names hide a host address until a page may use the
#: microphone.
ARGS = [f"--fingerprint-webrtc-ip={GIVEN}", "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
        "--proxy-server=http://127.0.0.1:9"]


@pytest.fixture(scope="module", params=["address", "mdns"])
def values(request, server, binary):
    token = secrets.token_hex(8)
    user_data_dir = tempfile.mkdtemp(prefix="apostate-webrtc-")
    command = [binary, f"--user-data-dir={user_data_dir}", "--no-first-run", "--no-default-browser-check",
               "--headless=new", "--fingerprint=42", *ARGS]
    if request.param == "address":
        command.append("--disable-features=WebRtcHideLocalIpsWithMdns")
    if harness._sandbox_unavailable():
        command.append("--no-sandbox")
    command.append(f"{server.origin}/webrtc-address.html?token={token}")
    process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        result = server.wait(token, 60)
    finally:
        process.terminate()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill()
        shutil.rmtree(user_data_dir, ignore_errors=True)
    assert "error" not in result, result.get("error")
    return request.param, result


def test_local_addresses(values):
    kind, result = values
    gathered = result["gather"]
    assert gathered["seen"], "no candidate"
    # The c= line follows the first candidate at once, and is the any-address for an mDNS name, as in stock.
    line = f"c=IN IP4 {GIVEN if kind == 'address' else '0.0.0.0'}"
    assert gathered["lines"] == [line]
    for candidate in gathered["seen"]:
        assert candidate["lines"] == [line]
        assert candidate["address"] == GIVEN if kind == "address" else candidate["address"].endswith(".local")
    for entry in gathered["stats"]:
        assert entry["address"] in (None, "", GIVEN, *ANY), entry


def test_remote_candidates_stay_as_given(values):
    remote = values[1]["connect"]["remote"]
    assert [line.split(" generation")[0] for line in sorted(remote)] == [
        "a=candidate:1 1 udp 2122260223 192.0.2.44 50000 typ host",
        "a=candidate:2 1 udp 1686052607 192.0.2.45 50001 typ srflx raddr 10.9.8.7 rport 50002",
    ]


def test_two_connections_of_a_page_connect(values):
    connected = values[1]["connect"]
    assert (connected["reply"], connected["state"]) == ("hello back", "connected")
    assert " typ host" in connected["pair"]["local"], connected["pair"]
    # A check that comes in before the other side's candidate makes one of its own, which Chrome shows without the address.
    remote = connected["pair"]["remote"]
    assert " typ host" in remote or " redacted-ip.invalid " in remote, connected["pair"]
