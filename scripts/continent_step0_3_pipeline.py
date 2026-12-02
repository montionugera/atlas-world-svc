#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import biome_field as bf
from compile_world_maps import refresh_studio_maps_index

W_KM, H_KM = 12.0, 10.0
STEP_M = 50.0
STEP_KM = STEP_M / 1000.0
NX = int(round(W_KM / STEP_KM)) + 1
NY = int(round(H_KM / STEP_KM)) + 1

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
    jitter_km: float = 0.22,
    step_km: float = 0.55,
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
        on_edge_x = (abs(x0) < 0.05 and abs(x1) < 0.05) or (abs(x0 - W_KM) < 0.05 and abs(x1 - W_KM) < 0.05)
        on_edge_y = (abs(y0) < 0.05 and abs(y1) < 0.05) or (abs(y0 - H_KM) < 0.05 and abs(y1 - H_KM) < 0.05)
        nx, ny = (-(y1 - y0) / (seg_len or 1.0)), ((x1 - x0) / (seg_len or 1.0))
        for s in range(steps):
            t = s / steps
            px = x0 + (x1 - x0) * t
            py = y0 + (y1 - y0) * t
            is_border_pt = px <= 0.05 or px >= W_KM - 0.05 or py <= 0.05 or py >= H_KM - 0.05
            if not on_edge_x and not on_edge_y and not is_border_pt:
                ph = (seed % 997) * 0.13 + i * 2.17 + t * 5.3
                disp = jitter_km * (0.62 * math.sin(ph) + 0.38 * math.cos(ph * 2.3 + 1.1))
                px += nx * disp
                py += ny * disp
            sub.append([round(max(0.0, min(W_KM, px)), 3), round(max(0.0, min(H_KM, py)), 3)])
    smoothed = chaikin_closed(sub, iters=iters)
    out: list[list[float]] = []
    for x, y in smoothed:
        sx = 0.0 if x < 0.06 else (W_KM if x > W_KM - 0.06 else x)
        sy = 0.0 if y < 0.06 else (H_KM if y > H_KM - 0.06 else y)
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
) -> tuple[list[list[float]], list[list[float]]]:
    base_pts = chaikin_open(waypoints_km, iters=2)
    # Resample evenly and apply deterministic multi-octave fluvial meandering (0 at endpoints)
    raw_arc = [0.0]
    for i in range(1, len(base_pts)):
        raw_arc.append(raw_arc[-1] + math.hypot(base_pts[i][0] - base_pts[i - 1][0], base_pts[i][1] - base_pts[i - 1][1]))
    raw_tot = raw_arc[-1] or 1.0
    chord = math.hypot(base_pts[-1][0] - base_pts[0][0], base_pts[-1][1] - base_pts[0][1]) or 1.0
    raw_sinuosity = raw_tot / chord

    n_samples = max(24, min(64, int(round(raw_tot * 9.0))))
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
    n_waves = max(1.8, min(3.8, raw_tot * 0.46))
    # Guarantee organic fluvial sinuosity (>=1.20 on main stems, >=1.06 on tributaries)
    boost = 1.65 if raw_sinuosity < 1.12 else (1.15 if raw_sinuosity < 1.20 else 0.70)
    amp = min(0.42, raw_tot * 0.088) * boost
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
        pts.append([round(max(0.05, min(W_KM - 0.05, x + nx * disp)), 3), round(max(0.05, min(H_KM - 0.05, y + ny * disp)), 3)])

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
        pts.append([round(max(0.2, min(W_KM - 0.2, cx + rx * mod * math.cos(ang))), 3), round(max(0.2, min(H_KM - 0.2, cy + ry * mod * math.sin(ang))), 3)])
    return pts


def _build_procedural_island(
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    rot_rad: float,
    rng: random.Random,
    n_verts: int = 10,
) -> list[list[float]]:
    ca, sa = math.cos(rot_rad), math.sin(rot_rad)
    ph1, ph2, ph3 = rng.uniform(0, 6.28), rng.uniform(0, 6.28), rng.uniform(0, 6.28)
    raw = []
    for i in range(n_verts):
        ang = 2.0 * math.pi * i / n_verts
        mod = 1.0 + 0.24 * math.sin(2.0 * ang + ph1) + 0.16 * math.cos(3.0 * ang + ph2) + 0.10 * math.sin(5.0 * ang + ph3)
        lx = rx * mod * math.cos(ang)
        ly = ry * mod * math.sin(ang)
        gx = max(0.15, min(W_KM - 0.15, cx + lx * ca - ly * sa))
        gy = max(0.15, min(H_KM - 0.15, cy + lx * sa + ly * ca))
        raw.append([round(gx, 3), round(gy, 3)])
    return chaikin_closed(raw, iters=2)


