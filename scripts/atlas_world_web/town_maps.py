"""Town masterplan discovery and JSON loading for Atlas World Web (Pipeline v2 as is, v3 plan + baked mapped to v2 keys)."""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from . import evidence

ROOT = Path(__file__).resolve().parents[2]
TOWN_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,80}$")

COUNT_KEYS: tuple[str, ...] = (
    "districts",
    "paving_zones",
    "stairs",
    "bridges",
    "building_lots",
    "market_stalls",
    "potted_planters",
    "garden_beds",
    "garden_bushes",
    "garden_trees",
    "landmarks",
    "patrol_waypoints",
)

TIER_STYLE_MAP: dict[str, str] = {
    "river_wade": "river_wade_stone",
    "dock": "dock_timber",
    "forecourt": "forecourt_cobble",
    "town_lower": "town_flagstone",
    "terrace": "terrace_slate",
    "citadel": "citadel_marble",
}


def _discover_town_files(repo_root: Path) -> list[tuple[str, Path]]:
    """Return ordered `(town_id, path)` pairs for town masterplan JSON specs."""
    entries: list[tuple[str, Path]] = []
    seen_ids: set[str] = set()

    towns_dir = repo_root / "game-client" / "assets" / "data" / "towns"
    if towns_dir.is_dir():
        for path in sorted(towns_dir.glob("*.json"), key=lambda p: (0 if p.stem == "maro_bell_v3_town" else 1 if p.stem == "maro_bell_v2" else 2, p.stem)):
            if path.is_file() and TOWN_ID_RE.match(path.stem):
                entries.append((path.stem, path))
                seen_ids.add(path.stem)

    extra_spec = repo_root / "tools" / "town_pipeline_v2" / "maro_block1_spec.json"
    if extra_spec.is_file() and extra_spec.stem not in seen_ids:
        entries.append((extra_spec.stem, extra_spec))

    return entries


def _r(v: float) -> float:
    return round(float(v), 3)


def _centroid(poly: list[list[float]]) -> tuple[float, float]:
    return sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly)


def _piece_summary(plan_id: str, records: dict[str, tuple[str, dict[str, Any]]]) -> str:
    kind, rec = records.get(plan_id, ("", {}))
    if kind == "road":
        parts = [f"{rec.get('kind', 'road')} {rec.get('from')}→{rec.get('to')}", f"w {rec.get('width')}"]
        if rec.get("sides"):
            parts.append(f"sides {rec['sides']}")
        return " · ".join(parts)
    if kind == "court":
        return f"court · level {rec.get('level')}"
    if kind == "gate":
        return f"gate · node {rec.get('node')} · approach {rec.get('approach')}"
    return plan_id


def _extent_box(points: list[list[float]]) -> dict[str, float]:
    return {"x0": min(p[0] for p in points), "x1": max(p[0] for p in points),
            "z0": min(p[1] for p in points), "z1": max(p[1] for p in points)}


def _convex_hull(points: list[list[float]]) -> list[list[float]]:
    pts = sorted({(_r(p[0]), _r(p[1])) for p in points})
    if len(pts) < 3:
        return []

    def cross(o: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: list[tuple[float, float]] = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)

    upper: list[tuple[float, float]] = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)

    hull = lower[:-1] + upper[:-1]
    return [[p[0], p[1]] for p in hull] if len(hull) >= 3 else []


def _pad_polygon(poly: list[list[float]], pad_m: float) -> list[list[float]]:
    if not poly:
        return []
    cx, cz = _centroid(poly)
    out: list[list[float]] = []
    for x, z in poly:
        dx, dz = x - cx, z - cz
        dist = math.hypot(dx, dz)
        if dist > 1e-6:
            out.append([_r(x + (dx / dist) * pad_m), _r(z + (dz / dist) * pad_m)])
        else:
            out.append([_r(x), _r(z)])
    return out


def _sorted_levels(levels: dict[str, Any]) -> list[tuple[str, float]]:
    pairs: list[tuple[str, float]] = []
    for name, val in levels.items():
        try:
            pairs.append((str(name), float(val)))
        except (TypeError, ValueError):
            continue
    return sorted(pairs, key=lambda item: (item[1], item[0]))


def _tier_for_y(y: float, sorted_levels: list[tuple[str, float]]) -> tuple[str | None, int | None]:
    if not sorted_levels:
        return None, None
    best_idx = min(range(len(sorted_levels)), key=lambda i: abs(y - sorted_levels[i][1]))
    return sorted_levels[best_idx][0], best_idx


