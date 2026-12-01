#!/usr/bin/env python3
"""Town assembly v3 (F-296), layers 1-3: road-graph plan -> contract check -> grey-box bake.

    town_v3.py check <plan.json>
    town_v3.py bake  <plan.json> <baked.json> [--verify]

`bake` refuses to write when `check` reports any violation, or when `check_bake` finds the
baked output breaking a plan-to-bake rule. `--verify` fails if the baked file on disk differs
from a fresh bake. Rules and layers: README.md next to this file.
"""
import hashlib
import json
import math
import sys
from pathlib import Path

EDGE_TYPES = ("wall", "shore_with_exit", "drop_with_recovery", "ground")
OPEN = "open"
CONNECTOR_KINDS = ("stair", "ramp")
TERMINAL_NODE_KINDS = ("gate", "door")
JUMP_APEX_M = 1.255
ROOF_REACH_M = 8.0
WALL_HEIGHT_M = 2.4
MAX_KERB_RATIO = 0.10
MIN_ABOVE_HEAD_RATIO = 1.90
INVISIBLE_KINDS = ("barrier",)
WALL_THICK_M = 0.4
WALL_TOP_CLEAR_M = 0.25
MAX_CONNECTOR_SLOPE_DEG = 35.0
EPS = 0.02
PROBE_OUT_M = 0.05
CORNER_WELD_M = 0.01
HEIGHT_MATCH_M = 0.12
SLIVER_SIN = 0.05
LANE_WALL_MARGIN_M = 1.0
RECOVERY_MARGIN_M = 60.0
HEADROOM_M = 3.0
LINTEL_BELOW_TOWER_M = 1.5
CAPSULE_DIAMETER_M = 0.6
GAP_MARGIN_M = 0.2
SEAL_M = 0.05
RIM_DROP_M = 0.08
RIM_BAND_M = 0.15
RIM_PROBE_M = 0.6
GROUND_CELL_M = 2.0
GROUND_SHOULDER_M = 3.0
GROUND_SLOPE = 0.5
BANK_SLOPE = 0.8
WADE_RELEASE_SLOPE = 4.0
RIVERBED_DEPTH_M = 0.7
GROUND_REACH_M = 12.0
TREE_HEIGHT_M = 5.0
TRUNK_M = 0.5
PIT_M = 2.2
TANGENT_SIN = 0.02
ANCHOR_EPS_M = 0.02
DOOR_OUT_M = 0.06
EYE_RATIO = 0.9
SEEN_TOL_M = 0.02
GROUND_EDGE_BARRIER_M = 0.5
GROUND_EDGE_BARRIER_CLEAR_M = 1.0
EDGE_PROBES_MAX = 48
CAMERA_SAMPLE_STEP_M = 3.0
CAMERA_YAWS = 8
CAMERA_FADE_KINDS = ["mass", "retaining", "wall", "post", "tree"]
CAMERA_FADE_ALPHA_MAX = 0.3
CAMERA_SETTLE_FRAMES = 48
EDGE_PROBE_INSET_M = 1.5
SIGHT_INSET_M = 0.3
SIGHT_END_CLEAR_M = 0.5
FREEFORM_DENSE_PER_SPAN = 100
COLLIDE_CHORD_M = 0.045
DRAW_CHORD_M = 0.009
DRAW_MIN_SEGMENT_M = 0.25
COLLIDE_MAX_CHORD_M = 0.05
DRAW_MAX_CHORD_M = 0.01
DRAWN_EDGE_TOL_M = 0.0015
FREEFORM_LANE_STEP_M = 1.0
FREEFORM_MIN_RADIUS_WIDTHS = 1.0
WALL_JOINT_REACH_M = 0.3
WALL_JOINT_TOL_M = 0.001
WALL_MITRE_LIMIT = 2.0
WALL_COVER_TOL_M = 0.0005
WALL_COVER_RISE_M = 0.01
WALL_SELF_OVERLAP_M2 = 1e-4
SLIVER_RUN_M = 0.01
POST_INSET_M = 0.01


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def add(a, d, k=1.0):
    return (a[0] + d[0] * k, a[1] + d[1] * k)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def unit(a):
    length = math.hypot(*a)
    return (a[0] / length, a[1] / length)


def edges_of(poly):
    return [(poly[i], poly[(i + 1) % len(poly)]) for i in range(len(poly))]


def signed_area2(poly):
    return sum(cross(a, b) for a, b in edges_of(poly))


def inside(p, poly):
    hit = False
    for a, b in edges_of(poly):
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < a[0] + (p[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
            hit = not hit
    return hit


def seg_dist(p, a, b):
    d = sub(b, a)
    t = max(0.0, min(1.0, dot(sub(p, a), d) / (dot(d, d) or 1.0)))
    return math.hypot(*sub(p, add(a, d, t)))


def boundary_dist(p, poly):
    return min(seg_dist(p, a, b) for a, b in edges_of(poly))


def strictly_inside(p, poly):
    return inside(p, poly) and boundary_dist(p, poly) > EPS


def seg_hit(a, b, c, d):
    r, s = sub(b, a), sub(d, c)
    den = cross(r, s)
    if abs(den) < 1e-12:
        return None
    return cross(sub(c, a), s) / den, cross(sub(c, a), r) / den


def centroid(poly):
    return (sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly))


def polys_overlap(pa, pb):
    for a, b in edges_of(pa):
        la = math.hypot(*sub(b, a))
        for c, d in edges_of(pb):
            hit = seg_hit(a, b, c, d)
            if not hit:
                continue
            lb = math.hypot(*sub(d, c))
            if abs(cross(sub(b, a), sub(d, c))) < SLIVER_SIN * la * lb:
                continue
            if EPS < hit[0] * la < la - EPS and EPS < hit[1] * lb < lb - EPS:
                return True
    if any(strictly_inside(p, pb) for p in pa) or any(strictly_inside(p, pa) for p in pb):
        return True
    return strictly_inside(centroid(pa), pb) or strictly_inside(centroid(pb), pa)


def poly_gap(pa, pb):
    return min(min(boundary_dist(p, pb) for p in pa), min(boundary_dist(p, pa) for p in pb))


def closest_pair(pa, pb):
    return min([(nearest(p, pb)[0], p, nearest(p, pb)[1]) for p in pa] + [(nearest(p, pa)[0], p, nearest(p, pa)[1]) for p in pb])


def nearest(p, poly):
    if inside(p, poly):
        return 0.0, p
    best = (math.inf, p)
    for a, b in edges_of(poly):
        d = sub(b, a)
        q = add(a, d, max(0.0, min(1.0, dot(sub(p, a), d) / (dot(d, d) or 1.0))))
        dist = math.hypot(*sub(p, q))
        if dist < best[0]:
            best = (dist, q)
    return best


def bbox(poly):
    return (min(p[0] for p in poly), min(p[1] for p in poly), max(p[0] for p in poly), max(p[1] for p in poly))


def bbox_gap(p, box):
    return math.hypot(max(box[0] - p[0], 0.0, p[0] - box[2]), max(box[1] - p[1], 0.0, p[1] - box[3]))


def boxes_gap(a, b):
    return math.hypot(max(a[0] - b[2], 0.0, b[0] - a[2]), max(a[1] - b[3], 0.0, b[1] - a[3]))


def height(piece, p):
    a, b, ya, yb = piece["axis"]
    if ya == yb:
        return ya
    d = sub(b, a)
    return ya + (yb - ya) * max(0.0, min(1.0, dot(sub(p, a), d) / dot(d, d)))


def is_flat(piece):
    return piece["axis"][2] == piece["axis"][3]


def _node_xz(node):
    return (node["x"], node["z"])


def gate_modules(plan):
    nodes = {n["id"]: n for n in plan["nodes"]}
    out = []
    for g in plan.get("gates", []):
        node, approach = nodes.get(g["node"]), nodes.get(g["approach"])
        if not node or not approach:
            continue
        a = _node_xz(node)
        d = unit(sub(a, _node_xz(approach)))
        lat = (-d[1], d[0])
        y = plan["levels"][node["level"]]
        half, tw, depth = g["opening_m"] / 2, g["tower_width_m"], g["depth_m"]
        top = y + g["tower_height_m"]

        def rect(l0, l1, a=a, d=d, lat=lat, depth=depth):
            return [add(a, lat, l0), add(add(a, lat, l0), d, depth), add(add(a, lat, l1), d, depth), add(a, lat, l1)]

        def mass(part, l0, l1, base, upper, g=g, y=y, rect=rect):
            return {"id": f"{g['id']}__{part}", "plan_id": g["id"], "structure": True, "footprint": rect(l0, l1),
                    "y": base, "height": upper - base, "floating": base > y}

        out.append({
            "id": g["id"], "node": g["node"], "y": y, "opening": g["opening_m"], "plinth": rect(-half - tw, half + tw),
            "passage": {"id": f"{g['id']}__passage", "plan_id": g["id"], "kind": "court", "surface": "walk",
                        "poly": rect(-half, half), "edges": ["wall", g.get("far_edge", "wall"), "wall", "wall"],
                        "axis": (a, a, y, y)},
            "masses": [mass("tower_r", -half - tw, -half, y, top), mass("tower_l", half, half + tw, y, top),
                       mass("lintel", -half, half, y + g["lintel_clear_m"], top - LINTEL_BELOW_TOWER_M)],
            "anchors": {
                "abutment": {"at": a, "dir": (-d[0], -d[1]), "y": y, "jambs": [add(a, lat, -half), add(a, lat, half)]},
                "stub_r": {"at": add(add(a, lat, -half - tw), d, depth / 2), "dir": (-lat[0], -lat[1]), "y": y},
                "stub_l": {"at": add(add(a, lat, half + tw), d, depth / 2), "dir": lat, "y": y},
            },
        })
    return out


def anchors_of(modules):
    return {f"{m['id']}:{name}": anchor for m in modules for name, anchor in m["anchors"].items()}


def all_masses(plan, modules):
    anchors = anchors_of(modules)
    out = list(plan.get("masses", [])) + [mass for m in modules for mass in m["masses"]]
    for w in plan.get("city_walls", []):
        anchor = anchors.get(w["anchor"]) if isinstance(w.get("anchor"), str) else None
        if not anchor or "jambs" in anchor:
            continue
        s, d, half = anchor["at"], anchor["dir"], w["thick_m"] / 2
        n = (-d[1], d[0])
        e = add(s, d, w["length_m"])
        out.append({"id": w["id"], "plan_id": w["id"], "structure": True, "anchor": w["anchor"],
                    "footprint": [add(s, n, -half), add(e, n, -half), add(e, n, half), add(s, n, half)],
                    "y": anchor["y"], "height": w["height_m"], "floating": False})
    return out


def pieces_of(plan, errors=None):
    levels = plan["levels"]
    nodes = {n["id"]: n for n in plan["nodes"]}
    out = [m["passage"] for m in gate_modules(plan)]
    for c in plan["courts"]:
        poly = [tuple(p) for p in c["polygon"]]
        declared = list(c.get("edges") or [])
        declared += [None] * (len(poly) - len(declared))
        y = levels[c["level"]]
        out.append({"id": c["id"], "kind": "court", "surface": c.get("surface", "walk"), "poly": poly,
                    "edges": declared, "axis": (poly[0], poly[0], y, y)})
    for r in plan["roads"]:
        na, nb = nodes.get(r["from"]), nodes.get(r["to"])
        if not na or not nb:
            continue
        if "centreline" in r:
            if len(r["centreline"]) >= 2 and not tangent_vanishes(r["centreline"]):
                out.append(freeform_piece(r, (na["x"], na["z"]), (nb["x"], nb["z"]), levels[na["level"]]))
            continue
        a, b = (na["x"], na["z"]), (nb["x"], nb["z"])
        u = unit(sub(b, a))
        v = (-u[1], u[0])
        half = r["width"] / 2
        kind = r.get("kind", "road")
        sides = r.get("sides")
        right, left = sides if isinstance(sides, list) and len(sides) == 2 else (sides, sides)
        out.append({"id": r["id"], "kind": kind, "surface": "stair" if kind in CONNECTOR_KINDS else "walk",
                    "poly": [add(a, v, -half), add(b, v, -half), add(b, v, half), add(a, v, half)],
                    "edges": [right, OPEN, left, OPEN],
                    "axis": (a, b, levels[na["level"]], levels[nb["level"]]), "width": r["width"], "lateral": v})
    return weld_corners(out, errors=errors)


def _line_hit(a, b, c, d):
    ab = sub(b, a)
    cd = sub(d, c)
    denom = cross(ab, cd)
    if abs(denom) <= 1e-12:
        return None
    t = cross(sub(c, a), cd) / denom
    return add(a, ab, t)


def _snap_to_anchor_line(p, orig_p, orig_other, w, u, d, d2):
    hit = _line_hit(w, u, orig_other, orig_p)
    if hit is not None and math.dist(hit, orig_p) <= CORNER_WELD_M:
        th = dot(sub(hit, w), d) / d2
        if 0.0 < th < 1.0:
            return hit, th
    t = dot(sub(p, w), d) / d2
    return add(w, d, t), t


def _weld_staggered_edges(pieces, orig_polys):
    moved = 0.0
    for ka, pa in enumerate(pieces):
        if "fine" in pa:
            continue
        poly_a = list(pa["poly"])
        orig_a = orig_polys[ka]
        na = len(poly_a)
        for ia in range(na):
            p = poly_a[ia]
            ha = height(pa, p)
            for kb in range(ka + 1, len(pieces)):
                pb = pieces[kb]
                if "fine" in pb or abs(height(pb, p) - ha) > HEIGHT_MATCH_M:
                    continue
                poly_b = list(pb["poly"])
                orig_b = orig_polys[kb]
                nb = len(poly_b)
                if min(math.dist(p, q) for q in poly_b) <= CORNER_WELD_M:
                    continue
                for ib in range(nb):
                    q = poly_b[ib]
                    if abs(height(pa, q) - height(pb, q)) > HEIGHT_MATCH_M:
                        continue
                    if min(math.dist(q, v) for v in poly_a) <= CORNER_WELD_M:
                        continue
                    snapped = False
                    for ia_anc, ia_tr in (((ia - 1) % na, (ia + 1) % na), ((ia + 1) % na, (ia - 1) % na)):
                        w = poly_a[ia_anc]
                        if seg_dist(q, w, p) > CORNER_WELD_M:
                            continue
                        for ib_anc, ib_tr in (((ib - 1) % nb, (ib + 1) % nb), ((ib + 1) % nb, (ib - 1) % nb)):
                            u = poly_b[ib_anc]
                            if seg_dist(p, u, q) > CORNER_WELD_M:
                                continue
                            d = sub(u, w)
                            d2 = dot(d, d)
                            if d2 <= 1e-12:
                                continue
                            p_new, tp = _snap_to_anchor_line(p, orig_a[ia], orig_a[ia_tr], w, u, d, d2)
                            q_new, tq = _snap_to_anchor_line(q, orig_b[ib], orig_b[ib_tr], w, u, d, d2)
                            if not (0.0 < tq < tp < 1.0):
                                continue
                            dp = math.dist(p_new, p)
                            dq = math.dist(q_new, q)
                            if (dp > CORNER_WELD_M or dq > CORNER_WELD_M or max(dp, dq) <= 1e-9
                                    or math.dist(p_new, orig_a[ia]) > CORNER_WELD_M
                                    or math.dist(q_new, orig_b[ib]) > CORNER_WELD_M):
                                continue
                            if not all(math.dist(p_new, poly_a[m]) > CORNER_WELD_M for m in ((ia - 1) % na, (ia + 1) % na)):
                                continue
                            if not all(math.dist(q_new, poly_b[m]) > CORNER_WELD_M for m in ((ib - 1) % nb, (ib + 1) % nb)):
                                continue
                            cand_a = list(poly_a)
                            cand_a[ia] = p_new
                            cand_b = list(poly_b)
                            cand_b[ib] = q_new
                            if (crosses_itself(cand_a) or crosses_itself(cand_b)
                                    or abs(signed_area2(cand_a)) <= 1e-6 or abs(signed_area2(cand_b)) <= 1e-6):
                                continue
                            poly_a[ia] = p_new
                            poly_b[ib] = q_new
                            pa["poly"] = poly_a
                            pb["poly"] = poly_b
                            p = p_new
                            moved = max(moved, dp, dq)
                            snapped = True
                            break
                        if snapped:
                            break
                    if snapped:
                        break
    return moved


def weld_corners(pieces, max_passes=16, errors=None):
    if max_passes < 1:
        if errors is not None:
            errors.append(("weld_nonconvergent", f"corner weld did not converge within {max_passes} passes"))
        return pieces
    orig_polys = [list(piece["poly"]) for piece in pieces]
    _weld_pass(pieces, lambda k: pieces[:k])
    converged = False
    for step in range(2, max_passes + 1):
        before = [list(piece["poly"]) for piece in pieces]
        if step >= 4:
            _weld_staggered_edges(pieces, orig_polys)
        _weld_pass(pieces, lambda k: pieces[:k] + pieces[k + 1:])
        moved = max(
            (math.dist(a, b) for old, piece in zip(before, pieces) for a, b in zip(old, piece["poly"])),
            default=0.0,
        )
        if moved <= 1e-9:
            converged = True
            break
    if not converged and errors is not None:
        errors.append(("weld_nonconvergent", f"corner weld did not converge within {max_passes} passes"))
    return pieces


def _weld_pass(pieces, others_of):
    def targets(piece, p, others):
        h = height(piece, p)
        for other in others:
            if abs(height(other, p) - h) > HEIGHT_MATCH_M:
                continue
            for q in other["poly"]:
                yield 0, math.dist(p, q), q
            for a, b in edges_of(other["poly"]):
                d = sub(b, a)
                if dot(d, d) > 1e-12:
                    foot = add(a, d, max(0.0, min(1.0, dot(sub(p, a), d) / dot(d, d))))
                    yield 1, math.dist(p, foot), foot

    for k, piece in enumerate(pieces):
        if "fine" in piece:
            continue
        others = others_of(k)
        poly = list(piece["poly"])
        for i, p in enumerate(poly):
            near = [t for t in targets(piece, p, others) if t[1] <= CORNER_WELD_M]
            if not near or min(t[1] for t in near) <= 1e-6:
                continue
            q = min(near, key=lambda t: (t[0], t[1]))[2]
            if all(math.dist(q, poly[j]) > CORNER_WELD_M for j in (i - 1, (i + 1) % len(poly))):
                poly[i] = q
        piece["poly"] = poly
    return pieces


def tangent_vanishes(points):
    xz = [tuple(p[:2]) for p in points]
    return any(xz[k] == xz[k + 1] for k in range(len(xz) - 1)) or any(xz[k - 1] == xz[k + 1] for k in range(1, len(xz) - 1))


def crosses_itself(poly):
    e = edges_of(poly)
    n = len(e)
    boxes = [bbox([a, b]) for a, b in e]
    return any(boxes_gap(boxes[i], boxes[k]) <= 0 and (hit := seg_hit(*e[i], *e[k])) and all(1e-9 < h < 1 - 1e-9 for h in hit)
               for i in range(n) for k in range(i + 2, n) if (k + 1) % n != i)


def freeform_line(points, per_span=FREEFORM_DENSE_PER_SPAN):
    pts = [tuple(float(c) for c in p) for p in points]
    ext = ([(2 * pts[0][0] - pts[1][0], 2 * pts[0][1] - pts[1][1], pts[1][2])] + pts
           + [(2 * pts[-1][0] - pts[-2][0], 2 * pts[-1][1] - pts[-2][1], pts[-2][2])])
    line = []
    for s in range(len(pts) - 1):
        p0, p1, p2, p3 = ext[s:s + 4]
        for i in range(per_span + (1 if s == len(pts) - 2 else 0)):
            t = i / per_span
            val = [0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3) for a, b, c, d in zip(p0, p1, p2, p3)]
            der = [0.5 * ((c - a) + 2 * (2 * a - 5 * b + 4 * c - d) * t + 3 * (3 * b - a - 3 * c + d) * t * t) for a, b, c, d in zip(p0, p1, p2, p3)]
            line.append((val[0], val[1], val[2], *unit((der[0], der[1]))))
    line[0] = (*pts[0], *unit(sub(pts[1][:2], pts[0][:2])))
    line[-1] = (*pts[-1], *unit(sub(pts[-1][:2], pts[-2][:2])))
    return line