def build_landmass_and_islands(
    coast_side: str,
    seed: int,
    coastal_roughness: float = 0.55,
    archipelago_density: float = 0.55,
    river_mouths_km: list[list[float]] | None = None,
) -> tuple[list[list[float]], list[list[list[float]]], list[list[float]]]:
    mouths = river_mouths_km or []
    rng = random.Random(seed * 7919 + 104729)
    p1, p2, p3 = rng.uniform(0, 6.28), rng.uniform(0, 6.28), rng.uniform(0, 6.28)
    f1 = rng.uniform(0.9, 1.8)
    f2 = rng.uniform(2.2, 3.8)
    f3 = rng.uniform(4.5, 6.5)

    def fbm_1d(u: float) -> float:
        envelope = math.sin(math.pi * u)
        val = (
            0.55 * math.sin(2.0 * math.pi * f1 * u + p1)
            + 0.30 * math.cos(2.0 * math.pi * f2 * u + p2)
            + 0.15 * math.sin(2.0 * math.pi * f3 * u + p3)
        )
        return envelope * val * coastal_roughness

    islands: list[list[list[float]]] = []
    placed_isls: list[tuple[float, float, float]] = []

    if coast_side == "south":
        # Deep dramatic bays (-1.45km) & jutting peninsulas (+1.20km) inside a wider 2.75-4.2km southern sea band
        # Pin u=0.0, 0.04 and u=0.96, 1.0 at y=7.25 for C1 horizontal tangent continuity across continent seams
        raw_us = sorted([0.0, 0.04, 0.96, 1.0] + [rng.uniform(0.08, 0.92) for _ in range(12)])
        bay_u = rng.uniform(0.18, 0.52)
        head_u = rng.uniform(0.56, 0.84) if bay_u < 0.48 else rng.uniform(0.16, 0.44)
        bay_depth = rng.uniform(0.85, 1.45) * max(0.75, coastal_roughness)
        head_len = rng.uniform(0.75, 1.25) * max(0.75, coastal_roughness)
        coast_ctrl = []
        for idx_u, u in enumerate(raw_us):
            x = round(W_KM * (1.0 - u), 3)
            if u <= 0.045 or u >= 0.955:
                y = 7.25
            else:
                edge_env = smoothstep(0.04, 0.14, u) * smoothstep(0.04, 0.14, 1.0 - u)
                bay_cut = -bay_depth * math.exp(-(((u - bay_u) / 0.16) ** 2))
                head_jut = head_len * math.exp(-(((u - head_u) / 0.13) ** 2))
                y = 7.25 + edge_env * (bay_cut + head_jut + 0.65 * fbm_1d(u) + rng.uniform(-0.24, 0.24) * math.sin(math.pi * u))
                y = round(max(5.85, min(8.45, y)), 3)
            coast_ctrl.append([x, y])
        coast = chaikin_open(coast_ctrl, iters=2)
        landmass = [[0.0, 0.0], [12.0, 0.0]] + coast

        # Multi-row power-law varied island archipelago (large primary island + medium cays + outer sea-stacks)
        n_isl = max(2, min(6, int(round(1.5 + archipelago_density * 4.5 + rng.uniform(-0.5, 0.5)))))
        for k in range(n_isl):
            scale = 1.0 / ((k + 1) ** 0.68)
            rx = rng.uniform(0.58, 0.98) * scale
            ry = rx * rng.uniform(0.32, 0.78)
            rot = rng.uniform(-0.65, 0.65)
            for _ in range(50):
                cx = rng.uniform(0.75 + rx, W_KM - 0.75 - rx)
                nearest_cy = min(coast, key=lambda p: abs(p[0] - cx))[1]
                # Vary distance from shore across near-shore barrier cays and deep-sea outer islets
                y_lo = nearest_cy + ry + (0.28 if k % 2 == 0 else 0.75)
                y_hi = H_KM - ry - 0.16
                if y_lo >= y_hi:
                    continue
                cy = rng.uniform(y_lo, y_hi)
                if any(math.hypot(cx - ox, cy - oy) < (max(rx, ry) + orad + 0.30) for ox, oy, orad in placed_isls):
                    continue
                if any(math.hypot(cx - mx, cy - my) < (max(rx, ry) + 0.55) for mx, my in mouths):
                    continue
                isl = _build_procedural_island(cx, cy, rx, ry, rot, rng, n_verts=rng.randint(9, 14))
                if any(point_in_poly(p[0], p[1], landmass) or dist_to_poly(p[0], p[1], coast, False) < 0.18 for p in isl):
                    continue
                placed_isls.append((cx, cy, max(rx, ry)))
                islands.append(isl)
                break
    elif coast_side == "east":
        n_seg = 10
        coast_ctrl = []
        for i in range(n_seg + 1):
            u = i / n_seg
            y = round(H_KM * u, 3)
            x = round(max(9.2, min(10.9, 10.1 + 0.85 * fbm_1d(u))), 3) if 0 < i < n_seg else (10.1 if i == 0 else 9.8)
            coast_ctrl.append([x, y])
        coast = chaikin_open(coast_ctrl, iters=3)
        landmass = [[0.0, 0.0]] + coast + [[0.0, 10.0]]
        n_isl = max(1, min(4, int(round(1 + archipelago_density * 3.0))))
        for k in range(n_isl):
            scale = 1.0 / ((k + 1) ** 0.55)
            ry = rng.uniform(0.35, 0.60) * scale
            rx = ry * rng.uniform(0.40, 0.70)
            for _ in range(30):
                cy = rng.uniform(1.0 + ry, H_KM - 1.0 - ry)
                nearest_cx = min(coast, key=lambda p: abs(p[1] - cy))[0]
                cx = rng.uniform(nearest_cx + rx + 0.30, W_KM - rx - 0.18)
                if cx >= W_KM - rx - 0.15:
                    continue
                if any(math.hypot(cx - ox, cy - oy) < (max(rx, ry) + orad + 0.35) for ox, oy, orad in placed_isls):
                    continue
                if any(math.hypot(cx - mx, cy - my) < (max(rx, ry) + 0.65) for mx, my in mouths):
                    continue
                isl = _build_procedural_island(cx, cy, rx, ry, rng.uniform(-0.5, 0.5), rng, n_verts=rng.randint(8, 12))
                if any(point_in_poly(p[0], p[1], landmass) for p in isl):
                    continue
                placed_isls.append((cx, cy, max(rx, ry)))
                islands.append(isl)
                break
    elif coast_side == "west":
        n_seg = 10
        coast_ctrl = []
        for i in range(n_seg + 1):
            u = i / n_seg
            y = round(H_KM * (1.0 - u), 3)
            x = round(max(1.1, min(2.8, 1.9 - 0.85 * fbm_1d(u))), 3) if 0 < i < n_seg else (2.1 if i == 0 else 1.9)
            coast_ctrl.append([x, y])
        coast = chaikin_open(coast_ctrl, iters=3)
        landmass = [[12.0, 0.0], [12.0, 10.0]] + coast
        n_isl = max(1, min(4, int(round(1 + archipelago_density * 3.0))))
        for k in range(n_isl):
            scale = 1.0 / ((k + 1) ** 0.55)
            ry = rng.uniform(0.35, 0.58) * scale
            rx = ry * rng.uniform(0.40, 0.70)
            for _ in range(30):
                cy = rng.uniform(1.0 + ry, H_KM - 1.0 - ry)
                nearest_cx = min(coast, key=lambda p: abs(p[1] - cy))[0]
                cx = rng.uniform(rx + 0.18, max(rx + 0.20, nearest_cx - rx - 0.30))
                if cx <= rx + 0.15 or cx >= nearest_cx - rx - 0.25:
                    continue
                if any(math.hypot(cx - ox, cy - oy) < (max(rx, ry) + orad + 0.35) for ox, oy, orad in placed_isls):
                    continue
                if any(math.hypot(cx - mx, cy - my) < (max(rx, ry) + 0.65) for mx, my in mouths):
                    continue
                isl = _build_procedural_island(cx, cy, rx, ry, rng.uniform(-0.5, 0.5), rng, n_verts=rng.randint(8, 12))
                if any(point_in_poly(p[0], p[1], landmass) for p in isl):
                    continue
                placed_isls.append((cx, cy, max(rx, ry)))
                islands.append(isl)
                break
    else:  # ring / archipelago
        raw = []
        for i in range(18):
            ang = 2.0 * math.pi * i / 18.0
            rx = 4.85 + 0.55 * coastal_roughness * math.sin(3 * ang + p1) + 0.32 * math.cos(5 * ang + p2)
            ry = 3.85 + 0.45 * coastal_roughness * math.cos(4 * ang + p3) + 0.25 * math.sin(6 * ang + p1)
            raw.append([round(6.0 + rx * math.cos(ang), 3), round(5.0 + ry * math.sin(ang), 3)])
        landmass = chaikin_closed(raw, iters=3)
        coast = landmass
        n_isl = max(2, min(5, int(round(1 + archipelago_density * 4.0))))
        for k in range(n_isl):
            scale = 1.0 / ((k + 1) ** 0.50)
            rx = rng.uniform(0.32, 0.56) * scale
            ry = rx * rng.uniform(0.45, 0.80)
            for _ in range(40):
                ang = rng.uniform(0, 2.0 * math.pi)
                cx = 6.0 + rng.uniform(4.8, 5.5) * math.cos(ang)
                cy = 5.0 + rng.uniform(3.9, 4.5) * math.sin(ang)
                if not (rx + 0.2 < cx < W_KM - rx - 0.2 and ry + 0.2 < cy < H_KM - ry - 0.2):
                    continue
                if any(math.hypot(cx - ox, cy - oy) < (max(rx, ry) + orad + 0.35) for ox, oy, orad in placed_isls):
                    continue
                if any(math.hypot(cx - mx, cy - my) < (max(rx, ry) + 0.65) for mx, my in mouths):
                    continue
                isl = _build_procedural_island(cx, cy, rx, ry, rng.uniform(0, 3.14), rng, n_verts=rng.randint(8, 12))
                if any(point_in_poly(p[0], p[1], landmass) or dist_to_poly(p[0], p[1], landmass, True) < 0.22 for p in isl):
                    continue
                placed_isls.append((cx, cy, max(rx, ry)))
                islands.append(isl)
                break
    return landmass, islands, coast


