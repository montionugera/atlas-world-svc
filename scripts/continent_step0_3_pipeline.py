#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import heapq
import json
import math
import os
import random
import subprocess
import sys
from collections import deque
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import biome_field as bf
import early_map_parity as emp
import world_topology_gates as wtg
from compile_world_maps import refresh_studio_maps_index
from PIL import Image

STUDIO_DIR = Path(os.environ.get("ATLAS_STUDIO_DIR", ROOT / "content" / "studio"))
TOPOLOGY_PATH = STUDIO_DIR / "world-topology.json"
# L0 map resolution. Every km AND metre constant below was tuned at 100 px/km and scales by SCALE, so the DEM grid
# (cells per frame), every slope dz/dx and every pixel stay identical at any px_per_km; SCALE 1.0 is a bit-exact no-op.
PX_PER_KM = wtg.resolve_px_per_km(TOPOLOGY_PATH)
SCALE = wtg.DEFAULT_PX_PER_KM / PX_PER_KM


def scaled(v: float, nd: int = 4) -> float:
    """An emitted km/m value at this map scale (untouched at SCALE 1.0, so live bytes never move)."""
    return v if SCALE == 1.0 else round(v * SCALE, nd)


# Valley carving per waterway kind: (reach_km, on_channel_km, falloff_km, trench_m).
RIVER_CARVE = (0.48 * SCALE, 0.095 * SCALE, 0.24 * SCALE, 4.0 * SCALE)
CREEK_CARVE = (0.14 * SCALE, 0.03 * SCALE, 0.07 * SCALE, 1.5 * SCALE)
# Hand-authored creek points already carry their bends; a river-scale meander (~0.24 km) would wander into nearby POIs.
CREEK_MEANDER = 0.5
STEP_M = 50.0 * SCALE
STEP_KM = STEP_M / 1000.0
# Profiles were authored on a 12x10 km sheet; their features are rescaled into each region's L0 frame.
PROFILE_W_KM, PROFILE_H_KM = 12.0, 10.0
EDGE_FORCE_KM = 0.10 * SCALE
RDP_EPS_KM = 0.02 * SCALE
# Base height of interior land (22 m + 48 m coast ramp); portals without an L0 height sit on it.
PORTAL_DEFAULT_Z_M = 70.0 * SCALE
PORTAL_PAD_KM = 1.5 * SCALE
RIVER_PORTAL_OFFSET_KM = 0.9 * SCALE
# Each side of a border crossing stops this far inside its frame, so the two river ends meet within 100 m.
RIVER_BORDER_INSET_KM = 0.04 * SCALE
# surface.webp paints the Frostbound -> Hearthbloom river on the NW of the shared border, not beside the NE glacier pass.
RIVER_CROSSING_WORLD_KM = {frozenset({"continent-05-frostbound", "continent-01-hearthbloom-basin"}): [scaled(19.09), scaled(5.67)]}
# Bearing sector (deg, y up) of the lake shore a basin inflow must enter: surface.webp feeds the great lake from its NW bay.
INFLOW_MOUTH_SECTOR_DEG = {"hearthbloom-great-lake": (130.0, 160.0)}
DIR_VEC = {
    "E": (1.0, 0.0), "NE": (0.7071, -0.7071), "N": (0.0, -1.0), "NW": (-0.7071, -0.7071),
    "W": (-1.0, 0.0), "SW": (-0.7071, 0.7071), "S": (0.0, 1.0), "SE": (0.7071, 0.7071),
}

# Per-region frame, set by set_frame() from L0 world_bbox_km before any grid work.
W_KM = H_KM = 0.0
NX = NY = 0


def set_frame(w_km: float, h_km: float) -> None:
    global W_KM, H_KM, NX, NY
    W_KM, H_KM = w_km, h_km
    NX = int(round(W_KM / STEP_KM)) + 1
    NY = int(round(H_KM / STEP_KM)) + 1


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


_L0: dict[str, Any] = {}


def load_l0() -> dict[str, Any]:
    """L0 inputs, read-only: world-topology.json and the frozen 4-class surface mask."""
    if not _L0:
        topo = json.loads(TOPOLOGY_PATH.read_text(encoding="utf-8"))
        surface = next(r for r in topo["realms"] if r["id"] == "surface")
        mask_path = ROOT / surface["reference_mask"]["path"]
        overview = ROOT / next(v["image"] for v in surface["overview_views"] if v["view_id"] == wtg.WORLD_OVERVIEW_VIEW_ID)
        with Image.open(mask_path) as im:
            mask_size = im.size
            mask = im.tobytes()
        _L0.update(
            topology=topo,
            regions={r["id"]: r for r in topo["regions"]},
            surface=surface,
            mask=mask,
            mask_size=mask_size,
            lineage={
                "world_overview_sha256": _sha256_file(overview),
                "topology_sha256": _sha256_file(TOPOLOGY_PATH),
                "surface_mask_sha256": _sha256_file(mask_path),
            },
        )
    return _L0


def region_frame_km(continent_id: str) -> tuple[float, float]:
    x0, y0, x1, y1 = load_l0()["regions"][continent_id]["world_bbox_km"]
    return round(x1 - x0, 4), round(y1 - y0, 4)


# shortcut: map_landform_renderer and biome_field still size from this 12 x 10 km import-time frame (the Step 5
# painterly pipeline swaps each plate's frame in); generate_continent sets each L0 frame. Upgrade them in Wave 2C.
set_frame(PROFILE_W_KM * SCALE, PROFILE_H_KM * SCALE)

SURFACE_CONTINENTS = [
    "continent-01-hearthbloom-basin",
    "continent-02-clockwork-steppe",
    "continent-03-shattered-halo",
    "continent-04-verdant",
    "continent-05-frostbound",
    "continent-06-embercaldera",
    "continent-07-stormtide",
    "continent-08-umbral",
    "continent-09-astral",
]

