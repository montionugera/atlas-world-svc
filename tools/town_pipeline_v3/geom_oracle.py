import math

WALL_THICK_M = 0.4
WALL_MITRE_LIMIT = 2.0
WALL_JOINT_TOL_M = 0.001
WALL_COVER_TOL_M = 0.0005
WALL_COVER_RISE_M = 0.01
WALL_BAND_VOID_TOL_M = 0.002
WALL_JOINT_NOTCH_TOL_M = 0.01
HEIGHT_MATCH_M = 0.12
CORNER_WELD_M = 0.01
SELF_OVERLAP_MAX_M2 = 1e-4
WELD_IDEMPOTENCE_TOL_M = 1e-9
MIN_EDGE_LEN_M = 1e-6
MITRE_SLACK_M = 0.002


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _add(a, d, k=1.0):
    return (a[0] + d[0] * k, a[1] + d[1] * k)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def _cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def _edges(poly):
    n = len(poly)
    return [(poly[i], poly[(i + 1) % n]) for i in range(n)]


def signed_area(poly):
    n = len(poly)
    if n < 3:
        return 0.0
    ox, oy = poly[0]
    total = 0.0
    for i in range(1, n - 1):
        ax, ay = poly[i][0] - ox, poly[i][1] - oy
        bx, by = poly[i + 1][0] - ox, poly[i + 1][1] - oy
        total += ax * by - ay * bx
    return 0.5 * total


def area(poly):
    return abs(signed_area(poly))


def orient_ccw(poly):
    pts = [tuple(p) for p in poly]
    return pts if signed_area(pts) >= 0.0 else list(reversed(pts))


def bbox(poly):
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return (min(xs), min(ys), max(xs), max(ys))


def _boxes_disjoint(a, b, pad=0.0):
    return a[2] + pad < b[0] or b[2] + pad < a[0] or a[3] + pad < b[1] or b[3] + pad < a[1]


def seg_dist(p, a, b):
    ab = _sub(b, a)
    d2 = _dot(ab, ab)
    if d2 <= 1e-24:
        return math.hypot(p[0] - a[0], p[1] - a[1])
    t = max(0.0, min(1.0, _dot(_sub(p, a), ab) / d2))
    proj = _add(a, ab, t)
    return math.hypot(p[0] - proj[0], p[1] - proj[1])


def boundary_dist(p, poly):
    if not poly:
        return math.inf
    if len(poly) == 1:
        return math.hypot(p[0] - poly[0][0], p[1] - poly[0][1])
    return min(seg_dist(p, a, b) for a, b in _edges(poly))


def point_in_polygon(p, poly, tol=1e-12):
    if len(poly) < 3:
        return False
    if boundary_dist(p, poly) <= tol:
        return True
    px, py = p
    inside_flag = False
    n = len(poly)
    for i in range(n):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % n]
        if (y0 > py) != (y1 > py):
            x_hit = x0 + (py - y0) * (x1 - x0) / (y1 - y0)
            if px < x_hit:
                inside_flag = not inside_flag
    return inside_flag


def centroid(poly):
    n = len(poly)
    if n == 0:
        return (0.0, 0.0)
    if n <= 3:
        return (sum(p[0] for p in poly) / n, sum(p[1] for p in poly) / n)
    ox, oy = poly[0]
    a2 = 0.0
    cx = 0.0
    cy = 0.0
    for i in range(1, n - 1):
        ax, ay = poly[i][0] - ox, poly[i][1] - oy
        bx, by = poly[i + 1][0] - ox, poly[i + 1][1] - oy
        cr = ax * by - ay * bx
        a2 += cr
        cx += (ax + bx) * cr
        cy += (ay + by) * cr
    if abs(a2) <= 1e-18:
        return (sum(p[0] for p in poly) / n, sum(p[1] for p in poly) / n)
    return (ox + cx / (3.0 * a2), oy + cy / (3.0 * a2))


def _dedup_ring(poly, eps=1e-12):
    out = []
    for p in poly:
        pt = (float(p[0]), float(p[1]))
        if not out or math.hypot(pt[0] - out[-1][0], pt[1] - out[-1][1]) > eps:
            out.append(pt)
    while len(out) > 1 and math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) <= eps:
        out.pop()
    return out


