"""A window on a second display reads that display's available area.

availLeft and availTop are positions on the whole desktop, as screenX and
screenY are. On a second display at x=1920 stock Chrome reads availLeft 1920.
The profile's own 0 there put the window outside its screen.
"""

from __future__ import annotations

import pytest

import harness

DISPLAYS = "--screen-info={0,0 1920x1080}{1920,0 1920x1080}"


@pytest.mark.parametrize("left", [0, 1920])
def test_available_area_is_on_the_windows_display(persona, left, server, binary, record):
    args = [DISPLAYS, f"--window-position={left + 50},40", "--window-size=1000,700"]
    probe = harness.run_probe(server, binary, harness.Launch(persona, "42", args=args))
    screen, want = probe.values["page"]["screen"], probe.profile["screen"]
    record.update(screen=screen)
    assert [screen["availLeft"], screen["availTop"], screen["availWidth"], screen["availHeight"]] == [
        left + want["avail_left"], want["avail_top"], want["avail_width"], want["avail_height"]]
    assert screen["availLeft"] <= screen["screenX"] < screen["availLeft"] + screen["availWidth"]


@pytest.mark.parametrize("monitor", ["1080x1920", "1920x1080 rotation=90"])
def test_an_upright_monitor_does_not_show(monitor, server, binary, record):
    record.update(harness.read_page(server, binary, "window-size.html", [
        "--fingerprint=42", "--fingerprint-platform=windows", "--fingerprint-screen-width=1920", "--fingerprint-screen-height=1080",
        f"--screen-info={{0,0 {monitor}}}"]))
    assert record["turned"] == ["landscape-primary", 0, True]


@pytest.mark.parametrize("width, height", [(1470, 956), (1710, 1107), (1728, 1117)])
@pytest.mark.parametrize("seed", ["1", "10", "16"])  # MacBook Pro 16, Air 15 and Air 13
def test_the_screen_of_a_macbook_shows_hdr(seed, width, height, server, binary, record):
    """Chrome has it on the screen of every MacBook with an Apple chip, an Air too."""
    record.update(harness.read_page(server, binary, "window-size.html", [
        f"--fingerprint={seed}", "--fingerprint-platform=macos",
        f"--fingerprint-screen-width={width}", f"--fingerprint-screen-height={height}", "--window-size=1000,700"]))
    assert record["colours"] == [30, True, True]
