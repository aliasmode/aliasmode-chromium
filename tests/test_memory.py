"""The heap limit that a page reads is the one of a computer with the claimed memory (0087, 0236)."""
from __future__ import annotations

import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest

import harness

# Half of the memory, at most 4 GiB, and 96 MiB for new objects.
MOST = (4096 + 96) * 1024 * 1024
LEAST = (3936 + 96) * 1024 * 1024

# A computer that reports 7.87 GB, as one with 8 GB does.
SMALL_COMPUTER = """
#define _GNU_SOURCE
#include <dlfcn.h>
#include <unistd.h>
long sysconf(int name) {
  long (*real)(int) = dlsym(RTLD_NEXT, "sysconf");
  return name == _SC_PHYS_PAGES ? 2063744 : real(name);
}
"""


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
        # A page reads one of about 450 numbers, so two of these profiles can meet by chance.
        assert all(LEAST <= limit < MOST for limit in small) and len(set(small)) >= len(small) - 1


@pytest.mark.skipif(sys.platform != "linux" or not shutil.which("cc"), reason="LD_PRELOAD makes the small computer")
def test_the_profiles_of_a_small_computer_do_not_share_its_limit(server, binary, record, tmp_path, monkeypatch):
    """With the first GPU table no memory fits this computer, and without --fingerprint-noise there is no noise to draw from."""
    (tmp_path / "small.c").write_text(SMALL_COMPUTER)
    subprocess.run(["cc", "-shared", "-fPIC", "-o", tmp_path / "small.so", tmp_path / "small.c", "-ldl"], check=True)
    monkeypatch.setenv("LD_PRELOAD", str(tmp_path / "small.so"))

    def limit(seed, *args):
        return harness.read_page(server, binary, "memory.html", [f"--fingerprint={seed}", *args])["limit"]

    own = record["own"] = limit("host")
    assert LEAST < own < MOST
    for system in ("windows", "linux"):
        limits = record[system] = [limit(seed, f"--fingerprint-platform={system}") for seed in range(40, 44)]
        assert own not in limits and len(set(limits)) == len(limits)
        assert all(LEAST <= one < MOST for one in limits)
    assert limit(40, "--fingerprint-platform=macos") == MOST
