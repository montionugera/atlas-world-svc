import copy
import math
import random
import re
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import geom_oracle
import town_v3

DEFAULT_SEED = 20261201
PLANS_PER_CLASS = 40
MIN_TOTAL_PLANS = 300
MIN_GENERATED_PER_CLASS = 25
MIN_BAKED_PER_CLASS = 12
MAX_REFUSED_FRACTION = 0.50
MAX_SPAN_M = 20.0
CODE_RE = re.compile(r"^[a-z][a-z0-9_]*$")


def _ccw(pts):
    return list(pts) if geom_oracle.signed_area(pts) >= 0.0 else list(reversed(pts))


def _court(cid, corners, edges=None, level="town"):
    poly = [[round(float(x), 6), round(float(z), 6)] for x, z in _ccw(corners)]
    return {
        "id": cid,
        "level": level,
        "polygon": poly,
        "edges": list(edges) if edges is not None else ["wall"] * len(poly),
    }


def _plan(courts, spawn_pt, levels=None, nodes=None, roads=None, parapets=None, spawn_level="town"):
    lvl = levels or {"town": 5.2}
    nds = list(nodes) if nodes is not None else [
        {"id": "n_spawn", "x": round(float(spawn_pt[0]), 4), "z": round(float(spawn_pt[1]), 4), "level": spawn_level, "kind": "junction"}
    ]
    return {
        "scene": "synthetic",
        "base_y": -3.0,
        "scale_contract": {
            "min_walkway_clear_m": 3.5,
            "max_step_up_m": 0.32,
            "door_apron_max_m": 1.5,
            "player_reference_height_m": 0.94,
            "height_ratios": {
                "railing": 0.62,
                "sit_rim": 0.36,
                "bed_kerb": 0.1,
                "above_head_wall": 2.55,
                "door": 1.6,
                "door_width": 0.95,
            },
        },
        "parapets": parapets or {"default": "railing", "by_kind": {}, "by_piece": {}, "by_edge": {}},
        "levels": lvl,
        "nodes": nds,
        "spawn": {"node": nds[0]["id"], "yaw_deg": 0.0},
        "route": [nds[0]["id"]],
        "roads": list(roads) if roads is not None else [],
        "courts": list(courts),
        "masses": [],
        "gates": [],
        "city_walls": [],
        "water": [],
        "planting": {"beds": [], "pits": [], "trees": []},
        "probes": [],
        "ground_walks": [],
    }


def _gen_diagonal_neighbour_overlap(rng, idx):
    variant = idx % 3
    if variant == 0:
        d = rng.uniform(0.55, 1.35)
        w = rng.uniform(4.5, 6.0)
        h = rng.uniform(4.5, 6.0)
        skew = rng.uniform(-0.30, 0.30)
        cA = _court("cA", [(0, 0), (w, 0), (w, h), (0, h)], ["drop_with_recovery", "wall", "wall", "drop_with_recovery"])
        cB = _court("cB", [(-4.8, -4.8), (1.0 + skew, -4.8), (1.0 + skew, -d), (-d, 1.0 - skew), (-4.8, 1.0 - skew)])
        cBr = _court("cBr", [(-4.8, 1.0 - skew), (-1.2, 1.0 - skew), (-1.2, h), (2.0, h), (2.0, h + 3.6), (-4.8, h + 3.6)])
        return _plan([cA, cB, cBr], (w * 0.5, h * 0.5))
    if variant == 1:
        ang = math.radians(rng.uniform(100.0, 174.0))
        bx = -math.cos(math.pi - ang) * 4.5
        bz = -math.sin(math.pi - ang) * 4.5
        cA = _court("cA", [(0, 0), (5.5, 0), (5.5, 5.2), (0, 5.2)], ["drop_with_recovery", "wall", "wall", "wall"])
        cB = _court("cB", [(-5.8, -4.8), (bx, bz), (0, 0), (-5.8, 0)], ["wall", "wall", "drop_with_recovery", "wall"])
        cBr = _court("cBr", [(-5.8, 0), (-2.2, 0), (-2.2, 5.2), (3.5, 5.2), (3.5, 8.8), (-5.8, 8.8)])
        return _plan([cA, cB, cBr], (2.8, 2.6))
    ang = rng.uniform(0.18, 0.72)
    off = rng.uniform(-0.85, 0.55)
    cA = _court("cA", [(0, 0), (5.5, 0), (5.5, 5.2), (0, 5.2)], ["drop_with_recovery", "wall", "wall", "wall"])
    cB = _court("cB", [(-5.0, -4.5), (0.8, -4.5), (0.8 + off, -0.25), (-0.4 - math.tan(ang) * 1.1, 1.3), (-5.0, 1.3)])
    cBr = _court("cBr", [(-5.0, 1.3), (-1.4, 1.3), (-1.4, 5.2), (3.0, 5.2), (3.0, 8.8), (-5.0, 8.8)])
    return _plan([cA, cB, cBr], (2.8, 2.6))


