"""What stealthpilot.app's checker read to name the browser, each against what stock Chrome gives.

Readback round trips are exact with --fingerprint-noise (0184), a draw reaches every pixel and a
shader result reads the same through every path (0184, 0186), a WebGL limit is usable at its reported value (0187), native
line endings are the persona's platform's (0188), and a shape is the same by every route a page has
to it, and the same in every profile where the processor draws it or where it is very small (0185).
"""

from __future__ import annotations

import sys

import pytest

import harness

GL_NO_ERROR = 0
GL_INVALID_VALUE = 0x0501

# Bytes Skia's own arithmetic may differ by: one drawing at two whole-pixel places, and one
# gradient from its two ends. See test_readback_is_exact_with_noise.
TWO_PLACES = 24
BOTH_ENDS = 8


def _checks(page) -> dict:
    checks = page.get("readback")
    if not isinstance(checks, dict) or "error" in checks:
        pytest.fail(f"the readback probe failed: {checks}")
    return checks


def test_readback_is_exact_with_noise(persona_seed, probes, record):
    persona, seed = persona_seed
    checks = _checks(probes(persona, seed, "bare", args=["--fingerprint-noise"]).values["page"])
    record.update(encoded=checks["encodedRoundTrip"], webgl_blocks=checks["webglFlatBlocks"],
                  webgl_gaps=checks["webglCoverGaps"], shader=checks["shaderReads"],
                  two_places=checks["sameDrawingTwoPlaces"], two_starts=checks["fullCircleTwoStarts"],
                  closed_stroked_two_starts=checks["closedStrokedCircleTwoStarts"],
                  both_ends=checks["gradientBothEnds"])
    assert checks["encodedRoundTrip"] == 0
    # A curve and a gradient vary by the profile, never by where a page draws them (0185). Skia
    # itself draws some curves a few bytes apart at two whole-pixel places (stock Chrome: 1 to 7
    # bytes for 133 of 784 shape and offset pairs tried), so this allows that much. A variation
    # that depends on the place gives hundreds of bytes (144 to 240 for this circle alone).
    assert checks["sameDrawingTwoPlaces"] <= TWO_PLACES
    # A full circle (filled or closed stroked) is one image from any start angle (0185).
    assert checks["fullCircleTwoStarts"] == 0
    assert checks["closedStrokedCircleTwoStarts"] == 0
    # A horizontal gradient is the same image from either end (0185). Skia itself draws about
    # 1 gradient in 100 a pixel or two apart from its two ends (stock Chrome: 2 to 3 bytes for 1
    # of 250 gradients with whole end points and 5 of 250 with others), so this allows that
    # much. A stretch that depends on the direction gives thousands of bytes.
    assert checks["gradientBothEnds"] <= BOTH_ENDS
    shader = checks["shaderReads"]
    if sys.platform == "win32":
        # The harness starts WebGL on the software Direct3D 11 device when a Windows host has no
        # GPU, so here the WebGL checks always run. Direct3D 11 clips to the viewport, and a
        # viewport moved the wrong way lost a row or a column of every draw there.
        assert checks["webglFlatBlocks"] is not None and shader is not None
    if checks["webglFlatBlocks"] is not None:
        assert checks["webglFlatBlocks"] == 0
        assert checks["webglCoverGaps"] == 0
    if shader is not None:
        assert shader["integers"] == shader["expected"]
        assert all(read == shader["expected"] for read in shader["bytes"])


# What stock Chrome keeps exact on every 2D canvas, whichever process rasterises it. The other
# routes it keeps exact where the renderer process rasterises the canvas: a canvas a page asks for
# with willReadFrequently, and every canvas on a host with no GPU. A GPU rasteriser draws a canvas
# circle and an SVG one with different code, and stock Chrome differs there too.
EVERY_CANVAS = ("svgGradients", "twoStarts", "circleInside", "svgInside", "gradientOutside", "readToDataURL", "readToBlob",
                "readImageBitmap", "readOffscreen", "readConvertToBlob", "readCaptureStream")

# On a Linux host with no GPU the renderer process rasterises every 2D canvas. With these switches
# a GPU process rasterises the ordinary canvas, on SwiftShader, so the route through the serialiser
# runs here too.
GPU_CANVAS = ("--ignore-gpu-blocklist", "--enable-gpu-rasterization", "--use-gl=angle", "--use-angle=swiftshader")


