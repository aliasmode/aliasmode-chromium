"""--fingerprint-webrtc-ip behind a proxy that carries no UDP: a page reads what Google Chrome shows on a
computer whose router has that public address, nothing leaves the computer for it, and what the page
itself put in stays as it was. Only a public STUN server gives the address. One that the page runs itself
stays silent.

The same page runs in Google Chrome without a proxy when CHROME_BIN names one, or google-chrome is on the
PATH. Its STUN server is a local one that answers with the given address, as behind such a router.
"""

from __future__ import annotations

import contextlib
import ipaddress
import itertools
import json
import os
import re
import secrets
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote, urlencode

import pytest

import harness

GIVEN = "198.51.100.77"
#: One of the servers that give it. Nobody asks this one.
PUBLIC_STUN = "stun:stun.l.google.com:19302"
#: Where the private address of a profile lies.
HOME = ipaddress.ip_network("192.168.0.0/23")
#: What a launch differs in. "microphone": the page may use it, which lets Chrome show the addresses of the
#: network interfaces. "policy": the profile has the WebRTC policy that allows no UDP past a proxy.
CASES = {"default": set(), "policy": {"policy"}, "microphone": {"microphone"},
         "policy-microphone": {"policy", "microphone"}, "no-mdns": {"no-mdns"}}
#: Candidates by priority. P is the port of the host candidate, HOST an address, NAME an mDNS name.
HIDDEN = ["udp 2113937151 NAME P typ host network-cost 999",
          f"udp 1677729535 {GIVEN} P typ srflx raddr 0.0.0.0 rport 0 network-cost 999"]
SHOWN = ["udp 2122260223 HOST P typ host network-id 1",
         f"udp 1686052607 {GIVEN} P typ srflx raddr HOST rport P network-id 1",
         "tcp 1518280447 HOST 9 typ host tcptype active network-id 1"]

#: Without the requests that Chrome makes at its start, as under Playwright. They would read the proxy setting before the page.
#: A page without an address may not post to this computer unless the last switch allows it.
NO_REQUESTS = ["--disable-extensions", "--disable-sync", "--enable-features=SkipListAccountsWithoutGaiaCookies",
               "--disable-features=AimEnabled,PreconnectToSearch,LocalNetworkAccessChecks"]
#: Its host candidates, one call after the other.
FOUR_CALLS = """<!doctype html><script type="module">
const seen = [];
for (let call = 0; call < 4; call++) {
  const connection = new RTCPeerConnection({iceServers: [{urls: "STUN"}]});
  const gathered = new Promise(resolve => connection.onicecandidate = ({candidate}) => {
    if (candidate?.type === "host" && candidate.protocol === "udp") seen.push(candidate.candidate);
    if (!candidate) resolve();
  });
  connection.createDataChannel("");
  await connection.setLocalDescription();
  await gathered;
  connection.close();
}
await fetch("REPORT", {method: "POST", mode: "no-cors", body: JSON.stringify({seen})});
</script>"""


