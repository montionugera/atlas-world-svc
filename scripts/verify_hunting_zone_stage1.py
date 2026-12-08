#!/usr/bin/env python3
"""F-373 Stage-1 deterministic hunting-zone oracle (fail-closed, no GPU, no network).

A scene-first zone is a map JSON declaring both `visualScene` (res:// .tscn) and `heightmap` (ALHG v1).
Checks: pair_integrity, alhg_valid, height_parity, anchor_grounding, check_w_clean, nav_connectivity,
sightline_occlusion, gpu_draw_calls, no_hardcoded_zones, legacy_foliage_ban, route_smoothness.
Exit 0 only when every check passes.

  python3 scripts/verify_hunting_zone_stage1.py --all-scene-zones --skip-gpu-probe
  python3 scripts/verify_hunting_zone_stage1.py --map content/maps/<zone>.json --gpu-report <json>
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import struct
import subprocess
import sys
from collections import deque
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CHECKS = ("pair_integrity", "alhg_valid", "height_parity", "anchor_grounding", "check_w_clean",
          "nav_connectivity", "sightline_occlusion", "gpu_draw_calls", "no_hardcoded_zones",
          "legacy_foliage_ban", "route_smoothness")
FLOAT_MAX_M = 0.05
BURIED_MIN_M = -0.60
SKIRT_OFFSET_RANGE = (-0.45, 0.05)
EYE_M = 1.75
FOREGROUND_M = 12.0
OBSTACLE_OCCLUDER_H_M = 2.5
DRAW_CALL_MAX = 350
LOADER_MAX_LOC = 450
DEFAULT_MAX_SLOPE_DEG = 35.0  # server-rs/src/content/map.rs MAX_WALKABLE_SLOPE_DEG
PARITY_POINTS = 1000
PARITY_MAX_DIFF = 0.001
PARITY_FIXTURE = "server-rs/tests/fixtures/alhg_v1_parity.height.bin"
PARITY_GOLDEN = "server-rs/tests/fixtures/alhg_v1_parity.golden.csv"
LOADER_FILES = ("HuntingZoneSceneLoader.cs", "BakedHeightGrid.cs", "ZoneAssetAnchor.cs")
PROXY_AABB = ((-0.3, 0.0, -0.3), (0.3, 0.6, 0.3))  # HuntingZoneSceneLoader.BuildProxy box
STUDIO_CACHE = "res://studio-cache/"
IDENTITY = (((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)), (0.0, 0.0, 0.0))
LEGACY_FOLIAGE = ("env:maro-broadleaf-tree-a", "env:maro-broadleaf-tree-b", "env:maro-apricot-tree-a",
                  "env:maro-apricot-tree-b", "env:maro-blossom-tree-pink", "env:maro-bush-a", "env:maro-bush-b",
                  "env:maro-bush-c")
V3_FOLIAGE = "res://assets/models/env/maro-bell-v3/kit/{maro_hero_tree_emerald,maro_hero_tree_meshy," \
             "maro_hero_tree_blossom,maro_v3_volumetric_bushes}.glb"
PORTAL_RE = re.compile(r"(?:^|[-_:/])(?:toll-arch|archway|gate|portal)$")  # id must END in a portal noun
ROUTE_DEDUP_M = 1e-3
ROUTE_TURN_RULES = ((35.0, 10.0), (55.0, 5.0))  # (max turn deg, longest adjacent segment m) before a corner fails


class CheckFail(Exception):
    pass


# ---- ALHG v1 ---------------------------------------------------------------------------------

@dataclass(frozen=True)
class Grid:
    x0: float
    z0: float
    cell: float
    nx: int
    nz: int
    h: tuple


def parse_alhg(data: bytes) -> Grid:
    if len(data) < 28:
        raise CheckFail(f"ALHG truncated header ({len(data)} < 28 bytes)")
    if data[:4] != b"ALHG":
        raise CheckFail("ALHG bad magic")
    version, flags = struct.unpack_from("<HH", data, 4)
    if version != 1 or flags != 0:
        raise CheckFail(f"ALHG version={version} flags={flags} (expected 1, 0)")
    x0, z0, cell = struct.unpack_from("<fff", data, 8)
    nx, nz = struct.unpack_from("<II", data, 20)
    if not (math.isfinite(x0) and math.isfinite(z0)):
        raise CheckFail("ALHG origin not finite")
    if not (math.isfinite(cell) and cell > 0):
        raise CheckFail(f"ALHG cell={cell} must be finite and > 0")
    if nx < 2 or nz < 2:
        raise CheckFail(f"ALHG grid {nx}x{nz} smaller than 2x2")
    if len(data) != 28 + 4 * nx * nz:
        raise CheckFail(f"ALHG byte length {len(data)} != {28 + 4 * nx * nz}")
    h = struct.unpack_from(f"<{nx * nz}f", data, 28)
    bad = next((i for i, v in enumerate(h) if not math.isfinite(v)), None)
    if bad is not None:
        raise CheckFail(f"ALHG height[{bad}] not finite")
    return Grid(x0, z0, cell, nx, nz, h)


def sample(g: Grid, wx: float, wz: float) -> float:
    """Mirrors BakedHeightGrid.Sample / server-rs: clamp, then the u+v<=1 barycentric split."""
    fx = min(max((wx - g.x0) / g.cell, 0.0), g.nx - 1.0)
    fz = min(max((wz - g.z0) / g.cell, 0.0), g.nz - 1.0)
    ix = min(math.floor(fx), g.nx - 2)
    iz = min(math.floor(fz), g.nz - 2)
    u, v = fx - ix, fz - iz
    h00, h10 = g.h[iz * g.nx + ix], g.h[iz * g.nx + ix + 1]
    h01, h11 = g.h[(iz + 1) * g.nx + ix], g.h[(iz + 1) * g.nx + ix + 1]
    if u + v <= 1.0:
        return h00 + u * (h10 - h00) + v * (h01 - h00)
    return h11 + (1.0 - u) * (h01 - h11) + (1.0 - v) * (h10 - h11)


# ---- transforms ------------------------------------------------------------------------------

def compose(a, b):
    (ra, _), (rb, ob) = a, b
    rot = tuple(tuple(sum(ra[i][k] * rb[k][j] for k in range(3)) for j in range(3)) for i in range(3))
    return rot, apply(a, ob)


def apply(xf, p):
    r, o = xf
    return tuple(sum(r[i][k] * p[k] for k in range(3)) + o[i] for i in range(3))


def aabb_of(xf, lo, hi):
    pts = [apply(xf, (x, y, z)) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    return tuple(min(p[i] for p in pts) for i in range(3)), tuple(max(p[i] for p in pts) for i in range(3))


# ---- .tscn ------------------------------------------------------------------------------------

HEADER_RE = re.compile(r"^\[(\w+)(.*)\]\s*$")
ATTR_RE = re.compile(r'(\w+)=("(?:[^"\\]|\\.)*"|\w+\([^)]*\)|[^\s\]]+)')
PROP_RE = re.compile(r"^([\w/]+)\s*=\s*(.+?)\s*$")
EXT_REF_RE = re.compile(r'ExtResource\(\s*"([^"]+)"\s*\)')


def res_to_path(repo: Path, res: str) -> Path:
    if not res.startswith("res://"):
        raise CheckFail(f"'{res}' is not a res:// path")
    return repo / "game-client" / res[len("res://"):]


def parse_tscn(path: Path):
    ext, nodes, cur = {}, [], None
    for line in path.read_text(encoding="utf-8").splitlines():
        m = HEADER_RE.match(line)
        if m:
            attrs = {k: v.strip('"') for k, v in ATTR_RE.findall(m.group(2))}
            cur = None
            if m.group(1) == "ext_resource":
                ext[attrs.get("id", "")] = attrs.get("path", "")
            elif m.group(1) == "node":
                cur = {"attrs": attrs, "props": {}}
                nodes.append(cur)
            continue
        if cur is not None and (p := PROP_RE.match(line)):
            cur["props"][p.group(1)] = p.group(2)
    return ext, nodes


def parse_transform(raw: str | None):
    if raw is None:
        return None
    if v := re.fullmatch(r"Vector3\(([^)]*)\)", raw):
        nums = [float(x) for x in v.group(1).split(",")]
        if len(nums) != 3 or not all(math.isfinite(n) for n in nums):
            raise CheckFail(f"unparseable position {raw!r}")
        return IDENTITY[0], tuple(nums)
    m = re.fullmatch(r"Transform3D\(([^)]*)\)", raw)
    nums = [float(x) for x in m.group(1).split(",")] if m else []
    if len(nums) != 12 or not all(math.isfinite(n) for n in nums):
        raise CheckFail(f"unparseable transform {raw!r}")
    return (tuple(nums[0:3]), tuple(nums[3:6]), tuple(nums[6:9])), tuple(nums[9:12])


@dataclass
class SceneWalk:
    anchors: list = field(default_factory=list)
    files: set = field(default_factory=set)


def ext_id(raw: str | None) -> str | None:
    m = EXT_REF_RE.search(raw or "")
    return m.group(1) if m else None


def walk_tres(repo: Path, res: str, acc: SceneWalk):
    """Adds a .tres and every .tres it references (recursively) to acc.files for Check-W."""
    path = res_to_path(repo, res)
    if path in acc.files:
        return
    acc.files.add(path)
    if path.is_file():
        for rpath in parse_tscn(path)[0].values():
            if rpath.endswith(".tres"):
                walk_tres(repo, rpath, acc)


def walk_scene(repo: Path, res: str, parent_xf, root_xf_override, root_props, acc: SceneWalk, stack=()):
    """Collects every ZoneAssetAnchor across instanced .tscn sub-scenes with composed world transforms.
    Returns the scene root's world transform."""
    # shortcut: editable-children overrides (nodes re-parented into an instance) are skipped; add when a zone uses them.
    if res in stack:
        raise CheckFail(f"instance cycle via {res}")
    path = res_to_path(repo, res)
    if not path.is_file():
        raise CheckFail(f"scene {res} missing ({path})")
    acc.files.add(path)
    ext, nodes = parse_tscn(path)
    if not nodes:
        raise CheckFail(f"scene {res} has no nodes")
    for rpath in ext.values():
        if rpath.endswith(".tres"):
            walk_tres(repo, rpath, acc)
    world, root_world = {}, None
    for n in nodes:
        a, props = n["attrs"], dict(n["props"])
        parent = a.get("parent")
        # shortcut: a bare position (no transform) ignores rotation/scale keys; Godot writes transform when those are set.
        local = parse_transform(props.get("transform") or props.get("position"))
        if parent is None:
            props.update(root_props)
            local = root_xf_override or local
            base, npath = parent_xf, "."
        elif parent in world:
            base, npath = world[parent], a["name"] if parent == "." else f"{parent}/{a['name']}"
        else:
            continue
        inst = ext.get(ext_id(a.get("instance")) or "", "")
        if inst.endswith(".tscn"):
            world[npath] = walk_scene(repo, inst, base, local, n["props"] if parent is not None else {},
                                      acc, stack + (res,))
        else:
            world[npath] = compose(base, local or IDENTITY)
            script = ext.get(ext_id(props.get("script")) or "", "")
            if a.get("type") == "ZoneAssetAnchor" or script.endswith("/ZoneAssetAnchor.cs"):
                acc.anchors.append({"scene": res, "node": npath, "xf": world[npath], "props": props})
        if parent is None:
            root_world = world[npath]
    return root_world


