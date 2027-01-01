"""--aliasmode-windows-fonts: a Windows persona on Linux or macOS shows the fonts of a folder as Windows does.

Set ALIASMODE_WINDOWS_FONTS to a folder with the font files of Windows 11. On Windows the tests check Chrome itself.
"""

from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

import pytest

import harness
from test_claimed_system import ARROW, BARS

FOLDER = os.environ.get("ALIASMODE_WINDOWS_FONTS")
WINDOWS = sys.platform == "win32"

# Two ways to name one font.
SAME = {
    "300 100px 'Segoe UI'": "100px 'Segoe UI Light'",
    "100px 'Segoe UI Semilight'": "100px 'Times New Roman'",  # Chrome takes no such word off a name
    "600 100px 'Segoe UI'": "100px 'Segoe UI Semibold'",
    "900 100px 'Segoe UI'": "100px 'Segoe UI Black'",
    "100px '微软雅黑'": "100px 'Microsoft YaHei'",
    "100px 'ＭＳ ゴシック'": "100px 'MS Gothic'",
    "100px 'Segoe UI Variable'": "100px 'Times New Roman'",  # Windows shows its instances only
    "100px 'Sitka'": "100px 'Times New Roman'",
    "100px fantasy": "100px Impact",
    "100px math": "100px 'Cambria Math'",
}
# The font that Windows takes for a character that the named one lacks.
CHARACTERS = {
    "\u0e01": "Tahoma", "\uac00": "Malgun Gothic", "\u0915": "Nirmala UI", "\u1000": "Myanmar Text",
    "\u13a0": "Gadugi", "\u1200": "Ebrima", "\ua000": "Microsoft Yi Baiti", "\u2654": "Segoe UI Symbol",
    # Letters that the fonts of a Windows Server lack.
    **({} if WINDOWS else {"\U0001df00": "Calibri", "\U0002f840": "MingLiU-ExtB", "\U0001bca0": "Sans Serif Collection"}),
}
# 1000ex, 1000cap, 1000ch, 1000ic and 100lh: numbers in steps of 1/64 px, in whole pixels for a font with small bitmaps,
# without a descent, and between the masters of a variable font, which only Windows 11 has.
UNITS = {
    "italic 13.3333px Arial": [6911.359, 9540.531, 7413.5, 13333.297, 1500],
    "9px 'MS Gothic'": [4007.813, 6011.719, 5000, 10000, 900],
    "15px 'MS PGothic'": [6972.656, 10019.531, 8000, 15000, 1500],
    "16px Marlett": [8000, 11195.313, 16000, 16000, 1600],
    **({} if WINDOWS else {"italic 9px 'Sitka Banner'": [3888, 5512, 4564, 9000, 1100]}),
}
# The whole pixels of single letters where a font has small bitmaps.
LETTERS = {
    "13px 'MS Gothic'": {"0": 7, "水": 14}, "15px 'MS PGothic'": {" ": 5, "0": 8, "H": 10},
    "100px Helvetica": {"\U00013000": 75},  # a box: with this name, Chrome finds no more fonts than it knows itself
    "13px 'MS PGothic'": {"ｱ": 7, "Ａ": 9}, "13px 'Cambria Math'": {"Q": 9}, "bold 17.5px SimSun": {" ": 10, "水": 18},
    "300 100px 'Times New Roman'": {"\u115a": 100},  # not in the light Malgun Gothic: from the regular one
    # Segoe UI Black lacks a Georgian capital, and all italics lack a tone sign: from the bold Segoe UI, and a box.
    **({} if WINDOWS else {"800 2048px Arial": {"\u1c90": 1364}, "italic 2048px Arial": {"\ua708": 1536}}),
}
READ = """([same, characters, units, letters]) => {
  const text = document.createElement("canvas").getContext("2d");
  const wide = (font, letters) => { text.font = font; return text.measureText(letters).width; };
  const r = { same: {}, characters: {}, units: {}, letters: {} };
  for (const [one, other] of Object.entries(same)) r.same[one] = [wide(one, "Hamburgefonstiv 0123"), wide(other, "Hamburgefonstiv 0123")];
  for (const [letter, font] of Object.entries(characters)) r.characters[letter] = [wide("100px 'Times New Roman'", letter), wide(`100px '${font}'`, letter)];
  for (const [font, widths] of Object.entries(letters)) r.letters[font] = Object.fromEntries(Object.keys(widths).map((letter) => [letter, wide(font, letter)]));
  for (const font of units) {
    const box = document.body.appendChild(document.createElement("div"));
    box.style.font = font;
    box.innerHTML = ["1000ex", "1000cap", "1000ch", "1000ic", "100lh"].map((width) => `<p style="position:absolute;width:${width}"></p>`).join("");
    r.units[font] = [...box.children].map((part) => part.getBoundingClientRect().width);
    box.remove();
  }
  // The bold that Windows makes itself is a fiftieth of an em wider.
  r.bold = ["", "bold "].map((style) => wide(`${style}1000px 'MS Gothic'`, "x"));
  // Its slant makes the box of the font wider, from which a text field has its width.
  r.fields = ["100px SimSun", "italic 100px SimSun", "italic 100px 'Cambria Math'"].map((font) => {
    const field = document.body.appendChild(document.createElement("input"));
    Object.assign(field.style, { font, padding: 0, border: 0 });
    field.size = 1;
    const { width } = field.getBoundingClientRect();
    field.remove();
    return width;
  });
  r.number = ["zh-TW", "en"].map((lang) => {
    const span = document.body.appendChild(document.createElement("span"));
    Object.assign(span, { lang, textContent: "\u3248" }).style.font = "100px 'Times New Roman'";
    const { width } = span.getBoundingClientRect();
    span.remove();
    return width;
  });
  return r;
}"""
LOCAL = """async (names) => {
  const found = [];
  for (const name of names) await new FontFace("f", `local("${name}")`).load().then(() => found.push(name), () => {});
  return found;
}"""

