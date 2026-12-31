"""On macOS, a profile keeps the shaders that Metal compiled in a folder of its own (0303)."""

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