def anchor_props(props: dict):
    def num(key, default):
        try:
            v = float(props.get(key, default))
        except ValueError as e:
            raise CheckFail(f"{key}={props.get(key)!r} not a number") from e
        if not math.isfinite(v):
            raise CheckFail(f"{key} not finite")
        return v
    snap = props.get("SnapToTerrain", "true").strip().lower() != "false"
    return snap, num("TerrainOffsetY", 0.0), num("UniformScale", 1.0), props.get("ManifestId", '""').strip('"')


# ---- GLB bounds ---------------------------------------------------------------------------------

def glb_local_aabb(path: Path):
    data = path.read_bytes()
    if data[:4] != b"glTF" or len(data) < 20 or data[16:20] != b"JSON":
        raise CheckFail(f"{path} is not a GLB")
    (jlen,) = struct.unpack_from("<I", data, 12)
    doc = json.loads(data[20:20 + jlen])
    nodes, meshes, acc = doc.get("nodes", []), doc.get("meshes", []), doc.get("accessors", [])
    scene = doc.get("scenes", [{}])[doc.get("scene", 0)]
    lo, hi = [math.inf] * 3, [-math.inf] * 3

    def node_xf(n):
        if "matrix" in n:
            m = n["matrix"]
            return tuple(tuple(m[j * 4 + i] for j in range(3)) for i in range(3)), (m[12], m[13], m[14])
        x, y, z, w = n.get("rotation", (0, 0, 0, 1))
        s = n.get("scale", (1, 1, 1))
        r = ((1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)),
             (2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)),
             (2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)))
        return tuple(tuple(r[i][j] * s[j] for j in range(3)) for i in range(3)), tuple(n.get("translation", (0, 0, 0)))

    todo = [(i, IDENTITY) for i in scene.get("nodes", range(len(nodes)))]
    while todo:
        i, parent = todo.pop()
        n = nodes[i]
        xf = compose(parent, node_xf(n))
        if "mesh" in n:
            for prim in meshes[n["mesh"]].get("primitives", []):
                a = acc[prim["attributes"]["POSITION"]]
                plo, phi = aabb_of(xf, a["min"], a["max"])
                lo, hi = [min(lo[k], plo[k]) for k in range(3)], [max(hi[k], phi[k]) for k in range(3)]
        todo.extend((c, xf) for c in n.get("children", []))
    if not math.isfinite(lo[0]):
        raise CheckFail(f"{path} has no mesh bounds")
    return tuple(lo), tuple(hi)


