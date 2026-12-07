"""Early map parity EV-1..EV-4 (F-343): 3D town plan vs Step 4 vectors, checked before any Step 5 paint.

Pure Python + Pillow. Bearings are compass degrees clockwise from north. Step 4 is km with origin NW (+y south);
3D town plans are metres with -Z north and +X east.
"""

from __future__ import annotations

import json
import math
import re
from io import BytesIO
from pathlib import Path
from typing import Any, Callable

from PIL import Image, ImageDraw, ImageFont

import world_topology_gates as wtg

ROOT = Path(__file__).resolve().parents[1]
TOWNS_DIR = ROOT / "game-client/assets/data/towns"
DIRS8 = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
SECTOR_OFFSETS_DEG = tuple(range(-20, 21, 5))
PROBE_RADII_KM = (0.15, 0.25, 0.35, 0.45)
WATER_FRAC_MIN = 0.25
PLAN_WATER_MIN = 0.10
PLAN_DRY_MAX = 0.02
PLAN_STEP_M = 5.0
GATE_ROUTE_CONE_DEG = 60.0
ROUTE_TOUCH_KM = 0.05
ROUTE_HEADING_KM = 0.15
PX_PER_KM = wtg.DEFAULT_PX_PER_KM  # legacy constant; checks take px_per_km from the doc's frame_km / L0
TIER_BUDGETS = {"capital": (110.0, 60), "major": (65.0, 40), "default": (40.0, 25)}
# shortcut: icon radius is the walled town drawn at 6x true scale (0.1 px/m); upgrade when the renderer owns tiered icons.
ICON_PX_PER_M = 0.6
PLAIN_TOWN_ICON_PX = 12.2  # step5_map_art_renderer.py town marker outer radius
ICON_GAP_PX = 20
SPACING_3D_FACTOR = 2.5
ISLAND_MARGIN_PX = 10
CAPITAL_SIBLING_KM = 0.85
TOWN_SIBLING_KM = 0.55
LOCK_STATUSES = ("pending_phase4", "locked_phase4")
UNDERLAY_HSV = (110, 175, 45, 45)
DRIFT_MAX_PX = 6.0
IOU_MIN = 0.30
IOU_MIN_LAKE = 0.65
LAKE_WATER_PCT = 3.0
IOU_RATIO_MIN = 0.90
COARSE, COARSE_RANGE_PX, FINE_RANGE_PX = 4, 48, 4


def km_scale(src: dict[str, Any] | Path | int | None = None) -> float:
    """100 / px_per_km: the km constants above were tuned at 100 px/km and shrink with the map."""
    ppk = src if isinstance(src, int) else wtg.resolve_px_per_km(src)
    return wtg.DEFAULT_PX_PER_KM / ppk


def probe_radii_km(src: dict[str, Any] | Path | int | None = None) -> tuple[float, ...]:
    k = km_scale(src)
    return tuple(r * k for r in PROBE_RADII_KM)


def sibling_clearance_km(lock: dict[str, Any], px_per_km: dict[str, Any] | Path | int | None = None) -> float:
    base = CAPITAL_SIBLING_KM if lock.get("map_tier") == "capital" or lock.get("placement") == "lakeside_peninsula" else TOWN_SIBLING_KM
    return round(base * km_scale(px_per_km), 4)


def tier_of(lock: dict[str, Any] | None) -> str:
    tier = (lock or {}).get("map_tier")
    return tier if tier in TIER_BUDGETS else "default"


def bearing_deg(dx: float, dy_south: float) -> float:
    return math.degrees(math.atan2(dx, -dy_south)) % 360.0


def angle_gap(a: float, b: float) -> float:
    return abs((a - b + 180.0) % 360.0 - 180.0)


def wedge_frac(x: float, y_south: float, center_deg: float, radii: tuple[float, ...] | list[float], is_water: Callable[[float, float], bool]) -> float:
    hits = total = 0
    for off in SECTOR_OFFSETS_DEG:
        a = math.radians(center_deg + off)
        for r in radii:
            total += 1
            hits += bool(is_water(x + r * math.sin(a), y_south - r * math.cos(a)))
    return hits / total


