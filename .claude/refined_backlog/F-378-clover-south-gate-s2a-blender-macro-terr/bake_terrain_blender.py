"""F-378 Clover South Gate macro terrain: sculpt in headless Blender, bake ALHG v1.

blender -b --factory-startup --python bake_terrain_blender.py -- OUT.height.bin OUT_routes.json OUT_preview.png

World frame: +X = east, +Z = south (-Z = north), metres. Grid 201x201, cell 1.0, origin (-100, -100).
Blender mesh uses Y = -Z so north is +Y in the viewport.
"""
import json
import math
import struct
import sys

import bpy
import numpy as np

OUT_BIN, OUT_ROUTES, OUT_PNG = sys.argv[sys.argv.index("--") + 1:]
N, X0, CELL = 201, -100.0, 1.0
xs = X0 + np.arange(N) * CELL
X, Z = np.meshgrid(xs, xs)  # [iz, ix], row-major iz * nx + ix like ALHG


def ss(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def lerp(a, b, t):
    return a + (b - a) * t


# ---- landforms -------------------------------------------------------------------------------
B = 0.35 + 0.15 * np.sin(X * 0.07 + 1.3) * np.cos(Z * 0.05 + 0.4)
H = B.copy()

# L1 north toll ridge: crest +2.8..+3.2 on z~-52, gentle fall north to +1.2, long south face to the valley.
zc = -52.0 + 2.0 * np.sin(X * 0.04) + 3.0 * np.sin(X * 0.021 + 0.3) * (1.0 - np.exp(-((X / 30.0) ** 2)))
hc = 1.2 + (3.0 + 0.2 * np.sin(X * 0.09 + 0.5) - 1.2) * (0.5 + 0.5 * np.exp(-((X / 45.0) ** 2)))
ridge = np.where(Z < zc, 1.2 + (hc - 1.2) * np.exp(-(((Z - zc) / 12.0) ** 2)), lerp(hc, B, ss(0.0, 38.0, Z - zc)))
H = np.maximum(H, ridge)

# L5a crescent wheat terraces around the L2 mound (24,-10): 5 tiers, risers, radial ramps <= 10 %.
CX, CZ, KX, KZ = 24.0, -10.0, 1.15, 0.62
dxm, dzm = X - CX, Z - CZ
re = np.sqrt((dxm * KX) ** 2 + (dzm * KZ) ** 2)
RISER = 0.6
T = lerp(B - 0.35 * ss(47.0, 43.0, re), 0.5, ss(40.0 + RISER, 40.0 - RISER, re))
STEPS = [(34.4, 0.5, 1.4, 35.0), (28.8, 1.4, 2.3, 65.0), (23.2, 2.3, 3.2, 35.0), (17.6, 3.2, 4.2, 65.0)]
for rk, lo, hi, _ in STEPS:
    T = T + (hi - lo) * ss(rk + RISER, rk - RISER, re)
RAMP_LEN_M = 11.0
for rk, lo, hi, deg in STEPS:
    th = math.radians(deg)
    rate = math.hypot(KX * math.cos(th), KZ * math.sin(th))  # r_eff units per metre along the ray
    half = RAMP_LEN_M * rate / 2.0
    along = dxm * math.cos(th) + dzm * math.sin(th)
    perp = np.abs(dxm * math.sin(th) - dzm * math.cos(th))
    ramp_h = lerp(hi, lo, np.clip((re - (rk - half)) / (2.0 * half), 0.0, 1.0))
    w = ss(2.6, 1.5, perp) * (along > 0) * ((re > rk - half - 0.3) & (re < rk + half + 0.3))
    T = lerp(T, ramp_h, w)
wT = ss(6.0, 14.0, X) * ss(-10.0, -2.0, Z)
H = np.maximum(H, lerp(H, T, wT))

WX = X + 1.8 * np.sin(Z * 0.17 + 1.0) + 1.0 * np.sin(Z * 0.41 + 0.3)
WZ = Z + 1.8 * np.cos(X * 0.15 + 0.4) + 1.0 * np.sin(X * 0.37 + 2.0)
# L2 kiln-mill mound: 22 x 20 m, plateau +4.4..+4.8.
sm = ((np.abs(WX - 24.0) / 11.0) ** 3 + (np.abs(WZ + 10.0) / 10.0) ** 3) ** (1.0 / 3.0)
mh = 4.6 + 0.2 * np.sin(X * 0.31) * np.cos(Z * 0.27)
H = np.maximum(H, lerp(mh, B, ss(0.8, 1.45, sm)))

# L4 west overlook bluff: diagonal plateau (-42,-22)..(-58,-38), crest +4.5 (SE) .. +5.3 (NW).
bx, bz = WX + 50.0, WZ + 30.0
ba = (-bx - bz) / math.sqrt(2.0)  # along SE -> NW
bb = (bx - bz) / math.sqrt(2.0)
sb = ((np.abs(ba) / 11.3) ** 3 + (np.abs(bb) / 10.0) ** 3) ** (1.0 / 3.0)
crest = 4.5 + 0.8 * np.clip(ba / 22.6 + 0.5, 0.0, 1.0)
H = np.maximum(H, lerp(crest, B, ss(0.9, 1.7, sb)))

# Irregular NW cove bay: organic shoreline, bed -4.0 (to -4.5 under the bluff), outside r~75 WNW.
cdx, cdz = X + 96.0, Z + 44.0
cth = np.arctan2(cdz, cdx)
R = 30.0 + 3.5 * np.sin(3.0 * cth + 0.7) + 1.8 * np.sin(7.0 * cth + 2.1)
dd = np.hypot(cdx, cdz) - R
bed = -4.0 + 0.25 * np.sin(X * 0.13) * np.cos(Z * 0.11) - 0.5 * np.exp(-((X + 70.0) ** 2 + (Z + 42.0) ** 2) / 60.0)
H = lerp(H, bed, ss(8.0, -4.0, dd))

# L3 sunken dew basin: figure-8 bowl at (-4,24), long axis 18 m perpendicular to the 35 deg bridge.
AU = (math.cos(math.radians(35.0)), math.sin(math.radians(35.0)))
bu = (X + 4.0) * AU[0] + (Z - 24.0) * AU[1]
bv = -(X + 4.0) * AU[1] + (Z - 24.0) * AU[0]
q = np.minimum(np.hypot((bu - 3.0) / 6.0, bv / 6.5), np.hypot((bu + 3.0) / 6.0, bv / 6.5))
H = np.where(q < 1.0, -2.6 + 3.1 * ss(0.45, 1.0, q), np.where(q < 1.6, lerp(0.5, H, ss(1.0, 1.6, q)), H))

# S2C: outer rim sinks under the lake past the outermost kit (|x|,|z| <= 68) so the +-72 m chunk edge reads
# as a shore, not a square shelf; the highway keeps a land neck where it leaves north.
rx = X + 1.6 * np.sin(Z * 0.083 + 0.9) + 0.8 * np.sin(Z * 0.21 + 2.3)
rz = Z + 1.6 * np.sin(X * 0.077 + 0.2) + 0.8 * np.sin(X * 0.19 + 1.1)
rim_r = (np.abs(rx) ** 8 + np.abs(rz) ** 8) ** 0.125
rim_w = ss(66.5, 72.0, rim_r) * (1.0 - ss(12.0, 7.0, np.abs(X)) * ss(-40.0, -55.0, Z))
H = lerp(H, np.minimum(H, -2.6), rim_w)

# ---- Blender: build the grid mesh, soften with a Z-only Smooth modifier, read back -----------
bpy.ops.wm.read_factory_settings(use_empty=True)
mesh = bpy.data.meshes.new("clover_south_gate_terrain")
verts = np.stack([X.ravel(), -Z.ravel(), H.ravel()], axis=1)
idx = np.arange(N * N).reshape(N, N)
faces = np.stack([idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel(), idx[1:, 1:].ravel(), idx[1:, :-1].ravel()], axis=1)
mesh.from_pydata(verts.tolist(), [], faces.tolist())
obj = bpy.data.objects.new("CloverSouthGateTerrain", mesh)
bpy.context.scene.collection.objects.link(obj)
mod = obj.modifiers.new("macro_soften", "SMOOTH")
mod.factor, mod.iterations = 0.5, 2
mod.use_x, mod.use_y, mod.use_z = False, False, True
ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
me = ev.to_mesh()
co = np.empty(len(me.vertices) * 3, dtype=np.float64)
me.vertices.foreach_get("co", co)
ev.to_mesh_clear()
H = co.reshape(-1, 3)[:, 2].reshape(N, N).copy()
H[:, 0], H[:, -1], H[0, :], H[-1, :] = H[:, 1], H[:, -2], H[1, :], H[-2, :]

# S2C: L3_AqueductTriple (S2B anchor (-2, 16.5), yaw 15, scale 0.9, arches face local +Z).
# Applied after the smooth pass so the 1 m pads and pools keep their edges. Plunge pools under arches 1-2; arch 3 is the highway arch and stays dry. Pier pads keep the feet grounded.
AQ_O, AQ_C, AQ_S, AQ_Y = (-2.0, 16.5), math.cos(math.radians(15.0)), math.sin(math.radians(15.0)), 0.287
alx = (X - AQ_O[0]) * AQ_C - (Z - AQ_O[1]) * AQ_S
alz = (X - AQ_O[0]) * AQ_S + (Z - AQ_O[1]) * AQ_C
AQ_PIERS = [(-5.58, -4.32), (-2.79, -1.53), (0.36, 1.89), (3.96, 5.58)]  # local x of the GLB pier feet x0.9
AQ_PIER_HZ = 0.86
AQ_POOL_ARCHES = (-3.55, -0.585)
pool_w = np.zeros_like(H)
for ac in AQ_POOL_ARCHES:
    e = np.hypot((alx - ac) / 1.0, (alz - 2.6) / 1.7)
    pool_w = np.maximum(pool_w, ss(1.4, 0.7, e))
H = np.minimum(H, lerp(H, -2.4, pool_w))
for p0, p1 in AQ_PIERS:
    d = np.hypot(np.maximum(np.maximum(p0 - alx, alx - p1), 0.0), np.maximum(np.abs(alz) - AQ_PIER_HZ, 0.0))
    H = np.maximum(H, lerp(H, AQ_Y + 0.013, ss(1.3, 0.5, d)))


# ---- routes ----------------------------------------------------------------------------------
def catmull(p0, p1, p2, p3, t):
    p0, p1, p2, p3 = map(np.asarray, (p0, p1, p2, p3))
    return 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3)


