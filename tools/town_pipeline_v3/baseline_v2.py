#!/usr/bin/env python3
"""Run the F-296 rules against a v2 town plan (red proof on baseline 684a93d0d).

    baseline_v2.py contract <maro_bell_v2.json>              v2 plan read as a v3 plan, through town_v3.check
    baseline_v2.py layers23 <maro_bell_v2.json>              layer 2 and 3 rules on what the v2 plan can express
    baseline_v2.py cases    <maro_bell_v2.json> <out.json>   controller cases for maro_bell_town_v2.tscn

The v2 plan declares no edge types, node kinds or connectors; the adapter invents none.
Mass height is the collider the v2 scene script builds (half the lot height, 0.90 x 0.88 footprint).
"""
import collections
import json
import math
import sys
from pathlib import Path

import town_v3
from town_v3 import add, inside, sub, unit

ROUTE = [(-39.5, 88.5, 3.2), (-36.5, 81.8, 3.2), (-25.07, 56.3, 5.2), (-4.68, 10.51, 5.2),
         (-5.65, -7.76, 5.2), (-7.41, -10.19, 5.2), (-10.52, -14.48, 8.4)]
ROUTE_WIDTHS = [7.4, 7.4, 6.6, 5.0, 5.0, 5.0]
ROOF_STARTS = [("stair_craft_nw_entry__head", [-11.11, 8.4, -15.29]),
               ("playtest_roof_Lot_Res_Cottage_Mid3", [33.42, 12.5, -25.98]),
               ("playtest_roof_Lot_Res_Gatehouse_Out1", [51.3, 8.5, -9.79])]
UNDER_TIER = [("playtest_under_terrace_walk_north", [35.5, 5.3, 1.0], [0.0, -1.0]),
              ("beside__stair_craft_nw_entry__+1", [-2.82, 5.2, -9.81], [-0.587, -0.810]),
              ("beside__stair_craft_nw_entry__-1", [-8.48, 5.2, -5.71], [-0.587, -0.810])]


def lot_footprint(lot):
    yaw = math.radians(lot["yaw_deg"])
    hx, hz = lot["size"][0] * 0.90 / 2, lot["size"][2] * 0.88 / 2
    out = []
    for lx, lz in ((-hx, -hz), (hx, -hz), (hx, hz), (-hx, hz)):
        out.append([lot["x"] + lx * math.cos(yaw) + lz * math.sin(yaw), lot["z"] - lx * math.sin(yaw) + lz * math.cos(yaw)])
    return out


def zones(v2):
    return [z for z in v2["paving_zones"] if z.get("polygon")]


