#!/usr/bin/env python3
"""Generalized, polygon-safe independent Axis-4 (MAKES SENSE) town plan auditor.

Supports BOTH walled towns (wall.polygon + wall.t) AND unwalled towns (buildable_polygon + gate/wharf cutouts).
Enforces zero-loophole checks audited by Audy (P1 #2):
  1. CELL = 0.3 m raster flood-fill with math.ceil(PERSON_R / CELL) = 2 cells (>= 1.2 m strict clear corridor).
  2. Outer boundary blocking via buildable_polygon (or wall.polygon) minus explicit gate_cutouts / wharf / stair,
     preventing flood-fill from leaking outside unwalled towns.
  3. All open: true water channels + shoreline lake rasterized as blocked EXCEPT explicit bridges[] polygons.
  4. Street-vs-open-water bridge mandate: every street point crossing open: true water MUST lie inside a bridge
     polygon whose bridge width >= street width - EPS, and ZERO houses/landmarks/trees/stalls may overlap bridges.
  5. Independent MAX_GRADE <= 0.10 check on every street segment.
  6. In-auditor EV-3 radius check: max(hypot(x - cx, y - cy)) across all street nodes, gates, houses, POIs, and stalls <= TIER_BUDGETS[tier].
  7. In-auditor EV-1B Inbound Waterway Parity check: any channel (open OR closed/culvert) with an endpoint
     outside or within 2.5 m of buildable_polygon/wall perimeter (excluding lake outlets inside lake.polygon)
     MUST be backed by a matching Step 4 waterway (--step4, checked by segment distance <= 0.35 km & bearing
     <= 45 deg with exact step4_hydrology_id validation when declared) or explicitly flagged as
     source="step4_hydrology_request" (P2 backlog; emits P2 stale notice if Step 4 already satisfies it).
  8. --selftest runs core mutations (wet spawn, steep grade, EV-3 radius breach, unbacked EV-1B open/reversed/
     closed inbound creeks, wrong step4_hydrology_id) PLUS 1 independent mutation per bridge.

Exits 1 on any P1 finding.
"""
from __future__ import annotations

import copy
import json
import math
import sys
from collections import deque
from pathlib import Path

CELL = 0.3
PERSON_R = 0.6
EPS = 0.05
MAX_GRADE = 0.10
TIER_BUDGETS = {"capital": 110.0, "major": 65.0, "default": 40.0}


def seg_pt(p: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    l2 = dx * dx + dy * dy
    t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def in_poly(p: tuple[float, float], poly: list[tuple[float, float]]) -> bool:
    x, y = p
    inside = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def rect_poly(b: list[float]) -> list[tuple[float, float]]:
    return [(float(b[0]), float(b[1])), (float(b[2]), float(b[1])), (float(b[2]), float(b[3])), (float(b[0]), float(b[3]))]


def poly_bbox(poly: list[tuple[float, float]], pad: float = 0.0) -> tuple[float, float, float, float]:
    return (
        min(p[0] for p in poly) - pad,
        min(p[1] for p in poly) - pad,
        max(p[0] for p in poly) + pad,
        max(p[1] for p in poly) + pad,
    )


def poly_gap(P: list[tuple[float, float]], Q: list[tuple[float, float]]) -> float:
    if any(in_poly(p, Q) for p in P) or any(in_poly(q, P) for q in Q):
        return 0.0
    best = 1e9
    for p in P:
        for a, b in zip(Q, Q[1:] + Q[:1]):
            best = min(best, seg_pt(p, a, b))
    for q in Q:
        for a, b in zip(P, P[1:] + P[:1]):
            best = min(best, seg_pt(q, a, b))
    return best


def ground_h_from_plan(plan: dict, p: tuple[float, float]) -> float:
    em = plan.get("elevation_model") or {}
    mode = em.get("mode", "linear_y")
    if mode == "nw_slope":
        ox, oy = float(em.get("origin_x", 140.0)), float(em.get("origin_y", 140.0))
        dx, dy = float(em.get("dir_x", 0.55)), float(em.get("dir_y", 0.835))
        span = float(em.get("span_m", 90.0))
        top_h = float(em.get("top_h", 5.0))
        proj = (p[0] - ox) * dx + (p[1] - oy) * dy
        t = min(1.0, max(0.0, proj / max(1e-6, span)))
        return top_h * (1.0 - t)
    top_h = float(em.get("top_h", 6.0))
    y0 = float(em.get("slope_y0", 110.0))
    y1 = float(em.get("slope_y1", 180.0))
    return top_h * min(1.0, max(0.0, (y1 - p[1]) / max(1e-6, y1 - y0)))


def _extract_channels(water: dict, include_closed: bool = False) -> list[tuple[str, list[tuple[float, float]], float, dict]]:
    out = []
    # New schema: water["channels"] = [{"id":..., "open": bool, "w": float, "pts": [[x,y], ...], "source": ...}]
    for ch in water.get("channels") or []:
        if (include_closed or ch.get("open", True)) and len(ch.get("pts") or []) >= 2:
            pts2d = [(float(p[0]), float(p[1])) for p in ch["pts"]]
            out.append((str(ch.get("id", "channel")), pts2d, float(ch["w"]) / 2.0, ch))
    # Legacy schema compatibility
    for cname in ("millrace", "spillway"):
        ch = water.get(cname)
        if ch and (include_closed or ch.get("open", True)) and len(ch.get("pts") or []) >= 2:
            pts2d = [(float(p[0]), float(p[1])) for p in ch["pts"]]
            out.append((cname, pts2d, float(ch["w"]) / 2.0, ch))
    return out


def _compass_bearing(cx: float, cy: float, px: float, py: float) -> float:
    return (math.degrees(math.atan2(px - cx, -(py - cy))) + 360.0) % 360.0


def _angle_diff(a: float, b: float) -> float:
    d = abs(a - b) % 360.0
    return min(d, 360.0 - d)


def _closest_pt_on_seg(p: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> tuple[float, tuple[float, float]]:
    dx, dy = b[0] - a[0], b[1] - a[1]
    l2 = dx * dx + dy * dy
    t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2))
    q = (a[0] + t * dx, a[1] + t * dy)
    return math.hypot(p[0] - q[0], p[1] - q[1]), q


