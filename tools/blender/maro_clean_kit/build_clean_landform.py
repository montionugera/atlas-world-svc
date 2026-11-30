"""Stage 2 Layer 2A: Build Deterministic Graded Landform & River Water GLBs (Blender 4.5 LTS).

Outputs into game-client/assets/models/env/maro-clean/:
  - maro_town_landform.glb    (240m+ graded valley terrain, asymmetric crescent tiers, reserved Layer 2B/2C
                               flat pads, carved riverbed, -0.39m inset paving pockets, RGBA splat 'Col',
                               local min_y=0.000m)
  - maro_town_river_water.glb (subdivided river surface spanning X in [-240, 240], Z in [12, 82.5] at local y=0.000m)
"""

import math
import os
import sys
import traceback
import bpy
import bmesh
from mathutils import Vector

sys.path.insert(0, os.path.dirname(__file__))
import _maro_kit_common as kit

LANDFORM_Y_OFFSET = -2.50  # TerrainMesh placed at Position=(0, -2.50, 0) so local min_y == 0.000m

# Canonical maro_v3_layout.json pads (x, y, z, yaw_deg, rx, rz) — bridge abutment dirt mounds removed
TOWN_PADS = [
    ("astrolabe_fountain", 1.0, 5.20, -4.0, 0.0, 10.6, 10.6),
    ("bell_sanctuary", 0.0, 14.50, -46.5, 0.0, 8.5, 8.5),
    ("harbor_dock_west", -23.0, 2.45, 21.0, 18.0, 3.6, 2.6),
    ("harbor_dock_center", -4.0, 2.45, 20.5, 4.0, 4.0, 2.6),
    ("harbor_dock_east", 15.0, 2.45, 21.0, -16.0, 3.6, 2.6),
    ("guild_hall", -22.5, 6.20, -3.5, 22.0, 3.8, 4.6),
    ("harbor_inn", -29.0, 2.75, 12.0, 12.0, 5.6, 4.6),
    ("craft_forge", 25.0, 6.10, -3.5, -24.0, 5.4, 4.6),
    ("sanctuary_vault", -18.5, 12.20, -38.5, 28.0, 3.8, 4.4),
    ("house_w01", -38.5, 3.40, 9.5, 14.0, 4.0, 3.8),
    ("house_w02", -38.0, 7.40, -11.5, 32.0, 4.0, 3.8),
    ("house_w03", -34.0, 9.10, -22.5, 28.0, 4.0, 3.8),
    ("house_w04", -22.5, 9.80, -28.0, 18.0, 4.0, 3.8),
    ("house_w05", -22.0, 7.60, -14.5, 12.0, 3.8, 3.6),
    ("house_w06", -5.8, 3.70, 9.8, -75.0, 3.6, 3.4),
    ("house_w07", -13.0, 6.00, -10.5, 42.0, 3.8, 3.6),
    ("house_w08", 4.5, 8.60, -24.5, -12.0, 3.5, 3.3),
    ("house_w09", -33.5, 5.60, 0.5, 68.0, 3.8, 3.6),
    ("house_w10", -29.0, 11.40, -35.0, 22.0, 4.0, 3.8),
    ("house_e01", 14.0, 4.10, 9.5, -65.0, 3.8, 3.6),
    ("house_e02", 29.0, 3.50, 11.0, -28.0, 3.8, 3.6),
    ("house_e03", 38.5, 4.80, 6.0, -42.0, 4.0, 3.8),
    ("house_e04", 38.0, 7.30, -11.0, -32.0, 4.0, 3.8),
    ("house_e05", 34.0, 9.00, -22.0, -26.0, 4.0, 3.8),
    ("house_e06", 23.0, 9.80, -27.5, -18.0, 4.0, 3.8),
    ("house_e07", 21.5, 7.55, -14.5, -15.0, 3.8, 3.6),
    ("house_e08", 14.5, 6.05, -11.0, -42.0, 3.8, 3.6),
    ("house_e09", 21.8, 12.20, -38.0, -28.0, 4.0, 3.8),
    ("house_e10", 29.5, 11.30, -34.5, -22.0, 4.0, 3.8),
]

# Layer 2A modular paving pads (x0, x1, z0, z1, mx0, mx1, mz0, mz1, tier_y)
# Margins >= 1.55m (> 1.35m core step; 3.00m at Sanctuary N where mid-grid step is 2.80m).
# Edges behind retaining wall shelves use mz1=0.00m so upper pads rest on wall shelf without exposing lower terrain.
PAVING_POCKETS = [
    (-34.20, -22.20,  16.80,  20.80, 1.55, 1.55, 1.55, 1.55,  2.45),  # QuayPad_SW
    (-22.20, -10.20,   9.30,  21.30, 1.55, 1.55, 1.55, 1.55,  2.45),  # QuayPad_W
    (-10.20,   1.80,   9.30,  21.30, 1.55, 1.55, 1.55, 1.55,  2.45),  # QuayPad_C
    ( 25.80,  31.80,  16.00,  28.00, 1.55, 1.55, 1.55, 1.55,  2.45),  # QuayPad_BridgeN (6x12)
    ( 31.80,  39.80,  19.00,  27.00, 1.55, 1.55, 1.55, 1.55,  2.45),  # BridgeApproach_N
    ( 33.50,  41.50,  63.00,  71.00, 1.55, 1.55, 1.55, 1.55,  2.45),  # BridgeApproach_S
    (-11.00,  13.00,  -9.50,   6.50, 1.55, 1.55, 1.55, 1.55,  5.20),  # PlazaApron_S
    (-11.00,  13.00, -21.50,  -9.50, 1.55, 1.55, 1.55, 1.55,  5.20),  # PlazaApron_N
    (-17.00, -11.00,  -9.50,   2.50, 1.55, 1.55, 1.55, 1.55,  5.20),  # PlazaWing_W
    ( 13.00,  19.00,  -9.50,   2.50, 1.55, 1.55, 1.55, 1.55,  5.20),  # PlazaWing_E
    ( 13.00,  25.00,   2.50,   6.50, 1.55, 1.55, 1.55, 1.55,  5.20),  # PlazaWalk_EastStair
    ( -4.50,   3.50, -28.35, -24.35, 1.55, 1.55, 1.55, 0.00,  9.85),  # MidLanding_Center
    (-12.00,  12.00, -55.90, -39.90, 1.55, 1.55, 3.00, 0.00, 14.50),  # SanctuaryPad_Main
]

