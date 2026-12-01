#!/usr/bin/env python3
"""Minimal synthetic repros for the 7 F-300 follow-up town v3 wall-builder cases
(plus an 8th defect found in build_walls post construction) and live-plan check.
"""
import copy
import json
import math
import sys
from pathlib import Path

REPO = Path("/Users/pasitnusso/workspace/repos/atlas-world-svc/.claude/worktrees/_release")
sys.path.insert(0, str(REPO / "tools/town_pipeline_v3"))

import town_v3
import test_town_v3


def make_plan(courts, spawn_pt, parapets=None):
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
        "levels": {"town": 5.2},
        "nodes": [{"id": "n_spawn", "x": spawn_pt[0], "z": spawn_pt[1], "level": "town", "kind": "junction"}],
        "spawn": {"node": "n_spawn", "yaw_deg": 0.0},
        "route": ["n_spawn"],
        "roads": [],
        "courts": list(courts),
        "masses": [],
        "gates": [],
        "city_walls": [],
        "water": [],
        "planting": {"beds": [], "pits": [], "trees": []},
        "probes": [],
        "ground_walks": [],
    }


def court_from_corners(cid, corners, edges=None):
    runs = test_town_v3._court(*corners)
    poly = [list(a) for a, _ in runs]
    return {
        "id": cid,
        "level": "town",
        "polygon": poly,
        "edges": list(edges) if edges is not None else ["wall"] * len(poly),
    }


def uncovered_gap_m(derived):
    pieces = derived["pieces"]
    covers = town_v3.wall_covers(derived["walls"] + derived["posts"], pieces)
    boxes = [town_v3.bbox(poly) for _, poly, _ in covers]
    tol = town_v3.WALL_COVER_TOL_M
    total_gap = 0.0
    for rec in derived["boundary"]:
        if rec["type"] != "wall" or rec["backed_by"]:
            continue
        own, a, b, ya, yb = rec["piece"], rec["a"], rec["b"], rec["ya"], rec["yb"]
        length = math.dist(a, b)
        x0, z0 = min(a[0], b[0]) - tol, min(a[1], b[1]) - tol
        x1, z1 = max(a[0], b[0]) + tol, max(a[1], b[1]) + tol
        held = []
        for cid, poly, span in (c for c, box in zip(covers, boxes)
                                if c[0] != own and box[0] <= x1 and x0 <= box[2] and box[1] <= z1 and z0 <= box[3]):
            for t0, t1 in town_v3._near(a, b, poly, tol):
                steps = max(1, math.ceil(length * (t1 - t0) / 0.01))
                ts = [t0 + (t1 - t0) * k / steps for k in range(steps + 1)]
                ok = [
                    span(town_v3.add(a, town_v3.sub(b, a), t))[0] - town_v3.WALL_COVER_RISE_M
                    <= ya + (yb - ya) * t
                    <= span(town_v3.add(a, town_v3.sub(b, a), t))[1] + town_v3.WALL_COVER_RISE_M
                    for t in ts
                ]
                held += [(ts[k], ts[k + 1]) for k in range(len(ts) - 1) if ok[k] and ok[k + 1]]
        merged = []
        for t0, t1 in sorted(held):
            if merged and t0 <= merged[-1][1] + 1e-9:
                merged[-1] = (merged[-1][0], max(merged[-1][1], t1))
            else:
                merged.append((t0, t1))
        covered = sum(t1 - t0 for t0, t1 in merged)
        gap = max(0.0, 1.0 - covered) * length
        if gap > 1e-4:
            total_gap += gap
    return total_gap


def max_wall_deck_area(derived):
    worst = 0.0
    for w in derived["walls"] + derived["posts"]:
        lo, hi = min(w["ys"]), max(w["seen"])
        for q in derived["pieces"]:
            for tri in town_v3._triangles(q["poly"]):
                cm = town_v3._common(w["footprint"], tri)
                area = town_v3._area(cm)
                if area > 1e-9 and lo - town_v3.HEIGHT_MATCH_M <= town_v3.height(q, town_v3.centroid(cm)) < hi:
                    worst = max(worst, town_v3._tri_overlap(w["footprint"], q["poly"]))
    return worst