BIOME_PROFILES: dict[str, dict[str, Any]] = {
    "continent-01-hearthbloom-basin": {
        "sea_color": "#2c738c",
        "land_rgb": (132, 178, 118),
        "high_rgb": (212, 128, 86),
        "coast_side": "south",
        "coastal_roughness": 0.52,
        "archipelago_density": 0.45,
        "max_peak_m": 540.0,
        "lakes": [
            {"id": "lotus-pond", "name": "Celadon Lotus Basin", "center_km": [2.45, 2.05], "rx_km": 0.78, "ry_km": 0.62, "tint": "turquoise"},
            {"id": "kiln-tarn", "name": "Central Rock Pool", "center_km": [6.35, 4.25], "rx_km": 0.34, "ry_km": 0.24, "tint": "turquoise"},
        ],
        "rivers": [
            {"id": "glaze-river", "name": "Glaze River", "widths": [46, 64, 84, 108, 136, 170, 215, 265, 310], "pts": [[2.95, 2.38], [3.65, 2.65], [4.15, 3.15], [4.85, 3.35], [4.55, 4.05], [5.25, 4.55], [4.75, 5.25], [5.35, 5.85], [5.15, 6.55], [5.35, 7.25], [5.25, 7.85]]},
            {"id": "glaze-delta-west", "name": "West Delta Channel", "widths": [76, 112, 165], "split_from": "glaze-river", "split_near": [5.35, 5.85], "pts": [[4.72, 6.28], [4.35, 6.82], [4.12, 7.45], [3.95, 7.95]]},
            {"id": "glaze-delta-east", "name": "East Delta Channel", "widths": [74, 108, 158], "split_from": "glaze-river", "split_near": [5.35, 5.85], "pts": [[5.95, 6.22], [6.38, 6.65], [6.62, 7.18], [6.75, 7.65]]},
            {"id": "glaze-delta-mid", "name": "Mid Delta Channel", "widths": [62, 92, 136], "split_from": "glaze-river", "split_near": [5.15, 6.55], "pts": [[5.65, 6.88], [5.85, 7.28], [5.95, 7.75]]},
            {"id": "amber-creek", "name": "Amber-Root Seep Creek", "widths": [18, 28, 38, 52, 66], "join_into": "glaze-river", "join_near": [5.25, 4.55], "pts": [[8.15, 3.45], [7.55, 3.85], [6.95, 4.02], [6.35, 4.25], [5.75, 4.42]]},
            {"id": "saffron-runnel", "name": "Saffron Orchard Canal", "widths": [18, 26, 36, 48, 60], "join_into": "glaze-delta-east", "join_near": [6.38, 6.65], "pts": [[8.15, 5.45], [7.55, 5.85], [7.05, 6.18], [6.62, 6.45]]},
        ],
        "ridges": [
            {"id": "ridge-west-chain", "x_km": 0.95, "y_km": 2.25, "rx_km": 1.15, "ry_km": 0.95, "amp_m": 195.0},
            {"id": "ridge-cardamom-rim", "x_km": 5.15, "y_km": 1.05, "rx_km": 1.85, "ry_km": 0.72, "amp_m": 165.0},
        ],
        "crater_basins": [
            {"id": "celadon-crater", "center_km": [2.45, 2.05], "inner_rx_km": 0.92, "inner_ry_km": 0.76, "rim_width_km": 0.56, "rim_amp_m": 275.0, "color_rgb": [226, 126, 70]},
        ],
        "escarpment_ridges": [
            {"id": "hb-east-highland-n", "pts": [[9.15, 1.45], [9.65, 2.85], [9.35, 4.15]], "width_km": 0.95, "amp_m": 135.0, "terrace_steps": 0, "color_rgb": [156, 148, 134]},
            {"id": "hb-east-highland-s", "pts": [[9.85, 4.25], [10.45, 5.45], [9.95, 6.45]], "width_km": 0.90, "amp_m": 125.0, "terrace_steps": 0, "color_rgb": [148, 142, 130]},
        ],
        "macro_zones": [
            {"id": "hb-dense-west-forest", "kind": "dense_forest", "poly_km": [[0.0, 2.8], [2.8, 3.0], [3.6, 3.8], [4.1, 4.9], [3.8, 6.1], [4.0, 7.3], [0.0, 7.4]], "ground_rgb": [60, 126, 64], "tree_density": 1.65, "tree_rgb_a": [30, 92, 40], "tree_rgb_b": [52, 122, 54]},
            {"id": "hb-open-central-basin", "kind": "open_basin", "poly_km": [[3.8, 2.0], [8.4, 2.0], [8.3, 5.8], [6.2, 6.2], [4.1, 6.4]], "ground_rgb": [156, 194, 114], "tree_density": 0.08, "tree_rgb_a": [74, 136, 66], "tree_rgb_b": [104, 158, 82]},
            {"id": "hb-patterned-se-fields", "kind": "patterned_fields", "poly_km": [[6.6, 4.9], [8.7, 4.8], [8.8, 6.2], [6.7, 6.3]], "ground_rgb": [186, 182, 102], "tree_density": 0.04, "tree_rgb_a": [112, 146, 72], "tree_rgb_b": [154, 162, 82]},
            {"id": "hb-east-rocky-ridges", "kind": "rocky_highland", "poly_km": [[8.5, 0.8], [11.9, 0.8], [11.9, 6.6], [8.5, 6.6]], "ground_rgb": [158, 152, 136], "tree_density": 0.12, "tree_rgb_a": [96, 126, 78], "tree_rgb_b": [124, 138, 88]},
        ],
        "delta_islands": [],
        "iconic_landmarks": [
            {"id": "hb-golden-tree", "name": "Golden Sanctuary Tree", "kind": "golden_tree", "x_km": 9.35, "y_km": 4.25, "radius_km": 0.42, "angle_deg": 0.0},
            {"id": "hb-central-rocks", "name": "Basin Rock Sanctuary", "kind": "rock_outcrops", "x_km": 6.35, "y_km": 4.25, "radius_km": 0.54, "angle_deg": 18.0},
            {"id": "hb-cardamom-caldera", "name": "Cardamom Kiln Caldera", "kind": "caldera_kiln", "x_km": 3.6, "y_km": 1.8, "radius_km": 0.45, "angle_deg": 0.0},
        ],
    },
    "continent-02-clockwork-steppe": {
        "sea_color": "#34647a",
        "land_rgb": (192, 166, 112),
        "high_rgb": (176, 118, 82),
        "coast_side": "south",
        "coastal_roughness": 0.92,
        "archipelago_density": 0.90,
        "max_peak_m": 490.0,
        "lakes": [],
        "rivers": [
            {"id": "brass-gorge-river", "name": "Brass Gorge River", "widths": [56, 82, 112, 148, 195, 245, 295], "pts": [[1.75, 1.65], [2.45, 2.55], [3.35, 3.35], [4.25, 4.15], [5.35, 4.35], [6.45, 4.55], [7.15, 5.25], [7.55, 5.95], [7.85, 6.75], [8.15, 7.55]]},
            {"id": "cog-tributary-north", "name": "Escapement Creek", "widths": [42, 64, 88, 118], "join_into": "brass-gorge-river", "join_near": [6.45, 4.55], "pts": [[7.85, 1.45], [7.45, 2.35], [7.25, 3.25], [6.85, 4.05]]},
            {"id": "rust-canyon-run", "name": "Patina Wash", "widths": [38, 58, 84, 112], "join_into": "brass-gorge-river", "join_near": [6.45, 4.55], "pts": [[10.45, 4.35], [9.45, 4.45], [8.45, 4.65], [7.45, 4.55]]},
            {"id": "west-chasm-run", "name": "West Chasm Cascade", "widths": [38, 58, 84, 112], "join_into": "brass-gorge-river", "join_near": [4.25, 4.15], "pts": [[1.35, 4.65], [2.25, 4.45], [3.15, 4.35], [3.85, 4.22]]},
        ],
        "ridges": [
            {"id": "mesa-north-crown", "x_km": 5.20, "y_km": 1.35, "rx_km": 2.90, "ry_km": 1.25, "amp_m": 195.0},
        ],
        "plateau_terraces": [
            {"id": "cw-north-plateau-shelf", "poly_km": [[0.4, 0.15], [11.6, 0.15], [11.4, 3.25], [8.6, 3.55], [5.8, 3.15], [3.2, 3.65], [0.5, 3.35]], "elev_rgb": [212, 182, 116], "rim_rgb": [118, 78, 88]},
            {"id": "cw-mesa-west-top", "poly_km": [[0.9, 4.85], [3.1, 4.75], [3.3, 6.25], [1.9, 6.75], [0.8, 6.05]], "elev_rgb": [186, 138, 96], "rim_rgb": [104, 72, 86]},
            {"id": "cw-mesa-center-top", "poly_km": [[3.8, 4.75], [5.8, 4.85], [6.0, 5.75], [4.1, 5.85]], "elev_rgb": [192, 146, 102], "rim_rgb": [108, 74, 88]},
            {"id": "cw-mesa-east-top", "poly_km": [[8.3, 4.85], [11.1, 4.75], [11.0, 6.45], [8.6, 6.25]], "elev_rgb": [182, 134, 96], "rim_rgb": [104, 72, 88]},
            {"id": "cw-south-terrace-1", "poly_km": [[1.4, 5.75], [6.4, 5.65], [5.9, 6.75], [1.6, 7.15]], "elev_rgb": [176, 138, 98], "rim_rgb": [112, 78, 84]},
            {"id": "cw-south-terrace-2", "poly_km": [[7.8, 5.85], [10.8, 5.75], [10.6, 6.95], [8.1, 6.75]], "elev_rgb": [170, 132, 96], "rim_rgb": [108, 76, 84]},
        ],
        "escarpment_ridges": [
            {"id": "cw-north-plateau-rim", "pts": [[0.75, 3.35], [3.45, 3.65], [6.25, 3.15], [9.35, 3.55], [11.15, 3.25]], "width_km": 0.80, "amp_m": 120.0, "terrace_steps": 0, "color_rgb": [166, 122, 92]},
            {"id": "cw-mesa-west", "pts": [[1.55, 5.05], [2.35, 5.75], [1.75, 6.55]], "width_km": 0.72, "amp_m": 135.0, "terrace_steps": 0, "color_rgb": [154, 110, 94]},
            {"id": "cw-mesa-east", "pts": [[9.45, 5.05], [10.25, 5.65], [9.65, 6.45]], "width_km": 0.72, "amp_m": 135.0, "terrace_steps": 0, "color_rgb": [150, 108, 92]},
        ],
        "canyon_gorges": [
            {"id": "cw-central-ew-gorge", "pts": [[1.35, 4.65], [2.65, 4.35], [4.25, 4.15], [5.45, 4.35], [6.45, 4.55], [7.85, 4.65], [9.25, 4.45], [10.45, 4.35]], "half_width_km": 0.58, "depth_m": 120.0, "rim_rgb": [104, 72, 96], "floor_rgb": [124, 98, 86]},
            {"id": "cw-nw-gorge", "pts": [[1.75, 1.65], [2.45, 2.55], [3.35, 3.35], [4.25, 4.15]], "half_width_km": 0.44, "depth_m": 105.0, "rim_rgb": [104, 72, 96], "floor_rgb": [124, 98, 86]},
            {"id": "cw-north-gorge", "pts": [[7.85, 1.45], [7.45, 2.35], [7.25, 3.25], [6.85, 4.05], [6.45, 4.55]], "half_width_km": 0.42, "depth_m": 98.0, "rim_rgb": [104, 72, 96], "floor_rgb": [124, 98, 86]},
            {"id": "cw-south-outlet-gorge", "pts": [[6.45, 4.55], [7.15, 5.25], [7.55, 5.95], [7.85, 6.55]], "half_width_km": 0.48, "depth_m": 105.0, "rim_rgb": [104, 72, 96], "floor_rgb": [124, 98, 86]},
        ],
        "macro_zones": [
            {"id": "cw-north-plateau", "kind": "arid_plateau", "poly_km": [[0.4, 0.0], [11.6, 0.0], [11.6, 3.5], [0.4, 3.5]], "ground_rgb": [212, 182, 114], "tree_density": 0.10, "tree_rgb_a": [104, 148, 74], "tree_rgb_b": [144, 166, 82]},
            {"id": "cw-golden-grass", "kind": "golden_grassland", "poly_km": [[0.6, 3.5], [6.4, 3.5], [6.4, 6.6], [0.6, 6.6]], "ground_rgb": [204, 184, 100], "tree_density": 0.24, "tree_rgb_a": [92, 148, 70], "tree_rgb_b": [132, 168, 82]},
            {"id": "cw-south-terraces", "kind": "rocky_highland", "poly_km": [[1.0, 5.6], [11.2, 5.6], [11.2, 7.6], [1.0, 7.6]], "ground_rgb": [174, 134, 94], "tree_density": 0.08, "tree_rgb_a": [104, 138, 74], "tree_rgb_b": [138, 144, 84]},
        ],
        "iconic_landmarks": [
            {"id": "cw-escapement-complex", "name": "Grand Escapement Complex", "kind": "clockwork_ring", "x_km": 9.45, "y_km": 1.95, "radius_km": 0.65, "angle_deg": 0.0},
            {"id": "cw-south-ruins", "name": "Southern Terraced Ruins", "kind": "terraced_ruins", "x_km": 4.15, "y_km": 5.75, "radius_km": 0.52, "angle_deg": 6.0},
            {"id": "cw-west-cog", "name": "West Cog Bastion", "kind": "clockwork_gear", "x_km": 2.45, "y_km": 2.55, "radius_km": 0.36, "angle_deg": 24.0},
            {"id": "cw-falls-1", "name": "Chasm Cascade", "kind": "waterfall_cascade", "x_km": 3.35, "y_km": 3.35, "radius_km": 0.24, "angle_deg": 40.0},
            {"id": "cw-falls-2", "name": "Escapement Falls", "kind": "waterfall_cascade", "x_km": 7.25, "y_km": 3.25, "radius_km": 0.24, "angle_deg": 10.0},
        ],
    },
    "continent-03-shattered-halo": {
        "sea_color": "#265c7e",
        "land_rgb": (132, 168, 162),
        "high_rgb": (175, 160, 198),
        "coast_side": "ring",
        "coastal_roughness": 0.55,
        "archipelago_density": 0.65,
        "max_peak_m": 460.0,
        "lakes": [
            {"id": "halo-lagoon", "name": "Prism Inner Sound", "center_km": [6.00, 5.00], "rx_km": 1.05, "ry_km": 0.78},
        ],
        "rivers": [
            {"id": "starfall-run", "name": "Starfall Cascade", "widths": [14, 24, 38, 64, 110], "pts": [[3.15, 2.55], [3.65, 2.85], [4.15, 3.25], [4.65, 3.75], [5.15, 4.30], [5.55, 4.68]]},
            {"id": "zenith-outflow", "name": "Prism Outflow Channel", "widths": [44, 72, 125, 190], "pts": [[6.55, 5.25], [7.35, 6.05], [7.95, 6.75], [8.35, 7.75], [8.55, 8.95]]},
            {"id": "undertide-creek", "name": "Undertide Stream", "widths": [12, 22, 36, 54], "join_into": "zenith-outflow", "join_near": [7.95, 6.75], "pts": [[8.95, 2.85], [8.45, 3.85], [8.65, 4.75], [8.25, 5.55], [8.10, 6.25]]},
        ],
        "ridges": [
            {"id": "halo-nw-arc", "x_km": 2.65, "y_km": 2.35, "rx_km": 1.35, "ry_km": 1.15, "amp_m": 225.0},
            {"id": "halo-ne-arc", "x_km": 9.15, "y_km": 2.65, "rx_km": 1.35, "ry_km": 1.25, "amp_m": 205.0},
            {"id": "halo-sw-arc", "x_km": 2.85, "y_km": 7.65, "rx_km": 1.45, "ry_km": 1.15, "amp_m": 180.0},
        ],
    },
    "continent-04-verdant": {
        "sea_color": "#236c7a",
        "land_rgb": (96, 158, 92),
        "high_rgb": (132, 168, 96),
        "coast_side": "south",
        "coastal_roughness": 0.66,
        "archipelago_density": 0.48,
        "max_peak_m": 420.0,
        "lakes": [
            {"id": "canopy-oxbow", "name": "Emerald Oxbow Lagoon", "center_km": [5.15, 3.65], "rx_km": 0.56, "ry_km": 0.36, "tint": "turquoise"},
            {"id": "mangrove-cenote", "name": "Tidal Mangrove Cenote", "center_km": [7.55, 5.25], "rx_km": 0.52, "ry_km": 0.36, "tint": "turquoise"},
        ],
        "rivers": [
            {"id": "verdant-main", "name": "Great Canopy River", "widths": [64, 96, 138, 185, 240, 310], "pts": [[4.85, 1.15], [4.95, 1.95], [5.05, 2.75], [5.15, 3.65], [5.75, 4.35], [5.85, 5.05], [6.15, 5.75], [6.05, 6.45], [6.15, 7.15]]},
            {"id": "verdant-west-cascade", "name": "Golden Bamboo Cascade", "widths": [42, 66, 94, 128], "join_into": "verdant-main", "join_near": [5.75, 4.35], "pts": [[2.05, 1.35], [2.45, 2.25], [2.95, 3.05], [3.75, 3.65], [4.65, 4.05], [5.35, 4.25]]},
            {"id": "bamboo-creek", "name": "Eastern Upland Falls", "widths": [42, 68, 98, 132], "join_into": "verdant-main", "join_near": [5.75, 4.35], "pts": [[9.65, 1.95], [9.15, 2.85], [8.55, 3.55], [7.85, 4.05], [7.05, 4.25], [6.25, 4.32]]},
            {"id": "verdant-delta-w", "name": "West Mangrove Arm", "widths": [92, 138, 195], "split_from": "verdant-main", "split_near": [5.85, 5.05], "pts": [[5.25, 5.65], [4.85, 6.25], [4.65, 6.95], [4.55, 7.55]]},
            {"id": "verdant-delta-e", "name": "East Mangrove Channel", "widths": [96, 148, 210], "split_from": "verdant-main", "split_near": [5.85, 5.05], "pts": [[6.75, 5.45], [7.45, 5.85], [8.05, 6.45], [8.35, 7.25], [8.55, 7.65]]},
            {"id": "mangrove-channel-se", "name": "Outer Mangrove Channel", "widths": [76, 118, 168], "split_from": "verdant-delta-e", "split_near": [7.45, 5.85], "pts": [[8.35, 6.05], [9.15, 6.45], [9.65, 7.05], [9.85, 7.65]]},
        ],
        "ridges": [
            {"id": "verdant-nw-spine", "x_km": 2.35, "y_km": 1.55, "rx_km": 1.55, "ry_km": 0.95, "amp_m": 195.0},
        ],
        "plateau_terraces": [
            {"id": "verdant-north-terrace-tier", "poly_km": [[0.6, 0.2], [11.4, 0.2], [11.1, 2.35], [7.8, 2.65], [4.1, 2.55], [0.9, 2.25]], "elev_rgb": [96, 152, 80], "rim_rgb": [46, 82, 50]},
            {"id": "verdant-east-ruin-terrace", "poly_km": [[8.2, 2.3], [11.4, 2.4], [11.2, 4.75], [8.3, 4.55]], "elev_rgb": [104, 156, 86], "rim_rgb": [48, 86, 54]},
            {"id": "verdant-west-bamboo-terrace", "poly_km": [[0.4, 2.3], [3.5, 2.4], [3.3, 5.3], [0.5, 5.1]], "elev_rgb": [162, 178, 80], "rim_rgb": [88, 108, 48]},
        ],
        "escarpment_ridges": [
            {"id": "verdant-north-terrace", "pts": [[1.15, 2.35], [4.25, 2.55], [7.35, 2.45], [10.45, 2.55]], "width_km": 0.86, "amp_m": 120.0, "terrace_steps": 0, "color_rgb": [108, 140, 86]},
            {"id": "verdant-east-karst-step", "pts": [[9.45, 2.25], [10.15, 3.85], [9.35, 4.85]], "width_km": 0.72, "amp_m": 125.0, "terrace_steps": 0, "color_rgb": [116, 136, 94]},
        ],
        "macro_zones": [
            {"id": "verdant-bamboo-west", "kind": "bamboo_valley", "poly_km": [[0.0, 1.2], [3.4, 1.4], [3.8, 3.9], [3.1, 5.8], [2.8, 7.4], [0.0, 7.5]], "ground_rgb": [168, 178, 82], "tree_density": 1.15, "tree_rgb_a": [132, 162, 54], "tree_rgb_b": [186, 192, 74]},
            {"id": "verdant-canopy-north", "kind": "dense_forest", "poly_km": [[3.3, 0.2], [11.6, 0.2], [11.6, 5.2], [3.3, 5.2]], "ground_rgb": [58, 134, 62], "tree_density": 1.60, "tree_rgb_a": [30, 104, 42], "tree_rgb_b": [54, 142, 58]},
            {"id": "verdant-mangrove-se", "kind": "mangrove_wetland", "poly_km": [[4.3, 5.1], [11.4, 5.1], [11.4, 7.4], [4.3, 7.4]], "ground_rgb": [42, 138, 118], "tree_density": 0.72, "tree_rgb_a": [34, 112, 74], "tree_rgb_b": [62, 146, 98]},
        ],
        "delta_islands": [],
        "iconic_landmarks": [
            {"id": "verdant-sun-pyramid", "name": "Sun-Pyramid of Solis", "kind": "sun_pyramid", "x_km": 5.35, "y_km": 1.55, "radius_km": 0.96, "angle_deg": 0.0},
            {"id": "verdant-colossal-banyan", "name": "Colossal Heartwood Banyan", "kind": "colossal_banyan", "x_km": 7.35, "y_km": 4.05, "radius_km": 1.02, "angle_deg": 0.0},
            {"id": "verdant-harbor-docks", "name": "Mangrove Harbor & Piers", "kind": "harbor_docks", "x_km": 7.95, "y_km": 6.72, "radius_km": 0.88, "angle_deg": -8.0},
            {"id": "verdant-east-ruin", "name": "Eastern Waterfall Ruin", "kind": "terraced_ruins", "x_km": 9.25, "y_km": 2.85, "radius_km": 0.62, "angle_deg": -18.0},
            {"id": "verdant-falls-west", "name": "Bamboo Terrace Falls", "kind": "waterfall_cascade", "x_km": 2.75, "y_km": 2.45, "radius_km": 0.38, "angle_deg": 35.0},
            {"id": "verdant-falls-north", "name": "Solis Cascade", "kind": "waterfall_cascade", "x_km": 5.05, "y_km": 2.55, "radius_km": 0.40, "angle_deg": 10.0},
            {"id": "verdant-falls-east", "name": "Karst Emerald Falls", "kind": "waterfall_cascade", "x_km": 8.95, "y_km": 3.15, "radius_km": 0.40, "angle_deg": -35.0},
        ],
    },
    "continent-05-frostbound": {
        "sea_color": "#265272",
        "land_rgb": (176, 198, 212),
        "high_rgb": (228, 236, 244),
        "coast_side": "south",
        "coastal_roughness": 0.72,
        "archipelago_density": 0.60,
        "max_peak_m": 660.0,
        "lakes": [
            {"id": "glacial-tarn", "name": "Hearth-Spring Tarn", "center_km": [5.85, 4.65], "rx_km": 0.44, "ry_km": 0.28},
            {"id": "rime-mirror", "name": "Rime Ice Basin", "center_km": [3.25, 3.15], "rx_km": 0.28, "ry_km": 0.20},
        ],
        "rivers": [
            {"id": "fjord-glacier-river", "name": "Glacier Fjord River", "widths": [16, 28, 46, 78, 130, 215], "pts": [[4.35, 1.30], [4.85, 2.25], [5.45, 2.85], [5.25, 3.85], [5.85, 4.65], [5.55, 5.75], [6.05, 6.75], [5.65, 7.85], [5.85, 9.25]]},
            {"id": "rime-creek", "name": "Rime Pass Stream", "widths": [10, 18, 28, 40], "join_into": "fjord-glacier-river", "join_near": [5.85, 6.25], "pts": [[8.95, 2.85], [8.15, 3.65], [7.55, 4.45], [6.85, 5.15], [6.25, 5.75]]},
        ],
        "ridges": [
            {"id": "frost-north-massif", "x_km": 4.40, "y_km": 1.45, "rx_km": 2.40, "ry_km": 1.05, "amp_m": 310.0},
            {"id": "frost-east-peak", "x_km": 9.35, "y_km": 2.55, "rx_km": 1.45, "ry_km": 1.25, "amp_m": 265.0},
            {"id": "frost-west-wall", "x_km": 1.85, "y_km": 4.15, "rx_km": 1.25, "ry_km": 1.85, "amp_m": 220.0},
        ],
    },
    "continent-06-embercaldera": {
        "sea_color": "#2f5366",
        "land_rgb": (148, 118, 96),
        "high_rgb": (196, 102, 66),
        "coast_side": "south",
        "coastal_roughness": 0.65,
        "archipelago_density": 0.40,
        "max_peak_m": 620.0,
        "lakes": [
            {"id": "sulfur-crater", "name": "Sulfur Caldera Pool", "center_km": [5.95, 3.35], "rx_km": 0.46, "ry_km": 0.34},
        ],
        "rivers": [
            {"id": "ash-melt-river", "name": "Cinder Melt Channel", "widths": [14, 24, 42, 68, 115, 180], "pts": [[5.95, 3.55], [5.45, 4.35], [5.95, 5.15], [5.35, 6.05], [5.75, 7.15], [5.45, 8.25], [5.65, 9.25]]},
            {"id": "slag-runnel", "name": "Forge Runnel", "widths": [10, 18, 28, 38], "join_into": "ash-melt-river", "join_near": [5.65, 6.65], "pts": [[8.95, 4.45], [8.15, 5.15], [7.25, 5.45], [6.55, 6.05], [5.95, 6.38]]},
        ],
        "ridges": [
            {"id": "caldera-north-cone", "x_km": 5.95, "y_km": 2.25, "rx_km": 2.25, "ry_km": 1.25, "amp_m": 300.0},
            {"id": "ember-east-ridge", "x_km": 9.45, "y_km": 4.25, "rx_km": 1.35, "ry_km": 1.45, "amp_m": 195.0},
            {"id": "ember-west-crag", "x_km": 2.25, "y_km": 4.65, "rx_km": 1.35, "ry_km": 1.55, "amp_m": 185.0},
        ],
    },
    "continent-07-stormtide": {
        "sea_color": "#205a78",
        "land_rgb": (118, 156, 134),
        "high_rgb": (152, 162, 146),
        "coast_side": "ring",
        "coastal_roughness": 0.78,
        "archipelago_density": 0.95,
        "max_peak_m": 380.0,
        "lakes": [],
        "rivers": [
            {"id": "gale-channel", "name": "Gale-Mill River", "widths": [16, 30, 52, 92, 160], "pts": [[3.65, 2.45], [4.35, 3.15], [4.95, 4.05], [5.85, 5.20], [5.55, 6.45], [6.05, 7.65], [5.75, 8.95]]},
            {"id": "lantern-creek", "name": "Lantern Cove Creek", "widths": [10, 18, 30, 44], "join_into": "gale-channel", "join_near": [5.85, 7.15], "pts": [[8.45, 4.45], [7.65, 5.25], [7.05, 5.95], [6.45, 6.55], [6.10, 6.92]]},
        ],
        "ridges": [
            {"id": "storm-nw-headland", "x_km": 3.45, "y_km": 2.45, "rx_km": 1.45, "ry_km": 1.15, "amp_m": 185.0},
            {"id": "storm-east-bluff", "x_km": 8.75, "y_km": 4.25, "rx_km": 1.35, "ry_km": 1.35, "amp_m": 155.0},
        ],
    },
    "continent-08-umbral": {
        "sea_color": "#293e5c",
        "land_rgb": (118, 114, 142),
        "high_rgb": (148, 126, 168),
        "coast_side": "west",
        "coastal_roughness": 0.60,
        "archipelago_density": 0.50,
        "max_peak_m": 470.0,
        "lakes": [
            {"id": "mist-mirror", "name": "Umbral Mirror Mere", "center_km": [6.35, 5.15], "rx_km": 0.48, "ry_km": 0.30},
            {"id": "dusk-fen", "name": "Violet Fen Pool", "center_km": [8.35, 6.95], "rx_km": 0.28, "ry_km": 0.18},
        ],
        "rivers": [
            {"id": "pale-mist-river", "name": "Pale Mist River", "widths": [16, 28, 48, 76, 125, 195], "pts": [[10.25, 2.45], [9.25, 3.15], [8.35, 3.55], [7.35, 4.35], [6.35, 5.15], [5.15, 5.65], [4.15, 5.25], [3.05, 5.85], [1.95, 5.65], [0.75, 5.95]]},
            {"id": "dusk-tributary", "name": "Dusk Mesa Creek", "widths": [10, 18, 28, 40], "join_into": "pale-mist-river", "join_near": [4.65, 5.45], "pts": [[6.85, 8.25], [6.15, 7.45], [5.65, 6.75], [5.15, 6.15], [4.85, 5.72]]},
        ],
        "ridges": [
            {"id": "umbral-east-mesa", "x_km": 10.15, "y_km": 3.15, "rx_km": 1.35, "ry_km": 2.15, "amp_m": 225.0},
            {"id": "umbral-south-crag", "x_km": 7.15, "y_km": 8.25, "rx_km": 1.85, "ry_km": 1.05, "amp_m": 175.0},
        ],
    },
    "continent-09-astral": {
        "sea_color": "#264f78",
        "land_rgb": (172, 162, 132),
        "high_rgb": (218, 196, 146),
        "coast_side": "ring",
        "coastal_roughness": 0.50,
        "archipelago_density": 0.55,
        "max_peak_m": 580.0,
        "lakes": [
            {"id": "astral-ring-pool", "name": "Observatory Star Basin", "center_km": [5.95, 4.85], "rx_km": 0.48, "ry_km": 0.32},
        ],
        "rivers": [
            {"id": "celestial-cascade", "name": "Celestial Terrace River", "widths": [14, 24, 42, 70, 120, 185], "pts": [[5.95, 2.05], [5.35, 2.95], [5.95, 3.85], [5.95, 4.85], [6.45, 5.95], [5.85, 7.05], [6.15, 8.15], [5.95, 9.15]]},
            {"id": "spire-stream", "name": "Spire Rim Stream", "widths": [10, 18, 28, 40], "join_into": "celestial-cascade", "join_near": [6.15, 6.45], "pts": [[8.85, 3.65], [8.15, 4.45], [7.45, 5.15], [6.85, 5.75], [6.42, 6.18]]},
        ],
        "ridges": [
            {"id": "astral-north-spire", "x_km": 5.95, "y_km": 2.05, "rx_km": 1.75, "ry_km": 1.05, "amp_m": 280.0},
            {"id": "astral-east-ring", "x_km": 9.15, "y_km": 3.85, "rx_km": 1.25, "ry_km": 1.45, "amp_m": 205.0},
            {"id": "astral-west-ring", "x_km": 2.75, "y_km": 4.25, "rx_km": 1.25, "ry_km": 1.55, "amp_m": 195.0},
        ],
    },
}