def as_v3_plan(v2):
    levels = {}

    def level(y):
        name = f"y{y}"
        levels[name] = y
        return name

    def level_at(p, fallback):
        ys = [z["y"] for z in zones(v2) if inside(p, [tuple(q) for q in z["polygon"]])]
        return level(max(ys) if ys else fallback)

    nodes, roads = [], []

    def node(nid, p, lv):
        nodes.append({"id": nid, "x": p[0], "z": p[1], "level": lv, "kind": ""})
        return nid

    for r in v2["roads"]:
        pts = r["points"] + ([r["points"][0]] if r.get("closed") else [])
        ids = [node(f"{r['id']}#{i}", p, level_at(p, r["y"])) for i, p in enumerate(pts)]
        for i in range(len(ids) - 1):
            roads.append({"id": f"{r['id']}[{i}]", "from": ids[i], "to": ids[i + 1], "width": r["width"], "kind": r["kind"]})
    for s in v2["stairs"]:
        a = node(f"{s['id']}#bot", (s["x_bot"], s["z_bot"]), level(s["y_bot"]))
        b = node(f"{s['id']}#top", (s["x_top"], s["z_top"]), level(s["y_top"]))
        roads.append({"id": s["id"], "from": a, "to": b, "width": s["width"], "kind": "stair"})
    for br in v2["bridges"]:
        a = node(f"{br['id']}#0", (br["x0"], br["z0"]), level(br.get("y0", br["y"])))
        b = node(f"{br['id']}#1", (br["x1"], br["z1"]), level(br.get("y1", br["y"])))
        roads.append({"id": br["id"], "from": a, "to": b, "width": br["width"], "kind": "ramp"})
    spawn = v2["player_spawn"]
    node("n_spawn", (spawn["x"], spawn["z"]), level_at((spawn["x"], spawn["z"]), 5.2))

    masses = [{"id": l["id"], "footprint": lot_footprint(l), "y": l["y"], "height": l["size"][1] * 0.5} for l in v2["building_lots"]]
    for b in v2["garden_beds"]:
        masses.append({"id": b["id"], "y": b["y"], "height": 0.34,
                       "footprint": [[b["x0"], b["z0"]], [b["x1"], b["z0"]], [b["x1"], b["z1"]], [b["x0"], b["z1"]]]})
    for i, t in enumerate(v2["garden_trees"]):
        masses.append({"id": t.get("id") or f"garden_tree_{i}", "y": t["y"], "height": 6.0,
                       "footprint": [[t["x"] - 0.3, t["z"] - 0.3], [t["x"] + 0.3, t["z"] - 0.3], [t["x"] + 0.3, t["z"] + 0.3], [t["x"] - 0.3, t["z"] + 0.3]]})
    return {"scale_contract": v2["scale_contract"], "levels": levels, "spawn": {"node": "n_spawn"},
            "nodes": nodes, "roads": roads, "masses": masses, "water": [],
            "courts": [{"id": z["id"], "level": level(z["y"]), "polygon": z["polygon"]} for z in zones(v2)]}


RULES = [("all edges typed", ("edge_untyped",)),
         ("every road ends at door/gate/stair/road", ("road_end_unterminated", "open_edge_uncovered")),
         ("every level change has a stair", ("level_change_without_stair",)),
         ("clear corridor width", ("corridor_too_narrow", "mass_on_walkway")),
         ("no tier overlap in plan", ("tier_overlap",)),
         ("no mass top within step or jump of a walkway", ("mass_top_in_reach",))]


def contract(v2):
    violations, _ = town_v3.check(as_v3_plan(v2))
    counts = collections.Counter(code for code, _ in violations)
    first = {}
    for code, msg in violations:
        first.setdefault(code, msg)
    red = 0
    for rule, codes in RULES:
        n = sum(counts[c] for c in codes)
        red += n > 0
        example = next((first[c] for c in codes if c in first), "")
        print(f"RULE {rule}: {'RED' if n else 'GREEN'} ({n} violation(s)) {example}")
    print(f"CONTRACT_RESULT {'RED' if red else 'GREEN'} rules_red={red}/{len(RULES)}")
    return 1 if red else 0


OLD_BED_KERB_M = 0.34
OLD_HARDCODED_TREES = 24


def corridors(v2):
    out = []
    for r in v2["roads"]:
        pts = [tuple(p) for p in r["points"]] + ([tuple(r["points"][0])] if r.get("closed") else [])
        for a, b in zip(pts, pts[1:]):
            if a == b:
                continue
            v = unit(sub(b, a))
            n = (-v[1], v[0])
            half = r["width"] / 2
            out.append((r["id"], [add(a, n, -half), add(b, n, -half), add(b, n, half), add(a, n, half)], v))
    return out