@pytest.mark.parametrize("gpu_canvas", [False, True], ids=["host", "gpu-canvas"])
def test_a_shape_is_the_same_by_every_route(persona_seed, gpu_canvas, probes, record):
    """With --fingerprint-noise a curve and a gradient vary where the GPU process draws them (0185).

    So a shape is the same from a canvas path, a Path2D, a clip and an SVG image of it (drawn,
    made into an ImageBitmap, a pattern or a WebGL texture, under a transform, inside saves and
    clips), and a canvas reads the same through every route. Stock Chrome gives 0 bytes different
    for each, and a page needs no reference data to compare them.
    """
    persona, seed = persona_seed
    if gpu_canvas and not sys.platform.startswith("linux"):
        pytest.skip("the switches that move the canvas to a GPU process are for a Linux host")
    args = ["--fingerprint-noise", *(GPU_CANVAS if gpu_canvas else ())]
    routes = probes(persona, seed, "bare", args=args).values["page"].get("routes")
    if not isinstance(routes, dict):
        pytest.fail(f"the route probe failed: {routes}")
    record.update(routes)
    for canvas, checks in routes.items():
        if "error" in checks:
            pytest.fail(f"the route probe failed on the {canvas} canvas: {checks}")
        exact = checks if canvas == "software" else {name: checks[name] for name in EVERY_CANVAS}
        if checks["svgTexture"] is None:
            # No WebGL context on this host.
            exact = {name: value for name, value in exact.items() if name != "svgTexture"}
        # This drawing has four shapes and two gradients, so twice the bytes of the one circle.
        assert checks["twoPlaces"] <= 2 * TWO_PLACES, canvas
        if "bothEnds" in exact:
            assert checks["bothEnds"] <= BOTH_ENDS, canvas
        different = {name: value for name, value in exact.items()
                     if name not in ("twoPlaces", "bothEnds") and value != 0}
        assert not different, canvas


def test_the_processor_draws_a_shape_as_in_every_chrome(server, binary):
    """No card and no driver has a part in it, so every computer gives these pixels and a checker holds them (0185)."""
    gpu = GPU_CANVAS if sys.platform.startswith("linux") else ()
    launches = [["--fingerprint=42"], ["--fingerprint=42", "--fingerprint-noise=2"], ["--fingerprint=77", "--fingerprint-noise=2"]]
    shapes = [harness.read_page(server, binary, "shapes.html", [*switches, *gpu]) for switches in launches]
    assert len({shape["processor"] for shape in shapes}) == 1
    if gpu:
        assert len({shape["ordinary"] for shape in shapes}) == 3


def test_a_very_small_shape_is_the_same_in_every_profile(server, binary):
    """It touches so few samples that cards give only a few results, and a page can know them all (0185)."""
    gpu = GPU_CANVAS if sys.platform.startswith("linux") else ()
    launches = [["--fingerprint=42"], *(["--fingerprint=" + seed, "--fingerprint-noise=2"] for seed in ("42", "43", "44", "45", "46"))]
    exact, *varied = [harness.read_page(server, binary, "shapes.html", [*switches, *gpu])["tiny"] for switches in launches]
    assert varied == [exact] * len(varied)


def test_a_drawing_is_within_a_level_of_the_exact_one(server, binary, record):
    """A page can work out the right levels, so a larger change shows without any reference data (0185, 0200)."""
    gpu = GPU_CANVAS if sys.platform.startswith("linux") else ()
    own = "--fingerprint-platform=" + {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
    launches = [["--fingerprint=42"], *(["--fingerprint=" + seed, "--fingerprint-noise=2,fonts=0"] for seed in ("42", "43", "44", "45", "46"))]
    exact, *varied = [harness.read_page(server, binary, "shapes.html", [own, *switches, *gpu])["levels"] for switches in launches]
    largest = {name: max(abs(level - right) for drawn in varied for level, right in zip(drawn[name], levels, strict=True))
               for name, levels in exact.items()}
    record["largest"] = largest
    # SwiftShader places the corners of a shape on sixteenths of a pixel, cards on 1/256 and finer.
    circle = largest.pop("circle")
    assert gpu or circle <= 2, circle
    assert largest.pop("edge") == largest.pop("turn") == 0 and max(largest.values()) <= 1, largest
    if gpu:
        assert all(len({tuple(drawn[name]) for drawn in varied}) > 1 for name in largest)


@pytest.mark.parametrize("seed", ["1", "2", "3"])
def test_the_claimed_card_does_not_move_a_shape(seed, probes, record):
    """Skia picks its driver workarounds by the card's name, and has to pick them for this machine's (0201).

    The three seeds claim an NVIDIA or AMD card on Windows. Read as this machine's, those names gave
    96 to 98 bytes between two places on a Linux host.
    """
    checks = probes("windows", seed, "bare", args=["--fingerprint-noise=2"]).values["page"]["routes"]["ordinary"]
    record.update(checks)
    assert checks["twoPlaces"] <= 2 * TWO_PLACES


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
