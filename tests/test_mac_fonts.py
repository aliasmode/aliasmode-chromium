"""--aliasmode-mac-fonts: a macOS persona on Linux or Windows shows the fonts of a folder as a Mac does.

Set ALIASMODE_MAC_FONTS to a folder with the font files of macOS and their index mac-fonts.tsv. On a Mac the tests
check the browser itself. The numbers are those of Google Chrome on macOS 15.
"""

from __future__ import annotations

import os
import platform
import sys

import pytest

import harness

FOLDER = os.environ.get("ALIASMODE_MAC_FONTS")
MAC = sys.platform == "darwin"

# Two ways to name one font.
SAME = {
    "100px Helvetica-Bold": "bold 100px Helvetica",
    "100px Times-Roman": "100px Times",
    "100px Baskerville-Italic": "italic 100px Baskerville",
    "300 100px Helvetica": "100px Helvetica-Light",
    "900 100px Avenir": "100px 'Avenir Heavy'",
    "100px 'ヒラギノ角ゴ ProN'": "100px 'Hiragino Kaku Gothic ProN'",
    "100px '苹方-简'": "100px 'PingFang SC'",
    "100px 'কোহিনূর বাংলা'": "100px 'Kohinoor Bangla'",
    "100px 'ਮੁਕਤਾ ਮਾਹੀ'": "100px 'Mukta Mahee'",
    "100px 'نوٹو نستعلیق اردو'": "100px 'Noto Nastaliq Urdu'",
    "100px 'Apple SD 산돌고딕 Neo'": "100px 'Times New Roman'",
    "100px BlinkMacSystemFont": "100px system-ui",
    "100px 'No Such Font'": "100px Times",
    "100px serif": "100px Times",
    "100px sans-serif": "100px Helvetica",
    "100px monospace": "100px Menlo",
    "100px cursive": "100px 'Apple Chancery'",
    "100px fantasy": "100px Papyrus",
    "100px math": "100px 'STIX Two Math'",
    "100px '.SF NS'": "100px 'No Such Font'",
    "100px '-apple-system'": "100px 'No Such Font'",
}
# Families that a Mac has and does not list.
UNLISTED = ["Athelas", "Seravek", "Charter", "Marion", "Superclarendon", "Iowan Old Style"]
# The font that a Mac takes for a character that the named one lacks, or its width where that font answers to no name.
CHARACTERS = {
    "Arial": {"\u0e01": "Thonburi", "\uac00": "Apple SD Gothic Neo", "\u0905": "Kohinoor Devanagari", "\u1000": "Noto Sans Myanmar",
              "\u13a0": "Galvji", "\u1200": "Kefa", "\u2654": "Menlo", "\u2713": "Lucida Grande", "\u0e81": "Lao Sangam MN"},
    "Times New Roman": {"\u0e01": "Thonburi", "\uac00": "AppleMyungjo", "\u0905": "ITF Devanagari", "\u1000": "Noto Serif Myanmar",
                        "\u13a0": "Galvji", "\u1200": "Kefa", "\u2654": "Menlo", "\u2713": "Zapf Dingbats", "\u0e81": "Lao MN"},
    "Snell Roundhand": {"\u05d0": 64.05, "\uac00": "AppleMyungjo", "\u2654": "Apple Symbols", "\u2713": "Zapf Dingbats"},
    "Marker Felt": {"\u05d0": 64.05, "\u2654": "Menlo", "\u2713": "Zapf Dingbats"},
}
# The width of a character that the font lacks. The style of that font decides which font a Mac takes, and the style of
# the text, which face of it. Page is a font of the page, in one style.
STYLES = {
    "100 100px Helvetica": {"\u2095": 30.73}, "300 100px Helvetica": {"\u2095": 34.15}, "500 100px Helvetica": {"\u2095": 37.31},
    "bold 100px Helvetica": {"\u2095": 39.7, "\u061d": 74.87, "\u254c": 53.71}, "italic 100px Helvetica": {"\u2095": 35.94, "\u2680": 68.36},
    "300 italic 100px Helvetica": {"\u18b2": 73.2}, "bold italic 100px Helvetica": {"\u2706": 78.9, "\u04fa": 51.04},
    "900 100px Helvetica": {"\u2095": 43.46}, "italic 100px 'Courier New'": {"\u2706": 78.9},
    "bold 100px 'Snell Roundhand'": {"\u2604": 65.86}, "900 100px system-ui": {"\u0180": 61.1},
    "bold 100px Page": {"\u254c": 60.2}, "italic 100px Page": {"\u2680": 60.2},
    # Chinese letters beside the system font are smaller, and those of small text less so.
    "16px system-ui": {"\u4e2d": 15.88}, "bold 100px system-ui": {"\u4e2d": 94.36}, "100px 'Times New Roman'": {"\u4db6": 100.4},
    # The face of a hidden font for each weight.
    "100px system-ui": {"\u21d2": 85.97, "\u3297": 92.34}, "500 100px system-ui": {"\u21d2": 87.73}, "800 100px system-ui": {"\u01a7": 66.7},
}
if MAC and int(platform.mac_ver()[0].split(".")[0]) >= 26:  # It takes this letter from another font than macOS 15.
    STYLES["100px 'Times New Roman'"] = {"\u4db6": 92.34}