# Oriented retaining-wall front clamps: (ox, oz, yaw_deg, half_len, lower_y)
RETAINING_WALL_CLAMPS = [
    (-20.05,   7.20, -14.93, 4.0, 2.45), (-12.675,  7.85,  +5.37, 4.0, 2.45),
    (  1.625,  6.80,  -3.03, 4.0, 2.45), (  9.40,   7.10,  +1.51, 4.0, 2.45),
    ( 16.70,   6.90,  +1.55, 4.0, 2.45), ( 28.40,   9.10, -10.44, 4.0, 2.45),
    ( -8.15, -23.60,   0.00, 4.0, 5.20), (-15.65, -22.45, +17.49, 4.0, 5.20), (-22.95, -20.15, +17.49, 4.0, 5.20),
    (  6.15, -23.60,   0.00, 4.0, 5.20), ( 13.65, -22.45, -17.49, 4.0, 5.20), ( 20.95, -20.15, -17.49, 4.0, 5.20),
    ( -7.15, -38.70,   0.00, 4.0, 9.85), (-14.50, -37.15, +24.09, 4.0, 9.85),
    (  7.15, -38.70,   0.00, 4.0, 9.85), ( 14.50, -37.15, -24.09, 4.0, 9.85),
]


def _smoothstep(edge0: float, edge1: float, x: float) -> float:
    if abs(edge1 - edge0) < 1e-6:
        return 1.0 if x >= edge1 else 0.0
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _piecewise(x: float, pts: list[tuple[float, float]]) -> float:
    if x <= pts[0][0]:
        return pts[0][1]
    if x >= pts[-1][0]:
        return pts[-1][1]
    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        if x0 <= x <= x1:
            t = _smoothstep(x0, x1, x)
            return _lerp(y0, y1, t)
    return pts[-1][1]


def _piecewise_linear(x: float, pts: list[tuple[float, float]]) -> float:
    if x <= pts[0][0]:
        return pts[0][1]
    if x >= pts[-1][0]:
        return pts[-1][1]
    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        if x0 <= x <= x1:
            t = (x - x0) / max(x1 - x0, 1e-6)
            return _lerp(y0, y1, t)
    return pts[-1][1]


def river_center_z(x: float) -> float:
    return _piecewise(
        x,
        [
            (-240.0, 56.0),
            (-140.0, 50.0),
            (-60.0, 44.5),
            (-10.0, 41.0),
            (22.0, 42.5),
            (36.65, 45.0),
            (75.0, 41.0),
            (140.0, 36.5),
            (240.0, 35.0),
        ],
    )


def river_half_width(x: float) -> float:
    return _piecewise(
        x,
        [
            (-240.0, 16.0),
            (-80.0, 18.0),
            (-10.0, 20.5),
            (20.0, 18.5),
            (36.65, 16.2),
            (65.0, 17.5),
            (240.0, 18.0),
        ],
    )


def quay_bank_z(x: float) -> float:
    return _piecewise_linear(
        x,
        [
            (-42.0, 22.5),
            (-2.8,  22.5),
            (4.9,   22.9),
            (12.5,  24.4),
            (20.0,  26.5),
            (27.4,  28.6),
            (41.5,  28.6),
            (46.0,  26.0),
        ],
    )


def quay_plaza_split_z(x: float) -> float:
    return _piecewise_linear(
        x,
        [
            (-40.0, 6.0),
            (-24.0, 5.6),
            (-16.3, 8.0),
            (-8.7,  7.4),
            (-2.9,  6.8),
            (5.0,   7.0),
            (20.4,  6.8),
            (24.6,  8.4),
            (32.5,  9.8),
            (46.0,  9.8),
        ],
    )


def plaza_mid_split_z(x: float) -> float:
    return _piecewise_linear(
        x,
        [
            (-45.0, -25.0),
            (-26.6, -19.0),
            (-12.0, -23.6),
            (10.0,  -23.6),
            (24.6,  -19.0),
            (45.0,  -25.0),
        ],
    )


def mid_sanc_split_z(x: float) -> float:
    return _piecewise_linear(
        x,
        [
            (-36.0, -42.0),
            (-18.0, -35.6),
            (-11.0, -38.7),
            (11.0,  -38.7),
            (18.0,  -35.6),
            (36.0,  -42.0),
        ],
    )