def _gen_deck_notch_or_sever(rng, idx):
    variant = idx % 4
    w = rng.uniform(6.5, 8.0)
    h = rng.uniform(4.2, 5.5)
    cA = _court("cA", [(0, 0), (w, 0), (w, h), (0, h)])
    cBr = _court("cBr", [(w, -4.5), (w + 3.6, -4.5), (w + 3.6, h), (w, h)])
    if variant in (0, 1):
        tx = rng.uniform(1.8, w - 1.8)
        tip_z = rng.uniform(-0.34, -0.06)
        base_z = rng.uniform(-3.0, -2.0)
        cB = _court("cB", [(0, -5.2), (w, -5.2), (w, base_z), (tx, tip_z), (0, base_z)])
        return _plan([cA, cB, cBr], (w * 0.5, h * 0.5))
    if variant == 2:
        sx = rng.uniform(1.8, w - 3.2)
        sw = rng.uniform(1.2, 2.2)
        cB = _court("cB", [(0, -5.2), (w, -5.2), (w, -2.0), (sx + sw, -2.0), (sx + sw, 0.0), (sx, 0.0), (sx, -2.0), (0, -2.0)])
        return _plan([cA, cB, cBr], (w * 0.5, h * 0.5))
    gap = rng.uniform(0.06, 0.35)
    cB = _court("cB", [(w + gap, h + 0.5), (w + gap, -0.05), (w - 0.2, -0.05), (w - 0.2, -3.6), (w + 4.0, -3.6), (w + 4.0, h + 0.5)], ["drop_with_recovery"] * 6)
    cBr2 = _court("cBr", [(0, h), (3.6, h), (3.6, h + 2.2), (w + 0.6, h + 2.2), (w + 0.6, h + 0.5), (w + 4.0, h + 0.5), (w + 4.0, h + 4.2), (0, h + 4.2)])
    return _plan([cA, cB, cBr2], (w * 0.5, h * 0.5))


