#!/usr/bin/env python3
"""Draw the 4 December 2026 front page as one deterministic PNG.

Pure standard library. Glyph shapes come from the bundled atlas; the
program lays six stories out on a 1024 by 1024 broadsheet and encodes an
indexed PNG with a fixed palette and fixed compression, so repeated runs
produce identical bytes.
"""

import argparse
import base64
import json
import struct
import zlib
from hashlib import sha256
from pathlib import Path

PAGE = 1024
HERE = Path(__file__).resolve().parent

# Sixteen base swatches, paper first, in palette order.
SWATCH_HEX = (
    "FBF8F0", "F0EEE6", "DADED8", "B9C4C1",
    "97A8A6", "738A8C", "576F75", "394F58",
    "263A44", "16242D", "E9F1F5", "D2E4EE",
    "ACC8DA", "7EA4BE", "4D7B9C", "1C4B6D",
)


def hex_to_rgb(code):
    return (int(code[0:2], 16), int(code[2:4], 16), int(code[4:6], 16))


SWATCHES = [hex_to_rgb(code) for code in SWATCH_HEX]
PAPER = 0
RULE = 3
MUTED = 7
BODY = 8
INK = 9
LEAD = 10
BLUE = 15

# Region tints, in the order their ramps join the palette.
REGION_HEX = {
    "asia": "2B524D",
    "africa": "654630",
    "oceania": "7A3E30",
    "americas": "3E4E63",
}
RAMP_LEN = 15


def mix_rgb(fore, back, weight):
    """Blend fore over back at the given 0-255 coverage, rounded."""
    return tuple(
        (f * weight + b * (255 - weight) + 127) // 255
        for f, b in zip(fore, back)
    )


PALETTE = SWATCHES + [
    mix_rgb(hex_to_rgb(code), SWATCHES[PAPER], step * 17)
    for code in REGION_HEX.values()
    for step in range(1, RAMP_LEN + 1)
]
REGION_INK = {
    name: len(SWATCHES) + RAMP_LEN * (k + 1) - 1
    for k, name in enumerate(REGION_HEX)
}
REGION_INK["europe"] = BLUE

# Cards: place label, headline, body text, icon name, region.
# A "\n" inside a field pins a line break; long lines also wrap on their own.
CARDS = [
    ("KYIV, UKRAINE", "Kyiv marks\nday of mourning",
     "Earlier Russian strikes\nkilled 13 civilians.", "flag", "europe"),
    ("PHILIPPINES", "VP Sara Duterte\ntestifies",
     "In her own impeachment trial.", "witness", "asia"),
    ("INDIA", "Central bank raises\nkey rate",
     "5.5% to 6.0%\nBigger than expected.", "rates", "asia"),
    ("THE GAMBIA", "Campaign silence\nbegins",
     "Presidential vote on Dec. 5.\n7 candidates.", "ballot", "africa"),
    ("AUSTRALIA", "Heatwave hits\nSydney",
     "Richmond hits 41.7°C.\nTotal fire ban.", "heat", "oceania"),
    ("UNITED STATES", "U.S. payrolls\nlittle changed",
     "November: 6,000 fewer jobs\n4.0% unemployment.", "court", "americas"),
]

# Icons as polylines in a 46-pixel box, stored as lists of (x, y) points.
MARKS = {
    "flag": [
        [(9, 4), (9, 42), (28, 42)],
        [(9, 16), (35, 16), (30, 23), (35, 30), (9, 30)],
    ],
    "witness": [
        [(4, 40), (42, 40)],
        [(10, 39), (10, 24), (35, 24), (35, 39)],
        [(10, 31), (35, 31)],
        [(23, 23), (23, 12), (28, 6), (34, 6)],
    ],
    "rates": [
        [(6, 7), (6, 39), (42, 39)],
        [(12, 31), (22, 23), (28, 26), (40, 12)],
        [(30, 12), (40, 12), (40, 22)],
    ],
    "ballot": [
        [(5, 26), (41, 26), (41, 41), (5, 41), (5, 26)],
        [(10, 26), (13, 21), (32, 21), (37, 26)],
        [(21, 19), (14, 13), (24, 3), (34, 11), (27, 20)],
        [(16, 32), (30, 32)],
    ],
    "heat": [
        [(12, 28), (12, 7), (16, 4), (20, 7), (20, 28),
         (24, 32), (24, 38), (20, 42), (12, 42), (8, 38), (8, 32), (12, 28)],
        [(16, 15), (16, 36)],
        [(27, 9), (35, 9)],
        [(27, 17), (39, 17)],
        [(27, 25), (35, 25)],
    ],
    "court": [
        [(5, 10), (40, 10), (40, 41), (5, 41), (5, 10)],
        [(5, 19), (40, 19)],
        [(13, 4), (13, 14)],
        [(32, 4), (32, 14)],
        [(19, 29), (23, 25), (27, 29), (27, 34), (23, 37), (19, 34), (19, 29)],
        [(23, 28), (23, 32), (26, 32)],
    ],
}