def spline(ctrl, straight=(), step=5.0):
    """Vertices through every control point; segments listed in `straight` stay one straight span."""
    out = [tuple(ctrl[0])]
    for i in range(len(ctrl) - 1):
        p0, p1, p2 = ctrl[max(i - 1, 0)], ctrl[i], ctrl[i + 1]
        p3 = ctrl[min(i + 2, len(ctrl) - 1)]
        n = 1 if i in straight else max(1, math.ceil(math.dist(p1, p2) / step))
        for k in range(1, n + 1):
            out.append(tuple(catmull(p0, p1, p2, p3, k / n)) if k < n else tuple(p2))
    return [(round(x, 2), round(z, 2)) for x, z in out]


BR_C, BR_DIR = (-5.0, 27.0), (math.sin(math.radians(35.0)), -math.cos(math.radians(35.0)))  # SW -> NE
SW_AB = (BR_C[0] - 3.57 * BR_DIR[0], BR_C[1] - 3.57 * BR_DIR[1])
NE_AB = (BR_C[0] + 9.63 * BR_DIR[0], BR_C[1] + 9.63 * BR_DIR[1])
hw_ctrl = [(-12.0, 52.0), (-11.6, 42.5), SW_AB, BR_C, NE_AB, (2.6, 11.0), (2.0, 2.0), (3.0, -10.0),
           (1.6, -24.0), (0.0, -36.0), (0.0, -46.0), (0.0, -52.0), (0.0, -62.0), (0.0, -77.0), (0.0, -92.0)]
