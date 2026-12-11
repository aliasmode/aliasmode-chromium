"""What stealthpilot.app's checker read to name the browser, each against what stock Chrome gives.

Readback round trips are exact with --fingerprint-noise (0184), a shader result reads the same
through every path (0184, 0186), a WebGL limit is usable at its reported value (0187), and native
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
                  shader=checks["shaderReads"])
    assert checks["encodedRoundTrip"] == 0
    if checks["webglFlatBlocks"] is not None:
        assert checks["webglFlatBlocks"] == 0
    shader = checks["shaderReads"]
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