def _v3_terrain_contours(
    plan: dict[str, Any],
    nodes: dict[str, dict[str, Any]],
    sorted_levels: list[tuple[str, float]],
) -> list[dict[str, Any]]:
    levels = {name: val for name, val in sorted_levels}
    contours: list[dict[str, Any]] = []

    water_pts = [p for w in plan.get("water") or [] for p in w.get("polygon") or []]
    all_land_pts: list[list[float]] = []
    for mass in plan.get("masses") or []:
        all_land_pts.extend(mass.get("footprint") or [])
    for court in plan.get("courts") or []:
        all_land_pts.extend(court.get("polygon") or [])
    for node in nodes.values():
        if "x" in node and "z" in node:
            all_land_pts.append([float(node["x"]), float(node["z"])])

    base_hull = _convex_hull(all_land_pts + water_pts)
    if base_hull:
        min_y = sorted_levels[0][1] if sorted_levels else 0.0
        contours.append({
            "id": "terrain_base_envelope",
            "label": "Town Land & River Basin",
            "level": "base",
            "elevation_m": _r(min_y),
            "tone": "tier_land",
            "polygon": _pad_polygon(base_hull, 6.0),
        })

    for idx, (level_name, level_y) in enumerate(sorted_levels):
        tier_pts: list[list[float]] = []
        for court in plan.get("courts") or []:
            cy = levels.get(str(court.get("level") or ""))
            if cy is not None and cy >= level_y - 0.15:
                tier_pts.extend(court.get("polygon") or [])
        for node in nodes.values():
            ny = levels.get(str(node.get("level") or ""))
            if ny is not None and ny >= level_y - 0.15 and "x" in node and "z" in node:
                tier_pts.append([float(node["x"]), float(node["z"])])
        for mass in plan.get("masses") or []:
            my = mass.get("y")
            if isinstance(my, (int, float)) and float(my) >= level_y - 0.5:
                tier_pts.extend(mass.get("footprint") or [])
        hull = _convex_hull(tier_pts)
        if not hull:
            continue
        pad_m = max(1.8, 4.2 - idx * 0.45)
        tone = (
            f"tier_{level_name}"
            if level_name in TIER_STYLE_MAP
            else ("meadow_low" if idx < 2 else "meadow_mid" if idx < 4 else "meadow_high")
        )
        contours.append({
            "id": f"terrain_tier_{level_name}",
            "label": f"{level_name.replace('_', ' ').title()} ({_r(level_y)}m)",
            "level": level_name,
            "elevation_m": _r(level_y),
            "tone": tone,
            "polygon": _pad_polygon(hull, pad_m),
        })
    return contours


