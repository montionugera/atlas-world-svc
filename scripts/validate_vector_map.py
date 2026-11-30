#!/usr/bin/env python3
"""Deterministic validator for True-Metric Vector Map JSONs (F-291)."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VECTOR_PATH = ROOT / "content" / "studio" / "maps" / "hearthbloom-vector.json"
CONTINENT_PATH = ROOT / "content" / "studio" / "continents" / "continent-01-hearthbloom-basin.json"


def _poly_len(pts: list[list[float]]) -> float:
    return sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1))


def _dist_to_polyline(pt: list[float], poly: list[list[float]]) -> float:
    px, py = float(pt[0]), float(pt[1])
    best = float("inf")
    for i in range(len(poly) - 1):
        ax, ay = float(poly[i][0]), float(poly[i][1])
        bx, by = float(poly[i + 1][0]), float(poly[i + 1][1])
        dx, dy = bx - ax, by - ay
        l2 = dx * dx + dy * dy
        t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
        d = math.hypot(px - (ax + t * dx), py - (ay + t * dy))
        if d < best:
            best = d
    return best


def validate(vector_path: Path = VECTOR_PATH, continent_path: Path = CONTINENT_PATH) -> list[str]:
    errors: list[str] = []
    doc = json.loads(vector_path.read_text(encoding="utf-8"))
    cont = json.loads(continent_path.read_text(encoding="utf-8"))

    frame = doc.get("frame_km") or {}
    w = float(frame.get("width_km") or 0)
    h = float(frame.get("height_km") or 0)
    speed = float(frame.get("walk_speed_mps") or 0)
    if w <= 0 or h <= 0 or speed <= 0:
        errors.append(f"invalid frame_km: width={w}, height={h}, speed={speed}")
        return errors

    def check_pt(pt: list[float], label: str) -> None:
        if not isinstance(pt, list) or len(pt) != 2:
            errors.append(f"{label}: invalid point {pt!r}")
            return
        x, y = float(pt[0]), float(pt[1])
        if not (0.0 <= x <= w and 0.0 <= y <= h):
            errors.append(f"{label}: point {[x, y]} outside frame [0..{w}, 0..{h}]")

    districts = doc.get("districts") or []
    d_ids = {d["id"] for d in districts}
    want_d_ids = set(cont.get("district_ids") or [])
    if d_ids != want_d_ids:
        errors.append(f"district mismatch: missing={sorted(want_d_ids - d_ids)} extra={sorted(d_ids - want_d_ids)}")
    for d in districts:
        check_pt(d.get("center_km"), f"district:{d['id']}.center_km")
        for idx, pt in enumerate(d.get("polygon_km") or []):
            check_pt(pt, f"district:{d['id']}.polygon_km[{idx}]")

    routes = doc.get("routes") or []
    r_ids = {r["id"] for r in routes}
    want_r_ids = {l["id"] for l in (cont.get("district_links") or [])}
    if r_ids != want_r_ids:
        errors.append(f"route mismatch: missing={sorted(want_r_ids - r_ids)} extra={sorted(r_ids - want_r_ids)}")
    nodes_by_id = {n["id"]: n for n in (doc.get("nodes") or []) if "id" in n}
    hydro_by_id = {h["id"]: h for h in (doc.get("hydrology") or []) if "id" in h}

    for r in routes:
        pts = r.get("waypoints_km") or []
        if len(pts) < 2:
            errors.append(f"route:{r['id']} needs >= 2 waypoints")
            continue
        for idx, pt in enumerate(pts):
            check_pt(pt, f"route:{r['id']}.waypoints_km[{idx}]")
        calc_km = round(_poly_len(pts), 2)
        if abs(calc_km - float(r.get("length_km", -1))) > 0.02:
            errors.append(f"route:{r['id']} length_km={r.get('length_km')} != computed {calc_km}")
        calc_min = round(calc_km * 1000.0 / (speed * 60.0), 1)
        if abs(calc_min - float(r.get("computed_walk_minutes", -1))) > 0.2:
            errors.append(f"route:{r['id']} computed_walk_minutes={r.get('computed_walk_minutes')} != {calc_min}")

        # Automated POI entrance snap check (F-294)
        for end_idx, poi_key, ent_key in ((0, "from_poi_id", "from_entrance_id"), (-1, "to_poi_id", "to_entrance_id")):
            poi_id = r.get(poi_key)
            ent_id = r.get(ent_key)
            if poi_id and ent_id:
                poi = nodes_by_id.get(poi_id)
                ent = next((e for e in (poi or {}).get("entrances", []) if e.get("id") == ent_id), None)
                if not ent:
                    errors.append(f"route:{r['id']} missing entrance '{ent_id}' on POI '{poi_id}'")
                else:
                    snap_km = math.hypot(pts[end_idx][0] - ent["x_km"], pts[end_idx][1] - ent["y_km"])
                    if snap_km > 0.01:
                        errors.append(f"route:{r['id']} endpoint does not snap to {poi_id}.{ent_id} (gap {snap_km:.3f} km > 0.01 km)")

        # Automated intentional bridge crossing check (F-294)
        for br in r.get("bridge_crossings") or []:
            bpt = [br.get("x_km"), br.get("y_km")]
            check_pt(bpt, f"bridge:{br.get('id')}")
            d_route = _dist_to_polyline(bpt, pts)
            if d_route > 0.02:
                errors.append(f"route:{r['id']} bridge '{br.get('id')}' off road polyline by {d_route:.3f} km")
            hydro = hydro_by_id.get(br.get("hydrology_id", ""))
            if not hydro or not hydro.get("waypoints_km"):
                errors.append(f"route:{r['id']} bridge '{br.get('id')}' references unknown hydrology '{br.get('hydrology_id')}'")
            else:
                d_hydro = _dist_to_polyline(bpt, hydro["waypoints_km"])
                if d_hydro > 0.02:
                    errors.append(f"route:{r['id']} bridge '{br.get('id')}' off water '{br.get('hydrology_id')}' by {d_hydro:.3f} km")

        # Automated walkable slope grade check (F-294)
        elevs = r.get("elevation_profile_m")
        if elevs is not None:
            if len(elevs) != len(pts):
                errors.append(f"route:{r['id']} elevation_profile_m length {len(elevs)} != waypoints {len(pts)}")
            else:
                for i in range(len(pts) - 1):
                    seg_m = math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) * 1000.0
                    grade = abs(float(elevs[i + 1]) - float(elevs[i])) / max(1.0, seg_m)
                    if grade > 0.25:
                        errors.append(f"route:{r['id']} segment {i} grade {grade:.2%} exceeds walkable 25% cap")

    transports = doc.get("transports") or []
    t_ids = {t["id"] for t in transports}
    want_t_ids = {t["id"] for t in (cont.get("transport_links") or [])}
    if t_ids != want_t_ids:
        errors.append(f"transport mismatch: missing={sorted(want_t_ids - t_ids)} extra={sorted(t_ids - want_t_ids)}")
    for t in transports:
        for idx, pt in enumerate(t.get("waypoints_km") or []):
            check_pt(pt, f"transport:{t['id']}.waypoints_km[{idx}]")

    for n in doc.get("nodes") or []:
        check_pt([n.get("x_km"), n.get("y_km")], f"node:{n.get('id')}")
        if n.get("district_id") not in d_ids:
            errors.append(f"node:{n.get('id')} unknown district_id={n.get('district_id')}")

    for hydro in doc.get("hydrology") or []:
        for idx, pt in enumerate(hydro.get("waypoints_km") or []):
            check_pt(pt, f"hydro:{hydro.get('id')}[{idx}]")
        if hydro.get("center_km"):
            check_pt(hydro["center_km"], f"hydro:{hydro.get('id')}.center_km")

    return errors


def main() -> int:
    errs = validate()
    if errs:
        for e in errs:
            print(f"FAIL: {e}", file=sys.stderr)
        return 1
    doc = json.loads(VECTOR_PATH.read_text(encoding="utf-8"))
    print(
        f"OK: {VECTOR_PATH.name} validated cleanly "
        f"({len(doc['districts'])} districts, {len(doc['routes'])} routes, "
        f"{len(doc['transports'])} transports, {len(doc['nodes'])} nodes, "
        f"{doc['frame_km']['width_km']}x{doc['frame_km']['height_km']} km)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
