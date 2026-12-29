"""--fingerprint-os-release draws one release of the persona's system and leaves the rest of the machine."""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor

import pytest

import harness

SEEDS = [str(seed) for seed in range(1, 9)]


def _drawn(binary, persona, seed, release):
    """The surfaces and drawn rows of --fingerprint-explain that no release decides, and the release itself."""
    args = [f"--fingerprint-os-release={release}"] if release else []
    text = harness.explain(binary, harness.Launch(persona=persona, seed=seed, args=args))
    rows = dict(re.findall(r"^(\w+)\s+dispersion\s+\S+\s+(\S+)", text, re.M))
    return rows.pop("os_release"), {name: rows[name] for name in ("gpu_identity", "cpu", "memory", "panel") if name in rows}


# A named macOS has the number of one of its updates (patch 0283), so its seeds are drawn again; a later release
# than the table knows is the latest one.
@pytest.mark.parametrize("platform, releases", [("windows", ["10", "11"]), ("macos", ["13", "14", "15", "26", "27", "28"])])
def test_a_named_release_is_the_only_one_drawn(binary, record, platform, releases):
    jobs = [(seed, release) for seed in SEEDS for release in [None, "7", *releases]]
    with ThreadPoolExecutor(4) as pool:
        drawn = dict(zip(jobs, pool.map(lambda job: _drawn(binary, platform, *job), jobs)))
    record.update(drawn={f"{seed} {release}": rows[0] for (seed, release), rows in drawn.items()})
    for (seed, release), (row, machine) in drawn.items():
        free, same = drawn[seed, None]
        assert machine == same, f"seed {seed}: release {release} moved another part of the machine"
        if release in releases and (platform == "macos" or release not in free.split("-")):
            assert row.split("-")[1] == ("27" if release == "28" else release), f"seed {seed}: release {release} drew {row}"
        else:
            assert row == free