# The width of a text in the system font, which has its own shapes for small text, and the height of a line.
SYSTEM = {"12px": 128.39, "20px": 199.754, "italic 20px": 200.684, "600 20px": 210.682, "bold 20px": 216.15, "100px": 958.594, "900 100px": 1104.777}
LINES = {"100px Arial": 115, "100px Times": 115, "100px Helvetica": 115, "100px Courier": 115, "100px Menlo": 117,
         "100px 'PingFang SC'": 140, "100px system-ui": 118, "16px 'Myanmar Sangam MN'": 22}
# A line above and below its baseline, where one of the two ends in a half: only a CFF font rounds it up.
HALVES = {"15px 'PT Sans'": [13, 4], "20px AppleGothic": [18, 6], "100px Herculanum": [79, 21], "15px SignPainter": [11, 3]}
# 1000ex, 1000cap, 1000ch and 1000ic. Core Text has no tracking in the width of one glyph, two thirds of the ascent for a
# font without an "x", and no capitals in a font that says -1.
UNITS = {"italic 16px system-ui": [8421.875, 11273.438, 10078.125, 16000], "9px 'PingFang SC'": [4653.125, 7740, 5286.594, 9000],
         "16px 'Al Nile'": [8848, 11792, 7296, 16000], "16px 'Corsiva Hebrew'": [8000, 0, 6398.438, 16000]}
# How many pixels the ink of a letter fills. The font itself says how macOS moves its small letters to whole pixels.
INK = {"fill E 13px Menlo": 27.31, "fill E 16px Menlo": 44.16, "fill E 11px Helvetica": 23.49, "fill E 13px Helvetica": 33.20,
       "fill E 11px 'Hiragino Sans'": 23.00, "stroke o 32px 'Hiragino Sans'": 58.77}
