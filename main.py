#!/usr/bin/env python3
"""Render the 4 December 2026 world-news front page as a deterministic PNG.

Stdlib only. The program reads the bundled glyph atlas, lays out six
stories on a 1024x1024 broadsheet, and writes an indexed PNG with a fixed
palette order and fixed compression settings, so two runs are byte-identical.

Layout
------
The page is a newspaper front page. A 5-pixel rule sits at the top, then the
masthead line "WORLD NEWS / 4 December 2026" with the date right-aligned and
a muted slash centred between the two, then a double rule. Below it, six
story cards fill a two-column by three-row grid. Each card is 452 by 249
pixels with a 20-pixel inset; cards start at x = 48 and x = 524, and at
y = 161, 433 and 705. The lead card (Kyiv, top left) has a pale-blue fill
and a 5-pixel blue bar on its left edge; the other cards have a 2-pixel rule
across the top instead. A thin rule closes the page at y = 978.

Each card carries a place label, one small line icon at the top right, a
two-line headline and a two-line detail. The place label and the icon use
the card's region tint; headlines use the editorial ink and details use the
body ink. Headlines start at baseline y + 100 with 46-pixel leading;
details start at baseline y + 190 with 37-pixel leading.

Palette
-------
The PNG is indexed with a fixed palette of 76 entries. The first 16 are the
base swatches, from paper through the editorial ink to the lead blue. After
them come four region ramps of 15 steps each (Asia, Africa, Oceania,
Americas), each ramp blending its region colour toward the paper colour in
steps of 17/255 coverage. The region ink used for a card is the last step
of its ramp; Europe uses the lead blue directly. Glyph coverage is mapped
to palette indices through a per-ink shade table: region inks step through
their ramp, base inks blend toward the background and snap to the nearest
base swatch by squared colour distance.

Glyphs and determinism
----------------------
Glyph shapes and advances come from fonts/front-page-atlas.json.zlib, a
zlib-compressed JSON atlas built from the bundled Noto fonts. Advances are
stored in 64ths of a pixel; text is placed by accumulating advances and
stamping each glyph's coverage mask through the shade table. There is no
network access, no clock, no randomness and no environment input, so the
same code always produces the same bytes. The PNG encoder writes filter
None on every scanline, a fixed palette order, and zlib level 9. Run with
--check to render twice in one process and confirm the bytes match.
"""

import argparse
import base64
import json
import struct
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
EDGE = 1024
MARGIN = 48
RIGHT = 976


def rgb(hexcode):
    return tuple(int(hexcode[i:i + 2], 16) for i in (1, 3, 5))


# Base swatches, in fixed palette order. Index 0 is the paper colour.
BASE_HEX = [
    "#FBF8F0", "#F0EEE6", "#DADED8", "#B9C4C1",
    "#97A8A6", "#738A8C", "#576F75", "#394F58",
    "#263A44", "#16242D", "#E9F1F5", "#D2E4EE",
    "#ACC8DA", "#7EA4BE", "#4D7B9C", "#1C4B6D",
]
BASE = [rgb(code) for code in BASE_HEX]
PAPER, RULE, MUTED, BODY, INK, LEAD, BLUE = 0, 3, 7, 8, 9, 10, 15

# Region tints, in the order their ramps enter the palette.
ZONE_HEX = {
    "asia": "#2B524D",
    "africa": "#654630",
    "oceania": "#7A3E30",
    "americas": "#3E4E63",
}


def mix(fore, back, weight):
    """Blend fore over back at the given 0-255 coverage, rounded."""
    return tuple(
        (f * weight + b * (255 - weight) + 127) // 255
        for f, b in zip(fore, back)
    )


RAMP = 15
PALETTE = BASE + [
    mix(rgb(code), BASE[PAPER], step * 17)
    for code in ZONE_HEX.values()
    for step in range(1, RAMP + 1)
]
ZONE_INK = {
    name: len(BASE) + RAMP * (k + 1) - 1
    for k, name in enumerate(ZONE_HEX)
}
ZONE_INK["europe"] = BLUE

