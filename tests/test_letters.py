"""Letters and emoji are those that the font library of the claimed system gives (0235, 0240, 0271 to 0274, 0284, 0285, 0308, 0309)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

import harness

LINUX = sys.platform.startswith("linux")
# The contrast and gamma around which a Windows profile draws text on other systems: Chrome's own switches on Windows.
WINDOWS_CURVE = ["--text-contrast=0.5", "--text-gamma=1.8"]
FONTS = Path(__file__).resolve().parent / "fonts"

# Stock Chrome 159: width, left, right, ascent and descent of a g b j x y 0 1 & \u00c5 by size, in pixels.
STOCK = {
    "windows": {
        "13": "7.96631,0,8,7,0;8.25195,0,8,7,3;8.25195,0,8,11,0;3.61182,1,3,10,3;7.69336,0,8,7,0;"
              "7.69336,0,8,7,3;8.271,0,8,9,0;8.271,-1,8,9,0;10.13721,0,10,9,0;8.89307,1,10,12,0",
        "19": "11.64307,0,11,10,0;12.06055,0,11,10,4;12.06055,-1,12,14,0;5.27881,1,4,14,4;11.24414,0,11,10,0;"
              "11.24414,0,11,10,4;12.08838,0,12,14,0;12.08838,-1,11,14,0;14.81592,0,15,14,0;12.99756,1,14,18,0",
        "26": "15.93262,-1,14,14,0;16.50391,-1,15,14,5;16.50391,-2,16,20,0;7.22363,1,6,20,5;15.38672,0,15,14,0;"
              "15.38672,0,15,14,5;16.54199,-1,16,19,0;16.54199,-2,15,19,0;20.27441,-1,20,19,0;17.78613,1,18,24,0",
        "32": "19.60938,-1,17,18,0;20.3125,-1,18,18,7;20.3125,-2,19,24,0;8.89063,1,7,24,7;18.9375,0,19,18,0;"
              "18.9375,0,19,18,7;20.35938,-1,19,23,0;20.35938,-3,18,23,0;24.95313,-1,25,23,0;21.89063,1,22,30,0",
    },
    "macos": {
        "13": "7.96631,-0.78076,6.78564,7.28076,0.18408;8.25195,-0.71729,7.07129,7.28076,2.7041;8.25195,-1.18066,7.54102,9.87695,0.18408;3.61182,0.23486,2.39307,9.87695,2.7041;7.69336,-0.37451,7.26807,7.10938,0;"
              "7.69336,-0.38721,7.30615,7.10938,2.7041;8.271,-0.85693,7.40771,9.64844,0.18408;8.271,-1.42822,7.07129,9.47705,0;10.13721,-0.81885,9.7373,9.64844,0.18408;8.89307,-0.10156,8.78516,12.06689,0",
        "19": "11.64307,-1.14111,9.91748,10.64111,0.26904;12.06055,-1.04834,10.33496,10.64111,3.95215;12.06055,-1.72559,11.02148,14.43555,0.26904;5.27881,0.34326,3.49756,14.43555,3.95215;11.24414,-0.54736,10.62256,10.39063,0;"
              "11.24414,-0.56592,10.67822,10.39063,3.95215;12.08838,-1.25244,10.82666,14.10156,0.26904;12.08838,-2.0874,10.33496,13.85107,0;14.81592,-1.19678,14.23145,14.10156,0.26904;12.99756,-0.14844,12.83984,17.63623,0",
        "26": "15.93262,-1.56152,13.57129,14.56152,0.36816;16.50391,-1.43457,14.14258,14.56152,5.4082;16.50391,-2.36133,15.08203,19.75391,0.36816;7.22363,0.46973,4.78613,19.75391,5.4082;15.38672,-0.74902,14.53613,14.21875,0;"
              "15.38672,-0.77441,14.6123,14.21875,5.4082;16.54199,-1.71387,14.81543,19.29688,0.36816;16.54199,-2.85645,14.14258,18.9541,0;20.27441,-1.6377,19.47461,19.29688,0.36816;17.78613,-0.20313,17.57031,24.13379,0",
        "32": "19.60938,-1.92188,16.70313,17.92188,0.45313;20.3125,-1.76563,17.40625,17.92188,6.65625;20.3125,-2.90625,18.5625,24.3125,0.45313;8.89063,0.57813,5.89063,24.3125,6.65625;18.9375,-0.92188,17.89063,17.5,0;"
              "18.9375,-0.95313,17.98438,17.5,6.65625;20.35938,-2.10938,18.23438,23.75,0.45313;20.35938,-3.51563,17.40625,23.32813,0;24.95313,-2.01563,23.96875,23.75,0.45313;21.89063,-0.25,21.625,29.70313,0",
    },
}

# Stock Chrome 159 on macOS 15: width, left, right, ascent and descent of an emoji by size, and those of its font's line.
STOCK_EMOJI = {
    "12": [15, 1, 16, 13, 4, 15, 5], "16": [20, 1, 21, 17, 5, 20, 6], "17": [21, 1, 22, 18, 5, 21, 6],
    "20": [22, 1, 23, 20, 5, 22, 7], "23.5": [24, 1, 25, 22, 5, 24, 7], "24": [24, 1, 26, 23, 4, 24, 8],
    "26": [26, 1, 28, 24, 5, 26, 8], "31.5": [32, 1, 33, 29, 5, 32, 10], "48.5": [49, 1, 50, 44, 8, 49, 15],
    "100.25": [100, 1, 102, 89, 14, 100, 31], "300": [300, 4.6875, 309.375, 271.875, 42.1875, 300, 94],
}
# The first and the last pixel of its picture drawn at 10.25, 56, and the sum of its pixels: a Mac makes the pictures of
# Apple's font smaller so. At 10.5 it stands one pixel further to the right.
STOCK_PICTURES = {
    "12": [10, 44, 24, 58, "790a6cbd"], "16": [10, 40, 29, 59, "5d4d152e"], "17": [10, 39, 30, 59, "fce2f11e"],
    "20": [10, 37, 31, 58, "ee1a7c6d"], "24": [10, 35, 33, 58, "a0aadbcb"], "26": [10, 33, 35, 58, "c76f68c4"],
    "31.5": [10, 28, 41, 59, "239eab2d"], "40": [10, 21, 49, 60, "deb81bde"],
}
# The first and the last pixel of a digit of that font, which has no picture, and how many pixels its ink fills.
STOCK_DIGITS = {
    "12": [12, 49, 19, 59, 36.25], "16": [13, 47, 22, 60, 64.44], "17": [13, 46, 23, 60, 72.75],
    "20": [14, 43, 25, 59, 100.69], "24": [15, 40, 28, 59, 144.99], "26": [15, 38, 30, 59, 170.16],
    "31.5": [17, 35, 34, 60, 249.77], "40": [19, 29, 40, 61, 402.75],
}
# Stock Chrome 160 on macOS 15 with the web font "Pictures": width, left, right, ascent and descent of the picture and of the
# digit, and the sum of the digit's pixels.
STOCK_OWN_PICTURES = {
    "9": [[9, 1, 10, 10, 1], [9, -1, 8, 9, 2], "42a51a18"], "12": [[12, 1, 13, 13, 1], [12, -1, 11, 11, 2], "a1c8799c"],
    "17": [[17, 1, 18, 18, 1], [17, -2, 15, 15, 2], "7ec22b58"], "26": [[26, 1, 27, 27, 1], [26, -4, 22, 22, 2], "e05c234a"],
    "40": [[40, 1, 41, 41, 1], [40, -8, 32, 33, 2], "8636f6c7"],
}
# Stock Chrome 160 on Windows with WINDOWS_CURVE: width, left, right, ascent and descent of a word by its font, and the
# sum of its pixels.
STOCK_WORDS = {
    "8px": [44.844, 0, 45.371, 8, 2, "cd29225d"],
    "9.3px": [52.131, 0, 52.769, 9, 2, "8c45d0a5"],
    "13.3333px": [74.721, 0, 75.602, 12, 3, "fb00d045"],
    "17px": [95.293, -1, 95.664, 16, 4, "c535afd0"],
    "24px": [134.531, -1, 135.113, 23, 5, "7aa10cb6"],
    "italic 8px": [44.844, 0, 45.371, 8, 2, "e1840592"],
    "italic 13px": [72.871, 0, 73.978, 12, 3, "c88d15c1"],
    "italic 21.7px": [121.639, -1, 122.794, 21, 5, "71febf4b"],
    "bold 9px": [50.449, 1, 52.292, 9, 3, "a7a7e8ac"],
    "bold 16px": [89.688, 0, 91.742, 16, 4, "4087c6be"],
    "bold italic 11px": [61.66, 1, 63.135, 11, 3, "22a8b9"],
}
# The same Chrome: the sums of the pixels of letters that are layers of flat colours ("A" and "B"), and of a letter whose curve
# points lie on its corners ("C"), by size.
STOCK_LAYERS = {
    "12px AB": "c7dfa9d8",
    "24px AB": "fda4cc53",
    "24px AB turned": "5116c5e4",
    "24px C": "9558098",
    "33px C outlined": "8b007175",
    "300px BC": "6d668d15",
}
# The system draws the layers itself: stock Chrome on Windows Server 2022, with its older DirectWrite.
SERVER_2022_LAYERS = {"12px AB": "71f27966", "24px AB": "44e7d998"}
# Stock Chrome 160 on each system: the height of a line, the height and the place of its word, for a font of 100 px with a
# height that no `long` of 32 bits, or of 64 bits, can hold.
STOCK_HUGE = {
    "windows": [[0, -33554382, 0], [100, 50, 25], [100, 50, 25], [0, 0, 0]],
    "macos": [[51, -33554382, 16777216], [51, -33554382, 16777216], [0, 49, -16777215], [33554430, -2, 16777215]],
    "linux": [[51, -33554382, 16777216], [51, -33554382, 16777216], [0, 50, -16777216], [0, 0, -16777216]],
}
# Stock Chrome 160 on macOS 15: how many pixels the ink of that word fills, by its font: filled, thin, thin on a canvas
# that is not opaque, and outlined.
STOCK_INK = {
    "13px": [252.45, 252.45, 223.27, 295.33],
    "13.3333px": [267.05, 267.05, 236.14, 293.50],
    "16px": [384.87, 384.87, 338.88, 328.58],
    "24px": [871.54, 871.54, 760.77, 485.71],
    "40px": [2445.74, 2445.74, 2123.57, 800.71],
    "italic 24px": [878.25, 878.25, 760.96, 488.69],
    "bold 24px": [958.55, 958.55, 1127.82, 1159.73],
}
# The same for nine letters of cubic curves whose parts run the wrong way: a Mac turns them, up to 1024 steps.
STOCK_TURNED = [70.50, 85.89, 106.34, 67.19, 144.50, 48.85, 81.76, 98.51, 96.32]
# And how high two bars are that a font calls "o" and "X", at 7 to 18 px. In "Capitals" the "o" is higher than the "X", as
# in fonts of capitals; at 650 it is lower, and the "X" ends between two whole units. In "Thousand", of 1000 units, the last
# digit of the height decides at 9 and 17 px.
STOCK_HEIGHTS = {
    "Bars, thin": [3, 4.55, 4, 5.2, 4, 6, 5, 7, 5, 7, 6, 7.8, 6, 9, 7, 10, 7, 10, 7, 10, 8, 12, 8, 12],
    "Bars, filled": [3.01, 4.59, 4, 5.26, 4.01, 6, 5, 7, 5, 7.01, 6, 7.95, 6, 8.56, 7.01, 10, 7, 10, 7, 10.02, 8, 11.22, 8.02, 11.91],
    "Capitals, thin": [4.3, 4.23, 5, 4.92, 6, 5.91, 6.14, 6.04, 7, 6.89, 7.37, 7.25, 8, 7.87, 9, 8.86, 9.21, 9.07, 10, 9.84, 11, 10.82, 11, 10.83],
    "Capitals, filled": [4.35, 4.29, 5, 4.95, 5.6, 5.91, 6.23, 6.14, 6.89, 6.89, 7.47, 7.36, 8.12, 7.87, 8.74, 8.85, 9.36, 9.22, 10.01, 9.84, 10.6, 10.82, 11.24, 11.07],
    "Thousand, thin": [4.41, 4.34, 5.04, 4.96, 5.67, 5.91, 6.3, 6.2, 7, 6.89, 8, 7.87, 8.19, 8.06, 9, 8.86, 10, 9.84, 10.08, 9.92, 11, 10.83, 11.34, 11.16],
    "Thousand, filled": [4.45, 4.38, 5.12, 5.04, 5.75, 5.91, 6.38, 6.29, 7.05, 6.89, 7.67, 7.87, 8.31, 8.18, 9, 8.85, 9.59, 9.84, 10.24, 10.09, 10.91, 10.82, 11.51, 11.33],
    "650 Capitals, thin": [4, 4.23, 4, 4.84, 5, 5.44, 5, 6, 6, 7, 7, 8, 7, 7.85, 8, 8.45, 8, 9.06, 9, 9.67, 9, 10.27, 10, 10.87],
    "650 Capitals, filled": [3.95, 4.28, 4.03, 4.95, 5, 5.5, 5.04, 6.14, 6, 6.87, 7, 7.64, 7, 8, 7.89, 8.58, 8, 9.21, 8.89, 9.84, 9, 10.43, 9.91, 11.07],
}
# The width of an "X" that has 600 units of 1024 at 400, and five more at 900, at 550 and 100 px: Core Text keeps the
# fraction of the way.
STOCK_BETWEEN = 58.74021911621094

# DirectWrite on Windows: the width and the ink of a box of 16 by 20 units, and of two steps, 23 and 11 units high. They
# move by 1.5 units on each side, and by 3 and 1.5 units.
STOCK_VARIED = [[26, 314.98], [24, 219.23]]


def _read(server, binary: str, system: str, page: str = "letters.html", more: tuple[str, ...] = ()):
    args = [*harness.switches(harness.Launch(system, "42")), "--fingerprint-noise=2,fonts=0,text=0,emoji=0", *more]
    if sys.platform == "win32":
        args += WINDOWS_CURVE
    return harness.read_page(server, binary, page, args)


@pytest.fixture
def full_hinting(tmp_path, monkeypatch):
    """A desktop that wants letters on whole pixels, as many Linux servers do."""
    if not LINUX:
        return
    settings = tmp_path / "fonts.conf"
    settings.write_text("""<?xml version="1.0"?><!DOCTYPE fontconfig SYSTEM "fonts.dtd"><fontconfig>
