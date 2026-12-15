#!/usr/bin/env python3
"""Self-contained pure-stdlib validator for Atlas 2D World Master Maps (MM-*).

Enforces:
  - Strict JSON parsing (rejects NaN / Infinity / -Infinity)
  - Schema-driven Draft 2020-12 subset validation (all 19 schema keywords)
  - Canonical JSON serialization & lock sign-off hash parity (MM-K01, MM-K02)
  - NW Y-down winding (positive shoelace area) & compass bearing parity
  - Non-convex 2D geometry (ear-clipping triangulation + triangle-triangle overlap,
    lake island hole subtraction)
  - Full MM-S01..S08, MM-G01..G08, MM-R01..R08, MM-RD01..RD06, MM-L01..L07, MM-K01..K04
  - Alle Wave 2A L1/L2/L3 handoffs
"""
from __future__ import annotations

import argparse
import hashlib
import heapq
import json
import math
import os
import re
import sys
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Constants & defaults (§4.3)
# ---------------------------------------------------------------------------

DEFAULT_ROAD_TIERS: dict[str, dict[str, float]] = {
    "highway": {"width_m": 12.0, "max_grade_pct": 12.0},
    "main": {"width_m": 8.0, "max_grade_pct": 12.0},
    "secondary": {"width_m": 5.0, "max_grade_pct": 15.0},
    "trail": {"width_m": 3.0, "max_grade_pct": 20.0},
    "path": {"width_m": 1.8, "max_grade_pct": 20.0},
}
DEFAULT_ROAD_GRADE_HARD_MAX_PCT = 20.0

COMPASS_CENTERS_DEG: dict[str, float] = {
    "N": 0.0,
    "NE": 45.0,
    "E": 90.0,
    "SE": 135.0,
    "S": 180.0,
    "SW": 225.0,
    "W": 270.0,
    "NW": 315.0,
}

RUN_SPEED_M_S = 4.4
LEGACY_PLAN_FILENAMES = (
    "maro_bell_v2.json",
    "maro_bell_v3_town.json",
    "maro_bell_v3_slice.json",
)

_K04_REPO_SPLIT = "task:TASK-ATLASWORLD-3-REPO-SPLIT"
_K04_REASON = "legacy v2/v3 town pipeline held under #350 until the 3-repo split retires it"
# (file, legacy_plan, tracked_ref, reason): every waiver must name a tracking ref.
MM_K04_TRACKED_WAIVERS: tuple[tuple[str, str, str, str], ...] = (
    ("tools/town_pipeline_v2/generate_maro_bell_v2_masterplan.py", "maro_bell_v2.json", _K04_REPO_SPLIT, _K04_REASON),
    ("tools/town_pipeline_v2/bake_maro_bell_v2_tscn.py", "maro_bell_v2.json", _K04_REPO_SPLIT, _K04_REASON),
    ("tools/town_pipeline_v2/sync_to_content_map.py", "maro_bell_v2.json", _K04_REPO_SPLIT, _K04_REASON),
    ("tools/town_pipeline_v2/build_maro_bell_v2.py", "maro_bell_v2.json", _K04_REPO_SPLIT, _K04_REASON),
    ("tools/town_pipeline_v3/build_town_finish_kit.py", "maro_bell_v3_town.json", _K04_REPO_SPLIT, _K04_REASON),
    ("tools/town_pipeline_v3/author_maro_town.py", "maro_bell_v2.json", _K04_REPO_SPLIT, _K04_REASON),
    ("tools/town_pipeline_v3/author_maro_town.py", "maro_bell_v3_town.json", _K04_REPO_SPLIT, _K04_REASON),
    ("tools/town_pipeline_v3/author_maro_town.py", "maro_bell_v3_slice.json", _K04_REPO_SPLIT, _K04_REASON),
    ("tools/town_pipeline_v3/test_town_v3.py", "maro_bell_v3_town.json", _K04_REPO_SPLIT, _K04_REASON),
    ("tools/town_pipeline_v3/baseline_v2.py", "maro_bell_v2.json", _K04_REPO_SPLIT, _K04_REASON),
)

EPS = 1e-9
AREA_EPS = 1e-6


# ---------------------------------------------------------------------------
# Strict JSON & Canonical Hashing (G2, G3)
# ---------------------------------------------------------------------------

def _reject_json_constant(token: str) -> Any:
    raise ValueError(f"Non-standard JSON constant not allowed: {token}")


def load_strict_json(path: Path) -> tuple[Any, bytes]:
    raw = path.read_bytes()
    text = raw.decode("utf-8")
    obj = json.loads(text, parse_constant=_reject_json_constant)
    return obj, raw


def canonical_json_bytes(obj: Any) -> bytes:
    text = json.dumps(
        obj,
        sort_keys=True,
        indent=2,
        ensure_ascii=False,
        allow_nan=False,
    ) + "\n"
    return text.encode("utf-8")


def compute_master_map_sha256(obj: dict[str, Any]) -> str:
    for_hash = dict(obj)
    for_hash["lock"] = {
        "owner_signoff": None,
        "state": "review",
        "tag": None,
    }
    return hashlib.sha256(canonical_json_bytes(for_hash)).hexdigest()


# ---------------------------------------------------------------------------
# Draft 2020-12 Schema-Driven Subset Validator (G2)
# ---------------------------------------------------------------------------

def _json_equal(a: Any, b: Any) -> bool:
    if type(a) is bool or type(b) is bool:
        return type(a) is type(b) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if type(a) is not type(b):
        return False
    if isinstance(a, list):
        return len(a) == len(b) and all(_json_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_json_equal(a[k], b[k]) for k in a)
    return a == b


def _is_json_type(value: Any, expected: str) -> bool:
    if expected == "null":
        return value is None
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
        )
    if expected == "string":
        return isinstance(value, str)
    if expected == "array":
        return isinstance(value, list)
    if expected == "object":
        return isinstance(value, dict)
    return False


def _resolve_ref(root_schema: dict[str, Any], ref: str) -> dict[str, Any]:
    if not ref.startswith("#/"):
        raise ValueError(f"Unsupported external $ref: {ref}")
    cur: Any = root_schema
    for part in ref[2:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        if not isinstance(cur, dict) or part not in cur:
            raise ValueError(f"Unresolvable $ref: {ref}")
        cur = cur[part]
    if not isinstance(cur, dict):
        raise ValueError(f"$ref target is not an object schema: {ref}")
    return cur


def validate_against_schema(
    instance: Any,
    schema: dict[str, Any] | bool,
    root_schema: dict[str, Any] | None = None,
    path: str = "$",
) -> list[str]:
    if root_schema is None:
        if isinstance(schema, bool):
            return [] if schema else [f"{path}: disallowed by false schema"]
        if not isinstance(schema, dict):
            return [f"{path}: invalid root schema type {type(schema).__name__}"]
        root_schema = schema

    if isinstance(schema, bool):
        return [] if schema else [f"{path}: disallowed by false schema"]
    if not isinstance(schema, dict):
        return [f"{path}: invalid subschema type {type(schema).__name__}"]

    errors: list[str] = []

    if "$ref" in schema:
        target = _resolve_ref(root_schema, schema["$ref"])
        errors.extend(validate_against_schema(instance, target, root_schema, path))

    if "type" in schema:
        expected = schema["type"]
        types = expected if isinstance(expected, list) else [expected]
        if not any(_is_json_type(instance, t) for t in types):
            errors.append(
                f"{path}: expected type {expected}, got {type(instance).__name__}"
            )
            return errors

    if "const" in schema:
        if not _json_equal(instance, schema["const"]):
            errors.append(f"{path}: expected const {schema['const']!r}, got {instance!r}")

    if "enum" in schema:
        if not any(_json_equal(instance, choice) for choice in schema["enum"]):
            errors.append(f"{path}: value {instance!r} not in enum {schema['enum']!r}")

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if not math.isfinite(instance):
            errors.append(f"{path}: non-finite number {instance!r}")
        else:
            if "minimum" in schema and instance < schema["minimum"]:
                errors.append(f"{path}: {instance} < minimum {schema['minimum']}")
            if "maximum" in schema and instance > schema["maximum"]:
                errors.append(f"{path}: {instance} > maximum {schema['maximum']}")
            if "exclusiveMinimum" in schema and instance <= schema["exclusiveMinimum"]:
                errors.append(
                    f"{path}: {instance} <= exclusiveMinimum {schema['exclusiveMinimum']}"
                )
            if "exclusiveMaximum" in schema and instance >= schema["exclusiveMaximum"]:
                errors.append(
                    f"{path}: {instance} >= exclusiveMaximum {schema['exclusiveMaximum']}"
                )

    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            errors.append(
                f"{path}: string length {len(instance)} < minLength {schema['minLength']}"
            )
        if "pattern" in schema:
            pat = schema["pattern"]
            # In Python regex, '$' matches before a trailing '\n'; replace unescaped trailing '$' with '\Z'
            # to match JSON Schema (ECMA-262) semantics.
            if pat.endswith("$") and not pat.endswith("\\$"):
                pat = pat[:-1] + r"\Z"
            if re.search(pat, instance) is None:
                errors.append(
                    f"{path}: string {instance!r} does not match pattern {schema['pattern']!r}"
                )

    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errors.append(f"{path}: array length {len(instance)} < minItems {schema['minItems']}")
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            errors.append(f"{path}: array length {len(instance)} > maxItems {schema['maxItems']}")
        if schema.get("uniqueItems"):
            for i in range(len(instance)):
                for j in range(i + 1, len(instance)):
                    if _json_equal(instance[i], instance[j]):
                        errors.append(f"{path}: duplicate array items at indices {i} and {j}")
                        break
        prefix_len = 0
        if "prefixItems" in schema:
            prefix_schemas = schema["prefixItems"]
            prefix_len = len(prefix_schemas)
            for idx, subschema in enumerate(prefix_schemas):
                if idx < len(instance):
                    errors.extend(
                        validate_against_schema(
                            instance[idx], subschema, root_schema, f"{path}[{idx}]"
                        )
                    )
        if "items" in schema:
            items_schema = schema["items"]
            for idx in range(prefix_len, len(instance)):
                if items_schema is False:
                    errors.append(
                        f"{path}[{idx}]: additional array item beyond prefixItems ({prefix_len}) disallowed"
                    )
                elif items_schema is not True:
                    errors.extend(
                        validate_against_schema(
                            instance[idx], items_schema, root_schema, f"{path}[{idx}]"
                        )
                    )

    if isinstance(instance, dict):
        if "required" in schema:
            for req in schema["required"]:
                if req not in instance:
                    errors.append(f"{path}: missing required property {req!r}")
        props = schema.get("properties", {})
        for key, prop_schema in props.items():
            if key in instance:
                errors.extend(
                    validate_against_schema(
                        instance[key], prop_schema, root_schema, f"{path}.{key}"
                    )
                )
        if "additionalProperties" in schema:
            addl = schema["additionalProperties"]
            for key, val in instance.items():
                if key not in props:
                    if addl is False:
                        errors.append(f"{path}: additional property {key!r} is not allowed")
                    elif isinstance(addl, dict):
                        errors.extend(
                            validate_against_schema(val, addl, root_schema, f"{path}.{key}")
                        )

    if "oneOf" in schema:
        matches = 0
        sub_errors: list[list[str]] = []
        for sub in schema["oneOf"]:
            errs = validate_against_schema(instance, sub, root_schema, path)
            if not errs:
                matches += 1
            else:
                sub_errors.append(errs)
        if matches != 1:
            errors.append(
                f"{path}: expected exactly 1 oneOf branch to match, got {matches}"
            )

    if "if" in schema:
        if_errs = validate_against_schema(instance, schema["if"], root_schema, path)
        if not if_errs:
            if "then" in schema:
                errors.extend(
                    validate_against_schema(instance, schema["then"], root_schema, path)
                )
        else:
            if "else" in schema:
                errors.extend(
                    validate_against_schema(instance, schema["else"], root_schema, path)
                )

    return errors


# ---------------------------------------------------------------------------
# Pure-Stdlib 2D Geometry Engine (G4, G5)
# ---------------------------------------------------------------------------

Point2 = tuple[float, float]
Tri2 = tuple[Point2, Point2, Point2]


def _clean_ring(ring: list[list[float]] | list[Point2]) -> list[Point2]:
    pts = [(float(p[0]), float(p[1])) for p in ring]
    if len(pts) >= 2 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) <= EPS:
        pts = pts[:-1]
    dedup: list[Point2] = []
    for p in pts:
        if not dedup or math.hypot(p[0] - dedup[-1][0], p[1] - dedup[-1][1]) > EPS:
            dedup.append(p)
    if len(dedup) >= 2 and math.hypot(dedup[0][0] - dedup[-1][0], dedup[0][1] - dedup[-1][1]) <= EPS:
        dedup.pop()
    return dedup


def signed_area(ring: list[Point2]) -> float:
    n = len(ring)
    if n < 3:
        return 0.0
    total = 0.0
    for i in range(n):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % n]
        total += x1 * y2 - x2 * y1
    return 0.5 * total


def compass_bearing_deg(dx: float, dy: float) -> float:
    """NW Y-down (+x east, +y south) bearing: 0=N, 90=E, 180=S, 270=W."""
    return math.degrees(math.atan2(dx, -dy)) % 360.0


def angular_diff_deg(a: float, b: float) -> float:
    return abs(((a - b + 180.0) % 360.0) - 180.0)


def heading_unit_vec(heading_deg: float) -> Point2:
    rad = math.radians(heading_deg)
    return (math.sin(rad), -math.cos(rad))


def _cross(o: Point2, a: Point2, b: Point2) -> float:
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _on_segment(a: Point2, b: Point2, p: Point2, tol: float = 1e-9) -> bool:
    if abs(_cross(a, b, p)) > tol * max(1.0, math.hypot(b[0] - a[0], b[1] - a[1])):
        return False
    return (
        min(a[0], b[0]) - tol <= p[0] <= max(a[0], b[0]) + tol
        and min(a[1], b[1]) - tol <= p[1] <= max(a[1], b[1]) + tol
    )


def segments_intersect(a1: Point2, a2: Point2, b1: Point2, b2: Point2) -> bool:
    if (
        max(a1[0], a2[0]) < min(b1[0], b2[0]) - EPS
        or max(b1[0], b2[0]) < min(a1[0], a2[0]) - EPS
        or max(a1[1], a2[1]) < min(b1[1], b2[1]) - EPS
        or max(b1[1], b2[1]) < min(a1[1], a2[1]) - EPS
    ):
        return False
    d1 = _cross(a1, a2, b1)
    d2 = _cross(a1, a2, b2)
    d3 = _cross(b1, b2, a1)
    d4 = _cross(b1, b2, a2)
    if ((d1 > EPS and d2 < -EPS) or (d1 < -EPS and d2 > EPS)) and (
        (d3 > EPS and d4 < -EPS) or (d3 < -EPS and d4 > EPS)
    ):
        return True
    if abs(d1) <= EPS and _on_segment(a1, a2, b1):
        return True
    if abs(d2) <= EPS and _on_segment(a1, a2, b2):
        return True
    if abs(d3) <= EPS and _on_segment(b1, b2, a1):
        return True
    if abs(d4) <= EPS and _on_segment(b1, b2, a2):
        return True
    return False


def is_simple_polygon(ring: list[Point2]) -> bool:
    n = len(ring)
    if n < 3:
        return False
    for i in range(n):
        a1 = ring[i]
        a2 = ring[(i + 1) % n]
        if math.hypot(a2[0] - a1[0], a2[1] - a1[1]) <= EPS:
            return False
    for i in range(n):
        a1 = ring[i]
        a2 = ring[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            b1 = ring[j]
            b2 = ring[(j + 1) % n]
            if segments_intersect(a1, a2, b1, b2):
                return False
    # Check adjacent edges do not fold back 180 deg onto each other
    for i in range(n):
        p_prev = ring[(i - 1) % n]
        p_curr = ring[i]
        p_next = ring[(i + 1) % n]
        if abs(_cross(p_prev, p_curr, p_next)) <= EPS:
            dot = (p_curr[0] - p_prev[0]) * (p_next[0] - p_curr[0]) + (
                p_curr[1] - p_prev[1]
            ) * (p_next[1] - p_curr[1])
            if dot < -EPS:
                return False
    return True


def point_to_segment_dist(p: Point2, a: Point2, b: Point2) -> float:
    dx = b[0] - a[0]
    dy = b[1] - a[1]
    l2 = dx * dx + dy * dy
    if l2 <= EPS * EPS:
        return math.hypot(p[0] - a[0], p[1] - a[1])
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2))
    proj_x = a[0] + t * dx
    proj_y = a[1] + t * dy
    return math.hypot(p[0] - proj_x, p[1] - proj_y)


def point_to_polygon_boundary_dist(p: Point2, ring: list[Point2]) -> float:
    n = len(ring)
    if n == 0:
        return float("inf")
    best = float("inf")
    for i in range(n):
        d = point_to_segment_dist(p, ring[i], ring[(i + 1) % n])
        if d < best:
            best = d
    return best


def point_to_polyline_dist(p: Point2, pts: list[Point2]) -> float:
    if len(pts) == 0:
        return float("inf")
    if len(pts) == 1:
        return math.hypot(p[0] - pts[0][0], p[1] - pts[0][1])
    best = float("inf")
    for i in range(len(pts) - 1):
        d = point_to_segment_dist(p, pts[i], pts[i + 1])
        if d < best:
            best = d
    return best


def _on_ring(p: Point2, ring: list[Point2], tol: float) -> bool:
    px, py = p
    n = len(ring)
    for i in range(n):
        a, b = ring[i], ring[(i + 1) % n]
        if px < min(a[0], b[0]) - tol or px > max(a[0], b[0]) + tol:
            continue
        if py < min(a[1], b[1]) - tol or py > max(a[1], b[1]) + tol:
            continue
        if point_to_segment_dist(p, a, b) <= tol:
            return True
    return False


def point_in_polygon(p: Point2, ring: list[Point2], include_boundary: bool = True) -> bool:
    n = len(ring)
    if n < 3:
        return False
    if _on_ring(p, ring, 1e-7):
        return include_boundary
    inside = False
    px, py = p
    j = n - 1
    for i in range(n):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if ((yi > py) != (yj > py)) and (
            px < (xj - xi) * (py - yi) / (yj - yi) + xi
        ):
            inside = not inside
        j = i
    return inside


def _point_in_triangle_inclusive(p: Point2, a: Point2, b: Point2, c: Point2) -> bool:
    c1 = _cross(a, b, p)
    c2 = _cross(b, c, p)
    c3 = _cross(c, a, p)
    return c1 >= -1e-10 and c2 >= -1e-10 and c3 >= -1e-10


def triangulate_polygon(ring: list[Point2]) -> list[Tri2]:
    """Ear-clipping triangulation of a simple polygon (convex or non-convex)."""
    pts = list(ring)
    if len(pts) < 3:
        return []
    area = signed_area(pts)
    if abs(area) <= EPS:
        return []
    if area < 0:
        pts.reverse()

    # Remove strictly collinear vertices
    cleaned: list[Point2] = []
    n = len(pts)
    for i in range(n):
        prev_p = pts[(i - 1) % n]
        curr_p = pts[i]
        next_p = pts[(i + 1) % n]
        if abs(_cross(prev_p, curr_p, next_p)) > 1e-10:
            cleaned.append(curr_p)
    pts = cleaned
    if len(pts) < 3:
        return []

    tris: list[Tri2] = []
    indices = list(range(len(pts)))
    guard = 0
    max_iters = len(pts) * len(pts) + 10

    while len(indices) > 3 and guard < max_iters:
        guard += 1
        ear_found = False
        m = len(indices)
        for i in range(m):
            i_prev = indices[(i - 1) % m]
            i_curr = indices[i]
            i_next = indices[(i + 1) % m]
            a, b, c = pts[i_prev], pts[i_curr], pts[i_next]
            if _cross(a, b, c) <= 1e-10:
                continue
            has_inside = False
            for j in range(m):
                idx = indices[j]
                if idx in (i_prev, i_curr, i_next):
                    continue
                if _point_in_triangle_inclusive(pts[idx], a, b, c):
                    has_inside = True
                    break
            if not has_inside:
                tris.append((a, b, c))
                indices.pop(i)
                ear_found = True
                break
        if not ear_found:
            # Relax collinearity fallback if numerical degeneracy occurs
            for i in range(m):
                i_prev = indices[(i - 1) % m]
                i_curr = indices[i]
                i_next = indices[(i + 1) % m]
                a, b, c = pts[i_prev], pts[i_curr], pts[i_next]
                if _cross(a, b, c) >= -1e-10:
                    tris.append((a, b, c))
                    indices.pop(i)
                    ear_found = True
                    break
            if not ear_found:
                break

    if len(indices) == 3:
        a, b, c = pts[indices[0]], pts[indices[1]], pts[indices[2]]
        if _cross(a, b, c) > 1e-12:
            tris.append((a, b, c))
    return tris


def _bbox(pts: list[Point2] | Tri2) -> tuple[float, float, float, float]:
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def _bbox_overlap(
    a: tuple[float, float, float, float], b: tuple[float, float, float, float]
) -> bool:
    return not (a[2] < b[0] - EPS or b[2] < a[0] - EPS or a[3] < b[1] - EPS or b[3] < a[1] - EPS)


def _clip_convex_by_halfplane(
    poly: list[Point2], edge_a: Point2, edge_b: Point2
) -> list[Point2]:
    if not poly:
        return []
    out: list[Point2] = []
    n = len(poly)
    for i in range(n):
        curr = poly[i]
        prev = poly[(i - 1) % n]
        c_in = _cross(edge_a, edge_b, curr) >= -1e-11
        p_in = _cross(edge_a, edge_b, prev) >= -1e-11
        if c_in != p_in:
            # Compute line intersection between (prev, curr) and (edge_a, edge_b)
            x1, y1 = prev
            x2, y2 = curr
            x3, y3 = edge_a
            x4, y4 = edge_b
            denom = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
            if abs(denom) > 1e-15:
                # Clamp: the -1e-11 in/out band can split two same-side vertices, and an unclamped t
                # then lands off the segment and folds a spike into the piece (#617).
                t = min(1.0, max(0.0, ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / denom))
                out.append((x1 + t * (x2 - x1), y1 + t * (y2 - y1)))
        if c_in:
            out.append(curr)
    return out


