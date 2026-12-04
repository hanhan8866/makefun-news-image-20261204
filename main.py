#!/usr/bin/env python3
"""Draw the 4 December 2026 world-news front page and save it as a PNG.

Only the Python standard library is used. Letterforms come from the bundled
glyph atlas (fonts/front-page-atlas.json.zlib, rendered from Noto Sans and
Noto Serif); the page is composed on a 1024 by 1024 indexed canvas and
written out as a 4-bit indexed PNG with fixed stored DEFLATE blocks, so
running the program twice yields identical bytes. The image lands at
/output/entry.png unless --output points elsewhere.
"""

import argparse
import base64
import json
import struct
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ATLAS = HERE / "fonts" / "front-page-atlas.json.zlib"

PAGE = 1024
MARGIN = 48
COLUMNS = 2
CARD_W, CARD_H = 452, 249
COL_PITCH, ROW_PITCH = 476, 272
GRID_TOP = 161

# Paper, greys and the single blue accent, as hex strings.
HEX = [
    "#FBF8F0", "#F0EEE6", "#DADED8", "#B9C4C1",
    "#97A8A6", "#738A8C", "#576F75", "#394F58",
    "#263A44", "#16242D", "#E9F1F5", "#D2E4EE",
    "#ACC8DA", "#7EA4BE", "#4D7B9C", "#1C4B6D",
]
PALETTE = [tuple(int(h[i:i + 2], 16) for i in (1, 3, 5)) for h in HEX]

PAPER, RULE, MUTED, BODY, INK, LEADBG, ACCENT = 0, 3, 7, 8, 9, 10, 15

STORIES = [
    {
        "place": "KYIV, UKRAINE",
        "head": ["Kyiv marks", "day of mourning"],
        "detail": ["Russian strikes killed 13", "civilians on Dec. 2–3."],
        "icon": "flag",
        "lead": True,
    },
    {
        "place": "PHILIPPINES",
        "head": ["VP Sara Duterte", "testifies"],
        "detail": ["In her own impeachment trial."],
        "icon": "witness",
        "lead": False,
    },
    {
        "place": "INDIA",
        "head": ["Central bank raises", "key rate"],
        "detail": ["5.5% to 6.0%"],
        "icon": "rates",
        "lead": False,
    },
    {
        "place": "THE GAMBIA",
        "head": ["Campaign silence", "begins"],
        "detail": ["Presidential vote on Dec. 5."],
        "icon": "ballot",
        "lead": False,
    },
    {
        "place": "AUSTRALIA",
        "head": ["Heatwave hits", "Sydney"],
        "detail": ["Richmond hits 41.7°C.", "Total fire ban."],
        "icon": "heat",
        "lead": False,
    },
    {
        "place": "UNITED STATES",
        "head": ["Bolton due for", "sentencing"],
        "detail": ["Classified information case."],
        "icon": "court",
        "lead": False,
    },
]

# Each icon is a list of polylines; a polyline is a flat list of x, y pairs
# inside a 46 by 46 box.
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
        [12, 28, 12, 7, 16, 4, 20, 7, 20, 28, 24, 32, 24, 38, 20, 42,
         12, 42, 8, 38, 8, 32, 12, 28],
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


def load_atlas(path):
    """Decode the atlas into {face: {char: (adv, dx, dy, w, h, mask)}}.

    Advances are in 1/64 of a pixel; the mask is one byte per pixel with
    255 for a fully covered pixel.
    """
    blob = json.loads(zlib.decompress(Path(path).read_bytes()))
    faces = {}
    for face, table in blob.items():
        glyphs = {}
        for char, vals in table.items():
            glyphs[char] = (
                vals[0], vals[1], vals[2], vals[3], vals[4],
                base64.b64decode(vals[5]),
            )
        faces[face] = glyphs
    for needed in ("masthead", "date", "headline", "label", "body"):
        if not faces.get(needed):
            raise ValueError("atlas is missing the %r face" % needed)
    return faces


def text_w(s, face):
    """Width of s in the given face, in 1/64-pixel units."""
    total = 0
    for ch in s:
        total += face[ch][0]
    return total


def fit(lines, face, limit):
    """Keep each supplied line under limit pixels, wrapping only if needed.

    Lines are already split by hand; this is a guard so a longer edit can
    never silently overflow a card. At most two lines per field are allowed.
    """
    out = []
    for line in lines:
        if text_w(line, face) <= limit * 64:
            out.append(line)
            continue
        cur = ""
        for word in line.split():
            trial = word if not cur else cur + " " + word
            if cur and text_w(trial, face) > limit * 64:
                out.append(cur)
                cur = word
            else:
                cur = trial
        if cur:
            out.append(cur)
    if len(out) > 2:
        raise ValueError("text overflows its two lines: %r" % (lines,))
    return out