READ = """([same, unlisted, characters, system, lines, halves, units, ink]) => {
  const text = document.createElement("canvas").getContext("2d");
  const wide = (font, letters) => { text.font = font; return text.measureText(letters).width; };
  const r = { same: {}, unlisted: {}, characters: {}, system: {}, lines: {}, halves: {}, hyphen: {}, units: {}, ink: {} };
  for (const [one, other] of Object.entries(same)) r.same[one] = [one, other].map((font) => wide(font, "Hamburgefonstiv 0123"));
  for (const name of unlisted) r.unlisted[name] = [name, "No Such Font"].map((family) => wide(`100px '${family}'`, "Hamburgefonstiv 0123"));
  for (const [base, letters] of Object.entries(characters)) for (const [letter, font] of Object.entries(letters))
    r.characters[`${base} ${letter}`] = [base, font].map((family) => family.length ? wide(`100px '${family}'`, letter) : family);
  for (const font of system) r.system[font] = wide(`${font} system-ui`, "Hamburgefonstiv 0123");
  for (const font of lines) {
    const line = document.createElement("p");
    line.style.cssText = `position:absolute;margin:0;font:${font}`;
    line.textContent = "x";
    document.body.append(line);
    r.lines[font] = line.getBoundingClientRect().height;
    line.remove();
  }
  for (const font of halves) {
    text.font = font;
    const box = text.measureText("x");
    r.halves[font] = [box.fontBoundingBoxAscent, box.fontBoundingBoxDescent];
  }
  for (const font of units) {
    const box = document.body.appendChild(document.createElement("div"));
    box.style.font = font;
    box.innerHTML = ["1000ex", "1000cap", "1000ch", "1000ic"].map((width) => `<p style="position:absolute;width:${width}"></p>`).join("");
    r.units[font] = [...box.children].map((part) => part.getBoundingClientRect().width);
    box.remove();
  }
  for (const drawing of ink) {
    const [how, letter, ...font] = drawing.split(" ");
    const picture = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
    picture.font = font.join(" ");
    picture[`${how}Text`](letter, 10, 30);
    r.ink[drawing] = picture.getImageData(0, 0, 40, 40).data.reduce((sum, value, i) => sum + (i % 4 === 3 ? value : 0), 0) / 255;
  }
  // Arial has no hyphen but the minus of the keyboard.
  for (const letter of ["\\u2010", "\\u2011"]) r.hyphen[letter.codePointAt().toString(16)] = [letter, "-"].map((l) => wide("100px Arial", l));
  return r;
}"""
READ_STYLES = """async (styles) => {
  document.fonts.add(await new FontFace("Page", "url(thousand.ttf)").load());
  const text = document.createElement("canvas").getContext("2d");
  return Object.fromEntries(Object.entries(styles).map(([font, letters]) => {
    text.font = font;
    return [font, Object.fromEntries(Object.keys(letters).map((letter) => [letter, text.measureText(letter).width]))];
  }));
}"""
# One em of each size: an ideograph that Hiragino has, one that PingFang has as well, and the second one again after 600
# other characters. PingFang is a little wider. Beside the system font a Mac remembers no font.
REMEMBER = """() => {
  const text = document.createElement("canvas").getContext("2d");
  const wide = (size, letter, font = "Helvetica") => { text.font = `${size}px ${font}`; return text.measureText(letter).width / size; };
  const alone = wide(61, "\\u4e00"), after = [wide(63, "\\u3006"), wide(63, "\\u4e00")];
  wide(65, "\\u3006");
  for (let i = 0; i < 600; i++) wide(65, String.fromCharCode(0xa000 + i));
  return { alone, after, later: wide(65, "\\u4e00"), system: ["\\u3038", "\\u59c9"].map((letter) => wide(67, letter, "system-ui")) };
}"""
LOCAL = """async (names) => {
  const found = [];
  for (const name of names) await new FontFace("f", `local("${name}")`).load().then(() => found.push(name), () => {});
  return found;
}"""


@pytest.fixture
def page(binary, server, tmp_path):
    from playwright.sync_api import sync_playwright

    if not (MAC or FOLDER):
        pytest.skip("set ALIASMODE_MAC_FONTS to a folder with the fonts of macOS and their index")
    # The numbers are of a screen with one pixel per CSS pixel.
    args = [*harness.switches(harness.Launch("macos", "42")), "--force-device-scale-factor=1", "--fingerprint-noise=2,fonts=0,text=0"]
    if FOLDER and not MAC:
        args.append(f"--aliasmode-mac-fonts={FOLDER}")
    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(str(tmp_path), executable_path=binary, headless=True, args=args)
        page = context.pages[0]
        page.goto(f"{server.origin}/frame.html")
        yield page
        context.close()