def triangle_intersection_area(t1: Tri2, t2: Tri2) -> float:
    if not _bbox_overlap(_bbox(t1), _bbox(t2)):
        return 0.0
    poly: list[Point2] = list(t1)
    for i in range(3):
        poly = _clip_convex_by_halfplane(poly, t2[i], t2[(i + 1) % 3])
        if len(poly) < 3:
            return 0.0
    return max(0.0, signed_area(poly))


def polygon_intersection_area(
    ring_a: list[Point2],
    ring_b: list[Point2],
    tris_a: list[Tri2] | None = None,
    tris_b: list[Tri2] | None = None,
) -> float:
    if len(ring_a) < 3 or len(ring_b) < 3:
        return 0.0
    if not _bbox_overlap(_bbox(ring_a), _bbox(ring_b)):
        return 0.0
    ta = tris_a if tris_a is not None else triangulate_polygon(ring_a)
    tb = tris_b if tris_b is not None else triangulate_polygon(ring_b)
    if not ta or not tb:
        return 0.0
    tb_boxes = [_bbox(t) for t in tb]
    total = 0.0
    for t1 in ta:
        b1 = _bbox(t1)
        for t2, b2 in zip(tb, tb_boxes):
            if _bbox_overlap(b1, b2):
                total += triangle_intersection_area(t1, t2)
    return total


def segment_to_capsule_tris(p0: Point2, p1: Point2, half_w: float) -> list[Tri2]:
    dx = p1[0] - p0[0]
    dy = p1[1] - p0[1]
    length = math.hypot(dx, dy)
    if length <= EPS or half_w <= EPS:
        return []
    nx = -dy / length * half_w
    ny = dx / length * half_w
    # Oriented positively in NW Y-down:
    # (p0 + n) -> (p0 - n) -> (p1 - n) -> (p1 + n)
    v0 = (p0[0] + nx, p0[1] + ny)
    v1 = (p0[0] - nx, p0[1] - ny)
    v2 = (p1[0] - nx, p1[1] - ny)
    v3 = (p1[0] + nx, p1[1] + ny)
    quad = [v0, v1, v2, v3]
    if signed_area(quad) < 0:
        quad.reverse()
    return [(quad[0], quad[1], quad[2]), (quad[0], quad[2], quad[3])]


def river_bank_tris(centreline: list[list[float]]) -> list[Tri2]:
    tris: list[Tri2] = []
    for i in range(len(centreline) - 1):
        p0 = (float(centreline[i][0]), float(centreline[i][1]))
        p1 = (float(centreline[i + 1][0]), float(centreline[i + 1][1]))
        w0 = float(centreline[i][3])
        w1 = float(centreline[i + 1][3])
        dx = p1[0] - p0[0]
        dy = p1[1] - p0[1]
        length = math.hypot(dx, dy)
        if length <= EPS:
            continue
        nx = -dy / length
        ny = dx / length
        v0 = (p0[0] + nx * (w0 * 0.5), p0[1] + ny * (w0 * 0.5))
        v1 = (p0[0] - nx * (w0 * 0.5), p0[1] - ny * (w0 * 0.5))
        v2 = (p1[0] - nx * (w1 * 0.5), p1[1] - ny * (w1 * 0.5))
        v3 = (p1[0] + nx * (w1 * 0.5), p1[1] + ny * (w1 * 0.5))
        quad = [v0, v1, v2, v3]
        if signed_area(quad) < 0:
            quad.reverse()
        tris.append((quad[0], quad[1], quad[2]))
        tris.append((quad[0], quad[2], quad[3]))
    return tris


def tris_polygon_overlap_area(tris: list[Tri2], ring: list[Point2], ring_tris: list[Tri2]) -> float:
    if not tris or not ring_tris:
        return 0.0
    r_boxes = [_bbox(t) for t in ring_tris]
    total = 0.0
    for t1 in tris:
        b1 = _bbox(t1)
        for t2, b2 in zip(ring_tris, r_boxes):
            if _bbox_overlap(b1, b2):
                total += triangle_intersection_area(t1, t2)
    return total


def polyline_intersects_polygon(pts: list[Point2], ring: list[Point2]) -> bool:
    if len(pts) < 2 or len(ring) < 3:
        return False
    for p in pts:
        if point_in_polygon(p, ring, include_boundary=True):
            return True
    n = len(ring)
    for i in range(len(pts) - 1):
        a1, a2 = pts[i], pts[i + 1]
        for j in range(n):
            b1, b2 = ring[j], ring[(j + 1) % n]
            if segments_intersect(a1, a2, b1, b2):
                return True
    return False


# A region is a list of disjoint, positive-winding convex pieces (the same algebra as
# map-forge verify_world_zone_crosscheck.py, so MM-L07 areas match its waterDiff).
Region = list[list[Point2]]
WET_CONTACT_M = 1e-6
NO_RECEIVER = object()  # a legacy zone water row with no receiver key at all
RECEIVER_KINDS = ("lake", "river", "frame_outflow")


def _segment_edge_params(p: Point2, q: Point2, a: Point2, b: Point2) -> list[float]:
    """Parameters t in [0, 1] along p->q where it meets edge a->b (both ends of a collinear overlap)."""
    dx, dy = q[0] - p[0], q[1] - p[1]
    ex, ey = b[0] - a[0], b[1] - a[1]
    apx, apy = a[0] - p[0], a[1] - p[1]
    den = dx * ey - dy * ex
    if abs(den) > 1e-12:
        t = (apx * ey - apy * ex) / den
        u = (apx * dy - apy * dx) / den
        return [min(max(t, 0.0), 1.0)] if -1e-9 <= t <= 1 + 1e-9 and -1e-9 <= u <= 1 + 1e-9 else []
    if abs(apx * dy - apy * dx) > 1e-9:
        return []
    dd = dx * dx + dy * dy
    if dd <= EPS:
        return []
    ts = [((c[0] - p[0]) * dx + (c[1] - p[1]) * dy) / dd for c in (a, b)]
    return [min(max(t, 0.0), 1.0) for t in ts if -1e-9 <= t <= 1 + 1e-9] or (
        [0.0, 1.0] if min(ts) < 0.0 < 1.0 < max(ts) else []
    )


def segment_has_wet_span(
    p: Point2, q: Point2, outer: list[Point2], islands: list[list[Point2]]
) -> bool:
    """True when the terminal segment p->q is in wet contact with the lake (outer ring minus islands).

    Contact is either (a) a positive-length stretch of p->q strictly inside the water (inside the
    outer ring, outside every island, shorelines excluded), or (b) the tip q snapped onto the outer
    shoreline and clear of every island. A tip that only reaches an island shore from inside that
    island, and a dry-side tangent or glide along any shore, are not contact."""
    ts = {0.0, 1.0}
    for ring in [outer] + islands:
        n = len(ring)
        for i in range(n):
            ts.update(_segment_edge_params(p, q, ring[i], ring[(i + 1) % n]))
    cuts = sorted(ts)

    def open_water(t: float) -> bool:
        pt = (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)
        return point_in_polygon(pt, outer, include_boundary=False) and not any(
            point_in_polygon(pt, ir) for ir in islands
        )

    if any(open_water((a + b) / 2) for a, b in zip(cuts, cuts[1:]) if b - a > 1e-12):
        return True
    on_outer_shore = point_in_polygon(q, outer) and not point_in_polygon(q, outer, include_boundary=False)
    return on_outer_shore and not any(point_in_polygon(q, ir) for ir in islands)


def _clip_keep(poly: list[Point2], a: Point2, b: Point2) -> list[Point2]:
    out = _clip_convex_by_halfplane(poly, a, b)
    return out if len(out) >= 3 and abs(signed_area(out)) > 1e-9 else []


def _positive(poly: list[Point2]) -> list[Point2]:
    return poly if signed_area(poly) >= 0 else poly[::-1]


def region_of(ring: list[Point2]) -> Region:
    return [_positive(list(t)) for t in triangulate_polygon(ring)] if len(ring) >= 3 else []


def _convex_minus(a: list[Point2], b: list[Point2]) -> Region:
    if not _bbox_overlap(_bbox(a), _bbox(b)):
        return [a]
    pieces: Region = []
    rest = a
    for i in range(len(b)):
        p, q = b[i], b[(i + 1) % len(b)]
        if math.hypot(q[0] - p[0], q[1] - p[1]) < 1e-9:
            continue
        outside = _clip_keep(rest, q, p)
        if outside:
            pieces.append(outside)
        rest = _clip_keep(rest, p, q)
        if not rest:
            break
    return pieces


def region_minus(region: Region, cutter: Region) -> Region:
    for c in cutter:
        region = [piece for r in region for piece in _convex_minus(r, c)]
    return region


def region_meet(region: Region, other: Region) -> Region:
    out: Region = []
    for r in region:
        rb = _bbox(r)
        for o in other:
            if not _bbox_overlap(rb, _bbox(o)):
                continue
            clipped = r
            for i in range(len(o)):
                clipped = _clip_keep(clipped, o[i], o[(i + 1) % len(o)])
                if not clipped:
                    break
            if clipped:
                out.append(clipped)
    return out


def region_union(regions: list[Region]) -> Region:
    acc: Region = []
    for r in regions:
        acc += region_minus(r, acc)
    return acc


def region_area(region: Region) -> float:
    return sum(abs(signed_area(p)) for p in region)


def river_wet_region(centreline: list[list[float]]) -> Region:
    """Segment quads plus a joint fill at each bend, so a corridor has no wedge gaps."""
    quads: list[list[Point2]] = []
    normals: list[tuple[list[float], float, float, float]] = []
    for a, b in zip(centreline, centreline[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy)
        if n < 1e-9:
            continue
        nx, ny = -dy / n, dx / n
        ha, hb = a[3] / 2, b[3] / 2
        quads.append(_positive([
            (a[0] + nx * ha, a[1] + ny * ha), (a[0] - nx * ha, a[1] - ny * ha),
            (b[0] - nx * hb, b[1] - ny * hb), (b[0] + nx * hb, b[1] + ny * hb),
        ]))
        normals.append((b, nx, ny, hb))
    for (p, n1x, n1y, h), (_, n2x, n2y, _) in zip(normals, normals[1:]):
        pts = [(p[0] + sx * nx * h, p[1] + sx * ny * h) for nx, ny in ((n1x, n1y), (n2x, n2y)) for sx in (1, -1)]
        pts.sort(key=lambda q: math.atan2(q[1] - p[1], q[0] - p[0]))
        if abs(signed_area(pts)) > 1e-9:
            quads.append(_positive(pts))
    return region_union([region_of(q) for q in quads])


def polygon_gap(a: list[Point2], b: list[Point2]) -> float:
    """0 when two polygons overlap or touch, else the shortest distance between them."""
    if any(point_in_polygon(p, b) for p in a) or any(point_in_polygon(p, a) for p in b):
        return 0.0
    na, nb = len(a), len(b)
    for i in range(na):
        for j in range(nb):
            if segments_intersect(a[i], a[(i + 1) % na], b[j], b[(j + 1) % nb]):
                return 0.0
    return min(
        min(point_to_polygon_boundary_dist(p, b) for p in a),
        min(point_to_polygon_boundary_dist(p, a) for p in b),
    )


def region_gap(poly: list[Point2], region: Region) -> float:
    best = math.inf
    pb = _bbox(poly)
    for piece in region:
        qb = _bbox(piece)
        dx = max(qb[0] - pb[2], pb[0] - qb[2], 0.0)
        dy = max(qb[1] - pb[3], pb[1] - qb[3], 0.0)
        if math.hypot(dx, dy) >= best:
            continue
        best = min(best, polygon_gap(poly, piece))
        if best <= 0.0:
            break
    return best


def polyline_length(pts: list[Point2]) -> float:
    return sum(
        math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
        for i in range(len(pts) - 1)
    )


# ---------------------------------------------------------------------------
# Pure-Stdlib Road Shape Guardrail Mirror (G5, MM-RD06)
# Mirrors scripts/road_shape_guardrail.py directly so this file is self-contained.
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class _RoadShapePolicy:
    name: str
    resample_step_m: float
    bend_window_m: float
    max_bend_deg: float
    zigzag_min_turn_deg: float
    zigzag_window_m: float
    zigzag_min_alternations: int
    max_straight_m: float
    straight_max_offset_m: float
    straight_max_turn_deg: float


_ROAD_SHAPE_POLICIES: dict[str, _RoadShapePolicy] = {
    "main_road": _RoadShapePolicy(
        name="main_road",
        resample_step_m=20.0,
        bend_window_m=60.0,
        max_bend_deg=55.0,
        zigzag_min_turn_deg=14.0,
        zigzag_window_m=420.0,
        zigzag_min_alternations=2,
        max_straight_m=650.0,
        straight_max_offset_m=12.0,
        straight_max_turn_deg=6.0,
    ),
    "wilderness_trail": _RoadShapePolicy(
        name="wilderness_trail",
        resample_step_m=15.0,
        bend_window_m=45.0,
        max_bend_deg=75.0,
        zigzag_min_turn_deg=20.0,
        zigzag_window_m=300.0,
        zigzag_min_alternations=2,
        max_straight_m=450.0,
        straight_max_offset_m=10.0,
        straight_max_turn_deg=7.0,
    ),
}


def _resample_polyline_m(
    pts_m: list[Point2], step_m: float
) -> tuple[list[Point2], list[float]]:
    if len(pts_m) < 2:
        return list(pts_m), [0.0] * len(pts_m)
    cum = [0.0]
    for i in range(1, len(pts_m)):
        cum.append(cum[-1] + math.hypot(pts_m[i][0] - pts_m[i - 1][0], pts_m[i][1] - pts_m[i - 1][1]))
    total = cum[-1]
    if total <= 1e-6:
        return [pts_m[0]], [0.0]

    def sample_at(s: float) -> Point2:
        if s <= 0.0:
            return pts_m[0]
        if s >= total:
            return pts_m[-1]
        lo, hi = 0, len(cum) - 1
        while lo + 1 < hi:
            mid = (lo + hi) // 2
            if cum[mid] <= s:
                lo = mid
            else:
                hi = mid
        seg = cum[lo + 1] - cum[lo]
        t = 0.0 if seg <= 1e-9 else (s - cum[lo]) / seg
        return (
            pts_m[lo][0] + t * (pts_m[lo + 1][0] - pts_m[lo][0]),
            pts_m[lo][1] + t * (pts_m[lo + 1][1] - pts_m[lo][1]),
        )

    out_pts: list[Point2] = []
    out_s: list[float] = []
    s = 0.0
    while s < total - 1e-6:
        out_pts.append(sample_at(s))
        out_s.append(s)
        s += step_m
    out_pts.append(pts_m[-1])
    out_s.append(total)
    return out_pts, out_s


def _signed_turn_deg(v1: Point2, v2: Point2) -> float:
    l1 = math.hypot(v1[0], v1[1])
    l2 = math.hypot(v2[0], v2[1])
    if l1 <= 1e-9 or l2 <= 1e-9:
        return 0.0
    dot = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (l1 * l2)))
    cross = (v1[0] * v2[1] - v1[1] * v2[0]) / (l1 * l2)
    return math.degrees(math.atan2(cross, dot))


def _windowed_turns(pts_m: list[Point2], s_m: list[float], window_m: float) -> list[float]:
    n = len(pts_m)
    turns = [0.0] * n
    if n < 3:
        return turns
    step_idx = max(1, round(window_m / max(1.0, s_m[1] - s_m[0])))
    for i in range(1, n - 1):
        w = min(step_idx, i, n - 1 - i)
        v_in = (pts_m[i][0] - pts_m[i - w][0], pts_m[i][1] - pts_m[i - w][1])
        v_out = (pts_m[i + w][0] - pts_m[i][0], pts_m[i + w][1] - pts_m[i][1])
        t_win = _signed_turn_deg(v_in, v_out)
        if w > 1:
            s_in = (pts_m[i][0] - pts_m[i - 1][0], pts_m[i][1] - pts_m[i - 1][1])
            s_out = (pts_m[i + 1][0] - pts_m[i][0], pts_m[i + 1][1] - pts_m[i][1])
            t_loc = _signed_turn_deg(s_in, s_out)
            turns[i] = t_loc if abs(t_loc) > abs(t_win) else t_win
        else:
            turns[i] = t_win
    return turns


def _max_chord_offset_m(pts_m: list[Point2], a: int, b: int) -> float:
    ax, ay = pts_m[a]
    bx, by = pts_m[b]
    dx, dy = bx - ax, by - ay
    chord = math.hypot(dx, dy)
    if chord <= 1e-9:
        return 0.0
    worst = 0.0
    for k in range(a + 1, b):
        px, py = pts_m[k]
        d = abs((px - ax) * dy - (py - ay) * dx) / chord
        if d > worst:
            worst = d
    return worst


def evaluate_road_shape(
    road_id: str, centreline_m: list[Point2], tier: str
) -> list[dict[str, Any]]:
    policy_name = "main_road" if tier in ("highway", "main") else "wilderness_trail"
    policy = _ROAD_SHAPE_POLICIES[policy_name]
    pts_m, s_m = _resample_polyline_m(centreline_m, policy.resample_step_m)
    turns = _windowed_turns(pts_m, s_m, policy.bend_window_m)
    n = len(pts_m)
    findings: list[dict[str, Any]] = []

    # 1. Sharp bends
    i = 0
    while i < n:
        if abs(turns[i]) > policy.max_bend_deg:
            j = i
            peak_idx = i
            while j + 1 < n and abs(turns[j + 1]) > policy.max_bend_deg:
                j += 1
                if abs(turns[j]) > abs(turns[peak_idx]):
                    peak_idx = j
            findings.append(
                {
                    "road_id": road_id,
                    "code": "sharp_bend",
                    "peak_turn_deg": round(turns[peak_idx], 1),
                    "max_bend_deg": policy.max_bend_deg,
                    "chainage_m": round(s_m[peak_idx], 1),
                }
            )
            i = j + 1
        else:
            i += 1

    # 2. Zigzag clusters
    lobes: list[tuple[int, float, int, float]] = []
    k = 0
    while k < n:
        if abs(turns[k]) >= policy.zigzag_min_turn_deg:
            sign = 1 if turns[k] > 0 else -1
            peak_idx = k
            while k + 1 < n and (turns[k + 1] * sign) >= policy.zigzag_min_turn_deg:
                k += 1
                if abs(turns[k]) > abs(turns[peak_idx]):
                    peak_idx = k
            if lobes and lobes[-1][2] == sign:
                if abs(turns[peak_idx]) > lobes[-1][3]:
                    lobes[-1] = (peak_idx, s_m[peak_idx], sign, abs(turns[peak_idx]))
            else:
                lobes.append((peak_idx, s_m[peak_idx], sign, abs(turns[peak_idx])))
        k += 1

    emitted_zz_end = -1.0
    for idx in range(len(lobes)):
        if lobes[idx][1] < emitted_zz_end:
            continue
        end_idx = idx
        while end_idx + 1 < len(lobes) and (lobes[end_idx + 1][1] - lobes[idx][1]) <= policy.zigzag_window_m:
            end_idx += 1
        alternations = end_idx - idx
        if alternations >= policy.zigzag_min_alternations:
            while end_idx + 1 < len(lobes) and (lobes[end_idx + 1][1] - lobes[end_idx][1]) <= (
                policy.zigzag_window_m / max(1, policy.zigzag_min_alternations)
            ):
                end_idx += 1
            alternations = end_idx - idx
            s0, s1 = lobes[idx][1], lobes[end_idx][1]
            findings.append(
                {
                    "road_id": road_id,
                    "code": "zigzag_cluster",
                    "alternations": alternations,
                    "span_m": round(s1 - s0, 1),
                    "chainage_m": [round(s0, 1), round(s1, 1)],
                }
            )
            emitted_zz_end = s1

    # 3. Overlong straight stretches
    if n >= 3:
        a = 0
        while a < n - 2:
            b = a + 2
            best_b = a
            while b < n:
                offset = _max_chord_offset_m(pts_m, a, b)
                inner_turn = max((abs(turns[t]) for t in range(a + 1, b)), default=0.0)
                if offset <= policy.straight_max_offset_m and inner_turn <= policy.straight_max_turn_deg:
                    best_b = b
                    b += 1
                else:
                    break
            run_len = s_m[best_b] - s_m[a]
            if run_len > policy.max_straight_m:
                findings.append(
                    {
                        "road_id": road_id,
                        "code": "overlong_straight",
                        "length_m": round(run_len, 1),
                        "max_straight_m": policy.max_straight_m,
                        "chainage_m": [round(s_m[a], 1), round(s_m[best_b], 1)],
                    }
                )
                a = best_b
            else:
                a += 1

    return findings


# ---------------------------------------------------------------------------
# Check Result Model
# ---------------------------------------------------------------------------

@dataclass
class CheckResult:
    id: str
    status: str  # PASS | WARN | FAIL | SKIP
    message: str
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "status": self.status,
            "message": self.message,
            "details": self.details,
        }


# ---------------------------------------------------------------------------
# Helpers for Master Map Validation
# ---------------------------------------------------------------------------

def _promote_status(stage: str, is_ok: bool, report_only: bool = False) -> str:
    if is_ok:
        return "PASS"
    if report_only:
        return "WARN"
    return "FAIL" if stage == "lock" else "WARN"


def _is_valid_repo_relative_path(raw_path: str) -> tuple[bool, str]:
    """Alle L1: reject '.', leading '/', '..', or empty segments."""
    if not raw_path or raw_path == ".":
        return False, "plan.path must not be empty or '.'"
    if raw_path.startswith("/") or raw_path.startswith("\\"):
        return False, "plan.path must not start with '/'"
    if "\\" in raw_path:
        return False, "plan.path must be POSIX (no backslashes)"
    parts = raw_path.split("/")
    for part in parts:
        if part in ("", ".", ".."):
            return False, f"plan.path contains forbidden segment {part!r}"
    return True, ""