def _step4_has_inbound_waterway(
    step4: dict,
    town_id: str,
    entry_bearing: float,
    required_id: str | None = None,
    max_dist_km: float = 0.35,
    max_angle_deg: float = 45.0,
) -> tuple[bool, float, str]:
    nodes = step4.get("nodes") or []
    tn = next((n for n in nodes if n.get("id") == town_id), None)
    if not tn:
        return False, 999.0, "town-not-found-in-step4"
    tx = float(tn.get("x_km", tn.get("x", 0.0)))
    ty = float(tn.get("y_km", tn.get("y", 0.0)))
    best_dist = 999.0
    best_id = "none"
    for h in step4.get("hydrology") or []:
        kind = str(h.get("kind", "")).lower()
        if kind not in ("river", "creek", "stream", "canal", "aqueduct", "brook", "runnel"):
            continue
        hid = str(h.get("id", kind))
        if required_id and hid != required_id:
            continue
        raw_pts = h.get("centerline_smooth_km") or h.get("waypoints_km") or []
        pts = [(float(pt[0]), float(pt[1])) for pt in raw_pts if isinstance(pt, (list, tuple)) and len(pt) >= 2]
        if len(pts) < 2:
            continue
        for a, b in zip(pts, pts[1:]):
            # Sample sub-points along every segment so sparse vertices never create blind spots AND never bypass bearing check
            seg_len = math.hypot(b[0] - a[0], b[1] - a[1])
            steps = max(1, int(math.ceil(seg_len / 0.02)))
            for k in range(steps + 1):
                t = k / steps
                qx, qy = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
                d = math.hypot(qx - tx, qy - ty)
                if d < best_dist:
                    best_dist = d
                    best_id = hid
                if 1e-4 < d <= max_dist_km:
                    ang = _compass_bearing(tx, ty, qx, qy)
                    if _angle_diff(ang, entry_bearing) <= max_angle_deg:
                        return True, d, hid
    return False, best_dist, best_id


def _bridge_poly_and_width(br: dict) -> tuple[str, list[tuple[float, float]], float]:
    bid = str(br.get("id", "bridge"))
    if br.get("poly"):
        poly = [(float(p[0]), float(p[1])) for p in br["poly"]]
        w = float(br.get("w") or min(math.hypot(poly[1][0] - poly[0][0], poly[1][1] - poly[0][1]),
                                     math.hypot(poly[2][0] - poly[1][0], poly[2][1] - poly[1][1])))
        return bid, poly, w
    box = br["box"]
    poly = rect_poly(box)
    w = float(br.get("w") or min(abs(box[2] - box[0]), abs(box[3] - box[1])))
    return bid, poly, w


