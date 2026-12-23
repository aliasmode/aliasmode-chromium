"""With `fonts=0` text is as wide as without noise, and every profile still draws it in its own way."""
from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor

import harness

WINDOWS, MACOS = sys.platform == "win32", sys.platform == "darwin"


def _read(server, binary: str, seed: int, noise: bool):
    args = [f"--fingerprint={seed}", f"--fingerprint-platform={'windows' if WINDOWS else 'macos' if MACOS else 'linux'}"]
    if noise:
        args.append("--fingerprint-noise=2,fonts=0" + (",emoji=0" if MACOS else ""))
        # The launcher's part on Windows; the other builds do it by themselves.
        if WINDOWS:
            args += [f"--text-gamma={1.5 + seed * 37 % 601 / 1000}", f"--text-contrast={0.2 + seed * 101 % 601 / 1000}"]
    return harness.read_page(server, binary, "text-widths.html", args)


def test_text_is_as_wide_as_without_noise(server, binary):
    # The seed also sets the pixel ratio, so each profile is compared with itself.
    for seed in (1000, 1001, 1003):
        assert _read(server, binary, seed, True)["widths"] == _read(server, binary, seed, False)["widths"]


def test_every_profile_draws_its_own_text(server, binary):
    with ThreadPoolExecutor(4) as pool:
        drawn = [result["drawn"] for result in pool.map(lambda seed: _read(server, binary, seed, True), range(1000, 1024))]
    for text in range(3):
        # A Mac has fewer steps of contrast and gamma: 37 to 40 of 40 profiles differ there.
        assert len({result[text] for result in drawn}) >= len(drawn) - (4 if MACOS else 0)