def _edge_vertices(ring: list[Point2], from_idx: int, to_idx: int) -> list[Point2]:
    n = len(ring)
    if n == 0 or not (0 <= from_idx < n) or not (0 <= to_idx < n):
        return []
    if from_idx == to_idx:
        return ring[from_idx:] + ring[:from_idx] + [ring[from_idx]]
    out = [ring[from_idx]]
    idx = from_idx
    steps = 0
    while idx != to_idx and steps <= n:
        idx = (idx + 1) % n
        out.append(ring[idx])
        steps += 1
    return out


def _points_match(a: Point2, b: Point2, tol: float = 1e-6) -> bool:
    return math.hypot(a[0] - b[0], a[1] - b[1]) <= tol


def _runs_match(a: list[Point2], b: list[Point2], tol: float = 1e-6) -> bool:
    if len(a) != len(b) or len(a) < 2:
        return False
    fwd = all(_points_match(p, q, tol) for p, q in zip(a, b))
    rev = all(_points_match(p, q, tol) for p, q in zip(a, reversed(b)))
    return fwd or rev


def _load_signoff_ledger(path: Path) -> list[dict[str, Any]]:
    raw = path.read_text(encoding="utf-8")
    stripped = raw.strip()
    if not stripped:
        return []
    if stripped.startswith("["):
        data = json.loads(stripped, parse_constant=_reject_json_constant)
        if not isinstance(data, list):
            raise ValueError("Sign-off ledger JSON must be a list or JSONL")
        for idx, item in enumerate(data):
            if not isinstance(item, dict):
                raise ValueError(f"Sign-off ledger item[{idx}] is not a JSON object")
        return data
    records: list[dict[str, Any]] = []
    for lineno, line in enumerate(raw.splitlines(), start=1):
        s = line.strip()
        if not s:
            continue
        rec = json.loads(s, parse_constant=_reject_json_constant)
        if not isinstance(rec, dict):
            raise ValueError(f"Sign-off ledger line {lineno} is not a JSON object")
        records.append(rec)
    return records


def _as_list(obj: Any, key: str) -> list[Any]:
    if not isinstance(obj, dict):
        return []
    val = obj.get(key)
    return val if isinstance(val, list) else []


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _zones_share_edge(zone_by_id: dict[str, dict[str, Any]], zid_a: Any, zid_b: Any) -> bool:
    if not (isinstance(zid_a, str) and isinstance(zid_b, str)) or zid_a == zid_b:
        return False
    if zid_a not in zone_by_id or zid_b not in zone_by_id:
        return False
    return any(
        isinstance(e, dict) and e.get("kind") == "shared" and e.get("shared_with") == target
        for src, target in ((zid_a, zid_b), (zid_b, zid_a))
        for e in _as_list(zone_by_id[src], "edges")
    )


def _is_point2(v: Any) -> bool:
    return isinstance(v, list) and len(v) == 2 and _is_num(v[0]) and _is_num(v[1])


def _is_point3(v: Any) -> bool:
    return isinstance(v, list) and len(v) == 3 and _is_num(v[0]) and _is_num(v[1]) and _is_num(v[2])


def _is_river_point(v: Any) -> bool:
    return (
        isinstance(v, list)
        and len(v) == 4
        and _is_num(v[0])
        and _is_num(v[1])
        and _is_num(v[2])
        and _is_num(v[3])
    )


def _safe_clean_ring(raw: Any) -> list[Point2]:
    if not isinstance(raw, list) or len(raw) < 3:
        return []
    if not all(_is_point2(p) for p in raw):
        return []
    return _clean_ring(raw)


def _extract_size_classes_and_roads(
    master_map: dict[str, Any], size_classes_doc: dict[str, Any] | None
) -> tuple[dict[str, dict[str, float]], dict[str, dict[str, float]], float]:
    road_tiers = dict(DEFAULT_ROAD_TIERS)
    hard_max = DEFAULT_ROAD_GRADE_HARD_MAX_PCT
    if size_classes_doc is not None:
        if "size_classes" in size_classes_doc and isinstance(size_classes_doc["size_classes"], dict):
            sc = size_classes_doc["size_classes"]
        else:
            sc = size_classes_doc
        if "road_tiers" in size_classes_doc and isinstance(size_classes_doc["road_tiers"], dict):
            for k, v in size_classes_doc["road_tiers"].items():
                if isinstance(v, dict):
                    road_tiers[k] = {
                        "width_m": float(v.get("width_m", road_tiers.get(k, {}).get("width_m", 0.0))),
                        "max_grade_pct": float(
                            v.get("max_grade_pct", road_tiers.get(k, {}).get("max_grade_pct", hard_max))
                        ),
                    }
        if "road_grade_hard_max_pct" in size_classes_doc:
            hard_max = float(size_classes_doc["road_grade_hard_max_pct"])
    else:
        sc = master_map.get("size_classes") or {}
    return sc, road_tiers, hard_max


# ---------------------------------------------------------------------------
# Main Validator Engine
# ---------------------------------------------------------------------------

