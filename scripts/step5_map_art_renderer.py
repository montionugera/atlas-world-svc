#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import continent_step0_3_pipeline as s03
import map_landform_renderer as mlr
from compile_world_maps import refresh_studio_maps_index
from step5_qa_gate import Step01GateError, require_step0_1_gate_pass

ORDERED_THREE = [
    "continent-04-verdant",
    "continent-01-hearthbloom-basin",
    "continent-02-clockwork-steppe",
]

W_KM, H_KM = s03.W_KM, s03.H_KM
STEP_M, STEP_KM = s03.STEP_M, s03.STEP_KM
NX, NY = s03.NX, s03.NY
PX_PER_KM = 100
CONT_W = int(round(W_KM * PX_PER_KM))
CONT_H = int(round(H_KM * PX_PER_KM))

BIOME_ART_PALETTES: dict[str, dict[str, tuple[int, int, int]]] = {
    "continent-04-verdant": {
        "low": (74, 134, 72),
        "mid": (106, 158, 78),
        "high": (146, 174, 98),
        "tree_a": (44, 98, 52),
        "tree_b": (64, 124, 62),
        "rock": (118, 128, 108),
    },
    "continent-01-hearthbloom-basin": {
        "low": (124, 166, 94),
        "mid": (176, 164, 102),
        "high": (196, 124, 84),
        "tree_a": (78, 122, 64),
        "tree_b": (108, 142, 74),
        "rock": (166, 114, 86),
    },
    "continent-02-clockwork-steppe": {
        "low": (196, 162, 102),
        "mid": (198, 138, 80),
        "high": (162, 94, 64),
        "tree_a": (132, 118, 70),
        "tree_b": (154, 132, 78),
        "rock": (142, 92, 66),
    },
}