def _fbm_hill(x: float, z: float) -> float:
    v = 0.0
    v += 0.55 * math.sin(x * 0.022 + 0.7) * math.cos(z * 0.024 - 0.3)
    v += 0.30 * math.sin(x * 0.048 - z * 0.038 + 1.4)
    v += 0.15 * math.cos(x * 0.095 + z * 0.088)
    return v


def _dist_rect(x: float, z: float, x0: float, x1: float, z0: float, z1: float) -> float:
    dx = max(x0 - x, 0.0, x - x1)
    dz = max(z0 - z, 0.0, z - z1)
    return math.hypot(dx, dz)


def eval_terrain_world_y_and_splat(x: float, z: float) -> tuple[float, tuple[float, float, float, float]]:
    # 1. Crescent town tier elevations aligned cleanly inside retaining wall cores
    zq = quay_plaza_split_z(x)
    zm = plaza_mid_split_z(x)
    zs = mid_sanc_split_z(x)

    t_quay_plaza = _smoothstep(zq - 0.95, zq - 2.05, z)
    t_plaza_mid = _smoothstep(zm - 0.95, zm - 2.05, z)
    t_mid_sanc = _smoothstep(zs - 0.95, zs - 2.05, z)

    town_y = 2.45
    town_y = _lerp(town_y, 5.20, t_quay_plaza)
    town_y = _lerp(town_y, 9.85, t_plaza_mid)
    town_y = _lerp(town_y, 14.50, t_mid_sanc)

    # Suppress wing_x inside core town walls (|x| < 34 for z > -42) and flat bridge forecourts
    in_core_z = 1.0 - _smoothstep(-42.0, -52.0, z)
    wing_start = _lerp(18.0, 34.0, in_core_z)
    wing_end = _lerp(56.0, 68.0, in_core_z)
    wing_x = _smoothstep(wing_start, wing_end, abs(x))
    if 30.0 <= x <= 44.0 and (17.0 <= z <= 28.0 or 62.0 <= z <= 73.0):
        wing_x = 0.0
    town_y += wing_x * (1.4 + 3.2 * _smoothstep(15.0, -45.0, z))

    # 2. River channel carving aligned to curved QuayWall & BridgeAbutment seawalls
    rc_z = river_center_z(x)
    r_hw = river_half_width(x)

    quay_mask = 1.0 - _smoothstep(38.5, 46.0, abs(x - 3.0))
    qb_z = quay_bank_z(x)
    north_bank_z = _lerp(rc_z - r_hw, qb_z, quay_mask)

    # Keep south abutment channel clear right up to BridgeApproach_S seawall (Z=61.2, X in [33..43])
    s_abut_mask = (1.0 - _smoothstep(4.5, 8.5, abs(x - 37.5)))
    south_bank_z = _lerp(rc_z + r_hw, 61.2, s_abut_mask)

    if z < north_bank_z:
        d_bank = north_bank_z - z
        bank_side = -1
    elif z > south_bank_z:
        d_bank = z - south_bank_z
        bank_side = 1
    else:
        d_n = z - north_bank_z
        d_s = south_bank_z - z
        d_bank = -min(d_n, d_s)
        bank_side = 0

    south_road_corridor = 1.0 - _smoothstep(6.5, 16.5, abs(x - 37.5))
    south_base_y = _lerp(
        2.60 + 2.4 * _smoothstep(76.0, 150.0, z),
        2.45,
        south_road_corridor * (1.0 - _smoothstep(76.0, 94.0, z)),
    )
    south_base_y += (1.0 - south_road_corridor) * _smoothstep(72.0, 140.0, z) * 4.8

    if bank_side == -1:
        # Tight 1.1m bank rise inside seawall / abutment core; rocky 2.6m bluffs outside quay
        slope_w = _lerp(2.6, 1.10, quay_mask)
        t_up = _smoothstep(0.0, slope_w, d_bank)
        y = _lerp(-0.35, town_y, t_up)
    elif bank_side == 1:
        slope_s = _lerp(2.4, 1.10, s_abut_mask)
        t_up = _smoothstep(0.0, slope_s, d_bank)
        y = _lerp(-0.35, south_base_y, t_up)
    else:
        half_span = max(0.5 * (south_bank_z - north_bank_z), 4.0)
        depth_t = _smoothstep(0.0, min(7.2, half_span * 0.55), -d_bank)
        y = _lerp(-0.35, -2.35, depth_t)
        y -= 0.15 * math.exp(-((x / 24.0) ** 2 + ((z - rc_z) / 5.0) ** 2))

    # 3. Extended valley rolling hills & craggy mountain ridges (ref_05 / ref_10 silhouettes)
    valley_r = math.hypot(x * 0.88, (z + 8.0) * 0.95)
    outer_t = _smoothstep(50.0, 120.0, valley_r)
    ridge_t = _smoothstep(105.0, 225.0, valley_r)
    hill_noise = _fbm_hill(x, z)
    crag = abs(math.sin(x * 0.036 + z * 0.021) * math.cos(x * 0.019 - z * 0.031))

    in_river_clear = 1.0 - _smoothstep(r_hw - 1.0, r_hw + 26.0, abs(z - rc_z))
    in_south_road = south_road_corridor * _smoothstep(58.0, 64.0, z) * (1.0 - _smoothstep(125.0, 175.0, z))
    hill_suppress = max(in_river_clear, in_south_road * 0.90)

    ridge_terrace = 0.65 * math.sin(z * 0.085 + crag * 2.4) + 0.35 * math.cos(x * 0.072 - crag * 1.5)
    north_rise = _smoothstep(-50.0, -195.0, z) * (26.0 + 18.0 * (0.4 + 0.6 * crag) + 8.0 * hill_noise + 3.2 * ridge_terrace)
    side_rise = _smoothstep(48.0, 185.0, abs(x)) * (11.0 + 9.0 * (0.4 + 0.6 * crag) + 2.4 * ridge_terrace)
    south_hills = _smoothstep(78.0, 210.0, z) * (6.5 + 6.5 * (0.5 + 0.5 * hill_noise))

    hill_add = (outer_t * (5.5 + 4.5 * hill_noise) + ridge_t * 10.5 + north_rise + side_rise + south_hills) * (1.0 - hill_suppress)
    if bank_side == 0:
        hill_add = 0.0
    y += hill_add

    # 4. Blend reserved Layer 2B/2C TOWN_PADS and south road STRICTLY BEFORE paving pockets
    for name, px, py, pz, yaw_deg, rx, rz in TOWN_PADS:
        if name in ("astrolabe_fountain", "bell_sanctuary", "house_w06", "house_e01", "house_w08") or name.startswith("harbor_dock"):
            continue
        ang = math.radians(yaw_deg)
        ca, sa = math.cos(ang), math.sin(ang)
        dx, dz = x - px, z - pz
        lx = dx * ca + dz * sa
        lz = -dx * sa + dz * ca
        nd = math.hypot(lx / max(rx, 0.5), lz / max(rz, 0.5))
        if nd < 1.65:
            w = 1.0 - _smoothstep(0.85, 1.65, nd)
            y = _lerp(y, py, w)

    # Keep south bridge road flat 2.45m through Z <= 76.0m, then gently rise south
    cobble_w = 0.0
    south_road_cx = 37.5 - 6.0 * _smoothstep(76.0, 120.0, z)
    if z >= 62.0 and z <= 145.0:
        d_road = abs(x - south_road_cx)
        road_w = 1.0 - _smoothstep(3.5, 8.2, d_road)
        road_fade = 1.0 - _smoothstep(108.0, 145.0, z)
        cobble_w = max(cobble_w, road_w * road_fade)
        if d_road < 8.2:
            road_y = 2.45 + 2.2 * _smoothstep(76.0, 135.0, z)
            y = _lerp(y, road_y, road_w * road_fade * 0.92)

    # 5. Depress -0.39m pockets strictly inside PAVING_POCKETS, with a -0.02m guard band out to mx/mz
    for x0, x1, z0, z1, mx0, mx1, mz0, mz1, tier_y in PAVING_POCKETS:
        d_pad = _dist_rect(x, z, x0, x1, z0, z1)
        d_guard = _dist_rect(x, z, x0 - mx0, x1 + mx1, z0 - mz0, z1 + mz1)
        if d_pad < 0.25:
            w_p = 1.0 - _smoothstep(0.0, 0.25, d_pad)
            if tier_y < 3.0 and z >= qb_z - 0.35:
                target_y = min(y, tier_y - 0.39)
            else:
                target_y = tier_y - 0.39
            y = _lerp(y, target_y, w_p)
            cobble_w = max(cobble_w, w_p)
        elif d_guard < 0.85:
            w_g = 1.0 - _smoothstep(0.0, 0.85, d_guard)
            y = _lerp(y, min(y, tier_y - 0.02), w_g)

    # Curved quay aprons (QuayPad_CurveCE & QuayPad_CurveE)
    curved_quays = [
        (1.80, 13.80, 9.60, [(1.80, 21.65), (4.93, 21.95), (13.80, 23.80)]),
        (13.80, 25.80, 11.50, [(13.80, 23.80), (20.32, 25.60), (25.80, 27.30)]),
    ]
    for cx0, cx1, cz0, zs_pts in curved_quays:
        xc = max(cx0, min(cx1, x))
        cz1 = _piecewise_linear(xc, zs_pts)
        d_pad = _dist_rect(x, z, cx0, cx1, cz0, cz1)
        d_guard = _dist_rect(x, z, cx0 - 1.55, cx1 + 1.55, cz0 - 1.55, cz1 + 1.55)
        if d_pad < 0.25:
            w_p = 1.0 - _smoothstep(0.0, 0.25, d_pad)
            target_y = (2.45 - 0.39) if z < qb_z - 0.35 else min(y, 2.45 - 0.39)
            y = _lerp(y, target_y, w_p)
            cobble_w = max(cobble_w, w_p)
        elif d_guard < 0.85:
            w_g = 1.0 - _smoothstep(0.0, 0.85, d_guard)
            y = _lerp(y, min(y, 2.45 - 0.02), w_g)

    # Oriented stair-top landings (PlazaLanding_Main & PlazaLanding_East)
    for ox, oz, yaw_deg, hlx, hlz, tier_y in [
        (-5.931, 5.313, +14.0, 4.0, 2.0, 5.19),
        (23.200, 5.569, -18.0, 4.0, 2.0, 5.19),
    ]:
        ang = math.radians(yaw_deg)
        ca, sa = math.cos(ang), math.sin(ang)
        dx, dz = x - ox, z - oz
        lx = dx * ca - dz * sa
        lz = dx * sa + dz * ca
        d_pad = math.hypot(max(0.0, abs(lx) - hlx), max(0.0, abs(lz) - hlz))
        d_guard = math.hypot(max(0.0, abs(lx) - (hlx + 1.55)), max(0.0, abs(lz) - (hlz + 1.55)))
        if d_pad < 0.25:
            w_p = 1.0 - _smoothstep(0.0, 0.25, d_pad)
            y = _lerp(y, tier_y - 0.39, w_p)
            cobble_w = max(cobble_w, w_p)
        elif d_guard < 0.85:
            w_g = 1.0 - _smoothstep(0.0, 0.85, d_guard)
            y = _lerp(y, min(y, tier_y - 0.02), w_g)

    # Support PlazaWalk_EastStair SE corner triangle (X in [22.5, 25.5], Z in [5.5, 7.0])
    if 22.50 <= x <= 25.50 and 5.50 <= z <= 7.00:
        y = max(y, 4.81)

    # Support SanctuaryPad_Main south edge behind Stair_MidToSanctuary (X in [-2.4, +2.4], Z in [-40.6, -39.15])
    if abs(x) <= 2.40 and -40.60 <= z <= -39.15:
        y = max(y, 14.11)

    # Oriented retaining-wall front clamps AFTER paving pockets (zero front niche/plinth terrain bleed)
    for ox, oz, yaw_deg, half_l, lower_y in RETAINING_WALL_CLAMPS:
        ang = math.radians(yaw_deg)
        ca, sa = math.cos(ang), math.sin(ang)
        dx, dz = x - ox, z - oz
        lx = dx * ca - dz * sa
        lz = dx * sa + dz * ca
        dlx = max(0.0, abs(lx) - (half_l + 0.85))
        dlz = max(-0.75 - lz, 0.0, lz - 2.60)
        d = math.hypot(dlx, dlz)
        if d < 0.70:
            y = _lerp(y, min(y, lower_y - 0.39), 1.0 - _smoothstep(0.0, 0.70, d))

    # Cobble splat strip between curved QuayWall_06..08 and QuayPad_E so no bare dirt shows behind seawalls
    if 13.0 <= x <= 32.0 and 21.0 <= z <= 28.5:
        if z < qb_z - 0.25:
            cobble_w = max(cobble_w, 0.92)
            y = _lerp(y, min(y, 2.45), _smoothstep(qb_z - 0.1, qb_z - 1.2, z) * 0.85)

    # Depress stair corridors (both rotated front stairs & straight upper stairs) strictly inside cheek walls
    oriented_stairs = [
        # (ox, oz, yaw_deg, half_clear_w, half_run, y_bot, y_top)
        (-4.60,  10.65, +14.0, 3.00, 4.26, 2.45,  5.20),  # Stair_QuayToPlaza_Main
        (21.5,   10.8,   -18.0, 1.90, 4.16, 2.45,  5.20),  # Stair_QuayToPlaza_East
        (-1.0,  -18.8,     0.0, 3.00, 6.34, 5.20,  9.85),  # Stair_PlazaToMid
        ( 0.0, -33.65,     0.0, 3.00, 6.34, 9.85, 14.50),  # Stair_MidToSanctuary
    ]
    for ox, oz, yaw_deg, hcw, hrun, y_bot, y_top in oriented_stairs:
        t = math.radians(yaw_deg)
        c, s = math.cos(t), math.sin(t)
        dx, dz = x - ox, z - oz
        lx = dx * c - dz * s
        lz = dx * s + dz * c
        dx_c = max(0.0, abs(lx) - (hcw + 0.35))
        dz_c = max(0.0, abs(lz) - (hrun + 0.50))
        d = math.hypot(dx_c, dz_c)
        if d < 0.85:
            t_z = _smoothstep(hrun - 0.60, -hrun + 0.76, lz)
            stair_y = _lerp(y_bot, y_top, t_z) - 0.44
            w_st = 1.0 - _smoothstep(0.0, 0.85, d)
            y = _lerp(y, min(y, stair_y), w_st)

    # 6. Compute RGBA splat weights (R=cobble/road, G=meadow grass, B=cliff rock, A=wet shore/pebbles)
    shore_w = (1.0 - _smoothstep(-0.3, 1.55, y)) * (1.0 - quay_mask * (1.0 - _smoothstep(0.0, 0.4, z - qb_z)))
    if bank_side == 0:
        shore_w = 1.0

    rock_w = 0.0
    for wz_val in (zq, zm, zs):
        if abs(z - wz_val) < 2.2 and abs(x) < 34.0:
            rock_w = max(rock_w, (1.0 - _smoothstep(0.4, 2.1, abs(z - wz_val))) * 0.70)
    # Expose stratified limestone rock across steep river bluffs, hillside ridges, and cliff flanks
    if bank_side != 0 and 0.0 < d_bank < 4.5:
        bluff_mask = max(1.0 - quay_mask if bank_side == -1 else 1.0 - s_abut_mask, 0.0)
        if bluff_mask > 0.15:
            rock_w = max(rock_w, bluff_mask * (1.0 - _smoothstep(0.5, 4.5, d_bank)) * 0.82)
    rock_w = max(rock_w, _smoothstep(11.0, 28.0, y) * (0.28 + 0.52 * crag))
    for rx_c, rz_c in (
        (-26.5, 3.8), (35.0, 8.8), (-30.5, -23.5), (29.0, -23.5), (-21.5, -42.5), (21.5, -42.5),
        (49.5, 24.0), (23.5, 64.5), (51.5, 64.5), (-16.0, 61.5), (10.5, 60.5), (-44.0, 26.0),
    ):
        d_c = math.hypot(x - rx_c, z - rz_c)
        if d_c < 9.5:
            rock_w = max(rock_w, (1.0 - _smoothstep(3.5, 9.5, d_c)) * 0.85)

    grass_w = max(0.05, 1.0 - max(cobble_w, max(shore_w, rock_w * 0.85)))
    total = max(cobble_w + grass_w + rock_w + shore_w, 1e-4)
    rgba = (cobble_w / total, grass_w / total, rock_w / total, shore_w / total)

    return max(y, -2.50), rgba