def anchor_local_aabb(repo: Path, manifest: dict, manifest_id: str):
    """Bounds of what the loader instantiates: the manifest GLB, else its 0.6 m debug proxy."""
    # shortcut: a manifest GLB absent on disk (pull-only, not pulled) uses proxy bounds; strictness needs a pulled cache.
    scene = manifest_id.split("#")[0] if manifest_id.startswith("res://") \
        else manifest.get(manifest_id, {}).get("scene", "")
    if scene.endswith(".glb"):
        path = res_to_path(repo, scene)
        if path.is_file():
            return glb_local_aabb(path), "glb"
    return PROXY_AABB, "proxy"


# ---- checks -----------------------------------------------------------------------------------

def check_pair_integrity(docs: dict) -> str:
    half = [f"{mid} ({'visualScene' if d.get('visualScene') else 'heightmap'} only)"
            for mid, (d, _) in docs.items() if bool(d.get("visualScene")) != bool(d.get("heightmap"))]
    if half:
        raise CheckFail("maps must declare both visualScene and heightmap or neither: " + ", ".join(half))
    return f"{len(docs)} maps paired"


def check_height_parity(repo: Path, skip_godot_run: bool) -> str:
    if not skip_godot_run:
        r = subprocess.run([str(repo / "scripts/godot-verify.sh"), "ATLAS_VERIFY_HEIGHTGRID",
                            r"^\[HeightGridVerify\] RESULT: PASS$"], capture_output=True, text=True, check=False)
        if r.returncode != 0 or not re.search(r"^\[HeightGridVerify\] RESULT: PASS$", r.stdout, re.MULTILINE):
            raise CheckFail(f"ATLAS_VERIFY_HEIGHTGRID failed (exit {r.returncode}): {r.stdout[-400:]}")
        return "ATLAS_VERIFY_HEIGHTGRID RESULT: PASS"
    grid = parse_alhg((repo / PARITY_FIXTURE).read_bytes())
    with (repo / PARITY_GOLDEN).open(newline="") as f:
        rows = list(csv.DictReader(f))
    diffs = [abs(sample(grid, float(r["wx"]), float(r["wz"])) - float(r["y"])) for r in rows]
    worst = max(diffs, default=math.inf)
    if len(rows) != PARITY_POINTS or not worst <= PARITY_MAX_DIFF:
        raise CheckFail(f"points={len(rows)} max_abs_diff={worst} (need {PARITY_POINTS}, <= {PARITY_MAX_DIFF})")
    return f"points={len(rows)} max_abs_diff={worst:.3g}"