def audit(plan: dict, step4: dict | None = None) -> tuple[list[str], list[str]]:
    P1: list[str] = []
    P2: list[str] = []

    cx, cy = [float(v) for v in plan.get("center", [200.0, 200.0])]
    map_tier = str(plan.get("map_tier", "major"))
    r_budget = TIER_BUDGETS.get(map_tier, TIER_BUDGETS["default"])

    houses = plan["houses"]
    streets = plan["streets"]
    water = plan.get("water") or {}
    lake_poly = [(float(p[0]), float(p[1])) for p in (water.get("lake") or {}).get("polygon", [])]
    open_channels = _extract_channels(water)

    # Outer boundary: unwalled buildable_polygon OR walled wall.polygon
    is_walled = bool(plan.get("wall") and plan["wall"].get("polygon"))
    if is_walled:
        bound_poly = [(float(p[0]), float(p[1])) for p in plan["wall"]["polygon"]]
        wall_ht = float(plan["wall"].get("t", 2.4)) / 2.0
    elif plan.get("buildable_polygon"):
        bound_poly = [(float(p[0]), float(p[1])) for p in plan["buildable_polygon"]]
        wall_ht = 0.0
    else:
        P1.append("missing both wall.polygon and buildable_polygon")
        return P1, P2

    bound_edges = list(zip(bound_poly, bound_poly[1:] + bound_poly[:1]))
    bound_bbox = poly_bbox(bound_poly, pad=6.0)

    bridges = [_bridge_poly_and_width(br) for br in (plan.get("bridges") or [])]
    bridge_bboxes = [(bid, *poly_bbox(bp), bp, bw) for bid, bp, bw in bridges]

    pois = plan.get("pois") or []
    landmarks: list[tuple[str, list[tuple[float, float]]]] = []
    for p in pois:
        if p.get("poly"):
            landmarks.append((p["id"], [(float(q[0]), float(q[1])) for q in p["poly"]]))
        elif p.get("box"):
            landmarks.append((p["id"], rect_poly(p["box"])))
        for wi, w in enumerate(p.get("wings") or []):
            landmarks.append((f"{p['id']}-wing{wi}", rect_poly(w)))

    stalls: list[tuple[str, list[tuple[float, float]]]] = []
    for si, st in enumerate(plan.get("stalls") or []):
        if st.get("poly"):
            stalls.append((st.get("id", f"stall-{si}"), [(float(q[0]), float(q[1])) for q in st["poly"]]))
        elif st.get("box"):
            stalls.append((st.get("id", f"stall-{si}"), rect_poly(st["box"])))

    trees = [(float(t["xy"][0]), float(t["xy"][1])) for t in (plan.get("trees") or [])]

    # 0. In-auditor EV-3 Radius Budget Check (all street points, gates, and house vertices)
    max_node_r = 0.0
    max_node_lbl = ""
    for s in streets:
        for pt in s["pts"]:
            r = math.hypot(float(pt[0]) - cx, float(pt[1]) - cy)
            if r > max_node_r:
                max_node_r, max_node_lbl = r, f"street:{s['id']}"
    for gk, gv in (plan.get("gates") or {}).items():
        r = math.hypot(float(gv["xy"][0]) - cx, float(gv["xy"][1]) - cy)
        if r > max_node_r:
            max_node_r, max_node_lbl = r, f"gate:{gk}"
    if max_node_r > r_budget + 1e-6:
        P1.append(f"EV-3 radius breach: {max_node_lbl} at r={max_node_r:.1f}m > {r_budget:.0f}m ({map_tier} tier)")

    for h in houses:
        hr = max(math.hypot(float(p[0]) - cx, float(p[1]) - cy) for p in h["poly"])
        if hr > r_budget + 1e-6:
            P1.append(f"EV-3 radius breach: house {h['id']} corner at r={hr:.1f}m > {r_budget:.0f}m ({map_tier} tier)")

    for lname, lpoly in landmarks:
        lr = max(math.hypot(p[0] - cx, p[1] - cy) for p in lpoly)
        if lr > r_budget + 1e-6:
            P1.append(f"EV-3 radius breach: landmark {lname} corner at r={lr:.1f}m > {r_budget:.0f}m ({map_tier} tier)")
    for sname, spoly in stalls:
        sr = max(math.hypot(p[0] - cx, p[1] - cy) for p in spoly)
        if sr > r_budget + 1e-6:
            P1.append(f"EV-3 radius breach: stall {sname} corner at r={sr:.1f}m > {r_budget:.0f}m ({map_tier} tier)")

    # 0b. EV-1B Inbound Waterway Parity Check (catch invented creeks/canals — open OR closed, either endpoint — without Step 4 backing)
    town_id = str(plan.get("town_id", ""))
    all_channels = _extract_channels(water, include_closed=True)
    for cname, cpts, _, cmeta in all_channels:
        src = str(cmeta.get("source") or "").strip().lower()
        declared_hid = str(cmeta.get("step4_hydrology_id") or "").strip() or None
        endpoints = [("start", cpts[0]), ("end", cpts[-1])]
        for ep_lbl, ep in endpoints:
            # Outlets discharging directly into the overworld lake cove are covered by EV-1 lake parity, not inbound creeks
            if lake_poly and in_poly(ep, lake_poly):
                continue
            d_edge = min(seg_pt(ep, a, b) for a, b in bound_edges)
            is_perimeter_cross = (not in_poly(ep, bound_poly)) or (d_edge <= 2.5)
            if not is_perimeter_cross:
                continue
            entry_bearing = _compass_bearing(cx, cy, ep[0], ep[1])
            if src == "in_town_spring":
                P1.append(
                    f"EV-1B invalid source on {cname} ({ep_lbl}): claims 'in_town_spring' but touches/crosses perimeter at {ep} "
                    f"(d_edge={d_edge:.1f}m, bearing={entry_bearing:.0f}deg)"
                )
            elif step4 is not None:
                if src == "step4_hydrology":
                    if not declared_hid:
                        P1.append(f"EV-1B missing step4_hydrology_id on {cname} ({ep_lbl}) with source='step4_hydrology'")
                    else:
                        ok_s4, near_km, near_id = _step4_has_inbound_waterway(step4, town_id, entry_bearing, required_id=declared_hid)
                        if not ok_s4:
                            P1.append(
                                f"EV-1B UNBACKED_INBOUND_WATERWAY ({cname} {ep_lbl}): declared step4_hydrology_id='{declared_hid}' "
                                f"not found within 0.35km & <=45deg of {entry_bearing:.0f}deg (nearest_match={near_id} @ {near_km:.2f}km)"
                            )
                else:
                    ok_s4, near_km, near_id = _step4_has_inbound_waterway(step4, town_id, entry_bearing)
                    if ok_s4:
                        if src == "step4_hydrology_request":
                            P2.append(
                                f"EV-1B STALE_HYDROLOGY_REQUEST ({cname} {ep_lbl} @ {entry_bearing:.0f}deg): Step 4 already has matching "
                                f"waterway '{near_id}' @ {near_km:.2f}km — flip source to 'step4_hydrology' + step4_hydrology_id='{near_id}'"
                            )
                    else:
                        if src == "step4_hydrology_request" and cmeta.get("hydrology_request_note"):
                            P2.append(
                                f"EV-1B STEP4_HYDROLOGY_REQUEST ({cname} {ep_lbl} @ {entry_bearing:.0f}deg): Step 4 has no waterway within 0.35km "
                                f"(nearest={near_id} @ {near_km:.2f}km); queued: {cmeta['hydrology_request_note']}"
                            )
                        else:
                            P1.append(
                                f"EV-1B UNBACKED_INBOUND_WATERWAY ({cname} {ep_lbl}): crosses perimeter at {ep} ({entry_bearing:.0f}deg) "
                                f"but Step 4 has no waterway in that sector <=45deg (nearest={near_id} @ {near_km:.2f}km)"
                            )
            else:
                if src == "step4_hydrology_request" and cmeta.get("hydrology_request_note"):
                    P2.append(
                        f"EV-1B STEP4_HYDROLOGY_REQUEST ({cname} {ep_lbl} @ {entry_bearing:.0f}deg): queued for Step 4/5: "
                        f"{cmeta['hydrology_request_note']}"
                    )
                elif src != "step4_hydrology" or not declared_hid:
                    P1.append(
                        f"EV-1B UNBACKED_INBOUND_WATERWAY ({cname} {ep_lbl}): touches/crosses perimeter at {ep} ({entry_bearing:.0f}deg) "
                        f"without Step 4 backing (pass --step4 or declare source='step4_hydrology'+step4_hydrology_id / 'step4_hydrology_request')"
                    )

    # 1. House/house overlap & slot check
    house_polys = [(h["id"], [(float(p[0]), float(p[1])) for p in h["poly"]]) for h in houses]
    for i, (hid, fp) in enumerate(house_polys):
        for oid, op in house_polys[i + 1:]:
            g = poly_gap(fp, op)
            if g <= 0.01:
                P1.append(f"overlap house/house {hid} x {oid}")
            elif 0.2 <= g < 1.5 - 1e-6:
                P1.append(f"illegal slot {g:.2f} m between {hid} and {oid}")
            elif g < 0.2:
                P2.append(f"unattached touch {g:.2f} m between {hid} and {oid}")

    # 2. House vs streets, landmarks, boundary, lake, open water, and bridges
    for hid, fp in house_polys:
        for s in streets:
            pts = [(float(p[0]), float(p[1])) for p in s["pts"]]
            d = min(seg_pt(p, a, b) for p in fp for a, b in zip(pts, pts[1:]))
            if d < float(s["w"]) / 2.0 - EPS:
                P1.append(f"overlap house/street {hid} on {s['id']} (d={d:.2f}m)")
        for lname, lpoly in landmarks:
            if poly_gap(fp, lpoly) <= 0.01:
                P1.append(f"overlap house/landmark {hid} on {lname}")
        if not all(in_poly(p, bound_poly) for p in fp):
            P1.append(f"house outside buildable boundary: {hid}")
        if is_walled:
            d_wall = min(seg_pt(p, a, b) for p in fp for a, b in bound_edges)
            if d_wall < wall_ht - EPS:
                P1.append(f"house on wall band: {hid} (d={d_wall:.2f}m)")
        if lake_poly and any(in_poly(p, lake_poly) for p in fp):
            P1.append(f"house in lake: {hid}")
        for cname, cpts, chw, _ in open_channels:
            dc = min(seg_pt(p, a, b) for p in fp for a, b in zip(cpts, cpts[1:]))
            if dc < chw - EPS:
                P1.append(f"overlap house/water {hid} on {cname} (d={dc:.2f}m)")
        for bid, _, _, _, _, bp, _ in bridge_bboxes:
            if poly_gap(fp, bp) <= 0.01:
                P1.append(f"overlap house/bridge {hid} on {bid}")

    # 2a. Landmarks & stalls vs boundary, lake, and open water (Audy P2 #2 parity)
    for kind_lbl, items in (("landmark", landmarks), ("stall", stalls)):
        for iname, ipoly in items:
            if not all(in_poly(p, bound_poly) for p in ipoly):
                P1.append(f"{kind_lbl} outside buildable boundary: {iname}")
            if lake_poly and any(in_poly(p, lake_poly) for p in ipoly):
                P1.append(f"{kind_lbl} in lake: {iname}")
            for cname, cpts, chw, _ in open_channels:
                dc = min(seg_pt(p, a, b) for p in ipoly for a, b in zip(cpts, cpts[1:]))
                if dc < chw - EPS:
                    P1.append(f"overlap {kind_lbl}/water {iname} on {cname} (d={dc:.2f}m)")

    # 2b. No landmark, stall, or tree overlapping any bridge
    for bid, bx0, by0, bx1, by1, bp, _ in bridge_bboxes:
        for lname, lpoly in landmarks:
            if poly_gap(lpoly, bp) <= 0.01:
                P1.append(f"overlap landmark/bridge {lname} on {bid}")
        for sname, spoly in stalls:
            if poly_gap(spoly, bp) <= 0.01:
                P1.append(f"overlap stall/bridge {sname} on {bid}")
        for ti, (tx, ty) in enumerate(trees):
            if (bx0 - 0.6 <= tx <= bx1 + 0.6 and by0 - 0.6 <= ty <= by1 + 0.6 and
                    (in_poly((tx, ty), bp) or min(seg_pt((tx, ty), a, b) for a, b in zip(bp, bp[1:] + bp[:1])) < 0.5)):
                P1.append(f"overlap tree/bridge tree-{ti} on {bid}")

    # 3. Independent street grade check (<= MAX_GRADE) AND Street-vs-Open-Water Bridge Coverage check
    def covering_bridge_width(pt: tuple[float, float]) -> float:
        best_w = 0.0
        for _, bx0, by0, bx1, by1, bp, bw in bridge_bboxes:
            if bx0 <= pt[0] <= bx1 and by0 <= pt[1] <= by1 and in_poly(pt, bp):
                best_w = max(best_w, bw)
        return best_w

    for s in streets:
        pts = s["pts"]
        sw = float(s["w"])
        for a, b in zip(pts, pts[1:]):
            ax, ay = float(a[0]), float(a[1])
            bx, by = float(b[0]), float(b[1])
            dist = math.hypot(bx - ax, by - ay)
            if dist > 0.5:
                ha = float(a[2]) if len(a) >= 3 else ground_h_from_plan(plan, (ax, ay))
                hb = float(b[2]) if len(b) >= 3 else ground_h_from_plan(plan, (bx, by))
                grade = abs(hb - ha) / dist
                if grade > MAX_GRADE + 1e-6:
                    P1.append(f"street {s['id']} grade {grade:.3f} > {MAX_GRADE}")
            # Sample centerline + edges across open water channels
            if open_channels and dist > 0.05:
                steps = max(2, int(math.ceil(dist / 0.4)))
                ux, uy = (bx - ax) / dist, (by - ay) / dist
                nx_v, ny_v = -uy, ux
                unbridged_hit = False
                narrow_bridge_hit = False
                for k in range(steps + 1):
                    t = k / steps
                    px, py = ax + (bx - ax) * t, ay + (by - ay) * t
                    for off in (-sw * 0.42, 0.0, sw * 0.42):
                        q = (px + nx_v * off, py + ny_v * off)
                        in_ch = any(
                            min(seg_pt(q, ca, cb) for ca, cb in zip(cpts, cpts[1:])) <= chw
                            for _, cpts, chw, _ in open_channels
                        )
                        if in_ch:
                            bw = covering_bridge_width(q)
                            if bw <= 0.0:
                                unbridged_hit = True
                            elif bw < sw - EPS:
                                narrow_bridge_hit = True
                if unbridged_hit:
                    P1.append(f"unbridged street/water crossing on {s['id']}")
                if narrow_bridge_hit:
                    P1.append(f"bridge narrower than street on {s['id']} (street w={sw:.1f}m)")

    # 4. Walkability flood-fill raster (CELL=0.3 m, rad_c=ceil(0.6/0.3)=2 -> >= 1.2 m clear width)
    all_x = [p[0] for p in bound_poly]
    all_y = [p[1] for p in bound_poly]
    harbour = plan.get("harbour") or {}
    quay_poly = [(float(p[0]), float(p[1])) for p in (harbour.get("quay") or [])]
    stair_pts = [(float(p[0]), float(p[1])) for p in (harbour.get("cliff_stair") or [])]
    if quay_poly:
        all_x += [p[0] for p in quay_poly]
        all_y += [p[1] for p in quay_poly]
    if stair_pts:
        all_x += [p[0] for p in stair_pts]
        all_y += [p[1] for p in stair_pts]

    min_x, max_x = min(all_x) - 10.0, max(all_x) + 10.0
    min_y, max_y = min(all_y) - 10.0, max(all_y) + 10.0
    nx = int((max_x - min_x) / CELL) + 1
    ny = int((max_y - min_y) / CELL) + 1

    fountain = next((a for a in (plan.get("areas") or []) if a.get("id") == "fountain-basin"), None)
    fcx, fcy, fr = (float(fountain["c"][0]), float(fountain["c"][1]), float(fountain["r"])) if fountain else (0.0, 0.0, -1.0)
    flume_poly = rect_poly(water["wheel_flume"]["box"]) if water.get("wheel_flume") else None
    quay_bbox = poly_bbox(quay_poly) if quay_poly else None
    stair_bbox = (
        min(p[0] for p in stair_pts) - 2.5,
        min(p[1] for p in stair_pts) - 2.5,
        max(p[0] for p in stair_pts) + 2.5,
        max(p[1] for p in stair_pts) + 2.5,
    ) if stair_pts else None
    stair_half_w = float(harbour.get("stair_w", 3.2)) / 2.0

    gates = {
        k: ((float(v["xy"][0]), float(v["xy"][1])), float(v.get("cutout_r") or (4.5 if v.get("kind") == "gate" else 3.0)))
        for k, v in (plan.get("gates") or {}).items()
    }

    solid_polys = [fp for _, fp in house_polys] + [lp for _, lp in landmarks] + [sp for _, sp in stalls]
    if flume_poly:
        solid_polys.append(flume_poly)
    solid_bboxes = [(*poly_bbox(poly), poly) for poly in solid_polys]
    chan_bboxes = [
        (cname, *poly_bbox(cpts, pad=chw + 0.5), list(zip(cpts, cpts[1:])), chw)
        for cname, cpts, chw, _ in open_channels
    ]

    def on_bridge(x: float, y: float) -> bool:
        for _, bx0, by0, bx1, by1, bp, _ in bridge_bboxes:
            if bx0 <= x <= bx1 and by0 <= y <= by1 and in_poly((x, y), bp):
                return True
        return False

    blocked = [[True] * nx for _ in range(ny)]
    for j in range(ny):
        y = min_y + j * CELL
        for i in range(nx):
            x = min_x + i * CELL
            p = (x, y)
            on_stair = bool(
                stair_bbox and stair_bbox[0] <= x <= stair_bbox[2] and stair_bbox[1] <= y <= stair_bbox[3]
                and any(seg_pt(p, a, b) <= stair_half_w for a, b in zip(stair_pts, stair_pts[1:]))
            )
            on_quay = bool(
                quay_bbox and quay_bbox[0] <= x <= quay_bbox[2] and quay_bbox[1] <= y <= quay_bbox[3]
                and in_poly(p, quay_poly)
            )
            in_town = bound_bbox[0] <= x <= bound_bbox[2] and bound_bbox[1] <= y <= bound_bbox[3] and in_poly(p, bound_poly)
            near_gate = any(
                abs(x - gx) <= gr and abs(y - gy) <= gr and math.hypot(x - gx, y - gy) <= gr
                for (gx, gy), gr in gates.values()
            )
            # Perimeter block: outside buildable_polygon is blocked EXCEPT gate cutouts, quay, and stair!
            if not (in_town or on_quay or on_stair or near_gate):
                continue
            if lake_poly and in_poly(p, lake_poly) and not (on_quay or on_stair):
                continue
            if is_walled and in_town and not near_gate and not on_stair:
                if min(seg_pt(p, a, b) for a, b in bound_edges) < wall_ht:
                    continue
            if fr > 0 and abs(x - fcx) <= fr and abs(y - fcy) <= fr and math.hypot(x - fcx, y - fcy) <= fr:
                continue
            in_open_water = False
            for _, cx0, cy0, cx1, cy1, cedges, chw in chan_bboxes:
                if cx0 <= x <= cx1 and cy0 <= y <= cy1:
                    if min(seg_pt(p, a, b) for a, b in cedges) <= chw:
                        in_open_water = True
                        break
            if in_open_water and not on_bridge(x, y):
                continue
            hit = False
            for bx0, by0, bx1, by1, poly in solid_bboxes:
                if bx0 <= x <= bx1 and by0 <= y <= by1 and in_poly(p, poly):
                    hit = True
                    break
            if hit:
                continue
            if any(abs(x - tx) < 0.5 and abs(y - ty) < 0.5 and math.hypot(x - tx, y - ty) < 0.45 for tx, ty in trees):
                continue
            blocked[j][i] = False

    rad_c = math.ceil(PERSON_R / CELL)
    offsets = [
        (di, dj)
        for dj in range(-rad_c, rad_c + 1)
        for di in range(-rad_c, rad_c + 1)
        if (di * di + dj * dj) * CELL * CELL <= (PERSON_R + 0.05) ** 2
    ]
    passable = [[True] * nx for _ in range(ny)]
    for j in range(ny):
        row_b = blocked[j]
        for i in range(nx):
            if row_b[i]:
                for di, dj in offsets:
                    ii, jj = i + di, j + dj
                    if 0 <= ii < nx and 0 <= jj < ny:
                        passable[jj][ii] = False

    def to_cell(pt: tuple[float, float]) -> tuple[int, int]:
        return (int(round((pt[0] - min_x) / CELL)), int(round((pt[1] - min_y) / CELL)))

    sp = (float(plan["spawn"][0]), float(plan["spawn"][1]))
    sx, sy = to_cell(sp)
    if not (0 <= sx < nx and 0 <= sy < ny) or not passable[sy][sx]:
        P1.append(f"spawn cell blocked/wet at {plan['spawn']}")

    visited = [[False] * nx for _ in range(ny)]
    if 0 <= sx < nx and 0 <= sy < ny and passable[sy][sx]:
        q = deque([(sx, sy)])
        visited[sy][sx] = True
        while q:
            ux, uy = q.popleft()
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx2, ny2 = ux + dx, uy + dy
                if 0 <= nx2 < nx and 0 <= ny2 < ny and not visited[ny2][nx2] and passable[ny2][nx2]:
                    visited[ny2][nx2] = True
                    q.append((nx2, ny2))

    def reachable(pt: tuple[float, float], radius_cells: int = 3) -> bool:
        qx, qy = to_cell(pt)
        for dj in range(-radius_cells, radius_cells + 1):
            for di in range(-radius_cells, radius_cells + 1):
                ii, jj = qx + di, qy + dj
                if 0 <= ii < nx and 0 <= jj < ny and visited[jj][ii]:
                    return True
        return False

    for h in houses:
        fx, fy = -float(h["ey"][0]), -float(h["ey"][1])
        probe = (float(h["door"][0]) + fx * 1.2, float(h["door"][1]) + fy * 1.2)
        if not reachable(probe, radius_cells=3):
            P1.append(f"door of {h['id']} not reachable at {probe}")

    for p in pois:
        if p.get("access"):
            if not reachable((float(p["access"][0]), float(p["access"][1])), radius_cells=3):
                P1.append(f"POI {p['id']} access not reachable at {p['access']}")

    for gk, (gxy, _) in gates.items():
        if not reachable(gxy, radius_cells=4):
            P1.append(f"gate {gk} not reachable at {gxy}")

    # Every bridge center + custom audit probes MUST be reachable
    for bid, _, _, _, _, bp, _ in bridge_bboxes:
        bc = (sum(p[0] for p in bp) / len(bp), sum(p[1] for p in bp) / len(bp))
        if not reachable(bc, radius_cells=3):
            P1.append(f"bridge {bid} center not reachable at {bc}")

    for pr in (plan.get("audit_probes") or []):
        if not reachable((float(pr["xy"][0]), float(pr["xy"][1])), radius_cells=3):
            P1.append(f"probe {pr['label']} not reachable at {pr['xy']}")

    return P1, P2