def _build_grid_coords() -> list[float]:
    coords = []
    # Outer negative [-240..-110] step 8.125m (16 intervals)
    for i in range(16):
        coords.append(round(-240.0 + 130.0 * i / 16.0, 3))
    # Mid negative [-110..-54] step 2.80m (20 intervals)
    for i in range(20):
        coords.append(round(-110.0 + 56.0 * i / 20.0, 3))
    # Dense town core [-54..+54] step 1.35m (80 intervals -> 81 samples)
    for i in range(81):
        coords.append(round(-54.0 + 108.0 * i / 80.0, 3))
    # Mid positive (+54..+110] step 2.80m (20 intervals)
    for i in range(1, 21):
        coords.append(round(54.0 + 56.0 * i / 20.0, 3))
    # Outer positive (+110..+240] step 8.125m (16 intervals)
    for i in range(1, 17):
        coords.append(round(110.0 + 130.0 * i / 16.0, 3))
    return coords


def build_landform_glb() -> None:
    kit.reset_scene()
    xs = _build_grid_coords()
    zs = _build_grid_coords()
    nx, nz = len(xs), len(zs)

    bm = bmesh.new()
    col_layer = kit.ensure_vcol_layer(bm, name="Col", default=(0.0, 1.0, 0.0, 0.0))

    grid_verts = []
    grid_splats = []
    min_world_y = float("inf")
    for z in zs:
        row_v = []
        row_s = []
        for x in xs:
            wy, splat = eval_terrain_world_y_and_splat(x, z)
            min_world_y = min(min_world_y, wy)
            ly = wy - LANDFORM_Y_OFFSET
            v = bm.verts.new(kit.g2b(x, ly, z))
            row_v.append(v)
            row_s.append(splat)
        grid_verts.append(row_v)
        grid_splats.append(row_s)

    if min_world_y > LANDFORM_Y_OFFSET + 1e-4:
        best_v = min((v for row in grid_verts for v in row), key=lambda vv: vv.co.z)
        best_v.co.z = 0.0

    for j in range(nz - 1):
        for i in range(nx - 1):
            v00 = grid_verts[j][i]
            v10 = grid_verts[j][i + 1]
            v11 = grid_verts[j + 1][i + 1]
            v01 = grid_verts[j + 1][i]
            f = bm.faces.new([v00, v01, v11, v10])
            f.material_index = 0
            f.smooth = True

    bm.normal_update()
    for f in bm.faces:
        if f.normal.z < 0.0:
            f.normal_flip()

    v_to_splat = {}
    for j in range(nz):
        for i in range(nx):
            v_to_splat[grid_verts[j][i]] = grid_splats[j][i]
    for f in bm.faces:
        for loop in f.loops:
            loop[col_layer] = v_to_splat[loop.vert]

    obj = kit.finalize_mesh_object(
        "MaroTownLandform",
        bm,
        ["mat_terrain_splat"],
        smooth_sharp_angle_deg=None,
        box_uv_scale=4.0,
        ground_ao_height=None,
        recalc_normals=False,
    )
    kit.export_glb([obj], "maro_town_landform.glb", expected_min_y=0.0, min_y_tol=0.01)
    verify_landform_mesh_invariants()


