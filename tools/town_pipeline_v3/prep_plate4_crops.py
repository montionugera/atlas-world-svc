#!/usr/bin/env python3
"""Prepare clean single-piece reference PNGs from Plate 4 for Tripo v3.1.

Extracts H1, H2, H3, H4, H5a (curtain wall only), H5b (bastion tower only),
and H7 (broadleaf tree) from Plate 4 (`04_architecture_foliage_style_sheet.png`),
normalizes the studio parchment background, removes ground cast-shadow tails,
pads each crop cleanly onto a square studio canvas, and builds a <=1024px
contact sheet for visual pre-generation verification.
"""
from __future__ import annotations

import argparse
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw, ImageFilter

DEFAULT_PLATE4 = (
    "/Users/pasitnusso/.gemini/antigravity-cli/brain/"
    "c7d45c0a-b569-464b-b43f-22d6fa86594c/concept-pack/"
    "04_architecture_foliage_style_sheet.png"
)
DEFAULT_OUT = "/tmp/maro-v3-hero-raw/crops"
STUDIO_BG = (251, 237, 222)


@dataclass(frozen=True)
class PieceSpec:
    name: str
    box: tuple[int, int, int, int]
    mask_fn_name: str | None = None
    pad_frac: float = 0.12
    clean_shadows: bool = True


PIECES: list[PieceSpec] = [
    PieceSpec("h1_sanctuary", (14, 6, 578, 542)),
    PieceSpec("h2_cottage_1f", (578, 258, 890, 514)),
    PieceSpec("h3_market_2f", (890, 148, 1206, 512)),
    PieceSpec("h4_guild_2f", (1206, 74, 1656, 518)),
    PieceSpec("h5a_curtain_wall", (8, 650, 383, 914), mask_fn_name="mask_h5a"),
    PieceSpec("h5b_bastion_tower", (400, 542, 560, 872), mask_fn_name="mask_h5b"),
    PieceSpec("h7_tree_broadleaf", (846, 560, 1137, 884)),
]


def _mask_h5a_keep(gx: int, gy: int) -> bool:
    """Keep curtain wall up to the clean right edge of the 3rd banner pier."""
    if gy < 657:
        return False
    if gy < 798:
        return gx <= 378
    if gy <= 846:
        return gx <= 381
    return gx <= 376


def _mask_h5b_keep(gx: int, gy: int) -> bool:
    """Keep standalone bastion tower, removing attached left curtain wall stub."""
    if gy < 675:
        return gx >= 402
    if gy < 690:
        # Preserve left corbel taper from x=402 (y=675) to x=412 (y=690).
        t = (gy - 675) / 15.0
        return gx >= int(round(402 + 10 * t))
    if gy < 797:
        return gx >= 412
    return gx >= 402


MASK_FNS = {
    "mask_h5a": _mask_h5a_keep,
    "mask_h5b": _mask_h5b_keep,
}


def _estimate_row_bg(crop: Image.Image) -> list[tuple[int, int, int]]:
    """Estimate background color per row from outer margins."""
    w, h = crop.size
    px = crop.load()
    rows: list[tuple[int, int, int]] = []
    for y in range(h):
        samples = []
        for x in (1, 2, 3, w - 4, w - 3, w - 2):
            p = px[x, y]
            if max(abs(p[0] - STUDIO_BG[0]), abs(p[1] - STUDIO_BG[1]), abs(p[2] - STUDIO_BG[2])) <= 18:
                samples.append(p)
        if samples:
            r = sum(s[0] for s in samples) // len(samples)
            g = sum(s[1] for s in samples) // len(samples)
            b = sum(s[2] for s in samples) // len(samples)
            rows.append((r, g, b))
        else:
            rows.append(rows[-1] if rows else STUDIO_BG)
    return rows