def check_anchor_grounding(grid: Grid, anchors: list) -> str:
    if not anchors:
        raise CheckFail("0 ZoneAssetAnchor nodes in the scene (empty scene cannot pass)")
    bad, distant = [], 0
    x_max, z_max = grid.x0 + (grid.nx - 1) * grid.cell, grid.z0 + (grid.nz - 1) * grid.cell
    for a in anchors:
        snap, off, _, _ = anchor_props(a["props"])
        x, y, z = a["xf"][1]
        if not snap and not (grid.x0 <= x <= x_max and grid.z0 <= z <= z_max):
            distant += 1
            continue
        dy = off if snap else y - sample(grid, x, z)
        lo, hi = SKIRT_OFFSET_RANGE if snap else (BURIED_MIN_M, FLOAT_MAX_M)
        if dy > hi:
            bad.append(f"floating {a['scene']}:{a['node']} dy={dy:+.2f}")
        elif dy < lo:
            bad.append(f"buried {a['scene']}:{a['node']} dy={dy:+.2f}")
    if bad:
        raise CheckFail("; ".join(bad))
    if distant == len(anchors):
        raise CheckFail(f"0 in-grid anchors ({distant} distant backdrops only)")
    return f"{len(anchors) - distant} anchors grounded distant_backdrops={distant}"


def check_w_clean(visual_scene: str, files: set) -> str:
    leaks = [str(p) for p in sorted(files) if STUDIO_CACHE in p.read_text(encoding="utf-8", errors="replace")]
    if visual_scene.startswith(STUDIO_CACHE):
        leaks.insert(0, visual_scene)
    if leaks:
        raise CheckFail(f"{STUDIO_CACHE} referenced by: " + ", ".join(leaks))
    return f"{len(files)} scene/resource files clean"


def obstacle_boxes(doc: dict):
    """staticObstacles live in [0..width, 0..height] server space; recentre to centred world XZ."""
    cx, cz = float(doc["width"]) / 2, float(doc["height"]) / 2
    return [(o.get("id", "?"), o["min_x"] - cx, o["min_y"] - cz, o["max_x"] - cx, o["max_y"] - cz)
            for o in doc.get("staticObstacles", [])]


