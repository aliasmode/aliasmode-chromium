"""Google's network voices start and end, although this build has no key for Google's servers.

The usual launch sets GOOGLE_API_KEY=no against the bar about missing keys. The extension behind these voices then waited for its sound for
ever, and speak() gave the page no event at all.
"""

from __future__ import annotations

import os

import pytest

import harness

SPEAK = """async () => {
  const voices = await new Promise((resolve) => {
    const list = () => { const found = speechSynthesis.getVoices(); if (found.length) resolve(found); };
    speechSynthesis.onvoiceschanged = list; list(); setTimeout(resolve, 5000, []);
  });
  const say = (voice, rate = 1) => new Promise((resolve) => {
    const text = Object.assign(new SpeechSynthesisUtterance("hello world, this is a test"), { voice, rate });
    const seen = [], begin = performance.now();
    for (const name of ["start", "boundary", "pause", "resume", "error", "end"]) {
      text[`on${name}`] = () => { seen.push([name, Math.round(performance.now() - begin)]); if (name === "end" || name === "error") resolve(seen); };
    }
    setTimeout(resolve, 9000, seen);
    speechSynthesis.speak(text);
  });
  const voice = voices.find((voice) => voice.name === "Google US English");
  await say(voice, 2);  // starts the page of the extension, which takes seconds on a slow computer
  return { voice: voice && [voice.lang, voice.localService], normal: await say(voice), fast: await say(voice, 2) };
}"""


@pytest.mark.parametrize("platform", ["windows", "macos", "linux"])
def test_a_network_voice_starts_and_ends(binary, server, tmp_path, record, platform):
    from playwright.sync_api import sync_playwright

    args = [*harness.switches(harness.Launch(platform, "42")), "--autoplay-policy=no-user-gesture-required"]
    keys = dict.fromkeys(("GOOGLE_API_KEY", "GOOGLE_DEFAULT_CLIENT_ID", "GOOGLE_DEFAULT_CLIENT_SECRET"), "no")
    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(tmp_path), executable_path=binary, headless=True, args=args, env={**os.environ, **keys},
            ignore_default_args=["--disable-component-extensions-with-background-pages", "--disable-extensions"])
        page = context.pages[0]
        page.goto(f"{server.origin}/frame.html")
        record.update(page.evaluate(SPEAK))
        context.close()
    assert record["voice"] == ["en-US", False]
    for way in ("normal", "fast"):
        assert [name for name, _ in record[way]] == ["start", "end"], way
    # Google Chrome 160 needs 0.2 to 0.4 seconds before the start and 2.1 seconds for these 27 characters.
    (_, start), (_, end) = record["normal"]
    assert 150 <= start < 1000 and 1800 < end - start < 2800
    (_, start), (_, end) = record["fast"]
    assert 700 < end - start < 1500