def run_selftest(plan: dict, step4: dict | None = None) -> None:
    """Mutation tests proving audit() catches real make-sense, EV-3, & EV-1B failures (zero false greens)."""
    total = 0

    # M1: Spawn placed inside open water -> MUST fail
    water = plan.get("water") or {}
    channels = _extract_channels(water)
    wet_pt = None
    if channels:
        cpts = channels[0][1]
        # pick midpoint of first segment (away from bridges if possible)
        wet_pt = [0.5 * (cpts[0][0] + cpts[1][0]), 0.5 * (cpts[0][1] + cpts[1][1])]
    elif water.get("lake", {}).get("polygon"):
        lp = water["lake"]["polygon"]
        wet_pt = [sum(p[0] for p in lp) / len(lp), sum(p[1] for p in lp) / len(lp)]
    assert wet_pt is not None, "selftest needs water to test wet spawn"
    m1 = copy.deepcopy(plan)
    m1["spawn"] = wet_pt
    p1, _ = audit(m1, step4=step4)
    assert any("spawn cell blocked" in x for x in p1), f"M1 failed to catch wet spawn: {p1}"
    total += 1

    # M2: Steep street grade (>10%) -> MUST fail
    m2 = copy.deepcopy(plan)
    cx, cy = plan.get("center", [200.0, 200.0])
    m2["streets"].append({"id": "bad-steep", "w": 4.0, "pts": [[cx, cy, 0.0], [cx, cy - 15.0, 5.0]]})
    p1, _ = audit(m2, step4=step4)
    assert any("bad-steep" in x and "grade" in x for x in p1), f"M2 failed to catch steep street: {p1}"
    total += 1

    # M3: EV-3 radius breach -> MUST fail
    m3 = copy.deepcopy(plan)
    tier = str(plan.get("map_tier", "major"))
    over_r = TIER_BUDGETS.get(tier, 40.0) + 12.0
    m3["streets"].append({"id": "bad-over-radius", "w": 4.0, "pts": [[cx, cy, 0.0], [cx + over_r, cy, 0.0]]})
    p1, _ = audit(m3, step4=step4)
    assert any("EV-3 radius breach" in x for x in p1), f"M3 failed to catch EV-3 radius breach: {p1}"
    total += 1

    # M4a/M4b need a flank with no real Step 4 waterway, else a live creek (e.g. NW of Tava Fair) backs the mutation
    dx, dy = -1.0, -1.0
    if step4 is not None:
        town_id = str(plan.get("town_id", ""))
        dx, dy = next(
            (d for d in ((0.0, -1.0), (1.0, -1.0), (1.0, 0.0), (-1.0, -1.0), (-1.0, 0.0), (0.0, 1.0))
             if not _step4_has_inbound_waterway(step4, town_id, _compass_bearing(0.0, 0.0, *d))[0]),
            (dx, dy),
        )

    # M4a: EV-1B unbacked open inbound creek crossing outer perimeter (start) -> MUST fail
    m4 = copy.deepcopy(plan)
    m4.setdefault("water", {}).setdefault("channels", []).append({
        "id": "bad-invented-creek",
        "open": True,
        "w": 3.0,
        "pts": [[cx + dx * over_r, cy + dy * over_r], [cx + dx * 25.0, cy + dy * 25.0]],
    })
    p1, _ = audit(m4, step4=step4)
    assert any("EV-1B UNBACKED_INBOUND_WATERWAY" in x and "bad-invented-creek" in x for x in p1), (
        f"M4a failed to catch unbacked inbound waterway: {p1}"
    )
    total += 1

    # M4b: EV-1B reversed-pts closed wall culvert (end crosses perimeter, open: false) -> MUST fail
    m4b = copy.deepcopy(plan)
    m4b.setdefault("water", {}).setdefault("channels", []).append({
        "id": "bad-reversed-culvert",
        "open": False,
        "w": 2.5,
        "pts": [[cx + dx * 20.0, cy + dy * 20.0], [cx + dx * over_r, cy + dy * over_r]],
    })
    p1, _ = audit(m4b, step4=step4)
    assert any("EV-1B UNBACKED_INBOUND_WATERWAY" in x and "bad-reversed-culvert" in x for x in p1), (
        f"M4b failed to catch reversed closed culvert: {p1}"
    )
    total += 1

    # M4c: EV-1B wrong declared step4_hydrology_id -> MUST fail when --step4 is provided
    if step4 is not None:
        m4c = copy.deepcopy(plan)
        m4c.setdefault("water", {}).setdefault("channels", []).append({
            "id": "bad-wrong-step4-id",
            "open": True,
            "w": 2.5,
            "source": "step4_hydrology",
            "step4_hydrology_id": "nonexistent-phantom-creek",
            "pts": [[cx - over_r, cy - over_r], [cx - 25.0, cy - 25.0]],
        })
        p1, _ = audit(m4c, step4=step4)
        assert any("EV-1B UNBACKED_INBOUND_WATERWAY" in x and "bad-wrong-step4-id" in x for x in p1), (
            f"M4c failed to catch wrong step4_hydrology_id: {p1}"
        )
        total += 1

    # M5..: Independent per-bridge deletion -> EACH bridge deleted alone MUST fail!
    orig_bridges = plan.get("bridges") or []
    for idx, br in enumerate(orig_bridges):
        bid = br.get("id", f"bridge-{idx}")
        mb = copy.deepcopy(plan)
        mb["bridges"] = [b for j, b in enumerate(orig_bridges) if j != idx]
        p1, _ = audit(mb, step4=step4)
        assert any("unbridged street/water crossing" in x or "not reachable" in x for x in p1), (
            f"Bridge mutation failed when deleting {bid}: {p1}"
        )
        total += 1

    print(f"audit_town_plan selftest: OK ({total}/{total} mutations caught, incl. EV-1B inbound waterway + {len(orig_bridges)} independent bridge deletions)")