def spawn_world(doc: dict):
    sp = doc.get("playerSpawn")
    if not isinstance(sp, dict):
        raise CheckFail("map has no playerSpawn")
    return float(sp["x"]) - float(doc["width"]) / 2, float(sp["y"]) - float(doc["height"]) / 2


def point_world(doc: dict, p: dict):
    """landmarks/exits: {x, z} is centred world, {x, y} is server space like playerSpawn."""
    if "z" in p:
        return float(p["x"]), float(p["z"])
    return float(p["x"]) - float(doc["width"]) / 2, float(p["y"]) - float(doc["height"]) / 2


def seg_dist(px, pz, ax, az, bx, bz):
    dx, dz = bx - ax, bz - az
    t = 0.0 if dx == dz == 0 else max(0.0, min(1.0, ((px - ax) * dx + (pz - az) * dz) / (dx * dx + dz * dz)))
    return math.hypot(px - ax - t * dx, pz - az - t * dz)


def check_nav(grid: Grid, doc: dict) -> str:
    g = grid
    blocked = bytearray(g.nx * g.nz)
    pad = g.cell / 2
    for _, x0, z0, x1, z1 in obstacle_boxes(doc):
        i0, i1 = max(0, math.ceil((x0 - pad - g.x0) / g.cell)), min(g.nx - 1, math.floor((x1 + pad - g.x0) / g.cell))
        j0, j1 = max(0, math.ceil((z0 - pad - g.z0) / g.cell)), min(g.nz - 1, math.floor((z1 + pad - g.z0) / g.cell))
        for j in range(j0, j1 + 1):
            for i in range(i0, i1 + 1):
                blocked[j * g.nx + i] = 1
    palettes = doc.get("groundPalettes", {})

    def slope_of(gid):
        return float(palettes.get(gid, {}).get("maxSlopeDeg", DEFAULT_MAX_SLOPE_DEG))

    limit = [slope_of(doc.get("baseGroundId"))] * (g.nx * g.nz)
    routes = doc.get("routes", [])
    for r in routes:
        if r.get("groundId") not in palettes:
            continue
        lim, half, pts = slope_of(r["groundId"]), float(r.get("width", 0)) / 2, r.get("points", [])
        for (ax, az), (bx, bz) in pairwise(pts):
            for j in range(g.nz):
                z = g.z0 + j * g.cell
                if z < min(az, bz) - half or z > max(az, bz) + half:
                    continue
                for i in range(g.nx):
                    if seg_dist(g.x0 + i * g.cell, z, ax, az, bx, bz) <= half:
                        limit[j * g.nx + i] = lim

    def node(x, z):
        i, j = round((x - g.x0) / g.cell), round((z - g.z0) / g.cell)
        return (i, j) if 0 <= i < g.nx and 0 <= j < g.nz else None

    sx, sz = spawn_world(doc)
    start = node(sx, sz)
    if start is None or blocked[start[1] * g.nx + start[0]]:
        raise CheckFail(f"playerSpawn world ({sx:.1f}, {sz:.1f}) is off-grid or inside an obstacle")
    seen = bytearray(g.nx * g.nz)
    seen[start[1] * g.nx + start[0]] = 1
    q = deque([start])
    while q:
        i, j = q.popleft()
        h0 = g.h[j * g.nx + i]
        for ni, nj in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
            k = nj * g.nx + ni
            if not (0 <= ni < g.nx and 0 <= nj < g.nz) or seen[k] or blocked[k]:
                continue
            if math.degrees(math.atan2(abs(g.h[k] - h0), g.cell)) > limit[k]:
                continue
            seen[k] = 1
            q.append((ni, nj))

    targets = [(f"route:{r.get('id')}[{n}]", float(p[0]), float(p[1]), max(float(r.get("width", 0)) / 2, g.cell))
               for r in routes for n, p in enumerate(r.get("points", []))]
    targets += [(f"{key}:{p.get('id', n)}", *point_world(doc, p), g.cell)
                for key in ("landmarks", "exits") for n, p in enumerate(doc.get(key) or [])]
    resolved, unreachable, off_grid = 0, [], []
    for label, tx, tz, radius in targets:
        if node(tx, tz) is None:
            off_grid.append(label)
            continue
        resolved += 1
        reach = int(radius / g.cell)
        ci, cj = node(tx, tz)
        near = [(ci + di, cj + dj) for di in range(-reach, reach + 1) for dj in range(-reach, reach + 1)
                if 0 <= ci + di < g.nx and 0 <= cj + dj < g.nz]
        if not any(seen[j * g.nx + i] for i, j in near):
            unreachable.append(label)
    if resolved == 0:
        raise CheckFail("0 nav targets resolve on the heightgrid (routes/landmarks/exits)")
    if off_grid:
        raise CheckFail(f"{len(off_grid)} nav targets off the heightgrid: " + ", ".join(off_grid[:12]))
    if unreachable:
        raise CheckFail(f"{len(unreachable)}/{resolved} nav targets unreachable from playerSpawn: "
                        + ", ".join(unreachable[:12]))
    return f"{resolved} targets reachable"