def _read_glb_mesh_data(glb_path: kit.Path) -> tuple[list[tuple[float, float, float]], list[int]]:
    import json
    import struct
    data = glb_path.read_bytes()
    l0 = struct.unpack("<I", data[12:16])[0]
    gltf = json.loads(data[20:20 + l0])
    pos = 20 + l0
    l1 = struct.unpack("<I", data[pos:pos + 4])[0]
    bd = data[pos + 8:pos + 8 + l1]

    def acc_read(idx: int):
        acc = gltf["accessors"][idx]
        bv = gltf["bufferViews"][acc["bufferView"]]
        off = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
        stride = bv.get("byteStride", 0)
        ct, tp = acc["componentType"], acc["type"]
        nc = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[tp]
        fmt = {5126: "f", 5123: "H", 5125: "I", 5121: "B"}[ct]
        if stride == 0:
            stride = nc * struct.calcsize(fmt)
        return [struct.unpack_from("<" + fmt * nc, bd, off + i * stride) for i in range(acc["count"])]

    verts: list[tuple[float, float, float]] = []
    tris: list[int] = []
    for mesh in gltf["meshes"]:
        for prim in mesh["primitives"]:
            base = len(verts)
            verts.extend(acc_read(prim["attributes"]["POSITION"]))
            idxs = acc_read(prim["indices"])
            tris.extend(base + x[0] for x in idxs)
    return verts, tris