def chaikin_closed(pts: list[list[float]], iters: int = 3) -> list[list[float]]:
    cur = [list(p) for p in pts]
    for _ in range(iters):
        nxt = []
        n = len(cur)
        for i in range(n):
            p0, p1 = cur[i], cur[(i + 1) % n]
            nxt.append([round(0.75 * p0[0] + 0.25 * p1[0], 3), round(0.75 * p0[1] + 0.25 * p1[1], 3)])
            nxt.append([round(0.25 * p0[0] + 0.75 * p1[0], 3), round(0.25 * p0[1] + 0.75 * p1[1], 3)])
        cur = nxt
    return [[round(max(0.0, min(W_KM, p[0])), 3), round(max(0.0, min(H_KM, p[1])), 3)] for p in cur]


def chaikin_open(pts: list[list[float]], iters: int = 2) -> list[list[float]]:
    cur = [list(p) for p in pts]
    for _ in range(iters):
        nxt = [cur[0]]
        for i in range(len(cur) - 1):
            p0, p1 = cur[i], cur[i + 1]
            nxt.append([round(0.75 * p0[0] + 0.25 * p1[0], 3), round(0.75 * p0[1] + 0.25 * p1[1], 3)])
            nxt.append([round(0.25 * p0[0] + 0.75 * p1[0], 3), round(0.25 * p0[1] + 0.75 * p1[1], 3)])
        nxt.append(cur[-1])
        cur = nxt
    return cur


def organicize_polygon(
    pts: list[list[float]],
    seed_key: str,
    jitter_km: float = 0.22 * SCALE,
    step_km: float = 0.55 * SCALE,
    iters: int = 2,
) -> list[list[float]]:
    if len(pts) < 3:
        return [list(p) for p in pts]
    seed = int(hashlib.sha256(seed_key.encode("utf-8")).hexdigest()[:8], 16)
    n = len(pts)
    sub: list[list[float]] = []
    for i in range(n):
        x0, y0 = float(pts[i][0]), float(pts[i][1])
        x1, y1 = float(pts[(i + 1) % n][0]), float(pts[(i + 1) % n][1])
        seg_len = math.hypot(x1 - x0, y1 - y0)
        steps = max(2, int(round(seg_len / step_km)))
        e = 0.05 * SCALE
        on_edge_x = (abs(x0) < e and abs(x1) < e) or (abs(x0 - W_KM) < e and abs(x1 - W_KM) < e)
        on_edge_y = (abs(y0) < e and abs(y1) < e) or (abs(y0 - H_KM) < e and abs(y1 - H_KM) < e)
        nx, ny = (-(y1 - y0) / (seg_len or 1.0)), ((x1 - x0) / (seg_len or 1.0))
        for s in range(steps):
            t = s / steps
            px = x0 + (x1 - x0) * t
            py = y0 + (y1 - y0) * t
            is_border_pt = px <= e or px >= W_KM - e or py <= e or py >= H_KM - e
            if not on_edge_x and not on_edge_y and not is_border_pt:
                ph = (seed % 997) * 0.13 + i * 2.17 + t * 5.3
                disp = jitter_km * (0.62 * math.sin(ph) + 0.38 * math.cos(ph * 2.3 + 1.1))
                px += nx * disp
                py += ny * disp
            sub.append([round(max(0.0, min(W_KM, px)), 3), round(max(0.0, min(H_KM, py)), 3)])
    smoothed = chaikin_closed(sub, iters=iters)
    out: list[list[float]] = []
    for x, y in smoothed:
        snap_km = 0.06 * SCALE
        sx = 0.0 if x < snap_km else (W_KM if x > W_KM - snap_km else x)
        sy = 0.0 if y < snap_km else (H_KM if y > H_KM - snap_km else y)
        out.append([round(sx, 3), round(sy, 3)])
    return out


def point_in_poly(x: float, y: float, poly: list[list[float]]) -> bool:
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if ((y1 > y) != (y2 > y)) and (x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-12) + x1):
            inside = not inside
    return inside


def dist_to_poly(x: float, y: float, poly: list[list[float]], closed: bool = True) -> float:
    best = 1e9
    cnt = len(poly) if closed else len(poly) - 1
    for i in range(cnt):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % len(poly)]
        dx, dy = bx - ax, by - ay
        l2 = dx * dx + dy * dy
        t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / l2))
        d = math.hypot(x - (ax + t * dx), y - (ay + t * dy))
        if d < best:
            best = d
    return best


def nearest_on_poly(pt: list[float], poly: list[list[float]]) -> list[float]:
    px, py = pt
    best_d, best_p = 1e9, pt
    for i in range(len(poly) - 1):
        ax, ay = poly[i]
        bx, by = poly[i + 1]
        dx, dy = bx - ax, by - ay
        l2 = dx * dx + dy * dy
        t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
        cx, cy = ax + t * dx, ay + t * dy
        d = math.hypot(px - cx, py - cy)
        if d < best_d:
            best_d, best_p = d, [round(cx, 3), round(cy, 3)]
    return best_p


def smoothstep(e0: float, e1: float, x: float) -> float:
    denom = e1 - e0
    t = 0.0 if abs(denom) < 1e-9 else max(0.0, min(1.0, (x - e0) / denom))
    return t * t * (3.0 - 2.0 * t)


def build_banks(
    waypoints_km: list[list[float]],
    width_profile_m: list[float],
    meander_seed: int = 1,
    amp_scale: float = 1.0,
) -> tuple[list[list[float]], list[list[float]]]:
    base_pts = chaikin_open(waypoints_km, iters=2)
    # Resample evenly and apply deterministic multi-octave fluvial meandering (0 at endpoints)
    raw_arc = [0.0]
    for i in range(1, len(base_pts)):
        raw_arc.append(raw_arc[-1] + math.hypot(base_pts[i][0] - base_pts[i - 1][0], base_pts[i][1] - base_pts[i - 1][1]))
    raw_tot = raw_arc[-1] or 1.0
    chord = math.hypot(base_pts[-1][0] - base_pts[0][0], base_pts[-1][1] - base_pts[0][1]) or 1.0
    raw_sinuosity = raw_tot / chord

    n_samples = max(24, min(64, int(round(raw_tot / SCALE * 9.0))))
    dense: list[list[float]] = []
    for k in range(n_samples + 1):
        target_d = raw_tot * (k / n_samples)
        seg = 0
        while seg < len(raw_arc) - 2 and raw_arc[seg + 1] < target_d:
            seg += 1
        d0, d1 = raw_arc[seg], raw_arc[seg + 1]
        t = (target_d - d0) / max(1e-9, d1 - d0)
        dense.append([
            base_pts[seg][0] + (base_pts[seg + 1][0] - base_pts[seg][0]) * t,
            base_pts[seg][1] + (base_pts[seg + 1][1] - base_pts[seg][1]) * t,
        ])

    rng_m = random.Random(meander_seed * 6151 + 97)
    ph1 = rng_m.uniform(0.0, 2.0 * math.pi)
    ph2 = rng_m.uniform(0.0, 2.0 * math.pi)
    n_waves = max(1.8, min(3.8, raw_tot / SCALE * 0.46))
    # Guarantee organic fluvial sinuosity (>=1.20 on main stems, >=1.06 on tributaries)
    boost = 1.65 if raw_sinuosity < 1.12 else (1.15 if raw_sinuosity < 1.20 else 0.70)
    amp = min(0.42 * SCALE, raw_tot * 0.088) * boost * amp_scale
    pts: list[list[float]] = []
    for i, (x, y) in enumerate(dense):
        u = i / max(1, len(dense) - 1)
        if i == 0 or i == len(dense) - 1:
            pts.append([round(x, 3), round(y, 3)])
            continue
        tx = dense[i + 1][0] - dense[i - 1][0]
        ty = dense[i + 1][1] - dense[i - 1][1]
        L = math.hypot(tx, ty) or 1.0
        nx, ny = -ty / L, tx / L
        env = math.sin(math.pi * u) ** 0.78
        disp = env * amp * (0.72 * math.sin(2.0 * math.pi * n_waves * u + ph1) + 0.28 * math.sin(2.0 * math.pi * (n_waves * 1.85) * u + ph2))
        e = 0.05 * SCALE
        pts.append([round(max(e, min(W_KM - e, x + nx * disp)), 3), round(max(e, min(H_KM - e, y + ny * disp)), 3)])

    arc = [0.0]
    for i in range(1, len(pts)):
        arc.append(arc[-1] + math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]))
    tot = arc[-1] or 1.0
    m = len(width_profile_m)
    left, right = [], []
    for i, (x, y) in enumerate(pts):
        pos = (arc[i] / tot) * (m - 1)
        idx = min(m - 2, int(pos))
        frac = pos - idx
        half_km = ((width_profile_m[idx] * (1 - frac) + width_profile_m[idx + 1] * frac) / 1000.0) * 0.5
        tx, ty = (
            (pts[1][0] - pts[0][0], pts[1][1] - pts[0][1])
            if i == 0
            else (pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1])
            if i == len(pts) - 1
            else (pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1])
        )
        L = math.hypot(tx, ty) or 1.0
        nx, ny = -ty / L, tx / L
        left.append([round(max(0.0, min(W_KM, x + nx * half_km)), 3), round(max(0.0, min(H_KM, y + ny * half_km)), 3)])
        right.append([round(max(0.0, min(W_KM, x - nx * half_km)), 3), round(max(0.0, min(H_KM, y - ny * half_km)), 3)])
    return pts, left + list(reversed(right))


def build_organic_lake(cx: float, cy: float, rx: float, ry: float, seed: int = 1, n: int = 56) -> list[list[float]]:
    pts = []
    for i in range(n):
        ang = (2.0 * math.pi * i) / n
        mod = (
            1.0
            + 0.14 * math.sin(3.0 * ang + 0.5 * seed)
            + 0.09 * math.cos(5.0 * ang - 0.7 * seed)
            + 0.06 * math.sin(7.0 * ang + 1.1 * seed)
        )
        e = 0.2 * SCALE
        pts.append([round(max(e, min(W_KM - e, cx + rx * mod * math.cos(ang))), 3), round(max(e, min(H_KM - e, cy + ry * mod * math.sin(ang))), 3)])
    return pts


# ---------------------------------------------------------------- L0 mask derivation
OCEAN, LAND, LAKE, ISLAND, LAKE_ISLAND = 0, 1, 2, 3, 4


def _components(flat: bytearray, w: int, h: int, want: bytes) -> list[list[int]]:
    """4-connected components of cells whose value is in `want`, in scan order."""
    seen = bytearray(w * h)
    comps: list[list[int]] = []
    for s in range(w * h):
        if seen[s] or flat[s] not in want:
            continue
        seen[s] = 1
        stack, comp = [s], []
        while stack:
            k = stack.pop()
            comp.append(k)
            x, y = k % w, k // w
            for nk, ok in ((k - 1, x > 0), (k + 1, x < w - 1), (k - w, y > 0), (k + w, y < h - 1)):
                if ok and not seen[nk] and flat[nk] in want:
                    seen[nk] = 1
                    stack.append(nk)
        comps.append(comp)
    return comps


def _exterior(member: bytearray, w: int, h: int) -> bytearray:
    """1 where a cell outside `member` is 8-connected to the outside of the frame (holes of `member` stay 0)."""
    pw, ph = w + 2, h + 2
    out = bytearray(pw * ph)
    out[0] = 1
    stack = [0]
    while stack:
        k = stack.pop()
        x, y = k % pw, k // pw
        for yy in (y - 1, y, y + 1):
            if not 0 <= yy < ph:
                continue
            for xx in (x - 1, x, x + 1):
                if not 0 <= xx < pw:
                    continue
                nk = yy * pw + xx
                if out[nk] or (1 <= xx <= w and 1 <= yy <= h and member[(yy - 1) * w + xx - 1]):
                    continue
                out[nk] = 1
                stack.append(nk)
    return bytearray(b"".join(out[(y + 1) * pw + 1 : (y + 1) * pw + 1 + w] for y in range(h)))