def _read_baked(path: Path) -> dict[str, Any] | None:
    try:
        baked = json.loads(path.with_suffix(".baked.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None
    return baked if isinstance(baked, dict) else None


def _v3_view(plan: dict[str, Any], path: Path) -> dict[str, Any]:
    if "masses" not in plan:
        return plan
    levels = plan.get("levels") or {}
    nodes = {n["id"]: n for n in plan.get("nodes") or []}

    def node_y(node: dict[str, Any]) -> float:
        return float(levels.get(node.get("level"), 0.0))

    lots = []
    by_district: dict[str, list[dict[str, Any]]] = {}
    for mass in plan["masses"]:
        fp = mass["footprint"]
        xs, zs = [p[0] for p in fp], [p[1] for p in fp]
        cx, cz = _centroid(fp)
        lots.append({
            "id": mass["id"], "district": mass.get("district"), "y": mass.get("y"),
            "x": _r(cx), "z": _r(cz),
            "size": [_r(max(xs) - min(xs)), mass.get("height"), _r(max(zs) - min(zs))],
            "polygon": [[float(x), float(z)] for x, z in fp],
        })
        if mass.get("district"):
            by_district.setdefault(mass["district"], []).append(mass)

    districts = []
    for district, masses in by_district.items():
        pts = [p for m in masses for p in m["footprint"]]
        cx, cz = _centroid(pts)
        districts.append({
            "id": district, "name": district.replace("_", " ").title(),
            "center": [_r(cx), _r(cz)],
            "radius": _r(max(math.hypot(p[0] - cx, p[1] - cz) for p in pts)),
            "elevation_m": _r(sum(float(m.get("y") or 0) for m in masses) / len(masses)),
        })

    landmarks = []
    for gate in plan.get("gates") or []:
        node, approach = nodes[gate["node"]], nodes.get(gate.get("approach"))
        yaw = math.degrees(math.atan2(approach["x"] - node["x"], approach["z"] - node["z"])) if approach else 0.0
        landmarks.append({"id": gate["id"], "kind": "gate", "label": gate["id"], "x": node["x"], "z": node["z"],
                          "y": node_y(node), "yaw_deg": _r(yaw)})

    max_step = float((plan.get("scale_contract") or {}).get("max_step_up_m") or 0.32)
    stairs = []
    bridges = []
    for road in plan.get("roads") or []:
        road_id = str(road.get("id") or "")
        if road.get("kind") == "bridge" or road_id.startswith("bridge_"):
            nf, nt = nodes.get(road.get("from")), nodes.get(road.get("to"))
            if nf and nt:
                y0, y1 = node_y(nf), node_y(nt)
                bridges.append({
                    "id": road_id,
                    "label": str(road.get("label") or road_id.replace("_", " ").title()),
                    "x0": _r(nf["x"]),
                    "z0": _r(nf["z"]),
                    "x1": _r(nt["x"]),
                    "z1": _r(nt["z"]),
                    "width": _r(road.get("width") or 7.0),
                    "y": _r((y0 + y1) / 2.0),
                    "y0": _r(y0),
                    "y1": _r(y1),
                    "kind": road.get("kind") or "bridge",
                })
        if road.get("kind") not in ("stair", "ramp"):
            continue
        bot, top = nodes[road["from"]], nodes[road["to"]]
        if node_y(bot) > node_y(top):
            bot, top = top, bot
        stair = {"id": road["id"], "x_bot": bot["x"], "z_bot": bot["z"], "x_top": top["x"], "z_top": top["z"],
                 "y_bot": node_y(bot), "y_top": node_y(top), "width": road.get("width"), "kind": road["kind"]}
        if road["kind"] == "stair":
            stair["steps"] = math.ceil((node_y(top) - node_y(bot)) / max_step)
        stairs.append(stair)

    sorted_levels = _sorted_levels(levels)
    terrain_contours = _v3_terrain_contours(plan, nodes, sorted_levels)

    extent = [p for w in plan.get("water") or [] for p in w.get("polygon") or []]
    extent += [p for lot in lots for p in lot["polygon"]]
    view: dict[str, Any] = {
        **plan,
        "building_lots": lots,
        "districts": districts,
        "landmarks": landmarks,
        "stairs": stairs,
        "bridges": bridges,
        "terrain_contours": terrain_contours,
        "elevations": levels,
    }
    baked = _read_baked(path)
    if baked is None:
        view["baked_missing"] = True
    else:
        try:
            return {**view, **_baked_view(plan, baked, extent, sorted_levels)}
        except (KeyError, IndexError, TypeError, ValueError, ZeroDivisionError):
            view["baked_invalid"] = True
    view["bounds_m"] = _extent_box(extent)
    return view


def _baked_view(
    plan: dict[str, Any],
    baked: dict[str, Any],
    extent: list[list[float]],
    sorted_levels: list[tuple[str, float]] | None = None,
) -> dict[str, Any]:
    view: dict[str, Any] = {}
    records: dict[str, tuple[str, dict[str, Any]]] = {}
    for kind, key in (("road", "roads"), ("court", "courts"), ("gate", "gates")):
        for rec in plan.get(key) or []:
            records[rec["id"]] = (kind, rec)

    solids = [s for s in baked.get("solids") or [] if s.get("top")]
    level_stops = sorted_levels if sorted_levels is not None else _sorted_levels(plan.get("levels") or {})

    def ring(solid: dict[str, Any]) -> list[list[float]]:
        return [[float(p[0]), float(p[2])] for p in solid["top"]]

    paving_zones = []
    for s in solids:
        if s["kind"] not in ("walk", "stair"):
            continue
        y_val = _r(sum(p[1] for p in s["top"]) / len(s["top"]))
        tier_name, tier_idx = _tier_for_y(y_val, level_stops)
        style = (
            TIER_STYLE_MAP.get(tier_name, f"tier_{tier_name}")
            if tier_name
            else ("terrace_slate" if s["kind"] == "stair" else "town_flagstone")
        )
        zone: dict[str, Any] = {
            "id": s["plan_id"],
            "y": y_val,
            "style": style,
            "polygon": ring(s),
            "summary": _piece_summary(s["plan_id"], records),
        }
        if tier_name is not None:
            zone["elevation_tier"] = tier_name
            zone["tier_index"] = tier_idx
        paving_zones.append(zone)
    view["paving_zones"] = paving_zones
    view["terrace_walls"] = [{"id": s["id"], "points": ring(s) + ring(s)[:1]} for s in solids if s["kind"] in ("wall", "post")]
    view["garden_beds"] = [{"id": s["plan_id"], "polygon": ring(s)} for s in solids if s["kind"] == "bed"]
    top_y = {s["plan_id"]: _r(sum(p[1] for p in s["top"]) / len(s["top"])) for s in solids if s["kind"] == "bed"}
    view["garden_trees"] = [
        {"id": s["plan_id"], "x": _r(_centroid(ring(s))[0]), "z": _r(_centroid(ring(s))[1]), "y": top_y.get(s.get("in"))}
        for s in solids if s["kind"] == "tree"
    ]
    mass_ids = {m["id"] for m in plan["masses"]}
    view["city_walls"] = [{"id": s["id"], "points": ring(s) + ring(s)[:1]}
                          for s in solids if s["kind"] == "mass" and s["plan_id"] not in mass_ids]
    spawn = next((m for m in baked.get("markers") or [] if m.get("id") == "spawn"), None)
    if spawn:
        view["player_spawn"] = spawn
    view["bounds_m"] = _extent_box(extent + [[p[0], p[2]] for s in solids for p in s["top"]])
    view["stale_baked"] = baked.get("plan_sha") != _plan_sha(plan)
    return view


def _infer_bounds(spec: dict[str, Any]) -> dict[str, float]:
    """Return `bounds_m` if declared, or compute an enclosing XZ box from layout elements."""
    raw = spec.get("bounds_m")
    if isinstance(raw, dict) and all(k in raw for k in ("x0", "x1", "z0", "z1")):
        return {
            "x0": float(raw["x0"]),
            "x1": float(raw["x1"]),
            "z0": float(raw["z0"]),
            "z1": float(raw["z1"]),
        }

    xs: list[float] = []
    zs: list[float] = []

    for key in ("paving_zones", "garden_beds", "docks"):
        for item in spec.get(key) or []:
            if isinstance(item, dict):
                for xk in ("x0", "x1"):
                    if isinstance(item.get(xk), (int, float)):
                        xs.append(float(item[xk]))
                for zk in ("z0", "z1"):
                    if isinstance(item.get(zk), (int, float)):
                        zs.append(float(item[zk]))

    for item in spec.get("building_lots") or []:
        if isinstance(item, dict) and isinstance(item.get("x"), (int, float)) and isinstance(item.get("z"), (int, float)):
            size = item.get("size") or [8.0, 8.0, 8.0]
            pad = max(float(size[0]), float(size[2])) * 0.6 if len(size) >= 3 else 6.0
            xs.extend([float(item["x"]) - pad, float(item["x"]) + pad])
            zs.extend([float(item["z"]) - pad, float(item["z"]) + pad])

    for pt in spec.get("river_polygon") or []:
        if isinstance(pt, (list, tuple)) and len(pt) >= 2:
            xs.append(float(pt[0]))
            zs.append(float(pt[1]))

    for key in ("market_stalls", "potted_planters", "garden_bushes", "garden_trees", "landmarks", "patrol_waypoints"):
        for item in spec.get(key) or []:
            if isinstance(item, dict) and isinstance(item.get("x"), (int, float)) and isinstance(item.get("z"), (int, float)):
                xs.append(float(item["x"]))
                zs.append(float(item["z"]))

    if not xs or not zs:
        return {"x0": -90.0, "x1": 90.0, "z0": -90.0, "z1": 95.0}

    pad_m = 10.0
    return {
        "x0": round(min(xs) - pad_m, 2),
        "x1": round(max(xs) + pad_m, 2),
        "z0": round(min(zs) - pad_m, 2),
        "z1": round(max(zs) + pad_m, 2),
    }


TOWN_GENERATORS = {
    "maro_bell_v2": "tools/town_pipeline_v2/generate_maro_bell_v2_masterplan.py",
    "maro_block1_spec": "tools/town_pipeline_v2/build_maro_block1_spike.py",
}
BAKED_LAYERS = ("paving_zones", "terrace_walls", "garden_beds", "garden_trees", "city_walls")
EVIDENCE_LAYERS = (*COUNT_KEYS, "terrace_walls", "city_walls")


def _plan_sha(plan: Any) -> str:
    return hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()[:16]


def town_evidence(town_id: str, path: Path, plan: Any, spec: dict[str, Any], root: Path) -> dict[str, Any]:
    """F-314: a v3 town is verified when its baked file was baked from this exact plan (plan_sha)."""
    rel = path.relative_to(root).as_posix()
    arts, checks, generator = [("town_plan", rel)], [], TOWN_GENERATORS.get(town_id, rel)
    baked_rel = None
    if isinstance(plan, dict) and "masses" in plan:  # a v3 plan must have a readable bake of this exact plan
        baked = _read_baked(path) or {}
        baked_rel = path.with_suffix(".baked.json").relative_to(root).as_posix()
        arts.append(("baked_scene", baked_rel))
        checks.append(("gate", baked_rel, baked.get("plan_sha") == _plan_sha(plan)))
        generator = str(baked.get("generated_by") or "tools/town_pipeline_v3/town_v3.py").split(" ")[0]
    ref = str(spec.get("ref_image") or "")
    if REF_IMG_RE.match(ref) and (path.parent / ref).is_file():
        arts.append(("screenshot", (path.parent / ref).relative_to(root).as_posix()))
    out = evidence.block(rel, arts, generator, checks, root)
    out["layers"] = {k: baked_rel if baked_rel and k in BAKED_LAYERS else rel for k in EVIDENCE_LAYERS if spec.get(k)}
    return out


def _counts_for(spec: dict[str, Any]) -> dict[str, int]:
    return {key: len(spec.get(key) or []) for key in COUNT_KEYS}


def list_town_maps(repo_root: Path = ROOT) -> list[dict[str, Any]]:
    """List metadata and element counts for all discovered town masterplans."""
    root = repo_root.resolve()
    towns: list[dict[str, Any]] = []
    for town_id, path in _discover_town_files(root):
        try:
            resolved = path.resolve()
            if not resolved.is_relative_to(root):
                continue
            plan = json.loads(resolved.read_text(encoding="utf-8"))
            spec = _v3_view(plan, resolved) if isinstance(plan, dict) else plan
        except (OSError, KeyError, IndexError, TypeError, ValueError, ZeroDivisionError):
            continue
        if not isinstance(spec, dict) or not (spec.get("paving_zones") or spec.get("building_lots")):
            continue
        towns.append(
            {
                "id": town_id,
                "name": str(spec.get("name") or town_id),
                "map_id": str(spec.get("map_id") or town_id),
                "version": str(spec.get("version") or ""),
                "source_path": resolved.relative_to(root).as_posix(),
                "bounds_m": _infer_bounds(spec),
                "counts": _counts_for(spec),
                "evidence": town_evidence(town_id, resolved, plan, spec, root),
            }
        )
    return towns


def load_town_map(raw_id: str, repo_root: Path = ROOT) -> dict[str, Any] | None:
    """Validate `raw_id` strictly and return the full parsed masterplan JSON, or None."""
    decoded = unquote(raw_id)
    if not TOWN_ID_RE.match(decoded):
        return None
    root = repo_root.resolve()
    for town_id, path in _discover_town_files(root):
        if town_id != decoded:
            continue
        try:
            resolved = path.resolve()
            if not resolved.is_relative_to(root) or not resolved.is_file():
                return None
            plan = json.loads(resolved.read_text(encoding="utf-8"))
            spec = _v3_view(plan, resolved) if isinstance(plan, dict) else plan
        except (OSError, KeyError, IndexError, TypeError, ValueError, ZeroDivisionError):
            return None
        if not isinstance(spec, dict) or not (spec.get("paving_zones") or spec.get("building_lots")):
            return None
        return {
            "ok": True,
            "id": town_id,
            "source_path": resolved.relative_to(root).as_posix(),
            "evidence": town_evidence(town_id, resolved, plan, spec, root),
            "spec": spec,
            **({"plan": plan} if spec is not plan else {}),
        }
    return None


REF_IMG_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}\.(jpg|jpeg|png|webp)$", re.IGNORECASE)


def resolve_town_ref_image(raw_id: str, repo_root: Path = ROOT) -> Path | None:
    """Resolve optional companion reference image inside game-client/assets/data/towns/."""
    found = load_town_map(raw_id, repo_root=repo_root)
    if found is None:
        return None
    ref_name = str((found.get("spec") or {}).get("ref_image") or "")
    if not REF_IMG_RE.match(ref_name):
        return None
    towns_dir = (repo_root.resolve() / "game-client" / "assets" / "data" / "towns").resolve()
    candidate = (towns_dir / ref_name).resolve()
    if not candidate.is_relative_to(towns_dir) or not candidate.is_file():
        return None
    return candidate