def _point_in_ccw_tri(p, a, b, c, eps=1e-12):
    c0 = _cross(_sub(b, a), _sub(p, a))
    c1 = _cross(_sub(c, b), _sub(p, b))
    c2 = _cross(_sub(a, c), _sub(p, c))
    return c0 >= -eps and c1 >= -eps and c2 >= -eps


def triangulate_indices(poly):
    pts = _dedup_ring(poly)
    if len(pts) < 3:
        return [], []
    reversed_order = signed_area(pts) < 0.0
    if reversed_order:
        pts = list(reversed(pts))
    idx = list(range(len(pts)))
    tris = []
    guard = len(idx) * len(idx) + 16
    steps = 0
    while len(idx) > 3 and steps < guard:
        steps += 1
        clipped = False
        m = len(idx)
        for pos in range(m):
            ia = idx[(pos - 1) % m]
            ib = idx[pos]
            ic = idx[(pos + 1) % m]
            a, b, c = pts[ia], pts[ib], pts[ic]
            if _cross(_sub(b, a), _sub(c, b)) <= 1e-12:
                continue
            blocked = False
            for jpos in range(m):
                ij = idx[jpos]
                if ij in (ia, ib, ic):
                    continue
                q = pts[ij]
                if (math.hypot(q[0] - a[0], q[1] - a[1]) <= 1e-12
                        or math.hypot(q[0] - b[0], q[1] - b[1]) <= 1e-12
                        or math.hypot(q[0] - c[0], q[1] - c[1]) <= 1e-12):
                    continue
                if _point_in_ccw_tri(q, a, b, c):
                    blocked = True
                    break
            if not blocked:
                tris.append((ia, ib, ic))
                idx.pop(pos)
                clipped = True
                break
        if not clipped:
            for pos in range(m):
                ia = idx[(pos - 1) % m]
                ib = idx[pos]
                ic = idx[(pos + 1) % m]
                a, b, c = pts[ia], pts[ib], pts[ic]
                if abs(_cross(_sub(b, a), _sub(c, b))) <= 1e-12:
                    idx.pop(pos)
                    clipped = True
                    break
            if not clipped:
                raise ValueError(f"ear clipping stalled with {len(idx)} vertices remaining")
    if len(idx) > 3:
        raise ValueError(f"ear clipping stalled with {len(idx)} vertices remaining")
    if len(idx) == 3:
        a, b, c = pts[idx[0]], pts[idx[1]], pts[idx[2]]
        if _cross(_sub(b, a), _sub(c, b)) > 1e-12:
            tris.append((idx[0], idx[1], idx[2]))
    return pts, tris


def triangulate(poly):
    pts, tris = triangulate_indices(poly)
    return [(pts[i], pts[j], pts[k]) for i, j, k in tris]


def convex_clip(subject, clip_poly):
    pts = _dedup_ring(subject)
    clip = orient_ccw(_dedup_ring(clip_poly))
    if len(pts) < 3 or len(clip) < 3:
        return []
    eps = 1e-12
    for e0, e1 in _edges(clip):
        edge = _sub(e1, e0)
        if not pts:
            return []
        nxt = []
        n = len(pts)
        for i in range(n):
            p0 = pts[i]
            p1 = pts[(i + 1) % n]
            d0 = _cross(edge, _sub(p0, e0))
            d1 = _cross(edge, _sub(p1, e0))
            in0 = d0 >= -eps
            in1 = d1 >= -eps
            if in0 and in1:
                nxt.append(p1)
            elif in0 and not in1:
                denom = d0 - d1
                if abs(denom) > 1e-24:
                    t = max(0.0, min(1.0, d0 / denom))
                    nxt.append(_add(p0, _sub(p1, p0), t))
            elif not in0 and in1:
                denom = d0 - d1
                if abs(denom) > 1e-24:
                    t = max(0.0, min(1.0, d0 / denom))
                    nxt.append(_add(p0, _sub(p1, p0), t))
                nxt.append(p1)
        pts = _dedup_ring(nxt)
    if len(pts) < 3 or area(pts) <= 1e-12:
        return []
    return pts