highway = spline(hw_ctrl, straight={2, 3})


def nearest(route, p):
    return min(route, key=lambda v: math.dist(v, p))


routes = {
    "main_cobble_highway": dict(groundId="cobble_road", width=6.0, clearMargin=2.0, points=highway),
    "l4_overlook_branch": dict(groundId="gravel_loop", width=3.0, clearMargin=1.0, points=spline(
        [nearest(highway, (1.0, -28.0)), (-8.0, -30.0), (-20.0, -29.0), (-31.0, -26.0), (-39.0, -23.0), (-44.0, -22.0)])),
    "l2_kiln_stair_branch": dict(groundId="gravel_loop", width=3.0, clearMargin=1.0, points=spline(
        [nearest(highway, (2.2, 4.0)), (6.5, 4.5), (10.5, 3.0), (14.0, -0.5), (17.5, -4.5), (21.0, -8.0), (24.0, -10.0)])),
    "l5b_west_meadow_branch": dict(groundId="gravel_loop", width=3.0, clearMargin=1.0, points=spline(
        [nearest(highway, (-12.0, 44.0)), (-20.0, 41.5), (-30.0, 37.0), (-40.0, 31.0), (-49.0, 25.5), (-56.0, 22.0)])),
}


def bilinear(Hm, x, z):
    fx = min(max((x - X0) / CELL, 0.0), N - 1.0)
    fz = min(max((z - X0) / CELL, 0.0), N - 1.0)
    ix, iz = min(int(fx), N - 2), min(int(fz), N - 2)
    u, v = fx - ix, fz - iz
    return ((1 - u) * (1 - v) * Hm[iz, ix] + u * (1 - v) * Hm[iz, ix + 1]
            + (1 - u) * v * Hm[iz + 1, ix] + u * v * Hm[iz + 1, ix + 1])


