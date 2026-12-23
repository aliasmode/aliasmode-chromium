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
