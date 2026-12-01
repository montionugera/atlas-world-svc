#!/usr/bin/env python3
"""Data-driven 2D Continuous Biome Field (shared by Step 0-4, Step 5, Viewer & Godot 4.7).

Reads canonical biome definitions from `content/biomes.json` and real district geography
from `content/studio/districts/*.json`, computing a smooth 2D domain-warped continuous
biome + DEM hillshade field scoped by `connectivity_group` (zero vertical seams across
connected mainland borders, zero cross-ocean bleed onto isolated island continents).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
BIOMES_PATH = ROOT / "content/biomes.json"


def load_biome_catalog(path: Path = BIOMES_PATH) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def resolve_district_biome_id(
    district_doc: dict[str, Any] | None,
    continent_id: str,
    catalog: dict[str, Any],
) -> str:
    geo = (district_doc or {}).get("geography") or {}
    bid = geo.get("biome_id")
    if bid and bid in catalog["biomes"]:
        return str(bid)
    default_bid = (catalog.get("continent_defaults") or {}).get(continent_id, {}).get("biome_id")
    if default_bid and default_bid in catalog["biomes"]:
        return str(default_bid)
    return "clover_meadow"


def collect_biome_anchors(
    continents_layout: list[tuple[str, float, float]],
    s03_docs: list[dict[str, Any]],
    districts_db: dict[str, dict[str, Any]],
    catalog: dict[str, Any],
) -> list[dict[str, Any]]:
    anchors: list[dict[str, Any]] = []
    for (cid, x_off, y_off), doc in zip(continents_layout, s03_docs):
        c_def = (catalog.get("continent_defaults") or {}).get(cid) or {}
        conn_group = c_def.get("connectivity_group", cid)
        for dist in doc.get("districts") or []:
            did = dist["id"]
            c_km = dist.get("center_km") or [6.0, 5.0]
            bid = dist.get("biome_id") or resolve_district_biome_id(districts_db.get(did), cid, catalog)
            anchors.append(
                {
                    "id": did,
                    "continent_id": cid,
                    "connectivity_group": conn_group,
                    "x_km": float(c_km[0]) + x_off,
                    "y_km": float(c_km[1]) + y_off,
                    "biome_id": bid,
                    "weight": 1.0,
                }
            )
        for cb in doc.get("crater_basins") or []:
            cx, cy = float(cb["center_km"][0]) + x_off, float(cb["center_km"][1]) + y_off
            anchors.append(
                {
                    "id": cb["id"],
                    "continent_id": cid,
                    "connectivity_group": conn_group,
                    "x_km": cx,
                    "y_km": cy,
                    "biome_id": "ember_caldera",
                    "weight": 1.35,
                }
            )
    return anchors


def _sample_stitched_dem(dems: list[list[list[float]]], gx_km: float, gy_km: float, w_km: float = 12.0, h_km: float = 10.0) -> float:
    n_c = len(dems)
    ci = max(0, min(n_c - 1, int(gx_km // w_km)))
    lx = max(0.0, min(w_km, gx_km - ci * w_km))
    ly = max(0.0, min(h_km, gy_km))
    dem = dems[ci]
    ny, nx = len(dem), len(dem[0])
    fx = (lx / w_km) * (nx - 1)
    fy = (ly / h_km) * (ny - 1)
    ix = max(0, min(nx - 2, int(fx)))
    iy = max(0, min(ny - 2, int(fy)))
    tx, ty = fx - ix, fy - iy
    z00 = dem[iy][ix]
    z10 = dem[iy][ix + 1]
    z01 = dem[iy + 1][ix]
    z11 = dem[iy + 1][ix + 1]
    return (z00 * (1 - tx) + z10 * tx) * (1 - ty) + (z01 * (1 - tx) + z11 * tx) * ty


def render_continuous_biome_field(
    continents_layout: list[tuple[str, float, float]],
    s03_docs: list[dict[str, Any]],
    dems: list[list[list[float]]],
    districts_db: dict[str, dict[str, Any]],
    catalog: dict[str, Any] | None = None,
    px_per_km: int = 24,
    sigma_km: float = 2.35,
) -> tuple[Image.Image, list[list[str]], list[str]]:
    """Render a smooth 2D domain-warped biome + DEM hillshade raster across connected continents.

    Returns (PIL RGB image, coarse dominant biome_id grid [rows][cols] at 2px/km for hover UI, sorted present biome_ids).
    """
    cat = catalog or load_biome_catalog()
    biomes = cat["biomes"]
    n_c = len(continents_layout)
    total_w_km = 12.0 * n_c
    total_h_km = 10.0
    img_w = int(round(total_w_km * px_per_km))
    img_h = int(round(total_h_km * px_per_km))

    anchors = collect_biome_anchors(continents_layout, s03_docs, districts_db, cat)
    present_ids = sorted({a["biome_id"] for a in anchors})

    anchor_rgb = [
        (
            a["x_km"],
            a["y_km"],
            a["connectivity_group"],
            a["weight"],
            biomes[a["biome_id"]]["map_rgb"],
            biomes[a["biome_id"]]["high_rgb"],
            a["biome_id"],
        )
        for a in anchors
    ]
    c_groups = [
        (cat.get("continent_defaults") or {}).get(cid, {}).get("connectivity_group", cid)
        for cid, _, _ in continents_layout
    ]

    inv_2sig2 = 1.0 / (2.0 * sigma_km * sigma_km)
    img = Image.new("RGB", (img_w, img_h))
    px = img.load()

    # Coarse 1-sample-per-0.5km biome_id lookup grid for interactive HUD hover
    grid_step_km = 0.5
    grid_cols = int(round(total_w_km / grid_step_km))
    grid_rows = int(round(total_h_km / grid_step_km))
    dom_grid: list[list[str]] = [["clover_meadow"] * grid_cols for _ in range(grid_rows)]

    for py in range(img_h):
        gy = (py + 0.5) / px_per_km
        for px_i in range(img_w):
            gx = (px_i + 0.5) / px_per_km
            ci = max(0, min(n_c - 1, int(gx // 12.0)))
            grp = c_groups[ci]

            # Deterministic 2D multi-octave organic domain warp (eliminates Voronoi/vertical seams)
            wx = gx + 0.42 * math.sin(gy * 0.85 + gx * 0.27) + 0.18 * math.cos(gy * 1.9 - gx * 0.63)
            wy = gy + 0.42 * math.cos(gx * 0.78 - gy * 0.31) + 0.18 * math.sin(gx * 1.7 + gy * 0.57)

            w_sum = 0.0
            r_sum = g_sum = b_sum = 0.0
            hr_sum = hg_sum = hb_sum = 0.0
            best_w = -1.0
            best_bid = "clover_meadow"

            for ax, ay, agrp, aw, mrgb, hrgb, bid in anchor_rgb:
                if agrp != grp:
                    continue
                d2 = (wx - ax) ** 2 + (wy - ay) ** 2
                w = aw * math.exp(-d2 * inv_2sig2) + 1e-6
                w_sum += w
                r_sum += w * mrgb[0]
                g_sum += w * mrgb[1]
                b_sum += w * mrgb[2]
                hr_sum += w * hrgb[0]
                hg_sum += w * hrgb[1]
                hb_sum += w * hrgb[2]
                if w > best_w:
                    best_w = w
                    best_bid = bid

            inv_w = 1.0 / (w_sum or 1.0)
            mr, mg, mb = r_sum * inv_w, g_sum * inv_w, b_sum * inv_w
            hr, hg, hb = hr_sum * inv_w, hg_sum * inv_w, hb_sum * inv_w

            # Blend with real DEM elevation + subtle NW directional hillshade
            z = _sample_stitched_dem(dems, gx, gy)
            z_e = _sample_stitched_dem(dems, min(total_w_km - 0.02, gx + 0.08), gy)
            z_s = _sample_stitched_dem(dems, gx, min(total_h_km - 0.02, gy + 0.08))
            elev_t = max(0.0, min(1.0, (z - 55.0) / 185.0))
            cr = mr * (1.0 - elev_t) + hr * elev_t
            cg = mg * (1.0 - elev_t) + hg * elev_t
            cb = mb * (1.0 - elev_t) + hb * elev_t

            shade = max(-0.14, min(0.14, ((z - z_e) * 0.65 + (z - z_s) * 0.55) / 28.0))
            mult = 1.0 + shade
            px[px_i, py] = (
                max(0, min(255, int(round(cr * mult)))),
                max(0, min(255, int(round(cg * mult)))),
                max(0, min(255, int(round(cb * mult)))),
            )

            gc = min(grid_cols - 1, int(gx / grid_step_km))
            gr = min(grid_rows - 1, int(gy / grid_step_km))
            dom_grid[gr][gc] = best_bid

    return img, dom_grid, present_ids