def own_address() -> str:
    """This computer's address on its default route. No packet is sent."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(("192.0.2.1", 9))
        return probe.getsockname()[0]


class Network:
    """A STUN server that answers with GIVEN, an HTTP proxy that connects to TURN servers only and hangs up when
    the client has asked for an allocation, and the mDNS traffic of the local network."""

    def __init__(self) -> None:
        self.stun_requests = 0
        self.turn_requests: list[str] = []
        self.mdns = bytearray()
        address = own_address()
        self._stun = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._stun.bind((address, 0))
        self.stun_url = f"stun:{address}:{self._stun.getsockname()[1]}"
        # Not on loopback: a connection to a proxy on another computer has this computer's own address.
        self._proxy = socket.create_server((address, 0))
        self.proxy = f"http://{address}:{self._proxy.getsockname()[1]}"
        self._mdns = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._mdns.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if hasattr(socket, "SO_REUSEPORT"):
            self._mdns.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        self._mdns.bind(("", 5353))
        self._mdns.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,
                              socket.inet_aton("224.0.0.251") + socket.inet_aton(address))
        for run in (self._answer_stun, self._accept, self._listen):
            threading.Thread(target=self._until_closed, args=(run,), daemon=True).start()

    @staticmethod
    def _until_closed(run) -> None:
        with contextlib.suppress(OSError):
            while True:
                run()

    def _answer_stun(self) -> None:
        data, sender = self._stun.recvfrom(2048)
        if data[:2] == b"\x00\x01" and len(data) >= 20:
            self.stun_requests += 1
            mapped = bytes(a ^ b for a, b in zip(socket.inet_aton(GIVEN), data[4:8]))
            self._stun.sendto(struct.pack("!HH", 0x0101, 12) + data[4:20]
                              + struct.pack("!HHHH", 0x0020, 8, 1, sender[1] ^ 0x2112) + mapped, sender)

    def _accept(self) -> None:
        connection, _ = self._proxy.accept()
        threading.Thread(target=self._serve, args=(connection,), daemon=True).start()

    def _serve(self, connection: socket.socket) -> None:
        with contextlib.suppress(OSError), connection:
            connection.settimeout(20)
            turn = re.match(rb"CONNECT (\S+):3478 ", connection.recv(4096))
            if not turn:
                return
            connection.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
            if connection.recv(4096).startswith(b"\x00\x03"):
                self.turn_requests.append(turn[1].decode())

    def _listen(self) -> None:
        self.mdns += self._mdns.recv(9000)

    def close(self) -> None:
        for each in (self._stun, self._proxy, self._mdns):
            with contextlib.suppress(OSError):
                each.shutdown(socket.SHUT_RDWR)
            each.close()


def run(server, command: list[str], traits: set[str], proxy: bool, trace: Path | None = None,
        page: str | None = None) -> SimpleNamespace:
    try:
        network = Network()
    except OSError as error:
        pytest.skip(f"no local network to listen on: {error}")
    token = secrets.token_hex(8)
    unknown = f"nobody-{token}.local"
    # A STUN server, a TURN server and a remote candidate by name. No computer has these names.
    names = {part: f"{part}-{token}.invalid" for part in ("stun", "turn", "remote")}
    user_data_dir = tempfile.mkdtemp(prefix="apostate-webrtc-")
    preferences: dict = {}
    if "microphone" in traits:
        preferences["profile"] = {"content_settings": {"exceptions": {"media_stream_mic": {
            f"{server.origin},*": {"last_modified": "13400000000000000", "setting": 1}}}}}
    if "policy" in traits:
        preferences["webrtc"] = {"ip_handling_policy": "disable_non_proxied_udp"}
    (Path(user_data_dir) / "Default").mkdir()
    (Path(user_data_dir) / "Default" / "Preferences").write_text(json.dumps(preferences))
    command = [*command, f"--user-data-dir={user_data_dir}", "--no-first-run", "--no-default-browser-check",
               "--headless=new"]
    if "no-mdns" in traits:
        command.append("--disable-features=WebRtcHideLocalIpsWithMdns")
    stun = PUBLIC_STUN if proxy else network.stun_url
    query = {"token": token, "stun": stun, "own": network.stun_url, "unknown": unknown, "remoteName": names["remote"],
             "stunName": f"stun:{names['stun']}:3478", "turnName": f"turn:{names['turn']}:3478?transport=tcp"}
    if proxy:
        command.append(f"--proxy-server={network.proxy}")
        query["turn"] = "turn:192.0.2.9:3478?transport=tcp"
    if harness._sandbox_unavailable():
        command.append("--no-sandbox")
    if page:
        page = page.replace("STUN", stun).replace("REPORT", f"{server.origin}/?token={token}")
        command.append("data:text/html," + quote(page))
    else:
        command.append(f"{server.origin}/webrtc-address.html?{urlencode(query)}")
    if trace:
        # -D: strace is a child, so ending the process ends the browser.
        command = ["strace", "-D", "-f", "-qq", "-s", "2048", "-e", "trace=sendto,sendmsg,sendmmsg",
                   "-o", str(trace), *command]
    process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        result = server.wait(token, 90)
    finally:
        process.terminate()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill()
        network.close()
        shutil.rmtree(user_data_dir, ignore_errors=True)
    assert "error" not in result, result.get("error")
    return SimpleNamespace(result=result, network=network, unknown=unknown, names=names, traits=traits,
                           shown=bool(traits & {"microphone", "no-mdns"}))


def ours(binary: str, seed: str = "42") -> list[str]:
    return [binary, f"--fingerprint={seed}", f"--fingerprint-webrtc-ip={GIVEN}"]


@pytest.fixture(scope="module", params=[*CASES, "chrome-default", "chrome-microphone"])
def launch(request, server, binary):
    if not request.param.startswith("chrome-"):
        launched = run(server, ours(binary), CASES[request.param], proxy=True)
        launched.chrome = False
        return launched
    chrome = os.environ.get("CHROME_BIN") or shutil.which("google-chrome")
    if not chrome:
        pytest.skip("no Google Chrome: set CHROME_BIN")
    launched = run(server, [chrome], CASES[request.param.removeprefix("chrome-")], proxy=False)
    launched.chrome = True
    return launched


def host_address(gathered: dict) -> str:
    return next(entry["address"] for entry in gathered["seen"] if " typ host" in entry["candidate"])


def forms(gathered: dict) -> list[str]:
    """The candidates of the first network interface by priority, with the values that differ per run named."""
    host = host_address(gathered)
    port = gathered["seen"][0]["candidate"].split()[5]
    found = []
    for entry in gathered["seen"]:
        _, component, *rest = entry["candidate"].split()
        assert component == "1"
        text = " ".join("P" if word == port else ("NAME" if word.endswith(".local") else "HOST") if word == host
                        else word for word in rest)
        found.append(re.sub(r" (generation|ufrag) \S+", "", text))
    return sorted(found, key=lambda text: -int(text.split()[1]))


def test_candidates(launch):
    """The computer the control runs on can have more interfaces, of other kinds, so only the first one counts."""
    found = forms(launch.result["stun"])
    expected = SHOWN if "microphone" in launch.traits else HIDDEN
    if launch.chrome and launch.shown:
        priorities = {text.split()[1] for text in expected}
        found = [re.sub(r"network-id \d+( network-cost \d+)?$", "network-id 1", text)
                 for text in found if text.split()[1] in priorities]
    if "no-mdns" in launch.traits:
        # The default route, by its address in place of a name.
        expected = [HIDDEN[0].replace("NAME", "HOST"), HIDDEN[1].replace("0.0.0.0 rport 0", "HOST rport P")]
    assert found == expected


def test_a_server_of_the_page_stays_silent(launch):
    """Its owner can see that nobody asked it. It holds up no public one next to it, and no error comes before the
    request has timed out."""
    if launch.chrome:
        pytest.skip("runs without a proxy")
    own, both = launch.result["own"], launch.result["both"]
    assert own["seen"] and all(" typ host" in entry["candidate"] for entry in own["seen"])
    assert [entry["url"] for entry in both["seen"] if " typ srflx" in entry["candidate"]] == [PUBLIC_STUN]
    assert GIVEN not in json.dumps(own) and not own["errors"] and not both["errors"]


def test_without_a_stun_server_there_is_no_public_address(launch):
    gathered = launch.result["gather"]
    assert gathered["seen"], "no candidate"
    assert all(" typ host" in entry["candidate"] for entry in gathered["seen"])
    if not launch.chrome:
        assert GIVEN not in json.dumps(gathered)


def test_host_address(launch):
    """An mDNS name, or one private address where Chrome shows the address of the interface. The c= line follows
    the first candidate at once and is the any-address for an mDNS name."""
    gathered = launch.result["gather"]
    address = host_address(gathered)
    if launch.shown:
        assert launch.chrome or ipaddress.ip_address(address) in HOME
        line = f"c=IN IP4 {address}"
    else:
        assert address.endswith(".local")
        line = "c=IN IP4 0.0.0.0"
    assert gathered["lines"] == [line]
    assert gathered["seen"][0]["lines"] == [line]
    if not launch.chrome:
        assert {entry["address"] for entry in gathered["seen"]} == {address}
        assert host_address(launch.result["stun"]) == address


def test_stats(launch):
    """Without the microphone Chrome opens a port per address family, and getStats() counts those a page is sent
    no candidate for."""
    stats = launch.result["gather"]["stats"]
    if not launch.chrome:
        allowed = {None, "", "0.0.0.0", "::"} | ({host_address(launch.result["gather"])} if launch.shown else set())
        assert {entry["address"] for entry in stats} <= allowed
    if "microphone" not in launch.traits:
        assert sorted(entry["protocol"] for entry in stats) == ["tcp", "tcp", "udp", "udp"]


def test_a_stun_server_that_does_not_resolve(launch):
    errors = launch.result["unresolved"]["errors"]
    assert errors and {error["code"] for error in errors} == {701}
    assert all(" typ host" in entry["candidate"] for entry in launch.result["unresolved"]["seen"])
    addresses = {error["address"] for error in errors}
    if "microphone" in launch.traits:
        assert host_address(launch.result["gather"]).rsplit(".", 1)[0] + ".x" in addresses
    else:
        assert addresses == {"0.0.0.x", "[0:0:0:x:x:x:x:x]"}


def test_turn_through_the_proxy(launch):
    """TURN over TCP still goes through the proxy, which gets the name of a server given by name. The error names
    the address of the interface."""
    if launch.chrome:
        pytest.skip("runs without a proxy")
    assert set(launch.network.turn_requests) == {"192.0.2.9", launch.names["turn"]}
    [error] = launch.result["turn"]["errors"]
    for error in (error, *launch.result["turnName"]["errors"]):
        assert error["code"] == 701
        assert ipaddress.ip_address(error["address"].replace("x", "1")) in HOME


def test_nothing_is_sent_past_the_proxy(launch):
    """No STUN request arrives, and no mDNS packet has a name of this page: none is announced, and none is asked
    for. Google Chrome does all three, which shows that this test would see them."""
    names = [entry["address"].removesuffix(".local") for part in ("gather", "stun") for entry in
             launch.result[part]["seen"] if (entry["address"] or "").endswith(".local")]
    traffic = bytes(launch.network.mdns)
    announced = any(name.encode() in traffic for name in names)
    asked = launch.unknown.removesuffix(".local").encode() in traffic
    assert (launch.network.stun_requests > 0, announced, asked) == (launch.chrome, launch.chrome and not launch.shown,
                                                                    launch.chrome)


def test_remote_candidates_stay_as_given(launch):
    assert [line.split(" generation")[0] for line in sorted(launch.result["connect"]["remote"])] == [
        "a=candidate:1 1 udp 2122260223 192.0.2.44 50000 typ host",
        "a=candidate:2 1 udp 1686052607 192.0.2.45 50001 typ srflx raddr 10.9.8.7 rport 50002",
    ]


def test_two_connections_of_a_page_connect(launch):
    connected = launch.result["connect"]
    assert (connected["reply"], connected["state"]) == ("hello back", "connected")
    if not launch.chrome:
        assert " typ host" in connected["pair"]["local"], connected["pair"]
        # A check that comes in before the other side's candidate makes one of its own, which Chrome shows without the address.
        remote = connected["pair"]["remote"]
        assert " typ host" in remote or " redacted-ip.invalid " in remote, connected["pair"]


@pytest.mark.parametrize("claim", ["windows", "macos", "linux", "google-chrome"])
def test_a_page_without_an_address(server, binary, claim):
    """It can make a call before any request has read the proxy setting, which stays behind the proxy too. The port of
    each call is one that the claimed system gives out: the next one on Windows, a random one elsewhere."""
    chrome = claim == "google-chrome"
    if chrome:
        binary = os.environ.get("CHROME_BIN") or shutil.which("google-chrome")
        if not binary:
            pytest.skip("no Google Chrome: set CHROME_BIN")
        claim = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
    launched = run(server, [*([binary] if chrome else [*ours(binary), f"--fingerprint-platform={claim}"]), *NO_REQUESTS], set(),
                   proxy=not chrome, page=FOUR_CALLS)
    ports = [int(candidate.split()[5]) for candidate in launched.result["seen"]]
    assert len(ports) == 4 and (launched.network.stun_requests > 0) == chrome
    assert all(port in (range(32768, 61000) if claim == "linux" else range(49152, 65536)) for port in ports), ports
    in_turn = all(0 < (after - before) % 16384 <= 64 for before, after in itertools.pairwise(ports))
    assert in_turn == (claim == "windows"), ports


@pytest.mark.skipif(not shutil.which("strace"), reason="no strace")
@pytest.mark.parametrize("chrome", [False, True], ids=["ours", "chrome"])
def test_no_name_a_page_gives_is_looked_up(server, binary, tmp_path, chrome):
    """A lookup comes from this computer, past the proxy, and the name server can be the page's. In a DNS query a
    byte with its length precedes each label, so the CONNECT request for a TURN server does not count. Google Chrome
    without a proxy looks up all three names."""
    stock = os.environ.get("CHROME_BIN") or shutil.which("google-chrome")
    if chrome and not stock:
        pytest.skip("no Google Chrome: set CHROME_BIN")
    trace = tmp_path / "trace"
    launched = run(server, [stock] if chrome else ours(binary), set() if chrome else {"policy"}, proxy=not chrome,
                   trace=trace)
    sent = trace.read_text(errors="replace")
    assert "sendto(" in sent or "sendmsg(" in sent
    looked_up = {name for name in launched.names.values() if name.replace(".", r"\7") in sent}
    assert looked_up == (set(launched.names.values()) if chrome else set())


def test_a_profile_keeps_its_private_address(server, binary):
    first, again, other = (host_address(run(server, ours(binary, seed), {"microphone"}, proxy=True).result["gather"])
                           for seed in ("42", "42", "1337"))
    assert first == again
    assert first != other