def run_pipeline(plan):
    viols = None
    derived = None
    check_exc = None
    bake_exc = None
    cb_viols = None
    try:
        viols, derived = town_v3.check(plan)
    except Exception as e:
        check_exc = f"{type(e).__name__}: {e}"
        return viols, derived, check_exc, bake_exc, cb_viols
    try:
        baked = town_v3.bake(plan)
        cb_viols = town_v3.check_bake(plan, baked)
    except Exception as e:
        bake_exc = f"{type(e).__name__}: {str(e).splitlines()[0]}"
    return viols, derived, check_exc, bake_exc, cb_viols


def codes(viols):
    if not viols:
        return []
    seen = []
    for c, _ in viols:
        if c not in seen:
            seen.append(c)
    return seen


def main():
    print("=== 7 F-300 FOLLOW-UP CASES + 8TH DEFECT ===")

    # Case 1: deck_intrusions vertex-only check (diagonal cut across deck corner)
    p1 = make_plan([
        court_from_corners("cA", [(0, 0), (10, 0), (10, 10), (0, 10)], ["drop_with_recovery", "wall", "wall", "drop_with_recovery"]),
        court_from_corners("cB", [(-6, -6), (1, -6), (1, -1.12), (-1.12, 1), (-6, 1)]),
        court_from_corners("cBridge", [(-6, 1), (-2, 1), (-2, 10), (2, 10), (2, 14), (-6, 14)]),
    ], (5, 5))
    v1, d1, ce1, be1, cb1 = run_pipeline(p1)
    cA_poly = next(p["poly"] for p in d1["pieces"] if p["id"] == "cA")
    ov1 = max(town_v3._tri_overlap(w["footprint"], cA_poly) for w in d1["walls"])
    depth1 = math.sqrt(2 * ov1) / math.sqrt(2)  # perpendicular depth from corner (0,0) for 45-deg isosceles cut
    s1 = "STILL_FAILS" if (not v1 and not cb1 and ov1 > 1e-4) else "NOW_PASSES"
    print(f"Case 1 | {s1} | check={codes(v1)} check_bake={codes(cb1)} (false-negative) | intrusion_area={ov1:.4f} m2, depth={depth1:.3f} m")

    # Case 2a: _clip_off/clear_of deletes wall stretch
    p2a = make_plan([
        court_from_corners("cA", [(0, 0), (10, 0), (10, 10), (0, 10)]),
        court_from_corners("cB", [(0, -10), (10, -10), (10, -4), (5, -0.15), (0, -4)]),
        court_from_corners("cBridge", [(10, -8), (14, -8), (14, 6), (10, 6)]),
    ], (5, 5))
    v2a, d2a, _, be2a, _ = run_pipeline(p2a)
    gap2a = uncovered_gap_m(d2a)

    # Case 2b: _clip_off/clear_of keeps inside-deck half
    p2b = make_plan([
        court_from_corners("cA", [(0, 0), (10, 0), (10, 10), (0, 10)]),
        court_from_corners("cB", [(10.08, 11.0), (10.08, -0.05), (9.8, -0.05), (9.8, -4.0), (20.0, -4.0), (20.0, 11.0), (10.2, 11.1)],
                           ["drop_with_recovery"] * 7),
        court_from_corners("cBridge", [(0, 10), (4, 10), (4, 13), (14, 13), (14, 11), (20, 11), (20, 15), (0, 15)]),
    ], (5, 5))
    v2b, d2b, _, be2b, _ = run_pipeline(p2b)
    ov2b = max_wall_deck_area(d2b)
    gap2b = uncovered_gap_m(d2b)
    s2 = "STILL_FAILS" if (v2a or v2b) else "NOW_PASSES"
    print(f"Case 2 | {s2} | 2a check={codes(v2a)} gap={gap2a:.2f} m; 2b check={codes(v2b)} deck_area={ov2b:.4f} m2 gap={gap2b:.2f} m | bake=refused")

    # Case 3: _offset_strip relink lacks WALL_MITRE_LIMIT bevel on sharp convex niches
    c3_pts = [(10, 10), (0, 10), (0, 0), (-0.3, 0), (-0.2, 1.0), (-10, 1.0), (-10, -8), (10, -8)]
    p3 = make_plan([court_from_corners("c3", c3_pts)], (5, -4))
    v3, d3, _, be3, _ = run_pipeline(p3)
    chords3 = []
    for a, b in test_town_v3._court(*c3_pts):
        d = town_v3.unit(town_v3.sub(b, a))
        chords3.append({"a": a, "b": b, "d": d, "n": (d[1], -d[0])})
    raw3 = town_v3._offset_strip(chords3, True)
    spike3 = max(town_v3.seg_dist(q, ch["a"], ch["b"]) for ch, fp in zip(chords3, raw3) for q in fp)
    gap3 = uncovered_gap_m(d3)
    s3 = "STILL_FAILS" if (v3 or spike3 > town_v3.WALL_MITRE_LIMIT * town_v3.WALL_THICK_M + 1e-3) else "NOW_PASSES"
    print(f"Case 3 | {s3} | check={codes(v3)} bake={be3} | raw_spike={spike3:.4f} m (limit {town_v3.WALL_MITRE_LIMIT * town_v3.WALL_THICK_M:.2f} m), gap={gap3:.3f} m")

    # Case 4: wedge lost across chained collapses (4a = f300-rereview coords; 4b = bevelled chord 3 collapsing before prv=2)
    c4a_pts = [(10, 10), (0, 10), (0, 0), (-0.2, 0), (-0.35, 0.08), (8.36, -5), (10, -5)]
    p4a = make_plan([court_from_corners("c4a", c4a_pts)], (5, 5))
    v4a, d4a, _, be4a, _ = run_pipeline(p4a)
    gap4a = uncovered_gap_m(d4a)
    c4b_pts = [(10, 10), (0, 10), (0, 0), (-0.28, 0), (-0.31, 0.05), (2.0, -8.0), (10, -8.0)]
    chords4b = [{"a": a, "b": b, "d": (d := town_v3.unit(town_v3.sub(b, a))), "n": (d[1], -d[0])}
                for a, b in test_town_v3._court(*c4b_pts)]
    raw4b = town_v3._offset_strip(chords4b, True)
    # In 4b, chord 1's cap tip (-0.4, 0.1475) should be shared with bevelled chord 3's wedge, but wedge[3]=2 was dropped when 2 collapsed
    cap_tip = raw4b[1][-2]
    wedge_dropped = all(math.dist(q, cap_tip) > 1e-4 for q in raw4b[3])
    wedge_gap_area = town_v3._area([cap_tip, raw4b[1][2], raw4b[2][2], raw4b[3][2]]) if wedge_dropped else 0.0
    p4b = make_plan([court_from_corners("c4b", c4b_pts)], (5, 0))
    v4b, d4b, _, be4b, _ = run_pipeline(p4b)
    gap4b = uncovered_gap_m(d4b)
    s4 = "STILL_FAILS" if (v4a or v4b or wedge_dropped) else "NOW_PASSES"
    print(f"Case 4 | {s4} | 4a check={codes(v4a)} gap={gap4a:.3f} m; 4b check={codes(v4b)} wedge_dropped={wedge_dropped} missing_wedge={wedge_gap_area:.4f} m2 gap={gap4b:.3f} m | bake=refused")

    # Case 5: non-180-deg corner-to-corner touches flagged wall_joint_unmitred
    p5 = make_plan([
        court_from_corners("cA", [(0, 0), (10, 0), (10, 10), (0, 10)], ["drop_with_recovery", "wall", "wall", "wall"]),
        court_from_corners("cB", [(-10, -8), (-2, -8), (0, 0), (-10, 0)], ["wall", "wall", "drop_with_recovery", "wall"]),
        court_from_corners("cBridge", [(-10, 0), (-4, 0), (-4, 10), (4, 10), (4, 14), (-10, 14)]),
    ], (5, 5))
    v5, d5, _, be5, _ = run_pipeline(p5)
    wA = next(w for w in d5["walls"] if w["edge"] == "cA:3")
    wB = next(w for w in d5["walls"] if w["edge"] == "cB:1")
    ov5 = town_v3._tri_overlap(wA["footprint"], wB["footprint"])
    ang5 = math.degrees(math.acos(max(-1.0, min(1.0, town_v3.dot(wA["normal"], wB["normal"])))))
    s5 = "STILL_FAILS" if v5 else "NOW_PASSES"
    print(f"Case 5 | {s5} | check={codes(v5)} (count={len(v5)}) bake={be5} | normal_angle={ang5:.1f} deg, wall_overlap={ov5:.4f} m2")

    # Case 6: keyhole court refused (also matches WallBuilder unit test)
    kh_pts = [(10.0, 2.0), (0.2, 2.0), (0.3, 0.0), (-0.3, 0.0), (-0.2, 2.0), (-10.0, 2.0), (-10.0, -6.0), (10.0, -6.0)]
    wb_raw, wb_out, _, wb_codes = test_town_v3.WallBuilder().build(test_town_v3._court(*kh_pts))
    p6 = make_plan([court_from_corners("c6", kh_pts)], (0, -3))
    v6, d6, _, be6, _ = run_pipeline(p6)
    max_ww6 = max(
        town_v3._tri_overlap(a["footprint"], b["footprint"])
        for i, a in enumerate(d6["walls"])
        for b in d6["walls"][i + 1:]
    )
    s6 = "STILL_FAILS" if (v6 or wb_codes) else "NOW_PASSES"
    print(f"Case 6 | {s6} | check={codes(v6)} WallBuilder={sorted(set(wb_codes))} bake={be6} | wall_wall_overlap={max_ww6:.4f} m2")

    # Case 7: weld_corners does not converge on metre-long near-coincident sliver edges
    p7 = make_plan([
        court_from_corners("cA", [(-9.0, 0.0), (1.0, 0.009), (1.0, 10.0), (-9.0, 10.0)]),
        court_from_corners("cB", [(0.0, -10.0), (10.0, -10.0), (10.0, 0.0), (0.0, 0.0)]),
    ], (-4, 5))
    pcs1 = town_v3.pieces_of(p7)
    pcs2 = town_v3.weld_corners(copy.deepcopy(pcs1))
    nm7 = test_town_v3._near_misses(pcs1)
    drift7 = max(math.dist(a, b) for p_a, p_b in zip(pcs1, pcs2) for a, b in zip(p_a["poly"], p_b["poly"]))
    res_gap7 = town_v3.seg_dist(pcs1[0]["poly"][1], pcs1[1]["poly"][2], pcs1[1]["poly"][3])
    v7, d7, _, be7, _ = run_pipeline(p7)
    gap7 = uncovered_gap_m(d7)
    s7 = "STILL_FAILS" if (nm7 or drift7 > 1e-6 or v7) else "NOW_PASSES"
    print(f"Case 7 | {s7} | check={codes(v7)} bake={be7} | residual_seam={res_gap7*1000:.3f} mm, 2nd_call_drift={drift7*1000:.3f} mm, near_misses={len(nm7)}, wall_gap={gap7:.2f} m")

    # Case 8 (bonus defect found): build_walls crashes check() with ValueError when post is clipped off its joined walls
    p8 = make_plan(
        [
            court_from_corners("cA", [(0, 0), (10, 0), (10, 10), (0, 10)]),
            court_from_corners("cB", [(-6, -0.15), (2, -0.15), (2, -0.06), (-0.35, -0.06), (-0.35, 2), (-6, 2)], ["drop_with_recovery"] * 6),
            court_from_corners("cBridge", [(-6, 2), (-2, 2), (-2, 10), (4, 10), (4, 14), (-6, 14)]),
        ],
        (5, 5),
        {"default": "railing", "by_kind": {}, "by_piece": {}, "by_edge": {"cA:0": "sit_rim"}},
    )
    v8, _, ce8, _, _ = run_pipeline(p8)
    s8 = "STILL_FAILS" if ce8 else "NOW_PASSES"
    print(f"Case 8 | {s8} | check_exception={ce8}")

    print("\n=== LIVE PLANS ===")
    for name in ("maro_bell_v3_slice", "maro_bell_v3_town"):
        plan = json.loads((REPO / f"game-client/assets/data/towns/{name}.json").read_text())
        v, d, ce, be, cb = run_pipeline(plan)
        nm = test_town_v3._near_misses(d["pieces"])
        ov = max_wall_deck_area(d)
        gap = uncovered_gap_m(d)
        status = "CLEAN" if (not v and not cb and not ce and not be and not nm and ov < 1e-3 and gap < 1e-4) else "DIRTY"
        print(f"{name} | {status} | check={len(v)} check_bake={len(cb)} near_misses={len(nm)} max_deck_ov={ov:.6f} m2 gap={gap:.4f} m")


if __name__ == "__main__":
    main()