def compute_land_border_continuity_pct(coast_side: str, sea_mask: list[list[bool]]) -> float | None:
    checked = 0
    land_hits = 0
    if coast_side == "south":
        for ix in range(NX):
            checked += 1
            land_hits += 0 if sea_mask[0][ix] else 1
        max_iy = int(round(6.9 / STEP_KM))
        for iy in range(max_iy + 1):
            for ix in (0, NX - 1):
                checked += 1
                land_hits += 0 if sea_mask[iy][ix] else 1
    elif coast_side == "east":
        for iy in range(NY):
            checked += 1
            land_hits += 0 if sea_mask[iy][0] else 1
        max_ix = int(round(9.5 / STEP_KM))
        for ix in range(max_ix + 1):
            for iy in (0, NY - 1):
                checked += 1
                land_hits += 0 if sea_mask[iy][ix] else 1
    elif coast_side == "west":
        for iy in range(NY):
            checked += 1
            land_hits += 0 if sea_mask[iy][NX - 1] else 1
        min_ix = int(round(2.5 / STEP_KM))
        for ix in range(min_ix, NX):
            for iy in (0, NY - 1):
                checked += 1
                land_hits += 0 if sea_mask[iy][ix] else 1
    else:
        return None
    return round(100.0 * land_hits / max(1, checked), 2)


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
    landmass: list[list[float]] | None = None,
) -> list[float]:
    def on_mainland(cx: float, cy: float) -> bool:
        return landmass is None or point_in_poly(cx, cy, landmass)

    def has_safe_gate(cx: float, cy: float) -> bool:
        for dx_g, dy_g in ((0.0, -0.07), (0.07, 0.0), (0.0, 0.07), (-0.07, 0.0)):
            gx, gy = max(0.0, min(W_KM, cx + dx_g)), max(0.0, min(H_KM, cy + dy_g))
            if not is_point_in_water(gx, gy, wmask, river_entries, lake_polys) and slope_pct_at(grid, gx, gy) <= 24.0:
                return True
        return False

    if on_mainland(x_km, y_km) and not is_point_in_water(x_km, y_km, wmask, river_entries, lake_polys) and slope_pct_at(grid, x_km, y_km) <= 22.0 and has_safe_gate(x_km, y_km):
        return [round(x_km, 3), round(y_km, 3)]
    ix0 = max(1, min(NX - 2, int(round(x_km / STEP_KM))))
    iy0 = max(1, min(NY - 2, int(round(y_km / STEP_KM))))
    best = None
    for rad in range(1, 75):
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