def _is_cool_cast_shadow(p: tuple[int, int, int]) -> bool:
    """True for pale cool-grey/lavender floor shadows on warm parchment."""
    r, g, b = p
    mean = (r + g + b) / 3.0
    if mean < 138 or mean > 248:
        return False
    # Warm stone/grass/terracotta has R >> B or G >> B; floor shadow is cool/neutral.
    if (r - b) > 18 or (g - b) > 16:
        return False
    if max(r, g, b) - min(r, g, b) > 28:
        return False
    return True


def clean_piece(plate: Image.Image, spec: PieceSpec) -> Image.Image:
    x0, y0, x1, y1 = spec.box
    crop = plate.crop(spec.box).convert("RGB")
    w, h = crop.size
    px = crop.load()

    # Apply explicit geometric seam mask (H5a/H5b separation) using local row bg.
    row_bg = _estimate_row_bg(crop)
    if spec.mask_fn_name:
        keep_fn = MASK_FNS[spec.mask_fn_name]
        for y in range(h):
            gy = y0 + y
            bg = row_bg[y]
            for x in range(w):
                if not keep_fn(x0 + x, gy):
                    px[x, y] = bg
        row_bg = _estimate_row_bg(crop)

    # Foreground mask against per-row parchment color.
    fg = [[False] * w for _ in range(h)]
    for y in range(h):
        bg = row_bg[y]
        for x in range(w):
            p = px[x, y]
            if max(abs(p[0] - bg[0]), abs(p[1] - bg[1]), abs(p[2] - bg[2])) > 14:
                fg[y][x] = True

    # Remove exterior cast ground-shadow tails and thin bottom floor shadows.
    if spec.clean_shadows:
        # 1) Column-wise overhanging shadow tails (no tall geometry directly above).
        for x in range(w):
            ys = [y for y in range(h) if fg[y][x]]
            if not ys:
                continue
            # Check bottom-most contiguous run in this column.
            y_end = ys[-1]
            y_start = y_end
            while y_start > 0 and fg[y_start - 1][x]:
                y_start -= 1
            run_len = y_end - y_start + 1
            # If this column only has a short tail (<12px) with empty space above it
            # and every pixel looks like a pale cast shadow, wipe the tail.
            has_above = any(fg[yy][x] for yy in range(max(0, y_start - 16), y_start))
            if run_len <= 12 and not has_above:
                if all(_is_cool_cast_shadow(px[x, yy]) for yy in range(y_start, y_end + 1)):
                    for yy in range(y_start, y_end + 1):
                        fg[yy][x] = False

        # 2) Strip thin cast-shadow rim (up to 7px) directly touching the floor edge from below.
        for x in range(w):
            ys = [y for y in range(h) if fg[y][x]]
            if not ys:
                continue
            y_bot = ys[-1]
            for dy in range(7):
                yy = y_bot - dy
                if yy < 0 or not fg[yy][x]:
                    break
                if _is_cool_cast_shadow(px[x, yy]):
                    fg[yy][x] = False
                else:
                    break

    # Flood-fill connected foreground components; keep main piece and nearby tips (within 4px),
    # dropping distant stray speckles.
    comp_id = [[-1] * w for _ in range(h)]
    comps: list[list[tuple[int, int]]] = []
    for y in range(h):
        for x in range(w):
            if fg[y][x] and comp_id[y][x] == -1:
                cid = len(comps)
                q = deque([(x, y)])
                comp_id[y][x] = cid
                pts = []
                while q:
                    cx, cy = q.popleft()
                    pts.append((cx, cy))
                    for nx in range(max(0, cx - 2), min(w, cx + 3)):
                        for ny in range(max(0, cy - 2), min(h, cy + 3)):
                            if fg[ny][nx] and comp_id[ny][nx] == -1:
                                comp_id[ny][nx] = cid
                                q.append((nx, ny))
                comps.append(pts)

    if comps:
        main_cid = max(range(len(comps)), key=lambda i: len(comps[i]))
        keep = [[False] * w for _ in range(h)]
        # Keep the main component plus any component of >= 10 px near the interior,
        # discarding tiny isolated border dust (< 20 px) on outer margins.
        for cid, pts in enumerate(comps):
            if cid == main_cid or len(pts) >= 20:
                for cx, cy in pts:
                    keep[cy][cx] = True
        fg = keep

    # Build PIL mask of foreground, dilate by 1px for crisp anti-aliased edge retention,
    # and fill interior enclosed holes so pale interior stones remain untouched.
    mask_im = Image.new("L", (w, h), 0)
    mpx = mask_im.load()
    for y in range(h):
        for x in range(w):
            if fg[y][x]:
                mpx[x, y] = 255
    grown = mask_im.filter(ImageFilter.MaxFilter(5))
    outside = grown.point(lambda v: 0 if v else 255)
    ImageDraw.floodfill(outside, (0, 0), 128)
    inside = outside.point(lambda v: 0 if v == 128 else 255)
    keep_mask = ImageChops.lighter(mask_im, inside).filter(ImageFilter.MaxFilter(3))

    # Composite onto uniform STUDIO_BG and tighten to non-bg bbox, then pad cleanly to square.
    uniform = Image.new("RGB", (w, h), STUDIO_BG)
    uniform.paste(crop, (0, 0), mask=keep_mask)

    # Tighten bbox using the kept foreground mask (with 1px safety).
    bbox = keep_mask.getbbox()
    if bbox:
        bx0 = max(0, bbox[0] - 1)
        by0 = max(0, bbox[1] - 1)
        bx1 = min(w, bbox[2] + 1)
        by1 = min(h, bbox[3] + 1)
        tight = uniform.crop((bx0, by0, bx1, by1))
    else:
        tight = uniform

    tw, th = tight.size
    side = int(round(max(tw, th) * (1.0 + 2.0 * spec.pad_frac)))
    canvas = Image.new("RGB", (side, side), STUDIO_BG)
    ox = (side - tw) // 2
    oy = (side - th) // 2
    canvas.paste(tight, (ox, oy))
    return canvas


