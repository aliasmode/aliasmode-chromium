"""A chosen file and pasted rich text read as on the claimed system, on every host.

The types are those of Windows 11, macOS 15 and a Linux computer with shared-mime-info; the frames around pasted
HTML are those of Chrome on each system.
"""

from __future__ import annotations

import sys

import pytest

import harness

FILES = ["a.zip", "a.gz", "a.m2ts", "a.heic", "a.avi", "a.7z", "a.p12", "a.png"]
TYPES = {
    "windows": ["application/x-zip-compressed", "application/x-gzip", "video/vnd.dlna.mpeg-tts", "",
                "video/avi", "application/x-compressed", "application/x-pkcs12", "image/png"],
    "macos": ["application/zip", "application/x-gzip", "", "image/heic",
              "video/avi", "application/x-7z-compressed", "application/x-pkcs12", "image/png"],
    "linux": ["application/zip", "application/gzip", "video/mp2t", "image/heif",
              "video/vnd.avi", "application/x-7z-compressed", "application/pkcs12", "image/png"],
}
# What stands before and after the copied HTML.
FRAMES = {
    "windows": ("<html>\r\n<body>\r\n<!--StartFragment-->", "<!--EndFragment-->\r\n</body>\r\n</html>"),
    "macos": ("<meta charset='utf-8'>", ""),
    "linux": ("", ""),
}
PAGE = """<!doctype html><input type=file multiple>
<div id=from contenteditable>one <b>two</b></div><div id=to contenteditable></div>
<script>addEventListener("paste", (e) => { window.html = e.clipboardData.getData("text/html"); });</script>"""


@pytest.fixture(params=list(TYPES))
def claimed(request, binary, server, tmp_path):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(tmp_path / "profile"), executable_path=binary, headless=True,
            args=harness.switches(harness.Launch(request.param, "42")))
        page = context.pages[0]
        page.goto(f"{server.origin}/frame.html")
        page.set_content(PAGE)
        yield request.param, page
        context.close()


def test_a_chosen_file_has_the_type_of_the_claimed_system(claimed, record, tmp_path):
    system, page = claimed
    if system == "windows" and sys.platform == "win32":
        pytest.skip("a Windows computer asks its own registry, as with Google Chrome")
    for name in FILES:
        (tmp_path / name).write_bytes(b"x")
    page.set_input_files("input", [tmp_path / name for name in FILES])
    record["types"] = page.evaluate("[...document.querySelector('input').files].map((f) => f.type)")
    assert record["types"] == TYPES[system]


@pytest.mark.skipif(sys.platform == "win32", reason="Chrome's headless clipboard keeps no frame, and on Windows there is none to replace")
def test_pasted_rich_text_has_the_frame_of_the_claimed_system(claimed, record):
    system, page = claimed
    page.evaluate("getSelection().selectAllChildren(document.getElementById('from'))")
    page.keyboard.press("ControlOrMeta+c")
    page.click("#to")
    page.keyboard.press("ControlOrMeta+v")
    page.wait_for_function("window.html !== undefined")
    record["html"], record["inserted"] = page.evaluate("[html, document.getElementById('to').innerHTML]")
    before, after = FRAMES[system]
    html = record["html"]
    assert html.startswith(before) and html.endswith(after)
    copied = html[len(before):len(html) - len(after)]
    assert copied.startswith("<") and not copied.startswith(("<html", "<meta", "<!--")) and "two" in copied
    # The frame is around the copied part: none of it reaches the text that the paste puts in.
    assert "two" in record["inserted"] and "Fragment" not in record["inserted"]


def test_a_private_folder_lists_names_as_on_the_claimed_system(claimed, record):
    """Windows takes a letter and a colon at the start of a path for a drive, so only in the top folder."""
    system, page = claimed
    record["top"], record["inner"] = page.evaluate("""async () => {
        const top = await navigator.storage.getDirectory(), inner = await top.getDirectoryHandle("inner", {create: true}), lists = [];
        for (const folder of [inner, top]) {
            const names = [];
            for (const name of ["a:b", "C:x", "D:", "ab:c", "a:b:c"]) await folder.getFileHandle(name, {create: true});
            for await (const name of folder.keys()) names.push(name);
            lists.unshift(names.sort());
        }
        return lists; }""")
    names = ["C:x", "D:", "a:b", "a:b:c", "ab:c"]
    assert record["inner"] == names
    assert record["top"] == (["ab:c", "b", "b:c", "inner", "x"] if system == "windows" else [*names, "inner"])
