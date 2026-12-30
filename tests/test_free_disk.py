"""The free disk space that a page without a storage limit reads is the profile's own (0276).

Google Docs Offline takes the limit from docs.google.com. Here an extension with that permission reads it for itself.
"""

from __future__ import annotations

import json
import shutil

import harness

BACKGROUND = """
// On a slow computer the page opens before the extension is there.
chrome.tabs.query({}, (tabs) => tabs.forEach((tab) => chrome.tabs.reload(tab.id)));
chrome.runtime.onMessage.addListener((message, sender, answer) => { navigator.storage.estimate().then(answer); return true; });
"""
PAGE = """
const ask = () => chrome.runtime.sendMessage("read").catch(() => new Promise((done) => setTimeout(done, 100)).then(ask)); // until the worker is there
ask().then((estimate) => fetch(`/result${location.search}`, {method: "POST", body: JSON.stringify(estimate)}));
"""


def test_the_free_space_is_the_profiles_own(server, binary, record, tmp_path):
    (tmp_path / "background.js").write_text(BACKGROUND)
    (tmp_path / "page.js").write_text(PAGE)
    (tmp_path / "manifest.json").write_text(json.dumps({
        "manifest_version": 3, "name": "store", "version": "1.0", "permissions": ["unlimitedStorage"], "background": {"service_worker": "background.js"},
        "content_scripts": [{"matches": ["http://127.0.0.1/*"], "js": ["page.js"]}]}))

    def left(seed):
        estimate = harness.read_page(server, binary, "frame.html", [f"--fingerprint={seed}", f"--load-extension={tmp_path}"])
        return estimate["quota"] - estimate["usage"]

    free = record["free"] = shutil.disk_usage(tmp_path).free
    own, first, again, second = record["left"] = [left(seed) for seed in ("host", 41, 41, 42)]
    slack = 0.02 * free  # other programs write too
    assert abs(own - free) < slack
    assert all(0.4 * free - slack < one < free + slack and one % 4096 == 0 for one in (first, second))
    assert abs(first - again) < slack < abs(first - second)