def _trace_loops(comp: list[int], member: bytearray, w: int, h: int, outer_only: bool = False) -> list[list[tuple[float, float]]]:
    """Pixel-corner boundary loops of a 4-connected component, interior on the right; the first loop is the outer one."""
    def inside(x: int, y: int) -> bool:
        return 0 <= x < w and 0 <= y < h and bool(member[y * w + x])

    out: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for k in comp:
        x, y = k % w, k // w
        if not inside(x, y - 1):
            out.setdefault((x, y), []).append((x + 1, y))
        if not inside(x + 1, y):
            out.setdefault((x + 1, y), []).append((x + 1, y + 1))
        if not inside(x, y + 1):
            out.setdefault((x + 1, y + 1), []).append((x, y + 1))
        if not inside(x - 1, y):
            out.setdefault((x, y + 1), []).append((x, y))
    loops = []
    while out:
        start = min(out, key=lambda v: (v[1], v[0]))
        prev, cur = start, out[start].pop()
        if not out[start]:
            del out[start]
        loop = [start]
        while cur != start:
            loop.append(cur)
            cands = out[cur]
            nxt = cands[0]
            if len(cands) > 1:
                # Saddle: turn right so diagonal-only pixels stay apart (4-connected foreground).
                dx, dy = cur[0] - prev[0], cur[1] - prev[1]
                nxt = next(c for c in cands if (c[0] - cur[0], c[1] - cur[1]) == (-dy, dx))
            cands.remove(nxt)
            if not cands:
                del out[cur]
            prev, cur = cur, nxt
        loops.append(_drop_collinear(loop))
        if outer_only:
            break
    return loops


def _drop_collinear(loop: list[tuple[float, float]]) -> list[tuple[float, float]]:
    n = len(loop)
    keep = []
    for i in range(n):
        a, b, c = loop[i - 1], loop[i], loop[(i + 1) % n]
        if (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) != 0:
            keep.append(b)
    return keep


def _keyhole(outer: list[tuple[float, float]], holes: list[list[tuple[float, float]]]) -> tuple[list[tuple[float, float]], set[tuple[float, float]]]:
    """Join each hole to the ring by a zero-width vertical slit through water, so one ring keeps islands dry under even-odd and nonzero fill."""
    ring = list(outer)
    pins: set[tuple[float, float]] = set()
    for hole in sorted(holes, key=lambda hl: min((p[1], p[0]) for p in hl)):
        vy, vx = min((p[1], p[0]) for p in hole)
        bx = vx + 0.5
        n = len(hole)
        hk = next(
            k for k in range(n)
            if hole[k][1] == vy == hole[(k + 1) % n][1] and min(hole[k][0], hole[(k + 1) % n][0]) < bx < max(hole[k][0], hole[(k + 1) % n][0])
        )
        best = None
        for k in range(len(ring)):
            a, b = ring[k], ring[(k + 1) % len(ring)]
            if a[1] == b[1] < vy and min(a[0], b[0]) < bx < max(a[0], b[0]) and (best is None or a[1] > ring[best][1]):
                best = k
        if best is None:
            raise ValueError(f"no shore above lake island at pixel ({vx}, {vy})")
        po, ph = (bx, ring[best][1]), (bx, vy)
        ring = ring[: best + 1] + [po, ph] + hole[hk + 1 :] + hole[: hk + 1] + [ph, po] + ring[best + 1 :]
        pins |= {po, ph}
    return ring, pins


def _rdp(pts: list[list[float]], eps: float) -> list[list[float]]:
    if len(pts) < 3:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        (ax, ay), (bx, by) = pts[i], pts[j]
        dx, dy = bx - ax, by - ay
        seg = math.hypot(dx, dy)
        best_d, best_k = -1.0, -1
        for k in range(i + 1, j):
            px, py = pts[k]
            d = abs(dx * (ay - py) - dy * (ax - px)) / seg if seg else math.hypot(px - ax, py - ay)
            if d > best_d:
                best_d, best_k = d, k
        if best_d > eps:
            keep[best_k] = True
            stack += [(i, best_k), (best_k, j)]
    return [p for p, k in zip(pts, keep) if k]


def _simplify_ring(pts: list[list[float]], pinned: set[int]) -> list[list[float]]:
    """RDP per chain between pinned vertices, so frame-border runs and keyhole slits stay exact."""
    n = len(pts)
    far = max(range(n), key=lambda k: (pts[k][0] - pts[0][0]) ** 2 + (pts[k][1] - pts[0][1]) ** 2)
    pins = sorted(pinned | {0, far})
    out: list[list[float]] = []
    for a, b in zip(pins, pins[1:] + [pins[0] + n]):
        out.extend(_rdp([pts[k % n] for k in range(a, b + 1)], RDP_EPS_KM)[:-1])
    return out


def _ring_centroid(ring: list[list[float]]) -> tuple[float, float]:
    return sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring)


def _region_short(continent_id: str) -> str:
    return continent_id.split("-", 2)[2]


