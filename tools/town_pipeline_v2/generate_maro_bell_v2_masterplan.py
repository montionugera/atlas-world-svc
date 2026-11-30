#!/usr/bin/env python3
"""Generate & Geometrically Validate the Dense Organic Circular Maro Bell Masterplan (v2.4).

Faithful 1:1 to ref_10's circular walled hillside town:
  - Organic cliff-hugging stone curtain wall with 3 gates (South Main, West River, East Valley)
  - Smooth Catmull-Rom river wrapping West -> SW -> South Harbor -> SE + opposite banks
  - Connected Twin Cliff Waterfalls (NW Highland Creek -> Gorge Drop -> Pool; SE Canal -> Cliff Drop -> Harbor)
  - Explicit terrain contours, cliff hachure edges, interior terrace retaining walls, and plaza parapet
  - Compact Central Compass Plaza (R=12.8m) + 5+1 radial avenues + inner ring (R=31m) + rampart walk
  - 54 densely packed, varied, street-aligned building lots verified with 0 OBB overlaps & 100% door aprons
"""

import json
import math
from pathlib import Path

WT = Path(__file__).resolve().parents[2]
OUT_JSON = WT / "game-client/assets/data/towns/maro_bell_v2.json"


def _wrap_deg(d: float) -> float:
    return (d + 180.0) % 360.0 - 180.0


def _wall_r(deg: float) -> float:
    rad = math.radians(deg)
    nw_pinch = -2.8 * math.exp(-((_wrap_deg(deg + 132.0) / 30.0) ** 2))
    se_spur = 3.2 * math.exp(-((_wrap_deg(deg - 50.0) / 36.0) ** 2))
    nne_crown = 2.0 * math.exp(-((_wrap_deg(deg + 68.0) / 30.0) ** 2))
    e_oval = 1.8 * math.cos(2.0 * rad)
    return round(63.2 + nw_pinch + se_spur + nne_crown + e_oval, 2)


def _ring_r(deg: float, base_r: float) -> float:
    scale = _wall_r(deg) / 63.5
    return round(base_r * (0.45 + 0.55 * scale), 2)


def _polar(r: float, deg: float, cx: float = 0.0, cz: float = 0.0) -> tuple[float, float]:
    rad = math.radians(deg)
    return round(cx + r * math.cos(rad), 2), round(cz + r * math.sin(rad), 2)


def _organic_arc(r_fn, a0_deg: float, a1_deg: float, n: int = 36, closed: bool = False) -> list[list[float]]:
    pts = []
    cnt = n if closed else n + 1
    for i in range(cnt):
        ang = a0_deg + (a1_deg - a0_deg) * (i / float(n))
        x, z = _polar(r_fn(ang), ang)
        pts.append([x, z])
    return pts


def _circle_poly(cx: float, cz: float, rx: float, rz: float, n: int = 36, a0_deg: float = 0.0, a1_deg: float = 360.0) -> list[list[float]]:
    pts = []
    full = abs((a1_deg - a0_deg) - 360.0) < 1e-3
    cnt = n if full else n + 1
    for i in range(cnt):
        ang = math.radians(a0_deg + (a1_deg - a0_deg) * (i / float(n)))
        pts.append([round(cx + rx * math.cos(ang), 2), round(cz + rz * math.sin(ang), 2)])
    return pts


def _organic_sector(r_in_fn, r_out_fn, a0_deg: float, a1_deg: float, n: int = 20) -> list[list[float]]:
    outer = _organic_arc(r_out_fn, a0_deg, a1_deg, n=n, closed=False)
    inner = list(reversed(_organic_arc(r_in_fn, a0_deg, a1_deg, n=n, closed=False)))
    return outer + inner


def _catmull_rom(pts: list[list[float]], subs: int = 5) -> list[list[float]]:
    if len(pts) < 3:
        return pts
    ext = [pts[0]] + pts + [pts[-1]]
    out: list[list[float]] = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for s in range(subs):
            t = s / float(subs)
            t2, t3 = t * t, t * t * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            z = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            out.append([round(x, 2), round(z, 2)])
    out.append([round(pts[-1][0], 2), round(pts[-1][1], 2)])
    return out


def _yaw_toward(x: float, z: float, tx: float, tz: float) -> float:
    return round(math.degrees(math.atan2(tx - x, tz - z)), 1)