# The sums of the pixels of five emoji by their font, in stock Chrome 160 on Windows 11 with release 1.70 of its emoji font.
EMOJI_FONT = "451df9bb5546055a"
STOCK_EMOJI = {"12px": "99408e42", "17.5px": "b01ef7ac", "italic 30px": "db8030c7", "40px": "15932812"}
EMOJI = """() => {
  const o = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  return Object.fromEntries(["12px", "17.5px", "italic 30px", "40px"].map((font) => {
    o.clearRect(0, 0, 300, 150);
    o.font = `${font} 'Segoe UI Emoji'`;
    o.fillText("\\u{1F600}\\u{1F970}\\u2764\\u231A\\u263A", 5.25, 100);
    const pixels = o.getImageData(0, 0, 300, 150).data;
    return [font, pixels.reduce((h, value) => Math.imul(h ^ value, 16777619) >>> 0, 2166136261).toString(16)];
  }));
}"""


@pytest.fixture
def page(binary, server, tmp_path):
    from playwright.sync_api import sync_playwright

    if not (WINDOWS or FOLDER):
        pytest.skip("set ALIASMODE_WINDOWS_FONTS to a folder with the fonts of Windows 11")
    args = [*harness.switches(harness.Launch("windows", "42")), "--fingerprint-noise=2,fonts=0,text=0,emoji=0"]
    args.append("--force-device-scale-factor=1")  # as measured, also on a small screen
    if FOLDER and not WINDOWS:
        args.append(f"--aliasmode-windows-fonts={FOLDER}")
    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(str(tmp_path), executable_path=binary, headless=True, args=args)
        page = context.pages[0]
        page.goto(f"{server.origin}/frame.html")
        yield page
        context.close()


def test_a_font_answers_as_on_windows(page, record):
    record.update(page.evaluate(READ, [SAME, CHARACTERS, list(UNITS), LETTERS]))
    for one, (width, other) in record["same"].items():
        assert width == pytest.approx(other, abs=0.01), f"{one} is not {SAME[one]}"
    for letter, (width, other) in record["characters"].items():
        assert width == pytest.approx(other, abs=0.01), f"U+{ord(letter):04X} is not from {CHARACTERS[letter]}"
    assert record["bold"] == pytest.approx([500, 519.53], abs=0.01)
    assert record["fields"] == [101, 135, 624]
    if not WINDOWS:  # a circled number: in Chinese and Japanese from Yu Gothic UI, which a Windows Server lacks, else from Segoe UI Symbol
        assert record["number"] == pytest.approx([100, 86.14], abs=0.01)
    assert record["letters"] == LETTERS
    for font, widths in UNITS.items():
        assert record["units"][font] == pytest.approx(widths, abs=0.02), font


def test_the_arrows_of_a_scroll_bar_are_letters_of_windows(page, record):
    if not (Path(FOLDER or "C:/Windows/Fonts") / "SegoeIcons.ttf").exists():
        pytest.skip("only Windows 11 has the font Segoe Fluent Icons")
    record["bars"] = page.evaluate(BARS, [None, 0])
    assert ARROW(record["bars"]) == 7


def test_an_emoji_has_the_pixels_of_windows(page, record):
    emoji = Path("C:/Windows/Fonts" if WINDOWS else FOLDER) / "seguiemj.ttf"
    if not emoji.exists() or not hashlib.sha256(emoji.read_bytes()).hexdigest().startswith(EMOJI_FONT):
        pytest.skip("another release of Segoe UI Emoji")
    record["emoji"] = page.evaluate(EMOJI)
    assert record["emoji"] == STOCK_EMOJI


def test_a_font_is_local_under_its_full_names(page, record):
    names = ["Segoe UI Bold", "SegoeUI-Bold", "Arial Bold Italic", "Arial-BoldItalicMT", "Segoe UI Fat"]
    record["found"] = page.evaluate(LOCAL, names)
    assert record["found"] == names[:-1]
