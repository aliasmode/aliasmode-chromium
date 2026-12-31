"""The browser draws the GPU, the CPU threads and the memory the tables in this repository give, from both GPU tables.
With the second one a Windows profile has the fonts of its language too, and a claimed screen is a display that is sold.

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
            "host_architecture": "arm" if harness.host_facts()["machine"].lower() in ("arm64", "aarch64") else "x86",
        })["diagnostics"]["axes"]
        wanted[seed] = {name: (axes[name].get("options") or ["(inherited)"])[0] for name in (axis, "cpu", "memory")}
    got = {seed: rows for seed, (_, rows) in drawn.items()}
    record.update(drawn=got)
    assert got == wanted


@pytest.mark.parametrize("locale", ["en-US", "ko-KR", "ja-JP", "zh-CN", "zh-TW,zh", "th-TH", "he-IL", "ar-EG"])
def test_a_windows_profile_has_the_fonts_of_its_language(binary, record, locale):
    launch = harness.Launch(persona="windows", seed="7", locale=locale, args=["--fingerprint-gpu-catalogue=2"])
    text = harness.explain(binary, launch)
    record["drawn"] = re.findall(r"^font_packs/(\S+)", text, re.M)
    assert record["drawn"] == profile_resolver.resolve_with_diagnostics({
        "fingerprint": "7", "fingerprint_platform": "windows", "fingerprint_locale": locale, "gpu_catalogue": 2,
    })["diagnostics"]["axes"]["font_packs"]["options"]


@pytest.mark.parametrize("platform, width, height, wanted", [
    ("windows", 3440, 1440, {1}),
    ("windows", 1440, 960, {1.5}),  # 2160x1440 pixels
    ("macos", 3440, 1440, {1}),
    ("macos", 1920, 1080, {1, 2}),
    ("macos", 1470, 956, {2}),  # a MacBook scales its picture
])
def test_a_claimed_screen_is_a_display_that_is_sold(binary, record, platform, width, height, wanted):
    panels = {option["id"]: option["value"]["screen"]["device_pixel_ratio"]
              for panel in profile_resolver.load_dispersion()["panel"]["option_sets"] for option in panel["options"]}
    args = ["--fingerprint-gpu-catalogue=2", f"--fingerprint-screen-width={width}", f"--fingerprint-screen-height={height}"]

    def ratio(seed):
        text = harness.explain(binary, harness.Launch(persona=platform, seed=seed, args=args))
        rows = dict(re.findall(r"^(panel|screen.device_pixel_ratio)\s+\S+\s+\S+\s+(\S+)", text, re.M))
        return float(rows.get("screen.device_pixel_ratio", panels[rows["panel"]]))

    with ThreadPoolExecutor(4) as pool:
        record["ratios"] = dict(zip(SEEDS, pool.map(ratio, SEEDS)))
    assert set(record["ratios"].values()) == wanted


# 1280x720 is 1600x900 pixels at 125% and 1920x1080 at 150%: the seed takes one of them.
@pytest.mark.parametrize("platform, size, ratio", [
    ("windows", [1280, 720], 1.25), ("windows", [1280, 720], 1.5), ("windows", [1920, 1080], 1.25),
    ("macos", [1920, 1080], 1), ("macos", [1920, 1080], 2), ("linux", [], 1.75),
])
def test_a_launch_names_the_pixel_ratio(server, binary, record, platform, size, ratio):
    args = [f"--fingerprint-platform={platform}", "--fingerprint-gpu-catalogue=2", f"--fingerprint-pixel-ratio={ratio}",
            *(f"--fingerprint-screen-{side}={pixels}" for side, pixels in zip(("width", "height"), size))]
    pages = [harness.read_page(server, binary, "window-size.html", [f"--fingerprint={seed}", *args]) for seed in SEEDS[:2]]
    record["screens"] = screens = [[page["screen"], page["ratio"]] for page in pages]
    assert screens == [[size or page["screen"], ratio] for page in pages]