def sector_fracs(x: float, y_south: float, is_water: Callable[[float, float], bool], radii: tuple[float, ...] | list[float] = PROBE_RADII_KM) -> dict[str, float]:
    return {d: wedge_frac(x, y_south, i * 45.0, radii, is_water) for i, d in enumerate(DIRS8)}


def _bbox(ring: list[tuple[float, float]]) -> tuple[float, float, float, float]:
    return min(p[0] for p in ring), min(p[1] for p in ring), max(p[0] for p in ring), max(p[1] for p in ring)


def _in(x: float, y: float, ring: list[tuple[float, float]], box: tuple[float, float, float, float]) -> bool:
    return box[0] <= x <= box[2] and box[1] <= y <= box[3] and wtg.point_in_polygon(x, y, ring)


def _rings(polys: list[Any]) -> list[tuple[list[tuple[float, float]], tuple[float, float, float, float]]]:
    out = []
    for p in polys:
        ring = [(float(a), float(b)) for a, b in p]
        if len(ring) >= 3:
            out.append((ring, _bbox(ring)))
    return out


def dist_to_ring(x: float, y: float, ring: list[tuple[float, float]]) -> float:
    best = math.inf
    for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]):
        vx, vy = bx - ax, by - ay
        t = max(0.0, min(1.0, ((x - ax) * vx + (y - ay) * vy) / ((vx * vx + vy * vy) or 1e-12)))
        best = min(best, math.hypot(x - ax - t * vx, y - ay - t * vy))
    return best


class Step4Water:
    """Water in a Step 0-4 doc: lakes minus their islands, river banks, and ocean (outside every land ring)."""

    def __init__(self, doc: dict[str, Any]):
        frame = doc["frame_km"]
        self.w, self.h = float(frame["width_km"]), float(frame["height_km"])
        hydro = doc.get("hydrology") or []
        self.lakes = [
            (_rings([h.get("outer_polygon_km") or h["polygon_km"]])[0], _rings(h.get("island_polygons_km") or []))
            for h in hydro
            if h.get("kind") == "lake" and len(h.get("outer_polygon_km") or h.get("polygon_km") or []) >= 3
        ]
        self.rivers = _rings([h["banks_polygon_km"] for h in hydro if h.get("kind") in ("river", "creek") and h.get("banks_polygon_km")])
        self.land = _rings([doc.get("landmass_km") or [], *(doc.get("islands_km") or []), *(doc.get("delta_islands_km") or [])])

    def is_lake(self, x: float, y: float) -> bool:
        return any(_in(x, y, *outer) and not any(_in(x, y, *isle) for isle in isles) for outer, isles in self.lakes)

    def is_water(self, x: float, y: float) -> bool:
        if not (0.0 <= x <= self.w and 0.0 <= y <= self.h):
            return False
        if self.is_lake(x, y) or any(_in(x, y, *r) for r in self.rivers):
            return True
        return bool(self.land) and not any(_in(x, y, *r) for r in self.land)

    def islands(self) -> list[list[tuple[float, float]]]:
        return [ring for _, isles in self.lakes for ring, _ in isles]


# ---------------------------------------------------------------- 3D town plans
def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def load_town_plan(path: Path) -> dict[str, Any]:
    """A walkable 3D town plan: `nodes` list of {id, x, z}, `water[].polygon` [x, z] rings, `gates[].node`. Raises ValueError."""
    try:
        plan = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"{path.name}: unreadable 3D town plan: {exc}") from exc
    nodes = plan.get("nodes") if isinstance(plan, dict) else None
    if not isinstance(nodes, list) or not nodes or not all(isinstance(n, dict) and {"id", "x", "z"} <= n.keys() for n in nodes):
        raise ValueError(f"{path.name}: nodes must be a non-empty list of {{id, x, z}}")
    ids = {n["id"] for n in nodes}
    for w in plan.get("water") or []:
        if not isinstance(w, dict) or len(w.get("polygon") or []) < 3:
            raise ValueError(f"{path.name}: water entry {w!r:.60} needs a polygon of >= 3 [x, z] points")
    for g in plan.get("gates") or []:
        if not isinstance(g, dict) or g.get("node") not in ids:
            raise ValueError(f"{path.name}: gate {g!r:.60} names no node in nodes")
    return plan