def lerp_rgb(a: tuple[float, float, float], b: tuple[float, float, float], t: float) -> tuple[float, float, float]:
    t = max(0.0, min(1.0, t))
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for p in (
        "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
        "/System/Library/Fonts/Supplemental/Trebuchet MS Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ):
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                continue
    return ImageFont.load_default()


def build_stitched_terrain(
    cids: list[str],
    dems: list[list[list[float]]],
    land_mask: Image.Image,
) -> Image.Image:
    n_cont = len(cids)
    gw = (NX - 1) * n_cont + 1
    gh = NY
    full_w = n_cont * CONT_W
    full_h = CONT_H

    stitched_dem: list[list[float]] = [[0.0] * gw for _ in range(gh)]
    for ci, dem in enumerate(dems):
        ox = ci * (NX - 1)
        for iy in range(gh):
            for ix in range(NX):
                if ci > 0 and ix == 0:
                    stitched_dem[iy][ox] = 0.5 * (stitched_dem[iy][ox] + dem[iy][0])
                else:
                    stitched_dem[iy][ox + ix] = dem[iy][ix]

    # Deterministic painterly noise field at grid resolution
    rng = random.Random(20261129)
    noise_grid = [[rng.uniform(-1.0, 1.0) for _ in range(gw)] for _ in range(gh)]

    palettes = [BIOME_ART_PALETTES[c] for c in cids]
    max_peaks = [s03.BIOME_PROFILES[c]["max_peak_m"] for c in cids]

    small = Image.new("RGB", (gw, gh))
    px = small.load()
    blend_km = 3.2

    for iy in range(gh):
        y_km = iy * STEP_KM
        wave_offset = 1.05 * math.sin(y_km * 0.85 + 0.4) + 0.55 * math.cos(y_km * 1.95 - 0.7)
        for ix in range(gw):
            x_world = ix * STEP_KM
            x_bio = max(0.0, min(n_cont * W_KM - 1e-4, x_world + wave_offset))
            ci = min(n_cont - 1, int(x_bio // W_KM))
            local_x = x_bio - ci * W_KM
            z = stitched_dem[iy][ix]

            dzx = (stitched_dem[iy][min(gw - 1, ix + 1)] - stitched_dem[iy][max(0, ix - 1)]) / (2.0 * STEP_M)
            dzy = (stitched_dem[min(gh - 1, iy + 1)][ix] - stitched_dem[max(0, iy - 1)][ix]) / (2.0 * STEP_M)
            shade = max(0.72, min(1.24, 1.0 - dzx * 1.45 - dzy * 1.15))

            # Subtle topographic contour lines every 45m elevation
            contour_dist = abs((z % 45.0) - 22.5)
            contour_mul = 0.94 if (z > 40.0 and contour_dist > 20.8) else 1.0

            def eval_biome(idx: int) -> tuple[float, float, float]:
                pal = palettes[idx]
                t = max(0.0, min(1.0, (z - 22.0) / max(120.0, max_peaks[idx] - 22.0)))
                if t < 0.45:
                    return lerp_rgb(pal["low"], pal["mid"], t / 0.45)
                return lerp_rgb(pal["mid"], pal["high"], (t - 0.45) / 0.55)

            col = eval_biome(ci)
            if ci > 0 and local_x < blend_km:
                w = 0.5 * (1.0 - math.cos(math.pi * (1.0 - local_x / blend_km))) * 0.5
                col = lerp_rgb(col, eval_biome(ci - 1), w)
            elif ci < n_cont - 1 and local_x > (W_KM - blend_km):
                w = 0.5 * (1.0 - math.cos(math.pi * (1.0 - (W_KM - local_x) / blend_km))) * 0.5
                col = lerp_rgb(col, eval_biome(ci + 1), w)

            grain = 1.0 + 0.045 * noise_grid[iy][ix]
            mul = shade * contour_mul * grain
            px[ix, iy] = (
                int(max(0, min(255, col[0] * mul))),
                int(max(0, min(255, col[1] * mul))),
                int(max(0, min(255, col[2] * mul))),
            )

    terrain_hi = small.resize((full_w, full_h), Image.Resampling.BICUBIC)

    # Bathymetric ocean + turquoise shoals + white seafoam from exact vector land_mask
    deep_sea = Image.new("RGB", (full_w, full_h), (24, 68, 94))
    mid_sea = Image.new("RGB", (full_w, full_h), (38, 108, 128))
    shoal_sea = Image.new("RGB", (full_w, full_h), (78, 162, 170))
    foam_sea = Image.new("RGB", (full_w, full_h), (218, 242, 244))

    blur_wide = land_mask.filter(ImageFilter.GaussianBlur(radius=42))
    blur_mid = land_mask.filter(ImageFilter.GaussianBlur(radius=14))
    blur_foam = land_mask.filter(ImageFilter.GaussianBlur(radius=3.5))

    canvas = Image.composite(mid_sea, deep_sea, blur_wide)
    canvas = Image.composite(shoal_sea, canvas, blur_mid)
    canvas = Image.composite(foam_sea, canvas, blur_foam)
    canvas = Image.composite(terrain_hi, canvas, land_mask)
    return canvas


def _seg_intersects_seg(
    a: tuple[float, float],
    b: tuple[float, float],
    c: tuple[float, float],
    d: tuple[float, float],
) -> bool:
    def ccw(p1: tuple[float, float], p2: tuple[float, float], p3: tuple[float, float]) -> float:
        return (p3[1] - p1[1]) * (p2[0] - p1[0]) - (p2[1] - p1[1]) * (p3[0] - p1[0])

    if max(a[0], b[0]) < min(c[0], d[0]) or max(c[0], d[0]) < min(a[0], b[0]):
        return False
    if max(a[1], b[1]) < min(c[1], d[1]) or max(c[1], d[1]) < min(a[1], b[1]):
        return False
    d1, d2 = ccw(a, b, c), ccw(a, b, d)
    d3, d4 = ccw(c, d, a), ccw(c, d, b)
    return ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0))


def _seg_intersects_box(
    a: tuple[float, float],
    b: tuple[float, float],
    box: tuple[float, float, float, float],
) -> bool:
    x0, y0, x1, y1 = box
    if max(a[0], b[0]) < x0 or min(a[0], b[0]) > x1 or max(a[1], b[1]) < y0 or min(a[1], b[1]) > y1:
        return False
    if (x0 <= a[0] <= x1 and y0 <= a[1] <= y1) or (x0 <= b[0] <= x1 and y0 <= b[1] <= y1):
        return True
    edges = [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]
    return any(_seg_intersects_seg(a, b, e0, e1) for e0, e1 in edges)


def _is_painted_water_rgb(rgb: tuple[int, int, int]) -> bool:
    r, g, b = rgb[0], rgb[1], rgb[2]
    return b > 95 and b >= g - 14 and b > r + 24


def _nudge_clear_icon_pos(
    x: float,
    y: float,
    ci: int,
    avoid_pts: list[tuple[float, float, float]],
    major_road_px: Any,
    lm_px: Any,
    water_px: Any,
    full_w: int,
    full_h: int,
    max_shift: float = 44.0,
    road_clear_rad: int = 8,
    water_clear_rad: int = 5,
    base_px: Any = None,
) -> tuple[float, float]:
    min_x, max_x = ci * CONT_W + 18.0, (ci + 1) * CONT_W - 18.0
    min_y, max_y = 58.0, CONT_H - 18.0

    def is_clear(px: float, py: float, w_rad: int, r_rad: int, d_scale: float = 1.0) -> bool:
        if px < min_x or px > max_x or py < min_y or py > max_y:
            return False
        ix, iy = int(round(px)), int(round(py))
        if lm_px[ix, iy] < 128 or water_px[ix, iy] >= 128:
            return False
        if base_px is not None and _is_painted_water_rgb(base_px[ix, iy]):
            return False
        if w_rad > 0:
            for dx in (-w_rad, 0, w_rad):
                for dy in (-w_rad, 0, w_rad):
                    wx = max(0, min(full_w - 1, ix + dx))
                    wy = max(0, min(full_h - 1, iy + dy))
                    if water_px[wx, wy] >= 128 or lm_px[wx, wy] < 128:
                        return False
                    if base_px is not None and _is_painted_water_rgb(base_px[wx, wy]):
                        return False
        if r_rad > 0:
            for dx in (-r_rad, 0, r_rad):
                for dy in (-r_rad, 0, r_rad):
                    rx = max(0, min(full_w - 1, ix + dx))
                    ry = max(0, min(full_h - 1, iy + dy))
                    if major_road_px[rx, ry] >= 128:
                        return False
        return all(math.hypot(px - ax, py - ay) >= min_d * d_scale for ax, ay, min_d in avoid_pts)

    if is_clear(x, y, water_clear_rad, road_clear_rad, 1.0):
        return (x, y)

    for w_rad, r_rad, d_scale in (
        (water_clear_rad, road_clear_rad, 1.0),
        (2, max(2, road_clear_rad // 2), 0.90),
        (0, 0, 0.80),
    ):
        for rad in (12.0, 18.0, 24.0, 30.0, 38.0, 46.0, 54.0):
            if rad > max_shift:
                break
            for k in range(16):
                ang = k * (math.pi / 8.0)
                cx = x + math.cos(ang) * rad
                cy = y + math.sin(ang) * rad
                if is_clear(cx, cy, w_rad, r_rad, d_scale):
                    return (cx, cy)
    return (x, y)


def _draw_bridge_icon(
    draw: ImageDraw.ImageDraw,
    bx: float,
    by: float,
    ang: float,
    span_m: float,
    r_tier: int,
    underlay_mode: str,
    max_half_l: float = 10.5,
) -> None:
    ca, sa = math.cos(ang), math.sin(ang)

    def xform(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
        return [(bx + dx * ca - dy * sa, by + dx * sa + dy * ca) for dx, dy in pts]

    if r_tier == 0:
        if underlay_mode == "gpt-painted-underlay":
            return
        half_l, half_w = 5.5, 2.2
        deck = xform([(-half_l, -half_w), (half_l, -half_w), (half_l, half_w), (-half_l, half_w)])
        draw.polygon(deck, fill=(176, 128, 76, 220), outline=(42, 26, 14, 230))
        return

    half_l = max(6.2, min(max_half_l, span_m * 0.075))
    half_w = 4.5 if r_tier >= 2 else 3.8
    rail_w = half_w + 1.3
    abut_w = half_w + 2.2

    deck = xform([(-half_l, -half_w), (half_l, -half_w), (half_l, half_w), (-half_l, half_w)])
    shadow = [(x + 2.5, y + 2.5) for x, y in deck]
    draw.polygon(shadow, fill=(10, 20, 28, 175))

    outer = xform([(-half_l, -rail_w), (half_l, -rail_w), (half_l, rail_w), (-half_l, rail_w)])
    draw.polygon(outer, fill=(44, 28, 16, 255))
    draw.polygon(deck, fill=(198, 144, 84, 255))

    for side in (-1.0, 1.0):
        cap = xform([(side * (half_l - 1.4), -abut_w), (side * (half_l + 1.1), -abut_w), (side * (half_l + 1.1), abut_w), (side * (half_l - 1.4), abut_w)])
        draw.polygon(cap, fill=(64, 42, 24, 255), outline=(28, 18, 10, 255))

    steps = max(2, int(round(half_l / 3.2)))
    for k in range(-steps + 1, steps):
        px_off = (k / steps) * (half_l - 1.8)
        p_a, p_b = xform([(px_off, -half_w + 0.5), (px_off, half_w - 0.5)])
        draw.line([p_a, p_b], fill=(116, 78, 42, 200), width=1)


def _draw_iconic_landmark_emblem(
    draw: ImageDraw.ImageDraw,
    kind: str,
    lx: float,
    ly: float,
) -> None:
    draw.ellipse((lx - 13, ly - 13, lx + 13, ly + 13), fill=(20, 14, 8, 160))
    if kind in ("golden_tree", "colossal_banyan"):
        is_gold = kind == "golden_tree"
        outer_col = (242, 194, 62, 255) if is_gold else (54, 162, 86, 255)
        inner_col = (255, 236, 148, 255) if is_gold else (138, 218, 118, 255)
        rim_col = (74, 44, 12, 255) if is_gold else (246, 206, 86, 255)
        draw.ellipse((lx - 11.5, ly - 11.5, lx + 11.5, ly + 11.5), fill=(46, 30, 12, 235), outline=rim_col, width=2)
        for k in range(8):
            ang = k * (math.pi / 4.0)
            cx = lx + math.cos(ang) * 5.2
            cy = ly + math.sin(ang) * 5.2
            draw.ellipse((cx - 4.4, cy - 4.4, cx + 4.4, cy + 4.4), fill=outer_col, outline=(52, 34, 14, 220))
        draw.ellipse((lx - 5.2, ly - 5.2, lx + 5.2, ly + 5.2), fill=inner_col, outline=(74, 46, 14, 235))
        draw.ellipse((lx - 1.8, ly - 1.8, lx + 1.8, ly + 1.8), fill=(116, 74, 28, 255))
    elif kind == "sun_pyramid":
        for rad, fill in ((11.0, (206, 144, 46, 255)), (7.4, (244, 202, 82, 255)), (3.8, (255, 242, 184, 255))):
            draw.rectangle((lx - rad, ly - rad, lx + rad, ly + rad), fill=fill, outline=(62, 36, 12, 255), width=1)
    elif kind == "terraced_ruins":
        for rad, fill in ((10.5, (214, 180, 116, 255)), (6.6, (246, 218, 138, 255))):
            pts = [
                (lx + math.cos(k * math.pi / 4.0 + math.pi / 8.0) * rad, ly + math.sin(k * math.pi / 4.0 + math.pi / 8.0) * rad)
                for k in range(8)
            ]
            draw.polygon(pts, fill=fill, outline=(58, 36, 16, 255))
        draw.rectangle((lx - 2.6, ly - 2.6, lx + 2.6, ly + 2.6), fill=(92, 58, 24, 255))
    elif kind == "rock_outcrops":
        pts = [
            (lx + math.cos(k * math.pi / 3.0 - math.pi / 6.0) * (11.0 if k % 2 == 0 else 8.8), ly + math.sin(k * math.pi / 3.0 - math.pi / 6.0) * (11.0 if k % 2 == 0 else 8.8))
            for k in range(6)
        ]
        draw.polygon(pts, fill=(196, 186, 166, 255), outline=(48, 34, 20, 255))
        inner = [(lx + math.cos(k * math.pi / 3.0) * 5.2, ly + math.sin(k * math.pi / 3.0) * 5.2) for k in range(6)]
        draw.polygon(inner, fill=(246, 208, 92, 255), outline=(64, 42, 16, 255))
    elif kind == "harbor_docks":
        draw.ellipse((lx - 10.5, ly - 10.5, lx + 10.5, ly + 10.5), fill=(32, 76, 98, 255), outline=(246, 206, 86, 255), width=2)
        draw.rectangle((lx - 7.5, ly - 2.0, lx + 7.5, ly + 2.0), fill=(214, 168, 96, 255), outline=(56, 36, 14, 255))
        draw.rectangle((lx - 2.0, ly - 6.5, lx + 2.0, ly + 6.5), fill=(246, 206, 86, 255), outline=(56, 36, 14, 255))
    elif kind == "clockwork_ring":
        draw.ellipse((lx - 11.2, ly - 11.2, lx + 11.2, ly + 11.2), fill=(232, 184, 72, 255), outline=(58, 36, 14, 255), width=2)
        draw.ellipse((lx - 6.8, ly - 6.8, lx + 6.8, ly + 6.8), fill=(42, 28, 16, 255), outline=(248, 214, 110, 255), width=1)
        for ang in (0.0, math.pi / 2.0):
            draw.line(
                [(lx - math.cos(ang) * 9.5, ly - math.sin(ang) * 9.5), (lx + math.cos(ang) * 9.5, ly + math.sin(ang) * 9.5)],
                fill=(248, 214, 110, 255),
                width=2,
            )
        draw.ellipse((lx - 3.0, ly - 3.0, lx + 3.0, ly + 3.0), fill=(255, 232, 144, 255), outline=(58, 36, 14, 255))
    elif kind == "caldera_kiln":
        draw.ellipse((lx - 11.2, ly - 11.2, lx + 11.2, ly + 11.2), fill=(112, 54, 28, 255), outline=(248, 206, 92, 255), width=2)
        draw.ellipse((lx - 7.2, ly - 7.2, lx + 7.2, ly + 7.2), fill=(224, 118, 42, 255), outline=(62, 28, 12, 255), width=1)
        draw.ellipse((lx - 3.6, ly - 3.6, lx + 3.6, ly + 3.6), fill=(255, 224, 128, 255))
    elif kind == "clockwork_gear":
        gear_pts = []
        for k in range(16):
            rad = 11.5 if k % 2 == 0 else 7.8
            ang = k * (math.pi / 8.0)
            gear_pts.append((lx + math.cos(ang) * rad, ly + math.sin(ang) * rad))
        draw.polygon(gear_pts, fill=(238, 190, 74, 255), outline=(58, 36, 14, 255))
        draw.ellipse((lx - 4.0, ly - 4.0, lx + 4.0, ly + 4.0), fill=(46, 30, 16, 255), outline=(252, 224, 132, 255))
    else:
        star_pts = [
            (lx + math.cos(k * (math.pi / 4.0) - math.pi / 2.0) * (11.5 if k % 2 == 0 else 5.0),
             ly + math.sin(k * (math.pi / 4.0) - math.pi / 2.0) * (11.5 if k % 2 == 0 else 5.0))
            for k in range(8)
        ]
        draw.polygon(star_pts, fill=(246, 206, 86, 255), outline=(64, 38, 14, 255))


def _wrap_compact_label(label: str, max_chars: int = 19) -> str:
    if len(label) <= max_chars or " " not in label:
        return label
    words = label.split(" ")
    best_split = 1
    best_diff = 999
    for idx in range(1, len(words)):
        l1 = " ".join(words[:idx])
        l2 = " ".join(words[idx:])
        diff = abs(len(l1) - len(l2)) + max(len(l1), len(l2))
        if diff < best_diff:
            best_diff = diff
            best_split = idx
    return " ".join(words[:best_split]) + "\n" + " ".join(words[best_split:])


def _choose_label_placement(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    label: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    ci: int,
    placed_boxes: list[tuple[float, float, float, float]],
    placed_leaders: list[tuple[tuple[float, float], tuple[float, float]]],
    road_px: Any,
    water_px: Any,
    full_w: int,
    full_h: int,
    is_landmark: bool = False,
) -> dict[str, Any] | None:
    wrapped = _wrap_compact_label(label)
    tb0 = draw.multiline_textbbox((0, 0), wrapped, font=font, spacing=1, align="center")
    tw, th = tb0[2] - tb0[0], tb0[3] - tb0[1]
    pad_x, pad_y = 6.0, 3.0
    pw, ph = tw + 2.0 * pad_x, th + 2.0 * pad_y

    min_x = ci * CONT_W + 10.0
    max_x = (ci + 1) * CONT_W - 10.0
    min_y = 52.0
    max_y = CONT_H - 12.0

    rings = [
        (15.0, 0.0, False),
        (28.0, 32.0, True),
        (46.0, 125.0, True),
        (68.0, 260.0, True),
        (92.0, 440.0, True),
    ]
    best: tuple[float, float, float, tuple[tuple[float, float], tuple[float, float]] | None] | None = None

    for gap, ring_cost, needs_leader in rings:
        diag = gap * 0.78
        cands = [
            (cx + gap, cy - ph * 0.5),
            (cx - gap - pw, cy - ph * 0.5),
            (cx - pw * 0.5, cy - gap - ph),
            (cx - pw * 0.5, cy + gap),
            (cx + diag, cy - diag - ph),
            (cx - diag - pw, cy - diag - ph),
            (cx + diag, cy + diag),
            (cx - diag - pw, cy + diag),
            (cx + gap, cy - ph - 4.0),
            (cx + gap, cy + 4.0),
            (cx - gap - pw, cy - ph - 4.0),
            (cx - gap - pw, cy + 4.0),
            (cx - pw * 0.25, cy - gap - ph),
            (cx - pw * 0.75, cy - gap - ph),
            (cx - pw * 0.25, cy + gap),
            (cx - pw * 0.75, cy + gap),
        ]
        for bx0, by0 in cands:
            bx1, by1 = bx0 + pw, by0 + ph
            if bx0 < min_x or bx1 > max_x or by0 < min_y or by1 > max_y:
                continue
            coll = (bx0 - 4.0, by0 - 3.0, bx1 + 4.0, by1 + 3.0)
            if any(not (coll[2] < ob[0] or coll[0] > ob[2] or coll[3] < ob[1] or coll[1] > ob[3]) for ob in placed_boxes):
                continue
            if any(_seg_intersects_box(la, lb, coll) for la, lb in placed_leaders):
                continue

            leader_seg: tuple[tuple[float, float], tuple[float, float]] | None = None
            leader_road_pen = 0.0
            if needs_leader:
                near_x = max(bx0, min(bx1, cx))
                near_y = max(by0, min(by1, cy))
                vx, vy = near_x - cx, near_y - cy
                dist = math.hypot(vx, vy)
                if dist > 14.0:
                    sx = cx + (vx / dist) * 12.5
                    sy = cy + (vy / dist) * 12.5
                    leader_seg = ((sx, sy), (near_x, near_y))
                    if any(_seg_intersects_seg(leader_seg[0], leader_seg[1], la, lb) for la, lb in placed_leaders):
                        continue
                    if any(
                        _seg_intersects_box(leader_seg[0], leader_seg[1], ob)
                        and not (ob[0] <= cx <= ob[2] and ob[1] <= cy <= ob[3])
                        for ob in placed_boxes
                    ):
                        continue
                    for frac in (0.35, 0.55, 0.75):
                        lx_s = max(0, min(full_w - 1, int(sx + (near_x - sx) * frac)))
                        ly_s = max(0, min(full_h - 1, int(sy + (near_y - sy) * frac)))
                        if road_px[lx_s, ly_s] >= 128:
                            leader_road_pen += 22.0
                        if water_px[lx_s, ly_s] >= 128:
                            leader_road_pen += 18.0

            road_hits = 0
            water_hits = 0
            for sy_i in (0.2, 0.5, 0.8):
                sy = max(0, min(full_h - 1, int(by0 + ph * sy_i)))
                for sx_i in range(6):
                    sx = max(0, min(full_w - 1, int(bx0 + pw * (sx_i + 0.5) / 6.0)))
                    if road_px[sx, sy] >= 128:
                        road_hits += 1
                    if water_px[sx, sy] >= 128:
                        water_hits += 1
            score = ring_cost + road_hits * 22.0 + water_hits * 4.5 + leader_road_pen
            if best is None or score < best[0]:
                best = (score, bx0, by0, leader_seg)
        if best is not None and best[0] < ring_cost + 12.0:
            break

    if best is None:
        return None

    _, bx0, by0, leader_seg = best
    bx1, by1 = bx0 + pw, by0 + ph
    placed_boxes.append((bx0 - 4.0, by0 - 3.0, bx1 + 4.0, by1 + 3.0))
    if leader_seg is not None:
        placed_leaders.append(leader_seg)
    return {
        "box": (bx0, by0, bx1, by1),
        "leader": leader_seg,
        "label": wrapped,
        "font": font,
        "tb0": tb0,
        "pad_x": pad_x,
        "pad_y": pad_y,
        "is_landmark": is_landmark,
    }


def _render_placed_labels(draw: ImageDraw.ImageDraw, items: list[dict[str, Any]]) -> None:
    for item in items:
        seg = item["leader"]
        if seg is not None:
            line_col = (252, 224, 128, 230) if item["is_landmark"] else (246, 234, 206, 225)
            draw.line([seg[0], seg[1]], fill=(14, 12, 10, 205), width=3)
            draw.line([seg[0], seg[1]], fill=line_col, width=1)
    for item in items:
        bx0, by0, bx1, by1 = item["box"]
        is_lm = item["is_landmark"]
        pill_fill = (24, 18, 10, 192) if is_lm else (15, 20, 28, 182)
        pill_outline = (244, 204, 96, 175) if is_lm else (222, 204, 166, 135)
        text_fill = (255, 228, 134, 255) if is_lm else (255, 250, 236, 255)
        draw.rounded_rectangle((bx0, by0, bx1, by1), radius=5, fill=pill_fill, outline=pill_outline, width=1)
        tb0 = item["tb0"]
        tx = bx0 + item["pad_x"] - tb0[0]
        ty = by0 + item["pad_y"] - tb0[1]
        draw.multiline_text((tx + 1, ty + 1), item["label"], font=item["font"], fill=(10, 8, 6, 215), spacing=1, align="center")
        draw.multiline_text((tx, ty), item["label"], font=item["font"], fill=text_fill, spacing=1, align="center")


def _stitch_painted_underlays(
    targets: list[str],
    underlay_dir: Path,
) -> Image.Image | None:
    paths = [underlay_dir / f"{cid}-underlay.png" for cid in targets]
    if not all(p.exists() for p in paths):
        return None
    n_cont = len(targets)
    full_w, full_h = n_cont * CONT_W, CONT_H
    canvas = Image.new("RGB", (full_w, full_h))
    plates = []
    for ci, p in enumerate(paths):
        im = Image.open(p).convert("RGB")
        if im.size != (CONT_W, CONT_H):
            im = im.resize((CONT_W, CONT_H), Image.Resampling.LANCZOS)
        plates.append(im)
        canvas.paste(im, (ci * CONT_W, 0))
    # Seamless cross-continent stitching: prefer painted Seam-Bridge tiles with organic wavy feather mask,
    # falling back to gentle wavy blend only if no seam-bridge tile exists yet.
    c_px = canvas.load()
    for ci in range(n_cont - 1):
        seam_x = (ci + 1) * CONT_W
        left_cid, right_cid = targets[ci], targets[ci + 1]
        bridge_path = underlay_dir / f"{left_cid}--{right_cid}-seam-underlay.png"
        if bridge_path.exists():
            bim = Image.open(bridge_path).convert("RGB")
            if bim.size != (CONT_W, CONT_H):
                bim = bim.resize((CONT_W, CONT_H), Image.Resampling.LANCZOS)
            b_px = bim.load()
            x0 = seam_x - CONT_W // 2
            core_half = 175.0
            fade_w = 175.0
            for y in range(full_h):
                wave_l = 36.0 * math.sin(y * 0.017 + ci * 1.9) + 20.0 * math.cos(y * 0.041 - ci)
                wave_r = 36.0 * math.cos(y * 0.019 - ci * 1.3) + 20.0 * math.sin(y * 0.037 + ci)
                for bx in range(CONT_W):
                    gx = x0 + bx
                    if gx < 0 or gx >= full_w:
                        continue
                    dx = gx - seam_x
                    if dx < 0:
                        dist = abs(dx) + wave_l
                    else:
                        dist = abs(dx) + wave_r
                    if dist <= core_half:
                        alpha = 1.0
                    elif dist >= core_half + fade_w:
                        continue
                    else:
                        u = (dist - core_half) / fade_w
                        alpha = 0.5 * (1.0 + math.cos(math.pi * u))
                    base = c_px[gx, y]
                    bp = b_px[bx, y]
                    c_px[gx, y] = (
                        int(base[0] * (1.0 - alpha) + bp[0] * alpha),
                        int(base[1] * (1.0 - alpha) + bp[1] * alpha),
                        int(base[2] * (1.0 - alpha) + bp[2] * alpha),
                    )
        else:
            seam_half = 24
            left_im = plates[ci].load()
            right_im = plates[ci + 1].load()
            for dx in range(-seam_half, seam_half):
                t = 0.5 * (1.0 - math.cos(math.pi * (dx + seam_half) / (2.0 * seam_half)))
                lx = CONT_W - 1 if dx >= 0 else CONT_W + dx
                rx = 0 if dx < 0 else dx
                for y in range(full_h):
                    p_l = left_im[lx, y]
                    p_r = right_im[rx, y]
                    c_px[seam_x + dx, y] = (
                        int(p_l[0] * (1.0 - t) + p_r[0] * t),
                        int(p_l[1] * (1.0 - t) + p_r[1] * t),
                        int(p_l[2] * (1.0 - t) + p_r[2] * t),
                    )
    return canvas


def render_step5_three_continents(
    step4_dir: Path,
    out_dir: Path,
    cids: list[str] | None = None,
    underlay_dir: Path | None = None,
    use_underlay: bool = True,
) -> dict[str, Any]:
    targets = cids or ORDERED_THREE
    require_step0_1_gate_pass(targets, layout_order=targets)
    dist_files = list((ROOT / "content/studio/districts").rglob("*.json"))
    node_files = list((ROOT / "content/studio/nodes").rglob("*.json"))
    if not dist_files or not node_files:
        raise FileNotFoundError("Missing studio districts or nodes JSON files under content/studio/")
    all_dists = {json.loads(p.read_text(encoding="utf-8"))["id"]: json.loads(p.read_text(encoding="utf-8")) for p in dist_files}
    all_nodes = {json.loads(p.read_text(encoding="utf-8"))["id"]: json.loads(p.read_text(encoding="utf-8")) for p in node_files}

    docs: list[dict[str, Any]] = []
    s03_docs: list[dict[str, Any]] = []
    dems: list[list[list[float]]] = []
    for cid in targets:
        s4_path = step4_dir / f"{cid}-step4.json"
        if not s4_path.exists():
            raise FileNotFoundError(f"Missing Step 4 input: {s4_path}")
        docs.append(json.loads(s4_path.read_text(encoding="utf-8")))
        s03_doc, dem, _, _ = s03.generate_continent(cid, all_dists, all_nodes)
        s03_docs.append(s03_doc)
        dems.append(dem)

    n_cont = len(targets)
    full_w, full_h = n_cont * CONT_W, CONT_H

    # 1. Exact vector land mask & road-clearing mask (1:1 pixel registration)
    road_clear_mask = Image.new("L", (full_w, full_h), 0)
    rm_draw = ImageDraw.Draw(road_clear_mask)

    def to_px(ci: int, pt: list[float]) -> tuple[float, float]:
        return (ci * CONT_W + pt[0] * PX_PER_KM, pt[1] * PX_PER_KM)

    for ci, doc in enumerate(docs):
        for r in doc["routes"]:
            pts = [to_px(ci, p) for p in r["waypoints_km"]]
            rm_draw.line(pts, fill=255, width=16)
        for n in doc["nodes"]:
            nx, ny = to_px(ci, [n["x_km"], n["y_km"]])
            rad = 24 if n["kind"] == "town" else 14
            rm_draw.ellipse((nx - rad, ny - rad, nx + rad, ny + rad), fill=255)

    # 2. F-293 Hybrid Underlay (GPT 1:1 painted underlay if present, else deterministic landform renderer)
    ul_dir = underlay_dir or out_dir
    painted_canvas = _stitch_painted_underlays(targets, ul_dir) if use_underlay else None
    if painted_canvas is not None:
        canvas = painted_canvas
        land_mask, water_mask, _ = mlr.build_land_and_water_masks(s03_docs)
        underlay_mode = "gpt-painted-underlay"
    else:
        canvas, land_mask, water_mask = mlr.render_base_landform_canvas(
            targets, s03_docs, dems, road_clear_mask=road_clear_mask
        )
        underlay_mode = "deterministic-landform"

    lm_px = land_mask.load()
    draw = ImageDraw.Draw(canvas, "RGBA")

    water_px = water_mask.load()
    base_underlay_img = canvas.copy()
    base_underlay_px = base_underlay_img.load()

    # Reveal narrow Step 0-3 creek water beneath registered main-road bridges where painted forest canopy hid the stream
    if underlay_mode == "gpt-painted-underlay":
        c_px = canvas.load()
        for ci, doc in enumerate(docs):
            for r in doc["routes"]:
                is_ic = bool(r.get("is_inter_continent"))
                is_main = is_ic or r.get("is_pilot") or r["route_type"] == "main_road"
                if not is_main:
                    continue
                for br in r.get("bridge_crossings") or []:
                    bx, by = to_px(ci, [float(br["x_km"]), float(br["y_km"])])
                    ix, iy = max(0, min(full_w - 1, int(round(bx)))), max(0, min(full_h - 1, int(round(by))))
                    blue_hits = sum(
                        1
                        for dx in range(-6, 7, 3)
                        for dy in range(-6, 7, 3)
                        if _is_painted_water_rgb(base_underlay_px[max(0, min(full_w - 1, ix + dx)), max(0, min(full_h - 1, iy + dy))])
                    )
                    if blue_hits >= 5:
                        continue
                    rad = 52
                    for yy in range(max(0, iy - rad), min(full_h, iy + rad + 1)):
                        for xx in range(max(0, ix - rad), min(full_w, ix + rad + 1)):
                            in_core = water_px[xx, yy] >= 128
                            near_bank = not in_core and any(
                                water_px[max(0, min(full_w - 1, xx + bdx)), max(0, min(full_h - 1, yy + bdy))] >= 128
                                for bdx, bdy in ((-2, 0), (2, 0), (0, -2), (0, 2))
                            )
                            if not in_core and not near_bank:
                                continue
                            dist = math.hypot(xx - bx, yy - by)
                            if dist > rad:
                                continue
                            fade = max(0.0, min(1.0, 1.0 - max(0.0, dist - 26.0) / (rad - 26.0)))
                            alpha = (0.90 if in_core else 0.52) * fade
                            target_rgb = (54, 166, 178) if in_core else (34, 112, 124)
                            orig = c_px[xx, yy]
                            c_px[xx, yy] = (
                                int(orig[0] * (1.0 - alpha) + target_rgb[0] * alpha),
                                int(orig[1] * (1.0 - alpha) + target_rgb[1] * alpha),
                                int(orig[2] * (1.0 - alpha) + target_rgb[2] * alpha),
                            )

    # 5. Terrain-integrated 3-tier 90-degree top-down roads (main roads + inter-continent highways on painted map)
    routes_drawn = 0
    for tier in (0, 1, 2):
        for ci, doc in enumerate(docs):
            for r in doc["routes"]:
                is_ic = bool(r.get("is_inter_continent"))
                is_main = is_ic or r.get("is_pilot") or r["route_type"] == "main_road"
                r_tier = 2 if is_ic else (1 if is_main else 0)
                if r_tier != tier:
                    continue
                pts = [to_px(ci, p) for p in r["waypoints_km"]]
                if len(pts) < 2:
                    continue
                routes_drawn += 1
                if tier == 0:
                    if underlay_mode != "gpt-painted-underlay":
                        draw.line(pts, fill=(72, 56, 38, 105), width=2, joint="curve")
                        draw.line(pts, fill=(214, 194, 154, 135), width=1, joint="curve")
                elif tier == 1:
                    draw.line(pts, fill=(58, 38, 22, 210), width=5, joint="curve")
                    draw.line(pts, fill=(224, 204, 166, 235), width=2, joint="curve")
                else:
                    draw.line(pts, fill=(48, 28, 12, 235), width=8, joint="curve")
                    draw.line(pts, fill=(252, 236, 188, 250), width=5, joint="curve")
                    draw.line(pts, fill=(255, 250, 232, 225), width=2, joint="curve")

    major_road_mask = Image.new("L", (full_w, full_h), 0)
    mrm_draw = ImageDraw.Draw(major_road_mask)
    for ci, doc in enumerate(docs):
        for r in doc["routes"]:
            is_ic = bool(r.get("is_inter_continent"))
            is_main = is_ic or r.get("is_pilot") or r["route_type"] == "main_road"
            if is_main:
                pts = [to_px(ci, p) for p in r["waypoints_km"]]
                if len(pts) >= 2:
                    mrm_draw.line(pts, fill=255, width=14 if is_ic else 10)
    major_road_px = major_road_mask.load()
    water_px = water_mask.load()

    # 6. Top-down timber/stone bridges over rivers (priority-ordered, town-cleared, spatially deduplicated)
    bridge_pixel_checks: list[dict[str, Any]] = []
    bridge_queue: list[tuple[int, int, float, float, float, float, str]] = []
    town_pts: list[tuple[float, float]] = [
        to_px(ci, [n["x_km"], n["y_km"]])
        for ci, doc in enumerate(docs)
        for n in doc["nodes"]
        if n["kind"] == "town"
    ]
    for ci, doc in enumerate(docs):
        for r in doc["routes"]:
            is_ic = bool(r.get("is_inter_continent"))
            is_main = is_ic or r.get("is_pilot") or r["route_type"] == "main_road"
            r_tier = 2 if is_ic else (1 if is_main else 0)
            wps = r["waypoints_km"]
            for br in r.get("bridge_crossings") or []:
                bx, by = to_px(ci, [float(br["x_km"]), float(br["y_km"])])
                best_i = min(range(len(wps)), key=lambda i: math.hypot(wps[i][0] - float(br["x_km"]), wps[i][1] - float(br["y_km"])))
                p0 = wps[max(0, best_i - 1)]
                p1 = wps[min(len(wps) - 1, best_i + 1)]
                ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
                bridge_queue.append((-r_tier, ci, bx, by, ang, float(br.get("span_m", 80.0)), br["id"]))
                bridge_pixel_checks.append({"id": br["id"], "px": [round(bx, 1), round(by, 1)]})

    drawn_bridge_pts: list[tuple[float, float]] = []
    drawn_bridges_by_ci: list[list[tuple[float, float]]] = [[] for _ in docs]
    for neg_tier, ci_b, bx, by, ang, span_m, _bid in sorted(bridge_queue, key=lambda item: (item[0], item[6])):
        r_tier = -neg_tier
        if r_tier == 0:
            if underlay_mode == "gpt-painted-underlay":
                continue
            if any(math.hypot(bx - ox, by - oy) < 14.0 for ox, oy in drawn_bridge_pts):
                continue
        else:
            if any(math.hypot(bx - ox, by - oy) < 12.0 for ox, oy in drawn_bridge_pts):
                continue

        dbx, dby = bx, by
        max_hl = 9.0
        if r_tier >= 1 and town_pts:
            ntx, nty = min(town_pts, key=lambda tp: math.hypot(tp[0] - bx, tp[1] - by))
            tdist = math.hypot(ntx - bx, nty - by)
            if tdist < 32.0 and tdist > 0.5:
                ca, sa = math.cos(ang), math.sin(ang)
                dot = (bx - ntx) * ca + (by - nty) * sa
                sign = 1.0 if dot >= 0.0 else -1.0
                push = min(15.0, max(0.0, 29.0 - tdist))
                dbx = bx + sign * ca * push
                dby = by + sign * sa * push
                new_tdist = math.hypot(ntx - dbx, nty - dby)
                max_hl = max(5.2, min(max_hl, new_tdist - 19.0))

        _draw_bridge_icon(draw, dbx, dby, ang, span_m, r_tier, underlay_mode, max_half_l=max_hl)
        drawn_bridge_pts.append((dbx, dby))
        drawn_bridges_by_ci[ci_b].append((dbx, dby))

    # 7. 90-degree top-down landmarks (Town keeps, Iconic Landmarks, Dungeons, Hunting camps) + pill labels
    font_town = load_font(18)
    font_landmark = load_font(15)
    font_region = load_font(26)
    font_title = load_font(26)
    font_meta = load_font(21)

    town_reg_failures: list[str] = []
    towns_drawn = 0
    town_labels_placed = 0
    town_labels_dropped = 0
    expected_landmarks = 0
    landmark_labels_placed = 0
    landmark_labels_dropped = 0
    max_drift_m = 0.0
    for ci, doc in enumerate(docs):
        placed_boxes: list[tuple[float, float, float, float]] = []
        placed_leaders: list[tuple[tuple[float, float], tuple[float, float]]] = []
        avoid_pts: list[tuple[float, float, float]] = []

        for bx, by in drawn_bridges_by_ci[ci]:
            placed_boxes.append((bx - 12.0, by - 12.0, bx + 12.0, by + 12.0))
            avoid_pts.append((bx, by, 36.0))

        towns = [n for n in doc["nodes"] if n["kind"] == "town"]
        town_coords: dict[str, tuple[float, float]] = {}
        for t in towns:
            nx, ny = to_px(ci, [t["x_km"], t["y_km"]])
            town_coords[t["id"]] = (nx, ny)
            ix, iy = max(0, min(full_w - 1, int(round(nx)))), max(0, min(full_h - 1, int(round(ny))))
            towns_drawn += 1
            rt_x = (ix - ci * CONT_W) / PX_PER_KM
            rt_y = iy / PX_PER_KM
            max_drift_m = max(max_drift_m, math.hypot(rt_x - t["x_km"], rt_y - t["y_km"]) * 1000.0)
            on_land = any(
                lm_px[max(0, min(full_w - 1, ix + dx)), max(0, min(full_h - 1, iy + dy))] >= 128
                for dx in (-1, 0, 1)
                for dy in (-1, 0, 1)
            )
            if not on_land:
                town_reg_failures.append(t["id"])
            draw.ellipse((nx - 12.2, ny - 12.2, nx + 12.2, ny + 12.2), fill=(24, 18, 12, 155))
            draw.ellipse((nx - 10.4, ny - 10.4, nx + 10.4, ny + 10.4), fill=(242, 226, 192, 255), outline=(88, 52, 24, 255), width=2)
            for dx, dy in ((-4.3, -3.7), (1.3, -4.1), (-3.7, 1.3), (1.3, 0.9)):
                draw.rectangle((nx + dx, ny + dy, nx + dx + 3.8, ny + dy + 3.5), fill=(198, 82, 48, 255))
            placed_boxes.append((nx - 13.5, ny - 13.5, nx + 13.5, ny + 13.5))
            avoid_pts.append((nx, ny, 26.0))

        visible_landmarks = [
            lm for lm in (s03_docs[ci].get("iconic_landmarks") or [])
            if lm.get("kind") != "waterfall_cascade"
        ]
        landmark_coords: list[tuple[dict[str, Any], float, float]] = []
        for lm in visible_landmarks:
            raw_lx, raw_ly = to_px(ci, [float(lm["x_km"]), float(lm["y_km"])])
            if lm.get("kind") == "caldera_kiln":
                lx, ly = raw_lx, raw_ly
            else:
                lx, ly = _nudge_clear_icon_pos(
                    raw_lx, raw_ly, ci, avoid_pts, major_road_px, lm_px, water_px, full_w, full_h, max_shift=44.0, road_clear_rad=12, water_clear_rad=9, base_px=base_underlay_px
                )
            _draw_iconic_landmark_emblem(draw, str(lm.get("kind", "")), lx, ly)
            placed_boxes.append((lx - 14.0, ly - 14.0, lx + 14.0, ly + 14.0))
            avoid_pts.append((lx, ly, 24.0))
            landmark_coords.append((lm, lx, ly))

        for n in doc["nodes"]:
            if n["kind"] not in ("dungeon", "hunting_area"):
                continue
            raw_x, raw_y = to_px(ci, [n["x_km"], n["y_km"]])
            nx, ny = _nudge_clear_icon_pos(
                raw_x, raw_y, ci, avoid_pts, major_road_px, lm_px, water_px, full_w, full_h, max_shift=54.0, road_clear_rad=8, water_clear_rad=6, base_px=base_underlay_px
            )
            if n["kind"] == "dungeon":
                pts = [(nx, ny - 7.5), (nx + 7.5, ny), (nx, ny + 7.5), (nx - 7.5, ny)]
                draw.polygon(pts, fill=(142, 78, 204, 248), outline=(24, 14, 38, 255))
                placed_boxes.append((nx - 9.0, ny - 9.0, nx + 9.0, ny + 9.0))
                avoid_pts.append((nx, ny, 16.0))
            else:
                pts = [(nx, ny - 6.0), (nx + 5.6, ny + 4.4), (nx - 5.6, ny + 4.4)]
                draw.polygon(pts, fill=(44, 172, 108, 235), outline=(14, 38, 24, 255))
                placed_boxes.append((nx - 7.5, ny - 7.5, nx + 7.5, ny + 7.5))
                avoid_pts.append((nx, ny, 14.0))

        def crowd_density(t: dict[str, Any]) -> tuple[int, str]:
            tx, ty = town_coords[t["id"]]
            neighbors = sum(
                1 for other in towns
                if other["id"] != t["id"] and math.hypot(town_coords[other["id"]][0] - tx, town_coords[other["id"]][1] - ty) < 220.0
            )
            return (-neighbors, t["id"])

        label_draw_queue: list[dict[str, Any]] = []
        for t in sorted(towns, key=crowd_density):
            nx, ny = town_coords[t["id"]]
            choice = _choose_label_placement(
                draw, nx, ny, t["name"], font_town, ci, placed_boxes, placed_leaders, major_road_px, water_px, full_w, full_h, is_landmark=False
            )
            if choice is not None:
                label_draw_queue.append(choice)
                town_labels_placed += 1
            else:
                town_labels_dropped += 1

        for lm, lx, ly in landmark_coords:
            l_name = str(lm.get("name", ""))
            if not l_name:
                continue
            expected_landmarks += 1
            choice = _choose_label_placement(
                draw, lx, ly, l_name, font_landmark, ci, placed_boxes, placed_leaders, major_road_px, water_px, full_w, full_h, is_landmark=True
            )
            if choice is not None:
                label_draw_queue.append(choice)
                landmark_labels_placed += 1
            else:
                landmark_labels_dropped += 1

        _render_placed_labels(draw, label_draw_queue)

    out_dir.mkdir(parents=True, exist_ok=True)

    def fmt_path(p: Path) -> str:
        try:
            return str(p.relative_to(ROOT))
        except ValueError:
            return str(p.name)

    plate_paths: dict[str, str] = {}
    plate_sha256: dict[str, str] = {}
    for ci, cid in enumerate(targets):
        crop = canvas.crop((ci * CONT_W, 0, (ci + 1) * CONT_W, CONT_H))
        p_out = out_dir / f"{cid}-step5.png"
        crop.save(p_out, format="PNG", optimize=True)
        plate_paths[cid] = fmt_path(p_out)
        plate_sha256[cid] = hashlib.sha256(p_out.read_bytes()).hexdigest()

    canvas_path = out_dir / "three-continents-step5-canvas.png"
    canvas.save(canvas_path, format="PNG", optimize=True)

    # Build framed Atlas presentation sheet (top title bar + 3600x1000 continuous map + bottom legend/scale bar)
    top_h, bot_h, pad = 64, 64, 24
    sheet = Image.new("RGB", (full_w + 2 * pad, full_h + top_h + bot_h), (16, 22, 34))
    sheet.paste(canvas, (pad, top_h))
    sdraw = ImageDraw.Draw(sheet, "RGBA")
    sdraw.rectangle((pad - 2, top_h - 2, pad + full_w + 2, top_h + full_h + 2), outline=(148, 128, 92, 220), width=3)

    sdraw.text(
        (pad, 18),
        f"ATLAS WORLD — STEP 5 CANONICAL 90° TOP-DOWN MAP ART (1:1 VECTOR + DEM REGISTERED · {routes_drawn} ROUTES · {len(bridge_pixel_checks)} BRIDGES)",
        font=font_title,
        fill=(248, 242, 226, 255),
    )
    region_titles = [
        ("VERDANT (SW)", 0),
        ("HEARTHBLOOM BASIN (CENTER)", 1),
        ("THE CLOCKWORK STEPPE (EAST)", 2),
    ]
    for rname, ci in region_titles:
        rx = pad + ci * CONT_W + CONT_W // 2
        tb = sdraw.textbbox((0, 0), rname, font=font_region)
        tw = tb[2] - tb[0]
        sdraw.rectangle((rx - tw // 2 - 14, top_h + 12, rx + tw // 2 + 14, top_h + 44), fill=(16, 22, 34, 175), outline=(214, 192, 146, 180))
        sdraw.text((rx - tw // 2, top_h + 16), rname, font=font_region, fill=(248, 238, 212, 255))

    # Metric scale bar (0 - 2 - 4 km = 400 px at 100 px/km) + visual swatch Legend
    by_bar = top_h + full_h + 22
    sdraw.rectangle((pad, by_bar, pad + 200, by_bar + 10), fill=(246, 232, 196, 255), outline=(80, 66, 46, 255))
    sdraw.rectangle((pad + 200, by_bar, pad + 400, by_bar + 10), fill=(92, 76, 54, 255), outline=(246, 232, 196, 255))
    sdraw.text((pad, by_bar + 14), "0 km", font=font_meta, fill=(228, 222, 208, 255))
    sdraw.text((pad + 190, by_bar + 14), "2 km", font=font_meta, fill=(228, 222, 208, 255))
    sdraw.text((pad + 382, by_bar + 14), "4 km (1 unit = 1m)", font=font_meta, fill=(228, 222, 208, 255))

    lx_cur = pad + 640
    ly_mid = by_bar + 12

    def _draw_legend_text(x_start: int, text: str, fill: tuple[int, int, int, int] = (238, 240, 245, 255)) -> int:
        tb = sdraw.textbbox((0, 0), text, font=font_meta)
        sdraw.text((x_start, ly_mid - (tb[3] - tb[1]) // 2 - tb[1]), text, font=font_meta, fill=fill)
        return x_start + (tb[2] - tb[0]) + 42

    sdraw.line([(lx_cur, ly_mid), (lx_cur + 36, ly_mid)], fill=(48, 28, 12, 255), width=8)
    sdraw.line([(lx_cur, ly_mid), (lx_cur + 36, ly_mid)], fill=(252, 236, 188, 255), width=5)
    sdraw.line([(lx_cur, ly_mid), (lx_cur + 36, ly_mid)], fill=(255, 250, 232, 255), width=2)
    lx_cur = _draw_legend_text(lx_cur + 46, "Inter-Continent Highway")

    sdraw.line([(lx_cur, ly_mid), (lx_cur + 30, ly_mid)], fill=(58, 38, 22, 255), width=5)
    sdraw.line([(lx_cur, ly_mid), (lx_cur + 30, ly_mid)], fill=(224, 204, 166, 255), width=2)
    lx_cur = _draw_legend_text(lx_cur + 40, "Main Road")

    _draw_bridge_icon(sdraw, lx_cur + 12, ly_mid, 0.0, 90.0, 1, underlay_mode, max_half_l=8.5)
    lx_cur = _draw_legend_text(lx_cur + 32, "Bridge")

    sdraw.ellipse((lx_cur, ly_mid - 10, lx_cur + 20, ly_mid + 10), fill=(242, 226, 192, 255), outline=(88, 52, 24, 255), width=2)
    sdraw.rectangle((lx_cur + 6, ly_mid - 4, lx_cur + 14, ly_mid + 4), fill=(198, 82, 48, 255))
    lx_cur = _draw_legend_text(lx_cur + 30, "Town / Settlement")

    _draw_iconic_landmark_emblem(sdraw, "sun_pyramid", lx_cur + 11, ly_mid)
    lx_cur = _draw_legend_text(lx_cur + 32, "Iconic Landmark", fill=(255, 230, 146, 255))

    sdraw.polygon([(lx_cur + 9, ly_mid - 9), (lx_cur + 18, ly_mid), (lx_cur + 9, ly_mid + 9), (lx_cur, ly_mid)], fill=(142, 78, 204, 255), outline=(24, 14, 38, 255))
    lx_cur = _draw_legend_text(lx_cur + 28, "Dungeon")

    sdraw.polygon([(lx_cur + 9, ly_mid - 8), (lx_cur + 17, ly_mid + 7), (lx_cur + 1, ly_mid + 7)], fill=(44, 172, 108, 255), outline=(14, 38, 24, 255))
    _draw_legend_text(lx_cur + 27, "Hunting Area")

    sheet_path = out_dir / "three-continents-step5.png"
    sheet.save(sheet_path, format="PNG", optimize=True)

    # Also save a crisp 1920px preview copy for vision_qa & web preview
    preview_path = out_dir / "three-continents-step5-preview.png"
    prev_h = int(round(sheet.height * (1920.0 / sheet.width)))
    sheet.resize((1920, prev_h), Image.Resampling.LANCZOS).save(preview_path, format="PNG", optimize=True)

    expected_routes = sum(len(d["routes"]) for d in docs)
    expected_bridges = sum(len(r.get("bridge_crossings") or []) for d in docs for r in d["routes"])
    expected_towns = sum(1 for d in docs for n in d["nodes"] if n["kind"] == "town")

    manifest = {
        "schema_version": "5.0.0-step5-map-art",
        "underlay_mode": underlay_mode,
        "continents": targets,
        "px_per_km": PX_PER_KM,
        "continent_plate_px": [CONT_W, CONT_H],
        "supercontinent_canvas_px": [full_w, full_h],
        "framed_sheet_px": [sheet.width, sheet.height],
        "plates": plate_paths,
        "plate_sha256": plate_sha256,
        "stitched_canvas": fmt_path(canvas_path),
        "canvas_sha256": hashlib.sha256(canvas_path.read_bytes()).hexdigest(),
        "stitched_sheet": fmt_path(sheet_path),
        "stitched_sha256": hashlib.sha256(sheet_path.read_bytes()).hexdigest(),
        "preview_png": fmt_path(preview_path),
        "preview_sha256": hashlib.sha256(preview_path.read_bytes()).hexdigest(),
        "verification": {
            "expected_routes": expected_routes,
            "total_routes_rendered": routes_drawn,
            "expected_bridges": expected_bridges,
            "total_bridges_rendered": len(bridge_pixel_checks),
            "unique_bridges_drawn": len(drawn_bridge_pts),
            "expected_towns": expected_towns,
            "total_towns_verified": towns_drawn,
            "town_labels_placed": town_labels_placed,
            "town_labels_dropped": town_labels_dropped,
            "expected_landmarks": expected_landmarks,
            "landmark_labels_placed": landmark_labels_placed,
            "landmark_labels_dropped": landmark_labels_dropped,
            "town_registration_failures": town_reg_failures,
            "max_registration_drift_m": round(max_drift_m, 2),
        },
    }
    manifest_path = out_dir / "three-continents-step5-manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Step 5 Deterministic 90-Degree Top-Down Map Art Renderer.")
    parser.add_argument("--step4-dir", type=Path, default=ROOT / "content/studio/maps/step4")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "content/studio/maps/step5")
    parser.add_argument("--underlay-dir", type=Path, default=None)
    parser.add_argument("--no-underlay", action="store_true")
    args = parser.parse_args(argv)

    try:
        require_step0_1_gate_pass(ORDERED_THREE, layout_order=ORDERED_THREE)
    except Step01GateError as exc:
        print(f"[BLOCKED] {exc}", file=sys.stderr)
        return 1

    try:
        manifest = render_step5_three_continents(
            args.step4_dir,
            args.out_dir,
            underlay_dir=args.underlay_dir,
            use_underlay=not args.no_underlay,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    v = manifest["verification"]
    ok = (
        not v["town_registration_failures"]
        and v["total_routes_rendered"] == v["expected_routes"]
        and v["total_bridges_rendered"] == v["expected_bridges"]
        and v["total_towns_verified"] == v["expected_towns"]
        and v["town_labels_dropped"] == 0
        and v["landmark_labels_dropped"] == 0
        and v["max_registration_drift_m"] <= 8.0
    )
    print(
        f"[{'PASS' if ok else 'FAIL'}] Step 5 90-deg Map Art: canvas={manifest['supercontinent_canvas_px']} "
        f"routes={v['total_routes_rendered']}/{v['expected_routes']} bridges={v['total_bridges_rendered']}/{v['expected_bridges']} "
        f"(drawn={v['unique_bridges_drawn']}) towns={v['total_towns_verified']}/{v['expected_towns']} "
        f"labels=towns:{v['town_labels_placed']}/{v['expected_towns']},landmarks:{v['landmark_labels_placed']}/{v['expected_landmarks']} "
        f"max_drift={v['max_registration_drift_m']}m reg_fail={v['town_registration_failures']} canvas_sha256={manifest['canvas_sha256'][:12]}"
    )
    return refresh_studio_maps_index(args.out_dir) if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
