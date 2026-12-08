#!/usr/bin/env python3
"""Shared deterministic 90-degree top-down landform, macro-zone, hydrology, and iconic-landmark renderer.

Used by BOTH:
  - Step 0-3 Concept Art Faithfulness Gate (pre-road landform/zoning plates)
  - Step 5 Deterministic Map Art Renderer (adds subtle terrain-integrated roads, bridges, towns)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import continent_step0_3_pipeline as s03

W_KM = s03.W_KM
H_KM = s03.H_KM
STEP_KM = s03.STEP_KM
STEP_M = s03.STEP_M
NX = s03.NX
NY = s03.NY
PX_PER_KM = s03.PX_PER_KM  # L0 map resolution; step5_gpt_painterly_pipeline._mlr_frame sets it per plate
CONT_W = int(W_KM * PX_PER_KM)
CONT_H = int(H_KM * PX_PER_KM)

BIOME_ART_PALETTES: dict[str, dict[str, tuple[int, int, int]]] = {
    "continent-04-verdant": {
        "low": (78, 148, 80),
        "mid": (108, 166, 90),
        "high": (132, 160, 96),
        "tree_a": (36, 108, 46),
        "tree_b": (64, 144, 62),
        "rock": (118, 132, 102),
    },
    "continent-01-hearthbloom-basin": {
        "low": (138, 182, 112),
        "mid": (166, 176, 108),
        "high": (214, 126, 74),
        "tree_a": (36, 102, 46),
        "tree_b": (64, 134, 62),
        "rock": (188, 132, 86),
    },
    "continent-02-clockwork-steppe": {
        "low": (192, 168, 110),
        "mid": (198, 154, 98),
        "high": (162, 112, 88),
        "tree_a": (108, 146, 76),
        "tree_b": (142, 162, 84),
        "rock": (138, 100, 96),
    },
}


def get_biome_palette(cid: str) -> dict[str, tuple[int, int, int]]:
    if cid in BIOME_ART_PALETTES:
        return BIOME_ART_PALETTES[cid]
    prof = s03.BIOME_PROFILES[cid]
    low = tuple(int(v) for v in prof["land_rgb"])
    high = tuple(int(v) for v in prof["high_rgb"])
    mid = tuple(int((a + b) * 0.5) for a, b in zip(low, high))
    return {
        "low": low,
        "mid": mid,
        "high": high,
        "tree_a": (max(20, low[0] - 32), max(20, low[1] - 24), max(20, low[2] - 28)),
        "tree_b": (max(20, low[0] - 12), max(20, low[1] - 8), max(20, low[2] - 14)),
        "rock": (max(30, high[0] - 18), max(30, high[1] - 18), max(30, high[2] - 12)),
    }


def lerp_rgb(
    a: tuple[float, float, float],
    b: tuple[float, float, float],
    t: float,
) -> tuple[float, float, float]:
    u = max(0.0, min(1.0, t))
    return (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u)


def _point_in_poly_fast(x: float, y: float, poly: list[list[float]]) -> bool:
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def _jitter_polygon(
    pts: list[tuple[float, float]],
    seed_key: str,
    amp_px: float = 12.0,
    subdiv: int = 3,
) -> list[tuple[float, float]]:
    seed = int(hashlib.sha256(seed_key.encode()).hexdigest()[:8], 16)
    rng = random.Random(seed)
    out: list[tuple[float, float]] = []
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        dx, dy = x1 - x0, y1 - y0
        seg_l = max(1.0, math.hypot(dx, dy))
        nx, ny = -dy / seg_l, dx / seg_l
        for s in range(subdiv):
            t = s / subdiv
            bx, by = x0 + dx * t, y0 + dy * t
            wob = (math.sin(t * math.pi) * rng.uniform(-amp_px, amp_px)) if s > 0 else rng.uniform(-amp_px * 0.35, amp_px * 0.35)
            out.append((bx + nx * wob, by + ny * wob))
    return out


def _build_irregular_canyon_poly(
    pts_px: list[tuple[float, float]],
    half_w_px: float,
    seed_key: str,
) -> list[tuple[float, float]]:
    seed = int(hashlib.sha256(seed_key.encode()).hexdigest()[:8], 16)
    rng = random.Random(seed)
    dense: list[tuple[float, float]] = []
    for i in range(len(pts_px) - 1):
        x0, y0 = pts_px[i]
        x1, y1 = pts_px[i + 1]
        for s in range(4):
            t = s / 4.0
            dense.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t))
    dense.append(pts_px[-1])

    left_bank, right_bank = [], []
    for i, (x, y) in enumerate(dense):
        p0 = dense[max(0, i - 1)]
        p1 = dense[min(len(dense) - 1, i + 1)]
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        L = max(1.0, math.hypot(dx, dy))
        nx, ny = -dy / L, dx / L
        w_l = half_w_px * (0.72 + 0.56 * rng.random())
        w_r = half_w_px * (0.72 + 0.56 * rng.random())
        left_bank.append((x + nx * w_l, y + ny * w_l))
        right_bank.append((x - nx * w_r, y - ny * w_r))
    return left_bank + list(reversed(right_bank))


def build_land_and_water_masks(
    docs: list[dict[str, Any]],
) -> tuple[Image.Image, Image.Image, Image.Image]:
    n_cont = len(docs)
    full_w, full_h = n_cont * CONT_W, CONT_H
    land_mask = Image.new("L", (full_w, full_h), 0)
    water_mask = Image.new("L", (full_w, full_h), 0)
    delta_mask = Image.new("L", (full_w, full_h), 0)
    lm_draw = ImageDraw.Draw(land_mask)
    wm_draw = ImageDraw.Draw(water_mask)
    dm_draw = ImageDraw.Draw(delta_mask)

    def to_px(ci: int, pt: list[float]) -> tuple[float, float]:
        return (ci * CONT_W + pt[0] * PX_PER_KM, pt[1] * PX_PER_KM)

    for ci, doc in enumerate(docs):
        lm_draw.polygon([to_px(ci, p) for p in doc["landmass_km"]], fill=255)
        for isl in doc.get("islands_km") or []:
            lm_draw.polygon([to_px(ci, p) for p in isl], fill=255)
        for disl in doc.get("delta_islands_km") or []:
            poly = [to_px(ci, p) for p in disl]
            lm_draw.polygon(poly, fill=255)
            dm_draw.polygon(poly, fill=255)
        for h in doc["hydrology"]:
            if h.get("banks_polygon_km"):
                wm_draw.polygon([to_px(ci, p) for p in h["banks_polygon_km"]], fill=255)
            elif h.get("kind") == "lake" and h.get("polygon_km"):
                wm_draw.polygon([to_px(ci, p) for p in h["polygon_km"]], fill=255)

    # Clip river/lake mask strictly inside land_mask (zero river spokes protruding into open ocean!)
    water_mask = ImageChops.multiply(water_mask, land_mask)
    # Vegetated delta islands sit cleanly above delta water so branching channels wrap around them
    water_mask = ImageChops.subtract(water_mask, delta_mask)
    return land_mask, water_mask, delta_mask


def build_stitched_terrain(
    cids: list[str],
    docs: list[dict[str, Any]],
    dems: list[list[list[float]]],
    land_mask: Image.Image,
) -> Image.Image:
    import biome_field as bf

    n_cont = len(cids)
    full_w = n_cont * CONT_W
    full_h = CONT_H

    layout = [(cid, ci * W_KM, 0.0) for ci, cid in enumerate(cids)]
    dists_db = {
        json.loads(p.read_text(encoding="utf-8"))["id"]: json.loads(p.read_text(encoding="utf-8"))
        for p in (ROOT / "content/studio/districts").rglob("*.json")
    }
    biome_img, _, _ = bf.render_continuous_biome_field(
        layout,
        docs,
        dems,
        dists_db,
        px_per_km=20,
        sigma_km=2.35,
    )
    terrain_hi = biome_img.resize((full_w, full_h), Image.Resampling.BICUBIC)

    # Bathymetric ocean + bright turquoise shoals + crisp white seafoam
    deep_sea = Image.new("RGB", (full_w, full_h), (22, 66, 94))
    mid_sea = Image.new("RGB", (full_w, full_h), (36, 114, 136))
    shoal_sea = Image.new("RGB", (full_w, full_h), (74, 178, 186))
    foam_sea = Image.new("RGB", (full_w, full_h), (222, 246, 248))

    blur_wide = land_mask.filter(ImageFilter.GaussianBlur(radius=42))
    blur_mid = land_mask.filter(ImageFilter.GaussianBlur(radius=14))
    blur_foam = land_mask.filter(ImageFilter.GaussianBlur(radius=3.2))

    canvas = Image.composite(mid_sea, deep_sea, blur_wide)
    canvas = Image.composite(shoal_sea, canvas, blur_mid)
    canvas = Image.composite(foam_sea, canvas, blur_foam)
    canvas = Image.composite(terrain_hi, canvas, land_mask)
    return canvas


def _draw_fullres_landforms(
    canvas: Image.Image,
    docs: list[dict[str, Any]],
    land_mask: Image.Image,
) -> Image.Image:
    full_w, full_h = canvas.size
    overlay = Image.new("RGBA", (full_w, full_h), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay, "RGBA")

    def to_px(ci: int, x_km: float, y_km: float) -> tuple[float, float]:
        return (ci * CONT_W + x_km * PX_PER_KM, y_km * PX_PER_KM)

    for ci, doc in enumerate(docs):
        # 1. Stepped plateau terraces & mesas (crisp cliff-drop shadows + sunlit upper rims)
        for pt in doc.get("plateau_terraces") or []:
            raw_poly = [to_px(ci, p[0], p[1]) for p in pt["poly_km"]]
            jpoly = _jitter_polygon(raw_poly, f"{doc['vector_continent_id']}:{pt['id']}", amp_px=15.0, subdiv=3)
            sh_poly = [(x + 11, y + 14) for x, y in jpoly]
            rim_rgb = tuple(int(v) for v in pt.get("rim_rgb", [110, 78, 86]))
            elev_rgb = tuple(int(v) for v in pt.get("elev_rgb", [180, 146, 102]))
            odraw.polygon(sh_poly, fill=(rim_rgb[0] // 2, rim_rgb[1] // 2, rim_rgb[2] // 2, 185))
            odraw.polygon(jpoly, fill=(elev_rgb[0], elev_rgb[1], elev_rgb[2], 195), outline=(rim_rgb[0], rim_rgb[1], rim_rgb[2], 245))
            # Multi-tier inner stepped bench line for clear top-down elevation hierarchy
            cx = sum(p[0] for p in jpoly) / len(jpoly)
            cy = sum(p[1] for p in jpoly) / len(jpoly)
            inner = [(cx + (x - cx) * 0.85, cy + (y - cy) * 0.85) for x, y in jpoly]
            odraw.polygon(inner, fill=(min(255, elev_rgb[0] + 16), min(255, elev_rgb[1] + 16), min(255, elev_rgb[2] + 10), 125), outline=(min(255, elev_rgb[0] + 42), min(255, elev_rgb[1] + 36), min(255, elev_rgb[2] + 24), 195))

        # 1b. Full-res circular orange mountain crater rims (enclosing turquoise crater lakes)
        for cb in doc.get("crater_basins") or []:
            cx_c, cy_c = to_px(ci, float(cb["center_km"][0]), float(cb["center_km"][1]))
            rx_c = float(cb["inner_rx_km"]) * PX_PER_KM
            ry_c = float(cb["inner_ry_km"]) * PX_PER_KM
            cr_rgb = tuple(int(v) for v in cb.get("color_rgb", [226, 126, 70]))
            for scale, alpha, col in (
                (1.75, 145, (112, 62, 42)),
                (1.52, 205, (cr_rgb[0] - 22, cr_rgb[1] - 18, cr_rgb[2] - 10)),
                (1.26, 225, cr_rgb),
                (1.06, 185, (min(255, cr_rgb[0] + 26), min(255, cr_rgb[1] + 26), min(255, cr_rgb[2] + 18))),
            ):
                ring_pts = [
                    (
                        cx_c + math.cos(k * 2.0 * math.pi / 36.0) * rx_c * scale,
                        cy_c + math.sin(k * 2.0 * math.pi / 36.0) * ry_c * scale,
                    )
                    for k in range(36)
                ]
                jring = _jitter_polygon(ring_pts, f"{doc['vector_continent_id']}:{cb['id']}:{scale}", amp_px=7.0, subdiv=2)
                odraw.polygon(jring, fill=(max(0, col[0]), max(0, col[1]), max(0, col[2]), alpha), outline=(92, 48, 34, 175))

        # 1c. Interwoven shallow turquoise tidal channels inside mangrove wetlands
        for mz in doc.get("macro_zones") or []:
            if mz["kind"] == "mangrove_wetland":
                xs = [p[0] for p in mz["poly_km"]]
                ys = [p[1] for p in mz["poly_km"]]
                rng_m = random.Random(20261130 + ci * 73)
                for _ in range(18):
                    x0 = rng_m.uniform(min(xs) + 0.3, max(xs) - 0.3)
                    y0 = rng_m.uniform(min(ys) + 0.2, max(ys) - 0.6)
                    pts_ch = [to_px(ci, x0, y0)]
                    cx_m, cy_m = x0, y0
                    for _s in range(4):
                        cx_m += rng_m.uniform(-0.45, 0.55)
                        cy_m += rng_m.uniform(0.18, 0.48)
                        pts_ch.append(to_px(ci, cx_m, cy_m))
                    odraw.line(pts_ch, fill=(56, 192, 200, 175), width=rng_m.randint(8, 16), joint="curve")

        # 2. Soft organic rocky ridge bands (gentle hillshade mass — no hard breadstick slabs)
        for er in doc.get("escarpment_ridges") or []:
            pts = [to_px(ci, p[0], p[1]) for p in er["pts"]]
            if len(pts) >= 2:
                w_px = float(er["width_km"]) * PX_PER_KM * 0.55
                rock_poly = _build_irregular_canyon_poly(pts, w_px, f"{doc['vector_continent_id']}:{er['id']}")
                er_rgb = tuple(int(v) for v in er.get("color_rgb", [162, 152, 136]))
                odraw.polygon(rock_poly, fill=(er_rgb[0], er_rgb[1], er_rgb[2], 78))

        # 3. Patterned agricultural fields at full crisp 1200x1000 resolution
        for mz in doc.get("macro_zones") or []:
            if mz["kind"] == "patterned_fields":
                xs = [p[0] for p in mz["poly_km"]]
                ys = [p[1] for p in mz["poly_km"]]
                rng_f = random.Random(20261130 + ci * 31)
                palette_f = [
                    (206, 186, 94, 175),
                    (178, 182, 92, 175),
                    (222, 174, 88, 175),
                    (144, 172, 88, 175),
                    (194, 162, 86, 175),
                ]
                y_cur = min(ys)
                row_i = 0
                while y_cur < max(ys) - 0.15:
                    h_km = rng_f.uniform(0.28, 0.44)
                    x_cur = min(xs) + (0.14 if row_i % 2 else 0.0)
                    while x_cur < max(xs) - 0.15:
                        w_km = rng_f.uniform(0.36, 0.58)
                        cx_f, cy_f = x_cur + w_km * 0.5, y_cur + h_km * 0.5
                        if _point_in_poly_fast(cx_f, cy_f, mz["poly_km"]):
                            p0 = to_px(ci, x_cur + 0.02, y_cur + 0.02)
                            p1 = to_px(ci, x_cur + w_km - 0.02, y_cur + h_km - 0.02)
                            fcol = palette_f[rng_f.randrange(len(palette_f))]
                            odraw.rectangle((p0[0], p0[1], p1[0], p1[1]), fill=fcol, outline=(86, 112, 54, 195), width=2)
                            # Subtle crop furrow lines inside each field parcel
                            for fi in range(1, 4):
                                fy = p0[1] + (p1[1] - p0[1]) * (fi / 4.0)
                                odraw.line([(p0[0] + 3, fy), (p1[0] - 3, fy)], fill=(124, 118, 64, 95), width=1)
                        x_cur += w_km
                    y_cur += h_km
                    row_i += 1

        # 4. Broad irregular branching canyon gorges (jagged cliff walls + deep recessed floor)
        for cg in doc.get("canyon_gorges") or []:
            pts = [to_px(ci, p[0], p[1]) for p in cg["pts"]]
            if len(pts) >= 2:
                hw_px = max(18.0, float(cg["half_width_km"]) * PX_PER_KM * 1.15)
                outer_poly = _build_irregular_canyon_poly(pts, hw_px * 1.35, f"{doc['vector_continent_id']}:{cg['id']}:outer")
                inner_poly = _build_irregular_canyon_poly(pts, hw_px * 0.78, f"{doc['vector_continent_id']}:{cg['id']}:inner")
                rim_rgb = tuple(int(v) for v in cg.get("rim_rgb", [108, 76, 98]))
                flr_rgb = tuple(int(v) for v in cg.get("floor_rgb", [126, 102, 88]))
                odraw.polygon(outer_poly, fill=(rim_rgb[0], rim_rgb[1], rim_rgb[2], 215), outline=(228, 192, 138, 175))
                odraw.polygon(inner_poly, fill=(flr_rgb[0], flr_rgb[1], flr_rgb[2], 225), outline=(64, 44, 58, 215))

    # Clip all landform overlays cleanly inside land_mask so nothing bleeds into open sea
    ov_alpha = ImageChops.multiply(overlay.split()[3], land_mask)
    overlay.putalpha(ov_alpha)
    out = canvas.convert("RGBA")
    out.alpha_composite(overlay)
    return out.convert("RGB")


def draw_iconic_landmarks(
    draw: ImageDraw.ImageDraw,
    docs: list[dict[str, Any]],
) -> None:
    def to_px(ci: int, x_km: float, y_km: float) -> tuple[float, float]:
        return (ci * CONT_W + x_km * PX_PER_KM, y_km * PX_PER_KM)

    for ci, doc in enumerate(docs):
        for lm in doc.get("iconic_landmarks") or []:
            cx, cy = to_px(ci, float(lm["x_km"]), float(lm["y_km"]))
            r = float(lm.get("radius_km", 0.5)) * PX_PER_KM
            ang = math.radians(float(lm.get("angle_deg", 0.0)))
            kind = lm["kind"]

            if kind == "sun_pyramid":
                # Broad elevated precinct terrace + projecting southern stair axis + stepped golden ziggurat
                draw.rectangle((cx - r * 1.15 + 6, cy - r * 0.92 + 6, cx + r * 1.15 + 6, cy + r * 0.92 + 6), fill=(32, 34, 20, 125))
                draw.rectangle((cx - r * 1.15, cy - r * 0.92, cx + r * 1.15, cy + r * 0.92), fill=(154, 146, 98, 225), outline=(92, 78, 44, 245), width=3)
                # Projecting grand south ceremonial stairway
                draw.rectangle((cx - r * 0.18, cy + r * 0.45, cx + r * 0.18, cy + r * 1.25), fill=(224, 196, 122, 245), outline=(108, 82, 38, 250), width=2)
                for st in range(1, 6):
                    sy = cy + r * (0.55 + st * 0.12)
                    draw.line([(cx - r * 0.15, sy), (cx + r * 0.15, sy)], fill=(124, 94, 44, 210), width=2)
                for step_i, frac in enumerate((0.76, 0.58, 0.42, 0.28, 0.15)):
                    s = r * frac
                    sh = 5 - step_i
                    draw.rectangle((cx - s + sh, cy - s + sh, cx + s + sh, cy + s + sh), fill=(36, 28, 16, 125))
                    col = (204 + step_i * 10, 166 + step_i * 12, 86 + step_i * 12, 248)
                    draw.rectangle((cx - s, cy - s, cx + s, cy + s), fill=col, outline=(108, 80, 36, 255), width=2)
                draw.ellipse((cx - r * 0.12, cy - r * 0.12, cx + r * 0.12, cy + r * 0.12), fill=(255, 244, 174, 255), outline=(182, 132, 34, 255), width=2)

            elif kind == "colossal_banyan":
                # Forest clearing + radiating buttress roots + irregular organic multi-lobed giant canopy (NO target circles!)
                draw.ellipse((cx - r * 1.12, cy - r * 1.05, cx + r * 1.12, cy + r * 1.05), fill=(118, 152, 78, 115))
                rng_b = random.Random(404 + ci)
                for k in range(11):
                    a = k * (2.0 * math.pi / 11.0) + rng_b.uniform(-0.14, 0.14)
                    rl = r * rng_b.uniform(0.95, 1.25)
                    draw.line([(cx, cy), (cx + math.cos(a) * rl, cy + math.sin(a) * rl)], fill=(84, 64, 38, 210), width=7)
                # Irregular organic overlapping canopy lobes
                for k in range(14):
                    a = k * (2.0 * math.pi / 14.0) + rng_b.uniform(-0.18, 0.18)
                    dist = r * rng_b.uniform(0.28, 0.62)
                    lr = r * rng_b.uniform(0.28, 0.44)
                    lx, ly = cx + math.cos(a) * dist, cy + math.sin(a) * dist
                    draw.ellipse((lx - lr + 5, ly - lr + 6, lx + lr + 5, ly + lr + 6), fill=(14, 34, 18, 115))
                    draw.ellipse((lx - lr, ly - lr, lx + lr, ly + lr), fill=(32 + (k % 3) * 14, 118 + (k % 4) * 12, 48 + (k % 3) * 8, 238), outline=(20, 74, 32, 195), width=2)
                for k in range(6):
                    a = k * (2.0 * math.pi / 6.0) + 0.4
                    lx, ly = cx + math.cos(a) * r * 0.24, cy + math.sin(a) * r * 0.24
                    lr = r * 0.26
                    draw.ellipse((lx - lr, ly - lr, lx + lr, ly + lr), fill=(88, 178, 78, 225))

            elif kind == "harbor_docks":
                # Substantial shore-connected waterfront stone quay + harbor settlement + radiating piers + breakwater
                ca, sa = math.cos(ang), math.sin(ang)
                draw.rectangle((cx - r * 0.92, cy - r * 0.42, cx + r * 0.92, cy - r * 0.04), fill=(198, 178, 142, 245), outline=(98, 68, 42, 255), width=2)
                # Waterfront warehouse & guild roofs along the quay
                for b_i in range(-3, 4):
                    bx = cx + b_i * r * 0.23
                    by = cy - r * 0.30
                    draw.rectangle((bx - 9, by - 7, bx + 9, by + 6), fill=(192, 92, 54, 245), outline=(82, 42, 24, 250), width=1)
                # Multiple projecting timber piers into sheltered water
                for p_i in range(-3, 4):
                    px0 = cx + p_i * r * 0.24
                    py0 = cy - r * 0.04
                    pl = r * (0.68 if p_i % 2 == 0 else 0.48)
                    draw.line([(px0, py0), (px0 + p_i * 4, py0 + pl)], fill=(112, 74, 38, 250), width=7)
                    draw.line([(px0, py0), (px0 + p_i * 4, py0 + pl)], fill=(214, 178, 128, 250), width=4)
                draw.arc((cx - r * 1.05, cy - r * 0.45, cx + r * 1.05, cy + r * 0.95), start=15, end=165, fill=(168, 148, 118, 230), width=8)

            elif kind == "waterfall_cascade":
                ca, sa = math.cos(ang), math.sin(ang)
                rng_w = random.Random(int(cx * 17 + cy * 11))
                for k in range(5):
                    off = (k - 2) * r * 0.14
                    lx = cx + sa * off + rng_w.uniform(-2.0, 2.0)
                    ly = cy - ca * off + rng_w.uniform(-2.0, 2.0)
                    w_len = r * rng_w.uniform(0.32, 0.56)
                    draw.line([(lx - ca * w_len, ly - sa * w_len), (lx + ca * w_len, ly + sa * w_len)], fill=(232, 248, 252, 165), width=2)
                draw.ellipse((cx - r * 0.36, cy - r * 0.32, cx + r * 0.36, cy + r * 0.32), fill=(214, 244, 248, 125))

            elif kind == "hilltop_citadel":
                # Multi-building fortified hilltop town (irregular walled compound + clustered terracotta roofs)
                pts_wall = [(cx + math.cos(k * math.pi / 4.0) * r * (0.95 if k % 2 == 0 else 0.78), cy + math.sin(k * math.pi / 4.0) * r * 0.78) for k in range(8)]
                sh_wall = [(x + 5, y + 6) for x, y in pts_wall]
                draw.polygon(sh_wall, fill=(42, 30, 22, 125))
                draw.polygon(pts_wall, fill=(214, 198, 168, 240), outline=(112, 82, 54, 255))
                # Clustered buildings inside citadel walls
                for bx, by, bw, bh in ((-0.42, -0.28, 0.24, 0.18), (0.14, -0.32, 0.26, 0.18), (-0.48, 0.08, 0.22, 0.20), (0.18, 0.08, 0.24, 0.20), (-0.12, -0.14, 0.24, 0.26)):
                    draw.rectangle((cx + bx * r, cy + by * r, cx + (bx + bw) * r, cy + (by + bh) * r), fill=(196, 86, 52, 248), outline=(92, 44, 24, 250), width=2)

            elif kind == "settlement_cluster":
                # Organic regional town/village footprint (plaza + clustered gabled roofs)
                draw.ellipse((cx - r * 0.78, cy - r * 0.65, cx + r * 0.78, cy + r * 0.65), fill=(196, 178, 142, 175))
                rng_s = random.Random(int(cx * 13 + cy * 7))
                for _ in range(9):
                    ox = rng_s.uniform(-0.55, 0.45) * r
                    oy = rng_s.uniform(-0.48, 0.40) * r
                    bw = rng_s.uniform(0.16, 0.26) * r
                    bh = rng_s.uniform(0.14, 0.22) * r
                    draw.rectangle((cx + ox + 2, cy + oy + 2, cx + ox + bw + 2, cy + oy + bh + 2), fill=(36, 26, 18, 110))
                    draw.rectangle((cx + ox, cy + oy, cx + ox + bw, cy + oy + bh), fill=(192, 92, 56, 242), outline=(88, 44, 26, 245), width=1)

            elif kind == "golden_tree":
                # Irregular multi-lobed luminous golden sanctuary tree crown (no flat disk!)
                rng_g = random.Random(909 + ci)
                for k in range(9):
                    a = k * (2.0 * math.pi / 9.0) + rng_g.uniform(-0.2, 0.2)
                    lx, ly = cx + math.cos(a) * r * 0.45, cy + math.sin(a) * r * 0.45
                    lr = r * rng_g.uniform(0.32, 0.46)
                    draw.ellipse((lx - lr + 4, ly - lr + 5, lx + lr + 4, ly + lr + 5), fill=(48, 34, 16, 115))
                    draw.ellipse((lx - lr, ly - lr, lx + lr, ly + lr), fill=(224 + (k % 2) * 18, 174 + (k % 3) * 14, 48 + (k % 2) * 18, 238), outline=(146, 98, 24, 210), width=2)
                draw.ellipse((cx - r * 0.34, cy - r * 0.34, cx + r * 0.34, cy + r * 0.34), fill=(252, 224, 112, 245))

            elif kind == "rock_outcrops":
                for k in range(8):
                    a = ang + k * (2.0 * math.pi / 8.0)
                    ox, oy = cx + math.cos(a) * r * 0.78, cy + math.sin(a) * r * 0.64
                    rr = r * (0.24 if k % 2 == 0 else 0.16)
                    draw.ellipse((ox - rr + 3, oy - rr + 4, ox + rr + 3, oy + rr + 4), fill=(34, 26, 28, 125))
                    draw.ellipse((ox - rr, oy - rr, ox + rr, oy + rr), fill=(172, 136, 108, 240), outline=(92, 68, 58, 245), width=2)

            elif kind in ("clockwork_ring", "clockwork_gear"):
                rng_c = random.Random(int(cx * 31 + cy * 17))
                pts_ruin = [
                    (cx + math.cos(ang + k * math.pi / 6.0) * r * rng_c.uniform(0.62, 0.84),
                     cy + math.sin(ang + k * math.pi / 6.0) * r * rng_c.uniform(0.62, 0.84))
                    for k in range(12)
                ]
                draw.polygon([(x + 3, y + 4) for x, y in pts_ruin], fill=(42, 32, 28, 80))
                draw.polygon(pts_ruin, fill=(162, 138, 102, 165), outline=(118, 92, 64, 175))
                draw.ellipse((cx - r * 0.34, cy - r * 0.34, cx + r * 0.34, cy + r * 0.34), fill=(138, 120, 92, 160), outline=(172, 144, 102, 170), width=2)

            elif kind == "terraced_ruins":
                rng_r = random.Random(int(cx * 23 + cy * 19))
                pts_outer = [
                    (cx + math.cos(ang + k * math.pi / 4.0) * r * rng_r.uniform(0.72, 0.95),
                     cy + math.sin(ang + k * math.pi / 4.0) * r * rng_r.uniform(0.55, 0.78))
                    for k in range(8)
                ]
                draw.polygon([(x + 4, y + 5) for x, y in pts_outer], fill=(46, 36, 30, 85))
                draw.polygon(pts_outer, fill=(176, 152, 118, 175), outline=(118, 94, 72, 185))
                pts_inner = [
                    (cx + math.cos(ang + k * math.pi / 3.0) * r * rng_r.uniform(0.36, 0.52),
                     cy + math.sin(ang + k * math.pi / 3.0) * r * rng_r.uniform(0.28, 0.44))
                    for k in range(6)
                ]
                draw.polygon(pts_inner, fill=(192, 168, 132, 185), outline=(126, 102, 78, 190))

            elif kind == "viaduct_span":
                ca, sa = math.cos(ang), math.sin(ang)
                half_l = r * 1.18
                half_w = 12.0
                corners = [
                    (cx + dx * ca - dy * sa, cy + dx * sa + dy * ca)
                    for dx, dy in ((-half_l, -half_w), (half_l, -half_w), (half_l, half_w), (-half_l, half_w))
                ]
                shadow = [(x + 8, y + 10) for x, y in corners]
                draw.polygon(shadow, fill=(24, 18, 26, 175))
                draw.polygon(corners, fill=(218, 186, 134, 255), outline=(98, 64, 34, 255))
                # Center roadway stripe + arched support piers
                draw.line([(cx - half_l * ca, cy - half_l * sa), (cx + half_l * ca, cy + half_l * sa)], fill=(246, 228, 184, 240), width=5)
                for t_off in (-0.72, -0.36, 0.0, 0.36, 0.72):
                    px_p = cx + t_off * half_l * ca
                    py_p = cy + t_off * half_l * sa
                    draw.ellipse((px_p - 5.5, py_p - 5.5, px_p + 5.5, py_p + 5.5), fill=(154, 108, 62, 255), outline=(246, 222, 168, 255), width=2)


def render_base_landform_canvas(
    cids: list[str],
    docs: list[dict[str, Any]],
    dems: list[list[list[float]]],
    road_clear_mask: Image.Image | None = None,
) -> tuple[Image.Image, Image.Image, Image.Image]:
    n_cont = len(cids)
    full_w, full_h = n_cont * CONT_W, CONT_H
    land_mask, water_mask, delta_mask = build_land_and_water_masks(docs)

    canvas = build_stitched_terrain(cids, docs, dems, land_mask)
    canvas = _draw_fullres_landforms(canvas, docs, land_mask)

    # Vivid turquoise watercolor rivers & lakes
    river_bank_blur = water_mask.filter(ImageFilter.GaussianBlur(radius=4.0))
    bank_tint = Image.new("RGB", (full_w, full_h), (74, 118, 98))
    canvas = Image.composite(bank_tint, canvas, ImageChops.multiply(river_bank_blur, land_mask))
    shallow_water = Image.new("RGB", (full_w, full_h), (64, 202, 210))
    deep_water = Image.new("RGB", (full_w, full_h), (26, 134, 158))
    core_mask = water_mask.filter(ImageFilter.MinFilter(5)).filter(ImageFilter.GaussianBlur(radius=2.0))
    canvas = Image.composite(shallow_water, canvas, water_mask)
    canvas = Image.composite(deep_water, canvas, core_mask)

    # Vegetated delta islands rendered as lush emerald-green marsh/forest islands inside the branching delta
    delta_green = Image.new("RGB", (full_w, full_h), (72, 146, 74))
    canvas = Image.composite(delta_green, canvas, delta_mask)

    # Organic macro-zone-driven canopy clusters (connected dense forest masses, zero uniform polka-dot scatter)
    lm_px = land_mask.load()
    wm_px = water_mask.load()
    rm_px = road_clear_mask.load() if road_clear_mask is not None else None
    draw = ImageDraw.Draw(canvas, "RGBA")
    rng = random.Random(2026113005)

    for ci, (cid, doc) in enumerate(zip(cids, docs)):
        pal = get_biome_palette(cid)
        dem = dems[ci]
        mzones = doc.get("macro_zones") or []
        base_samples = 4200 if cid == "continent-04-verdant" else (3600 if cid == "continent-01-hearthbloom-basin" else 1400)
        for _ in range(base_samples):
            lx = rng.uniform(0.10 * s03.SCALE, W_KM - 0.10 * s03.SCALE)
            ly = rng.uniform(0.10 * s03.SCALE, H_KM - 0.10 * s03.SCALE)
            px_x = int(ci * CONT_W + lx * PX_PER_KM)
            px_y = int(ly * PX_PER_KM)
            if lm_px[px_x, px_y] < 200 or wm_px[px_x, px_y] > 30:
                continue
            if rm_px is not None and rm_px[px_x, px_y] > 30:
                continue

            z = s03.sample_grid(dem, lx, ly)
            density = 0.15
            tc_a, tc_b = pal["tree_a"], pal["tree_b"]
            z_kind = "default"
            for mz in mzones:
                if _point_in_poly_fast(lx, ly, mz["poly_km"]):
                    density = float(mz.get("tree_density", 0.30))
                    tc_a = tuple(int(v) for v in mz.get("tree_rgb_a", tc_a))
                    tc_b = tuple(int(v) for v in mz.get("tree_rgb_b", tc_b))
                    z_kind = mz["kind"]
                    break

            if z > 255.0 * s03.SCALE:
                if rng.random() > 0.18:
                    continue
                r = rng.uniform(4.0, 8.2)
                rc = pal["rock"]
                draw.ellipse((px_x - r + 2, px_y - r + 2, px_x + r + 2, px_y + r + 2), fill=(28, 20, 22, 75))
                draw.ellipse((px_x - r, px_y - r, px_x + r, px_y + r), fill=(rc[0], rc[1], rc[2], 200))
                continue

            if rng.random() > min(1.0, density):
                continue

            if z_kind in ("dense_forest", "mangrove_wetland"):
                # Multi-lobe overlapping canopy cluster for continuous dense jungle/forest mass
                r0 = rng.uniform(7.5, 14.5)
                tc = tc_a if rng.random() < 0.55 else tc_b
                draw.ellipse((px_x - r0 + 3, px_y - r0 + 3, px_x + r0 + 3, px_y + r0 + 3), fill=(14, 28, 16, 85))
                draw.ellipse((px_x - r0, px_y - r0, px_x + r0, px_y + r0), fill=(tc[0], tc[1], tc[2], 235))
                draw.ellipse((px_x - r0 * 0.55, px_y - r0 * 0.55, px_x + r0 * 0.25, px_y + r0 * 0.25), fill=(min(255, tc[0] + 26), min(255, tc[1] + 30), min(255, tc[2] + 18), 165))
            elif z_kind == "bamboo_valley":
                # Clustered golden-green bamboo tufts (elongated overlapping stalks)
                r0 = rng.uniform(5.0, 10.5)
                tc = tc_a if rng.random() < 0.45 else tc_b
                draw.ellipse((px_x - r0 * 1.15, px_y - r0 * 0.72, px_x + r0 * 1.15, px_y + r0 * 0.72), fill=(tc[0], tc[1], tc[2], 225))
                draw.ellipse((px_x - r0 * 0.6, px_y - r0 * 0.4, px_x + r0 * 0.3, px_y + r0 * 0.2), fill=(min(255, tc[0] + 34), min(255, tc[1] + 32), min(255, tc[2] + 14), 175))
            else:
                r0 = rng.uniform(4.0, 7.8)
                tc = tc_a if rng.random() < 0.5 else tc_b
                draw.ellipse((px_x - r0 + 2, px_y - r0 + 2, px_x + r0 + 2, px_y + r0 + 2), fill=(18, 28, 18, 70))
                draw.ellipse((px_x - r0, px_y - r0, px_x + r0, px_y + r0), fill=(tc[0], tc[1], tc[2], 215))

    draw_iconic_landmarks(draw, docs)
    return canvas, land_mask, water_mask


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render Step 0-3 Concept Art Gate landform plates (pre-road)")
    parser.add_argument("--out-dir", type=Path, default=Path("/tmp/step0_3_concept_gate"))
    parser.add_argument(
        "--continents",
        nargs="+",
        default=[
            "continent-04-verdant",
            "continent-01-hearthbloom-basin",
            "continent-02-clockwork-steppe",
        ],
    )
    args = parser.parse_args(argv)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    dist_files = list((ROOT / "content/studio/districts").rglob("*.json"))
    node_files = list((ROOT / "content/studio/nodes").rglob("*.json"))
    all_dists = {json.loads(p.read_text(encoding="utf-8"))["id"]: json.loads(p.read_text(encoding="utf-8")) for p in dist_files}
    all_nodes = {json.loads(p.read_text(encoding="utf-8"))["id"]: json.loads(p.read_text(encoding="utf-8")) for p in node_files}

    docs, dems = [], []
    for cid in args.continents:
        doc, dem, _, _ = s03.generate_continent(cid, all_dists, all_nodes)
        docs.append(doc)
        dems.append(dem)

    canvas, _, _ = render_base_landform_canvas(args.continents, docs, dems, road_clear_mask=None)
    stitched_path = args.out_dir / "three-continents-step0_3-gate.png"
    canvas.save(stitched_path, format="PNG", optimize=True)
    for ci, cid in enumerate(args.continents):
        plate = canvas.crop((ci * CONT_W, 0, (ci + 1) * CONT_W, CONT_H))
        plate_path = args.out_dir / f"{cid}-step0_3.png"
        plate.save(plate_path, format="PNG", optimize=True)
        print(f"wrote {plate_path} ({plate.size[0]}x{plate.size[1]})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
