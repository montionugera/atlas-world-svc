#!/usr/bin/env python3
from __future__ import annotations

import argparse
import heapq
import itertools
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import continent_step0_3_pipeline as s03
import road_shape_guardrail as rsg
from compile_world_maps import refresh_studio_maps_index

STEP_M, STEP_KM = s03.STEP_M, s03.STEP_KM
# km and metre constants below were tuned at 100 px/km; SCALE (100 / L0 px_per_km) keeps every grade and pixel identical.
SCALE = s03.SCALE
POLICIES = rsg.scaled_policies(SCALE)
W_KM, H_KM, NX, NY = s03.W_KM, s03.H_KM, s03.NX, s03.NY

THREE_CONNECTED_CONTINENTS = [
    "continent-01-hearthbloom-basin",
    "continent-02-clockwork-steppe",
    "continent-04-verdant",
]

DEFAULT_PILOT_CHAIN = [
    "link-teacup-meadows--kilnfire-terraces",
    "link-amber-root-hollows--kilnfire-terraces",
]

# Both halves of a shared border portal must end within these tolerances (metres).
SEAM_XY_TOL_M = 0.01
SEAM_Z_TOL_M = 1.0


def _sync_frame() -> None:
    """Grid dims follow the region s03.generate_continent just set from L0."""
    global W_KM, H_KM, NX, NY, STEP_M, STEP_KM
    W_KM, H_KM, NX, NY = s03.W_KM, s03.H_KM, s03.NX, s03.NY
    STEP_M, STEP_KM = s03.STEP_M, s03.STEP_KM


def _short(continent_id: str) -> str:
    return continent_id.split("-", 2)[2]


def inter_continent_gates(continent_id: str) -> list[dict[str, Any]]:
    """Border portals and surface vertical anchors of this region, straight from L0 world-topology.json."""
    l0 = s03.load_l0()
    x0, y0, _, _ = l0["regions"][continent_id]["world_bbox_km"]
    gates = []
    for p in s03.region_portals(continent_id):
        peer = next(c for c in p["continents"] if c != continent_id)
        local = s03.portal_local_km(p["world_xy_km"], continent_id)
        off_m = 1000.0 * math.hypot(x0 + local[0] - p["world_xy_km"][0], y0 + local[1] - p["world_xy_km"][1])
        if off_m > 50.0 * SCALE:
            print(f"[step4] {continent_id}: L0 portal {p['id']} lies {off_m:.0f} m off this border; snapped onto it", file=sys.stderr)
        gates.append(
            {
                "id": f"portal-{p['id']}--{_short(continent_id)}",
                "portal_id": p["id"],
                "peer_continent": peer,
                "peer_route_id": f"portal-{p['id']}--{_short(peer)}",
                "border_xy": s03.portal_local_km(p["world_xy_km"], continent_id),
                "travel_mode": p["travel_mode"],
                "label": f"{p['id'].replace('-', ' ').title()} ({p['travel_mode'].replace('_', ' ')})",
            }
        )
    for a in l0["topology"]["vertical_anchors"]:
        if a["surface_region"] != continent_id:
            continue
        lx, ly = round(a["world_xy_km"][0] - x0, 4), round(a["world_xy_km"][1] - y0, 4)
        inside = 0.0 < lx < W_KM and 0.0 < ly < H_KM
        gates.append(
            {
                "id": f"anchor-{a['id']}--{_short(continent_id)}",
                "anchor_id": a["id"],
                "peer_continent": a["target_region"],
                "border_xy": [lx, ly] if inside else s03.portal_local_km(a["world_xy_km"], continent_id),
                "travel_mode": a["travel_modes"][0],
                "label": f"{a['id'].replace('-', ' ').title()} ({a['direction']})",
            }
        )
    return gates


def rdp_simplify(pts: list[list[float]], eps_km: float) -> list[list[float]]:
    if len(pts) <= 2:
        return pts
    ax, ay = pts[0]
    bx, by = pts[-1]
    dx, dy = bx - ax, by - ay
    chord = math.hypot(dx, dy)
    best_d, best_i = -1.0, 0
    for i in range(1, len(pts) - 1):
        px, py = pts[i]
        d = math.hypot(px - ax, py - ay) if chord <= 1e-9 else abs((px - ax) * dy - (py - ay) * dx) / chord
        if d > best_d:
            best_d, best_i = d, i
    if best_d > eps_km:
        return rdp_simplify(pts[: best_i + 1], eps_km)[:-1] + rdp_simplify(pts[best_i:], eps_km)
    return [pts[0], pts[-1]]


ASTAR_DIRS = [
    (-1, 0), (1, 0), (0, -1), (0, 1),
    (-1, -1), (1, -1), (-1, 1), (1, 1),
    (-2, -1), (-1, -2), (1, -2), (2, -1),
    (2, 1), (1, 2), (-1, 2), (-2, 1),
]
_ANG = [math.atan2(dy, dx) for dx, dy in ASTAR_DIRS]
# TURN[prev][next]: None = turn sharper than 48 degrees (forbidden), else the turn penalty.
TURN = [
    [
        None if a > math.radians(48) else (1.25 * (a / math.radians(22.5)) if a > 0.05 else 0.0)
        for a in (abs(math.atan2(math.sin(_ANG[j] - _ANG[i]), math.cos(_ANG[j] - _ANG[i]))) for j in range(16))
    ]
    for i in range(16)
]
_NEAR_SEA: dict[int, tuple[list[list[bool]], list[list[bool]]]] = {}


def _near_sea(sea_mask: list[list[bool]]) -> list[list[bool]]:
    """Cells with sea in their 3x3 block, memoised per sea grid."""
    hit = _NEAR_SEA.get(id(sea_mask))
    if hit is None or hit[0] is not sea_mask:
        ny, nx = len(sea_mask), len(sea_mask[0])
        grid = [
            [any(sea_mask[y][x] for y in range(max(0, iy - 1), min(ny, iy + 2)) for x in range(max(0, ix - 1), min(nx, ix + 2))) for ix in range(nx)]
            for iy in range(ny)
        ]
        hit = _NEAR_SEA[id(sea_mask)] = (sea_mask, grid)
    return hit[1]


