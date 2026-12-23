"""--fingerprint=host composes nothing and shows the real machine."""

from __future__ import annotations

import os
import sys

import pytest

import harness

HOST_PLATFORMS = {"darwin": "MacIntel", "win32": "Win32"}


def test_host_mode_composes_nothing(probes, record):
    probe = probes(None, "host", "bare")
    window = probe.values["window"]
    record.update(platform=window["platform"], cores=window["hardwareConcurrency"])
    assert probe.profile is None, "a child process carries a composed profile in host mode"
    assert window["hardwareConcurrency"] == os.cpu_count()
    expected = HOST_PLATFORMS.get(sys.platform, "Linux x86_64")
    assert window["platform"] == expected


@pytest.mark.skipif(sys.platform != "win32", reason="Windows draws WebGL with Direct3D's software device")
def test_a_windows_computer_without_a_card_is_as_in_chrome(server, binary, record):
    """With the host's GPU and none there, a page gets what stock Chrome gives: WebGL from the Basic Render
    Driver, refused to a page that asks for speed, no GPU timer, no WebGPU adapter and no HEVC (0108, 0182)."""
    seen = harness.read_page(server, binary, "software.html",
                             ["--fingerprint=42", "--fingerprint-platform=windows", "--fingerprint-gpu-host"])
    record.update(seen)
    if seen["renderer"] and "Basic Render" not in seen["renderer"]:
        pytest.skip("this computer has a graphics card")
    assert seen["renderer"], "no WebGL"
    assert "EXT_disjoint_timer_query" not in seen["extensions"]
    assert (seen["slow"], seen["adapter"], seen["hevc"]) == (False, False, "")