def _gen_acute_convex_relink(rng, idx):
    variant = idx % 4
    if variant == 0:
        short_dx = rng.uniform(0.16, 0.38)
        niche_y = rng.uniform(0.7, 1.8)
        slope_x = rng.uniform(0.03, short_dx - 0.05)
        pts = [
            (5.5, 5.0),
            (0.0, 5.0),
            (0.0, 0.0),
            (-short_dx, 0.0),
            (-short_dx + slope_x, niche_y),
            (-5.5, niche_y),
            (-5.5, -4.5),
            (5.5, -4.5),
        ]
        return _plan([_court("c3", pts)], (2.5, -2.0))
    if variant == 1:
        tip_x = -rng.uniform(0.18, 0.36)
        tip_y = rng.uniform(0.5, 1.4)
        wing_y = rng.uniform(1.8, 3.0)
        dx_up = rng.uniform(0.03, abs(tip_x) - 0.05)
        pts = [
            (5.5, 5.0),
            (0.0, 5.0),
            (0.0, 0.0),
            (tip_x, -0.03),
            (tip_x + dx_up, tip_y),
            (-2.8, wing_y),
            (-5.5, wing_y),
            (-5.5, -4.5),
            (5.5, -4.5),
        ]
        return _plan([_court("c3", pts)], (2.5, -2.0))
    if variant == 2:
        nose_x = -rng.uniform(3.2, 5.0)
        half_h = rng.uniform(0.06, 0.14)
        indent = rng.uniform(0.06, 0.16)
        pts = [
            (0.0, 0.0),
            (5.5, 0.0),
            (5.5, 2.2),
            (0.0, 2.2),
            (nose_x, 1.1 + half_h),
            (nose_x + indent, 1.1),
            (nose_x, 1.1 - half_h),
        ]
        return _plan([_court("c3", pts)], (2.8, 1.1))
    base_a = [
        (3.515351, 0.557442), (0.334818, 3.622927), (-1.511934, 2.981215), (-1.579631, 2.860041),
        (-2.528152, 3.708927), (-3.530725, -3.0714), (2.065437, -4.347073), (3.902593, -0.232959),
    ]
    base_b = [
        (-10.050126, -1.410303), (-8.388185, -4.385412), (-5.668244, -4.295207), (-2.500223, -2.508046),
    ]
    ang = rng.uniform(-0.3, 0.3)
    sc = rng.uniform(0.94, 1.06)
    ca, sa = math.cos(ang), math.sin(ang)
    p_a = [(sc * (x * ca - y * sa) + rng.uniform(-0.02, 0.02), sc * (x * sa + y * ca) + rng.uniform(-0.02, 0.02)) for x, y in base_a]
    p_b = [(sc * (x * ca - y * sa) + rng.uniform(-0.02, 0.02), sc * (x * sa + y * ca) + rng.uniform(-0.02, 0.02)) for x, y in base_b]
    return _plan([_court("cA", p_a), _court("cB", p_b)], (0.0, 0.0))


def _gen_chained_short_chords(rng, idx):
    variant = idx % 3
    if variant == 0:
        l1 = rng.uniform(0.16, 0.34)
        dx2 = rng.uniform(0.05, 0.16)
        dy2 = rng.uniform(0.03, 0.10)
        far_y = -4.5
        max_far_x = -l1 + dx2 * (-far_y / dy2) * 0.65
        far_x = min(4.8, max(0.8, rng.uniform(0.8, max(1.0, max_far_x))))
        pts = [(5.5, 5.0), (0.0, 5.0), (0.0, 0.0), (-l1, 0.0), (-l1 - dx2, dy2), (far_x, far_y), (5.5, far_y)]
        return _plan([_court("c4", pts)], (2.8, 2.5))
    if variant == 1:
        l1 = rng.uniform(0.18, 0.34)
        dx2 = rng.uniform(0.03, 0.10)
        dy2 = rng.uniform(0.03, 0.08)
        far_y = -5.0
        max_far_x = -l1 + dx2 * (-far_y / dy2) * 0.55
        far_x = min(3.5, max(0.5, rng.uniform(0.5, max(0.8, max_far_x))))
        pts = [(5.5, 5.0), (0.0, 5.0), (0.0, 0.0), (-l1, 0.0), (-l1 - dx2, dy2), (far_x, far_y), (5.5, far_y)]
        return _plan([_court("c4", pts)], (2.8, 0.5))
    l1 = rng.uniform(0.10, 0.28)
    l2 = rng.uniform(0.10, 0.28)
    l3 = rng.uniform(0.10, 0.28)
    pts = [
        (5.5, 4.8),
        (0.0, 4.8),
        (0.0, 0.0),
        (-l1, -0.02),
        (-l1 - l2 * 0.7, l2 * 0.5),
        (-l1 - l2 * 0.7 - l3 * 0.5, l2 * 0.5 + l3 * 0.7),
        (-5.2, 2.8),
        (-5.2, -4.5),
        (5.5, -4.5),
    ]
    return _plan([_court("c4", pts)], (2.5, -1.5))


