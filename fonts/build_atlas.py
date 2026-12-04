"""Optional build tool for the vendored glyph atlas. Requires Pillow."""

from base64 import b64encode
import json
from pathlib import Path
from zlib import compress

from PIL import Image, ImageDraw, ImageFont


HERE = Path(__file__).resolve().parent
CHARS = "".join(chr(c) for c in list(range(32, 127)) + list(range(161, 256))) + "–—‘’“”−→…"
FACES = {
    "masthead": ("NotoSerif.ttf", 56, "Bold"),
    "date": ("NotoSans.ttf", 56, "Regular"),
    "headline": ("NotoSerif.ttf", 39, "Bold"),
    "label": ("NotoSans.ttf", 26, "SemiBold"),
    "body": ("NotoSans.ttf", 29, "Regular"),
}


def glyph_data(font, char):
    left, top, right, bottom = font.getbbox(char, anchor="ls")
    width, height = right - left, bottom - top
    raw = b""
    if width and height:
        image = Image.new("L", (width, height))
        ImageDraw.Draw(image).text((-left, -top), char, font=font, anchor="ls", fill=255)
        raw = image.tobytes()
    return [round(font.getlength(char) * 64), left, top, width, height, b64encode(raw).decode()]


def main():
    atlas = {}
    for name, (file, size, weight) in FACES.items():
        font = ImageFont.truetype(HERE / file, size, layout_engine=ImageFont.Layout.BASIC)
        font.set_variation_by_name(weight)
        atlas[name] = {char: glyph_data(font, char) for char in CHARS}
    (HERE / "front-page-atlas.json.zlib").write_bytes(
        compress(json.dumps(atlas, ensure_ascii=False, separators=(",", ":")).encode(), level=9)
    )


if __name__ == "__main__":
    main()