def alhg_sample(Hm, x, z):
    """Same barycentric split as BakedHeightGrid::sample (server-rs/src/content/map.rs)."""
    fx = min(max((x - X0) / CELL, 0.0), N - 1.0)
    fz = min(max((z - X0) / CELL, 0.0), N - 1.0)
    ix, iz = min(int(math.floor(fx)), N - 2), min(int(math.floor(fz)), N - 2)
    u, v = fx - ix, fz - iz
    h00, h10, h01, h11 = Hm[iz, ix], Hm[iz, ix + 1], Hm[iz + 1, ix], Hm[iz + 1, ix + 1]
    if u + v <= 1.0:
        return h00 + u * (h10 - h00) + v * (h01 - h00)
    return h11 + (1 - u) * (h01 - h11) + (1 - v) * (h10 - h11)


def densify(points, step=1.0):
    pts, s = [], []
    acc = 0.0
    for a, b in zip(points, points[1:]):
        seg = math.dist(a, b)
        n = max(1, math.ceil(seg / step))
        for k in range(n):
            t = k / n
            pts.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
            s.append(acc + seg * t)
        acc += seg
    pts.append(tuple(points[-1]))
    s.append(acc)
    return np.array(pts), np.array(s)


def on_bridge(p):
    rel = (p[0] - BR_C[0]) * BR_DIR[0] + (p[1] - BR_C[1]) * BR_DIR[1]
    perp = abs((p[0] - BR_C[0]) * BR_DIR[1] - (p[1] - BR_C[1]) * BR_DIR[0])
    return -3.57 - 1e-6 <= rel <= 9.63 + 1e-6 and perp < 0.5