def validate_master_map(
    master_map: dict[str, Any],
    raw_bytes: bytes,
    schema: dict[str, Any],
    *,
    stage: str = "draft",
    size_classes_doc: dict[str, Any] | None = None,
    topology: dict[str, Any] | None = None,
    signoff_records: list[dict[str, Any]] | None = None,
    repo_root: Path | None = None,
    zone_plan_overrides: dict[str, tuple[dict[str, Any], dict[str, Any] | None]] | None = None,
    k04_waivers: tuple[tuple[str, ...], ...] = MM_K04_TRACKED_WAIVERS,
) -> dict[str, Any]:
    checks: list[CheckResult] = []
    mm_sha = compute_master_map_sha256(master_map) if isinstance(master_map, dict) else ""

    # ------------------------------------------------------------------
    # MM-S01: Schema, Frame, Topology match, Alle L1/L2/L3
    # ------------------------------------------------------------------
    s01_errors: list[str] = validate_against_schema(master_map, schema)
    frame = master_map.get("frame") if isinstance(master_map, dict) else None
    width_m = 0.0
    height_m = 0.0
    bbox_km: list[float] = [0.0, 0.0, 0.0, 0.0]

    if isinstance(frame, dict):
        if frame.get("origin") != "NW":
            s01_errors.append(f"frame.origin must be 'NW', got {frame.get('origin')!r}")
        w_val = frame.get("width_m")
        h_val = frame.get("height_m")
        if isinstance(w_val, (int, float)) and not isinstance(w_val, bool):
            width_m = float(w_val)
        if isinstance(h_val, (int, float)) and not isinstance(h_val, bool):
            height_m = float(h_val)
        wb = frame.get("world_bbox_km")
        if isinstance(wb, list) and len(wb) == 4 and all(
            isinstance(x, (int, float)) and not isinstance(x, bool) for x in wb
        ):
            bbox_km = [float(x) for x in wb]
            if bbox_km[2] <= bbox_km[0] or bbox_km[3] <= bbox_km[1]:
                s01_errors.append("frame.world_bbox_km must satisfy min_x < max_x and min_y < max_y")
            else:
                exp_w = (bbox_km[2] - bbox_km[0]) * 1000.0
                exp_h = (bbox_km[3] - bbox_km[1]) * 1000.0
                if abs(width_m - exp_w) > 1e-3 or abs(height_m - exp_h) > 1e-3:
                    s01_errors.append(
                        f"frame ({width_m}x{height_m}m) != world_bbox_km*1000 ({exp_w:.3f}x{exp_h:.3f}m)"
                    )

    topo_region: dict[str, Any] | None = None
    topo_contracts: dict[str, set[str]] = defaultdict(set)
    if isinstance(topology, dict) and isinstance(master_map, dict):
        cid = master_map.get("continent_id")
        regions = _as_list(topology, "regions")
        topo_region = next((r for r in regions if isinstance(r, dict) and r.get("id") == cid), None)
        if topo_region is None:
            s01_errors.append(f"continent_id {cid!r} not found in topology.regions")
        else:
            t_bbox = topo_region.get("world_bbox_km")
            if isinstance(t_bbox, list) and len(t_bbox) == 4:
                if any(abs(float(a) - float(b)) > 1e-6 for a, b in zip(bbox_km, t_bbox)):
                    s01_errors.append(
                        f"frame.world_bbox_km {bbox_km} != topology {t_bbox}"
                    )
        if isinstance(cid, str):
            for ec in _as_list(topology, "edge_contracts"):
                if not isinstance(ec, dict):
                    continue
                if ec.get("a") == cid:
                    sec = ec.get("dir_8_a_to_b")
                    nbr = ec.get("b")
                    if isinstance(sec, str) and isinstance(nbr, str):
                        topo_contracts[sec.upper()].add(nbr)
                elif ec.get("b") == cid:
                    sec = ec.get("dir_8_b_to_a")
                    nbr = ec.get("a")
                    if isinstance(sec, str) and isinstance(nbr, str):
                        topo_contracts[sec.upper()].add(nbr)

    size_classes, road_tiers, road_grade_hard_max_pct = _extract_size_classes_and_roads(
        master_map if isinstance(master_map, dict) else {}, size_classes_doc
    )

    # Alle L2: size_classes ordering
    if isinstance(size_classes, dict):
        for sc_name, sc_band in size_classes.items():
            if isinstance(sc_band, dict):
                lo = sc_band.get("min_across_m")
                hi = sc_band.get("max_across_m")
                if (
                    isinstance(lo, (int, float))
                    and isinstance(hi, (int, float))
                    and not isinstance(lo, bool)
                    and not isinstance(hi, bool)
                    and lo > hi
                ):
                    s01_errors.append(
                        f"Alle L2: size_classes.{sc_name} min_across_m ({lo}) > max_across_m ({hi})"
                    )

    # Alle L2: lock.state != "locked" requires null owner_signoff and tag
    lock_obj = master_map.get("lock") if isinstance(master_map, dict) else None
    if isinstance(lock_obj, dict) and lock_obj.get("state") != "locked":
        if lock_obj.get("owner_signoff") is not None:
            s01_errors.append("Alle L2: lock.owner_signoff must be null when lock.state != 'locked'")
        if lock_obj.get("tag") is not None:
            s01_errors.append("Alle L2: lock.tag must be null when lock.state != 'locked'")

    # Alle L2: level_range ordering on districts & zones + duplicate ID detection
    districts = _as_list(master_map, "districts")
    zones = _as_list(master_map, "zones")
    gates = _as_list(master_map, "gates")
    rivers = _as_list(master_map, "rivers")
    lakes = _as_list(master_map, "lakes")
    roads = _as_list(master_map, "roads")
    junctions = _as_list(master_map, "junctions")
    portals = _as_list(master_map, "portals")
    borders = _as_list(master_map, "borders")
    terrain = _as_list(master_map, "terrain")
    landmarks = _as_list(master_map, "landmarks")

    for layer_name, items in (
        ("districts", districts),
        ("zones", zones),
        ("gates", gates),
        ("rivers", rivers),
        ("lakes", lakes),
        ("roads", roads),
        ("junctions", junctions),
        ("portals", portals),
        ("borders", borders),
        ("terrain", terrain),
        ("landmarks", landmarks),
    ):
        seen_ids: set[str] = set()
        for item in items:
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                iid = item["id"]
                if iid in seen_ids:
                    s01_errors.append(f"duplicate id {iid!r} in {layer_name}")
                seen_ids.add(iid)

    for d in districts:
        if isinstance(d, dict):
            lr = d.get("level_range")
            if isinstance(lr, list) and len(lr) == 2 and _is_num(lr[0]) and _is_num(lr[1]) and lr[0] > lr[1]:
                s01_errors.append(f"Alle L2: district {d.get('id')} level_range {lr} inverted")

    for z in zones:
        if not isinstance(z, dict):
            continue
        zid = z.get("id", "<unknown>")
        lr = z.get("level_range")
        if isinstance(lr, list) and len(lr) == 2 and _is_num(lr[0]) and _is_num(lr[1]) and lr[0] > lr[1]:
            s01_errors.append(f"Alle L2: zone {zid} level_range {lr} inverted")
        # Alle L3: landmark/backdrop allow null or valid class key
        sc_key = z.get("size_class")
        if sc_key is not None and (not isinstance(sc_key, str) or (isinstance(size_classes, dict) and sc_key not in size_classes)):
            s01_errors.append(f"Alle L3: zone {zid} size_class {sc_key!r} not in size_classes")
        # Alle L1: plan.path validation + optional repo-root existence
        plan = z.get("plan")
        if isinstance(plan, dict) and isinstance(plan.get("path"), str):
            ok_p, reason_p = _is_valid_repo_relative_path(plan["path"])
            if not ok_p:
                s01_errors.append(f"Alle L1: zone {zid} {reason_p}: {plan['path']!r}")
            elif repo_root is not None:
                resolved = (repo_root / plan["path"]).resolve()
                root_resolved = repo_root.resolve()
                try:
                    resolved.relative_to(root_resolved)
                except ValueError:
                    s01_errors.append(f"Alle L1: zone {zid} plan.path escapes repo root")
                else:
                    if not resolved.is_file():
                        s01_errors.append(
                            f"Alle L1: zone {zid} plan.path does not exist: {plan['path']}"
                        )
        # Alle L2: shared edge requires non-null shared_with
        z_edges = z.get("edges")
        if isinstance(z_edges, list):
            for e in z_edges:
                if isinstance(e, dict):
                    if e.get("kind") == "shared" and not e.get("shared_with"):
                        s01_errors.append(f"Alle L2: zone {zid} shared edge missing shared_with")
                    if e.get("kind") != "shared" and e.get("shared_with") is not None:
                        s01_errors.append(
                            f"Alle L2: zone {zid} non-shared edge ({e.get('kind')}) has shared_with"
                        )

    # Alle L2: non-null pair/ref/neighbour_continent for linked kinds
    for g in gates:
        if isinstance(g, dict):
            pk = g.get("pair_kind")
            if pk in ("gate", "lake", "border_portal") and g.get("pair") is None:
                s01_errors.append(
                    f"Alle L2: gate {g.get('id')} pair_kind={pk!r} requires non-null pair"
                )
    for r in rivers:
        if isinstance(r, dict):
            src = r.get("source") if isinstance(r.get("source"), dict) else {}
            mth = r.get("mouth") if isinstance(r.get("mouth"), dict) else {}
            if src.get("kind") in ("lake_outlet", "tributary_of") and src.get("ref") is None:
                s01_errors.append(
                    f"Alle L2: river {r.get('id')} source.kind={src.get('kind')!r} requires non-null ref"
                )
            if mth.get("kind") in ("lake", "river") and mth.get("ref") is None:
                s01_errors.append(
                    f"Alle L2: river {r.get('id')} mouth.kind={mth.get('kind')!r} requires non-null ref"
                )
    for b in borders:
        if not isinstance(b, dict):
            continue
        bid = b.get("id")
        nbr = b.get("neighbour_continent")
        if topology is not None:
            sec = bid.removeprefix("border-").upper() if isinstance(bid, str) and bid.startswith("border-") else ""
            if sec not in COMPASS_CENTERS_DEG:
                s01_errors.append(
                    f"Alle L2: border {bid!r} does not map to a known 8-way compass sector"
                )
                continue
            expected_nbrs = topo_contracts.get(sec)
            if not expected_nbrs:
                if nbr is not None:
                    s01_errors.append(
                        f"Alle L2: border {bid} (sector {sec}) has unexpected neighbour_continent {nbr!r} "
                        f"(no topology edge_contract)"
                    )
            elif not isinstance(nbr, str) or nbr not in expected_nbrs:
                if len(expected_nbrs) == 1:
                    expected_str = repr(next(iter(expected_nbrs)))
                else:
                    expected_str = repr(sorted(expected_nbrs))
                s01_errors.append(
                    f"Alle L2: border {bid} (sector {sec}) neighbour_continent {nbr!r} "
                    f"does not match topology edge_contract {expected_str}"
                )
        elif b.get("kind") == "sea_coast" and nbr is not None:
            s01_errors.append(
                f"Alle L2: border {bid} kind='sea_coast' requires null neighbour_continent"
            )

    # Precompute clean polygons & triangulations for spatial checks
    zone_rings: dict[str, list[Point2]] = {}
    zone_tris: dict[str, list[Tri2]] = {}
    zone_by_id: dict[str, dict[str, Any]] = {}
    for z in zones:
        if isinstance(z, dict) and isinstance(z.get("id"), str):
            zid = z["id"]
            if zid not in zone_by_id:
                zone_by_id[zid] = z
            ring = _safe_clean_ring(z.get("footprint"))
            if ring:
                zone_rings[zid] = ring
                if is_simple_polygon(ring) and abs(signed_area(ring)) > EPS:
                    zone_tris[zid] = triangulate_polygon(ring)

    lake_by_id: dict[str, dict[str, Any]] = {}
    lake_rings: dict[str, list[Point2]] = {}
    lake_tris: dict[str, list[Tri2]] = {}
    lake_island_rings: dict[str, list[list[Point2]]] = {}
    lake_island_tris: dict[str, list[list[Tri2]]] = {}
    for lk in lakes:
        if isinstance(lk, dict) and isinstance(lk.get("id"), str):
            lid = lk["id"]
            if lid not in lake_by_id:
                lake_by_id[lid] = lk
            ring = _safe_clean_ring(lk.get("polygon"))
            if ring:
                lake_rings[lid] = ring
                if is_simple_polygon(ring) and abs(signed_area(ring)) > EPS:
                    lake_tris[lid] = triangulate_polygon(ring)
            isl_rings: list[list[Point2]] = []
            isl_tris: list[list[Tri2]] = []
            raw_isls = lk.get("islands")
            if isinstance(raw_isls, list):
                for isl in raw_isls:
                    ir = _safe_clean_ring(isl)
                    if ir:
                        isl_rings.append(ir)
                        isl_tris.append(
                            triangulate_polygon(ir)
                            if (is_simple_polygon(ir) and abs(signed_area(ir)) > EPS)
                            else []
                        )
            lake_island_rings[lid] = isl_rings
            lake_island_tris[lid] = isl_tris

    river_by_id: dict[str, dict[str, Any]] = {}
    river_tris: dict[str, list[Tri2]] = {}
    for rv in rivers:
        if isinstance(rv, dict) and isinstance(rv.get("id"), str):
            rid = rv["id"]
            if rid not in river_by_id:
                river_by_id[rid] = rv
            cl = rv.get("centreline")
            if isinstance(cl, list) and len(cl) >= 2 and all(_is_river_point(p) for p in cl):
                river_tris[rid] = river_bank_tris(cl)

    # Alle L2: dry highland zone datum.water_y consistency
    for z in zones:
        if not isinstance(z, dict):
            continue
        zid = z.get("id", "<unknown>")
        datum = z.get("datum")
        if not isinstance(datum, dict):
            continue
        ay = datum.get("anchor_y")
        wy = datum.get("water_y")
        if not (_is_num(ay) and _is_num(wy)):
            continue
        z_edges = z.get("edges") if isinstance(z.get("edges"), list) else []
        edge_kinds = {e.get("kind") for e in z_edges if isinstance(e, dict)}
        is_dry_highland = "shore" not in edge_kinds
        if is_dry_highland and wy > ay + 1e-6:
            s01_errors.append(
                f"Alle L2: dry zone {zid} datum.water_y ({wy}) > datum.anchor_y ({ay})"
            )

    checks.append(
        CheckResult(
            id="MM-S01",
            status="PASS" if not s01_errors else "FAIL",
            message=(
                "Schema, frame, and Alle L1/L2/L3 checks passed"
                if not s01_errors
                else f"{len(s01_errors)} schema/frame/Alle error(s)"
            ),
            details={
                "errors": s01_errors[:50],
                "topology_checked": topology is not None,
            },
        )
    )

    # Helper: point in wet area (lakes minus islands)
    def point_in_lake_wet(pt: Point2, lid: str) -> bool:
        ring = lake_rings.get(lid)
        if not ring or not point_in_polygon(pt, ring, include_boundary=False):
            return False
        for ir in lake_island_rings.get(lid, []):
            if point_in_polygon(pt, ir, include_boundary=True):
                return False
        return True

    def point_in_any_water(
        pt: Point2,
        *,
        exempt_river_segs: dict[str, set[int]] | None = None,
    ) -> str | None:
        for lid in lake_rings:
            if point_in_lake_wet(pt, lid):
                return lid
        for rid, rv in river_by_id.items():
            cl = [p for p in _as_list(rv, "centreline") if _is_river_point(p)]
            exempt = exempt_river_segs.get(rid) if exempt_river_segs else None
            for i in range(len(cl) - 1):
                if exempt and i in exempt:
                    continue
                p0 = (float(cl[i][0]), float(cl[i][1]))
                p1 = (float(cl[i + 1][0]), float(cl[i + 1][1]))
                hw = 0.25 * (float(cl[i][3]) + float(cl[i + 1][3]))
                if point_to_segment_dist(pt, p0, p1) <= hw:
                    return rid
        return None

    def wet_overlap_with_lake(ring: list[Point2], tris: list[Tri2], lid: str) -> float:
        l_ring = lake_rings.get(lid)
        l_tris = lake_tris.get(lid)
        if not l_ring or not l_tris:
            return 0.0
        area = polygon_intersection_area(ring, l_ring, tris, l_tris)
        if area <= AREA_EPS:
            return 0.0
        for ir, itris in zip(lake_island_rings.get(lid, []), lake_island_tris.get(lid, [])):
            if itris:
                area -= polygon_intersection_area(ring, ir, tris, itris)
        return max(0.0, area)

    # ------------------------------------------------------------------
    # MM-S02: Zone footprints simple, closed, positive NW Y-down winding,
    # >= 4 vertices for playable kinds (>= 3 for landmark/backdrop), inside frame
    # ------------------------------------------------------------------
    s02_errors: list[str] = []
    playable_kinds = {"town", "hunting_zone", "dungeon_entrance"}
    for z in zones:
        if not isinstance(z, dict):
            continue
        zid = z.get("id", "<unknown>")
        kind = z.get("kind")
        ring = zone_rings.get(zid, [])
        min_verts = 4 if kind in playable_kinds else 3
        if len(ring) < min_verts:
            s02_errors.append(f"{zid}: footprint has {len(ring)} vertices (< {min_verts})")
            continue
        if not is_simple_polygon(ring):
            s02_errors.append(f"{zid}: footprint is not a simple polygon")
        area = signed_area(ring)
        if area <= 0.0:
            s02_errors.append(
                f"{zid}: footprint signed area {area:.2f} <= 0 (must be positive in NW Y-down)"
            )
        for idx, (x, y) in enumerate(ring):
            if x < -1e-6 or x > width_m + 1e-6 or y < -1e-6 or y > height_m + 1e-6:
                s02_errors.append(f"{zid}: vertex[{idx}] ({x}, {y}) outside frame ({width_m}x{height_m})")
                break

    checks.append(
        CheckResult(
            id="MM-S02",
            status="PASS" if not s02_errors else "FAIL",
            message=(
                "All playable zone footprints are simple, positive-winding, and inside frame"
                if not s02_errors
                else f"{len(s02_errors)} footprint geometry error(s)"
            ),
            details={"errors": s02_errors[:50]},
        )
    )

    # ------------------------------------------------------------------
    # MM-S03: No two zone footprints overlap (> 0.5 m²); shared edges vertex-identical
    # ------------------------------------------------------------------
    s03_errors: list[str] = []
    zids = [z["id"] for z in zones if isinstance(z, dict) and isinstance(z.get("id"), str)]
    for i in range(len(zids)):
        za = zids[i]
        ra = zone_rings.get(za)
        ta = zone_tris.get(za)
        if not ra or not ta:
            continue
        for j in range(i + 1, len(zids)):
            zb = zids[j]
            rb = zone_rings.get(zb)
            tb = zone_tris.get(zb)
            if not rb or not tb:
                continue
            ov = polygon_intersection_area(ra, rb, ta, tb)
            if ov > 0.5:
                s03_errors.append(f"{za} overlaps {zb} by {ov:.2f} m² (> 0.5 m²)")

    # Shared edge vertex-identity check
    for zid in zids:
        z = zone_by_id[zid]
        ring = zone_rings.get(zid, [])
        for edge in _as_list(z, "edges"):
            if not isinstance(edge, dict) or edge.get("kind") != "shared":
                continue
            other_id = edge.get("shared_with")
            if not isinstance(other_id, str) or other_id not in zone_by_id:
                s03_errors.append(f"{zid}: shared edge references unknown zone {other_id!r}")
                continue
            if not (isinstance(edge.get("from_index"), int) and isinstance(edge.get("to_index"), int)):
                continue
            run_a = _edge_vertices(ring, int(edge["from_index"]), int(edge["to_index"]))
            other_ring = zone_rings.get(other_id, [])
            other_edges = [
                oe
                for oe in _as_list(zone_by_id[other_id], "edges")
                if isinstance(oe, dict)
                and oe.get("kind") == "shared"
                and oe.get("shared_with") == zid
            ]
            if not other_edges:
                s03_errors.append(f"{zid}: shared edge with {other_id} has no reciprocal shared edge")
                continue
            matched = False
            for oe in other_edges:
                if not (isinstance(oe.get("from_index"), int) and isinstance(oe.get("to_index"), int)):
                    continue
                run_b = _edge_vertices(other_ring, int(oe["from_index"]), int(oe["to_index"]))
                if _runs_match(run_a, run_b, tol=1e-4):
                    matched = True
                    break
            if not matched:
                s03_errors.append(
                    f"{zid} <-> {other_id}: shared edge vertices are not vertex-identical"
                )

    checks.append(
        CheckResult(
            id="MM-S03",
            status="PASS" if not s03_errors else "FAIL",
            message=(
                "No zone overlaps > 0.5 m² and all shared edges are vertex-identical"
                if not s03_errors
                else f"{len(s03_errors)} zone overlap/shared-edge error(s)"
            ),
            details={"errors": s03_errors[:50]},
        )
    )

    # ------------------------------------------------------------------
    # MM-S04: Footprint ∩ water (stray wet area <= 1.0 m²)
    # ------------------------------------------------------------------
    s04_errors: list[str] = []
    for zid in zids:
        ring = zone_rings.get(zid)
        tris = zone_tris.get(zid)
        if not ring or not tris:
            continue
        total_wet = 0.0
        for lid in lake_rings:
            total_wet += wet_overlap_with_lake(ring, tris, lid)
        # Check rivers excluding declared river_through segments
        for rid, rv in river_by_id.items():
            cl = [p for p in _as_list(rv, "centreline") if _is_river_point(p)]
            allowed_segs: set[int] = set()
            for rt in _as_list(rv, "river_through"):
                if isinstance(rt, dict) and rt.get("zone_id") == zid:
                    for seg_idx in range(int(rt["from_index"]), int(rt["to_index"])):
                        allowed_segs.add(seg_idx)
            for seg_idx in range(len(cl) - 1):
                if seg_idx in allowed_segs:
                    continue
                seg_tris = river_bank_tris([cl[seg_idx], cl[seg_idx + 1]])
                total_wet += tris_polygon_overlap_area(seg_tris, ring, tris)
        if total_wet > 1.0:
            s04_errors.append(f"{zid}: stray wet area {total_wet:.2f} m² (> 1.0 m²)")

    checks.append(
        CheckResult(
            id="MM-S04",
            status="PASS" if not s04_errors else "FAIL",
            message=(
                "All zone footprints have stray wet area <= 1.0 m²"
                if not s04_errors
                else f"{len(s04_errors)} zone(s) exceed 1.0 m² stray wet area"
            ),
            details={"errors": s04_errors[:50]},
        )
    )

    # ------------------------------------------------------------------
    # MM-S05 ▲: Footprint size inside its class band (§4.3)
    # ------------------------------------------------------------------
    s05_issues: list[str] = []
    for zid in zids:
        z = zone_by_id[zid]
        sc_key = z.get("size_class")
        if not isinstance(sc_key, str):
            # Alle L3: landmark/backdrop may have size_class=null
            continue
        band = size_classes.get(sc_key) if isinstance(size_classes, dict) else None
        ring = zone_rings.get(zid)
        if not isinstance(band, dict) or not ring:
            continue
        if not (_is_num(band.get("min_across_m")) and _is_num(band.get("max_across_m"))):
            continue
        bx0, by0, bx1, by1 = _bbox(ring)
        across_m = 0.5 * ((bx1 - bx0) + (by1 - by0))
        lo = float(band["min_across_m"])
        hi = float(band["max_across_m"])
        if across_m < lo - 1e-6 or across_m > hi + 1e-6:
            s05_issues.append(
                f"{zid} ({sc_key}): across {across_m:.1f}m outside [{lo:.1f}, {hi:.1f}]m"
            )

    checks.append(
        CheckResult(
            id="MM-S05",
            status=_promote_status(stage, not s05_issues),
            message=(
                "All sized zone footprints are within their size-class band"
                if not s05_issues
                else f"{len(s05_issues)} zone(s) outside size-class band"
            ),
            details={"issues": s05_issues[:50]},
        )
    )

    # ------------------------------------------------------------------
    # MM-S06: Districts tile the land (union = landmass - chasm, <= 1% error,
    # overlap <= 0.5 m²; each zone lies in exactly one district)
    # ------------------------------------------------------------------
    s06_errors: list[str] = []
    dist_rings: dict[str, list[Point2]] = {}
    dist_tris: dict[str, list[Tri2]] = {}
    dist_ids: list[str] = []
    total_dist_area = 0.0
    for d in districts:
        if not isinstance(d, dict) or not isinstance(d.get("id"), str):
            continue
        did = d["id"]
        dist_ids.append(did)
        ring = _clean_ring(d.get("polygon", []))
        dist_rings[did] = ring
        if not is_simple_polygon(ring):
            s06_errors.append(f"district {did}: polygon is not simple")
            continue
        area = signed_area(ring)
        if area <= 0.0:
            s06_errors.append(
                f"district {did}: signed area {area:.2f} <= 0 (must be positive in NW Y-down)"
            )
            continue
        for idx, (x, y) in enumerate(ring):
            if x < -1e-6 or x > width_m + 1e-6 or y < -1e-6 or y > height_m + 1e-6:
                s06_errors.append(f"district {did}: vertex[{idx}] outside frame")
                break
        dist_tris[did] = triangulate_polygon(ring)
        total_dist_area += area

    for i in range(len(dist_ids)):
        da = dist_ids[i]
        ra, ta = dist_rings.get(da), dist_tris.get(da)
        if not ra or not ta:
            continue
        for j in range(i + 1, len(dist_ids)):
            db = dist_ids[j]
            rb, tb = dist_rings.get(db), dist_tris.get(db)
            if not rb or not tb:
                continue
            ov = polygon_intersection_area(ra, rb, ta, tb)
            if ov > 0.5:
                s06_errors.append(f"district {da} overlaps {db} by {ov:.2f} m² (> 0.5 m²)")

    chasm_rings: list[list[Point2]] = []
    chasm_tris_list: list[list[Tri2]] = []
    chasm_area = 0.0
    for t in terrain:
        if isinstance(t, dict) and t.get("kind") == "chasm":
            cr = _clean_ring(t.get("polygon", []))
            if len(cr) >= 3 and is_simple_polygon(cr):
                chasm_rings.append(cr)
                chasm_tris_list.append(triangulate_polygon(cr))
                chasm_area += abs(signed_area(cr))

    frame_area = width_m * height_m
    expected_land = max(0.0, frame_area - chasm_area)
    if expected_land > 0.0:
        rel_err = abs(total_dist_area - expected_land) / expected_land
        if rel_err > 0.01:
            s06_errors.append(
                f"district union area {total_dist_area:.1f} m² vs landmass-chasm {expected_land:.1f} m² "
                f"(error {rel_err * 100:.2f}% > 1.0%)"
            )

    for zid in zids:
        z = zone_by_id[zid]
        declared_did = z.get("district_id")
        anchor = z.get("anchor")
        if not isinstance(declared_did, str) or declared_did not in dist_rings:
            s06_errors.append(f"zone {zid}: district_id {declared_did!r} not found in districts")
            continue
        if _is_point2(anchor):
            ap = (float(anchor[0]), float(anchor[1]))
            if not point_in_polygon(ap, dist_rings[declared_did], include_boundary=True):
                s06_errors.append(
                    f"zone {zid}: anchor {ap} is not inside declared district {declared_did}"
                )
        z_ring = zone_rings.get(zid)
        z_tris = zone_tris.get(zid)
        if z_ring and z_tris:
            for other_did in dist_ids:
                if other_did != declared_did and other_did in dist_tris:
                    ov = polygon_intersection_area(
                        z_ring, dist_rings[other_did], z_tris, dist_tris[other_did]
                    )
                    if ov > 0.5:
                        s06_errors.append(
                            f"zone {zid}: footprint overlaps non-declared district {other_did} by {ov:.2f} m²"
                        )

    checks.append(
        CheckResult(
            id="MM-S06",
            status="PASS" if not s06_errors else "FAIL",
            message=(
                "Districts tile the landmass with <= 1% error and every zone lies in one district"
                if not s06_errors
                else f"{len(s06_errors)} district partition error(s)"
            ),
            details={"errors": s06_errors[:50]},
        )
    )

    # ------------------------------------------------------------------
    # MM-S07 ▲: Gate-to-gate walking time between linked towns (±40% of sign-off)
    # ------------------------------------------------------------------
    walk_baselines: dict[str, float] = {}
    if signoff_records:
        for rec in reversed(signoff_records):
            if isinstance(rec.get("walk_times_s"), dict):
                for k, v in rec["walk_times_s"].items():
                    if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
                        walk_baselines[str(k)] = float(v)
                break

    # Build road graph for MM-S07, MM-G04, MM-G06
    gate_by_id: dict[str, dict[str, Any]] = {
        g["id"]: g for g in gates if isinstance(g, dict) and isinstance(g.get("id"), str)
    }
    junction_by_id: dict[str, dict[str, Any]] = {
        j["id"]: j for j in junctions if isinstance(j, dict) and isinstance(j.get("id"), str)
    }
    road_by_id: dict[str, dict[str, Any]] = {
        r["id"]: r for r in roads if isinstance(r, dict) and isinstance(r.get("id"), str)
    }
    portal_by_id: dict[str, dict[str, Any]] = {
        p["id"]: p for p in portals if isinstance(p, dict) and isinstance(p.get("id"), str)
    }

    node_adj: dict[str, list[tuple[str, float, str]]] = defaultdict(list)
    for rid, r in road_by_id.items():
        u = r.get("from")
        v = r.get("to")
        cl = [(float(p[0]), float(p[1])) for p in _as_list(r, "centreline") if _is_point3(p)]
        length = polyline_length(cl)
        if isinstance(u, str) and isinstance(v, str):
            node_adj[u].append((v, length, rid))
            node_adj[v].append((u, length, rid))

    if not walk_baselines:
        checks.append(
            CheckResult(
                id="MM-S07",
                status="SKIP",
                message="Skipped: no approved walk-time baseline provided in sign-off ledger",
                details={"reason": "missing_walk_time_baseline"},
            )
        )
    else:
        s07_issues: list[str] = []

        def shortest_road_dist(start_gates: list[str], end_gates: set[str]) -> float | None:
            pq: list[tuple[float, str]] = [(0.0, g) for g in start_gates]
            heapq.heapify(pq)
            dist: dict[str, float] = {g: 0.0 for g in start_gates}
            while pq:
                d, u = heapq.heappop(pq)
                if d > dist.get(u, float("inf")):
                    continue
                if u in end_gates:
                    return d
                for v, w, _ in node_adj.get(u, []):
                    nd = d + w
                    if nd < dist.get(v, float("inf")):
                        dist[v] = nd
                        heapq.heappush(pq, (nd, v))
            return None

        gates_by_zone: dict[str, list[str]] = defaultdict(list)
        for gid, g in gate_by_id.items():
            if isinstance(g.get("zone_id"), str):
                gates_by_zone[g["zone_id"]].append(gid)

        for pair_key, baseline_s in walk_baselines.items():
            if "--" not in pair_key:
                continue
            ta, tb = pair_key.split("--", 1)
            d_m = shortest_road_dist(gates_by_zone.get(ta, []), set(gates_by_zone.get(tb, [])))
            if d_m is None:
                s07_issues.append(f"{pair_key}: no road path between towns")
                continue
            actual_s = d_m / RUN_SPEED_M_S
            rel = abs(actual_s - baseline_s) / baseline_s
            if rel > 0.40:
                s07_issues.append(
                    f"{pair_key}: walk time {actual_s:.1f}s vs baseline {baseline_s:.1f}s ({rel*100:.1f}% > 40%)"
                )
        checks.append(
            CheckResult(
                id="MM-S07",
                status=_promote_status(stage, not s07_issues),
                message=(
                    "All linked town walk times within ±40% of sign-off baseline"
                    if not s07_issues
                    else f"{len(s07_issues)} walk-time drift violation(s)"
                ),
                details={"issues": s07_issues[:50]},
            )
        )

    # ------------------------------------------------------------------
    # MM-S08: Every zone with a 3D plan: outline inside footprint (<= 2m) & coverage >= 0.85
    # ------------------------------------------------------------------
    zones_with_plan = [
        z for z in zones if isinstance(z, dict) and isinstance(z.get("plan"), dict)
    ]
    if not zones_with_plan:
        checks.append(
            CheckResult(
                id="MM-S08",
                status="SKIP",
                message="Skipped: no zones declare a 3D plan",
                details={"reason": "no_zone_plans"},
            )
        )
    elif repo_root is None:
        checks.append(
            CheckResult(
                id="MM-S08",
                status="SKIP",
                message="Skipped: --repo-root not provided to verify zone 3D plans",
                details={"reason": "missing_repo_root", "plan_count": len(zones_with_plan)},
            )
        )
    else:
        s08_errors: list[str] = []
        for z in zones_with_plan:
            zid = z.get("id", "<unknown>")
            plan_info = z["plan"]
            p_str = plan_info.get("path", "")
            ok_p, reason_p = _is_valid_repo_relative_path(p_str)
            if not ok_p:
                s08_errors.append(f"{zid}: invalid plan.path ({reason_p})")
                continue
            p_file = (repo_root / p_str).resolve()
            if not p_file.is_file():
                s08_errors.append(f"{zid}: plan file missing at {p_str}")
                continue
            p_bytes = p_file.read_bytes()
            actual_sha = hashlib.sha256(p_bytes).hexdigest()
            if actual_sha != plan_info.get("sha256"):
                s08_errors.append(
                    f"{zid}: plan sha256 mismatch ({actual_sha[:12]} != {str(plan_info.get('sha256'))[:12]})"
                )
            try:
                plan_doc = json.loads(p_bytes.decode("utf-8"), parse_constant=_reject_json_constant)
            except Exception as exc:
                s08_errors.append(f"{zid}: unreadable plan JSON: {exc}")
                continue
            outline = None
            if isinstance(plan_doc, dict):
                for key in ("footprint", "outline", "wall_polygon"):
                    raw_out = plan_doc.get(key)
                    if isinstance(raw_out, list) and len(raw_out) >= 3:
                        outline = _safe_clean_ring(raw_out)
                        break
            if outline is None or len(outline) < 3 or not is_simple_polygon(outline):
                s08_errors.append(
                    f"{zid}: 3D plan missing valid simple 2D outline (footprint/outline/wall_polygon)"
                )
                continue
            if zid in zone_rings and zid in zone_tris:
                z_ring = zone_rings[zid]
                z_tris = zone_tris[zid]
                for pt in outline:
                    if not point_in_polygon(pt, z_ring, include_boundary=True):
                        d_out = point_to_polygon_boundary_dist(pt, z_ring)
                        if d_out > 2.0:
                            s08_errors.append(
                                f"{zid}: plan outline vertex extends {d_out:.2f}m outside footprint (> 2.0m)"
                            )
                            break
                z_area = abs(signed_area(z_ring))
                if z_area > EPS:
                    cov = polygon_intersection_area(outline, z_ring, triangulate_polygon(outline), z_tris) / z_area
                    if cov < 0.85:
                        s08_errors.append(f"{zid}: plan coverage {cov:.2f} < 0.85")
        checks.append(
            CheckResult(
                id="MM-S08",
                status="PASS" if not s08_errors else "FAIL",
                message=(
                    "All zone 3D plans verified against footprints"
                    if not s08_errors
                    else f"{len(s08_errors)} zone 3D plan error(s)"
                ),
                details={"errors": s08_errors[:50]},
            )
        )

    # ------------------------------------------------------------------
    # MM-G01: Each gate lies on its zone's footprint boundary (<= 0.25m);
    # for kind == 'instance' (dungeon entrances per physics-2-5d / MM-G08),
    # inside or on the zone footprint polygon (<= 0.25m or point-in-polygon);
    # between adjacent zones, on the shared edge
    # ------------------------------------------------------------------
    g01_errors: list[str] = []
    for gid, g in gate_by_id.items():
        zid = g.get("zone_id")
        if not isinstance(zid, str) or zid not in zone_rings:
            g01_errors.append(f"{gid}: references unknown zone_id {zid!r}")
            continue
        if not _is_point2(g.get("pos")):
            g01_errors.append(f"{gid}: invalid pos")
            continue
        pos = (float(g["pos"][0]), float(g["pos"][1]))
        ring = zone_rings[zid]
        d_bnd = point_to_polygon_boundary_dist(pos, ring)
        if g.get("kind") == "instance":
            if not point_in_polygon(pos, ring, include_boundary=True) and d_bnd > 0.25:
                g01_errors.append(
                    f"{gid}: instance gate is outside {zid} footprint by {d_bnd:.3f}m (> 0.25m)"
                )
        else:
            if d_bnd > 0.25:
                g01_errors.append(f"{gid}: distance to {zid} boundary is {d_bnd:.3f}m (> 0.25m)")
        if g.get("pair_kind") == "gate" and isinstance(g.get("pair"), str) and g["pair"] in gate_by_id:
            partner = gate_by_id[g["pair"]]
            other_zid = partner.get("zone_id")
            shared_edges = [
                e
                for e in _as_list(zone_by_id[zid], "edges")
                if isinstance(e, dict) and e.get("kind") == "shared" and e.get("shared_with") == other_zid
            ]
            if shared_edges:
                min_shared_d = float("inf")
                for e in shared_edges:
                    if isinstance(e.get("from_index"), int) and isinstance(e.get("to_index"), int):
                        run = _edge_vertices(ring, int(e["from_index"]), int(e["to_index"]))
                        d_run = point_to_polyline_dist(pos, run)
                        if d_run < min_shared_d:
                            min_shared_d = d_run
                if min_shared_d > 0.25:
                    g01_errors.append(
                        f"{gid}: adjacent gate to {other_zid} is {min_shared_d:.3f}m from shared edge (> 0.25m)"
                    )

    checks.append(
        CheckResult(
            id="MM-G01",
            status="PASS" if not g01_errors else "FAIL",
            message=(
                "All gates sit on their zone footprint boundary (<= 0.25m)"
                if not g01_errors
                else f"{len(g01_errors)} gate boundary placement error(s)"
            ),
            details={"errors": g01_errors[:50]},
        )
    )

    # ------------------------------------------------------------------
    # MM-G02: shared-border gate pairs are strict 1-to-1 (opposite heading ±10°,
    # equal width 1e-4m, height ±0.05m); corridor / fan-in gate pairs need an
    # attached road whose width matches the gate (±0.10m, as MM-RD05), plus
    # equal widths (1e-4m) when the pair is reciprocal.
    # ------------------------------------------------------------------
    g02_errors: list[str] = []
    g02_counts = {
        "shared_border_gates": 0,
        "corridor_fanin_gates": 0,
        "instance_gates": 0,
        "border_portal_gates": 0,
        "lake_gates": 0,
        "null_pair_gates": 0,
    }
    for gid, g in gate_by_id.items():
        pk = g.get("pair_kind")
        pair_id = g.get("pair")
        if pk != "instance" and pair_id is None:
            g02_counts["null_pair_gates"] += 1
        if pair_id is not None and pair_id == gid:
            g02_errors.append(f"{gid}: gate is paired with itself")
            continue
        if pk == "instance":
            g02_counts["instance_gates"] += 1
        elif pk == "lake":
            g02_counts["lake_gates"] += 1
            if not isinstance(pair_id, str) or pair_id not in lake_by_id:
                g02_errors.append(f"{gid}: lake pair {pair_id!r} not found")
        elif pk == "border_portal":
            g02_counts["border_portal_gates"] += 1
            if not isinstance(pair_id, str) or pair_id not in portal_by_id:
                g02_errors.append(f"{gid}: border_portal pair {pair_id!r} not found")
        elif pk == "gate":
            if not isinstance(pair_id, str) or pair_id not in gate_by_id:
                g02_errors.append(f"{gid}: paired gate {pair_id!r} not found")
                continue
            partner = gate_by_id[pair_id]
            if not isinstance(g.get("zone_id"), str) or not isinstance(partner.get("zone_id"), str):
                g02_errors.append(
                    f"{gid} <-> {pair_id}: non-string zone_id {g.get('zone_id')!r} / {partner.get('zone_id')!r}"
                )
                continue
            if not _is_num(g.get("width_m")):
                g02_errors.append(f"{gid}: width_m {g.get('width_m')!r} is not a finite number")
                continue
            reciprocal = partner.get("pair") == gid
            gw = float(g["width_m"])
            if _zones_share_edge(zone_by_id, g["zone_id"], partner["zone_id"]):
                g02_counts["shared_border_gates"] += 1
                if not reciprocal:
                    g02_errors.append(
                        f"{gid}: shared-border pair {pair_id} is not reciprocal (points to {partner.get('pair')!r})"
                    )
                bad = [
                    f"{who}.{key}={src.get(key)!r}"
                    for who, src in ((gid, g), (pair_id, partner))
                    for key in ("heading_deg", "width_m", "y")
                    if not _is_num(src.get(key))
                ]
                if bad:
                    g02_errors.append(f"{gid} <-> {pair_id}: non-numeric shared-border field(s) {', '.join(bad)}")
                    continue
                h_diff = angular_diff_deg((float(g["heading_deg"]) + 180.0) % 360.0, float(partner["heading_deg"]))
                if h_diff > 10.0 + 1e-6:
                    g02_errors.append(
                        f"{gid} <-> {pair_id}: headings {g['heading_deg']}° and {partner['heading_deg']}° "
                        f"off opposite by {h_diff:.2f}° (> 10°)"
                    )
                w_diff = abs(gw - float(partner["width_m"]))
                if w_diff > 1e-4:
                    g02_errors.append(
                        f"{gid} <-> {pair_id}: widths {g['width_m']}m vs {partner['width_m']}m differ by {w_diff:.4f}m"
                    )
                y_diff = abs(float(g["y"]) - float(partner["y"]))
                if y_diff > 0.05 + 1e-6:
                    g02_errors.append(
                        f"{gid} <-> {pair_id}: heights {g['y']}m vs {partner['y']}m differ by {y_diff:.3f}m (> 0.05m)"
                    )
            else:
                g02_counts["corridor_fanin_gates"] += 1
                rid = g.get("road_id")
                r = road_by_id.get(rid) if isinstance(rid, str) else None
                if r is None:
                    g02_errors.append(f"{gid}: corridor gate road_id {rid!r} not found")
                elif gid not in (r.get("from"), r.get("to")):
                    g02_errors.append(f"{gid}: corridor road {rid} does not end at this gate")
                elif not _is_num(r.get("width_m")):
                    g02_errors.append(f"{gid}: corridor road {rid} width_m {r.get('width_m')!r} is not a finite number")
                elif abs(float(r["width_m"]) - gw) > 0.10 + 1e-6:
                    g02_errors.append(
                        f"{gid}: corridor road {rid} width {r['width_m']}m != gate width {gw}m (±0.10m)"
                    )
                if reciprocal:
                    if not _is_num(partner.get("width_m")):
                        g02_errors.append(
                            f"{gid} <-> {pair_id}: partner width_m {partner.get('width_m')!r} is not a finite number"
                        )
                    elif abs(gw - float(partner["width_m"])) > 1e-4:
                        g02_errors.append(
                            f"{gid} <-> {pair_id}: reciprocal corridor widths {gw}m vs {partner['width_m']}m differ"
                        )
        else:
            g02_errors.append(f"{gid}: unknown pair_kind {pk!r}")

    checks.append(
        CheckResult(
            id="MM-G02",
            status="PASS" if not g02_errors else "FAIL",
            message=(
                "All gate pairs satisfy the shared-border / corridor fan-in contract"
                if not g02_errors
                else f"{len(g02_errors)} gate pairing error(s)"
            ),
            details={**g02_counts, "errors": g02_errors[:50]},
        )
    )

    # ------------------------------------------------------------------
    # MM-G03: compass tag = 8-way sector of (zone anchor -> gate) (±22.5°)
    # ------------------------------------------------------------------
    g03_errors: list[str] = []
    for gid, g in gate_by_id.items():
        zid = g.get("zone_id")
        if not isinstance(zid, str) or zid not in zone_by_id:
            continue
        anchor = zone_by_id[zid].get("anchor")
        pos = g.get("pos")
        if not (_is_point2(anchor) and _is_point2(pos)):
            continue
        compass = g.get("compass")
        sector_center = COMPASS_CENTERS_DEG.get(compass) if isinstance(compass, str) else None
        if sector_center is None:
            g03_errors.append(f"{gid}: unknown compass tag {compass!r}")
            continue
        dx = float(pos[0]) - float(anchor[0])
        dy = float(pos[1]) - float(anchor[1])
        if math.hypot(dx, dy) <= EPS:
            if g.get("kind") == "instance":
                continue
            g03_errors.append(f"{gid}: gate coincides with zone anchor")
            continue
        bearing = compass_bearing_deg(dx, dy)
        diff = angular_diff_deg(bearing, sector_center)
        if diff > 22.5 + 1e-6:
            g03_errors.append(
                f"{gid}: compass {compass!r} (center {sector_center}°) disagrees with anchor->gate bearing "
                f"{bearing:.1f}° (diff {diff:.1f}° > 22.5°)"
            )

    checks.append(
        CheckResult(
            id="MM-G03",
            status="PASS" if not g03_errors else "FAIL",
            message=(
                "All gate compass tags match 8-way sector from zone anchor (±22.5°)"
                if not g03_errors
                else f"{len(g03_errors)} gate compass mismatch(es)"
            ),
            details={"errors": g03_errors[:50]},
        )
    )

    # ------------------------------------------------------------------
    # MM-G04: Paired gate target shares a border or is reached by one road corridor
    # with no zone in between
    # ------------------------------------------------------------------
    g04_errors: list[str] = []
    for gid, g in gate_by_id.items():
        if g.get("pair_kind") != "gate":
            continue
        partner_id = g.get("pair")
        if not isinstance(partner_id, str) or partner_id not in gate_by_id:
            continue
        za = g.get("zone_id")
        zb = gate_by_id[partner_id].get("zone_id")
        if not isinstance(za, str) or not isinstance(zb, str) or za == zb:
            continue
        # Check if za and zb share a border edge
        shares_edge = any(
            isinstance(e, dict) and e.get("kind") == "shared" and e.get("shared_with") == zb
            for e in _as_list(zone_by_id.get(za), "edges")
        )
        if shares_edge:
            continue
        # Otherwise check Dijkstra over roads passing only through junctions (no intermediate gates)
        pq_g04: list[tuple[float, str, bool]] = [(0.0, gid, False)]
        best_seen: dict[str, float] = {gid: 0.0}
        found = False
        best_dist = float("inf")
        is_transport = False
        while pq_g04:
            dist_so_far, curr, has_transport = heapq.heappop(pq_g04)
            if dist_so_far > best_seen.get(curr, float("inf")) + 1e-9:
                continue
            for nxt, seg_len, rid in node_adj.get(curr, []):
                tier = road_by_id[rid].get("tier", "")
                nxt_transport = has_transport or (tier in ("highway", "main"))
                nd = dist_so_far + seg_len
                if nxt == partner_id:
                    found = True
                    if nd < best_dist:
                        best_dist = nd
                        is_transport = nxt_transport
                    continue
                if nxt in gate_by_id:
                    continue
                if nd < best_seen.get(nxt, float("inf")) - 1e-9:
                    best_seen[nxt] = nd
                    heapq.heappush(pq_g04, (nd, nxt, nxt_transport))
        if not found:
            g04_errors.append(
                f"{gid} -> {partner_id}: zones {za} and {zb} neither share a border nor connect via one road corridor"
            )
        elif best_dist > 600.0 and not is_transport:
            g04_errors.append(
                f"{gid} -> {partner_id}: non-transport corridor length {best_dist:.1f}m > 600m"
            )

    checks.append(
        CheckResult(
            id="MM-G04",
            status="PASS" if not g04_errors else "FAIL",
            message=(
                "All paired gates share a border or connect via a direct road corridor"
                if not g04_errors
                else f"{len(g04_errors)} gate corridor error(s)"
            ),
            details={"errors": g04_errors[:50]},
        )
    )

    # ------------------------------------------------------------------
    # MM-G05: 30m outward probe from a land gate is dry (0 wet samples, 2m step)
    # ------------------------------------------------------------------
    g05_errors: list[str] = []
    for gid, g in gate_by_id.items():
        if g.get("kind") != "land":
            continue
        if not (_is_point2(g.get("pos")) and _is_num(g.get("heading_deg"))):
            continue
        px, py = float(g["pos"][0]), float(g["pos"][1])
        ux, uy = heading_unit_vec(float(g["heading_deg"]))
        for step_i in range(1, 16):
            dist_m = step_i * 2.0
            sample = (px + ux * dist_m, py + uy * dist_m)
            hit_water = point_in_any_water(sample)
            if hit_water is not None:
                g05_errors.append(
                    f"{gid}: outward probe at {dist_m:.0f}m ({sample[0]:.1f}, {sample[1]:.1f}) hits water {hit_water}"
                )
                break

    checks.append(
        CheckResult(
            id="MM-G05",
            status="PASS" if not g05_errors else "FAIL",
            message=(
                "All land gates pass 30m outward dry probe"
                if not g05_errors
                else f"{len(g05_errors)} land gate(s) hit water on 30m outward probe"
            ),
            details={"errors": g05_errors[:50]},
        )
    )

    # ------------------------------------------------------------------
    # MM-G06: Every playable zone has >= 1 gate; zone graph connected;
    # every town has a gate on a main or highway road
    # ------------------------------------------------------------------
    g06_errors: list[str] = []
    playable_zids = [zid for zid in zids if zone_by_id[zid].get("kind") in playable_kinds]
    zone_gates: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for g in gate_by_id.values():
        if isinstance(g.get("zone_id"), str):
            zone_gates[g["zone_id"]].append(g)

    for zid in playable_zids:
        if not zone_gates[zid]:
            g06_errors.append(f"{zid}: has 0 gates")

    # Town gate on main or highway road
    gate_road_tiers: dict[str, set[str]] = defaultdict(set)
    for r in road_by_id.values():
        tier = str(r.get("tier", ""))
        u_end = r.get("from")
        v_end = r.get("to")
        if isinstance(u_end, str) and u_end in gate_by_id:
            gate_road_tiers[u_end].add(tier)
        if isinstance(v_end, str) and v_end in gate_by_id:
            gate_road_tiers[v_end].add(tier)
    for gid, g in gate_by_id.items():
        rid = g.get("road_id")
        if isinstance(rid, str) and rid in road_by_id:
            gate_road_tiers[gid].add(str(road_by_id[rid].get("tier", "")))

    for zid in playable_zids:
        if zone_by_id[zid].get("kind") == "town":
            has_major = any(
                bool(gate_road_tiers[g["id"]] & {"main", "highway"}) for g in zone_gates[zid]
            )
            if not has_major:
                g06_errors.append(f"town {zid}: no gate connected to a 'main' or 'highway' road")

    # Zone graph connectivity (shared edges + paired gates + road graph)
    if len(playable_zids) > 1:
        zone_adj: dict[str, set[str]] = defaultdict(set)
        for zid in playable_zids:
            for e in _as_list(zone_by_id[zid], "edges"):
                if isinstance(e, dict) and e.get("kind") == "shared" and isinstance(e.get("shared_with"), str):
                    zone_adj[zid].add(e["shared_with"])
                    zone_adj[e["shared_with"]].add(zid)
        for g in gate_by_id.values():
            pair_id = g.get("pair")
            if g.get("pair_kind") == "gate" and isinstance(pair_id, str) and pair_id in gate_by_id:
                za = g.get("zone_id")
                zb = gate_by_id[pair_id].get("zone_id")
                if isinstance(za, str) and isinstance(zb, str):
                    zone_adj[za].add(zb)
                    zone_adj[zb].add(za)
        # Road connectivity through junctions
        for start_gid, g in gate_by_id.items():
            za = g.get("zone_id")
            if not isinstance(za, str):
                continue
            seen_nodes: set[str] = {start_gid}
            dq: deque[str] = deque([start_gid])
            while dq:
                curr = dq.popleft()
                for nxt, _, _ in node_adj.get(curr, []):
                    if nxt in seen_nodes:
                        continue
                    seen_nodes.add(nxt)
                    if nxt in gate_by_id:
                        zb = gate_by_id[nxt].get("zone_id")
                        if isinstance(zb, str):
                            zone_adj[za].add(zb)
                            zone_adj[zb].add(za)
                    else:
                        dq.append(nxt)
        visited_z: set[str] = {playable_zids[0]}
        dq_z: deque[str] = deque([playable_zids[0]])
        while dq_z:
            u = dq_z.popleft()
            for v in zone_adj.get(u, ()):
                if v not in visited_z:
                    visited_z.add(v)
                    dq_z.append(v)
        unreached = [z for z in playable_zids if z not in visited_z]
        if unreached:
            g06_errors.append(f"zone graph disconnected; unreached from {playable_zids[0]}: {unreached}")

    checks.append(
        CheckResult(
            id="MM-G06",
            status="PASS" if not g06_errors else "FAIL",
            message=(
                "Every playable zone has gates, graph is connected, and every town has a major road gate"
                if not g06_errors
                else f"{len(g06_errors)} gate/graph connectivity error(s)"
            ),
            details={"errors": g06_errors[:50]},
        )
    )

    # ------------------------------------------------------------------
    # MM-G07: Border portals lie on frame edge (<= 1m) with non-null y, match topology
    # ------------------------------------------------------------------
    g07_errors: list[str] = []
    border_portals_mm = [p for p in portals if isinstance(p, dict) and p.get("kind") == "border"]
    for p in border_portals_mm:
        pid = p.get("id", "<unknown>")
        if not _is_point2(p.get("pos")):
            g07_errors.append(f"portal {pid}: invalid pos")
            continue
        px, py = float(p["pos"][0]), float(p["pos"][1])
        edge_dist = min(abs(px), abs(width_m - px), abs(py), abs(height_m - py))
        if edge_dist > 1.0:
            g07_errors.append(f"portal {pid}: {edge_dist:.2f}m from frame edge (> 1.0m)")
        if not _is_num(p.get("y")):
            g07_errors.append(f"portal {pid}: missing numeric y height")

    if topology is not None:
        cid = master_map.get("continent_id")
        for tp in topology.get("border_portals", []):
            if not isinstance(tp, dict) or cid not in (tp.get("continents") or []):
                continue
            tpid = tp.get("id")
            if tpid not in portal_by_id:
                g07_errors.append(f"topology border portal {tpid!r} missing from master map portals")
                continue
            mp = portal_by_id[tpid]
            wxy = tp.get("world_xy_km")
            if isinstance(wxy, list) and len(wxy) == 2:
                ex = (float(wxy[0]) - bbox_km[0]) * 1000.0
                ey = (float(wxy[1]) - bbox_km[1]) * 1000.0
                d_tp = math.hypot(float(mp["pos"][0]) - ex, float(mp["pos"][1]) - ey)
                if d_tp > 1.0:
                    g07_errors.append(
                        f"portal {tpid}: position differs from topology by {d_tp:.2f}m (> 1.0m)"
                    )
        checks.append(
            CheckResult(
                id="MM-G07",
                status="PASS" if not g07_errors else "FAIL",
                message=(
                    "All border portals sit on frame edge with valid heights and match topology"
                    if not g07_errors
                    else f"{len(g07_errors)} border portal error(s)"
                ),
                details={"errors": g07_errors[:50]},
            )
        )
    else:
        if g07_errors:
            checks.append(
                CheckResult(
                    id="MM-G07",
                    status="FAIL",
                    message=f"{len(g07_errors)} border portal geometry error(s)",
                    details={"errors": g07_errors[:50], "topology_checked": False},
                )
            )
        else:
            checks.append(
                CheckResult(
                    id="MM-G07",
                    status="SKIP",
                    message="Skipped: --topology not provided for border portal topology parity",
                    details={"reason": "missing_topology"},
                )
            )

    # ------------------------------------------------------------------
    # MM-G08: Dungeon entrance lies inside its host zone or its own footprint
    # ------------------------------------------------------------------
    g08_errors: list[str] = []
    for zid in zids:
        z = zone_by_id[zid]
        if z.get("kind") != "dungeon_entrance":
            continue
        ring = zone_rings.get(zid, [])
        anchor = z.get("anchor")
        if not (isinstance(anchor, list) and len(anchor) == 2):
            g08_errors.append(f"{zid}: missing anchor")
            continue
        ap = (float(anchor[0]), float(anchor[1]))
        in_own = bool(ring) and point_in_polygon(ap, ring, include_boundary=True)
        in_host = any(
            oid != zid
            and zone_by_id[oid].get("kind") in ("town", "hunting_zone")
            and oid in zone_rings
            and point_in_polygon(ap, zone_rings[oid], include_boundary=True)
            for oid in zids
        )
        if not in_own and not in_host:
            g08_errors.append(f"{zid}: dungeon anchor {ap} lies outside its own footprint and any host zone")

    checks.append(
        CheckResult(
            id="MM-G08",
            status="PASS" if not g08_errors else "FAIL",
            message=(
                "All dungeon entrances lie inside their own footprint or host zone"
                if not g08_errors
                else f"{len(g08_errors)} dungeon entrance placement error(s)"
            ),
            details={"errors": g08_errors[:50]},
        )
    )

    # ------------------------------------------------------------------
    # MM-R01: water_y never rises downstream (uphill <= 0.01m); total drop > 0
    # ------------------------------------------------------------------
    r01_errors: list[str] = []
    for rid, rv in river_by_id.items():
        cl = rv.get("centreline", [])
        if len(cl) < 2:
            continue
        for i in range(len(cl) - 1):
            y0 = float(cl[i][2])
            y1 = float(cl[i + 1][2])
            if y1 - y0 > 0.01 + 1e-9:
                r01_errors.append(
                    f"{rid}: uphill step at vertex {i}->{i+1} ({y0:.3f}m -> {y1:.3f}m, +{y1 - y0:.3f}m > 0.01m)"
                )
        total_drop = float(cl[0][2]) - float(cl[-1][2])
        if total_drop <= 0.0:
            r01_errors.append(f"{rid}: total drop {total_drop:.3f}m <= 0")

    checks.append(
        CheckResult(
            id="MM-R01",
            status="PASS" if not r01_errors else "FAIL",
            message=(
                "All rivers flow monotonically downhill with positive total drop"
                if not r01_errors
                else f"{len(r01_errors)} river monotonicity error(s)"
            ),
            details={"errors": r01_errors[:50]},
        )
    )

    # ------------------------------------------------------------------
    # MM-R02: Source & mouth declared; mouth water_y equals receiving surface (±0.05m)
    # unless a waterfall declares the drop
    # ------------------------------------------------------------------
    r02_errors: list[str] = []
    for rid, rv in river_by_id.items():
        cl = rv.get("centreline", [])
        if len(cl) < 2:
            continue
        mouth = rv.get("mouth", {})
        mk = mouth.get("kind")
        mref = mouth.get("ref")
        mouth_y = float(cl[-1][2])
        wfs = rv.get("waterfalls", [])
        end_wfs = [
            wf for wf in wfs if isinstance(wf, dict) and int(wf.get("at_index", -1)) >= len(cl) - 2
        ]
        if mk == "lake":
            if not isinstance(mref, str) or mref not in lake_by_id:
                r02_errors.append(f"{rid}: mouth lake ref {mref!r} not found")
            elif _is_num(lake_by_id[mref].get("surface_y")):
                target_y = float(lake_by_id[mref]["surface_y"])
                ok = abs(mouth_y - target_y) <= 0.05 + 1e-6 or any(
                    abs(float(wf["base_y"]) - target_y) <= 0.05 + 1e-6 for wf in end_wfs
                )
                if not ok:
                    r02_errors.append(
                        f"{rid}: mouth water_y {mouth_y:.2f}m != lake {mref} surface_y {target_y:.2f}m (±0.05m)"
                    )
        elif mk == "river":
            if mref not in river_by_id:
                r02_errors.append(f"{rid}: mouth river ref {mref!r} not found")
            else:
                recv_cl = river_by_id[mref].get("centreline", [])
                if recv_cl:
                    mx, my = float(cl[-1][0]), float(cl[-1][1])
                    nearest = min(
                        recv_cl, key=lambda p: math.hypot(float(p[0]) - mx, float(p[1]) - my)
                    )
                    target_y = float(nearest[2])
                    ok = abs(mouth_y - target_y) <= 0.05 + 1e-6 or any(
                        abs(float(wf["base_y"]) - target_y) <= 0.05 + 1e-6 for wf in end_wfs
                    )
                    if not ok:
                        r02_errors.append(
                            f"{rid}: mouth water_y {mouth_y:.2f}m != river {mref} water_y {target_y:.2f}m (±0.05m)"
                        )

    checks.append(
        CheckResult(
            id="MM-R02",
            status="PASS" if not r02_errors else "FAIL",
            message=(
                "All river mouths match their receiving water surface (±0.05m)"
                if not r02_errors
                else f"{len(r02_errors)} river mouth error(s)"
            ),
            details={"errors": r02_errors[:50]},
        )
    )

    # ------------------------------------------------------------------
    # MM-R03: Lake outlet head equals lake surface (±0.05m)
    # ------------------------------------------------------------------
    r03_errors: list[str] = []
    for rid, rv in river_by_id.items():
        cl = rv.get("centreline", [])
        if not cl:
            continue
        src = rv.get("source", {})
        if src.get("kind") == "lake_outlet":
            sref = src.get("ref")
            if not isinstance(sref, str) or sref not in lake_by_id:
                r03_errors.append(f"{rid}: lake_outlet ref {sref!r} not found")
            elif _is_num(lake_by_id[sref].get("surface_y")) and _is_river_point(cl[0]):
                lake_y = float(lake_by_id[sref]["surface_y"])
                head_y = float(cl[0][2])
                if abs(head_y - lake_y) > 0.05 + 1e-6:
                    r03_errors.append(
                        f"{rid}: outlet head water_y {head_y:.2f}m != lake {sref} surface_y {lake_y:.2f}m (±0.05m)"
                    )

    checks.append(
        CheckResult(
            id="MM-R03",
            status="PASS" if not r03_errors else "FAIL",
            message=(
                "All lake outlets start at their lake surface (±0.05m)"
                if not r03_errors
                else f"{len(r03_errors)} lake outlet head error(s)"
            ),
            details={"errors": r03_errors[:50]},
        )
    )

    # ------------------------------------------------------------------
    # MM-R04: Any drop > 0.5m between neighbouring vertices is a declared waterfall
    # ------------------------------------------------------------------
    r04_errors: list[str] = []
    for rid, rv in river_by_id.items():
        cl = rv.get("centreline", [])
        wfs = rv.get("waterfalls", [])
        wf_by_idx: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for wf in wfs:
            if not isinstance(wf, dict):
                continue
            raw_idx = wf.get("at_index")
            if not isinstance(raw_idx, int) or isinstance(raw_idx, bool):
                r04_errors.append(f"{rid}: waterfall {wf.get('id')} has invalid at_index")
                continue
            idx = int(raw_idx)
            if idx < 0 or idx >= len(cl):
                r04_errors.append(f"{rid}: waterfall {wf.get('id')} at_index {idx} out of range")
                continue
            if not (_is_num(wf.get("lip_y")) and _is_num(wf.get("base_y"))):
                r04_errors.append(f"{rid}: waterfall {wf.get('id')} has invalid lip_y/base_y")
                continue
            if float(wf["lip_y"]) <= float(wf["base_y"]):
                r04_errors.append(
                    f"{rid}: waterfall {wf.get('id')} lip_y ({wf['lip_y']}) <= base_y ({wf['base_y']})"
                )
            wf_by_idx[idx].append(wf)
        for i in range(len(cl) - 1):
            y0 = float(cl[i][2])
            y1 = float(cl[i + 1][2])
            drop = y0 - y1
            if drop > 0.5 + 1e-6:
                cands = wf_by_idx.get(i, []) + wf_by_idx.get(i + 1, [])
                if not cands:
                    r04_errors.append(
                        f"{rid}: undeclared drop of {drop:.2f}m (> 0.5m) at vertex {i}->{i+1}"
                    )
                else:
                    matched_wf = any(
                        abs(float(wf["lip_y"]) - y0) <= 0.05 + 1e-6
                        and abs(float(wf["base_y"]) - y1) <= 0.05 + 1e-6
                        for wf in cands
                    )
                    if not matched_wf:
                        r04_errors.append(
                            f"{rid}: waterfall at vertex {i}->{i+1} lip_y/base_y does not match water_y ({y0:.2f}->{y1:.2f})"
                        )

    checks.append(
        CheckResult(
            id="MM-R04",
            status="PASS" if not r04_errors else "FAIL",
            message=(
                "All river drops > 0.5m have declared waterfalls"
                if not r04_errors
                else f"{len(r04_errors)} undeclared or invalid waterfall error(s)"
            ),
            details={"errors": r04_errors[:50]},
        )
    )

    # ------------------------------------------------------------------
    # MM-R05: River width >= 2m at every vertex; crosses zone only on river_through
    # ------------------------------------------------------------------
    r05_errors: list[str] = []
    for rid, rv in river_by_id.items():
        cl = rv.get("centreline", [])
        for idx, pt in enumerate(cl):
            if float(pt[3]) < 2.0 - 1e-6:
                r05_errors.append(f"{rid}: vertex[{idx}] width {pt[3]}m < 2.0m")
        declared_through: dict[str, set[int]] = defaultdict(set)
        for rt in rv.get("river_through", []):
            if not isinstance(rt, dict):
                continue
            tzid = rt.get("zone_id")
            fi = int(rt.get("from_index", -1))
            ti = int(rt.get("to_index", -1))
            if tzid not in zone_by_id:
                r05_errors.append(f"{rid}: river_through references unknown zone {tzid!r}")
                continue
            if not (0 <= fi < ti < len(cl)):
                r05_errors.append(f"{rid}: river_through invalid range [{fi}, {ti}] for len {len(cl)}")
                continue
            for seg_i in range(fi, ti):
                declared_through[tzid].add(seg_i)
        for seg_i in range(len(cl) - 1):
            seg_pts = [(float(cl[seg_i][0]), float(cl[seg_i][1])), (float(cl[seg_i + 1][0]), float(cl[seg_i + 1][1]))]
            for zid in zids:
                if seg_i in declared_through.get(zid, set()):
                    continue
                z_ring = zone_rings.get(zid)
                if z_ring and polyline_intersects_polygon(seg_pts, z_ring):
                    # Verify non-trivial interior crossing (not merely touching a shore boundary)
                    z_tris = zone_tris.get(zid, [])
                    ov = tris_polygon_overlap_area(
                        river_bank_tris([cl[seg_i], cl[seg_i + 1]]), z_ring, z_tris
                    )
                    if ov > 1.0:
                        r05_errors.append(
                            f"{rid}: segment {seg_i}->{seg_i+1} crosses zone {zid} ({ov:.1f}m²) without river_through"
                        )

    checks.append(
        CheckResult(
            id="MM-R05",
            status="PASS" if not r05_errors else "FAIL",
            message=(
                "All rivers have width >= 2m and respect river_through declarations"
                if not r05_errors
                else f"{len(r05_errors)} river width / river_through error(s)"
            ),
            details={"errors": r05_errors[:50]},
        )
    )

    # ------------------------------------------------------------------
    # MM-R06 ▲: Bank ground above water (>= 0.3m, sampled every 20m) — requires DEM
    # ------------------------------------------------------------------
    checks.append(
        CheckResult(
            id="MM-R06",
            status="SKIP",
            message="Skipped: DEM input not provided for river bank elevation check",
            details={"reason": "missing_dem"},
        )
    )

    # ------------------------------------------------------------------
    # MM-R07: Every road x water intersection has a bridge or ford; bridge deck >= 2.0m
    # ------------------------------------------------------------------
    r07_errors: list[str] = []
    for rid_road, r in road_by_id.items():
        cl = [p for p in _as_list(r, "centreline") if _is_point3(p)]
        pts2 = [(float(p[0]), float(p[1])) for p in cl]
        crossings = _as_list(r, "crossings")
        crossings_by_over: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for c in crossings:
            if isinstance(c, dict) and isinstance(c.get("over"), str):
                crossings_by_over[c["over"]].append(c)

        # Check all intersections with rivers
        for rv_id, rv in river_by_id.items():
            rv_cl = [p for p in _as_list(rv, "centreline") if _is_river_point(p)]
            rv_pts2 = [(float(p[0]), float(p[1])) for p in rv_cl]
            hit_water_ys: list[float] = []
            for i in range(len(pts2) - 1):
                for j in range(len(rv_pts2) - 1):
                    if segments_intersect(pts2[i], pts2[i + 1], rv_pts2[j], rv_pts2[j + 1]):
                        hit_water_ys.append(max(float(rv_cl[j][2]), float(rv_cl[j + 1][2])))
            if hit_water_ys:
                c_list = crossings_by_over.get(rv_id, [])
                if not c_list:
                    r07_errors.append(f"road {rid_road} crosses river {rv_id} with no declared bridge/ford")
                else:
                    worst_water_y = max(hit_water_ys)
                    for c in c_list:
                        if c.get("kind") == "bridge" and _is_num(c.get("deck_y")):
                            clr = float(c["deck_y"]) - worst_water_y
                            if clr < 2.0 - 1e-6:
                                r07_errors.append(
                                    f"road {rid_road} bridge over {rv_id}: clearance {clr:.2f}m < 2.0m"
                                )

        # Check intersections with lakes (excluding islands) using boundary intersection + 2m sampling
        for lid, lk in lake_by_id.items():
            l_ring = lake_rings.get(lid)
            if not l_ring:
                continue
            hits_lake = False
            for i in range(len(pts2) - 1):
                a, b = pts2[i], pts2[i + 1]
                seg_l = math.hypot(b[0] - a[0], b[1] - a[1])
                steps = max(2, int(math.ceil(seg_l / 2.0)))
                for s in range(0, steps + 1):
                    t = s / steps
                    sp = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
                    if point_in_lake_wet(sp, lid):
                        hits_lake = True
                        break
                if hits_lake:
                    break
            if hits_lake:
                c_list = crossings_by_over.get(lid, [])
                if not c_list:
                    r07_errors.append(f"road {rid_road} crosses lake {lid} with no declared bridge/ford")
                elif _is_num(lk.get("surface_y")):
                    lake_y = float(lk["surface_y"])
                    for c in c_list:
                        if c.get("kind") == "bridge" and _is_num(c.get("deck_y")):
                            clr = float(c["deck_y"]) - lake_y
                            if clr < 2.0 - 1e-6:
                                r07_errors.append(
                                    f"road {rid_road} bridge over lake {lid}: clearance {clr:.2f}m < 2.0m"
                                )

    checks.append(
        CheckResult(
            id="MM-R07",
            status="PASS" if not r07_errors else "FAIL",
            message=(
                "All road x water crossings have declared bridge/ford with >= 2.0m bridge clearance"
                if not r07_errors
                else f"{len(r07_errors)} road x water crossing error(s)"
            ),
            details={"errors": r07_errors[:50]},
        )
    )

    # ------------------------------------------------------------------
    # MM-RD01: Every road has a tier and width >= tier minimum (§4.3)
    # ------------------------------------------------------------------
    rd01_errors: list[str] = []
    for rid_road, r in road_by_id.items():
        tier = r.get("tier")
        tier_cfg = road_tiers.get(tier) if isinstance(tier, str) else None
        if not tier_cfg:
            rd01_errors.append(f"{rid_road}: unknown road tier {tier!r}")
            continue
        min_w = float(tier_cfg["width_m"])
        if not _is_num(r.get("width_m")):
            rd01_errors.append(f"{rid_road}: invalid width_m")
            continue
        if float(r["width_m"]) < min_w - 1e-6:
            rd01_errors.append(f"{rid_road} ({tier}): width {r['width_m']}m < tier min {min_w}m")

    checks.append(
        CheckResult(
            id="MM-RD01",
            status="PASS" if not rd01_errors else "FAIL",
            message=(
                "All roads meet their tier minimum width"
                if not rd01_errors
                else f"{len(rd01_errors)} road width error(s)"
            ),
            details={"errors": rd01_errors[:50]},
        )
    )

    # ------------------------------------------------------------------
    # MM-RD02: Both ends snap to a gate, junction, or portal id (<= 0.25m)
    # ------------------------------------------------------------------
    rd02_errors: list[str] = []
    endpoint_pos: dict[str, Point2] = {}
    for gid, g in gate_by_id.items():
        if _is_point2(g.get("pos")):
            endpoint_pos[gid] = (float(g["pos"][0]), float(g["pos"][1]))
    for jid, j in junction_by_id.items():
        if _is_point2(j.get("pos")):
            endpoint_pos[jid] = (float(j["pos"][0]), float(j["pos"][1]))
    for pid, p in portal_by_id.items():
        if _is_point2(p.get("pos")):
            endpoint_pos[pid] = (float(p["pos"][0]), float(p["pos"][1]))

    for rid_road, r in road_by_id.items():
        cl = [p for p in _as_list(r, "centreline") if _is_point3(p)]
        if len(cl) < 2:
            continue
        u = r.get("from")
        v = r.get("to")
        if not isinstance(u, str) or u not in endpoint_pos:
            rd02_errors.append(f"{rid_road}: 'from' {u!r} is not a known gate, junction, or portal")
        else:
            d0 = math.hypot(float(cl[0][0]) - endpoint_pos[u][0], float(cl[0][1]) - endpoint_pos[u][1])
            if d0 > 0.25 + 1e-6:
                rd02_errors.append(f"{rid_road}: start vertex is {d0:.3f}m from {u} (> 0.25m)")
        if not isinstance(v, str) or v not in endpoint_pos:
            rd02_errors.append(f"{rid_road}: 'to' {v!r} is not a known gate, junction, or portal")
        else:
            d1 = math.hypot(float(cl[-1][0]) - endpoint_pos[v][0], float(cl[-1][1]) - endpoint_pos[v][1])
            if d1 > 0.25 + 1e-6:
                rd02_errors.append(f"{rid_road}: end vertex is {d1:.3f}m from {v} (> 0.25m)")

    checks.append(
        CheckResult(
            id="MM-RD02",
            status="PASS" if not rd02_errors else "FAIL",
            message=(
                "All road endpoints snap to declared gates, junctions, or portals (<= 0.25m)"
                if not rd02_errors
                else f"{len(rd02_errors)} road endpoint snap error(s)"
            ),
            details={"errors": rd02_errors[:50]},
        )
    )

    # ------------------------------------------------------------------
    # MM-RD03: Grade under cap (hard 20% = FAIL; tier caps ▲ = WARN/FAIL)
    # ------------------------------------------------------------------
    rd03_hard_errors: list[str] = []
    rd03_tier_issues: list[str] = []
    for rid_road, r in road_by_id.items():
        cl = [p for p in _as_list(r, "centreline") if _is_point3(p)]
        tier = str(r.get("tier", ""))
        tier_cap = float(road_tiers.get(tier, {}).get("max_grade_pct", road_grade_hard_max_pct))
        for i in range(len(cl) - 1):
            horiz = math.hypot(float(cl[i + 1][0]) - float(cl[i][0]), float(cl[i + 1][1]) - float(cl[i][1]))
            dz = abs(float(cl[i + 1][2]) - float(cl[i][2]))
            if horiz <= EPS:
                if dz > EPS:
                    rd03_hard_errors.append(f"{rid_road}: vertical step at segment {i}")
                continue
            grade_pct = (dz / horiz) * 100.0
            if grade_pct > road_grade_hard_max_pct + 1e-6:
                rd03_hard_errors.append(
                    f"{rid_road}: segment {i} grade {grade_pct:.1f}% > hard cap {road_grade_hard_max_pct:.1f}%"
                )
            elif grade_pct > tier_cap + 1e-6:
                rd03_tier_issues.append(
                    f"{rid_road} ({tier}): segment {i} grade {grade_pct:.1f}% > tier cap {tier_cap:.1f}%"
                )

    if rd03_hard_errors:
        rd03_status = "FAIL"
        rd03_msg = f"{len(rd03_hard_errors)} road segment(s) exceed hard {road_grade_hard_max_pct:.0f}% grade cap"
    elif rd03_tier_issues:
        rd03_status = _promote_status(stage, False)
        rd03_msg = f"{len(rd03_tier_issues)} road segment(s) exceed tier grade cap"
    else:
        rd03_status = "PASS"
        rd03_msg = "All road grades within hard and tier caps"

    checks.append(
        CheckResult(
            id="MM-RD03",
            status=rd03_status,
            message=rd03_msg,
            details={"hard_errors": rd03_hard_errors[:50], "tier_issues": rd03_tier_issues[:50]},
        )
    )

    # ------------------------------------------------------------------
    # MM-RD04: Corridor meets footprint only at its gate (overlap <= 0.5 m²),
    # another corridor only at a junction
    # ------------------------------------------------------------------
    rd04_errors: list[str] = []
    road_ids_list = list(road_by_id.keys())
    for rid_road in road_ids_list:
        r = road_by_id[rid_road]
        cl = [p for p in _as_list(r, "centreline") if _is_point3(p)]
        pts2 = [(float(p[0]), float(p[1])) for p in cl]
        if not _is_num(r.get("width_m")):
            continue
        hw = float(r["width_m"]) * 0.5
        connected_zones: set[str] = set()
        for end_id in (r.get("from"), r.get("to")):
            if isinstance(end_id, str) and end_id in gate_by_id:
                gzid = gate_by_id[end_id].get("zone_id")
                if isinstance(gzid, str):
                    connected_zones.add(gzid)

        for zid in zids:
            z_ring = zone_rings.get(zid)
            z_tris = zone_tris.get(zid)
            if not z_ring or not z_tris:
                continue
            ov_total = 0.0
            for i in range(len(pts2) - 1):
                p0, p1 = pts2[i], pts2[i + 1]
                # For a connected zone, trim only a short stub (max(hw, 1.0)m) at the gate endpoint
                # so a road cleanly exiting a gate does not trigger false overlap, while wall-grazing
                # or cutting across the zone still fails.
                if zid in connected_zones:
                    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
                    seg_l = math.hypot(dx, dy)
                    if seg_l <= EPS:
                        continue
                    trim = max(hw, 1.0)
                    t0 = 0.0
                    t1 = 1.0
                    r_from = r.get("from")
                    r_to = r.get("to")
                    if i == 0 and isinstance(r_from, str) and r_from in gate_by_id and gate_by_id[r_from].get("zone_id") == zid:
                        t0 = min(1.0, trim / seg_l)
                    if (
                        i == len(pts2) - 2
                        and isinstance(r_to, str)
                        and r_to in gate_by_id
                        and gate_by_id[r_to].get("zone_id") == zid
                    ):
                        t1 = max(0.0, 1.0 - trim / seg_l)
                    if t1 <= t0 + 1e-6:
                        continue
                    p0 = (p0[0] + t0 * dx, p0[1] + t0 * dy)
                    p1 = (p0[0] + (t1 - t0) * dx, p0[1] + (t1 - t0) * dy)
                seg_tris = segment_to_capsule_tris(p0, p1, hw)
                ov_total += tris_polygon_overlap_area(seg_tris, z_ring, z_tris)
            if ov_total > 0.5:
                rd04_errors.append(
                    f"road {rid_road} corridor overlaps zone {zid} by {ov_total:.2f} m² (> 0.5 m²)"
                )

    # Road-road crossing away from shared endpoints
    for i in range(len(road_ids_list)):
        ra_id = road_ids_list[i]
        ra = road_by_id[ra_id]
        pts_a = [(float(p[0]), float(p[1])) for p in _as_list(ra, "centreline") if _is_point3(p)]
        ends_a = {e for e in (ra.get("from"), ra.get("to")) if isinstance(e, str)}
        for j in range(i + 1, len(road_ids_list)):
            rb_id = road_ids_list[j]
            rb = road_by_id[rb_id]
            pts_b = [(float(p[0]), float(p[1])) for p in _as_list(rb, "centreline") if _is_point3(p)]
            shared_ends = ends_a & {e for e in (rb.get("from"), rb.get("to")) if isinstance(e, str)}
            shared_pts = [endpoint_pos[e] for e in shared_ends if e in endpoint_pos]
            crossed = False
            for sa in range(len(pts_a) - 1):
                for sb in range(len(pts_b) - 1):
                    if segments_intersect(pts_a[sa], pts_a[sa + 1], pts_b[sb], pts_b[sb + 1]):
                        # Ignore intersection at a shared junction/gate endpoint
                        near_shared = any(
                            point_to_segment_dist(sp, pts_a[sa], pts_a[sa + 1]) <= 0.5
                            and point_to_segment_dist(sp, pts_b[sb], pts_b[sb + 1]) <= 0.5
                            for sp in shared_pts
                        )
                        if not near_shared:
                            rd04_errors.append(
                                f"road {ra_id} crosses road {rb_id} without a shared junction"
                            )
                            crossed = True
                            break
                if crossed:
                    break

    checks.append(
        CheckResult(
            id="MM-RD04",
            status="PASS" if not rd04_errors else "FAIL",
            message=(
                "All road corridors respect zone footprints and meet other roads only at junctions"
                if not rd04_errors
                else f"{len(rd04_errors)} road corridor overlap/crossing error(s)"
            ),
            details={"errors": rd04_errors[:50]},
        )
    )

    # ------------------------------------------------------------------
    # MM-RD05: Road width at a gate equals gate width (±0.10m)
    # ------------------------------------------------------------------
    rd05_errors: list[str] = []
    for rid_road, r in road_by_id.items():
        if not _is_num(r.get("width_m")):
            continue
        rw = float(r["width_m"])
        for end_id in (r.get("from"), r.get("to")):
            if isinstance(end_id, str) and end_id in gate_by_id and _is_num(gate_by_id[end_id].get("width_m")):
                gw = float(gate_by_id[end_id]["width_m"])
                if abs(rw - gw) > 0.10 + 1e-6:
                    rd05_errors.append(
                        f"road {rid_road} width {rw:.2f}m != gate {end_id} width {gw:.2f}m (±0.10m)"
                    )

    checks.append(
        CheckResult(
            id="MM-RD05",
            status="PASS" if not rd05_errors else "FAIL",
            message=(
                "All road widths match connected gate widths (±0.10m)"
                if not rd05_errors
                else f"{len(rd05_errors)} road/gate width mismatch(es)"
            ),
            details={"errors": rd05_errors[:50]},
        )
    )

    # ------------------------------------------------------------------
    # MM-RD06: Road shape guardrails (sharp_bend, zigzag_cluster, overlong_straight)
    # ------------------------------------------------------------------
    rd06_findings: list[dict[str, Any]] = []
    for rid_road, r in road_by_id.items():
        pts2 = [(float(p[0]), float(p[1])) for p in _as_list(r, "centreline") if _is_point3(p)]
        tier = str(r.get("tier", "main"))
        rd06_findings.extend(evaluate_road_shape(rid_road, pts2, tier))

    checks.append(
        CheckResult(
            id="MM-RD06",
            status="PASS" if not rd06_findings else "FAIL",
            message=(
                "All roads pass shape guardrails (sharp_bend, zigzag_cluster, overlong_straight)"
                if not rd06_findings
                else f"{len(rd06_findings)} road shape guardrail violation(s)"
            ),
            details={"findings": rd06_findings[:50]},
        )
    )

    # ------------------------------------------------------------------
    # MM-L01: Lake polygon simple, positive NW Y-down winding; islands strictly
    # inside outer polygon & mutually disjoint; single surface_y
    # ------------------------------------------------------------------
    l01_errors: list[str] = []
    for lid, lk in lake_by_id.items():
        l_ring = lake_rings.get(lid, [])
        if not is_simple_polygon(l_ring):
            l01_errors.append(f"lake {lid}: outer polygon is not simple")
            continue
        l_area = signed_area(l_ring)
        if l_area <= 0.0:
            l01_errors.append(
                f"lake {lid}: outer polygon signed area {l_area:.2f} <= 0 (must be positive in NW Y-down)"
            )
        isl_rings = lake_island_rings.get(lid, [])
        isl_tris_list = lake_island_tris.get(lid, [])
        for idx, ir in enumerate(isl_rings):
            if not is_simple_polygon(ir) or abs(signed_area(ir)) <= EPS:
                l01_errors.append(f"lake {lid}: island[{idx}] is not a simple non-degenerate polygon")
                continue
            # Strictly inside outer polygon: every vertex strictly inside + no edge intersections
            for v_idx, pt in enumerate(ir):
                if not point_in_polygon(pt, l_ring, include_boundary=False):
                    l01_errors.append(
                        f"lake {lid}: island[{idx}] vertex[{v_idx}] is not strictly inside lake polygon"
                    )
                    break
            # Check no island edge intersects lake outer boundary
            edge_hit = False
            for a_i in range(len(ir)):
                a1, a2 = ir[a_i], ir[(a_i + 1) % len(ir)]
                for b_i in range(len(l_ring)):
                    b1, b2 = l_ring[b_i], l_ring[(b_i + 1) % len(l_ring)]
                    if segments_intersect(a1, a2, b1, b2):
                        l01_errors.append(f"lake {lid}: island[{idx}] boundary intersects outer lake boundary")
                        edge_hit = True
                        break
                if edge_hit:
                    break
        # Islands mutually disjoint (no overlap and no boundary touch)
        for i in range(len(isl_rings)):
            for j in range(i + 1, len(isl_rings)):
                if isl_tris_list[i] and isl_tris_list[j]:
                    ov = polygon_intersection_area(
                        isl_rings[i], isl_rings[j], isl_tris_list[i], isl_tris_list[j]
                    )
                    if ov > AREA_EPS:
                        l01_errors.append(
                            f"lake {lid}: island[{i}] overlaps island[{j}] by {ov:.2f} m²"
                        )
                ir_a, ir_b = isl_rings[i], isl_rings[j]
                touched = False
                for a_i in range(len(ir_a)):
                    for b_i in range(len(ir_b)):
                        if segments_intersect(
                            ir_a[a_i], ir_a[(a_i + 1) % len(ir_a)], ir_b[b_i], ir_b[(b_i + 1) % len(ir_b)]
                        ):
                            l01_errors.append(f"lake {lid}: island[{i}] touches/intersects island[{j}]")
                            touched = True
                            break
                    if touched:
                        break
        # Validate lake bays polygons
        for bay in _as_list(lk, "bays"):
            if isinstance(bay, dict):
                br = _safe_clean_ring(bay.get("polygon"))
                if len(br) < 3 or not is_simple_polygon(br) or signed_area(br) <= 0.0:
                    l01_errors.append(
                        f"lake {lid}: bay {bay.get('id')!r} polygon is not simple with positive area"
                    )

    checks.append(
        CheckResult(
            id="MM-L01",
            status="PASS" if not l01_errors else "FAIL",
            message=(
                "All lakes are simple with valid strictly-interior disjoint islands"
                if not l01_errors
                else f"{len(l01_errors)} lake/island geometry error(s)"
            ),
            details={"errors": l01_errors[:50], "l0_mask_iou": "SKIP (no L0 parent mask provided)"},
        )
    )

    # ------------------------------------------------------------------
    # MM-L02: Footprint edge tags (shore, cliff, wall, open, shared) agree
    # with adjacent geometry sampled every 5m
    # ------------------------------------------------------------------
    l02_errors: list[str] = []
    for zid in zids:
        z = zone_by_id[zid]
        ring = zone_rings.get(zid, [])
        if len(ring) < 3 or signed_area(ring) <= 0.0:
            continue
        zone_exempt_river_segs: dict[str, set[int]] = {}
        for rid, rv in river_by_id.items():
            cl_len = len([p for p in _as_list(rv, "centreline") if _is_river_point(p)])
            segs: set[int] = set()
            for rt in _as_list(rv, "river_through"):
                if not isinstance(rt, dict) or rt.get("zone_id") != zid:
                    continue
                fi = rt.get("from_index")
                ti = rt.get("to_index")
                if (
                    isinstance(fi, int)
                    and not isinstance(fi, bool)
                    and isinstance(ti, int)
                    and not isinstance(ti, bool)
                    and 0 <= fi < ti < cl_len
                ):
                    segs.update(range(fi, ti))
            if segs:
                zone_exempt_river_segs[rid] = segs
        for e in _as_list(z, "edges"):
            if not isinstance(e, dict):
                continue
            ekind = e.get("kind")
            if not (isinstance(e.get("from_index"), int) and isinstance(e.get("to_index"), int)):
                l02_errors.append(f"{zid}: edge ({ekind}) has non-integer vertex indices")
                continue
            run = _edge_vertices(ring, int(e["from_index"]), int(e["to_index"]))
            if len(run) < 2:
                l02_errors.append(f"{zid}: edge ({ekind}) has invalid vertex range")
                continue
            if ekind not in ("shore", "wall", "open"):
                continue
            edge_exempt = (
                zone_exempt_river_segs
                if ekind in ("wall", "open") and zone_exempt_river_segs
                else None
            )
            wet_hits = 0
            total_samples = 0
            for i in range(len(run) - 1):
                a, b = run[i], run[i + 1]
                dx, dy = b[0] - a[0], b[1] - a[1]
                seg_l = math.hypot(dx, dy)
                if seg_l <= EPS:
                    continue
                # For positive NW Y-down ring, outward normal is (dy, -dx) / seg_l
                ox, oy = dy / seg_l, -dx / seg_l
                n_samp = max(1, int(math.floor(seg_l / 5.0)))
                for s in range(n_samp):
                    t = (s + 0.5) / n_samp
                    px = a[0] + t * dx + ox * 1.5
                    py = a[1] + t * dy + oy * 1.5
                    total_samples += 1
                    if point_in_any_water((px, py), exempt_river_segs=edge_exempt) is not None:
                        wet_hits += 1
            if total_samples > 0:
                if ekind == "shore" and (wet_hits / total_samples) < 0.5:
                    l02_errors.append(
                        f"{zid}: edge tagged 'shore' has only {wet_hits}/{total_samples} wet outward samples (< 50%)"
                    )
                elif ekind in ("wall", "open") and wet_hits > 0:
                    l02_errors.append(
                        f"{zid}: edge tagged {ekind!r} has {wet_hits}/{total_samples} wet outward samples"
                    )

    checks.append(
        CheckResult(
            id="MM-L02",
            status="PASS" if not l02_errors else "FAIL",
            message=(
                "All footprint edge tags agree with adjacent geometry (5m sampling)"
                if not l02_errors
                else f"{len(l02_errors)} footprint edge-tag mismatch(es)"
            ),
            details={"errors": l02_errors[:50]},
        )
    )

    # ------------------------------------------------------------------
    # MM-L03: Pier gate touches water (<= 0.5m) & quay height in [0.6, 1.5]m above surface
    # ------------------------------------------------------------------
    def _dist_to_lake_water(pos: Point2, lid: str) -> float:
        if point_in_lake_wet(pos, lid):
            return 0.0
        best = point_to_polygon_boundary_dist(pos, lake_rings[lid])
        for ir in lake_island_rings.get(lid, []):
            d_isl = point_to_polygon_boundary_dist(pos, ir)
            if d_isl < best:
                best = d_isl
        return best

    l03_errors: list[str] = []
    for gid, g in gate_by_id.items():
        if g.get("kind") != "pier":
            continue
        if not (_is_point2(g.get("pos")) and _is_num(g.get("y"))):
            l03_errors.append(f"pier gate {gid}: invalid pos or y")
            continue
        pos = (float(g["pos"][0]), float(g["pos"][1]))
        gy = float(g["y"])
        lid = g.get("pair") if g.get("pair_kind") == "lake" else None
        if lid not in lake_by_id:
            best_lid = None
            best_d = float("inf")
            for cand_id in lake_rings:
                d = _dist_to_lake_water(pos, cand_id)
                if d < best_d:
                    best_d = d
                    best_lid = cand_id
            lid = best_lid
        if lid is None or lid not in lake_rings:
            l03_errors.append(f"pier gate {gid}: no lake found")
            continue
        d_water = _dist_to_lake_water(pos, lid)
        if d_water > 0.5 + 1e-6:
            l03_errors.append(f"pier gate {gid}: distance to lake {lid} is {d_water:.2f}m (> 0.5m)")
        if _is_num(lake_by_id[lid].get("surface_y")):
            quay_h = gy - float(lake_by_id[lid]["surface_y"])
            if quay_h < 0.6 - 1e-6 or quay_h > 1.5 + 1e-6:
                l03_errors.append(
                    f"pier gate {gid}: quay height above lake {lid} is {quay_h:.2f}m (must be in [0.6, 1.5]m)"
                )

    checks.append(
        CheckResult(
            id="MM-L03",
            status="PASS" if not l03_errors else "FAIL",
            message=(
                "All pier gates touch water with quay height in [0.6, 1.5]m"
                if not l03_errors
                else f"{len(l03_errors)} pier gate error(s)"
            ),
            details={"errors": l03_errors[:50]},
        )
    )

    # ------------------------------------------------------------------
    # MM-L04: Frame edge classification matches topology edge_types;
    # continent with sea_edges=[] has empty sea_coast layer
    # ------------------------------------------------------------------
    if topology is None:
        checks.append(
            CheckResult(
                id="MM-L04",
                status="SKIP",
                message="Skipped: --topology not provided for border edge classification check",
                details={"reason": "missing_topology"},
            )
        )
    else:
        l04_errors: list[str] = []
        if topo_region is None:
            l04_errors.append("continent not found in topology.regions")
        else:
            sea_edges = topo_region.get("sea_edges", [])
            if not sea_edges:
                sea_borders = [b["id"] for b in borders if isinstance(b, dict) and b.get("kind") == "sea_coast"]
                if sea_borders:
                    l04_errors.append(
                        f"topology sea_edges is empty, but sea_coast borders exist: {sea_borders}"
                    )
            for b in borders:
                if not isinstance(b, dict):
                    continue
                bid = b.get("id", "<unknown>")
                for pt in b.get("polyline", []):
                    px, py = float(pt[0]), float(pt[1])
                    d_edge = min(abs(px), abs(width_m - px), abs(py), abs(height_m - py))
                    if d_edge > 1.0:
                        l04_errors.append(f"border {bid}: vertex ({px}, {py}) is {d_edge:.2f}m from frame edge (> 1.0m)")
                        break
            edge_types = topo_region.get("edge_types", {})
            allowed_kinds: set[str] = set()
            for et in edge_types.values():
                if et == "land":
                    allowed_kinds.add("land_border")
                elif et in ("cliff_rift", "chasm", "sea_coast"):
                    allowed_kinds.add(et)
                elif et in ("sea", "ocean"):
                    allowed_kinds.add("sea_coast")
            for b in borders:
                if isinstance(b, dict) and allowed_kinds and b.get("kind") not in allowed_kinds:
                    l04_errors.append(
                        f"border {b.get('id')}: kind {b.get('kind')!r} not in topology edge_types {sorted(allowed_kinds)}"
                    )
        checks.append(
            CheckResult(
                id="MM-L04",
                status="PASS" if not l04_errors else "FAIL",
                message=(
                    "Border classification matches topology edge_types and sea_edges"
                    if not l04_errors
                    else f"{len(l04_errors)} border/topology error(s)"
                ),
                details={"errors": l04_errors[:50]},
            )
        )

    # ------------------------------------------------------------------
    # MM-L05: No zone or road inside a chasm polygon (> 0.5 m²) except declared descent
    # ------------------------------------------------------------------
    l05_errors: list[str] = []
    descent_pts = [
        (float(p["pos"][0]), float(p["pos"][1]))
        for p in portals
        if isinstance(p, dict) and p.get("kind") == "vertical_anchor"
    ]
    for c_idx, (c_ring, c_tris) in enumerate(zip(chasm_rings, chasm_tris_list)):
        for zid in zids:
            z_ring = zone_rings.get(zid)
            z_tris = zone_tris.get(zid)
            if not z_ring or not z_tris:
                continue
            ov = polygon_intersection_area(z_ring, c_ring, z_tris, c_tris)
            if ov > 0.5:
                l05_errors.append(f"zone {zid} overlaps chasm[{c_idx}] by {ov:.2f} m² (> 0.5 m²)")
        for rid_road, r in road_by_id.items():
            pts2 = [(float(p[0]), float(p[1])) for p in _as_list(r, "centreline") if _is_point3(p)]
            if not _is_num(r.get("width_m")):
                continue
            hw = float(r["width_m"]) * 0.5
            ov_r = 0.0
            for i in range(len(pts2) - 1):
                mid = (0.5 * (pts2[i][0] + pts2[i + 1][0]), 0.5 * (pts2[i][1] + pts2[i + 1][1]))
                if any(math.hypot(mid[0] - dp[0], mid[1] - dp[1]) <= 25.0 for dp in descent_pts):
                    continue
                seg_tris = segment_to_capsule_tris(pts2[i], pts2[i + 1], hw)
                ov_r += tris_polygon_overlap_area(seg_tris, c_ring, c_tris)
            if ov_r > 0.5:
                l05_errors.append(f"road {rid_road} overlaps chasm[{c_idx}] by {ov_r:.2f} m² (> 0.5 m²)")

    checks.append(
        CheckResult(
            id="MM-L05",
            status="PASS" if not l05_errors else "FAIL",
            message=(
                "No zones or roads overlap chasm polygons (> 0.5 m²)"
                if not l05_errors
                else f"{len(l05_errors)} chasm overlap error(s)"
            ),
            details={"errors": l05_errors[:50]},
        )
    )

    # ------------------------------------------------------------------
    # MM-L06 ▲ (report-only, never fails the map): painted underlay drift
    # ------------------------------------------------------------------
    checks.append(
        CheckResult(
            id="MM-L06",
            status="SKIP",
            message="Skipped: painted underlay input not provided (report-only check, never fails)",
            details={"reason": "missing_painted_underlay", "report_only": True},
        )
    )

    # ------------------------------------------------------------------
    # MM-K01: Canonical JSON serialization byte determinism (G3)
    # ------------------------------------------------------------------
    k01_errors: list[str] = []
    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        k01_errors.append("file contains UTF-8 BOM")
    if b"\r" in raw_bytes:
        k01_errors.append("file contains CR/CRLF line endings (LF required)")
    if isinstance(master_map, dict):
        expected_bytes = canonical_json_bytes(master_map)
        if raw_bytes != expected_bytes:
            k01_errors.append(
                "file bytes do not match canonical JSON (sort_keys=True, indent=2, ensure_ascii=False, trailing LF)"
            )

    checks.append(
        CheckResult(
            id="MM-K01",
            status="PASS" if not k01_errors else "FAIL",
            message=(
                "File matches canonical UTF-8 LF JSON byte-for-byte"
                if not k01_errors
                else f"{len(k01_errors)} canonical serialization error(s)"
            ),
            details={"errors": k01_errors},
        )
    )

    # ------------------------------------------------------------------
    # MM-K02: Lock state & sign-off ledger hash match (G3)
    # ------------------------------------------------------------------
    k02_errors: list[str] = []
    lock_state = lock_obj.get("state") if isinstance(lock_obj, dict) else None
    if stage == "lock" and lock_state != "locked":
        k02_errors.append(f"--stage lock requires lock.state == 'locked', got {lock_state!r}")

    if lock_state == "locked":
        signoff = lock_obj.get("owner_signoff") if isinstance(lock_obj, dict) else None
        if not isinstance(signoff, dict):
            k02_errors.append("lock.state is 'locked' but lock.owner_signoff is missing")
        else:
            emb_sha = signoff.get("master_map_sha256")
            if emb_sha != mm_sha:
                k02_errors.append(
                    f"lock.owner_signoff.master_map_sha256 ({emb_sha}) != computed ({mm_sha})"
                )
            if signoff_records is None:
                k02_errors.append("lock.state is 'locked' but --signoff-ledger was not provided")
            else:
                sid = signoff.get("signoff_id")
                cid = master_map.get("continent_id")
                matched = False
                for rec in signoff_records:
                    if rec.get("master_map_sha256") != mm_sha:
                        continue
                    if sid and rec.get("signoff_id") != sid:
                        continue
                    if cid and "continent_id" in rec and rec.get("continent_id") != cid:
                        continue
                    if "owner_ref" in rec and rec.get("owner_ref") != signoff.get("owner_ref"):
                        continue
                    if "inspector_build_sha256" in rec and rec.get("inspector_build_sha256") != signoff.get(
                        "inspector_build_sha256"
                    ):
                        continue
                    matched = True
                    break
                if not matched:
                    k02_errors.append(
                        f"no matching sign-off record in ledger for master_map_sha256={mm_sha}"
                    )

    checks.append(
        CheckResult(
            id="MM-K02",
            status="PASS" if not k02_errors else "FAIL",
            message=(
                "Lock state and sign-off ledger hash parity verified"
                if not k02_errors
                else f"{len(k02_errors)} lock/sign-off error(s)"
            ),
            details={"errors": k02_errors, "lock_state": lock_state, "master_map_sha256": mm_sha},
        )
    )

    # ------------------------------------------------------------------
    # MM-K03: Generated artifacts carry current master_map_sha256
    # ------------------------------------------------------------------
    if repo_root is None:
        checks.append(
            CheckResult(
                id="MM-K03",
                status="SKIP",
                message="Skipped: --repo-root not provided for generated artifact hash check",
                details={"reason": "missing_repo_root"},
            )
        )
    else:
        bundle_path = repo_root / "content" / "generated" / "world-spatial-bundle.json"
        if not bundle_path.is_file():
            checks.append(
                CheckResult(
                    id="MM-K03",
                    status="SKIP",
                    message="Skipped: no generated content/generated/world-spatial-bundle.json present yet",
                    details={"reason": "no_generated_spatial_bundle"},
                )
            )
        else:
            k03_errors: list[str] = []
            try:
                bundle_doc, _ = load_strict_json(bundle_path)
                cid = master_map.get("continent_id")
                checked_any = False
                if isinstance(bundle_doc, dict):
                    if isinstance(bundle_doc.get("derived_from"), dict):
                        checked_any = True
                        sha_df = bundle_doc["derived_from"].get("master_map_sha256")
                        if sha_df != mm_sha:
                            k03_errors.append(
                                f"world-spatial-bundle.json derived_from.master_map_sha256 ({sha_df}) != {mm_sha}"
                            )
                    if (
                        isinstance(cid, str)
                        and isinstance(bundle_doc.get("continents"), dict)
                        and cid in bundle_doc["continents"]
                    ):
                        c_entry = bundle_doc["continents"][cid]
                        if isinstance(c_entry, dict):
                            checked_any = True
                            sha_c = c_entry.get("master_map_sha256")
                            if sha_c != mm_sha:
                                k03_errors.append(
                                    f"world-spatial-bundle.json continents[{cid}].master_map_sha256 ({sha_c}) != {mm_sha}"
                                )
                    if isinstance(cid, str) and isinstance(bundle_doc.get("regions"), list):
                        matches = [
                            r for r in bundle_doc["regions"] if isinstance(r, dict) and r.get("id") == cid
                        ]
                        if matches:
                            checked_any = True
                        if len(matches) > 1:
                            k03_errors.append(
                                f"world-spatial-bundle.json regions has {len(matches)} entries with id {cid}"
                            )
                        for r in matches:
                            sha_r = r.get("master_map_sha256")
                            if not isinstance(sha_r, str) or sha_r != mm_sha:
                                k03_errors.append(
                                    f"world-spatial-bundle.json regions[{cid}].master_map_sha256 ({sha_r}) != {mm_sha}"
                                )
                    if not checked_any:
                        found_sha = bundle_doc.get("master_map_sha256")
                        if found_sha != mm_sha:
                            k03_errors.append(
                                f"world-spatial-bundle.json master_map_sha256 ({found_sha}) != {mm_sha}"
                            )
                else:
                    k03_errors.append("world-spatial-bundle.json root must be an object")
            except Exception as exc:
                k03_errors.append(f"failed reading world-spatial-bundle.json: {exc}")
            checks.append(
                CheckResult(
                    id="MM-K03",
                    status="PASS" if not k03_errors else "FAIL",
                    message=(
                        "Generated spatial bundle matches current master_map_sha256"
                        if not k03_errors
                        else f"{len(k03_errors)} generated artifact hash mismatch(es)"
                    ),
                    details={"errors": k03_errors},
                )
            )

    # ------------------------------------------------------------------
    # MM-K04: No builder reads a legacy plan (0 hits)
    # ------------------------------------------------------------------
    if repo_root is None:
        checks.append(
            CheckResult(
                id="MM-K04",
                status="SKIP",
                message="Skipped: --repo-root not provided for legacy plan allow-list scan",
                details={"reason": "missing_repo_root"},
            )
        )
    else:
        k04_hits: list[str] = []
        self_resolved = Path(__file__).resolve()
        scan_dirs = [d for d in (repo_root / "scripts", repo_root / "tools") if d.is_dir()]
        if not scan_dirs:
            checks.append(
                CheckResult(
                    id="MM-K04",
                    status="SKIP",
                    message="Skipped: no scripts/ or tools/ directory under --repo-root",
                    details={"reason": "no_builder_dirs"},
                )
            )
        else:
            k04_waived: list[str] = []
            k04_waiver_keys: set[tuple[str, str]] = set()
            for w in k04_waivers:
                if len(w) != 4 or not all(isinstance(x, str) and x.strip() for x in w):
                    k04_hits.append(f"waiver {tuple(w)!r} has no non-empty tracked_ref/reason")
                elif w[2] != _K04_REPO_SPLIT:
                    k04_hits.append(f"waiver {tuple(w)!r} tracked_ref must be {_K04_REPO_SPLIT}")
                else:
                    k04_waiver_keys.add((w[0], w[1]))
            k04_waiver_used: set[tuple[str, str]] = set()
            for scan_dir in scan_dirs:
                for root_dir, dirnames, filenames in os.walk(scan_dir):
                    dirnames[:] = [
                        d for d in dirnames if d not in ("tests", "node_modules", "__pycache__")
                    ]
                    for fname in filenames:
                        if not fname.endswith((".py", ".mjs", ".js", ".ts", ".sh")):
                            continue
                        fpath = Path(root_dir) / fname
                        if fpath.resolve() == self_resolved:
                            continue
                        content = fpath.read_text(encoding="utf-8", errors="ignore")
                        for legacy in LEGACY_PLAN_FILENAMES:
                            if legacy in content:
                                rel = fpath.relative_to(repo_root).as_posix()
                                hit = f"{rel} references legacy plan {legacy}"
                                if (rel, legacy) in k04_waiver_keys:
                                    k04_waived.append(hit)
                                    k04_waiver_used.add((rel, legacy))
                                else:
                                    k04_hits.append(hit)
            checks.append(
                CheckResult(
                    id="MM-K04",
                    status="PASS" if not k04_hits else "FAIL",
                    message=(
                        f"No unwaived legacy plan references ({len(k04_waived)} tracked waiver(s))"
                        if not k04_hits
                        else f"{len(k04_hits)} unwaived legacy plan reference(s) found"
                    ),
                    details={
                        "hits": k04_hits[:50],
                        "waived": k04_waived,
                        "stale_waivers": [
                            f"{f} -> {p} has 0 hits" for f, p in sorted(k04_waiver_keys - k04_waiver_used)
                        ],
                    },
                )
            )

    # ------------------------------------------------------------------
    # Shared wet regions (islands subtracted) for MM-L07 / MM-R08
    # ------------------------------------------------------------------
    lake_wet: dict[str, Region] = {
        lid: region_minus(
            region_of(ring), [p for ir in lake_island_rings.get(lid, []) for p in region_of(ir)]
        )
        for lid, ring in lake_rings.items()
        if lid in lake_tris
    }
    river_wet: dict[str, Region] = {}
    for rid, rv in river_by_id.items():
        cl_w = [p for p in _as_list(rv, "centreline") if _is_river_point(p)]
        if len(cl_w) >= 2:
            river_wet[rid] = river_wet_region(cl_w)
    frame_ring: list[Point2] = (
        [(0.0, 0.0), (width_m, 0.0), (width_m, height_m), (0.0, height_m)]
        if width_m > 0 and height_m > 0
        else []
    )

    def meets_frame(pts: list[Point2]) -> bool:
        return bool(frame_ring) and any(
            x <= WET_CONTACT_M or y <= WET_CONTACT_M or x >= width_m - WET_CONTACT_M or y >= height_m - WET_CONTACT_M
            for x, y in pts
        )

    # Zone plans: explicit replay overrides first, then zone.plan files (master-frame coordinates).
    plan_errors: list[str] = []
    zone_plans: list[tuple[str, str, list[tuple[str, list[Point2], Any]]]] = []
    overrides = zone_plan_overrides or {}
    plan_sources: list[tuple[str, str, Any, Any]] = [
        (zid, "override", pd, ct) for zid, (pd, ct) in overrides.items()
    ]
    plan_declared: list[int] = []  # water rows each zone_plans entry declares (MM-R08 row ledger)
    plan_zones_unverified = 0
    for z in zones:
        if not (isinstance(z, dict) and isinstance(z.get("plan"), dict)) or z.get("id") in overrides:
            continue
        if repo_root is None:
            plan_zones_unverified += 1
            continue
        p_str = z["plan"].get("path", "")
        try:
            plan_doc = json.loads(
                (repo_root / p_str).read_bytes().decode("utf-8"), parse_constant=_reject_json_constant
            )
        except Exception as exc:
            plan_errors.append(f"{z.get('id')}: unreadable plan {p_str!r}: {exc}")
            continue
        plan_sources.append((z["id"], "zone.plan", plan_doc, None))
    for zid, source, plan_doc, contract in plan_sources:
        ax = az = 0.0
        if isinstance(contract, dict):
            anc = contract.get("world_anchor_km")
            if not (isinstance(anc, list) and len(anc) == 2 and all(_is_num(v) for v in anc)):
                plan_errors.append(f"{zid}: contract world_anchor_km missing or malformed")
                continue
            ax, az = float(anc[0]) * 1000.0, float(anc[1]) * 1000.0
        rows: list[tuple[str, list[Point2], Any]] = []
        water = plan_doc.get("water") if isinstance(plan_doc, dict) else None
        if not isinstance(water, list):
            plan_errors.append(f"{zid}: {source} plan has no water list (an absent list is not a dry zone)")
            continue
        for w in water:
            if not isinstance(w, dict):
                plan_errors.append(f"{zid}: {source} water row {w!r} is not an object")
                continue
            ring = _safe_clean_ring(w.get("polygon", w.get("poly")))
            if len(ring) < 3 or not is_simple_polygon(ring):
                plan_errors.append(f"{zid}: {source} water row {w.get('id')!r} has no simple polygon")
                continue
            rows.append((str(w.get("id")), [(ax + x, az + y) for x, y in ring], w.get("receiver", NO_RECEIVER)))
        zone_plans.append((zid, source, rows))
        plan_declared.append(len(water))

    # ------------------------------------------------------------------
    # MM-L07: Bidirectional cross-scale water parity inside each zone footprint (<= 1.0 m² each way)
    # ------------------------------------------------------------------
    l07_errors: list[str] = list(plan_errors)
    l07_metrics: dict[str, dict[str, Any]] = {}
    for zid, source, rows in zone_plans:
        if zid not in zone_tris:
            l07_errors.append(f"{zid}: zone missing from master map or footprint not a simple polygon")
            continue
        foot_parts = region_of(zone_rings[zid])
        bodies = [region_meet(w, foot_parts) for w in lake_wet.values()]
        bodies += [region_meet(w, foot_parts) for w in river_wet.values()]
        if frame_ring:
            bodies.append(region_minus(foot_parts, region_of(frame_ring)))
        master_wet = region_union(bodies)
        zone_wet = region_meet(region_union([region_of(poly) for _, poly, _ in rows]), foot_parts)
        zone_minus_master = region_area(region_minus(zone_wet, master_wet))
        master_minus_zone = region_area(region_minus(master_wet, zone_wet))
        l07_metrics[zid] = {
            "source": source,
            "zone_minus_master_m2": round(zone_minus_master, 3),
            "master_minus_zone_m2": round(master_minus_zone, 3),
        }
        if zone_minus_master > 1.0:
            l07_errors.append(f"{zid}: zone water not in master {zone_minus_master:.2f} m² (> 1.0 m²)")
        if master_minus_zone > 1.0:
            l07_errors.append(f"{zid}: master water not in zone {master_minus_zone:.2f} m² (> 1.0 m²)")
    if not zone_plans and not plan_errors:
        checks.append(
            CheckResult(
                id="MM-L07",
                status="SKIP",
                message=(
                    "Skipped: --repo-root not provided to read zone plans"
                    if plan_zones_unverified
                    else "Skipped: no zone plan or --zone-plan-override to compare"
                ),
                details={"reason": "missing_repo_root" if plan_zones_unverified else "no_zone_plans"},
            )
        )
    else:
        checks.append(
            CheckResult(
                id="MM-L07",
                status="PASS" if not l07_errors else "FAIL",
                message=(
                    "Zone and master water agree within 1.0 m² both ways"
                    if not l07_errors
                    else f"{len(l07_errors)} cross-scale water parity error(s)"
                ),
                details={"errors": l07_errors[:50], "zones": l07_metrics},
            )
        )

    # ------------------------------------------------------------------
    # MM-R08: Every river/channel terminal is in wet contact with its receiver (no distance tolerance)
    # ------------------------------------------------------------------
    r08_errors: list[str] = []
    r08_contacts: dict[str, str] = {}
    for rid, rv in river_by_id.items():
        cl_raw = [p for p in _as_list(rv, "centreline") if _is_river_point(p)]
        cl = [
            (float(p[0]), float(p[1]))
            for i, p in enumerate(cl_raw)
            if i == 0 or math.hypot(p[0] - cl_raw[i - 1][0], p[1] - cl_raw[i - 1][1]) > EPS
        ]
        mouth = rv.get("mouth")
        if len(cl) < 2 or not isinstance(mouth, dict) or set(mouth) != {"kind", "ref"}:
            # Never skip a river: no terminal segment or no explicit {kind, ref} is a failed contact check.
            r08_errors.append(
                f"river {rid}: needs a 2+ point centreline and an explicit mouth {{kind, ref}} to be contact-checked"
            )
            continue
        kind, ref = mouth["kind"], mouth["ref"]
        tip, prev = cl[-1], cl[-2]
        if ref == rid:
            r08_errors.append(f"river {rid}: mouth receiver is the river itself")
            continue
        if kind == "frame_outflow" and ref is not None:
            r08_errors.append(f"river {rid}: frame_outflow mouth must have ref null, got {ref!r}")
            continue
        if kind == "frame_outflow":
            ok = meets_frame([tip])
            gap = 0.0 if ok else min(tip[0], tip[1], width_m - tip[0], height_m - tip[1])
        elif kind == "lake" and isinstance(ref, str) and ref in lake_rings:
            shores = [lake_rings[ref]] + lake_island_rings.get(ref, [])
            ok = segment_has_wet_span(prev, tip, shores[0], shores[1:])
            gap = 0.0 if ok else min(point_to_polygon_boundary_dist(tip, r) for r in shores)
        elif kind == "river" and isinstance(ref, str) and ref in river_wet:
            ok = any(polyline_intersects_polygon([prev, tip], piece) for piece in river_wet[ref])
            gap = 0.0 if ok else min(point_to_polygon_boundary_dist(tip, piece) for piece in river_wet[ref])
        else:
            r08_errors.append(f"river {rid}: mouth receiver {kind}:{ref} not found in master map")
            continue
        if ok:
            r08_contacts[f"river {rid}"] = f"{kind}:{ref}" if ref else kind
        elif gap <= WET_CONTACT_M:
            r08_errors.append(f"river {rid}: mouth terminal touches receiver {kind}:{ref} from the dry side only (no wet span)")
        else:
            r08_errors.append(f"river {rid}: mouth terminal is {gap:.2f} m short of receiver {kind}:{ref}")
    r08_zone_rows: dict[str, dict[str, Any]] = {}
    if plan_errors:
        # A plan or row rejected at load never reaches the loop below: MM-R08 fails on its own, not only via MM-L07.
        r08_errors.append(
            f"{len(plan_errors)} zone plan problem(s) kept declared water rows out of the contact check (see MM-L07)"
        )
    for (zid, source, rows), declared in zip(zone_plans, plan_declared):
        errors_before = len(r08_errors)
        foot_parts = region_of(zone_rings[zid]) if zid in zone_tris else []
        labels: list[str] = []
        for idx, (row_id, poly, receiver) in enumerate(rows):
            label = f"{zid}/{row_id}"
            if label in labels:
                label = f"{label}#{idx}"  # duplicate ids stay separate ledger entries
            labels.append(label)
            if not region_meet(region_of(poly), foot_parts):
                r08_errors.append(
                    f"{label}: water row has no area inside the zone footprint, so it cannot be placed or"
                    " contact-checked (check the plan frame / contract world_anchor_km)"
                )
                continue
            if receiver is NO_RECEIVER:
                # Legacy row: only real wet contact with a master lake or river; never an implicit frame_outflow.
                gaps = {f"lake:{lid}": region_gap(poly, w) for lid, w in lake_wet.items()}
                gaps.update({f"river:{rid}": region_gap(poly, w) for rid, w in river_wet.items()})
                nearest = min(gaps, key=gaps.__getitem__) if gaps else None
                if nearest is not None and gaps[nearest] <= WET_CONTACT_M:
                    r08_contacts[label] = nearest
                else:
                    near_txt = f"nearest {nearest} {gaps[nearest]:.2f} m" if nearest else "no master water"
                    r08_errors.append(f"{label}: no receiver field and no wet contact ({near_txt})")
                continue
            if (
                not isinstance(receiver, dict)
                or set(receiver) != {"kind", "ref"}  # both keys explicit: an omitted ref is not ref null
                or receiver["kind"] not in RECEIVER_KINDS
            ):
                r08_errors.append(f"{label}: malformed receiver {receiver!r} (want {{kind: lake|river|frame_outflow, ref}})")
                continue
            kind, ref = receiver["kind"], receiver["ref"]
            if kind == "frame_outflow":
                if ref is not None:
                    r08_errors.append(f"{label}: frame_outflow receiver must have ref null, got {ref!r}")
                elif meets_frame(poly):
                    r08_contacts[label] = "frame_outflow"
                else:
                    r08_errors.append(f"{label}: declared frame_outflow does not meet the continent frame")
                continue
            if not isinstance(ref, str):
                r08_errors.append(f"{label}: {kind} receiver needs a string ref, got {ref!r}")
                continue
            target = lake_wet.get(ref) if kind == "lake" else river_wet.get(ref)
            if target is None:
                r08_errors.append(f"{label}: declared receiver {kind}:{ref} not found in master map")
                continue
            gap = region_gap(poly, target)
            if gap <= WET_CONTACT_M:
                r08_contacts[label] = f"{kind}:{ref}"
            else:
                r08_errors.append(f"{label}: {gap:.2f} m short of declared receiver {kind}:{ref}")
        in_contact = sum(1 for lb in labels if lb in r08_contacts)
        r08_zone_rows[zid] = {"source": source, "declared": declared, "in_contact": in_contact}
        if in_contact != declared and len(r08_errors) == errors_before and not plan_errors:
            # Backstop: a row left the loop with neither a contact nor an error.
            r08_errors.append(f"{zid}: only {in_contact} of {declared} declared water row(s) have a recorded wet contact")
    checks.append(
        CheckResult(
            id="MM-R08",
            status="PASS" if not r08_errors else "FAIL",
            message=(
                "Every river/channel terminal is in wet contact with its receiver"
                if not r08_errors
                else f"{len(r08_errors)} river/channel terminal(s) without wet receiver contact"
            ),
            details={"errors": r08_errors[:50], "contacts": r08_contacts, "zone_rows": r08_zone_rows},
        )
    )

    summary = {
        "pass": sum(1 for c in checks if c.status == "PASS"),
        "warn": sum(1 for c in checks if c.status == "WARN"),
        "fail": sum(1 for c in checks if c.status == "FAIL"),
        "skip": sum(1 for c in checks if c.status == "SKIP"),
        "total": len(checks),
    }
    overall = "FAIL" if summary["fail"] > 0 else ("WARN" if summary["warn"] > 0 else "PASS")
    return {
        "status": overall,
        "stage": stage,
        "master_map_sha256": mm_sha,
        "summary": summary,
        "checks": [c.to_dict() for c in checks],
    }


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------