def layers23(v2):
    lanes = corridors(v2)
    step = v2["scale_contract"]["max_step_up_m"]
    apron = 1.5
    beds = {b["id"]: [(b["x0"], b["z0"]), (b["x1"], b["z0"]), (b["x1"], b["z1"]), (b["x0"], b["z1"])] for b in v2["garden_beds"]}
    gates = [(g["id"], (g["x"], g["z"])) for g in v2["landmarks"] if g.get("kind") == "gate"]
    rows = []

    def row(rule, bad, total, example, absent=False):
        state = "ABSENT" if absent else ("RED" if bad else "GREEN")
        rows.append(state)
        print(f"RULE {rule}: {state} ({bad}/{total}) {example}")

    ends = [(f"{b['id']} end", (b[x], b[z])) for b in v2["bridges"] for x, z in (("x0", "z0"), ("x1", "z1"))]
    ends += [(f"{w['id']} end", tuple(p)) for w in v2["city_walls"] for p in (w["points"][0], w["points"][-1])]
    off = []
    for name, p in ends:
        gid, at = min(gates, key=lambda g: math.hypot(*sub(p, g[1])))
        gap = math.hypot(*sub(p, at))
        if town_v3.ANCHOR_EPS_M < gap < 12.0:
            off.append(f"{name} is {gap:.2f} m off {gid}")
    row("a. walls and bridges start on gate anchors", len(off), len(ends), "; ".join(off[:2]) or "v2 gates are points with no anchors")
    row("a. bridge and parapets fit the gate opening", 0, len(gates), "v2 gates declare no opening, towers, lintel or plinth", absent=True)

    roads = {r["id"]: r for r in v2["roads"]}
    lots = v2["building_lots"]
    bad = []
    for lot in lots:
        road = roads.get(lot.get("front_road"))
        if road is None or "door_local_z" not in lot:
            bad.append(f"{lot['id']} names no door or road")
            continue
        yaw = math.radians(lot["yaw_deg"])
        door = (lot["x"] + lot["door_local_z"] * math.sin(yaw), lot["z"] + lot["door_local_z"] * math.cos(yaw))
        pts = [tuple(p) for p in road["points"]] + ([tuple(road["points"][0])] if road.get("closed") else [])
        gap = min(town_v3.seg_dist(door, a, b) for a, b in zip(pts, pts[1:])) - road["width"] / 2
        if gap > apron or abs(road["y"] - lot["y"]) > town_v3.HEIGHT_MATCH_M:
            bad.append(f"{lot['id']} door is {gap:.1f} m from {road['id']} (road y {road['y']}, lot y {lot['y']})")
    row(f"b. door within {apron} m of its road at floor level", len(bad), len(lots), "; ".join(bad[:2]))

    polys = [(lot["id"], lot_footprint(lot)) for lot in lots]
    slots = []
    for i, (ia, pa) in enumerate(polys):
        for ib, pb in polys[i + 1:]:
            if town_v3.boxes_gap(town_v3.bbox(pa), town_v3.bbox(pb)) < 0.8 and not town_v3.polys_overlap(pa, pb):
                gap = town_v3.poly_gap(pa, pb)
                if town_v3.SEAL_M < gap < 0.8:
                    slots.append(f"{ia} and {ib} leave {gap:.2f} m")
    row("d. no collider slot under capsule + margin", len(slots), len(polys), "; ".join(slots[:2]))
    row("c. ground never above a deck, meets rims in the band", 0, 0,
        "v2 plan carries no solved ground; playtest measured grass 0.7-1.05 m above the south bridge deck (findings.json)", absent=True)

    in_lane = [f"{bid} lies across {rid}" for bid, poly in beds.items() for rid, lane, _ in lanes if town_v3.polys_overlap(poly, lane)]
    row("e. beds only outside corridors", len({s.split()[0] for s in in_lane}), len(beds), "; ".join(in_lane[:2]))
    skew = []
    for bid, poly in beds.items():
        _, lane, tangent = min(lanes, key=lambda l: town_v3.poly_gap(poly, l[1]))
        if min(abs(town_v3.cross((1.0, 0.0), tangent)), abs(town_v3.dot((1.0, 0.0), tangent))) > town_v3.TANGENT_SIN:
            skew.append(bid)
    row("e. beds aligned to the road tangent", len(skew), len(beds), ", ".join(skew[:3]))
    trees = [(t.get("id") or f"ambient_tree_{i}", (t["x"], t["z"]), t.get("bed")) for i, t in enumerate(v2["garden_trees"] + v2["ambient_trees"])]
    loose = [tid for tid, p, bed in trees if bed not in beds or not inside(p, beds[bed])]
    row("e. trees only in beds or tree pits", len(loose), len(trees), f"{', '.join(loose[:3])}; {OLD_HARDCODED_TREES} more trees were placed by C# outside the plan")
    on_road = [f"{tid} in {rid}" for tid, p, _ in trees for rid, lane, _ in lanes if inside(p, lane)]
    row("e. no trunk inside a corridor", len(on_road), len(trees), "; ".join(on_road[:2]) or "plan trees clear; the avenue tree 0.9 m off the centreline was one of the C# trees, absent from the plan", absent=not on_road)
    row("e. bed kerb at most half the step limit", int(OLD_BED_KERB_M > step / 2), 1, f"kerb {OLD_BED_KERB_M} m against step {step} m (constant in the old builder)")
    red = rows.count("RED")
    print(f"LAYERS23_RESULT {'RED' if red else 'GREEN'} rules_red={red} absent={rows.count('ABSENT')} of {len(rows)}")
    return 1 if red else 0