GRADE = 0.07  # carve target; the 10 % ramp rule is checked on the baked grid below
STAIR = {"l2_kiln_stair_branch": (4.0, 16.0, 0.5)}  # (from m, to m, max grade) SW stair flight
basin_inside = (q < 1.05) | (pool_w > 0.0)
SHOULDER = {"l4_overlook_branch": 14.0}  # wide blend: the branch climbs a natural spur
locked = np.zeros_like(H, dtype=bool)  # full-width cells of an earlier route; later routes leave them alone


def lipschitz_profile(s, t, g):
    """Closest-ish profile to t with |dp/ds| <= g (per-sample g, metres), ends pinned to t."""
    c = np.concatenate([[0.0], np.cumsum(g[1:] * np.diff(s))])  # max climb budget along the path
    dist = np.abs(c[:, None] - c[None, :])
    pins = np.array([0, len(s) - 1])
    lo = np.max(t[pins][None, :] - dist[:, pins], axis=1)
    hi = np.min(t[pins][None, :] + dist[:, pins], axis=1)
    f = np.clip(t, lo, hi)
    return 0.5 * (np.min(f[None, :] + dist, axis=1) + np.max(f[None, :] - dist, axis=1))


def carve(Hm, rid, r):
    pts, s = densify(r["points"], 0.25)
    bridge = np.array([on_bridge(p) for p in pts])
    t = np.array([bilinear(Hm, x, z) for x, z in pts])
    if bridge.any():  # bridge deck: straight line between the abutment ground heights
        i0, i1 = np.flatnonzero(bridge)[[0, -1]]
        t[i0:i1 + 1] = np.interp(s[i0:i1 + 1], [s[i0], s[i1]], [t[i0], t[i1]])
    win_n = 5 if rid in STAIR else 37  # ~9 m moving average; a stair keeps its step
    sm_t = np.convolve(np.pad(t, win_n // 2, mode="edge"), np.ones(win_n) / win_n, mode="valid")
    sm_t[0], sm_t[-1] = t[0], t[-1]
    g = np.full(len(pts), GRADE)
    if rid in STAIR:
        a, b, gst = STAIR[rid]
        g[(s >= a) & (s <= b)] = gst
    p = lipschitz_profile(s, sm_t, g)
    half = r["width"] / 2.0
    reach = half + SHOULDER.get(rid, 3.0)
    lo = np.floor((pts.min(axis=0) - reach - X0) / CELL).astype(int).clip(0, N - 1)
    hi = np.ceil((pts.max(axis=0) + reach - X0) / CELL).astype(int).clip(0, N - 1)
    full = []
    for iz in range(lo[1], hi[1] + 1):
        for ix in range(lo[0], hi[0] + 1):
            if basin_inside[iz, ix] or locked[iz, ix]:
                continue
            x, z = X0 + ix * CELL, X0 + iz * CELL
            dist = np.hypot(pts[:, 0] - x, pts[:, 1] - z)
            j = int(np.argmin(dist))
            if dist[j] > reach or bridge[j]:
                continue
            w = 1.0 if dist[j] <= half + 0.5 else float(ss(reach, half + 0.5, dist[j]))
            Hm[iz, ix] = lerp(Hm[iz, ix], p[j], w)
            if w == 1.0:
                full.append((iz, ix))
    for iz, ix in full:
        locked[iz, ix] = True


for rid in ("main_cobble_highway", "l4_overlook_branch", "l2_kiln_stair_branch", "l5b_west_meadow_branch"):
    carve(H, rid, routes[rid])

# S2C: the published branch ends stop short of the S2B shrine / kiln-drum collision boxes; the carve keeps the full path.
TRIM_END_M = {"l4_overlook_branch": 4.0, "l2_kiln_stair_branch": 2.0}


def trim_end(points, m):
    pts = list(points)
    while len(pts) > 2:
        seg = math.dist(pts[-2], pts[-1])
        if seg > m:
            (ax, az), (bx, bz), t = pts[-2], pts[-1], (seg - m) / seg
            pts[-1] = (round(ax + (bx - ax) * t, 2), round(az + (bz - az) * t, 2))
            if math.dist(pts[-2], pts[-1]) < 1.5:
                del pts[-2]
            return pts
        m -= seg
        pts.pop()
    raise ValueError("route shorter than its trim")


for rid, m in TRIM_END_M.items():
    routes[rid]["points"] = trim_end(routes[rid]["points"], m)

# ---- bake ALHG v1 ----------------------------------------------------------------------------
H32 = H.astype("<f4")
blob = struct.pack("<4sHHfffII", b"ALHG", 1, 0, X0, X0, CELL, N, N) + H32.tobytes()
with open(OUT_BIN, "wb") as f:
    f.write(blob)
back = open(OUT_BIN, "rb").read()
assert back[:4] == b"ALHG" and len(back) == 28 + 4 * N * N
G = np.frombuffer(back[28:], dtype="<f4").reshape(N, N).astype(np.float64)
assert np.isfinite(G).all()

# ---- metrics ---------------------------------------------------------------------------------
win = (np.abs(X) <= 60) & (np.abs(Z) <= 60)


def box(x0, x1, z0, z1):
    return G[(X >= x0) & (X <= x1) & (Z >= z0) & (Z <= z1)]


grades = {}
for rid, r in routes.items():
    pts, s = densify(r["points"])
    hs = np.array([alhg_sample(G, x, z) for x, z in pts])
    keep = ~np.array([on_bridge(p) for p in pts])
    gr = []
    for i in range(1, len(pts)):
        if not (keep[i] and keep[i - 1]) or s[i] == s[i - 1]:
            continue
        if rid in STAIR and STAIR[rid][0] <= s[i] <= STAIR[rid][1]:
            continue
        gr.append(abs(hs[i] - hs[i - 1]) / (s[i] - s[i - 1]))
    stair = None
    if rid in STAIR:
        a, b, _ = STAIR[rid]
        sel = (s >= a) & (s <= b)
        stair = round(float(np.max(np.abs(np.diff(hs[sel])) / np.diff(s[sel]))), 3)
    grades[rid] = dict(length_m=round(float(s[-1]), 1), max_ramp_grade=round(max(gr), 4),
                       stair_max_grade=stair, vertices=len(r["points"]))

ray = lambda deg, rr: (CX + rr / math.hypot(KX * math.cos(math.radians(deg)), KZ * math.sin(math.radians(deg))) * math.cos(math.radians(deg)),
                       CZ + rr / math.hypot(KX * math.cos(math.radians(deg)), KZ * math.sin(math.radians(deg))) * math.sin(math.radians(deg)))
tier_probe = {f"r_eff={rr}": round(alhg_sample(G, *ray(50.0, rr)), 2) for rr in (37.2, 31.6, 26.0, 20.4, 14.8)}
metrics = dict(
    interior_min=round(float(G[win].min()), 3), interior_max=round(float(G[win].max()), 3),
    interior_relief=round(float(G[win].max() - G[win].min()), 3),
    grid_min=round(float(G.min()), 3), grid_max=round(float(G.max()), 3),
    l4_bluff_crest_max=round(float(box(-58, -42, -38, -22).max()), 2),
    l4_at_branch_end=round(alhg_sample(G, -44.0, -22.0), 2),
    l3_basin_bed=round(float(G[q < 0.3].min()), 2), l3_basin_rim_mean=round(float(G[(q > 1.0) & (q < 1.15)].mean()), 2),
    l2_plateau_range=[round(float(box(18, 30, -15, -5).min()), 2), round(float(box(18, 30, -15, -5).max()), 2)],
    l5a_tiers_ray50deg=tier_probe,
    l1_ridge_crest_x0=round(alhg_sample(G, 0.0, -52.0), 2),
    l1_ridge_crest_range=[round(float(min(alhg_sample(G, x, -52 + 2 * math.sin(x * 0.04)) for x in range(-30, 41, 2))), 2),
                          round(float(max(alhg_sample(G, x, -52 + 2 * math.sin(x * 0.04)) for x in range(-30, 41, 2))), 2)],
    l1_north_at_z_minus_85=round(alhg_sample(G, 20.0, -85.0), 2),
    cove_bed_min=round(float(G[dd < -4].min()), 2), cove_bed_mean=round(float(G[dd < -4].mean()), 2),
    water_level_basin_area_m2=int(((q < 1.0) & (G < -1.4)).sum()),
    aqueduct_plunge_y={k: round(alhg_sample(G, *p), 2) for k, p in
                       (("arch1", (-4.87, 19.24)), ("arch2", (-1.94, 18.45)), ("arch3_road", (1.27, 17.59)))},
    aqueduct_pier_foot_dy=[round(max(AQ_Y - alhg_sample(G, AQ_O[0] + lx * AQ_C + lz * AQ_S, AQ_O[1] - lx * AQ_S + lz * AQ_C)
                                     for lx in np.linspace(p0, p1, 6) for lz in np.linspace(-AQ_PIER_HZ, AQ_PIER_HZ, 6)), 2)
                           for p0, p1 in AQ_PIERS],
    rim_edge_y_max=round(float(max(alhg_sample(G, x, z) for x, z in [(t, s) for t in range(-72, 73, 2) for s in (-72, 72)]
                                   + [(s, t) for t in range(-72, 73, 2) for s in (-72, 72)] if abs(x) > 12 or z > 0)), 2),
    routes=grades,
)
lake_boxes = []
for zb in range(-70, 70, 4):
    wet = (G < -1.5) & (dd < 8.0) & (X >= -70) & (X <= -40) & (Z >= zb) & (Z <= zb + 4)  # cove only (not the S2C rim), inside the arena
    if wet.any() and X[wet].max() > X[wet].min():
        lake_boxes.append([float(X[wet].min()), float(zb), float(X[wet].max()), float(zb + 4)])
with open(OUT_ROUTES, "w") as f:
    json.dump(dict(routes=routes, metrics=metrics, lake_boxes=lake_boxes), f, indent=1)
print("F378_METRICS " + json.dumps(metrics))

# ---- preview: hypsometric tint + hillshade + routes, north up ----------------------------------
gz, gx = np.gradient(G, CELL)
shade = np.clip(0.55 + 0.45 * (-gx * 0.6 - gz * 0.6 + 1.0) / np.sqrt(gx ** 2 + gz ** 2 + 1.0) - 0.45, 0.2, 1.0)
tn = np.clip((G + 4.5) / 10.5, 0.0, 1.0)
rgb = np.stack([0.25 + 0.6 * tn, 0.35 + 0.45 * tn, 0.55 - 0.3 * tn], axis=-1) * shade[..., None]
rgb[G < -1.4] = rgb[G < -1.4] * 0.5 + np.array([0.1, 0.25, 0.55]) * 0.5
for r in routes.values():
    pts, _ = densify(r["points"], 0.25)
    for x, z in pts:
        ix, iz = int(round(x - X0)), int(round(z - X0))
        if 0 <= ix < N and 0 <= iz < N:
            rgb[iz, ix] = (0.85, 0.15, 0.1)
S = 3
big = np.kron(rgb, np.ones((S, S, 1)))[::-1]  # Blender images store the bottom row first; north (-Z) on top
img = bpy.data.images.new("preview", big.shape[1], big.shape[0])
img.pixels.foreach_set(np.concatenate([big, np.ones(big.shape[:2] + (1,))], axis=-1).ravel().astype(np.float32))
img.filepath_raw, img.file_format = OUT_PNG, "PNG"
img.save()