class Canvas:
    """A 1024 by 1024 canvas holding one palette index per pixel."""

    def __init__(self):
        self.px = bytearray([PAPER]) * (PAGE * PAGE)
        self.ramps = {}

    def ramp(self, fg, bg):
        """Per-alpha nearest-palette table for anti-aliased glyphs."""
        key = (fg, bg)
        table = self.ramps.get(key)
        if table is None:
            f = PALETTE[fg]
            b = PALETTE[bg]
            table = []
            for a in range(256):
                mix = tuple(
                    (f[i] * a + b[i] * (255 - a) + 127) // 255 for i in range(3)
                )
                best = min(
                    range(len(PALETTE)),
                    key=lambda i: sum(abs(mix[j] - PALETTE[i][j]) for j in range(3)),
                )
                table.append(best)
            self.ramps[key] = table
        return table

    def fill(self, x, y, w, h, idx):
        """Paint a solid rectangle of one palette colour."""
        if x < 0 or y < 0 or x + w > PAGE or y + h > PAGE:
            raise ValueError("rectangle outside the page")
        stripe = bytes([idx]) * w
        for yy in range(y, y + h):
            at = yy * PAGE + x
            self.px[at:at + w] = stripe

    def put_text(self, s, x, baseline, face, fg=INK, bg=PAPER):
        """Draw s with its baseline at the given y, left edge at x."""
        ramp = self.ramp(fg, bg)
        pen = x * 64
        for ch in s:
            adv, dx, dy, w, h, mask = face[ch]
            gx = (pen + 32) // 64 + dx
            gy = baseline + dy
            if gx < 0 or gy < 0 or gx + w > PAGE or gy + h > PAGE:
                raise ValueError("glyph %r falls off the page" % ch)
            for row in range(h):
                base = (gy + row) * PAGE + gx
                seg = mask[row * w:(row + 1) * w]
                for col, alpha in enumerate(seg):
                    if alpha:
                        self.px[base + col] = ramp[alpha]
            pen += adv

    def dot(self, x, y, idx):
        """One 3 by 3 block centred on (x, y)."""
        self.fill(x - 1, y - 1, 3, 3, idx)

    def segment(self, x0, y0, x1, y1, idx):
        """A 3-pixel-wide straight line, drawn with Bresenham's algorithm."""
        dx, dy = abs(x1 - x0), abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx - dy
        x, y = x0, y0
        while True:
            self.dot(x, y, idx)
            if x == x1 and y == y1:
                return
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x += sx
            if e2 < dx:
                err += dx
                y += sy

    def poly(self, flat, ox, oy, idx):
        """Draw a flat [x, y, x, y, ...] polyline shifted by (ox, oy)."""
        pts = list(zip(flat[0::2], flat[1::2]))
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            self.segment(ox + ax, oy + ay, ox + bx, oy + by, idx)


def draw_card(cv, faces, story, x, y):
    """One story card with its top-left corner at (x, y)."""
    lead = story["lead"]
    bg = LEADBG if lead else PAPER
    accent = ACCENT if lead else MUTED
    if lead:
        cv.fill(x, y, CARD_W, CARD_H, bg)
        cv.fill(x, y, 5, CARD_H, ACCENT)
    else:
        cv.fill(x, y, CARD_W, 2, RULE)
    left = x + 20
    cv.put_text(story["place"], left, y + 44, faces["label"], accent, bg)
    for line in ICONS[story["icon"]]:
        cv.poly(line, x + CARD_W - 65, y + 17, accent)
    head = fit(story["head"], faces["headline"], CARD_W - 40)
    for n, line in enumerate(head):
        cv.put_text(line, left, y + 100 + n * 46, faces["headline"], INK, bg)
    body = fit(story["detail"], faces["body"], CARD_W - 40)
    for n, line in enumerate(body):
        cv.put_text(line, left, y + 190 + n * 37, faces["body"], BODY, bg)


def build_page(faces):
    """Compose masthead, rules and the six cards into one canvas."""
    cv = Canvas()
    cv.fill(MARGIN, 35, PAGE - 2 * MARGIN, 5, INK)
    mast = "WORLD NEWS"
    day = "4 December 2026"
    mast_w = (text_w(mast, faces["masthead"]) + 63) // 64
    day_w = (text_w(day, faces["date"]) + 63) // 64
    slash_w = (text_w("/", faces["date"]) + 63) // 64
    day_x = PAGE - MARGIN - day_w
    slash_x = (MARGIN + mast_w + day_x - slash_w) // 2
    if MARGIN + mast_w + 4 > slash_x or slash_x + slash_w + 4 > day_x:
        raise ValueError("masthead collides with the date")
    cv.put_text(mast, MARGIN, 106, faces["masthead"])
    cv.put_text("/", slash_x, 106, faces["date"], MUTED)
    cv.put_text(day, day_x, 106, faces["date"])
    cv.fill(MARGIN, 131, PAGE - 2 * MARGIN, 2, INK)
    cv.fill(MARGIN, 138, PAGE - 2 * MARGIN, 1, RULE)
    for n, story in enumerate(STORIES):
        row, col = divmod(n, COLUMNS)
        draw_card(cv, faces, story, MARGIN + col * COL_PITCH,
                  GRID_TOP + row * ROW_PITCH)
    cv.fill(MARGIN, 978, PAGE - 2 * MARGIN, 2, INK)
    return cv.px


def encode_png(px):
    """Encode the indexed canvas as a 4-bit indexed PNG, deterministically."""
    scan = bytearray()
    for y in range(PAGE):
        scan.append(0)
        row = px[y * PAGE:(y + 1) * PAGE]
        scan.extend((row[i] << 4) | row[i + 1] for i in range(0, PAGE, 2))
    raw = bytes(scan)
    blob = bytearray(b"\x78\x01")
    step = 16384
    for off in range(0, len(raw), step):
        piece = raw[off:off + step]
        last = 1 if off + len(piece) == len(raw) else 0
        blob += struct.pack("<BHH", last, len(piece), len(piece) ^ 0xFFFF)
        blob += piece
    blob += struct.pack(">I", zlib.adler32(raw))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data)))

    ihdr = struct.pack(">IIBBBBB", PAGE, PAGE, 4, 3, 0, 0, 0)
    plte = bytes(c for rgb in PALETTE for c in rgb)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"PLTE", plte) +
            chunk(b"IDAT", bytes(blob)) + chunk(b"IEND", b""))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("/output/entry.png"))
    args = parser.parse_args()
    faces = load_atlas(ATLAS)
    data = encode_png(build_page(faces))
    if len(data) > 1024 * 1024:
        raise ValueError("PNG is over the 1 MiB cap: %d bytes" % len(data))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(data)


if __name__ == "__main__":
    main()
