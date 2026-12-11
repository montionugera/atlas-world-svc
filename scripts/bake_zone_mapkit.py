#!/usr/bin/env python3
"""Offline mapkit baker and linter (MK-G2..MK-G5). Schema checks (MK-G1) live in check_content.mjs.

content/mapkit/plans/<mapId>.plan.json -> content/maps/<mapId>.{json,height.bin} + game-client/scenes/zones/<mapId>.tscn
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_hunting_zone_stage1 import CheckFail, Grid, parse_alhg, surface_at, surface_y, walk_y

REPO = Path(__file__).resolve().parents[1]
CELL_M, CHUNK_M, LEVEL_M, SAMPLE_M = 4, 64, 0.20, 1.0
NON_SOLID_OK = ("ground_cover", "flora_soft", "decal")
NO_EXCLUSION = ("ground_cover", "flora_soft")
GROUND_HEIGHT_CLASSES = ("container", "furniture")
CORRIDOR_MIN_M = 3.2
PARAPET_MIN_HEIGHT_M, PARAPET_MIN_THICK_M = 1.0, 0.45
PROBE_M = 0.1
EPS = 1e-6
SIDES = ("E", "N", "W", "S")  # counter-clockwise, the order a +90 deg yaw advances through
STEP = {"N": (0, -1), "S": (0, 1), "E": (1, 0), "W": (-1, 0)}
OPPOSITE = {"N": "S", "S": "N", "E": "W", "W": "E"}
ASCEND = ("+X", "-Z", "-X", "+Z")  # same cycle as SIDES


def num(v: float):
    return round(float(v), 6) + 0.0


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_kit(repo: Path) -> dict:
    root = repo / "content/mapkit"
    modules = {}
    for path in sorted((root / "modules").glob("*.json")):
        m = load_json(path)
        if m["id"] in modules:
            raise CheckFail(f"MK-G1: duplicate module id '{m['id']}'")
        modules[m["id"]] = m
    boundary = root / "boundary-sockets.json"
    return {
        "modules": modules,
        "contract": load_json(root / "walkable-contract.json"),
        "sockets": load_json(root / "socket-types.json"),
        "boundary": {b["id"]: b for b in (load_json(boundary) if boundary.is_file() else [])},
    }


# ---- placement geometry -----------------------------------------------------------------------

def rotate(x: float, z: float, rotation: int):
    for _ in range(rotation // 90):
        x, z = z, -x
    return x, z


def footprint(module: dict, rotation: int):
    w, h = module.get("footprintCells", (1, 1))
    return (h, w) if rotation % 180 else (w, h)


def centre_of(plan: dict, module: dict, pl: dict):
    ox, oz = plan["worldGrid"]["originWorld"]
    w, h = footprint(module, pl["rotation"])
    off = pl.get("offsetM", (0.0, 0.0))
    return ox + (pl["cell"][0] + w / 2) * CELL_M + off[0], oz + (pl["cell"][1] + h / 2) * CELL_M + off[1]


def world_rect(centre, rotation: int, x0: float, z0: float, x1: float, z1: float):
    ax, az = rotate(x0, z0, rotation)
    bx, bz = rotate(x1, z1, rotation)
    return (num(centre[0] + min(ax, bx)), num(centre[1] + min(az, bz)),
            num(centre[0] + max(ax, bx)), num(centre[1] + max(az, bz)))


def level_y(grid_def: dict, level: int) -> float:
    return num(grid_def["baseLevelY"] + level * LEVEL_M)


def socket_pose(plan: dict, module: dict, pl: dict, sock: dict):
    """World cell and side of a module-local socket after placement."""
    w, h = module.get("footprintCells", (1, 1))
    lx, lz = (sock["cell"][0] + 0.5 - w / 2) * CELL_M, (sock["cell"][1] + 0.5 - h / 2) * CELL_M
    cx, cz = centre_of(plan, module, pl)
    rx, rz = rotate(lx, lz, pl["rotation"])
    ox, oz = plan["worldGrid"]["originWorld"]
    cell = (math.floor((cx + rx - ox) / CELL_M), math.floor((cz + rz - oz) / CELL_M))
    return cell, SIDES[(SIDES.index(sock["side"]) + pl["rotation"] // 90) % 4]


def cells_of(module: dict, pl: dict):
    w, h = footprint(module, pl["rotation"])
    return [(pl["cell"][0] + i, pl["cell"][1] + j) for j in range(h) for i in range(w)]


# ---- terrain ----------------------------------------------------------------------------------

def lattice(seed: int, i: int, j: int) -> float:
    digest = hashlib.sha256(f"{seed}:{i}:{j}".encode()).digest()
    return int.from_bytes(digest[:4], "little") / 0xFFFFFFFF


def noise(seed: int, x: float, z: float) -> float:
    i, j = math.floor(x), math.floor(z)
    u, v = x - i, z - j
    u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
    top = lattice(seed, i, j) * (1 - u) + lattice(seed, i + 1, j) * u
    bottom = lattice(seed, i, j + 1) * (1 - u) + lattice(seed, i + 1, j + 1) * u
    return (top * (1 - v) + bottom * v) * 2 - 1


def base_heights(repo: Path, plan: dict, nx: int, nz: int) -> list:
    grid_def, terrain = plan["worldGrid"], plan["terrain"]
    ox, oz = grid_def["originWorld"]
    if terrain["source"] == "file":
        path = (repo / terrain["path"]).resolve()
        if not path.is_relative_to(repo.resolve()):
            raise CheckFail(f"MK-G2: terrain path '{terrain['path']}' leaves the repo")
        src = parse_alhg(path.read_bytes())
        if (src.x0, src.z0, src.cell, src.nx, src.nz) != (ox, oz, SAMPLE_M, nx, nz):
            raise CheckFail(f"MK-G2: terrain file header does not match the {nx}x{nz} map grid")
        return list(src.h)
    amp, scale = terrain.get("amplitudeM", 0.0), terrain.get("scaleM", 32.0)
    base = grid_def["baseLevelY"]
    if not amp:
        return [float(base)] * (nx * nz)
    return [base + amp * noise(plan["seed"], (ox + i) / scale, (oz + j) / scale)
            for j in range(nz) for i in range(nx)]


def flatten(heights: list, nx: int, nz: int, x0: float, z0: float, rect, y: float, collar: float):
    for j in range(nz):
        z = z0 + j
        if not rect[1] - collar <= z <= rect[3] + collar:
            continue
        for i in range(nx):
            x = x0 + i
            d = math.hypot(max(rect[0] - x, x - rect[2], 0.0), max(rect[1] - z, z - rect[3], 0.0))
            if d <= 0:
                heights[j * nx + i] = y
            elif d < collar:
                heights[j * nx + i] = y + (heights[j * nx + i] - y) * (d / collar)


def edge_indices(edge: str, span, nx: int, nz: int):
    along = range(span[0] * CELL_M, (span[1] + 1) * CELL_M + 1)
    if edge in ("N", "S"):
        row = 0 if edge == "N" else nz - 1
        return [row * nx + i for i in along if 0 <= i < nx]
    col = 0 if edge == "W" else nx - 1
    return [j * nx + col for j in along if 0 <= j < nz]


# ---- rectangles -------------------------------------------------------------------------------

def subtract(rects, cut):
    out = []
    for x0, z0, x1, z1 in rects:
        cx0, cz0, cx1, cz1 = max(x0, cut[0]), max(z0, cut[1]), min(x1, cut[2]), min(z1, cut[3])
        if cx0 >= cx1 - EPS or cz0 >= cz1 - EPS:
            out.append((x0, z0, x1, z1))
            continue
        out += [r for r in ((x0, z0, cx0, z1), (cx1, z0, x1, z1), (cx0, z0, cx1, cz0), (cx0, cz1, cx1, z1))
                if r[2] - r[0] > EPS and r[3] - r[1] > EPS]
    return out


def overlaps(a, b) -> bool:
    return a[0] < b[2] - EPS and b[0] < a[2] - EPS and a[1] < b[3] - EPS and b[1] < a[3] - EPS


def within(rects, x: float, z: float, tol: float = EPS) -> bool:
    return any(r[0] - tol <= x <= r[2] + tol and r[1] - tol <= z <= r[3] + tol for r in rects)


def rect_of(s: dict):
    r = s["rect"]
    return r["minX"], r["minZ"], r["maxX"], r["maxZ"]


def water_cells(plan: dict, modules: dict):
    return sorted({c for pl in plan["placements"] for m in [modules[pl["moduleId"]]]
                   if m["kind"] not in ("prop", "connector") and m["zoneType"] == "water" for c in cells_of(m, pl)},
                  key=lambda c: (c[1], c[0]))


def cell_rect(grid_def: dict, cell):
    ox, oz = grid_def["originWorld"]
    x, z = ox + cell[0] * CELL_M, oz + cell[1] * CELL_M
    return x, z, x + CELL_M, z + CELL_M


def needs_exclusion(module: dict) -> bool:
    if module["kind"] == "prop":
        return module["propClass"] not in NO_EXCLUSION
    # a scatter tile is the ground that grass grows on; excluding it would bare the whole map
    return not (module["kind"] == "tile" and module["scatter"])


# ---- bake -------------------------------------------------------------------------------------

def bake(repo: Path, plan_path: Path, kit: dict) -> tuple[dict, bytes, str]:
    plan_bytes = plan_path.read_bytes()
    plan = json.loads(plan_bytes)
    modules, grid_def = kit["modules"], plan["worldGrid"]
    map_id = plan["mapId"]
    width, height = grid_def["cells"][0] * CELL_M, grid_def["cells"][1] * CELL_M
    nx, nz = width + 1, height + 1
    ox, oz = grid_def["originWorld"]
    missing = sorted({p["moduleId"] for p in plan["placements"]} - set(modules))
    if missing:
        raise CheckFail(f"MK-G1: plan places unknown module(s) {missing}")
    heights = base_heights(repo, plan, nx, nz)

    surfaces, obstacles, exclusions = [], [], []

    def add_obstacle(oid, rect):
        obstacles.append({"id": oid, "min_x": num(rect[0] - ox), "min_y": num(rect[1] - oz),
                          "max_x": num(rect[2] - ox), "max_y": num(rect[3] - oz)})

    for pl in plan["placements"]:
        m, rot = modules[pl["moduleId"]], pl["rotation"]
        centre = centre_of(plan, m, pl)
        if m.get("heightMode") == "flatten":
            w, h = footprint(m, rot)
            rect = (centre[0] - w * CELL_M / 2, centre[1] - h * CELL_M / 2,
                    centre[0] + w * CELL_M / 2, centre[1] + h * CELL_M / 2)
            flatten(heights, nx, nz, ox, oz, rect, level_y(grid_def, pl["level"] + m["flatten"]["levelOffset"]),
                    m["flatten"]["collarM"])
        if ws := m.get("walkableSurface"):
            r = ws["rect"]
            rect = world_rect(centre, rot, r["minX"], r["minZ"], r["maxX"], r["maxZ"])
            ascend = ws["ascend"] and ASCEND[(ASCEND.index(ws["ascend"]) + rot // 90) % 4]
            surfaces.append({
                "id": f"ws_{pl['id']}", "kind": ws["kind"], "placementId": pl["id"],
                "rect": dict(zip(("minX", "minZ", "maxX", "maxZ"), rect)),
                "profile": ws["profile"], "ascend": ascend,
                "yLow": level_y(grid_def, pl["level"] + ws["levelLow"]),
                "yHigh": level_y(grid_def, pl["level"] + ws["levelHigh"]), "risers": ws["risers"]})
        for i, part in enumerate(m["collider"].get("parts", [])):
            x, _, z = part["centerM"]
            if part["shape"] == "box":
                hx, hz = part["halfExtentsM"][0], part["halfExtentsM"][2]
            else:
                hx = hz = part["radiusM"]
            add_obstacle(f"mk_{pl['id']}_{i}", world_rect(centre, rot, x - hx, z - hz, x + hx, z + hz))
        if needs_exclusion(m):
            lo, hi = m["exclusionAabb"]["min"], m["exclusionAabb"]["max"]
            rect = world_rect(centre, rot, lo[0], lo[2], hi[0], hi[2])
            exclusions.append({"id": f"ex_{pl['id']}", "placementId": pl["id"],
                               "minX": rect[0], "minZ": rect[1], "maxX": rect[2], "maxZ": rect[3]})

    bridges = [rect_of(s) for s in surfaces if s["kind"] == "bridge"]
    count = 0
    for cell in water_cells(plan, modules):
        rects = [cell_rect(grid_def, cell)]
        for b in bridges:
            rects = subtract(rects, b)
        for rect in rects:
            add_obstacle(f"mk_water_{count}", rect)
            count += 1

    for bid in plan["boundarySocketIds"]:
        b = kit["boundary"].get(bid)
        if b is None or map_id not in b["edge"] or map_id not in b["cellSpan"]:
            raise CheckFail(f"MK-G3: boundary socket '{bid}' is not declared for map '{map_id}'")
        indices = edge_indices(b["edge"][map_id], b["cellSpan"][map_id], nx, nz)
        for k, value in zip(indices, b["pinnedHeights"]):
            heights[k] = value

    for s in surfaces:
        x0, z0, x1, z1 = rect_of(s)
        for j in range(max(0, math.ceil(z0 - oz)), min(nz, math.ceil(z1 - oz))):
            for i in range(max(0, math.ceil(x0 - ox)), min(nx, math.ceil(x1 - ox))):
                heights[j * nx + i] = min(heights[j * nx + i], surface_y(s, ox + i, oz + j))

    chunks = []
    per_chunk = CHUNK_M // CELL_M
    for cz in range(grid_def["cells"][1] // per_chunk):
        for cx in range(grid_def["cells"][0] // per_chunk):
            coord = [math.floor(ox / CHUNK_M) + cx, math.floor(oz / CHUNK_M) + cz]
            chunks.append({
                "coord": coord, "sceneNode": f"Chunk_{coord[0]}_{coord[1]}",
                "cellRect": [cx * per_chunk, cz * per_chunk, (cx + 1) * per_chunk - 1, (cz + 1) * per_chunk - 1],
                "heightWindow": {"ix0": cx * CHUNK_M, "iz0": cz * CHUNK_M, "nx": CHUNK_M + 1, "nz": CHUNK_M + 1}})

    doc = {
        "version": 3, "unitContract": "metres-v1", "mapId": map_id, "name": plan["name"], "seed": plan["seed"],
        "width": width, "height": height, "baseGroundId": plan["baseGroundId"], "biomeId": plan["biomeId"],
        "waterLevel": plan["waterLevel"], "groundPalettes": plan["groundPalettes"], "chunkSizeWorld": CHUNK_M,
        "activeChunkRadius": 2, "heightmap": f"content/maps/{map_id}.height.bin",
        "visualScene": f"res://scenes/zones/{map_id}.tscn", "playerSpawn": plan["playerSpawn"],
        "routes": plan["routes"], "groundZones": [], "spawnAreas": plan["spawnAreas"],
        "staticObstacles": obstacles, "structures": [], "props": [], "mapKind": plan["mapKind"],
        "worldGrid": grid_def, "walkableSurfaces": surfaces, "scatterExclusions": exclusions,
        "boundarySockets": plan["boundarySocketIds"], "chunks": chunks,
        "bake": {"formatVersion": 1, "generator": "scripts/bake_zone_mapkit.py",
                 "planPath": plan_path.relative_to(repo).as_posix(),
                 "planSha256": hashlib.sha256(plan_bytes).hexdigest(),
                 "contractVersion": kit["contract"]["contractVersion"]},
    }
    alhg = (b"ALHG" + struct.pack("<HHfffII", 1, 0, ox, oz, SAMPLE_M, nx, nz)
            + struct.pack(f"<{nx * nz}f", *heights))
    return doc, alhg, scene(plan, modules, chunks)


def safe(value: str, pattern: str = r"[A-Za-z0-9_-]+") -> str:
    if not re.fullmatch(pattern, value):
        raise CheckFail(f"MK-G1: {value!r} cannot be written into a .tscn")
    return value


def scene(plan: dict, modules: dict, chunks: list) -> str:
    resources, body = {"res://src/World/ZoneAssetAnchor.cs": ("Script", "1_anchor")}, []
    names = {tuple(c["coord"]): c["sceneNode"] for c in chunks}
    for name in names.values():
        body.append(f'[node name="{name}" type="Node3D" parent="."]\n')
    for pl in plan["placements"]:
        m = modules[pl["moduleId"]]
        if not m["asset"]:
            continue
        pid = safe(pl["id"])
        x, z = centre_of(plan, m, pl)
        parent = names.get((math.floor(x / CHUNK_M), math.floor(z / CHUNK_M)), ".")
        c, s = rotate(1, 0, pl["rotation"])[0], -rotate(1, 0, pl["rotation"])[1]
        basis = f"{c}, 0, {s}, 0, 1, 0, {-s}, 0, {c}"
        transform = f"transform = Transform3D({basis}, {num(x)}, {level_y(plan['worldGrid'], pl['level'])}, {num(z)})\n"
        if path := m["asset"].get("scene"):
            safe(path, r"res://[^\"\\\n\]]+")
            _, rid = resources.setdefault(path, ("PackedScene", f"{len(resources) + 1}_asset"))
            body.append(f'[node name="{pid}" parent="{parent}" instance=ExtResource("{rid}")]\n{transform}')
        else:
            body.append(f'[node name="{pid}" type="Marker3D" parent="{parent}"]\n{transform}'
                        f'script = ExtResource("1_anchor")\nManifestId = "{safe(m["asset"]["manifestId"], r"[A-Za-z0-9_.:/#-]+")}"\n'
                        "SnapToTerrain = false\n")
    ext = "".join(f'[ext_resource type="{t}" path="{p}" id="{rid}"]\n' for p, (t, rid) in resources.items())
    return (f"[gd_scene load_steps={len(resources) + 1} format=3]\n\n{ext}\n"
            f'[node name="{safe(plan["mapId"])}" type="Node3D"]\n\n' + "\n".join(body))


def encode(doc: dict) -> bytes:
    return (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


# ---- lint -------------------------------------------------------------------------------------

def lint_modules(kit: dict) -> list:
    """Rules that hold for a module whether or not any plan places it."""
    errors = []
    scale = kit["contract"]["scale"]
    riser, heights = scale["stairRiserM"], scale["groundPropHeightM"]
    for mid, m in kit["modules"].items():
        cls, ws, stair = m.get("propClass"), m.get("walkableSurface"), m.get("stair")
        if m["kind"] in ("prop", "setpiece", "connector") and not m["collider"]["solid"] and cls not in NON_SOLID_OK:
            errors.append(f"MK-G4: '{mid}' is not solid but is not one of {NON_SOLID_OK}")
        if m["kind"] == "connector" and not ws:
            errors.append(f"MK-G4: connector '{mid}' has no walkableSurface")
        if ws and ws["profile"] == "steps":
            r = ws["rect"]
            run = r["maxX"] - r["minX"] if ws["ascend"].endswith("X") else r["maxZ"] - r["minZ"]
            if ws["levelHigh"] - ws["levelLow"] != ws["risers"]:
                errors.append(f"MK-G2: '{mid}' risers disagree with its surface levels")
            if run / ws["risers"] < 0.30 - EPS:
                errors.append(f"MK-G2: '{mid}' tread {run / ws['risers']:.3f} < 0.30")
        if stair and ws:
            if not riser["min"] - EPS <= stair["riserM"] <= riser["max"] + EPS:
                errors.append(f"MK-G2: stair '{mid}' riser {stair['riserM']} outside {riser['min']}-{riser['max']}")
            if stair["treadM"] < 0.30 - EPS:
                errors.append(f"MK-G2: stair '{mid}' treadM {stair['treadM']} < 0.30")
            if stair["risers"] != ws["risers"]:
                errors.append(f"MK-G2: stair '{mid}' risers disagree with its surface")
            elif abs(stair["treadM"] * stair["risers"] - run) > 1e-4:
                errors.append(f"MK-G2: stair '{mid}' length {run} != treadM*risers")
        if m.get("connectorType") == "bridge":
            parapet = m.get("bridge", {}).get("parapet", {})
            thin = [p for p in m["collider"].get("parts", [])
                    if 2 * (min(p["halfExtentsM"][0], p["halfExtentsM"][2]) if p["shape"] == "box" else p["radiusM"])
                    < PARAPET_MIN_THICK_M - EPS
                    or (2 * p["halfExtentsM"][1] if p["shape"] == "box" else p["heightM"]) < PARAPET_MIN_HEIGHT_M - EPS]
            if (thin or parapet.get("heightM", 0) < PARAPET_MIN_HEIGHT_M
                    or parapet.get("thickM", 0) < PARAPET_MIN_THICK_M):
                errors.append(f"MK-G4: bridge '{mid}' parapet below {PARAPET_MIN_HEIGHT_M} x {PARAPET_MIN_THICK_M} m")
        if cls in GROUND_HEIGHT_CLASSES and not heights["min"] <= m["visualHeightM"] <= heights["max"]:
            errors.append(f"MK-G4: '{mid}' height {m['visualHeightM']} outside {heights['min']}-{heights['max']}")
    return errors


def lint_symmetry(kit: dict) -> list:
    compat = kit["sockets"]["compat"]
    return [f"MK-G3: compat is not symmetric: {a} -> {b}" for a, bs in compat.items() for b in bs
            if a not in compat.get(b, [])]


def lint_grid(plan: dict, kit: dict, doc: dict, grid: Grid) -> list:
    errors, modules, g = [], kit["modules"], doc["worldGrid"]
    contract = kit["contract"]
    for key, want in (("cellSizeM", CELL_M), ("chunkSizeM", CHUNK_M), ("levelStepM", LEVEL_M),
                      ("heightSampleM", SAMPLE_M)):
        if g[key] != want:
            errors.append(f"MK-G2: worldGrid.{key} is {g[key]}, must be {want}")
    width, height = g["cells"][0] * CELL_M, g["cells"][1] * CELL_M
    if doc["width"] != width or doc["height"] != height or doc["chunkSizeWorld"] != CHUNK_M:
        errors.append("MK-G2: width/height/chunkSizeWorld disagree with worldGrid")
    if g["cells"][0] % 16 or g["cells"][1] % 16:
        errors.append("MK-G2: cells must be a multiple of one 64 m chunk (16)")
    if g["originWorld"] != [-width / 2, -height / 2] or any(v % CHUNK_M for v in g["originWorld"]):
        errors.append("MK-G2: originWorld must be [-width/2, -height/2] on the 64 m chunk grid")
    if (grid.cell, grid.x0, grid.z0, grid.nx, grid.nz) != (SAMPLE_M, *g["originWorld"], width + 1, height + 1):
        errors.append(f"MK-G2: ALHG header {grid.nx}x{grid.nz} cell={grid.cell} does not match worldGrid")
        return errors

    for pl in plan["placements"]:
        m = modules[pl["moduleId"]]
        if any(not (0 <= i < g["cells"][0] and 0 <= j < g["cells"][1]) for i, j in cells_of(m, pl)):
            errors.append(f"MK-G2: placement '{pl['id']}' leaves the map")

    for s in doc["walkableSurfaces"]:
        x0, z0, x1, z1 = rect_of(s)
        above = [(i, j) for j in range(max(0, math.ceil(z0 - grid.z0)), min(grid.nz, math.ceil(z1 - grid.z0)))
                 for i in range(max(0, math.ceil(x0 - grid.x0)), min(grid.nx, math.ceil(x1 - grid.x0)))
                 if grid.h[j * grid.nx + i] > surface_y(s, grid.x0 + i, grid.z0 + j) + 1e-4]
        if above:
            errors.append(f"MK-G2: ALHG rises above surface '{s['id']}' at {len(above)} sample(s)")

    zones = kit["sockets"]["zoneTypes"]
    blocked_cells = {c for pl in plan["placements"] for m in [modules[pl["moduleId"]]]
                     if m["kind"] not in ("prop", "connector") and not zones[m["zoneType"]]["walkable"]
                     for c in cells_of(m, pl)}
    solid = world_obstacles(doc)
    limit = math.tan(math.radians(contract["collisionWalkable"]["maxWalkableSlopeDeg"]))
    steep = []
    for j in range(grid.nz - 1):
        for i in range(grid.nx - 1):
            h00, h10 = grid.h[j * grid.nx + i], grid.h[j * grid.nx + i + 1]
            h01, h11 = grid.h[(j + 1) * grid.nx + i], grid.h[(j + 1) * grid.nx + i + 1]
            for gx, gz, at in ((h10 - h00, h01 - h00, 1 / 3), (h11 - h01, h11 - h10, 2 / 3)):
                if math.hypot(gx, gz) <= limit:
                    continue
                x, z = grid.x0 + i + at, grid.z0 + j + at
                cell = (math.floor((x - grid.x0) / CELL_M), math.floor((z - grid.z0) / CELL_M))
                if cell in blocked_cells or surface_at(doc, x, z) or within(solid, x, z):
                    continue
                steep.append((x, z))
    if steep:
        errors.append(f"MK-G2: walkable slope over {contract['collisionWalkable']['maxWalkableSlopeDeg']} deg "
                      f"at {len(steep)} triangle(s), first {steep[0]}")
    return errors


def world_obstacles(doc: dict):
    ox, oz = doc["worldGrid"]["originWorld"]
    return [(o["min_x"] + ox, o["min_y"] + oz, o["max_x"] + ox, o["max_y"] + oz) for o in doc["staticObstacles"]]


def lint_sockets(plan: dict, kit: dict, doc: dict, grid: Grid) -> list:
    errors, modules, g = lint_symmetry(kit), kit["modules"], plan["worldGrid"]
    compat = kit["sockets"]["compat"]
    placed = {}
    for pl in plan["placements"]:
        m = modules[pl["moduleId"]]
        if pl["rotation"] not in m["allowedRotations"]:
            errors.append(f"MK-G3: placement '{pl['id']}' rotation {pl['rotation']} not allowed by '{m['id']}'")
        for sock in m.get("sockets", []):
            cell, side = socket_pose(plan, m, pl, sock)
            placed.setdefault((cell, side), []).append(
                (pl["id"], sock, level_y(g, pl["level"] + sock["levelOffset"])))
    seams = set()
    for bid in plan["boundarySocketIds"]:
        b = kit["boundary"][bid]
        edge, span = b["edge"][plan["mapId"]], b["cellSpan"][plan["mapId"]]
        seams |= {(edge, n) for n in range(span[0], span[1] + 1)}
    for (cell, side), entries in placed.items():
        near = (cell[0] + STEP[side][0], cell[1] + STEP[side][1])
        inside = 0 <= near[0] < g["cells"][0] and 0 <= near[1] < g["cells"][1]
        for pid, sock, y in entries:
            if sock["widthM"] < CORRIDOR_MIN_M - EPS and sock["type"] not in ("wall", "water_bank"):
                errors.append(f"MK-G3: socket '{pid}.{sock['id']}' widthM {sock['widthM']} < {CORRIDOR_MIN_M}")
            if not inside:
                if (side, cell[0] if side in ("N", "S") else cell[1]) not in seams:
                    errors.append(f"MK-G3: socket '{pid}.{sock['id']}' faces off the map with no boundary socket")
                continue
            partners = [(q, o, oy) for q, o, oy in placed.get((near, OPPOSITE[side]), []) if q != pid]
            if not any(o["type"] in compat[sock["type"]] and abs(oy - y) <= 0.01 for _, o, oy in partners):
                errors.append(f"MK-G3: socket '{pid}.{sock['id']}' ({sock['type']}, y={y}) has no compatible level partner")

    map_id = doc["mapId"]
    by_cell = {}
    for pl in plan["placements"]:
        for c in cells_of(modules[pl["moduleId"]], pl):
            by_cell.setdefault(c, []).append(modules[pl["moduleId"]])
    for bid in doc["boundarySockets"]:
        b = kit["boundary"][bid]
        edge, span = b["edge"][map_id], b["cellSpan"][map_id]
        indices = edge_indices(edge, span, grid.nx, grid.nz)
        want = (span[1] - span[0] + 1) * CELL_M + 1
        if len(b["pinnedHeights"]) != want or len(indices) != want:
            errors.append(f"MK-G3: boundary '{bid}' needs {want} pinnedHeights on an in-map span")
        elif struct.pack(f"<{want}f", *[grid.h[k] for k in indices]) != struct.pack(f"<{want}f", *b["pinnedHeights"]):
            errors.append(f"MK-G3: boundary '{bid}' ALHG edge row differs from pinnedHeights")
        if abs(b["absY"] - level_y(g, b["level"])) > EPS:
            errors.append(f"MK-G3: boundary '{bid}' absY {b['absY']} != level {b['level']}")
        for n in range(span[0], span[1] + 1):
            cell = {"N": (n, 0), "S": (n, g["cells"][1] - 1), "W": (0, n), "E": (g["cells"][0] - 1, n)}[edge]
            if not any(m["kind"] == "transition" and m["id"] == b["transitionModuleId"] for m in by_cell.get(cell, [])):
                errors.append(f"MK-G3: boundary '{bid}' cell {cell} lacks transition '{b['transitionModuleId']}'")
    return errors


def edge_probes(rect, side: str):
    """(edge point, inward normal) every PROBE_M along one side of a rect."""
    x0, z0, x1, z1 = rect
    lo, hi = (x0, x1) if side in ("N", "S") else (z0, z1)
    n = max(1, round((hi - lo) / PROBE_M))
    for k in range(n):
        t = lo + (hi - lo) * (k + 0.5) / n
        point = {"N": (t, z0), "S": (t, z1), "W": (x0, t), "E": (x1, t)}[side]
        yield point, (-STEP[side][0], -STEP[side][1])


def longest_run(flags) -> int:
    best = run = 0
    for f in flags:
        run = run + 1 if f else 0
        best = max(best, run)
    return best


def lint_edges(plan: dict, kit: dict, doc: dict, grid: Grid) -> list:
    errors, modules = [], kit["modules"]
    solid = world_obstacles(doc)
    contract = kit["contract"]
    max_step = contract["collisionWalkable"]["bridgeAbutmentMaxStepM"]
    riser_max = contract["scale"]["stairRiserM"]["max"]
    placements = {p["id"]: p for p in plan["placements"]}
    for s in doc["walkableSurfaces"]:
        rect = rect_of(s)
        pl = placements[s["placementId"]]
        m = modules[pl["moduleId"]]
        ends = {socket_pose(plan, m, pl, sock)[1] for sock in m.get("sockets", [])}
        along_x = (s["ascend"] or "").endswith("X")
        low_end = {"+X": "W", "-X": "E", "+Z": "N", "-Z": "S"}.get(s["ascend"])
        for side in SIDES:
            allowed = riser_max if side == low_end else max_step
            leaks, open_flags = [], []
            for (x, z), (ix, iz) in edge_probes(rect, side):
                inner = walk_y(grid, doc, x + ix * 0.01, z + iz * 0.01)
                outer = walk_y(grid, doc, x - ix * 0.01, z - iz * 0.01)
                passable = abs(inner - outer) <= allowed + 1e-4
                open_flags.append(passable and not within(solid, x, z))
                if not passable and not within(solid, x, z, 0.05):
                    leaks.append((round(x, 2), round(z, 2), round(abs(inner - outer), 3)))
            if leaks:
                gate = "MK-G3" if s["kind"] == "bridge" and side in ends else "MK-G4"
                errors.append(f"{gate}: surface '{s['id']}' side {side} has an unclosed step over {allowed} m "
                              f"at {leaks[0]} (+{len(leaks) - 1} more)")
            if side in ends and longest_run(open_flags) * PROBE_M < CORRIDOR_MIN_M - PROBE_M:
                errors.append(f"MK-G4: surface '{s['id']}' side {side} entry is narrower than {CORRIDOR_MIN_M} m")
        if s["kind"] in ("bridge", "stair"):
            long_x = rect[2] - rect[0] >= rect[3] - rect[1] if s["kind"] == "bridge" else along_x
            lo, hi = (rect[1], rect[3]) if long_x else (rect[0], rect[2])
            start, end = (rect[0], rect[2]) if long_x else (rect[1], rect[3])
            cross = [lo + PROBE_M * (k + 0.5) for k in range(round((hi - lo) / PROBE_M))]
            for frac in (0.1, 0.5, 0.9):
                a = start + (end - start) * frac
                flags = [not within(solid, *((a, c) if long_x else (c, a))) for c in cross]
                if longest_run(flags) * PROBE_M < CORRIDOR_MIN_M - EPS:
                    errors.append(f"MK-G4: surface '{s['id']}' walkable corridor is under {CORRIDOR_MIN_M} m")
                    break
    return errors


def lint_collision(plan: dict, kit: dict, doc: dict, grid: Grid) -> list:
    errors, modules = [], kit["modules"]
    boxes = {e["placementId"]: e for e in doc["scatterExclusions"]}
    for pl in plan["placements"]:
        e = boxes.get(pl["id"])
        if needs_exclusion(modules[pl["moduleId"]]) and not (e and e["maxX"] > e["minX"] and e["maxZ"] > e["minZ"]):
            errors.append(f"MK-G4: placement '{pl['id']}' has no scatter exclusion")

    surfaces = doc["walkableSurfaces"]
    for i, a in enumerate(surfaces):
        errors += [f"MK-G4: surfaces '{a['id']}' and '{b['id']}' overlap"
                   for b in surfaces[i + 1:] if overlaps(rect_of(a), rect_of(b))]

    solid = world_obstacles(doc)
    bridges = [rect_of(s) for s in surfaces if s["kind"] == "bridge"]
    for cell in water_cells(plan, modules):
        rest = [cell_rect(doc["worldGrid"], cell)]
        for cut in bridges + solid:
            rest = subtract(rest, cut)
        if rest:
            errors.append(f"MK-G4: water cell {cell} is not closed by obstacles")

    ox, oz = doc["worldGrid"]["originWorld"]
    for area in doc["spawnAreas"]:
        rect = (area["x"] + ox, area["y"] + oz, area["x"] + area["width"] + ox, area["y"] + area["height"] + oz)
        if any(overlaps(rect, o) for o in solid):
            errors.append(f"MK-G4: spawn area '{area.get('id')}' overlaps an obstacle")
    spawn = doc["playerSpawn"]
    if "x" not in spawn or "y" not in spawn:
        errors.append("MK-G4: playerSpawn needs x and y")
    elif within(solid, spawn["x"] + ox, spawn["y"] + oz):
        errors.append("MK-G4: playerSpawn is inside an obstacle")
    return errors


def lint(plan: dict, kit: dict, doc: dict, alhg: bytes) -> list:
    grid = parse_alhg(alhg)
    errors = lint_modules(kit) + lint_grid(plan, kit, doc, grid)
    if any("ALHG header" in e for e in errors):
        return errors
    for check in (lint_sockets, lint_edges, lint_collision):
        errors += check(plan, kit, doc, grid)
    return errors


# ---- CLI --------------------------------------------------------------------------------------

def outputs(repo: Path, map_id: str):
    return (repo / f"content/maps/{map_id}.json", repo / f"content/maps/{map_id}.height.bin",
            repo / f"game-client/scenes/zones/{map_id}.tscn")


def run(repo: Path, mode: str, only: str | None = None) -> list:
    kit = load_kit(repo)
    errors = lint_symmetry(kit) + lint_modules(kit)
    plans = {p.name.removesuffix(".plan.json"): p for p in sorted((repo / "content/mapkit/plans").glob("*.plan.json"))}
    if only and only not in plans:
        return errors + [f"MK-G5: no plan for map '{only}'"]
    if not only:
        for path in sorted((repo / "content/maps").glob("*.json")):
            if not path.name.startswith("_") and "bake" in load_json(path) and path.stem not in plans:
                errors.append(f"MK-G5: {path.name} is baked but has no plan")
    for map_id, plan_path in plans.items():
        if only and map_id != only:
            continue
        plan = load_json(plan_path)
        if plan["mapId"] != map_id:
            errors.append(f"MK-G5: {plan_path.name} declares mapId '{plan['mapId']}'")
            continue
        try:
            doc, alhg, tscn = bake(repo, plan_path, kit)
            found = lint(plan, kit, doc, alhg)
        except (CheckFail, OSError, ValueError, KeyError) as e:
            errors.append(f"{map_id}: {type(e).__name__}: {e}")
            continue
        errors += [f"{map_id}: {e}" for e in found]
        blobs = (encode(doc), alhg, tscn.encode("utf-8"))
        if mode == "bake" and not found:
            target = outputs(repo, map_id)[0]
            hand_made = "bake" not in load_json(target) if target.is_file() else \
                any(p.is_file() for p in outputs(repo, map_id))
            if hand_made:
                errors.append(f"MK-G5: refusing to overwrite hand-made files of {map_id}")
                continue
            for path, blob in zip(outputs(repo, map_id), blobs):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(blob)
        elif mode == "check":
            for path, blob in zip(outputs(repo, map_id), blobs):
                if not path.is_file() or path.read_bytes() != blob:
                    errors.append(f"{map_id}: MK-G5: {path.relative_to(repo)} differs from a fresh bake")
    print(f"[mapkit] mode={mode} plans={len(plans)} errors={len(errors)}")
    return errors


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    for flag in ("lint", "bake", "check"):
        mode.add_argument(f"--{flag}", dest="mode", action="store_const", const=flag)
    ap.add_argument("--map", help="one mapId; default every plan")
    ap.add_argument("--repo", type=Path, default=REPO, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    try:
        errors = run(args.repo.resolve(), args.mode, args.map)
    except (CheckFail, OSError, ValueError, KeyError) as e:
        errors = [f"{type(e).__name__}: {e}"]
    for e in errors:
        print(f"[mapkit] FAIL {e}")
    print(f"[mapkit] RESULT: {'FAIL' if errors else 'PASS'}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