# Stories: place label, headline, detail, icon, region.
# "\n" inside a field pins a line break; the wrapper also wraps long lines.
STORIES = [
    {"place": "KYIV, UKRAINE", "title": "Kyiv marks\nday of mourning",
     "body": "Earlier Russian strikes\nkilled 13 civilians.",
     "mark": "flag", "zone": "europe"},
    {"place": "PHILIPPINES", "title": "VP Sara Duterte\ntestifies",
     "body": "In her own impeachment trial.",
     "mark": "witness", "zone": "asia"},
    {"place": "INDIA", "title": "Central bank raises\nkey rate",
     "body": "5.5% to 6.0%\nBigger than expected.",
     "mark": "rates", "zone": "asia"},
    {"place": "THE GAMBIA", "title": "Campaign silence\nbegins",
     "body": "Presidential vote on Dec. 5.\n7 candidates.",
     "mark": "ballot", "zone": "africa"},
    {"place": "AUSTRALIA", "title": "Heatwave hits\nSydney",
     "body": "Richmond hits 41.7°C.\nTotal fire ban.",
     "mark": "heat", "zone": "oceania"},
    {"place": "UNITED STATES", "title": "Bolton due for\nsentencing",
     "body": "Classified information case.",
     "mark": "court", "zone": "americas"},
]

# Icons as polylines in a 46-pixel box, stored as flat [x, y, x, y, ...].
ICONS = {
    "flag": [
        [9, 4, 9, 42, 28, 42],
        [9, 16, 35, 16, 30, 23, 35, 30, 9, 30],
    ],
    "witness": [
        [4, 40, 42, 40],
        [10, 39, 10, 24, 35, 24, 35, 39],
        [10, 31, 35, 31],
        [23, 23, 23, 12, 28, 6, 34, 6],
    ],
    "rates": [
        [6, 7, 6, 39, 42, 39],
        [12, 31, 22, 23, 28, 26, 40, 12],
        [30, 12, 40, 12, 40, 22],
    ],
    "ballot": [
        [5, 26, 41, 26, 41, 41, 5, 41, 5, 26],
        [10, 26, 13, 21, 32, 21, 37, 26],
        [21, 19, 14, 13, 24, 3, 34, 11, 27, 20],
        [16, 32, 30, 32],
    ],
    "heat": [
        [12, 28, 12, 7, 16, 4, 20, 7, 20, 28,
         24, 32, 24, 38, 20, 42, 12, 42, 8, 38, 8, 32, 12, 28],
        [16, 15, 16, 36],
        [27, 9, 35, 9],
        [27, 17, 39, 17],
        [27, 25, 35, 25],
    ],
    "court": [
        [5, 10, 40, 10, 40, 41, 5, 41, 5, 10],
        [5, 19, 40, 19],
        [13, 4, 13, 14],
        [32, 4, 32, 14],
        [19, 29, 23, 25, 27, 29, 27, 34, 23, 37, 19, 34, 19, 29],
        [23, 28, 23, 32, 26, 32],
    ],
}


class Glyph:
    """One atlas glyph: advance and offsets in 64ths/pixels, plus its mask."""
    __slots__ = ("adv", "ox", "oy", "w", "h", "bmp")

    def __init__(self, adv, ox, oy, w, h, bmp):
        self.adv, self.ox, self.oy = adv, ox, oy
        self.w, self.h, self.bmp = w, h, bmp


def load_typefaces():
    raw = (HERE / "fonts" / "front-page-atlas.json.zlib").read_bytes()
    atlas = json.loads(zlib.decompress(raw))
    faces = {}
    for name, table in atlas.items():
        faces[name] = {}
        for char, values in table.items():
            *shape, encoded = values
            faces[name][char] = Glyph(*shape, base64.b64decode(encoded))
    return faces


def measure(text, font):
    """Text width in 64ths of a pixel."""
    total = 0
    for char in text:
        total += font[char].adv
    return total


