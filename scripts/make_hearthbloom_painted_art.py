"""F-240: derive the committed Hearthbloom painted-map art from the raw ChatGPT downloads (not committed).

Usage: python3 scripts/make_hearthbloom_painted_art.py <draft-5.png> <symbols-sheet.png>
"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parent.parent / "content/studio/maps/painted/hearthbloom-basin"
CELLS = {"town": (0, 0), "hub": (0, 1), "story_dungeon": (1, 3), "optional_instance": (1, 1), "open_activity": (2, 0)}  # (row, col) on the 4x3 sheet
KEY = (255, 0, 255)


def cut(sheet: Image.Image, row: int, col: int) -> Image.Image:
    w, h = sheet.width // 4, sheet.height // 3
    cell = sheet.crop((col * w, row * h, (col + 1) * w, (row + 1) * h)).convert("RGB")
    flat = cell.copy()
    for p in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):  # flood the cream from every corner
        ImageDraw.floodfill(flat, p, KEY, thresh=28)
    alpha = Image.new("L", cell.size, 255)
    alpha.putdata([0 if px == KEY else 255 for px in flat.getdata()])
    alpha = alpha.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.8))  # eat the cream fringe
    cell.putalpha(alpha)
    icon = cell.crop(cell.getbbox())
    icon.thumbnail((160, 160), Image.LANCZOS)
    return icon


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    Image.open(sys.argv[1]).convert("RGB").save(OUT / "base.webp", quality=80, method=6)
    sheet = Image.open(sys.argv[2])
    for key, (r, c) in CELLS.items():
        cut(sheet, r, c).save(OUT / f"{key}.webp", quality=88, method=6)