USAGE = "Usage: audit_town_plan.py <plan.json> [--step4 <step4.json>] [--selftest]"


def usage_error(msg: str) -> None:
    print(f"audit_town_plan: error: {msg}\n{USAGE}", file=sys.stderr)
    raise SystemExit(2)


def main() -> None:
    args = sys.argv[1:]
    selftest = False
    step4_data = None
    paths = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--selftest":
            selftest = True
            i += 1
        elif a == "--step4":
            if i + 1 >= len(args) or args[i + 1].startswith("--"):
                usage_error("--step4 needs a <step4.json> path")
            step4_data = json.loads(Path(args[i + 1]).read_text(encoding="utf-8"))
            i += 2
        elif a.startswith("--"):
            usage_error(f"unknown flag {a}")
        else:
            paths.append(a)
            i += 1
    if not paths:
        usage_error("missing <plan.json>")
    if len(paths) != 1:
        usage_error(f"expected one <plan.json>, got {len(paths)} paths: {' '.join(paths)}")
    plan_path = Path(paths[0])
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if selftest:
        run_selftest(plan, step4=step4_data)
    P1, P2 = audit(plan, step4=step4_data)
    for msg in P1:
        print("P1:", msg)
    for msg in P2:
        print("P2:", msg)
    print(f"audit_town_plan: P1={len(P1)} P2={len(P2)}")
    raise SystemExit(1 if P1 else 0)


if __name__ == "__main__":
    main()
