"""What a page notices of a client that takes a picture of the whole page, by Page.captureScreenshot with
captureBeyondViewport (0299).
"""

from __future__ import annotations

import io
import sys

import pytest

import harness


@pytest.mark.parametrize("scale", ["1", "1.25", "1.5"])
def test_a_picture_of_the_whole_page_leaves_no_trace(binary, server, record, tmp_path, scale):
    image = pytest.importorskip("PIL.Image")
    sync_api = pytest.importorskip("playwright.sync_api")
    system = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
    with sync_api.sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(tmp_path), executable_path=binary, headless=True, no_viewport=True, ignore_default_args=["--hide-scrollbars"],
            args=[*harness.switches(harness.Launch(system, "42")), "--window-size=901,701", f"--force-device-scale-factor={scale}"])
        try:
            page = context.pages[0]
            page.goto(f"{server.origin}/whole-page-picture.html")
            page.wait_for_timeout(800)
            before = page.evaluate("[seen.splice(0).length, numbers(), innerWidth - document.documentElement.clientWidth, devicePixelRatio]")
            pictures = []
            for _ in range(2):
                pictures.append(image.open(io.BytesIO(page.screenshot(full_page=True))).convert("RGB"))
                page.wait_for_timeout(500)
            record.update(before=before, seen=page.evaluate("seen"), after=page.evaluate("numbers()"), sizes=[p.size for p in pictures])
        finally:
            context.close()
    assert before[0] > 0
    assert record["seen"] == []
    assert record["after"] == before[1]
    # The picture shows the whole page, and no scroll bar of the window lies over it.
    for picture in pictures:
        assert [round(length / before[3]) for length in picture.size] == [1600, 3000]
        for y in range(picture.height):
            colours = picture.crop((0, y, picture.width, y + 1)).getextrema()
            assert all(high - low <= 3 for low, high in colours), f"something lies over the page at {y}"
        assert picture.getpixel((5, 5))[0] > 250 and picture.getpixel((picture.width - 5, picture.height - 5))[2] > 250