def derive_surface(continent_id: str, prof: dict[str, Any]) -> dict[str, Any]:
    """Land / ocean / lake / chasm geometry for one region, top-down from the frozen L0 surface mask."""
    l0 = load_l0()
    region = l0["regions"][continent_id]
    x0, y0, x1, y1 = region["world_bbox_km"]
    frame = l0["surface"]["world_frame_km"]
    mw, mh = l0["mask_size"]
    pw_km, ph_km = frame["width_km"] / mw, frame["height_km"] / mh
    cols = [i for i in range(mw) if x0 <= (i + 0.5) * pw_km < x1]
    rows = [j for j in range(mh) if y0 <= (j + 0.5) * ph_km < y1]
    i0, j0, cw, ch = cols[0], rows[0], len(cols), len(rows)
    edge_types = region["edge_types"]
    floating = region["landform_class"] == "floating_sky"
    if floating:
        cls = bytearray([1]) * (cw * ch)
    else:
        mask = l0["mask"]
        cls = bytearray(b"".join(mask[(j0 + j) * mw + i0 : (j0 + j) * mw + i0 + cw] for j in range(ch)))

    def kx(i: float) -> float:
        return 0.0 if i == 0 else W_KM if i == cw else round(min(W_KM, max(0.0, (i0 + i) * pw_km - x0)), 4)

    def ky(j: float) -> float:
        return 0.0 if j == 0 else H_KM if j == ch else round(min(H_KM, max(0.0, (j0 + j) * ph_km - y0)), 4)

    # WORLD-01: no water on any edge band whose L0 edge type is not ocean.
    forced = 0
    for j in range(ch):
        for i in range(cw):
            k = j * cw + i
            if cls[k] not in (0, 2):
                continue
            xs, ys = (kx(i), kx(i + 1)), (ky(j), ky(j + 1))
            if min(xs[0], ys[0], W_KM - xs[1], H_KM - ys[1]) > EDGE_FORCE_KM:
                continue
            if any(edge_types[wtg.dir_bin(cx, cy, W_KM, H_KM)] != "ocean" for cx in xs for cy in ys):
                cls[k] = 1
                forced += 1

    land_comps = _components(cls, cw, ch, b"\x01\x03")
    main = max(land_comps, key=len)
    member = bytearray(cw * ch)
    for k in main:
        member[k] = 1
    ext = _exterior(member, cw, ch)
    lab = bytearray(cw * ch)
    for k in range(cw * ch):
        lab[k] = OCEAN if ext[k] else LAND if member[k] or cls[k] in (0, 2) else LAKE_ISLAND

    def to_km(loop: list[tuple[float, float]]) -> list[list[float]]:
        return [[kx(p[0]), ky(p[1])] for p in loop]

    def border_pins(ring: list[list[float]]) -> set[int]:
        return {k for k, p in enumerate(ring) if p[0] in (0.0, W_KM) or p[1] in (0.0, H_KM)}

    def simplify(loop: list[tuple[float, float]], extra: set[tuple[float, float]] = frozenset()) -> list[list[float]]:
        ring = to_km(loop)
        return _simplify_ring(ring, border_pins(ring) | {k for k, p in enumerate(loop) if p in extra})

    landmass = simplify(_trace_loops(main, member, cw, ch, outer_only=True)[0])
    features = {
        f["id"]: f for f in l0["surface"]["reference_mask"]["features"]
    }

    def feature_id(comp: list[int], class_value: int) -> str | None:
        gx = i0 + sum(k % cw for k in comp) / len(comp)
        gy = j0 + sum(k // cw for k in comp) / len(comp)
        return next(
            (
                fid for fid, f in sorted(features.items())
                if f["class_value"] == class_value and f["bbox_px"][0] <= gx <= f["bbox_px"][2] and f["bbox_px"][1] <= gy <= f["bbox_px"][3]
            ),
            None,
        )

    islands: list[list[list[float]]] = []
    dropped_islands = 0
    for comp in land_comps:
        if comp is main or not ext[comp[0]]:
            continue
        m = bytearray(cw * ch)
        for k in comp:
            m[k] = 1
        ring = simplify(_trace_loops(comp, m, cw, ch, outer_only=True)[0]) if len(comp) >= 4 else []
        if len(ring) >= 3 and edge_types[wtg.dir_bin(*_ring_centroid(ring), W_KM, H_KM)] == "ocean":
            islands.append(ring)
            for k in comp:
                lab[k] = ISLAND
        else:
            dropped_islands += 1

    water = bytearray(cw * ch)
    for k in range(cw * ch):
        water[k] = 1 if not ext[k] and not member[k] and cls[k] in (0, 2) else 0
    lakes: list[dict[str, Any]] = []
    short = _region_short(continent_id)
    central_lakes = {lid for ws in l0["topology"]["watersheds"] for lid in ws["central_lakes"]}
    for comp in _components(water, cw, ch, b"\x01"):
        if len(comp) < 4:
            continue
        m = bytearray(cw * ch)
        for k in comp:
            m[k] = 1
            lab[k] = LAKE
        loops = _trace_loops(comp, m, cw, ch)
        ring_px, pins = _keyhole(loops[0], loops[1:])
        lagoon = all(cls[k] == 0 for k in comp)
        lid = feature_id(comp, 2) or f"{short}-{'lagoon' if lagoon else 'lake'}-{len(lakes) + 1}"
        if any(lk["id"] == lid for lk in lakes):
            lid = f"{lid}-{len(lakes) + 1}"
        poly = simplify(ring_px, pins)
        lakes.append(
            {
                "id": lid,
                "name": "Great Central Lake" if lid in central_lakes else lid.replace("-", " ").title(),
                "kind": "lake",
                "water_body": "lagoon" if lagoon else "inland_lake",
                "mask_class": 0 if lagoon else 2,
                "lake_islands": len(loops) - 1,
                "island_polygons_km": [ring for ring in (simplify(hole) for hole in loops[1:]) if len(ring) >= 3],
                "area_km2": round(len(comp) * pw_km * ph_km, 3),
                "center_km": [round(c, 3) for c in _ring_centroid(to_km(loops[0]))],
                "polygon_km": poly,
                "outer_polygon_km": simplify(loops[0]),
            }
        )

    chasms: list[dict[str, Any]] = []
    chasm_flat = bytearray(1 if (c == 3 and member[k]) else 0 for k, c in enumerate(cls))
    for comp in _components(chasm_flat, cw, ch, b"\x01"):
        if len(comp) < 4:
            continue
        cid = feature_id(comp, 3) or f"{short}-chasm-{len(chasms) + 1}"
        if any(c["id"] == cid for c in chasms):
            cid = f"{cid}-{len(chasms) + 1}"
        chasms.append({"id": cid, "polygon_km": simplify(_trace_loops(comp, chasm_flat, cw, ch, outer_only=True)[0])})

    if floating:
        for l_idx, spec in enumerate(prof.get("lakes") or []):
            poly = build_organic_lake(spec["center_km"][0], spec["center_km"][1], spec["rx_km"], spec["ry_km"], seed=l_idx + 1)
            lakes.append(
                {
                    "id": spec["id"], "name": spec["name"], "kind": "lake", "water_body": "sky_tarn", "mask_class": None,
                    "lake_islands": 0, "island_polygons_km": [], "center_km": spec["center_km"], "polygon_km": poly,
                    "outer_polygon_km": poly,
                }
            )

    def label_at(x_km: float, y_km: float) -> int:
        i = min(cw - 1, max(0, int((x0 + x_km) / pw_km) - i0))
        j = min(ch - 1, max(0, int((y0 + y_km) / ph_km) - j0))
        return lab[j * cw + i]

    labels = [bytearray(label_at(ix * STEP_KM, iy * STEP_KM) for ix in range(NX)) for iy in range(NY)]
    if floating:
        for lk in lakes:
            xs = [p[0] for p in lk["polygon_km"]]
            ys = [p[1] for p in lk["polygon_km"]]
            for iy in range(max(0, int(min(ys) / STEP_KM)), min(NY, int(max(ys) / STEP_KM) + 2)):
                for ix in range(max(0, int(min(xs) / STEP_KM)), min(NX, int(max(xs) / STEP_KM) + 2)):
                    if point_in_poly(ix * STEP_KM, iy * STEP_KM, lk["polygon_km"]):
                        labels[iy][ix] = LAKE
    return {
        "landmass": landmass,
        "islands": islands,
        "lakes": lakes,
        "chasms": chasms,
        "labels": labels,
        "stats": {"edge_cells_forced_to_land": forced, "islands_dropped_off_ocean_edges": dropped_islands},
    }


def portal_local_km(world_xy: list[float], continent_id: str) -> list[float]:
    """An L0 world point on this region's frame border, in local km, snapped exactly onto the nearest border line."""
    x0, y0, _, _ = load_l0()["regions"][continent_id]["world_bbox_km"]
    x = min(W_KM, max(0.0, round(world_xy[0] - x0, 4)))
    y = min(H_KM, max(0.0, round(world_xy[1] - y0, 4)))
    d = {"W": x, "E": W_KM - x, "N": y, "S": H_KM - y}
    side = min(d, key=lambda s: d[s])
    if side == "W":
        x = 0.0
    elif side == "E":
        x = W_KM
    elif side == "N":
        y = 0.0
    else:
        y = H_KM
    return [x, y]


def region_portals(continent_id: str) -> list[dict[str, Any]]:
    return [p for p in load_l0()["topology"]["border_portals"] if continent_id in p["continents"]]


def _inset(pt: list[float], km: float) -> list[float]:
    x, y = pt
    if x == 0.0:
        x = km
    elif x == W_KM:
        x = W_KM - km
    if y == 0.0:
        y = km
    elif y == H_KM:
        y = H_KM - km
    return [round(x, 4), round(y, 4)]


def river_crossing_world(portal: dict[str, Any]) -> list[float]:
    """Rivers cross a shared border beside its road portal, offset along the border so road and river never share a cell."""
    if frozenset(portal["continents"]) in RIVER_CROSSING_WORLD_KM:
        return RIVER_CROSSING_WORLD_KM[frozenset(portal["continents"])]
    a = portal["continents"][0]
    x0, y0, x1, y1 = load_l0()["regions"][a]["world_bbox_km"]
    wx, wy = portal["world_xy_km"]
    on_vertical = min(abs(wx - x0), abs(wx - x1)) <= min(abs(wy - y0), abs(wy - y1))
    if on_vertical:
        return [wx, round(wy + RIVER_PORTAL_OFFSET_KM, 4)]
    return [round(wx + RIVER_PORTAL_OFFSET_KM, 4), wy]


def watershed_chain(ws: dict[str, Any]) -> list[str]:
    """inflow region -> region holding the central lake(s) -> outflow region, from L0 watersheds + mask features."""
    l0 = load_l0()
    feats = {f["id"]: f for f in l0["surface"]["reference_mask"]["features"]}
    frame = l0["surface"]["world_frame_km"]
    mw, mh = l0["mask_size"]
    chain = [ws["inflow_region"]]
    for lake_id in ws["central_lakes"]:
        b = feats[lake_id]["bbox_px"]
        cx = (b[0] + b[2]) / 2 * frame["width_km"] / mw
        cy = (b[1] + b[3]) / 2 * frame["height_km"] / mh
        rid = next(
            r["id"] for r in l0["topology"]["regions"]
            if r["realm_id"] == "surface" and r["landform_class"] != "floating_sky"
            and r["world_bbox_km"][0] <= cx < r["world_bbox_km"][2] and r["world_bbox_km"][1] <= cy < r["world_bbox_km"][3]
        )
        if rid not in chain:
            chain.append(rid)
    if ws["outflow_region"] not in chain:
        chain.append(ws["outflow_region"])
    return chain


def _shared_portal(a: str, b: str) -> dict[str, Any]:
    return next(p for p in load_l0()["topology"]["border_portals"] if set(p["continents"]) == {a, b})


def _river_path(
    labels: list[bytearray],
    dem: list[list[float]],
    source: list[float],
    is_target: Any,
    stride: int = 2,
) -> list[list[float]]:
    """Cheapest dry-land path on a coarse grid from source to the first target node (prefers low ground, avoids the frame rim)."""
    nx, ny = (NX - 1) // stride + 1, (NY - 1) // stride + 1
    sx = min(nx - 1, int(round(source[0] / STEP_KM / stride)))
    sy = min(ny - 1, int(round(source[1] / STEP_KM / stride)))
    dist = {(sx, sy): 0.0}
    prev: dict[tuple[int, int], tuple[int, int]] = {}
    heap = [(0.0, sx, sy)]
    step_km = STEP_KM * stride
    while heap:
        d, x, y = heapq.heappop(heap)
        if d > dist.get((x, y), 1e18):
            continue
        gx, gy = x * stride, y * stride
        if (x, y) != (sx, sy) and is_target(gx, gy):
            path = [(x, y)]
            while path[-1] in prev:
                path.append(prev[path[-1]])
            path.reverse()
            return [[round(px * stride * STEP_KM, 4), round(py * stride * STEP_KM, 4)] for px, py in path]
        z0 = dem[gy][gx]
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            x2, y2 = x + dx, y + dy
            if not (0 <= x2 < nx and 0 <= y2 < ny):
                continue
            g2x, g2y = x2 * stride, y2 * stride
            target = is_target(g2x, g2y)
            if not target and labels[g2y][g2x] != LAND:
                continue
            rim = min(g2x * STEP_KM, W_KM - g2x * STEP_KM, g2y * STEP_KM, H_KM - g2y * STEP_KM)
            cost = step_km * math.hypot(dx, dy) * (1.0 + dem[g2y][g2x] / (150.0 * SCALE) + (3.0 if rim < 0.35 * SCALE and not target else 0.0))
            cost += max(0.0, dem[g2y][g2x] - z0) * 0.004
            nd = d + cost
            if nd < dist.get((x2, y2), 1e18):
                dist[(x2, y2)] = nd
                prev[(x2, y2)] = (x, y)
                heapq.heappush(heap, (nd, x2, y2))
    raise RuntimeError(f"no river path from {source}")


def _decimate(path: list[list[float]], every_km: float = 0.5 * SCALE) -> list[list[float]]:
    out = [path[0]]
    acc = 0.0
    for a, b in zip(path, path[1:]):
        acc += math.hypot(b[0] - a[0], b[1] - a[1])
        if acc >= every_km:
            out.append(b)
            acc = 0.0
    if out[-1] != path[-1]:
        if len(out) > 1 and math.hypot(out[-1][0] - path[-1][0], out[-1][1] - path[-1][1]) < every_km * 0.4:
            out[-1] = path[-1]
        else:
            out.append(path[-1])
    return out


def plan_rivers(
    continent_id: str,
    region_name: str,
    surf: dict[str, Any],
    dem: list[list[float]],
) -> list[dict[str, Any]]:
    """River specs whose every mouth is an L0-allowed sink: an ocean edge coast, an inland lake, or a neighbour's inflow crossing."""
    l0 = load_l0()
    region = l0["regions"][continent_id]
    labels = surf["labels"]
    lakes = sorted((lk for lk in surf["lakes"] if lk["water_body"] != "lagoon"), key=lambda lk: -len(lk["polygon_km"]))
    edge_types = region["edge_types"]

    def rim_km(gx: int, gy: int) -> float:
        return min(gx * STEP_KM, W_KM - gx * STEP_KM, gy * STEP_KM, H_KM - gy * STEP_KM)

    def ocean_target(gx: int, gy: int) -> bool:
        if labels[gy][gx] != OCEAN or rim_km(gx, gy) < 0.3 * SCALE:
            return False
        if not any(
            0 <= gy + dy < NY and 0 <= gx + dx < NX and labels[gy + dy][gx + dx] == LAND
            for dx in (-1, 0, 1) for dy in (-1, 0, 1)
        ):
            return False
        x, y = gx * STEP_KM, gy * STEP_KM
        return all(
            edge_types[wtg.dir_bin(min(W_KM, max(0.0, x + ox)), min(H_KM, max(0.0, y + oy)), W_KM, H_KM)] == "ocean"
            for ox, oy in ((0, 0), (0.6 * SCALE, 0), (-0.6 * SCALE, 0), (0, 0.6 * SCALE), (0, -0.6 * SCALE))
        )

    def lake_target(lake: dict[str, Any], sector: tuple[float, float] = (-180.0, 180.0)) -> Any:
        poly = lake["polygon_km"]
        cx, cy = lake["center_km"]
        return lambda gx, gy: (
            labels[gy][gx] == LAKE
            and sector[0] <= math.degrees(math.atan2(cy - gy * STEP_KM, gx * STEP_KM - cx)) <= sector[1]
            and point_in_poly(gx * STEP_KM, gy * STEP_KM, poly)
        )

    def point_target(pt: list[float]) -> Any:
        tx, ty = int(round(pt[0] / STEP_KM)), int(round(pt[1] / STEP_KM))
        return lambda gx, gy: abs(gx - tx) <= 2 and abs(gy - ty) <= 2

    inland_km = _coast_distance_km([[labels[iy][ix] != LAND for ix in range(NX)] for iy in range(NY)])

    def highland_source(avoid: list[list[float]]) -> list[float]:
        best = None
        for iy in range(0, NY, 2):
            for ix in range(0, NX, 2):
                if labels[iy][ix] != LAND or rim_km(ix, iy) < 0.6 * SCALE:
                    continue
                x, y = ix * STEP_KM, iy * STEP_KM
                if any(math.hypot(x - ax, y - ay) < 1.5 * SCALE for ax, ay in avoid):
                    continue
                # A source at least 1 km from any shore beats a higher one on the coast (no 100 m rivers on islands).
                key = (min(inland_km[iy][ix], 1.0 * SCALE), dem[iy][ix], -iy, -ix)
                if best is None or key > best[0]:
                    best = (key, [round(x, 4), round(y, 4)])
        if best is None:
            raise RuntimeError(f"{continent_id}: no highland river source")
        return best[1]

    def shore_cell_near(lake: dict[str, Any], toward: list[float]) -> list[float]:
        best = None
        for iy in range(1, NY - 1):
            for ix in range(1, NX - 1):
                if labels[iy][ix] != LAND or rim_km(ix, iy) < 0.6 * SCALE:
                    continue
                if not any(labels[iy + dy][ix + dx] == LAKE for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                    continue
                x, y = ix * STEP_KM, iy * STEP_KM
                if dist_to_poly(x, y, lake["polygon_km"]) > 0.12 * SCALE:
                    continue
                d = math.hypot(x - toward[0], y - toward[1])
                if best is None or d < best[0]:
                    best = (d, [round(x, 4), round(y, 4)])
        if best is None:
            raise RuntimeError(f"{continent_id}: lake {lake['id']} has no dry shore")
        return best[1]

    specs: list[dict[str, Any]] = []
    for ws in l0["topology"]["watersheds"]:
        chain = watershed_chain(ws)
        if continent_id not in chain:
            continue
        pos = chain.index(continent_id)
        up = _inset(portal_local_km(river_crossing_world(_shared_portal(chain[pos - 1], continent_id)), continent_id), RIVER_BORDER_INSET_KM) if pos > 0 else None
        down = _inset(portal_local_km(river_crossing_world(_shared_portal(continent_id, chain[pos + 1])), continent_id), RIVER_BORDER_INSET_KM) if pos < len(chain) - 1 else None
        central = [lk for lk in lakes if lk["id"] in ws["central_lakes"]]
        if central:
            lake = central[0]
            if up:
                specs.append({"id": f"{_region_short(continent_id)}-inflow", "name": f"{region_name} Inflow", "source": up, "target": lake_target(lake, INFLOW_MOUTH_SECTOR_DEG.get(lake["id"], (-180.0, 180.0))), "sink": "lake", "flows_to": lake["id"], "widths": [70, 95, 125, 160]})
            if down:
                specs.append({"id": "glaze-river" if lake["id"] == "hearthbloom-great-lake" else f"{lake['id']}-outflow", "name": "Glaze River" if lake["id"] == "hearthbloom-great-lake" else f"{lake['name']} Outflow", "source": shore_cell_near(lake, down), "target": point_target(down), "sink": "portal", "sink_xy": down, "flows_to": chain[pos + 1], "widths": [110, 135, 160, 190]})
        elif pos == 0 and down:
            specs.append({"id": f"{_region_short(continent_id)}-meltwater", "name": f"{region_name} Meltwater", "source": highland_source([down]), "target": point_target(down), "sink": "portal", "sink_xy": down, "flows_to": chain[pos + 1], "widths": [40, 60, 85, 115, 140]})
        elif up:
            specs.append({"id": f"{_region_short(continent_id)}-lower-reach", "name": f"{region_name} Lower Reach", "source": up, "target": ocean_target, "sink": "ocean", "flows_to": continent_id, "widths": [170, 200, 235, 270, 310]})
    if not specs:
        src = highland_source([])
        if region["sea_edges"]:
            specs.append({"id": f"{_region_short(continent_id)}-highland-river", "name": f"{region_name} Highland River", "source": src, "target": ocean_target, "sink": "ocean", "flows_to": continent_id, "widths": [40, 70, 105, 140, 175]})
        elif lakes:
            specs.append({"id": f"{_region_short(continent_id)}-highland-river", "name": f"{region_name} Highland River", "source": src, "target": lake_target(lakes[0]), "sink": "lake", "flows_to": lakes[0]["id"], "widths": [30, 50, 75, 100, 125]})
    for spec in specs:
        path = _river_path(labels, dem, spec["source"], spec["target"])
        path[0] = spec["source"]
        if spec.get("sink_xy"):
            path[-1] = spec["sink_xy"]
        spec["pts"] = _decimate(path)
    return specs


def sample_grid(grid: list[list[float]], x_km: float, y_km: float) -> float:
    fx = max(0.0, min(NX - 1.001, x_km / STEP_KM))
    fy = max(0.0, min(NY - 1.001, y_km / STEP_KM))
    ix, iy = int(fx), int(fy)
    tx, ty = fx - ix, fy - iy
    return (
        (grid[iy][ix] * (1 - tx) + grid[iy][ix + 1] * tx) * (1 - ty)
        + (grid[iy + 1][ix] * (1 - tx) + grid[iy + 1][ix + 1] * tx) * ty
    )


def slope_pct_at(grid: list[list[float]], x_km: float, y_km: float) -> float:
    h = STEP_KM
    dzx = (sample_grid(grid, min(W_KM, x_km + h), y_km) - sample_grid(grid, max(0.0, x_km - h), y_km)) / (2.0 * STEP_M)
    dzy = (sample_grid(grid, x_km, min(H_KM, y_km + h)) - sample_grid(grid, x_km, max(0.0, y_km - h))) / (2.0 * STEP_M)
    return math.hypot(dzx, dzy) * 100.0


def is_point_in_water(
    x_km: float,
    y_km: float,
    wmask: list[list[bool]],
    river_entries: list[dict[str, Any]],
    lake_polys: list[list[list[float]]],
) -> bool:
    ix = max(0, min(NX - 1, int(round(x_km / STEP_KM))))
    iy = max(0, min(NY - 1, int(round(y_km / STEP_KM))))
    if wmask[iy][ix]:
        return True
    if any(point_in_poly(x_km, y_km, lp) for lp in lake_polys):
        return True
    return any(point_in_poly(x_km, y_km, rv["banks_polygon_km"]) for rv in river_entries)


def snap_to_dry_bank(
    x_km: float,
    y_km: float,
    grid: list[list[float]],
    wmask: list[list[bool]],
    river_entries: list[dict[str, Any]],
    lake_polys: list[list[list[float]]],
    land_grid: list[bytearray] | None = None,
) -> list[float]:
    def on_mainland(cx: float, cy: float) -> bool:
        ix, iy = _cell(cx, cy)
        # One dry cell of clearance on every side, so roads to the point never graze a shore.
        if any(wmask[y][x] for y in range(max(0, iy - 1), min(NY, iy + 2)) for x in range(max(0, ix - 1), min(NX, ix + 2))):
            return False
        return land_grid is None or land_grid[iy][ix] == LAND

    def has_safe_gate(cx: float, cy: float) -> bool:
        g = 0.07 * SCALE
        for dx_g, dy_g in ((0.0, -g), (g, 0.0), (0.0, g), (-g, 0.0)):
            gx, gy = max(0.0, min(W_KM, cx + dx_g)), max(0.0, min(H_KM, cy + dy_g))
            if not is_point_in_water(gx, gy, wmask, river_entries, lake_polys) and slope_pct_at(grid, gx, gy) <= 24.0:
                return True
        return False

    if on_mainland(x_km, y_km) and not is_point_in_water(x_km, y_km, wmask, river_entries, lake_polys) and slope_pct_at(grid, x_km, y_km) <= 22.0 and has_safe_gate(x_km, y_km):
        return [round(x_km, 3), round(y_km, 3)]
    ix0 = max(1, min(NX - 2, int(round(x_km / STEP_KM))))
    iy0 = max(1, min(NY - 2, int(round(y_km / STEP_KM))))
    best = None
    for rad in range(1, max(NX, NY)):
        for dy in range(-rad, rad + 1):
            for dx in range(-rad, rad + 1):
                if abs(dx) != rad and abs(dy) != rad:
                    continue
                ix, iy = ix0 + dx, iy0 + dy
                if not (2 <= ix < NX - 2 and 2 <= iy < NY - 2):
                    continue
                cx, cy = ix * STEP_KM, iy * STEP_KM
                if not on_mainland(cx, cy) or is_point_in_water(cx, cy, wmask, river_entries, lake_polys):
                    continue
                slp = slope_pct_at(grid, cx, cy)
                if slp <= 22.0 and has_safe_gate(cx, cy):
                    d = math.hypot(dx, dy)
                    if best is None or d < best[0]:
                        best = (d, [round(cx, 3), round(cy, 3)])
        if best is not None:
            return best[1]
    raise RuntimeError(f"snap_to_dry_bank exhausted search around ({x_km}, {y_km}) with no dry cell <=22% slope")


def compute_frame_overshoot_m(doc: dict[str, Any]) -> float:
    worst_km = 0.0
    def check(pt: list[float]) -> None:
        nonlocal worst_km
        x, y = float(pt[0]), float(pt[1])
        worst_km = max(worst_km, -x, x - W_KM, -y, y - H_KM)

    for p in doc.get("landmass_km") or []:
        check(p)
    for isl in doc.get("islands_km") or []:
        for p in isl:
            check(p)
    for h in doc.get("hydrology") or []:
        for key in ("waypoints_km", "centerline_smooth_km", "banks_polygon_km", "polygon_km"):
            for p in h.get(key) or []:
                check(p)
        if h.get("center_km"):
            check(h["center_km"])
    for d in doc.get("districts") or []:
        check(d["center_km"])
    for n in doc.get("nodes") or []:
        check([n["x_km"], n["y_km"]])
    return round(worst_km * 1000.0, 2)


def scale_profile(prof: dict[str, Any]) -> dict[str, Any]:
    """Profile features were drawn on a 12x10 km sheet; rescale them into the region's L0 frame."""
    sx, sy = W_KM / PROFILE_W_KM, H_KM / PROFILE_H_KM
    s = math.sqrt(sx * sy)

    def pt(p: list[float]) -> list[float]:
        return [round(p[0] * sx, 3), round(p[1] * sy, 3)]

    out = dict(prof)
    out["max_peak_m"] = scaled(prof["max_peak_m"], 2)
    out["ridges"] = [{**r, "x_km": round(r["x_km"] * sx, 3), "y_km": round(r["y_km"] * sy, 3), "rx_km": round(r["rx_km"] * sx, 3), "ry_km": round(r["ry_km"] * sy, 3), "amp_m": scaled(r["amp_m"], 2)} for r in prof.get("ridges") or []]
    out["escarpment_ridges"] = [{**e, "pts": [pt(p) for p in e["pts"]], "width_km": round(e["width_km"] * s, 3), "amp_m": scaled(e["amp_m"], 2)} for e in prof.get("escarpment_ridges") or []]
    out["crater_basins"] = [
        {**c, "center_km": pt(c["center_km"]), "inner_rx_km": round(c["inner_rx_km"] * sx, 3), "inner_ry_km": round(c["inner_ry_km"] * sy, 3), "rim_width_km": round(c["rim_width_km"] * s, 3), "rim_amp_m": scaled(c["rim_amp_m"], 2)}
        for c in prof.get("crater_basins") or []
    ]
    out["canyon_gorges"] = [{**g, "pts": [pt(p) for p in g["pts"]], "half_width_km": round(g["half_width_km"] * s, 3), "depth_m": scaled(g["depth_m"], 2)} for g in prof.get("canyon_gorges") or []]
    for key in ("macro_zones", "plateau_terraces"):
        out[key] = [{**z, "poly_km": [pt(p) for p in z["poly_km"]]} for z in prof.get(key) or []]
    out["iconic_landmarks"] = [{**lm, "x_km": round(lm["x_km"] * sx, 3), "y_km": round(lm["y_km"] * sy, 3), "radius_km": round(lm["radius_km"] * s, 3)} for lm in prof.get("iconic_landmarks") or []]
    out["lakes"] = [{**lk, "center_km": pt(lk["center_km"]), "rx_km": round(lk["rx_km"] * sx, 3), "ry_km": round(lk["ry_km"] * sy, 3)} for lk in prof.get("lakes") or []]
    return out


def _cell(x_km: float, y_km: float) -> tuple[int, int]:
    return max(0, min(NX - 1, int(round(x_km / STEP_KM)))), max(0, min(NY - 1, int(round(y_km / STEP_KM))))


def _nearest_cell(x_km: float, y_km: float, pred: Any) -> list[float]:
    ix0, iy0 = _cell(x_km, y_km)
    for rad in range(0, max(NX, NY)):
        hits = [
            (math.hypot(dx, dy), ix0 + dx, iy0 + dy)
            for dy in range(-rad, rad + 1)
            for dx in range(-rad, rad + 1)
            if max(abs(dx), abs(dy)) == rad and 0 <= ix0 + dx < NX and 0 <= iy0 + dy < NY and pred(ix0 + dx, iy0 + dy)
        ]
        if hits:
            _, ix, iy = min(hits)
            return [round(ix * STEP_KM, 3), round(iy * STEP_KM, 3)]
    raise RuntimeError(f"no cell near ({x_km}, {y_km})")


PENINSULA_SEARCH_KM = 1.0 * SCALE
PENINSULA_SHORE_KM = (0.08 * SCALE, 0.25 * SCALE)
LOCK_KEYS = ("map_tier", "water_wrap_dirs", "dry_dirs", "town_3d_plan")


def _map_position_km(d: dict[str, Any]) -> list[float] | None:
    mp = (d.get("geography") or {}).get("map_position")
    if not mp or "x" not in mp or "y" not in mp:
        return None
    m = 1.0 * SCALE
    return [max(m, min(W_KM - m, float(mp["x"]) / 100.0 * W_KM)), max(m, min(H_KM - m, float(mp["y"]) / 100.0 * H_KM))]


def _peninsula_xy(lock: dict[str, Any], lake: dict[str, Any], surf: dict[str, Any], center: list[float]) -> tuple[float, float]:
    """Dry shore cell within PENINSULA_SEARCH_KM of the district centre whose water wraps the lock's water_wrap_dirs and not
    its dry_dirs: most sectors satisfied, then the weakest water sector strongest, the wettest dry sector driest, nearest."""
    labels, outer = surf["labels"], lake["outer_polygon_km"]
    want_water, want_dry = lock["water_wrap_dirs"], lock["dry_dirs"]

    def wet(x: float, y: float) -> bool:
        if not (0.0 <= x <= W_KM and 0.0 <= y <= H_KM):
            return False
        ix, iy = _cell(x, y)
        return labels[iy][ix] in (OCEAN, LAKE)

    best = None
    probe = emp.probe_radii_km(PX_PER_KM)
    for iy in range(NY):
        for ix in range(NX):
            x, y = ix * STEP_KM, iy * STEP_KM
            prox = math.hypot(x - center[0], y - center[1])
            if prox > PENINSULA_SEARCH_KM or labels[iy][ix] != LAND or point_in_poly(x, y, outer):
                continue
            if not PENINSULA_SHORE_KM[0] <= dist_to_poly(x, y, outer) <= PENINSULA_SHORE_KM[1]:
                continue
            fr = emp.sector_fracs(x, y, wet, probe)
            sat = sum(fr[d] >= emp.WATER_FRAC_MIN for d in want_water) + sum(fr[d] <= emp.WATER_FRAC_MIN for d in want_dry)
            key = (-sat, -round(min(fr[d] for d in want_water), 2), round(max((fr[d] for d in want_dry), default=0.0), 2), round(prox, 4), ix, iy)
            best = min(best, key) if best else key
    if best is None or -best[0] < len(want_water) + len(want_dry):
        raise RuntimeError(f"no dry shore cell for {lock['town_id']} within {PENINSULA_SEARCH_KM} km of its district centre on {lock['lake_id']} wraps {want_water} and keeps {want_dry} dry")
    return best[-2] * STEP_KM, best[-1] * STEP_KM


def town_lock_anchors(continent_id: str, surf: dict[str, Any], all_dists: dict[str, dict[str, Any]] | None = None) -> dict[str, dict[str, Any]]:
    """L0 town_locks: a lakeside_cliff town sits on dry land just outside the lake shore, on its shore_dirs side;
    a lakeside_peninsula town sits on the shore cell whose sector water matches its water_wrap_dirs / dry_dirs."""
    out: dict[str, dict[str, Any]] = {}
    for lock in load_l0()["topology"]["town_locks"]:
        if lock["region_id"] != continent_id:
            continue
        lake = next((lk for lk in surf["lakes"] if lk["id"] == lock["lake_id"]), None)
        if lake is None:
            raise ValueError(f"{continent_id}: town lock {lock['town_id']} names lake {lock['lake_id']!r}, which the surface mask does not hold")
        poly = lake["polygon_km"]
        if lock["placement"] == "lakeside_peninsula":
            center = _map_position_km((all_dists or {}).get(lock["district_id"]) or {}) or lake["center_km"]
            px, py = _peninsula_xy(lock, lake, surf, center)
        else:
            ux = sum(DIR_VEC[d][0] for d in lock["shore_dirs"])
            uy = sum(DIR_VEC[d][1] for d in lock["shore_dirs"])
            norm = math.hypot(ux, uy)
            ux, uy = ux / norm, uy / norm
            cx, cy = lake["center_km"]
            sx, sy = max(poly, key=lambda p: (p[0] - cx) * ux + (p[1] - cy) * uy)
            for k in range(1, 40):
                px, py = sx + ux * 0.02 * SCALE * k, sy + uy * 0.02 * SCALE * k
                ix, iy = _cell(px, py)
                if surf["labels"][iy][ix] == LAND and not point_in_poly(px, py, poly) and dist_to_poly(px, py, poly) >= 0.09 * SCALE:
                    break
            else:
                raise RuntimeError(f"{continent_id}: no dry shore for {lock['town_id']} on the {lock['shore_dirs']} side of {lock['lake_id']}")
        out[lock["town_id"]] = {
            "x_km": round(px, 3),
            "y_km": round(py, 3),
            "placement": lock["placement"],
            "lake_id": lock["lake_id"],
            "shore_dirs": lock["shore_dirs"],
            "lock_status": lock["status"],
            "district_id": lock["district_id"],
            "shore_distance_m": round(dist_to_poly(px, py, poly) * 1000.0, 1),
            **{k: lock[k] for k in LOCK_KEYS if k in lock},
        }
    return out


def _clear_of_locks(px: float, py: float, a: float, locked: list[tuple[float, float, float]], snap: Any) -> tuple[float, float]:
    """Push a non-town node out of every locked town's sibling clearance (0.85 km capital/peninsula, 0.55 km other)."""
    if all(math.hypot(px - tx, py - ty) >= need for tx, ty, need in locked):
        return px, py
    tx, ty, need = min(locked, key=lambda t: math.hypot(px - t[0], py - t[1]) - t[2])
    base = math.atan2(py - ty, px - tx) if math.hypot(px - tx, py - ty) > 1e-9 else a
    m = 0.85 * SCALE
    for extra in (0.05 * SCALE, 0.15 * SCALE, 0.3 * SCALE):
        for k in range(16):
            ang = base + (k + 1) // 2 * (math.pi / 8.0) * (1 if k % 2 else -1)
            cx = max(m, min(W_KM - m, tx + (need + extra) * math.cos(ang)))
            cy = max(m, min(H_KM - m, ty + (need + extra) * math.sin(ang)))
            sx, sy = snap(cx, cy)
            if all(math.hypot(sx - ox, sy - oy) >= n for ox, oy, n in locked):
                return sx, sy
    raise RuntimeError(f"no spot clear of locked towns near ({px:.3f}, {py:.3f})")


def _coast_distance_km(sea: list[list[bool]]) -> list[list[float]]:
    inf = float("inf")
    dist = [[0.0 if sea[iy][ix] else inf for ix in range(NX)] for iy in range(NY)]
    q = deque((ix, iy) for iy in range(NY) for ix in range(NX) if sea[iy][ix])
    while q:
        ix, iy = q.popleft()
        nd = dist[iy][ix] + STEP_KM
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            x2, y2 = ix + dx, iy + dy
            if 0 <= x2 < NX and 0 <= y2 < NY and dist[y2][x2] > nd:
                dist[y2][x2] = nd
                q.append((x2, y2))
    return dist


def build_dem(
    continent_id: str,
    prof: dict[str, Any],
    labels: list[bytearray],
    anchors: dict[str, dict[str, Any]],
) -> tuple[list[list[float]], list[list[bool]]]:
    sea_mask = [[labels[iy][ix] == OCEAN for ix in range(NX)] for iy in range(NY)]
    coast_d = _coast_distance_km(sea_mask)
    pads = []
    for p in region_portals(continent_id):
        pads.append((portal_local_km(p["world_xy_km"], continent_id), PORTAL_DEFAULT_Z_M if p["world_z_m"] is None else float(p["world_z_m"])))
    dem: list[list[float]] = []
    for iy in range(NY):
        y = iy * STEP_KM
        row = []
        for ix in range(NX):
            x = ix * STEP_KM
            lab = labels[iy][ix]
            if lab == OCEAN:
                row.append(0.0)
                continue
            if lab == ISLAND:
                row.append(14.0 * SCALE)
                continue
            z = 22.0 * SCALE + 48.0 * SCALE * smoothstep(0.0, 0.85 * SCALE, coast_d[iy][ix])
            for rg in prof["ridges"]:
                d = math.hypot((x - rg["x_km"]) / rg["rx_km"], (y - rg["y_km"]) / rg["ry_km"])
                z += rg["amp_m"] * math.exp(-d * d)
            for er in prof["escarpment_ridges"]:
                d = dist_to_poly(x, y, er["pts"], closed=False)
                z += min(85.0 * SCALE, float(er["amp_m"]) * 0.55) * math.exp(-((d / max(0.95 * SCALE, float(er["width_km"]) * 1.6)) ** 2))
            for cb in prof["crater_basins"]:
                cx, cy = cb["center_km"]
                rn = math.hypot((x - cx) / cb["inner_rx_km"], (y - cy) / cb["inner_ry_km"])
                z += min(105.0 * SCALE, float(cb["rim_amp_m"]) * 0.45) * math.exp(-(((rn - 1.22) / (max(0.75 * SCALE, float(cb["rim_width_km"]) * 1.35) / SCALE)) ** 2))
                if rn < 0.95:
                    z = max(24.0 * SCALE, z - 22.0 * SCALE * (1.0 - rn))
            for cg in prof["canyon_gorges"]:
                d = dist_to_poly(x, y, cg["pts"], closed=False)
                hw = max(0.55 * SCALE, float(cg["half_width_km"]))
                z = max(14.0 * SCALE, z - min(46.0 * SCALE, float(cg["depth_m"]) * 0.42) * (1.0 - smoothstep(hw * 0.35, hw * 2.1, d)))
            for a in anchors.values():
                z += 16.0 * SCALE * math.exp(-((math.hypot(x - a["x_km"], y - a["y_km"]) / (0.3 * SCALE)) ** 2))
            z = min(prof["max_peak_m"], z)
            for (px, py), pz in pads:
                d = math.hypot(x - px, y - py)
                if d < PORTAL_PAD_KM:
                    w = 1.0 if d <= 0.12 * SCALE else smoothstep(PORTAL_PAD_KM, 0.12 * SCALE, d)
                    z = z * (1.0 - w) + pz * w
            row.append(round(z, 2))
        dem.append(row)
    return dem, sea_mask


def load_local_creeks(continent_id: str) -> list[dict[str, Any]]:
    """Creek specs from the optional <studio>/maps/local-creeks.json; none when the file or the continent key is absent."""
    path = Path(os.environ.get("ATLAS_STUDIO_DIR", STUDIO_DIR)) / "maps" / "local-creeks.json"
    if not path.exists():
        return []
    entries = json.loads(path.read_text(encoding="utf-8")).get("continents", {}).get(continent_id) or []
    specs = []
    for e in entries:
        missing = [k for k in ("id", "name", "widths", "pts", "sink", "flows_to") if k not in e]
        if missing:
            raise ValueError(f"{path}: {continent_id} creek {e.get('id')!r} lacks {missing}")
        widths = [float(w) for w in e["widths"]]
        pts = [[float(x), float(y)] for x, y in e["pts"]]
        if len(widths) < 2 or widths[-1] >= 120 or len(pts) < 2:
            raise ValueError(f"{path}: {continent_id}/{e['id']} needs >= 2 widths ending under 120 m and >= 2 pts")
        if e["sink"] not in ("lake", "ocean"):
            raise ValueError(f"{path}: {continent_id}/{e['id']} sink must be lake or ocean, got {e['sink']!r}")
        specs.append({"id": e["id"], "name": e["name"], "widths": widths, "pts": pts, "sink": e["sink"], "flows_to": e["flows_to"]})
    return specs


def build_rivers(
    continent_id: str,
    specs: list[dict[str, Any]],
    landmass: list[list[float]],
    labels: list[bytearray],
) -> list[dict[str, Any]]:
    out = []
    for rspec in specs:
        r_seed = int(hashlib.sha256(f"{continent_id}:{rspec['id']}".encode()).hexdigest()[:8], 16) % 10000 + 1
        is_creek = rspec["widths"][-1] < 120 * SCALE
        for amp_scale in (CREEK_MEANDER, CREEK_MEANDER / 2, 0.0) if is_creek else (1.0, 0.5, 0.0):
            cl, _ = build_banks(rspec["pts"], rspec["widths"], meander_seed=r_seed, amp_scale=amp_scale)
            if all(labels[_cell(*p)[1]][_cell(*p)[0]] == LAND for p in cl[:-3]):
                break
        else:
            raise RuntimeError(f"{continent_id}/{rspec['id']}: river leaves the land even without meanders")
        clipped: list[list[float]] = []
        for pt in cl:
            if point_in_poly(pt[0], pt[1], landmass):
                clipped.append(pt)
            elif clipped:
                p_in = clipped[-1]
                lo, hi = 0.0, 1.0
                for _ in range(12):
                    mid = 0.5 * (lo + hi)
                    if point_in_poly(p_in[0] + (pt[0] - p_in[0]) * mid, p_in[1] + (pt[1] - p_in[1]) * mid, landmass):
                        lo = mid
                    else:
                        hi = mid
                edge_pt = [round(p_in[0] + (pt[0] - p_in[0]) * lo, 3), round(p_in[1] + (pt[1] - p_in[1]) * lo, 3)]
                if math.hypot(edge_pt[0] - p_in[0], edge_pt[1] - p_in[1]) > 0.002 * SCALE:
                    clipped.append(edge_pt)
                break
        if len(clipped) < 2:
            raise RuntimeError(f"{continent_id}/{rspec['id']}: river clipped to under 2 points by the landmass")
        cl = clipped
        arc = [0.0]
        for i in range(1, len(cl)):
            arc.append(arc[-1] + math.hypot(cl[i][0] - cl[i - 1][0], cl[i][1] - cl[i - 1][1]))
        tot = arc[-1] or 1.0
        widths = rspec["widths"]
        left_b, right_b = [], []
        for i, (cx_p, cy_p) in enumerate(cl):
            pos = (arc[i] / tot) * (len(widths) - 1)
            idx_w = min(len(widths) - 2, int(pos))
            frac = pos - idx_w
            half_km = (widths[idx_w] * (1 - frac) + widths[idx_w + 1] * frac) / 2000.0
            j0, j1 = (0, 1) if i == 0 else ((len(cl) - 2, len(cl) - 1) if i == len(cl) - 1 else (i - 1, i + 1))
            tx, ty = cl[j1][0] - cl[j0][0], cl[j1][1] - cl[j0][1]
            L = math.hypot(tx, ty) or 1.0
            for sign, bucket in ((1.0, left_b), (-1.0, right_b)):
                bx = max(0.0, min(W_KM, cx_p - sign * ty / L * half_km))
                by = max(0.0, min(H_KM, cy_p + sign * tx / L * half_km))
                if not point_in_poly(bx, by, landmass):
                    lo, hi = 0.0, 1.0
                    for _ in range(10):
                        mid = 0.5 * (lo + hi)
                        if point_in_poly(cx_p + (bx - cx_p) * mid, cy_p + (by - cy_p) * mid, landmass):
                            lo = mid
                        else:
                            hi = mid
                    bx, by = cx_p + (bx - cx_p) * lo, cy_p + (by - cy_p) * lo
                bucket.append([round(bx, 3), round(by, 3)])
        entry = {
            "id": rspec["id"],
            "name": rspec["name"],
            "kind": "creek" if is_creek else "river",
            "width_profile_m": widths,
            "waypoints_km": rspec["pts"],
            "centerline_smooth_km": cl,
            "banks_polygon_km": left_b + list(reversed(right_b)),
            "sink": rspec["sink"],
            "flows_to": rspec["flows_to"],
        }
        if rspec.get("sink_xy"):
            entry["sink_xy_km"] = rspec["sink_xy"]
        out.append(entry)
    return out


def carve_rivers(
    dem: list[list[float]],
    sea_mask: list[list[bool]],
    labels: list[bytearray],
    rivers: list[dict[str, Any]],
) -> tuple[list[list[float]], list[list[bool]]]:
    """Strictly non-increasing channel profiles, valleys carved around them, lakes lowered (rivers only ever lower the DEM)."""
    dem2 = [list(r) for r in dem]
    water = [[sea_mask[iy][ix] or labels[iy][ix] == LAKE for ix in range(NX)] for iy in range(NY)]
    for rv in rivers:
        cl = rv["centerline_smooth_km"]
        running = sample_grid(dem2, cl[0][0], cl[0][1])
        z_prof = []
        for pt in cl:
            running = min(running, sample_grid(dem2, pt[0], pt[1]))
            z_prof.append(running)
        if z_prof[0] <= z_prof[-1] + 5.0 * SCALE:
            z_prof[0] = z_prof[-1] + 25.0 * SCALE
        for idx in range(1, len(z_prof)):
            z_prof[idx] = min(z_prof[idx], z_prof[0] - (z_prof[0] - z_prof[-1]) * (idx / max(1, len(z_prof) - 1)))
        rv["_z_prof"] = z_prof
    near: dict[tuple[int, int], list[Any]] = {}
    for rv in rivers:
        carve = CREEK_CARVE if rv.get("kind") == "creek" else RIVER_CARVE
        reach_km, channel_km = carve[0], carve[1]
        reach = int(reach_km / STEP_KM) + 1
        for pt, zp in zip(rv["centerline_smooth_km"], rv["_z_prof"]):
            cx, cy = _cell(pt[0], pt[1])
            for iy in range(max(0, cy - reach), min(NY, cy + reach + 1)):
                for ix in range(max(0, cx - reach), min(NX, cx + reach + 1)):
                    if sea_mask[iy][ix]:
                        continue
                    d = math.hypot(ix * STEP_KM - pt[0], iy * STEP_KM - pt[1])
                    if d >= reach_km:
                        continue
                    rec = near.setdefault((ix, iy), [1e9, 0.0, 1e9, carve])
                    if d < rec[0]:
                        rec[0], rec[1], rec[3] = d, zp, carve
                    if d <= channel_km:
                        rec[2] = min(rec[2], zp)
    for (ix, iy), (best_d, best_z, near_z, carve) in near.items():
        x, y = ix * STEP_KM, iy * STEP_KM
        in_riv = best_d <= 0.2 * SCALE and any(point_in_poly(x, y, rv["banks_polygon_km"]) for rv in rivers)
        if in_riv:
            water[iy][ix] = True
        ch_z = near_z if near_z < 1e9 else best_z
        on_channel = in_riv or best_d <= carve[1]
        w_carve = 1.0 if on_channel else math.exp(-((best_d / carve[2]) ** 2))
        target_z = max(0.0, ch_z - (carve[3] if on_channel else 0.0))
        if target_z < dem2[iy][ix]:
            dem2[iy][ix] = round(dem2[iy][ix] * (1.0 - w_carve) + target_z * w_carve, 2)
    for iy in range(NY):
        for ix in range(NX):
            if labels[iy][ix] == LAKE and (ix, iy) not in near:
                dem2[iy][ix] = round(max(2.0 * SCALE, dem2[iy][ix] - 8.0 * SCALE), 2)
    for _pass in range(3):
        for rv in rivers:
            cl = rv["centerline_smooth_km"]
            running_z = sample_grid(dem2, cl[0][0], cl[0][1])
            for pt in cl:
                fx, fy = pt[0] / STEP_KM, pt[1] / STEP_KM
                ix0, iy0 = max(0, min(NX - 2, int(fx))), max(0, min(NY - 2, int(fy)))
                cur_z = sample_grid(dem2, pt[0], pt[1])
                if cur_z > running_z:
                    cap = round(max(0.0, running_z), 2)
                    for cy in (iy0, iy0 + 1):
                        for cx in (ix0, ix0 + 1):
                            if not sea_mask[cy][cx] and dem2[cy][cx] > cap:
                                dem2[cy][cx] = cap
                    cur_z = sample_grid(dem2, pt[0], pt[1])
                running_z = min(running_z, cur_z)
    for rv in rivers:
        rv.pop("_z_prof", None)
    return dem2, water


def world_gate_metrics(doc: dict[str, Any], continent_id: str) -> dict[str, Any]:
    """The WORLD-01/02/04 metrics of world_topology_gates.py, measured on this document before it is written."""
    l0 = load_l0()
    region = l0["regions"][continent_id]
    s = wtg.Step03(doc)
    et = region["edge_types"]
    n, details = wtg.watershed_drainage_errors(s, et)
    out: dict[str, Any] = {
        "false_sea_edge_pct": wtg.false_sea_edge_pct(s, et),
        "forbidden_islands_count": wtg.forbidden_island_count(s.islands, s, et),
        "forbidden_delta_islands_count": wtg.forbidden_island_count(s.deltas, s, et),
        "watershed_drainage_errors": n,
        "watershed_drainage_details": details,
        "parent_mask_iou": None,
    }
    if region["landform_class"] != "floating_sky":
        frame = l0["surface"]["world_frame_km"]
        out["parent_mask_iou"] = round(
            wtg.parent_mask_iou(s, region["world_bbox_km"], l0["mask"], *l0["mask_size"], frame["width_km"], frame["height_km"]), 4
        )
    return out


def canonical_json(doc: dict[str, Any]) -> str:
    return json.dumps(doc, indent=2, sort_keys=True) + "\n"


def world_gates_ok(g: dict[str, Any]) -> bool:
    return (
        g["false_sea_edge_pct"] == 0
        and g["forbidden_islands_count"] == 0
        and g["forbidden_delta_islands_count"] == 0
        and g["watershed_drainage_errors"] == 0
        and (g["parent_mask_iou"] is None or g["parent_mask_iou"] >= wtg.IOU_TARGET)
    )


def generate_continent(
    continent_id: str,
    all_dists: dict[str, dict[str, Any]],
    all_nodes: dict[str, dict[str, Any]],
) -> tuple[dict[str, Any], list[list[float]], list[list[bool]], list[list[bool]]]:
    cont_path = ROOT / "content" / "studio" / "continents" / f"{continent_id}.json"
    cont = json.loads(cont_path.read_text(encoding="utf-8"))
    l0 = load_l0()
    region = l0["regions"][continent_id]
    set_frame(*region_frame_km(continent_id))
    prof = scale_profile(BIOME_PROFILES[continent_id])
    seed = int(hashlib.sha256(continent_id.encode()).hexdigest()[:8], 16) % 97 + 1

    surf = derive_surface(continent_id, prof)
    labels, landmass, islands = surf["labels"], surf["landmass"], surf["islands"]
    lake_polys = [lk["polygon_km"] for lk in surf["lakes"]]
    anchors = town_lock_anchors(continent_id, surf, all_dists)
    dem1, sea_mask = build_dem(continent_id, prof, labels, anchors)
    specs = plan_rivers(continent_id, cont.get("name", continent_id), surf, dem1) + load_local_creeks(continent_id)
    for spec in specs:
        spec["widths"] = [scaled(w, 2) for w in spec["widths"]]
    river_entries = build_rivers(continent_id, specs, landmass, labels)
    dem2, water_mask = carve_rivers(dem1, sea_mask, labels, river_entries)
    for lk in surf["lakes"]:
        zs = [dem2[iy][ix] for iy in range(NY) for ix in range(NX) if labels[iy][ix] == LAKE and point_in_poly(ix * STEP_KM, iy * STEP_KM, lk["polygon_km"])]
        lk["surface_z_m"] = round(min(zs), 1) if zs else None
    hydro_out = river_entries + surf["lakes"]

    hydro_checks = []
    disconnected_mouths = []
    for rv in river_entries:
        cl = rv["centerline_smooth_km"]
        cl_zs = [sample_grid(dem2, p[0], p[1]) for p in cl]
        zh, zm = cl_zs[0], cl_zs[-1]
        max_uphill = max((cl_zs[i + 1] - cl_zs[i] for i in range(len(cl_zs) - 1)), default=0.0)
        mx, my = cl[-1]
        mix, miy = _cell(mx, my)
        in_sea = any(
            0 <= miy + dy < NY and 0 <= mix + dx < NX and labels[miy + dy][mix + dx] == OCEAN
            for dx in (-2, -1, 0, 1, 2) for dy in (-2, -1, 0, 1, 2)
        )
        in_lake = labels[miy][mix] == LAKE or any(point_in_poly(mx, my, lp) for lp in lake_polys)
        at_portal = rv["sink"] == "portal" and math.hypot(mx - rv["sink_xy_km"][0], my - rv["sink_xy_km"][1]) <= 0.15 * SCALE
        connected = {"ocean": in_sea, "lake": in_lake, "portal": at_portal}[rv["sink"]]
        arc_len = sum(math.hypot(cl[i + 1][0] - cl[i][0], cl[i + 1][1] - cl[i][1]) for i in range(len(cl) - 1))
        chord_len = math.hypot(cl[-1][0] - cl[0][0], cl[-1][1] - cl[0][1]) or 1.0
        if not connected:
            disconnected_mouths.append(rv["id"])
        hydro_checks.append(
            {
                "id": rv["id"],
                "head_elev_m": round(zh, 1),
                "mouth_elev_m": round(zm, 1),
                "max_uphill_step_m": round(max(0.0, max_uphill), 2),
                "sinuosity": round(arc_len / chord_len, 3),
                "flows_downhill": (zh > zm) and (max_uphill <= 0.05 * SCALE),
                "mouth_connected": connected,
            }
        )

    # Step 3: Districts & Real POIs (snapped onto dry mainland banks with terrain-safe gates)
    d_ids = cont.get("district_ids") or []
    if not d_ids:
        raise ValueError(f"{continent_id}: empty district_ids")
    districts_out = []
    nodes_out = []
    g = 0.07 * SCALE
    dirs4 = [("N", 0.0, -g), ("E", g, 0.0), ("S", 0.0, g), ("W", -g, 0.0)]

    def halton(index: int, base: int) -> float:
        f, r, i = 1.0, 0.0, index
        while i > 0:
            f /= base
            r += f * (i % base)
            i //= base
        return r

    def safe_gate_dirs(px_km: float, py_km: float) -> list[str]:
        out = []
        for dname, dx, dy in dirs4:
            gx, gy = max(0.0, min(W_KM, px_km + dx)), max(0.0, min(H_KM, py_km + dy))
            if not is_point_in_water(gx, gy, water_mask, river_entries, lake_polys) and slope_pct_at(dem2, gx, gy) <= 25.0:
                out.append(dname)
        return out

    def snap(x: float, y: float) -> list[float]:
        return snap_to_dry_bank(x, y, dem2, water_mask, river_entries, lake_polys, labels)

    biome_cat = bf.load_biome_catalog()
    sparse_scale = min(3.2, math.sqrt(11.0 / max(1, len(d_ids))))
    edge_m = 0.85 * SCALE
    global_node_seq = 0
    for idx, did in enumerate(d_ids):
        if did not in all_dists:
            raise FileNotFoundError(f"{continent_id}: missing district JSON for '{did}'")
        d = all_dists[did]
        mp = _map_position_km(d)
        if mp and len(d_ids) > 3:
            cx_km, cy_km = mp
        elif len(d_ids) <= 3:
            cx_km = round(W_KM * (idx + 0.5) / len(d_ids), 3)
            cy_km = round(H_KM * 0.45 + (0.09 * H_KM if idx % 2 == 0 else -0.09 * H_KM), 3)
        else:
            ang = 2.39996 * (idx + 1) + seed * 0.2
            rad = 0.12 * min(W_KM, H_KM) + 0.28 * min(W_KM, H_KM) * math.sqrt((idx + 0.5) / max(1, len(d_ids)))
            cx_km = max(1.2 * SCALE, min(W_KM - 1.2 * SCALE, W_KM / 2 + rad * math.cos(ang)))
            cy_km = max(1.2 * SCALE, min(H_KM - 1.2 * SCALE, H_KM / 2 + rad * 0.78 * math.sin(ang)))
        safe_c = snap(cx_km, cy_km)
        districts_out.append({"id": did, "name": d.get("name", did), "center_km": safe_c, "biome_id": bf.resolve_district_biome_id(d, continent_id, biome_cat)})

        gns = d.get("grid_nodes") or []

        def node_type(gn: dict[str, Any]) -> str:
            nid = gn.get("node_id") or gn.get("id")
            return (all_nodes.get(nid) or {}).get("node_type") or gn.get("node_type") or ("town" if str(nid).startswith("town-") else "hunting_area")

        n_dist_towns = sum(1 for gn in gns if node_type(gn) == "town")
        locked = [(a["x_km"], a["y_km"], emp.sibling_clearance_km(a, PX_PER_KM)) for a in anchors.values() if a["district_id"] == did]
        dist_town_seen = 0
        placed_dist_towns: list[tuple[float, float]] = []
        for g_idx, gn in enumerate(gns):
            global_node_seq += 1
            nid = gn.get("node_id") or gn.get("id")
            nd = all_nodes.get(nid) or {}
            nt = node_type(gn)
            kind = "town" if nt == "town" else ("dungeon" if "dungeon" in str(nt) or "dungeon" in str(nid) else "hunting_area")
            if nid in anchors:
                px_km, py_km = anchors[nid]["x_km"], anchors[nid]["y_km"]
            elif len(d_ids) <= 3:
                hx = halton(global_node_seq + (seed % 7), 2)
                hy = halton(global_node_seq + (seed % 5), 3)
                px_km = 0.09 * W_KM + hx * 0.82 * W_KM
                py_km = 0.1 * H_KM + hy * 0.8 * H_KM
            elif kind == "town" and n_dist_towns > 1:
                t_rank = dist_town_seen
                dist_town_seen += 1
                if t_rank == 0:
                    px_km, py_km = safe_c[0], safe_c[1]
                else:
                    ang_t = 2.0 * math.pi * (t_rank - 1) / max(1, n_dist_towns - 1) + 0.42
                    rad_t = 0.96 * SCALE * min(1.35, sparse_scale)
                    px_km = max(edge_m, min(W_KM - edge_m, safe_c[0] + rad_t * math.cos(ang_t)))
                    py_km = max(edge_m, min(H_KM - edge_m, safe_c[1] + rad_t * 0.78 * math.sin(ang_t)))
            else:
                a = 2.0 * math.pi * g_idx / max(1, len(gns)) + idx * 0.85
                r = 0.0 if kind == "town" and g_idx == 0 else (0.55 * SCALE * min(1.5, sparse_scale) if kind == "town" else 0.75 * SCALE * min(1.5, sparse_scale))
                px_km = max(edge_m, min(W_KM - edge_m, safe_c[0] + r * math.cos(a)))
                py_km = max(edge_m, min(H_KM - edge_m, safe_c[1] + r * 0.82 * math.sin(a)))
            if nid not in anchors:
                px_km, py_km = snap(px_km, py_km)
                if kind == "town" and n_dist_towns > 1 and any(math.hypot(px_km - ox, py_km - oy) < 0.78 * SCALE for ox, oy in placed_dist_towns):
                    for push_r in (0.95 * SCALE, 1.15 * SCALE, 1.35 * SCALE):
                        found_sep = False
                        for step_k in range(16):
                            ang_s = step_k * (math.pi / 8.0)
                            cx_s = max(edge_m, min(W_KM - edge_m, safe_c[0] + push_r * math.cos(ang_s)))
                            cy_s = max(edge_m, min(H_KM - edge_m, safe_c[1] + push_r * 0.80 * math.sin(ang_s)))
                            sx_s, sy_s = snap(cx_s, cy_s)
                            if all(math.hypot(sx_s - ox, sy_s - oy) >= 0.78 * SCALE for ox, oy in placed_dist_towns):
                                px_km, py_km = sx_s, sy_s
                                found_sep = True
                                break
                        if found_sep:
                            break
            if kind != "town" and locked:
                px_km, py_km = _clear_of_locks(px_km, py_km, 2.0 * math.pi * g_idx / max(1, len(gns)), locked, snap)
            if kind == "town":
                placed_dist_towns.append((px_km, py_km))
            node = {
                "id": nid,
                "name": nd.get("name") or gn.get("name") or nid,
                "kind": kind,
                "district_id": did,
                "x_km": round(px_km, 3),
                "y_km": round(py_km, 3),
                "elev_m": round(sample_grid(dem2, px_km, py_km), 1),
                "in_water": is_point_in_water(px_km, py_km, water_mask, river_entries, lake_polys),
                "terrain_safe_gate_dirs": safe_gate_dirs(px_km, py_km) if kind == "town" else None,
            }
            if nid in anchors:
                node.update({k: v for k, v in anchors[nid].items() if k not in ("x_km", "y_km", "district_id")})
            nodes_out.append(node)

    missing_locks = sorted(set(anchors) - {n["id"] for n in nodes_out})
    if missing_locks:
        raise ValueError(f"{continent_id}: locked towns {missing_locks} are in no district grid")
    submerged = [n["name"] for n in nodes_out if n["kind"] == "town" and n["in_water"]]
    no_gate = [n["name"] for n in nodes_out if n["kind"] == "town" and not n["terrain_safe_gate_dirs"]]

    def is_coast_cell(ix: int, iy: int) -> bool:
        want = OCEAN if region["sea_edges"] else LAKE
        return labels[iy][ix] == LAND and any(
            0 <= iy + dy < NY and 0 <= ix + dx < NX and labels[iy + dy][ix + dx] == want for dx in (-1, 0, 1) for dy in (-1, 0, 1)
        )

    iconic_landmarks_out = []
    for lm in prof.get("iconic_landmarks") or []:
        lm_copy = dict(lm)
        ix, iy = _cell(lm["x_km"], lm["y_km"])
        if lm_copy.get("kind") == "harbor_docks" and (region["sea_edges"] or surf["lakes"]):
            lm_copy["x_km"], lm_copy["y_km"] = _nearest_cell(lm["x_km"], lm["y_km"], is_coast_cell)
        elif labels[iy][ix] != LAND:
            lm_copy["x_km"], lm_copy["y_km"] = _nearest_cell(lm["x_km"], lm["y_km"], lambda x, y: labels[y][x] == LAND)
        iconic_landmarks_out.append(lm_copy)

    land_edge = [
        labels[iy][ix] != OCEAN
        for iy in range(NY)
        for ix in range(NX)
        if (ix in (0, NX - 1) or iy in (0, NY - 1)) and region["edge_types"][wtg.dir_bin(ix * STEP_KM, iy * STEP_KM, W_KM, H_KM)] != "ocean"
    ]
    lineage = dict(l0["lineage"])
    out_doc = {
        "schema_version": "3.1.0-step0-3-l0",
        "vector_continent_id": continent_id,
        "title": f"{cont.get('name', continent_id)} — Step 0–3 Deterministic Vector Map",
        "frame_km": {"width_km": W_KM, "height_km": H_KM, "origin": "NW", "units": "km", "unit_contract": "1 unit = 1 metre", **({} if PX_PER_KM == wtg.DEFAULT_PX_PER_KM else {"px_per_km": PX_PER_KM})},
        "world_bbox_km": region["world_bbox_km"],
        "clip_to_frame": True,
        **lineage,
        "lineage": lineage,
        "landmass_km": landmass,
        "islands_km": islands,
        "delta_islands_km": [],
        "chasm_masks": surf["chasms"],
        "ridges": prof["ridges"],
        "plateau_terraces": [
            {**pt, "poly_km": organicize_polygon(pt["poly_km"], f"{continent_id}:{pt['id']}", jitter_km=0.20 * SCALE, step_km=0.55 * SCALE, iters=2)}
            for pt in prof.get("plateau_terraces") or []
        ],
        "escarpment_ridges": prof["escarpment_ridges"],
        "crater_basins": prof["crater_basins"],
        "canyon_gorges": prof["canyon_gorges"],
        "macro_zones": [
            {**z, "poly_km": organicize_polygon(z["poly_km"], f"{continent_id}:{z['id']}", jitter_km=0.26 * SCALE, step_km=0.65 * SCALE, iters=2)}
            for z in prof.get("macro_zones") or []
        ],
        "iconic_landmarks": iconic_landmarks_out,
        "hydrology": hydro_out,
        "districts": districts_out,
        "nodes": nodes_out,
        "verification": {
            "all_rivers_downhill": all(h["flows_downhill"] for h in hydro_checks),
            "disconnected_river_mouths": disconnected_mouths,
            "hydrology_checks": hydro_checks,
            "towns_count": sum(1 for n in nodes_out if n["kind"] == "town"),
            "submerged_towns": submerged,
            "towns_without_safe_gate": no_gate,
            "land_border_continuity_pct": round(100.0 * sum(land_edge) / len(land_edge), 2) if land_edge else None,
            "frame_overshoot_m": 0.0,
            "l0_derivation": surf["stats"],
        },
    }
    out_doc["verification"]["frame_overshoot_m"] = compute_frame_overshoot_m(out_doc)
    out_doc["verification"]["world_gates"] = world_gate_metrics(out_doc, continent_id)
    return out_doc, dem2, sea_mask, water_mask


def render_multi_sheet(
    items: list[tuple[dict[str, Any], list[list[float]], list[list[bool]], list[list[bool]]]],
    out_svg: Path,
    out_png: Path,
) -> None:
    cols = 3
    rows = math.ceil(len(items) / cols)
    pw, ph = 400, 320
    pad_x, pad_y = 20, 46
    W = cols * (pw + pad_x) + pad_x
    H = 60 + rows * (ph + pad_y) + 20

    fail_cnt = sum(
        1
        for doc, _, _, _ in items
        if not (
            doc["verification"]["all_rivers_downhill"]
            and not doc["verification"]["disconnected_river_mouths"]
            and not doc["verification"]["submerged_towns"]
            and not doc["verification"]["towns_without_safe_gate"]
            and doc["verification"]["land_border_continuity_pct"] in (None, 100.0)
            and doc["verification"]["frame_overshoot_m"] == 0.0
        )
    )
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
        f'<rect width="{W}" height="{H}" fill="#0b1120"/>',
        f'<text x="20" y="34" font-family="sans-serif" font-size="18" font-weight="700" fill="#f8fafc">Atlas World — Generic Step 0–3 Pipeline Across {len(items)} Surface Continents ({fail_cnt} FAIL)</text>',
    ]
    for idx, (doc, dem, sea_mask, water_mask) in enumerate(items):
        r, c = divmod(idx, cols)
        ox = pad_x + c * (pw + pad_x)
        oy = 60 + r * (ph + pad_y) + 26
        cid = f"m_{idx}"
        lcid = f"lc_{idx}"
        prof = BIOME_PROFILES[doc["vector_continent_id"]]
        sx, sy = pw / doc["frame_km"]["width_km"], ph / doc["frame_km"]["height_km"]
        ny_g, nx_g = len(dem), len(dem[0])
        lr, lg, lb = prof["land_rgb"]
        hr, hg, hb = prof["high_rgb"]
        sea_col = prof["sea_color"]

        def pts_s(pts: list[list[float]]) -> str:
            return " ".join(f"{ox + p[0]*sx:.1f},{oy + p[1]*sy:.1f}" for p in pts)

        parts.append(f'<defs><clipPath id="{cid}"><rect x="{ox}" y="{oy}" width="{pw}" height="{ph}"/></clipPath><clipPath id="{lcid}"><polygon points="{pts_s(doc["landmass_km"])}"/></clipPath></defs>')
        parts.append(f'<rect x="{ox}" y="{oy}" width="{pw}" height="{ph}" fill="{sea_col}" stroke="#475569" stroke-width="2"/>')
        parts.append(f'<g clip-path="url(#{cid})">')
        step = 4
        cw, ch = STEP_KM * step * sx + 0.7, STEP_KM * step * sy + 0.7
        for iy in range(0, ny_g - 1, step):
            for ix in range(0, nx_g - 1, step):
                if sea_mask[iy][ix]:
                    continue
                z = dem[iy][ix]
                dzx = (dem[iy][min(nx_g - 1, ix + 1)] - dem[iy][max(0, ix - 1)]) / (2 * STEP_M)
                dzy = (dem[min(ny_g - 1, iy + 1)][ix] - dem[max(0, iy - 1)][ix]) / (2 * STEP_M)
                shade = max(0.72, min(1.22, 1.0 - dzx * 1.1 - dzy * 0.9))
                t = max(0.0, min(1.0, (z - 20.0) / max(100.0, prof["max_peak_m"] - 20.0)))
                rr = int(min(255, (lr + (hr - lr) * t) * shade))
                gg = int(min(255, (lg + (hg - lg) * t) * shade))
                bb = int(min(255, (lb + (hb - lb) * t) * shade))
                parts.append(f'<rect x="{ox + ix*STEP_KM*sx:.1f}" y="{oy + iy*STEP_KM*sy:.1f}" width="{cw:.1f}" height="{ch:.1f}" fill="rgb({rr},{gg},{bb})"/>')

        rivers = [h for h in doc["hydrology"] if h.get("banks_polygon_km")]
        lakes = [h for h in doc["hydrology"] if h.get("kind") == "lake" and h.get("polygon_km")]
        parts.append(f'<g clip-path="url(#{lcid})">')
        for rv in rivers:
            parts.append(f'<polygon points="{pts_s(rv["banks_polygon_km"])}" fill="none" stroke="#0f3647" stroke-width="2.2" stroke-linejoin="round"/>')
        for lk in lakes:
            parts.append(f'<polygon points="{pts_s(lk["polygon_km"])}" fill="none" stroke="#0f3647" stroke-width="2.2" stroke-linejoin="round"/>')
        parts.append("</g>")
        for rv in rivers:
            parts.append(f'<polygon points="{pts_s(rv["banks_polygon_km"])}" fill="{sea_col}" stroke="none"/>')
        for lk in lakes:
            parts.append(f'<polygon points="{pts_s(lk["polygon_km"])}" fill="{sea_col}" stroke="none"/>')
        for n in doc["nodes"]:
            if n["kind"] == "town":
                nx_p, ny_p = ox + n["x_km"] * sx, oy + n["y_km"] * sy
                parts.append(f'<circle cx="{nx_p:.1f}" cy="{ny_p:.1f}" r="4.5" fill="#f59e0b" stroke="#0f172a" stroke-width="1.5"/>')
        parts.append("</g>")
        v = doc["verification"]
        short_title = doc["title"].split("—")[0].strip()
        parts.append(f'<rect x="{ox}" y="{oy-24}" width="{pw}" height="24" fill="#0f172a"/>')
        parts.append(
            f'<text x="{ox+8}" y="{oy-8}" font-family="sans-serif" font-size="11.5" font-weight="700" fill="#f8fafc">'
            f'{short_title} · {v["towns_count"]} towns · downhill={v["all_rivers_downhill"]} · sub={len(v["submerged_towns"])}</text>'
        )
    parts.append("</svg>")
    out_svg.write_text("\n".join(parts) + "\n", encoding="utf-8")
    subprocess.run(["rsvg-convert", "-w", str(W), str(out_svg), "-o", str(out_png)], check=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generic Deterministic Step 0-3 Continent Vector Pipeline.")
    parser.add_argument("--continent", action="append", default=[])
    parser.add_argument("--all-surface", action="store_true")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "content" / "studio" / "maps" / "step0-3")
    parser.add_argument("--sheet-png", type=Path, default=None)
    args = parser.parse_args(argv)

    targets = SURFACE_CONTINENTS if args.all_surface or not args.continent else args.continent
    unknown = [c for c in targets if c not in BIOME_PROFILES]
    if unknown:
        print(f"ERROR: unknown continent(s): {unknown}; valid: {SURFACE_CONTINENTS}", file=sys.stderr)
        return 2
    all_dists = {json.loads(p.read_text(encoding="utf-8"))["id"]: json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "content/studio/districts").rglob("*.json")}
    all_nodes = {json.loads(p.read_text(encoding="utf-8"))["id"]: json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "content/studio/nodes").rglob("*.json")}

    args.out_dir.mkdir(parents=True, exist_ok=True)
    rendered = []
    failed = 0
    for cid in targets:
        doc, dem, sea_mask, water_mask = generate_continent(cid, all_dists, all_nodes)
        v = doc["verification"]
        ok = (
            v["all_rivers_downhill"]
            and not v["disconnected_river_mouths"]
            and not v["submerged_towns"]
            and not v["towns_without_safe_gate"]
            and v["land_border_continuity_pct"] in (None, 100.0)
            and v["frame_overshoot_m"] == 0.0
            and world_gates_ok(v["world_gates"])
        )
        if not ok:
            failed += 1
        print(
            f"[{'PASS' if ok else 'FAIL'}] {cid}: towns={v['towns_count']} downhill={v['all_rivers_downhill']} "
            f"disconnected={v['disconnected_river_mouths']} submerged={v['submerged_towns']} "
            f"no_gate={v['towns_without_safe_gate']} land_border={v['land_border_continuity_pct']}% overshoot={v['frame_overshoot_m']}m "
            f"world_gates={ {k: g for k, g in v['world_gates'].items() if k != 'watershed_drainage_details'} } {v['world_gates']['watershed_drainage_details'] or ''}"
        )
        rendered.append((doc, dem, sea_mask, water_mask))

    # Written only after every region built, so a failing region never leaves a half-updated step0-3 dir.
    for doc, _, _, _ in rendered:
        (args.out_dir / f"{doc['vector_continent_id']}-step0-3.json").write_text(canonical_json(doc), encoding="utf-8")

    if args.sheet_png:
        args.sheet_png.parent.mkdir(parents=True, exist_ok=True)
        render_multi_sheet(rendered, args.sheet_png.with_suffix(".svg"), args.sheet_png)
        print(f"Rendered multi-continent sheet: {args.sheet_png}")
    return refresh_studio_maps_index(args.out_dir) if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