class GlyphShape:
    """One atlas glyph: advance and offsets in 64ths/pixels, plus its mask."""

    def __init__(self, advance, xoff, yoff, width, height, mask):
        self.advance = advance
        self.xoff = xoff
        self.yoff = yoff
        self.width = width
        self.height = height
        self.mask = mask


def load_fonts():
    raw = (HERE / "fonts" / "front-page-atlas.json.zlib").read_bytes()
    atlas = json.loads(zlib.decompress(raw))
    fonts = {}
    for name, table in atlas.items():
        fonts[name] = {}
        for char, values in table.items():
            *shape, encoded = values
            fonts[name][char] = GlyphShape(*shape, base64.b64decode(encoded))
    return fonts


def verify_glyphs(fonts):
    """Fail fast if any character used on the page is missing from its font.

    The renderer would otherwise die with a bare KeyError deep inside a
    draw call; this names the font and the missing characters up front.
    Line breaks are layout, not glyphs, so they are skipped here.
    """
    needed = {
        "label": set(),
        "headline": set(),
        "body": set(),
        "masthead": set("WORLD NEWS"),
        "date": set("4 December 2026/"),
    }
    for place, headline, detail, _icon, _region in CARDS:
        needed["label"].update(place)
        needed["headline"].update(headline)
        needed["body"].update(detail)
    missing = {
        name: sorted(chars - set(fonts[name]) - {"\n"})
        for name, chars in needed.items()
    }
    missing = {name: chars for name, chars in missing.items() if chars}
    if missing:
        raise ValueError(f"Glyphs missing from atlas: {missing}")


def text_width(text, font):
    """Text width in 64ths of a pixel."""
    total = 0
    for char in text:
        total += font[char].advance
    return total


def wrap_text(text, font, max_width, max_count):
    """Wrap text to at most max_count lines of at most max_width pixels."""
    lines = []
    for paragraph in text.splitlines():
        current = ""
        for word in paragraph.split():
            joined = f"{current} {word}" if current else word
            if current and text_width(joined, font) > max_width * 64:
                lines.append(current)
                current = word
            else:
                current = joined
        lines.append(current)
    too_long = any(text_width(line, font) > max_width * 64 for line in lines)
    if len(lines) > max_count or too_long:
        raise ValueError(f"Text does not fit in {max_count} lines: {text!r}")
    return lines


