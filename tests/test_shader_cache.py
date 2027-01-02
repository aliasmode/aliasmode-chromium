"""The compiled shaders of a profile are its own: in a folder on macOS (0303), by a number in their code on Windows (0304)."""

from __future__ import annotations

import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

import harness


@pytest.mark.skipif(sys.platform != "darwin", reason="Metal keeps no shaders on this system")
def test_the_compiled_shaders_of_a_profile_have_their_own_folder(binary, server, record):
    name = f"aliasmode-test-{secrets.token_hex(4)}"
    folders = [Path(subprocess.check_output(["getconf", f"DARWIN_USER_{kind}"], text=True).strip()) / name
               for kind in ("CACHE_DIR", "TEMP_DIR", "DIR")]
    kept: list[str] = []
    try:
        harness.read_page(server, binary, "shapes.html", [*harness.switches(harness.Launch("macos", "42")), f"--aliasmode-shader-cache={name}"])
        deadline = time.monotonic() + 15
        while not kept and time.monotonic() < deadline:
            time.sleep(0.2)
            kept = sorted(str(file.relative_to(folders[0])) for file in folders[0].glob("*/com.apple.metal/*/*.data"))
        record.update(kept=kept)
        assert kept, "Metal kept its shaders elsewhere"
    finally:
        for folder in folders:
            shutil.rmtree(folder, ignore_errors=True)


@pytest.mark.skipif(sys.platform != "win32", reason="Direct3D is on Windows only")
def test_direct3d_runs_shaders_with_a_number_as_those_without(binary, server, record):
    # Only the driver of a graphics card keeps shaders, so this cannot show that the profiles no longer share them.
    args = [*harness.switches(harness.Launch("windows", "42")), "--ignore-gpu-blocklist", "--use-angle=d3d11-warp", "--enable-unsafe-webgpu"]

    def start(*more):
        # In a session without a desktop, about one start in three loses its graphics process, and WebGL with it.
        for _ in range(8):
            seen = harness.read_page(server, binary, "shaders.html", [*args, *more])
            if "webgl" in seen:
                break
        return seen

    plain, *own = start(), start("--aliasmode-shader-cache=one"), start("--aliasmode-shader-cache=two")
    record.update(kinds=sorted(plain))
    assert plain["webgl"][0] == 0 and any(plain["webgl"][1:])
    assert own == [plain, plain]
