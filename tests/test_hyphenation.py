"""`hyphens: auto` breaks words in the languages of the claimed system.

Chrome downloads its dictionaries some minutes after the first start. Here they are in the user data directory from
the start: ALIASMODE_HYPHEN_DATA names a folder of them, and Chrome for Testing (CHROME_BIN) has one on Windows and Linux.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import harness
import pytest

WORDS = {"en-us": "hyphenation", "de": "Silbentrennung", "la": "consuetudine", "cy": "gwasanaethau", "nl-be": "ontwikkeling"}
COUNT = """(words) => Object.fromEntries(Object.entries(words).map(([lang, word]) => {
  const box = document.createElement("div");
  box.lang = lang; box.textContent = word; box.style.cssText = "width:0;font:20px/20px sans-serif;hyphens:auto";
  document.body.append(box);
  const lines = box.offsetHeight / 20; box.remove();
  return [lang, lines > 1];
}))"""


@pytest.mark.parametrize("system", ["windows", "linux", "macos"])
def test_words_break_in_the_languages_of_the_claimed_system(binary, server, tmp_path, record, system):
    from playwright.sync_api import sync_playwright

    stock = os.environ.get("CHROME_BIN")
    data = Path(os.environ.get("ALIASMODE_HYPHEN_DATA") or (Path(stock).parent / "hyphen-data" if stock else "none"))
    if not data.is_dir():
        pytest.skip("no dictionaries (set ALIASMODE_HYPHEN_DATA)")
    shutil.copytree(data, tmp_path / "hyphen-data" / "1.0.0.0")
    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(tmp_path), executable_path=binary, headless=True, args=harness.switches(harness.Launch(system, "42")),
            ignore_default_args=["--disable-component-update"])
        page = context.pages[0]
        page.goto(f"{server.origin}/frame.html")
        page.wait_for_function(f"({COUNT})({{'en-us': 'hyphenation'}})['en-us'] || (location.reload(), false)", polling=500)
        record.update(page.evaluate(COUNT, WORDS))
        context.close()
    assert record == {"en-us": True, "de": True, "la": system != "macos", "cy": system != "macos", "nl-be": True}