def coverage_table(ink, back):
    """Map glyph coverage 0-255 to palette indices for one ink/background pair."""
    if ink >= len(SWATCHES):
        # A region tint: its ramp runs from the background up to the ink.
        steps = [back] + list(range(ink - RAMP_LEN + 1, ink + 1))
        return [steps[(a * RAMP_LEN + 127) // 255] for a in range(256)]
    fore_rgb, back_rgb = SWATCHES[ink], SWATCHES[back]
    table = []
    for a in range(256):
        blended = mix_rgb(fore_rgb, back_rgb, a)
        best, best_dist = 0, None
        for i, swatch in enumerate(SWATCHES):
            dist = sum((c - s) ** 2 for c, s in zip(blended, swatch))
            if best_dist is None or dist < best_dist:
                best, best_dist = i, dist
        table.append(best)
    return table


class Sheet:
    """The page as one palette index per pixel."""

    def __init__(self):
        self.pixels = bytearray([PAPER]) * (PAGE * PAGE)
        self.tables = {}

    def paint_rect(self, x, y, width, height, colour):
        if not (0 <= x and x + width <= PAGE and 0 <= y and y + height <= PAGE):
            raise ValueError(f"Rectangle outside page: {(x, y, width, height)}")
        row = bytes([colour]) * width
        for yy in range(y, y + height):
            start = yy * PAGE + x
            self.pixels[start:start + width] = row

    def paint_text(self, value, x, baseline, font, ink=INK, back=PAPER):
        key = (ink, back)
        if key not in self.tables:
            self.tables[key] = coverage_table(ink, back)
        table = self.tables[key]
        pen = x * 64
        for char in value:
            glyph = font[char]
            left = (pen + 32) // 64 + glyph.xoff
            top = baseline + glyph.yoff
            if not (0 <= left and left + glyph.width <= PAGE and
                    0 <= top and top + glyph.height <= PAGE):
                raise ValueError(f"Glyph outside page: {char!r}")
            for yy in range(glyph.height):
                start = (top + yy) * PAGE + left
                offset = yy * glyph.width
                for xx in range(glyph.width):
                    alpha = glyph.mask[offset + xx]
                    if alpha:
                        self.pixels[start + xx] = table[alpha]
            pen += glyph.advance

    def paint_mark(self, name, x, y, colour):
        for polyline in MARKS[name]:
            for (ax, ay), (bx, by) in zip(polyline, polyline[1:]):
                steps = max(abs(bx - ax), abs(by - ay), 1)
                for s in range(steps + 1):
                    px = ax + ((bx - ax) * s + steps // 2) // steps
                    py = ay + ((by - ay) * s + steps // 2) // steps
                    self.paint_rect(x + px - 1, y + py - 1, 3, 3, colour)


def draw_card(sheet, fonts, card, x, y, lead):
    place, headline, detail, icon, region = card
    width, height, inset = 452, 249, 20
    back = LEAD if lead else PAPER
    accent = REGION_INK[region]
    if lead:
        sheet.paint_rect(x, y, width, height, back)
        sheet.paint_rect(x, y, 5, height, BLUE)
    else:
        sheet.paint_rect(x, y, width, 2, RULE)
    sheet.paint_text(place, x + inset, y + 44,
                     fonts["label"], accent, back)
    sheet.paint_mark(icon, x + width - 65, y + 17, accent)
    for field, font_name, first, leading, ink in (
            (headline, "headline", 100, 46, INK),
            (detail, "body", 190, 37, BODY)):
        font = fonts[font_name]
        wrapped = wrap_text(field, font, width - inset * 2, 2)
        for number, line in enumerate(wrapped):
            sheet.paint_text(line, x + inset, y + first + number * leading,
                             font, ink, back)


def build_page():
    fonts = load_fonts()
    verify_glyphs(fonts)
    sheet = Sheet()
    left, right = 48, 976
    sheet.paint_rect(left, 35, right - left, 5, INK)
    masthead, date = "WORLD NEWS", "4 December 2026"
    masthead_end = left + (text_width(masthead, fonts["masthead"]) + 63) // 64
    date_start = right - (text_width(date, fonts["date"]) + 63) // 64
    slash_wide = (text_width("/", fonts["date"]) + 63) // 64
    slash_start = (masthead_end + date_start - slash_wide) // 2
    if masthead_end + 4 > slash_start or slash_start + slash_wide + 4 > date_start:
        raise ValueError("Masthead and date overlap")
    sheet.paint_text(masthead, left, 106, fonts["masthead"])
    sheet.paint_text("/", slash_start, 106, fonts["date"], MUTED)
    sheet.paint_text(date, date_start, 106, fonts["date"])
    sheet.paint_rect(left, 131, right - left, 2, INK)
    sheet.paint_rect(left, 138, right - left, 1, RULE)
    for number, card in enumerate(CARDS):
        row, column = divmod(number, 2)
        draw_card(sheet, fonts, card,
                  left + 476 * column, 161 + 272 * row, number == 0)
    sheet.paint_rect(left, 978, right - left, 2, INK)
    return sheet.pixels


def png_chunk(kind, data):
    size = struct.pack(">I", len(data))
    check = struct.pack(">I", zlib.crc32(kind + data))
    return size + kind + data + check


def encode_png(pixels):
    scanlines = bytearray()
    for y in range(PAGE):
        scanlines.append(0)  # PNG filter None on every row.
        scanlines.extend(pixels[y * PAGE:(y + 1) * PAGE])
    header = struct.pack(">IIBBBBB", PAGE, PAGE, 8, 3, 0, 0, 0)
    palette_bytes = bytes(c for colour in PALETTE for c in colour)
    return b"\x89PNG\r\n\x1a\n" + b"".join((
        png_chunk(b"IHDR", header),
        png_chunk(b"PLTE", palette_bytes),
        png_chunk(b"IDAT", zlib.compress(bytes(scanlines), 9)),
        png_chunk(b"IEND", b""),
    ))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("/output/entry.png"))
    parser.add_argument("--check", action="store_true",
                        help="verify glyphs and determinism instead of writing a file")
    args = parser.parse_args()
    if args.check:
        verify_glyphs(load_fonts())
        first = encode_png(build_page())
        second = encode_png(build_page())
        assert first == second, "two renders differ"
        print(f"deterministic: {len(first)} bytes, sha256 {sha256(first).hexdigest()}")
        return
    content = encode_png(build_page())
    if len(content) > 1024 * 1024:
        raise ValueError("PNG exceeds 1 MiB")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(content)


if __name__ == "__main__":
    main()