def ray_hit_t(o, d, lo, hi):
    tmin, tmax = -math.inf, math.inf
    for k in range(3):
        if abs(d[k]) < 1e-12:
            if not lo[k] <= o[k] <= hi[k]:
                return None
            continue
        t1, t2 = (lo[k] - o[k]) / d[k], (hi[k] - o[k]) / d[k]
        tmin, tmax = max(tmin, min(t1, t2)), min(tmax, max(t1, t2))
    return max(tmin, 0.0) if tmin <= tmax and tmax >= 0 else None


def is_walk_through(manifest_id: str) -> bool:
    """Only ids ending in a walk-through portal noun: env:maro-retaining-wall-arch and env:maro-gate-tower stay solid."""
    # shortcut: no WalkThrough export exists on ZoneAssetAnchor.cs; honour one here only once Godot reads it too.
    stem = manifest_id.split("#")[0].rsplit("/", 1)[-1].removesuffix(".glb").lower()
    return bool(PORTAL_RE.search(stem)) and "wall" not in manifest_id.lower()


def check_sightline(grid: Grid, doc: dict, anchors: list, repo: Path, manifest: dict) -> str:
    occluders = []
    for oid, x0, z0, x1, z1 in obstacle_boxes(doc):
        base = sample(grid, (x0 + x1) / 2, (z0 + z1) / 2)
        occluders.append((f"obstacle:{oid}", (x0, base, z0), (x1, base + OBSTACLE_OCCLUDER_H_M, z1)))
    proxies = portals = 0
    for a in anchors:
        snap, off, scale, mid = anchor_props(a["props"])
        if is_walk_through(mid):
            portals += 1
            continue
        (lo, hi), kind = anchor_local_aabb(repo, manifest, mid)
        proxies += kind == "proxy"
        r, (x, y, z) = a["xf"]
        if snap:
            y = sample(grid, x, z) + off
        box = aabb_of((r, (x, y, z)), tuple(v * scale for v in lo), tuple(v * scale for v in hi))
        occluders.append((f"anchor:{a['scene']}:{a['node']}", *box))

    sx, sz = spawn_world(doc)
    eye = (sx, sample(grid, sx, sz) + EYE_M, sz)
    targets = [(f"route:{r.get('id')}", float(r["points"][-1][0]), float(r["points"][-1][1]))
               for r in doc.get("routes", []) if r.get("points")]
    targets += [(f"landmark:{p.get('id', n)}", *point_world(doc, p)) for n, p in enumerate(doc.get("landmarks") or [])]
    count, blocked = 0, []
    for label, tx, tz in targets:
        tgt = (tx, sample(grid, tx, tz) + EYE_M, tz)
        d = tuple(tgt[k] - eye[k] for k in range(3))
        dist = math.sqrt(sum(c * c for c in d))
        if dist < 1.0:
            continue
        count += 1
        for name, lo, hi in occluders:
            if all(lo[k] <= tgt[k] <= hi[k] for k in range(3)):
                continue
            t = ray_hit_t(eye, d, lo, hi)
            if t is not None and t < 1.0 and t * dist <= FOREGROUND_M:
                blocked.append(f"{label} by {name} at {t * dist:.1f} m")
                break
    if count == 0:
        raise CheckFail("ray_targets_count=0 (no route ends or landmarks to sight)")
    if blocked:
        raise CheckFail("foreground occluder blocks eye-level sightline: " + "; ".join(blocked))
    return f"ray_targets_count={count} occluders={len(occluders)} proxy_bounds={proxies} portals={portals}"


def check_gpu(report_path: Path | None, map_id: str) -> str:
    if report_path is None:
        raise CheckFail("no --gpu-report (pass --skip-gpu-probe only in headless CI)")
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise CheckFail(f"gpu report unreadable: {e}") from e
    if not isinstance(report, dict):
        raise CheckFail("gpu report is not a JSON object")
    zones = report.get("zones")
    if "zones" in report and not isinstance(zones, dict):
        raise CheckFail(f"gpu report zones={zones!r} is not an object")
    entry = report if zones is None else zones.get(map_id)
    dc = entry.get("draw_calls") if isinstance(entry, dict) else None
    if isinstance(dc, bool) or not isinstance(dc, int):
        raise CheckFail(f"gpu report has no integer draw_calls for {map_id}")
    if dc <= 0:
        raise CheckFail(f"draw_calls={dc} <= 0 (dummy renderer, not a real GPU viewport)")
    if dc > DRAW_CALL_MAX:
        raise CheckFail(f"draw_calls={dc} > {DRAW_CALL_MAX}")
    return f"draw_calls={dc}"


