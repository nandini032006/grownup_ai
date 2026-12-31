"""Generate PWA / home-screen icons for GrowAgain AI.

Draws the brand mark (cream tee + sprouting leaves on a forest-green tile)
with Pillow at 4x supersampling so the 192/512 PNGs stay crisp on phones.

Usage:  python tools/generate_pwa_icons.py
Output: static/icons/*.png  (served by Streamlit at /app/static/icons/...)
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "static" / "icons"

BASE = (36, 94, 69, 255)        # #245E45 deep forest tile
LIGHT = (47, 125, 91, 255)      # #2F7D5B lighter circle
CREAM = (251, 246, 233, 255)    # #FBF6E9 tee
PALE = (215, 232, 168, 255)     # #D7E8A8 leaf
GOLD = (242, 193, 78, 255)      # #F2C14E gold dot / leaf
MINT = (156, 199, 168, 255)     # #9CC7A8 mint leaf
SS = 4  # supersampling factor


def _quad(p0, ctrl, p1, steps=20):
    """Sample a quadratic Bezier curve (excluding p0, including p1)."""
    pts = []
    for i in range(1, steps + 1):
        t = i / steps
        x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * ctrl[0] + t * t * p1[0]
        y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * ctrl[1] + t * t * p1[1]
        pts.append((x, y))
    return pts


# Shirt outline in a 256-unit design space (derived from assets/logo.svg).
_SHIRT = [
    (70.4, 114.7), (105.9, 92.6),
    *_quad((105.9, 92.6), (128.0, 114.7), (133.1, 92.6)),
    (150.1, 92.6), (185.6, 114.7), (207.7, 150.1), (176.7, 167.8),
    (167.8, 150.1), (167.8, 203.2),
    *_quad((167.8, 203.2), (128.0, 216.5), (88.2, 203.2)),
    (88.2, 150.1), (79.3, 167.8), (48.3, 150.1),
]


def _draw_icon(size: int, *, rounded: bool, mark_scale: float = 1.0) -> Image.Image:
    big = size * SS
    k = big / 256.0
    canvas = Image.new("RGBA", (big, big), (0, 0, 0, 0))

    # Full-tile mask (rounded for standard "any" icons, square for maskable/apple).
    tile_mask = Image.new("L", (big, big), 0)
    tm = ImageDraw.Draw(tile_mask)
    if rounded:
        tm.rounded_rectangle((4 * k, 4 * k, 252 * k, 252 * k), radius=56 * k, fill=255)
    else:
        tm.rectangle((0, 0, big, big), fill=255)

    # Base tile.
    base_layer = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(base_layer).rectangle((0, 0, big, big), fill=BASE)
    base_layer.putalpha(tile_mask)
    canvas.alpha_composite(base_layer)

    # Lighter circle bleeding from the top-right, clipped to the tile.
    circle_layer = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    cd = ImageDraw.Draw(circle_layer)
    cx, cy, cr = 222, 60, 105
    cd.ellipse(((cx - cr) * k, (cy - cr) * k, (cx + cr) * k, (cy + cr) * k), fill=LIGHT)
    circle_layer.putalpha(ImageChops.multiply(circle_layer.getchannel("A"), tile_mask))
    canvas.alpha_composite(circle_layer)

    # Mark coordinates: scale around the tile centre (128, 128).
    def m(x: float, y: float) -> tuple[float, float]:
        return ((128 + (x - 128) * mark_scale) * k, (128 + (y - 128) * mark_scale) * k)

    d = ImageDraw.Draw(canvas)
    for (px, py), r in (((135.5, 62), 14.5), ((156, 77), 16.0)):
        x0, y0 = m(px - r, py - r)
        x1, y1 = m(px + r, py + r)
        d.ellipse((x0, y0, x1, y1), fill=PALE if r == 14.5 else GOLD)
    x0, y0 = m(138 - 10.5, 88 - 10.5)
    x1, y1 = m(138 + 10.5, 88 + 10.5)
    d.ellipse((x0, y0, x1, y1), fill=MINT)

    d.polygon([m(x, y) for x, y in _SHIRT], fill=CREAM)

    x0, y0 = m(192 - 10, 54 - 10)
    x1, y1 = m(192 + 10, 54 + 10)
    d.ellipse((x0, y0, x1, y1), fill=GOLD)

    return canvas.resize((size, size), Image.Resampling.LANCZOS)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    outputs = {
        "icon-192.png": _draw_icon(192, rounded=True),
        "icon-512.png": _draw_icon(512, rounded=True),
        "icon-maskable-192.png": _draw_icon(192, rounded=False, mark_scale=0.82),
        "icon-maskable-512.png": _draw_icon(512, rounded=False, mark_scale=0.82),
        "apple-touch-icon.png": _draw_icon(180, rounded=False, mark_scale=0.86),
        "favicon-32.png": _draw_icon(32, rounded=True),
    }
    for name, image in outputs.items():
        image.save(OUT_DIR / name, optimize=True)
        print(f"wrote {OUT_DIR / name} ({image.size[0]}x{image.size[1]})")


if __name__ == "__main__":
    main()
