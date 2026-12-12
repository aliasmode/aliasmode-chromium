"""What stealthpilot.app's checker read to name the browser, each against what stock Chrome gives.

Readback round trips are exact with --fingerprint-noise (0184), a draw reaches every pixel and a
shader result reads the same through every path (0184, 0186), a WebGL limit is usable at its reported value (0187), and native
line endings are the persona's platform's (0188).
"""

from __future__ import annotations

import sys

import pytest

GL_NO_ERROR = 0
GL_INVALID_VALUE = 0x0501


def _checks(page) -> dict:
    checks = page.get("readback")
    if not isinstance(checks, dict) or "error" in checks:
        pytest.fail(f"the readback probe failed: {checks}")
    return checks


def test_readback_is_exact_with_noise(persona_seed, probes, record):
    persona, seed = persona_seed
    checks = _checks(probes(persona, seed, "bare", args=["--fingerprint-noise"]).values["page"])
    record.update(encoded=checks["encodedRoundTrip"], webgl_blocks=checks["webglFlatBlocks"],
                  webgl_gaps=checks["webglCoverGaps"], shader=checks["shaderReads"],
                  two_places=checks["sameDrawingTwoPlaces"], two_starts=checks["fullCircleTwoStarts"],
                  both_ends=checks["gradientBothEnds"])
    assert checks["encodedRoundTrip"] == 0
    # A curve and a gradient vary by the profile, never by where a page draws them (0193). Skia
    # itself draws some curves a few bytes apart at two whole-pixel places (stock Chrome: 1 to 7
    # bytes for 133 of 784 shape and offset pairs tried), so this allows that much. A variation
    # that depends on the place gives hundreds of bytes (144 to 240 for this circle alone).
    assert checks["sameDrawingTwoPlaces"] <= 24
    # A full circle is one image from any start angle (0193).
    assert checks["fullCircleTwoStarts"] == 0
    # A horizontal gradient is the same image from either end, as in stock Chrome (0193).
    assert checks["gradientBothEnds"] == 0
    shader = checks["shaderReads"]
    if sys.platform == "win32":
        # The harness starts WebGL on the software Direct3D 11 device when a Windows host has no
        # GPU, so here the WebGL checks always run. Direct3D 11 clips to the viewport, and a
        # viewport moved the wrong way lost a row or a column of every draw there.
        assert checks["webglFlatBlocks"] is not None and shader is not None
    if checks["webglFlatBlocks"] is not None:
        assert checks["webglFlatBlocks"] == 0
        assert checks["webglCoverGaps"] == 0
    if shader is not None:
        assert shader["integers"] == shader["expected"]
        assert all(read == shader["expected"] for read in shader["bytes"])


def test_gl_limits_are_usable(case, record):
    limits = _checks(case.values["page"])["glLimits"]
    if limits is None:
        pytest.skip("no WebGL 2 context on this host")
    record.update(limits)
    assert limits["atMax"] == GL_NO_ERROR
    assert limits["aboveMax"] == GL_INVALID_VALUE
    assert limits["renderbufferAtMax"] == GL_NO_ERROR
    assert limits["listedMax"] <= limits["samples"]


def test_native_line_endings_follow_the_persona(case, record):
    size = _checks(case.values["page"])["lineEnding"]
    windows = sys.platform == "win32" if case.launch.host_mode else case.launch.persona == "windows"
    record.update(size=size, windows=windows)
    assert size == (4 if windows else 3)