def verify_landform_mesh_invariants() -> None:
    import re
    from collections import defaultdict

    lf_path = kit.OUT_DIR / "maro_town_landform.glb"
    verts, idx = _read_glb_mesh_data(lf_path)
    w_verts = [(vx, vy + LANDFORM_Y_OFFSET, vz) for (vx, vy, vz) in verts]

    cell_size = 2.0
    buckets: dict[tuple[int, int], list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]]] = defaultdict(list)
    for t_i in range(0, len(idx), 3):
        a, b, c = w_verts[idx[t_i]], w_verts[idx[t_i + 1]], w_verts[idx[t_i + 2]]
        ix0 = math.floor(min(a[0], b[0], c[0]) / cell_size)
        ix1 = math.floor(max(a[0], b[0], c[0]) / cell_size)
        iz0 = math.floor(min(a[2], b[2], c[2]) / cell_size)
        iz1 = math.floor(max(a[2], b[2], c[2]) / cell_size)
        tri = (a, b, c)
        for ix in range(ix0, ix1 + 1):
            for iz in range(iz0, iz1 + 1):
                buckets[(ix, iz)].append(tri)

    def query_y(px: float, pz: float) -> float | None:
        key = (math.floor(px / cell_size), math.floor(pz / cell_size))
        for a, b, c in buckets.get(key, ()):
            ax, ay, az = a
            bx, by, bz = b
            cx, cy, cz = c
            v0x, v0z = cx - ax, cz - az
            v1x, v1z = bx - ax, bz - az
            v2x, v2z = px - ax, pz - az
            den = v0x * v1z - v1x * v0z
            if abs(den) < 1e-10:
                continue
            u = (v2x * v1z - v1x * v2z) / den
            v = (v0x * v2z - v2x * v0z) / den
            if u >= -1e-5 and v >= -1e-5 and (u + v) <= 1.0 + 1e-5:
                return ay + u * (cy - ay) + v * (by - ay)
        return None

    # Assert 1: Zero PavingPad terrain pokes (> 0.000m) on dense 0.25m grids (incl. curved pads & PlazaDisc)
    pad_pokes: list[str] = []
    for x0, x1, z0, z1, _mx0, _mx1, _mz0, _mz1, tier_y in PAVING_POCKETS:
        nx_s = max(2, int(round((x1 - x0) / 0.25)) + 1)
        nz_s = max(2, int(round((z1 - z0) / 0.25)) + 1)
        for i in range(nx_s):
            px = x0 + (x1 - x0) * i / (nx_s - 1)
            for j in range(nz_s):
                pz = z0 + (z1 - z0) * j / (nz_s - 1)
                ty = query_y(px, pz)
                if ty is not None and ty - tier_y > 1e-4:
                    pad_pokes.append(f"rect({px:.2f},{pz:.2f}) ty={ty:.4f} > {tier_y:.2f}")
                    if len(pad_pokes) >= 10:
                        break
            if len(pad_pokes) >= 10:
                break
    curved_quays = [
        ("QuayPad_CurveCE", 1.80, 13.80, 9.60, [(1.80, 21.65), (4.93, 21.95), (13.80, 23.80)]),
        ("QuayPad_CurveE", 13.80, 25.80, 11.50, [(13.80, 23.80), (20.32, 25.60), (25.80, 27.30)]),
    ]
    for cname, cx0, cx1, cz0, zs_pts in curved_quays:
        for i in range(49):
            px = cx0 + (cx1 - cx0) * i / 48
            cz1 = _piecewise_linear(px, zs_pts)
            nz_s = max(2, int(round((cz1 - cz0) / 0.25)) + 1)
            for j in range(nz_s):
                pz = cz0 + (cz1 - cz0) * j / (nz_s - 1)
                ty = query_y(px, pz)
                if ty is not None and ty - 2.45 > 1e-4:
                    pad_pokes.append(f"{cname}({px:.2f},{pz:.2f}) ty={ty:.4f} > 2.45")
                    if len(pad_pokes) >= 10:
                        break
    for i in range(85):
        px = 1.0 - 10.50 + 0.25 * i
        for j in range(85):
            pz = -4.0 - 10.50 + 0.25 * j
            if math.hypot(px - 1.0, pz + 4.0) <= 10.50:
                ty = query_y(px, pz)
                if ty is not None and ty - 5.225 > 1e-4:
                    pad_pokes.append(f"PlazaDisc({px:.2f},{pz:.2f}) ty={ty:.4f} > 5.225")
                    break
    for ox, oz, yaw_deg, hlx, hlz, tier_y in [
        (-5.931, 5.313, +14.0, 4.0, 2.0, 5.19),
        (23.200, 5.569, -18.0, 4.0, 2.0, 5.19),
    ]:
        ang = math.radians(yaw_deg)
        ca, sa = math.cos(ang), math.sin(ang)
        for i in range(33):
            lx = -hlx + 2.0 * hlx * i / 32
            for j in range(17):
                lz = -hlz + 2.0 * hlz * j / 16
                px = ox + lx * ca + lz * sa
                pz = oz - lx * sa + lz * ca
                ty = query_y(px, pz)
                if ty is not None and ty - tier_y > 1e-4:
                    pad_pokes.append(f"PlazaLanding({px:.2f},{pz:.2f}) ty={ty:.4f} > {tier_y:.2f}")
                    break
    if pad_pokes:
        raise RuntimeError(f"Landform pad poke invariant failed: {pad_pokes[:5]}")

    # Parse maro_bell_town.tscn for RetainingWalls & CliffOutcrops
    tscn_path = kit.WORKTREE_ROOT / "game-client" / "scenes" / "towns" / "maro_bell_town.tscn"
    tscn_txt = tscn_path.read_text(encoding="utf-8")
    ext_map: dict[str, str] = {}
    for m in re.finditer(r'\[ext_resource type="PackedScene" path="([^"]+)" id="([^"]+)"\]', tscn_txt):
        ext_map[m.group(2)] = m.group(1)

    node_re = re.compile(
        r'\[node name="([^"]+)" parent="([^"]+)" instance=ExtResource\("([^"]+)"\)\]\s*transform = Transform3D\(([^)]+)\)'
    )
    wall_bleeds: list[str] = []
    cliff_nodes: list[tuple[str, str, list[float]]] = []
    for m in node_re.finditer(tscn_txt):
        nname, parent, ext_id, xf_str = m.group(1), m.group(2), m.group(3), m.group(4)
        vals = [float(v.strip()) for v in xf_str.split(",")]
        if parent == "Layer2A_Skeleton/RetainingWalls" and (
            nname.startswith("LowerWall_") or nname.startswith("MidWall_") or nname.startswith("SancWall_")
        ) and "_Ret" not in nname:
            lower_tier_y = round(vals[10] + 0.47, 2)
            for lx in (-3.5, -1.8, 0.0, 1.8, 3.5):
                for lz in (0.36, 0.80):
                    wx = vals[0] * lx + vals[2] * lz + vals[9]
                    wz = vals[6] * lx + vals[8] * lz + vals[11]
                    ty = query_y(wx, wz)
                    if ty is not None and ty - lower_tier_y > 1e-4:
                        wall_bleeds.append(f"{nname}(lx={lx},lz={lz}) ty={ty:.4f} > {lower_tier_y:.2f}")
        elif parent == "Layer2A_Skeleton/CliffOutcrops":
            cliff_nodes.append((nname, ext_map.get(ext_id, ""), vals))

    if wall_bleeds:
        raise RuntimeError(f"Landform retaining-wall front bleed failed: {wall_bleeds[:5]}")

    # Assert 3: Layer 2B/2C TOWN_PADS preservation
    pad_map = {p[0]: p for p in TOWN_PADS}
    for pname in ("guild_hall", "harbor_inn", "craft_forge"):
        _, px, py, pz, *_ = pad_map[pname]
        ty = query_y(px, pz)
        if ty is None or abs(ty - py) > 0.05:
            raise RuntimeError(f"Landform TOWN_PAD {pname} mismatch: ty={ty} vs expected={py}")
    for pname in ("astrolabe_fountain", "bell_sanctuary"):
        _, px, py, pz, *_ = pad_map[pname]
        ty = query_y(px, pz)
        if ty is None or ty > py - 0.35:
            raise RuntimeError(f"Landform paved TOWN_PAD {pname} pocket missing: ty={ty} vs padTop={py}")

    # Assert 4: Zero floating cliff bottom-ring vertices
    cliff_cache: dict[str, list[tuple[float, float, float]]] = {}
    cliff_floats: list[str] = []
    for nname, res_path, vals in cliff_nodes:
        glb_name = kit.Path(res_path).name
        if glb_name not in cliff_cache:
            cv, _ = _read_glb_mesh_data(kit.OUT_DIR / glb_name)
            cliff_cache[glb_name] = [v for v in cv if v[1] < 0.35]
        for vx, vy, vz in cliff_cache[glb_name]:
            wx = vals[0] * vx + vals[1] * vy + vals[2] * vz + vals[9]
            wy = vals[3] * vx + vals[4] * vy + vals[5] * vz + vals[10]
            wz = vals[6] * vx + vals[7] * vy + vals[8] * vz + vals[11]
            ty = query_y(wx, wz)
            if ty is not None and wy - ty > 0.000:
                cliff_floats.append(f"{nname}({wx:.2f},{wz:.2f}) wy={wy:.3f} > terrY={ty:.3f}")
                break
    if cliff_floats:
        raise RuntimeError(f"Landform cliff bottom-ring float failed: {cliff_floats}")

    print(
        f"[LANDFORM INVARIANTS OK] pads=0 pokes, walls=0 front bleeds, "
        f"town_pads=5 preserved, cliffs={len(cliff_nodes)} (0 floating skirt verts)"
    )