def _is_plan(path: Path) -> bool:
    try:
        load_town_plan(path)
        return True
    except ValueError:
        return False


def discover_town_plan(lock: dict[str, Any], root: Path = ROOT, towns_dir: Path | None = None) -> Path | None:
    """`town_3d_plan` from the lock, else `<slug(name)>[_v<N>][_<part>].json` in the towns dir: `_town` first, then highest N."""
    if lock.get("town_3d_plan"):
        return root / lock["town_3d_plan"]
    towns_dir = towns_dir or root / TOWNS_DIR.relative_to(ROOT)
    s = slug(lock.get("name") or "")
    if not s or not towns_dir.is_dir():
        return None
    pat = re.compile(rf"^{re.escape(s)}(?:_v(\d+))?(?:_[a-z]+)?$")
    cands = sorted(
        (p for p in towns_dir.glob(f"{s}*.json") if pat.match(p.stem)),
        key=lambda p: (p.stem.endswith("_town"), int(pat.match(p.stem).group(1) or 0), p.name),
        reverse=True,
    )
    return next((p for p in cands if _is_plan(p)), None)


def plan_radius_m(plan: dict[str, Any]) -> float:
    return max(math.hypot(float(n["x"]), float(n["z"])) for n in plan["nodes"])


def plan_water_fn(plan: dict[str, Any]) -> Callable[[float, float], bool]:
    rings = _rings([w["polygon"] for w in plan.get("water") or []])
    return lambda x, z: any(_in(x, z, *r) for r in rings)


def _plan_radii(plan: dict[str, Any]) -> list[float]:
    n = max(1, math.ceil(plan_radius_m(plan) * 1.25 / PLAN_STEP_M))
    return [PLAN_STEP_M * (k + 2) for k in range(max(1, n - 1))]


def plan_sector_fracs(plan: dict[str, Any]) -> dict[str, float]:
    """3D water per compass sector from the town core (0, 0); the 3D z axis is already +south."""
    return sector_fracs(0.0, 0.0, plan_water_fn(plan), _plan_radii(plan))


# ---------------------------------------------------------------- EV-1 / EV-2 / EV-3
def _routes_at(doc: dict[str, Any], x: float, y: float, water: Step4Water) -> list[dict[str, Any]]:
    out = []
    k = km_scale(doc["frame_km"])
    lake_cross = set((doc.get("verification") or {}).get("lake_crossing_routes") or [])
    for rt in doc.get("routes") or []:
        pts = [(float(p[0]), float(p[1])) for p in rt.get("waypoints_km") or []]
        if len(pts) < 2:
            continue
        for path in (pts, pts[::-1]):
            if math.hypot(path[0][0] - x, path[0][1] - y) > ROUTE_TOUCH_KM * k:
                continue
            head = next((p for p in path if math.hypot(p[0] - x, p[1] - y) >= ROUTE_HEADING_KM * k), path[-1])
            crosses = rt.get("id") in lake_cross or any(water.is_lake(px, py) for px, py in pts)
            out.append({"id": rt.get("id"), "bearing": bearing_deg(head[0] - x, head[1] - y), "lake_crossing": crosses})
            break
    return out