def _gen_narrow_exterior_bay(rng, idx):
    variant = idx % 8
    if variant == 7:
        half_w = rng.uniform(0.12, 0.36)
        pts = [
            (-5.0, -4.5), (5.0, -4.5), (5.0, 0.0), (half_w, 0.0),
            (half_w, 1.6), (5.0, 1.6), (5.0, 5.5), (-5.0, 5.5),
            (-5.0, 1.6), (-half_w, 1.6), (-half_w, 0.0), (-5.0, 0.0),
        ]
        return _plan([_court("c6b", pts)], (0.0, -2.2))
    if variant == 1:
        ax = rng.uniform(-2.2, 2.2)
        depth = rng.uniform(0.9, 2.2)
        lx = -rng.uniform(0.16, 0.44)
        rx = rng.uniform(0.16, 0.44)
        lz = rng.uniform(-0.28, 0.28)
        rz = rng.uniform(-0.28, 0.28)
        pts = [(-5.5, 3.8), (-5.5, -4.5), (5.5, -4.5), (5.5, 3.8), (rx, 3.8 + rz), (ax, 3.8 - depth), (lx, 3.8 + lz)]
        return _plan([_court("cV", pts)], (0.0, -2.5))
    if variant in (3, 5):
        off = rng.uniform(0.2, 1.2)
        mouth = rng.uniform(0.25, 0.9)
        x0 = off + 0.5
        rx = x0 + mouth * 0.5
        lx = max(0.12, x0 - mouth * 0.5)
        ax = x0 + rng.uniform(-1.8, 0.8)
        az = -rng.uniform(0.5, 1.8)
        pts = [(-5.5, 5.5), (-5.5, -5.5), (5.5, -5.5), (5.5, 0.0), (rx, rng.uniform(-0.25, 0.25)), (ax, az), (lx, rng.uniform(-0.25, 0.25)), (0.0, 0.0), (0.0, 5.5)]
        return _plan([_court("cR2", pts)], (-2.8, -2.8))
    mouth_half = rng.uniform(0.12, 0.38)
    base_half = rng.uniform(max(0.10, mouth_half - 0.12), min(0.39, mouth_half + 0.14))
    depth = rng.uniform(0.8, 2.2)
    pts = [
        (5.5, depth),
        (mouth_half, depth),
        (base_half, 0.0),
        (-base_half, 0.0),
        (-mouth_half, depth),
        (-5.5, depth),
        (-5.5, -4.2),
        (5.5, -4.2),
    ]
    return _plan([_court("c6", pts)], (0.0, -2.0))


def _gen_star_shaped_courts(rng, idx):
    n = rng.randint(6, 10)
    step = 2.0 * math.pi / n
    pts = []
    for k in range(n):
        ang = k * step + rng.uniform(-0.38 * step, 0.38 * step)
        r = rng.uniform(2.6, 6.8) if (k % 2 == 0 or idx % 3 == 0) else rng.uniform(1.8, 5.2)
        pts.append((r * math.cos(ang), r * math.sin(ang)))
    return _plan([_court("cStar", pts)], (0.0, 0.0))


def _gen_near_coincident_seams(rng, idx):
    eps = rng.uniform(0.0012, 0.0095)
    variant = idx % 3
    if variant == 0:
        overlap = rng.uniform(0.6, 2.0)
        cA = _court("cA", [(-5.5, 0.0), (overlap, eps), (overlap, 5.0), (-5.5, 5.0)])
        cB = _court("cB", [(0.0, -5.0), (5.8, -5.0), (5.8, 0.0), (0.0, 0.0)])
        return _plan([cA, cB], (-2.5, 2.5))
    if variant == 1:
        cA = _court("cA", [(-5.5, 0.0), (0.0, 0.0), (0.0, 5.0), (-5.5, 5.0)])
        cB = _court("cB", [(eps, 0.0), (5.5, 0.0), (5.5, 5.0), (eps * 0.5, 5.0)])
        return _plan([cA, cB], (-2.5, 2.5))
    eps2 = rng.uniform(0.0015, 0.009)
    cA = _court("cA", [(-5.5, 0.0), (0.0, 0.0), (0.0, 5.0), (-5.5, 5.0)])
    cB = _court("cB", [(eps, 0.0), (5.5, 0.0), (5.5, 5.0), (eps2, 5.0)])
    cC = _court("cC", [(-2.5, -4.5), (3.5, -4.5), (3.5, -eps), (-2.5, -eps2)])
    return _plan([cA, cB, cC], (-2.5, 2.5))