def test_a_font_answers_as_on_a_mac(page, record):
    record.update(page.evaluate(READ, [SAME, UNLISTED, CHARACTERS, list(SYSTEM), list(LINES), list(HALVES), list(UNITS), list(INK)]))
    for one, (width, other) in record["same"].items():
        assert width == pytest.approx(other, abs=0.01), f"{one} is not {SAME[one]}"
    for name, (width, other) in record["unlisted"].items():
        assert width != pytest.approx(other, abs=0.01), f"{name} does not answer"
    for asked, (width, other) in record["characters"].items():
        base, letter = asked[:-2], asked[-1]
        assert width == pytest.approx(other, abs=0.01), f"U+{ord(letter):04X} beside {base} is not from {CHARACTERS[base][letter]}"
    for hyphen, (width, minus) in record["hyphen"].items():
        assert width == pytest.approx(minus, abs=0.01), f"U+{hyphen.upper()} is from another font"
    assert record["system"] == pytest.approx(SYSTEM, abs=0.01)
    assert record["lines"] == pytest.approx(LINES, abs=0.01)
    assert record["halves"] == HALVES
    assert record["ink"] == pytest.approx(INK, rel=0.01)
    for font, widths in UNITS.items():
        # The PingFang of a Mac is a variable font, whose letters are parts of a unit wide. The one in the folder has whole units.
        assert record["units"][font] == pytest.approx(widths, abs=4), font


def test_the_style_of_a_font_decides_which_font_has_a_character(page, record):
    record.update(page.evaluate(READ_STYLES, STYLES))
    wrong = {f"{font} U+{ord(letter):04X}": (record[font][letter], width) for font, letters in STYLES.items() for letter, width in letters.items()
             if record[font][letter] != pytest.approx(width, abs=0.02)}
    assert not wrong


# macOS lists the fonts beside its system font once, for the first text that needs one. Only the upright system font has
# U+0191 and U+A730.
@pytest.mark.parametrize("first, widths", [("100px system-ui", [100, 100]), ("italic 100px system-ui", [61.1, 40.09])], ids=["upright", "slanted"])
def test_the_first_text_decides_which_fonts_slanted_system_text_gets(page, record, first, widths):
    record["widths"] = page.evaluate("""(first) => {
      const text = document.createElement("canvas").getContext("2d");
      const width = (font, letter) => { text.font = font; return text.measureText(letter).width; };
      width(first, "\u16a0");
      return ["\u0191", "\ua730"].map((letter) => width("italic 100px system-ui", letter));
    }""", first)
    assert record["widths"] == pytest.approx(widths, abs=0.05)


def test_a_mac_remembers_one_font_for_all_ideographs(page, record):
    record.update(page.evaluate(REMEMBER))
    assert record == {"alone": pytest.approx(1.004, abs=1e-4), "after": pytest.approx([1, 1], abs=1e-4), "later": pytest.approx(1.004, abs=1e-4),
                      "system": pytest.approx([0.9234, 0.9436], abs=1e-4)}


def test_chinese_beside_the_system_font_is_as_small_in_vertical_text(page, record):
    record["heights"] = page.evaluate("""() => ["14px", "100px"].map((size) => {
      const text = document.body.appendChild(document.createElement("span"));
      text.style.cssText = `font: ${size} system-ui; writing-mode: vertical-rl; display: inline-block`;
      text.textContent = "\u4e2d";
      const { height } = text.getBoundingClientRect();
      text.remove();
      return height;
    })""")
    assert record["heights"] == pytest.approx([13.63, 94], abs=0.01)


def test_chinese_beside_the_system_font_has_the_width_of_a_mac_to_its_last_digit(page, record):
    record["width"] = page.evaluate("""() => {
      const text = document.createElement("canvas").getContext("2d");
      text.font = "9.75px system-ui";
      return text.measureText("\u4e2d\u6587\u5b57").width;
    }""")
    assert record["width"] == 29.079254150390625


def test_a_font_is_local_under_its_full_names(page, record):
    names = ["Helvetica Bold", "Helvetica-Bold", "Avenir Black Oblique", "Seravek-Light", "Helvetica Fat"]
    record["found"] = page.evaluate(LOCAL, names)
    assert record["found"] == names[:-1]