def check_town(
    doc: dict[str, Any], node: dict[str, Any], lock: dict[str, Any], plan: dict[str, Any] | None, label: str, gates: bool = True
) -> tuple[list[str], dict[str, Any]]:
    """EV-1 shoreline sectors + EV-2 gates for one locked town. Returns (failures, details for the diagnostic card)."""
    water = Step4Water(doc)
    x, y = float(node["x_km"]), float(node["y_km"])
    probe = probe_radii_km(doc["frame_km"])
    fr2 = sector_fracs(x, y, water.is_water, probe)
    fr3 = plan_sector_fracs(plan) if plan else {}
    failures: list[str] = []
    declared = "water_wrap_dirs" in lock or "dry_dirs" in lock
    if declared:
        want_water, want_dry = list(lock.get("water_wrap_dirs") or []), list(lock.get("dry_dirs") or [])
        if fr3:
            failures += [f"{label} EV-1: lock water_wrap_dir {d} but 3D plan has {fr3[d]:.2f} water there" for d in want_water if fr3[d] < PLAN_WATER_MIN]
            failures += [f"{label} EV-1: lock dry_dir {d} but 3D plan has {fr3[d]:.2f} water there" for d in want_dry if fr3[d] > PLAN_DRY_MAX]
            want_water += [d for d in DIRS8 if fr3[d] >= PLAN_WATER_MIN and d not in want_water + want_dry]
            want_dry += [d for d in DIRS8 if fr3[d] <= PLAN_DRY_MAX and d not in want_water + want_dry]
    elif fr3:
        want_water = [d for d in DIRS8 if fr3[d] >= PLAN_WATER_MIN]
        want_dry = [d for d in DIRS8 if fr3[d] <= PLAN_DRY_MAX]
    else:
        want_water, want_dry = [], []
        failures.append(f"{label} EV-1: no water_wrap_dirs/dry_dirs and no 3D town plan to derive them from")
    sectors = {}
    for d in DIRS8:
        role = "water" if d in want_water else "dry" if d in want_dry else "free"
        ok = role == "free" or (fr2[d] >= WATER_FRAC_MIN if role == "water" else fr2[d] <= WATER_FRAC_MIN)
        sectors[d] = {"role": role, "frac2d": round(fr2[d], 3), "frac3d": round(fr3[d], 3) if fr3 else None, "ok": ok}
        if not ok:
            cmp = "<" if role == "water" else ">"
            failures.append(f"{label} EV-1: {d} must be {role} but Step 4 water_frac {fr2[d]:.2f} {cmp} {WATER_FRAC_MIN} at ({x}, {y})")

    gate_rows: list[dict[str, Any]] = []
    if plan and gates:
        nodes = {n["id"]: n for n in plan["nodes"]}
        routes = _routes_at(doc, x, y, water)
        w3 = plan_water_fn(plan)
        radii = _plan_radii(plan)
        for g in plan.get("gates") or []:
            gn = nodes[g["node"]]
            b = bearing_deg(float(gn["x"]), float(gn["z"]))
            facing_water = wedge_frac(0.0, 0.0, b, radii, w3) >= PLAN_WATER_MIN
            f2 = wedge_frac(x, y, b, probe, water.is_water)
            ok_routes = [r["id"] for r in routes if angle_gap(r["bearing"], b) <= GATE_ROUTE_CONE_DEG and not r["lake_crossing"]]
            if facing_water:
                ok = f2 >= WATER_FRAC_MIN
                why = f"faces 3D water but Step 4 water_frac {f2:.2f} < {WATER_FRAC_MIN}"
            else:
                ok = f2 < WATER_FRAC_MIN and bool(ok_routes)
                why = f"dry gate needs dry Step 4 land (water_frac {f2:.2f}) and a non-lake route within +/-{GATE_ROUTE_CONE_DEG:.0f} deg (routes {[(r['id'], round(r['bearing'])) for r in routes]})"
            gate_rows.append({"id": g.get("id"), "bearing": round(b, 1), "water": facing_water, "frac2d": round(f2, 3), "routes": ok_routes, "ok": ok})
            if not ok:
                failures.append(f"{label} EV-2: gate {g.get('id')} at {b:.0f} deg {why}")
    return failures, {"x": x, "y": y, "sectors": sectors, "gates": gate_rows}


