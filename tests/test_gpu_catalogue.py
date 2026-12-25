"""The browser draws the GPU, the CPU threads and the memory the tables in this repository give, from both GPU tables.

A build that compiled older tables than the ones here fails: the switch for the second table then stops the
browser at start, or a seed names another GPU.
"""

from __future__ import annotations

import re
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest

import harness

sys.path.insert(0, str(harness.ROOT / "scripts"))
import profile_resolver  # noqa: E402

SEEDS = [str(seed) for seed in range(1, 13)]
BACKENDS = {"windows": "ANGLE/D3D11", "macos": "ANGLE/Metal", "linux": "ANGLE/Vulkan"}


def _drawn(binary, persona, seed, catalogue):
    """The rows of the GPU, the CPU and the memory of --fingerprint-explain, and the host facts it was composed with."""
    launch = harness.Launch(persona=persona, seed=seed, args=[f"--fingerprint-gpu-catalogue={catalogue}"])
    text = harness.explain(binary, launch)
    facts = dict(re.findall(r"^  (host \w+|platform persona)\s+(\S+)", text, re.M))
    return facts, dict(re.findall(r"^(gpu_identity\w*|cpu|memory)\s+\S+\s+\S+\s+(\S+)", text, re.M))


@pytest.mark.parametrize("catalogue", [1, 2])
@pytest.mark.parametrize("platform", ["windows", "macos", "linux"])
def test_the_browser_draws_the_gpu_of_the_table(binary, record, platform, catalogue):
    with ThreadPoolExecutor(4) as pool:
        drawn = dict(zip(SEEDS, pool.map(lambda seed: _drawn(binary, platform, seed, catalogue), SEEDS)))
    axis = "gpu_identity_v2" if catalogue == 2 else "gpu_identity"
    wanted = {}
    for seed, (facts, _) in drawn.items():
        assert facts, f"seed {seed}: the browser printed no composition"
        axes = profile_resolver.resolve_with_diagnostics({
            "fingerprint": seed, "fingerprint_platform": platform, "gpu_catalogue": catalogue,
            "host_platform": facts["host platform"], "host_backend": BACKENDS[facts["host platform"]],
            "host_logical_cores": int(facts["host cores"]), "host_total_bytes": int(facts["host memory"]),
            "host_architecture": "arm" if facts["host platform"] == "macos" else "x86",
        })["diagnostics"]["axes"]
        wanted[seed] = {name: (axes[name].get("options") or ["(inherited)"])[0] for name in (axis, "cpu", "memory")}
    got = {seed: rows for seed, (_, rows) in drawn.items()}
    record.update(drawn=got)
    assert got == wanted