def check_legacy_foliage_ban(anchors: list, files: set, manifest: dict) -> str:
    banned = set(LEGACY_FOLIAGE) | {manifest[k]["scene"] for k in LEGACY_FOLIAGE if manifest.get(k, {}).get("scene")}
    hits = [f"{a['scene']}:{a['node']} ManifestId={mid}" for a in anchors
            if (mid := anchor_props(a["props"])[3]) in banned or mid.split("#")[0] in banned]
    for path in sorted(files):
        hits += [f"{path} ext_resource {r}" for r in parse_tscn(path)[0].values() if r.split("#")[0] in banned]
        text = path.read_text(encoding="utf-8")
        hits += [f"{path} string {k}" for k in LEGACY_FOLIAGE if f'"{k}"' in text]
    if hits:
        raise CheckFail(f"{len(hits)} legacy pre-v3 foliage refs: " + "; ".join(hits[:12]) + f"; replace with {V3_FOLIAGE}")
    return f"{len(anchors)} anchors, {len(files)} files free of {len(banned)} legacy foliage keys/paths"


def check_route_smoothness(doc: dict) -> str:
    bad, vertices = [], 0
    routes = doc.get("routes", [])
    for r in routes:
        pts = []
        for n, p in enumerate(r.get("points", [])):
            x, z = float(p[0]), float(p[1])
            if not (math.isfinite(x) and math.isfinite(z)):
                raise CheckFail(f"route {r.get('id')}[{n}] point not finite")
            if not pts or math.hypot(x - pts[-1][0], z - pts[-1][1]) >= ROUTE_DEDUP_M:
                pts.append((x, z, n))
        for (ax, az, _), (bx, bz, n), (cx, cz, _) in zip(pts, pts[1:], pts[2:]):
            vertices += 1
            l1, l2 = math.hypot(bx - ax, bz - az), math.hypot(cx - bx, cz - bz)
            cos = ((bx - ax) * (cx - bx) + (bz - az) * (cz - bz)) / (l1 * l2)
            theta = math.degrees(math.acos(max(-1.0, min(1.0, cos))))
            if any(theta > deg and max(l1, l2) > seg for deg, seg in ROUTE_TURN_RULES):
                bad.append(f"{r.get('id')}[{n}] theta={theta:.1f}deg len_prev={l1:.1f}m len_next={l2:.1f}m")
    if bad:
        raise CheckFail(f"{len(bad)} angular route corners (subdivide into a curve): " + "; ".join(bad[:12]))
    return f"{len(routes)} routes, {vertices} interior vertices smooth"


def check_no_hardcoded_zones(src_dir: Path, map_ids: list) -> str:
    hits = []
    for name in LOADER_FILES:
        path = src_dir / name
        if not path.is_file():
            raise CheckFail(f"{path} missing")
        text = path.read_text(encoding="utf-8")
        if name == "HuntingZoneSceneLoader.cs" and (loc := len(text.splitlines())) > LOADER_MAX_LOC:
            hits.append(f"{name} {loc} LOC > {LOADER_MAX_LOC}")
        hits += [f"{name}: '{mid}'" for mid in map_ids if re.search(rf"(?<![\w-]){re.escape(mid)}(?![\w-])", text)]
    if hits:
        raise CheckFail("; ".join(hits))
    return f"{len(LOADER_FILES)} loader files, {len(map_ids)} zone ids clean"


# ---- driver -----------------------------------------------------------------------------------

def run_check(out: dict, name: str, fn, *args):
    try:
        out[name] = {"ok": True, "detail": fn(*args)}
    except CheckFail as e:
        out[name] = {"ok": False, "detail": str(e)}
    except (OSError, KeyError, TypeError, ValueError, IndexError, AttributeError, struct.error) as e:
        out[name] = {"ok": False, "detail": f"{type(e).__name__}: {e}"}


def load_maps(paths) -> dict:
    docs = {}
    for p in paths:
        doc = json.loads(Path(p).read_text(encoding="utf-8"))
        docs[doc.get("mapId") or Path(p).stem] = (doc, Path(p))
    return docs