<include ignore_missing="yes">/etc/fonts/fonts.conf</include>
<match target="font"><edit name="hinting" mode="assign"><bool>true</bool></edit>
<edit name="hintstyle" mode="assign"><const>hintfull</const></edit><edit name="rgba" mode="assign"><const>none</const></edit></match>
<match target="pattern"><edit name="hinting" mode="assign"><bool>true</bool></edit>
<edit name="hintstyle" mode="assign"><const>hintfull</const></edit><edit name="rgba" mode="assign"><const>none</const></edit></match>
</fontconfig>""")
    monkeypatch.setenv("FONTCONFIG_FILE", str(settings))


@pytest.mark.parametrize("system", ["windows", "macos"])
def test_a_letter_is_as_large_as_in_stock(server, binary, record, full_hinting, system):
    record.update(_read(server, binary, system))
    for size, letters in STOCK[system].items():
        for letter, box, stock in zip("agbjxy01&\u00c5", record["boxes"][size], letters.split(";"), strict=True):
            assert box == pytest.approx([float(value) for value in stock.split(",")], abs=0.002), f"{letter} at {size}"


def test_a_word_has_the_pixels_of_windows(server, binary, record, full_hinting):
    record.update(_read(server, binary, "windows"))
    for font, (*box, pixels) in STOCK_WORDS.items():
        assert record["words"][font][:5] == pytest.approx(box, abs=0.002), font
        assert record["words"][font][5] == pixels, font


def test_layers_and_paths_of_letters_have_the_pixels_of_windows(server, binary, record, full_hinting):
    record.update(_read(server, binary, "windows"))
    older = sys.platform == "win32" and sys.getwindowsversion().build < 22000
    assert record["layers"] == STOCK_LAYERS | (SERVER_2022_LAYERS if older else {})


@pytest.mark.parametrize("system", ["windows", "macos", "linux"])
def test_a_huge_height_is_rounded_as_on_the_claimed_system(server, binary, record, system):
    record.update(_read(server, binary, system, more=("--force-device-scale-factor=1", "--fingerprint-pixel-ratio=1")))
    assert list(record["huge"].values()) == STOCK_HUGE[system]


def test_a_weight_between_two_designs_has_the_whole_units_of_windows(server, binary, record, full_hinting):
    record.update(_read(server, binary, "windows"))
    for letter, stock in zip(record["varied"], STOCK_VARIED, strict=True):
        assert letter == pytest.approx(stock, rel=0.005)


def test_a_weight_between_two_designs_has_the_width_of_a_mac(server, binary, record, full_hinting):
    record.update(_read(server, binary, "macos"))
    assert record["between"] == pytest.approx(STOCK_BETWEEN, abs=1e-5)


def test_a_word_has_the_ink_of_a_mac(server, binary, record, full_hinting):
    record.update(_read(server, binary, "macos"))
    for font, stock in STOCK_INK.items():
        assert record["ink"][font] == pytest.approx(stock, rel=0.005), font


def test_the_parts_of_a_letter_are_as_thick_as_on_a_mac(server, binary, record):
    record.update(_read(server, binary, "macos"))
    assert record["turned"] == pytest.approx(STOCK_TURNED, abs=0.02)


def test_small_letters_have_the_heights_of_a_mac(server, binary, record, full_hinting):
    record.update(_read(server, binary, "macos"))
    for how, stock in STOCK_HEIGHTS.items():
        assert [height for pair in record["heights"][how] for height in pair] == pytest.approx(stock, abs=0.02), how


@pytest.mark.parametrize("system", ["windows", "macos"])
def test_letters_of_unusual_web_fonts_are_drawn(server, binary, record, system):
    record.update(_read(server, binary, system, "limits.html"))
    for how, (upright, turned, sideways) in record["postscript"].items():
        # Two bars of 16 px across, 26 and 18 px high, a little larger on a Mac.
        assert upright == pytest.approx(16 * 26 + 16 * 18, rel=0.06), how
        assert [turned, sideways] == pytest.approx([upright, upright], rel=0.05), how
    # A box of 8 by 11 px in the last letter of a broken font.
    assert record["limits"] == pytest.approx({"auto": 88, "geometricPrecision": 88}, rel=0.08)


@pytest.mark.skipif(not LINUX, reason="the text settings of a Linux desktop")
def test_a_linux_profile_follows_its_desktop(server, binary, record, full_hinting):
    record.update(_read(server, binary, "linux"))
    assert all(letter[0] == round(letter[0]) for letters in record["boxes"].values() for letter in letters)


@pytest.mark.parametrize("system", ["windows", "macos"])
def test_only_windows_colours_text_on_an_opaque_canvas(server, binary, record, system):
    record.update(_read(server, binary, system))
    assert record["coloured"]["clear"] == 0
    assert (record["coloured"]["opaque"] > 0) == (system == "windows")


@pytest.mark.skipif(not LINUX, reason="the emoji font of a macOS profile")
def test_an_emoji_is_as_large_as_on_a_mac(server, binary, record, tmp_path, monkeypatch):
    settings = tmp_path / "fonts.conf"
    settings.write_text(f"""<?xml version="1.0"?><!DOCTYPE fontconfig SYSTEM "fonts.dtd"><fontconfig>
<include ignore_missing="yes">/etc/fonts/fonts.conf</include><dir>{FONTS}</dir></fontconfig>""")
    monkeypatch.setenv("FONTCONFIG_FILE", str(settings))
    record.update(_read(server, binary, "macos"))
    assert record["emoji"] == STOCK_EMOJI
    for size, (left, top, right, bottom, pixels) in STOCK_PICTURES.items():
        for moved, (*box, _, drawn) in enumerate(record["pictures"][size]):
            assert [*box, drawn] == [left + moved, top, right + moved, bottom, pixels], size
    for size, stock in STOCK_DIGITS.items():
        assert record["digits"][size][:5] == pytest.approx(stock, rel=0.005), size


def test_a_web_font_with_pictures_is_as_large_as_on_a_mac(server, binary, record):
    record.update(_read(server, binary, "macos"))
    assert record["own"] == STOCK_OWN_PICTURES
