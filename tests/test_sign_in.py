"""A server that asks for NTLM or Negotiate learns a name of the profile and never the computer's own, in the form in
which the claimed system answers.
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import hmac
import json
import queue
import re
import socket
import struct
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import harness

PAGE = """<script>
const ask = (scheme) => new Promise((done) => {
  const request = new XMLHttpRequest();
  request.open("GET", "/" + scheme, true, "user", "pass");
  request.onloadend = () => done(request.status);
  request.send();
});
(async () => {
  const answer = {NTLM: await ask("NTLM"), Negotiate: await ask("Negotiate")};
  const {platformVersion} = await navigator.userAgentData.getHighEntropyValues(["platformVersion"]);
  await fetch("/", {method: "POST", body: JSON.stringify({...answer, platformVersion})});
})();
</script>"""

# The MD4 digest of "pass" in UTF-16. OpenSSL 3 offers no MD4.
PASSWORD = bytes.fromhex("36aa83bdcab3c9fdaf321ca42a31c3fc")
NONCE = bytes(range(8))
OFFERED = 0xE2898215
TIME = bytes.fromhex("00c06ecd4e5bdc01")
PAIRS = b"".join(
    struct.pack("<HH", kind, len(value)) + value
    for kind, value in ((2, "AREA".encode("utf-16-le")), (1, "SERVER".encode("utf-16-le")), (7, TIME), (0, b""))
)
CHALLENGE = (
    b"NTLMSSP\0" + struct.pack("<IHHII", 2, 8, 8, 56, OFFERED) + NONCE + bytes(8)
    + struct.pack("<HHIBBH3xB", len(PAIRS), len(PAIRS), 64, 10, 0, 20348, 15) + "AREA".encode("utf-16-le") + PAIRS
)


class Asking:
    """Asks for a sign-in and keeps the messages. Stands in for harness.ProbeServer in harness.read_page()."""

    def __init__(self) -> None:
        self.messages: dict[str, list[bytes]] = {"NTLM": [], "Negotiate": []}
        self._answers: queue.Queue[dict] = queue.Queue()
        asking = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"  # A sign-in belongs to one connection.

            def log_message(self, *args) -> None:
                pass

            def reply(self, status: int, body: str = "", question: str | None = None) -> None:
                self.send_response(status)
                if question:
                    self.send_header("www-authenticate", question)
                self.send_header("content-type", "text/html")
                self.send_header("content-length", str(len(body)))
                self.end_headers()
                self.wfile.write(body.encode())

            def do_GET(self) -> None:
                scheme = self.path.strip("/")
                if scheme not in asking.messages:
                    return self.reply(200, PAGE)
                message = base64.b64decode(self.headers.get("authorization", "").partition(" ")[2])
                if not message:
                    return self.reply(401, question=scheme)
                asking.messages[scheme].append(message)
                if message[8] == 1:
                    return self.reply(401, question=f"{scheme} {base64.b64encode(CHALLENGE).decode()}")
                return self.reply(200)

            def do_POST(self) -> None:
                asking._answers.put(json.loads(self.rfile.read(int(self.headers["content-length"]))))
                self.reply(200)

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._httpd.daemon_threads = True
        self.origin = f"http://127.0.0.1:{self._httpd.server_address[1]}"
        threading.Thread(target=self._httpd.serve_forever, daemon=True).start()

    def wait(self, token: str, timeout: float) -> dict:
        return {**self._answers.get(timeout=timeout), "messages": self.messages}

    def close(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()


def sign_in(binary: str, system: str, seed: str) -> dict:
    with contextlib.closing(Asking()) as server:
        return harness.read_page(server, binary, "", harness.switches(harness.Launch(system, seed)))


def field(message: bytes, at: int) -> bytes:
    length, _, start = struct.unpack_from("<HHI", message, at)
    return message[start:start + length]


def host_name(message: bytes) -> str:
    return field(message, 44).decode("utf-16-le")


def rc4(key: bytes, data: bytes) -> bytes:
    state, j, out = list(range(256)), 0, bytearray()
    for i in range(256):
        j = (j + state[i] + key[i % len(key)]) % 256
        state[i], state[j] = state[j], state[i]
    i = j = 0
    for byte in data:
        i = (i + 1) % 256
        j = (j + state[i]) % 256
        state[i], state[j] = state[j], state[i]
        out.append(byte ^ state[(state[i] + state[j]) % 256])
    return bytes(out)


def digest(key: bytes, *parts: bytes) -> bytes:
    return hmac.new(key, b"".join(parts), hashlib.md5).digest()


def assert_written_by_windows(first: bytes, last: bytes, platform_version: str) -> None:
    release = int(platform_version.split(".")[0])
    flags, build, host_len = (0xE2088297, 26100, 80) if release >= 19 else (0xA2088207, 22621 if release >= 13 else 19041, 48)
    version = struct.pack("<BBH3xB", 10, 0, build, 15)
    assert first == b"NTLMSSP\0" + struct.pack("<II16x", 1, flags) + version

    told, = struct.unpack_from("<I", last, 60)
    assert told == OFFERED & flags | flags & 0x10 | 0x02880000
    assert last[64:72] == version
    # Domain, user, computer, the two answers, the key.
    starts = [struct.unpack_from("<I", last, at + 4)[0] for at in (28, 36, 44, 12, 20, 52)]
    assert starts[0] == 88 and starts == sorted(starts)
    key = field(last, 52)
    assert starts[-1] + len(key) == len(last)

    answer = field(last, 20)
    pairs, at = [], 44
    while not pairs or pairs[-1][0]:
        kind, length = struct.unpack_from("<HH", answer, at)
        pairs.append((kind, answer[at + 4:at + 4 + length]))
        at += 4 + length
    assert [kind for kind, _ in pairs] == [2, 1, 7, 6, 8, 10, 9, 0]
    host = dict(pairs)[8]
    assert len(host) == host_len and host[:16] == struct.pack("<4I", host_len, 0, 1, 0x2000)

    user = digest(PASSWORD, "USER".encode("utf-16-le"))
    assert answer[:16] == digest(user, NONCE, answer[16:])
    signing = digest(user, answer[:16])
    assert len(key) == (16 if told & 0x40000000 else 0)
    if key:
        signing = rc4(signing, key)
    assert last[72:88] == digest(signing, first, CHALLENGE, last[:72], bytes(16), last[88:])


def test_a_windows_profile_signs_in_as_windows_with_a_name_of_its_own(binary):
    names = []
    for seed in ("42", "42", "43"):
        read = sign_in(binary, "windows", seed)
        for scheme, messages in read["messages"].items():
            assert read[scheme] == 200 and len(messages) == 2, scheme
            names.append(host_name(messages[1]))
            assert names[-1].lower() != socket.gethostname().lower()
            assert re.fullmatch("DESKTOP-[A-Z0-9]{7}", names[-1])
            assert_written_by_windows(*messages, read["platformVersion"])
    assert len(set(names[:4])) == 1 and names[3] != names[4] == names[5]


@pytest.mark.parametrize("system, name", [("macos", "MacBook-Pro.local"), ("linux", "ubuntu")])
def test_another_profile_signs_in_as_chrome_does_there(binary, system, name):
    read = sign_in(binary, system, "42")
    first, last = read["messages"]["NTLM"]
    assert read["NTLM"] == 200 and len(first) == 32 and last[64:72] == bytes(8)
    assert host_name(last) == name
    assert read["Negotiate"] == 401 and not read["messages"]["Negotiate"]