def verify_zone(repo: Path, map_id: str, doc: dict, manifest: dict, gpu_report, skip_gpu: bool) -> dict:
    checks: dict = {}
    grid_box: list = []

    def alhg():
        hm = repo / doc["heightmap"]
        if not hm.is_file():
            raise CheckFail(f"heightmap {doc['heightmap']} missing")
        grid_box.append(parse_alhg(hm.read_bytes()))
        g = grid_box[0]
        return f"{g.nx}x{g.nz} cell={g.cell}"

    run_check(checks, "alhg_valid", alhg)
    walk = SceneWalk()
    def scene_parse():
        root = walk_scene(repo, doc["visualScene"], IDENTITY, None, {}, walk)
        if biome := str(doc.get("biomeId") or "").strip().removeprefix("biome_"):  # BiomeKit.ResourcePathFor
            walk_tres(repo, f"res://assets/biomes/{biome}/biome_{biome}.tres", walk)
        return f"root={root[1]}"

    run_check(checks, "scene_parse", scene_parse)
    grid = grid_box[0] if grid_box else None
    parsed = checks["scene_parse"]["ok"]
    for name, fn, needs in (
        ("anchor_grounding", lambda: check_anchor_grounding(grid, walk.anchors), (grid, parsed)),
        ("check_w_clean", lambda: check_w_clean(doc["visualScene"], walk.files), (parsed,)),
        ("nav_connectivity", lambda: check_nav(grid, doc), (grid,)),
        ("sightline_occlusion", lambda: check_sightline(grid, doc, walk.anchors, repo, manifest), (grid, parsed)),
        ("legacy_foliage_ban", lambda: check_legacy_foliage_ban(walk.anchors, walk.files, manifest), (parsed,)),
    ):
        if all(needs):
            run_check(checks, name, fn)
        else:
            checks[name] = {"ok": False, "detail": "blocked: heightmap or visualScene failed to load"}
    run_check(checks, "route_smoothness", check_route_smoothness, doc)
    if skip_gpu:
        checks["gpu_draw_calls"] = {"ok": True, "detail": "skipped (--skip-gpu-probe)", "skipped": True}
    else:
        run_check(checks, "gpu_draw_calls", check_gpu, gpu_report, map_id)
    return checks


def run(repo: Path, map_paths=None, all_scene_zones=False, gpu_report=None, skip_gpu=False, skip_godot_run=False) -> dict:
    maps_dir = repo / "content/maps"
    all_ids = sorted(load_maps(sorted(maps_dir.glob("*.json"))).keys())
    docs = load_maps(sorted(p for p in maps_dir.glob("*.json") if not p.name.startswith("_"))) if all_scene_zones \
        else load_maps(map_paths or [])
    report = {"global": {}, "zones": {}}
    run_check(report["global"], "pair_integrity", check_pair_integrity, docs)
    run_check(report["global"], "height_parity", check_height_parity, repo, skip_godot_run)
    run_check(report["global"], "no_hardcoded_zones", check_no_hardcoded_zones,
              repo / "game-client/src/World", [i for i in all_ids if not i.startswith("_")])
    manifest_path = repo / "game-client/assets/manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")).get("entries", {}) if manifest_path.is_file() else {}
    for map_id, (doc, path) in docs.items():
        if doc.get("visualScene") and doc.get("heightmap"):
            report["zones"][map_id] = verify_zone(repo, map_id, doc, manifest, gpu_report, skip_gpu)
        elif not all_scene_zones:
            report["zones"][map_id] = {"scene_first": {"ok": False, "detail": f"{path} declares no visualScene+heightmap"}}
    results = list(report["global"].values()) + [c for z in report["zones"].values() for c in z.values()]
    report["ok"] = all(c["ok"] for c in results)
    report["scene_zones"] = len(report["zones"])
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--map", action="append", type=Path, help="map JSON to verify (repeatable)")
    mode.add_argument("--all-scene-zones", action="store_true", help="every content/maps/*.json declaring a scene")
    ap.add_argument("--json-out", type=Path)
    ap.add_argument("--gpu-report", type=Path, help="real-GPU render report JSON with draw_calls")
    ap.add_argument("--skip-gpu-probe", action="store_true", help="headless CI: no GPU report available")
    ap.add_argument("--skip-godot-run", action="store_true",
                    help="height_parity from the golden CSV in Python instead of ATLAS_VERIFY_HEIGHTGRID")
    ap.add_argument("--repo", type=Path, default=REPO, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    report = run(args.repo, args.map, args.all_scene_zones, args.gpu_report, args.skip_gpu_probe, args.skip_godot_run)
    for scope, checks in [("global", report["global"])] + list(report["zones"].items()):
        for name, c in checks.items():
            print(f"[Stage1] {scope} {name}: {'PASS' if c['ok'] else 'FAIL'} {c['detail']}")
    if args.json_out:
        args.json_out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"[Stage1] scene_zones={report['scene_zones']} RESULT: {'PASS' if report['ok'] else 'FAIL'}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
