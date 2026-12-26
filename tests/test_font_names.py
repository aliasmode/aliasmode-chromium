"""A font name that no font can have falls back to the next one, in a page and in a worker, whatever the claimed system.

Half of a surrogate pair has no UTF-8 form, and the list of a persona's fonts is asked in UTF-8.
"""

from __future__ import annotations

import pytest

import harness

READ = """async () => {
  const widths = (context) => {
    const names = ["\\ud800", "x\\udc00", "", "@", "\\uffff", "\\u{1f600}", "x".repeat(70000)];
    return names.map((name) => { context.font = `100px "${name}", monospace`; return context.measureText("iW").width; });
  };
  const context = document.createElement("canvas").getContext("2d");
  context.font = "100px monospace";
  const r = { monospace: context.measureText("iW").width, page: widths(context) };
  const text = document.body.appendChild(document.createElement("span"));
  text.textContent = "iW";
  text.style = "font: 100px monospace; position: absolute";
  const width = text.getBoundingClientRect().width;
  text.style.fontFamily = '"\\ud800", monospace';
  r.text = text.getBoundingClientRect().width - width;
  // The worker gets the function as text, with the escapes as they stand here.
  const source = `const widths = ${widths}; postMessage(widths(new OffscreenCanvas(1, 1).getContext("2d")));`;
  const worker = new Worker(URL.createObjectURL(new Blob([source])));
  r.worker = await new Promise((resolve, reject) => { worker.onmessage = (event) => resolve(event.data); worker.onerror = reject; });
  return r;
}"""


@pytest.mark.parametrize("platform", ["windows", "macos", "linux"])
def test_a_name_that_no_font_has_leaves_the_page_alive(binary, server, tmp_path, record, platform):
    from playwright.sync_api import sync_playwright

    args = harness.switches(harness.Launch(platform, "42"))
    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(str(tmp_path), executable_path=binary, headless=True, args=args)
        page = context.pages[0]
        page.goto(f"{server.origin}/frame.html")
        record.update(page.evaluate(READ))
        context.close()
    assert record["page"] == [record["monospace"]] * 7
    assert record["worker"] == record["page"]
    assert record["text"] == 0