def astar_dem_leg(
    dem: list[list[float]],
    sea_mask: list[list[bool]],
    lake_mask: list[list[bool]],
    water_mask: list[list[bool]],
    start_km: list[float],
    goal_km: list[float],
    bridge_km: list[float] | None = None,
) -> list[list[float]]:
    def to_cell(pt: list[float]) -> tuple[int, int]:
        return (
            max(0, min(NX - 1, int(round(pt[0] / STEP_KM)))),
            max(0, min(NY - 1, int(round(pt[1] / STEP_KM)))),
        )

    def to_km(cell: tuple[int, int]) -> list[float]:
        return [round(cell[0] * STEP_KM, 4), round(cell[1] * STEP_KM, 4)]

    s_cell = to_cell(start_km)
    g_cell = to_cell(goal_km)
    b_cell = to_cell(bridge_km) if bridge_km else None

    dirs = ASTAR_DIRS
    near_sea_grid = _near_sea(sea_mask)
    start_state = (s_cell[0], s_cell[1], -1)
    pq: list[tuple[float, tuple[int, int, int]]] = [(0.0, start_state)]
    g_score: dict[tuple[int, int, int], float] = {start_state: 0.0}
    parent: dict[tuple[int, int, int], tuple[int, int, int]] = {}
    goal_state: tuple[int, int, int] | None = None

    while pq:
        _, cur = heapq.heappop(pq)
        cx, cy, cdir = cur
        if (cx, cy) == g_cell:
            goal_state = cur
            break
        cz = dem[cy][cx]
        for di, (dx, dy) in enumerate(dirs):
            nx, ny = cx + dx, cy + dy
            if not (0 <= nx < NX and 0 <= ny < NY):
                continue
            near_end = math.hypot(nx - s_cell[0], ny - s_cell[1]) <= 2.5 or math.hypot(nx - g_cell[0], ny - g_cell[1]) <= 2.5
            near_sea = not near_end and near_sea_grid[ny][nx]
            lk = lake_mask[ny][nx]
            if sea_mask[ny][nx] or near_sea or (lk and not near_end) or (lk == 2 and (nx, ny) != g_cell):
                continue
            if abs(dx) + abs(dy) >= 2:
                sx_step = 0 if dx == 0 else (1 if dx > 0 else -1)
                sy_step = 0 if dy == 0 else (1 if dy > 0 else -1)
                mids = [(cx + sx_step, cy), (cx, cy + sy_step), (cx + dx // 2, cy + dy // 2)]
                if any(sea_mask[my][mx] or (lake_mask[my][mx] and not near_end) for mx, my in mids):
                    continue
            near_br = b_cell is not None and math.hypot(nx - b_cell[0], ny - b_cell[1]) <= 2.5
            water_pen = 0.0
            if water_mask[ny][nx] and not (near_br or near_end):
                water_pen = 220.0 * SCALE
            turn_pen = 0.0
            if cdir >= 0:
                turn_pen = TURN[cdir][di]
                if turn_pen is None:
                    continue
            step_dist = math.hypot(dx, dy) * STEP_M
            grade = abs(dem[ny][nx] - cz) / step_dist
            if grade > 0.24 and not near_br:
                continue
            dzx = (dem[ny][min(NX - 1, nx + 1)] - dem[ny][max(0, nx - 1)]) / (2.0 * STEP_M)
            dzy = (dem[min(NY - 1, ny + 1)][nx] - dem[max(0, ny - 1)][nx]) / (2.0 * STEP_M)
            local_slp = math.hypot(dzx, dzy)
            micro_terrain = 0.22 * (0.5 + 0.5 * math.sin(nx * 0.19 + ny * 0.13) * math.cos(nx * 0.11 - ny * 0.23))
            slope_pen = 1.0 + micro_terrain + 180.0 * (grade ** 2) + 24.0 * (local_slp ** 2) + (240.0 * ((grade - 0.08) ** 2) if grade > 0.08 else 0.0)
            cand_g = g_score[cur] + step_dist * slope_pen + turn_pen * SCALE + water_pen
            nxt = (nx, ny, di)
            if cand_g < g_score.get(nxt, 1e18):
                g_score[nxt] = cand_g
                parent[nxt] = cur
                h = math.hypot(g_cell[0] - nx, g_cell[1] - ny) * STEP_M
                heapq.heappush(pq, (cand_g + h, nxt))

    if goal_state is None:
        raise RuntimeError(f"Step 4 A* found no land path from {start_km} to {goal_km}")

    path: list[tuple[int, int]] = []
    cur = goal_state
    while cur != start_state:
        path.append((cur[0], cur[1]))
        cur = parent[cur]
    path.append(s_cell)
    path.reverse()
    pts = [to_km(c) for c in path]
    pts[0] = list(start_km)
    pts[-1] = list(goal_km)

    raw_pts = [list(p) for p in pts]
    for _ in range(10):
        nxt_pts = [pts[0]]
        for i in range(1, len(pts) - 1):
            mx = 0.25 * pts[i - 1][0] + 0.50 * pts[i][0] + 0.25 * pts[i + 1][0]
            my = 0.25 * pts[i - 1][1] + 0.50 * pts[i][1] + 0.25 * pts[i + 1][1]
            c = to_cell([mx, my])
            if not sea_mask[c[1]][c[0]] and not lake_mask[c[1]][c[0]]:
                nxt_pts.append([round(mx, 4), round(my, 4)])
            else:
                nxt_pts.append(pts[i])
        nxt_pts.append(pts[-1])
        pts = nxt_pts

    def touches_sea(poly_km: list[list[float]]) -> bool:
        spts, _ = rsg.resample_polyline_m([(p[0] * 1000.0, p[1] * 1000.0) for p in poly_km], 5.0 * SCALE)
        return any(sea_mask[to_cell([xm / 1000.0, ym / 1000.0])[1]][to_cell([xm / 1000.0, ym / 1000.0])[0]] for xm, ym in spts)

    def exceeds_max_grade(poly_km: list[list[float]], limit: float = 0.25) -> bool:
        for i in range(len(poly_km) - 1):
            p0, p1 = poly_km[i], poly_km[i + 1]
            d_m = math.hypot(p1[0] - p0[0], p1[1] - p0[1]) * 1000.0
            if d_m < 1e-3:
                continue
            c0, c1 = to_cell(p0), to_cell(p1)
            if water_mask[c0[1]][c0[0]] or water_mask[c1[1]][c1[0]]:
                continue
            z0 = s03.sample_grid(dem, p0[0], p0[1])
            z1 = s03.sample_grid(dem, p1[0], p1[1])
            if abs(z1 - z0) / d_m > limit:
                return True
        return False

    ctrl = s03.chaikin_open(rdp_simplify(pts, eps_km=0.012 * SCALE), iters=2)
    pts_m, _ = rsg.resample_polyline_m([(p[0] * 1000.0, p[1] * 1000.0) for p in ctrl], 75.0 * SCALE)
    out = [[round(max(0.0, min(W_KM, x / 1000.0)), 4), round(max(0.0, min(H_KM, y / 1000.0)), 4)] for x, y in pts_m]
    if touches_sea(out) or exceeds_max_grade(out):
        # Grade-safe gentle smoothing fallback (avoids raw 8-neighbor staircase zigzags while keeping grade <= 25%)
        safe = [list(p) for p in raw_pts]
        for _ in range(4):
            nxt_s = [safe[0]]
            for i in range(1, len(safe) - 1):
                mx = 0.25 * safe[i - 1][0] + 0.50 * safe[i][0] + 0.25 * safe[i + 1][0]
                my = 0.25 * safe[i - 1][1] + 0.50 * safe[i][1] + 0.25 * safe[i + 1][1]
                c = to_cell([mx, my])
                if not sea_mask[c[1]][c[0]] and not lake_mask[c[1]][c[0]]:
                    cand_pt = [round(mx, 4), round(my, 4)]
                    if not exceeds_max_grade([nxt_s[-1], cand_pt, safe[i + 1]]):
                        nxt_s.append(cand_pt)
                        continue
                nxt_s.append(safe[i])
            nxt_s.append(safe[-1])
            safe = nxt_s
        s_m, _ = rsg.resample_polyline_m([(p[0] * 1000.0, p[1] * 1000.0) for p in rdp_simplify(safe, eps_km=0.018 * SCALE)], 75.0 * SCALE)
        cand_out = [[round(max(0.0, min(W_KM, x / 1000.0)), 4), round(max(0.0, min(H_KM, y / 1000.0)), 4)] for x, y in s_m]
        if touches_sea(cand_out) or exceeds_max_grade(cand_out):
            out = safe if (not touches_sea(safe) and not exceeds_max_grade(safe)) else raw_pts
        else:
            out = cand_out
    out[0] = list(start_km)
    out[-1] = list(goal_km)
    if len(out) >= 3 and math.hypot(out[1][0] - out[0][0], out[1][1] - out[0][1]) < 0.025 * SCALE:
        out.pop(1)
    if len(out) >= 3 and math.hypot(out[-2][0] - out[-1][0], out[-2][1] - out[-1][1]) < 0.025 * SCALE:
        out.pop(-2)

    # Apply gentle organic landscape curvature on ruler-straight corridors (never crossing water or exceeding 23% grade)
    chord_dx = goal_km[0] - start_km[0]
    chord_dy = goal_km[1] - start_km[1]
    chord_len = math.hypot(chord_dx, chord_dy)
    if len(out) >= 5 and chord_len >= 0.38 * SCALE:
        ux, uy = chord_dx / chord_len, chord_dy / chord_len
        nx_v, ny_v = -uy, ux
        max_dev = max(
            abs((p[0] - start_km[0]) * nx_v + (p[1] - start_km[1]) * ny_v)
            for p in out[1:-1]
        )
        if max_dev < 0.065 * chord_len:
            seed_val = int(round((start_km[0] * 131 + start_km[1] * 257 + goal_km[0] * 389 + goal_km[1] * 503) * 100 / SCALE))
            sign = 1.0 if (seed_val % 2 == 0) else -1.0
            s_bias = 0.42 if ((seed_val // 2) % 2 == 0) else -0.42
            base_amp = min(0.24 * SCALE, max(0.055 * SCALE, 0.085 * chord_len))
            orig_water_hits = sum(1 for p in out if water_mask[to_cell(p)[1]][to_cell(p)[0]])
            for scale in (1.0, 0.65, 0.40):
                amp = base_amp * scale * sign
                cand: list[list[float]] = [list(out[0])]
                bad = False
                for idx in range(1, len(out) - 1):
                    t = idx / (len(out) - 1)
                    off = amp * (math.sin(math.pi * t) + s_bias * math.sin(2.0 * math.pi * t))
                    px = max(0.02 * SCALE, min(W_KM - 0.02 * SCALE, out[idx][0] + nx_v * off))
                    py = max(0.02 * SCALE, min(H_KM - 0.02 * SCALE, out[idx][1] + ny_v * off))
                    c = to_cell([px, py])
                    if sea_mask[c[1]][c[0]] or lake_mask[c[1]][c[0]]:
                        bad = True
                        break
                    cand.append([round(px, 4), round(py, 4)])
                cand.append(list(out[-1]))
                if bad:
                    continue
                new_water_hits = sum(1 for p in cand if water_mask[to_cell(p)[1]][to_cell(p)[0]])
                if new_water_hits <= orig_water_hits and not touches_sea(cand) and not exceeds_max_grade(cand, limit=0.23):
                    out = cand
                    break

    # Approach a border portal square to the border (no V-kink across the seam); axis 0 = vertical border, 1 = horizontal.
    on_x = goal_km[0] in (0.0, W_KM)
    on_y = goal_km[1] in (0.0, H_KM)
    if len(out) >= 5 and (on_x or on_y):
        a, b = (0, 1) if on_x else (1, 0)
        blend_span_km = 0.85 * SCALE
        cand_h: list[list[float]] = []
        ok_h = True
        for p in out:
            dist_edge = abs(p[a] - goal_km[a])
            if dist_edge < blend_span_km:
                u = max(0.0, min(1.0, 1.0 - dist_edge / blend_span_km))
                w = u * u * (3.0 - 2.0 * u)
                q = list(p)
                q[b] = round(p[b] * (1.0 - w) + goal_km[b] * w, 4)
                c = to_cell(q)
                if sea_mask[c[1]][c[0]] or lake_mask[c[1]][c[0]]:
                    ok_h = False
                    break
                cand_h.append([round(q[0], 4), round(q[1], 4)])
            else:
                cand_h.append(list(p))
        if ok_h and not touches_sea(cand_h) and not exceeds_max_grade(cand_h, limit=0.24):
            out = cand_h
            out[0] = list(start_km)
            out[-1] = list(goal_km)

    return out


def derive_dem_exceptions(
    route_id: str,
    waypoints_km: list[list[float]],
    road_class: str,
    dem: list[list[float]],
    bridges: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    rep = rsg.evaluate_route(route_id, waypoints_km, road_class=road_class, policies=POLICIES)
    policy = POLICIES.get(road_class, POLICIES["main_road"])
    pts_m, s_m = rsg.resample_polyline_m([(p[0] * 1000.0, p[1] * 1000.0) for p in waypoints_km], policy.resample_step_m)

    def near_bridge(x_km: float, y_km: float) -> bool:
        return any(
            math.hypot(x_km - float(b["x_km"]), y_km - float(b["y_km"])) <= max(0.11 * SCALE, float(b.get("span_m", 80.0 * SCALE)) / 1000.0 * 0.75 + 0.04 * SCALE)
            for b in bridges
        )

    exceptions: list[dict[str, Any]] = []
    for f in rep.findings:
        if f.code == "overlong_straight":
            interior = [
                (pts_m[k][0] / 1000.0, pts_m[k][1] / 1000.0)
                for k in range(len(s_m))
                if f.start_chainage_m <= s_m[k] <= f.end_chainage_m
            ]
            if len(interior) < 2:
                continue
            dry_pts = [p for p in interior if not near_bridge(p[0], p[1])] or interior
            zs = [s03.sample_grid(dem, x, y) for x, y in dry_pts]
            slopes = [s03.slope_pct_at(dem, x, y) for x, y in dry_pts]
            span = max(1.0, f.end_chainage_m - f.start_chainage_m)
            mean_grade = abs(zs[-1] - zs[0]) / span * 100.0
            max_slope = max(slopes, default=0.0)
            if mean_grade <= 6.5 and max_slope <= 12.5:
                exceptions.append(
                    {
                        "kind": "deliberate_flat_straight",
                        "start_m": float(max(0.0, math.floor(f.start_chainage_m) - 1.0)),
                        "end_m": float(math.ceil(f.end_chainage_m) + 1.0),
                        "terrain_evidence": (
                            f"DEM-verified flat corridor ({zs[0]:.1f}m->{zs[-1]:.1f}m over {span:.0f}m, "
                            f"mean {mean_grade:.1f}%, max DEM slope {max_slope:.1f}%)"
                        ),
                    }
                )
        elif f.code in ("sharp_bend", "zigzag_cluster"):
            if (f.end_chainage_m - f.start_chainage_m) < 20.0 * SCALE:
                continue
            interior = [
                (pts_m[k][0] / 1000.0, pts_m[k][1] / 1000.0)
                for k in range(len(s_m))
                if f.start_chainage_m <= s_m[k] <= f.end_chainage_m
            ]
            min_slp = min((s03.slope_pct_at(dem, x, y) for x, y in interior), default=0.0)
            if min_slp >= 12.0:
                exceptions.append(
                    {
                        "kind": "justified_switchback",
                        "start_m": float(max(0.0, math.floor(f.start_chainage_m) - 1.0)),
                        "end_m": float(math.ceil(f.end_chainage_m) + 1.0),
                        "min_slope_pct": round(min_slp, 1),
                        "terrain_evidence": f"DEM-verified steep escarpment switchback (min interior slope {min_slp:.1f}%)",
                    }
                )
    return exceptions


def auto_place_river_bridges(
    route_id: str,
    wps: list[list[float]],
    river_entries: list[dict[str, Any]],
    existing_bridges: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    bridges = [dict(b) for b in existing_bridges]
    pts_m, _ = rsg.resample_polyline_m([(p[0] * 1000.0, p[1] * 1000.0) for p in wps], 5.0 * SCALE)
    k = 0
    auto_seq = 0
    while k < len(pts_m):
        x_km, y_km = pts_m[k][0] / 1000.0, pts_m[k][1] / 1000.0
        hit_rv = next((rv for rv in river_entries if s03.point_in_poly(x_km, y_km, rv["banks_polygon_km"])), None)
        if hit_rv is not None:
            j = k
            while j + 1 < len(pts_m):
                nx, ny = pts_m[j + 1][0] / 1000.0, pts_m[j + 1][1] / 1000.0
                if s03.point_in_poly(nx, ny, hit_rv["banks_polygon_km"]):
                    j += 1
                else:
                    break
            mid = (k + j) // 2
            mx, my = round(pts_m[mid][0] / 1000.0, 4), round(pts_m[mid][1] / 1000.0, 4)
            max_rad_m = max(math.hypot(pts_m[t][0] - mx * 1000.0, pts_m[t][1] - my * 1000.0) for t in range(k, j + 1))
            span_m = round(max(60.0 * SCALE, 2.0 * max_rad_m + 45.0 * SCALE), 1)
            already = any(
                b.get("hydrology_id") in (None, hit_rv["id"])
                and math.hypot(mx - float(b["x_km"]), my - float(b["y_km"])) <= max(0.085 * SCALE, span_m / 1000.0 * 0.5)
                for b in bridges
            )
            if not already:
                auto_seq += 1
                bridges.append(
                    {
                        "id": f"bridge-{route_id}-{hit_rv['id']}-{auto_seq}",
                        "label": f"{hit_rv['name']} Bridge",
                        "hydrology_id": hit_rv["id"],
                        "x_km": mx,
                        "y_km": my,
                        "span_m": span_m,
                    }
                )
            k = j + 1
        else:
            k += 1
    return bridges


def build_town_graph_routes(continent_id: str, s03_doc: dict[str, Any]) -> list[dict[str, Any]]:
    towns = [n for n in s03_doc["nodes"] if n["kind"] == "town"]
    if len(towns) < 2:
        return []
    # Prim's MST + 2 nearest non-MST loop edges for realistic connected road network
    edges: list[tuple[int, int]] = []
    in_tree = {0}
    while len(in_tree) < len(towns):
        best = None
        for i in in_tree:
            for j in range(len(towns)):
                if j in in_tree:
                    continue
                d = math.hypot(towns[i]["x_km"] - towns[j]["x_km"], towns[i]["y_km"] - towns[j]["y_km"])
                if best is None or d < best[0]:
                    best = (d, i, j)
        assert best is not None
        edges.append((best[1], best[2]))
        in_tree.add(best[2])

    edge_set = {(min(a, b), max(a, b)) for a, b in edges}
    extras = []
    for i in range(len(towns)):
        for j in range(i + 1, len(towns)):
            if (i, j) not in edge_set:
                d = math.hypot(towns[i]["x_km"] - towns[j]["x_km"], towns[i]["y_km"] - towns[j]["y_km"])
                extras.append((d, i, j))
    extras.sort()
    for _, i, j in extras[: min(5, max(2, len(towns) // 2))]:
        edges.append((i, j))

    specs = []
    for idx, (a, b) in enumerate(edges):
        ta, tb = towns[a], towns[b]
        specs.append(
            {
                "id": f"route-{continent_id.split('-')[1]}-{ta['id']}--{tb['id']}",
                "from_district": ta["district_id"],
                "to_district": tb["district_id"],
                "from_xy": [ta["x_km"], ta["y_km"]],
                "to_xy": [tb["x_km"], tb["y_km"]],
                "gateway": f"{ta['name']} — {tb['name']} Road",
                "route_type": "main_road" if idx < len(towns) - 1 else "wilderness_trail",
                "priority": "P0" if idx < len(towns) - 1 else "P1",
                "bridge_crossings": [],
            }
        )
    return specs


def build_feeder_and_border_routes(
    continent_id: str,
    s03_doc: dict[str, Any],
    dem: list[list[float]],
    water_mask: list[list[bool]],
    river_entries: list[dict[str, Any]],
    lake_polys: list[list[list[float]]],
    town_by_dist: dict[str, list[float]],
) -> list[dict[str, Any]]:
    towns = [n for n in s03_doc["nodes"] if n["kind"] == "town"]
    if not towns:
        return []
    town_by_id = {t["id"]: [t["x_km"], t["y_km"]] for t in towns}
    specs: list[dict[str, Any]] = []

    for gate in inter_continent_gates(continent_id):
        bxy = list(gate["border_xy"])
        ix, iy = s03._cell(bxy[0], bxy[1])
        on_land_border = gate.get("portal_id") and not water_mask[iy][ix]
        if not on_land_border:
            # Ferries, sea stairs and interior anchors: the road ends at the nearest dry, gentle cell (pier / rim / pad).
            bxy = s03.snap_to_dry_bank(bxy[0], bxy[1], dem, water_mask, river_entries, lake_polys)
        nearest_t = min(towns, key=lambda t: math.hypot(t["x_km"] - bxy[0], t["y_km"] - bxy[1]))
        specs.append(
            {
                "id": gate["id"],
                "from_district": nearest_t["district_id"],
                "to_district": gate["peer_continent"],
                "from_xy": town_by_id[nearest_t["id"]],
                "to_xy": bxy,
                "gateway": gate["label"],
                "route_type": "main_road",
                "priority": "P0",
                "is_inter_continent": True,
                "portal_id": gate.get("portal_id") if on_land_border else None,
                "anchor_id": gate.get("anchor_id"),
                "travel_mode": gate["travel_mode"],
                "bridge_crossings": [],
            }
        )

    poi_xy: dict[str, list[float]] = {}
    pois = [n for n in s03_doc["nodes"] if n["kind"] in ("dungeon", "hunting_area")]
    for node in pois:
        same_dist_towns = [t for t in towns if t["district_id"] == node["district_id"]]
        pool = same_dist_towns or towns
        src_t = min(pool, key=lambda t: math.hypot(t["x_km"] - node["x_km"], t["y_km"] - node["y_km"]))
        src_xy = town_by_id[src_t["id"]]
        dst_xy = s03.snap_to_dry_bank(node["x_km"], node["y_km"], dem, water_mask, river_entries, lake_polys)
        poi_xy[node["id"]] = dst_xy
        if math.hypot(src_xy[0] - dst_xy[0], src_xy[1] - dst_xy[1]) < 0.12 * SCALE:
            continue
        specs.append(
            {
                "id": f"feeder-{continent_id.split('-')[1]}-{src_t['id']}--{node['id']}",
                "from_district": src_t["district_id"],
                "to_district": node["district_id"],
                "from_xy": src_xy,
                "to_xy": dst_xy,
                "gateway": f"{src_t['name']} -> {node['name']} Trail",
                "route_type": "wilderness_trail",
                "priority": "P2",
                "target_node_id": node["id"],
                "target_node_kind": node["kind"],
                "bridge_crossings": [],
            }
        )

    # Tier 3B: Inter-zone loop trails connecting nearby H# <-> H# and H# <-> D# (adaptive radius for sparse continents)
    max_loop_km = (3.8 if len(s03_doc["districts"]) <= 3 else 1.85) * SCALE
    loop_pairs: list[tuple[float, dict[str, Any], dict[str, Any]]] = []
    for i in range(len(pois)):
        for j in range(i + 1, len(pois)):
            a, b = pois[i], pois[j]
            xa, ya = poi_xy[a["id"]]
            xb, yb = poi_xy[b["id"]]
            d_km = math.hypot(xa - xb, ya - yb)
            if 0.30 * SCALE <= d_km <= max_loop_km:
                loop_pairs.append((d_km, a, b))
    loop_pairs.sort(key=lambda x: (x[0], x[1]["id"], x[2]["id"]))
    loop_deg: dict[str, int] = {}
    for _, a, b in loop_pairs:
        if loop_deg.get(a["id"], 0) >= 2 or loop_deg.get(b["id"], 0) >= 2:
            continue
        loop_deg[a["id"]] = loop_deg.get(a["id"], 0) + 1
        loop_deg[b["id"]] = loop_deg.get(b["id"], 0) + 1
        specs.append(
            {
                "id": f"loop-{continent_id.split('-')[1]}-{a['id']}--{b['id']}",
                "from_district": a["district_id"],
                "to_district": b["district_id"],
                "from_xy": poi_xy[a["id"]],
                "to_xy": poi_xy[b["id"]],
                "gateway": f"{a['name']} <-> {b['name']} Field Loop",
                "route_type": "wilderness_trail",
                "priority": "P2",
                "is_loop_trail": True,
                "bridge_crossings": [],
            }
        )
    return specs


def parse_via_km(
    r: dict[str, Any], continent_id: str, rid: str, w_km: float | None = None, h_km: float | None = None
) -> list[list[float]] | None:
    """Authored intermediate stops; None when absent. An empty list means no stops (single-leg path)."""
    w_km = W_KM if w_km is None else w_km
    h_km = H_KM if h_km is None else h_km
    raw = r.get("via_km")
    if raw is None:
        return None
    where = f"{continent_id}/{rid}: via_km"
    if not isinstance(raw, list):
        raise ValueError(f"{where} must be a list of [x_km, y_km] pairs, got {type(raw).__name__}")
    stops: list[list[float]] = []
    for i, pt in enumerate(raw):
        if not isinstance(pt, (list, tuple)) or len(pt) != 2:
            raise ValueError(f"{where}[{i}] must be an [x_km, y_km] pair, got {pt!r}")
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in pt):
            raise ValueError(f"{where}[{i}] must hold finite numbers, got {pt!r}")
        try:
            x, y = float(pt[0]), float(pt[1])
        except OverflowError:
            raise ValueError(f"{where}[{i}] must hold finite numbers, got {pt!r}") from None
        if not (math.isfinite(x) and math.isfinite(y)):
            raise ValueError(f"{where}[{i}] must hold finite numbers, got {pt!r}")
        if not (0.0 <= x <= w_km and 0.0 <= y <= h_km):
            raise ValueError(f"{where}[{i}] {pt!r} is outside the [0, {w_km}] x [0, {h_km}] km frame")
        stops.append([x, y])
    return stops


def _dist_to_segment(p: list[float], a: list[float], b: list[float]) -> float:
    vx, vy = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / max(1e-12, vx * vx + vy * vy)))
    return math.hypot(p[0] - a[0] - t * vx, p[1] - a[1] - t * vy)


def route_multi_leg(
    dem: list[list[float]],
    sea_mask: list[list[bool]],
    lake_mask: list[list[bool]],
    water_mask: list[list[bool]],
    stops: list[list[float]],
    bridges: list[dict[str, Any]],
) -> list[list[float]]:
    """Chain A* through stops; each bridge hints the leg it lies nearest (nearest bridge wins per leg)."""
    legs = list(itertools.pairwise(stops))
    for a, g in legs:
        # astar_dem_leg collapses a same-cell leg to [goal], which would drop the previous stop.
        if round(a[0] / STEP_KM) == round(g[0] / STEP_KM) and round(a[1] / STEP_KM) == round(g[1] / STEP_KM):
            raise ValueError(f"via_km stops {a} and {g} share one {STEP_KM} km A* cell")
    hints: list[tuple[float, list[float]] | None] = [None] * len(legs)
    for b in bridges:
        br_km = [float(b["x_km"]), float(b["y_km"])]
        d, k = min((_dist_to_segment(br_km, a, g), k) for k, (a, g) in enumerate(legs))
        if hints[k] is None or d < hints[k][0]:
            hints[k] = (d, br_km)
    wps: list[list[float]] = []
    for (a, g), hint in zip(legs, hints):
        leg = astar_dem_leg(dem, sea_mask, lake_mask, water_mask, a, g, hint[1] if hint else None)
        wps = leg if not wps else wps[:-1] + leg
    return [p for i, p in enumerate(wps) if i == 0 or p != wps[i - 1]]


def build_continent_step4(
    continent_id: str,
    route_ids: list[str] | None = None,
    all_dists: dict[str, Any] | None = None,
    all_nodes: dict[str, Any] | None = None,
    step03_dir: Path | None = None,
) -> tuple[dict[str, Any], list[list[float]], list[list[bool]], list[list[bool]]]:
    if all_dists is None:
        all_dists = {json.loads(p.read_text(encoding="utf-8"))["id"]: json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "content/studio/districts").rglob("*.json")}
    if all_nodes is None:
        all_nodes = {json.loads(p.read_text(encoding="utf-8"))["id"]: json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "content/studio/nodes").rglob("*.json")}

    s03_doc, dem, sea_mask, water_mask = s03.generate_continent(continent_id, all_dists, all_nodes)
    _sync_frame()
    lineage = dict(s03.load_l0()["lineage"])
    if step03_dir is not None:
        s03_path = step03_dir / f"{continent_id}-step0-3.json"
        if not s03_path.is_file() or s03_path.read_text(encoding="utf-8") != s03.canonical_json(s03_doc):
            raise ValueError(f"{s03_path} is missing or stale: regenerate Step 0-3 before Step 4")
        lineage["step0_3_sha256"] = s03._sha256_file(s03_path)
    river_entries = [h for h in s03_doc["hydrology"] if h.get("banks_polygon_km")]
    lake_polys = [h["polygon_km"] for h in s03_doc["hydrology"] if h.get("kind") == "lake" and h.get("polygon_km")]

    lake_mask: list[list[int]] = [[0] * NX for _ in range(NY)]
    for lp in lake_polys:
        xs, ys = [p[0] for p in lp], [p[1] for p in lp]
        pad = 0.1 * SCALE
        for iy in range(max(0, int((min(ys) - pad) / STEP_KM)), min(NY, int((max(ys) + pad) / STEP_KM) + 2)):
            for ix in range(max(0, int((min(xs) - pad) / STEP_KM)), min(NX, int((max(xs) + pad) / STEP_KM) + 2)):
                x, y = ix * STEP_KM, iy * STEP_KM
                if lake_mask[iy][ix] != 2:
                    if s03.point_in_poly(x, y, lp):
                        lake_mask[iy][ix] = 2
                    elif not lake_mask[iy][ix] and s03.dist_to_poly(x, y, lp, True) <= 0.085 * SCALE:
                        lake_mask[iy][ix] = 1

    town_by_dist = {n["district_id"]: [n["x_km"], n["y_km"]] for n in s03_doc["nodes"] if n["kind"] == "town"}
    town_by_dist.update({n["district_id"]: [n["x_km"], n["y_km"]] for n in s03_doc["nodes"] if n.get("placement")})
    node_xy = {n["id"]: [n["x_km"], n["y_km"]] for n in s03_doc["nodes"]}
    dist_center = {d["id"]: d["center_km"] for d in s03_doc["districts"]}

    seed_path = s03.STUDIO_DIR / "maps/step4/seeds" / f"{continent_id}-route-specs.json"
    if seed_path.is_file():
        all_specs = list(json.loads(seed_path.read_text(encoding="utf-8"))["routes"])
    else:
        all_specs = build_town_graph_routes(continent_id, s03_doc)

    if route_ids is None:
        selected = all_specs + build_feeder_and_border_routes(
            continent_id, s03_doc, dem, water_mask, river_entries, lake_polys, town_by_dist
        )
    else:
        full_pool = all_specs + build_feeder_and_border_routes(
            continent_id, s03_doc, dem, water_mask, river_entries, lake_polys, town_by_dist
        )
        want = set(route_ids)
        selected = [r for r in full_pool if r["id"] in want]
        missing = sorted(want - {r["id"] for r in selected})
        if missing:
            raise ValueError(f"Unknown route_id(s) for {continent_id}: {missing}")

    routes_out: list[dict[str, Any]] = []
    failed_routes: list[str] = []
    unbridged_water_routes: list[str] = []
    lake_crossing_routes: list[str] = []
    sea_crossing_routes: list[str] = []
    max_grade_all = 0.0
    worst_overshoot_m = 0.0

    for r in selected:
        rid = r["id"]
        is_pilot = rid == "link-teacup-meadows--kilnfire-terraces"
        raw_rclass = r.get("route_type") or "main_road"
        rclass = "main_road" if raw_rclass == "ancient_route" else raw_rclass
        if rclass not in rsg.DEFAULT_POLICIES:
            raise ValueError(f"Invalid route_type '{raw_rclass}' on route '{rid}'")

        # Keep only preset bridges still near their live hydrology centerline (drop stale pre-meander coords)
        live_by_hid = {rv["id"]: rv["centerline_smooth_km"] for rv in river_entries}
        bridges = [
            b
            for b in (r.get("bridge_crossings") or [])
            if b.get("hydrology_id") in live_by_hid
            and s03.dist_to_poly(float(b["x_km"]), float(b["y_km"]), live_by_hid[b["hydrology_id"]], closed=False) <= 0.12 * SCALE
        ]
        for key in ("from_poi_id", "to_poi_id"):
            if r.get(key) and r[key] not in node_xy:
                raise ValueError(f"{continent_id}/{rid}: {key} {r[key]!r} is not a Step 0-3 node")
        dropped = [b["id"] for b in r.get("bridge_crossings") or [] if b not in bridges]
        if dropped:
            print(f"[step4] {continent_id}/{rid}: seed bridges {dropped} cross no live river; re-detected from hydrology", file=sys.stderr)
        start_km = node_xy.get(r.get("from_poi_id")) or r.get("from_xy") or town_by_dist.get(r["from_district"]) or dist_center[r["from_district"]]
        goal_km = node_xy.get(r.get("to_poi_id")) or r.get("to_xy") or town_by_dist.get(r["to_district"]) or dist_center[r["to_district"]]
        via_km = parse_via_km(r, continent_id, rid, w_km=W_KM, h_km=H_KM)
        if via_km and is_pilot:
            raise ValueError(f"{continent_id}/{rid}: via_km is not supported on the bridge-pinned pilot route")
        if via_km:
            try:
                wps = route_multi_leg(dem, sea_mask, lake_mask, water_mask, [list(start_km), *via_km, list(goal_km)], bridges)
            except (ValueError, RuntimeError) as exc:
                raise type(exc)(f"{continent_id}/{rid}: {exc}") from exc
        elif is_pilot:
            if bridges:
                br_km = [float(bridges[0]["x_km"]), float(bridges[0]["y_km"])]
                leg1 = astar_dem_leg(dem, sea_mask, lake_mask, water_mask, start_km, br_km, br_km)
                leg2 = astar_dem_leg(dem, sea_mask, lake_mask, water_mask, br_km, goal_km, br_km)
                wps = leg1[:-1] + [br_km] + leg2[1:]
            else:
                wps = astar_dem_leg(dem, sea_mask, lake_mask, water_mask, start_km, goal_km, None)
        else:
            wps = astar_dem_leg(dem, sea_mask, lake_mask, water_mask, start_km, goal_km, None)

        bridges = auto_place_river_bridges(rid, wps, river_entries, bridges)
        excs = derive_dem_exceptions(rid, wps, rclass, dem, bridges)
        rep = rsg.evaluate_route(rid, wps, road_class=rclass, policies=POLICIES, exceptions=excs)
        # Authored via_km stops are the route's shape; the straight-segment re-route would discard them.
        if not rep.passed and not is_pilot and not via_km and any(f.code == "overlong_straight" for f in rep.findings):
            # Re-route steep hillside straight segments along the gentler downhill DEM contour (up to 2 contour anchors)
            anchors = [start_km, goal_km]
            for _attempt in range(3):
                if rep.passed or not any(f.code == "overlong_straight" for f in rep.findings):
                    break
                sf = next(f for f in rep.findings if f.code == "overlong_straight")
                mx = 0.5 * (sf.start_km[0] + sf.end_km[0])
                my = 0.5 * (sf.start_km[1] + sf.end_km[1])
                dx = sf.end_km[0] - sf.start_km[0]
                dy = sf.end_km[1] - sf.start_km[1]
                L = math.hypot(dx, dy) or 1.0
                px, py = -dy / L, dx / L
                best_choice = None
                m = 0.2 * SCALE
                for off_km in (0.20 * SCALE, 0.34 * SCALE, 0.52 * SCALE, 0.72 * SCALE):
                    cand_a = [max(m, min(W_KM - m, mx + px * off_km)), max(m, min(H_KM - m, my + py * off_km))]
                    cand_b = [max(m, min(W_KM - m, mx - px * off_km)), max(m, min(H_KM - m, my - py * off_km))]
                    za = s03.sample_grid(dem, cand_a[0], cand_a[1])
                    zb = s03.sample_grid(dem, cand_b[0], cand_b[1])
                    ordered_cands = [cand_a, cand_b] if za <= zb else [cand_b, cand_a]
                    for raw_mid in ordered_cands:
                        mid_km = s03.snap_to_dry_bank(raw_mid[0], raw_mid[1], dem, water_mask, river_entries, lake_polys)
                        sx_k, sy_k = start_km
                        gx_k, gy_k = goal_km
                        vx, vy = gx_k - sx_k, gy_k - sy_k
                        v2 = max(1e-9, vx * vx + vy * vy)
                        cand_anchors = sorted(
                            anchors[1:-1] + [mid_km],
                            key=lambda p: ((p[0] - sx_k) * vx + (p[1] - sy_k) * vy) / v2,
                        )
                        full_anchors = [start_km] + cand_anchors + [goal_km]
                        try:
                            wps_alt: list[list[float]] = []
                            for k_leg in range(len(full_anchors) - 1):
                                leg = astar_dem_leg(dem, sea_mask, lake_mask, water_mask, full_anchors[k_leg], full_anchors[k_leg + 1], None)
                                wps_alt = leg if k_leg == 0 else (wps_alt[:-1] + leg)
                            for _ in range(4):
                                sm = [wps_alt[0]]
                                for ki in range(1, len(wps_alt) - 1):
                                    nx_k = 0.25 * wps_alt[ki - 1][0] + 0.50 * wps_alt[ki][0] + 0.25 * wps_alt[ki + 1][0]
                                    ny_k = 0.25 * wps_alt[ki - 1][1] + 0.50 * wps_alt[ki][1] + 0.25 * wps_alt[ki + 1][1]
                                    cix = max(0, min(NX - 1, int(round(nx_k / STEP_KM))))
                                    ciy = max(0, min(NY - 1, int(round(ny_k / STEP_KM))))
                                    if not sea_mask[ciy][cix] and not lake_mask[ciy][cix]:
                                        sm.append([round(nx_k, 4), round(ny_k, 4)])
                                    else:
                                        sm.append(wps_alt[ki])
                                sm.append(wps_alt[-1])
                                wps_alt = sm
                            bridges_alt = auto_place_river_bridges(rid, wps_alt, river_entries, list(r.get("bridge_crossings") or []))
                            excs_alt = derive_dem_exceptions(rid, wps_alt, rclass, dem, bridges_alt)
                            rep_alt = rsg.evaluate_route(rid, wps_alt, road_class=rclass, policies=POLICIES, exceptions=excs_alt)
                            if best_choice is None or len(rep_alt.findings) < len(best_choice[3].findings):
                                best_choice = (wps_alt, bridges_alt, excs_alt, rep_alt, full_anchors)
                            if rep_alt.passed:
                                break
                        except RuntimeError:
                            pass
                    if best_choice is not None and best_choice[3].passed:
                        break
                if best_choice is not None and (best_choice[3].passed or len(best_choice[3].findings) <= len(rep.findings)):
                    wps, bridges, excs, rep, anchors = best_choice
                else:
                    break

        elevs = [round(s03.sample_grid(dem, p[0], p[1]), 1) for p in wps]
        segs_m = [math.hypot(wps[i + 1][0] - wps[i][0], wps[i + 1][1] - wps[i][1]) * 1000.0 for i in range(len(wps) - 1)]
        # Collect all bridge-covered interior vertices and merge adjacent spans so back-to-back bridges never dip below banks
        bridge_idx_set: set[int] = set()
        for br in bridges:
            bx, by = float(br["x_km"]), float(br["y_km"])
            rad_km = max(0.085 * SCALE, float(br.get("span_m", 80.0 * SCALE)) / 1000.0 * 0.65)
            for i in range(1, len(wps) - 1):
                if math.hypot(wps[i][0] - bx, wps[i][1] - by) <= rad_km:
                    bridge_idx_set.add(i)
        if bridge_idx_set:
            sorted_b = sorted(bridge_idx_set)
            runs: list[list[int]] = [[sorted_b[0]]]
            for idx in sorted_b[1:]:
                if idx <= runs[-1][-1] + 2:
                    runs[-1].extend(range(runs[-1][-1] + 1, idx + 1))
                else:
                    runs.append([idx])
            for run in runs:
                lo_i = max(0, run[0] - 1)
                hi_i = min(len(wps) - 1, run[-1] + 1)
                z_lo, z_hi = elevs[lo_i], elevs[hi_i]
                span_steps = max(1, hi_i - lo_i)
                for si in run:
                    t = (si - lo_i) / span_steps
                    in_riv_pt = any(s03.point_in_poly(wps[si][0], wps[si][1], rv["banks_polygon_km"]) for rv in river_entries)
                    sloped_deck_z = z_lo * (1.0 - t) + z_hi * t + (0.5 * SCALE if in_riv_pt else 0.0)
                    elevs[si] = round(max(elevs[si], sloped_deck_z, min(z_lo, z_hi)), 1)

        grades = [abs(elevs[i + 1] - elevs[i]) / max(1.0, segs_m[i]) * 100.0 for i in range(len(segs_m))]
        route_max_grade = round(max(grades, default=0.0), 1)
        max_grade_all = max(max_grade_all, route_max_grade)

        pts_m, _ = rsg.resample_polyline_m([(p[0] * 1000.0, p[1] * 1000.0) for p in wps], 5.0 * SCALE)
        unbridged_hits = 0
        lake_hits = 0
        sea_hits = 0
        for xm, ym in pts_m:
            x_km, y_km = xm / 1000.0, ym / 1000.0
            ix = max(0, min(NX - 1, int(round(x_km / STEP_KM))))
            iy = max(0, min(NY - 1, int(round(y_km / STEP_KM))))
            if sea_mask[iy][ix]:
                sea_hits += 1
            if any(s03.point_in_poly(x_km, y_km, lp) for lp in lake_polys):
                lake_hits += 1
            hit_rvs = [rv["id"] for rv in river_entries if s03.point_in_poly(x_km, y_km, rv["banks_polygon_km"])]
            if hit_rvs:
                on_bridge = any(
                    (b.get("hydrology_id") is None or b.get("hydrology_id") in hit_rvs)
                    and math.hypot(x_km - float(b["x_km"]), y_km - float(b["y_km"])) <= max(0.095 * SCALE, float(b.get("span_m", 80.0 * SCALE)) / 1000.0 * 0.75 + 0.04 * SCALE)
                    for b in bridges
                )
                if not on_bridge:
                    unbridged_hits += 1
        if unbridged_hits > 0:
            unbridged_water_routes.append(rid)
        if lake_hits > 0:
            lake_crossing_routes.append(rid)
        if sea_hits > 0:
            sea_crossing_routes.append(rid)

        for p in wps:
            worst_overshoot_m = max(worst_overshoot_m, max(-p[0], p[0] - W_KM, -p[1], p[1] - H_KM) * 1000.0)

        if not rep.passed or route_max_grade > 25.0 or unbridged_hits > 0 or lake_hits > 0 or sea_hits > 0:
            failed_routes.append(rid)

        length_km = round(sum(segs_m) / 1000.0, 2)
        walk_min = round(sum(segs_m) / (3.0 * 60.0), 1)
        entry: dict[str, Any] = {
            "id": rid,
            "from_district": r["from_district"],
            "to_district": r["to_district"],
            "gateway": r.get("gateway", rid),
            "route_type": rclass,
            "priority": r.get("priority", "P1"),
            "is_pilot": is_pilot,
            "is_inter_continent": bool(r.get("is_inter_continent", False)),
            "portal_id": r.get("portal_id"),
            "anchor_id": r.get("anchor_id"),
            "travel_mode": r.get("travel_mode") or "overland_road",
            "is_loop_trail": bool(r.get("is_loop_trail", False)),
            "length_km": length_km,
            "computed_walk_minutes": walk_min,
            "max_grade_pct": route_max_grade,
            "waypoints_km": wps,
            "elevation_profile_m": elevs,
            "bridge_crossings": bridges,
            "shape_exceptions": excs,
            "guardrail_passed": rep.passed,
            "guardrail_findings": [f.code for f in rep.findings],
            "guardrail_metrics": rep.metrics,
        }
        if is_pilot:
            entry["from_entrance_id"] = "maro-bell:gate-east-highway"
            entry["to_entrance_id"] = "gate-kilnwatch-south"
        routes_out.append(entry)

    # Junction continuity checks on shared endpoints
    junction_checks: list[dict[str, Any]] = []
    for i in range(len(routes_out)):
        for j in range(i + 1, len(routes_out)):
            ra, rb = routes_out[i], routes_out[j]
            for end_a, idx_a, next_a in ((ra["waypoints_km"][0], 0, 1), (ra["waypoints_km"][-1], -1, -2)):
                for end_b, idx_b, next_b in ((rb["waypoints_km"][0], 0, 1), (rb["waypoints_km"][-1], -1, -2)):
                    gap_m = round(math.hypot(end_a[0] - end_b[0], end_a[1] - end_b[1]) * 1000.0, 2)
                    if gap_m <= 10.0 * SCALE:
                        dz_m = round(abs(ra["elevation_profile_m"][idx_a] - rb["elevation_profile_m"][idx_b]), 2)
                        va = (ra["waypoints_km"][next_a][0] - end_a[0], ra["waypoints_km"][next_a][1] - end_a[1])
                        vb = (rb["waypoints_km"][next_b][0] - end_b[0], rb["waypoints_km"][next_b][1] - end_b[1])
                        la, lb = math.hypot(*va) or 1.0, math.hypot(*vb) or 1.0
                        ang_deg = round(math.degrees(math.acos(max(-1.0, min(1.0, (va[0] * vb[0] + va[1] * vb[1]) / (la * lb))))), 1)
                        junction_checks.append(
                            {
                                "route_a": ra["id"],
                                "route_b": rb["id"],
                                "xy_gap_m": gap_m,
                                "elev_gap_m": dz_m,
                                "approach_angle_deg": ang_deg,
                                "connected": gap_m <= 10.0 * SCALE and dz_m <= 2.0 * SCALE,
                            }
                        )
    broken_junctions = [jc for jc in junction_checks if not jc["connected"]]

    out_doc = {
        "schema_version": "4.1.0-step4-routes-l0",
        **lineage,
        "lineage": lineage,
        "world_bbox_km": s03_doc["world_bbox_km"],
        "vector_continent_id": continent_id,
        "title": f"{s03_doc['title'].split('—')[0].strip()} — Step 4 DEM A* Spline Routes ({len(routes_out)} Routes)",
        "frame_km": s03_doc["frame_km"],
        "landmass_km": s03_doc["landmass_km"],
        "islands_km": s03_doc["islands_km"],
        "hydrology": s03_doc["hydrology"],
        "districts": s03_doc["districts"],
        "nodes": s03_doc["nodes"],
        "routes": routes_out,
        "verification": {
            "routes_count": len(routes_out),
            "inter_continent_routes_count": sum(1 for x in routes_out if x.get("is_inter_continent")),
            "main_road_count": sum(1 for x in routes_out if x["route_type"] == "main_road" and not x.get("is_inter_continent")),
            "wilderness_trail_count": sum(1 for x in routes_out if x["route_type"] == "wilderness_trail"),
            "loop_trail_count": sum(1 for x in routes_out if x.get("is_loop_trail")),
            "guardrail_passed_count": sum(1 for x in routes_out if x["guardrail_passed"]),
            "total_bridges": sum(len(x["bridge_crossings"]) for x in routes_out),
            "failed_routes": failed_routes,
            "unbridged_water_routes": unbridged_water_routes,
            "lake_crossing_routes": lake_crossing_routes,
            "sea_crossing_routes": sea_crossing_routes,
            "junction_checks": junction_checks,
            "broken_junctions": broken_junctions,
            "max_grade_pct": round(max_grade_all, 1),
            "land_border_continuity_pct": s03_doc["verification"]["land_border_continuity_pct"],
            "frame_overshoot_m": round(worst_overshoot_m, 2),
        },
    }
    return out_doc, dem, sea_mask, water_mask


def render_three_continent_sheet(
    items: list[tuple[dict[str, Any], list[list[float]], list[list[bool]]]],
    out_png: Path,
    all_verified: bool = False,
) -> None:
    # World layout: each region drawn at its L0 world_bbox_km, so shared borders meet where world-topology.json puts them.
    min_x = min(d["world_bbox_km"][0] for d, _, _ in items)
    min_y = min(d["world_bbox_km"][1] for d, _, _ in items)
    max_x = max(d["world_bbox_km"][2] for d, _, _ in items)
    max_y = max(d["world_bbox_km"][3] for d, _, _ in items)
    scale = 1560.0 / (max_x - min_x)
    sx = sy = scale
    W = int(round((max_x - min_x) * scale)) + 40
    H = int(round((max_y - min_y) * scale)) + 130

    total_failed = sum(len(doc["verification"]["failed_routes"]) for doc, _, _ in items)
    status_tag = "Step 4 Verified" if (all_verified and total_failed == 0) else f"Step 4 WIP ({total_failed} routes FAIL)"
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
        f'<rect width="{W}" height="{H}" fill="#0b1120"/>',
        f'<text x="20" y="34" font-family="sans-serif" font-size="18" font-weight="700" fill="#f8fafc">{status_tag} — L0 World Layout (regions at world_bbox_km, portals from world-topology.json)</text>',
    ]
    sorted_items = sorted(items, key=lambda x: x[0]["vector_continent_id"])
    for pos, (doc, dem, sea_mask) in enumerate(sorted_items):
        ox = 20 + (doc["world_bbox_km"][0] - min_x) * scale
        oy = 84 + (doc["world_bbox_km"][1] - min_y) * scale
        pw, ph = doc["frame_km"]["width_km"] * scale, doc["frame_km"]["height_km"] * scale
        ny_g, nx_g = len(dem), len(dem[0])
        prof = s03.BIOME_PROFILES[doc["vector_continent_id"]]
        lr, lg, lb = prof["land_rgb"]
        hr, hg, hb = prof["high_rgb"]
        sea_col = "#286e82"

        def pts_s(pts: list[list[float]]) -> str:
            return " ".join(f"{ox + p[0]*sx:.1f},{oy + p[1]*sy:.1f}" for p in pts)

        isl_polys = "".join(f'<polygon points="{pts_s(isl)}"/>' for isl in doc.get("islands_km") or [])
        parts.append(
            f'<defs><clipPath id="fc_{pos}"><rect x="{ox}" y="{oy}" width="{pw}" height="{ph}"/></clipPath>'
            f'<clipPath id="lc_{pos}"><polygon points="{pts_s(doc["landmass_km"])}"/>{isl_polys}</clipPath></defs>'
        )
        parts.append(f'<rect x="{ox}" y="{oy}" width="{pw}" height="{ph}" fill="{sea_col}" stroke="none"/>')
        parts.append(f'<g clip-path="url(#fc_{pos})">')
        # Smooth hillshade clipped strictly to vector landmass + smooth islands (zero blocky shoreline pixels!)
        parts.append(f'<g clip-path="url(#lc_{pos})">')
        step = 2
        cw, ch = STEP_KM * step * sx + 0.8, STEP_KM * step * sy + 0.8
        for iy in range(0, ny_g - 1, step):
            for ix in range(0, nx_g - 1, step):
                z = dem[iy][ix]
                dzx = (dem[iy][min(nx_g - 1, ix + 1)] - dem[iy][max(0, ix - 1)]) / (2 * STEP_M)
                dzy = (dem[min(ny_g - 1, iy + 1)][ix] - dem[max(0, iy - 1)][ix]) / (2 * STEP_M)
                shade = max(0.76, min(1.20, 1.0 - dzx * 1.1 - dzy * 0.9))
                t = max(0.0, min(1.0, (z - 20.0 * SCALE) / max(100.0 * SCALE, prof["max_peak_m"] * SCALE - 20.0 * SCALE)))
                br_r = lr + (hr - lr) * t
                br_g = lg + (hg - lg) * t
                br_b = lb + (hb - lb) * t
                rr = int(min(255, br_r * shade))
                gg = int(min(255, br_g * shade))
                bb = int(min(255, br_b * shade))
                parts.append(f'<rect x="{ox + ix*STEP_KM*sx:.1f}" y="{oy + iy*STEP_KM*sy:.1f}" width="{cw:.1f}" height="{ch:.1f}" fill="rgb({rr},{gg},{bb})"/>')
        parts.append("</g>")
        # Crisp organic coastline & island shore outline
        parts.append(f'<polygon points="{pts_s(doc["landmass_km"])}" fill="none" stroke="#1b495c" stroke-width="1.4" opacity="0.65"/>')
        for isl in doc.get("islands_km") or []:
            parts.append(f'<polygon points="{pts_s(isl)}" fill="none" stroke="#1b495c" stroke-width="1.2" opacity="0.75"/>')

        rivers = [x for x in doc["hydrology"] if x.get("banks_polygon_km")]
        lakes = [x for x in doc["hydrology"] if x.get("kind") == "lake" and x.get("polygon_km")]
        parts.append(f'<g clip-path="url(#lc_{pos})">')
        for rv in rivers:
            parts.append(f'<polygon points="{pts_s(rv["banks_polygon_km"])}" fill="none" stroke="#0f3647" stroke-width="2.0"/>')
        for lk in lakes:
            parts.append(f'<polygon points="{pts_s(lk["polygon_km"])}" fill="none" stroke="#0f3647" stroke-width="2.0"/>')
        parts.append("</g>")
        for rv in rivers:
            parts.append(f'<polygon points="{pts_s(rv["banks_polygon_km"])}" fill="{sea_col}" stroke="none"/>')
        for lk in lakes:
            parts.append(f'<polygon points="{pts_s(lk["polygon_km"])}" fill="{sea_col}" stroke="none"/>')

        ordered_routes = sorted(
            doc["routes"],
            key=lambda r: 2 if r.get("is_inter_continent") else (1 if r["route_type"] == "main_road" else 0),
        )
        for r in ordered_routes:
            is_ic = r.get("is_inter_continent")
            is_p = r.get("is_pilot")
            is_main = is_ic or is_p or r["route_type"] == "main_road"
            col = "#38bdf8" if is_ic else ("#f59e0b" if is_p else ("#b45309" if is_main else "#475569"))
            sw = 3.4 if is_ic else (3.0 if is_p else (2.1 if is_main else 1.25))
            dash = "" if is_main else ' stroke-dasharray="3.5 2.5"'
            casing_w = sw + (2.0 if is_main else 1.1)
            parts.append(f'<polyline points="{pts_s(r["waypoints_km"])}" fill="none" stroke="#fff7ed" stroke-width="{casing_w:.1f}" stroke-linecap="round" opacity="{0.92 if is_main else 0.72}"/>')
            parts.append(f'<polyline points="{pts_s(r["waypoints_km"])}" fill="none" stroke="{col}" stroke-width="{sw:.1f}"{dash} stroke-linecap="round"/>')
            for br in r.get("bridge_crossings") or []:
                bx, by = ox + float(br["x_km"]) * sx, oy + float(br["y_km"]) * sy
                parts.append(f'<rect x="{bx-3.5:.1f}" y="{by-2.5:.1f}" width="7" height="5" rx="1" fill="#fef3c7" stroke="#7c2d12" stroke-width="1.1"/>')

        for n in doc["nodes"]:
            tx, ty = ox + n["x_km"] * sx, oy + n["y_km"] * sy
            if n["kind"] == "town":
                parts.append(f'<circle cx="{tx:.1f}" cy="{ty:.1f}" r="4.5" fill="#f59e0b" stroke="#0f172a" stroke-width="1.5"/>')
            elif n["kind"] == "dungeon":
                parts.append(f'<polygon points="{tx:.1f},{ty-4.2:.1f} {tx+4.2:.1f},{ty:.1f} {tx:.1f},{ty+4.2:.1f} {tx-4.2:.1f},{ty:.1f}" fill="#a855f7" stroke="#0f172a" stroke-width="1.1"/>')
            elif n["kind"] == "hunting_area":
                parts.append(f'<polygon points="{tx:.1f},{ty-3.8:.1f} {tx+3.5:.1f},{ty+3.2:.1f} {tx-3.5:.1f},{ty+3.2:.1f}" fill="#10b981" stroke="#0f172a" stroke-width="1.0"/>')
        parts.append("</g>")

        v = doc["verification"]
        name = doc["title"].split("—")[0].strip()
        parts.append(f'<rect x="{ox}" y="{oy-26}" width="{pw}" height="26" fill="#0f172a" stroke="#1e293b" stroke-width="1"/>')
        parts.append(
            f'<text x="{ox+8}" y="{oy-9}" font-family="sans-serif" font-size="11.5" font-weight="700" fill="#f8fafc">'
            f'{name} · {v["guardrail_passed_count"]}/{v["routes_count"]} routes ({v["wilderness_trail_count"]} trails) · {v["total_bridges"]} bridges · max {v["max_grade_pct"]}%</text>'
        )

    ids = {d["vector_continent_id"] for d, _, _ in items}
    for p in s03.load_l0()["topology"]["border_portals"]:
        if set(p["continents"]) <= ids:
            gx, gy = 20 + (p["world_xy_km"][0] - min_x) * scale, 84 + (p["world_xy_km"][1] - min_y) * scale
            parts.append(f'<circle cx="{gx:.1f}" cy="{gy:.1f}" r="6.0" fill="#38bdf8" stroke="#0f172a" stroke-width="1.8"><title>{p["id"]}</title></circle>')

    parts.append(f'<text x="20" y="{H-18}" font-family="monospace" font-size="12" fill="#cbd5e1">Cyan = L0 Border Portal Highway | Amber = Main Road | Dashed = D#/H# Wilderness Trail | Circle = Town | Purple = Dungeon | Green = Hunting Area</text>')
    parts.append("</svg>")
    out_svg = out_png.with_suffix(".svg")
    out_png.parent.mkdir(parents=True, exist_ok=True)
    out_svg.write_text("\n".join(parts) + "\n", encoding="utf-8")
    subprocess.run(["rsvg-convert", "-w", str(W), str(out_svg), "-o", str(out_png)], check=True)


def verify_cross_continent_seams(docs_by_id: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Both halves of a land border portal end on the same world point (0.01 m) at the same height (1 m)."""
    ends: dict[str, list[tuple[str, list[float], float]]] = {}
    for cid, doc in docs_by_id.items():
        x0, y0 = doc["world_bbox_km"][0], doc["world_bbox_km"][1]
        for r in doc["routes"]:
            if r.get("portal_id"):
                end = r["waypoints_km"][-1]
                ends.setdefault(r["portal_id"], []).append((cid, [x0 + end[0], y0 + end[1]], r["elevation_profile_m"][-1]))
    seam_issues: list[dict[str, Any]] = []
    for p in s03.load_l0()["topology"]["border_portals"]:
        built = [c for c in p["continents"] if c in docs_by_id]
        # Ferries end at a pier on dry land, not on the border, so only overland portals must meet.
        if len(built) == 2 and p["travel_mode"] != "port_ferry" and len(ends.get(p["id"], [])) != 2:
            have = [c for c, _, _ in ends.get(p["id"], [])]
            seam_issues.append({"portal_id": p["id"], "continents": built, "reason": "missing_side", "sides_built": have})
    for pid, sides in sorted(ends.items()):
        if len(sides) != 2:
            continue
        (ca, pa, za), (cb, pb, zb) = sides
        dxy_m = round(math.hypot(pa[0] - pb[0], pa[1] - pb[1]) * 1000.0, 3)
        dz_m = round(abs(za - zb), 2)
        if dxy_m > SEAM_XY_TOL_M or dz_m > SEAM_Z_TOL_M:
            seam_issues.append({"portal_id": pid, "continents": [ca, cb], "dxy_m": dxy_m, "dz_m": dz_m})
    return seam_issues


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generic Deterministic Step 4 DEM A* Road Pipeline.")
    parser.add_argument("--continent", action="append", default=[])
    parser.add_argument("--three-continents", action="store_true")
    parser.add_argument("--route-id", action="append", default=[])
    parser.add_argument("--out-dir", type=Path, default=ROOT / "content/studio/maps/step4")
    parser.add_argument("--step0-3-dir", type=Path, default=ROOT / "content/studio/maps/step0-3", help="Step 0-3 maps this run must match byte-for-byte; their sha256 is the step0_3_sha256 lineage")
    parser.add_argument("--out-json", type=Path, default=None)
    parser.add_argument("--out-png", type=Path, default=None)
    args = parser.parse_args(argv)

    all_dists = {json.loads(p.read_text(encoding="utf-8"))["id"]: json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "content/studio/districts").rglob("*.json")}
    all_nodes = {json.loads(p.read_text(encoding="utf-8"))["id"]: json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "content/studio/nodes").rglob("*.json")}

    is_default_pilot = False
    if args.three_continents:
        targets = THREE_CONNECTED_CONTINENTS
        rids = args.route_id or None
    elif args.continent:
        targets = args.continent
        rids = args.route_id or None
    else:
        targets = ["continent-01-hearthbloom-basin"]
        rids = args.route_id or DEFAULT_PILOT_CHAIN
        is_default_pilot = not bool(args.route_id)

    if args.out_json and len(targets) != 1:
        print("ERROR: --out-json requires a single target continent", file=sys.stderr)
        return 2

    args.out_dir.mkdir(parents=True, exist_ok=True)
    rendered = []
    docs_by_id: dict[str, dict[str, Any]] = {}
    failed = 0
    for cid in targets:
        try:
            doc, dem, sea_mask, _ = build_continent_step4(cid, rids, all_dists, all_nodes, args.step0_3_dir)
        except (ValueError, RuntimeError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        docs_by_id[cid] = doc
        v = doc["verification"]
        ok = (
            not v["failed_routes"]
            and not v["unbridged_water_routes"]
            and not v["lake_crossing_routes"]
            and not v["sea_crossing_routes"]
            and not v["broken_junctions"]
            and v["land_border_continuity_pct"] in (None, 100.0)
            and v["frame_overshoot_m"] == 0.0
        )
        if not ok:
            failed += 1
        print(
            f"[{'PASS' if ok else 'FAIL'}] {cid}: {v['guardrail_passed_count']}/{v['routes_count']} routes | "
            f"bridges={v['total_bridges']} | unbridged={v['unbridged_water_routes']} | lakes={v['lake_crossing_routes']} | "
            f"sea={v['sea_crossing_routes']} | junctions={len(v['junction_checks'])} (broken={len(v['broken_junctions'])}) | "
            f"max_grade={v['max_grade_pct']}% | failed={v['failed_routes']}"
        )
        rendered.append((doc, dem, sea_mask))

    # Written only after every continent built, so a stale parent never leaves a half-updated step4 dir.
    for cid, doc in docs_by_id.items():
        if args.out_json:
            out_p = args.out_json
        elif is_default_pilot:
            out_p = args.out_dir / "hearthbloom-step4-pilot-chain.json"
        else:
            out_p = args.out_dir / f"{cid}-step4.json"
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(s03.canonical_json(doc), encoding="utf-8")

    seam_issues = verify_cross_continent_seams(docs_by_id) if len(docs_by_id) > 1 else []
    if seam_issues:
        failed += len(seam_issues)
        print(f"[FAIL] cross-continent seams: {seam_issues}")
    elif len(docs_by_id) > 1:
        print(f"[PASS] cross-continent seams: <= {SEAM_XY_TOL_M} m XY and <= {SEAM_Z_TOL_M} m Z on every shared land portal")

    if args.out_png:
        render_three_continent_sheet(rendered, args.out_png, all_verified=(failed == 0))
        print(f"Rendered 3-continent Step 4 sheet: {args.out_png}")
    return refresh_studio_maps_index(args.out_json.parent if args.out_json else args.out_dir) if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