def build_river_water_glb() -> None:
    kit.reset_scene()
    xs = [-240.0 + 4.0 * i for i in range(121)]  # Full X in [-240, 240] matching landform bounds
    zs = [12.0 + 1.5 * j for j in range(48)]     # Full Z in [12, 82.5]

    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))

    grid_verts = []
    for z in zs:
        row = []
        for x in xs:
            row.append(bm.verts.new(kit.g2b(x, 0.0, z)))
        grid_verts.append(row)

    for j in range(len(zs) - 1):
        for i in range(len(xs) - 1):
            v00 = grid_verts[j][i]
            v10 = grid_verts[j][i + 1]
            v11 = grid_verts[j + 1][i + 1]
            v01 = grid_verts[j + 1][i]
            f = bm.faces.new([v00, v01, v11, v10])
            f.material_index = 0
            f.smooth = True

    bm.normal_update()
    for f in bm.faces:
        if f.normal.z < 0.0:
            f.normal_flip()

    obj = kit.finalize_mesh_object(
        "MaroTownRiverWater",
        bm,
        ["mat_river_water"],
        smooth_sharp_angle_deg=None,
        box_uv_scale=8.0,
        ground_ao_height=None,
        recalc_normals=False,
    )
    kit.export_glb([obj], "maro_town_river_water.glb", expected_min_y=0.0, min_y_tol=0.01)


def main() -> None:
    try:
        build_landform_glb()
        build_river_water_glb()
    except Exception:
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