def generate_continent(
    continent_id: str,
    all_dists: dict[str, dict[str, Any]],
    all_nodes: dict[str, dict[str, Any]],
) -> tuple[dict[str, Any], list[list[float]], list[list[bool]], list[list[bool]]]:
    cont_path = ROOT / "content" / "studio" / "continents" / f"{continent_id}.json"
    cont = json.loads(cont_path.read_text(encoding="utf-8"))
    prof = BIOME_PROFILES[continent_id]
    seed = int(hashlib.sha256(continent_id.encode()).hexdigest()[:8], 16) % 97 + 1

    river_pts_all = [p for r in prof["rivers"] for p in r["pts"] if p[1] >= 6.0]
    landmass, islands, coast = build_landmass_and_islands(
        prof["coast_side"],
        seed,
        coastal_roughness=float(prof.get("coastal_roughness", 0.55)),
        archipelago_density=float(prof.get("archipelago_density", 0.55)),
        river_mouths_km=river_pts_all,
    )

    delta_islands_km: list[list[list[float]]] = []
    for di_idx, di in enumerate(prof.get("delta_islands") or []):
        dcx, dcy = float(di["center_km"][0]), float(di["center_km"][1])
        if not point_in_poly(dcx, dcy, landmass):
            snapped = nearest_on_poly([dcx, dcy], coast)
            dcx, dcy = snapped[0], max(0.5, snapped[1] - 0.18)
        raw_di = build_organic_lake(
            dcx,
            dcy,
            float(di["rx_km"]),
            float(di["ry_km"]),
            seed=seed + 300 + di_idx * 19,
            n=40,
        )
        # Keep every delta island vertex strictly inside landmass/estuary footprint
        clamped_di = []
        for vx, vy in raw_di:
            if point_in_poly(vx, vy, landmass):
                clamped_di.append([vx, vy])
            else:
                lo, hi = 0.0, 1.0
                for _ in range(10):
                    mid = 0.5 * (lo + hi)
                    tx_m = dcx + (vx - dcx) * mid
                    ty_m = dcy + (vy - dcy) * mid
                    if point_in_poly(tx_m, ty_m, landmass):
                        lo = mid
                    else:
                        hi = mid
                clamped_di.append([round(dcx + (vx - dcx) * lo, 3), round(dcy + (vy - dcy) * lo, 3)])
        delta_islands_km.append(clamped_di)

    escarpment_ridges = prof.get("escarpment_ridges") or []
    crater_basins = prof.get("crater_basins") or []
    canyon_gorges = prof.get("canyon_gorges") or []

    dem1: list[list[float]] = []
    sea_mask: list[list[bool]] = []
    coast_closed = prof["coast_side"] == "ring"
    for iy in range(NY):
        y = iy * STEP_KM
        ty = min(H_KM - 1e-4, max(1e-4, y))
        rz, rs = [], []
        for ix in range(NX):
            x = ix * STEP_KM
            tx = min(W_KM - 1e-4, max(1e-4, x))
            in_land = point_in_poly(tx, ty, landmass)
            in_isl = any(point_in_poly(tx, ty, isl) for isl in islands)
            in_delta_isl = any(point_in_poly(tx, ty, di) for di in delta_islands_km)
            if not in_land and not in_isl and not in_delta_isl:
                rz.append(0.0)
                rs.append(True)
                continue
            rs.append(False)
            if (in_isl or in_delta_isl) and not in_land:
                rz.append(12.0 if in_delta_isl else 14.0)
                continue
            d_coast = dist_to_poly(x, y, coast, coast_closed)
            z = 22.0 + 48.0 * smoothstep(0.0, 0.85, d_coast)
            border_taper = (
                smoothstep(0.0, 1.2, x) * smoothstep(0.0, 1.2, W_KM - x)
                if prof["coast_side"] == "south"
                else 1.0
            )
            # Shared cross-continent border foothill profile (identical Z on both sides of shared seams)
            if prof["coast_side"] == "south":
                coast_fade = smoothstep(7.15, 5.4, y)
                w_west = 1.0 - smoothstep(0.0, 1.5, x)
                w_east = 1.0 - smoothstep(0.0, 1.5, W_KM - x)
                if continent_id == "continent-04-verdant":
                    z += w_east * coast_fade * (36.0 * math.exp(-(((y - 1.55) / 1.15) ** 2)) + 24.0 * math.exp(-(((y - 4.15) / 1.05) ** 2)))
                elif continent_id == "continent-01-hearthbloom-basin":
                    z += w_west * coast_fade * (36.0 * math.exp(-(((y - 1.55) / 1.15) ** 2)) + 24.0 * math.exp(-(((y - 4.15) / 1.05) ** 2)))
                    z += w_east * coast_fade * (42.0 * math.exp(-(((y - 1.85) / 1.20) ** 2)) + 28.0 * math.exp(-(((y - 4.55) / 1.15) ** 2)))
                elif continent_id == "continent-02-clockwork-steppe":
                    z += w_west * coast_fade * (42.0 * math.exp(-(((y - 1.85) / 1.20) ** 2)) + 28.0 * math.exp(-(((y - 4.55) / 1.15) ** 2)))
            for rg in prof["ridges"]:
                d = math.hypot((x - rg["x_km"]) / rg["rx_km"], (y - rg["y_km"]) / rg["ry_km"])
                z += border_taper * rg["amp_m"] * math.exp(-d * d)
            for er in escarpment_ridges:
                d = dist_to_poly(x, y, er["pts"], closed=False)
                # Keep playable Godot DEM smoothly graded (visual cliff steps live in Layer B/C)
                eff_w = max(0.95, float(er["width_km"]) * 1.6)
                eff_amp = min(85.0, float(er["amp_m"]) * 0.55)
                z += border_taper * eff_amp * math.exp(-((d / eff_w) ** 2))
            for cb in crater_basins:
                cx, cy = float(cb["center_km"][0]), float(cb["center_km"][1])
                rn = math.hypot((x - cx) / float(cb["inner_rx_km"]), (y - cy) / float(cb["inner_ry_km"]))
                eff_rw = max(0.75, float(cb["rim_width_km"]) * 1.35)
                eff_amp = min(105.0, float(cb["rim_amp_m"]) * 0.45)
                rim = math.exp(-(((rn - 1.22) / eff_rw) ** 2))
                z += border_taper * eff_amp * rim
                if rn < 0.95:
                    z = max(24.0, z - border_taper * 22.0 * (1.0 - rn))
            for cg in canyon_gorges:
                d = dist_to_poly(x, y, cg["pts"], closed=False)
                hw = max(0.55, float(cg["half_width_km"]))
                w_cut = 1.0 - smoothstep(hw * 0.35, hw * 2.1, d)
                eff_depth = min(46.0, float(cg["depth_m"]) * 0.42)
                z = max(14.0, z - border_taper * eff_depth * w_cut)
            rz.append(round(min(prof["max_peak_m"], z), 2))
        dem1.append(rz)
        sea_mask.append(rs)

    # Step 2: Variable-width meandering rivers + acute Y-confluences + organic lake
    hydro_out: list[dict[str, Any]] = []
    built_by_id: dict[str, dict[str, Any]] = {}
    for rspec in prof["rivers"]:
        pts = [list(p) for p in rspec["pts"]]
        if "split_from" in rspec:
            parent_cl = built_by_id[rspec["split_from"]]["centerline_smooth_km"]
            dry_parent = [p for p in parent_cl if not sea_mask[max(0, min(NY - 1, int(round(p[1] / STEP_KM))))][max(0, min(NX - 1, int(round(p[0] / STEP_KM))))]]
            snapped = nearest_on_poly(rspec["split_near"], dry_parent or parent_cl)
            pts = [snapped] + pts
        if "join_into" in rspec:
            parent_cl = built_by_id[rspec["join_into"]]["centerline_smooth_km"]
            pts = pts + [nearest_on_poly(rspec["join_near"], parent_cl)]
        r_seed = int(hashlib.sha256(f"{continent_id}:{rspec['id']}".encode()).hexdigest()[:8], 16) % 10000 + 1
        cl, banks = build_banks(pts, rspec["widths"], meander_seed=r_seed)
        # Clip river centerline strictly to landmass (terminate cleanly at shoreline, 0 offshore spikes!)
        if "join_into" not in rspec:
            clipped_cl: list[list[float]] = []
            for k_pt, pt in enumerate(cl):
                if point_in_poly(pt[0], pt[1], landmass):
                    clipped_cl.append(pt)
                elif clipped_cl:
                    p_in = clipped_cl[-1]
                    lo, hi = 0.0, 1.0
                    for _ in range(12):
                        mid = 0.5 * (lo + hi)
                        mx_c = p_in[0] + (pt[0] - p_in[0]) * mid
                        my_c = p_in[1] + (pt[1] - p_in[1]) * mid
                        if point_in_poly(mx_c, my_c, landmass):
                            lo = mid
                        else:
                            hi = mid
                    edge_pt = [round(p_in[0] + (pt[0] - p_in[0]) * lo, 3), round(p_in[1] + (pt[1] - p_in[1]) * lo, 3)]
                    if math.hypot(edge_pt[0] - p_in[0], edge_pt[1] - p_in[1]) > 0.002:
                        clipped_cl.append(edge_pt)
                    break
            if len(clipped_cl) >= 2:
                cl = clipped_cl
        # Rebuild/clamp banks strictly inside landmass so 0 bank points protrude into open ocean
        arc_c = [0.0]
        for i_c in range(1, len(cl)):
            arc_c.append(arc_c[-1] + math.hypot(cl[i_c][0] - cl[i_c - 1][0], cl[i_c][1] - cl[i_c - 1][1]))
        tot_c = arc_c[-1] or 1.0
        mw = len(rspec["widths"])
        left_b, right_b = [], []
        for i_c, (cx_p, cy_p) in enumerate(cl):
            pos = (arc_c[i_c] / tot_c) * (mw - 1)
            idx_w = min(mw - 2, int(pos))
            frac = pos - idx_w
            half_km = ((rspec["widths"][idx_w] * (1 - frac) + rspec["widths"][idx_w + 1] * frac) / 1000.0) * 0.5
            tx = (cl[1][0] - cl[0][0]) if i_c == 0 else ((cl[-1][0] - cl[-2][0]) if i_c == len(cl) - 1 else (cl[i_c + 1][0] - cl[i_c - 1][0]))
            ty = (cl[1][1] - cl[0][1]) if i_c == 0 else ((cl[-1][1] - cl[-2][1]) if i_c == len(cl) - 1 else (cl[i_c + 1][1] - cl[i_c - 1][1]))
            L_c = math.hypot(tx, ty) or 1.0
            nx_c, ny_c = -ty / L_c, tx / L_c
            for sign, bucket in ((1.0, left_b), (-1.0, right_b)):
                bx = max(0.0, min(W_KM, cx_p + sign * nx_c * half_km))
                by = max(0.0, min(H_KM, cy_p + sign * ny_c * half_km))
                if not point_in_poly(bx, by, landmass):
                    lo, hi = 0.0, 1.0
                    for _ in range(10):
                        mid = 0.5 * (lo + hi)
                        tx_b = cx_p + (bx - cx_p) * mid
                        ty_b = cy_p + (by - cy_p) * mid
                        if point_in_poly(tx_b, ty_b, landmass):
                            lo = mid
                        else:
                            hi = mid
                    bx = cx_p + (bx - cx_p) * lo
                    by = cy_p + (by - cy_p) * lo
                bucket.append([round(bx, 3), round(by, 3)])
        banks = left_b + list(reversed(right_b))
        entry = {
            "id": rspec["id"],
            "name": rspec["name"],
            "kind": "river" if rspec["widths"][-1] >= 120 else "creek",
            "width_profile_m": rspec["widths"],
            "waypoints_km": pts,
            "centerline_smooth_km": cl,
            "banks_polygon_km": banks,
        }
        if "join_into" in rspec:
            entry["confluence_into"] = rspec["join_into"]
        if "split_from" in rspec:
            entry["confluence_from"] = rspec["split_from"]
        built_by_id[entry["id"]] = entry
        hydro_out.append(entry)

    lake_polys: list[list[list[float]]] = []
    for l_idx, lake_spec in enumerate(prof.get("lakes") or []):
        lp = build_organic_lake(
            lake_spec["center_km"][0],
            lake_spec["center_km"][1],
            lake_spec["rx_km"],
            lake_spec["ry_km"],
            seed=seed + l_idx * 17,
        )
        lake_polys.append(lp)
        hydro_out.append(
            {
                "id": lake_spec["id"],
                "name": lake_spec["name"],
                "kind": "lake",
                "center_km": lake_spec["center_km"],
                "rx_km": lake_spec["rx_km"],
                "ry_km": lake_spec["ry_km"],
                "polygon_km": lp,
            }
        )

    # Carve rivers & lake into DEM with monotonic downstream fluvial erosion (no uphill river humps)
    dem2 = [list(r) for r in dem1]
    water_mask = [list(r) for r in sea_mask]
    river_entries = [h for h in hydro_out if h.get("banks_polygon_km")]

    # Compute strictly non-increasing target channel elevation along each river centerline
    for rv in river_entries:
        cl = rv["centerline_smooth_km"]
        z_prof = []
        running = sample_grid(dem2, cl[0][0], cl[0][1])
        if rv.get("confluence_from") and rv["confluence_from"] in built_by_id and "_z_prof" in built_by_id[rv["confluence_from"]]:
            parent = built_by_id[rv["confluence_from"]]
            pcl, pzp = parent["centerline_smooth_km"], parent["_z_prof"]
            best_k = min(range(len(pcl)), key=lambda i: math.hypot(pcl[i][0] - cl[0][0], pcl[i][1] - cl[0][1]))
            running = min(running, pzp[best_k])
        for pt in cl:
            raw_z = sample_grid(dem2, pt[0], pt[1])
            running = min(running, raw_z)
            z_prof.append(running)
        if rv.get("confluence_into") and rv["confluence_into"] in built_by_id and "_z_prof" in built_by_id[rv["confluence_into"]]:
            parent = built_by_id[rv["confluence_into"]]
            pcl, pzp = parent["centerline_smooth_km"], parent["_z_prof"]
            best_k = min(range(len(pcl)), key=lambda i: math.hypot(pcl[i][0] - cl[-1][0], pcl[i][1] - cl[-1][1]))
            z_prof[-1] = min(z_prof[-1], pzp[best_k])
        if z_prof[0] <= z_prof[-1] + 5.0:
            z_prof[0] = z_prof[-1] + 25.0
        for idx in range(1, len(z_prof)):
            max_allowed = z_prof[0] - (z_prof[0] - z_prof[-1]) * (idx / max(1, len(z_prof) - 1))
            z_prof[idx] = min(z_prof[idx], max_allowed)
        rv["_z_prof"] = z_prof

    for iy in range(NY):
        y = iy * STEP_KM
        for ix in range(NX):
            if sea_mask[iy][ix]:
                continue
            x = ix * STEP_KM
            in_riv = any(point_in_poly(x, y, rv["banks_polygon_km"]) for rv in river_entries)
            in_lk = any(point_in_poly(x, y, lp) for lp in lake_polys)
            if in_riv or in_lk:
                water_mask[iy][ix] = True
            # Carve smooth valley down to nearest river channel's monotonic elevation
            best_d, best_ch_z = 1e9, None
            min_near_z = None
            for rv in river_entries:
                cl = rv["centerline_smooth_km"]
                zp = rv["_z_prof"]
                for k, pt in enumerate(cl):
                    d = math.hypot(x - pt[0], y - pt[1])
                    if d <= 0.095:
                        min_near_z = zp[k] if min_near_z is None else min(min_near_z, zp[k])
                    if d < best_d:
                        best_d, best_ch_z = d, zp[k]
            if min_near_z is not None:
                best_ch_z = min_near_z
            if best_ch_z is not None and best_d < 0.48:
                on_channel = in_riv or best_d <= 0.095
                w_carve = 1.0 if on_channel else math.exp(-((best_d / 0.24) ** 2))
                target_z = max(0.0, best_ch_z - (4.0 if on_channel else 0.0))
                if target_z < dem2[iy][ix]:
                    dem2[iy][ix] = round(dem2[iy][ix] * (1.0 - w_carve) + target_z * w_carve, 2)
            elif in_lk:
                dem2[iy][ix] = round(max(2.0, dem2[iy][ix] - 8.0), 2)

    # Guarantee monotonic downhill DEM across all 4 bilinear corners of every river centerline (multi-pass for confluences)
    for _pass in range(3):
        for rv in river_entries:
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

    hydro_checks = []
    disconnected_mouths = []
    for rv in river_entries:
        rv.pop("_z_prof", None)
        cl = rv["centerline_smooth_km"]
        cl_zs = [sample_grid(dem2, p[0], p[1]) for p in cl]
        zh, zm = cl_zs[0], cl_zs[-1]
        max_uphill = max((cl_zs[i + 1] - cl_zs[i] for i in range(len(cl_zs) - 1)), default=0.0)
        mx, my = cl[-1][0], cl[-1][1]
        mix = max(0, min(NX - 1, int(round(mx / STEP_KM))))
        miy = max(0, min(NY - 1, int(round(my / STEP_KM))))
        in_sea = bool(sea_mask[miy][mix])
        near_coast = dist_to_poly(mx, my, coast, coast_closed) <= 0.06
        in_lake = any(point_in_poly(mx, my, lp) for lp in lake_polys)
        in_parent = False
        if rv.get("confluence_into") and rv["confluence_into"] in built_by_id:
            in_parent = dist_to_poly(mx, my, built_by_id[rv["confluence_into"]]["centerline_smooth_km"], closed=False) <= 0.05
        connected = in_sea or near_coast or in_lake or in_parent
        arc_len = sum(math.hypot(cl[i + 1][0] - cl[i][0], cl[i + 1][1] - cl[i][1]) for i in range(len(cl) - 1))
        chord_len = math.hypot(cl[-1][0] - cl[0][0], cl[-1][1] - cl[0][1]) or 1.0
        sinuosity = round(arc_len / chord_len, 3)
        if not connected:
            disconnected_mouths.append(rv["id"])
        hydro_checks.append(
            {
                "id": rv["id"],
                "head_elev_m": round(zh, 1),
                "mouth_elev_m": round(zm, 1),
                "max_uphill_step_m": round(max(0.0, max_uphill), 2),
                "sinuosity": sinuosity,
                "flows_downhill": (zh > zm) and (max_uphill <= 0.05),
                "mouth_connected": connected,
            }
        )

    # Step 3: Districts & Real POIs (snapped onto dry banks with terrain-safe gates!)
    d_ids = cont.get("district_ids") or []
    if not d_ids:
        raise ValueError(f"{continent_id}: empty district_ids")
    districts_out = []
    nodes_out = []
    dirs4 = [("N", 0.0, -0.07), ("E", 0.07, 0.0), ("S", 0.0, 0.07), ("W", -0.07, 0.0)]

    def halton(index: int, base: int) -> float:
        f, r, i = 1.0, 0.0, index
        while i > 0:
            f /= base
            r += f * (i % base)
            i //= base
        return r

    sparse_scale = min(3.2, math.sqrt(11.0 / max(1, len(d_ids))))
    global_node_seq = 0
    for idx, did in enumerate(d_ids):
        if did not in all_dists:
            raise FileNotFoundError(f"{continent_id}: missing district JSON for '{did}'")
        d = all_dists[did]
        mp = (d.get("geography") or {}).get("map_position")
        if mp and "x" in mp and "y" in mp and len(d_ids) > 3:
            cx_km = max(1.0, min(W_KM - 1.0, float(mp["x"]) / 100.0 * W_KM))
            cy_km = max(1.0, min(H_KM - 1.5, float(mp["y"]) / 100.0 * H_KM))
        elif len(d_ids) <= 3:
            cx_km = round(W_KM * (idx + 0.5) / len(d_ids), 3)
            cy_km = round(3.8 + (0.9 if idx % 2 == 0 else -0.9), 3)
        else:
            ang = 2.39996 * (idx + 1) + seed * 0.2
            rad = 1.4 + 2.8 * math.sqrt((idx + 0.5) / max(1, len(d_ids)))
            cx_km = max(1.2, min(W_KM - 1.2, 6.0 + rad * math.cos(ang)))
            cy_km = max(1.2, min(H_KM - 1.8, 4.7 + rad * 0.78 * math.sin(ang)))
        safe_c = snap_to_dry_bank(cx_km, cy_km, dem2, water_mask, river_entries, lake_polys, landmass)
        biome_cat = bf.load_biome_catalog()
        dist_biome_id = bf.resolve_district_biome_id(d, continent_id, biome_cat)
        districts_out.append({"id": did, "name": d.get("name", did), "center_km": safe_c, "biome_id": dist_biome_id})

        gns = d.get("grid_nodes") or []
        dist_town_ids = [
            (gn.get("node_id") or gn.get("id"))
            for gn in gns
            if (
                (all_nodes.get(gn.get("node_id") or gn.get("id")) or {}).get("node_type")
                or gn.get("node_type")
                or ("town" if str(gn.get("node_id") or gn.get("id")).startswith("town-") else "hunting_area")
            ) == "town"
        ]
        n_dist_towns = len(dist_town_ids)
        dist_town_seen = 0
        placed_dist_towns: list[tuple[float, float]] = []
        for g_idx, gn in enumerate(gns):
            global_node_seq += 1
            nid = gn.get("node_id") or gn.get("id")
            nd = all_nodes.get(nid) or {}
            nt = nd.get("node_type") or gn.get("node_type") or ("town" if str(nid).startswith("town-") else "hunting_area")
            kind = "town" if nt == "town" else ("dungeon" if "dungeon" in str(nt) or "dungeon" in str(nid) else "hunting_area")
            if len(d_ids) <= 3:
                # Low-discrepancy Halton(2,3) sequence guarantees uniform 4-quadrant coverage across the entire landmass
                hx = halton(global_node_seq + (seed % 7), 2)
                hy = halton(global_node_seq + (seed % 5), 3)
                px_km = 1.05 + hx * (W_KM - 2.10)
                py_km = 1.05 + hy * (H_KM - 3.60)
            elif kind == "town" and n_dist_towns > 1:
                t_rank = dist_town_seen
                dist_town_seen += 1
                if t_rank == 0:
                    px_km, py_km = safe_c[0], safe_c[1]
                else:
                    ang_t = 2.0 * math.pi * (t_rank - 1) / max(1, n_dist_towns - 1) + 0.42
                    rad_t = 0.96 * min(1.35, sparse_scale)
                    px_km = max(0.85, min(W_KM - 0.85, safe_c[0] + rad_t * math.cos(ang_t)))
                    py_km = max(0.85, min(H_KM - 2.85, safe_c[1] + rad_t * 0.78 * math.sin(ang_t)))
            else:
                a = 2.0 * math.pi * g_idx / max(1, len(gns)) + idx * 0.85
                r = 0.0 if kind == "town" and g_idx == 0 else (0.55 * min(1.5, sparse_scale) if kind == "town" else 0.75 * min(1.5, sparse_scale))
                px_km = max(0.85, min(W_KM - 0.85, safe_c[0] + r * math.cos(a)))
                py_km = max(0.85, min(H_KM - 2.85, safe_c[1] + r * 0.82 * math.sin(a)))
            px_km, py_km = snap_to_dry_bank(px_km, py_km, dem2, water_mask, river_entries, lake_polys, landmass)
            if kind == "town" and n_dist_towns > 1 and placed_dist_towns:
                if any(math.hypot(px_km - ox, py_km - oy) < 0.78 for ox, oy in placed_dist_towns):
                    for push_r in (0.95, 1.15, 1.35):
                        found_sep = False
                        for step_k in range(16):
                            ang_s = step_k * (math.pi / 8.0)
                            cx_s = max(0.85, min(W_KM - 0.85, safe_c[0] + push_r * math.cos(ang_s)))
                            cy_s = max(0.85, min(H_KM - 2.85, safe_c[1] + push_r * 0.80 * math.sin(ang_s)))
                            sx_s, sy_s = snap_to_dry_bank(cx_s, cy_s, dem2, water_mask, river_entries, lake_polys, landmass)
                            if all(math.hypot(sx_s - ox, sy_s - oy) >= 0.78 for ox, oy in placed_dist_towns):
                                px_km, py_km = sx_s, sy_s
                                found_sep = True
                                break
                        if found_sep:
                            break
            if kind == "town":
                placed_dist_towns.append((px_km, py_km))
            in_water_exact = is_point_in_water(px_km, py_km, water_mask, river_entries, lake_polys)
            safe_dirs = []
            if kind == "town":
                for dname, dx, dy in dirs4:
                    gx, gy = max(0.0, min(W_KM, px_km + dx)), max(0.0, min(H_KM, py_km + dy))
                    if not is_point_in_water(gx, gy, water_mask, river_entries, lake_polys) and slope_pct_at(dem2, gx, gy) <= 25.0:
                        safe_dirs.append(dname)
            nodes_out.append(
                {
                    "id": nid,
                    "name": nd.get("name") or gn.get("name") or nid,
                    "kind": kind,
                    "district_id": did,
                    "x_km": round(px_km, 3),
                    "y_km": round(py_km, 3),
                    "elev_m": round(sample_grid(dem2, px_km, py_km), 1),
                    "in_water": in_water_exact,
                    "terrain_safe_gate_dirs": safe_dirs if kind == "town" else None,
                }
            )

    submerged = [n["name"] for n in nodes_out if n["kind"] == "town" and n["in_water"]]
    no_gate = [n["name"] for n in nodes_out if n["kind"] == "town" and not n["terrain_safe_gate_dirs"]]
    all_downhill = all(h["flows_downhill"] for h in hydro_checks)

    iconic_landmarks_out = []
    for lm in prof.get("iconic_landmarks") or []:
        lm_copy = dict(lm)
        if lm_copy.get("kind") == "harbor_docks":
            snapped = nearest_on_poly([float(lm_copy["x_km"]), float(lm_copy["y_km"])], coast)
            lm_copy["x_km"] = round(snapped[0], 3)
            lm_copy["y_km"] = round(snapped[1], 3)
        iconic_landmarks_out.append(lm_copy)

    plateau_terraces_out = [
        {**pt, "poly_km": organicize_polygon(pt["poly_km"], f"{continent_id}:{pt['id']}", jitter_km=0.20, step_km=0.55, iters=2)}
        for pt in (prof.get("plateau_terraces") or [])
    ]
    macro_zones_out = [
        {**z, "poly_km": organicize_polygon(z["poly_km"], f"{continent_id}:{z['id']}", jitter_km=0.26, step_km=0.65, iters=2)}
        for z in (prof.get("macro_zones") or [])
    ]

    out_doc = {
        "schema_version": "3.0.0-step0-3",
        "vector_continent_id": continent_id,
        "title": f"{cont.get('name', continent_id)} — Step 0–3 Deterministic Vector Map",
        "frame_km": {"width_km": W_KM, "height_km": H_KM, "origin": "NW", "units": "km", "unit_contract": "1 unit = 1 metre"},
        "clip_to_frame": True,
        "landmass_km": landmass,
        "islands_km": islands,
        "delta_islands_km": delta_islands_km,
        "ridges": prof["ridges"],
        "plateau_terraces": plateau_terraces_out,
        "escarpment_ridges": escarpment_ridges,
        "crater_basins": crater_basins,
        "canyon_gorges": canyon_gorges,
        "macro_zones": macro_zones_out,
        "iconic_landmarks": iconic_landmarks_out,
        "hydrology": hydro_out,
        "districts": districts_out,
        "nodes": nodes_out,
        "verification": {
            "all_rivers_downhill": all_downhill,
            "disconnected_river_mouths": disconnected_mouths,
            "hydrology_checks": hydro_checks,
            "towns_count": sum(1 for n in nodes_out if n["kind"] == "town"),
            "submerged_towns": submerged,
            "towns_without_safe_gate": no_gate,
            "land_border_continuity_pct": compute_land_border_continuity_pct(prof["coast_side"], sea_mask),
            "frame_overshoot_m": 0.0,
        },
    }
    out_doc["verification"]["frame_overshoot_m"] = compute_frame_overshoot_m(out_doc)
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
    sx, sy = pw / W_KM, ph / H_KM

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
        for iy in range(0, NY - 1, step):
            for ix in range(0, NX - 1, step):
                if sea_mask[iy][ix]:
                    continue
                z = dem[iy][ix]
                dzx = (dem[iy][min(NX - 1, ix + 1)] - dem[iy][max(0, ix - 1)]) / (2 * STEP_M)
                dzy = (dem[min(NY - 1, iy + 1)][ix] - dem[max(0, iy - 1)][ix]) / (2 * STEP_M)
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
        )
        if not ok:
            failed += 1
        out_path = args.out_dir / f"{cid}-step0-3.json"
        out_path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        print(
            f"[{'PASS' if ok else 'FAIL'}] {cid}: towns={v['towns_count']} downhill={v['all_rivers_downhill']} "
            f"disconnected={v['disconnected_river_mouths']} submerged={v['submerged_towns']} "
            f"no_gate={v['towns_without_safe_gate']} land_border={v['land_border_continuity_pct']}% overshoot={v['frame_overshoot_m']}m"
        )
        rendered.append((doc, dem, sea_mask, water_mask))

    if args.sheet_png:
        args.sheet_png.parent.mkdir(parents=True, exist_ok=True)
        render_multi_sheet(rendered, args.sheet_png.with_suffix(".svg"), args.sheet_png)
        print(f"Rendered multi-continent sheet: {args.sheet_png}")
    return refresh_studio_maps_index(args.out_dir) if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