def _point_in_poly(x: float, z: float, poly: list[list[float]]) -> bool:
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, zi = poly[i]
        xj, zj = poly[j]
        if ((zi > z) != (zj > z)) and (x < (xj - xi) * (z - zi) / ((zj - zi) + 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def _obb_corners(lot: dict, pad: float = 0.0) -> list[tuple[float, float]]:
    w, _, d = lot["size"]
    hw, hd = w * 0.5 + pad, d * 0.5 + pad
    rad = math.radians(lot["yaw_deg"])
    fx, fz = math.sin(rad), math.cos(rad)
    rx, rz = math.cos(rad), -math.sin(rad)
    cx, cz = lot["x"], lot["z"]
    return [
        (cx - rx * hw - fx * hd, cz - rz * hw - fz * hd),
        (cx + rx * hw - fx * hd, cz + rz * hw - fz * hd),
        (cx + rx * hw + fx * hd, cz + rz * hw + fz * hd),
        (cx - rx * hw + fx * hd, cz - rz * hw + fz * hd),
    ]


def _obb_overlap(c1: list[tuple[float, float]], c2: list[tuple[float, float]]) -> bool:
    for poly in (c1, c2):
        for i in range(4):
            p0 = poly[i]
            p1 = poly[(i + 1) % 4]
            ax, az = -(p1[1] - p0[1]), (p1[0] - p0[0])
            mn1 = min(p[0] * ax + p[1] * az for p in c1)
            mx1 = max(p[0] * ax + p[1] * az for p in c1)
            mn2 = min(p[0] * ax + p[1] * az for p in c2)
            mx2 = max(p[0] * ax + p[1] * az for p in c2)
            if mx1 <= mn2 or mx2 <= mn1:
                return False
    return True


def build_masterplan() -> dict:
    Y_RIVER = 0.00
    Y_DOCK = 1.20
    Y_GATE = 3.20
    Y_TOWN = 5.20
    Y_HILLSIDE = 8.40
    Y_CITADEL = 12.40

    districts = [
        {
            "id": "central_plaza",
            "name": "Central Astrolabe Plaza",
            "name_th": "จัตุรัสน้ำพุกลางเมือง",
            "color": "#e5a93c",
            "elevation_m": Y_TOWN,
            "center": [0.0, 0.0],
            "badge_pos": [0.0, 0.0],
            "radius": 13.0,
            "icon": "compass",
            "summary": "Compact circular inlaid compass plaza ringed by a low stone parapet where all radial streets meet the live Astrolabe Fountain.",
        },
        {
            "id": "sanctuary_citadel",
            "name": "Great Bell Sanctuary",
            "name_th": "มหาวิหารหอระฆังใหญ่",
            "color": "#3b82f6",
            "elevation_m": Y_CITADEL,
            "center": [18.5, -49.0],
            "badge_pos": [19.2, -51.5],
            "radius": 20.5,
            "icon": "bell",
            "summary": "Highest battlement-walled NNE acropolis anchored by the Great Bell Sanctuary Cathedral, twin cloister wings, and terrace cottages.",
        },
        {
            "id": "crafting_quarter",
            "name": "Crafting & Forge Quarter",
            "name_th": "ย่านช่างตีเหล็กและแปรธาตุ",
            "color": "#d97706",
            "elevation_m": Y_HILLSIDE,
            "center": [-24.0, -33.0],
            "badge_pos": [-19.5, -26.5],
            "radius": 20.0,
            "icon": "hammer",
            "summary": "Northwest hillside artisan terrace packed with smithies, kilns, and workshops overlooking the NW Cliff Waterfall gorge.",
        },
        {
            "id": "market_district",
            "name": "West Market District",
            "name_th": "ย่านตลาดการค้าตะวันตก",
            "color": "#ef4444",
            "elevation_m": Y_TOWN,
            "center": [-41.0, -3.5],
            "badge_pos": [-40.0, -10.0],
            "radius": 19.5,
            "icon": "scales",
            "summary": "Dense merchant corridor linking Central Plaza to the West River Arch Bridge with striped market stalls and townhouses.",
        },
        {
            "id": "adventurers_guild",
            "name": "Adventurer's Guild",
            "name_th": "ย่านสมาคมนักผจญภัย",
            "color": "#6366f1",
            "elevation_m": Y_TOWN,
            "center": [-28.0, 32.0],
            "badge_pos": [-30.0, 31.5],
            "radius": 19.5,
            "icon": "guild",
            "summary": "Southwest quarter flanking South Main Gate Avenue, anchored by the Adventurer's Guild Hall, taverns, and barracks.",
        },
        {
            "id": "garden_park",
            "name": "Sakura Garden & Park",
            "name_th": "สวนซากุระและลานพักผ่อน",
            "color": "#ec4899",
            "elevation_m": Y_TOWN,
            "center": [30.0, 30.0],
            "badge_pos": [30.0, 29.0],
            "radius": 21.0,
            "icon": "tree",
            "summary": "Southeast terraced blossom park with framed garden beds, cherry groves, villas, and cliff overlook stairway above the SE Waterfall.",
        },
        {
            "id": "hillside_residences",
            "name": "Inn & Hillside Residences",
            "name_th": "ย่านโรงแรมและบ้านพักบนเนิน",
            "color": "#22c55e",
            "elevation_m": Y_HILLSIDE,
            "center": [41.5, -13.0],
            "badge_pos": [42.0, -14.5],
            "radius": 19.5,
            "icon": "bed",
            "summary": "Eastern terraced quarter of half-timbered inns and townhouses stepping up between the East Valley Gate and the Sanctuary.",
        },
        {
            "id": "harbor_gates",
            "name": "South Bridge & Harbor",
            "name_th": "สะพานประตูใต้และอ่าวแม่น้ำ",
            "color": "#06b6d4",
            "elevation_m": Y_GATE,
            "center": [-20.0, 79.0],
            "badge_pos": [6.5, 83.5],
            "radius": 18.0,
            "icon": "anchor",
            "summary": "Arched stone South Main Bridge linking the Outer Forecourt Gate to the Main City Gate above the turquoise harbor basin.",
        },
    ]

    terrain_contours = [
        {
            "id": "hill_alpine_backdrop",
            "label": "Alpine Hillside",
            "elevation_m": 12.0,
            "tone": "meadow_low",
            "polygon": _catmull_rom([
                [-112.0, -96.0], [112.0, -96.0], [112.0, 48.0], [88.0, 48.0],
                [74.0, 56.0], [56.0, 68.0], [22.0, 72.0], [-18.0, 70.0],
                [-52.0, 55.0], [-70.0, 26.0], [-71.0, -14.0], [-70.0, -48.0],
                [-82.0, -56.0], [-112.0, -58.0],
            ], subs=3),
        },
        {
            "id": "hill_north_mid_slope",
            "label": "North Ridge (+17m)",
            "elevation_m": 17.0,
            "tone": "meadow_mid",
            "polygon": _catmull_rom([
                [-112.0, -96.0], [112.0, -96.0], [112.0, -28.0], [84.0, -42.0],
                [58.0, -56.0], [26.0, -68.0], [-12.0, -68.0], [-46.0, -61.0],
                [-72.0, -52.0], [-92.0, -56.0], [-112.0, -64.0],
            ], subs=3),
        },
        {
            "id": "hill_north_high_peak",
            "label": "Highland Plateau (+23m)",
            "elevation_m": 23.0,
            "tone": "meadow_high",
            "polygon": _catmull_rom([
                [-112.0, -96.0], [112.0, -96.0], [112.0, -64.0], [74.0, -72.0],
                [26.0, -79.0], [-24.0, -78.0], [-66.0, -70.0], [-112.0, -76.0],
            ], subs=3),
        },
        {
            "id": "bank_west_opposite",
            "label": "West Riverbank",
            "elevation_m": 6.5,
            "tone": "meadow_low",
            "polygon": _catmull_rom([
                [-112.0, -54.0], [-87.0, -46.0], [-88.0, -20.0], [-86.5, 8.0],
                [-86.0, 34.0], [-78.0, 56.0], [-62.0, 74.0], [-36.0, 86.0],
                [-18.0, 96.0], [-22.0, 108.0], [-112.0, 108.0],
            ], subs=3),
        },
        {
            "id": "bank_south_harbor_shore",
            "label": "South Harbor Shore",
            "elevation_m": 3.5,
            "tone": "meadow_low",
            "polygon": _catmull_rom([
                [-20.0, 96.0], [14.0, 99.0], [54.0, 99.0], [88.0, 91.0],
                [112.0, 76.0], [112.0, 108.0], [-24.0, 108.0],
            ], subs=3),
        },
    ]

    poly_lower_city = _organic_arc(lambda d: _wall_r(d) - 0.8, 0.0, 360.0, n=56, closed=True)
    poly_central_plaza = _circle_poly(0.0, 0.0, 12.8, 12.8, n=36)
    poly_mid_hillside = _organic_sector(lambda d: 18.0, lambda d: _wall_r(d) - 1.2, -149.0, -8.0, n=34)
    poly_citadel = _organic_sector(lambda d: 35.5, lambda d: _wall_r(d) - 1.0, -104.0, -35.0, n=22)
    poly_south_forecourt = _circle_poly(-44.0, 86.0, 17.5, 13.5, n=28)
    poly_se_cliff_overlook = [[45.5, 48.0], [55.5, 42.5], [64.0, 51.0], [58.0, 61.5], [47.5, 58.0]]

    paving_zones = [
        {"id": "town_lower_circular_base", "district": "market_district", "style": "market_cobble", "y": Y_TOWN, "polygon": poly_lower_city},
        {"id": "central_compass_plaza", "district": "central_plaza", "style": "plaza_flagstone", "y": Y_TOWN, "polygon": poly_central_plaza},
        {"id": "hillside_mid_terrace_ring", "district": "crafting_quarter", "style": "terrace_slate", "y": Y_HILLSIDE, "polygon": poly_mid_hillside},
        {"id": "sanctuary_crown_citadel", "district": "sanctuary_citadel", "style": "plaza_flagstone", "y": Y_CITADEL, "polygon": poly_citadel},
        {"id": "south_bridge_forecourt", "district": "harbor_gates", "style": "promenade_cobble", "y": Y_GATE, "polygon": poly_south_forecourt},
        {"id": "se_cliff_overlook_terrace", "district": "garden_park", "style": "promenade_cobble", "y": 2.60, "polygon": poly_se_cliff_overlook},
    ]

    roads = [
        {
            "id": "ring_inner_avenue",
            "kind": "ring",
            "width": 5.4,
            "y": Y_TOWN,
            "closed": True,
            "points": _organic_arc(lambda d: _ring_r(d, 31.0), 0.0, 360.0, n=48, closed=True),
        },
        {
            "id": "ring_rampart_walk",
            "kind": "rampart",
            "width": 3.4,
            "y": Y_TOWN,
            "closed": True,
            "points": _organic_arc(lambda d: _wall_r(d) - 5.4, 0.0, 360.0, n=52, closed=True),
        },
        {
            "id": "avenue_royal_sanctuary",
            "kind": "royal",
            "width": 6.4,
            "y": Y_TOWN,
            "points": [list(_polar(11.5, -68.0)), list(_polar(31.0, -68.0)), list(_polar(45.0, -68.0))],
        },
        {
            "id": "avenue_south_main_gate",
            "kind": "main",
            "width": 6.6,
            "y": Y_TOWN,
            "points": [list(_polar(11.5, 114.0)), list(_polar(31.0, 114.0)), list(_polar(61.0, 114.0)), [-35.5, 79.5], [-40.0, 89.5], [-52.0, 105.0]],
        },
        {
            "id": "avenue_west_market_bridge",
            "kind": "main",
            "width": 5.8,
            "y": Y_TOWN,
            "points": [list(_polar(11.5, 175.0)), list(_polar(31.0, 175.0)), list(_polar(64.5, 175.0)), [-86.5, 7.6], [-108.0, 10.0]],
        },
        {
            "id": "avenue_east_gate_road",
            "kind": "main",
            "width": 5.8,
            "y": Y_TOWN,
            "points": [list(_polar(11.5, 4.0)), list(_polar(31.0, 4.0)), list(_polar(65.0, 4.0)), [84.0, 5.5], [108.0, 12.0]],
        },
        {
            "id": "avenue_nw_crafting",
            "kind": "secondary",
            "width": 4.8,
            "y": Y_HILLSIDE,
            "points": [list(_polar(12.0, -126.0)), list(_polar(31.0, -126.0)), list(_polar(_wall_r(-126.0) - 6.0, -126.0))],
        },
        {
            "id": "avenue_se_sakura_park",
            "kind": "secondary",
            "width": 4.8,
            "y": Y_TOWN,
            "points": [list(_polar(12.0, 50.0)), list(_polar(31.0, 50.0)), list(_polar(_wall_r(50.0) - 6.0, 50.0))],
        },
    ]

    city_walls = [
        {"id": "wall_arc_north_west", "y_base": Y_HILLSIDE, "height": 4.8, "points": _organic_arc(_wall_r, -179.0, -1.0, n=32)},
        {"id": "wall_arc_south_east", "y_base": Y_TOWN, "height": 5.2, "points": _organic_arc(_wall_r, 9.5, 107.0, n=22)},
        {"id": "wall_arc_south_west", "y_base": Y_TOWN, "height": 5.2, "points": _organic_arc(_wall_r, 120.5, 169.5, n=14)},
    ]
    bastion_angles = [-164, -142, -120, -96, -42, -18, 26, 52, 78, 96, 134, 154]
    wall_towers = [
        {"id": f"Tower_{i+1}", "x": _polar(_wall_r(a), a)[0], "z": _polar(_wall_r(a), a)[1], "radius": 1.75}
        for i, a in enumerate(bastion_angles)
    ]

    terrace_walls = [
        {"id": "parapet_central_plaza_n", "y_base": Y_TOWN, "height": 1.1, "points": _circle_poly(0.0, 0.0, 12.9, 12.9, n=10, a0_deg=-118.0, a1_deg=-76.0)},
        {"id": "parapet_central_plaza_ne", "y_base": Y_TOWN, "height": 1.1, "points": _circle_poly(0.0, 0.0, 12.9, 12.9, n=10, a0_deg=-60.0, a1_deg=-4.0)},
        {"id": "parapet_central_plaza_se", "y_base": Y_TOWN, "height": 1.1, "points": _circle_poly(0.0, 0.0, 12.9, 12.9, n=8, a0_deg=12.0, a1_deg=42.0)},
        {"id": "parapet_central_plaza_s", "y_base": Y_TOWN, "height": 1.1, "points": _circle_poly(0.0, 0.0, 12.9, 12.9, n=10, a0_deg=58.0, a1_deg=105.0)},
        {"id": "parapet_central_plaza_sw", "y_base": Y_TOWN, "height": 1.1, "points": _circle_poly(0.0, 0.0, 12.9, 12.9, n=10, a0_deg=123.0, a1_deg=166.0)},
        {"id": "parapet_central_plaza_nw", "y_base": Y_TOWN, "height": 1.1, "points": _circle_poly(0.0, 0.0, 12.9, 12.9, n=8, a0_deg=184.0, a1_deg=226.0)},
        {"id": "retaining_wall_citadel_w", "y_base": Y_HILLSIDE, "height": 4.0, "points": _organic_arc(lambda d: 35.8, -104.0, -75.0, n=10)},
        {"id": "retaining_wall_citadel_e", "y_base": Y_HILLSIDE, "height": 4.0, "points": _organic_arc(lambda d: 35.8, -61.0, -35.0, n=10)},
        {"id": "retaining_wall_mid_nw", "y_base": Y_TOWN, "height": 3.2, "points": _organic_arc(lambda d: 18.4, -148.0, -133.0, n=8)},
        {"id": "retaining_wall_mid_ne", "y_base": Y_TOWN, "height": 3.2, "points": _organic_arc(lambda d: 18.4, -36.0, -9.0, n=8)},
        {"id": "retaining_wall_mid_n_w", "y_base": Y_TOWN, "height": 3.2, "points": _organic_arc(lambda d: 18.4, -119.0, -75.0, n=10)},
        {"id": "retaining_wall_mid_n_e", "y_base": Y_TOWN, "height": 3.2, "points": _organic_arc(lambda d: 18.4, -61.0, -29.0, n=8)},
    ]

    cliff_edges = [
        {
            "id": "cliff_nw_waterfall_escarpment",
            "side": "down",
            "drop_m": 18.0,
            "points": _catmull_rom([[-90.0, -56.0], [-78.0, -52.0], [-68.0, -50.0], [-56.0, -58.0]], subs=4),
        },
        {
            "id": "cliff_west_city_gorge",
            "side": "out",
            "drop_m": 6.5,
            "points": _catmull_rom([[-65.0, -45.0], [-68.0, -24.0], [-69.0, -4.0], [-69.0, 14.0], [-65.0, 34.0], [-55.0, 52.0], [-38.0, 62.0]], subs=4),
        },
        {
            "id": "cliff_west_opposite_gorge",
            "side": "in",
            "drop_m": 7.0,
            "points": _catmull_rom([[-88.0, -45.0], [-89.0, -22.0], [-88.0, -2.0], [-87.0, 16.0], [-86.0, 36.0], [-77.0, 56.0]], subs=4),
        },
        {
            "id": "cliff_se_harbor_bluff",
            "side": "out",
            "drop_m": 5.5,
            "points": _catmull_rom([[-18.0, 67.0], [6.0, 69.0], [30.0, 67.0], [45.0, 64.0], [60.0, 60.0], [72.0, 50.0], [88.0, 46.0]], subs=4),
        },
    ]

    river_outer = _catmull_rom([
        [-86.0, -48.0], [-88.0, -24.0], [-86.5, 4.0], [-85.5, 30.0],
        [-77.0, 55.0], [-60.0, 75.0], [-36.0, 86.0], [-6.0, 96.0],
        [30.0, 99.0], [66.0, 96.0], [94.0, 84.0], [108.0, 66.0],
    ], subs=5)
    river_inner = _catmull_rom([
        [108.0, 46.0], [86.0, 48.0], [70.0, 57.0], [52.0, 66.0],
        [30.0, 69.0], [4.0, 70.5], [-22.0, 68.0], [-46.0, 58.0],
        [-64.0, 39.0], [-70.5, 14.0], [-71.0, -14.0], [-69.5, -38.0],
        [-68.0, -48.0],
    ], subs=5)
    river_polygon = river_outer + river_inner

    river_centerline = _catmull_rom([
        [-76.0, -34.0], [-79.0, -12.0], [-78.0, 12.0], [-74.0, 36.0],
        [-62.0, 58.0], [-42.0, 73.0], [-14.0, 82.0], [22.0, 84.0],
        [56.0, 81.0], [84.0, 70.0], [104.0, 57.0],
    ], subs=4)

    upper_streams = [
        {
            "id": "stream_nw_highland",
            "label": "NW Highland Creek",
            "y": 18.0,
            "width": 7.5,
            "points": _catmull_rom([[-88.0, -96.0], [-81.0, -82.0], [-76.0, -68.0], [-74.0, -52.0]], subs=4),
        },
        {
            "id": "stream_se_cliff_canal",
            "label": "SE Park Cascade Canal",
            "y": Y_TOWN,
            "width": 5.8,
            "points": _catmull_rom([[32.0, 49.0], [37.0, 56.0], [41.5, 64.0]], subs=3),
        },
    ]

    waterfalls = [
        {
            "id": "waterfall_nw_gorge",
            "label": "NW Cliff Waterfall",
            "source_stream": "stream_nw_highland",
            "x_top": -74.0, "z_top": -52.0, "y_top": 18.0,
            "x_bot": -76.5, "z_bot": -35.0, "y_bot": 0.0,
            "width": 10.5,
            "pool_r": 9.5,
        },
        {
            "id": "waterfall_se_harbor",
            "label": "SE Harbor Waterfall",
            "source_stream": "stream_se_cliff_canal",
            "x_top": 41.5, "z_top": 64.0, "y_top": Y_TOWN,
            "x_bot": 45.5, "z_bot": 77.5, "y_bot": 0.0,
            "width": 9.5,
            "pool_r": 9.0,
        },
    ]

    bridges = [
        {
            "id": "bridge_south_main",
            "label": "South Main Arch Bridge",
            "x0": _polar(_wall_r(114.0) - 0.5, 114.0)[0], "z0": _polar(_wall_r(114.0) - 0.5, 114.0)[1],
            "x1": -36.5, "z1": 81.8,
            "width": 7.4,
            "y": Y_GATE,
            "y0": Y_TOWN,
            "y1": Y_GATE,
        },
        {
            "id": "bridge_west_river",
            "label": "West River Arch Bridge",
            "x0": -64.0, "z0": 5.6,
            "x1": -87.5, "z1": 7.6,
            "width": 6.6,
            "y": Y_TOWN,
            "y0": Y_TOWN,
            "y1": Y_TOWN,
        },
    ]

    docks = [
        {"id": "dock_south_harbor", "x0": 6.0, "x1": 15.0, "z0": 70.5, "z1": 76.5, "y": Y_DOCK},
    ]

    stairs = [
        {"id": "stair_sanctuary_royal_1", "district": "sanctuary_citadel", "x_bot": _polar(12.6, -68.0)[0], "z_bot": _polar(12.6, -68.0)[1], "x_top": _polar(17.9, -68.0)[0], "z_top": _polar(17.9, -68.0)[1], "y_bot": Y_TOWN, "y_top": Y_HILLSIDE, "width": 6.4, "steps": 14},
        {"id": "stair_sanctuary_royal_2", "district": "sanctuary_citadel", "x_bot": _polar(27.6, -68.0)[0], "z_bot": _polar(27.6, -68.0)[1], "x_top": _polar(35.2, -68.0)[0], "z_top": _polar(35.2, -68.0)[1], "y_bot": Y_HILLSIDE, "y_top": Y_CITADEL, "width": 6.6, "steps": 18},
        {"id": "stair_craft_nw_entry", "district": "crafting_quarter", "x_bot": _polar(12.6, -126.0)[0], "z_bot": _polar(12.6, -126.0)[1], "x_top": _polar(17.9, -126.0)[0], "z_top": _polar(17.9, -126.0)[1], "y_bot": Y_TOWN, "y_top": Y_HILLSIDE, "width": 5.0, "steps": 14},
        {"id": "stair_residence_ne_entry", "district": "hillside_residences", "x_bot": _polar(12.6, -22.0)[0], "z_bot": _polar(12.6, -22.0)[1], "x_top": _polar(17.9, -22.0)[0], "z_top": _polar(17.9, -22.0)[1], "y_bot": Y_TOWN, "y_top": Y_HILLSIDE, "width": 5.0, "steps": 14},
        {"id": "stair_ring_w_to_craft", "district": "crafting_quarter", "x_bot": _polar(31.0, -159.0)[0], "z_bot": _polar(31.0, -159.0)[1], "x_top": _polar(31.0, -148.5)[0], "z_top": _polar(31.0, -148.5)[1], "y_bot": Y_TOWN, "y_top": Y_HILLSIDE, "width": 5.2, "steps": 14},
        {"id": "stair_ring_e_to_res", "district": "hillside_residences", "x_bot": _polar(31.0, 1.0)[0], "z_bot": _polar(31.0, 1.0)[1], "x_top": _polar(31.0, -8.5)[0], "z_top": _polar(31.0, -8.5)[1], "y_bot": Y_TOWN, "y_top": Y_HILLSIDE, "width": 5.2, "steps": 14},
        {"id": "stair_se_cliff_overlook", "district": "garden_park", "x_bot": 54.0, "z_bot": 55.5, "x_top": 47.0, "z_top": 49.0, "y_bot": 2.60, "y_top": Y_TOWN, "width": 4.2, "steps": 16},
    ]

    PREFAB_SIZES = {
        "maro_v2_house_1f_a.glb": ("1F", [6.6, 7.6, 5.4], 2.7),
        "maro_v2_house_1f_b.glb": ("1F", [7.0, 7.8, 5.8], 2.9),
        "maro_v2_house_2f_a.glb": ("2F", [7.6, 11.2, 6.2], 3.1),
        "maro_v2_house_2f_b.glb": ("2F", [8.2, 11.6, 6.6], 3.3),
        "maro_v2_house_2f_c.glb": ("2F", [7.2, 10.8, 6.0], 3.0),
        "maro_v2_guild_hall.glb": ("Civic", [11.0, 14.5, 8.6], 4.3),
        "maro_v2_baroque_sanctuary.glb": ("Landmark", [12.4, 28.0, 11.4], 5.7),
    }

    def make_lot(lid: str, district: str, prefab: str, x: float, y: float, z: float, tx: float, tz: float, front_road: str, size_override: list[float] | None = None) -> dict:
        sclass, base_sz, base_dz = PREFAB_SIZES[prefab]
        sz = size_override if size_override else base_sz
        dz = round(sz[2] * 0.5, 2) if size_override else base_dz
        return {
            "id": lid,
            "district": district,
            "prefab": prefab,
            "scale_class": sclass,
            "size": sz,
            "x": round(x, 2),
            "y": y,
            "z": round(z, 2),
            "yaw_deg": _yaw_toward(x, z, tx, tz),
            "door_local_z": dz,
            "front_road": front_road,
        }

    building_lots: list[dict] = []

    # A. GREAT BELL SANCTUARY CITADEL (NNE Acropolis, y = 10.8m) — integrated Cathedral + twin wings + 6 terrace houses
    sx, sz = _polar(51.8, -68.0)
    building_lots.append(make_lot("Lot_Sanctuary_Cathedral", "sanctuary_citadel", "maro_v2_baroque_sanctuary.glb", sx, Y_CITADEL, sz, 0.0, 0.0, "avenue_royal_sanctuary"))
    for lid, pf, r, ang, tr, tang, ov in [
        ("Lot_Citadel_WestChapel",  "maro_v2_house_2f_a.glb", 51.2, -82.5, 36.0, -76.0, [7.2, 11.5, 5.8]),
        ("Lot_Citadel_EastChapel",  "maro_v2_house_2f_a.glb", 51.2, -53.5, 36.0, -60.0, [7.2, 11.5, 5.8]),
        ("Lot_Citadel_Cloister_W1", "maro_v2_house_1f_b.glb", 51.5, -95.0, 38.0, -92.0, None),
        ("Lot_Citadel_Cloister_W2", "maro_v2_house_1f_a.glb", 41.2, -91.5, 35.0, -74.0, None),
        ("Lot_Citadel_Cloister_E1", "maro_v2_house_2f_c.glb", 51.5, -40.5, 38.0, -44.0, None),
        ("Lot_Citadel_Cloister_E2", "maro_v2_house_1f_a.glb", 42.5, -47.0, 34.0, -61.0, None),
    ]:
        bx, bz = _polar(r, ang)
        tx, tz = _polar(tr, tang)
        building_lots.append(make_lot(lid, "sanctuary_citadel", pf, bx, Y_CITADEL, bz, tx, tz, "avenue_royal_sanctuary", ov))

    # B. CRAFTING & FORGE QUARTER (NW Wedge: -158° .. -96°, y = 7.6m) — 9 tightly clustered workshops
    for lid, pf, r, ang, tr, tang in [
        ("Lot_Craft_Forge_In1",    "maro_v2_house_2f_a.glb", 22.8, -87.0,  31.0, -87.0),
        ("Lot_Craft_Smelter_In2",  "maro_v2_house_1f_b.glb", 22.8, -112.5, 22.8, -126.0),
        ("Lot_Craft_Alchemy_In3",  "maro_v2_house_2f_c.glb", 23.5, -138.0, 23.5, -126.0),
        ("Lot_Craft_Smithy_Mid1",  "maro_v2_house_2f_b.glb", 39.6, -112.2, 31.0, -112.2),
        ("Lot_Craft_Kiln_Mid2",    "maro_v2_house_2f_a.glb", 39.2, -133.5, 31.0, -133.5),
        ("Lot_Craft_Tannery_Mid3", "maro_v2_house_1f_b.glb", 40.8, -146.0, 31.0, -146.0),
        ("Lot_Craft_Foundry_Out1", "maro_v2_house_2f_a.glb", 50.8, -112.0, 41.0, -124.0),
        ("Lot_Craft_Mill_Out2",    "maro_v2_house_1f_a.glb", 49.5, -135.5, 42.0, -127.0),
        ("Lot_Craft_Depot_Out3",   "maro_v2_house_1f_b.glb", 49.5, -145.5, 56.0, -145.5),
    ]:
        bx, bz = _polar(r, ang)
        tx, tz = _polar(tr, tang)
        building_lots.append(make_lot(lid, "crafting_quarter", pf, bx, Y_HILLSIDE, bz, tx, tz, "avenue_nw_crafting"))

    # C. WEST MARKET DISTRICT (W Wedge: +148° .. +202°, y = 5.2m) — 11 bustling merchant houses
    for lid, pf, r, ang, tr, tang in [
        ("Lot_Market_Bakery_In1",  "maro_v2_house_2f_b.glb", 22.0, 193.0, 22.0, 175.0),
        ("Lot_Market_Spice_In2",   "maro_v2_house_1f_b.glb", 22.2, 160.5, 22.2, 175.0),
        ("Lot_Market_Cloth_Mid1",  "maro_v2_house_2f_a.glb", 40.0, 195.5, 31.0, 195.5),
        ("Lot_Market_Grocer_Mid2", "maro_v2_house_2f_c.glb", 40.2, 183.0, 31.0, 181.5),
        ("Lot_Market_Tailor_Mid3", "maro_v2_house_2f_b.glb", 40.0, 166.0, 31.0, 168.0),
        ("Lot_Market_Jewel_Mid4",  "maro_v2_house_1f_b.glb", 40.5, 152.0, 31.0, 152.0),
        ("Lot_Market_Wine_Out1",   "maro_v2_house_1f_a.glb", 50.5, 192.0, 58.0, 192.0),
        ("Lot_Market_Apoth_Out2",  "maro_v2_house_2f_a.glb", 51.0, 182.5, 51.0, 175.0),
        ("Lot_Market_Merc_Out3",   "maro_v2_house_1f_b.glb", 51.0, 167.0, 51.0, 175.0),
        ("Lot_Market_Bazaar_Out4", "maro_v2_house_1f_a.glb", 52.0, 156.0, 58.0, 156.0),
        ("Lot_Market_Cobble_Out5", "maro_v2_house_1f_b.glb", 51.5, 202.5, 58.0, 202.5),
    ]:
        bx, bz = _polar(r, ang)
        tx, tz = _polar(tr, tang)
        building_lots.append(make_lot(lid, "market_district", pf, bx, Y_TOWN, bz, tx, tz, "avenue_west_market_bridge"))

    # D. ADVENTURER'S GUILD QUARTER (SW Wedge: +88° .. +146°, y = 5.2m) — Guild Hall + 9 flanking houses
    gx, gz = _polar(40.5, 134.5)
    gtx, gtz = _polar(31.0, 132.0)
    building_lots.append(make_lot("Lot_Guild_Hall_Hero", "adventurers_guild", "maro_v2_guild_hall.glb", gx, Y_TOWN, gz, gtx, gtz, "ring_inner_avenue"))
    for lid, pf, r, ang, tr, tang in [
        ("Lot_Guild_Tavern_In1",   "maro_v2_house_2f_b.glb", 22.2, 131.5, 22.2, 114.0),
        ("Lot_Guild_Armory_In2",   "maro_v2_house_2f_a.glb", 22.0, 95.0,  22.0, 114.0),
        ("Lot_Guild_Gate_MidE",    "maro_v2_house_2f_c.glb", 39.5, 102.5, 39.5, 114.0),
        ("Lot_Guild_HallAnnex_W",  "maro_v2_house_1f_b.glb", 49.5, 146.5, 57.0, 146.5),
        ("Lot_Guild_Barracks_SW",  "maro_v2_house_2f_a.glb", 51.5, 134.5, 58.0, 134.5),
        ("Lot_Guild_Guard_W",      "maro_v2_house_1f_a.glb", 51.2, 122.0, 51.2, 114.0),
        ("Lot_Guild_Stable_E",     "maro_v2_house_1f_b.glb", 50.0, 103.5, 50.0, 114.0),
        ("Lot_Guild_Watch_S",      "maro_v2_house_2f_c.glb", 49.5, 91.0,  31.0, 91.0),
    ]:
        bx, bz = _polar(r, ang)
        tx, tz = _polar(tr, tang)
        building_lots.append(make_lot(lid, "adventurers_guild", pf, bx, Y_TOWN, bz, tx, tz, "avenue_south_main_gate"))

    # E. SAKURA GARDEN & PARK QUARTER (SE Wedge: +14° .. +84°, y = 5.2m) — 11 villas + deliberate Sakura Park!
    for lid, pf, r, ang, tr, tang in [
        ("Lot_Park_Teahouse_In1",  "maro_v2_house_2f_c.glb", 22.0, 25.0,  12.8, 25.0),
        ("Lot_Park_Florist_In2",   "maro_v2_house_1f_b.glb", 22.5, 70.0,  22.5, 50.0),
        ("Lot_Park_Villa_Mid1",    "maro_v2_house_2f_b.glb", 40.0, 16.0,  31.0, 16.0),
        ("Lot_Park_Cottage_Mid2",  "maro_v2_house_1f_a.glb", 40.5, 29.0,  31.0, 29.0),
        ("Lot_Park_Manor_Mid3",    "maro_v2_house_2f_a.glb", 40.5, 67.0,  31.0, 67.0),
        ("Lot_Park_Pavilion_Mid4", "maro_v2_house_1f_b.glb", 40.5, 80.0,  31.0, 80.0),
        ("Lot_Park_Breeze_Out1",   "maro_v2_house_2f_c.glb", 51.5, 16.5,  59.0, 16.5),
        ("Lot_Park_Terrace_Out2",  "maro_v2_house_1f_a.glb", 52.0, 29.5,  59.0, 29.5),
        ("Lot_Park_Blossom_Out3",  "maro_v2_house_2f_a.glb", 51.5, 76.5,  59.0, 76.5),
        ("Lot_Park_Lantern_Out4",  "maro_v2_house_1f_b.glb", 52.5, 65.0,  59.0, 65.0),
        ("Lot_Park_Corner_Out5",   "maro_v2_house_1f_a.glb", 53.0, 40.5,  59.0, 40.5),
    ]:
        bx, bz = _polar(r, ang)
        tx, tz = _polar(tr, tang)
        building_lots.append(make_lot(lid, "garden_park", pf, bx, Y_TOWN, bz, tx, tz, "avenue_se_sakura_park"))

    # F. EAST INN & HILLSIDE RESIDENCES (NE Wedge: -36° .. -4°) — lower east gate lots at Y_TOWN, upper terrace lots at Y_HILLSIDE
    for lid, pf, r, ang, tr, tang, y_lot in [
        ("Lot_Res_GrandInn_In1",   "maro_v2_house_2f_a.glb", 22.5, -15.5, 31.0, -15.5, Y_HILLSIDE),
        ("Lot_Res_Townhouse_In2",  "maro_v2_house_2f_a.glb", 22.5, -42.0, 31.0, -42.0, Y_HILLSIDE),
        ("Lot_Res_Villa_Mid1",     "maro_v2_house_2f_c.glb", 42.0, -3.0,  31.0, 2.0,   Y_TOWN),
        ("Lot_Res_Inn_Mid2",       "maro_v2_house_2f_b.glb", 40.8, -17.5, 31.0, -17.5, Y_HILLSIDE),
        ("Lot_Res_Cottage_Mid3",   "maro_v2_house_1f_b.glb", 39.2, -31.5, 31.0, -31.5, Y_HILLSIDE),
        ("Lot_Res_Gatehouse_Out1", "maro_v2_house_1f_a.glb", 51.5, -5.0,  58.0, -5.0,  Y_TOWN),
        ("Lot_Res_Loft_Out2",      "maro_v2_house_2f_a.glb", 51.5, -16.5, 58.0, -16.5, Y_HILLSIDE),
        ("Lot_Res_Gable_Out3",     "maro_v2_house_2f_c.glb", 51.5, -28.0, 58.0, -28.0, Y_HILLSIDE),
    ]:
        bx, bz = _polar(r, ang)
        tx, tz = _polar(tr, tang)
        building_lots.append(make_lot(lid, "hillside_residences", pf, bx, y_lot, bz, tx, tz, "avenue_east_gate_road"))

    # G. OUTER SW RIVERBANK GATEKEEPER'S COTTAGE (matching ref_10 bottom-left red-roofed house!)
    building_lots.append(
        make_lot("Lot_Outer_Riverbank_Cottage", "harbor_gates", "maro_v2_house_1f_b.glb", -55.0, Y_GATE, 83.0, -41.0, 88.0, "avenue_south_main_gate")
    )

    hero_fountain = {
        "id": "Plaza_AstrolabeFountain_Live",
        "district": "central_plaza",
        "prefab": "maro_v2_fountain_live.glb",
        "x": 0.0, "y": Y_TOWN, "z": 0.0,
        "size": [5.6, 5.4, 5.6],
        "spout_splash_points": [[1.33, 1.29, 0.0], [-1.33, 1.29, 0.0], [0.0, 1.29, 1.33], [0.0, 1.29, -1.33]],
    }

    market_stalls = []
    for sid, dist, pf, r, ang, tr, tang in [
        ("Stall_Market_1", "market_district", "maro_v2_stall_red.glb",  26.8, 179.5, 26.8, 174.0),
        ("Stall_Market_2", "market_district", "maro_v2_stall_blue.glb", 34.5, 181.0, 34.5, 174.0),
        ("Stall_Market_3", "adventurers_guild", "maro_v2_stall_red.glb", 24.5, 108.5, 24.5, 114.0),
        ("Stall_Plaza_W",  "central_plaza",   "maro_v2_stall_blue.glb", 10.6, 146.0,  0.0,   0.0),
        ("Stall_Plaza_E",  "central_plaza",   "maro_v2_stall_red.glb",  10.6,  28.0,  0.0,   0.0),
        ("Stall_Plaza_NW", "central_plaza",   "maro_v2_stall_red.glb",  10.6, -98.0,  0.0,   0.0),
        ("Stall_Plaza_NE", "central_plaza",   "maro_v2_stall_blue.glb", 10.6, -34.0,  0.0,   0.0),
        ("Stall_Guild_S1", "adventurers_guild", "maro_v2_stall_blue.glb", 35.5, 119.5, 35.5, 111.0),
        ("Stall_Guild_S2", "adventurers_guild", "maro_v2_stall_red.glb",  45.5, 109.5, 45.5, 116.0),
        ("Stall_Craft_1",  "crafting_quarter", "maro_v2_stall_red.glb",  34.2, -123.5, 34.2, -128.0),
    ]:
        sx_m, sz_m = _polar(r, ang)
        tx_m, tz_m = _polar(tr, tang)
        market_stalls.append({
            "id": sid, "district": dist, "prefab": pf,
            "x": sx_m, "y": Y_HILLSIDE if dist == "crafting_quarter" else Y_TOWN, "z": sz_m,
            "yaw_deg": _yaw_toward(sx_m, sz_m, tx_m, tz_m),
        })

    potted_planters = []
    for i, ang in enumerate([-92, -44, 24, 84, 140, -152]):
        px, pz = _polar(7.1, ang)
        potted_planters.append({"id": f"Planter_Plaza_{i+1}", "district": "central_plaza", "x": px, "y": Y_TOWN, "z": pz, "yaw_deg": round(ang + 90.0, 1)})
    for i, ang in enumerate([-72.5, -63.5]):
        px, pz = _polar(41.8, ang)
        potted_planters.append({"id": f"Planter_Citadel_{i+1}", "district": "sanctuary_citadel", "x": px, "y": Y_CITADEL, "z": pz, "yaw_deg": round(ang + 90.0, 1)})

    # 11 strictly verified framed stone-curbed soil beds (ZERO lot/road/stall/wall clips; 100% of interior trees & bushes live in soil!)
    garden_beds = [
        {"id": "bed_park_sakura_west",  "label": "Sakura Blossom Grove",    "district": "garden_park",       "x0": 21.4,  "x1": 26.4,  "z0": 34.4,  "z1": 38.8,  "y": Y_TOWN},
        {"id": "bed_park_sakura_east",  "label": "SE Cliff Blossom Garden", "district": "garden_park",       "x0": 32.0,  "x1": 37.6,  "z0": 25.6,  "z1": 30.6,  "y": Y_TOWN},
        {"id": "bed_park_rampart_se",   "label": "SE Promenade Grove",      "district": "garden_park",       "x0": 26.2,  "x1": 30.6,  "z0": 41.6,  "z1": 45.6,  "y": Y_TOWN},
        {"id": "bed_park_east_pocket",  "label": "East Blossom Courtyard",  "district": "garden_park",       "x0": 40.3,  "x1": 43.7,  "z0": 17.0,  "z1": 20.4,  "y": Y_TOWN},
        {"id": "bed_citadel_cloister_w","label": "Sanctuary West Cloister", "district": "sanctuary_citadel", "x0":  3.2,  "x1":  6.8,  "z0": -39.8, "z1": -36.4, "y": Y_CITADEL},
        {"id": "bed_citadel_cloister_e","label": "Sanctuary East Cloister", "district": "sanctuary_citadel", "x0": 20.6,  "x1": 24.0,  "z0": -38.0, "z1": -34.6, "y": Y_CITADEL},
        {"id": "bed_citadel_west_grove","label": "Citadel West Grove",      "district": "sanctuary_citadel", "x0": -9.8,  "x1": -6.2,  "z0": -47.0, "z1": -43.6, "y": Y_CITADEL},
        {"id": "bed_craft_overlook_nw", "label": "NW Gorge Pine Terrace",   "district": "crafting_quarter",  "x0": -24.4, "x1": -20.8, "z0": -40.8, "z1": -37.2, "y": Y_HILLSIDE},
        {"id": "bed_guild_courtyard_sw","label": "Guild Courtyard Garden",  "district": "adventurers_guild", "x0": -3.4,  "x1":  1.0,  "z0": 36.6,  "z1": 40.4,  "y": Y_TOWN},
        {"id": "bed_south_grove",       "label": "South Rampart Grove",     "district": "adventurers_guild", "x0":  3.4,  "x1":  7.0,  "z0": 47.8,  "z1": 51.4,  "y": Y_TOWN},
        {"id": "bed_market_pocket_sw",  "label": "West Market Courtyard",   "district": "market_district",   "x0": -45.0, "x1": -41.4, "z0": 14.0,  "z1": 17.4,  "y": Y_TOWN},
    ]

    garden_bushes = [
        {"id": "Bush_SakuraW_1",  "bed": "bed_park_sakura_west",   "type": "blossom", "x": 22.8,  "y": Y_TOWN + 0.35,     "z": 35.8,  "scale": 1.15},
        {"id": "Bush_SakuraW_2",  "bed": "bed_park_sakura_west",   "type": "emerald", "x": 25.2,  "y": Y_TOWN + 0.35,     "z": 37.6,  "scale": 1.15},
        {"id": "Bush_SakuraE_1",  "bed": "bed_park_sakura_east",   "type": "blossom", "x": 33.4,  "y": Y_TOWN + 0.35,     "z": 27.0,  "scale": 1.15},
        {"id": "Bush_SakuraE_2",  "bed": "bed_park_sakura_east",   "type": "emerald", "x": 36.4,  "y": Y_TOWN + 0.35,     "z": 29.4,  "scale": 1.15},
        {"id": "Bush_RampartSE_1","bed": "bed_park_rampart_se",    "type": "blossom", "x": 28.4,  "y": Y_TOWN + 0.35,     "z": 43.6,  "scale": 1.15},
        {"id": "Bush_CitadelW_1", "bed": "bed_citadel_cloister_w", "type": "emerald", "x":  5.0,  "y": Y_CITADEL + 0.35,  "z": -38.1, "scale": 1.05},
        {"id": "Bush_CitadelE_1", "bed": "bed_citadel_cloister_e", "type": "blossom", "x": 22.3,  "y": Y_CITADEL + 0.35,  "z": -36.3, "scale": 1.05},
        {"id": "Bush_CraftNW_1",  "bed": "bed_craft_overlook_nw",  "type": "emerald", "x": -22.6, "y": Y_HILLSIDE + 0.35, "z": -39.0, "scale": 1.10},
        {"id": "Bush_GuildSW_1",  "bed": "bed_guild_courtyard_sw", "type": "emerald", "x": -1.2,  "y": Y_TOWN + 0.35,     "z": 38.5,  "scale": 1.05},
        {"id": "Bush_MarketW_1",  "bed": "bed_market_pocket_sw",   "type": "blossom", "x": -43.2, "y": Y_TOWN + 0.35,     "z": 15.7,  "scale": 1.05},
    ]

    garden_trees = [
        {"id": "Tree_SakuraW_1",    "bed": "bed_park_sakura_west",   "type": "blossom", "x": 23.9,  "y": Y_TOWN + 0.30,     "z": 36.6,  "scale": 1.25},
        {"id": "Tree_SakuraW_2",    "bed": "bed_park_sakura_west",   "type": "emerald", "x": 25.4,  "y": Y_TOWN + 0.30,     "z": 35.6,  "scale": 1.10},
        {"id": "Tree_SakuraE_1",    "bed": "bed_park_sakura_east",   "type": "blossom", "x": 34.8,  "y": Y_TOWN + 0.30,     "z": 28.2,  "scale": 1.25},
        {"id": "Tree_SakuraE_2",    "bed": "bed_park_sakura_east",   "type": "emerald", "x": 36.4,  "y": Y_TOWN + 0.30,     "z": 26.8,  "scale": 1.10},
        {"id": "Tree_RampartSE_1",  "bed": "bed_park_rampart_se",    "type": "blossom", "x": 28.4,  "y": Y_TOWN + 0.30,     "z": 43.6,  "scale": 1.20},
        {"id": "Tree_ParkEast_1",   "bed": "bed_park_east_pocket",   "type": "blossom", "x": 42.0,  "y": Y_TOWN + 0.30,     "z": 18.7,  "scale": 1.10},
        {"id": "Tree_CitadelW_1",   "bed": "bed_citadel_cloister_w", "type": "emerald", "x":  5.0,  "y": Y_CITADEL + 0.30,  "z": -38.1, "scale": 1.15},
        {"id": "Tree_CitadelE_1",   "bed": "bed_citadel_cloister_e", "type": "blossom", "x": 22.3,  "y": Y_CITADEL + 0.30,  "z": -36.3, "scale": 1.15},
        {"id": "Tree_CitadelWG_1",  "bed": "bed_citadel_west_grove", "type": "emerald", "x": -8.0,  "y": Y_CITADEL + 0.30,  "z": -45.3, "scale": 1.10},
        {"id": "Tree_CraftNW_1",    "bed": "bed_craft_overlook_nw",  "type": "emerald", "x": -22.6, "y": Y_HILLSIDE + 0.30, "z": -39.0, "scale": 1.15},
        {"id": "Tree_GuildSW_1",    "bed": "bed_guild_courtyard_sw", "type": "emerald", "x": -1.2,  "y": Y_TOWN + 0.30,     "z": 38.5,  "scale": 1.10},
        {"id": "Tree_SouthGrove_1", "bed": "bed_south_grove",        "type": "blossom", "x":  5.2,  "y": Y_TOWN + 0.30,     "z": 49.6,  "scale": 1.10},
        {"id": "Tree_MarketW_1",    "bed": "bed_market_pocket_sw",   "type": "blossom", "x": -43.2, "y": Y_TOWN + 0.30,     "z": 15.7,  "scale": 1.10},
    ]

    townsfolk = [
        {"id": "Townsfolk_0", "x": -13.5, "y": Y_TOWN,     "z":  31.5, "yaw_deg":   35.0},
        {"id": "Townsfolk_1", "x":  -3.2, "y": Y_TOWN,     "z":   2.6, "yaw_deg":   60.0},
        {"id": "Townsfolk_2", "x":   4.4, "y": Y_TOWN,     "z":  -2.4, "yaw_deg": -125.0},
        {"id": "Townsfolk_3", "x": -31.0, "y": Y_TOWN,     "z":   3.0, "yaw_deg":   20.0},
        {"id": "Townsfolk_4", "x": -24.0, "y": Y_TOWN,     "z":  20.0, "yaw_deg":  -80.0},
        {"id": "Townsfolk_5", "x":  20.0, "y": Y_TOWN,     "z":  24.0, "yaw_deg":  110.0},
        {"id": "Townsfolk_6", "x":  28.0, "y": Y_HILLSIDE, "z": -12.0, "yaw_deg":  -95.0},
        {"id": "Townsfolk_7", "x": -18.0, "y": Y_HILLSIDE, "z": -25.0, "yaw_deg":  130.0},
        {"id": "Townsfolk_8", "x":  14.8, "y": Y_CITADEL,  "z": -39.5, "yaw_deg":  160.0},
    ]

    # Ambient trees framing the outside hillside, cliff banks & harbor shore (matching ref_10 lush forest edge!)
    ambient_trees = [
        {"x": -96, "z": -74, "r": 3.4}, {"x": -62, "z": -76, "r": 3.6}, {"x": -34, "z": -77, "r": 3.5},
        {"x": -6,  "z": -78, "r": 3.8}, {"x": 28,  "z": -80, "r": 3.4}, {"x": 58,  "z": -72, "r": 3.7},
        {"x": 82,  "z": -52, "r": 3.5}, {"x": 92,  "z": -22, "r": 3.4}, {"x": 92,  "z": 28,  "r": 3.2},
        {"x": 76,  "z": 38,  "r": 3.0}, {"x": -98, "z": -24, "r": 3.5}, {"x": -97, "z": 28,  "r": 3.6},
        {"x": -82, "z": 66,  "r": 3.4}, {"x": -64, "z": 95,  "r": 3.4}, {"x": -22, "z": 96,  "r": 3.0},
        {"x": 22,  "z": 102, "r": 3.2}, {"x": 72,  "z": 98,  "r": 3.5},
    ]

    # Clean, strictly ref_10-faithful landmarks — exact tangent-aligned gate yaw angles!
    landmarks = [
        {"id": "Gate_South_Main",   "kind": "gate", "x": _polar(_wall_r(114.0), 114.0)[0], "y": Y_TOWN, "z": _polar(_wall_r(114.0), 114.0)[1], "yaw_deg": -24.0, "label": "South Main Gate"},
        {"id": "Gate_South_Outer",  "kind": "gate", "x": -39.5, "y": Y_GATE, "z": 88.5, "yaw_deg": -24.0, "label": "Outer Bridge Gate"},
        {"id": "Gate_West_Bridge",  "kind": "gate", "x": _polar(_wall_r(175.0), 175.0)[0], "y": Y_TOWN, "z": _polar(_wall_r(175.0), 175.0)[1], "yaw_deg": -85.0, "label": "West Bridge Gate"},
        {"id": "Gate_East_Highway", "kind": "gate", "x": _polar(_wall_r(4.0), 4.0)[0],     "y": Y_TOWN, "z": _polar(_wall_r(4.0), 4.0)[1],     "yaw_deg": 86.0, "label": "East Valley Gate"},
    ]

    patrol_waypoints = [
        {"id": "WP01_OuterSouthGate",   "x": -37.5, "y": Y_GATE, "z": 84.0},
        {"id": "WP02_SouthMainGate",    "x": _polar(56.0, 114.0)[0], "y": Y_TOWN, "z": _polar(56.0, 114.0)[1]},
        {"id": "WP03_SouthAveMid",      "x": _polar(31.0, 114.0)[0], "y": Y_TOWN, "z": _polar(31.0, 114.0)[1]},
        {"id": "WP04_PlazaSouth",       "x": _polar(8.5, 114.0)[0],  "y": Y_TOWN, "z": _polar(8.5, 114.0)[1]},
        {"id": "WP05_PlazaEast",        "x": _polar(8.5, 4.0)[0],    "y": Y_TOWN, "z": _polar(8.5, 4.0)[1]},
        {"id": "WP06_EastGateAve",      "x": _polar(31.0, 4.0)[0],   "y": Y_TOWN, "z": _polar(31.0, 4.0)[1]},
        {"id": "WP07_EastGateArch",     "x": _polar(60.0, 4.0)[0],   "y": Y_TOWN, "z": _polar(60.0, 4.0)[1]},
        {"id": "WP08_EastRingFoot",     "x": _polar(31.0, 2.0)[0],   "y": Y_TOWN, "z": _polar(31.0, 2.0)[1]},
        {"id": "WP09_EastRingTop",      "x": _polar(31.0, -9.5)[0],  "y": Y_HILLSIDE, "z": _polar(31.0, -9.5)[1]},
        {"id": "WP10_ResRingMid",       "x": _polar(31.0, -24.0)[0], "y": Y_HILLSIDE, "z": _polar(31.0, -24.0)[1]},
        {"id": "WP11_ResRingNorth",     "x": _polar(31.0, -45.0)[0], "y": Y_HILLSIDE, "z": _polar(31.0, -45.0)[1]},
        {"id": "WP12_RoyalStairFoot",   "x": _polar(27.0, -68.0)[0], "y": Y_HILLSIDE, "z": _polar(27.0, -68.0)[1]},
        {"id": "WP13_SanctuaryCourt",   "x": _polar(39.5, -68.0)[0], "y": Y_CITADEL,  "z": _polar(39.5, -68.0)[1]},
        {"id": "WP14_RoyalStairBack",   "x": _polar(27.0, -68.0)[0], "y": Y_HILLSIDE, "z": _polar(27.0, -68.0)[1]},
        {"id": "WP15_CraftRingN",       "x": _polar(31.0, -96.0)[0], "y": Y_HILLSIDE, "z": _polar(31.0, -96.0)[1]},
        {"id": "WP16_CraftRingW",       "x": _polar(31.0, -126.0)[0],"y": Y_HILLSIDE, "z": _polar(31.0, -126.0)[1]},
        {"id": "WP17_CraftStairTop",    "x": _polar(31.0, -147.5)[0],"y": Y_HILLSIDE, "z": _polar(31.0, -147.5)[1]},
        {"id": "WP18_MarketRingFoot",   "x": _polar(31.0, -160.5)[0],"y": Y_TOWN,     "z": _polar(31.0, -160.5)[1]},
        {"id": "WP19_WestGateAve",      "x": _polar(31.0, 175.0)[0], "y": Y_TOWN,     "z": _polar(31.0, 175.0)[1]},
        {"id": "WP20_WestRiverBridge",  "x": _polar(76.0, 175.0)[0], "y": Y_TOWN,     "z": _polar(76.0, 175.0)[1]},
        {"id": "WP21_MarketReturn",     "x": _polar(31.0, 175.0)[0], "y": Y_TOWN,     "z": _polar(31.0, 175.0)[1]},
        {"id": "WP22_GuildRingW",       "x": _polar(31.0, 145.0)[0], "y": Y_TOWN,     "z": _polar(31.0, 145.0)[1]},
        {"id": "WP23_GuildCourt",       "x": _polar(31.0, 114.0)[0], "y": Y_TOWN,     "z": _polar(31.0, 114.0)[1]},
        {"id": "WP24_ParkRingS",        "x": _polar(31.0, 82.0)[0],  "y": Y_TOWN,     "z": _polar(31.0, 82.0)[1]},
        {"id": "WP25_ParkSakuraAve",    "x": _polar(31.0, 50.0)[0],  "y": Y_TOWN,     "z": _polar(31.0, 50.0)[1]},
    ]

    return {
        "name": "MaroBell_Circular_6District_Town_v2",
        "map_id": "maro-bell",
        "version": "2.4",
        "layout_shape": "circular_ref10",
        "ref_image": "maro_bell_ref10_aerial.jpg",
        "unit_contract": "metres-v1",
        "bounds_m": {"x0": -108.0, "x1": 108.0, "z0": -92.0, "z1": 106.0},
        "scale_contract": {
            "player_height_m": 1.30,
            "door_height_range_m": [2.4, 3.6],
            "house_1f_height_range_m": [7.2, 8.8],
            "house_2f_height_range_m": [10.4, 12.8],
            "civic_height_range_m": [13.5, 18.0],
            "landmark_height_range_m": [22.0, 34.0],
            "min_door_apron_width_m": 3.5,
            "min_walkway_clear_m": 3.5,
            "max_step_up_m": 0.32,
        },
        "elevations": {
            "river_y": Y_RIVER,
            "riverbed_y": -2.40,
            "dock_deck_y": Y_DOCK,
            "gate_bridge_y": Y_GATE,
            "town_lower_y": Y_TOWN,
            "hillside_mid_y": Y_HILLSIDE,
            "sanctuary_citadel_y": Y_CITADEL,
        },
        "player_spawn": {"x": _polar(55.0, 114.0)[0], "y": Y_TOWN + 0.05, "z": _polar(55.0, 114.0)[1], "yaw_deg": -66.0},
        "districts": districts,
        "terrain_contours": terrain_contours,
        "cliff_edges": cliff_edges,
        "terrace_walls": terrace_walls,
        "river_polygon": river_polygon,
        "river_centerline": river_centerline,
        "upper_streams": upper_streams,
        "waterfalls": waterfalls,
        "bridges": bridges,
        "city_walls": city_walls,
        "wall_towers": wall_towers,
        "roads": roads,
        "paving_zones": paving_zones,
        "stairs": stairs,
        "docks": docks,
        "garden_beds": garden_beds,
        "building_lots": building_lots,
        "hero_fountain": hero_fountain,
        "market_stalls": market_stalls,
        "potted_planters": potted_planters,
        "garden_bushes": garden_bushes,
        "garden_trees": garden_trees,
        "ambient_trees": ambient_trees,
        "townsfolk": townsfolk,
        "landmarks": landmarks,
        "patrol_waypoints": patrol_waypoints,
    }


def _dist_seg(px: float, pz: float, x0: float, z0: float, x1: float, z1: float) -> float:
    dx, dz = x1 - x0, z1 - z0
    l2 = dx * dx + dz * dz
    if l2 < 1e-9:
        return math.hypot(px - x0, pz - z0)
    t = max(0.0, min(1.0, ((px - x0) * dx + (pz - z0) * dz) / l2))
    return math.hypot(px - (x0 + t * dx), pz - (z0 + t * dz))


def _dist_poly(px: float, pz: float, pts: list[list[float]], closed: bool = False) -> float:
    n = len(pts)
    m = n if closed else n - 1
    return min(_dist_seg(px, pz, pts[i][0], pts[i][1], pts[(i + 1) % n][0], pts[(i + 1) % n][1]) for i in range(m))


def _rect_box(x0: float, z0: float, x1: float, z1: float, pad: float = 0.0) -> list[tuple[float, float]]:
    return [(x0 - pad, z0 - pad), (x1 + pad, z0 - pad), (x1 + pad, z1 + pad), (x0 - pad, z1 + pad)]


def _box_obb(cx: float, cz: float, w: float, d: float, yaw_deg: float, pad: float = 0.0) -> list[tuple[float, float]]:
    hw, hd = w * 0.5 + pad, d * 0.5 + pad
    rad = math.radians(yaw_deg)
    fx, fz = math.sin(rad), math.cos(rad)
    rx, rz = math.cos(rad), -math.sin(rad)
    return [
        (cx - rx * hw - fx * hd, cz - rz * hw - fz * hd),
        (cx + rx * hw - fx * hd, cz + rz * hw - fz * hd),
        (cx + rx * hw + fx * hd, cz + rz * hw + fz * hd),
        (cx - rx * hw + fx * hd, cz - rz * hw + fz * hd),
    ]


def validate_masterplan(spec: dict) -> None:
    errors: list[str] = []
    zones = spec["paving_zones"]
    lots = spec["building_lots"]
    beds = {b["id"]: b for b in spec["garden_beds"]}
    roads = spec["roads"]
    twalls = spec["terrace_walls"]

    def _top_slab_y(x: float, z: float) -> float | None:
        hits = [z_p["y"] for z_p in zones if "polygon" in z_p and _point_in_poly(x, z, z_p["polygon"])]
        return max(hits) if hits else None

    obbs = [_obb_corners(lot, pad=0.30) for lot in lots]
    stair_obbs = [
        (
            st["id"],
            _box_obb(
                0.5 * (st["x_bot"] + st["x_top"]),
                0.5 * (st["z_bot"] + st["z_top"]),
                st["width"] + 1.2,
                math.hypot(st["x_top"] - st["x_bot"], st["z_top"] - st["z_bot"]) + 0.5,
                math.degrees(math.atan2(st["x_top"] - st["x_bot"], st["z_top"] - st["z_bot"])),
            ),
        )
        for st in spec["stairs"]
    ]
    bed_boxes = [(b["id"], _rect_box(b["x0"], b["z0"], b["x1"], b["z1"], pad=0.20), b) for b in spec["garden_beds"]]
    stall_obbs = [(s["id"], _box_obb(s["x"], s["z"], 3.8, 2.4, s["yaw_deg"], pad=0.20), s) for s in spec["market_stalls"]]
    planter_obbs = [(p["id"], _box_obb(p["x"], p["z"], 2.0, 1.3, p["yaw_deg"], pad=0.15), p) for p in spec["potted_planters"]]

    for i in range(len(lots)):
        for j in range(i + 1, len(lots)):
            if _obb_overlap(obbs[i], obbs[j]):
                errors.append(f"OBB_OVERLAP {lots[i]['id']} & {lots[j]['id']}")

    for idx, lot in enumerate(lots):
        if lot["id"] != "Lot_Outer_Riverbank_Cottage":
            for cx, cz in obbs[idx]:
                r = math.hypot(cx, cz)
                deg = math.degrees(math.atan2(cz, cx))
                if r < 12.6:
                    errors.append(f"LOT_INTRUDES_PLAZA {lot['id']} r={r:.1f}")
                    break
                if r > _wall_r(deg) - 2.6:
                    errors.append(f"LOT_CLIPS_WALL {lot['id']} r={r:.1f} wall={_wall_r(deg):.1f}")
                    break
            for sid, sobb in stair_obbs:
                if _obb_overlap(obbs[idx], sobb):
                    errors.append(f"LOT_CLIPS_STAIR {lot['id']} & {sid}")
            for tw in twalls:
                if any(_dist_poly(cx, cz, tw["points"]) < 0.40 for cx, cz in obbs[idx]):
                    errors.append(f"LOT_CLIPS_TERRACE_WALL {lot['id']} & {tw['id']}")

        rad = math.radians(lot["yaw_deg"])
        fwd_x, fwd_z = math.sin(rad), math.cos(rad)
        right_x, right_z = math.cos(rad), -math.sin(rad)
        for fi in range(3):
            dist_f = lot["door_local_z"] + 0.60 + fi * 1.45
            for ri in (-1, 0, 1):
                px = lot["x"] + fwd_x * dist_f + right_x * (ri * 1.55)
                pz = lot["z"] + fwd_z * dist_f + right_z * (ri * 1.55)
                top_y = _top_slab_y(px, pz)
                if top_y is None or abs(top_y - lot["y"]) > 0.08:
                    errors.append(f"DOOR_APRON_ELEV {lot['id']} pt=({px:.1f},{pz:.1f}) want_y={lot['y']:.2f} got={top_y}")
                    break
            else:
                continue
            break

    # Zero-clip audit for ALL garden beds vs lots, stairs, roads, terrace walls & flat elevation
    for bid, bc, b in bed_boxes:
        for idx, lot in enumerate(lots):
            if _obb_overlap(bc, obbs[idx]):
                errors.append(f"BED_CLIPS_LOT {bid} & {lot['id']}")
        for sid, sobb in stair_obbs:
            if _obb_overlap(bc, sobb):
                errors.append(f"BED_CLIPS_STAIR {bid} & {sid}")
        for px, pz in [(b["x0"], b["z0"]), (b["x1"], b["z0"]), (b["x1"], b["z1"]), (b["x0"], b["z1"]), (0.5 * (b["x0"] + b["x1"]), 0.5 * (b["z0"] + b["z1"]))]:
            sy = _top_slab_y(px, pz)
            if sy is None or abs(sy - b["y"]) > 0.08:
                errors.append(f"BED_ELEV {bid} pt=({px:.1f},{pz:.1f}) want={b['y']} got={sy}")
                break
            for rd in roads:
                rw = max(2.6, rd["width"] * 0.68) * 0.5 + 0.25
                if _dist_poly(px, pz, rd["points"], rd.get("closed", False)) < rw:
                    errors.append(f"BED_ON_ROAD {bid} & {rd['id']}")
                    break
            for tw in twalls:
                if _dist_poly(px, pz, tw["points"]) < 0.65:
                    errors.append(f"BED_CLIPS_TWALL {bid} & {tw['id']}")
                    break

    # Zero-clip audit for ALL market stalls & potted planters
    for sid, sc, s in stall_obbs:
        for idx, lot in enumerate(lots):
            if _obb_overlap(sc, obbs[idx]):
                errors.append(f"STALL_CLIPS_LOT {sid} & {lot['id']}")
        for bid, bc, _ in bed_boxes:
            if _obb_overlap(sc, bc):
                errors.append(f"STALL_CLIPS_BED {sid} & {bid}")
        for tid, tc in stair_obbs:
            if _obb_overlap(sc, tc):
                errors.append(f"STALL_CLIPS_STAIR {sid} & {tid}")
    for pid, pc, p in planter_obbs:
        for sid, sc, _ in stall_obbs:
            if _obb_overlap(pc, sc):
                errors.append(f"PLANTER_CLIPS_STALL {pid} & {sid}")
        for bid, bc, _ in bed_boxes:
            if _obb_overlap(pc, bc):
                errors.append(f"PLANTER_CLIPS_BED {pid} & {bid}")
        for idx, lot in enumerate(lots):
            if _obb_overlap(pc, obbs[idx]):
                errors.append(f"PLANTER_CLIPS_LOT {pid} & {lot['id']}")

    for b in spec["garden_bushes"]:
        bed = beds.get(b["bed"])
        if not bed:
            errors.append(f"BUSH_NO_BED {b['id']}")
            continue
        if not (bed["x0"] + 0.35 <= b["x"] <= bed["x1"] - 0.35 and bed["z0"] + 0.35 <= b["z"] <= bed["z1"] - 0.35):
            errors.append(f"BUSH_OUT_OF_BED {b['id']}")

    for tr in spec["garden_trees"]:
        bed = beds.get(tr["bed"])
        if not bed:
            errors.append(f"TREE_NO_BED {tr['id']}")
            continue
        if not (bed["x0"] + 0.35 <= tr["x"] <= bed["x1"] - 0.35 and bed["z0"] + 0.35 <= tr["z"] <= bed["z1"] - 0.35):
            errors.append(f"TREE_OUT_OF_BED {tr['id']}")

    f = spec["hero_fountain"]
    for npc in spec.get("townsfolk", []):
        if math.hypot(npc["x"] - f["x"], npc["z"] - f["z"]) < 3.6:
            errors.append(f"NPC_IN_FOUNTAIN {npc['id']}")
        sy = _top_slab_y(npc["x"], npc["z"])
        if sy is None or abs(sy - npc["y"]) > 0.08:
            errors.append(f"NPC_ELEV {npc['id']} want={npc['y']} got={sy}")
        nbox = _rect_box(npc["x"], npc["z"], npc["x"], npc["z"], pad=0.55)
        for idx, lot in enumerate(lots):
            if _obb_overlap(nbox, obbs[idx]):
                errors.append(f"NPC_CLIPS_LOT {npc['id']} & {lot['id']}")
        for bid, bc, _ in bed_boxes:
            if _obb_overlap(nbox, bc):
                errors.append(f"NPC_CLIPS_BED {npc['id']} & {bid}")
        for sid, sc, _ in stall_obbs:
            if _obb_overlap(nbox, sc):
                errors.append(f"NPC_CLIPS_STALL {npc['id']} & {sid}")
        for pid, pc, _ in planter_obbs:
            if _obb_overlap(nbox, pc):
                errors.append(f"NPC_CLIPS_PLANTER {npc['id']} & {pid}")
        for tid, tc in stair_obbs:
            if _obb_overlap(nbox, tc):
                errors.append(f"NPC_CLIPS_STAIR {npc['id']} & {tid}")

    for wp in spec["patrol_waypoints"]:
        if math.hypot(wp["x"] - f["x"], wp["z"] - f["z"]) < 3.4:
            errors.append(f"WP_IN_FOUNTAIN {wp['id']}")
        pt_box = _rect_box(wp["x"], wp["z"], wp["x"], wp["z"], pad=0.35)
        for idx, lot in enumerate(lots):
            if _obb_overlap(pt_box, obbs[idx]):
                errors.append(f"WP_IN_LOT {wp['id']} hits {lot['id']}")
        for bid, bc, _ in bed_boxes:
            if _obb_overlap(pt_box, bc):
                errors.append(f"WP_IN_BED {wp['id']} hits {bid}")
        for sid, sc, _ in stall_obbs:
            if _obb_overlap(pt_box, sc):
                errors.append(f"WP_IN_STALL {wp['id']} hits {sid}")

    if errors:
        for e in errors:
            print(f"[MASTERPLAN ERROR] {e}")
        raise SystemExit(f"Circular masterplan validation failed with {len(errors)} error(s)!")

    print(
        f"[CIRCULAR MASTERPLAN v2.4 OK] shape={spec['layout_shape']} districts={len(spec['districts'])} "
        f"lots={len(lots)} roads={len(spec['roads'])} walls={len(spec['city_walls'])} "
        f"terrace_walls={len(spec['terrace_walls'])} cliffs={len(spec['cliff_edges'])} "
        f"streams={len(spec['upper_streams'])} bridges={len(spec['bridges'])} waterfalls={len(spec['waterfalls'])} "
        f"stairs={len(spec['stairs'])} stalls={len(spec['market_stalls'])} "
        f"bushes={len(spec['garden_bushes'])} trees={len(spec['garden_trees'])} waypoints={len(spec['patrol_waypoints'])}"
    )


def main() -> None:
    spec = build_masterplan()
    validate_masterplan(spec)
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[WROTE] {OUT_JSON} ({OUT_JSON.stat().st_size / 1024.0:.1f} KiB)")


if __name__ == "__main__":
    main()