def freeform_edges(line):
    return {s: [(x - s * tz * w / 2, z + s * tx * w / 2) for x, z, w, tx, tz in line] for s in (-1, 1)}


def _chord_ok(curves, vertex, i, j, tol):
    return all(seg_dist(curve[k], vertex(s, i), vertex(s, j)) <= tol for s, curve in curves.items() for k in range(i, j + 1))


def freeform_piece(r, a, b, y):
    line = freeform_line(r["centreline"])
    curves = freeform_edges(line)
    last = len(line) - 1
    t0, t1 = line[0][3:], line[-1][3:]
    first = next((i for i in range(1, last) if all(dot(sub(c[i], c[0]), t0) >= DRAW_MIN_SEGMENT_M for c in curves.values())), 1)
    end = next((i for i in range(last - 1, first, -1) if all(dot(sub(c[-1], c[i]), t1) >= DRAW_MIN_SEGMENT_M for c in curves.values())), last - 1)

    def vertex(s, i):
        c = curves[s]
        if i == first:
            return add(c[0], t0, dot(sub(c[first], c[0]), t0))
        if i == end:
            return add(c[-1], t1, -dot(sub(c[-1], c[end]), t1))
        return c[i]

    drawn = [0, first]
    while drawn[-1] < end:
        i = drawn[-1]
        j = i + 1
        while j < end and _chord_ok(curves, vertex, i, j + 1, DRAW_CHORD_M):
            j += 1
        while j < end and min(math.dist(vertex(s, i), vertex(s, j)) for s in curves) < DRAW_MIN_SEGMENT_M:
            j += 1
        drawn.append(j)
    if len(drawn) > 3 and min(math.dist(vertex(s, drawn[-2]), vertex(s, drawn[-1])) for s in curves) < DRAW_MIN_SEGMENT_M:
        drawn[-2] = (drawn[-3] + drawn[-1]) // 2
    drawn.append(last)

    def collision(s):
        one = {s: curves[s]}

        def ok(p, q):
            u, v = vertex(s, drawn[p]), vertex(s, drawn[q])
            outward = all(cross(sub(v, u), sub(vertex(s, drawn[m]), u)) * cross(sub(v, u), sub(line[drawn[m]][:2], u)) <= 1e-12
                          for m in range(p + 1, q))
            return outward and _chord_ok(one, vertex, drawn[p], drawn[q], COLLIDE_CHORD_M)

        keep = [0, 1]
        while keep[-1] < len(drawn) - 2:
            q = keep[-1] + 1
            while q < len(drawn) - 2 and ok(keep[-1], q + 1):
                q += 1
            keep.append(q)
        return [vertex(s, drawn[p]) for p in keep + [len(drawn) - 1]]

    right, left = collision(-1), collision(1)
    sides = r.get("sides")
    right_type, left_type = sides if isinstance(sides, list) and len(sides) == 2 else (sides, sides)
    return {"id": r["id"], "kind": r.get("kind", "road"), "surface": "walk", "poly": right + left[::-1],
            "edges": [right_type] * (len(right) - 1) + [OPEN] + [left_type] * (len(left) - 1) + [OPEN],
            "axis": (a, b, y, y), "width": min(p[2] for p in line), "line": line,
            "fine": ([vertex(-1, i) for i in drawn], [vertex(1, i) for i in drawn])}


def freeform_faces(piece, y, bottom_y):
    right, left = piece["fine"]
    faces = []
    for k in range(len(right) - 1):
        r0, r1, l0, l1 = (_p3(q, y) for q in (right[k], right[k + 1], left[k], left[k + 1]))
        faces += [r0 + r1 + l1, r0 + l1 + l0]
    for edge in (right, left[::-1], [right[-1], left[-1]], [left[0], right[0]]):
        for p, q in zip(edge, edge[1:]):
            faces += [_p3(p, y) + _p3(q, y) + _p3(q, bottom_y), _p3(p, y) + _p3(q, bottom_y) + _p3(p, bottom_y)]
    return faces


def freeform_samples(line, step=FREEFORM_LANE_STEP_M):
    picks, run = [0], 0.0
    for k in range(1, len(line) - 1):
        run += math.dist(line[k - 1][:2], line[k][:2])
        if run >= step:
            picks.append(k)
            run = 0.0
    picks.append(len(line) - 1)
    return [(line[k][:2], (-line[k][4], line[k][3]), line[k][2]) for k in picks]


def _road_ends(plan, pieces):
    nodes = {n["id"]: n for n in plan["nodes"]}
    by_id = {p["id"]: p for p in pieces}
    ends = {}
    for r in plan["roads"]:
        piece = by_id.get(r["id"])
        if not piece or r["from"] not in nodes or r["to"] not in nodes:
            continue
        if "line" in piece:
            start, finish = piece["line"][0], piece["line"][-1]
            heads = ((r["from"], start[3:], start[2]), (r["to"], (-finish[3], -finish[4]), finish[2]))
        else:
            u = unit(sub(_node_xz(nodes[r["to"]]), _node_xz(nodes[r["from"]])))
            heads = ((r["from"], u, r["width"]), (r["to"], (-u[0], -u[1]), r["width"]))
        for nid, away, width in heads:
            ends.setdefault(nid, []).append((r["id"], "line" in piece, away, width))
    return ends


def freeform_violations(plan, pieces):
    out = []
    nodes = {n["id"]: n for n in plan["nodes"]}
    levels = plan["levels"]
    by_id = {p["id"]: p for p in pieces}
    planted = {i["road"] for key in ("beds", "pits") for i in plan.get("planting", {}).get(key, [])}
    courts = [q for q in pieces if q["kind"] == "court"]
    for r in plan["roads"]:
        if "centreline" not in r or r["from"] not in nodes or r["to"] not in nodes:
            continue
        pts = r["centreline"]
        if len(pts) < 2 or any(tuple(pts[k][:2]) != _node_xz(nodes[r[end]]) for k, end in ((0, "from"), (-1, "to"))):
            out.append(("freeform_off_node", f"free-form road {r['id']} must start on node {r['from']} and end on node {r['to']}"))
            continue
        if tangent_vanishes(pts):
            out.append(("freeform_zero_span", f"free-form road {r['id']} repeats a point or turns straight back onto the point before, so its tangent vanishes"))
            continue
        if r.get("kind", "road") in CONNECTOR_KINDS or levels[nodes[r["from"]]["level"]] != levels[nodes[r["to"]]["level"]]:
            out.append(("freeform_not_flat", f"free-form road {r['id']} is a {r.get('kind', 'road')} or changes level; free-form roads are flat"))
        if r["id"] in planted:
            out.append(("freeform_with_planting", f"free-form road {r['id']} carries planting; beds and pits sit on straight roads"))
        piece = by_id[r["id"]]
        line = piece["line"]
        bends = [abs(math.atan2(cross(p[3:], q[3:]), dot(p[3:], q[3:]))) / max(math.dist(p[:2], q[:2]), 1e-9) for p, q in zip(line, line[1:])]
        if max(bends) * max(p[2] for p in line) > 1 / FREEFORM_MIN_RADIUS_WIDTHS or not strictly_inside(centroid(piece["poly"]), piece["poly"]):
            out.append(("freeform_too_bent", f"free-form road {r['id']} bends tighter than {FREEFORM_MIN_RADIUS_WIDTHS} of its width or its outline centroid falls outside it"))
        if crosses_itself(piece["poly"]) or crosses_itself(piece["fine"][0] + piece["fine"][1][::-1]):
            out.append(("freeform_outline_crosses", f"free-form road {r['id']} has an outline that crosses itself"))
    for nid, ends in _road_ends(plan, pieces).items():
        if not any(free for _, free, _, _ in ends):
            continue
        p = _node_xz(nodes[nid])
        if any(inside(p, q["poly"]) or boundary_dist(p, q["poly"]) < 0.15 for q in courts):
            continue
        if len(ends) < 2:
            out.append(("freeform_end_unterminated", f"free-form road {ends[0][0]} ends alone at node {nid}, which has no court and no other road end"))
            continue
        (ra, _, ua, wa), (rb, _, ub, wb) = ends[0], ends[-1]
        if len(ends) > 2 or abs(cross(ua, ub)) > 1e-9 or dot(ua, ub) > 0 or abs(wa - wb) > 1e-9:
            out.append(("freeform_join_mismatch", f"roads at node {nid} ({', '.join(e[0] for e in ends)}) do not share one tangent and one width"))
    return out


def mass_poly(m):
    return [tuple(p) for p in m["footprint"]]


def convex_hull(points):
    pts = sorted(set(points))
    if len(pts) < 3:
        return pts
    def chain(seq):
        out = []
        for p in seq:
            while len(out) >= 2 and cross(sub(out[-1], out[-2]), sub(p, out[-2])) <= 0:
                out.pop()
            out.append(p)
        return out[:-1]
    return chain(pts) + chain(pts[::-1])


def town_hull(pieces, modules, masses):
    polys = [p["poly"] for p in pieces] + [m["plinth"] for m in modules] + [mass_poly(m) for m in masses]
    return convex_hull([tuple(q) for poly in polys for q in poly])


def solve_ground(plan, pieces, modules, masses):
    cell = GROUND_CELL_M
    hull = town_hull(pieces, modules, masses)
    sources = [(p["poly"], bbox(p["poly"]), p, p["surface"] != "water_floor") for p in pieces]
    sources += [(m["plinth"], bbox(m["plinth"]), {"axis": (m["plinth"][0], m["plinth"][0], m["y"], m["y"])}, True) for m in modules]
    waters = [([tuple(q) for q in w["polygon"]], w["y"] - RIVERBED_DEPTH_M) for w in plan.get("water", [])]
    waters = [(poly, bbox(poly), bed) for poly, bed in waters]
    extent = [(poly, box) for poly, box, _, _ in sources] + [(mass_poly(m), bbox(mass_poly(m))) for m in masses]
    if not extent:
        return {"x0": 0.0, "z0": 0.0, "cell": cell, "nx": 0, "nz": 0, "h": []}
    ys = [y for _, _, piece, _ in sources for y in piece["axis"][2:]] + [bed for _, _, bed in waters]
    reach = GROUND_SHOULDER_M + (max(ys) - min(ys)) / min(GROUND_SLOPE, BANK_SLOPE)
    x0 = math.floor((min(b[0] for _, b in extent) - GROUND_REACH_M) / cell) * cell
    z0 = math.floor((min(b[1] for _, b in extent) - GROUND_REACH_M) / cell) * cell
    nx = int(math.ceil((max(b[2] for _, b in extent) + GROUND_REACH_M - x0) / cell)) + 1
    nz = int(math.ceil((max(b[3] for _, b in extent) + GROUND_REACH_M - z0) / cell)) + 1
    rows = []
    for j in range(nz):
        row = []
        for i in range(nx):
            p = (x0 + i * cell, z0 + j * cell)
            in_town = inside(p, hull) or boundary_dist(p, hull) <= 1.5 * cell
            if not in_town and not any(bbox_gap(p, box) <= GROUND_REACH_M and nearest(p, poly)[0] <= GROUND_REACH_M for poly, box in extent):
                row.append(None)
                continue
            best = _ground_height(p, sources, waters, reach)
            if best == math.inf and in_town:
                best = _ground_height(p, sources, waters, math.inf)
            row.append(None if best == math.inf else _r(best))
        rows.append(row)
    return {"x0": x0, "z0": z0, "cell": cell, "nx": nx, "nz": nz, "h": rows}


def _ground_height(p, sources, waters, reach):
    best, wsum, hsum = math.inf, 0.0, 0.0
    for poly, box, piece, land in sources:
        if bbox_gap(p, box) > reach:
            continue
        d, q = nearest(p, poly)
        y = height(piece, q) - RIM_DROP_M
        best = min(best, y + (GROUND_SLOPE if land else WADE_RELEASE_SLOPE) * max(0.0, d - GROUND_SHOULDER_M))
        if land:
            w = 1.0 / max(d, 0.25) ** 4
            wsum += w
            hsum += w * y
    for poly, box, bed in waters:
        if bbox_gap(p, box) <= reach:
            best = min(best, bed + BANK_SLOPE * nearest(p, poly)[0])
    if wsum:
        best = min(best, hsum / wsum)
    return best


def ground_gaps(ground, hull):
    gaps = []
    cell = ground["cell"]
    for j in range(ground["nz"] - 1):
        for i in range(ground["nx"] - 1):
            x, z = ground["x0"] + i * cell, ground["z0"] + j * cell
            if None not in (ground["h"][j][i], ground["h"][j][i + 1], ground["h"][j + 1][i], ground["h"][j + 1][i + 1]):
                continue
            for p in [(x + cell / 2, z + cell / 2)] + [(x + cell * u, z + cell * v) for u in (0.25, 0.75) for v in (0.25, 0.75)]:
                if inside(p, hull) and not in_hole(ground, p):
                    gaps.append(p)
                    break
    return gaps


def ground_edge_runs(ground):
    cell = ground["cell"]
    drawn = lambda i, j: 0 <= i < ground["nx"] - 1 and 0 <= j < ground["nz"] - 1 and None not in (
        ground["h"][j][i], ground["h"][j][i + 1], ground["h"][j + 1][i], ground["h"][j + 1][i + 1])
    sides = {"n": (0, -1, (0, -1)), "s": (0, 1, (0, 1)), "w": (-1, 0, (-1, 0)), "e": (1, 0, (1, 0))}
    runs = []
    for name, (di, dj, normal) in sides.items():
        lines = {}
        for j in range(ground["nz"] - 1):
            for i in range(ground["nx"] - 1):
                if drawn(i, j) and not drawn(i + di, j + dj):
                    key, along = (j if name == "n" else j + 1, i) if name in "ns" else (i if name == "w" else i + 1, j)
                    lines.setdefault(key, []).append(along)
        for key, alongs in sorted(lines.items()):
            alongs.sort()
            start = prev = alongs[0]
            for k in alongs[1:] + [None]:
                if k is not None and k == prev + 1:
                    prev = k
                    continue
                if name in "ns":
                    a = (ground["x0"] + start * cell, ground["z0"] + key * cell)
                    b = (ground["x0"] + (prev + 1) * cell, a[1])
                else:
                    a = (ground["x0"] + key * cell, ground["z0"] + start * cell)
                    b = (a[0], ground["z0"] + (prev + 1) * cell)
                runs.append({"a": a, "b": b, "normal": normal})
                start = prev = k
    return runs


def ground_edge_barriers(plan, ground, pieces):
    reach_up = JUMP_APEX_M + plan["scale_contract"]["max_step_up_m"]
    out = []
    for k, run in enumerate(ground_edge_runs(ground)):
        n = run["normal"]
        along = unit(sub(run["b"], run["a"]))
        a, b = add(run["a"], along, -GROUND_EDGE_BARRIER_M), add(run["b"], along, GROUND_EDGE_BARRIER_M)
        foot = [a, b, add(b, n, GROUND_EDGE_BARRIER_M), add(a, n, GROUND_EDGE_BARRIER_M)]
        floor = max([ground_max_near(ground, foot, ROOF_REACH_M)] + [max(q["axis"][2], q["axis"][3]) for q in pieces if poly_gap(foot, q["poly"]) < ROOF_REACH_M])
        low = min(h for _, h in ground_vertices(ground, bbox(foot), ground["cell"]))
        top = _r(floor + reach_up + GROUND_EDGE_BARRIER_CLEAR_M)
        out.append({"id": f"barrier__ground_edge_{k}", "plan_id": "ground", "of": "ground", "kind": "barrier",
                    "top": [_p3(q, top) for q in foot], "bottom_y": _r(low - GROUND_EDGE_BARRIER_M)})
    return out


def ground_holes(pieces, masses):
    covers = [(p.get("plan_id", p["id"]), p["poly"]) for p in pieces]
    covers += [(m.get("plan_id", m["id"]), mass_poly(m)) for m in masses if not m.get("floating")]
    return [{"plan_id": pid, "box": [_r(v) for v in bbox(poly)], "poly": [[_r(x), _r(z)] for x, z in poly]} for pid, poly in covers]


def in_hole(ground, p):
    return any(h["box"][0] <= p[0] <= h["box"][2] and h["box"][1] <= p[1] <= h["box"][3] and inside(p, h["poly"]) for h in ground.get("holes", ()))


def ground_at(ground, p):
    fx, fz = (p[0] - ground["x0"]) / ground["cell"], (p[1] - ground["z0"]) / ground["cell"]
    i, j = math.floor(fx), math.floor(fz)
    if not (0 <= i < ground["nx"] - 1 and 0 <= j < ground["nz"] - 1):
        return None
    if in_hole(ground, p):
        return None
    h = ground["h"]
    h00, h10, h01, h11 = h[j][i], h[j][i + 1], h[j + 1][i], h[j + 1][i + 1]
    if None in (h00, h10, h01, h11):
        return None
    fx, fz = fx - i, fz - j
    if fx >= fz:
        return h00 + fx * (h10 - h00) + fz * (h11 - h10)
    return h00 + fz * (h01 - h00) + fx * (h11 - h01)


def ground_vertices(ground, box, margin=0.0):
    cell = ground["cell"]
    i0 = max(0, math.ceil((box[0] - margin - ground["x0"]) / cell))
    i1 = min(ground["nx"] - 1, math.floor((box[2] + margin - ground["x0"]) / cell))
    j0 = max(0, math.ceil((box[1] - margin - ground["z0"]) / cell))
    j1 = min(ground["nz"] - 1, math.floor((box[3] + margin - ground["z0"]) / cell))
    for j in range(j0, j1 + 1):
        for i in range(i0, i1 + 1):
            if ground["h"][j][i] is not None:
                yield (ground["x0"] + i * cell, ground["z0"] + j * cell), ground["h"][j][i]


def ground_max_near(ground, poly, margin):
    return max((h for _, h in ground_vertices(ground, bbox(poly), margin)), default=None)


def surface_at(pieces, ground, p):
    on = [height(q, p) for q in pieces if inside(p, q["poly"])]
    return max(on) if on else ground_at(ground, p)


def seen_heights(plan):
    contract = plan["scale_contract"]
    return {kind: ratio * contract["player_reference_height_m"] for kind, ratio in contract["height_ratios"].items()}


