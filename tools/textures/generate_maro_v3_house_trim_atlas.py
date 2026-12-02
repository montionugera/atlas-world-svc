"""Generate 1024x1024 4x2 albedo and normal trim atlases for Maro Bell v3 houses and gates."""

from __future__ import annotations

import math
import os
import sys
from pathlib import Path
from PIL import Image, ImageFilter

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "game-client" / "assets" / "textures" / "env" / "maro-clean"
OUT_DIR = REPO_ROOT / "game-client" / "assets" / "models" / "env" / "maro-bell-v3" / "textures"

ALBEDO_PATH = OUT_DIR / "maro_v3_house_trim_atlas.png"
NORMAL_PATH = OUT_DIR / "maro_v3_house_trim_atlas_normal.png"

ATLAS_SIZE = 1024
COLS = 4
ROWS = 2
CELL_W = ATLAS_SIZE // COLS
CELL_H = ATLAS_SIZE // ROWS
TILE_RES = 256
GUTTER_FRAC = 0.015
MAX_PNG_BYTES = 1_048_576


def _srgb_to_lin(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _lin_to_srgb(c: float) -> float:
    c = max(0.0, min(1.0, c))
    return c * 12.92 if c <= 0.0031308 else 1.055 * (c ** (1.0 / 2.4)) - 0.055


def _make_seamless_rgb(img: Image.Image, blend_px: int = 6) -> Image.Image:
    w, h = img.size
    src = list(img.convert("RGB").getdata())

    def get(x: int, y: int) -> tuple[int, int, int]:
        return src[(y % h) * w + (x % w)]

    pass_h = [(0, 0, 0)] * (w * h)
    for y in range(h):
        for x in range(w):
            c0 = get(x, y)
            if x < blend_px:
                t = 0.5 * (1.0 - x / float(blend_px))
                c1 = get(w - 1 - x, y)
                pass_h[y * w + x] = (
                    int(round(c0[0] * (1.0 - t) + c1[0] * t)),
                    int(round(c0[1] * (1.0 - t) + c1[1] * t)),
                    int(round(c0[2] * (1.0 - t) + c1[2] * t)),
                )
            elif x >= w - blend_px:
                d = w - 1 - x
                t = 0.5 * (1.0 - d / float(blend_px))
                c1 = get(d, y)
                pass_h[y * w + x] = (
                    int(round(c0[0] * (1.0 - t) + c1[0] * t)),
                    int(round(c0[1] * (1.0 - t) + c1[1] * t)),
                    int(round(c0[2] * (1.0 - t) + c1[2] * t)),
                )
            else:
                pass_h[y * w + x] = c0

    out = [(0, 0, 0)] * (w * h)
    for y in range(h):
        for x in range(w):
            c0 = pass_h[y * w + x]
            if y < blend_px:
                t = 0.5 * (1.0 - y / float(blend_px))
                c1 = pass_h[(h - 1 - y) * w + x]
                out[y * w + x] = (
                    int(round(c0[0] * (1.0 - t) + c1[0] * t)),
                    int(round(c0[1] * (1.0 - t) + c1[1] * t)),
                    int(round(c0[2] * (1.0 - t) + c1[2] * t)),
                )
            elif y >= h - blend_px:
                d = h - 1 - y
                t = 0.5 * (1.0 - d / float(blend_px))
                c1 = pass_h[d * w + x]
                out[y * w + x] = (
                    int(round(c0[0] * (1.0 - t) + c1[0] * t)),
                    int(round(c0[1] * (1.0 - t) + c1[1] * t)),
                    int(round(c0[2] * (1.0 - t) + c1[2] * t)),
                )
            else:
                out[y * w + x] = c0

    res = Image.new("RGB", (w, h))
    res.putdata(out)
    return res


def _grade_albedo(
    img: Image.Image,
    gamma: float,
    sat: float,
    tint_srgb: tuple[float, float, float],
) -> Image.Image:
    tl = tuple(_srgb_to_lin(v) for v in tint_srgb)
    lut_in = [_srgb_to_lin(i / 255.0) ** gamma for i in range(256)]
    data = []
    for r, g, b in img.convert("RGB").getdata():
        rl, gl, bl = lut_in[r], lut_in[g], lut_in[b]
        luma = 0.299 * rl + 0.587 * gl + 0.114 * bl
        ro = ((1.0 - sat) * luma + sat * rl) * tl[0]
        go = ((1.0 - sat) * luma + sat * gl) * tl[1]
        bo = ((1.0 - sat) * luma + sat * bl) * tl[2]
        data.append((
            int(round(_lin_to_srgb(ro) * 255.0)),
            int(round(_lin_to_srgb(go) * 255.0)),
            int(round(_lin_to_srgb(bo) * 255.0)),
        ))
    out = Image.new("RGB", img.size)
    out.putdata(data)
    return out


def _scale_normal(img: Image.Image, strength: float) -> Image.Image:
    data = []
    for r, g, b in img.convert("RGB").getdata():
        nx = (r / 255.0 * 2.0 - 1.0) * strength
        ny = (g / 255.0 * 2.0 - 1.0) * strength
        nz = max(0.05, b / 255.0 * 2.0 - 1.0)
        inv = 1.0 / math.sqrt(nx * nx + ny * ny + nz * nz)
        data.append((
            int(round((nx * inv * 0.5 + 0.5) * 255.0)),
            int(round((ny * inv * 0.5 + 0.5) * 255.0)),
            int(round((nz * inv * 0.5 + 0.5) * 255.0)),
        ))
    out = Image.new("RGB", img.size)
    out.putdata(data)
    return out


def _load_tile_pair(
    stem: str,
    gamma: float,
    sat: float,
    tint_srgb: tuple[float, float, float],
    normal_strength: float,
) -> tuple[Image.Image, Image.Image]:
    alb = Image.open(SRC_DIR / f"{stem}_albedo.png").convert("RGB")
    nrm = Image.open(SRC_DIR / f"{stem}_normal.png").convert("RGB")
    alb = alb.resize((TILE_RES, TILE_RES), Image.Resampling.LANCZOS)
    nrm = nrm.resize((TILE_RES, TILE_RES), Image.Resampling.LANCZOS)
    alb = _make_seamless_rgb(_grade_albedo(alb, gamma, sat, tint_srgb), blend_px=4)
    nrm = _make_seamless_rgb(_scale_normal(nrm, normal_strength), blend_px=4)
    return alb, nrm


def _height_to_normal(heights: list[float], size: int, strength: float) -> Image.Image:
    data = []
    for y in range(size):
        ym = (y - 1) % size
        yp = (y + 1) % size
        for x in range(size):
            xm = (x - 1) % size
            xp = (x + 1) % size
            dx = (heights[y * size + xp] - heights[y * size + xm]) * 0.5 * strength
            dy = (heights[yp * size + x] - heights[ym * size + x]) * 0.5 * strength
            nx, ny, nz = -dx, -dy, 1.0
            inv = 1.0 / math.sqrt(nx * nx + ny * ny + nz * nz)
            data.append((
                int(round((nx * inv * 0.5 + 0.5) * 255.0)),
                int(round((ny * inv * 0.5 + 0.5) * 255.0)),
                int(round((nz * inv * 0.5 + 0.5) * 255.0)),
            ))
    out = Image.new("RGB", (size, size))
    out.putdata(data)
    return out


def _make_stone_plinth_pair() -> tuple[Image.Image, Image.Image]:
    alb_src = Image.open(SRC_DIR / "ashlar_limestone_albedo.png").convert("RGB").resize((TILE_RES, TILE_RES), Image.Resampling.LANCZOS)
    nrm_src = Image.open(SRC_DIR / "ashlar_limestone_normal.png").convert("RGB").resize((TILE_RES, TILE_RES), Image.Resampling.LANCZOS)
    shift_x, shift_y = 97, 131
    apx = list(alb_src.getdata())
    npx = list(nrm_src.getdata())
    alb_out = []
    nrm_out = []
    rows = 4
    cols = 3
    for y in range(TILE_RES):
        row = int(y / TILE_RES * rows)
        row_v = (y / TILE_RES * rows) - row
        x_off = (row % 2) * (TILE_RES / (cols * 2.0))
        ty = y / TILE_RES * math.tau
        for x in range(TILE_RES):
            sx = (x + shift_x) % TILE_RES
            sy = (TILE_RES - 1 - ((y + shift_y) % TILE_RES))
            r, g, b = apx[sy * TILE_RES + sx]
            nr, ng, nb = npx[sy * TILE_RES + sx]

            col_u = ((x + x_off) % TILE_RES) / TILE_RES * cols
            col_f = col_u - math.floor(col_u)
            block_id = row * 7 + int(math.floor(col_u)) * 13
            block_var = 0.92 + ((block_id * 37) % 17) / 16.0 * 0.14

            joint_y = min(row_v, 1.0 - row_v)
            joint_x = min(col_f, 1.0 - col_f)
            j_mask = 1.0
            if joint_y < 0.06:
                j_mask = min(j_mask, 0.72 + 0.28 * (joint_y / 0.06))
            if joint_x < 0.05:
                j_mask = min(j_mask, 0.74 + 0.26 * (joint_x / 0.05))

            tx = x / TILE_RES * math.tau
            moss = 0.5 + 0.5 * math.sin(tx * 3.0 + math.cos(ty * 2.0) * 1.4) * math.cos(ty * 4.0)
            damp = 1.0 - 0.08 * moss
            scale = block_var * j_mask * damp
            alb_out.append((
                max(0, min(255, int(round(r * scale)))),
                max(0, min(255, int(round(g * scale * (1.0 + 0.02 * moss))))),
                max(0, min(255, int(round(b * scale)))),
            ))

            dx = 0.0
            dy = 0.0
            if joint_y < 0.06:
                dy = -0.32 if row_v < 0.06 else 0.32
            if joint_x < 0.05:
                dx = -0.28 if col_f < 0.05 else 0.28
            nx = (nr / 255.0 * 2.0 - 1.0) * 1.05 + dx
            ny = (ng / 255.0 * 2.0 - 1.0) * 1.05 + dy
            nz = max(0.1, nb / 255.0 * 2.0 - 1.0)
            inv = 1.0 / math.sqrt(nx * nx + ny * ny + nz * nz)
            nrm_out.append((
                int(round((nx * inv * 0.5 + 0.5) * 255.0)),
                int(round((ny * inv * 0.5 + 0.5) * 255.0)),
                int(round((nz * inv * 0.5 + 0.5) * 255.0)),
            ))

    a_img = Image.new("RGB", (TILE_RES, TILE_RES))
    a_img.putdata(alb_out)
    n_img = Image.new("RGB", (TILE_RES, TILE_RES))
    n_img.putdata(nrm_out)
    a_img = _make_seamless_rgb(_grade_albedo(a_img, 1.00, 1.00, (0.90, 0.90, 0.88)), blend_px=4)
    n_img = _make_seamless_rgb(n_img, blend_px=4)
    return a_img, n_img


def _make_wrought_iron_pair() -> tuple[Image.Image, Image.Image]:
    heights = [0.0] * (TILE_RES * TILE_RES)
    alb = [(0, 0, 0)] * (TILE_RES * TILE_RES)
    for y in range(TILE_RES):
        ty = y / TILE_RES * math.tau
        streak_y = (
            math.sin(ty * 9.0 + 0.3) * 0.30
            + math.sin(ty * 23.0 - 1.4) * 0.20
            + math.sin(ty * 47.0 + 0.9) * 0.12
        )
        for x in range(TILE_RES):
            tx = x / TILE_RES * math.tau
            hammer = (
                math.sin(tx * 5.0 + math.sin(ty * 4.0) * 0.8) * math.cos(ty * 5.0 + 0.6) * 0.45
                + math.sin(tx * 11.0 - ty * 7.0 + 1.2) * 0.28
                + math.cos(tx * 17.0 + ty * 13.0) * 0.16
            )
            brush = math.sin(tx * 3.0 + streak_y * 2.5) * 0.20 + streak_y * 0.45
            h = max(0.0, min(1.0, 0.5 + 0.28 * hammer + 0.18 * brush))
            heights[y * TILE_RES + x] = h
            base = 52.0 + (h - 0.5) * 20.0
            alb[y * TILE_RES + x] = (
                int(round(max(36, min(92, base * 0.99)))),
                int(round(max(36, min(92, base * 0.96)))),
                int(round(max(38, min(96, base * 1.00)))),
            )
    a_img = Image.new("RGB", (TILE_RES, TILE_RES))
    a_img.putdata(alb)
    n_img = _height_to_normal(heights, TILE_RES, strength=2.4)
    return a_img, n_img


def _make_aged_brass_pair() -> tuple[Image.Image, Image.Image]:
    heights = [0.0] * (TILE_RES * TILE_RES)
    alb = [(0, 0, 0)] * (TILE_RES * TILE_RES)
    for y in range(TILE_RES):
        ty = y / TILE_RES * math.tau
        grain_y = (
            math.sin(ty * 13.0 + 0.5) * 0.35
            + math.sin(ty * 31.0 - 0.8) * 0.22
            + math.sin(ty * 59.0 + 1.9) * 0.12
        )
        for x in range(TILE_RES):
            tx = x / TILE_RES * math.tau
            patina = (
                math.sin(tx * 3.0 + math.cos(ty * 2.0)) * 0.42
                + math.cos(tx * 7.0 - ty * 5.0 + 0.4) * 0.30
                + math.sin(tx * 13.0 + ty * 11.0) * 0.18
            )
            h = max(0.0, min(1.0, 0.5 + 0.24 * patina + 0.22 * grain_y))
            heights[y * TILE_RES + x] = h
            r = 216.0 + (h - 0.5) * 44.0
            g = 172.0 + (h - 0.5) * 40.0
            b = 70.0 + (h - 0.5) * 26.0
            alb[y * TILE_RES + x] = (
                int(round(max(140, min(246, r)))),
                int(round(max(105, min(215, g)))),
                int(round(max(40, min(115, b)))),
            )
    a_img = Image.new("RGB", (TILE_RES, TILE_RES))
    a_img.putdata(alb)
    n_img = _height_to_normal(heights, TILE_RES, strength=1.5)
    return a_img, n_img


def _sample_periodic_bilinear(
    pixels: list[tuple[int, int, int]],
    u: float,
    v: float,
    renorm: bool = False,
) -> tuple[int, int, int]:
    fx = (u % 1.0) * TILE_RES - 0.5
    fy = (v % 1.0) * TILE_RES - 0.5
    x0 = int(math.floor(fx))
    y0 = int(math.floor(fy))
    tx = fx - x0
    ty = fy - y0
    x0 %= TILE_RES
    y0 %= TILE_RES
    x1 = (x0 + 1) % TILE_RES
    y1 = (y0 + 1) % TILE_RES

    c00 = pixels[y0 * TILE_RES + x0]
    c10 = pixels[y0 * TILE_RES + x1]
    c01 = pixels[y1 * TILE_RES + x0]
    c11 = pixels[y1 * TILE_RES + x1]

    w00 = (1.0 - tx) * (1.0 - ty)
    w10 = tx * (1.0 - ty)
    w01 = (1.0 - tx) * ty
    w11 = tx * ty

    r = c00[0] * w00 + c10[0] * w10 + c01[0] * w01 + c11[0] * w11
    g = c00[1] * w00 + c10[1] * w10 + c01[1] * w01 + c11[1] * w11
    b = c00[2] * w00 + c10[2] * w10 + c01[2] * w01 + c11[2] * w11

    if renorm:
        nx = r / 255.0 * 2.0 - 1.0
        ny = g / 255.0 * 2.0 - 1.0
        nz = max(0.05, b / 255.0 * 2.0 - 1.0)
        inv = 1.0 / math.sqrt(nx * nx + ny * ny + nz * nz)
        return (
            int(round((nx * inv * 0.5 + 0.5) * 255.0)),
            int(round((ny * inv * 0.5 + 0.5) * 255.0)),
            int(round((nz * inv * 0.5 + 0.5) * 255.0)),
        )
    return (int(round(r)), int(round(g)), int(round(b)))


def _render_padded_cell(tile: Image.Image, renorm: bool = False) -> Image.Image:
    px = list(tile.getdata())
    span = 1.0 - 2.0 * GUTTER_FRAC
    out = [(0, 0, 0)] * (CELL_W * CELL_H)
    u_lut = [((cx + 0.5) / CELL_W - GUTTER_FRAC) / span for cx in range(CELL_W)]
    for cy in range(CELL_H):
        v = ((cy + 0.5) / CELL_H - GUTTER_FRAC) / span
        row_off = cy * CELL_W
        for cx in range(CELL_W):
            out[row_off + cx] = _sample_periodic_bilinear(px, u_lut[cx], v, renorm=renorm)
    cell = Image.new("RGB", (CELL_W, CELL_H))
    cell.putdata(out)
    return cell


def _write_import_sidecar(png_path: Path, uid: str, is_normal: bool) -> None:
    rel = png_path.relative_to(REPO_ROOT / "game-client").as_posix()
    stem = png_path.name
    import_text = f"""[remap]

importer="texture"
type="CompressedTexture2D"
uid="uid://{uid}"
path.s3tc="res://.godot/imported/{stem}-atlas0000000000000000000000000000.s3tc.ctex"
metadata={{
"imported_formats": ["s3tc_bptc"],
"vram_texture": true
}}

[deps]

source_file="res://{rel}"
dest_files=["res://.godot/imported/{stem}-atlas0000000000000000000000000000.s3tc.ctex"]

[params]

compress/mode=2
compress/high_quality=false
compress/lossy_quality=0.7
compress/uastc_level=0
compress/rdo_quality_loss=0.0
compress/hdr_compression=1
compress/normal_map={1 if is_normal else 0}
compress/channel_pack=0
mipmaps/generate=true
mipmaps/limit=-1
roughness/mode=0
roughness/src_normal=""
process/channel_remap/red=0
process/channel_remap/green=1
process/channel_remap/blue=2
process/channel_remap/alpha=3
process/fix_alpha_border={"false" if is_normal else "true"}
process/premult_alpha=false
process/normal_map_invert_y=false
process/hdr_as_srgb=false
process/hdr_clamp_exposure=false
process/size_limit=0
detect_3d/compress_to={0 if is_normal else 1}
"""
    png_path.with_name(png_path.name + ".import").write_text(import_text, encoding="utf-8")


def generate_atlases() -> None:
    tiles = [
        _load_tile_pair("cream_plaster", 1.00, 1.00, (1.00, 1.00, 1.00), 1.00),
        _make_stone_plinth_pair(),
        _load_tile_pair("ashlar_limestone", 1.00, 1.00, (1.00, 1.00, 1.00), 1.00),
        _load_tile_pair("warm_oak_timber", 1.00, 1.00, (1.00, 1.00, 1.00), 1.00),
        _load_tile_pair("terracotta_roof_tiles", 1.00, 1.00, (1.00, 1.00, 1.00), 1.00),
        _load_tile_pair("indigo_roof_slate", 1.00, 1.00, (1.00, 1.00, 1.00), 1.00),
        _make_wrought_iron_pair(),
        _make_aged_brass_pair(),
    ]

    albedo_atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE))
    normal_atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE))

    for tile_id, (alb_tile, nrm_tile) in enumerate(tiles):
        col = tile_id % COLS
        row = tile_id // COLS
        ox, oy = col * CELL_W, row * CELL_H
        albedo_atlas.paste(_render_padded_cell(alb_tile, renorm=False), (ox, oy))
        normal_atlas.paste(_render_padded_cell(nrm_tile, renorm=True), (ox, oy))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    albedo_atlas.save(ALBEDO_PATH, "PNG", optimize=True, compress_level=9)
    normal_atlas.save(NORMAL_PATH, "PNG", optimize=True, compress_level=9)

    if normal_atlas and NORMAL_PATH.stat().st_size >= MAX_PNG_BYTES:
        smoothed = normal_atlas.filter(ImageFilter.GaussianBlur(radius=0.35))
        smoothed.save(NORMAL_PATH, "PNG", optimize=True, compress_level=9)

    for p, uid, is_nrm in (
        (ALBEDO_PATH, "c7m3v4tr1m0a1", False),
        (NORMAL_PATH, "c7m3v4tr1m0n2", True),
    ):
        assert p.exists(), f"Missing output {p}"
        with Image.open(p) as im:
            assert im.size == (ATLAS_SIZE, ATLAS_SIZE), f"Bad size {im.size} on {p}"
        sz = p.stat().st_size
        assert sz < MAX_PNG_BYTES, f"{p.name} size {sz} >= {MAX_PNG_BYTES}"
        _write_import_sidecar(p, uid, is_nrm)
        print(f"Wrote {p.relative_to(REPO_ROOT)} ({ATLAS_SIZE}x{ATLAS_SIZE}, {sz:,} B)")


if __name__ == "__main__":
    try:
        generate_atlases()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
