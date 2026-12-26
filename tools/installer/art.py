"""Draw the installer's pictures in every size that Inno Setup shows. Run after a design change."""

import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont

ROOT, DEST = Path(sys.argv[1]), Path(sys.argv[2])
FONT = "node_modules/@fontsource-variable/space-grotesk/files/space-grotesk-latin-wght-normal.woff2"
BG, MINT, TEXT, SOFT = "#08151c", "#5af0ce", "#f3fafa", "#abc3cb"
# Sizes from the Inno Setup 6.7.1 help, WizardImageFile and WizardSmallImageFile, for 100% to 250%.
SIDE = (
    (202, 386), (269, 515), (336, 643), (403, 772), (430, 824), (498, 953), (534, 1022),
)  # fmt: skip
CORNER = (58, 77, 97, 116, 124, 143, 159)
FINE = 4  # Draw larger and shrink, because Pillow draws hard edges.


def circle(draw, x, y, r, **style):
    draw.ellipse((x - r, y - r, x + r, y + r), **style)


def mark(draw, x, y, r, back):
    """The same rings as tools/icons.py, for an outer ring with the radius r."""
    unit = r / 330
    circle(draw, x, y, r, outline=MINT, width=round(44 * unit))
    circle(draw, x, y, 218 * unit, outline=MINT, width=round(24 * unit))
    planet = x + 226 * unit, y - 220 * unit
    circle(draw, *planet, 93 * unit, fill=back)
    circle(draw, *planet, 61 * unit, fill=MINT)


def text(draw, x, y, words, size, weight, color, gap=0.0):
    font = ImageFont.truetype(ROOT / FONT, round(size))
    font.set_variation_by_axes([weight])
    gap *= size
    x -= (sum(font.getlength(c) + gap for c in words) - gap) / 2
    for letter in words:
        draw.text((x, y), letter, font=font, fill=color, anchor="ls")
        x += font.getlength(letter) + gap


def side(width, height):
    w, h = width * FINE, height * FINE
    x, y, r = w * 0.5, h * 0.37, w * 0.25
    image = Image.new("RGB", (w, h), BG)
    # A soft light behind the rings, as on the dock.
    glow = Image.radial_gradient("L").resize((round(w * 2.4),) * 2)
    glow = glow.point(lambda v: round(max(0, 150 - v) * 0.32))
    spot = round(x - glow.width / 2), round(y - glow.height / 2)
    image.paste(Image.new("RGB", glow.size, "#2fa58f"), spot, glow)
    lines = Image.new("L", (w, h))
    draw = ImageDraw.Draw(lines)
    for step in range(9):
        circle(
            draw, x, y, r * (1.5 + 0.55 * step),
            outline=round(64 * 0.8**step), width=max(FINE, round(w * 0.0035)),
        )  # fmt: skip
    # Fade the orbits out before they reach the words.
    fade = Image.linear_gradient("L").point(
        lambda v: 255 - min(255, max(0, v - 140) * 6)
    )
    lines = ImageChops.multiply(lines, fade.resize((w, h)))
    image.paste(Image.new("RGB", (w, h), MINT), (0, 0), lines)
    draw = ImageDraw.Draw(image)
    back = image.getpixel((round(x + r * 0.45), round(y - r * 0.45)))
    mark(draw, x, y, r, back)
    text(draw, x, h * 0.795, "H.A.L.O.", w * 0.15, 600, TEXT, 0.06)
    text(draw, x, h * 0.85, "by MT Studio", w * 0.07, 400, SOFT, 0.03)
    return image.resize((width, height), Image.Resampling.LANCZOS)


def corner(size):
    """The app icon as a tile with round corners, readable on a light and on a dark page."""
    s = size * FINE * 2
    image = Image.new("RGBA", (s, s))
    draw = ImageDraw.Draw(image)
    edge = round(s * 0.05)
    draw.rounded_rectangle(
        (edge, edge, s - edge, s - edge), s * 0.21, BG, "#284149", round(s * 0.015)
    )
    mark(draw, s * 0.49, s * 0.515, s * 0.31, BG)
    return image.resize((size, size), Image.Resampling.LANCZOS)


DEST.mkdir(parents=True, exist_ok=True)
for width, height in SIDE:
    side(width, height).save(DEST / f"side-{width}.png", optimize=True)
for size in CORNER:
    corner(size).save(DEST / f"corner-{size}.png", optimize=True)
print(f"Wrote {len(SIDE) + len(CORNER)} pictures to {DEST}")
