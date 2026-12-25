"""A call offers the video formats of the claimed computer (0249).

The card of a Windows computer or of a Mac adds H.264 High and H.265 to the formats of Chrome's own software,
the sender's with the level of its encoder. Chrome on Linux has the ones of its software only. The expected
lists are those of the captures in resources/fingerprints/raw. Google Chrome runs the test as the system it
is on when CHROME_BIN names one, or google-chrome is on the PATH. On a computer without a card it offers what
Chrome on Linux does.
"""
from __future__ import annotations

import os
import re
import shutil
import sys

import pytest

import harness

SYSTEMS = ("windows", "macos", "linux")
HIGH = "video/H264 level-asymmetry-allowed=1;packetization-mode={};profile-level-id={}"
HEVC = "video/H265 level-id={};profile-id={};tier-flag=0;tx-mode=SRST"
#: The level of the encoders, then the levels of H.265 that the captures have.
LEVELS = {"windows": ("640032", "(93|123|153|156)", "(180|186)"), "macos": ("640034", "186", "180")}
SOFTWARE = {"sends": ["video/VP8", "video/rtx"] + [HIGH.format(mode, profile) for profile in ("42001f", "42e01f", "4d001f") for mode in (1, 0)]
            + ["video/AV1 level-idx=5;profile=0;tier=0", "video/VP9 profile-id=0", "video/VP9 profile-id=2"],
            "receives": ["video/VP8", "video/rtx"] + [f"video/VP9 profile-id={one}" for one in (0, 2, 1, 3)]
            + [HIGH.format(mode, profile) for profile in ("42001f", "42e01f", "4d001f", "f4001f") for mode in (1, 0)]
            + ["video/AV1 level-idx=5;profile=0;tier=0", "video/AV1 level-idx=5;profile=1;tier=0"]}
LAST = {"sends": ["video/red", "video/ulpfec"], "receives": ["video/red", "video/ulpfec", "video/flexfec-03 repair-window=10000000"]}


@pytest.mark.parametrize("system", [*SYSTEMS, "google-chrome"])
def test_a_call_offers_the_formats_of_the_claimed_computer(server, binary, record, system):
    args = [f"--fingerprint-platform={system}", "--fingerprint=42"]
    if system == "google-chrome":
        binary, args = os.environ.get("CHROME_BIN") or shutil.which("google-chrome") or shutil.which("chrome"), []
        if not binary:
            pytest.skip("Google Chrome is not installed (set CHROME_BIN)")
    seen = harness.read_page(server, binary, "call-codecs.html", args, timeout=90)
    record.update(seen)
    assert "error" not in seen
    if system == "google-chrome":
        card = any("H265" in one for one in seen["receives"])
        system = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux") if card else "linux"

    encoder, sent, received = LEVELS.get(system, ("", "", ""))
    from_card = {"sends": [HIGH.format(1, encoder), HEVC.format(sent, 1)] if encoder else [],
                 "receives": [HIGH.format(1, "64001f"), HIGH.format(0, "64001f"), HEVC.format(received, 1), HEVC.format(received, 2)] if encoder else []}
    for side in ("sends", "receives"):
        start, end = len(SOFTWARE[side]), -len(LAST[side])
        assert seen[side][:start] == SOFTWARE[side], side
        assert seen[side][end:] == LAST[side], side
        assert len(seen[side][start:end]) == len(from_card[side]), seen[side][start:end]
        for one, expected in zip(seen[side][start:end], from_card[side]):
            assert re.fullmatch(expected, one), (one, expected)
    assert any(re.search("profile-level-id=64", one) for one in seen["offered"]) == bool(encoder)
    assert any("tx-mode" in one for one in seen["offered"]) == bool(encoder)

    # What the card does costs little power. Software does the rest, and Chrome has no software for H.265.
    high = next(one for one in seen if one.endswith("64001f"))
    assert seen["video/VP8"] == {"decodes": [True, False], "encodes": [True, False]}
    assert seen["video/VP9"]["decodes"] == seen["video/H264"]["decodes"] == [True, bool(encoder)]
    assert seen[high] == {"decodes": [True, bool(encoder)], "encodes": [True, bool(encoder)]}
    assert seen["video/H265"] == {"decodes": [bool(encoder)] * 2, "encodes": [bool(encoder)] * 2}

    if seen["vp8"] == "no picture":
        pytest.skip("no call works on this computer, as on GitHub's Mac runners")

    # The formats work, or the call goes on with the next one.
    assert "profile-level-id=64001f" in seen["high"] if encoder else seen["high"] == "not listed"
    assert re.match("video/(H265|VP8)", seen["hevc"]) if encoder else seen["hevc"] == "not listed"
