"""The processor fits the graphics (0278), and an extension reads the computer of the profile (0279)."""

from __future__ import annotations

import json
import os
import platform

import pytest

import harness

BACKGROUND = """
// On a slow computer the page opens before the extension is there.
chrome.tabs.query({}, (tabs) => tabs.forEach((tab) => chrome.tabs.reload(tab.id)));
chrome.runtime.onMessage.addListener((message, sender, answer) => {
  Promise.all([chrome.runtime.getPlatformInfo(), chrome.system.cpu.getInfo(), chrome.system.memory.getInfo()])
    .then(([system, cpu, memory]) => answer({system, cpu, memory}));
  return true;
});
"""
PAGE = """
const gl = document.createElement("canvas").getContext("webgl");
const renderer = gl && gl.getParameter(gl.getExtension("WEBGL_debug_renderer_info").UNMASKED_RENDERER_WEBGL);
const ask = () => chrome.runtime.sendMessage("read").catch(() => new Promise((done) => setTimeout(done, 100)).then(ask)); // until the worker is there
ask().then((read) => fetch(`/result${location.search}`, {method: "POST", body: JSON.stringify(
  {...read, renderer, processors: navigator.hardwareConcurrency, tier: navigator.cpuPerformance})}));
"""
GIB = 1024**3


@pytest.mark.parametrize("system", ["windows", "linux", "macos"])
def test_an_extension_reads_the_computer_of_the_profile(server, binary, record, tmp_path, system):
    (tmp_path / "background.js").write_text(BACKGROUND)
    (tmp_path / "page.js").write_text(PAGE)
    (tmp_path / "manifest.json").write_text(json.dumps({
        "manifest_version": 3, "name": "computer", "version": "1.0", "permissions": ["system.cpu", "system.memory"],
        "background": {"service_worker": "background.js"}, "content_scripts": [{"matches": ["http://127.0.0.1/*"], "js": ["page.js"]}]}))

    def read(seed, *args):
        return harness.read_page(server, binary, "frame.html", [f"--fingerprint={seed}", *args, f"--load-extension={tmp_path}"])

    # A profile has no more processors than its computer.
    cores = ["--fingerprint-hardware-concurrency=8"] if os.cpu_count() >= 8 else []
    claim = (f"--fingerprint-platform={system}", *cores)
    host, first, again, other = record["read"] = [read("host"), read(41, *claim), read(41, *claim), read(42, *claim)]
    mac = system == "macos"
    arm = mac or platform.machine().lower() in ("arm64", "aarch64")
    for one in (first, again, other):
        assert one["system"]["os"] == {"windows": "win", "linux": "linux", "macos": "mac"}[system]
        assert (one["system"]["arch"], one["cpu"]["archName"]) == (("arm64", "arm64") if arm else ("x86-64", "x86_64"))
        assert one["cpu"]["numOfProcessors"] == len(one["cpu"]["processors"]) == one["processors"]
        for usage in (processor["usage"] for processor in one["cpu"]["processors"]):
            assert usage["user"] + usage["kernel"] + usage["idle"] == usage["total"] > usage["idle"] > 0.8 * usage["total"]
        assert 0 < one["memory"]["availableCapacity"] < one["memory"]["capacity"] and one["memory"]["capacity"] % 4096 == 0
        assert (one["memory"]["capacity"] % GIB == 0) == mac
        if mac:
            assert f": {one['cpu']['modelName']}," in one["renderer"] and one["tier"] == (4 if one["processors"] >= 8 else 2)
        else:
            assert one["cpu"]["modelName"].strip() != host["cpu"]["modelName"].strip()
    for kind, name in (("cpu", "modelName"), ("memory", "capacity")):
        assert first[kind][name] == again[kind][name]
    assert mac or first["memory"]["capacity"] % GIB != other["memory"]["capacity"] % GIB


def test_every_card_has_processors_for_each_of_its_counts():
    """Another card would get a desktop processor, and another count a processor that does not have it."""
    patch = next((harness.ROOT / "patches").glob("0278-*.patch")).read_text(encoding="utf-8")
    lines = [line[1:].split("|")[:2] for line in patch.split('R"(\n')[1].split('+)";')[0].splitlines()]
    options = lambda name: [option for one in json.loads((harness.TABLES / name).read_text())["option_sets"] for option in one["options"]]
    counts = {one["key"].get("gpu_identity"): {option["value"]["cpu"]["logical_cores"] for option in one["options"]}
              for one in json.loads((harness.TABLES / "cpu.json").read_text())["option_sets"]}
    for option in options("gpu_identity.json") + options("gpu_identity_v2.json"):
        renderer = option["value"]["gpu"]["unmasked_renderer"]
        if "Apple" in renderer:
            continue
        own = {int(count) for key, count in lines if key and key in renderer}
        assert own or not ("Intel" in renderer or "Qualcomm" in renderer), renderer
        assert counts[option["id"]] <= (own or {int(count) for key, count in lines if not key}), renderer