def _default_schema_path() -> Path:
    return Path(__file__).resolve().parents[2] / "content" / "schemas" / "world-master-map.schema.json"


def _write_json_out(path: Path | None, payload: dict[str, Any]) -> None:
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_json_bytes(payload))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Deterministic pure-stdlib validator for Atlas 2D World Master Maps (MM-*)."
    )
    parser.add_argument("--master-map", required=True, help="Path to compiled master-map JSON file.")
    parser.add_argument(
        "--stage",
        choices=("draft", "lock"),
        default="draft",
        help="Validation stage: 'draft' warns on ▲ checks; 'lock' fails on ▲ checks (except MM-L06).",
    )
    parser.add_argument("--schema", default=None, help="Path to Draft 2020-12 master-map JSON Schema.")
    parser.add_argument("--size-classes", default=None, help="Optional path to size-classes.json.")
    parser.add_argument("--topology", default=None, help="Optional path to world-topology.json.")
    parser.add_argument(
        "--signoff-ledger",
        default=None,
        help="Optional path to sign-off JSONL ledger (required when --stage lock).",
    )
    parser.add_argument(
        "--repo-root",
        default=None,
        help="Optional repo root path for MM-K03, MM-K04, and Alle L1 plan.path existence checks.",
    )
    parser.add_argument(
        "--zone-plan-override",
        action="append",
        default=[],
        metavar="ZONE_ID=PLAN.json[:CONTRACT.json]",
        help="Replay a zone plan (+ boundary contract for world_anchor_km) for MM-L07/MM-R08, even when zone.plan is null.",
    )
    parser.add_argument("--json-out", default=None, help="Optional path to write JSON report.")
    args = parser.parse_args(argv)

    json_out = Path(args.json_out) if args.json_out else None

    def fail_incomplete(reason: str) -> int:
        payload = {
            "status": "INCOMPLETE",
            "stage": args.stage,
            "master_map_sha256": None,
            "summary": {"pass": 0, "warn": 0, "fail": 0, "skip": 0, "total": 0},
            "checks": [],
            "error": reason,
        }
        _write_json_out(json_out, payload)
        print(f"[INCOMPLETE] {reason}", file=sys.stderr)
        return 2

    if args.stage == "lock" and not args.signoff_ledger:
        return fail_incomplete("--stage lock requires --signoff-ledger")

    mm_path = Path(args.master_map)
    if not mm_path.is_file():
        return fail_incomplete(f"master-map file not found: {mm_path}")

    schema_path = Path(args.schema) if args.schema else _default_schema_path()
    if not schema_path.is_file():
        return fail_incomplete(f"schema file not found: {schema_path}")

    try:
        master_map, raw_bytes = load_strict_json(mm_path)
    except Exception as exc:
        return fail_incomplete(f"unreadable or invalid master-map JSON: {exc}")

    if not isinstance(master_map, dict):
        return fail_incomplete("master-map root must be a JSON object")

    try:
        schema, _ = load_strict_json(schema_path)
    except Exception as exc:
        return fail_incomplete(f"unreadable or invalid schema JSON: {exc}")
    if not isinstance(schema, dict):
        return fail_incomplete("schema root must be a JSON object")

    size_classes_doc: dict[str, Any] | None = None
    if args.size_classes:
        sc_path = Path(args.size_classes)
        if not sc_path.is_file():
            return fail_incomplete(f"size-classes file not found: {sc_path}")
        try:
            size_classes_doc, _ = load_strict_json(sc_path)
        except Exception as exc:
            return fail_incomplete(f"unreadable size-classes JSON: {exc}")
        if not isinstance(size_classes_doc, dict):
            return fail_incomplete("size-classes root must be a JSON object")

    topology: dict[str, Any] | None = None
    if args.topology:
        topo_path = Path(args.topology)
        if not topo_path.is_file():
            return fail_incomplete(f"topology file not found: {topo_path}")
        try:
            topology, _ = load_strict_json(topo_path)
        except Exception as exc:
            return fail_incomplete(f"unreadable topology JSON: {exc}")
        if not isinstance(topology, dict):
            return fail_incomplete("topology root must be a JSON object")

    signoff_records: list[dict[str, Any]] | None = None
    if args.signoff_ledger:
        ledger_path = Path(args.signoff_ledger)
        if not ledger_path.is_file():
            return fail_incomplete(f"signoff-ledger file not found: {ledger_path}")
        try:
            signoff_records = _load_signoff_ledger(ledger_path)
        except Exception as exc:
            return fail_incomplete(f"unreadable signoff-ledger: {exc}")

    repo_root: Path | None = None
    if args.repo_root:
        repo_root = Path(args.repo_root)
        if not repo_root.is_dir():
            return fail_incomplete(f"repo-root directory not found: {repo_root}")

    zone_ids = {z.get("id") for z in _as_list(master_map, "zones") if isinstance(z, dict)}
    zone_plan_overrides: dict[str, tuple[dict[str, Any], dict[str, Any] | None]] = {}
    for spec in args.zone_plan_override:
        zid, sep, files = spec.partition("=")
        plan_str, _, contract_str = files.partition(":")
        if not sep or not zid or not plan_str:
            return fail_incomplete(f"--zone-plan-override must be ZONE_ID=PLAN.json[:CONTRACT.json], got {spec!r}")
        if zid not in zone_ids:
            return fail_incomplete(f"--zone-plan-override zone {zid!r} not in master map")
        docs: list[Any] = []
        for f in (plan_str, contract_str):
            if not f:
                docs.append(None)
                continue
            try:
                doc, _ = load_strict_json(Path(f))
            except Exception as exc:
                return fail_incomplete(f"--zone-plan-override unreadable {f}: {exc}")
            if not isinstance(doc, dict):
                return fail_incomplete(f"--zone-plan-override {f} root must be a JSON object")
            docs.append(doc)
        if zid in zone_plan_overrides:
            return fail_incomplete(f"--zone-plan-override given twice for zone {zid!r}")
        if docs[1] is not None and docs[1].get("zone_id") not in (None, zid):
            return fail_incomplete(f"--zone-plan-override contract zone_id {docs[1].get('zone_id')!r} != {zid!r}")
        zone_plan_overrides[zid] = (docs[0], docs[1])

    report = validate_master_map(
        master_map,
        raw_bytes,
        schema,
        stage=args.stage,
        size_classes_doc=size_classes_doc,
        topology=topology,
        signoff_records=signoff_records,
        repo_root=repo_root,
        zone_plan_overrides=zone_plan_overrides,
    )
    _write_json_out(json_out, report)

    s = report["summary"]
    print(
        f"[{report['status']}] stage={report['stage']} sha256={report['master_map_sha256'][:12]} "
        f"pass={s['pass']} warn={s['warn']} fail={s['fail']} skip={s['skip']}"
    )
    for chk in report["checks"]:
        if chk["status"] in ("FAIL", "WARN", "SKIP"):
            print(f"  {chk['status']} {chk['id']}: {chk['message']}")

    return 1 if s["fail"] > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
