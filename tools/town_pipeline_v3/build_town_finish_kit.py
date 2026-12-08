#!/usr/bin/env python3
"""Deterministic builder and geometric verifier for maro_bell_v3_town_finish_kit.json."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
TOWNS_DIR = ROOT / "game-client/assets/data/towns"
SLICE_KIT_PATH = TOWNS_DIR / "maro_bell_v3_finish_kit.json"
TOWN_PLAN_PATH = TOWNS_DIR / "maro_bell_v3_town.json"
TOWN_BAKED_PATH = TOWNS_DIR / "maro_bell_v3_town.baked.json"
OUT_KIT_PATH = TOWNS_DIR / "maro_bell_v3_town_finish_kit.json"

PLAZA_PLAN_IDS = [
    "central_compass_plaza_w",
    "central_compass_plaza_e",
    "terrace_landing_nw",
    "west_bank_landing",
    "market_court",
    "se_cliff_overlook",
    "ring_bend_sw",
    "ring_bend_s",
    "craft_yard",
    "ring_landing_w",
    "craft_court",
    "sanctuary_court",
    "ring_bend_n",
    "ring_landing_e",
    "residence_court",
    "ring_bend_ne",
    "south_bridge_forecourt",
    "forecourt_approach",
    "dock_south_harbor",
    "plaza_stair_approach",
    "royal_plaza_approach",
    "stair_ring_w_approach",
    "stair_ring_e_approach",
]

BRIDGE_PLAN_IDS = ["bridge_south_main", "bridge_west_river"]
SHORE_RAMP_PLAN_IDS = ["shore_ramp_west"]

FENCE_CONTEXTS = {
    "yard": [
        "craft_yard",
        "craft_court",
        "residence_court",
        "residence_lane",
        "market_court",
        "market_lane",
        "se_cliff_overlook",
        "terrace_landing_nw",
    ],
    "waterfront": [
        "bridge_south_main",
        "bridge_west_river",
        "south_bridge_forecourt",
        "river_wade_north",
        "river_wade_west",
        "shore_ramp_west",
        "dock_south_harbor",
        "south_dock_lane",
        "stair_dock_south",
        "west_bank_landing",
    ],
    "plaza": [
        "central_compass_plaza_w",
        "central_compass_plaza_e",
    ],
}

HOUSE_CATALOG = [
    {"id": "house_1f_a", "scene": "res://assets/models/env/maro-bell-v3/hero/hero_house_cottage_1f.glb", "size": [6.8, 7.6, 5.6]},
    {"id": "house_1f_b", "scene": "res://assets/models/env/maro-bell-v3/hero/hero_house_cottage_1f.glb", "size": [6.8, 7.6, 5.6]},
    {"id": "house_2f_a", "scene": "res://assets/models/env/maro-bell-v3/hero/hero_house_market_2f.glb", "size": [7.6, 11.2, 6.2]},
    {"id": "house_2f_b", "scene": "res://assets/models/env/maro-bell-v3/hero/hero_house_res_2f_terra.glb", "size": [7.6, 11.2, 6.2]},
    {"id": "house_2f_c", "scene": "res://assets/models/env/maro-bell-v3/hero/hero_house_res_2f_slate.glb", "size": [7.6, 11.2, 6.2]},
    {"id": "guild_hall_hero", "scene": "res://assets/models/env/maro-bell-v3/hero/hero_house_guild_2f.glb", "size": [12.2, 14.5, 13.2]},
    {"id": "sanctuary_cathedral", "scene": "res://assets/models/env/maro-bell-v3/hero/hero_maro_bell_sanctuary.glb", "size": [15.6, 26.0, 15.0]},
]

HERO_ASSETS = {
    "cliff_faceted": "res://assets/models/env/maro-bell-v3/hero/hero_cliff_rock_faceted.glb",
    "tree_broadleaf": "res://assets/models/env/maro-bell-v3/hero/hero_tree_broadleaf.glb",
}

GATE_KIT = {
    "tower": "res://assets/models/env/maro-bell-v3/hero/hero_bastion_tower.glb",
    "tower_size": [6.8, 13.5, 6.8],
    "curtain_wall": "res://assets/models/env/maro-bell-v3/hero/hero_curtain_wall.glb",
    "curtain_wall_len": 10.0,
    "curtain_wall_size": [10.0, 7.5, 2.4],
    "arch_bridge": "res://assets/models/env/maro-bell-v3/kit/maro_v3_gate_arch_bridge.glb",
}

# Plate 1 canonical roof rhythm: ~70% terracotta (1F + Guild + house_2f_b) vs ~30% slate-blue (Sanctuary + shops + res_2f_slate).
# Bakery awnings (house_2f_a) appear ONLY on market_district and harbor-promenade shop lots.
MARKET_SHOP_2F_LOTS = frozenset({
    "Lot_Market_Bakery_In1",
    "Lot_Market_Apoth_Out2",
    "Lot_Market_Cloth_Mid1",
    "Lot_Market_Grocer_Mid2",
    "Lot_Market_Tailor_Mid3",
    "Lot_Park_Teahouse_In1",
    "Lot_Park_Manor_Mid3",
    "Lot_Park_Blossom_Out3",
})

RES_SLATE_2F_LOTS = frozenset({
    "Lot_Citadel_Cloister_E1",
    "Lot_Citadel_EastChapel",
    "Lot_Citadel_WestChapel",
    "Lot_Guild_Armory_In2",
    "Lot_Guild_Gate_MidE",
    "Lot_Craft_Alchemy_In3",
    "Lot_Res_Gable_Out3",
})

TERRACOTTA_ARCHETYPES = frozenset({"house_1f_a", "house_1f_b", "house_2f_b", "guild_hall_hero"})
# 21-cycle => 8 Emerald (~38%), 7 ApricotGolden (~33%), 6 Blossom (~29%)
INNER_TREE_PALETTE_CYCLE = (
    "Emerald", "ApricotGolden", "Blossom", "Emerald", "ApricotGolden",
    "Emerald", "Blossom", "ApricotGolden", "Emerald", "Blossom",
    "Emerald", "ApricotGolden", "Emerald", "Emerald", "ApricotGolden",
    "Blossom", "Emerald", "Blossom", "ApricotGolden", "ApricotGolden",
    "Blossom",
)

DISTRICT_PALETTES = {
    "sanctuary_citadel": {"plaster": [1.04, 1.02, 0.98, 1.0], "roof": [0.96, 0.93, 0.95, 1.0]},
    "adventurers_guild": {"plaster": [1.00, 0.97, 0.92, 1.0], "roof": [1.01, 0.95, 0.90, 1.0]},
    "market_district": {"plaster": [1.04, 0.98, 0.89, 1.0], "roof": [1.03, 0.94, 0.87, 1.0]},
    "garden_park": {"plaster": [1.03, 0.98, 0.95, 1.0], "roof": [0.98, 0.93, 0.90, 1.0]},
    "crafting_quarter": {"plaster": [0.96, 0.92, 0.86, 1.0], "roof": [0.96, 0.90, 0.85, 1.0]},
    "hillside_residences": {"plaster": [1.02, 0.99, 0.93, 1.0], "roof": [1.00, 0.95, 0.90, 1.0]},
}

FORBIDDEN_PROP_WALKS = {
    "bridge_south_main",
    "bridge_west_river",
    "royal_plaza_approach",
    "stair_sanctuary_royal_1",
    "avenue_royal_sanctuary",
    "stair_sanctuary_royal_2",
}
STALL_FORBIDDEN_WALKS = FORBIDDEN_PROP_WALKS | {"west_bank_landing"}

PROP_HALF_DIMS = {
    "market_stall": (1.80, 0.925),
    "market_stall_blue": (1.80, 0.925),
    "bench": (0.90, 0.31),
    "lantern": 0.24,
    "hydrangea_planter": (0.85, 0.53),
    "banner": 0.35,
}
BLOCKING_KINDS = {"market_stall", "market_stall_blue", "bench", "lantern"}


def _poly_xz(pts: list[Any]) -> list[tuple[float, float]]:
    return [(float(p[0]), float(p[-1])) for p in pts]


def _pt_in_poly(x: float, z: float, poly: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(poly)
    if n < 3:
        return False
    j = n - 1
    for i in range(n):
        xi, zi = poly[i]
        xj, zj = poly[j]
        if ((zi > z) != (zj > z)) and (x < (xj - xi) * (z - zi) / (zj - zi) + xi):
            inside = not inside
        j = i
    return inside


def _seg_pt_dist(px: float, pz: float, ax: float, az: float, bx: float, bz: float) -> float:
    vx, vz = bx - ax, bz - az
    l2 = vx * vx + vz * vz
    if l2 < 1e-12:
        return math.hypot(px - ax, pz - az)
    t = max(0.0, min(1.0, ((px - ax) * vx + (pz - az) * vz) / l2))
    return math.hypot(px - (ax + t * vx), pz - (az + t * vz))


def _seg_seg_dist(ax: float, az: float, bx: float, bz: float, cx: float, cz: float, dx: float, dz: float) -> float:
    if _segs_intersect(ax, az, bx, bz, cx, cz, dx, dz):
        return 0.0
    return min(
        _seg_pt_dist(ax, az, cx, cz, dx, dz),
        _seg_pt_dist(bx, bz, cx, cz, dx, dz),
        _seg_pt_dist(cx, cz, ax, az, bx, bz),
        _seg_pt_dist(dx, dz, ax, az, bx, bz),
    )


def _segs_intersect(ax: float, az: float, bx: float, bz: float, cx: float, cz: float, dx: float, dz: float) -> bool:
    def ccw(p1x: float, p1z: float, p2x: float, p2z: float, p3x: float, p3z: float) -> float:
        return (p3z - p1z) * (p2x - p1x) - (p2z - p1z) * (p3x - p1x)

    d1 = ccw(cx, cz, dx, dz, ax, az)
    d2 = ccw(cx, cz, dx, dz, bx, bz)
    d3 = ccw(ax, az, bx, bz, cx, cz)
    d4 = ccw(ax, az, bx, bz, dx, dz)
    if ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0)):
        return True
    if d1 == 0 and _on_seg(cx, cz, ax, az, dx, dz):
        return True
    if d2 == 0 and _on_seg(cx, cz, bx, bz, dx, dz):
        return True
    if d3 == 0 and _on_seg(ax, az, cx, cz, bx, bz):
        return True
    if d4 == 0 and _on_seg(ax, az, dx, dz, bx, bz):
        return True
    return False


def _on_seg(px: float, pz: float, qx: float, qz: float, rx: float, rz: float) -> bool:
    return min(px, rx) - 1e-9 <= qx <= max(px, rx) + 1e-9 and min(pz, rz) - 1e-9 <= qz <= max(pz, rz) + 1e-9


def _obb_corners(cx: float, cz: float, yaw_deg: float, hx: float, hz: float) -> list[tuple[float, float]]:
    r = math.radians(yaw_deg)
    ux, uz = math.cos(r), -math.sin(r)
    vx, vz = math.sin(r), math.cos(r)
    return [
        (cx - ux * hx - vx * hz, cz - uz * hx - vz * hz),
        (cx + ux * hx - vx * hz, cz + uz * hx - vz * hz),
        (cx + ux * hx + vx * hz, cz + uz * hx + vz * hz),
        (cx - ux * hx + vx * hz, cz - uz * hx + vz * hz),
    ]


def _poly_poly_dist(pa: list[tuple[float, float]], pb: list[tuple[float, float]]) -> float:
    for x, z in pa:
        if _pt_in_poly(x, z, pb):
            return 0.0
    for x, z in pb:
        if _pt_in_poly(x, z, pa):
            return 0.0
    best = 1e9
    na, nb = len(pa), len(pb)
    for i in range(na):
        ax, az = pa[i]
        bx, bz = pa[(i + 1) % na]
        for j in range(nb):
            cx, cz = pb[j]
            dx, dz = pb[(j + 1) % nb]
            d = _seg_seg_dist(ax, az, bx, bz, cx, cz, dx, dz)
            if d < best:
                best = d
                if best == 0.0:
                    return 0.0
    return best


def _poly_seg_dist(poly: list[tuple[float, float]], ax: float, az: float, bx: float, bz: float) -> float:
    if _pt_in_poly(ax, az, poly) or _pt_in_poly(bx, bz, poly):
        return 0.0
    best = 1e9
    n = len(poly)
    for i in range(n):
        px, pz = poly[i]
        qx, qz = poly[(i + 1) % n]
        d = _seg_seg_dist(px, pz, qx, qz, ax, az, bx, bz)
        if d < best:
            best = d
            if best == 0.0:
                return 0.0
    return best


def _poly_pt_dist(poly: list[tuple[float, float]], px: float, pz: float) -> float:
    if _pt_in_poly(px, pz, poly):
        return 0.0
    best = 1e9
    n = len(poly)
    for i in range(n):
        ax, az = poly[i]
        bx, bz = poly[(i + 1) % n]
        d = _seg_pt_dist(px, pz, ax, az, bx, bz)
        if d < best:
            best = d
    return best


def _circle_poly_approx(cx: float, cz: float, r: float, n: int = 12) -> list[tuple[float, float]]:
    return [(cx + r * math.cos(2.0 * math.pi * i / n), cz + r * math.sin(2.0 * math.pi * i / n)) for i in range(n)]


def _prop_footprint(prop: dict[str, Any]) -> tuple[str, Any]:
    kind = prop["kind"]
    px, _, pz = prop["pos"]
    dim = PROP_HALF_DIMS[kind]
    if isinstance(dim, float):
        return ("circle", (px, pz, dim))
    hx, hz = dim
    sc = float(prop.get("scale", 1.0))
    if sc > 1.0 and kind in ("hydrangea_planter",):
        hx, hz = hx * sc, hz * sc
    return ("obb", _obb_corners(px, pz, float(prop["yaw_deg"]), hx, hz))


def _dist_to_seg(fp: tuple[str, Any], ax: float, az: float, bx: float, bz: float) -> float:
    mode, data = fp
    if mode == "circle":
        cx, cz, r = data
        return max(0.0, _seg_pt_dist(cx, cz, ax, az, bx, bz) - r)
    return _poly_seg_dist(data, ax, az, bx, bz)


def _dist_to_pt(fp: tuple[str, Any], px: float, pz: float) -> float:
    mode, data = fp
    if mode == "circle":
        cx, cz, r = data
        return max(0.0, math.hypot(cx - px, cz - pz) - r)
    return _poly_pt_dist(data, px, pz)


def _dist_to_poly(fp: tuple[str, Any], poly: list[tuple[float, float]]) -> float:
    mode, data = fp
    if mode == "circle":
        cx, cz, r = data
        return max(0.0, _poly_pt_dist(poly, cx, cz) - r)
    return _poly_poly_dist(data, poly)


def _dist_between_props(fp_a: tuple[str, Any], fp_b: tuple[str, Any]) -> float:
    ma, da = fp_a
    mb, db = fp_b
    if ma == "circle" and mb == "circle":
        return max(0.0, math.hypot(da[0] - db[0], da[1] - db[1]) - da[2] - db[2])
    if ma == "circle":
        return max(0.0, _poly_pt_dist(db, da[0], da[1]) - da[2])
    if mb == "circle":
        return max(0.0, _poly_pt_dist(da, db[0], db[1]) - db[2])
    return _poly_poly_dist(da, db)


def _inside_walk(fp: tuple[str, Any], walk_poly: list[tuple[float, float]]) -> bool:
    mode, data = fp
    if mode == "circle":
        cx, cz, r = data
        pts = [(cx, cz)] + _circle_poly_approx(cx, cz, r, 10)
        return all(_pt_in_poly(x, z, walk_poly) for x, z in pts)
    pts = list(data)
    for i in range(4):
        a, b = data[i], data[(i + 1) % 4]
        pts.append(((a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5))
    pts.append((sum(p[0] for p in data) / 4.0, sum(p[1] for p in data) / 4.0))
    return all(_pt_in_poly(x, z, walk_poly) for x, z in pts)


def _build_house_overrides(town: dict[str, Any], baked: dict[str, Any]) -> dict[str, dict[str, str]]:
    masses_by_id = {m["id"]: m for m in town["masses"]}
    solids_by_plan = {s["plan_id"]: s for s in baked["solids"] if s["kind"] == "mass"}
    doors_by_plan = {d["plan_id"]: d for d in baked["decor"] if d.get("kind") == "door"}

    overrides: dict[str, dict[str, str]] = {}
    for pid in sorted(doors_by_plan):
        district = str(masses_by_id[pid]["district"])
        if pid == "Lot_Guild_Hall_Hero":
            arch = "guild_hall_hero"
        elif pid == "Lot_Sanctuary_Cathedral":
            arch = "sanctuary_cathedral"
        else:
            top = solids_by_plan[pid]["top"]
            dtop = doors_by_plan[pid]["top"]
            dcx = sum(p[0] for p in dtop) / len(dtop)
            dcz = sum(p[2] for p in dtop) / len(dtop)
            best_i = min(
                range(len(top)),
                key=lambda i: math.hypot(
                    (top[i][0] + top[(i + 1) % len(top)][0]) * 0.5 - dcx,
                    (top[i][2] + top[(i + 1) % len(top)][2]) * 0.5 - dcz,
                ),
            )
            ea, eb = top[best_i], top[(best_i + 1) % len(top)]
            w = math.hypot(ea[0] - eb[0], ea[2] - eb[2])
            h = max(float(top[0][1]) - float(doors_by_plan[pid].get("bottom_y", 5.2)), 4.0)
            if h < 9.2:
                arch = "house_1f_b" if w >= 6.8 else "house_1f_a"
            elif pid in MARKET_SHOP_2F_LOTS:
                arch = "house_2f_a"
            elif pid in RES_SLATE_2F_LOTS:
                arch = "house_2f_c"
            else:
                arch = "house_2f_b"
        overrides[pid] = {"archetype": arch, "district": district}
    return overrides


def _poly_bbox(poly: list[tuple[float, float]]) -> tuple[float, float, float, float]:
    xs = [p[0] for p in poly]
    zs = [p[1] for p in poly]
    return (min(xs), min(zs), max(xs), max(zs))


def _bbox_pt_dist(box: tuple[float, float, float, float], x: float, z: float) -> float:
    dx = max(box[0] - x, 0.0, x - box[2])
    dz = max(box[1] - z, 0.0, z - box[3])
    return math.hypot(dx, dz)


class SpatialOracle:
    def __init__(self, baked: dict[str, Any]) -> None:
        self.baked = baked
        self.ground = baked["ground"]
        self.walks: dict[str, dict[str, Any]] = {}
        self.forbidden_walk_polys: list[tuple[float, list[tuple[float, float]], str]] = []
        for s in baked["solids"]:
            if s["kind"] == "walk":
                poly = _poly_xz(s["top"])
                self.walks[s["plan_id"]] = {"y": float(s["top"][0][1]), "poly": poly, "bbox": _poly_bbox(poly)}
            if s["kind"] in ("walk", "stair") and s["plan_id"] in STALL_FORBIDDEN_WALKS:
                self.forbidden_walk_polys.append((float(s["top"][0][1]), _poly_xz(s["top"]), s["plan_id"]))
        self.walk_like_polys = [_poly_xz(s["top"]) for s in baked["solids"] if s["kind"] in ("walk", "stair", "water_floor")]
        self.obstacles = [_poly_xz(s["top"]) for s in baked["solids"] if s["kind"] in ("mass", "wall", "post", "retaining", "bed", "tree")]
        self.obstacle_boxes = [(_poly_bbox(p), p) for p in self.obstacles]
        self.mass_polys = [_poly_xz(s["top"]) for s in baked["solids"] if s["kind"] == "mass"]
        self.water_polys = [_poly_xz(w["polygon"]) for w in baked["water"]]
        self.lane_segs: list[tuple[float, float, float, float, tuple[float, float, float, float]]] = []
        lanes_by_prefix: dict[str, list[dict[str, Any]]] = {}
        for ln in baked["tests"]["lanes"]:
            pts = ln["pts"]
            for a, b in zip(pts, pts[1:]):
                ax, az, bx, bz = float(a[0]), float(a[2]), float(b[0]), float(b[2])
                self.lane_segs.append((ax, az, bx, bz, (min(ax, bx), min(az, bz), max(ax, bx), max(az, bz))))
            pref = ln["id"].split("@")[0]
            lanes_by_prefix.setdefault(pref, []).append(ln)
        self.road_corridors: list[tuple[float, float, float, float, float, float, tuple[float, float, float, float]]] = []
        for pref, lns in lanes_by_prefix.items():
            if len(lns) < 2:
                continue
            center = next((ln for ln in lns if ln["id"].endswith("@+0.00")), None)
            if center is None:
                continue
            offsets = []
            for ln in lns:
                if "@" in ln["id"]:
                    try:
                        offsets.append(abs(float(ln["id"].split("@")[1])))
                    except ValueError:
                        pass
            half_w = max(offsets, default=0.0)
            if half_w <= 0.0:
                continue
            pts = center["pts"]
            cy = float(pts[0][1])
            for a, b in zip(pts, pts[1:]):
                ax, az, bx, bz = float(a[0]), float(a[2]), float(b[0]), float(b[2])
                self.road_corridors.append((ax, az, bx, bz, cy, half_w, (min(ax, bx), min(az, bz), max(ax, bx), max(az, bz))))
        self.exit_segs: list[tuple[float, float, float, float, tuple[float, float, float, float]]] = []
        for ex in baked["tests"]["exits"]:
            f = ex["from"]
            m = ex["edge_mid"]
            ax, az, bx, bz = float(f[0]), float(f[2]), float(m[0]), float(m[1])
            self.exit_segs.append((ax, az, bx, bz, (min(ax, bx), min(az, bz), max(ax, bx), max(az, bz))))
        self.landings = [(float(ld["pos"][0]), float(ld["pos"][2])) for ld in baked["tests"]["landings"]]
        self.doors = [
            (sum(p[0] for p in d["top"]) / len(d["top"]), sum(p[2] for p in d["top"]) / len(d["top"]))
            for d in baked["decor"]
            if d.get("kind") == "door"
        ]

    def sample_ground(self, x: float, z: float) -> float | None:
        g = self.ground
        cix = round((x - g["x0"]) / g["cell"])
        ciz = round((z - g["z0"]) / g["cell"])
        if 0 <= cix < g["nx"] and 0 <= ciz < g["nz"]:
            return g["h"][ciz][cix]
        return None

    def prop_clearances(
        self,
        prop: dict[str, Any],
        walk_id: str | None = None,
        placed_fps: list[tuple[str, Any]] | None = None,
        fast_reject: bool = False,
    ) -> tuple[bool, dict[str, float]]:
        px, py_raw, pz = prop["pos"]
        fp = _prop_footprint(prop)
        if walk_id is not None:
            if walk_id in FORBIDDEN_PROP_WALKS or (prop["kind"] in ("market_stall", "market_stall_blue") and walk_id in STALL_FORBIDDEN_WALKS):
                return False, {"forbidden_walk": 0.0}
            w = self.walks[walk_id]
            if not _inside_walk(fp, w["poly"]):
                return False, {"inside_walk": 0.0}
        else:
            py = round(py_raw, 2)
            if not any(abs(w["y"] - py) < 0.05 and _bbox_pt_dist(w["bbox"], px, pz) < 3.0 and _inside_walk(fp, w["poly"]) for w in self.walks.values()):
                return False, {"inside_walk": 0.0}

        for fy, fpoly, fpid in self.forbidden_walk_polys:
            if fpid in FORBIDDEN_PROP_WALKS or prop["kind"] in ("market_stall", "market_stall_blue"):
                if abs(fy - py_raw) < 0.15 and _dist_to_poly(fp, fpoly) < 0.15:
                    return False, {"forbidden_walk": 0.0}

        for ax, az, bx, bz, cy, half_w, box in self.road_corridors:
            if abs(cy - py_raw) > 0.35:
                continue
            if fast_reject and _bbox_pt_dist(box, px, pz) > half_w + 2.4:
                continue
            if _dist_to_seg(fp, ax, az, bx, bz) < half_w + 0.15:
                return False, {"road_corridor": 0.0}

        is_blocking = prop["kind"] in BLOCKING_KINDS
        req_lane = 0.90
        req_exit = 0.90
        req_land = 1.50 if is_blocking else 0.50
        req_door = 1.80 if is_blocking else 1.10
        req_obs = 0.35 if is_blocking else 0.25
        req_prop = 0.40
        pad = 2.4

        d_lane = 99.0
        for ax, az, bx, bz, box in self.lane_segs:
            if fast_reject and _bbox_pt_dist(box, px, pz) > req_lane + pad + 1.0:
                continue
            d = _dist_to_seg(fp, ax, az, bx, bz)
            if d < d_lane:
                d_lane = d
            if fast_reject and d < req_lane:
                return False, {"lane": d}

        d_exit = 99.0
        for ax, az, bx, bz, box in self.exit_segs:
            if fast_reject and _bbox_pt_dist(box, px, pz) > req_exit + pad + 1.0:
                continue
            d = _dist_to_seg(fp, ax, az, bx, bz)
            if d < d_exit:
                d_exit = d
            if fast_reject and d < req_exit:
                return False, {"exit": d}

        d_land = 99.0
        for lx, lz in self.landings:
            if fast_reject and abs(lx - px) > req_land + pad and abs(lz - pz) > req_land + pad:
                continue
            d = _dist_to_pt(fp, lx, lz)
            if d < d_land:
                d_land = d
            if fast_reject and d < req_land:
                return False, {"landing": d}

        d_door = 99.0
        for dx, dz in self.doors:
            if fast_reject and abs(dx - px) > req_door + pad and abs(dz - pz) > req_door + pad:
                continue
            d = _dist_to_pt(fp, dx, dz)
            if d < d_door:
                d_door = d
            if fast_reject and d < req_door:
                return False, {"door": d}

        d_obs = 99.0
        for box, poly in self.obstacle_boxes:
            if fast_reject and _bbox_pt_dist(box, px, pz) > req_obs + pad + 1.0:
                continue
            d = _dist_to_poly(fp, poly)
            if d < d_obs:
                d_obs = d
            if fast_reject and d < req_obs:
                return False, {"obstacle": d}

        d_prop = min((_dist_between_props(fp, o) for o in placed_fps), default=99.0) if placed_fps else 99.0

        ok = (
            d_lane >= req_lane
            and d_exit >= req_exit
            and d_land >= req_land
            and d_door >= req_door
            and d_obs >= req_obs
            and d_prop >= req_prop
        )
        return ok, {
            "lane": d_lane,
            "exit": d_exit,
            "landing": d_land,
            "door": d_door,
            "obstacle": d_obs,
            "prop": d_prop,
        }


def _find_clean_prop(
    oracle: SpatialOracle,
    spec: dict[str, Any],
    placed_fps: list[tuple[str, Any]],
) -> dict[str, Any]:
    walk_id = spec["walk_id"]
    w = oracle.walks[walk_id]
    wy = w["y"]
    ax, az = spec["anchor"]
    yaw0 = float(spec["yaw_deg"])
    strict_pose = bool(spec.get("strict_pose", False))
    yaw_choices = [yaw0] if strict_pose else [yaw0, yaw0 + 15.0, yaw0 - 15.0, yaw0 + 30.0, yaw0 - 30.0, yaw0 + 45.0, yaw0 - 45.0, yaw0 + 90.0]
    radii = [0.0] if strict_pose else [0.0, 0.35, 0.7, 1.1, 1.5, 2.0, 2.6, 3.3, 4.1, 5.0, 6.2]
    best_prop = None
    best_score = -1e9
    is_blocking = spec["kind"] in BLOCKING_KINDS
    margin = 0.0 if strict_pose else (0.06 if is_blocking else 0.05)

    for r in radii:
        angles = [0.0] if r == 0.0 else [i * math.pi / 8.0 for i in range(16)]
        for ang in angles:
            px = round(ax + r * math.cos(ang), 2)
            pz = round(az + r * math.sin(ang), 2)
            if not _pt_in_poly(px, pz, w["poly"]):
                continue
            for ydeg in [yaw0] if (strict_pose or isinstance(PROP_HALF_DIMS[spec["kind"]], float)) else yaw_choices:
                cand = {
                    "id": spec["id"],
                    "kind": spec["kind"],
                    "pos": [px, wy, pz],
                    "yaw_deg": round(ydeg % 360.0, 1),
                    "scale": spec["scale"],
                    "district": spec["district"],
                }
                ok, stats = oracle.prop_clearances(cand, walk_id=walk_id, placed_fps=placed_fps, fast_reject=True)
                if not ok:
                    continue
                ok_full, full_stats = oracle.prop_clearances(cand, walk_id=walk_id, placed_fps=placed_fps, fast_reject=False)
                if not ok_full:
                    continue
                min_slack = min(
                    full_stats["lane"] - 0.90,
                    full_stats["exit"] - 0.90,
                    full_stats["landing"] - (1.50 if is_blocking else 0.50),
                    full_stats["door"] - (1.80 if is_blocking else 1.10),
                    full_stats["obstacle"] - (0.35 if is_blocking else 0.25),
                )
                if min_slack < margin:
                    continue
                score = min_slack * 2.0 - r * 0.45 - abs(ydeg - yaw0) * 0.005
                if score > best_score:
                    best_score = score
                    best_prop = cand
        if best_prop is not None and r <= 1.1:
            break
    if best_prop is None:
        raise RuntimeError(f"Failed to place prop {spec['id']} in {walk_id} near ({ax}, {az})")
    return best_prop


def _build_urban_props(oracle: SpatialOracle) -> tuple[dict[str, list[dict[str, Any]]], dict[str, float]]:
    candidates: list[tuple[str, dict[str, Any]]] = [
        # Central Plaza (central_compass_plaza_w / _e) — symmetrical outer balustrade lanterns, no freestanding banners
        ("stalls", {"id": "plaza_stall_red_e", "kind": "market_stall", "walk_id": "central_compass_plaza_e", "anchor": (6.2, -4.5), "yaw_deg": -135.0, "scale": 0.92, "district": "central_plaza"}),
        ("stalls", {"id": "plaza_stall_blue_e", "kind": "market_stall", "walk_id": "central_compass_plaza_e", "anchor": (7.5, 5.5), "yaw_deg": -55.0, "scale": 0.92, "district": "central_plaza"}),
        ("stalls", {"id": "plaza_stall_red_w", "kind": "market_stall", "walk_id": "central_compass_plaza_w", "anchor": (-8.5, -2.0), "yaw_deg": 90.0, "scale": 0.92, "district": "central_plaza"}),
        ("benches", {"id": "plaza_bench_ne", "kind": "bench", "walk_id": "central_compass_plaza_e", "anchor": (4.5, -6.5), "yaw_deg": -35.0, "scale": 0.88, "district": "central_plaza"}),
        ("benches", {"id": "plaza_bench_se", "kind": "bench", "walk_id": "central_compass_plaza_e", "anchor": (3.2, 8.2), "yaw_deg": -155.0, "scale": 0.88, "district": "central_plaza"}),
        ("benches", {"id": "plaza_bench_sw", "kind": "bench", "walk_id": "central_compass_plaza_w", "anchor": (-8.5, 5.5), "yaw_deg": 125.0, "scale": 0.88, "district": "central_plaza"}),
        ("benches", {"id": "plaza_bench_nw", "kind": "bench", "walk_id": "central_compass_plaza_w", "anchor": (-6.2, -5.8), "yaw_deg": 42.0, "scale": 0.88, "district": "central_plaza"}),
        ("lanterns", {"id": "plaza_lantern_ne", "kind": "lantern", "walk_id": "central_compass_plaza_e", "anchor": (10.48, -6.05), "yaw_deg": 300.0, "scale": 1.0, "district": "central_plaza", "strict_pose": True}),
        ("lanterns", {"id": "plaza_lantern_se", "kind": "lantern", "walk_id": "central_compass_plaza_e", "anchor": (3.13, 11.69), "yaw_deg": 195.0, "scale": 1.0, "district": "central_plaza", "strict_pose": True}),
        ("planters", {"id": "plaza_planter_ne", "kind": "hydrangea_planter", "walk_id": "central_compass_plaza_e", "anchor": (2.2, -7.8), "yaw_deg": -20.0, "scale": 1.05, "district": "central_plaza"}),
        ("planters", {"id": "plaza_planter_se", "kind": "hydrangea_planter", "walk_id": "central_compass_plaza_e", "anchor": (5.5, 8.8), "yaw_deg": -145.0, "scale": 1.05, "district": "central_plaza"}),
        ("planters", {"id": "plaza_planter_w", "kind": "hydrangea_planter", "walk_id": "central_compass_plaza_w", "anchor": (-7.2, 7.6), "yaw_deg": 140.0, "scale": 1.05, "district": "central_plaza"}),

        # Market District (market_court, west_bank_landing, central_compass_plaza_w)
        ("stalls", {"id": "market_stall_red_0", "kind": "market_stall_blue", "walk_id": "market_court", "anchor": (-42.5, 30.5), "yaw_deg": 35.0, "scale": 0.92, "district": "market_district"}),
        ("stalls", {"id": "market_stall_blue_1", "kind": "market_stall", "walk_id": "central_compass_plaza_w", "anchor": (-4.5, 8.5), "yaw_deg": 155.0, "scale": 0.92, "district": "market_district"}),
        ("benches", {"id": "market_bench_0", "kind": "bench", "walk_id": "market_court", "anchor": (-45.5, 27.5), "yaw_deg": 55.0, "scale": 0.88, "district": "market_district"}),
        ("lanterns", {"id": "market_lantern_court_ne", "kind": "lantern", "walk_id": "market_court", "anchor": (-41.05, 34.11), "yaw_deg": 214.9, "scale": 1.0, "district": "market_district", "strict_pose": True}),
        ("lanterns", {"id": "market_lantern_court_nw", "kind": "lantern", "walk_id": "market_court", "anchor": (-45.09, 33.40), "yaw_deg": 125.0, "scale": 1.0, "district": "market_district", "strict_pose": True}),
        ("lanterns", {"id": "market_lantern_west_bank_n", "kind": "lantern", "walk_id": "west_bank_landing", "anchor": (-96.10, 12.77), "yaw_deg": 185.0, "scale": 1.0, "district": "market_district", "strict_pose": True}),
        ("lanterns", {"id": "market_lantern_west_bank_s", "kind": "lantern", "walk_id": "west_bank_landing", "anchor": (-96.85, 4.10), "yaw_deg": 5.0, "scale": 1.0, "district": "market_district", "strict_pose": True}),
        ("planters", {"id": "market_planter_0", "kind": "hydrangea_planter", "walk_id": "market_court", "anchor": (-45.8, 32.0), "yaw_deg": 45.0, "scale": 1.05, "district": "market_district"}),

        # Adventurers' Guild / South Gate Forecourt
        ("benches", {"id": "guild_bench_ave", "kind": "bench", "walk_id": "south_bridge_forecourt", "anchor": (-42.8, 82.0), "yaw_deg": 66.0, "scale": 0.88, "district": "adventurers_guild"}),
        ("benches", {"id": "guild_bench_forecourt", "kind": "bench", "walk_id": "south_bridge_forecourt", "anchor": (-33.0, 87.5), "yaw_deg": -115.0, "scale": 0.88, "district": "adventurers_guild"}),
        ("lanterns", {"id": "guild_lantern_forecourt_w", "kind": "lantern", "walk_id": "south_bridge_forecourt", "anchor": (-43.34, 86.07), "yaw_deg": 155.9, "scale": 1.0, "district": "adventurers_guild", "strict_pose": True}),
        ("lanterns", {"id": "guild_lantern_forecourt_e", "kind": "lantern", "walk_id": "south_bridge_forecourt", "anchor": (-35.13, 89.75), "yaw_deg": 155.9, "scale": 1.0, "district": "adventurers_guild", "strict_pose": True}),
        ("banners", {"id": "guild_banner_forecourt_w", "kind": "banner", "walk_id": "south_bridge_forecourt", "anchor": (-46.65, 84.35), "yaw_deg": 245.9, "scale": 1.0, "district": "adventurers_guild", "strict_pose": True}),
        ("planters", {"id": "guild_planter_ave", "kind": "hydrangea_planter", "walk_id": "south_bridge_forecourt", "anchor": (-44.8, 83.2), "yaw_deg": 66.0, "scale": 1.05, "district": "adventurers_guild"}),

        # Garden Park (se_cliff_overlook, dock_south_harbor)
        ("benches", {"id": "park_bench_overlook_0", "kind": "bench", "walk_id": "se_cliff_overlook", "anchor": (41.20, 46.80), "yaw_deg": -130.0, "scale": 0.88, "district": "garden_park", "strict_pose": True}),
        ("benches", {"id": "park_bench_dock_0", "kind": "bench", "walk_id": "dock_south_harbor", "anchor": (11.50, 72.50), "yaw_deg": 188.8, "scale": 0.88, "district": "garden_park", "strict_pose": True}),
        ("lanterns", {"id": "park_lantern_overlook_sw", "kind": "lantern", "walk_id": "se_cliff_overlook", "anchor": (33.54, 47.04), "yaw_deg": 130.0, "scale": 1.0, "district": "garden_park", "strict_pose": True}),
        ("lanterns", {"id": "park_lantern_overlook_se", "kind": "lantern", "walk_id": "se_cliff_overlook", "anchor": (36.75, 50.87), "yaw_deg": 130.0, "scale": 1.0, "district": "garden_park", "strict_pose": True}),
        ("lanterns", {"id": "park_lantern_dock_w", "kind": "lantern", "walk_id": "dock_south_harbor", "anchor": (9.19, 76.74), "yaw_deg": 188.8, "scale": 1.0, "district": "garden_park", "strict_pose": True}),
        ("lanterns", {"id": "park_lantern_dock_e", "kind": "lantern", "walk_id": "dock_south_harbor", "anchor": (13.64, 76.05), "yaw_deg": 188.8, "scale": 1.0, "district": "garden_park", "strict_pose": True}),
        ("planters", {"id": "park_planter_overlook_0", "kind": "hydrangea_planter", "walk_id": "se_cliff_overlook", "anchor": (35.5, 49.0), "yaw_deg": 135.0, "scale": 1.05, "district": "garden_park"}),
        ("planters", {"id": "park_planter_overlook_1", "kind": "hydrangea_planter", "walk_id": "se_cliff_overlook", "anchor": (43.0, 48.0), "yaw_deg": 45.0, "scale": 1.05, "district": "garden_park"}),
        ("planters", {"id": "park_planter_dock_0", "kind": "hydrangea_planter", "walk_id": "dock_south_harbor", "anchor": (14.2, 72.5), "yaw_deg": -90.0, "scale": 1.05, "district": "garden_park"}),

        # Crafting Quarter (craft_yard, craft_court, terrace_landing_nw)
        ("stalls", {"id": "craft_stall_supply", "kind": "market_stall", "walk_id": "craft_yard", "anchor": (-33.5, -47.5), "yaw_deg": 40.0, "scale": 0.92, "district": "crafting_quarter"}),
        ("benches", {"id": "craft_bench_court", "kind": "bench", "walk_id": "craft_court", "anchor": (-45.0, -29.5), "yaw_deg": 65.0, "scale": 0.88, "district": "crafting_quarter"}),
        ("benches", {"id": "craft_bench_yard", "kind": "bench", "walk_id": "craft_yard", "anchor": (-36.5, -44.5), "yaw_deg": 125.0, "scale": 0.88, "district": "crafting_quarter"}),
        ("lanterns", {"id": "craft_lantern_nw", "kind": "lantern", "walk_id": "terrace_landing_nw", "anchor": (-11.50, -21.60), "yaw_deg": 324.0, "scale": 1.0, "district": "crafting_quarter", "strict_pose": True}),
        ("lanterns", {"id": "craft_lantern_court_nw", "kind": "lantern", "walk_id": "craft_court", "anchor": (-47.13, -32.54), "yaw_deg": 31.3, "scale": 1.0, "district": "crafting_quarter", "strict_pose": True}),
        ("lanterns", {"id": "craft_lantern_court_ne", "kind": "lantern", "walk_id": "craft_court", "anchor": (-42.86, -35.14), "yaw_deg": 31.3, "scale": 1.0, "district": "crafting_quarter", "strict_pose": True}),
        ("lanterns", {"id": "craft_lantern_yard_w", "kind": "lantern", "walk_id": "craft_yard", "anchor": (-39.37, -45.93), "yaw_deg": 126.0, "scale": 1.0, "district": "crafting_quarter", "strict_pose": True}),
        ("lanterns", {"id": "craft_lantern_yard_e", "kind": "lantern", "walk_id": "craft_yard", "anchor": (-30.23, -49.86), "yaw_deg": 306.0, "scale": 1.0, "district": "crafting_quarter", "strict_pose": True}),
        ("planters", {"id": "craft_planter_court", "kind": "hydrangea_planter", "walk_id": "craft_court", "anchor": (-47.2, -26.5), "yaw_deg": 55.0, "scale": 1.05, "district": "crafting_quarter"}),

        # Hillside Residences (residence_court)
        ("benches", {"id": "res_bench_court_0", "kind": "bench", "walk_id": "residence_court", "anchor": (58.5, -26.5), "yaw_deg": -70.0, "scale": 0.88, "district": "hillside_residences"}),
        ("lanterns", {"id": "res_lantern_court_nw", "kind": "lantern", "walk_id": "residence_court", "anchor": (56.21, -30.78), "yaw_deg": 30.8, "scale": 1.0, "district": "hillside_residences", "strict_pose": True}),
        ("lanterns", {"id": "res_lantern_court_se", "kind": "lantern", "walk_id": "residence_court", "anchor": (60.66, -23.31), "yaw_deg": 210.8, "scale": 1.0, "district": "hillside_residences", "strict_pose": True}),
        ("planters", {"id": "res_planter_court_0", "kind": "hydrangea_planter", "walk_id": "residence_court", "anchor": (61.5, -27.2), "yaw_deg": -110.0, "scale": 1.05, "district": "hillside_residences"}),

        # Sanctuary Court (sanctuary_court)
        ("benches", {"id": "citadel_bench_w", "kind": "bench", "walk_id": "sanctuary_court", "anchor": (7.5, -45.5), "yaw_deg": 112.0, "scale": 0.88, "district": "sanctuary_citadel"}),
        ("benches", {"id": "citadel_bench_e", "kind": "bench", "walk_id": "sanctuary_court", "anchor": (25.5, -39.5), "yaw_deg": -68.0, "scale": 0.88, "district": "sanctuary_citadel"}),
        ("benches", {"id": "citadel_bench_nw", "kind": "bench", "walk_id": "sanctuary_court", "anchor": (12.0, -49.2), "yaw_deg": 158.0, "scale": 0.88, "district": "sanctuary_citadel"}),
        ("lanterns", {"id": "citadel_lantern_n_1", "kind": "lantern", "walk_id": "sanctuary_court", "anchor": (10.19, -50.84), "yaw_deg": 338.0, "scale": 1.0, "district": "sanctuary_citadel", "strict_pose": True}),
        ("lanterns", {"id": "citadel_lantern_n_2", "kind": "lantern", "walk_id": "sanctuary_court", "anchor": (16.12, -48.44), "yaw_deg": 338.0, "scale": 1.0, "district": "sanctuary_citadel", "strict_pose": True}),
        ("lanterns", {"id": "citadel_lantern_n_3", "kind": "lantern", "walk_id": "sanctuary_court", "anchor": (22.06, -46.04), "yaw_deg": 338.0, "scale": 1.0, "district": "sanctuary_citadel", "strict_pose": True}),
        ("lanterns", {"id": "citadel_lantern_n_4", "kind": "lantern", "walk_id": "sanctuary_court", "anchor": (27.99, -43.65), "yaw_deg": 338.0, "scale": 1.0, "district": "sanctuary_citadel", "strict_pose": True}),
        ("lanterns", {"id": "citadel_lantern_s_w", "kind": "lantern", "walk_id": "sanctuary_court", "anchor": (9.28, -42.90), "yaw_deg": 158.0, "scale": 1.0, "district": "sanctuary_citadel", "strict_pose": True}),
        ("lanterns", {"id": "citadel_lantern_s_e", "kind": "lantern", "walk_id": "sanctuary_court", "anchor": (25.10, -36.51), "yaw_deg": 158.0, "scale": 1.0, "district": "sanctuary_citadel", "strict_pose": True}),
        ("planters", {"id": "citadel_planter_w", "kind": "hydrangea_planter", "walk_id": "sanctuary_court", "anchor": (4.5, -45.5), "yaw_deg": 68.0, "scale": 1.05, "district": "sanctuary_citadel"}),
        ("planters", {"id": "citadel_planter_e", "kind": "hydrangea_planter", "walk_id": "sanctuary_court", "anchor": (22.5, -36.5), "yaw_deg": -22.0, "scale": 1.05, "district": "sanctuary_citadel"}),
        ("banners", {"id": "citadel_banner_stair_w", "kind": "banner", "walk_id": "sanctuary_court", "anchor": (8.20, -43.40), "yaw_deg": 202.0, "scale": 1.0, "district": "sanctuary_citadel", "strict_pose": True}),
        ("banners", {"id": "citadel_banner_stair_e", "kind": "banner", "walk_id": "sanctuary_court", "anchor": (23.80, -37.00), "yaw_deg": 22.0, "scale": 1.0, "district": "sanctuary_citadel", "strict_pose": True}),
    ]

    out: dict[str, list[dict[str, Any]]] = {
        "stalls": [],
        "benches": [],
        "planters": [],
        "lanterns": [],
        "banners": [],
    }
    placed_fps: list[tuple[str, Any]] = []
    for bucket, spec in candidates:
        prop = _find_clean_prop(oracle, spec, placed_fps)
        out[bucket].append(prop)
        placed_fps.append(_prop_footprint(prop))

    summary = verify_urban_props(oracle, out)
    return out, summary


def verify_urban_props(oracle: SpatialOracle, urban_props: dict[str, list[dict[str, Any]]]) -> dict[str, float]:
    all_props = [p for bucket in ("stalls", "benches", "lanterns", "planters", "banners") for p in urban_props[bucket]]
    all_fps = [_prop_footprint(p) for p in all_props]

    blocking_mins = {"lane": 1e9, "exit": 1e9, "landing": 1e9, "door": 1e9, "obstacle": 1e9}
    clutter_mins = {"lane": 1e9, "exit": 1e9, "landing": 1e9, "door": 1e9, "obstacle": 1e9}
    blocking_count = 0
    sb_fps = [_prop_footprint(p) for bucket in ("stalls", "benches") for p in urban_props[bucket]]
    plaza_polys = [oracle.walks[pid]["poly"] for pid in ("central_compass_plaza_w", "central_compass_plaza_e")]

    for idx, prop in enumerate(all_props):
        other_fps = [all_fps[j] for j in range(len(all_fps)) if j != idx]
        ok, stats = oracle.prop_clearances(prop, walk_id=None, placed_fps=other_fps)
        if not ok:
            raise AssertionError(f"Prop {prop['id']} failed clearance check: {stats}")
        if prop["kind"] == "lantern":
            if stats["lane"] < 1.20 or stats["exit"] < 1.20:
                raise AssertionError(f"Lantern {prop['id']} below 1.20m lane/exit clearance: {stats}")
            lfp = all_fps[idx]
            d_sb = min((_dist_between_props(lfp, sfp) for sfp in sb_fps), default=99.0)
            if d_sb < 1.60:
                raise AssertionError(f"Lantern {prop['id']} too close to bench/stall ({d_sb:.2f}m < 1.60m)")
        if prop["kind"] == "banner":
            px, _, pz = prop["pos"]
            if any(_pt_in_poly(px, pz, pp) for pp in plaza_polys):
                raise AssertionError(f"Freestanding plaza banner forbidden: {prop['id']}")
            if stats["obstacle"] > 0.65:
                raise AssertionError(f"Banner {prop['id']} not tucked tight to wall/pier/cheek ({stats['obstacle']:.2f}m > 0.65m)")
        target = blocking_mins if prop["kind"] in BLOCKING_KINDS else clutter_mins
        if prop["kind"] in BLOCKING_KINDS:
            blocking_count += 1
        for k in target:
            target[k] = min(target[k], stats[k])

    if blocking_count < 24:
        raise AssertionError(f"Expected >= 24 blocking props, got {blocking_count}")
    if blocking_mins["lane"] < 0.96 or blocking_mins["exit"] < 0.96:
        raise AssertionError(f"Blocking props below 0.96m clearance: {blocking_mins}")
    if clutter_mins["lane"] < 0.90 or clutter_mins["exit"] < 0.90:
        raise AssertionError(f"Clutter props below 0.90m clearance: {clutter_mins}")

    return {
        "blocking_count": float(blocking_count),
        "blocking_min_lane": blocking_mins["lane"],
        "blocking_min_exit": blocking_mins["exit"],
        "blocking_min_landing": blocking_mins["landing"],
        "blocking_min_door": blocking_mins["door"],
        "blocking_min_obstacle": blocking_mins["obstacle"],
        "clutter_min_lane": clutter_mins["lane"],
        "clutter_min_exit": clutter_mins["exit"],
    }


def _lerpf(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _clampf(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _smoothstep(e0: float, e1: float, x: float) -> float:
    t = _clampf((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _exact_valley_y(
    x: float,
    z: float,
    river_pts: list[list[float]],
    hw_ns: list[float],
    hw_ss: list[float],
    waterfalls: list[dict[str, Any]],
) -> float:
    best_d = 1e9
    best_hw = 16.0
    for i in range(len(river_pts) - 1):
        ax, az = river_pts[i]
        bx, bz = river_pts[i + 1]
        abx, abz = bx - ax, bz - az
        ab2 = max(abx * abx + abz * abz, 1e-4)
        t = _clampf(((x - ax) * abx + (z - az) * abz) / ab2, 0.0, 1.0)
        qx, qz = ax + abx * t, az + abz * t
        d = math.hypot(x - qx, z - qz)
        if d < best_d:
            best_d = d
            abl = math.sqrt(ab2)
            nx, nz = -abz / abl, abx / abl
            side = (x - qx) * nx + (z - qz) * nz
            best_hw = _lerpf(_lerpf(hw_ns[i], hw_ns[i + 1], t), _lerpf(hw_ss[i], hw_ss[i + 1], t), _clampf(0.5 + side / 8.0, 0.0, 1.0))
    river_t = 1.0 - _smoothstep(best_hw * 0.56, best_hw * 1.40, best_d)
    b = (-104.0, -64.0, 74.0, 98.0)
    cx, cz = 0.5 * (b[0] + b[2]), 0.5 * (b[1] + b[3])
    dx, dz = x - cx, z - cz
    r = math.hypot(dx, dz)
    ang = math.atan2(dz, dx)
    dist_out = math.hypot(max(b[0] - x, x - b[2], 0.0), max(b[1] - z, z - b[3], 0.0))
    valley_open = _smoothstep(best_hw * 0.90, best_hw * 4.40, best_d) if x > b[2] - 8.0 else 1.0
    hill_atten = _lerpf(0.26, 1.0, valley_open)
    north_terrace = _clampf((b[1] + 18.0 - z) / 54.0, 0.0, 1.0) * 18.0
    west_cliff = _clampf((b[0] - x) / 34.0, 0.0, 1.0) * 18.0 * (1.0 - _smoothstep(b[3] - 24.0, b[3] + 24.0, z))
    east_bluff = _clampf((x - b[2]) / 36.0, 0.0, 1.0) * 16.0 * (1.0 - _smoothstep(b[3] - 32.0, b[3] + 24.0, z)) * _lerpf(0.45, 1.0, valley_open)
    south_bank = _clampf((z - (b[3] + 10.0)) / 42.0, 0.0, 1.0) * 11.0
    rim_t = _clampf(dist_out / 74.0, 0.0, 1.0)
    far_t = _clampf((dist_out - 42.0) / 145.0, 0.0, 1.0)
    ridge = (
        (math.sin(ang * 3.0 + 0.5) * 0.5 + 0.5) * 16.0
        + (math.sin(ang * 7.0 - 1.1) * 0.5 + 0.5) * 8.5
        + (math.cos(ang * 5.0 + r * 0.022) * 0.5 + 0.5) * 10.0
    )
    h = 5.6 + north_terrace + west_cliff + east_bluff + south_bank + (rim_t * rim_t * 18.0 + far_t * (24.0 + ridge)) * hill_atten
    pool_t = river_t
    for wf in waterfalls:
        wx, _, wz = wf["pos"]
        fx, _, fz = wf["fwd"]
        ww, wh = float(wf["width"]), float(wf["height"])
        ox, oz = wx + fx * 3.6, wz + fz * 3.6
        mx, mz = wx - fx * 4.5, wz - fz * 4.5
        h += (1.0 - _smoothstep(8.0, 28.0, math.hypot(x - mx, z - mz))) * max(wh * 0.55, 6.5)
        rel_x, rel_z = x - ox, z - oz
        along = rel_x * fx + rel_z * fz
        across = abs(rel_x * (-fz) + rel_z * fx)
        along_mask = _smoothstep(-10.0, -2.0, along) * (1.0 - _smoothstep(4.0, 14.0, along))
        v_shape = _clampf(1.0 - across / max(max(ww * 1.15, 9.5), 0.1), 0.0, 1.0)
        h -= along_mask * v_shape * v_shape * max(wh * 0.55, 7.2)
        px, pz = ox + fx * 7.6, oz + fz * 7.6
        pool_t = max(pool_t, 1.0 - _smoothstep(4.5, 14.0, math.hypot(x - px, z - pz)))
    return _lerpf(h, -2.4, _clampf(pool_t, 0.0, 1.0))


def _approx_valley_y(x: float, z: float) -> float:
    dx, dz = x + 10.0, z - 18.0
    r = math.hypot(dx, dz)
    ang = math.atan2(dz, dx)
    north = max(0.0, min(1.0, (-z + 2.0) / 48.0)) * 16.5
    west = max(0.0, min(1.0, (-x - 52.0) / 28.0)) * 18.0
    east = max(0.0, min(1.0, (x - 45.0) / 36.0)) * 14.0
    rim = max(0.0, min(1.0, (r - 68.0) / 76.0))
    far = max(0.0, min(1.0, (r - 115.0) / 165.0))
    ridge = (math.sin(ang * 3.0 + 0.5) * 0.5 + 0.5) * 16.0 + (math.sin(ang * 7.0 - 1.1) * 0.5 + 0.5) * 8.5
    return round(5.6 + north + west + east + rim * rim * 18.0 + far * (24.0 + ridge), 2)


def _build_backdrop(
    oracle: SpatialOracle,
    slice_kit: dict[str, Any],
    urban_props: dict[str, list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    curtain_arcs = [
        # West Gate North -> North Citadel -> East Gate North outer perimeter
        [[-63.8, 5.2, -16.2], [-63.0, 6.8, -32.0]],
        [[-63.0, 6.8, -32.0], [-57.0, 8.4, -48.0]],
        [[-57.0, 8.4, -48.0], [-42.0, 8.4, -60.0]],
        [[-42.0, 8.4, -60.0], [-22.0, 9.6, -63.0]],
        [[-22.0, 9.6, -63.0], [-4.0, 11.4, -64.0]],
        [[-4.0, 11.4, -64.0], [16.0, 12.4, -66.0]],
        [[16.0, 12.4, -66.0], [34.0, 12.4, -63.0]],
        [[34.0, 12.4, -63.0], [49.0, 10.6, -52.0]],
        [[49.0, 10.6, -52.0], [63.0, 8.4, -38.0]],
        [[63.0, 8.4, -38.0], [69.0, 6.8, -24.0]],
        [[69.0, 6.8, -24.0], [69.0, 5.2, -16.8]],
        # SW Market perimeter (Wall_West_S -> Wall_South_Main_W)
        [[-60.0, 5.2, 26.8], [-58.5, 5.2, 38.5]],
        [[-58.5, 5.2, 38.5], [-49.5, 5.2, 43.5]],
        [[-49.5, 5.2, 43.5], [-42.0, 5.2, 45.2]],
        # SE Park perimeter (Wall_East_S -> Harbor Stair East Flank)
        [[66.8, 5.2, 26.2], [63.0, 5.2, 37.5]],
        [[63.0, 5.2, 37.5], [56.5, 5.2, 46.5]],
        [[56.5, 5.2, 46.5], [50.0, 5.2, 54.0]],
        [[50.0, 5.2, 54.0], [41.5, 5.2, 58.5]],
        [[41.5, 5.2, 58.5], [30.0, 5.2, 60.0]],
        [[30.0, 5.2, 60.0], [17.5, 5.2, 60.0]],
        # Harbor Stair West Flank -> Wall_South_Main_E east flank
        [[2.5, 5.2, 62.5], [-6.5, 5.2, 61.5]],
        # Left outer wing (Wall_South_Outer_W -> west valley bluff)
        [[-58.0, 3.2, 84.0], [-69.0, 3.2, 81.0]],
    ]

    waterfalls = [
        {
            "name": "WestGorgeWaterfall",
            "cliff_name": "WestWaterfallCliff",
            "pos": [-84.0, 0.0, 42.0],
            "fwd": [0.84, 0.0, 0.54],
            "cliff_scale": [0.78, 1.16, 0.88],
            "width": 9.6,
            "height": 16.9,
        },
        {
            "name": "EastCliffWaterfall",
            "cliff_name": "EastWaterfallCliff",
            "pos": [74.0, 0.0, 56.0],
            "fwd": [-0.55, 0.0, 0.83],
            "cliff_scale": [0.78, 1.16, 0.88],
            "width": 8.4,
            "height": 15.9,
        },
    ]

    windmills = [
        {"pos": [-56.0, -70.0], "yaw_deg": 28.0, "scale": 1.08},
        {"pos": [62.0, -52.0], "yaw_deg": -32.0, "scale": 1.05},
    ]

    outer_houses = [
        {"archetype": "house_1f_a", "scene": "res://assets/models/env/maro-bell-v3/kit/maro_v3_house_1f_a.glb", "pos": [-44.0, _approx_valley_y(-44.0, -70.0), -70.0], "yaw_deg": 18.0},
        {"archetype": "house_2f_a", "scene": "res://assets/models/env/maro-bell-v3/kit/maro_v3_house_2f_a.glb", "pos": [-24.0, _approx_valley_y(-24.0, -74.0), -74.0], "yaw_deg": -12.0},
        {"archetype": "house_2f_b", "scene": "res://assets/models/env/maro-bell-v3/kit/maro_v3_house_2f_b.glb", "pos": [48.0, _approx_valley_y(48.0, -70.0), -70.0], "yaw_deg": -26.0},
        {"archetype": "house_1f_b", "scene": "res://assets/models/env/maro-bell-v3/kit/maro_v3_house_1f_b.glb", "pos": [84.0, _approx_valley_y(84.0, -34.0), -34.0], "yaw_deg": -82.0},
        {"archetype": "house_2f_c", "scene": "res://assets/models/env/maro-bell-v3/kit/maro_v3_house_2f_c.glb", "pos": [84.0, _approx_valley_y(84.0, 16.0), 16.0], "yaw_deg": -104.0},
    ]

    river_pts = [
        [-132.0, -96.0],
        [-108.0, -82.0],
        [-90.0, -64.0],
        [-81.0, -44.0],
        [-78.0, -24.0],
        [-77.0, 8.0],
        [-71.0, 38.0],
        [-54.0, 56.0],
        [-28.0, 74.0],
        [14.0, 84.0],
        [36.0, 83.0],
        [56.0, 80.0],
        [76.0, 74.0],
        [96.0, 68.0],
        [180.0, 62.0],
        [290.0, 56.0],
    ]
    river_widths_n = [10.0, 11.5, 12.5, 13.5, 14.5, 15.0, 16.5, 17.5, 18.5, 14.8, 14.2, 15.5, 18.0, 21.0, 23.0, 24.0]
    river_widths_s = [11.5, 13.0, 14.0, 14.8, 15.5, 16.0, 17.5, 18.5, 19.5, 20.5, 21.0, 21.5, 22.0, 22.5, 23.0, 24.0]

    cliffs = [
        {"pos": [-96.0, 4.8, 29.0], "yaw_deg": 18.0, "scale": [1.22, 1.12, 1.15], "variant": 0},
        {"pos": [-91.0, 4.0, 35.0], "yaw_deg": 48.0, "scale": [1.38, 1.12, 1.28], "variant": 1},
        {"pos": [-104.5, 6.2, -14.0], "yaw_deg": 14.0, "scale": [1.08, 0.88, 1.05], "variant": 0},
        {"pos": [-103.5, 7.0, -32.0], "yaw_deg": 24.0, "scale": [1.22, 1.00, 1.15], "variant": 1},
        {"pos": [-75.0, 0.2, 74.0], "yaw_deg": 52.0, "scale": [1.18, 0.92, 1.10], "variant": 0},
        {"pos": [-69.0, -0.6, 108.0], "yaw_deg": 30.0, "scale": [1.10, 0.65, 1.05], "variant": 1},
        {"pos": [-18.0, -0.7, 118.0], "yaw_deg": 85.0, "scale": [1.24, 0.56, 1.12], "variant": 0},
        {"pos": [22.0, -0.6, 106.0], "yaw_deg": 115.0, "scale": [1.28, 0.62, 1.15], "variant": 1},
        {"pos": [72.0, 3.8, 48.0], "yaw_deg": 135.0, "scale": [1.20, 1.02, 1.12], "variant": 0},
        {"pos": [68.0, 5.4, 52.0], "yaw_deg": 110.0, "scale": [1.45, 1.16, 1.35], "variant": 1},
        {"pos": [82.0, 6.0, 42.0], "yaw_deg": 78.0, "scale": [1.48, 1.18, 1.38], "variant": 0},
        {"pos": [80.0, -0.6, 100.0], "yaw_deg": 145.0, "scale": [1.42, 1.08, 1.32], "variant": 1},
        {"pos": [18.0, 12.0, -76.0], "yaw_deg": 12.0, "scale": [1.55, 1.24, 1.42], "variant": 0},
        {"pos": [-12.0, 11.0, -76.0], "yaw_deg": 168.0, "scale": [1.50, 1.20, 1.38], "variant": 1},
        # Smooth shoreline boulders skirting bridge_west_river (T07)
        {"pos": [-90.0, -0.55, 18.0], "yaw_deg": 35.0, "scale": [0.76, 0.28, 0.68], "variant": 0},
        {"pos": [-84.0, -0.58, 18.0], "yaw_deg": 112.0, "scale": [0.72, 0.26, 0.64], "variant": 1},
        {"pos": [-78.0, -0.62, 17.0], "yaw_deg": 18.0, "scale": [0.64, 0.24, 0.58], "variant": 0},
        {"pos": [-69.5, -0.52, 17.5], "yaw_deg": 145.0, "scale": [0.74, 0.28, 0.66], "variant": 1},
        {"pos": [-92.0, -0.56, -6.0], "yaw_deg": 62.0, "scale": [0.76, 0.28, 0.68], "variant": 0},
        {"pos": [-82.0, -0.62, -6.0], "yaw_deg": 195.0, "scale": [0.66, 0.24, 0.58], "variant": 1},
        {"pos": [-69.5, -0.52, -6.5], "yaw_deg": 240.0, "scale": [0.74, 0.28, 0.64], "variant": 0},
        {"pos": [-92.0, -0.52, -14.5], "yaw_deg": 84.0, "scale": [0.66, 0.24, 0.58], "variant": 1},
        {"pos": [-71.5, -0.52, -16.0], "yaw_deg": 152.0, "scale": [0.64, 0.24, 0.56], "variant": 0},
        {"pos": [-89.0, -0.50, 24.5], "yaw_deg": 28.0, "scale": [0.68, 0.25, 0.60], "variant": 1},
        # East curtain wall abutment cliff (T12)
        {"pos": [60.5, 4.4, 50.2], "yaw_deg": 118.0, "scale": [1.02, 0.94, 0.96], "variant": 0},
        # Overlapping H6 faceted cliffs covering west river gorge bank (T07)
        {"pos": [-103.0, 0.68, -52.0], "yaw_deg": 18.0, "scale": [1.32, 1.15, 1.24], "variant": 0},
        {"pos": [-96.0, -0.86, -45.0], "yaw_deg": 26.0, "scale": [1.28, 1.12, 1.20], "variant": 1},
        {"pos": [-101.0, 1.49, -40.0], "yaw_deg": 14.0, "scale": [1.32, 1.10, 1.22], "variant": 0},
        {"pos": [-94.0, 0.02, -31.0], "yaw_deg": 34.0, "scale": [1.25, 1.12, 1.18], "variant": 1},
        {"pos": [-96.0, 0.99, -22.0], "yaw_deg": 22.0, "scale": [1.28, 1.10, 1.20], "variant": 0},
        {"pos": [-94.0, 0.50, -12.0], "yaw_deg": 18.0, "scale": [1.22, 1.05, 1.15], "variant": 1},
        {"pos": [-103.0, 3.62, -4.0], "yaw_deg": 12.0, "scale": [1.15, 0.96, 1.10], "variant": 0},
        {"pos": [-104.0, 3.62, 20.0], "yaw_deg": 24.0, "scale": [1.20, 1.05, 1.15], "variant": 1},
        {"pos": [-93.0, 1.96, 22.0], "yaw_deg": 30.0, "scale": [1.18, 1.02, 1.12], "variant": 0},
        {"pos": [-101.0, 8.23, 32.0], "yaw_deg": 42.0, "scale": [1.35, 1.16, 1.28], "variant": 1},
        {"pos": [-111.0, 7.97, -24.0], "yaw_deg": 16.0, "scale": [1.40, 1.20, 1.32], "variant": 0},
        {"pos": [-111.0, 7.97, -8.0], "yaw_deg": 22.0, "scale": [1.35, 1.16, 1.28], "variant": 1},
        {"pos": [-111.0, 7.97, 24.0], "yaw_deg": 32.0, "scale": [1.35, 1.18, 1.28], "variant": 0},
        # Overlapping H6 faceted cliffs covering east harbor escarpment below SE rim (T08)
        {"pos": [46.0, 0.09, 64.5], "yaw_deg": 142.0, "scale": [1.14, 0.88, 1.08], "variant": 0},
        {"pos": [52.5, 0.37, 61.5], "yaw_deg": 134.0, "scale": [1.20, 0.92, 1.12], "variant": 1},
        {"pos": [58.5, 0.07, 58.0], "yaw_deg": 126.0, "scale": [1.24, 0.96, 1.16], "variant": 0},
        {"pos": [64.5, 0.32, 55.0], "yaw_deg": 118.0, "scale": [1.28, 1.02, 1.20], "variant": 1},
        {"pos": [78.0, 4.76, 47.0], "yaw_deg": 96.0, "scale": [1.38, 1.16, 1.30], "variant": 0},
        {"pos": [86.0, 1.01, 48.0], "yaw_deg": 88.0, "scale": [1.42, 1.20, 1.34], "variant": 1},
        {"pos": [92.0, 1.62, 46.0], "yaw_deg": 82.0, "scale": [1.40, 1.18, 1.32], "variant": 0},
        {"pos": [83.0, 0.65, 55.0], "yaw_deg": 112.0, "scale": [1.34, 1.14, 1.26], "variant": 1},
        {"pos": [89.0, 0.68, 53.0], "yaw_deg": 104.0, "scale": [1.36, 1.15, 1.28], "variant": 0},
    ]
    ridge_candidates = [
        (-156.0, -142.0, 32.0, [2.10, 1.85, 1.95], 0),
        (-78.0, -164.0, 114.0, [2.25, 1.95, 2.05], 1),
        (-6.0, -162.0, 168.0, [2.30, 2.05, 2.10], 0),
        (74.0, -166.0, 52.0, [2.20, 1.90, 2.00], 1),
        (146.0, -142.0, 218.0, [2.15, 1.85, 1.95], 0),
        (172.0, -64.0, 276.0, [2.05, 1.75, 1.88], 1),
        (168.0, 16.0, 94.0, [1.95, 1.65, 1.80], 0),
        (-172.0, -76.0, 42.0, [2.15, 1.88, 1.98], 1),
        (-168.0, -10.0, 124.0, [2.05, 1.78, 1.90], 0),
        (-158.0, 56.0, 78.0, [1.92, 1.64, 1.76], 1),
        (-88.0, 128.0, 18.0, [1.75, 1.42, 1.62], 0),
        (-6.0, 134.0, 144.0, [1.78, 1.45, 1.66], 1),
        (96.0, 118.0, 225.0, [1.85, 1.52, 1.72], 0),
        (164.0, 102.0, 292.0, [1.90, 1.56, 1.75], 1),
    ]
    for rx, rz, ryaw, rsc, rvar in ridge_candidates:
        vh_c = _exact_valley_y(rx, rz, river_pts, river_widths_n, river_widths_s, waterfalls)
        gx = (_exact_valley_y(rx + 2.5, rz, river_pts, river_widths_n, river_widths_s, waterfalls) - _exact_valley_y(rx - 2.5, rz, river_pts, river_widths_n, river_widths_s, waterfalls)) / 5.0
        gz = (_exact_valley_y(rx, rz + 2.5, river_pts, river_widths_n, river_widths_s, waterfalls) - _exact_valley_y(rx, rz - 2.5, river_pts, river_widths_n, river_widths_s, waterfalls)) / 5.0
        if math.hypot(gx, gz) > 0.42:
            continue
        r_fp = 7.5 * max(rsc[0], rsc[2])
        min_vh = min(
            _exact_valley_y(rx + ox, rz + oz, river_pts, river_widths_n, river_widths_s, waterfalls)
            for ox in (-r_fp, 0.0, r_fp)
            for oz in (-r_fp, 0.0, r_fp)
        )
        sink_y = round(min(vh_c - 3.2, min_vh + 3.2 * rsc[1] - 2.0), 2)
        cliffs.append({"pos": [rx, sink_y, rz], "yaw_deg": ryaw, "scale": rsc, "variant": rvar})

    woodland_belts = [
        {"start": [-95.0, -86.0], "end": [75.0, -88.0], "half_width": 14.0, "count": 90, "theme": "north_mixed"},
        {"start": [-115.0, -108.0], "end": [95.0, -110.0], "half_width": 16.0, "count": 95, "theme": "north_apricot"},
        {"start": [-134.0, -68.0], "end": [-106.0, 42.0], "half_width": 16.0, "count": 88, "theme": "west_birch"},
        {"start": [-124.0, 32.0], "end": [-82.0, 108.0], "half_width": 16.0, "count": 72, "theme": "west_emerald"},
        {"start": [-80.0, 122.0], "end": [52.0, 124.0], "half_width": 14.0, "count": 64, "theme": "south_emerald"},
        {"start": [62.0, 108.0], "end": [126.0, 46.0], "half_width": 16.0, "count": 76, "theme": "east_apricot"},
        {"start": [108.0, -56.0], "end": [122.0, 48.0], "half_width": 16.0, "count": 82, "theme": "east_emerald"},
        {"start": [54.0, -96.0], "end": [114.0, -48.0], "half_width": 15.0, "count": 66, "theme": "east_birch"},
        {"start": [-148.0, -142.0], "end": [135.0, -144.0], "half_width": 22.0, "count": 115, "theme": "ridge_mixed"},
        {"start": [-178.0, -176.0], "end": [168.0, -178.0], "half_width": 24.0, "count": 120, "theme": "ridge_evergreen"},
        {"start": [-208.0, -135.0], "end": [-115.0, -188.0], "half_width": 22.0, "count": 90, "theme": "nw_crest_mixed"},
        {"start": [105.0, -188.0], "end": [208.0, -110.0], "half_width": 22.0, "count": 90, "theme": "ne_crest_apricot"},
        {"start": [-195.0, -108.0], "end": [-155.0, 58.0], "half_width": 24.0, "count": 110, "theme": "west_slope_evergreen"},
        {"start": [-162.0, -88.0], "end": [-136.0, 48.0], "half_width": 18.0, "count": 80, "theme": "west_slope_birch"},
        {"start": [146.0, -102.0], "end": [196.0, 26.0], "half_width": 22.0, "count": 88, "theme": "east_ridge_mixed"},
        {"start": [-115.0, 92.0], "end": [-44.0, 138.0], "half_width": 18.0, "count": 72, "theme": "sw_shore_emerald"},
        {"start": [-42.0, 128.0], "end": [52.0, 146.0], "half_width": 18.0, "count": 72, "theme": "south_shore_apricot"},
        {"start": [58.0, 120.0], "end": [185.0, 92.0], "half_width": 20.0, "count": 88, "theme": "se_shore_mixed"},
        {"start": [115.0, 36.0], "end": [215.0, 30.0], "half_width": 14.0, "count": 64, "theme": "east_shore_birch"},
        {"start": [-34.0, 102.0], "end": [2.0, 118.0], "half_width": 12.0, "count": 32, "theme": "island_emerald"},
        {"start": [-116.0, -56.0], "end": [-92.0, -42.0], "half_width": 10.0, "count": 28, "theme": "nw_bend_birch"},
    ]

    prop_pts = [
        (float(p["pos"][0]), float(p["pos"][2]))
        for b in (urban_props or {}).values()
        for p in b
    ]
    baked_trees = [
        (sum(q[0] for q in s["top"]) / len(s["top"]), sum(q[2] for q in s["top"]) / len(s["top"]))
        for s in oracle.baked["solids"]
        if s["kind"] == "tree"
    ]
    cliff_spheres = [
        (float(c["pos"][0]), float(c["pos"][2]), max(5.5, 7.2 * max(float(c["scale"][0]), float(c["scale"][2]))))
        for c in cliffs
    ]
    curtain_segs = [
        ((float(s[0][0]), float(s[0][2])), (float(s[1][0]), float(s[1][2])))
        for s in curtain_arcs
    ]

    # Programmatically place 50-64 clearance-verified lush inner-town trees across town pockets,
    # plaza terrace rims, beside Sanctuary stairs, Hillside Residences, Crafting Quarter, and Garden Park.
    candidates: list[tuple[float, float, float, float, float]] = []
    for gx in range(-96, 86, 2):
        for gz in range(-70, 74, 2):
            x, z = float(gx), float(gz)
            if any(_pt_in_poly(x, z, wp) for wp in oracle.water_polys):
                continue
            gy = oracle.sample_ground(x, z)
            if gy is None:
                gy = _exact_valley_y(x, z, river_pts, river_widths_n, river_widths_s, waterfalls)
                slx = (_exact_valley_y(x + 1.5, z, river_pts, river_widths_n, river_widths_s, waterfalls) - _exact_valley_y(x - 1.5, z, river_pts, river_widths_n, river_widths_s, waterfalls)) / 3.0
                slz = (_exact_valley_y(x, z + 1.5, river_pts, river_widths_n, river_widths_s, waterfalls) - _exact_valley_y(x, z - 1.5, river_pts, river_widths_n, river_widths_s, waterfalls)) / 3.0
                if math.hypot(slx, slz) > 0.55:
                    continue
            if gy < 0.80:
                continue
            if any(math.hypot(x - cx, z - cz) < cr + 1.0 for cx, cz, cr in cliff_spheres):
                continue
            if any(_seg_pt_dist(x, z, a[0], a[1], b[0], b[1]) < 3.6 for a, b in curtain_segs):
                continue
            dw = min(_poly_pt_dist(p, x, z) for p in oracle.walk_like_polys)
            if dw < 2.45:
                continue
            dm = min(_poly_pt_dist(p, x, z) for p in oracle.mass_polys)
            if dm < 3.65:
                continue
            if oracle.doors and min(math.hypot(x - dx, z - dz) for dx, dz in oracle.doors) < 2.65:
                continue
            if prop_pts and min(math.hypot(x - px, z - pz) for px, pz in prop_pts) < 3.05:
                continue
            if baked_trees and min(math.hypot(x - tx, z - tz) for tx, tz in baked_trees) < 4.05:
                continue

            in_core = -68.0 <= x <= 68.0 and -66.0 <= z <= 68.0
            prio = 20.0 if in_core else 0.0
            if -12.0 <= x <= 42.0 and -62.0 <= z <= -8.0:
                prio += 8.0
            elif -24.0 <= x <= 24.0 and -20.0 <= z <= 22.0:
                prio += 8.0
            elif 10.0 <= x <= 62.0 and 12.0 <= z <= 66.0:
                prio += 7.0
            elif 26.0 <= x <= 66.0 and -38.0 <= z <= 8.0:
                prio += 7.0
            prio -= abs(dw - 3.6) * 1.2 + abs(dm - 4.4) * 0.8
            candidates.append((prio, x, round(float(gy), 2), z, dm))

    candidates.sort(key=lambda t: (-t[0], t[1], t[3]))
    picked: list[tuple[float, float, float, float]] = []
    for _, x, gy, z, dm in candidates:
        if len(picked) >= 64:
            break
        if any(math.hypot(x - px, z - pz) < 6.6 for px, _, pz, _ in picked):
            continue
        picked.append((x, gy, z, dm))

    inner_grove_pts = []
    for idx, (x, gy, z, dm) in enumerate(picked):
        arch = INNER_TREE_PALETTE_CYCLE[idx % len(INNER_TREE_PALETTE_CYCLE)]
        in_tight = (
            (x < -12.0 and z < -10.0)
            or (x < -16.0 and -10.0 <= z <= 42.0)
            or (x > 30.0 and z < 0.0)
            or dm < 4.5
        )
        if in_tight:
            sc = round(0.72 + ((idx * 7) % 5) * 0.05, 2)
        else:
            sc = round(0.78 + ((idx * 7) % 5) * 0.045, 2)
        yaw_deg = round((idx * 47.0 + 19.0) % 360.0, 1)
        inner_grove_pts.append({"pos": [x, gy, z], "arch": arch, "scale": sc, "yaw_deg": yaw_deg})

    backdrop = {
        "windmill_tower": slice_kit["backdrop"]["windmill_tower"],
        "sanctuary_landmark": "",
        "town_interior_bounds": [-104.0, -64.0, 74.0, 98.0],
        "river_pts": river_pts,
        "river_widths_n": river_widths_n,
        "river_widths_s": river_widths_s,
        "waterfalls": waterfalls,
        "sailboat": {"pos": [-3.0, 0.0, 86.0], "yaw_deg": 58.0, "scale": 0.88},
        "scenic_curtain_walls": curtain_arcs,
        "terrace_retaining_tiers": [],
        "windmills": windmills,
        "outer_houses": outer_houses,
        "cliffs": cliffs,
        "woodland_belts": woodland_belts,
        "inner_grove_pts": inner_grove_pts,
    }
    verify_backdrop(oracle, backdrop, urban_props)
    return backdrop


def verify_backdrop(
    oracle: SpatialOracle,
    backdrop: dict[str, Any],
    urban_props: dict[str, list[dict[str, Any]]] | None = None,
) -> None:
    def assert_clear(label: str, x: float, z: float, min_walk_dist: float, min_mass_dist: float, forbid_ground: bool = False) -> tuple[float, float]:
        if forbid_ground and oracle.sample_ground(x, z) is not None:
            raise AssertionError(f"{label} at ({x}, {z}) sits inside baked.ground")
        dw = min(_poly_pt_dist(p, x, z) for p in oracle.walk_like_polys)
        dm = min(_poly_pt_dist(p, x, z) for p in oracle.mass_polys)
        if dw < min_walk_dist:
            raise AssertionError(f"{label} at ({x}, {z}) too close to walk/stair/water_floor ({dw:.2f}m < {min_walk_dist}m)")
        if dm < min_mass_dist:
            raise AssertionError(f"{label} at ({x}, {z}) too close to mass ({dm:.2f}m < {min_mass_dist}m)")
        return dw, dm

    for i, wf in enumerate(backdrop["waterfalls"]):
        wx, _, wz = wf["pos"]
        assert_clear(f"waterfall[{i}]", wx, wz, min_walk_dist=10.0, min_mass_dist=10.0)
    for i, wm in enumerate(backdrop["windmills"]):
        wx, wz = wm["pos"]
        assert_clear(f"windmill[{i}]", wx, wz, min_walk_dist=14.0, min_mass_dist=14.0, forbid_ground=True)
    for i, oh in enumerate(backdrop["outer_houses"]):
        ox, _, oz = oh["pos"]
        assert_clear(f"outer_house[{i}]", ox, oz, min_walk_dist=12.0, min_mass_dist=12.0, forbid_ground=True)
    for i, cl in enumerate(backdrop["cliffs"]):
        cx, _, cz = cl["pos"]
        assert_clear(f"cliff[{i}]", cx, cz, min_walk_dist=4.5, min_mass_dist=4.5)

    grove = backdrop["inner_grove_pts"]
    if not (50 <= len(grove) <= 64):
        raise AssertionError(f"Expected 50-64 inner_grove_pts, got {len(grove)}")
    allowed_palettes = {"Emerald", "ApricotGolden", "Blossom"}
    prop_pts = [(float(p["pos"][0]), float(p["pos"][2])) for b in (urban_props or {}).values() for p in b]
    baked_trees = [
        (sum(q[0] for q in s["top"]) / len(s["top"]), sum(q[2] for q in s["top"]) / len(s["top"]))
        for s in oracle.baked["solids"]
        if s["kind"] == "tree"
    ]
    grove_xz: list[tuple[float, float]] = []
    for i, ig in enumerate(grove):
        if ig.get("arch") not in allowed_palettes:
            raise AssertionError(f"inner_grove[{i}] palette '{ig.get('arch')}' not in {sorted(allowed_palettes)}")
        gx, gy, gz = float(ig["pos"][0]), float(ig["pos"][1]), float(ig["pos"][2])
        if gy < 0.80:
            raise AssertionError(f"inner_grove[{i}] at ({gx}, {gz}) below ground_y=0.80m ({gy:.2f}m)")
        assert_clear(f"inner_grove[{i}]", gx, gz, min_walk_dist=2.4, min_mass_dist=3.6)
        if oracle.doors and min(math.hypot(gx - dx, gz - dz) for dx, dz in oracle.doors) < 2.6:
            raise AssertionError(f"inner_grove[{i}] at ({gx}, {gz}) < 2.6m from door")
        if prop_pts:
            dp = min(math.hypot(gx - px, gz - pz) for px, pz in prop_pts)
            if dp < 3.0:
                raise AssertionError(f"inner_grove[{i}] at ({gx}, {gz}) too close to urban_prop ({dp:.2f}m < 3.0m)")
        if baked_trees:
            dbt = min(math.hypot(gx - tx, gz - tz) for tx, tz in baked_trees)
            if dbt < 4.0:
                raise AssertionError(f"inner_grove[{i}] at ({gx}, {gz}) too close to baked tree ({dbt:.2f}m < 4.0m)")
        for j, (ox, oz) in enumerate(grove_xz):
            d_nn = math.hypot(gx - ox, gz - oz)
            if d_nn < 6.5:
                raise AssertionError(f"inner_grove[{i}] & [{j}] too close ({d_nn:.2f}m < 6.5m)")
        if any(_pt_in_poly(gx, gz, wp) for wp in oracle.water_polys):
            raise AssertionError(f"inner_grove[{i}] at ({gx}, {gz}) is inside water")
        grove_xz.append((gx, gz))

    for i, seg in enumerate(backdrop["scenic_curtain_walls"]):
        ax, _, az = seg[0]
        bx, _, bz = seg[1]
        dw = min(_poly_seg_dist(p, ax, az, bx, bz) for p in oracle.walk_like_polys)
        if dw < 3.0:
            raise AssertionError(f"scenic_curtain_walls[{i}] overlaps/clips walk ({dw:.2f}m)")
        lot_polys = [_poly_xz(s["top"]) for s in oracle.baked["solids"] if s["kind"] == "mass" and s["plan_id"].startswith("Lot_")]
        dl = min(_poly_seg_dist(p, ax, az, bx, bz) for p in lot_polys)
        if dl < 3.0:
            raise AssertionError(f"scenic_curtain_walls[{i}] clips building lot ({dl:.2f}m)")

    sx, _, sz = backdrop["sailboat"]["pos"]
    if not any(_pt_in_poly(sx, sz, wp) for wp in oracle.water_polys):
        raise AssertionError(f"sailboat ({sx}, {sz}) is not inside water polygon")
    assert_clear("sailboat", sx, sz, min_walk_dist=6.0, min_mass_dist=10.0)


def build_kit() -> tuple[dict[str, Any], dict[str, float]]:
    slice_kit = json.loads(SLICE_KIT_PATH.read_text())
    town = json.loads(TOWN_PLAN_PATH.read_text())
    baked = json.loads(TOWN_BAKED_PATH.read_text())
    oracle = SpatialOracle(baked)

    for pid in PLAZA_PLAN_IDS + BRIDGE_PLAN_IDS + SHORE_RAMP_PLAN_IDS:
        if pid not in oracle.walks and not any(s["plan_id"] == pid for s in baked["solids"]):
            raise AssertionError(f"Missing referenced plan_id in baked: {pid}")

    materials = dict(slice_kit["materials"])
    materials["house_trim_atlas"] = "res://assets/materials/maro_clean/mat_house_trim_atlas.tres"

    house_overrides = _build_house_overrides(town, baked)
    if len(house_overrides) != 54:
        raise AssertionError(f"Expected 54 house_overrides, got {len(house_overrides)}")
    for pid, ov in house_overrides.items():
        if ov["archetype"] == "house_2f_a" and ov["district"] not in ("market_district", "garden_park"):
            raise AssertionError(f"Shop awning house_2f_a leaked outside market/harbor: {pid} in {ov['district']}")
    terra_count = sum(1 for v in house_overrides.values() if v["archetype"] in TERRACOTTA_ARCHETYPES)
    terra_ratio = terra_count / len(house_overrides)
    if not (0.65 <= terra_ratio <= 0.75):
        raise AssertionError(f"Terracotta roof ratio {terra_ratio:.3f} outside [0.65, 0.75]")

    urban_props, prop_summary = _build_urban_props(oracle)
    backdrop = _build_backdrop(oracle, slice_kit, urban_props)

    kit = {
        "version": "4.4-town",
        "mode": "town",
        "materials": materials,
        "shaders": dict(slice_kit["shaders"]),
        "textures": dict(slice_kit["textures"]),
        "plaza_plan_ids": PLAZA_PLAN_IDS,
        "plaza_medallion_anchor": {
            "plan_id": "Plaza_AstrolabeFountain",
            "trigger_walk_id": "central_compass_plaza_w",
            "fountain_y": 5.2,
        },
        "bridge_plan_ids": BRIDGE_PLAN_IDS,
        "shore_ramp_plan_ids": SHORE_RAMP_PLAN_IDS,
        "fence_contexts": FENCE_CONTEXTS,
        "house_catalog": HOUSE_CATALOG,
        "house_overrides": house_overrides,
        "district_palettes": DISTRICT_PALETTES,
        "gate_kit": dict(GATE_KIT),
        "hero_assets": dict(HERO_ASSETS),
        "props": dict(slice_kit["props"]),
        "urban_props": urban_props,
        "backdrop": backdrop,
        "tree_scales": dict(slice_kit["tree_scales"]),
    }
    return kit, prop_summary


def main() -> int:
    kit, summary = build_kit()
    OUT_KIT_PATH.write_text(json.dumps(kit, indent=2) + "\n")
    counts = {k: len(v) for k, v in kit["urban_props"].items()}
    grove = kit["backdrop"]["inner_grove_pts"]
    terra_count = sum(1 for v in kit["house_overrides"].values() if v["archetype"] in TERRACOTTA_ARCHETYPES)
    slate_count = len(kit["house_overrides"]) - terra_count
    print(
        f"PASS: wrote {OUT_KIT_PATH.relative_to(ROOT)} | "
        f"house_overrides={len(kit['house_overrides'])}/54 (terra={terra_count}, slate={slate_count}) | "
        f"inner_grove_pts={len(grove)} | "
        f"urban_props={counts} (blocking={int(summary['blocking_count'])}) | "
        f"min_clear(lane={summary['blocking_min_lane']:.2f}m, exit={summary['blocking_min_exit']:.2f}m, "
        f"landing={summary['blocking_min_landing']:.2f}m, door={summary['blocking_min_door']:.2f}m, "
        f"obs={summary['blocking_min_obstacle']:.2f}m)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