def flow_lines(text, font, max_width, max_count):
    """Wrap text to at most max_count lines of at most max_width pixels."""
    lines = []
    for paragraph in text.splitlines():
        current = ""
        for word in paragraph.split():
            joined = f"{current} {word}" if current else word
            if current and measure(joined, font) > max_width * 64:
                lines.append(current)
                current = word
            else:
                current = joined
        lines.append(current)
    too_long = any(measure(line, font) > max_width * 64 for line in lines)
    if len(lines) > max_count or too_long:
        raise ValueError(f"Text does not fit in {max_count} lines: {text!r}")
    return lines


def shade_table(ink, back):
    """Map glyph coverage 0-255 to palette indices for one ink/background pair."""
    if ink >= len(BASE):
        # A region tint: its ramp runs from the background up to the ink.
        steps = [back] + list(range(ink - RAMP + 1, ink + 1))
        return [steps[(a * RAMP + 127) // 255] for a in range(256)]
    fore_rgb, back_rgb = BASE[ink], BASE[back]
    table = []
    for a in range(256):
        blended = mix(fore_rgb, back_rgb, a)
        best, best_dist = 0, None
        for i, swatch in enumerate(BASE):
            dist = sum((c - s) ** 2 for c, s in zip(blended, swatch))
            if best_dist is None or dist < best_dist:
                best, best_dist = i, dist
        table.append(best)
    return table


class Canvas:
    """The page as one palette index per pixel."""

    def __init__(self):
        self.pixels = bytearray([PAPER]) * (EDGE * EDGE)
        self.tables = {}

    def fill_rect(self, x, y, width, height, colour):
        if not (0 <= x and x + width <= EDGE and 0 <= y and y + height <= EDGE):
            raise ValueError(f"Rectangle outside page: {(x, y, width, height)}")
        row = bytes([colour]) * width
        for yy in range(y, y + height):
            start = yy * EDGE + x
            self.pixels[start:start + width] = row

    def draw_text(self, value, x, baseline, font, ink=INK, back=PAPER):
        key = (ink, back)
        if key not in self.tables:
            self.tables[key] = shade_table(ink, back)
        table = self.tables[key]
        pen = x * 64
        for char in value:
            glyph = font[char]
            left = (pen + 32) // 64 + glyph.ox
            top = baseline + glyph.oy
            if not (0 <= left and left + glyph.w <= EDGE and
                    0 <= top and top + glyph.h <= EDGE):
                raise ValueError(f"Glyph outside page: {char!r}")
            for yy in range(glyph.h):
                start = (top + yy) * EDGE + left
                offset = yy * glyph.w
                for xx in range(glyph.w):
                    alpha = glyph.bmp[offset + xx]
                    if alpha:
                        self.pixels[start + xx] = table[alpha]
            pen += glyph.adv

    def draw_mark(self, name, x, y, colour):
        for polyline in ICONS[name]:
            points = list(zip(polyline[0::2], polyline[1::2]))
            for (ax, ay), (bx, by) in zip(points, points[1:]):
                steps = max(abs(bx - ax), abs(by - ay), 1)
                for s in range(steps + 1):
                    px = ax + ((bx - ax) * s + steps // 2) // steps
                    py = ay + ((by - ay) * s + steps // 2) // steps
                    self.fill_rect(x + px - 1, y + py - 1, 3, 3, colour)


def draw_card(canvas, faces, story, x, y, lead):
    width, height, inset = 452, 249, 20
    back = LEAD if lead else PAPER
    accent = ZONE_INK[story["zone"]]
    if lead:
        canvas.fill_rect(x, y, width, height, back)
        canvas.fill_rect(x, y, 5, height, BLUE)
    else:
        canvas.fill_rect(x, y, width, 2, RULE)
    canvas.draw_text(story["place"], x + inset, y + 44,
                     faces["label"], accent, back)
    canvas.draw_mark(story["mark"], x + width - 65, y + 17, accent)
    for field, face_name, first, leading, ink in (
            ("title", "headline", 100, 46, INK),
            ("body", "body", 190, 37, BODY)):
        face = faces[face_name]
        wrapped = flow_lines(story[field], face, width - inset * 2, 2)
        for number, line in enumerate(wrapped):
            canvas.draw_text(line, x + inset, y + first + number * leading,
                             face, ink, back)


def self_test(faces):
    """Confirm the atlas holds every character the page needs.

    Runs on every render so a missing glyph fails fast instead of
    producing a page with a hole in it. Returns the sorted character
    set, which the --check output can show.
    """
    needed = set("WORLD NEWS/4 December 2026")
    for story in STORIES:
        for field in ("place", "title", "body"):
            # Newlines only pin line breaks; they are never drawn.
            needed.update(ch for ch in story[field] if ch != "\n")
    missing = {}
    for face_name, face in faces.items():
        absent = sorted(ch for ch in needed if ch not in face)
        if absent:
            missing[face_name] = "".join(absent)
    if missing:
        raise ValueError(f"atlas missing glyphs: {missing}")
    return "".join(sorted(needed))


def draw_masthead(canvas, faces):
    """Top rule, WORLD NEWS / date line, and the double rule below it."""
    canvas.fill_rect(MARGIN, 35, RIGHT - MARGIN, 5, INK)
    masthead, date = "WORLD NEWS", "4 December 2026"
    masthead_end = MARGIN + (measure(masthead, faces["masthead"]) + 63) // 64
    date_start = RIGHT - (measure(date, faces["date"]) + 63) // 64
    slash_wide = (measure("/", faces["date"]) + 63) // 64
    slash_start = (masthead_end + date_start - slash_wide) // 2
    if masthead_end + 4 > slash_start or slash_start + slash_wide + 4 > date_start:
        raise ValueError("Masthead and date overlap")
    canvas.draw_text(masthead, MARGIN, 106, faces["masthead"])
    canvas.draw_text("/", slash_start, 106, faces["date"], MUTED)
    canvas.draw_text(date, date_start, 106, faces["date"])
    canvas.fill_rect(MARGIN, 131, RIGHT - MARGIN, 2, INK)
    canvas.fill_rect(MARGIN, 138, RIGHT - MARGIN, 1, RULE)


def compose():
    faces = load_typefaces()
    self_test(faces)
    canvas = Canvas()
    draw_masthead(canvas, faces)
    for number, story in enumerate(STORIES):
        row, column = divmod(number, 2)
        draw_card(canvas, faces, story,
                  MARGIN + 476 * column, 161 + 272 * row, number == 0)
    canvas.fill_rect(MARGIN, 978, RIGHT - MARGIN, 2, INK)
    return canvas.pixels


def chunk(kind, data):
    return (struct.pack(">I", len(data)) + kind + data +
            struct.pack(">I", zlib.crc32(kind + data)))


def encode_png(pixels):
    scanlines = bytearray()
    for y in range(EDGE):
        scanlines.append(0)  # PNG filter None on every row.
        scanlines.extend(pixels[y * EDGE:(y + 1) * EDGE])
    header = struct.pack(">IIBBBBB", EDGE, EDGE, 8, 3, 0, 0, 0)
    palette_bytes = bytes(c for colour in PALETTE for c in colour)
    return b"\x89PNG\r\n\x1a\n" + b"".join((
        chunk(b"IHDR", header),
        chunk(b"PLTE", palette_bytes),
        chunk(b"IDAT", zlib.compress(bytes(scanlines), 9)),
        chunk(b"IEND", b""),
    ))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("/output/entry.png"))
    parser.add_argument("--check", action="store_true",
                        help="render twice and confirm the bytes match")
    args = parser.parse_args()
    content = encode_png(compose())
    if len(content) > 1024 * 1024:
        raise ValueError("PNG exceeds 1 MiB")
    if args.check:
        again = encode_png(compose())
        if again != content:
            raise ValueError("renders differ between runs")
        import hashlib
        print(f"deterministic: {hashlib.sha256(content).hexdigest()} "
              f"{len(content)} bytes")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(content)


if __name__ == "__main__":
    main()
