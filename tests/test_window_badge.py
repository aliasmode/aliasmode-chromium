"""--aliasmode-window-label and --aliasmode-window-badge change nothing a page can see.

The label is a pill next to the address bar and the badge, at most three
characters, is drawn on the taskbar and window icon or the Dock tile. Both are browser UI. A headed
window with them gives a page the same values as one without: the toolbar keeps
its height, so outerHeight - innerHeight and every other window and screen value
stay the same.
"""

from __future__ import annotations

import harness
from test_determinism import _diff, _strip

WINDOW = ["--window-size=900,600", "--window-position=40,40"]  # The smallest test computer has a screen of 1024x768.
LABELLED = [*WINDOW, "--aliasmode-window-label=Trabajo · #318 —", "--aliasmode-window-badge=318"]


def test_label_and_badge_change_nothing_a_page_sees(persona_seed, server, binary, record):
    persona, seed = persona_seed
    plain = harness.run_probe(server, binary, harness.Launch(persona, seed, "bare", headed=True, args=WINDOW))
    labelled = harness.run_probe(server, binary, harness.Launch(persona, seed, "bare", headed=True, args=LABELLED))
    screens = plain.values["page"]["screen"], labelled.values["page"]["screen"]
    page_differences = _diff(_strip(plain.values), _strip(labelled.values))
    record.update(frame_heights=[screen["outerHeight"] - screen["innerHeight"] for screen in screens],
                  page_differences=page_differences[:50])
    assert page_differences == []