def polygon_intersection_parts(poly_a, poly_b):
    if len(poly_a) < 3 or len(poly_b) < 3:
        return []
    if _boxes_disjoint(bbox(poly_a), bbox(poly_b), 1e-9):
        return []
    tris_a = triangulate(poly_a)
    tris_b = triangulate(poly_b)
    boxes_b = [bbox(tb) for tb in tris_b]
    parts = []
    for ta in tris_a:
        ba = bbox(ta)
        for tb, bb in zip(tris_b, boxes_b):
            if _boxes_disjoint(ba, bb, 1e-9):
                continue
            common = convex_clip(ta, tb)
            if len(common) >= 3 and area(common) > 1e-9:
                parts.append(common)
    return parts


def overlap_area(poly_a, poly_b):
    return sum(area(part) for part in polygon_intersection_parts(poly_a, poly_b))


def _common_depth_samples(common):
    pts = list(common)
    for a, b in _edges(common):
        pts.append(((a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5))
    for tri in triangulate(common):
        pts.append(((tri[0][0] + tri[1][0] + tri[2][0]) / 3.0,
                    (tri[0][1] + tri[1][1] + tri[2][1]) / 3.0))
    pts.append(centroid(common))
    return pts


def intrusion_depth(poly, deck_poly):
    worst = 0.0
    for common in polygon_intersection_parts(poly, deck_poly):
        d = max(boundary_dist(p, deck_poly) for p in _common_depth_samples(common))
        if d > worst:
            worst = d
    return worst


def piece_height(piece, p):
    a, b, ya, yb = piece["axis"]
    ab = _sub(b, a)
    d2 = _dot(ab, ab)
    if d2 <= 1e-18:
        return float(ya)
    t = max(0.0, min(1.0, _dot(_sub(p, a), ab) / d2))
    return ya + (yb - ya) * t


def _solid_span_at(poly, ys, seen, p):
    pts = [tuple(q) for q in poly]
    best_dist = math.inf
    best_span = (min(ys), max(seen))
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        a, b = pts[i], pts[j]
        ab = _sub(b, a)
        d2 = _dot(ab, ab)
        t = 0.0 if d2 <= 1e-24 else max(0.0, min(1.0, _dot(_sub(p, a), ab) / d2))
        proj = _add(a, ab, t)
        dist = math.hypot(p[0] - proj[0], p[1] - proj[1])
        if dist < best_dist:
            best_dist = dist
            best_span = (ys[i] + (ys[j] - ys[i]) * t, seen[i] + (seen[j] - seen[i]) * t)
    if best_dist <= 1e-9 or not point_in_polygon(p, pts):
        return best_span
    return (min(ys), max(seen))


def _linear_interval(lo, hi, f0, f1):
    if abs(f1) <= 1e-18:
        return (0.0, 1.0) if lo <= f0 <= hi else None
    t0 = (lo - f0) / f1
    t1 = (hi - f0) / f1
    if t0 > t1:
        t0, t1 = t1, t0
    a = max(0.0, t0)
    b = min(1.0, t1)
    return (a, b) if a <= b else None


def _seg_intersect_param(a, b, c, d):
    r = _sub(b, a)
    s = _sub(d, c)
    denom = _cross(r, s)
    if abs(denom) <= 1e-18:
        return None
    qp = _sub(c, a)
    t = _cross(qp, s) / denom
    u = _cross(qp, r) / denom
    if 0.0 <= t <= 1.0 and 0.0 <= u <= 1.0:
        return t
    return None


def _near_intervals(a, b, poly, tol):
    run = _sub(b, a)
    rr = _dot(run, run)
    intervals = []
    cuts = {0.0, 1.0}
    for u, v in _edges(poly):
        f = _sub(a, u)
        if rr <= 1e-24:
            if _dot(f, f) <= tol * tol:
                intervals.append((0.0, 1.0))
        else:
            qb = 2.0 * _dot(f, run)
            qc = _dot(f, f) - tol * tol
            disc = qb * qb - 4.0 * rr * qc
            if disc >= 0.0:
                root = math.sqrt(disc)
                t0 = max(0.0, (-qb - root) / (2.0 * rr))
                t1 = min(1.0, (-qb + root) / (2.0 * rr))
                if t0 <= t1:
                    intervals.append((t0, t1))
        elen = math.hypot(v[0] - u[0], v[1] - u[1])
        if elen > 1e-12:
            e = ((v[0] - u[0]) / elen, (v[1] - u[1]) / elen)
            along = _linear_interval(0.0, elen, _dot(f, e), _dot(run, e))
            across = _linear_interval(-tol, tol, _cross(e, f), _cross(e, run))
            if along and across:
                t0 = max(along[0], across[0])
                t1 = min(along[1], across[1])
                if t0 <= t1:
                    intervals.append((t0, t1))
        hit = _seg_intersect_param(a, b, u, v)
        if hit is not None:
            cuts.add(hit)
    ts = sorted(cuts)
    for t0, t1 in zip(ts, ts[1:]):
        if t1 - t0 > 1e-12:
            mid = _add(a, run, 0.5 * (t0 + t1))
            if point_in_polygon(mid, poly, tol=1e-12):
                intervals.append((t0, t1))
    return intervals


def run_coverage_gap(a, b, ya, yb, covers, tol=WALL_COVER_TOL_M, rise_tol=WALL_COVER_RISE_M):
    run = _sub(b, a)
    length = math.hypot(run[0], run[1])
    if length <= 1e-12:
        return 0.0
    run_box = (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
    held = []
    for poly, span_fn in covers:
        if len(poly) < 3 or _boxes_disjoint(run_box, bbox(poly), tol + 1e-9):
            continue
        const = getattr(span_fn, "_const_span", None)
        if const is not None and abs(ya - yb) <= 1e-12:
            if const[0] - rise_tol <= ya <= const[1] + rise_tol:
                held.extend(_near_intervals(a, b, poly, tol))
            continue
        for t0, t1 in _near_intervals(a, b, poly, tol):
            steps = max(1, math.ceil(length * (t1 - t0) / 0.01))
            ts = [t0 + (t1 - t0) * k / steps for k in range(steps + 1)]
            ok = []
            for t in ts:
                p = _add(a, run, t)
                y = ya + (yb - ya) * t
                lo, hi = span_fn(p)
                ok.append(lo - rise_tol <= y <= hi + rise_tol)
            for k in range(len(ts) - 1):
                if ok[k] and ok[k + 1]:
                    held.append((ts[k], ts[k + 1]))
            for t, good in zip(ts, ok):
                if good:
                    held.append((t, t))
    if not held:
        return length
    merged = []
    for t0, t1 in sorted(held):
        if merged and t0 <= merged[-1][1] + 1e-9:
            merged[-1] = (merged[-1][0], max(merged[-1][1], t1))
        else:
            merged.append((t0, t1))
    covered = sum(t1 - t0 for t0, t1 in merged)
    return max(0.0, 1.0 - covered) * length


def max_deck_intrusion_depth(derived):
    worst = 0.0
    for w in derived["walls"] + derived["posts"]:
        lo = min(w["ys"])
        hi = max(w["seen"])
        for q in derived["pieces"]:
            for common in polygon_intersection_parts(w["footprint"], q["poly"]):
                qh = piece_height(q, centroid(common))
                if lo - HEIGHT_MATCH_M <= qh < hi:
                    d = max(boundary_dist(p, q["poly"]) for p in _common_depth_samples(common))
                    if d > worst:
                        worst = d
    return worst


def max_same_court_wall_overlap(derived):
    walls = derived["walls"]
    worst = 0.0
    for i in range(len(walls)):
        wi = walls[i]
        ci = wi["edge"].split(":")[0]
        loi, hii = min(wi["ys"]), max(wi["seen"])
        for j in range(i + 1, len(walls)):
            wj = walls[j]
            if wj["edge"].split(":")[0] != ci:
                continue
            loj, hij = min(wj["ys"]), max(wj["seen"])
            if not (loi < hij and loj < hii):
                continue
            ov = overlap_area(wi["footprint"], wj["footprint"])
            if ov > worst:
                worst = ov
    return worst


def _make_solid_span(fp, ys, seen):
    fn = lambda p, fp=fp, ys=ys, seen=seen: _solid_span_at(fp, ys, seen, p)
    if ys and seen and max(ys) - min(ys) <= 1e-12 and max(seen) - min(seen) <= 1e-12:
        fn._const_span = (ys[0], seen[0])
    return fn


def _make_piece_span(q):
    fn = lambda p, q=q: (piece_height(q, p), piece_height(q, p))
    ya, yb = q["axis"][2], q["axis"][3]
    if abs(ya - yb) <= 1e-12:
        fn._const_span = (float(ya), float(ya))
    return fn


def uncovered_wall_run_gap(derived, tol=WALL_COVER_TOL_M, rise_tol=WALL_COVER_RISE_M):
    solids = derived["walls"] + derived["posts"]
    solid_covers = [
        (w["footprint"], _make_solid_span(w["footprint"], w["ys"], w["seen"]))
        for w in solids
    ]
    piece_covers = [
        (q["id"], q["poly"], _make_piece_span(q))
        for q in derived["pieces"]
    ]
    total_gap = 0.0
    for rec in derived["boundary"]:
        if rec["type"] != "wall" or rec["backed_by"]:
            continue
        own = rec["piece"]
        covers = solid_covers + [(poly, fn) for cid, poly, fn in piece_covers if cid != own]
        gap = run_coverage_gap(rec["a"], rec["b"], rec["ya"], rec["yb"], covers, tol=tol, rise_tol=rise_tol)
        if gap > 1e-6:
            total_gap += gap
    return total_gap


def max_strip_deviation(chords, footprints):
    worst = 0.0
    for ch, fp in zip(chords, footprints):
        a, b = ch["a"], ch["b"]
        for q in fp:
            d = seg_dist(q, a, b)
            if d > worst:
                worst = d
    return worst


def max_weld_drift(pieces_a, pieces_b):
    if len(pieces_a) != len(pieces_b):
        return math.inf
    worst = 0.0
    for pa, pb in zip(pieces_a, pieces_b):
        if len(pa["poly"]) != len(pb["poly"]):
            return math.inf
        for qa, qb in zip(pa["poly"], pb["poly"]):
            d = math.hypot(qa[0] - qb[0], qa[1] - qb[1])
            if d > worst:
                worst = d
    return worst


def min_edge_length(pieces):
    worst = math.inf
    for piece in pieces:
        for a, b in _edges(piece["poly"]):
            d = math.hypot(b[0] - a[0], b[1] - a[1])
            if d < worst:
                worst = d
    return worst


def near_misses(pieces, weld_tol=CORNER_WELD_M, height_tol=HEIGHT_MATCH_M):
    out = []
    for a in pieces:
        if "fine" in a:
            continue
        for v in a["poly"]:
            ha = piece_height(a, v)
            for b in pieces:
                if b is a:
                    continue
                if abs(piece_height(b, v) - ha) > height_tol:
                    continue
                d = min(
                    min(math.hypot(v[0] - q[0], v[1] - q[1]) for q in b["poly"]),
                    boundary_dist(v, b["poly"]),
                )
                if 1e-6 < d <= weld_tol:
                    out.append((a.get("id"), v, d))
    return out


def _halfplane_clip(poly, e0, e1, keep_left):
    ex, ey = e1[0] - e0[0], e1[1] - e0[1]
    out = []
    n = len(poly)
    for i in range(n):
        p0, p1 = poly[i], poly[(i + 1) % n]
        d0 = ex * (p0[1] - e0[1]) - ey * (p0[0] - e0[0])
        d1 = ex * (p1[1] - e0[1]) - ey * (p1[0] - e0[0])
        if not keep_left:
            d0, d1 = -d0, -d1
        in0, in1 = d0 >= -1e-12, d1 >= -1e-12
        if in0 and in1:
            out.append(p1)
        elif in0 and not in1:
            denom = d0 - d1
            if abs(denom) > 1e-24:
                t = max(0.0, min(1.0, d0 / denom))
                out.append((p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t))
        elif not in0 and in1:
            denom = d0 - d1
            if abs(denom) > 1e-24:
                t = max(0.0, min(1.0, d0 / denom))
                out.append((p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t))
            out.append(p1)
    out = _dedup_ring(out)
    return out if len(out) >= 3 and area(out) > 1e-12 else []


def _subtract_convex(frag, tri):
    tri = orient_ccw(tri)
    if not convex_clip(frag, tri):
        return [frag]
    rem = frag
    parts = []
    for e0, e1 in _edges(tri):
        outside = _halfplane_clip(rem, e0, e1, False)
        if outside:
            parts.append(outside)
        rem = _halfplane_clip(rem, e0, e1, True)
        if not rem:
            break
    return parts


def max_wall_band_void_depth(derived):
    solids = []
    for w in derived["walls"] + derived["posts"]:
        fp = w["footprint"]
        if len(fp) < 3:
            continue
        tris = triangulate(fp)
        solids.append((fp, bbox(fp), [(tri, bbox(tri)) for tri in tris], w.get("edge", ""), min(w["ys"]), max(w["seen"])))
    decks = []
    for q in derived["pieces"]:
        poly = q["poly"]
        if len(poly) < 3:
            continue
        tris = triangulate(poly)
        ya, yb = q["axis"][2], q["axis"][3]
        decks.append((q["id"], poly, bbox(poly), [(tri, bbox(tri)) for tri in tris], min(ya, yb), max(ya, yb)))
    by_piece = {q["id"]: q for q in derived["pieces"]}
    wall_runs = []
    for rec in derived["boundary"]:
        if rec["type"] != "wall" or rec["backed_by"]:
            continue
        a, b = rec["a"], rec["b"]
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        if length <= 1e-6:
            continue
        own = by_piece[rec["piece"]]
        d = (dx / length, dy / length)
        n = (d[1], -d[0])
        mid = ((a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5)
        if point_in_polygon((mid[0] + n[0] * 1e-3, mid[1] + n[1] * 1e-3), own["poly"]):
            n = (-n[0], -n[1])
            a, b = b, a
            d = (-d[0], -d[1])
        wall_runs.append((rec, a, b, d, n, min(rec["ya"], rec["yb"]), max(rec["ya"], rec["yb"])))
    worst = 0.0
    for rec, a, b, d, n, ymin, ymax in wall_runs:
        edge_key = f"{rec['piece']}:{rec['edge']}"
        own_solids = [s for s in solids if s[3] == edge_key]
        max_reach = max((_dot(_sub(q, a), n) for s in own_solids for q in s[0]), default=0.0)
        band = max_reach if 1e-6 < max_reach < WALL_THICK_M - 0.005 else WALL_THICK_M
        rect = orient_ccw([a, b, _add(b, n, band), _add(a, n, band)])
        for orec, oa, ob, od, on, oymin, oymax in wall_runs:
            if orec is rec or oymax < ymin - HEIGHT_MATCH_M or oymin > ymax + HEIGHT_MATCH_M:
                continue
            if math.hypot(b[0] - oa[0], b[1] - oa[1]) <= CORNER_WELD_M and _cross(d, od) < -1e-6:
                if not any(
                    r2 is not orec
                    and not (y2max < oymin - HEIGHT_MATCH_M or y2min > oymax + HEIGHT_MATCH_M)
                    and (math.hypot(ob[0] - a2[0], ob[1] - a2[1]) <= CORNER_WELD_M or math.hypot(ob[0] - b2[0], ob[1] - b2[1]) <= CORNER_WELD_M)
                    for r2, a2, b2, _, _, y2min, y2max in wall_runs
                ):
                    rect = _halfplane_clip(rect, ob, _add(ob, on, 1.0), False)
                    if not rect:
                        break
            if math.hypot(a[0] - ob[0], a[1] - ob[1]) <= CORNER_WELD_M and _cross(od, d) < -1e-6:
                if not any(
                    r2 is not orec
                    and not (y2max < oymin - HEIGHT_MATCH_M or y2min > oymax + HEIGHT_MATCH_M)
                    and (math.hypot(oa[0] - a2[0], oa[1] - a2[1]) <= CORNER_WELD_M or math.hypot(oa[0] - b2[0], oa[1] - b2[1]) <= CORNER_WELD_M)
                    for r2, a2, b2, _, _, y2min, y2max in wall_runs
                ):
                    rect = _halfplane_clip(rect, oa, _add(oa, on, 1.0), True)
                    if not rect:
                        break
        if not rect:
            continue
        rbox = bbox(rect)
        wall_hi = max((s[5] for s in own_solids), default=ymax + 1.0)
        rem = [rect]
        near_polys = []
        for fp, sbox, tris, _, slo, shi in solids:
            if _boxes_disjoint(rbox, sbox, 1e-6):
                continue
            if shi < ymin - WALL_COVER_RISE_M or slo > ymax + HEIGHT_MATCH_M:
                continue
            near_polys.append(fp)
            if not rem:
                continue
            for tri, tbox in tris:
                if not rem:
                    break
                nxt = []
                for f in rem:
                    if _boxes_disjoint(bbox(f), tbox, 1e-9):
                        nxt.append(f)
                    else:
                        nxt.extend(_subtract_convex(f, tri))
                rem = nxt
        for _, poly, dbox, tris, dlo, dhi in decks:
            if _boxes_disjoint(rbox, dbox, 1e-6):
                continue
            if dhi < ymin - HEIGHT_MATCH_M or dlo >= wall_hi:
                continue
            near_polys.append(poly)
            if not rem:
                continue
            for tri, tbox in tris:
                if not rem:
                    break
                nxt = []
                for f in rem:
                    if _boxes_disjoint(bbox(f), tbox, 1e-9):
                        nxt.append(f)
                    else:
                        nxt.extend(_subtract_convex(f, tri))
                rem = nxt
        if not rem:
            continue
        for f in rem:
            if area(f) <= 1e-7:
                continue
            for p in _common_depth_samples(f):
                dist = min((boundary_dist(p, poly) for poly in near_polys), default=WALL_THICK_M)
                if dist > worst:
                    worst = dist
    return worst


def max_diverging_joint_notch_depth(derived):
    walls = derived["walls"]
    solids = None
    decks = None
    worst = 0.0
    for i in range(len(walls)):
        fi = walls[i]["footprint"]
        if len(fi) < 3:
            continue
        di_raw = _sub(fi[1], fi[0])
        li = math.hypot(*di_raw)
        if li <= 1e-9:
            continue
        di = (di_raw[0] / li, di_raw[1] / li)
        ni = (di[1], -di[0])
        for j in range(i + 1, len(walls)):
            fj = walls[j]["footprint"]
            if len(fj) < 3:
                continue
            dj_raw = _sub(fj[1], fj[0])
            lj = math.hypot(*dj_raw)
            if lj <= 1e-9:
                continue
            dj = (dj_raw[0] / lj, dj_raw[1] / lj)
            nj = (dj[1], -dj[0])
            if _dot(ni, nj) > 1e-6:
                continue
            for e in (0, 1):
                pi, pj = fi[e], fj[e]
                if math.hypot(pi[0] - pj[0], pi[1] - pj[1]) > WALL_JOINT_TOL_M:
                    continue
                if not (walls[i]["ys"][e] < walls[j]["seen"][e] and walls[j]["ys"][e] < walls[i]["seen"][e]):
                    continue
                oi = fi[-1] if e == 0 else fi[2]
                oj = fj[-1] if e == 0 else fj[2]
                vi, vj = _sub(oi, pi), _sub(oj, pj)
                ext_i = di if e else (-di[0], -di[1])
                ext_j = dj if e else (-dj[0], -dj[1])
                if _dot(vj, ext_i) >= _dot(vi, ext_j):
                    tri = [pj, oj, _sub(pj, vi)]
                else:
                    tri = [pi, oi, _sub(pi, vj)]
                if area(tri) <= 1e-7:
                    continue
                if solids is None:
                    solids = []
                    for w in derived["walls"] + derived["posts"]:
                        fp = w["footprint"]
                        if len(fp) < 3:
                            continue
                        tris = triangulate(fp)
                        solids.append((fp, bbox(fp), [(t0, bbox(t0)) for t0 in tris], min(w["ys"]), max(w["seen"])))
                    decks = []
                    for q in derived["pieces"]:
                        poly = q["poly"]
                        if len(poly) < 3:
                            continue
                        tris = triangulate(poly)
                        ya, yb = q["axis"][2], q["axis"][3]
                        decks.append((poly, bbox(poly), [(t0, bbox(t0)) for t0 in tris], min(ya, yb), max(ya, yb)))
                tri = orient_ccw(tri)
                tbox = bbox(tri)
                ymin = min(walls[i]["ys"][e], walls[j]["ys"][e])
                ymax = max(walls[i]["ys"][e], walls[j]["ys"][e])
                wall_hi = max(walls[i]["seen"][e], walls[j]["seen"][e])
                rem = [tri]
                near_polys = []
                for fp, sbox, tris, slo, shi in solids:
                    if _boxes_disjoint(tbox, sbox, 1e-6) or shi < ymin - WALL_COVER_RISE_M or slo > ymax + HEIGHT_MATCH_M:
                        continue
                    near_polys.append(fp)
                    if not rem:
                        continue
                    for t2, tb2 in tris:
                        if not rem:
                            break
                        nxt = []
                        for f in rem:
                            if _boxes_disjoint(bbox(f), tb2, 1e-9):
                                nxt.append(f)
                            else:
                                nxt.extend(_subtract_convex(f, t2))
                        rem = nxt
                for poly, dbox, tris, dlo, dhi in decks:
                    if _boxes_disjoint(tbox, dbox, 1e-6) or dhi < ymin - HEIGHT_MATCH_M or dlo >= wall_hi:
                        continue
                    near_polys.append(poly)
                    if not rem:
                        continue
                    for t2, tb2 in tris:
                        if not rem:
                            break
                        nxt = []
                        for f in rem:
                            if _boxes_disjoint(bbox(f), tb2, 1e-9):
                                nxt.append(f)
                            else:
                                nxt.extend(_subtract_convex(f, t2))
                        rem = nxt
                for f in rem:
                    if area(f) <= 1e-7:
                        continue
                    for q in _common_depth_samples(f):
                        dist = min((boundary_dist(q, poly) for poly in near_polys), default=WALL_THICK_M)
                        if dist > worst:
                            worst = dist
    return worst


def check_baked_invariants(derived):
    failures = []
    depth = max_deck_intrusion_depth(derived)
    if depth > WALL_JOINT_TOL_M:
        failures.append(f"deck_intrusion_depth={depth:.6f}m > {WALL_JOINT_TOL_M}m")
    ww = max_same_court_wall_overlap(derived)
    if ww >= SELF_OVERLAP_MAX_M2:
        failures.append(f"same_court_wall_overlap={ww:.6f}m2 >= {SELF_OVERLAP_MAX_M2}m2")
    gap = uncovered_wall_run_gap(derived)
    if gap > 1e-4:
        failures.append(f"uncovered_wall_run_gap={gap:.6f}m > 1e-4m")
    void_d = max_wall_band_void_depth(derived)
    if void_d > WALL_BAND_VOID_TOL_M:
        failures.append(f"wall_band_void_depth={void_d:.6f}m > {WALL_BAND_VOID_TOL_M}m")
    j_notch = max_diverging_joint_notch_depth(derived)
    if j_notch > WALL_JOINT_NOTCH_TOL_M:
        failures.append(f"diverging_joint_notch_depth={j_notch:.6f}m > {WALL_JOINT_NOTCH_TOL_M}m")
    min_e = min_edge_length(derived["pieces"])
    if min_e < MIN_EDGE_LEN_M:
        failures.append(f"min_edge_length={min_e:.9f}m < {MIN_EDGE_LEN_M}m")
    return failures
