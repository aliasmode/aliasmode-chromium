"""The disk of a profile is its own (0276): its size, which a page finds with one file, and its free space.

Google Docs Offline takes the limit from docs.google.com. Here an extension with that permission reads the free space for itself.
"""

from __future__ import annotations

import json
import shutil
import sys

import harness

MIB = 1 << 20
DISKS = {512_110_190_592: 494_384_795_648, 256_060_514_304: 245_107_195_904, 1_000_204_886_016: 994_662_584_320, 2_000_398_934_016: 1_995_218_165_760}  # the volume of macOS on each
BACKGROUND = """
// On a slow computer the page opens before the extension is there.
chrome.tabs.query({}, (tabs) => tabs.forEach((tab) => chrome.tabs.reload(tab.id)));
chrome.runtime.onMessage.addListener((message, sender, answer) => { navigator.storage.estimate().then(answer); return true; });
"""
PAGE = """
const ask = () => chrome.runtime.sendMessage("read").catch(() => new Promise((done) => setTimeout(done, 100)).then(ask)); // until the worker is there
ask().then((estimate) => fetch(`/result${location.search}`, {method: "POST", body: JSON.stringify(estimate)}));
"""


def test_the_size_of_the_disk_is_the_profiles_own(server, binary, record, tmp_path):
    def disk(seed, system=None):
        answer = harness.read_page(server, binary, "disk.html", [f"--fingerprint={seed}", *([f"--fingerprint-platform={system}"] if system else [])], timeout=240)
        size = answer["fits"] / 0.6
        full = windows and system != "macos" and not any(0 <= disk - size < 2600 * MIB for disk in (computer.total, *DISKS))  # the free space ends before the 60% of a site
        assert (answer["above"], answer["far"]) == ("InvalidStateError" if full else "QuotaExceededError", "QuotaExceededError"), (seed, system, answer)
        return size

    computer = shutil.disk_usage(tmp_path)
    windows = sys.platform == "win32"
    slack = 0.02 * computer.free if windows else MIB  # Windows takes the space of a file at once, and other programs write too
    own, first, again, second, mac = record["disks"] = [disk(*of) for of in (("host",), (41, "windows"), (41, "windows"), (42, "windows"), (41, "macos"))]
    assert abs(own - min(computer.total, computer.free / 0.6 if windows else computer.total)) < slack
    assert abs(first - again) < slack
    assert min(abs(a - b) for a, b in ((own, first), (own, second), (first, second))) > slack
    if not windows:
        assert all(any(500 * MIB <= size - one <= 2549 * MIB for size in DISKS) for one in (first, second))
        assert any(abs(volume - mac) < slack for volume in DISKS.values())


def test_the_free_space_is_the_profiles_own(server, binary, record, tmp_path):
    (tmp_path / "background.js").write_text(BACKGROUND)
    (tmp_path / "page.js").write_text(PAGE)
    (tmp_path / "manifest.json").write_text(json.dumps({
        "manifest_version": 3, "name": "store", "version": "1.0", "permissions": ["unlimitedStorage"], "background": {"service_worker": "background.js"},
        "content_scripts": [{"matches": ["http://127.0.0.1/*"], "js": ["page.js"]}]}))

    def left(seed):
        estimate = harness.read_page(server, binary, "frame.html", [f"--fingerprint={seed}", f"--load-extension={tmp_path}"])
        return estimate["quota"] - estimate["usage"]

    computer = shutil.disk_usage(tmp_path)
    free = record["free"] = computer.free
    own, first, again, second = record["left"] = [left(seed) for seed in ("host", 41, 41, 43)]  # both have a disk of 1 TB
    slack = 0.02 * free  # other programs write too
    least = 0.4 * free * min(1, min(DISKS.values()) / computer.total)
    assert abs(own - free) < slack
    assert all(least - slack < one < free + slack and one % 4096 == 0 for one in (first, second))
    assert abs(first - again) < slack < abs(first - second)