def check_spacing(doc: dict[str, Any], locks: dict[str, dict[str, Any]], plans: dict[str, dict[str, Any] | None], label: str) -> tuple[list[str], dict[str, Any]]:
    """EV-3: tier budgets, town pair 3D/2D clearance, locked-town island and sibling clearance."""
    failures: list[str] = []
    ppk = wtg.resolve_px_per_km(doc["frame_km"])
    towns = [n for n in doc.get("nodes") or [] if n.get("kind") == "town"]
    info: dict[str, dict[str, Any]] = {}
    for t in towns:
        lock, plan = locks.get(t["id"]), plans.get(t["id"])
        r3_max, r2_max = TIER_BUDGETS[tier_of(lock)]
        r3 = plan_radius_m(plan) if plan else r3_max
        r2 = round(r3 * ICON_PX_PER_M) if plan else PLAIN_TOWN_ICON_PX
        info[t["id"]] = {"x": float(t["x_km"]), "y": float(t["y_km"]), "r3": r3, "r2": r2, "tier": tier_of(lock)}
        if plan and r3 > r3_max:
            failures.append(f"{label} EV-3: {t['id']} 3D radius {r3:.1f} m > {r3_max:.0f} m budget for tier {tier_of(lock)}")
        if plan and r2 > r2_max:
            failures.append(f"{label} EV-3: {t['id']} 2D icon radius {r2} px > {r2_max} px budget for tier {tier_of(lock)}")
    ids = sorted(info)
    for i, a in enumerate(ids):
        for b in ids[i + 1 :]:
            A, B = info[a], info[b]
            d_km = math.hypot(A["x"] - B["x"], A["y"] - B["y"])
            if d_km * 1000.0 < (A["r3"] + B["r3"]) * SPACING_3D_FACTOR:
                failures.append(f"{label} EV-3: towns {a} / {b} are {d_km * 1000:.0f} m apart < 3D clearance {(A['r3'] + B['r3']) * SPACING_3D_FACTOR:.0f} m")
            if A["r2"] + B["r2"] + ICON_GAP_PX > d_km * ppk:
                failures.append(f"{label} EV-3: town icons {a} / {b} overlap ({d_km * ppk:.0f} px < {A['r2']} + {B['r2']} + {ICON_GAP_PX} px)")
    water = Step4Water(doc)
    siblings = []
    for tid, lock in locks.items():
        if tid not in info:
            continue
        T = info[tid]
        for ring in water.islands():
            inside = wtg.point_in_polygon(T["x"], T["y"], ring)
            d_px = dist_to_ring(T["x"], T["y"], ring) * ppk
            if inside or d_px < T["r2"] + ISLAND_MARGIN_PX:
                failures.append(f"{label} EV-3: {tid} icon r={T['r2']} px is {d_px:.0f} px from a lake island (< r + {ISLAND_MARGIN_PX} px)")
        need = sibling_clearance_km(lock, ppk)
        did = lock.get("district_id")
        for n in doc.get("nodes") or []:
            if n.get("kind") == "town" or n.get("district_id") != did:
                continue
            d_km = math.hypot(float(n["x_km"]) - T["x"], float(n["y_km"]) - T["y"])
            siblings.append({"id": n["id"], "x": float(n["x_km"]), "y": float(n["y_km"]), "d": round(d_km, 3), "ok": d_km >= need})
            if d_km < need:
                failures.append(f"{label} EV-3: {n['id']} is {d_km:.3f} km from locked town {tid} (< {need} km sibling clearance)")
    return failures, {"towns": info, "siblings": siblings}


def check_early_parity(cid: str, doc: dict[str, Any], locks: list[dict[str, Any]], root: Path = ROOT) -> tuple[list[str], dict[str, Any]]:
    """EV-1..3 for every town lock of `cid` against its Step 4 doc."""
    label = f"[{cid}]"
    failures: list[str] = []
    mine = {lk["town_id"]: lk for lk in locks if lk.get("region_id") == cid}
    plans: dict[str, dict[str, Any] | None] = {}
    towns: dict[str, Any] = {}
    nodes = {n.get("id"): n for n in doc.get("nodes") or []}
    for tid, lock in sorted(mine.items()):
        path = discover_town_plan(lock, root)
        plan = None
        if path is not None:
            try:
                plan = load_town_plan(path)
            except ValueError as exc:
                failures.append(f"{label} EV-1: {tid} {exc}")
        elif lock.get("status") == "locked_phase4":
            failures.append(f"{label} EV-1: {tid} is locked_phase4 but has no town_3d_plan")
        plans[tid] = plan
        node = nodes.get(tid)
        if node is None:
            failures.append(f"{label} EV-1: locked town {tid} is not a Step 4 node")
            continue
        f, d = check_town(doc, node, lock, plan, f"{label} {tid}")
        failures += f
        towns[tid] = {**d, "plan": path.relative_to(root).as_posix() if path and path.is_relative_to(root) else str(path) if path else None, "plan_doc": plan}
    f, spacing = check_spacing(doc, {t: mine[t] for t in towns}, plans, label)
    return failures + f, {"towns": towns, "spacing": spacing}