def _gen_stepped_height_post_corners(rng, idx):
    kinds = ("railing", "sit_rim", "above_head_wall")
    variant = idx % 4
    if variant in (0, 1):
        k0, k1 = rng.sample(kinds, 2)
        skew = rng.uniform(-1.2, 1.2)
        cut = rng.uniform(0.0, 1.8)
        pts = [(0, 0), (5.5, 0), (5.5 + skew, 5.0), (cut, 5.2), (0, 2.8)]
        parapets = {"default": k0, "by_kind": {}, "by_piece": {}, "by_edge": {"cA:0": k1, "cA:2": k1}}
        return _plan([_court("cA", pts)], (2.8, 2.5), parapets=parapets)
    if variant == 2:
        k0, k1 = rng.sample(kinds, 2)
        ang = math.radians(rng.uniform(100.0, 138.0))
        bx = -math.cos(math.pi - ang) * 4.5
        bz = -math.sin(math.pi - ang) * 4.5
        cA = _court("cA", [(0, 0), (5.5, 0), (5.5, 5.0), (0, 5.0)], ["drop_with_recovery", "wall", "wall", "wall"])
        cB = _court("cB", [(-5.8, -4.5), (bx, bz), (0, 0), (-5.8, 0)], ["wall", "wall", "drop_with_recovery", "wall"])
        cBr = _court("cBr", [(-5.8, 0), (-2.2, 0), (-2.2, 5.0), (3.0, 5.0), (3.0, 8.6), (-5.8, 8.6)])
        parapets = {"default": k0, "by_kind": {}, "by_piece": {}, "by_edge": {"cA:3": k1}}
        return _plan([cA, cB, cBr], (2.8, 2.5), parapets=parapets)
    gap = rng.uniform(0.04, 0.20)
    cA = _court("cA", [(0, 0), (5.5, 0), (5.5, 5.2), (0, 5.2)])
    cB = _court("cB", [(-4.2, -gap - 0.09), (1.8, -gap - 0.09), (1.8, -gap), (-0.35, -gap), (-0.35, 1.8), (-4.2, 1.8)], ["drop_with_recovery"] * 6)
    cBr = _court("cBr", [(-4.2, 1.8), (-0.6, 1.8), (-0.6, 5.2), (3.0, 5.2), (3.0, 8.8), (-4.2, 8.8)])
    parapets = {"default": "railing", "by_kind": {}, "by_piece": {}, "by_edge": {"cA:0": "sit_rim"}}
    return _plan([cA, cB, cBr], (2.8, 2.6), parapets=parapets)


def _gen_mixed_height_neighbours(rng, idx):
    variant = idx % 4
    low_y = 5.2
    dh = round(rng.uniform(0.6, 2.6), 2)
    high_y = round(low_y + dh, 2)
    levels = {"low": low_y, "high": high_y}
    if variant in (0, 1):
        stair_len = round(max(4.0, dh * 2.0), 2)
        w = round(rng.uniform(3.8, 4.6), 2)
        cLow = _court("cLow", [(-5.2, -4.0), (0.0, -4.0), (0.0, 4.0), (-5.2, 4.0)], level="low")
        cHigh = _court("cHigh", [(stair_len, -4.0), (stair_len + 4.8, -4.0), (stair_len + 4.8, 4.0), (stair_len, 4.0)], level="high")
        kind = "stair" if variant == 0 else "ramp"
        nodes = [
            {"id": "n_low", "x": 0.0, "z": 0.0, "level": "low", "kind": "stair_end"},
            {"id": "n_high", "x": stair_len, "z": 0.0, "level": "high", "kind": "stair_end"},
        ]
        roads = [{"id": "r_link", "from": "n_low", "to": "n_high", "width": w, "kind": kind, "sides": "wall"}]
        return _plan([cLow, cHigh], (-2.5, 0.0), levels=levels, nodes=nodes, roads=roads, spawn_level="low")
    if variant == 2:
        stair_len = round(max(4.0, dh * 1.8), 2)
        clear = round(rng.uniform(0.95, 1.50), 2)
        cLow = _court("cLow", [(-5.0, -4.0), (0.0, -4.0), (0.0, 4.0), (-5.0, 4.0)], level="low")
        cHigh = _court(
            "cHigh",
            [(clear, 2.5), (stair_len, 2.5), (stair_len, -4.0), (stair_len + 4.4, -4.0), (stair_len + 4.4, 6.2), (clear, 6.2)],
            level="high",
        )
        nodes = [
            {"id": "n_low", "x": 0.0, "z": -0.8, "level": "low", "kind": "stair_end"},
            {"id": "n_high", "x": stair_len, "z": -0.8, "level": "high", "kind": "stair_end"},
        ]
        roads = [{"id": "r_link", "from": "n_low", "to": "n_high", "width": 3.8, "kind": "stair", "sides": "wall"}]
        return _plan([cLow, cHigh], (-2.5, -0.8), levels=levels, nodes=nodes, roads=roads, spawn_level="low")
    gap = rng.uniform(0.08, 0.55)
    cLow = _court("cLow", [(-5.0, -3.8), (0.0, -3.8), (0.0, 3.8), (-5.0, 3.8)], level="low")
    cHigh = _court("cHigh", [(gap, -3.8), (5.5, -3.8), (5.5, 3.8), (gap, 3.8)], level="high")
    return _plan([cLow, cHigh], (-2.5, 0.0), levels=levels, spawn_level="low")