def build_contact_sheet(images: list[tuple[str, Image.Image]], out_path: Path) -> None:
    cols = 4
    rows = (len(images) + cols - 1) // cols
    cell_w, cell_h = 240, 250
    pad = 8
    sheet_w = cols * cell_w + (cols + 1) * pad
    sheet_h = rows * cell_h + (rows + 1) * pad
    assert max(sheet_w, sheet_h) <= 1024
    sheet = Image.new("RGB", (sheet_w, sheet_h), (232, 224, 214))
    draw = ImageDraw.Draw(sheet)
    for idx, (name, im) in enumerate(images):
        r, c = divmod(idx, cols)
        cx = pad + c * (cell_w + pad)
        cy = pad + r * (cell_h + pad)
        thumb = im.copy()
        thumb.thumbnail((cell_w - 8, cell_h - 28), Image.Resampling.LANCZOS)
        tx = cx + (cell_w - thumb.width) // 2
        ty = cy + 4 + (cell_h - 28 - thumb.height) // 2
        draw.rectangle([cx, cy, cx + cell_w - 1, cy + cell_h - 1], outline=(180, 168, 154), width=1)
        sheet.paste(thumb, (tx, ty))
        draw.text((cx + 6, cy + cell_h - 20), f"{name} ({im.width}x{im.height})", fill=(30, 30, 30))
    sheet.save(out_path, quality=92)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=DEFAULT_PLATE4)
    ap.add_argument("--out-dir", default=DEFAULT_OUT)
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    plate = Image.open(args.src).convert("RGB")

    rendered: list[tuple[str, Image.Image]] = []
    for spec in PIECES:
        cleaned = clean_piece(plate, spec)
        out_png = out_dir / f"{spec.name}.png"
        cleaned.save(out_png, format="PNG")
        rendered.append((spec.name, cleaned))
        print(f"wrote {out_png} ({cleaned.width}x{cleaned.height})")

    sheet_path = out_dir / "tripo_crops_1024.jpg"
    build_contact_sheet(rendered, sheet_path)
    print(f"wrote {sheet_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
