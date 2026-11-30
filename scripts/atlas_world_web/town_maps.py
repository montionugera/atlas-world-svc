"""Town masterplan discovery and JSON loading for Atlas World Web (Pipeline v2 as is, v3 plan + baked mapped to v2 keys)."""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[2]
TOWN_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,80}$")

COUNT_KEYS: tuple[str, ...] = (
    "districts",
    "paving_zones",
    "stairs",
    "building_lots",
    "market_stalls",
    "potted_planters",
    "garden_beds",
    "garden_bushes",
    "garden_trees",
    "landmarks",
    "patrol_waypoints",
)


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
    for road in plan.get("roads") or []:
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

    extent = [p for w in plan.get("water") or [] for p in w.get("polygon") or []]
    extent += [p for lot in lots for p in lot["polygon"]]
    view: dict[str, Any] = {**plan, "building_lots": lots, "districts": districts, "landmarks": landmarks,
                            "stairs": stairs, "elevations": levels}
    baked = _read_baked(path)
    if baked is None:
        view["baked_missing"] = True
    else:
        try:
            return {**view, **_baked_view(plan, baked, extent)}
        except (KeyError, IndexError, TypeError, ValueError, ZeroDivisionError):
            view["baked_invalid"] = True
    view["bounds_m"] = _extent_box(extent)
    return view


def _baked_view(plan: dict[str, Any], baked: dict[str, Any], extent: list[list[float]]) -> dict[str, Any]:
    view: dict[str, Any] = {}
    records: dict[str, tuple[str, dict[str, Any]]] = {}
    for kind, key in (("road", "roads"), ("court", "courts"), ("gate", "gates")):
        for rec in plan.get(key) or []:
            records[rec["id"]] = (kind, rec)

    solids = [s for s in baked.get("solids") or [] if s.get("top")]

    def ring(solid: dict[str, Any]) -> list[list[float]]:
        return [[float(p[0]), float(p[2])] for p in solid["top"]]

    view["paving_zones"] = [
        {"id": s["plan_id"], "y": _r(sum(p[1] for p in s["top"]) / len(s["top"])),
         **({"style": "terrace_slate"} if s["kind"] == "stair" else {}),
         "polygon": ring(s), "summary": _piece_summary(s["plan_id"], records)}
        for s in solids if s["kind"] in ("walk", "stair")
    ]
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
    view["stale_baked"] = baked.get("plan_sha") != hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()[:16]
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
            spec = json.loads(resolved.read_text(encoding="utf-8"))
            if isinstance(spec, dict):
                spec = _v3_view(spec, resolved)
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