CLASSES = [
    ("diagonal_neighbour_overlap", _gen_diagonal_neighbour_overlap),
    ("deck_notch_or_sever", _gen_deck_notch_or_sever),
    ("acute_convex_relink", _gen_acute_convex_relink),
    ("chained_short_chords", _gen_chained_short_chords),
    ("narrow_exterior_bay", _gen_narrow_exterior_bay),
    ("star_shaped_courts", _gen_star_shaped_courts),
    ("near_coincident_seams", _gen_near_coincident_seams),
    ("stepped_height_post_corners", _gen_stepped_height_post_corners),
    ("mixed_height_neighbours", _gen_mixed_height_neighbours),
]

CLASS_REFUSAL_ALLOWLIST = {
    "diagonal_neighbour_overlap": {"narrow_gap", "wall_joint_unmitred", "wall_step_unposted"},
    "deck_notch_or_sever": {"narrow_gap", "court_too_narrow", "wall_run_uncovered", "wall_joint_unmitred"},
    "acute_convex_relink": {"court_too_narrow", "wall_self_overlap", "wall_run_uncovered", "wall_joint_unmitred"},
    "chained_short_chords": {"court_too_narrow", "wall_self_overlap", "wall_stub"},
    "narrow_exterior_bay": {"court_too_narrow", "wall_self_overlap", "wall_run_uncovered", "wall_joint_unmitred", "wall_clipped_away", "wall_on_deck"},
    "star_shaped_courts": {"court_too_narrow", "wall_self_overlap", "wall_run_uncovered", "wall_joint_unmitred"},
    "near_coincident_seams": {"narrow_gap", "tier_overlap"},
    "stepped_height_post_corners": {"narrow_gap", "court_too_narrow", "wall_step_unposted", "wall_joint_unmitred"},
    "mixed_height_neighbours": {"narrow_gap", "unreachable_piece", "wall_run_uncovered"},
}

CLASS_REQUIRED_REFUSALS = {
    "deck_notch_or_sever": {"narrow_gap"},
    "narrow_exterior_bay": {"court_too_narrow"},
}


def _plan_span(plan):
    xs, zs = [], []
    for c in plan["courts"]:
        for x, z in c["polygon"]:
            xs.append(x)
            zs.append(z)
    for n in plan["nodes"]:
        xs.append(n["x"])
        zs.append(n["z"])
    return (max(xs) - min(xs), max(zs) - min(zs))


def _parse_refusal(exc):
    msg = str(exc)
    if not (msg.startswith("plan refused:\n") or msg.startswith("bake refused:\n")):
        return None
    codes = []
    for line in msg.splitlines()[1:]:
        s = line.strip()
        if ":" not in s:
            return None
        code = s.split(":", 1)[0].strip()
        if not CODE_RE.match(code):
            return None
        codes.append(code)
    return codes if codes else None