# ---------------------------------------------------------------- diagnostic card
CARD = 520


def render_card(cid: str, doc: dict[str, Any], details: dict[str, Any], failures: list[str]) -> bytes:
    """Side by side per locked town: 3D top-down schematic | Step 4 shoreline crop with sector wedges, icon ring, siblings."""
    towns = details["towns"]
    font = ImageFont.load_default()
    rows = max(1, len(towns))
    sheet = Image.new("RGB", (CARD * 2, CARD * rows + 24), (16, 18, 24))
    d = ImageDraw.Draw(sheet)
    d.text((8, 6), f"{cid} early parity: {'PASS' if not failures else f'FAIL ({len(failures)})'}", fill=(255, 255, 255) if not failures else (255, 120, 110), font=font)
    water = Step4Water(doc)
    spacing = details["spacing"]
    ppk = wtg.resolve_px_per_km(doc["frame_km"])
    for row, (tid, t) in enumerate(sorted(towns.items())):
        oy = 24 + row * CARD
        plan = t.get("plan_doc")
        if plan:
            scale = (CARD / 2 - 20) / (plan_radius_m(plan) * 1.25)
            c = (CARD / 2, oy + CARD / 2)

            def p3(x: float, z: float) -> tuple[float, float]:
                return c[0] + x * scale, c[1] + z * scale

            for w in plan.get("water") or []:
                d.polygon([p3(float(a), float(b)) for a, b in w["polygon"]], fill=(50, 110, 200))
            for n in plan["nodes"]:
                px, py = p3(float(n["x"]), float(n["z"]))
                d.ellipse((px - 1.5, py - 1.5, px + 1.5, py + 1.5), fill=(220, 210, 180))
            for g in t["gates"]:
                a = math.radians(g["bearing"])
                r = plan_radius_m(plan) * scale
                gx, gy = c[0] + r * math.sin(a), c[1] - r * math.cos(a)
                d.line((c, (gx, gy)), fill=(90, 220, 120) if g["ok"] else (240, 80, 70), width=2)
                d.text((gx + 3, gy), str(g["id"]), fill=(255, 255, 255), font=font)
        d.text((6, oy + 4), f"3D plan {t.get('plan') or '(none)'}", fill=(200, 200, 200), font=font)
        span = 0.9 * km_scale(ppk)
        kx = CARD / (2 * span)
        x0, y0 = t["x"] - span, t["y"] - span
        crop = Image.new("RGB", (CARD, CARD), (150, 170, 100))
        cd = ImageDraw.Draw(crop)
        for j in range(0, CARD, 4):
            for i in range(0, CARD, 4):
                if water.is_water(x0 + (i + 2) / kx, y0 + (j + 2) / kx):
                    cd.rectangle((i, j, i + 3, j + 3), fill=(50, 110, 200))
        cx = cy = CARD / 2
        for i, (name, s) in enumerate(t["sectors"].items()):
            col = (170, 170, 170) if s["role"] == "free" else (90, 220, 120) if s["ok"] else (240, 80, 70)
            r = probe_radii_km(ppk)[-1] * kx
            cd.pieslice((cx - r, cy - r, cx + r, cy + r), i * 45 - 90 - 22.5, i * 45 - 90 + 22.5, outline=col, width=2)
            lx, ly = cx + (r + 14) * math.sin(math.radians(i * 45)), cy - (r + 14) * math.cos(math.radians(i * 45))
            cd.text((lx - 10, ly - 5), f"{name} {s['frac2d']:.2f}", fill=col, font=font)
        town = spacing["towns"].get(tid)
        if town:
            r2 = town["r2"] / ppk * kx
            for k in range(0, 360, 12):
                cd.arc((cx - r2, cy - r2, cx + r2, cy + r2), k, k + 6, fill=(255, 230, 120), width=2)
        for s in spacing["siblings"]:
            sx, sy = (s["x"] - x0) * kx, (s["y"] - y0) * kx
            cd.ellipse((sx - 4, sy - 4, sx + 4, sy + 4), fill=(90, 220, 120) if s["ok"] else (240, 80, 70))
            cd.text((sx + 5, sy - 5), f"{s['id']} {s['d']:.2f}km", fill=(255, 255, 255), font=font)
        cd.ellipse((cx - 3, cy - 3, cx + 3, cy + 3), fill=(255, 255, 255))
        cd.text((6, 4), f"Step 4 {tid} ({t['x']}, {t['y']})", fill=(255, 255, 255), font=font)
        sheet.paste(crop, (CARD, oy))
    buf = BytesIO()
    sheet.save(buf, format="PNG")
    return buf.getvalue()