def planting_of(plan, pieces):
    by_id = {p["id"]: p for p in pieces}
    spec = plan.get("planting", {})
    beds, trees = [], []
    for kind, items in (("bed", spec.get("beds", [])), ("pit", spec.get("pits", []))):
        for item in items:
            road = by_id.get(item["road"])
            bed = {"id": item["id"], "kind": kind, "road": item["road"], "poly": None, "y": None}
            beds.append(bed)
            if not road or "width" not in road or "line" in road or not is_flat(road):
                continue
            length, depth = (item["length_m"], item["depth_m"]) if kind == "bed" else (PIT_M, PIT_M)
            a, b = road["axis"][0], road["axis"][1]
            u = unit(sub(b, a))
            side = 1.0 if item["side"] == "left" else -1.0
            v = (road["lateral"][0] * side, road["lateral"][1] * side)
            s = add(add(a, u, item["from_m"]), v, road["width"] / 2)
            e = add(s, u, length)
            bed["poly"] = [s, e, add(e, v, depth), add(s, v, depth)]
            bed["y"] = road["axis"][2] + (seen_heights(plan)["bed_kerb"] if kind == "bed" else 0.0)
    hosts = {b["id"]: b for b in beds}
    for t in spec.get("trees", []):
        host = hosts.get(t.get("in"))
        tree = {"id": t["id"], "in": t.get("in"), "poly": None, "y": None}
        trees.append(tree)
        if not host or not host["poly"]:
            continue
        o, along, across = host["poly"][0], sub(host["poly"][1], host["poly"][0]), sub(host["poly"][3], host["poly"][0])
        fu, fv = t.get("at", [0.5, 0.5])
        c = add(add(o, along, fu), across, fv)
        u, v, half = unit(along), unit(across), TRUNK_M / 2
        tree["poly"] = [add(add(c, u, su * half), v, sv * half) for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        tree["y"] = host["y"]
    return beds, trees


def _boundary_runs(piece, pieces, masses):
    poly = piece["poly"]
    sign = 1.0 if signed_area2(poly) > 0 else -1.0
    blockers = [q["poly"] for q in pieces if q is not piece] + [mass_poly(m) for m in masses]
    for index, (a, b) in enumerate(edges_of(poly)):
        d = sub(b, a)
        length = math.hypot(*d)
        if length < 1e-6:
            continue
        n = (d[1] / length * sign, -d[0] / length * sign)
        ao, bo = add(a, n, PROBE_OUT_M), add(b, n, PROBE_OUT_M)
        cuts = {0.0, 1.0}
        for other in blockers:
            for c, e in edges_of(other):
                hit = seg_hit(ao, bo, c, e)
                if hit and 0.0 < hit[0] < 1.0 and 0.0 <= hit[1] <= 1.0:
                    cuts.add(hit[0])
        ts = sorted(cuts)
        runs = []
        for t0, t1 in zip(ts, ts[1:]):
            if (t1 - t0) * length < 1e-4:
                continue
            mid = add(a, d, (t0 + t1) / 2)
            probe = add(mid, n, PROBE_OUT_M)
            h = height(piece, mid)
            cover = [q for q in pieces if q is not piece and inside(probe, q["poly"])
                     and abs(height(q, probe) - h) <= HEIGHT_MATCH_M]
            backing = [m["id"] for m in masses if inside(probe, mass_poly(m))
                       and m["y"] <= h + EPS and m["y"] + m["height"] >= h + WALL_HEIGHT_M]
            backing += [q["id"] for q in pieces if q is not piece and q["surface"] != "water_floor"
                        and inside(probe, q["poly"]) and height(q, probe) >= h + WALL_HEIGHT_M]
            if cover:
                status = ("covered", tuple(sorted(q["id"] for q in cover)))
            else:
                status = ("backed", backing[0]) if backing else ("bare", None)
            if runs and runs[-1][2] == status:
                runs[-1][1] = t1
            else:
                runs.append([t0, t1, status])
        while len(runs) > 1 and (k := next((k for k, r in enumerate(runs) if (r[1] - r[0]) * length < SLIVER_RUN_M), None)) is not None:
            j = k + 1 if k == 0 or (k + 1 < len(runs) and runs[k + 1][1] - runs[k + 1][0] > runs[k - 1][1] - runs[k - 1][0]) else k - 1
            lo, hi = min(j, k), max(j, k)
            runs[lo:hi + 1] = [[runs[lo][0], runs[hi][1], runs[j][2]]]
        for t0, t1, status in runs:
            yield index, add(a, d, t0), add(a, d, t1), n, status


def derive(plan):
    violations = []
    pieces = pieces_of(plan, errors=violations)
    by_id = {p["id"]: p for p in pieces}
    modules = gate_modules(plan)
    masses = all_masses(plan, modules)
    ground = solve_ground(plan, pieces, modules, masses)
    ground["holes"] = ground_holes(pieces, masses)
    max_step = plan["scale_contract"]["max_step_up_m"]
    boundary = []
    adjacency = {p["id"]: set() for p in pieces}
    for piece in pieces:
        for index, a, b, n, (status, ref) in _boundary_runs(piece, pieces, masses):
            mid = add(a, sub(b, a), 0.5)
            where = f"{piece['id']} edge {index} at ({mid[0]:.2f}, {mid[1]:.2f})"
            record = {"piece": piece["id"], "edge": index, "a": a, "b": b, "normal": n,
                      "ya": height(piece, a), "yb": height(piece, b), "backed_by": None}
            if status == "covered":
                for other in ref:
                    adjacency[piece["id"]].add(other)
                    adjacency[other].add(piece["id"])
                if is_flat(piece) and all(by_id[o]["kind"] in CONNECTOR_KINDS for o in ref):
                    boundary.append({**record, "type": "stair"})
                continue
            declared = piece["edges"][index]
            if declared == OPEN:
                violations.append(("open_edge_uncovered", f"{where} is open but nothing walkable meets it"))
                continue
            if declared not in EDGE_TYPES:
                violations.append(("edge_untyped", f"{where} has no valid type ({declared!r})"))
                continue
            if declared == "shore_with_exit":
                beyond = add(mid, n, 0.3)
                h = height(piece, mid)
                if not any(q["surface"] == "water_floor" and inside(beyond, q["poly"]) and height(q, beyond) < h
                           for q in pieces):
                    violations.append(("shore_without_exit", f"{where} has no wading floor beyond it"))
            kind = declared
            if declared in ("ground", "drop_with_recovery"):
                g = ground_at(ground, add(mid, n, RIM_PROBE_M))
                rim = height(piece, mid)
                supported = g is not None and rim - g <= max_step
                if status == "backed":
                    kind = "wall" if declared == "ground" else declared
                elif supported:
                    kind = "ground"
                elif declared == "ground":
                    violations.append(("ground_edge_unsupported", f"{where} is typed ground but the ground is not within a step of the rim"))
                    continue
            boundary.append({**record, "type": kind, "backed_by": ref if status == "backed" else None})
    walls = []
    reach_up = JUMP_APEX_M + plan["scale_contract"]["max_step_up_m"]
    for rec in boundary:
        if rec["type"] != "wall" or rec["backed_by"]:
            continue
        a, b, n = rec["a"], rec["b"], rec["normal"]
        footprint = [a, b, add(b, n, WALL_THICK_M), add(a, n, WALL_THICK_M)]
        ys = [rec["ya"], rec["yb"], rec["yb"], rec["ya"]]
        jumpable_from = max(max(q["axis"][2], q["axis"][3]) for q in pieces if poly_gap(footprint, q["poly"]) < ROOF_REACH_M)
        jumpable_from = max(jumpable_from, ground_max_near(ground, footprint, ROOF_REACH_M) or jumpable_from)
        unreachable = jumpable_from + reach_up + WALL_TOP_CLEAR_M
        piece = by_id[rec["piece"]]
        edge = f"{rec['piece']}:{rec['edge']}"
        parapets = plan["parapets"]
        height_kind = parapets.get("by_edge", {}).get(edge, parapets.get("by_piece", {}).get(rec["piece"], parapets.get("by_kind", {}).get(
            "gate" if "plan_id" in piece else piece["kind"], parapets["default"])))
        seen = seen_heights(plan)[height_kind]
        walls.append({"id": f"wall__{rec['piece']}__{rec['edge']}__{len(walls)}", "plan_id": piece.get("plan_id", rec["piece"]), "edge": edge,
                      "height_kind": height_kind, "normal": n, "seen_m": seen, "unreachable": unreachable,
                      "footprint": footprint, "ys": ys, "seen": [y + seen for y in ys],
                      "tops": [max(y + WALL_HEIGHT_M, y + seen, unreachable) for y in ys]})
    beds, trees = planting_of(plan, pieces)
    walls, posts, wall_violations = build_walls(walls, by_id, pieces)
    return {"pieces": pieces, "boundary": boundary, "walls": walls, "posts": posts, "adjacency": adjacency, "violations": violations + wall_violations,
            "modules": modules, "masses": masses, "ground": ground, "beds": beds, "trees": trees}


def _outer(q, e):
    return q[-1] if e == 0 else q[2]


def _joint_vertex(p, d1, q, d2):
    if math.dist(p, q) <= 1e-9:
        return p
    if abs(cross(d1, sub(q, p))) <= WALL_JOINT_TOL_M and abs(cross(d2, sub(p, q))) <= WALL_JOINT_TOL_M:
        return add(p, sub(q, p), 0.5)
    turn = cross(d1, d2)
    return add(p, d1, cross(sub(q, p), d2) / turn) if abs(turn) >= 1e-6 else None


def _mitre_velocity(n1, n2):
    k = 1 + dot(n1, n2)
    return ((n1[0] + n2[0]) / k, (n1[1] + n2[1]) / k) if k > 1e-9 else None


def _velocity(bound, ch):
    return bound[3] if bound[0] == "mitre" else add((0.0, 0.0), bound[2], 1 / dot(bound[2], ch["n"]))


def _at(bound, ch, s):
    if bound[0] == "mitre":
        return add(bound[1], bound[3], s - bound[2])
    return add(bound[1], bound[2], (s - dot(sub(bound[1], ch["a"]), ch["n"])) / dot(bound[2], ch["n"]))


def _cap(bound, ch, point):
    return bound if dot(bound[2], ch["n"]) > 0.5 else ("cap", point, ch["n"])


def _relink_needs_bevel(v, d_pl, d_nr):
    return v is not None and math.hypot(*v) > WALL_MITRE_LIMIT and cross(d_pl, d_nr) > 0


def _handoff_wedge(wedge, k, rb_k, prv_k, top, outer):
    for wk, (owner, ins) in list(wedge.items()):
        if owner == k:
            if top and rb_k[0] == "cap":
                outer[wk].insert(ins, top[0])
            if rb_k[0] == "cap" and prv_k is not None and prv_k != wk:
                wedge[wk] = (prv_k, ins)
            else:
                del wedge[wk]


def _find_split_event(alive, nxt, prv, orig, chords, lb, rb, s, limit, split_pts):
    split = None
    probes = []
    for k in sorted(alive):
        j = nxt[k]
        if j is not None and j in alive and rb[k] is lb[j] and rb[k][0] == "mitre":
            probes.append(("mitre", k, j, _at(rb[k], chords[orig[k]], s), rb[k][3],
                           {k, j, prv[k], nxt[j]}, {orig[k], orig[j]}, None))
        if lb[k][0] == "cap":
            ch_k = chords[orig[k]]
            probes.append(("lb_cap", None, k, _at(lb[k], ch_k, s), _velocity(lb[k], ch_k),
                           {k, nxt[k]}, {orig[k]}, prv[k]))
        if rb[k][0] == "cap":
            ch_k = chords[orig[k]]
            probes.append(("rb_cap", k, None, _at(rb[k], ch_k, s), _velocity(rb[k], ch_k),
                           {k, prv[k]}, {orig[k]}, nxt[k]))
    for kind, i, j, p0, v, excl, excl_o, adj_e in probes:
        for e in sorted(alive):
            if e in excl or orig[e] in excl_o:
                continue
            ch_e = chords[orig[e]]
            closing = 1.0 - dot(v, ch_e["n"])
            if closing <= 1e-9:
                continue
            dist0 = dot(sub(p0, ch_e["a"]), ch_e["n"]) - s
            if dist0 < (1e-9 if e == adj_e else -1e-9):
                continue
            hit = s + max(0.0, dist0) / closing
            if hit >= limit or (split is not None and hit >= split[0]):
                continue
            h = add(p0, v, hit - s)
            if hit <= s + 1e-6 and any(math.dist(h, q) <= WALL_JOINT_TOL_M for q in split_pts):
                continue
            el, er = _at(lb[e], ch_e, hit), _at(rb[e], ch_e, hit)
            elen = dot(sub(er, el), ch_e["d"])
            if elen < -1e-7:
                continue
            along = dot(sub(h, el), ch_e["d"])
            if -WALL_JOINT_TOL_M <= along <= elen + WALL_JOINT_TOL_M:
                split = (hit, kind, i, j, e, h)
    return split


def _offset_strip(chords, closed, max_steps=None, errors=None):
    t, m = WALL_THICK_M, len(chords)
    orig = {k: k for k in range(m)}
    parts = {k: [k] for k in range(m)}
    next_id = m
    prv = {k: (k - 1) % m if closed or k else None for k in range(m)}
    nxt = {k: (k + 1) % m if closed or k < m - 1 else None for k in range(m)}
    left, right, lb, rb, bevel, outer = {k: [] for k in range(m)}, {k: [] for k in range(m)}, {}, {}, {}, {}
    for k, ch in enumerate(chords):
        j = nxt[k]
        if j is None:
            rb[k] = ("cap", ch["b"], ch["n"])
            continue
        o = chords[j]
        v = _mitre_velocity(ch["n"], o["n"])
        if v is None or (math.hypot(*v) > WALL_MITRE_LIMIT and cross(ch["d"], o["d"]) > 0):
            rb[k], lb[j] = ("cap", ch["b"], ch["n"]), ("cap", o["a"], o["n"])
            bevel[k] = [rb[k], add(o["a"], o["n"], t), 0, j, lb[j]]
        else:
            rb[k] = lb[j] = ("mitre", ch["b"], 0.0, v)
    if not closed:
        lb[0] = ("cap", chords[0]["a"], chords[0]["n"])
    alive, s, wedge, split_pts = set(range(m)), 0.0, {}, []

    def clamp_bevel(target_id, target_cap, pt):
        for bk, bv in bevel.items():
            if bv[3] == target_id and bv[4] is target_cap:
                bv[1] = pt
                if bk in outer and bv[2] < len(outer[bk]):
                    outer[bk][bv[2]] = pt
                elif bv[0] is None and bv[2] < len(right[bk]):
                    right[bk][bv[2]] = pt

    def close(k, top):
        if top:
            clamp_bevel(k, lb[k], top[0])
        cut_pos = None
        if k in bevel and rb[k] is bevel[k][0] and len(right[k]) == bevel[k][2]:
            cut_pos = bevel[k][2]
            outer[k] = right[k][:cut_pos] + [bevel[k][1]] + right[k][cut_pos:] + top + left[k][::-1]
        else:
            outer[k] = right[k] + top + left[k][::-1]
        alive.discard(k)
        _handoff_wedge(wedge, k, rb[k], prv[k], top, outer)
        if cut_pos is not None and prv[k] is not None and lb[k][0] == "mitre":
            wedge[k] = (prv[k], cut_pos + 1)

    def relink(pl, nr, point, lo, ro):
        if pl is not None:
            nxt[pl] = nr
        if nr is not None:
            prv[nr] = pl
        if pl is not None and lo[0] == "mitre":
            right[pl].append(point)
        if nr is not None and ro[0] == "mitre":
            left[nr].append(point)
        if pl is not None and pl == nr:
            if pl in alive:
                close(pl, [point])
            return
        if pl is None or nr is None or lo[0] != "mitre" or ro[0] != "mitre":
            if pl is not None and lo[0] == "mitre":
                ch_pl = chords[orig[pl]]
                cap_pl = _cap(ro, ch_pl, point) if ro[0] == "cap" else ("cap", point, ch_pl["n"])
                if nr is None and ro[0] == "cap" and dot(ro[2], ch_pl["n"]) <= 0.5:
                    vec = sub(ro[1], point)
                    if math.hypot(*vec) > 1e-9:
                        dir_back = unit(vec)
                        if dot(dir_back, ch_pl["n"]) > 0.05:
                            p_end = _at(("cap", point, dir_back), ch_pl, t)
                            if seg_dist(p_end, ch_pl["a"], ch_pl["b"]) <= WALL_MITRE_LIMIT * t:
                                cap_pl = ("cap", point, dir_back)
                if nr is not None and nr in alive and lb[nr][0] == "cap":
                    ch_nr = chords[orig[nr]]
                    target = _at(lb[nr], ch_nr, t)
                    v_nr = _velocity(lb[nr], ch_nr)
                    closing = 1.0 - dot(v_nr, ch_pl["n"])
                    dist0 = dot(sub(_at(lb[nr], ch_nr, s), ch_pl["a"]), ch_pl["n"]) - s
                    if closing > 1e-9 and dist0 >= -1e-9:
                        s_hit = s + max(0.0, dist0) / closing
                        if s < s_hit < t:
                            target = _at(lb[nr], ch_nr, s_hit)
                    vec = sub(target, point)
                    if math.hypot(*vec) > 1e-9:
                        dir_bev = unit(vec)
                        if cross(dir_bev, ch_pl["n"]) > 1e-9 and dot(dir_bev, ch_pl["n"]) > 1e-6:
                            cap_pl = ("cap", point, dir_bev)
                rb[pl] = cap_pl
            if nr is not None and ro[0] == "mitre":
                ch_nr = chords[orig[nr]]
                cap_nr = _cap(lo, ch_nr, point) if lo[0] == "cap" else ("cap", point, ch_nr["n"])
                if pl is None and lo[0] == "cap" and dot(lo[2], ch_nr["n"]) <= 0.5:
                    vec = sub(lo[1], point)
                    if math.hypot(*vec) > 1e-9:
                        dir_back = unit(vec)
                        if dot(dir_back, ch_nr["n"]) > 0.05:
                            p_end = _at(("cap", point, dir_back), ch_nr, t)
                            if seg_dist(p_end, ch_nr["a"], ch_nr["b"]) <= WALL_MITRE_LIMIT * t:
                                cap_nr = ("cap", point, dir_back)
                if pl is not None and pl in alive and rb[pl][0] == "cap":
                    ch_pl = chords[orig[pl]]
                    target = _at(rb[pl], ch_pl, t)
                    s_cap = t
                    v_pl = _velocity(rb[pl], ch_pl)
                    closing = 1.0 - dot(v_pl, ch_nr["n"])
                    dist0 = dot(sub(_at(rb[pl], ch_pl, s), ch_nr["a"]), ch_nr["n"]) - s
                    if closing > 1e-9 and dist0 >= -1e-9:
                        s_hit = s + max(0.0, dist0) / closing
                        if s < s_hit < t:
                            target = _at(rb[pl], ch_pl, s_hit)
                            s_cap = s_hit
                    vec = sub(target, point)
                    if math.hypot(*vec) > 1e-9:
                        dir_bev = unit(vec)
                        dn = dot(dir_bev, ch_nr["n"])
                        if dn > 1e-6:
                            if cross(dir_bev, ch_nr["n"]) < -1e-9 or dn > 0.5:
                                cap_nr = ("cap", point, dir_bev)
                            elif s_cap < t or dot(sub(target, ch_nr["a"]), ch_nr["n"]) >= t - 1e-9:
                                p_end = target if s_cap < t else _at(("cap", point, dir_bev), ch_nr, t)
                                if seg_dist(p_end, ch_nr["a"], ch_nr["b"]) <= WALL_MITRE_LIMIT * t:
                                    cap_nr = ("cap", point, dir_bev)
                lb[nr] = cap_nr
            for k in {pl, nr} - {None}:
                ch = chords[orig[k]]
                if k in alive and dot(sub(_at(rb[k], ch, s), _at(lb[k], ch, s)), ch["d"]) <= WALL_JOINT_TOL_M:
                    lo2, ro2 = lb[k], rb[k]
                    close(k, [_at(ro2, ch, s)])
                    relink(prv[k], nxt[k], _at(ro2, ch, s), lo2, ro2)
            return
        v = _mitre_velocity(chords[orig[pl]]["n"], chords[orig[nr]]["n"])
        if v is not None and prv[pl] == nr:
            if pl in alive:
                close(pl, [point])
            if nr in alive:
                close(nr, [point])
            return
        if _relink_needs_bevel(v, chords[orig[pl]]["d"], chords[orig[nr]]["d"]):
            rb[pl] = ("cap", point, chords[orig[pl]]["n"])
            lb[nr] = ("cap", point, chords[orig[nr]]["n"])
            bpt = add(point, chords[orig[nr]]["n"], t - s)
            ch_pl = chords[orig[pl]]
            if dot(sub(bpt, ch_pl["a"]), ch_pl["n"]) >= -1e-9 and seg_hit(point, bpt, ch_pl["a"], ch_pl["b"]) is None:
                bevel[pl] = [rb[pl], bpt, len(right[pl]), nr, lb[nr]]
            for k in (pl, nr):
                ch = chords[orig[k]]
                if k in alive and dot(sub(_at(rb[k], ch, s), _at(lb[k], ch, s)), ch["d"]) <= WALL_JOINT_TOL_M:
                    lo2, ro2 = lb[k], rb[k]
                    close(k, [_at(ro2, ch, s)])
                    relink(prv[k], nxt[k], _at(ro2, ch, s), lo2, ro2)
            return
        if v:
            rb[pl] = lb[nr] = ("mitre", point, s, v)
            for k in (pl, nr):
                ch = chords[orig[k]]
                if k in alive and dot(sub(_at(rb[k], ch, s), _at(lb[k], ch, s)), ch["d"]) <= WALL_JOINT_TOL_M:
                    lo2, ro2 = lb[k], rb[k]
                    close(k, [_at(ro2, ch, s)])
                    relink(prv[k], nxt[k], _at(ro2, ch, s), lo2, ro2)
            return
        pa, pb = _at(lb[pl], chords[orig[pl]], s), _at(rb[nr], chords[orig[nr]], s)
        outer_l, outer_r = lb[pl], rb[nr]
        if math.dist(pa, pb) <= WALL_JOINT_TOL_M:
            close(pl, [pa])
            close(nr, [pb])
            if prv[pl] != nr:
                relink(prv[pl], nxt[nr], add(pa, sub(pb, pa), 0.5), outer_l, outer_r)
        elif math.dist(point, pa) < math.dist(point, pb):
            close(pl, [pa])
            relink(prv[pl], nr, pa, outer_l, lb[nr])
        else:
            close(nr, [pb])
            relink(pl, nxt[nr], pb, rb[pl], outer_r)

    steps = 8 * m + 32 if max_steps is None else max_steps
    for _ in range(steps):
        best = None
        for k in sorted(alive):
            ch = chords[orig[k]]
            rate = dot(sub(_velocity(rb[k], ch), _velocity(lb[k], ch)), ch["d"])
            if rate < -1e-12:
                hit = s + max(0.0, dot(sub(_at(rb[k], ch, s), _at(lb[k], ch, s)), ch["d"])) / -rate
                if best is None or hit < best[0]:
                    best = (hit, k)
        limit = min(t, best[0] - 1e-9) if best is not None else t
        split = _find_split_event(alive, nxt, prv, orig, chords, lb, rb, s, limit, split_pts)
        if split is not None:
            if split[0] > s + 1e-6:
                split_pts.clear()
            s, kind, i, j, e, h = split
            split_pts.append(h)
            ch_e = chords[orig[e]]
            el, er = _at(lb[e], ch_e, s), _at(rb[e], ch_e, s)
            lo_e, ro_e = lb[e], rb[e]
            pe, ne = prv[e], nxt[e]
            r_short = dot(sub(er, h), ch_e["d"]) <= WALL_JOINT_TOL_M
            l_short = dot(sub(h, el), ch_e["d"]) <= WALL_JOINT_TOL_M
            mid_b = ("mitre", h, s, (0.0, 0.0))
            if kind == "rb_cap" and pe == i:
                clamp_bevel(e, lb[e], h)
                if i in bevel and rb[i] is bevel[i][0] and len(right[i]) == bevel[i][2]:
                    bevel[i][0] = None
                    bevel[i][2] = len(right[i])
                    right[i].append(bevel[i][1])
                for wk, (owner, ins) in list(wedge.items()):
                    if owner == i:
                        outer[wk].insert(ins, h)
                        del wedge[wk]
                if r_short:
                    close(e, [h])
                    relink(i, ne, h, mid_b, ro_e)
                else:
                    relink(i, e, h, mid_b, mid_b)
                continue
            if kind == "lb_cap" and ne == j:
                clamp_bevel(j, lb[j], h)
                if e in bevel and rb[e] is bevel[e][0] and len(right[e]) == bevel[e][2]:
                    bevel[e][0] = None
                    bevel[e][2] = len(right[e])
                    right[e].append(bevel[e][1])
                for wk, (owner, ins) in list(wedge.items()):
                    if owner == e:
                        outer[wk].insert(ins, h)
                        del wedge[wk]
                if l_short:
                    close(e, [h])
                    relink(pe, j, h, lo_e, mid_b)
                else:
                    relink(e, j, h, mid_b, mid_b)
                continue
            e2 = next_id
            next_id += 1
            orig[e2] = orig[e]
            parts[orig[e]].insert(parts[orig[e]].index(e) + 1, e2)
            prv[e2], nxt[e2] = pe, j
            if pe is not None:
                nxt[pe] = e2
            lb[e2], rb[e2], left[e2], right[e2] = lo_e, mid_b, left[e], []
            lb[e], left[e] = mid_b, []
            for bv in bevel.values():
                if bv[3] == e and bv[4] is lo_e:
                    bv[3] = e2
            alive.add(e2)
            if kind == "mitre":
                ro_i, lo_j = rb[i], lb[j]
                nxt[i], prv[j] = e, e2
                if r_short:
                    prv[e] = None
                    lb[e] = ("cap", h, ch_e["n"])
                    left[e].append(h)
                    close(e, [h])
                    relink(i, ne, h, ro_i, ro_e)
                else:
                    prv[e] = i
                    relink(i, e, h, ro_i, mid_b)
                if l_short:
                    right[e2].append(h)
                    close(e2, [h])
                    relink(pe, j, h, lo_e, lo_j)
                else:
                    relink(e2, j, h, mid_b, lo_j)
            elif kind == "lb_cap":
                clamp_bevel(j, lb[j], h)
                prv[j] = e2
                if r_short:
                    prv[e] = None
                    lb[e] = ("cap", h, ch_e["n"])
                    left[e].append(h)
                    close(e, [h])
                    relink(None, ne, h, ("cap", h, ch_e["n"]), ro_e)
                else:
                    prv[e] = None
                    left[e] = [h]
                    lb[e] = ("cap", h, ch_e["n"])
                if l_short:
                    right[e2].append(h)
                    close(e2, [h])
                    relink(pe, j, h, lo_e, mid_b)
                else:
                    relink(e2, j, h, mid_b, mid_b)
            else:
                if i in bevel and rb[i] is bevel[i][0] and len(right[i]) == bevel[i][2]:
                    bevel[i][0] = None
                    bevel[i][2] = len(right[i])
                    right[i].append(bevel[i][1])
                for wk, (owner, ins) in list(wedge.items()):
                    if owner == i:
                        outer[wk].insert(ins, h)
                        del wedge[wk]
                nxt[i] = e
                if l_short:
                    right[e2].append(h)
                    close(e2, [h])
                    relink(pe, None, h, lo_e, ("cap", h, ch_e["n"]))
                else:
                    nxt[e2] = None
                    right[e2] = [h]
                    rb[e2] = ("cap", h, ch_e["n"])
                if r_short:
                    prv[e] = None
                    lb[e] = ("cap", h, ch_e["n"])
                    left[e].append(h)
                    close(e, [h])
                    relink(i, ne, h, mid_b, ro_e)
                else:
                    prv[e] = i
                    relink(i, e, h, mid_b, mid_b)
            continue
        if best is None or best[0] >= t:
            break
        if best[0] > s + 1e-9:
            split_pts.clear()
        s, k = best
        lo, ro = lb[k], rb[k]
        apex = _at(lo, chords[orig[k]], s)
        close(k, [apex])
        relink(prv[k], nxt[k], apex, lo, ro)
    else:
        if errors is not None:
            errors.append(("wall_offset_nonconvergent", f"offset strip solver did not converge in {steps} steps on a {m}-chord chain"))
    for k, (pl, ins) in wedge.items():
        if pl in alive and rb[pl][0] == "cap":
            outer[k].insert(ins, _at(rb[pl], chords[orig[pl]], t))
    for k in sorted(alive):
        ch = chords[orig[k]]
        if k in bevel and rb[k] is bevel[k][0] and len(right[k]) == bevel[k][2]:
            cp = bevel[k][2]
            outer[k] = right[k][:cp] + [bevel[k][1]] + right[k][cp:] + [_at(rb[k], ch, t), _at(lb[k], ch, t)] + left[k][::-1]
        else:
            outer[k] = right[k] + [_at(rb[k], ch, t), _at(lb[k], ch, t)] + left[k][::-1]
    return [_distinct([chords[k]["a"], chords[k]["b"]] + [p for part in parts[k] for p in outer[part]]) for k in range(m)]


def _distinct(poly):
    out = []
    for p in poly:
        if not out or math.dist(p, out[-1]) > 1e-7:
            out.append(p)
    while len(out) > 3 and math.dist(out[0], out[-1]) <= 1e-7:
        out.pop()
    k = 2
    while len(out) > 3 and k < len(out):
        a, b, c = out[k - 1], out[k], out[(k + 1) % len(out)]
        if abs(cross(sub(b, a), sub(c, b))) <= 1e-12 and dot(sub(b, a), sub(c, b)) > 0:
            out.pop(k)
        else:
            k += 1
    return out


def _post_square(p, d, n, points, toward):
    du = [dot(sub(q, p), d) for q in points] + [0.0]
    nu = [dot(sub(q, p), n) for q in points] + [0.0]
    d0, d1, n0, n1 = min(du), max(du), min(nu), max(nu)
    if toward == 2:
        d1 = d0 + max(WALL_THICK_M, d1 - d0, n1 - n0)
        return [add(add(p, d, x), n, y) for x, y in ((d0, n0), (d1, n0), (d1, n1), (d0, n1))]
    side = max(WALL_THICK_M + 2 * POST_INSET_M, d1 - d0, n1 - n0)
    n0, n1 = n0 + POST_INSET_M, n0 + side - POST_INSET_M
    if toward > 0:
        d1 = d0 + side
    elif toward < 0:
        d0 = d1 - side
    else:
        d0, d1 = (d0 + d1 - side) / 2, (d0 + d1 + side) / 2
    d0, d1 = d0 + POST_INSET_M, d1 - POST_INSET_M
    return [add(add(p, d, x), n, y) for x, y in ((d0, n0), (d1, n0), (d1, n1), (d0, n1))]


def _deck_strip(chords, chain, i, closed):
    reach = 2 * WALL_MITRE_LIMIT * WALL_THICK_M
    c = chords[chain[i]]
    a = c["a"] if closed or i else add(c["a"], c["d"], -reach)
    b = c["b"] if closed or i < len(chain) - 1 else add(c["b"], c["d"], reach)
    deck = [a, b, add(b, c["n"], -reach), add(a, c["n"], -reach)]
    for m, convex in ((i - 1, lambda o: cross(o["d"], c["d"]) > 0), (i + 1, lambda o: cross(c["d"], o["d"]) > 0)):
        if (closed or 0 <= m < len(chain)) and m % len(chain) != i and len(deck) > 2 and convex(chords[chain[m % len(chain)]]):
            deck = _halfplane(deck, chords[chain[m % len(chain)]]["a"], chords[chain[m % len(chain)]]["b"], True)
    poly = c.get("piece", {}).get("poly")
    if poly and len(deck) > 2 and _area(deck) - _tri_overlap(deck, poly) > 1e-9:
        ring = poly if signed_area2(poly) >= 0 else poly[::-1]
        base_a, base_b = (c["w"]["footprint"][0], c["w"]["footprint"][1]) if "w" in c else (c["a"], c["b"])
        for u, v in edges_of(ring):
            if len(deck) <= 2:
                break
            e = sub(v, u)
            if cross(e, sub(base_a, u)) >= -1e-9 and cross(e, sub(base_b, u)) >= -1e-9:
                deck = _halfplane(deck, u, v, True)
        if len(deck) > 2 and _area(deck) - _tri_overlap(deck, ring) > 1e-9:
            in_n = (-c["n"][0], -c["n"][1])
            depths = [dot(sub(p, base_a), in_n) for p in ring if inside(p, deck) and boundary_dist(p, deck) > 1e-9 and dot(sub(p, base_a), in_n) > 1e-9]
            for u, v in edges_of(ring):
                for p, q in edges_of(deck):
                    hit = seg_hit(u, v, p, q)
                    if hit is not None and 0.0 <= hit[0] <= 1.0 and 1e-9 < hit[1] < 1 - 1e-9:
                        d_in = dot(sub(add(u, sub(v, u), hit[0]), base_a), in_n)
                        if d_in > 1e-9:
                            depths.append(d_in)
            if depths:
                h = min(depths)
                deck = _halfplane(deck, add(base_b, c["n"], -h), add(base_a, c["n"], -h), True)
        if len(deck) > 2 and _area(deck) - _tri_overlap(deck, ring) > 1e-6:
            deck = max((_common(deck, t) for t in _triangles(ring)), key=_area, default=[])
    return deck if len(deck) > 2 and _area(deck) > 1e-9 else []


def _is_convex(poly):
    n = len(poly)
    if n < 3:
        return False
    sign = 1.0 if signed_area2(poly) >= 0 else -1.0
    return all(cross(sub(poly[(i + 1) % n], poly[i]), sub(poly[(i + 2) % n], poly[(i + 1) % n])) * sign >= -1e-9 for i in range(n))


def _clean_ring(poly):
    out = []
    for p in poly:
        if not out or math.dist(p, out[-1]) > 1e-7:
            out.append(p)
    while len(out) > 1 and math.dist(out[0], out[-1]) <= 1e-7:
        out.pop()
    changed = True
    while changed and len(out) >= 3:
        changed = False
        for i in range(len(out)):
            a, b, c = out[i - 1], out[i], out[(i + 1) % len(out)]
            u, v = sub(b, a), sub(c, b)
            lu, lv = math.hypot(*u), math.hypot(*v)
            if lu <= 1e-7 or lv <= 1e-7 or (abs(cross(u, v)) <= 1e-9 * lu * lv and dot(u, v) >= 0):
                out.pop(i)
                changed = True
                break
    return out


def _union_convex(frags, errors=None, max_steps=None):
    pts, rings = [], []
    for f in frags:
        ring = []
        for p in f:
            idx = next((i for i, q in enumerate(pts) if math.dist(p, q) <= 1e-7), None)
            if idx is None:
                idx = len(pts)
                pts.append(p)
            if not ring or ring[-1] != idx:
                ring.append(idx)
        while len(ring) > 1 and ring[0] == ring[-1]:
            ring.pop()
        if len(ring) >= 3 and signed_area2([pts[i] for i in ring]) > 1e-9:
            rings.append(ring)
    counts = {}
    for ring in rings:
        n = len(ring)
        for i in range(n):
            u, v = ring[i], ring[(i + 1) % n]
            if u == v:
                continue
            pu, pv = pts[u], pts[v]
            d = sub(pv, pu)
            l2 = dot(d, d)
            if l2 <= 1e-14:
                continue
            mids = []
            for w, pw in enumerate(pts):
                if w in (u, v):
                    continue
                t = dot(sub(pw, pu), d) / l2
                if 1e-9 < t < 1.0 - 1e-9 and seg_dist(pw, pu, pv) <= 1e-7:
                    mids.append((t, w))
            seq = [u] + [w for _, w in sorted(mids)] + [v]
            for a, b in zip(seq, seq[1:]):
                if counts.get((b, a), 0) > 0:
                    counts[(b, a)] -= 1
                    if counts[(b, a)] == 0:
                        del counts[(b, a)]
                else:
                    counts[(a, b)] = counts.get((a, b), 0) + 1
    adj = {}
    for (a, b), c in counts.items():
        adj.setdefault(a, []).extend([b] * c)
    out = []
    while adj:
        start = min(adj, key=lambda k: len(adj[k]))
        cur = adj[start].pop()
        if not adj[start]:
            del adj[start]
        loop = [start, cur]
        prev = start
        guard = len(counts) + 8 if max_steps is None else max_steps
        while cur != start and guard > 0:
            guard -= 1
            outs = adj.get(cur)
            if not outs:
                break
            if len(outs) == 1:
                nxt_v = outs.pop()
            else:
                in_d = unit(sub(pts[cur], pts[prev]))
                back = (-in_d[0], -in_d[1])
                best_i, best_ang = 0, math.inf
                for idx_o, cand in enumerate(outs):
                    od = unit(sub(pts[cand], pts[cur]))
                    ang = math.atan2(cross(od, back), dot(od, back))
                    if ang <= 0.0:
                        ang += 2.0 * math.pi
                    if ang < best_ang:
                        best_ang, best_i = ang, idx_o
                nxt_v = outs.pop(best_i)
            if not outs:
                del adj[cur]
            prev, cur = cur, nxt_v
            if cur != start:
                loop.append(cur)
        if cur != start:
            if errors is not None:
                errors.append(("wall_clip_ring_open", "ring tracer failed to close clipped wall boundary"))
            else:
                raise ValueError("ring tracer failed to close boundary loop")
        elif len(loop) >= 3:
            cleaned = _clean_ring([pts[i] for i in loop])
            if len(cleaned) >= 3 and signed_area2(cleaned) > 1e-9:
                out.append(cleaned)
    return out


def _subtract_poly(poly, deck, errors=None):
    if len(poly) < 3 or _area(poly) <= 1e-9:
        return []
    cw = signed_area2(poly) < 0
    src = poly[::-1] if cw else list(poly)
    if len(deck) < 3 or _area(deck) <= 1e-9 or boxes_gap(bbox(src), bbox(deck)) > 0:
        return [list(poly)]
    src = _clean_ring(src)
    deck = _clean_ring(deck)
    if len(src) < 3 or len(deck) < 3:
        return [list(poly)] if len(src) >= 3 else []
    frags = [src] if _is_convex(src) else _triangles(src)
    for tri in _triangles(deck):
        tbox = bbox(tri)
        nxt_frags = []
        for f in frags:
            if boxes_gap(bbox(f), tbox) > 0:
                nxt_frags.append(f)
            else:
                nxt_frags.extend(_minus(f, tri))
        frags = nxt_frags
        if not frags:
            return []
    merged = [_clean_ring(frags[0])] if len(frags) == 1 else _union_convex(frags, errors=errors)
    out = []
    for ring in merged:
        if len(ring) >= 3 and _area(ring) > 1e-9:
            out.append(ring[::-1] if cw else ring)
    return out


def _orient_wall_frag(frag, a, b):
    frag = _clean_ring(frag)
    if len(frag) < 3:
        return []
    if signed_area2(frag) > 0:
        frag = frag[::-1]
    d = unit(sub(b, a))
    best = None
    n = len(frag)
    for i in range(n):
        u, v = frag[i], frag[(i + 1) % n]
        ev = sub(v, u)
        elen = math.hypot(*ev)
        if elen <= 1e-6 or dot(ev, d) / elen < 0.999:
            continue
        dist = max(seg_dist(u, a, b), seg_dist(v, a, b))
        if dist <= WALL_JOINT_TOL_M + 1e-4:
            key = (dist, dot(sub(u, a), d))
            if best is None or key < best[0]:
                best = (key, i)
    if best is not None:
        i = best[1]
        return frag[i:] + frag[:i]
    first = min(range(n), key=lambda i: math.dist(frag[i], a))
    return frag[first:] + frag[:first]


def _clip_off(poly, deck, keep):
    if len(poly) < 3 or not _is_convex(poly):
        return None
    if signed_area2(deck) < 0:
        deck = deck[::-1]
    steps = max(1, math.ceil(math.dist(keep[0], keep[-1]) / 0.01))
    keep_pts = [p for p in (add(keep[0], sub(keep[-1], keep[0]), i / steps) for i in range(steps + 1)) if not inside(p, deck)]
    if len(keep) > 1 and not keep_pts:
        return None
    cuts = [c for c in (_halfplane(poly, e0, e1, False) for e0, e1 in edges_of(deck))
            if len(c) > 2 and _area(c) > 1e-9 and _tri_overlap(c, deck) <= 1e-9 and all(inside(p, c) or boundary_dist(p, c) <= WALL_COVER_TOL_M for p in keep_pts)]
    return max(cuts, key=_area, default=None)


def _round_ring(poly):
    out = []
    for x, z in poly:
        p = (round(x, 4), round(z, 4))
        if not out or p != out[-1]:
            out.append(p)
    while len(out) > 1 and out[0] == out[-1]:
        out.pop()
    return out


def _clip_wall(poly, deck, a, b, errors=None):
    cut = _clip_off(poly, deck, (a, b))
    if cut is not None and _area(poly) - _area(cut) <= _tri_overlap(poly, deck) + 5e-5:
        first = min(range(len(cut)), key=lambda i: math.dist(cut[i], a))
        res = _distinct(cut[first:] + cut[:first])
        if len(res) >= 3 and _area(res) > 1e-9:
            d = unit(sub(b, a))
            ev = sub(res[1], res[0])
            elen = math.hypot(*ev)
            if elen <= 1e-6 or dot(ev, d) / elen < 0.999 or max(seg_dist(res[0], a, b), seg_dist(res[1], a, b)) > WALL_JOINT_TOL_M + 1e-4:
                res = _orient_wall_frag(res, a, b)
            return [res] if len(res) >= 3 and _area(res) > 1e-9 else []
        return []
    frags = _subtract_poly(poly, deck, errors=errors)
    out = []
    for f in frags:
        if _area(f) <= 1e-9:
            continue
        if any(t1 - t0 > 1e-6 for t0, t1 in _near(a, b, f, WALL_COVER_TOL_M)):
            oriented = _orient_wall_frag(f, a, b)
            if len(oriented) >= 3 and _area(oriented) > 1e-9:
                out.append(oriented)
    d = unit(sub(b, a))
    out.sort(key=lambda f: dot(sub(f[0], a), d))
    return out


DIVERGING_NOTCH_GAP_M = 0.02


def _add_diverging_stands(out, stands):
    wall_vecs = [(unit(sub(w["footprint"][1], w["footprint"][0])) if len(w["footprint"]) >= 3 else None) for w in out]
    div_stands = set()
    for wi in range(len(out)):
        di = wall_vecs[wi]
        if di is None:
            continue
        fi = out[wi]["footprint"]
        ni = (di[1], -di[0])
        for wj in range(wi + 1, len(out)):
            dj = wall_vecs[wj]
            if dj is None:
                continue
            nj = (dj[1], -dj[0])
            if dot(ni, nj) > 1e-6:
                continue
            fj = out[wj]["footprint"]
            for e in (0, 1):
                pi, pj = fi[e], fj[e]
                if math.dist(pi, pj) > WALL_JOINT_TOL_M:
                    continue
                if not (out[wi]["ys"][e] < out[wj]["seen"][e] and out[wj]["ys"][e] < out[wi]["seen"][e]):
                    continue
                oi, oj = _outer(fi, e), _outer(fj, e)
                vi, vj = sub(oi, pi), sub(oj, pj)
                gap = math.hypot(vi[0] + vj[0], vi[1] + vj[1])
                if gap <= DIVERGING_NOTCH_GAP_M + WALL_JOINT_TOL_M:
                    continue
                if _tri_overlap(fi, fj) > 1e-6:
                    continue
                toward = 1 if gap > WALL_THICK_M + WALL_JOINT_TOL_M else 2
                existing = next((sp for sp in stands if math.dist(pi, sp) <= WALL_JOINT_TOL_M), None)
                if existing is not None:
                    if existing in div_stands:
                        stands[existing][3].update((wi, wj))
                        if toward == 1:
                            stands[existing][4] = 1
                    continue
                ext_i = di if e else (-di[0], -di[1])
                ext_j = dj if e else (-dj[0], -dj[1])
                if dot(vj, ext_i) >= dot(vi, ext_j):
                    stands[pi] = [ext_j, nj, [pj, oj], {wi, wj}, toward]
                else:
                    stands[pi] = [ext_i, ni, [pi, oi], {wi, wj}, toward]
                div_stands.add(pi)


def _build_post(foot, joined, out, post_idx):
    if len(foot) < 3 or _area(foot) <= 1e-9:
        return None
    foot = _round_ring(foot)
    if len(foot) < 3 or _area(foot) <= 1e-9:
        return None
    inner = [(w, i) for w in (out[j] for j in joined) for i, q in enumerate(w["footprint"]) if _posted(q, foot)]
    if not inner:
        return None
    tall = max(joined, key=lambda j: (max(out[j]["seen"]), -j))
    top, deck, barrier = max(w["seen"][i] for w, i in inner), min(w["ys"][i] for w, i in inner), max(w["tops"][i] for w, i in inner)
    return {"id": "post__" + out[tall]["id"].split("__", 1)[1] + f"__{post_idx}", "plan_id": out[tall]["plan_id"], "edge": out[tall]["edge"],
            "height_kind": out[tall]["height_kind"], "footprint": foot, "ys": [deck] * len(foot), "seen": [top] * len(foot), "tops": [barrier] * len(foot),
            "joins": [out[j]["id"] for j in joined]}


def build_walls(walls, by_id, pieces=()):
    chords = []
    for w in walls:
        a, b = w["footprint"][0], w["footprint"][1]
        if cross(sub(b, a), w["normal"]) > 0:
            a, b = b, a
        d = unit(sub(b, a))
        chords.append({"w": w, "a": a, "b": b, "d": d, "n": (d[1], -d[0]), "piece": by_id[w["edge"].split(":")[0]]})

    def span(ch, p):
        y = height(ch["piece"], p)
        return y, y + ch["w"]["seen_m"]

    reach = [min(WALL_JOINT_REACH_M, math.dist(c["a"], c["b"]) / 2) for c in chords]
    pairs = []
    for i, c in enumerate(chords):
        for j, o in enumerate(chords):
            (lo1, hi1), (lo2, hi2) = span(c, c["b"]), span(o, o["a"])
            gap = math.dist(c["b"], o["a"])
            if i == j or gap > min(reach[i], reach[j]) or not (lo1 < hi2 and lo2 < hi1):
                continue
            v = _joint_vertex(c["b"], c["d"], o["a"], o["d"])
            if v and math.dist(v, c["b"]) <= reach[i] and math.dist(v, o["a"]) <= reach[j]:
                pairs.append((gap, math.atan2(cross(c["d"], o["d"]), dot(c["d"], o["d"])), i, j, v))
    nxt, prv = {}, {}
    for _, _, i, j, v in sorted(pairs):
        if i not in nxt and j not in prv:
            nxt[i], prv[j] = j, i
            chords[i]["b"] = chords[j]["a"] = v
    abutting = {(i, 1) for _, _, i, _, _ in pairs if i not in nxt} | {(j, 0) for _, _, _, j, _ in pairs if j not in prv}
    faces, seen, decks, build_errors = {}, set(), {}, []

    def clear_of(poly, parts, start):
        for part in parts:
            if len(poly) < 3:
                return []
            if _overlap(poly, part) > 1e-9:
                poly = max(_minus(poly, part), key=_area, default=[])
        if len(poly) < 3:
            return []
        first = min(range(len(poly)), key=lambda i: math.dist(poly[i], start))
        return _distinct(poly[first:] + poly[:first])

    for start in [k for k in range(len(chords)) if k not in prv] + list(range(len(chords))):
        if start in seen:
            continue
        chain = [start]
        while chain[-1] in nxt and nxt[chain[-1]] not in seen and nxt[chain[-1]] != start:
            chain.append(nxt[chain[-1]])
        seen.update(chain)
        for j in chain:
            decks[j] = _deck_strip(chords, chain, chain.index(j), nxt.get(chain[-1]) == start)
        for k, poly in zip(chain, _offset_strip([chords[k] for k in chain], nxt.get(chain[-1]) == start, errors=build_errors)):
            frags = [poly] if len(poly) >= 3 and _area(poly) > 1e-9 else []
            a_k, b_k = chords[k]["a"], chords[k]["b"]
            for j in chain:
                if j != k and len(decks[j]) > 2:
                    nxt_f = []
                    for f in frags:
                        if _tri_overlap(f, decks[j]) > 1e-9:
                            nxt_f.extend(_clip_wall(f, decks[j], a_k, b_k, errors=build_errors))
                        else:
                            nxt_f.append(f)
                    frags = nxt_f
            ys_k, seen_k = chords[k]["w"]["ys"], chords[k]["w"]["seen"]
            intruding = {}
            for f in frags:
                for q, _ in deck_intrusions(f, ys_k, seen_k, pieces):
                    intruding[q["id"]] = q
            for q in intruding.values():
                nxt_f = []
                for f in frags:
                    if any(True for _ in deck_intrusions(f, ys_k, seen_k, [q])):
                        nxt_f.extend(_clip_wall(f, q["poly"], a_k, b_k, errors=build_errors))
                    else:
                        nxt_f.append(f)
                frags = nxt_f
            faces[k] = [r for r in (_round_ring(f) for f in frags if len(f) >= 3 and _area(f) > 1e-9) if len(r) >= 3 and _area(r) > 1e-9]
    out, chord_out, wall_chord = [], {}, []
    for k, c in enumerate(chords):
        w, frags = c["w"], faces[k]
        chord_out[k] = []
        if not frags and math.dist(c["a"], c["b"]) > WALL_JOINT_TOL_M:
            build_errors.append(("wall_clipped_away", f"{w['id']} was clipped away to an empty footprint"))
        for idx_f, quad in enumerate(frags):
            ys = [_r(height(c["piece"], q)) for q in quad]
            wid = w["id"] if len(frags) == 1 else f"{w['id']}__s{idx_f}"
            chord_out[k].append(len(out))
            wall_chord.append(k)
            out.append({**w, "id": wid, "footprint": quad, "ys": ys, "seen": [y + w["seen_m"] for y in ys],
                        "tops": [max(y + WALL_HEIGHT_M, y + w["seen_m"], w["unreachable"]) for y in ys]})

    stands = {}
    for i, j in nxt.items():
        for wi in chord_out[i]:
            fi = out[wi]["footprint"]
            for wj in chord_out[j]:
                fj = out[wj]["footprint"]
                common = [q for q in fi if q in fj]
                if common and any(abs(out[wi]["seen"][fi.index(q)] - out[wj]["seen"][fj.index(q)]) > 1e-6 for q in common):
                    turn = cross(chords[i]["d"], chords[j]["d"])
                    anchor = fi[1] if len(fi) > 1 and fi[1] in common else common[0]
                    stands.setdefault(anchor, [chords[i]["d"], chords[i]["n"], [], set(), 1 if turn > 1e-9 else -1 if turn < -1e-9 else 0])
                    stands[anchor][2].extend(common)
                    stands[anchor][3].update((wi, wj))
    for k, e in sorted(abutting):
        if not chord_out[k]:
            continue
        wk = chord_out[k][-1 if e else 0]
        q = out[wk]["footprint"]
        if len(q) < 3:
            continue
        d = chords[k]["d"] if e else (-chords[k]["d"][0], -chords[k]["d"][1])
        stands.setdefault(q[e], [d, chords[k]["n"], [], set(), -1])
        stands[q[e]][2].extend([q[e], _outer(q, e)])
        mates = [wk]
        for _, _, i, j, _ in pairs:
            if i == k and e and chord_out[j]:
                mates.append(chord_out[j][0])
            if j == k and not e and chord_out[i]:
                mates.append(chord_out[i][-1])
        stands[q[e]][3].update(mates)
    _add_diverging_stands(out, stands)
    posts = []
    for p, (d, n, points, joined, toward) in stands.items():
        foot = _post_square(p, d, n, points, toward)
        joined = sorted(joined)
        for j in joined:
            dk = decks[wall_chord[j]]
            if len(foot) >= 3 and len(dk) > 2 and _overlap(foot, dk) > 1e-9:
                foot = clear_of(foot, [dk], foot[0])
        band = [out[j][key][i] for j in joined for i in range(len(out[j]["ys"])) for key in ("ys", "seen")]
        for q in {q["id"]: q for q, _ in deck_intrusions(foot, band, band, pieces)}.values():
            if len(foot) < 3:
                break
            cut = _clip_off(foot, q["poly"], (p,))
            foot = clear_of(cut if cut is not None else foot, _triangles(q["poly"]), foot[0])
        post = _build_post(foot, joined, out, len(posts))
        if post is not None:
            posts.append(post)
    runs = [(w["id"], w["edge"].split(":")[0], w["footprint"][0], w["footprint"][1], w["ys"][0], w["ys"][1]) for w in walls]
    violations = build_errors + wall_rule_violations(out, posts) + wall_deck_violations(out + posts, pieces)
    violations += [("wall_run_uncovered", f"boundary run of {label} at ({p[0]:.3f}, {p[1]:.3f}) is more than {WALL_COVER_TOL_M} m from every wall, post and deck")
                   for label, p in wall_run_gaps(runs, wall_covers(out + posts, pieces))]
    return out, posts, violations


def _on(p, poly):
    return inside(p, poly) or boundary_dist(p, poly) <= WALL_JOINT_TOL_M


def _posted(p, poly):
    return inside(p, poly) or boundary_dist(p, poly) <= 2 * POST_INSET_M


def _diverging_same_end_gap(w, e, p, o, xw, xe, xp, xo):
    if e != xe:
        return None
    dw = unit(sub(w["footprint"][1], w["footprint"][0]))
    dx = unit(sub(xw["footprint"][1], xw["footprint"][0]))
    if dot((dw[1], -dw[0]), (dx[1], -dx[0])) > 1e-6:
        return None
    if _tri_overlap(w["footprint"], xw["footprint"]) > 1e-6:
        return None
    v1, v2 = sub(o, p), sub(xo, xp)
    return math.hypot(v1[0] + v2[0], v1[1] + v2[1])


def wall_rule_violations(walls, posts=()):
    out = []
    for w in walls:
        q = w["footprint"]
        if (len(q) < 3 or abs(signed_area2(q)) <= 1e-9 or len(_ear_clip(q)) != len(q) - 2 or crosses_itself(q)
                or (len(q) == 4 and dot(sub(q[2], q[3]), sub(q[1], q[0])) <= 1e-9)):
            out.append(("wall_stub", f"{w['id']} has a collapsed, self-crossing or backwards outer face"))
    ends = [(w, e, w["footprint"][e], _outer(w["footprint"], e), w["ys"][e], w["seen"][e], w["seen"][-1 if e == 0 else 2])
            for w in walls if len(w["footprint"]) >= 3 for e in (0, 1)]
    for w, e, p, o, lo, hi, top in ends:
        mates = []
        for x in ends:
            if x[0] is w or math.dist(x[2], p) > WALL_JOINT_TOL_M or not (lo < x[5] and x[4] < hi):
                continue
            if dot(sub(x[3], p), sub(o, p)) < 0 and abs(cross(unit(sub(o, p)), sub(x[3], p))) <= WALL_JOINT_TOL_M:
                continue
            gap = _diverging_same_end_gap(w, e, p, o, x[0], x[1], x[2], x[3])
            if gap is not None:
                if gap <= DIVERGING_NOTCH_GAP_M + WALL_JOINT_TOL_M:
                    continue
                if any(_posted(p, s["footprint"]) and (_posted(o, s["footprint"]) or _posted(x[3], s["footprint"])) for s in posts):
                    continue
            mates.append(x)
        if not mates or any(_posted(p, s["footprint"]) and _posted(o, s["footprint"]) for s in posts):
            continue
        shared = [x for x in mates if seg_dist(x[3], p, o) <= WALL_JOINT_TOL_M or seg_dist(o, p, x[3]) <= WALL_JOINT_TOL_M]
        if not shared:
            out.append(("wall_joint_unmitred", f"{w['id']} meets {mates[0][0]['id']} at ({p[0]:.3f}, {p[1]:.3f}) without a shared end face or a newel post"))
        elif any(abs(x[5] - hi) > SEEN_TOL_M or (math.dist(x[3], o) <= WALL_JOINT_TOL_M and abs(x[6] - top) > SEEN_TOL_M) for x in shared):
            out.append(("wall_step_unposted", f"{w['id']} steps against {shared[0][0]['id']} at ({p[0]:.3f}, {p[1]:.3f}) with no newel post over the joint"))
    by_court = {}
    for w in walls:
        edge = w.get("edge", "")
        if ":" in edge and len(w["footprint"]) >= 3 and w.get("ys") and w.get("seen"):
            by_court.setdefault(edge.split(":")[0], []).append((w, bbox(w["footprint"]), min(w["ys"]), max(w["seen"])))
    for cid, items in by_court.items():
        for i in range(len(items)):
            wi, bi, loi, hii = items[i]
            for j in range(i + 1, len(items)):
                wj, bj, loj, hij = items[j]
                if not (loi < hij and loj < hii) or boxes_gap(bi, bj) > 0:
                    continue
                ov = _tri_overlap(wi["footprint"], wj["footprint"])
                if ov >= WALL_SELF_OVERLAP_M2:
                    out.append(("wall_self_overlap", f"{wi['id']} and {wj['id']} overlap by {ov:.4f} m2 on {cid}"))
    return out


def _interval(lo, hi, f0, f1):
    if abs(f1) < 1e-15:
        return (0.0, 1.0) if lo <= f0 <= hi else None
    a, b = sorted(((lo - f0) / f1, (hi - f0) / f1))
    return (max(a, 0.0), min(b, 1.0)) if max(a, 0.0) <= min(b, 1.0) else None


def _near(a, b, poly, tol):
    run = sub(b, a)
    near, cuts = [], {0.0, 1.0}
    for u, v in edges_of(poly):
        f = sub(a, u)
        qa, qb, qc = dot(run, run), 2 * dot(f, run), dot(f, f) - tol * tol
        if qa < 1e-15:
            near += [(0.0, 1.0)] if qc <= 0 else []
        elif qb * qb - 4 * qa * qc >= 0:
            r = math.sqrt(qb * qb - 4 * qa * qc)
            near += [x for x in [(max(0.0, (-qb - r) / (2 * qa)), min(1.0, (-qb + r) / (2 * qa)))] if x[0] <= x[1]]
        length = math.dist(u, v)
        if length < 1e-12:
            continue
        e = (sub(v, u)[0] / length, sub(v, u)[1] / length)
        along, across = _interval(0.0, length, dot(f, e), dot(run, e)), _interval(-tol, tol, cross(e, f), cross(e, run))
        if along and across and max(along[0], across[0]) <= min(along[1], across[1]):
            near.append((max(along[0], across[0]), min(along[1], across[1])))
        hit = seg_hit(a, b, u, v)
        if hit and 0.0 < hit[0] < 1.0 and 0.0 <= hit[1] <= 1.0:
            cuts.add(hit[0])
    ts = sorted(cuts)
    return near + [(t0, t1) for t0, t1 in zip(ts, ts[1:]) if inside(add(a, run, (t0 + t1) / 2), poly)]


def wall_run_gaps(runs, covers):
    tol = WALL_COVER_TOL_M
    boxes = [bbox(poly) for _, poly, _ in covers]
    out = []
    for label, own, a, b, ya, yb in runs:
        x0, z0, x1, z1 = min(a[0], b[0]) - tol, min(a[1], b[1]) - tol, max(a[0], b[0]) + tol, max(a[1], b[1]) + tol
        length = math.dist(a, b)
        held = []
        for cid, poly, span in [c for c, box in zip(covers, boxes) if c[0] != own and box[0] <= x1 and x0 <= box[2] and box[1] <= z1 and z0 <= box[3]]:
            for t0, t1 in _near(a, b, poly, tol):
                ts = [t0 + (t1 - t0) * k / max(1, math.ceil(length * (t1 - t0) / 0.01)) for k in range(max(1, math.ceil(length * (t1 - t0) / 0.01)) + 1)]
                ok = [span(add(a, sub(b, a), t))[0] - WALL_COVER_RISE_M <= ya + (yb - ya) * t <= span(add(a, sub(b, a), t))[1] + WALL_COVER_RISE_M for t in ts]
                held += [(ts[k], ts[k + 1]) for k in range(len(ts) - 1) if ok[k] and ok[k + 1]] + [(t, t) for t, good in zip(ts, ok) if good]
        reached = 0.0
        for t0, t1 in sorted(held):
            if t0 > reached + 1e-9:
                break
            reached = max(reached, t1)
        if reached < 1.0 - 1e-9 or not held:
            out.append((label, add(a, sub(b, a), min(1.0, reached + tol / max(length, tol)))))
    return out


def wall_covers(walls, pieces):
    def span(q, ys, seen):
        d = sub(q[1], q[0])

        def at(p):
            k = max(0.0, min(1.0, dot(sub(p, q[0]), d) / max(dot(d, d), 1e-12)))
            return ys[0] + (ys[1] - ys[0]) * k, seen[0] + (seen[1] - seen[0]) * k
        return at
    return ([(w["id"], w["footprint"], span(w["footprint"], w["ys"], w["seen"])) for w in walls]
            + [(q["id"], q["poly"], lambda p, q=q: (height(q, p), height(q, p))) for q in pieces])


def door_of(mass):
    door = mass.get("door")
    poly = mass_poly(mass)
    if not door or not 0 <= door.get("edge", -1) < len(poly):
        return None
    a, b = poly[door["edge"]], poly[(door["edge"] + 1) % len(poly)]
    return add(a, sub(b, a), 0.5), unit(sub(b, a))


def door_piece(mass, pieces, apron):
    door = door_of(mass)
    if not door:
        return None
    for q in pieces:
        if q["surface"] == "walk" and nearest(door[0], q["poly"])[0] <= apron and abs(height(q, door[0]) - mass["y"]) <= HEIGHT_MATCH_M:
            return q["id"]
    return None


def _seg_pairs(a0, a1, b0, b1):
    ma, mb = add(a0, sub(a1, a0), 0.5), add(b0, sub(b1, b0), 0.5)
    out = []
    for p, (u, v), flip in ((a0, (b0, b1), False), (a1, (b0, b1), False), (ma, (b0, b1), False),
                            (b0, (a0, a1), True), (b1, (a0, a1), True), (mb, (a0, a1), True)):
        d = sub(v, u)
        q = add(u, d, max(0.0, min(1.0, dot(sub(p, u), d) / (dot(d, d) or 1.0))))
        dist = math.hypot(*sub(p, q))
        out.append((dist, q, p) if flip else (dist, p, q))
    return out


def _same_level_court_slots(pieces, colliders, min_gap, max_step):
    out = []
    courts = [q for q in pieces if q["kind"] == "court" and q["surface"] == "walk"]
    court_boxes = [bbox(q["poly"]) for q in courts]
    for i, a in enumerate(courts):
        ya = max(a["axis"][2], a["axis"][3])
        ra = a["poly"] if signed_area2(a["poly"]) >= 0 else a["poly"][::-1]
        for k in range(i + 1, len(courts)):
            b = courts[k]
            yb = max(b["axis"][2], b["axis"][3])
            if abs(ya - yb) > max_step or boxes_gap(court_boxes[i], court_boxes[k]) >= min_gap:
                continue
            if polys_overlap(ra, b["poly"]):
                continue
            rb = b["poly"] if signed_area2(b["poly"]) >= 0 else b["poly"][::-1]
            slot = None
            for a0, a1 in edges_of(ra):
                la = math.dist(a0, a1)
                if la < 1e-6:
                    continue
                da = unit(sub(a1, a0))
                na = (da[1], -da[0])
                for b0, b1 in edges_of(rb):
                    lb = math.dist(b0, b1)
                    if lb < 1e-6:
                        continue
                    db = unit(sub(b1, b0))
                    if dot(da, db) > -0.9:
                        continue
                    t0 = dot(sub(b1, a0), da)
                    t1 = dot(sub(b0, a0), da)
                    ov0, ov1 = max(0.0, min(t0, t1)), min(la, max(t0, t1))
                    if ov1 - ov0 < CAPSULE_DIAMETER_M:
                        continue
                    steps = max(2, math.ceil((ov1 - ov0) / CAPSULE_DIAMETER_M))
                    for s_i in range(1, steps):
                        pa = add(a0, da, ov0 + (ov1 - ov0) * s_i / steps)
                        pb = add(b0, db, max(0.0, min(lb, dot(sub(pa, b0), db))))
                        if dot(sub(pb, pa), na) <= 0:
                            continue
                        gap = math.dist(pa, pb)
                        if SEAL_M < gap < min_gap:
                            mid = add(pa, sub(pb, pa), 0.5)
                            if not any(nearest(mid, pc)[0] <= SEAL_M for ic, pc, _ in colliders if ic not in (a["id"], b["id"])):
                                slot = gap
                                break
                    if slot is not None:
                        break
                if slot is not None:
                    break
            if slot is not None:
                out.append(("narrow_gap", f"{a['id']} and {b['id']} leave a {slot:.2f} m slot, under capsule {CAPSULE_DIAMETER_M} m + {GAP_MARGIN_M} m"))
    return out


def _court_pinch(piece, pieces, min_gap):
    poly = piece["poly"]
    ring = poly if signed_area2(poly) >= 0 else poly[::-1]
    n = len(ring)
    if n < 4:
        return None
    edges = edges_of(ring)
    same = [q["poly"] for q in pieces if q is not piece and is_flat(q) and abs(q["axis"][2] - piece["axis"][2]) <= HEIGHT_MATCH_M]
    best = None
    for i in range(n):
        a0, a1 = edges[i]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            b0, b1 = edges[j]
            for d, qa, qb in _seg_pairs(a0, a1, b0, b1):
                if not (1e-6 < d < min_gap) or (best is not None and d >= best):
                    continue
                mid = add(qa, sub(qb, qa), 0.5)
                if not (inside(mid, ring) and boundary_dist(mid, ring) > 1e-6):
                    continue
                if any((h := seg_hit(qa, qb, u, v)) is not None and 1e-6 < h[0] < 1 - 1e-6 and 0.0 <= h[1] <= 1.0
                       for k, (u, v) in enumerate(edges) if k not in (i, j)):
                    continue
                if any(inside(p, qp) or boundary_dist(p, qp) <= SEAL_M for p in (qa, qb) for qp in same):
                    continue
                arc1 = [ring[k % n] for k in range(i + 1, j + 1)]
                arc2 = [ring[k % n] for k in range(j + 1, i + n + 1)]
                if max(seg_dist(p, qa, qb) for p in arc1) >= min_gap and max(seg_dist(p, qa, qb) for p in arc2) >= min_gap:
                    best = d
    return best


def _spawn_piece(plan, pieces):
    nodes = {n["id"]: n for n in plan["nodes"]}
    node = nodes[plan["spawn"]["node"]]
    y = plan["levels"][node["level"]]
    for piece in pieces:
        p = _node_xz(node)
        if (inside(p, piece["poly"]) or boundary_dist(p, piece["poly"]) < 0.15) and abs(height(piece, p) - y) <= HEIGHT_MATCH_M:
            return piece["id"]
    return None


def check(plan):
    derived = derive(plan)
    out = list(derived["violations"])
    pieces = derived["pieces"]
    by_piece = {p["id"]: p for p in pieces}
    levels = plan["levels"]
    nodes = {n["id"]: n for n in plan["nodes"]}
    contract = plan["scale_contract"]
    min_clear = contract["min_walkway_clear_m"]
    reach_up = JUMP_APEX_M + contract["max_step_up_m"]
    masses = derived["masses"]
    ground = derived["ground"]
    modules = derived["modules"]
    anchors = anchors_of(modules)

    gate_ids = {m["id"] for m in modules}
    for g in plan.get("gates", []):
        if g["id"] not in gate_ids:
            out.append(("gate_unattached", f"gate {g['id']} names an unknown node or approach"))
    for m in modules:
        axis = m["anchors"]["abutment"]["dir"]
        attached = [r for r in plan["roads"] if m["node"] in (r["from"], r["to"]) and r["from"] in nodes and r["to"] in nodes]
        if not attached:
            out.append(("gate_unattached", f"gate {m['id']} has no road on its abutment anchor"))
        for r in attached:
            if "centreline" in r:
                out.append(("freeform_into_gate", f"free-form road {r['id']} runs into gate {m['id']}; a gate takes a straight road"))
                continue
            along = unit(sub(_node_xz(nodes[r["to"]]), _node_xz(nodes[r["from"]])))
            if abs(cross(along, axis)) > SLIVER_SIN:
                out.append(("gate_unattached", f"road {r['id']} does not run along the axis of gate {m['id']}"))
            if r["width"] + 2 * WALL_THICK_M > m["opening"] + EPS:
                out.append(("gate_opening_exceeded", f"road {r['id']} ({r['width']} m) with its parapets does not fit the {m['opening']} m opening of gate {m['id']}"))
        passage = m["passage"]["poly"]
        for r in plan["roads"]:
            piece = by_piece.get(r["id"])
            if piece and "line" in piece and m["node"] not in (r["from"], r["to"]) and (polys_overlap(piece["poly"], passage) or poly_gap(piece["poly"], passage) <= EPS):
                out.append(("freeform_into_gate", f"free-form road {r['id']} touches the passage of gate {m['id']}; a gate takes a straight road"))
    for w in plan.get("city_walls", []):
        anchor = anchors.get(w["anchor"]) if isinstance(w.get("anchor"), str) else None
        if not anchor or "jambs" in anchor:
            out.append(("wall_unanchored", f"city wall {w['id']} does not start at a gate wall-stub anchor ({w.get('anchor')!r})"))

    out += freeform_violations(plan, pieces)

    degree = {nid: 0 for nid in nodes}
    for r in plan["roads"]:
        for end in (r["from"], r["to"]):
            if end not in nodes:
                out.append(("road_end_unterminated", f"road {r['id']} ends at unknown node {end!r}"))
            else:
                degree[end] += 1
    for nid, node in nodes.items():
        if degree[nid] != 1 or node.get("kind") in TERMINAL_NODE_KINDS:
            continue
        p = _node_xz(node)
        if not any(q["kind"] == "court" and (inside(p, q["poly"]) or boundary_dist(p, q["poly"]) < 0.15) for q in pieces):
            out.append(("road_end_unterminated", f"node {nid} ends a road at no gate, door, court, stair or road"))

    for r in plan["roads"]:
        if r["from"] not in nodes or r["to"] not in nodes:
            continue
        na, nb = nodes[r["from"]], nodes[r["to"]]
        rise = abs(levels[na["level"]] - levels[nb["level"]])
        kind = r.get("kind", "road")
        if rise > 0 and kind not in CONNECTOR_KINDS:
            out.append(("level_change_without_stair", f"road {r['id']} changes level by {rise:.2f} m with kind {kind!r}"))
        run = math.hypot(*sub(_node_xz(nb), _node_xz(na)))
        if rise > 0 and math.degrees(math.atan2(rise, run)) > MAX_CONNECTOR_SLOPE_DEG:
            out.append(("level_change_without_stair", f"connector {r['id']} is steeper than {MAX_CONNECTOR_SLOPE_DEG} deg"))
        width = by_piece[r["id"]]["width"] if "centreline" in r and r["id"] in by_piece else r.get("width", 0.0)
        if width < min_clear:
            out.append(("corridor_too_narrow", f"road {r['id']} is {width} m wide, under {min_clear} m"))

    blockers = [(m["id"], mass_poly(m)) for m in masses if not m.get("floating")] + [(w["id"], w["footprint"]) for w in derived["walls"] + derived["posts"]]
    for piece in pieces:
        if "width" not in piece:
            continue
        if "line" in piece:
            lane = freeform_samples(piece["line"])
            strips = [[add(p, v, -min_clear / 2), add(q, u, -min_clear / 2), add(q, u, min_clear / 2), add(p, v, min_clear / 2)]
                      for (p, v, _), (q, u, _) in zip(lane, lane[1:])]
        else:
            a, b = piece["axis"][0], piece["axis"][1]
            v = piece["lateral"]
            strips = [[add(a, v, -min_clear / 2), add(b, v, -min_clear / 2), add(b, v, min_clear / 2), add(a, v, min_clear / 2)]]
        for bid, poly in blockers:
            if any(boxes_gap(bbox(strip), bbox(poly)) <= EPS and polys_overlap(strip, poly) for strip in strips):
                out.append(("corridor_too_narrow", f"{bid} stands in the {min_clear} m clear lane of road {piece['id']}"))

    for i, p in enumerate(pieces):
        for q in pieces[i + 1:]:
            same_level = is_flat(p) and is_flat(q) and abs(p["axis"][2] - q["axis"][2]) <= HEIGHT_MATCH_M
            if not same_level and polys_overlap(p["poly"], q["poly"]):
                out.append(("tier_overlap", f"{p['id']} and {q['id']} overlap in plan at different heights"))

    for m in masses:
        poly = mass_poly(m)
        top = m["y"] + m["height"]
        for piece in pieces:
            if polys_overlap(poly, piece["poly"]):
                if not (m.get("floating") and m["y"] >= max(piece["axis"][2], piece["axis"][3]) + HEADROOM_M):
                    out.append(("mass_on_walkway", f"mass {m['id']} overlaps walkable {piece['id']}"))
            elif not m.get("roof_walkable") and poly_gap(poly, piece["poly"]) < ROOF_REACH_M:
                walk_y = max(piece["axis"][2], piece["axis"][3])
                if top <= walk_y + reach_up:
                    out.append(("mass_top_in_reach", f"mass {m['id']} top {top:.2f} is within step or jump of {piece['id']} at {walk_y:.2f}"))

        ground_top = ground_max_near(ground, poly, ROOF_REACH_M)
        if not m.get("roof_walkable") and ground_top is not None and top <= ground_top + reach_up:
            out.append(("mass_top_in_reach", f"mass {m['id']} top {top:.2f} is within step or jump of the ground at {ground_top:.2f}"))
        if not m.get("structure") and not door_piece(m, pieces, contract["door_apron_max_m"]):
            out.append(("door_not_on_road", f"mass {m['id']} has no door within {contract['door_apron_max_m']} m of a road or court at its floor level"))

    beds, trees = derived["beds"], derived["trees"]
    kerb = seen_heights(plan)["bed_kerb"]
    if kerb > contract["max_step_up_m"] / 2:
        out.append(("kerb_not_steppable", f"bed kerb {kerb:.3f} m is over half the {contract['max_step_up_m']} m step limit"))
    ratios = contract["height_ratios"]
    if ratios["bed_kerb"] > MAX_KERB_RATIO + 1e-9:
        out.append(("scale_ratio_out_of_range", f"bed kerb ratio {ratios['bed_kerb']} is over {MAX_KERB_RATIO} of the player height"))
    if ratios["above_head_wall"] < MIN_ABOVE_HEAD_RATIO - 1e-9:
        out.append(("scale_ratio_out_of_range", f"above-head wall ratio {ratios['above_head_wall']} is under {MIN_ABOVE_HEAD_RATIO} of the player height"))
    keep_clear = [(q["id"], q["poly"]) for q in pieces] + [(m["id"], mass_poly(m)) for m in masses] + [(m["id"], m["plinth"]) for m in modules]
    for item in beds + trees:
        if not item["poly"]:
            out.append(("planting_misplaced", f"{item['id']} has no flat road, bed or pit to sit on"))
            continue
        for cid, poly in keep_clear:
            if polys_overlap(item["poly"], poly):
                out.append(("planting_in_corridor", f"{item['id']} overlaps {cid}"))

    min_gap = CAPSULE_DIAMETER_M + GAP_MARGIN_M
    colliders = [(q["id"], q["poly"], max(q["axis"][2], q["axis"][3])) for q in pieces]
    colliders += [(m["id"], mass_poly(m), m["y"] + m["height"]) for m in masses if not m.get("floating")]
    colliders += [(b["id"], b["poly"], b["y"]) for b in beds if b["poly"]]
    colliders += [(t["id"], t["poly"], t["y"] + TREE_HEIGHT_M) for t in trees if t["poly"]]
    boxes = [bbox(poly) for _, poly, _ in colliders]
    for i, (ia, pa, ta) in enumerate(colliders):
        for k in range(i + 1, len(colliders)):
            ib, pb, tb = colliders[k]
            if abs(ta - tb) <= contract["max_step_up_m"] or boxes_gap(boxes[i], boxes[k]) >= min_gap:
                continue
            if polys_overlap(pa, pb):
                continue
            gap, qa, qb = closest_pair(pa, pb)
            mid = add(qa, sub(qb, qa), 0.5)
            sealed = any(nearest(mid, pc)[0] <= SEAL_M for ic, pc, _ in colliders if ic not in (ia, ib))
            if SEAL_M < gap < min_gap and not sealed:
                out.append(("narrow_gap", f"{ia} and {ib} leave a {gap:.2f} m slot, under capsule {CAPSULE_DIAMETER_M} m + {GAP_MARGIN_M} m"))
    out.extend(_same_level_court_slots(pieces, colliders, min_gap, contract["max_step_up_m"]))
    for piece in pieces:
        if piece["kind"] == "court" and piece["surface"] == "walk":
            pinch = _court_pinch(piece, pieces, min_gap)
            if pinch is not None:
                out.append(("court_too_narrow", f"court {piece['id']} pinches to {pinch:.2f} m, under capsule {CAPSULE_DIAMETER_M} m + {GAP_MARGIN_M} m"))

    surface_walks = plan.get("ground_walks", [])
    for walk in surface_walks:
        for p in walk["pts"]:
            if surface_at(pieces, ground, tuple(p)) is None:
                out.append(("walk_off_surface", f"ground walk {walk['id']} point {p} is on no paving or ground"))

    start = _spawn_piece(plan, pieces)
    if start is None:
        out.append(("unreachable_piece", "spawn node stands on no walkable piece"))
    else:
        seen, queue = {start}, [start]
        while queue:
            for nxt in derived["adjacency"][queue.pop()]:
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append(nxt)
        for piece in pieces:
            if piece["id"] not in seen:
                out.append(("unreachable_piece", f"{piece['id']} cannot be walked to from spawn"))

    for piece in pieces:
        if piece["surface"] == "water_floor" and not any(
                w["y"] > piece["axis"][2] and all(inside(p, [tuple(q) for q in w["polygon"]]) for p in piece["poly"])
                for w in plan.get("water", [])):
            out.append(("shore_without_exit", f"wading floor {piece['id']} is not under a declared water polygon"))
    return out, derived


def _r(v):
    return round(v, 3)


def _p3(p, y):
    return [_r(p[0]), _r(y), _r(p[1])]


def _pw(p, y):
    return [round(p[0], 4), _r(y), round(p[1], 4)]


def _tests(plan, derived):
    pieces = derived["pieces"]
    by_id = {p["id"]: p for p in pieces}
    nodes = {n["id"]: n for n in plan["nodes"]}
    levels = plan["levels"]
    lanes = []
    for piece in pieces:
        if "width" not in piece:
            continue
        a, b, ya, yb = piece["axis"]
        if "line" in piece:
            for name, side in (("centre", 0.0), ("left", 1.0), ("right", -1.0)):
                lanes.append({"id": f"{piece['id']}@{name}", "pts": [_p3(add(p, v, side * (w / 2 - LANE_WALL_MARGIN_M)), ya)
                                                                     for p, v, w in freeform_samples(piece["line"])]})
            continue
        for offset in (0.0, piece["width"] / 2 - LANE_WALL_MARGIN_M, -(piece["width"] / 2 - LANE_WALL_MARGIN_M)):
            v = piece["lateral"]
            lanes.append({"id": f"{piece['id']}@{offset:+.2f}", "pts": [_p3(add(a, v, offset), ya), _p3(add(b, v, offset), yb)]})
    lanes.append({"id": "route", "pts": [_p3(_node_xz(nodes[n]), levels[nodes[n]["level"]]) for n in plan["route"]]})
    ground = derived["ground"]
    for walk in plan.get("ground_walks", []):
        lanes.append({"id": walk["id"], "pts": [_p3(q, surface_at(pieces, ground, tuple(q))) for q in walk["pts"]]})

    exits = []
    expect = {"wall": "blocked", "drop_with_recovery": "recovers", "shore_with_exit": "wades", "ground": "grounded"}
    for k, rec in enumerate(derived["boundary"]):
        a, b, n = rec["a"], rec["b"], rec["normal"]
        if rec["type"] == "stair" or math.hypot(*sub(b, a)) < (DRAW_MIN_SEGMENT_M if "line" in by_id[rec["piece"]] else 1.0):
            continue
        mid = add(a, sub(b, a), 0.5)
        start = add(mid, n, -1.2)
        exits.append({"id": f"{rec['piece']}__{rec['edge']}__{k}", "type": rec["type"], "expect": expect[rec["type"]],
                      "from": _p3(start, height(by_id[rec["piece"]], start)), "dir": [_r(n[0]), _r(n[1])],
                      "edge_mid": [_r(mid[0]), _r(mid[1])]})

    solid = [q["poly"] for q in pieces] + [mass_poly(m) for m in derived["masses"]]
    solid += [b["poly"] for b in derived["beds"] + derived["trees"]]
    cell = ground["cell"]
    for j in range(1, ground["nz"] - 1, 3):
        if len([e for e in exits if e["id"].startswith("ground__extent")]) == 2:
            break
        for i in range(ground["nx"] - 3):
            start = (ground["x0"] + (i + 2.5) * cell, ground["z0"] + (j + 0.5) * cell)
            y = ground_at(ground, start)
            if y is None or ground_at(ground, add(start, (-cell, 0.0))) is None:
                continue
            if ground_at(ground, add(start, (-2 * cell, 0.0))) is None and not any(nearest(start, poly)[0] < 3.0 for poly in solid):
                exits.append({"id": f"ground__extent__{j}", "type": "drop_with_recovery", "expect": "recovers",
                              "from": _p3(start, y), "dir": [-1.0, 0.0], "edge_mid": [_r(start[0] - 1.5 * cell), _r(start[1])]})
            break

    runs = [r for r in ground_edge_runs(ground) if math.hypot(*sub(r["b"], r["a"])) >= 2 * cell]
    edge_probes = []
    for r in runs[::max(1, len(runs) // EDGE_PROBES_MAX)]:
        mid = add(r["a"], sub(r["b"], r["a"]), 0.5)
        start = add(mid, r["normal"], -EDGE_PROBE_INSET_M)
        y = ground_at(ground, start)
        if y is None or any(nearest(start, poly)[0] < 1.0 for poly in solid):
            continue
        edge_probes.append({"id": f"ground_edge__{mid[0]:.0f}_{mid[1]:.0f}", "from": _p3(start, y), "dir": [float(r["normal"][0]), float(r["normal"][1])],
                            "edge_mid": [_r(mid[0]), _r(mid[1])]})

    blocks = []
    for m in derived["masses"]:
        if not m.get("structure") or m.get("floating"):
            continue
        poly = mass_poly(m)
        sign = 1.0 if signed_area2(poly) > 0 else -1.0
        for k, (a, b) in enumerate(edges_of(poly)):
            d = unit(sub(b, a))
            n = (d[1] * sign, -d[0] * sign)
            mid = add(a, sub(b, a), 0.5)
            start = add(mid, n, 2.2)
            y, y_near = ground_at(ground, start), ground_at(ground, add(mid, n, 0.6))
            if y is None or y_near is None or abs(y - y_near) > 0.5 or any(nearest(start, q)[0] < 0.6 for q in solid):
                continue
            blocks.append({"id": f"{m['id']}__face_{k}", "from": _p3(start, y), "dir": [_r(-n[0]), _r(-n[1])],
                           "edge_mid": [_r(mid[0]), _r(mid[1])], "poly": [[_r(x), _r(z)] for x, z in poly]})

    for tree in derived["trees"]:
        host = next(b for b in derived["beds"] if b["id"] == tree["in"])
        n = unit(sub(host["poly"][3], host["poly"][0]))
        face = add(centroid(tree["poly"]), n, -TRUNK_M / 2)
        start = add(face, n, -2.2)
        blocks.append({"id": f"tree__{tree['id']}", "from": _p3(start, surface_at(pieces, ground, start)), "dir": [_r(n[0]), _r(n[1])],
                       "edge_mid": [_r(face[0]), _r(face[1])], "poly": [[_r(x), _r(z)] for x, z in tree["poly"]]})

    landings = []
    under_tier = []
    for r in plan["roads"]:
        if r.get("kind") not in CONNECTOR_KINDS:
            continue
        na, nb = nodes[r["from"]], nodes[r["to"]]
        lo, hi = sorted((na, nb), key=lambda n: levels[n["level"]])
        away = unit(sub(_node_xz(hi), _node_xz(lo)))
        landings.append({"id": f"{r['id']}__head", "pos": _p3(add(_node_xz(hi), away, 1.0), levels[hi["level"]])})
        span = sub(_node_xz(hi), _node_xz(lo))
        for t in (0.25, 0.5, 0.75):
            on = add(_node_xz(lo), span, t)
            landings.append({"id": f"{r['id']}__at_{t}", "pos": _p3(on, height(by_id[r["id"]], on))})
        for side in (1.0, -1.0):
            start = add(add(_node_xz(lo), away, -3.0), (-away[1], away[0]), side * (r["width"] / 2 + 1.0))
            under_tier.append({"id": f"beside__{r['id']}__{side:+.0f}", "from": _p3(start, levels[lo["level"]]),
                               "dir": [_r(away[0]), _r(away[1])], "seconds": 4.0})
    for k, rec in enumerate(derived["boundary"]):
        if rec["backed_by"] and math.hypot(*sub(rec["b"], rec["a"])) >= 1.0:
            mid = add(rec["a"], sub(rec["b"], rec["a"]), 0.5)
            landings.append({"id": f"{rec['piece']}__by__{rec['backed_by']}__{k}",
                             "pos": _p3(add(mid, rec["normal"], -0.8), (rec["ya"] + rec["yb"]) / 2)})
    heights = seen_heights(plan)
    eye = EYE_RATIO * plan["scale_contract"]["player_reference_height_m"]
    rays = []
    for w in derived["walls"]:
        if heights[w["height_kind"]] >= eye:
            continue
        a, b = w["footprint"][0], w["footprint"][1]
        length = math.hypot(*sub(b, a))
        if length < 2 * SIGHT_END_CLEAR_M:
            continue
        n = w["normal"]
        clear = SIGHT_END_CLEAR_M / length
        for k, q in enumerate(_samples(add(a, sub(b, a), clear), add(a, sub(b, a), 1 - clear))):
            feet = height(by_id[w["edge"].split(":")[0]], q)
            beyond = add(q, n, WALL_THICK_M + SIGHT_INSET_M)
            rays.append({"id": f"{w['id']}@{k}", "from": _p3(add(q, n, -SIGHT_INSET_M), feet), "to": [_r(beyond[0]), _r(beyond[1])]})
    return {
        "lanes": lanes, "exits": exits, "edge_probes": edge_probes, "landings": landings, "under_tier": under_tier, "blocks": blocks,
        "sightlines": {"eye_m": _r(eye), "kinds": sorted({w["height_kind"] for w in derived["walls"] if heights[w["height_kind"]] < eye}), "rays": rays},
        "probes": plan.get("probes", []),
        "camera": {"step_m": CAMERA_SAMPLE_STEP_M, "yaws": CAMERA_YAWS, "pull_in": True,
                   "fade": "proximity", "fade_kinds": CAMERA_FADE_KINDS, "fade_alpha_max": CAMERA_FADE_ALPHA_MAX, "settle_frames": CAMERA_SETTLE_FRAMES},
        "comfort": {"orbit_cap": True, "distance_smooth": True, "fade": "proximity"},
        "sealed": _sealed(derived),
        "masses": [{"id": m["id"], "poly": [[_r(x), _r(z)] for x, z in mass_poly(m)], "y": m["y"]}
                   for m in derived["masses"]],
        "tiers": [{"id": p["id"], "poly": [[_r(x), _r(z)] for x, z in p["poly"]], "y": p["axis"][2]}
                  for p in pieces if is_flat(p)],
    }


def _sealed(derived):
    ground = derived["ground"]
    covers = [(p["id"], p["poly"], lambda q, p=p: height(p, q)) for p in derived["pieces"]]
    covers += [(m["id"], mass_poly(m), lambda q, m=m: m["y"] + m["height"]) for m in derived["masses"] if not m.get("floating")]
    out = []
    for cid, poly, top in covers:
        deep = [q for q, _ in ground_vertices(ground, bbox(poly)) if inside(q, poly) and boundary_dist(q, poly) > 0.5]
        for q in deep[::max(1, len(deep) // 3)][:3]:
            out.append({"id": f"under__{cid}__{q[0]:.0f}_{q[1]:.0f}", "at": _p3(q, top(q) - 0.3)})
    return out


def bake(plan):
    violations, derived = check(plan)
    if violations:
        raise ValueError("plan refused:\n" + "\n".join(f"  {code}: {msg}" for code, msg in violations))
    base_y = plan["base_y"]
    nodes = {n["id"]: n for n in plan["nodes"]}
    levels = plan["levels"]
    solids = []
    for p in derived["pieces"]:
        top = [_p3(q, height(p, q)) for q in p["poly"]]
        bottom = min(t[1] for t in top) - 0.5 if p["surface"] == "water_floor" else base_y
        solids.append({"id": f"walk__{p['id']}", "plan_id": p.get("plan_id", p["id"]), "kind": p["surface"], "top": top, "bottom_y": _r(bottom)})
        if "line" in p:
            solids[-1].update({"shape": "freeform", "faces": freeform_faces(p, p["axis"][2], bottom)})
    for w in derived["walls"] + derived["posts"]:
        seen = [_pw(q, y) for q, y in zip(w["footprint"], w["seen"])]
        deck = [_pw(q, y) for q, y in zip(w["footprint"], w["ys"])]
        name = w["id"].replace("wall__", "", 1)
        solids.append({"id": w["id"], "plan_id": w["plan_id"], "edge": w["edge"], "kind": "post" if "joins" in w else "wall", "height_kind": w["height_kind"],
                       "top": seen, "bottom": [q[1] for q in deck], "bottom_y": min(q[1] for q in deck), **({"joins": w["joins"]} if "joins" in w else {})})
        solids.append({"id": f"retaining__{name}", "plan_id": w["plan_id"], "edge": w["edge"], "of": w["id"], "kind": "retaining",
                       "top": deck, "bottom_y": _r(min(w["ys"]) - 0.5)})
        solids.append({"id": f"barrier__{name}", "plan_id": w["plan_id"], "edge": w["edge"], "of": w["id"], "kind": "barrier",
                       "top": [_pw(q, y) for q, y in zip(w["footprint"], w["tops"])], "bottom_y": min(q[1] for q in seen)})
    decor = []
    heights = seen_heights(plan)
    reference = plan["scale_contract"]["player_reference_height_m"]
    for m in derived["masses"]:
        solid = {"id": f"mass__{m['id']}", "plan_id": m.get("plan_id", m["id"]), "kind": "mass",
                 "top": [_p3(q, m["y"] + m["height"]) for q in mass_poly(m)], "bottom_y": _r(m["y"] if m.get("floating") else base_y)}
        if m.get("anchor"):
            solid["anchor"] = m["anchor"]
        if m.get("floating"):
            solid["underside"] = True
        solids.append(solid)
        door = door_of(m)
        if door:
            c, along = door
            sign = 1.0 if signed_area2(mass_poly(m)) > 0 else -1.0
            out = (along[1] * sign, -along[0] * sign)
            a, b = add(c, along, -heights["door_width"] / 2), add(c, along, heights["door_width"] / 2)
            decor.append({"id": f"door__{m['id']}", "plan_id": m["id"], "kind": "door", "bottom_y": _r(m["y"]),
                          "onto": door_piece(m, derived["pieces"], plan["scale_contract"]["door_apron_max_m"]),
                          "top": [_p3(q, m["y"] + heights["door"]) for q in (a, b, add(b, out, DOOR_OUT_M), add(a, out, DOOR_OUT_M))]})
    for bed in derived["beds"]:
        solids.append({"id": f"{bed['kind']}__{bed['id']}", "plan_id": bed["id"], "kind": "bed", "road": bed["road"],
                       "top": [_p3(q, bed["y"]) for q in bed["poly"]], "bottom_y": _r(bed["y"] - 1.0)})
    for tree in derived["trees"]:
        solids.append({"id": f"tree__{tree['id']}", "plan_id": tree["id"], "kind": "tree", "in": tree["in"],
                       "top": [_p3(q, tree["y"] + TREE_HEIGHT_M) for q in tree["poly"]], "bottom_y": _r(tree["y"] - 1.0)})
    solids += ground_edge_barriers(plan, derived["ground"], derived["pieces"])
    water = [{"id": f"water__{w['id']}", "plan_id": w["id"], "y": w["y"], "polygon": w["polygon"]} for w in plan.get("water", [])]
    own_faces(drawn_nodes(solids, decor, water))
    xs = [t[0] for s in solids for t in s["top"]]
    zs = [t[2] for s in solids for t in s["top"]]
    spawn = nodes[plan["spawn"]["node"]]
    markers = [{"id": "spawn", "x": spawn["x"], "y": levels[spawn["level"]] + 0.05, "z": spawn["z"], "yaw_deg": plan["spawn"]["yaw_deg"]}]
    for k, nid in enumerate(plan.get("teleports", []), start=1):
        n = nodes[nid]
        markers.append({"id": f"teleport_{k}", "x": n["x"], "y": levels[n["level"]] + 0.05, "z": n["z"], "yaw_deg": plan["spawn"]["yaw_deg"]})
    baked = {
        "generated_by": "tools/town_pipeline_v3/town_v3.py bake",
        "plan_sha": hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()[:16],
        "scene": plan["scene"],
        "scale": {"player_reference_height_m": reference, "heights_m": {kind: _r(h) for kind, h in heights.items()}},
        "solids": solids,
        "decor": decor,
        "ground": {"id": "ground", "plan_id": "ground", **derived["ground"]},
        "anchors": {key: {"at": [_r(a["at"][0]), _r(a["at"][1])], "dir": [_r(a["dir"][0]), _r(a["dir"][1])],
                          **({"jambs": [[_r(x), _r(z)] for x, z in a["jambs"]]} if "jambs" in a else {})}
                    for key, a in anchors_of(derived["modules"]).items()},
        "water": water,
        "recovery": {"id": "recovery", "min": [_r(min(xs) - RECOVERY_MARGIN_M), -40.0, _r(min(zs) - RECOVERY_MARGIN_M)],
                     "max": [_r(max(xs) + RECOVERY_MARGIN_M), _r(base_y - 1.5), _r(max(zs) + RECOVERY_MARGIN_M)]},
        "markers": markers,
        "boundary": [{"piece": b["piece"], "edge": b["edge"], "type": b["type"], "backed_by": b["backed_by"],
                      "a": _pw(b["a"], b["ya"]), "b": _pw(b["b"], b["yb"]), "normal": [_r(b["normal"][0]), _r(b["normal"][1])]}
                     for b in derived["boundary"]],
        "tests": {**_tests(plan, derived), "scale": {"player_reference_height_m": reference, "tolerance": 0.05}},
    }
    broken = check_bake(plan, baked)
    if broken:
        raise ValueError("bake refused:\n" + "\n".join(f"  {code}: {msg}" for code, msg in broken))
    return baked


COPLANAR_TOL_M = 0.001
COPLANAR_MIN_AREA_M2 = 0.0004
FACE_OWNER_RANK = {"walk": 0, "stair": 0, "water_floor": 0, "mass": 1, "wall": 2, "post": 2, "retaining": 3, "bed": 4, "tree": 4, "door": 5, "water": 6}


def _v3(a, b, k=1.0):
    return (a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k)


def _vcross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _vdot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _ear_clip(poly):
    idx = list(range(len(poly)))
    if signed_area2(poly) < 0:
        idx.reverse()
    tris = []
    while len(idx) > 3:
        for k in range(len(idx)):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            a, b, c = poly[i0], poly[i1], poly[i2]
            if cross(sub(b, a), sub(c, a)) <= 1e-12:
                continue
            if any(j not in (i0, i1, i2) and min(cross(sub(v, u), sub(poly[j], u)) for u, v in ((a, b), (b, c), (c, a))) >= 0 for j in idx):
                continue
            tris.append((i0, i1, i2))
            idx.pop(k)
            break
        else:
            break
    return tris + [tuple(idx)] if len(idx) == 3 else tris


def prism_faces(top, bottom_y, underside=True, bottoms=()):
    low = list(bottoms) if len(bottoms) == len(top) else [bottom_y] * len(top)
    tris = _ear_clip([(p[0], p[2]) for p in top])
    faces = [tuple(tuple(top[i]) for i in t) for t in tris]
    if underside:
        faces += [tuple((top[i][0], low[i], top[i][2]) for i in t) for t in tris]
    for i in range(len(top)):
        j = (i + 1) % len(top)
        a1, b1 = tuple(top[i]), tuple(top[j])
        a0, b0 = (a1[0], low[i], a1[2]), (b1[0], low[j], b1[2])
        faces += [(a1, b1, b0), (a1, b0, a0)]
    pts = [p for f in faces for p in f]
    centre = tuple(sum(p[k] for p in pts) / len(pts) for k in range(3))
    return [f if _vdot(_front(f), _v3(f[0], centre, -1)) >= 0 else (f[0], f[2], f[1]) for f in faces]


def _front(f):
    return _vcross(_v3(f[2], f[0], -1), _v3(f[1], f[0], -1))


def node_faces(node):
    if "faces" in node:
        return [tuple(tuple(t[k:k + 3]) for k in (0, 3, 6)) for t in node["faces"]]
    if "polygon" in node:
        return prism_faces([[p[0], node["y"], p[1]] for p in node["polygon"]], node["y"] - 0.02)
    return prism_faces(node["top"], node["bottom_y"], node.get("underside", node["kind"] == "door"), node.get("bottom", ()))


def _plane(f):
    n = _front(f)
    length = math.sqrt(_vdot(n, n))
    if length < 1e-9:
        return None
    n = tuple(c / length for c in n)
    key = n if max(n, key=abs) > 0 else tuple(-c for c in n)
    e1 = _vcross(key, (1.0, 0.0, 0.0) if abs(key[0]) < 0.9 else (0.0, 1.0, 0.0))
    e1 = tuple(c / math.sqrt(_vdot(e1, e1)) for c in e1)
    return key, _vdot(key, f[0]), e1, _vcross(key, e1)


def _halfplane(poly, a, b, keep_left):
    if math.hypot(*sub(b, a)) < 1e-9:
        return poly
    out = []
    for i in range(len(poly)):
        p, q = poly[i - 1], poly[i]
        sp, sq = cross(sub(b, a), sub(p, a)), cross(sub(b, a), sub(q, a))
        if not keep_left:
            sp, sq = -sp, -sq
        if sq >= 0:
            if sp < 0:
                out.append(add(p, sub(q, p), sp / (sp - sq)))
            out.append(q)
        elif sp >= 0:
            out.append(add(p, sub(q, p), sp / (sp - sq)))
    return out


def _area(poly):
    return abs(signed_area2(poly)) / 2 if len(poly) >= 3 else 0.0


def _common(a, b):
    if signed_area2(b) < 0:
        b = b[::-1]
    for c, d in edges_of(b):
        a = _halfplane(a, c, d, True)
        if len(a) < 3:
            return []
    return a


def _overlap(a, b):
    return _area(_common(a, b))


def _triangles(poly):
    return [[poly[i] for i in t] for t in _ear_clip(poly)]


def _tri_overlap(a, b):
    if len(a) < 3 or len(b) < 3 or boxes_gap(bbox(a), bbox(b)) > 0:
        return 0.0
    return sum(_overlap(a, t) for t in _triangles(b))


def deck_intrusions(footprint, ys, seen, pieces):
    if len(footprint) < 3 or not ys or not seen:
        return
    lo, hi, box = min(ys), max(seen), bbox(footprint)
    ft_tris = None
    for q in pieces:
        if boxes_gap(box, bbox(q["poly"])) > 0:
            continue
        if ft_tris is None:
            ft_tris = [(ft, bbox(ft)) for ft in _triangles(footprint)]
        for t in _ear_clip(q["poly"]):
            tri = [q["poly"][i] for i in t]
            tbox = bbox(tri)
            for ft, fbox in ft_tris:
                if boxes_gap(fbox, tbox) > 0:
                    continue
                common = _common(ft, tri)
                if _area(common) <= 1e-9:
                    continue
                ctris = _triangles(common)
                pts = list(common) + ([centroid(ct) for ct in ctris] if ctris else [centroid(common)])
                if (max(boundary_dist(p, q["poly"]) for p in pts) > WALL_JOINT_TOL_M
                        and lo - HEIGHT_MATCH_M <= height(q, centroid(common)) < hi):
                    yield q, tri


def wall_deck_violations(walls, pieces):
    return [("wall_on_deck", f"{w['id']} stands on walkable {q['id']} ({_tri_overlap(w['footprint'], q['poly']):.4f} m2)")
            for w in walls for q in {q["id"]: q for q, _ in deck_intrusions(w["footprint"], w["ys"], w["seen"], pieces)}.values()]


def _minus(a, b):
    if _overlap(a, b) < 1e-9:
        return [a]
    if signed_area2(b) < 0:
        b = b[::-1]
    parts = []
    for c, d in edges_of(b):
        if math.hypot(*sub(d, c)) < 1e-9:
            continue
        outside = _halfplane(a, c, d, False)
        if _area(outside) > 1e-9:
            parts.append(outside)
        a = _halfplane(a, c, d, True)
        if _area(a) <= 1e-9:
            break
    return parts


class _PlaneIndex:
    def __init__(self):
        self.cells = {}

    def near(self, key, d, pts, tol=COPLANAR_TOL_M):
        axis = max(range(3), key=lambda k: abs(key[k]))
        slot = math.floor(d / 0.01)
        lo = [min(p[k] for p in pts) - tol for k in range(3)]
        hi = [max(p[k] for p in pts) + tol for k in range(3)]
        for s in (slot - 1, slot, slot + 1):
            for entry in self.cells.get((axis, s), ()):
                box = entry[4]
                if all(box[k] <= hi[k] and box[k + 3] >= lo[k] for k in range(3)) and abs(entry[1] - d) <= tol and _vdot(entry[0], key) > 1 - 10 * tol * tol:
                    yield entry[:4]

    def add(self, key, d, poly, owner):
        box = [min(p[k] for p in poly) for k in range(3)] + [max(p[k] for p in poly) for k in range(3)]
        self.cells.setdefault((max(range(3), key=lambda k: abs(key[k])), math.floor(d / 0.01)), []).append((key, d, poly, owner, box))


def drawn_nodes(solids, decor, water):
    return [s for s in solids if s["kind"] not in INVISIBLE_KINDS] + decor + water


def own_faces(nodes):
    index = _PlaneIndex()
    order = sorted(range(len(nodes)), key=lambda i: (FACE_OWNER_RANK.get(nodes[i].get("kind", "water"), 9), i))
    for i in order:
        node = nodes[i]
        kept, trimmed = [], False
        for f in node_faces(node):
            plane = _plane(f)
            if not plane:
                kept.append(f)
                continue
            key, d, e1, e2 = plane
            flat = [(_vdot(p, e1), _vdot(p, e2)) for p in f]
            parts = [flat]
            for _, _, other, _ in list(index.near(key, d, f, 2 * COPLANAR_TOL_M)):
                cut = [(_vdot(p, e1), _vdot(p, e2)) for p in other]
                parts = [q for p in parts for q in _minus(p, cut)]
            whole = len(parts) == 1 and abs(_area(parts[0]) - _area(flat)) <= 1e-9
            flip = _vdot(_front(f), key) < 0
            trimmed = trimmed or not whole
            for part in ([flat] if whole else parts):
                pts = [_v3(_v3(tuple(c * d for c in key), e1, u), e2, v) for u, v in part]
                index.add(key, d, pts, node["id"])
                if whole:
                    continue
                for k in range(1, len(pts) - 1):
                    tri = (pts[0], pts[k], pts[k + 1])
                    kept.append(tri if (_vdot(_front(tri), key) < 0) == flip else (tri[0], tri[2], tri[1]))
            if whole:
                kept.append(f)
        if trimmed:
            node["faces"] = [[round(c, 5) for p in t for c in p] for t in kept if _area_3d(t) > 1e-7]


def _area_3d(t):
    return math.sqrt(_vdot(_front(t), _front(t))) / 2


def coplanar_overlaps(nodes, ground):
    index = _PlaneIndex()
    pairs = {}
    faces = [(n["id"], f) for n in nodes for f in node_faces(n)]
    cell = ground["cell"]
    for j in range(ground["nz"] - 1):
        for i in range(ground["nx"] - 1):
            h = (ground["h"][j][i], ground["h"][j][i + 1], ground["h"][j + 1][i + 1], ground["h"][j + 1][i])
            if None in h:
                continue
            x, z = ground["x0"] + i * cell, ground["z0"] + j * cell
            a, b, c, d = (x, h[0], z), (x + cell, h[1], z), (x + cell, h[2], z + cell), (x, h[3], z + cell)
            faces += [("ground", (a, b, c)), ("ground", (a, c, d))]
    for owner, f in faces:
        plane = _plane(f)
        if not plane:
            continue
        key, d, e1, e2 = plane
        poly = [(_vdot(p, e1), _vdot(p, e2)) for p in f]
        for _, _, other, other_owner in index.near(key, d, f):
            shared = _clip_to(poly, [(_vdot(p, e1), _vdot(p, e2)) for p in other])
            area = _area(shared)
            if area <= 1e-9 or 2 * area / sum(math.hypot(*sub(q, p)) for p, q in edges_of(shared)) <= COPLANAR_TOL_M:
                continue
            if "ground" in (owner, other_owner):
                shared = centroid(shared)
                at = _v3(_v3(tuple(c * d for c in key), e1, shared[0]), e2, shared[1])
                if in_hole(ground, (at[0], at[2])):
                    continue
            pair = tuple(sorted((owner, other_owner)))
            pairs[pair] = pairs.get(pair, 0.0) + area
        index.add(key, d, f, owner)
    return {pair: area for pair, area in pairs.items() if area > COPLANAR_MIN_AREA_M2}


def _clip_to(a, b):
    if signed_area2(b) < 0:
        b = b[::-1]
    for c, d in edges_of(b):
        a = _halfplane(a, c, d, True)
        if len(a) < 3:
            return []
    return a


def _xz(top):
    return [(q[0], q[2]) for q in top]


def _samples(a, b, step=1.0):
    count = max(1, int(math.hypot(*sub(b, a)) / step))
    return [add(a, sub(b, a), k / count) for k in range(count + 1)]


def _gap(points, paths, cell=0.5):
    grid = {}
    for path in paths:
        for a, b in zip(path, path[1:]):
            for gx in range(math.floor(min(a[0], b[0]) / cell) - 1, math.floor(max(a[0], b[0]) / cell) + 2):
                for gz in range(math.floor(min(a[1], b[1]) / cell) - 1, math.floor(max(a[1], b[1]) / cell) + 2):
                    grid.setdefault((gx, gz), []).append((a, b))
    return max((min((seg_dist(p, a, b) for a, b in grid.get((math.floor(p[0] / cell), math.floor(p[1] / cell)), ())), default=math.inf)
                for p in points), default=0.0)


def _drawn_top(faces, y):
    tris = [[(f[0], f[2]), (f[3], f[5]), (f[6], f[8])] for f in faces if f[1] == f[4] == f[7] == y]

    def covered(q):
        return any(inside(q, t) for t in tris)

    def one_side_drawn(a, b):
        m, n = add(a, sub(b, a), 0.5), unit((a[1] - b[1], b[0] - a[0]))
        return covered(add(m, n, 1e-4)) != covered(add(m, n, -1e-4))

    return tris, [(a, b) for t in tris for a, b in edges_of(t) if a != b and one_side_drawn(a, b)]


def check_bake(plan, baked, pieces=None):
    out = []
    pieces = pieces_of(plan, errors=out) if pieces is None else pieces
    by_id = {p["id"]: p for p in pieces}
    ground = baked["ground"]
    solids = baked["solids"]
    planting = plan.get("planting", {})
    plan_ids = {"ground"} | {x["id"] for key in ("courts", "roads", "masses", "gates", "city_walls", "water") for x in plan.get(key, [])}
    plan_ids |= {x["id"] for key in ("beds", "pits", "trees") for x in planting.get(key, [])}
    for node in solids + baked["decor"] + baked["water"] + [ground]:
        if node.get("plan_id") not in plan_ids:
            out.append(("untraced_node", f"baked node {node['id']} traces to no plan id ({node.get('plan_id')!r})"))

    decks = [(p["id"], p["poly"], p) for p in pieces]
    decks += [(m["id"], m["plinth"], {"axis": (m["plinth"][0], m["plinth"][0], m["y"], m["y"])}) for m in gate_modules(plan)]
    for did, poly, piece in decks:
        over = [(q, h) for q, h in ground_vertices(ground, bbox(poly)) if inside(q, poly)]
        sign = 1.0 if signed_area2(poly) > 0 else -1.0
        for a, b in edges_of(poly):
            d = unit(sub(b, a))
            over += [(q, ground_at(ground, add(q, (d[1] * sign, -d[0] * sign), PROBE_OUT_M))) for q in _samples(a, b)]
        worst = max(((h - height(piece, q), q) for q, h in over if h is not None), default=(0.0, None))
        if worst[0] > 1e-6:
            out.append(("terrain_above_deck", f"ground is {worst[0]:.2f} m above {did} at ({worst[1][0]:.2f}, {worst[1][1]:.2f})"))
    for rec in baked["boundary"]:
        if rec["type"] != "ground":
            continue
        piece = by_id[rec["piece"]]
        for q in _samples((rec["a"][0], rec["a"][2]), (rec["b"][0], rec["b"][2])):
            probe = add(q, rec["normal"], PROBE_OUT_M)
            if in_hole(ground, probe):
                continue
            g = ground_at(ground, probe)
            if g is None or not -RIM_BAND_M - 1e-6 <= g - height(piece, q) <= 1e-6:
                out.append(("rim_band", f"ground at the rim of {rec['piece']} edge {rec['edge']} ({q[0]:.2f}, {q[1]:.2f}) is "
                            f"{'missing' if g is None else f'{g - height(piece, q):+.2f} m'}, outside -{RIM_BAND_M}..0 m"))
                break

    masses = all_masses(plan, gate_modules(plan))
    if ground.get("holes") != ground_holes(pieces, masses):
        out.append(("ground_under_structure", "the ground holes are not exactly the paving and mass footprints: ground is left under a structure, or open ground is missing"))

    reach_up = JUMP_APEX_M + plan["scale_contract"]["max_step_up_m"]
    walls = {s["id"]: s for s in solids if s["kind"] in ("wall", "post")}
    barriers = [s for s in solids if s["kind"] in INVISIBLE_KINDS]
    for s in solids + baked["decor"] + [{"id": w["id"], "top": [[x, w["y"], z] for x, z in w["polygon"]]} for w in baked["water"]]:
        if len(_ear_clip(_xz(s["top"]))) != len(s["top"]) - 2:
            out.append(("solid_cap_open", f"the top of {s['id']} does not split into {len(s['top']) - 2} triangles"))
    for wall in walls.values():
        if not any(b.get("of") == wall["id"] and _xz(b["top"]) == _xz(wall["top"]) and b["bottom_y"] <= min(q[1] for q in wall["top"]) + 1e-6
                   for b in barriers):
            out.append(("wall_top_standable", f"no barrier occupies the top of {wall['id']}"))
    carried = {s.get("of"): s for s in solids if s["kind"] == "retaining"}
    for wall in walls.values():
        piece = by_id[wall["edge"].split(":")[0]]
        decks = [height(piece, (q[0], q[2])) for q in wall["top"]]
        lows = wall.get("bottom") or [wall["bottom_y"]] * len(decks)
        over = max(q[1] - deck for q, deck in zip(wall["top"], decks)) - baked["scale"]["heights_m"][wall["height_kind"]]
        skirt = max(deck - low for deck, low in zip(decks, lows))
        face = carried.get(wall["id"])
        if wall["kind"] == "post":
            foot = _xz(wall["top"])
            under = [q[1] for j in wall["joins"] if j in walls for q in walls[j]["top"] if _posted((q[0], q[2]), foot)]
            over, skirt = max(q[1] for q in wall["top"]) - max(under, default=math.inf), 0.0
            if over < -SEEN_TOL_M:
                out.append(("railing_above_adjacent_walk", f"{wall['id']} is {-over:.2f} m lower than the walls it joins, so the step shows"))
        if over > SEEN_TOL_M:
            out.append(("railing_above_adjacent_walk", f"{wall['id']} stands {over:.2f} m over its {wall['height_kind']} height above the deck of {piece['id']}"))
        elif skirt > SEEN_TOL_M:
            out.append(("railing_above_adjacent_walk", f"{wall['id']} is drawn {skirt:.2f} m below the deck of {piece['id']}; that face belongs to a retaining solid"))
        elif not face or any(abs(q[1] - low) > SEEN_TOL_M for q, low in zip(face["top"], lows)):
            out.append(("railing_above_adjacent_walk", f"{wall['id']} has no retaining face ending at its base"))
    for b in barriers:
        if b.get("of") not in walls and b.get("of") != "ground":
            out.append(("barrier_without_wall", f"invisible {b['id']} stands over no visible wall"))
        footprint = _xz(b["top"])
        near = [max(q["axis"][2], q["axis"][3]) for q in pieces if poly_gap(footprint, q["poly"]) < ROOF_REACH_M]
        near.append(ground_max_near(ground, footprint, ROOF_REACH_M))
        floor = max(y for y in near if y is not None)
        if min(q[1] for q in b["top"]) <= floor + reach_up:
            out.append(("barrier_top_in_reach", f"{b['id']} top is within step or jump of a floor at {floor:.2f}"))

    edge_barriers = [s for s in solids if s.get("of") == "ground"]
    if edge_barriers != ground_edge_barriers(plan, ground, pieces):
        out.append(("ground_edge_open", "the invisible barriers are not exactly one run along every outer and inner edge of the drawn ground"))

    hull = town_hull(pieces, gate_modules(plan), masses)
    gaps = ground_gaps(ground, hull)
    if gaps:
        out.append(("ground_hole_inside_town", f"{len(gaps)} ground cells inside the town hull have neither ground nor a structure, first at ({gaps[0][0]:.1f}, {gaps[0][1]:.1f})"))

    for (a, b), area in coplanar_overlaps(drawn_nodes(solids, baked["decor"], baked["water"]), ground).items():
        out.append(("coplanar_overlap", f"{a} and {b} draw {area:.4f} m2 of coplanar overlapping faces"))

    anchors = baked["anchors"]
    for s in solids:
        if "anchor" not in s:
            continue
        anchor = anchors.get(s["anchor"])
        mids = [add(a, sub(b, a), 0.5) for a, b in edges_of(_xz(s["top"]))]
        if not anchor or min(math.hypot(*sub(m, anchor["at"])) for m in mids) > ANCHOR_EPS_M:
            out.append(("wall_off_anchor", f"{s['id']} does not start on anchor {s['anchor']}"))
    for g in plan.get("gates", []):
        abutment = anchors.get(f"{g['id']}:abutment")
        if not abutment:
            out.append(("wall_off_anchor", f"gate {g['id']} baked no abutment anchor"))
            continue
        lat = unit(sub(abutment["jambs"][1], abutment["jambs"][0]))
        roads = {r["id"] for r in plan["roads"] if g["node"] in (r["from"], r["to"])}
        for s in solids:
            if s["plan_id"] not in roads:
                continue
            for q in _xz(s["top"]):
                rel = sub(q, abutment["at"])
                if abs(dot(rel, abutment["dir"])) < 0.5 and abs(dot(rel, lat)) > g["opening_m"] / 2 + ANCHOR_EPS_M:
                    out.append(("bridge_outside_opening", f"{s['id']} reaches {abs(dot(rel, lat)):.2f} m from the axis of gate {g['id']}, outside its {g['opening_m']} m opening"))
                    break

    baked_by_id = {s["id"]: s for s in solids}
    for p in pieces:
        if "line" not in p:
            continue
        walk = baked_by_id.get(f"walk__{p['id']}", {})
        top = _xz(walk.get("top", []))
        sides = [(a, b) for k, (a, b) in enumerate(edges_of(top)) if k < len(p["edges"]) and p["edges"][k] != OPEN]
        true = list(freeform_edges(p["line"]).values())
        y = _r(p["axis"][2])
        tris, rim = _drawn_top(walk.get("faces", []), y)
        others = [_xz(o["top"]) for o in solids if o is not walk and o["kind"] in ("walk", "stair") and all(q[1] == y for q in o["top"])]

        def owned_elsewhere(q, tol):
            return any(inside(q, o) or boundary_dist(q, o) <= tol for o in others)

        ends = (p["line"][0][:2], p["line"][-1][:2])
        drawn_edge = [[a, b] for a, b in rim if min(math.dist(add(a, sub(b, a), 0.5), e) for e in ends) > DRAWN_EDGE_TOL_M
                      and not owned_elsewhere(add(a, sub(b, a), 0.5), DRAWN_EDGE_TOL_M)]
        fine = [list(f) for f in p["fine"]]
        collide = max(_gap([q for c in true for q in c], [list(s) for s in sides]), _gap([q for a, b in sides for q in _samples(a, b, 0.05)], true))
        drawn = max(_gap([q for c in true for q in c if not owned_elsewhere(q, DRAW_MAX_CHORD_M)], drawn_edge),
                    _gap([q for a, b in drawn_edge for q in _samples(a, b, 0.05)], true))
        short = min(math.dist(a, b) for f in fine for a, b in zip(f, f[1:]))
        if collide > COLLIDE_MAX_CHORD_M or drawn > DRAW_MAX_CHORD_M or short < DRAW_MIN_SEGMENT_M - 1e-9:
            out.append(("chord_error_exceeded", f"free-form road {p['id']}: collision outline {collide:.4f} m (max {COLLIDE_MAX_CHORD_M}), drawn edge "
                        f"{drawn:.4f} m (max {DRAW_MAX_CHORD_M}), shortest drawn segment {short:.3f} m (min {DRAW_MIN_SEGMENT_M})"))
        past = [q for a, b in sides for q in _samples(a, b, 0.25)
                if not any(inside(q, t) for t in tris) and not owned_elsewhere(q, DRAWN_EDGE_TOL_M)
                and min((seg_dist(q, a, b) for a, b in rim), default=math.inf) > DRAWN_EDGE_TOL_M]
        if past:
            out.append(("collision_past_drawn_edge", f"collision outline of {p['id']} leaves the drawn edge at ({past[0][0]:.3f}, {past[0][1]:.3f})"))

    baked_walls = {kind: [{"id": w["id"], "edge": w["edge"], "footprint": _xz(w["top"]), "ys": w["bottom"], "seen": [t[1] for t in w["top"]]}
                          for w in walls.values() if w["kind"] == kind] for kind in ("wall", "post")}
    out += wall_rule_violations(baked_walls["wall"], baked_walls["post"])
    out += wall_deck_violations(baked_walls["wall"] + baked_walls["post"], pieces)
    runs = [(f"{r['piece']}:{r['edge']}", r["piece"], (r["a"][0], r["a"][2]), (r["b"][0], r["b"][2]), r["a"][1], r["b"][1])
            for r in baked["boundary"] if r["type"] == "wall" and not r["backed_by"]]
    out += [("wall_run_uncovered", f"wall edge {label} at ({p[0]:.3f}, {p[1]:.3f}) is more than {WALL_COVER_TOL_M} m from every wall, post and deck")
            for label, p in wall_run_gaps(runs, wall_covers(baked_walls["wall"] + baked_walls["post"], pieces))]

    walk_polys = [(p["id"], p["poly"]) for p in pieces]
    road_pieces = [p for p in pieces if "width" in p and "line" not in p]
    beds = [s for s in solids if s["kind"] == "bed"]
    for s in beds + [s for s in solids if s["kind"] == "tree"]:
        poly = _xz(s["top"])
        for pid, walk in walk_polys:
            if polys_overlap(poly, walk):
                out.append(("planting_in_corridor", f"{s['id']} overlaps walkable {pid}"))
    for s in beds:
        poly = _xz(s["top"])
        road = min(road_pieces, key=lambda r: poly_gap(poly, r["poly"]), default=None)
        tangent = unit(sub(road["axis"][1], road["axis"][0])) if road else (1.0, 0.0)
        if not road or any(min(abs(cross(unit(sub(b, a)), tangent)), abs(dot(unit(sub(b, a)), tangent))) > TANGENT_SIN for a, b in edges_of(poly)):
            out.append(("bed_off_tangent", f"{s['id']} is not aligned to the tangent of its nearest road"))
    for s in solids:
        if s["kind"] == "tree" and not any(inside(centroid(_xz(s["top"])), _xz(b["top"])) for b in beds):
            out.append(("tree_outside_bed", f"{s['id']} stands in no bed or tree pit"))
    return out


def dumps(baked):
    return json.dumps(baked, indent=1) + "\n"


def main(argv):
    if len(argv) < 3 or argv[1] not in ("check", "bake"):
        print(__doc__)
        return 2
    plan = json.loads(Path(argv[2]).read_text())
    if argv[1] == "check":
        violations, _ = check(plan)
        for code, msg in violations:
            print(f"{code}: {msg}")
        print(f"town_v3 check: {len(violations)} violation(s)")
        return 1 if violations else 0
    try:
        text = dumps(bake(plan))
    except ValueError as err:
        print(err)
        return 1
    out = Path(argv[3])
    if "--verify" in argv:
        if not out.exists() or out.read_text() != text:
            print(f"town_v3 bake: {out} is stale, re-run bake")
            return 1
        print(f"town_v3 bake: {out} matches the plan")
        return 0
    out.write_text(text)
    print(f"town_v3 bake: wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