def _baked_to_oracle_derived(pcs1, baked):
    walls, posts = [], []
    for s in baked["solids"]:
        if s["kind"] not in ("wall", "post"):
            continue
        fp = [(q[0], q[2]) for q in s["top"]]
        ys = list(s.get("bottom") or [s["bottom_y"]] * len(fp))
        seen = [q[1] for q in s["top"]]
        rec = {"id": s["id"], "edge": s["edge"], "footprint": fp, "ys": ys, "seen": seen}
        if s["kind"] == "post":
            posts.append(rec)
        else:
            walls.append(rec)
    boundary = [
        {
            "piece": b["piece"],
            "edge": b["edge"],
            "type": b["type"],
            "backed_by": b["backed_by"],
            "a": (b["a"][0], b["a"][2]),
            "b": (b["b"][0], b["b"][2]),
            "ya": b["a"][1],
            "yb": b["b"][1],
        }
        for b in baked["boundary"]
    ]
    return {"pieces": pcs1, "walls": walls, "posts": posts, "boundary": boundary}


def _check_all_invariants(pcs1, baked, raw_strips):
    derived = _baked_to_oracle_derived(pcs1, baked)
    failures = geom_oracle.check_baked_invariants(derived)
    pcs2 = town_v3.weld_corners(copy.deepcopy(pcs1))
    drift = geom_oracle.max_weld_drift(pcs1, pcs2)
    if drift > geom_oracle.WELD_IDEMPOTENCE_TOL_M:
        failures.append(f"weld_drift={drift:.12f}m > {geom_oracle.WELD_IDEMPOTENCE_TOL_M}m")
    mitre_cap = geom_oracle.WALL_MITRE_LIMIT * geom_oracle.WALL_THICK_M + geom_oracle.MITRE_SLACK_M
    for chords_snap, raw_fps in raw_strips:
        dev = geom_oracle.max_strip_deviation(chords_snap, raw_fps)
        if dev > mitre_cap:
            failures.append(f"strip_deviation={dev:.6f}m > {mitre_cap:.6f}m")
    return failures