# ---------------------------------------------------------------- EV-4 underlay drift
def water_mask_rows(doc: dict[str, Any], size: tuple[int, int]) -> list[int]:
    """Step 4 water rasterized at `size` px as one int bitmask per row (bit i = column i)."""
    w, h = size
    kx, ky = w / float(doc["frame_km"]["width_km"]), h / float(doc["frame_km"]["height_km"])
    im = Image.new("L", size, 0)
    d = ImageDraw.Draw(im)

    def px(ring: Any) -> list[tuple[float, float]]:
        return [(float(a) * kx, float(b) * ky) for a, b in ring]

    land = [doc.get("landmass_km") or [], *(doc.get("islands_km") or []), *(doc.get("delta_islands_km") or [])]
    if any(len(r) >= 3 for r in land):
        im.paste(255, (0, 0, w, h))
        for r in land:
            if len(r) >= 3:
                d.polygon(px(r), fill=0)
    for hy in doc.get("hydrology") or []:
        if hy.get("kind") == "lake":
            d.polygon(px(hy.get("outer_polygon_km") or hy["polygon_km"]), fill=255)
            for isle in hy.get("island_polygons_km") or []:
                if len(isle) >= 3:
                    d.polygon(px(isle), fill=0)
        elif hy.get("kind") in ("river", "creek") and len(hy.get("banks_polygon_km") or []) >= 3:
            d.polygon(px(hy["banks_polygon_km"]), fill=255)
    return _rows(im)


def _rows(im: Image.Image) -> list[int]:
    w = im.width
    data = im.point(lambda v: 255 if v >= 128 else 0).convert("1").tobytes()
    stride = (w + 7) // 8
    out = []
    for y in range(im.height):
        row = int.from_bytes(data[y * stride : (y + 1) * stride], "big") >> (stride * 8 - w)
        out.append(int(f"{row:0{w}b}"[::-1], 2) if row else 0)
    return out


def underlay_water_rows(path: Path, size: tuple[int, int] | None = None) -> list[int]:
    with Image.open(path) as im:
        hsv = im.convert("RGB").convert("HSV")
    if size and hsv.size != size:
        hsv = hsv.resize(size, Image.Resampling.NEAREST)
    hmin, hmax, smin, vmin = UNDERLAY_HSV
    h, s, v = hsv.split()
    m = Image.merge("RGB", (h.point(lambda x: 255 if hmin <= x <= hmax else 0), s.point(lambda x: 255 if x >= smin else 0), v.point(lambda x: 255 if x >= vmin else 0)))
    r, g, b = m.split()
    mask = Image.composite(Image.composite(r, Image.new("L", m.size, 0), g), Image.new("L", m.size, 0), b)
    return _rows(mask)


def _downsample(rows: list[int], w: int, f: int) -> tuple[list[int], int]:
    cw = (w + f - 1) // f
    out = []
    for y0 in range(0, len(rows), f):
        acc = 0
        for row in rows[y0 : y0 + f]:
            acc |= row
        bits = 0
        for c in range(cw):
            if (acc >> (c * f)) & ((1 << f) - 1):
                bits |= 1 << c
        out.append(bits)
    return out, cw


