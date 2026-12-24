"""The heap limit that a page reads is the one of a computer with the claimed memory (0087, 0236)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest

import harness

# Half of the memory, at most 4 GiB, and 96 MiB for new objects.
MOST = (4096 + 96) * 1024 * 1024
LEAST = (3936 + 96) * 1024 * 1024


@pytest.mark.parametrize("system", ["windows", "linux", "macos"])
def test_the_heap_limit_fits_the_memory(server, binary, record, system):
    if harness.host_facts().get("memory_bytes", 16 * 1024**3) < 12 * 1024**3:
        pytest.skip("a computer with more memory than the smallest claim")

    def read(seed: int):
        args = [f"--fingerprint={seed}", f"--fingerprint-platform={system}", "--fingerprint-noise=2,fonts=0"]
        return harness.read_page(server, binary, "memory.html", args)

    with ThreadPoolExecutor(4) as pool:
        record["read"] = list(pool.map(read, range(40, 56)))
    small = [one["limit"] for one in record["read"] if one["memory"] == 8]
    assert all(one["limit"] == MOST for one in record["read"] if one["memory"] > 8)
    if system == "macos":
        assert set(small) <= {MOST}
    else:
        assert all(LEAST <= limit < MOST for limit in small) and len(set(small)) == len(small)