def run_harness(seed=DEFAULT_SEED, per_class=PLANS_PER_CLASS):
    t0 = time.perf_counter()
    rng = random.Random(seed)
    class_stats = {}
    refusal_counts = Counter()
    bake_refusal_counts = Counter()
    exceptions = []
    invariant_breaks = []
    span_breaks = []
    refusal_policy_failures = []

    orig_offset_strip = town_v3._offset_strip
    orig_pieces_of = town_v3.pieces_of
    raw_strips = []
    last_pieces = [None]

    def _spy_offset_strip(chords, closed, *args, **kwargs):
        snap = [{"a": c["a"], "b": c["b"]} for c in chords]
        res = orig_offset_strip(chords, closed, *args, **kwargs)
        raw_strips.append((snap, res))
        return res

    def _spy_pieces_of(plan, errors=None):
        res = orig_pieces_of(plan, errors=errors)
        last_pieces[0] = res
        return res

    town_v3._offset_strip = _spy_offset_strip
    town_v3.pieces_of = _spy_pieces_of
    try:
        for cls_name, gen_fn in CLASSES:
            gen_count = 0
            baked_count = 0
            refused_count = 0
            seen_codes = set()
            for idx in range(per_class):
                plan = gen_fn(rng, idx)
                gen_count += 1
                sx, sz = _plan_span(plan)
                if sx > MAX_SPAN_M + 1e-6 or sz > MAX_SPAN_M + 1e-6:
                    span_breaks.append((cls_name, idx, sx, sz))
                raw_strips.clear()
                last_pieces[0] = None
                try:
                    baked = town_v3.bake(plan)
                except ValueError as exc:
                    codes = _parse_refusal(exc)
                    if codes is None:
                        exceptions.append((cls_name, idx, repr(exc)))
                        continue
                    refused_count += 1
                    is_bake = str(exc).startswith("bake refused:\n")
                    allowed = CLASS_REFUSAL_ALLOWLIST.get(cls_name, set())
                    for code in set(codes):
                        seen_codes.add(code)
                        refusal_counts[code] += 1
                        if is_bake:
                            bake_refusal_counts[code] += 1
                        if code not in allowed:
                            refusal_policy_failures.append((cls_name, idx, f"unexpected refusal code {code!r}"))
                    continue
                except Exception as exc:
                    exceptions.append((cls_name, idx, f"{type(exc).__name__}: {exc}"))
                    continue
                baked_count += 1
                inv = _check_all_invariants(last_pieces[0], baked, list(raw_strips))
                if inv:
                    invariant_breaks.append((cls_name, idx, inv))
            for req_code in sorted(CLASS_REQUIRED_REFUSALS.get(cls_name, set())):
                if req_code not in seen_codes:
                    refusal_policy_failures.append((cls_name, -1, f"missing required refusal code {req_code!r}"))
            class_stats[cls_name] = {"generated": gen_count, "baked": baked_count, "refused": refused_count}
    finally:
        town_v3._offset_strip = orig_offset_strip
        town_v3.pieces_of = orig_pieces_of

    elapsed = time.perf_counter() - t0
    quota_failures = []
    total_gen = sum(s["generated"] for s in class_stats.values())
    total_baked = sum(s["baked"] for s in class_stats.values())
    total_refused = sum(s["refused"] for s in class_stats.values())
    if total_gen < MIN_TOTAL_PLANS:
        quota_failures.append(f"total generated {total_gen} < {MIN_TOTAL_PLANS}")
    for cls_name, st in class_stats.items():
        if st["generated"] < MIN_GENERATED_PER_CLASS:
            quota_failures.append(f"{cls_name}: generated {st['generated']} < {MIN_GENERATED_PER_CLASS}")
        if st["baked"] < MIN_BAKED_PER_CLASS:
            quota_failures.append(f"{cls_name}: baked {st['baked']} < {MIN_BAKED_PER_CLASS}")
        ref_frac = st["refused"] / st["generated"] if st["generated"] else 0.0
        if ref_frac > MAX_REFUSED_FRACTION + 1e-9:
            refusal_policy_failures.append((cls_name, -1, f"refused fraction {ref_frac:.2%} > {MAX_REFUSED_FRACTION:.0%}"))

    return {
        "seed": seed,
        "elapsed_s": elapsed,
        "total_generated": total_gen,
        "total_baked": total_baked,
        "total_refused": total_refused,
        "class_stats": class_stats,
        "refusal_counts": dict(refusal_counts),
        "bake_refusal_counts": dict(bake_refusal_counts),
        "exceptions": exceptions,
        "invariant_breaks": invariant_breaks,
        "span_breaks": span_breaks,
        "quota_failures": quota_failures,
        "refusal_policy_failures": refusal_policy_failures,
    }


def main():
    res = run_harness()
    print(
        f"wall_property_harness seed={res['seed']} total={res['total_generated']} "
        f"baked={res['total_baked']} refused={res['total_refused']} elapsed={res['elapsed_s']:.2f}s"
    )
    print("per_class:")
    for cls_name, st in res["class_stats"].items():
        print(f"  {cls_name}: generated={st['generated']} baked={st['baked']} refused={st['refused']}")
    print("per_refusal_code:")
    for code, cnt in sorted(res["refusal_counts"].items(), key=lambda kv: (-kv[1], kv[0])):
        extra = f" (bake={res['bake_refusal_counts'][code]})" if code in res["bake_refusal_counts"] else ""
        print(f"  {code}: {cnt}{extra}")
    ok = True
    for label, items in (
        ("quota_failures", res["quota_failures"]),
        ("refusal_policy_failures", res["refusal_policy_failures"]),
        ("span_breaks", res["span_breaks"]),
        ("exceptions", res["exceptions"]),
        ("invariant_breaks", res["invariant_breaks"]),
    ):
        if items:
            ok = False
            print(f"FAIL {label} ({len(items)}):")
            for item in items[:20]:
                print(f"  {item}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