def _iou(a: list[int], b: list[int], w: int, dx: int, dy: int) -> float:
    """IoU of `a` with `b` shifted by (dx, dy); bits shifted out of the frame are dropped."""
    full = (1 << w) - 1
    inter = ua = ub = 0
    for y, row in enumerate(a):
        sy = y - dy
        src = b[sy] if 0 <= sy < len(b) else 0
        sh = ((src << dx) if dx >= 0 else (src >> -dx)) & full
        inter += (row & sh).bit_count()
        ua += row.bit_count()
        ub += sh.bit_count()
    union = ua + ub - inter
    return inter / union if union else 0.0


def underlay_drift(ref: list[int], got: list[int], w: int) -> dict[str, Any]:
    """Coarse 4x search +/-48 px, then 1x refine +/-4 px: the shift that best aligns the underlay water with Step 4."""
    cref, cw = _downsample(ref, w, COARSE)
    cgot, _ = _downsample(got, w, COARSE)
    r = COARSE_RANGE_PX // COARSE
    _, _, cdx, cdy = max((_iou(cref, cgot, cw, dx, dy), -(abs(dx) + abs(dy)), dx, dy) for dy in range(-r, r + 1) for dx in range(-r, r + 1))
    fine = {(dx, dy) for dy in range(cdy * COARSE - FINE_RANGE_PX, cdy * COARSE + FINE_RANGE_PX + 1) for dx in range(cdx * COARSE - FINE_RANGE_PX, cdx * COARSE + FINE_RANGE_PX + 1)}
    best = max((_iou(ref, got, w, dx, dy), -(abs(dx) + abs(dy)), dx, dy) for dx, dy in fine | {(0, 0)})
    best_iou, _, dx, dy = best
    return {"dx": -dx, "dy": -dy, "best_iou": round(best_iou, 4), "iou_at_zero": round(_iou(ref, got, w, 0, 0), 4)}


def check_underlay_drift(cid: str, doc: dict[str, Any], underlay: Path) -> tuple[list[str], dict[str, Any]]:
    with Image.open(underlay) as im:
        size = im.size
    w, h = size
    ref = water_mask_rows(doc, size)
    got = underlay_water_rows(underlay)
    res = underlay_drift(ref, got, w)
    ref_pct = 100.0 * sum(r.bit_count() for r in ref) / (w * h)
    inland_lake = any(hy.get("kind") == "lake" and hy.get("water_body") == "inland_lake" for hy in doc.get("hydrology") or [])
    iou_min = IOU_MIN_LAKE if ref_pct >= LAKE_WATER_PCT and inland_lake else IOU_MIN
    ratio = res["iou_at_zero"] / max(res["best_iou"], 1e-6)
    res.update(drift_px=round(math.hypot(res["dx"], res["dy"]), 3), ref_water_pct=round(ref_pct, 3), iou_min=iou_min, ratio=round(ratio, 4))
    label = f"[{cid}] EV-4 {underlay.name}"
    frame = doc["frame_km"]
    ppk = wtg.resolve_px_per_km(frame)
    want = (math.floor(frame["width_km"] * ppk + 0.5 + 1e-9), math.floor(frame["height_km"] * ppk + 0.5 + 1e-9))
    failures = [] if size == want else [f"{label}: size {size} != Step 4 frame {want} px (stale underlay)"]
    if res["drift_px"] > DRIFT_MAX_PX:
        failures.append(f"{label}: underlay water is shifted ({res['dx']}, {res['dy']}) px = {res['drift_px']} px > {DRIFT_MAX_PX} px from Step 4")
    if res["iou_at_zero"] < iou_min:
        failures.append(f"{label}: water IoU at zero shift {res['iou_at_zero']} < {iou_min} (Step 4 water {res['ref_water_pct']}%)")
    if ratio < IOU_RATIO_MIN:
        failures.append(f"{label}: IoU at zero / best IoU {res['ratio']} < {IOU_RATIO_MIN}")
    return failures, res
