"""Text on a Linux host: every profile draws its own, and the generic families have a name."""
from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor

import pytest

import harness

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="the text of a Linux host")

DRAW = """() => {
  const hash = (bytes) => { let x = 2166136261; for (const b of bytes) x = Math.imul(x ^ b, 16777619); return x >>> 0; };
  const draw = (canvas) => {
    const c = canvas.getContext("2d");
    const read = (font, text) => {
      c.clearRect(0, 0, 200, 40);
      c.font = font;
      c.fillText(text, 2, 25);
      return hash(c.getImageData(0, 0, 200, 40).data);
    };
    return [read("12px sans-serif", "Hello, world"), read("16px monospace", "Hello")];
  };
  const page = document.createElement("canvas");
  page.width = 200;
  page.height = 40;
  const source = `const hash=${hash};const draw=${draw};onmessage=()=>postMessage(draw(new OffscreenCanvas(200,40)))`;
  const worker = new Worker(URL.createObjectURL(new Blob([source])));
  return new Promise((done) => {
    worker.onmessage = (event) => done({ page: draw(page), worker: event.data });
    worker.postMessage(0);
  });
}"""

# The families a page can name, and the generic families they have to explain.
GENERIC = """() => {
  const c = document.createElement("canvas").getContext("2d");
  const width = (font) => { c.font = `72px ${font}`; return c.measureText("mmmmmmmmmmlli 0123 Quartz").width; };
  const names = ["DejaVu Sans", "DejaVu Serif", "DejaVu Sans Mono", "Liberation Sans", "Liberation Serif",
                 "Liberation Mono", "Noto Sans", "Noto Serif", "Noto Sans Mono"];
  const visible = names.filter((name) => width(`"${name}", monospace`) !== width("monospace") ||
                                         width(`"${name}", serif`) !== width("serif"));
  const found = {};
  for (const generic of ["serif", "sans-serif", "monospace"]) {
    found[generic] = visible.filter((name) => width(`"${name}"`) === width(generic));
  }
  return found;
}"""


def _evaluate(binary: str, seed: int, script: str, args: list[str]):
    import tempfile

    from playwright.sync_api import sync_playwright

    flags = [f"--fingerprint={seed}", "--fingerprint-platform=linux", *args]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile, sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            profile, executable_path=binary, headless=True, args=flags,
            chromium_sandbox=not harness._sandbox_unavailable(),
            ignore_default_args=["--font-render-hinting=none"])
        try:
            return context.pages[0].evaluate(script)
        finally:
            context.close()


def test_each_profile_draws_its_own_text(binary):
    with ThreadPoolExecutor(6) as pool:
        drawn = list(pool.map(lambda seed: _evaluate(binary, seed, DRAW, ["--fingerprint-noise=2"]), range(1000, 1024)))
    assert all(result["page"] == result["worker"] for result in drawn)
    for text in range(2):
        assert len({result["page"][text] for result in drawn}) == len(drawn)


def test_text_is_the_same_without_noise(binary):
    first, second = (_evaluate(binary, seed, DRAW, []) for seed in (1000, 1001))
    assert first == second


def test_generic_families_are_visible_by_name(binary):
    """A page draws with `serif` and `monospace`, so the font behind each has to be on the profile's list."""
    found = _evaluate(binary, 1000, GENERIC, [])
    if not any(found.values()):
        pytest.skip("the generic families of this host are other fonts")
    assert all(found.values()), found