def cases(v2):
    lanes = [{"id": "route", "pts": [[x, y, z] for x, z, y in ROUTE]}]
    for i, width in enumerate(ROUTE_WIDTHS):
        (ax, az, ay), (bx, bz, by) = ROUTE[i], ROUTE[i + 1]
        u = unit((bx - ax, bz - az))
        v = (-u[1], u[0])
        for offset in (0.0, width / 2 - 1.0, -(width / 2 - 1.0)):
            a, b = add((ax, az), v, offset), add((bx, bz), v, offset)
            lanes.append({"id": f"route_seg{i}@{offset:+.2f}", "pts": [[a[0], ay, a[1]], [b[0], by, b[1]]]})
    exits = []
    forecourt = [tuple(p) for p in next(z for z in zones(v2) if z["id"] == "south_bridge_forecourt")["polygon"]]
    sign = 1.0 if town_v3.signed_area2(forecourt) > 0 else -1.0
    for i in range(0, len(forecourt), 4):
        a, b = forecourt[i], forecourt[(i + 1) % len(forecourt)]
        d = unit(sub(b, a))
        n = (d[1] * sign, -d[0] * sign)
        mid = add(a, sub(b, a), 0.5)
        start = add(mid, n, -1.2)
        exits.append({"id": f"forecourt_edge_{i}", "type": "paving_edge_to_water", "expect": "recovers",
                      "from": [start[0], 3.2, start[1]], "dir": list(n), "edge_mid": list(mid)})
    bridge = v2["bridges"][0]
    u = unit((bridge["x1"] - bridge["x0"], bridge["z1"] - bridge["z0"]))
    mid = ((bridge["x0"] + bridge["x1"]) / 2, (bridge["z0"] + bridge["z1"]) / 2)
    for side in (1.0, -1.0):
        n = (-u[1] * side, u[0] * side)
        edge = add(mid, n, bridge["width"] / 2)
        start = add(edge, n, -1.2)
        exits.append({"id": f"bridge_side_{side:+.0f}", "type": "bridge_side", "expect": "recovers",
                      "from": [start[0], (bridge["y0"] + bridge["y1"]) / 2, start[1]], "dir": list(n), "edge_mid": list(edge)})
    return {
        "scene": "res://scenes/towns/maro_bell_town_v2.tscn",
        "lanes": lanes, "exits": exits,
        "landings": [{"id": i, "pos": p} for i, p in ROOF_STARTS],
        "under_tier": [{"id": i, "from": p, "dir": d, "seconds": 5.0} for i, p, d in UNDER_TIER],
        "masses": [{"id": l["id"], "poly": lot_footprint(l), "y": l["y"]} for l in v2["building_lots"]],
        "tiers": [{"id": z["id"], "poly": z["polygon"], "y": z["y"]} for z in zones(v2)],
    }


def main(argv):
    v2 = json.loads(Path(argv[2]).read_text())
    if argv[1] == "contract":
        return contract(v2)
    if argv[1] == "layers23":
        return layers23(v2)
    Path(argv[3]).write_text(json.dumps(cases(v2), indent=1))
    print(f"wrote {argv[3]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
